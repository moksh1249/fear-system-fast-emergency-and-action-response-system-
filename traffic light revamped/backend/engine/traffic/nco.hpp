#pragma once

// SignalMode::Nco - FEAR-NCO, network-wide coordination for several emergency
// vehicles (EVs) at once. testsuite/research/fear_nco/ describes the method and
// the study behind it. On top of density mode's queue-driven signals:
//   - a light turns green for an EV as early as the queue ahead of it and its
//     spare time before the deadline call for, instead of always 10 s before;
//   - EVs that need one junction from different roads go in the order with the
//     lowest total risk of missed deadlines, not by fixed rank;
//   - EVs may change route as traffic changes;
//   - drivers heading for a crowded road an EV is about to use are advised to
//     take another one (a share of them does), and signals stop feeding it.
// This is the light version: it decides junction by junction. planner_mode.hpp
// has the study's full planner, which settles whole routes together.

#include <algorithm>
#include <cmath>
#include <set>
#include <tuple>
#include <vector>

#include "traffic_model.hpp"

struct NcoCall { // one EV on its way to a signalised junction
    size_t slot = 0;
    const JunctionEdge* je = nullptr;
    double eta = 0, need = 0, rest = 0; // s to the stop line; s of green the queue needs; s from there to its destination
};

class NcoController {
public:
    static constexpr double SAT = 0.6;       // vehicles per second leaving a green approach
    static constexpr double CHANGE = 5.0;    // s to switch the light
    static constexpr double COMMIT = 12.0;   // an EV this close to a green it already has keeps it
    static constexpr double SPREAD = 0.4;    // uncertainty of a predicted arrival, as a share of the time left
    static constexpr double HORIZON = 120.0; // s of an EV's route kept free
    static constexpr double CROWDED = 0.3;   // share of a road's room in use above which drivers are advised to avoid it
    double comply = 0.5;                     // share of drivers who follow the advice
    long long advised = 0, followed = 0;
    std::set<std::tuple<int, int, int>> met; // junction and the two EVs that needed it at once from different roads

    // Urgency by published shares of calls (63.6 / 23.2 / 13.3 %) and the
    // response targets that go with them, 8 / 12 / 16 minutes (arXiv 2109.03210).
    // On the way back it counts as the least urgent.
    static int urgencyOf(int id) { double h = hash01((uint32_t)id, 77); return h < 0.636 ? 1 : h < 0.868 ? 2 : 3; }
    inline static double targetScale = 1.0; // smaller on the test suite's 5x5 grid, whose ways are short
    static double targetSec(int urgency) { return targetScale * 60.0 * (4 + 4 * urgency); }
    static int urgency(const Vehicle& v) { return v.emergencyPhase == 2 ? 3 : urgencyOf(v.id); }
    static double deadline(const Vehicle& v) {
        return v.emergencyPhase == 2 ? v.incidentArrivalTime + targetSec(3) : v.dispatchTime + targetSec(urgencyOf(v.id));
    }

    // Chance of missing the deadline plus the expected lateness in minutes,
    // weighted by urgency. Lateness keeps an EV that is late anyway in play.
    static double risk(const Vehicle& v, double now, double finish) {
        double sigma = std::max(5.0, SPREAD * (finish - now));
        double z = (deadline(v) - finish) / sigma;
        double miss = 0.5 * std::erfc(z / std::sqrt(2.0));
        double late = sigma * (std::exp(-z * z / 2) / std::sqrt(2 * 3.14159265358979) - z * miss);
        static const double weight[4] = {0, 4, 2, 1};
        return weight[urgency(v)] * (miss + late / 60.0);
    }

    // Green beyond what the queue needs: most for an EV at risk, none for one with time to spare.
    static double lead(const Vehicle& v, double now, double finish) {
        double sigma = std::max(5.0, SPREAD * (finish - now));
        double miss = 0.5 * std::erfc((deadline(v) - finish) / sigma / std::sqrt(2.0));
        return miss > 0.2 ? 20.0 : miss > 0.02 ? 10.0 : 0.0;
    }

    // Who goes first among EVs calling one junction. served: the road that has the green for an EV now.
    size_t first(const std::vector<Vehicle>& vehicles, std::vector<NcoCall>& calls, const std::string& served, double now) {
        std::sort(calls.begin(), calls.end(), [](const NcoCall& a, const NcoCall& b) { return a.eta != b.eta ? a.eta < b.eta : a.slot < b.slot; });
        bool clash = false;
        for (const auto& c : calls) clash = clash || c.je->fromWayId != calls[0].je->fromWayId;
        if (!clash) return 0;
        for (size_t i = 0; i < calls.size(); ++i)
            for (size_t k = 0; k < i; ++k)
                if (calls[i].je->fromWayId != calls[k].je->fromWayId) {
                    auto [a, b] = std::minmax(vehicles[calls[i].slot].id, vehicles[calls[k].slot].id);
                    met.insert({calls[i].je->junctionIdx, a, b});
                }
        for (size_t i = 0; i < calls.size(); ++i)
            if (calls[i].je->fromWayId == served && calls[i].eta < COMMIT) return i;
        std::vector<size_t> order(std::min<size_t>(calls.size(), 5));
        for (size_t i = 0; i < order.size(); ++i) order[i] = i;
        size_t best = 0; double bestRisk = 1e30;
        do {
            double total = 0, free = 0; const std::string* way = nullptr;
            for (size_t i : order) {
                const NcoCall& c = calls[i];
                double at = c.eta;
                if (way && *way != c.je->fromWayId) at = std::max(at, free + CHANGE + c.need);
                total += risk(vehicles[c.slot], now, now + at + c.rest);
                free = at; way = &c.je->fromWayId;
            }
            if (total < bestRisk - 1e-9) { bestRisk = total; best = order[0]; }
        } while (std::next_permutation(order.begin(), order.end()));
        return best;
    }

    // What an EV can drive on each road piece: it passes the others on a
    // lightly used road, however slow they are, and crawls with them on a full one.
    std::vector<float> evSpeed;
    void updateSpeeds(const RoadGraph& rg, const std::vector<int>& onEdge) {
        evSpeed.resize(rg.chainEdges.size());
        for (size_t i = 0; i < evSpeed.size(); ++i) {
            const ChainEdge& e = rg.chainEdges[i];
            double full = std::min(1.0, 2.0 * onEdge[i] * 7.0 / std::max(7.0, e.lengthM * e.lanesPerDirection));
            evSpeed[i] = (float)(e.freeFlowSpeedMps + (std::min<double>(rg.chainEdgeLiveSpeed[i], e.freeFlowSpeedMps) - e.freeFlowSpeedMps) * full);
        }
    }
    double remaining(const RoadGraph& rg, const std::vector<RouteStep>& route, size_t from) const {
        double t = 0;
        for (size_t k = from; k < route.size(); ++k) t += liveEdgeCost(rg, route[k].isJunction, route[k].edgeIndex, &evSpeed);
        return t;
    }

    // ---- advice to other drivers ----

    std::vector<char> wanted;     // per road piece: an EV needs it within HORIZON and it is crowded
    std::vector<int> spare;       // how many drivers should still be turned away from it
    std::vector<int> group;       // planner_mode.hpp: `spare` counts for whole stretches, this is the stretch of each piece
    int& left(int road) { return spare[group.empty() ? road : group[road]]; }

    void markRoutes(const RoadGraph& rg, const std::vector<Vehicle>& vehicles, const std::vector<int>& onEdge) {
        wanted.assign(rg.chainEdges.size(), 0);
        spare.assign(rg.chainEdges.size(), 0);
        group.clear();
        double share = (followed + 1.0) / (advised + 2.0); // learned from how many followed so far
        for (const auto& v : vehicles) {
            if (!v.active || !v.emergency || v.route.empty()) continue;
            double t = 0;
            for (size_t k = v.routeIdx; k < v.route.size() && t < HORIZON; ++k) {
                const RouteStep& s = v.route[k];
                t += liveEdgeCost(rg, s.isJunction, s.edgeIndex, &evSpeed);
                if (s.isJunction || wanted[s.edgeIndex]) continue;
                const ChainEdge& e = rg.chainEdges[s.edgeIndex];
                double room = std::max(1.0, e.lengthM * e.lanesPerDirection / 7.0);
                bool slow = rg.chainEdgeLiveSpeed[s.edgeIndex] < 0.5 * e.freeFlowSpeedMps;
                double excess = onEdge[s.edgeIndex] - CROWDED * room;
                if (!slow || excess <= 0) continue;
                wanted[s.edgeIndex] = 1;
                spare[s.edgeIndex] = (int)std::ceil(excess / share);
            }
        }
    }

    // The first road in the next stretch of a driver's route that should be kept free, or -1.
    int headingFor(const Vehicle& v, double withinM) const {
        if (wanted.empty() || v.route[v.routeIdx].isJunction || wanted[v.route[v.routeIdx].edgeIndex]) return -1;
        double d = v.route[v.routeIdx].length - v.distAlongEdge;
        for (size_t k = v.routeIdx + 1; k < v.route.size() && d < withinM; ++k) {
            if (!v.route[k].isJunction && wanted[v.route[k].edgeIndex]) return v.route[k].edgeIndex;
            d += v.route[k].length;
        }
        return -1;
    }
};
