#pragma once

// What lets a test run be watched and stopped from outside while it runs
// flat out without a server (--report). Both work through files in the run's
// report folder, looked at a few times a second:
//
//   watch      touched by whoever wants to see the traffic: the next few
//              seconds of it are then saved to live.bin, for testsuite/live.html
//   stop       ends the run here and now, with a full report of what was done
//
// live.bin: the length of a JSON header (uint32), the header, then 16 bytes
// per vehicle, frame after frame (testsuite/sumo/sumo_run.py writes the same):
//   int32 id, float32 x, float32 y (centre, map metres), int16 heading (1/10000 rad),
//   uint8 speed (1/4 m/s), uint8 type (number in the header; + 128: on an emergency)
// The header lists the types, the lights' places, and for each frame its time,
// number of vehicles and the colour of every light (G, Y or R).
//
// Nothing here changes the traffic: a run gives the same results watched or not.

#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <functional>
#include <string>
#include <unordered_map>
#include <vector>

#include "road_graph.hpp"
#include "vehicles.hpp"

class LiveView {
public:
    LiveView(const RoadGraph& rg, const std::string& dir) : rg_(rg), dir_(dir) {
        namespace fs = std::filesystem;
        std::error_code ec;
        fs::remove(dir_ / "stop", ec);
        seen_ = fs::last_write_time(dir_ / "watch", ec);
        // One lamp per approach to a junction with lights, showing the colour for going straight on.
        std::unordered_map<std::string, size_t> at;
        for (size_t i = 0; i < rg.junctionEdges.size(); ++i) {
            const JunctionEdge& je = rg.junctionEdges[i];
            if (!rg.junctions[je.junctionIdx].signal.present) continue;
            auto [it, fresh] = at.emplace(rg.nodeId[je.from] + "|" + je.fromWayId, lamps_.size());
            if (fresh) lamps_.push_back((int)i);
            else if (je.movement == "through") lamps_[it->second] = (int)i;
        }
    }

    // Once per tick. Returns true when the run is to stop.
    template <class LightFn>
    bool tick(double now, const std::vector<Vehicle>& vehicles, const LightFn& light) {
        namespace fs = std::filesystem;
        const auto wall = Clock::now();
        std::error_code ec;
        if (wall >= nextLook_) {
            nextLook_ = wall + std::chrono::milliseconds(200);
            if (fs::exists(dir_ / "stop", ec)) return true;
            auto asked = fs::last_write_time(dir_ / "watch", ec);
            if (!ec && asked != seen_ && !filming_) {
                seen_ = asked;
                filming_ = true; started_ = wall; nextFrame_ = now;
                frames_.clear(); cars_.clear(); types_.clear();
            }
            if (unsent_) send();
        }
        if (!filming_) return false;
        if (now + 1e-9 >= nextFrame_) { nextFrame_ = now + FRAME_SEC; frame(now, vehicles, light); }
        // Up to 10 simulated seconds, or a little over a second of real time when the traffic is heavy.
        if (count_ >= 2 && (count_ > 20 || cars_.size() > 4u << 20 || wall - started_ > std::chrono::milliseconds(1200))) {
            filming_ = false; count_ = 0;
            unsent_ = true;
            send();
        }
        return false;
    }

private:
    using Clock = std::chrono::steady_clock;
    static constexpr double FRAME_SEC = 0.5;

    template <class LightFn>
    void frame(double now, const std::vector<Vehicle>& vehicles, const LightFn& light) {
        long long n = 0;
        auto put = [&](const void* p, size_t size) { cars_.append(static_cast<const char*>(p), size); };
        for (const Vehicle& v : vehicles) {
            if (!v.active) continue;
            size_t type = 0;
            while (type < types_.size() && types_[type] != v.vehicleType) ++type;
            if (type == types_.size()) types_.push_back(v.vehicleType);
            const int32_t id = v.id;
            const float x = (float)v.cx, y = (float)v.cy;
            const int16_t heading = (int16_t)std::lround(std::remainder(v.heading, 2 * 3.14159265358979) * 10000);
            const uint8_t speed = (uint8_t)std::min(255.0, v.speed * 4), kind = (uint8_t)(std::min<size_t>(type, 127) | (v.emergency ? 128 : 0));
            put(&id, 4); put(&x, 4); put(&y, 4); put(&heading, 2); put(&speed, 1); put(&kind, 1);
            n++;
        }
        std::string colours;
        for (int e : lamps_) { char c = light(rg_.junctionEdges[e], now); colours += c; }
        frames_ += (count_++ ? "," : "") + ("{\"t\":" + std::to_string(now)) + ",\"n\":" + std::to_string(n) + ",\"lights\":\"" + colours + "\"}";
    }

    void send() {
        if (!frames_.empty()) {
            std::string head = "{\"types\":[";
            for (size_t i = 0; i < types_.size(); ++i) head += (i ? ",\"" : "\"") + types_[i] + "\"";
            head += "],\"lights\":[";
            char buf[96];
            for (size_t i = 0; i < lamps_.size(); ++i) {
                const JunctionEdge& je = rg_.junctionEdges[lamps_[i]];
                std::snprintf(buf, sizeof buf, "%s[%.1f,%.1f,%.3f,%.3f]", i ? "," : "", rg_.nodeX[je.from], rg_.nodeY[je.from], je.arrDirX, je.arrDirY);
                head += buf;
            }
            head += "],\"frames\":[" + frames_ + "]}";
            std::ofstream out(dir_ / "live.tmp", std::ios::binary);
            const uint32_t size = (uint32_t)head.size();
            out.write(reinterpret_cast<const char*>(&size), 4);
            out << head << cars_;
            if (!out) return;
            out.close();
            frames_.clear();
        }
        std::error_code ec; // fails while somebody is reading the last one: tried again at the next look
        std::filesystem::rename(dir_ / "live.tmp", dir_ / "live.bin", ec);
        unsent_ = (bool)ec;
    }

    const RoadGraph& rg_;
    std::filesystem::path dir_;
    std::vector<int> lamps_; // junction edges
    Clock::time_point nextLook_{}, started_{};
    std::filesystem::file_time_type seen_{};
    bool filming_ = false, unsent_ = false;
    double nextFrame_ = 0;
    int count_ = 0;
    std::string frames_, cars_;
    std::vector<std::string> types_;
};
