#pragma once

// What a test run records, for the test suite (testsuite/run_suite.py):
//
//   trips.csv       one line per trip: when it was due to leave, when it did,
//                   when it arrived, how far it went and how much of the time
//                   it spent crawling, stopped or waiting at red lights.
//   timeseries.csv  once a simulated minute: vehicles on the road, trips
//                   waiting to leave, average speed, stopped vehicles.
//   heat.bin        per road (way) and per 15 minutes: vehicle-seconds spent
//                   on it and how many of those were crawling; per junction:
//                   vehicle-seconds spent queuing for it, and how many
//                   vehicles drove through it. float32, laid out as described
//                   in summary.json.
//   summary.json    run totals and the layout of heat.bin.
//   open-trips.csv  every few minutes, with a heat.bin and summary.json of
//                   that moment ("checkpoint": true): the trips not finished
//                   yet, as in trips.csv. Should the computer go down, the
//                   day up to then can still be reported (reports/partial.py).
//                   Gone once the run has ended properly.
//
// Nothing here changes how vehicles drive.

#include <cstdio>
#include <filesystem>
#include <fstream>
#include <string>
#include <unordered_map>
#include <vector>

#include "road_graph.hpp"
#include "vehicles.hpp"

class DayRecorder {
public:
    static constexpr double BIN_SEC = 900.0;      // heat map resolution
    static constexpr double CRAWL_MPS = 10.0 / 3.6; // "in congestion": slower than 10 km/h

    DayRecorder(const RoadGraph& rg, const std::string& dir, double simSeconds) : rg_(rg), dir_(dir) {
        bins_ = std::max(1, (int)std::ceil(simSeconds / BIN_SEC));
        for (size_t i = 0; i < rg.chainEdges.size(); ++i) {
            auto it = wayIndex_.find(rg.chainEdges[i].wayId);
            if (it == wayIndex_.end()) { it = wayIndex_.emplace(rg.chainEdges[i].wayId, (int)ways_.size()).first; ways_.push_back(rg.chainEdges[i].wayId); }
            edgeWay_.push_back(it->second);
        }
        wayHeat_.assign(ways_.size() * bins_ * 2, 0.0f);
        jctHeat_.assign(rg.junctions.size() * bins_, 0.0f);
        jctFlow_.assign(rg.junctions.size() * bins_, 0.0f);
        trips_ = std::fopen((dir + "/trips.csv").c_str(), "wb");
        series_ = std::fopen((dir + "/timeseries.csv").c_str(), "wb");
        if (!trips_ || !series_) throw std::runtime_error("cannot write the report to " + dir);
        std::fputs(TRIP_COLUMNS, trips_);
        std::fputs("t,onRoad,waitingToLeave,avgSpeedKmh,crawling,stopped,completed,emergencyOnRoad\n", series_);
    }
    ~DayRecorder() { if (trips_) std::fclose(trips_); if (series_) std::fclose(series_); }

    // Free-flow time of a route: every piece at its speed limit (or the
    // vehicle's own top speed), nobody in the way, no lights.
    double freeFlowSec(const std::vector<RouteStep>& route, size_t from, double vmax) const {
        double t = 0;
        for (size_t k = from; k < route.size(); ++k) {
            const RouteStep& s = route[k];
            double v = s.isJunction ? rg_.junctions[rg_.junctionEdges[s.edgeIndex].junctionIdx].approachSpeedMps * 0.7
                                    : rg_.chainEdges[s.edgeIndex].freeFlowSpeedMps;
            t += s.length / std::max(1.0, std::min(v, vmax));
        }
        return t;
    }

    // Once per tick, after vehicles have moved.
    void tick(std::vector<Vehicle>& vs, double now, double dt, long long waiting, long long completed) {
        int bin = std::min(bins_ - 1, (int)(now / BIN_SEC));
        double sumSpeed = 0; long long n = 0, crawling = 0, stopped = 0, emergency = 0;
        for (auto& v : vs) {
            if (!v.active || v.externallyTracked || v.tripIdx < 0) continue;
            n++; sumSpeed += v.speed;
            if (v.emergency) emergency++;
            v.rec.distM += v.speed * dt;
            bool crawl = v.speed < CRAWL_MPS, stop = v.speed < 0.5;
            if (crawl) { v.rec.crawlSec += dt; crawling++; }
            if (stop) {
                v.rec.stoppedSec += dt; stopped++;
                if (v.redAhead) v.rec.redWaitSec += dt;
                if (v.rec.moving) { v.rec.stops++; v.rec.moving = false; }
            } else if (v.speed > 3.0) v.rec.moving = true;
            const RouteStep& s = v.route[v.routeIdx];
            if (s.isJunction) {
                if (v.rec.lastJunctionStep != (int)v.routeIdx) { // just drove in
                    v.rec.lastJunctionStep = (int)v.routeIdx;
                    jctFlow_[(size_t)rg_.junctionEdges[s.edgeIndex].junctionIdx * bins_ + bin] += 1.0f;
                }
                if (crawl) jctHeat_[(size_t)rg_.junctionEdges[s.edgeIndex].junctionIdx * bins_ + bin] += (float)dt;
                continue;
            }
            float* cell = &wayHeat_[((size_t)edgeWay_[s.edgeIndex] * bins_ + bin) * 2];
            cell[0] += (float)dt;
            if (v.speed < std::max(CRAWL_MPS, 0.35 * rg_.chainEdges[s.edgeIndex].freeFlowSpeedMps)) cell[1] += (float)dt;
            if (crawl && v.nextJ && v.nodeDist < 120) // queuing for the junction ahead
                jctHeat_[(size_t)rg_.junctionEdges[v.route[v.nextJ].edgeIndex].junctionIdx * bins_ + bin] += (float)dt;
        }
        if (now + 1e-9 >= nextMinute_) {
            nextMinute_ += 60.0;
            std::fprintf(series_, "%.0f,%lld,%lld,%.2f,%lld,%lld,%lld,%lld\n", now, n, waiting, n ? sumSpeed / n * 3.6 : 0.0,
                         crawling, stopped, completed, emergency);
            std::fflush(series_);
        }
    }

    // status: done, unfinished (still driving at the end), notStarted (never
    // got onto the road), noRoute.
    void trip(const TripSpec& t, const Vehicle* v, const char* status, double arriveSec) { write(trips_, t, v, status, arriveSec); }

    // The report as it stands. `rest` is called with a function to record each
    // trip not finished yet: at a checkpoint they go into a file of their own.
    template <class Rest>
    void finish(double simClock, const std::string& signalMode, const std::string& extraJson, bool checkpoint, const Rest& rest) {
        namespace fs = std::filesystem;
        std::error_code ec;
        std::FILE* out = checkpoint ? std::fopen((dir_ + "/open-trips.tmp").c_str(), "wb") : trips_;
        if (!out) return;
        if (checkpoint) std::fputs(TRIP_COLUMNS, out);
        rest([&](const TripSpec& t, const Vehicle* v, const char* status) { write(out, t, v, status, -1.0); });
        std::fflush(trips_);
        if (checkpoint) std::fclose(out);
        writeHeat(simClock, signalMode, extraJson + (checkpoint ? ",\"checkpoint\":true" : ""));
        if (checkpoint) fs::rename(dir_ + "/open-trips.tmp", dir_ + "/open-trips.csv", ec);
        else fs::remove(dir_ + "/open-trips.csv", ec);
        for (const char* name : {"/heat.bin", "/summary.json"}) fs::rename(dir_ + name + ".tmp", dir_ + name, ec);
    }

private:
    static constexpr const char* TRIP_COLUMNS =
        "id,type,purpose,personId,dueSec,departSec,arriveSec,status,distanceM,freeFlowSec,crawlSec,stoppedSec,redWaitSec,stops,responseSec,urgency\n";

    void write(std::FILE* out, const TripSpec& t, const Vehicle* v, const char* status, double arriveSec) {
        const TripRecord r = v ? v->rec : TripRecord{};
        double response = (v && v->emergency && v->incidentArrivalTime >= 0) ? v->incidentArrivalTime - v->dispatchTime : -1.0;
        std::fprintf(out, "%d,%s,%s,%d,%.1f,%.1f,%.1f,%s,%.0f,%.1f,%.1f,%.1f,%.1f,%d,%.1f,%d\n", t.id, t.vehicleType.c_str(),
                     t.purpose.empty() ? "trip" : t.purpose.c_str(), t.personId, t.departSec,
                     v ? v->spawnSimTime : -1.0, arriveSec, status, r.distM, r.freeFlowSec, r.crawlSec, r.stoppedSec,
                     r.redWaitSec, r.stops, response, t.emergency ? NcoController::urgencyOf(t.id) : 0);
    }

    void writeHeat(double simClock, const std::string& signalMode, const std::string& extraJson) {
        std::ofstream bin(dir_ + "/heat.bin.tmp", std::ios::binary);
        bin.write(reinterpret_cast<const char*>(wayHeat_.data()), (std::streamsize)(wayHeat_.size() * sizeof(float)));
        bin.write(reinterpret_cast<const char*>(jctHeat_.data()), (std::streamsize)(jctHeat_.size() * sizeof(float)));
        bin.write(reinterpret_cast<const char*>(jctFlow_.data()), (std::streamsize)(jctFlow_.size() * sizeof(float)));
        std::ofstream js(dir_ + "/summary.json.tmp");
        js << "{\"signalMode\":\"" << signalMode << "\",\"simSeconds\":" << simClock << ",\"binSec\":" << BIN_SEC
           << ",\"bins\":" << bins_ << extraJson << ",\"heat\":{\"ways\":[";
        for (size_t i = 0; i < ways_.size(); ++i) js << (i ? "," : "") << "\"" << ways_[i] << "\"";
        js << "],\"wayValues\":[\"vehicleSec\",\"slowVehicleSec\"],\"junctions\":[";
        for (size_t j = 0; j < rg_.junctions.size(); ++j) {
            const JunctionInfo& jn = rg_.junctions[j];
            double x = 0, y = 0;
            for (int m : jn.memberIndices) { x += rg_.nodeX[m]; y += rg_.nodeY[m]; }
            size_t k = std::max<size_t>(1, jn.memberIndices.size());
            js << (j ? "," : "") << "{\"id\":\"" << jn.joinGroupId << "\",\"x\":" << x / k << ",\"y\":" << y / k
               << ",\"signal\":" << (jn.signal.present ? "true" : "false") << "}";
        }
        js << "],\"layout\":\"float32: ways x bins x wayValues, then junctions x bins (queuing vehicle-seconds), then junctions x bins (vehicles through)\"}}\n";
    }

    const RoadGraph& rg_;
    std::string dir_;
    int bins_ = 1;
    double nextMinute_ = 0.0;
    std::unordered_map<std::string, int> wayIndex_;
    std::vector<std::string> ways_;
    std::vector<int> edgeWay_;
    std::vector<float> wayHeat_, jctHeat_, jctFlow_;
    std::FILE* trips_ = nullptr;
    std::FILE* series_ = nullptr;
};
