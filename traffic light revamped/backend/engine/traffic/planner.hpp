#pragma once

// FEAR-NCO's joint planner: which route each emergency vehicle (EV) takes and
// who passes each contested traffic light first, decided together for all of
// them. The same method as testsuite/research/fear_nco/planner.py, which the
// published study used and whose comments explain it; testsuite/research/
// fear_nco/compare_cpp.py checks that both make the same plans.
//
// This file is only the method: it knows lights, queues and arrival times, not
// the map. planner_mode.hpp gives it the traffic and carries out its plans.

#include <algorithm>
#include <array>
#include <cmath>
#include <limits>
#include <numeric>
#include <queue>
#include <vector>

namespace joint {

constexpr double LOST = 3.0;        // s of yellow before a change of direction
constexpr double COMMIT = 12.0;     // an EV this close (s) to a green it already has keeps it
constexpr double RISK_STEP = 0.02;  // plans whose risk differs by less are compared on cost
constexpr int MAX_NODES = 60;
constexpr std::array<double, 3> LEADS = {0.0, 10.0, 20.0}; // s of green beyond what the queue needs
inline double slower(double lead) { return lead >= 20.0 ? 1.28 : lead >= 10.0 ? 1.35 : 1.55; }
inline double classWeight(int urgency) { return urgency == 1 ? 4.0 : urgency == 2 ? 2.0 : 1.0; }
constexpr double NEVER = std::numeric_limits<double>::infinity();

// The way to one light on a route. The queue and the crowd are those of the
// last stretch before it (`tail`); `before` is the time to get there.
struct Link {
    int light = -1, approach = -1;
    double before = 0, tail = 1;        // s, m
    double cars = 0, room = 1;          // vehicles ahead on the tail, and how many fit
    double vFree = 12, vCrowd = 6;      // m/s past an empty road's traffic, and in a full one's
    double rate = 0.85;                 // vehicles per second leaving it on green
};
struct Route { std::vector<Link> links; double rest = 0; }; // rest: s from the last light to the destination

struct EV {
    int urgency = 1;
    double due = 0;                     // latest acceptable arrival
    double lead = 10.0;
    bool served = false;                // its next light is already green for it
    std::vector<Route> routes;          // the first is the one it is on
    int route = 0;
    bool offered = true;                // the first is also one of the fast ones, so it may go back to it
    const std::vector<Link>& links() const { return routes[route].links; }
};

struct Approach { double waiting = 0, inflow = 0.1; }; // vehicles there and green they are owed; vehicles/s arriving

struct Visit { int light, approach; double start = 0, arrive = 0; }; // green needed from; at the stop line
struct Order {                          // at `light`, EV `first` passes before EV `second`
    int light, first, second;
    bool operator<(const Order& o) const { return light != o.light ? light < o.light : first != o.first ? first < o.first : second < o.second; }
    bool operator==(const Order& o) const { return light == o.light && first == o.first && second == o.second; }
};
struct Cost {
    double risk = NEVER, traffic = NEVER; // emergencies first, everybody else second
    bool operator<(const Cost& o) const { return risk != o.risk ? risk < o.risk : traffic < o.traffic; }
};
struct Plan {
    std::vector<std::vector<Visit>> visits; // per EV
    std::vector<double> finish;
    Cost cost;
    std::vector<Order> before;
};

class Planner {
public:
    double spread = 0.4;                // uncertainty of a predicted arrival, as a share of the time left
    double horizon = NEVER;             // conflicts expected later than this (s) are left for a later plan
    int ruleNodes = 1000;               // steps the search by the usual rule may take (it needs one per meeting)
    long long searched = 0;             // schedules worked out

    // Each EV in turn switches to the route or lead that lowers the shared
    // cost, until none does; the order at every contested light is worked out
    // anew each time. `evs` are left with their routes and leads.
    Plan plan(double now, std::vector<EV>& evs, const std::vector<Approach>& approaches, const std::vector<double>& waitingAt) {
        now_ = now; evs_ = &evs; approaches_ = &approaches; waitingAt_ = &waitingAt;
        Plan best = resolve();
        for (int round = 0; round < 3; ++round) {
            bool improved = false;
            std::vector<size_t> turn(evs.size());
            std::iota(turn.begin(), turn.end(), size_t{0});
            std::vector<double> at(evs.size());
            for (size_t i = 0; i < evs.size(); ++i) at[i] = risk(evs[i], best.finish.empty() ? now : best.finish[i]);
            std::stable_sort(turn.begin(), turn.end(), [&](size_t a, size_t b) { return at[a] > at[b]; });
            for (size_t i : turn) {
                EV& ev = evs[i];
                int keepRoute = ev.route; double keepLead = ev.lead;
                auto attempt = [&](int route, double lead) {
                    if (route == keepRoute && lead == keepLead) return;
                    ev.route = route; ev.lead = lead;
                    Plan p = resolve();
                    if (p.cost.risk < best.cost.risk || (p.cost.risk == best.cost.risk && p.cost.traffic < best.cost.traffic - 0.5)) {
                        best = std::move(p); keepRoute = route; keepLead = lead; improved = true;
                    }
                };
                const double lead = ev.lead;
                for (int r = 0; r < (int)ev.routes.size(); ++r)
                    if (r || ev.offered || ev.route == 0) attempt(r, lead);
                for (double l : LEADS)
                    if (l >= lead || !ev.served) attempt(keepRoute, l);
                ev.route = keepRoute; ev.lead = keepLead;
            }
            if (!improved) break;
        }
        if (best.finish.empty()) schedule({}, best.visits, best.finish); // no order found: whoever comes first
        return best;
    }

    // Chance of missing the deadline plus the expected lateness in minutes, by urgency.
    double risk(const EV& ev, double finish) const {
        const double sigma = std::max(2.0, spread * std::max(1.0, finish - now_));
        const double z = (ev.due - finish) / sigma;
        const double miss = 0.5 * std::erfc(z / std::sqrt(2.0));
        const double late = sigma * (std::exp(-z * z / 2) / std::sqrt(2 * 3.141592653589793) - z * miss);
        return classWeight(ev.urgency) * (miss + late / 60.0);
    }

private:
    double now_ = 0;
    std::vector<EV>* evs_ = nullptr;
    const std::vector<Approach>* approaches_ = nullptr;
    const std::vector<double>* waitingAt_ = nullptr; // per light, over all its approaches

    static double drive(const Link& l, double cars) {
        return l.tail / (l.vFree - (l.vFree - l.vCrowd) * std::min(1.0, 2.0 * std::min(1.0, cars / l.room)));
    }

    // Arrival times given who goes first where. False if that goes round in a circle.
    bool schedule(const std::vector<Order>& before, std::vector<std::vector<Visit>>& visits, std::vector<double>& finish) {
        const std::vector<EV>& evs = *evs_;
        searched++;
        visits.resize(evs.size());
        finish.assign(evs.size(), 0.0);
        for (size_t i = 0; i < evs.size(); ++i) {
            visits[i].clear();
            for (const Link& l : evs[i].links()) visits[i].push_back({l.light, l.approach});
        }
        const int limit = 3 + 2 * (int)before.size();
        for (int round = 0; round <= limit; ++round) {
            bool changed = false;
            for (size_t i = 0; i < evs.size(); ++i) {
                const EV& ev = evs[i];
                double t = now_;
                for (size_t k = 0; k < visits[i].size(); ++k) {
                    Visit& v = visits[i][k];
                    const Link& l = ev.links()[k];
                    double ahead = l.cars, release = now_;
                    for (const Order& o : before) {
                        if (o.light != v.light || o.second != (int)i) continue;
                        const Visit* first = nullptr;
                        for (const Visit& w : visits[o.first]) if (w.light == o.light) first = &w;
                        if (!first) continue;
                        release = std::max(release, first->arrive + LOST);
                        // held up by the other's passage: the queue grows meanwhile
                        ahead += (*approaches_)[v.approach].inflow * std::max(0.0, first->arrive - std::max(now_, first->start));
                    }
                    const double queue = ahead / l.rate, clear = LOST + ev.lead + queue;
                    const double arrive = std::max(t + l.before + drive(l, ahead) * slower(ev.lead), release + LOST + queue);
                    const double start = std::max(release, arrive - clear);
                    if (std::fabs(arrive - v.arrive) > 0.5 || std::fabs(start - v.start) > 0.5) changed = true;
                    v.arrive = arrive; v.start = start;
                    t = arrive + 1.0;
                }
                finish[i] = t + ev.routes[ev.route].rest;
            }
            if (!changed) return true;
        }
        return false;
    }

    Cost value(const std::vector<std::vector<Visit>>& visits, const std::vector<double>& finish) const {
        double total = 0, cost = 0;
        for (size_t i = 0; i < finish.size(); ++i) total += risk((*evs_)[i], finish[i]);
        for (const auto& vs : visits)
            for (const Visit& v : vs) cost += (v.arrive - v.start) * ((*waitingAt_)[v.light] - (*approaches_)[v.approach].waiting) / 60.0;
        double late = 0;
        for (size_t i = 0; i < finish.size(); ++i) late += classWeight((*evs_)[i].urgency) * (finish[i] - now_) / 10.0;
        return {std::nearbyint(total / RISK_STEP), cost + late};
    }

    // The earliest pair that needs one light from different roads at overlapping times, its order not settled yet.
    struct Entry { int ev; const Visit* v; };
    struct Meeting { int light, a, b; double arriveA, arriveB; };
    bool firstConflict(const std::vector<std::vector<Visit>>& visits, const std::vector<Order>& before, Meeting& found) {
        auto& at = byLight_;
        at.clear();
        for (size_t i = 0; i < visits.size(); ++i)
            for (const Visit& v : visits[i]) {
                auto it = std::find_if(at.begin(), at.end(), [&](const auto& x) { return x.first == v.light; });
                if (it == at.end()) { at.push_back({v.light, {}}); it = at.end() - 1; }
                it->second.push_back({(int)i, &v});
            }
        double when = NEVER;
        const double until = now_ + horizon;
        for (const auto& [light, vs] : at)
            for (size_t x = 0; x < vs.size(); ++x)
                for (size_t y = x + 1; y < vs.size(); ++y) {
                    const Entry &a = vs[x], &b = vs[y];
                    if (a.ev == b.ev || a.v->approach == b.v->approach) continue;
                    const double t = std::max(a.v->start, b.v->start);
                    if (!(a.v->start < b.v->arrive + LOST && b.v->start < a.v->arrive + LOST && t < when && t < until)) continue;
                    if (settled(before, light, a.ev, b.ev)) continue;
                    found = {light, a.ev, b.ev, a.v->arrive, b.v->arrive};
                    when = t;
                }
        return when < NEVER;
    }
    static bool settled(const std::vector<Order>& before, int light, int a, int b) {
        for (const Order& o : before)
            if (o.light == light && ((o.first == a && o.second == b) || (o.first == b && o.second == a))) return true;
        return false;
    }

    // Orders that can't change any more: switching back and forth costs a
    // yellow each time, so an EV about to pass goes first.
    std::vector<Order> committed() const {
        const std::vector<EV>& evs = *evs_;
        std::vector<Order> fixed;
        for (size_t i = 0; i < evs.size(); ++i) {
            if (!evs[i].served || evs[i].links().empty()) continue;
            const Link& mine = evs[i].links()[0];
            if (mine.before + mine.tail / mine.vFree + mine.cars / mine.rate >= COMMIT) continue;
            for (size_t k = 0; k < evs.size(); ++k) {
                if (k == i) continue;
                for (const Link& l : evs[k].links())
                    if (l.light == mine.light && l.approach != mine.approach) insert(fixed, {l.light, (int)i, (int)k});
            }
        }
        return fixed;
    }
    static void insert(std::vector<Order>& orders, const Order& o) {
        auto it = std::lower_bound(orders.begin(), orders.end(), o);
        if (it == orders.end() || !(*it == o)) orders.insert(it, o);
    }

    // Best order at every contested light for the routes as they are. The
    // usual rule, most urgent first, is tried before the others, so the
    // search can only improve on it.
    Plan resolve() {
        const std::vector<Order> start = committed();
        Plan best;
        search(start, best, false);
        search(start, best, true);
        return best;
    }

    void search(const std::vector<Order>& start, Plan& best, bool both) {
        struct Node { Cost cost; int count; std::vector<Order> before; };
        auto later = [](const Node& a, const Node& b) { return b.cost < a.cost || (!(a.cost < b.cost) && a.count > b.count); };
        std::vector<Node> heap{{{0, 0}, 0, start}};
        int count = 0, nodes = 0;
        const std::vector<EV>& evs = *evs_;
        while (!heap.empty() && nodes < (both ? MAX_NODES : ruleNodes)) {
            std::pop_heap(heap.begin(), heap.end(), later);
            Node node = std::move(heap.back());
            heap.pop_back();
            nodes++;
            if (!schedule(node.before, visits_, finish_)) continue;
            const Cost cost = value(visits_, finish_);
            if (!(cost < best.cost)) continue; // more orders only delay EVs further
            Meeting m;
            if (!firstConflict(visits_, node.before, m)) {
                best = {visits_, finish_, cost, std::move(node.before)};
                continue;
            }
            Order orders[2] = {{m.light, m.a, m.b}, {m.light, m.b, m.a}};
            int n = 2;
            if (!both) { // more urgent first, then whoever is closer
                const int ua = evs[m.a].urgency, ub = evs[m.b].urgency;
                if (ub < ua || (ub == ua && m.arriveB < m.arriveA)) orders[0] = orders[1];
                n = 1;
            }
            for (int k = 0; k < n; ++k) {
                std::vector<Order> more = node.before;
                insert(more, orders[k]);
                heap.push_back({cost, ++count, std::move(more)});
                std::push_heap(heap.begin(), heap.end(), later);
            }
        }
    }

    std::vector<std::vector<Visit>> visits_; // scratch space of the search
    std::vector<double> finish_;
    std::vector<std::pair<int, std::vector<Entry>>> byLight_;
};

} // namespace joint
