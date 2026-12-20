#pragma once

// SignalMode::Planner - FEAR-NCO with the study's full joint planner
// (planner.hpp) on the whole map. Every 5 s it looks at all emergency vehicles
// (EVs) on the road together and settles, for their whole way and not only for
// the next light as SignalMode::Nco does,
//   - which route each takes, out of up to 4 fast ones;
//   - who passes each contested light first;
//   - how early each light turns green for them.
// The green other approaches were due and lost to an EV is written down and
// given back later, and drivers are advised to keep off the roads the plan
// needs within two minutes. Between EVs the lights follow the queues, as in
// Density mode.
//
// Differences from the study's grid (testsuite/research/fear_nco/README.md):
// one approach is green at a time, the rule FEAR's signals follow, and roads
// have the speeds, lanes and lengths of the map.

#include <algorithm>
#include <chrono>
#include <cmath>
#include <map>
#include <numeric>
#include <set>
#include <string>
#include <unordered_map>
#include <utility>
#include <vector>

#include "live_routes.hpp"
#include "nco.hpp"
#include "planner.hpp"
#include "road_graph.hpp"
#include "vehicles.hpp"
#include "worker_pool.hpp"

class PlannerMode {
public:
    static constexpr double EVERY = 5.0;      // s between plans
    static constexpr double TAIL_M = 200.0;   // the stretch before a light that counts as its queue (the study's road length)
    static constexpr double AHEAD = 300.0;    // s: orders at lights needed later than this are left for later plans
    static constexpr double KEEP_FREE = 120.0;// s: roads needed within this are kept from filling up
    static constexpr double FILL = 0.15;      // share of a road's room in use above which drivers are advised to avoid it
    static constexpr double LEDGER = 0.5;     // weight of owed green when the next approach is chosen
    static constexpr double CAR_M = 7.5;      // room a vehicle takes
    static constexpr double SIREN = 1.3;      // how much faster than others an EV drives (TrafficModel's desired speed)
    static constexpr int ROUTES = 4;

    long long plans = 0, newRoutes = 0, ordersSettled = 0;
    double planMs = 0, worstMs = 0, errorSum = 0; // errorSum, arrivals: how long EVs took against what was first predicted
    long long arrivals = 0;

    explicit PlannerMode(const RoadGraph& rg) : rg_(rg), of_(rg.junctions.size()) {
        std::vector<std::vector<int>> into(rg.nodeId.size()); // junction edges by the node they lead to
        for (size_t i = 0; i < rg.junctionEdges.size(); ++i) into[rg.junctionEdges[i].to].push_back((int)i);
        std::vector<std::vector<int>> chainInto(rg.nodeId.size());
        for (size_t i = 0; i < rg.chainEdges.size(); ++i) chainInto[rg.chainEdges[i].to].push_back((int)i);
        for (size_t j = 0; j < rg.junctions.size(); ++j) {
            if (!rg.junctions[j].signal.present) continue;
            for (int k : rg.junctions[j].edgeIndices) {
                const JunctionEdge& je = rg.junctionEdges[k];
                if (je.inEdge < 0 || approachOf((int)j, je.fromWayId) >= 0) continue;
                Approach a;
                a.way = je.fromWayId;
                double metres = 0;
                // Back along the road, straight on over junctions without a light.
                for (int e = je.inEdge; e >= 0 && metres < TAIL_M && a.pieces.size() < 100;) {
                    a.pieces.push_back(e);
                    metres += rg.chainEdges[e].lengthM;
                    const int at = rg.chainEdges[e].from;
                    int back = -1; double straight = 0.5; // rad
                    for (int c : chainInto[at]) if (c != rg.chainEdges[e].reverse && rg.chainEdges[c].wayId == rg.chainEdges[e].wayId) back = c;
                    if (back < 0)
                        for (int x : into[at]) {
                            const JunctionEdge& over = rg.junctionEdges[x];
                            if (rg.junctions[over.junctionIdx].signal.present || over.inEdge < 0 || over.movement == "uturn") continue;
                            if (std::fabs(over.turnRad) < straight) { straight = std::fabs(over.turnRad); back = over.inEdge; }
                        }
                    e = back;
                }
                of_[j].push_back((int)approaches_.size());
                approaches_.push_back(std::move(a));
            }
        }
        traffic_.resize(approaches_.size());
        waitingAt_.assign(rg.junctions.size(), 0.0);
        planner_.horizon = AHEAD;
    }

    // ---- every plan ----

    // Plans for every EV on the road and puts those with a better route on it.
    // Call between ticks, with `pool` idle. `wanted` (nco.hpp) gets the roads to keep free.
    void plan(std::vector<Vehicle>& vehicles, const std::vector<int>& onEdge, LiveRouter& router, WorkerPool& pool, NcoController& advice, double now) {
        const auto began = std::chrono::steady_clock::now();
        look(onEdge);
        calls_.clear();
        std::vector<Unit> units;
        for (size_t slot = 0; slot < vehicles.size(); ++slot) {
            const Vehicle& v = vehicles[slot];
            if (v.active && v.emergency && !v.externallyTracked && isEmergencyCapable(v.vehicleType) && v.routeIdx < v.route.size()) units.push_back({slot});
        }
        for (auto it = known_.begin(); it != known_.end();) it = it->second.seen + 2 * EVERY < now ? known_.erase(it) : std::next(it);
        advice.wanted.assign(rg_.chainEdges.size(), 0);
        advice.spare.clear();
        advice.group.assign(rg_.chainEdges.size(), -1);
        if (units.empty()) return;

        updateSpeeds(onEdge);
        router.price(LiveRouter::Prices::Emergency, speed_, pool);
        prices_ = router.prices(LiveRouter::Prices::Emergency);
        for (size_t i = 0; i < approaches_.size(); ++i) // the queue before a light costs time as well
            prices_[approaches_[i].pieces[0]] += count_[i] / rate(approaches_[i].pieces[0]) + 2.0;
        pool.start(units.size(), [&](size_t i) { prepare(units[i], vehicles, onEdge, router); });
        pool.wait();

        // EVs whose possible routes share no light can't get in each other's way: each group is planned by itself.
        std::vector<int> group(units.size());
        std::iota(group.begin(), group.end(), 0);
        auto root = [&](int i) { while (group[i] != i) i = group[i] = group[group[i]]; return i; };
        std::unordered_map<int, int> firstAt;
        for (size_t i = 0; i < units.size(); ++i)
            for (const auto& r : units[i].ev.routes)
                for (const auto& l : r.links) {
                    auto [it, fresh] = firstAt.emplace(l.light, (int)i);
                    if (!fresh) group[root((int)i)] = root(it->second);
                }
        std::map<int, std::vector<size_t>> groups;
        for (size_t i = 0; i < units.size(); ++i) groups[root((int)i)].push_back(i);

        for (auto& [_, members] : groups) {
            std::vector<joint::EV> evs;
            for (size_t i : members) evs.push_back(units[i].ev);
            joint::Plan p = planner_.plan(now, evs, traffic_, waitingAt_);
            ordersSettled += (long long)p.before.size();
            for (size_t m = 0; m < members.size(); ++m) {
                Unit& u = units[members[m]];
                Vehicle& v = vehicles[u.slot];
                Known& k = known_[v.id];
                k.seen = now; k.lead = evs[m].lead;
                if (k.phase != v.emergencyPhase) { k.phase = v.emergencyPhase; k.from = now; k.predicted = p.finish[m]; }
                const Choice& c = u.choices[evs[m].route];
                if (evs[m].route > 0) {
                    v.takeRoute(c.steps);
                    newRoutes++;
                }
                for (size_t i = 0; i < p.visits[m].size(); ++i) {
                    const joint::Visit& visit = p.visits[m][i];
                    calls_.push_back({u.slot, v.id, v.routeIdx + 1 + c.at[i], c.steps[c.at[i]].edgeIndex, visit.light, visit.start, visit.arrive,
                                      i == 0 ? c.route.links[0].cars / c.route.links[0].rate : 0.0});
                    if (visit.arrive < now + KEEP_FREE) keepFree(c, i, onEdge, advice);
                }
            }
        }
        plans++;
        const double ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - began).count();
        planMs += ms;
        worstMs = std::max(worstMs, ms);
    }

    // ---- every tick ----

    // Who gets which light now: calls hold(vehicle, junction edge) for each. `met` as in nco.hpp.
    template <typename Hold>
    void greens(const std::vector<Vehicle>& vehicles, const RedlightController& lights, std::set<std::tuple<int, int, int>>& met, double now, Hold hold) {
        due_.clear();
        for (size_t slot = 0; slot < vehicles.size(); ++slot) { // crossing: the light stays
            const Vehicle& v = vehicles[slot];
            if (!v.active || !v.emergency || !isEmergencyCapable(v.vehicleType) || v.routeIdx >= v.route.size() || !v.route[v.routeIdx].isJunction) continue;
            const JunctionEdge& je = rg_.junctionEdges[v.route[v.routeIdx].edgeIndex];
            if (rg_.junctions[je.junctionIdx].signal.present) { due_[je.junctionIdx] = nullptr; hold(v, je); }
        }
        for (const Call& c : calls_) {
            const Vehicle& v = vehicles[c.slot];
            if (!v.active || v.id != c.id || c.step <= v.routeIdx || c.step >= v.route.size() || !v.route[c.step].isJunction || v.route[c.step].edgeIndex != c.edge) continue;
            const JunctionEdge& je = rg_.junctionEdges[c.edge];
            Known& k = known_[v.id];
            const bool has = k.servedAt == c.light && lights.preemptStatus(c.light, now).fromWayId == je.fromWayId;
            if (c.start > now + joint::LOST && !(has && c.arrive < now + joint::COMMIT)) continue;
            if (v.stoppedDurationSec > 20.0 + c.queueSec) continue; // held up by traffic a green can't clear; the others may as well go
            auto [it, fresh] = due_.emplace(c.light, &c);
            if (fresh || !it->second) continue;
            if (rg_.junctionEdges[it->second->edge].fromWayId != je.fromWayId) {
                auto [a, b] = std::minmax(vehicles[it->second->slot].id, v.id);
                met.insert({c.light, a, b});
            }
            if (c.arrive < it->second->arrive) it->second = &c;
        }
        for (auto& [light, c] : due_) {
            if (!c) continue;
            known_[c->id].servedAt = light;
            hold(vehicles[c->slot], rg_.junctionEdges[c->edge]);
        }
    }

    // The ledger. `due`: the approach the queues would have given the green, `shown`: the one that has it.
    void account(int junction, const std::string& due, const std::string& shown, double dt) {
        if (due != shown) {
            const int i = approachOf(junction, due);
            if (i >= 0 && count_[i] > 0) debt_[i] = std::min(room(approaches_[i]), debt_[i] + std::min<double>(count_[i], rate(approaches_[i].pieces[0]) * dt));
        }
        const int i = approachOf(junction, shown);
        if (i >= 0) debt_[i] = std::max(0.0, debt_[i] - rate(approaches_[i].pieces[0]) * dt);
    }
    // How much more an approach's waiting counts for the green it is owed.
    double owed(int junction, const std::string& way) const {
        const int i = approachOf(junction, way);
        return i < 0 ? 1.0 : 1.0 + LEDGER * debt_[i] / std::max(1, count_[i]);
    }

    void arrived(const Vehicle& v, double now) {
        auto it = known_.find(v.id);
        if (it == known_.end() || it->second.predicted <= it->second.from) return;
        errorSum += (now - it->second.from) / (it->second.predicted - it->second.from);
        arrivals++;
    }

private:
    struct Approach { std::string way; std::vector<int> pieces; }; // road pieces, the one at the light first
    struct Choice { std::vector<RouteStep> steps; std::vector<size_t> at; joint::Route route; std::vector<std::pair<size_t, size_t>> tails; };
    struct Unit { size_t slot; joint::EV ev; std::vector<Choice> choices; };
    struct Known { double seen = 0, lead = 10.0; int servedAt = -1, phase = 0; double from = 0, predicted = 0; };
    struct Call { size_t slot; int id; size_t step; int edge, light; double start, arrive, queueSec; };

    int approachOf(int junction, const std::string& way) const {
        for (int i : of_[junction]) if (approaches_[i].way == way) return i;
        return -1;
    }
    double rate(int edge) const { return std::max(0.5, 0.425 * rg_.chainEdges[edge].lanesPerDirection); } // the study: 0.85 for two lanes
    double room(int edge) const { return rg_.chainEdges[edge].lengthM * rg_.chainEdges[edge].lanesPerDirection / CAR_M; }
    double room(const Approach& a) const { double r = 0; for (int e : a.pieces) r += room(e); return std::max(1.0, r); }
    double top(int edge) const { return SIREN * rg_.chainEdges[edge].freeFlowSpeedMps; }
    double crowd(int edge) const { return std::max(1.0, std::min<double>(rg_.chainEdgeLiveSpeed[edge], rg_.chainEdges[edge].freeFlowSpeedMps)); }

    // Queues at every light: how many, how fast they grow, what they are owed.
    void look(const std::vector<int>& onEdge) {
        count_.resize(approaches_.size()); debt_.resize(approaches_.size());
        for (size_t j = 0; j < of_.size(); ++j) {
            double all = 0;
            for (int i : of_[j]) {
                int n = 0;
                for (int e : approaches_[i].pieces) n += onEdge[e];
                traffic_[i].inflow = 0.95 * traffic_[i].inflow + 0.05 * std::max(0.0, (n - count_[i]) / EVERY + 0.1);
                count_[i] = n;
                all += traffic_[i].waiting = n + debt_[i];
            }
            waitingAt_[j] = all;
        }
    }

    // An EV passes the others on a lightly used road and crawls with them on a full one.
    void updateSpeeds(const std::vector<int>& onEdge) {
        speed_.resize(rg_.chainEdges.size());
        for (size_t e = 0; e < speed_.size(); ++e)
            speed_[e] = (float)(onEdge[e] ? top((int)e) - (top((int)e) - crowd((int)e)) * std::min(1.0, 2.0 * onEdge[e] / std::max(1.0, room((int)e))) : top((int)e));
    }
    double seconds(const RouteStep& s) const { return liveEdgeCost(rg_, s.isJunction, s.edgeIndex, &speed_); }

    // The present route and the other fast ones, as the planner sees them.
    void prepare(Unit& u, const std::vector<Vehicle>& vehicles, const std::vector<int>& onEdge, const LiveRouter& router) {
        const Vehicle& v = vehicles[u.slot];
        auto known = known_.find(v.id);
        u.ev.urgency = NcoController::urgency(v);
        u.ev.due = NcoController::deadline(v);
        if (known != known_.end()) u.ev.lead = known->second.lead;
        u.ev.offered = false;
        const bool crossing = v.route[v.routeIdx].isJunction;
        int here = 0; // vehicles in front on the same piece
        if (!crossing)
            for (const Vehicle& o : vehicles)
                here += o.active && &o != &v && o.routeIdx < o.route.size() && !o.route[o.routeIdx].isJunction
                        && o.route[o.routeIdx].edgeIndex == v.route[v.routeIdx].edgeIndex && o.distAlongEdge > v.distAlongEdge;
        auto add = [&](std::vector<RouteStep> steps) {
            Choice c;
            c.steps = std::move(steps);
            c.route = links(v, c, here, onEdge);
            u.ev.routes.push_back(c.route);
            u.choices.push_back(std::move(c));
        };
        add(std::vector<RouteStep>(v.route.begin() + (long)v.routeIdx + 1, v.route.end()));
        if (known != known_.end() && !u.choices[0].at.empty())
            u.ev.served = known->second.servedAt == rg_.junctionEdges[u.choices[0].steps[u.choices[0].at[0]].edgeIndex].junctionIdx;
        if (crossing || v.admitted || v.overtaking || v.routeIdx + 1 >= v.route.size()) return;
        const int from = stepToNode(rg_, v.route[v.routeIdx]), to = stepToNode(rg_, v.route.back());
        if (from == to) return;
        std::vector<double> price = prices_;
        for (int k = 0; k < 2 * ROUTES && (int)u.choices.size() - (u.ev.offered ? 1 : 0) < ROUTES; ++k) {
            double total = 0;
            std::vector<RouteStep> steps = router.find(from, to, 1e9, price, &total);
            if (steps.empty()) break;
            bool fresh = true;
            for (size_t i = 0; i < u.choices.size() && fresh; ++i) {
                fresh = !std::equal(steps.begin(), steps.end(), u.choices[i].steps.begin(), u.choices[i].steps.end(),
                                    [](const RouteStep& a, const RouteStep& b) { return a.isJunction == b.isJunction && a.edgeIndex == b.edgeIndex; });
                if (!fresh && i == 0) u.ev.offered = true;
            }
            for (const RouteStep& s : steps) if (!s.isJunction) price[s.edgeIndex] *= 1.3;
            if (fresh) add(std::move(steps));
        }
    }

    // A route as the lights on it and the roads between them.
    joint::Route links(const Vehicle& v, Choice& c, int here, const std::vector<int>& onEdge) const {
        joint::Route r;
        const RouteStep& cur = v.route[v.routeIdx];
        double before = cur.isJunction ? std::max(0.0, cur.length - v.distAlongEdge) / 3.0 : 0.0;
        size_t from = 0; // first step of the present link
        for (size_t k = 0; k <= c.steps.size(); ++k) {
            if (k < c.steps.size() && !(c.steps[k].isJunction && rg_.junctions[rg_.junctionEdges[c.steps[k].edgeIndex].junctionIdx].signal.present)) continue;
            const bool first = from == 0 && !cur.isJunction; // starts with what is left of the present piece
            if (k == c.steps.size()) {
                r.rest = before + (first ? std::max(0.0, cur.length - v.distAlongEdge) / speed_[cur.edgeIndex] : 0.0);
                for (size_t i = from; i < k; ++i) r.rest += seconds(c.steps[i]);
                break;
            }
            const JunctionEdge& je = rg_.junctionEdges[c.steps[k].edgeIndex];
            joint::Link l;
            l.light = je.junctionIdx;
            l.approach = std::max(0, approachOf(je.junctionIdx, je.fromWayId));
            l.before = before;
            double metres = 0, free = 0, slow = 0, space = 0, cars = 0;
            auto add = [&](int e, double m, double n) {
                metres += m; free += m / top(e); slow += m / crowd(e); cars += n;
                space += m * rg_.chainEdges[e].lanesPerDirection / CAR_M;
            };
            size_t i = k;
            while (i > from && metres < TAIL_M) {
                const RouteStep& s = c.steps[--i];
                if (s.isJunction) l.before += seconds(s);
                else add(s.edgeIndex, s.length, onEdge[s.edgeIndex]);
            }
            c.tails.push_back({i, k});
            if (first) {
                const double left = std::max(1.0, cur.length - v.distAlongEdge);
                if (i == from && metres < TAIL_M) add(cur.edgeIndex, left, here);
                else l.before += left / speed_[cur.edgeIndex];
            }
            while (i > from) l.before += seconds(c.steps[--i]);
            if (metres > 0) { l.tail = metres; l.vFree = metres / free; l.vCrowd = metres / slow; }
            l.cars = cars; l.room = std::max(1.0, space);
            l.rate = rate(je.inEdge >= 0 ? je.inEdge : 0);
            r.links.push_back(l);
            c.at.push_back(k);
            before = je.lengthM / std::max(0.1, je.speedMps) - 1.0; // the planner allows 1 s for it
            before = std::max(0.0, before);
            from = k + 1;
        }
        return r;
    }

    // Asks for the road before a light on an EV's way to be kept from filling up, if it is filling.
    void keepFree(const Choice& c, size_t link, const std::vector<int>& onEdge, NcoController& advice) const {
        double cars = 0, space = 0;
        const auto [from, to] = c.tails[link];
        for (size_t i = from; i < to; ++i)
            if (!c.steps[i].isJunction) { cars += onEdge[c.steps[i].edgeIndex]; space += room(c.steps[i].edgeIndex); }
        const double excess = cars - FILL * space;
        if (excess <= 0 || space <= 0) return;
        const double share = (advice.followed + 1.0) / (advice.advised + 2.0); // learned from how many followed so far
        int g = -1;
        for (size_t i = from; i < to; ++i) {
            if (c.steps[i].isJunction || advice.wanted[c.steps[i].edgeIndex]) continue;
            if (g < 0) { g = (int)advice.spare.size(); advice.spare.push_back((int)std::ceil(excess / share)); }
            advice.wanted[c.steps[i].edgeIndex] = 1;
            advice.group[c.steps[i].edgeIndex] = g;
        }
    }

    const RoadGraph& rg_;
    joint::Planner planner_;
    std::vector<Approach> approaches_;
    std::vector<std::vector<int>> of_;        // per junction: its approaches
    std::vector<joint::Approach> traffic_;
    std::vector<double> waitingAt_;
    std::vector<int> count_;
    std::vector<double> debt_, prices_;
    std::vector<float> speed_;                // what an EV can drive on each road piece
    std::unordered_map<int, Known> known_;    // by vehicle id
    std::vector<Call> calls_;                 // every light on the way of every EV, as last planned
    std::map<int, const Call*> due_;
};
