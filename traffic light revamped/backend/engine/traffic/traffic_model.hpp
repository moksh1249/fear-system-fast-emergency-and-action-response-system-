#pragma once

// How vehicles drive. Everything a simulated driver sees, decides and does is
// in this file; sim_engine.cpp only calls the four stages in order each tick:
//
//   begin()         where every vehicle is, and who is on which piece of road
//   planJunctions() each driver's next junction: distance, light, intended path
//   admit()         who may enter each junction now
//   drive()         each driver picks a lateral position and an acceleration
//   advance()       one vehicle moves along its route
//
// The model (sources in IMPLEMENTATION_STATUS.md):
//   - Following: the Intelligent Driver Model, tuned per driver.
//   - Lateral position is continuous, not a lane number. Cars, buses and
//     trucks aim for lane centres; two-wheelers may aim anywhere they fit, so
//     they ride between lanes and filter to the front of a queue.
//   - Changing position needs a speed gain worth having (the driver's own
//     threshold) and MOBIL's safety rule: nobody behind is forced to brake
//     harder than the driver thinks acceptable.
//   - Junctions are shared space. Each vehicle's real curved path is compared
//     with the paths of those crossing or about to; it enters only if the two
//     would not be in the same place at the same time and there is room to
//     leave on the far side. How many fit at once follows from the geometry.
//
// begin(), planJunctions() and drive() share the vehicles out over several
// threads. Each driver then decides on what everybody was doing when the stage
// began (see Before), so the outcome does not depend on who is handled first
// or on how many threads there are.

#include <algorithm>
#include <atomic>
#include <cmath>
#include <functional>
#include <vector>

#include "road_graph.hpp"
#include "vehicles.hpp"
#include "worker_pool.hpp"

enum class Light { None, Green, Yellow, Red }; // None = no signal at this junction

static bool isNarrow(const Vehicle& v) { return v.width < 1.2; }

class TrafficModel {
public:
    // Colour of the light a movement faces, now or at a later clock time.
    using LightFn = std::function<Light(const JunctionEdge&, double clock)>;

    TrafficModel(const RoadGraph& rg, std::vector<Vehicle>& vehicles, ThreadTeam& team)
        : rg_(rg), vs_(vehicles), team_(team), onChain_(rg.chainEdges.size()), onJctEdge_(rg.junctionEdges.size()),
          inJct_(rg.junctions.size()), nearJct_(rg.junctions.size()) {
        for (const ChainEdge& e : rg.chainEdges) roads_.push_back({e.lengthM, e.freeFlowSpeedMps, e.endSpeedMps, e.crossable ? e.reverse : -1, e.prevChain});
    }

    long long redEntries = 0; // must stay 0: somebody drove into a junction on red
    std::atomic<long long> laneChanges{0}, overtakes{0}, oncomingOvertakes{0};

    // -- stage 1 ------------------------------------------------------------
    void begin() {
        for (int e : usedChain_) onChain_[e].clear();
        for (int e : usedJctEdge_) onJctEdge_[e].clear();
        for (int j : usedJct_) inJct_[j].clear();
        usedChain_.clear(); usedJctEdge_.clear(); usedJct_.clear();
        active_.clear();
        for (size_t i = 0; i < vs_.size(); ++i) if (vs_[i].active) active_.push_back((int)i);
        team_.run(active_.size(), [&](size_t k) { place(vs_[active_[k]]); });
        for (int i : active_) {
            Vehicle& v = vs_[i];
            const RouteStep& s = v.route[v.routeIdx];
            auto& list = s.isJunction ? onJctEdge_[s.edgeIndex] : onChain_[s.edgeIndex];
            if (list.empty()) (s.isJunction ? usedJctEdge_ : usedChain_).push_back(s.edgeIndex);
            list.push_back(i);
            if (!v.inCrossing) continue;
            for (auto& c : v.cross) {
                if (!c.valid) continue;
                if (c.prog - v.length >= c.path.len) { c.valid = false; continue; } // tail has left too
                if (inJct_[c.junction].empty()) usedJct_.push_back(c.junction);
                inJct_[c.junction].push_back(i);
            }
            v.inCrossing = v.cross[0].valid || v.cross[1].valid;
        }
    }

    // Early warning (--warn-ahead): drivers up to this far ahead on an
    // emergency vehicle's route are told to pull over, long before they hear
    // it. A fixed share of drivers does as told. Runs after begin().
    void warnAhead(double metres, double comply) {
        for (int i : active_) vs_[i].warned = false;
        for (int i : active_) {
            const Vehicle& v = vs_[i];
            if (!v.emergency) continue;
            double base = -v.distAlongEdge;
            for (size_t k = v.routeIdx; k < v.route.size() && base < metres; base += v.route[k].length, ++k) {
                if (v.route[k].isJunction) continue;
                for (int o : onChain_[v.route[k].edgeIndex]) {
                    double front = base + vs_[o].distAlongEdge;
                    if (front > 0 && front < metres && !vs_[o].emergency && hash01((uint32_t)vs_[o].id, 91) < comply) vs_[o].warned = true;
                }
            }
        }
    }

    // -- stage 2 ------------------------------------------------------------
    void planJunctions(double now, const LightFn& light) {
        for (int j : usedNear_) nearJct_[j].clear();
        usedNear_.clear();
        ranRed_.assign(active_.size(), 0);
        team_.run(active_.size(), [&](size_t n) { ranRed_[n] = planJunction(vs_[active_[n]], now, light); });
        for (size_t n = 0; n < active_.size(); ++n) {
            const Vehicle& v = vs_[active_[n]];
            redEntries += ranRed_[n];
            if (!v.nextJ || v.nodeDist >= NEAR_M) continue;
            int j = rg_.junctionEdges[v.route[v.nextJ].edgeIndex].junctionIdx;
            if (nearJct_[j].empty()) usedNear_.push_back(j);
            nearJct_[j].push_back(active_[n]);
        }
    }

    const std::vector<int>& junctionsWithTraffic() const { return usedNear_; }
    const std::vector<int>& approaching(int junction) const { return nearJct_[junction]; }
    // Nobody from another approach is still crossing, or committed to cross.
    bool clearOfOthers(int junction, const std::string& wayId) const {
        for (int i : inJct_[junction])
            for (auto& c : vs_[i].cross)
                if (c.valid && c.junction == junction && rg_.junctionEdges[c.edge].fromWayId != wayId) return false;
        for (int i : nearJct_[junction])
            if (vs_[i].admitted && rg_.junctionEdges[vs_[i].route[vs_[i].nextJ].edgeIndex].fromWayId != wayId) return false;
        return true;
    }

    // -- stage 3 ------------------------------------------------------------
    void admit(double now, const LightFn& light) {
        struct Cand { int vi; double rank, since; };
        std::vector<Cand> cands;
        for (int j : usedNear_) {
            cands.clear();
            for (int vi : nearJct_[j]) {
                Vehicle& v = vs_[vi];
                if (v.externallyTracked) continue;
                const JunctionEdge& je = rg_.junctionEdges[v.route[v.nextJ].edgeIndex];
                Light c = lightFor(v, je, now, light);
                double needed = v.stopDist > 0.1 ? v.speed * v.speed / (2 * v.stopDist) : (v.speed > 0.5 ? 99.0 : 0.0);
                bool mayGo = c == Light::None || c == Light::Green;
                if (c == Light::Yellow) {
                    // Too late to stop comfortably: carry on, but only if the
                    // line is reached before red. Aggressive drivers call it
                    // "too late" sooner.
                    double arrive = v.nodeDist / std::max(1.0, 0.8 * std::min(v.speed, v.junctionSpeed)) + 0.3; // allowing for the turn ahead
                    mayGo = needed > 3.6 - 2.0 * eagerness(v) && light(je, now + arrive) != Light::Red;
                }
                // Physically too late even to stop short of the crossing traffic.
                if (!mayGo && v.admitted && v.speed * v.speed / (2 * std::max(0.05, v.nodeDist - 0.2)) > 7.5) mayGo = true;
                if (!mayGo) { v.admitted = false; continue; }
                if (v.arrivalAtStopLineTime < 0 && v.stopDist < 10) v.arrivalAtStopLineTime = now;
                if (v.admitted && now - v.goAt > 6 && v.speed < 0.3) { v.admitted = false; } // let others use the junction meanwhile
                if (v.admitted) continue;
                double ready = std::max(5.0, v.speed * v.speed / (2 * v.bComfort) + v.speed * 1.2 + 3.0);
                if (v.stopDist > ready || blockedBeforeLine(vi)) continue;
                double waited = v.arrivalAtStopLineTime >= 0 ? now - v.arrivalAtStopLineTime : 0.0;
                double rank = c == Light::None ? je.priorityRank + waited / (IMPATIENCE_SEC * (0.6 + 0.8 * v.driver.calmness)) : 0.0;
                cands.push_back({vi, rank, v.arrivalAtStopLineTime >= 0 ? v.arrivalAtStopLineTime : now + v.stopDist / std::max(1.0, v.speed)});
            }
            std::sort(cands.begin(), cands.end(), [](const Cand& a, const Cand& b) {
                if (std::fabs(a.rank - b.rank) > 1e-9) return a.rank > b.rank;
                return a.since != b.since ? a.since < b.since : a.vi < b.vi;
            });
            for (auto& c : cands) {
                Vehicle& v = vs_[c.vi];
                v.act = Act::GivingWay;
                if (!roomToLeave(c.vi, now)) { v.act = Act::NoRoomAhead; continue; }
                if (!pathClear(c.vi, j, c.rank, now)) continue;
                v.admitted = true;
                v.goAt = v.speed < 0.3 ? now + v.driver.reactionSec * 0.7 : now;
            }
        }
    }

    // -- stage 4 ------------------------------------------------------------
    void drive(double now, double dt) {
        before_.resize(vs_.size());
        for (int i : active_) { const Vehicle& v = vs_[i]; before_[i] = {v.lat, v.latTarget, v.blinker, v.overtaking, v.headOn}; }
        team_.run(active_.size(), [&](size_t k) {
            int i = active_[k];
            Vehicle& v = vs_[i];
            if (v.externallyTracked) return;
            perceive(i);
            bool onRoad = !v.route[v.routeIdx].isJunction;
            if (onRoad) steer(i, now);
            v.accel = accelerate(i, now);
            if (onRoad) moveSideways(v, dt);
        });
    }

    // Moves one vehicle. Returns true once it reaches the end of its route.
    bool advance(Vehicle& v, double now, double dt) {
        v.speed = std::max(0.0, v.speed + v.accel * dt);
        double ds = v.speed * dt;
        v.distAlongEdge += ds;
        if (v.inCrossing) for (auto& c : v.cross) c.prog += ds;
        double held = v.speed < 2.0 ? (v.redAhead ? 0.4 : 1.0) : 0.0; // everyone expects to wait at a red light
        v.frustration += dt * (held > 0 ? held / (15.0 + 60.0 * v.driver.calmness) : -1.0 / 12.0);
        v.frustration = std::max(0.0, std::min(1.0, v.frustration));

        bool faceToFace = v.speed < 0.5 && v.heldBy >= 0 && vs_[v.heldBy].speed < 0.5
                          && (v.act == Act::GivingWay || v.act == Act::Following || v.act == Act::Overtaking)
                          && (v.route[v.routeIdx].isJunction || v.headOn || (v.cross[0].valid && v.act == Act::GivingWay));
        v.wedged = std::max(0.0, v.wedged + (faceToFace ? dt : -dt));

        while (v.distAlongEdge >= v.route[v.routeIdx].length) {
            if (v.routeIdx + 1 >= v.route.size()) return true;
            const RouteStep cur = v.route[v.routeIdx];
            RouteStep& nxt = v.route[v.routeIdx + 1];
            double over = v.distAlongEdge - cur.length;
            if (nxt.isJunction) {
                if (!(v.admitted && v.nextJ == v.routeIdx + 1 && now >= v.goAt)) { // not our turn: hold at the edge
                    v.distAlongEdge = cur.length; v.speed = 0; break;
                }
                if (cur.isJunction) v.lat = v.cross[0].latOut;
                enterJunction(v, v.routeIdx + 1, v.lat, v.planOut, over, now);
            } else if (cur.isJunction && v.cross[0].valid) {
                v.lat = v.latTarget = v.cross[0].latOut; v.latVel = 0;
                v.nextLaneEvalAt = now + 0.5;
            }
            v.routeIdx++;
            v.distAlongEdge = over;
        }
        return false;
    }

    // Puts a vehicle that starts inside a junction onto a proper path.
    void enterJunction(Vehicle& v, size_t step, double latIn, double latOut, double prog, double now) {
        const JunctionEdge& je = rg_.junctionEdges[v.route[step].edgeIndex];
        v.cross[1] = v.cross[0];
        Crossing& c = v.cross[0];
        v.inCrossing = true;
        c.valid = true; c.idx = step; c.junction = je.junctionIdx; c.edge = v.route[step].edgeIndex;
        c.latIn = latIn; c.latOut = latOut; c.prog = prog; c.enteredAt = now;
        c.path = buildPath(rg_, je, latIn, latOut);
        v.placedDist = -1.0;
        v.route[step].length = c.path.len;
        v.admitted = false; v.arrivalAtStopLineTime = -1;
        v.overtaking = false;
    }

    // Can a vehicle of this length appear at the start of `route`?
    bool startIsFree(const std::vector<RouteStep>& route, double lat, double width, double length) const {
        const RouteStep& s = route[0];
        if (s.isJunction) return inJct_[rg_.junctionEdges[s.edgeIndex].junctionIdx].empty();
        for (int i : onChain_[s.edgeIndex]) {
            const Vehicle& o = vs_[i];
            if (std::fabs(o.lat - lat) < (o.width + width) / 2 + 0.1 && o.distAlongEdge - o.length < SPAWN_CLEARANCE_M) return false;
        }
        int p = rg_.chainEdges[s.edgeIndex].prevChain; // nor right in front of someone arriving
        if (p >= 0) for (int i : onChain_[p]) {
            const Vehicle& o = vs_[i];
            if (rg_.chainEdges[p].lengthM - o.distAlongEdge < length + 3 + o.speed * o.speed / 5) return false;
        }
        return true;
    }

    double laneCentre(const ChainEdge& e, int lane, const Vehicle& v) const {
        double slack = std::max(0.0, (e.laneWidthM - v.width) / 2);
        return ((e.lanesPerDirection - 1) / 2.0 - lane) * e.laneWidthM + v.driver.laneBias * std::min(0.2, slack * 0.4);
    }

    // Front, rear and centre in map coordinates. The body spans the two
    // bumpers, so long vehicles cut through a turn the way real ones do.
    void place(Vehicle& v) const {
        if (v.placedDist == v.distAlongEdge && v.placedLat == v.lat && v.placedIdx == v.routeIdx && !v.externallyTracked) return; // has not moved
        v.placedDist = v.distAlongEdge; v.placedLat = v.lat; v.placedIdx = v.routeIdx;
        Pose f = pointBehindFront(v, 0), r = pointBehindFront(v, v.length);
        v.fx = f.x; v.fy = f.y; v.rx = r.x; v.ry = r.y;
        v.cx = (f.x + r.x) / 2; v.cy = (f.y + r.y) / 2;
        v.heading = std::hypot(f.x - r.x, f.y - r.y) > 0.3 ? std::atan2(f.y - r.y, f.x - r.x) : std::atan2(f.hy, f.hx);
    }

    // Diagnostics for tests: pairs of vehicles whose bodies overlap by more
    // than a scrape, and the share of vehicles on multi-lane roads that are
    // travelling beside another one.
    struct Check { int overlaps = 0; int multiLane = 0, abreast = 0; };
    Check check() const {
        Check r;
        std::unordered_map<long long, std::vector<int>> grid;
        auto key = [](double x, double y) { return (long long)std::floor(x / 20) * 1000003LL + (long long)std::floor(y / 20); };
        for (size_t i = 0; i < vs_.size(); ++i) if (vs_[i].active) grid[key(vs_[i].cx, vs_[i].cy)].push_back((int)i);
        for (size_t i = 0; i < vs_.size(); ++i) {
            const Vehicle& a = vs_[i];
            if (!a.active) continue;
            bool beside = false;
            const RouteStep& s = a.route[a.routeIdx];
            bool multi = !s.isJunction && rg_.chainEdges[s.edgeIndex].lanesPerDirection > 1;
            for (int gx = -1; gx <= 1; ++gx) for (int gy = -1; gy <= 1; ++gy) {
                auto it = grid.find(key(a.cx + gx * 20, a.cy + gy * 20));
                if (it == grid.end()) continue;
                for (int k : it->second) {
                    const Vehicle& b = vs_[k];
                    if (k == (int)i) continue;
                    if (k > (int)i && bodiesOverlap(a, b, 0.3)) r.overlaps++;
                    if (multi && std::cos(a.heading - b.heading) > 0.9) {
                        double dx = b.cx - a.cx, dy = b.cy - a.cy, c = std::cos(a.heading), n = std::sin(a.heading);
                        double lon = dx * c + dy * n, side = -dx * n + dy * c;
                        if (std::fabs(lon) < (a.length + b.length) / 2 && std::fabs(side) < 5) beside = true;
                    }
                }
            }
            if (multi) { r.multiLane++; if (beside) r.abreast++; }
        }
        return r;
    }

private:
    static constexpr double LOOK_AHEAD_M = 200.0; // how far ahead a driver prepares for a junction
    static constexpr double PLAN_M = 45.0;        // from here on they know the exact path they will take
    static constexpr double NEAR_M = 60.0;        // close enough to matter to others at the junction

    const RoadGraph& rg_;
    std::vector<Vehicle>& vs_;
    ThreadTeam& team_;
    std::vector<int> active_;   // slots with a vehicle on the road, refreshed by begin()
    std::vector<char> ranRed_;
    // What drive() changes about a vehicle that other drivers can see, as it
    // was when the stage began. Anything read about ANOTHER vehicle during
    // drive() that is listed here must come from before_.
    struct Before { double lat, latTarget; int blinker; bool overtaking, headOn; };
    std::vector<Before> before_;
    std::vector<std::vector<int>> onChain_, onJctEdge_, inJct_, nearJct_;
    std::vector<int> usedChain_, usedJctEdge_, usedJct_, usedNear_;
    // What every driver looks up about the roads ahead, packed closely:
    // ChainEdge itself is large and this is read millions of times a second.
    struct Road { double length, speed, endSpeed; int meeting /* the other direction, if a driver may cross into it */, before; };
    std::vector<Road> roads_;

    // What one driver currently sees. Distances are from their front bumper,
    // forwards positive.
    struct Seen {
        int vi;
        double front, rear;  // of the other vehicle
        double lat;          // its offset in my road's coordinates
        double speed;
        bool sameRoad;       // lat is comparable with my own candidate positions
        bool oncoming;
    };
    inline static thread_local std::vector<Seen> seen_; // one per thread, refilled for every driver

    // A vehicle already inside a junction has passed its light.
    static Light lightFor(const Vehicle& v, const JunctionEdge& je, double now, const LightFn& light) {
        return v.inCrossing && v.cross[0].valid && v.cross[0].junction == je.junctionIdx ? Light::None : light(je, now);
    }
    // How far a wedged driver has given up on normal clearance, 0..1. Grows
    // from 8 s to a minute: inching past is what ends a standoff on the road.
    static double squeeze(const Vehicle& v, bool headOn) { return std::max(0.0, std::min(1.0, (v.wedged - 6.0) / (headOn ? 20.0 : 50.0))); }
    static double eagerness(const Vehicle& v) { // aggressiveness as it is right now
        double a = v.driver.aggressiveness + 0.45 * v.frustration * (1.0 - v.driver.calmness);
        if (v.emergency) a = std::max(a, 0.85);
        return std::max(0.0, std::min(1.0, a));
    }
    struct Idm { double a, b, T, s0; };
    static Idm idmFor(const Vehicle& v) {
        double g = eagerness(v);
        return {v.aMax * (0.75 + 0.5 * g), v.bComfort * (0.75 + 0.5 * g), v.headwayT * (1.4 - 0.8 * g), v.minGap * (1.3 - 0.6 * g)};
    }
    // The braking/acceleration a leader at `gap` calls for, without the free-road term.
    static double followAccel(const Idm& m, double speed, double gap, double leaderSpeed) {
        gap = std::max(0.1, gap);
        double s = m.s0 + std::max(0.0, speed * m.T + speed * (speed - leaderSpeed) / (2 * std::sqrt(m.a * m.b)));
        return m.a * (1.0 - (s / gap) * (s / gap));
    }
    static double timeToCover(double d, double v, double a, double vmax) {
        if (d <= 0) return 0;
        if (v >= vmax) return d / std::max(0.5, vmax);
        double d1 = (vmax * vmax - v * v) / (2 * a);
        return d <= d1 ? (-v + std::sqrt(v * v + 2 * a * d)) / a : (vmax - v) / a + (d - d1) / vmax;
    }

    Pose pointBehindFront(const Vehicle& v, double back) const {
        size_t idx = v.routeIdx;
        double s = v.distAlongEdge - back;
        while (s < 0 && idx > 0) { --idx; s += v.route[idx].length; }
        const RouteStep& st = v.route[idx];
        if (v.inCrossing) for (auto& c : v.cross)
            if (c.valid && c.idx == idx && st.isJunction) return c.path.at(s);
        if (st.isJunction) return buildPath(rg_, rg_.junctionEdges[st.edgeIndex], 0, 0).at(s);
        double lat = v.lat;
        if (v.inCrossing) for (auto& c : v.cross) if (c.valid && idx < c.idx) lat = c.latIn; // still on the road before that junction
        return chainPose(rg_, rg_.chainEdges[st.edgeIndex], s, lat);
    }

    static bool bodiesOverlap(const Vehicle& a, const Vehicle& b, double tolerance) {
        double ax[2] = {std::cos(a.heading), std::sin(a.heading)}, bx[2] = {std::cos(b.heading), std::sin(b.heading)};
        double dx = b.cx - a.cx, dy = b.cy - a.cy;
        double ha[2] = {a.length / 2, a.width / 2}, hb[2] = {b.length / 2, b.width / 2};
        double axes[4][2] = {{ax[0], ax[1]}, {-ax[1], ax[0]}, {bx[0], bx[1]}, {-bx[1], bx[0]}};
        for (auto& n : axes) {
            double ra = ha[0] * std::fabs(ax[0] * n[0] + ax[1] * n[1]) + ha[1] * std::fabs(-ax[1] * n[0] + ax[0] * n[1]);
            double rb = hb[0] * std::fabs(bx[0] * n[0] + bx[1] * n[1]) + hb[1] * std::fabs(-bx[1] * n[0] + bx[0] * n[1]);
            if (std::fabs(dx * n[0] + dy * n[1]) > ra + rb - tolerance) return false;
        }
        return true;
    }

    // One driver's next junction. True if they just drove into one on red.
    bool planJunction(Vehicle& v, double now, const LightFn& light) const {
        bool ranRed = false;
        size_t before = v.nextJ;
        if (before && v.routeIdx == before && v.nextJ == before && !v.externallyTracked && v.cross[1].junction != v.cross[0].junction) {
            const JunctionEdge& je = rg_.junctionEdges[v.route[before].edgeIndex]; // just drove in: on which light?
            if (light(je, now) == Light::Red && light(je, now - 0.15) == Light::Red) ranRed = true;
        }
        v.nextJ = 0; v.nodeDist = v.stopDist = 1e9; v.redAhead = false; v.junctionSpeed = 1e9;
        double dist = v.route[v.routeIdx].length - v.distAlongEdge;
        for (size_t k = v.routeIdx + 1; k < v.route.size() && dist < LOOK_AHEAD_M; ++k) {
            if (v.route[k].isJunction) { v.nextJ = k; v.nodeDist = dist; break; }
            dist += v.route[k].length;
        }
        if (v.nextJ != before) { v.admitted = false; v.arrivalAtStopLineTime = -1; }
        if (!v.nextJ) return ranRed;
        const JunctionEdge& je = rg_.junctionEdges[v.route[v.nextJ].edgeIndex];
        v.stopDist = v.nodeDist - rg_.stopSetbackM[je.from];
        Light c = lightFor(v, je, now, light);
        v.redAhead = c == Light::Red || c == Light::Yellow;
        if (v.nodeDist < PLAN_M) {
            if (!v.admitted) v.planOut = chooseExit(v, je);
            double latIn = v.route[v.routeIdx].isJunction ? 0.0 : v.lat;
            const int edge = v.route[v.nextJ].edgeIndex;
            if (v.planEdge != edge || v.planLatIn != latIn || v.planLatOut != v.planOut) { // standing still, the path stays the same
                v.plan = buildPath(rg_, je, latIn, v.planOut);
                v.planEdge = edge; v.planLatIn = latIn; v.planLatOut = v.planOut;
            }
        }
        double ag = eagerness(v), turn = std::max(0.15, std::fabs(je.turnRad));
        double radius = (v.nodeDist < PLAN_M ? v.plan.len : std::max(4.0, je.lengthM)) / turn;
        v.junctionSpeed = std::max(2.2, std::min(rg_.junctions[je.junctionIdx].approachSpeedMps * v.driver.speedFactor,
                                                 std::sqrt((2.2 + 1.6 * ag) * radius)));
        return ranRed;
    }

    // ---- perception --------------------------------------------------------

    // Ahead, the driver takes in what falls inside their visual cone and
    // range; anything right around the car is noticed regardless. Behind,
    // they have the mirrors.
    void perceive(int vi) {
        seen_.clear();
        const Vehicle& v = vs_[vi];
        const double range = v.driver.visionRangeM, cosCone = v.driver.visionCos;
        auto visible = [&](double front, double rear, double side) {
            if (rear > range) return false;
            if (rear < 8.0) return true;
            return front / std::hypot(front, side) > cosCone;
        };
        double base = -v.distAlongEdge, myLat = v.lat;
        bool sameRoad = true;
        for (size_t k = v.routeIdx; k < v.route.size() && base < range; ++k) {
            const RouteStep& s = v.route[k];
            if (s.isJunction) {
                const Crossing* mine = nullptr;
                if (v.inCrossing) for (auto& c : v.cross) if (c.valid && c.idx == k) mine = &c;
                double in = mine ? mine->latIn : myLat, out = mine ? mine->latOut : (k == v.nextJ ? v.planOut : 0.0);
                for (int o : onJctEdge_[s.edgeIndex]) {
                    if (o == vi) continue;
                    const Vehicle& w = vs_[o];
                    double t = s.length > 0 ? std::min(1.0, w.distAlongEdge / std::max(0.1, w.route[w.routeIdx].length)) : 0.0;
                    const Crossing& c = w.cross[0];
                    double side = (c.latIn + (c.latOut - c.latIn) * t) - (in + (out - in) * t);
                    double front = base + w.distAlongEdge;
                    if (front > 0 || k > v.routeIdx) seen_.push_back({o, front, front - w.length, v.lat + side, w.speed, false, false});
                }
                if (k > v.nextJ && v.nextJ) break;
                myLat = out; sameRoad = false;
            } else {
                for (int o : onChain_[s.edgeIndex]) {
                    if (o == vi) continue;
                    const Vehicle& w = vs_[o];
                    double front = base + w.distAlongEdge, side = before_[o].lat - myLat;
                    if (!visible(front, front - w.length, side)) continue;
                    seen_.push_back({o, front, front - w.length, v.lat + side, w.speed, sameRoad, false});
                }
                const int meeting = roads_[s.edgeIndex].meeting;
                if (meeting >= 0 && sameRoad && !onChain_[meeting].empty()) {
                    const ChainEdge &e = rg_.chainEdges[s.edgeIndex], &other = rg_.chainEdges[meeting];
                    for (int o : onChain_[meeting]) { // meeting traffic
                        const Vehicle& w = vs_[o];
                        double front = base + s.length - w.distAlongEdge; // their front bumper
                        if (front < -v.length || front > range * 2) continue;
                        double lat = -(other.carriagewayCenterOffsetM + before_[o].lat) - e.carriagewayCenterOffsetM;
                        seen_.push_back({o, front, front, lat, w.speed, true, true});
                    }
                }
            }
            base += s.length;
        }
        if (v.route[v.routeIdx].isJunction) return;
        int e = roads_[v.route[v.routeIdx].edgeIndex].before;
        double back = -v.distAlongEdge;
        for (int guard = 0; e >= 0 && back > -60 && guard < 12; e = roads_[e].before, ++guard) {
            back -= roads_[e].length;
            for (int o : onChain_[e]) {
                const Vehicle& w = vs_[o];
                double front = back + w.distAlongEdge;
                if (front > -60) seen_.push_back({o, front, front - w.length, before_[o].lat, w.speed, true, false});
            }
        }
    }

    double sideGap(const Vehicle& v, const Seen& s, double lat) const { // clear space between the two bodies
        return std::fabs(s.lat - lat) - (v.width + vs_[s.vi].width) / 2;
    }
    static bool isAhead(const Seen& s, int vi) { return s.front > 1e-6 || (s.front > -1e-6 && s.vi < vi); }

    // ---- position across the road --------------------------------------------

    void steer(int vi, double now) {
        Vehicle& v = vs_[vi];
        const ChainEdge& e = rg_.chainEdges[v.route[v.routeIdx].edgeIndex];
        const double g = eagerness(v), half = e.lanesPerDirection * e.laneWidthM / 2;
        const double shoulder = isNarrow(v) ? 0.5 : 0.0;
        double latMax = std::max(0.0, half - v.width / 2 - 0.1 + shoulder), latMin = std::min(0.0, -(half - v.width / 2 - 0.1));
        auto laneOf = [&](double lat) { return std::max(0, std::min(e.lanesPerDirection - 1, (int)std::lround((e.lanesPerDirection - 1) / 2.0 - lat / e.laneWidthM))); };

        if (v.overtaking && keepOvertaking(vi, e)) return;
        // Somebody overtaking is on my side of the road: hug the kerb.
        for (auto& s : seen_) if (s.oncoming && s.front > 0 && s.front < 35 && before_[s.vi].overtaking) { v.latTarget = latMax + 0.2; return; }

        // A responding emergency vehicle coming up behind: pull over to the left.
        if (!v.emergency) for (size_t k = 0; k < seen_.size() + (v.warned ? 1 : 0); ++k) {
            if (k < seen_.size()) {
                const Seen& s = seen_[k];
                if (!s.sameRoad || s.oncoming || s.front > 0 || s.front < -60 || !vs_[s.vi].emergency) continue;
            }
            v.latTarget = std::max(0.0, half - v.width / 2 + 0.3);
            v.act = Act::MakingWay;
            return;
        }
        if (v.act == Act::MakingWay) v.act = Act::Cruising;
        if (now < v.nextLaneEvalAt) return;
        v.nextLaneEvalAt = now + 0.4 + 0.5 * hash01((uint32_t)v.id, (uint32_t)(now * 2));

        // Which lanes lead where this driver is going. They sort themselves
        // out from well before the junction, more insistently as it nears.
        int lo = 0, hi = e.lanesPerDirection - 1;
        double insist = 0;
        if (v.nextJ && hi > 0) {
            double turn = rg_.junctionEdges[v.route[v.nextJ].edgeIndex].turnRad;
            if (turn > 0.5) hi = (hi + 1) / 2 - (hi % 2 ? 1 : 0), hi = std::max(0, std::min(hi, e.lanesPerDirection - 2));
            else if (turn < -0.5) lo = e.lanesPerDirection - 1;
            int l = laneOf(v.lat), off = l < lo ? lo - l : l > hi ? l - hi : 0;
            double prepare = 30.0 + 5.0 * v.speed + 35.0 * off;
            insist = std::max(0.0, std::min(1.0, 1.4 - v.nodeDist / prepare));
        }

        double limit = std::min(v.maxSpeedMps, e.freeFlowSpeedMps * v.driver.speedFactor);
        double room = 0.15 + (0.35 - 0.2 * g) * std::min(1.0, v.speed / 8.0); // side clearance wanted when passing
        const double foresight = 8.0 - 4.0 * g;
        auto value = [&](double lat) { // the speed this position promises, minus what the driver dislikes about it
            double sp = limit, cramped = 0;
            for (auto& s : seen_) {
                if (!s.sameRoad || s.oncoming || !isAhead(s, vi) || s.rear > v.stopDist) continue;
                double c = sideGap(v, s, lat);
                if (c < 0.05) sp = std::min(sp, s.speed + std::max(0.0, s.rear - v.minGap) / foresight);
                else if (c < room && s.rear < 15) cramped = std::max(cramped, 1.5 * (room - c) / room);
            }
            int l = laneOf(lat);
            double cost = cramped + insist * 12.0 * (l < lo ? lo - l : l > hi ? l - hi : 0);
            cost += 0.25 * l * (v.length > 6 ? 2.0 : 1.0 - g);           // keep left unless there is a reason not to
            return sp - cost - 0.1 * std::fabs(lat - v.lat);
        };

        double stay = std::max(latMin, std::min(latMax, v.latTarget));
        bool free = isNarrow(v) || v.emergency;
        if (!free) stay = laneCentre(e, laneOf(stay), v);
        double best = stay, bestValue = value(stay), here = bestValue;
        auto consider = [&](double lat) {
            if (std::fabs(lat - stay) < 0.3) return;
            double val = value(lat);
            if (val > bestValue + 1e-6 && safeToMove(vi, lat)) { best = lat; bestValue = val; }
        };
        if (free) for (double lat = latMin; lat <= latMax + 1e-6; lat += 0.4) consider(lat);
        else {
            int l = laneOf(v.lat);
            if (l > 0) consider(laneCentre(e, l - 1, v));
            if (l + 1 < e.lanesPerDirection) consider(laneCentre(e, l + 1, v));
        }
        double worth = 0.3 + 1.4 * (1 - g) + 0.6 * v.driver.calmness;
        if (bestValue < here + worth) best = stay;
        if (std::fabs(best - v.latTarget) > 1.0) {
            laneChanges++;
            for (auto& s : seen_) if (s.sameRoad && !s.oncoming && isAhead(s, vi) && s.rear < 25 && sideGap(v, s, v.lat) < 0.05 && insist < 0.1) { overtakes++; break; }
        }
        v.latTarget = best;
        if (best == stay) tryOvertake(vi, e, limit, now);
    }

    // MOBIL's safety rule plus simple clearance: nobody alongside in the way,
    // and neither I nor whoever ends up behind me has to brake hard.
    bool safeToMove(int vi, double lat) const {
        const Vehicle& v = vs_[vi];
        const double g = eagerness(v), tolerated = 2.0 + 2.5 * g, side = 0.12 + 0.2 * (1 - g);
        const double lo = std::min(v.lat, lat), hi = std::max(v.lat, lat);
        for (auto& s : seen_) {
            if (!s.sameRoad) continue;
            const Vehicle& o = vs_[s.vi];
            double reach = (v.width + o.width) / 2 + side;
            if (s.oncoming) {
                if (std::fabs(s.lat - lat) < reach && s.front < 60) return false;
                continue;
            }
            if (s.lat < lo - reach || s.lat > hi + reach) continue;           // not in the strip I sweep
            bool inTarget = std::fabs(s.lat - lat) < reach, inMine = sideGap(v, s, v.lat) < 0.05;
            if (s.rear < 0 && s.front > -v.length) { if (!inMine) return false; continue; } // alongside
            if (!inTarget) continue;
            if (s.front > 0) {
                if (s.rear < 0.5 || followAccel(idmFor(v), v.speed, s.rear, s.speed) < -tolerated) return false;
            } else if (!inMine) {
                double gap = -v.length - s.front;
                if (gap < 0.5 || followAccel(idmFor(o), s.speed, gap, v.speed) < -tolerated) return false;
            }
        }
        return true;
    }

    // Distance to the nearest oncoming vehicle, and its speed.
    double oncomingGap(const Vehicle& v, double& theirSpeed) const {
        double best = 1e9; theirSpeed = 0;
        for (auto& s : seen_) if (s.oncoming && s.front > -v.length && s.front < best) { best = s.front; theirSpeed = s.speed; }
        return best;
    }

    // Out onto the oncoming side of a minor road, past a slow vehicle.
    void tryOvertake(int vi, const ChainEdge& e, double limit, double now) {
        Vehicle& v = vs_[vi];
        if (!e.crossable || e.reverse < 0 || v.overtaking) return;
        const double g = eagerness(v);
        std::vector<const Seen*> lane;
        for (auto& s : seen_) {
            if (!s.sameRoad || s.oncoming) continue;
            if (s.front <= 0) { // somebody is already coming past me
                if (before_[s.vi].overtaking && s.front > -30) return;
                continue;
            }
            if (sideGap(v, s, v.lat) < 0.1) lane.push_back(&s);
        }
        if (lane.empty()) return;
        std::sort(lane.begin(), lane.end(), [](const Seen* a, const Seen* b) { return a->rear < b->rear; });
        const Seen& lead = *lane[0];
        double passSpeed = std::min(v.maxSpeedMps, limit * (1.05 + 0.15 * g));
        double gain = passSpeed - lead.speed;
        if (lead.rear > 8 + 1.5 * v.speed || gain < 2.0 + 4.0 * (1 - g) || before_[lead.vi].overtaking) return;
        // Find a gap to come back into: past one vehicle, at most three.
        double slot = v.length + 3 + 3 * (1 - g), past = -1;
        double lat = v.lat;
        for (size_t k = 0; k < lane.size() && k < 3; ++k) {
            lat = std::min(lat, lane[k]->lat - (vs_[lane[k]->vi].width + v.width) / 2 - (0.3 + 0.2 * (1 - g)));
            double next = k + 1 < lane.size() ? lane[k + 1]->rear : 1e9;
            if (next - lane[k]->front > slot) { past = lane[k]->front; break; }
        }
        if (past < 0) return;
        if (e.carriagewayCenterOffsetM + lat < -(e.lanes * e.laneWidthM / 2) + v.width / 2) return; // would leave the road
        double ground = past + v.length + 3;
        double t = ground / gain + 0.5 * std::max(0.0, passSpeed - v.speed) / v.aMax + 1.0;
        double need = lead.speed * t + ground;
        if (v.nodeDist < need * 1.2 + 30) return;
        double theirs, gap = oncomingGap(v, theirs), sight = 2.0 * v.driver.visionRangeM;
        double clear = need + (theirs > 0 ? theirs : e.freeFlowSpeedMps * 0.6) * t + 8 + 25 * (1 - g);
        if (std::min(gap, sight) < (gap < sight ? clear : need * 1.3)) return;
        v.overtaking = true; v.overtakeVi = lead.vi; v.latTarget = lat;
        v.nextLaneEvalAt = now;
        overtakes++; oncomingOvertakes++;
    }

    bool keepOvertaking(int vi, const ChainEdge& e) {
        Vehicle& v = vs_[vi];
        double home = laneCentre(e, e.lanesPerDirection - 1, v);
        double theirs, gap = oncomingGap(v, theirs);
        bool danger = gap / std::max(1.0, v.speed + theirs) < 3.5 || v.nodeDist < 25 + 2 * v.speed || !e.crossable;
        bool passed = true;
        for (auto& s : seen_) if (s.vi == v.overtakeVi) passed = s.front < -v.length - 0.5;
        if ((passed || danger) && safeToMove(vi, home)) {
            v.overtaking = false; v.latTarget = home;
            return false;
        }
        v.act = Act::Overtaking;
        return true;
    }

    void moveSideways(Vehicle& v, double dt) {
        const double g = eagerness(v);
        double grip = isNarrow(v) ? 0.5 : v.length > 6 ? 0.2 : 0.3;             // a vehicle only moves sideways by moving forwards
        double top = std::min((isNarrow(v) ? 1.3 : 0.8) + 0.9 * g, grip * v.speed);
        if (v.speed < 0.3 && v.stoppedDurationSec > 4 && std::fabs(v.latTarget - v.lat) > 0.8) top = 0.3; // shuffle back and forth to get unstuck
        double want = std::max(-top, std::min(top, (v.latTarget - v.lat) * 1.3));
        for (auto& s : seen_) {
            if (!s.sameRoad || s.rear > 0.5 || s.front < -v.length - 0.5 || s.oncoming) continue;
            if (want * (s.lat - v.lat) > 0 && sideGap(v, s, v.lat) < 0.15) want = 0; // would scrape the vehicle beside me
        }
        v.latVel += std::max(-3.0 * dt, std::min(3.0 * dt, want - v.latVel));
        if (want == 0) v.latVel = 0;
        v.lat += v.latVel * dt;
        double left = v.latTarget - v.lat;
        v.blinker = std::fabs(left) > 0.8 ? (left > 0 ? 1 : -1) : 0;
    }

    // ---- speed ---------------------------------------------------------------

    double accelerate(int vi, double now) {
        Vehicle& v = vs_[vi];
        const Idm m = idmFor(v);
        const double g = eagerness(v);
        const RouteStep& cur = v.route[v.routeIdx];
        const bool inJunction = cur.isJunction;
        Act act = Act::Cruising;

        // Speed the driver would like, given limits, bends and turns ahead.
        auto limitOf = [&](const RouteStep& s) {
            if (s.isJunction) return 1e9;
            return roads_[s.edgeIndex].speed * v.driver.speedFactor * (v.emergency ? 1.3 : 1.0);
        };
        double want = v.maxSpeedMps;
        if (inJunction) {
            const Crossing& c = v.cross[0];
            const JunctionEdge& je = rg_.junctionEdges[cur.edgeIndex];
            double radius = c.path.len / std::max(0.15, std::fabs(je.turnRad));
            want = std::min({want, rg_.junctions[je.junctionIdx].approachSpeedMps * v.driver.speedFactor, std::sqrt((2.2 + 1.6 * g) * radius)});
            want = std::max(want, 2.2);
        } else want = std::min(want, limitOf(cur));
        auto slowFor = [&](double speed, double dist) { want = std::min(want, std::sqrt(speed * speed + 2 * 0.8 * m.b * std::max(0.0, dist))); };
        double dist = cur.length - v.distAlongEdge;
        for (size_t k = v.routeIdx; k + 1 < v.route.size() && dist < 80; ++k) {
            if (!v.route[k].isJunction) slowFor(roads_[v.route[k].edgeIndex].endSpeed, dist);
            if (!v.route[k + 1].isJunction) slowFor(limitOf(v.route[k + 1]), dist);
            dist += v.route[k + 1].length;
        }
        if (v.nextJ) slowFor(v.junctionSpeed, v.nodeDist);
        if (v.act == Act::MakingWay) { want = std::min(want, 4.0); act = Act::MakingWay; }
        if (v.overtaking) { want *= 1.1; act = Act::Overtaking; }
        else if (v.blinker) act = Act::ChangingLane;

        double acc = 1e9;
        v.headOn = false;
        int other = -1;
        auto obey = [&](double a, Act why) { if (a < acc) { acc = a; if (why == Act::Following) v.heldBy = other; if (a < 0.5 * m.a && act != Act::MakingWay) act = why; } };

        for (auto& s : seen_) {
            const Vehicle& o = vs_[s.vi];
            const Before& was = before_[s.vi];
            other = s.vi;
            double side = sideGap(v, s, v.lat);
            if (s.oncoming) {
                if (side < -0.1 - 2.5 * std::max(squeeze(v, v.headOn), squeeze(o, was.headOn)) && s.front > 0 && (v.overtaking || was.overtaking || side < -0.6)) {
                    if (s.front < 8) v.headOn = true;
                    obey(followAccel(m, v.speed, s.front - 1.0, -s.speed), Act::Following);
                }
                continue;
            }
            if (!isAhead(s, vi)) continue;
            if (side < 0.0) {
                if (s.rear > -0.3 || s.front > 0.5) obey(followAccel(m, v.speed, s.rear, s.speed), Act::Following);
                continue;
            }
            if (!s.sameRoad) continue;
            if (std::fabs(s.lat - v.latTarget) < (v.width + o.width) / 2 && v.blinker) { // the place I am moving into
                if (s.rear > 0) obey(followAccel(m, v.speed, s.rear, s.speed), Act::ChangingLane);
                else want = std::min(want, std::max(1.0, s.speed - 1.5));                // beside me: drop back and slot in behind
                continue;
            }
            if (side < 0.6 && s.rear < 2 + v.speed)                                       // squeezing past: not at full speed
                want = std::min(want, std::max(s.speed, 0.0) + 2.0 + (8.0 + 8.0 * g) * side);
            if (was.overtaking && s.front > 0 && s.front < o.length + 8 && o.speed < 6 && !(v.admitted && v.nodeDist < 8))         // caught out beside me: leave a gap
                obey(std::max(-2.0, followAccel(m, v.speed, s.rear, s.speed)), Act::Following);
            if (was.blinker && s.rear > 0 && s.rear < 30 && v.driver.calmness > 0.4 && std::fabs(was.latTarget - v.lat) < (v.width + o.width) / 2)
                obey(std::max(-1.5, followAccel(m, v.speed, s.rear, s.speed)), Act::Following); // let them in
        }
        if (v.overtaking) { // wants to come back but cannot yet, and time is running out: drop back
            double theirs, gap = oncomingGap(v, theirs);
            if (gap / std::max(1.0, v.speed + theirs) < 3.5 || v.nodeDist < 25 + 2 * v.speed)
                for (auto& s : seen_) if (s.vi == v.overtakeVi && s.front > 0) want = std::min(want, std::max(0.0, s.speed - 2.5));
        }

        if (v.nextJ && !(v.admitted && now >= v.goAt)) {
            Act why = v.redAhead ? Act::RedLight : v.act == Act::NoRoomAhead ? Act::NoRoomAhead : Act::GivingWay;
            double stop = followAccel({m.a, m.b, m.T * 0.4, 0.4}, v.speed, v.stopDist, 0);
            // Nobody brakes early for a junction they may simply roll through.
            if (v.redAhead || v.stopDist < v.speed * v.speed / (2 * m.b) + v.speed * 0.5 + 1.0) obey(stop, why);
        }
        avoidInJunction(vi, m, now, obey);
        if (inJunction && act == Act::Cruising) act = Act::Crossing;

        double freeRoad = v.speed <= want ? m.a * (1 - std::pow(v.speed / std::max(0.1, want), 4.0))
                                          : -m.b * std::min(1.0, (v.speed - want) / 1.5);
        acc = std::min(acc, freeRoad);
        v.act = act;
        return std::max(-8.0, std::min(m.a, acc));
    }

    // Inside or entering a junction: stop for any body lying across my path.
    template <class Obey> void avoidInJunction(int vi, const Idm& m, double now, Obey&& obey) {
        Vehicle& v = vs_[vi];
        auto scan = [&](int junction, int edge, const JPath& path, double prog, double enteredAt) {
            for (int o : inJct_[junction]) {
                if (o == vi) continue;
                const Vehicle& w = vs_[o];
                if (w.cross[0].edge == edge && w.cross[0].junction == junction) continue; // same turn: handled as following
                double gap = bodyOnPath(v, path, prog, w);
                if (gap > 12) continue;
                v.heldBy = o;
                // Two vehicles each waiting for the other: whoever entered first edges past.
                double theirEntry = w.cross[0].junction == junction ? w.cross[0].enteredAt : w.cross[1].enteredAt;
                if (v.stoppedDurationSec > 3 && w.speed < 0.3 && (enteredAt < theirEntry || (enteredAt == theirEntry && vi < o)) && blocks(o, vi, junction)) continue;
                obey(followAccel({m.a, m.b, m.T * 0.5, 0.6}, v.speed, gap, 0.7 * w.speed * std::max(0.0, std::cos(w.heading - v.heading))), Act::GivingWay);
            }
        };
        if (v.inCrossing) for (auto& c : v.cross) if (c.valid && c.prog < c.path.len) scan(c.junction, c.edge, c.path, c.prog, c.enteredAt);
        if (v.nextJ && v.admitted && v.nodeDist < 15)
            scan(rg_.junctionEdges[v.route[v.nextJ].edgeIndex].junctionIdx, v.route[v.nextJ].edgeIndex, v.plan, -v.nodeDist, now);
    }
    bool blocks(int vi, int other, int junction) const { // is `other`'s body across vi's remaining path?
        for (auto& c : vs_[vi].cross)
            if (c.valid && c.junction == junction) return bodyOnPath(vs_[vi], before_[vi].headOn, c.path, c.prog, vs_[other]) < 12;
        return false;
    }
    // Free distance along my path before another vehicle's body, 1e9 if clear.
    // Only counts what is ahead of me: somebody whose front is behind mine on
    // a shared stretch is following me, not blocking me.
    double bodyOnPath(const Vehicle& v, const JPath& path, double prog, const Vehicle& w) const { return bodyOnPath(v, v.headOn, path, prog, w); }
    double bodyOnPath(const Vehicle& v, bool headOn, const JPath& path, double prog, const Vehicle& w) const {
        // Stuck against somebody standing still, drivers inch past with less
        // and less clearance instead of waiting for ever.
        double reach = (v.width + w.width) / 2 * (1.0 - (w.speed < 1.0 ? squeeze(v, headOn) : 0.0)), best = 1e9;
        if (std::min(w.fx, w.rx) - path.x1 > reach + 0.001 || path.x0 - std::max(w.fx, w.rx) > reach + 0.001
            || std::min(w.fy, w.ry) - path.y1 > reach + 0.001 || path.y0 - std::max(w.fy, w.ry) > reach + 0.001) return best;
        for (int q = 0; q <= 4; ++q) {
            double px = w.fx + (w.rx - w.fx) * q / 4.0, py = w.fy + (w.ry - w.fy) * q / 4.0;
            for (int i = 0; i < JPath::N; ++i) {
                double ahead = path.s[i] - prog;
                if (ahead < 0.3 || ahead >= best) continue;
                double dx = px - path.x[i], dy = py - path.y[i];
                if (dx * dx + dy * dy < reach * reach) best = ahead;
            }
        }
        if (best > 1e8) return best;
        double hx = std::cos(v.heading), hy = std::sin(v.heading);
        double lead = (w.fx - v.fx) * hx + (w.fy - v.fy) * hy;
        if (lead < 0 && std::cos(w.heading - v.heading) > 0.5) return 1e9;
        return std::max(0.1, best - 0.8);
    }

    // ---- junctions -------------------------------------------------------------

    bool blockedBeforeLine(int vi) const {
        const Vehicle& v = vs_[vi];
        double base = -v.distAlongEdge;
        for (size_t k = v.routeIdx; k < v.nextJ; ++k) {
            const RouteStep& s = v.route[k];
            if (!s.isJunction) for (int o : onChain_[s.edgeIndex]) {
                if (o == vi) continue;
                const Vehicle& w = vs_[o];
                double front = base + w.distAlongEdge;
                if (front <= 0 || front - w.length > v.stopDist || std::fabs(w.lat - v.lat) > (v.width + w.width) / 2) continue;
                if (!(w.admitted && w.nextJ)) return true;
            }
            base += s.length;
        }
        return false;
    }

    // Where across the exit road to come out: turning vehicles take the near
    // lane, straight ones keep their line, and anyone prefers a lane with room.
    double chooseExit(const Vehicle& v, const JunctionEdge& je) const {
        if (je.outEdge < 0) return 0;
        const ChainEdge& out = rg_.chainEdges[je.outEdge];
        int n = out.lanesPerDirection;
        double in = je.inEdge >= 0 ? rg_.chainEdges[je.inEdge].carriagewayCenterOffsetM : 0;
        double ax = rg_.nodeX[je.from] - je.arrDirY * (in + v.lat), ay = rg_.nodeY[je.from] + je.arrDirX * (in + v.lat);
        double line = (ax - rg_.nodeX[je.to]) * -je.depDirY + (ay - rg_.nodeY[je.to]) * je.depDirX - out.carriagewayCenterOffsetM;
        double half = n * out.laneWidthM / 2 - v.width / 2 - 0.1;
        if (je.turnRad > 0.5) line = half; else if (je.turnRad < -0.5) line = -half;
        if (isNarrow(v)) return half > 0 ? std::max(-half, std::min(half, line + v.driver.laneBias * 0.4)) : 0.0;
        double best = 0, bestCost = 1e9;
        for (int l = 0; l < n; ++l) {
            double lat = laneCentre(out, l, v), cost = std::fabs(lat - line);
            for (int o : onChain_[je.outEdge]) {
                const Vehicle& w = vs_[o];
                double tail = w.distAlongEdge - w.length + 2 * w.speed;
                if (std::fabs(w.lat - lat) < (v.width + w.width) / 2 && tail < v.length + 6) { cost += 4; break; }
            }
            if (cost < bestCost) { bestCost = cost; best = lat; }
        }
        return best;
    }

    // Two junctions so close together that I would wait for the second with my
    // tail still in the first. If somebody is coming the other way through that
    // short link we would block each other for good, so wait for them.
    bool linkTaken(int vi) {
        Vehicle& v = vs_[vi];
        size_t k = v.nextJ + 1;
        double link = 0;
        while (k < v.route.size() && !v.route[k].isJunction) link += v.route[k++].length;
        if (k >= v.route.size() || k == v.nextJ + 1) return false;
        const JunctionEdge& next = rg_.junctionEdges[v.route[k].edgeIndex];
        if (link - rg_.stopSetbackM[next.from] > v.length + 1.0) return false;
        auto taken = [&](int o) { if (o != vi && vs_[o].speed < 6.0) { v.heldBy = o; return true; } return false; };
        int back = -1; // the edge others use to come towards me, where they leave the far junction
        for (size_t i = v.nextJ + 1; i < k; ++i) {
            back = rg_.chainEdges[v.route[i].edgeIndex].reverse;
            if (back < 0) return false;
            for (int o : onChain_[back]) if (taken(o)) return true;
        }
        for (int o : inJct_[next.junctionIdx])
            for (auto& c : vs_[o].cross) if (c.valid && c.junction == next.junctionIdx && rg_.junctionEdges[c.edge].outEdge == back && taken(o)) return true;
        for (int o : nearJct_[next.junctionIdx])
            if (vs_[o].admitted && rg_.junctionEdges[vs_[o].route[vs_[o].nextJ].edgeIndex].outEdge == back) { v.heldBy = o; return true; }
        return false;
    }

    // "Do not enter unless your exit is clear."
    bool roomToLeave(int vi, double now) {
        Vehicle& v = vs_[vi];
        const double need = v.length + 1.5;
        const int out = rg_.junctionEdges[v.route[v.nextJ].edgeIndex].outEdge;
        // Courtesy has limits: after a minute, a small opening will do.
        const bool fedUp = v.arrivalAtStopLineTime >= 0 && now - v.arrivalAtStopLineTime > 60;
        if (!fedUp && linkTaken(vi)) return false;
        double base = 0, free = 1e9;
        for (size_t k = v.nextJ + 1; k < v.route.size() && base < 40 && free > 1e8; ++k) {
            const RouteStep& s = v.route[k];
            for (int o : s.isJunction ? onJctEdge_[s.edgeIndex] : onChain_[s.edgeIndex]) {
                const Vehicle& w = vs_[o];
                if (o == vi || w.speed > 4.0 || (!s.isJunction && std::fabs(w.lat - v.planOut) > (v.width + w.width) / 2)) continue;
                double tail = base + w.distAlongEdge - w.length + w.speed * 2.0;
                if (tail < free) { free = tail; v.heldBy = o; }
            }
            base += s.length;
        }
        // If the next junction is close, the stretch up to it only stores so
        // many vehicles. Count everyone who may still have to stop on it, or
        // the queue would end up standing in this junction.
        double store = 0, queued = 0;
        size_t k = v.nextJ + 1;
        for (; k < v.route.size() && !v.route[k].isJunction && store < 70; ++k) {
            store += v.route[k].length;
            for (int o : onChain_[v.route[k].edgeIndex]) {
                const Vehicle& w = vs_[o];
                if (o == vi || std::fabs(w.lat - v.planOut) > (v.width + w.width) / 2 || (w.admitted && w.speed > 2)) continue;
                queued += w.length + 1.5;
                if (free > 1e8) v.heldBy = o;
            }
        }
        if (store < 70 && k < v.route.size() && k > v.nextJ + 1) {
            store -= rg_.stopSetbackM[rg_.junctionEdges[v.route[k].edgeIndex].from];
            free = std::min(free, store < need ? (queued > 0 && !fedUp ? 0.0 : need) : store - queued);
        }
        if (free > 1e8) return true;
        // Those ahead of me into the same exit lane need room first.
        int j = rg_.junctionEdges[v.route[v.nextJ].edgeIndex].junctionIdx;
        auto takes = [&](const Vehicle& w, int edge, double lat) {
            if (rg_.junctionEdges[edge].outEdge == out && std::fabs(lat - v.planOut) < (v.width + w.width) / 2) free -= w.length + 1.5;
        };
        for (int o : inJct_[j]) if (o != vi)
            for (auto& c : vs_[o].cross) if (c.valid && c.junction == j && c.prog < c.path.len) takes(vs_[o], c.edge, c.latOut);
        for (int o : nearJct_[j]) if (o != vi && vs_[o].admitted) takes(vs_[o], vs_[o].route[vs_[o].nextJ].edgeIndex, vs_[o].planOut);
        return free >= need;
    }

    // The stretch of each path where two vehicles would touch.
    struct Overlap { bool any = false; double a0 = 1e9, a1 = -1, b0 = 1e9, b1 = -1; };
    static Overlap overlap(const JPath& A, const JPath& B, double reach) {
        Overlap r;
        double limit = reach + A.len + B.len;
        if (std::fabs(A.x[0] - B.x[0]) > limit || std::fabs(A.y[0] - B.y[0]) > limit) return r;
        const double apart = reach + 0.001; // the curves' boxes are further apart than that: they cannot touch
        if (A.x0 - B.x1 > apart || B.x0 - A.x1 > apart || A.y0 - B.y1 > apart || B.y0 - A.y1 > apart) return r;
        for (int i = 0; i < JPath::N; ++i)
            for (int k = 0; k + 1 < JPath::N; ++k) {
                double ex = B.x[k + 1] - B.x[k], ey = B.y[k + 1] - B.y[k], l2 = std::max(1e-9, ex * ex + ey * ey);
                double t = std::max(0.0, std::min(1.0, ((A.x[i] - B.x[k]) * ex + (A.y[i] - B.y[k]) * ey) / l2));
                double dx = A.x[i] - B.x[k] - ex * t, dy = A.y[i] - B.y[k] - ey * t;
                if (dx * dx + dy * dy > reach * reach) continue;
                double sb = B.s[k] + (B.s[k + 1] - B.s[k]) * t;
                r.any = true;
                r.a0 = std::min(r.a0, A.s[i]); r.a1 = std::max(r.a1, A.s[i]);
                r.b0 = std::min(r.b0, sb); r.b1 = std::max(r.b1, sb);
            }
        return r;
    }

    // May I cross now, given everybody inside, committed, or entitled to go first?
    bool pathClear(int vi, int junction, double rank, double now) {
        Vehicle& v = vs_[vi];
        const double g = eagerness(v), accel = v.aMax * 0.7;
        const double waited = v.arrivalAtStopLineTime >= 0 ? now - v.arrivalAtStopLineTime : 0;
        const double patience = 12.0 + 25.0 * v.driver.calmness;
        const double margin = 0.3 + 0.9 * (1 - g);
        double start = v.speed < 0.3 ? v.driver.reactionSec * 0.7 : 0;
        auto myTime = [&](double s) { return start + timeToCover(v.nodeDist + s, v.speed, accel, v.junctionSpeed); };
        const JunctionEdge& mine = rg_.junctionEdges[v.route[v.nextJ].edgeIndex];

        auto conflicts = [&](const Vehicle& w, const JunctionEdge& je, const JPath& path, double prog, double speed, double extraMargin) {
            Overlap c = overlap(v.plan, path, (v.width + w.width) / 2 + 0.25);
            if (!c.any) return false;
            if (je.from == mine.from && c.a0 < 1.0 && c.b0 < 1.0) return false; // same approach, one behind the other
            bool merge = je.outEdge == mine.outEdge && c.a1 > v.plan.len - 1.0 && c.b1 > path.len - 1.0;
            double gone = (merge ? c.b0 : c.b1) + w.length - prog;
            if (gone <= 0) return false;
            double a = std::max(0.8, w.aMax * 0.7), top = std::max(2.5, speed);
            double theyClear = timeToCover(gone, w.speed, a, top), theyArrive = timeToCover(c.b0 - prog, w.speed, a, top);
            if (myTime(c.a0) > theyClear + margin * 0.5 + extraMargin) return false;                 // I pass behind them
            return !(myTime(c.a1 + v.length) + margin + extraMargin < theyArrive);                   // or well in front
        };

        for (int o : inJct_[junction]) {
            if (o == vi) continue;
            const Vehicle& w = vs_[o];
            v.heldBy = o;
            if (w.speed < 1.0 && bodyOnPath(v, v.plan, -v.nodeDist, w) < 1e8) return false;
            for (auto& c : w.cross) {
                if (!c.valid || c.junction != junction) continue;
                if (w.speed < 0.3 && w.stoppedDurationSec > 2) continue; // standing still and not in my way
                if (conflicts(w, rg_.junctionEdges[c.edge], c.path, c.prog, w.speed, 0)) return false;
            }
        }
        for (int o : nearJct_[junction]) {
            if (o == vi) continue;
            const Vehicle& w = vs_[o];
            v.heldBy = o;
            const JunctionEdge& je = rg_.junctionEdges[w.route[w.nextJ].edgeIndex];
            if (w.nodeDist >= PLAN_M || w.externallyTracked) continue;
            if (w.admitted) {
                if (conflicts(w, je, w.plan, -w.nodeDist, w.junctionSpeed, 0)) return false;
            } else if (!w.redAhead && je.priorityRank > rank + 0.5 && w.speed > 2.5 && w.nextJ) {
                // Traffic on the bigger road has not slowed down: give way,
                // less and less patiently the longer the wait.
                double gap = (1.0 + 1.5 * (1 - g)) * std::max(0.0, 1 - waited / patience);
                if (conflicts(w, je, w.plan, -w.nodeDist, w.speed, gap)) return false;
            }
        }
        return true;
    }
};
