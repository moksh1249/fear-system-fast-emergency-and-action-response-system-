#pragma once

// Fast route searches on live traffic speeds: the same answers as
// the plain search it replaced, many times sooner. A day makes millions of
// these searches and they were half of all the work.
//
// Three things make the difference:
//   - What every road costs right now is worked out once per tick, not once per
//     road looked at.
//   - With many searches on one tick, a hierarchy is prepared for all of them
//     first (live_hierarchy.hpp).
//   - With a few, the estimate of what is left to the destination comes from travel times
//     to and from a few landmarks at the edge of the map, instead of the
//     distance as the crow flies ("ALT", Goldberg & Harrelson 2005). It is
//     close to the truth, so a search heads straight for its goal, and one
//     that cannot beat the driver's current plan stops almost at once.
//
// The landmark times use the fastest speed seen on each road so far, so they
// are never too long and the route found is still the cheapest. When somebody
// drives faster than that, the time they could save is added to `slack_` and
// taken off every estimate; once it adds up, the landmark times are redone.

#include <algorithm>
#include <cmath>
#include <vector>

#include "live_hierarchy.hpp"
#include "road_graph.hpp"
#include "vehicles.hpp"
#include "worker_pool.hpp"

class LiveRouter {
public:
    explicit LiveRouter(const RoadGraph& rg) : rg_(rg), n_(rg.nodeId.size()), hierarchy_(n_, arcsOf(rg)) {
        first_.assign(n_ + 1, 0);
        for (size_t u = 0; u < n_; ++u) {
            first_[u] = (int)arcs_.size();
            for (const OutEdgeRef& oe : rg.outAdj[u])
                arcs_.push_back({oe.isJunction ? rg.junctionEdges[oe.index].to : rg.chainEdges[oe.index].to, oe.isJunction ? -1 - oe.index : oe.index});
        }
        first_[n_] = (int)arcs_.size();
        backFirst_.assign(n_ + 1, 0);
        for (const Arc& a : arcs_) backFirst_[a.to + 1]++;
        for (size_t i = 0; i < n_; ++i) backFirst_[i + 1] += backFirst_[i];
        back_.resize(arcs_.size());
        std::vector<int> at(backFirst_.begin(), backFirst_.end() - 1);
        for (size_t u = 0; u < n_; ++u)
            for (int k = first_[u]; k < first_[u + 1]; ++k) back_[at[arcs_[k].to]++] = {(int)u, arcs_[k].edge};
        for (const auto& je : rg.junctionEdges) jctCost_.push_back(je.lengthM / std::max(0.1, je.speedMps));
        const size_t m = rg.chainEdges.size();
        fastest_.resize(m); quickest_.resize(m); now_.resize(m); advised_.resize(m); ev_.resize(m);
        for (size_t e = 0; e < m; ++e) {
            fastest_[e] = (float)(1.12 * rg.chainEdges[e].freeFlowSpeedMps);
            quickest_[e] = cost(e, fastest_[e]);
        }
    }

    enum class Prices { Live, Advised, Emergency };

    // Prices every road at the given speeds, for the searches that follow.
    // Call between ticks, while no search is running.
    void price(Prices which, const std::vector<float>& speeds, WorkerPool& pool) {
        std::vector<double>& c = pricesOf(which);
        for (size_t e = 0; e < c.size(); ++e) c[e] = cost(e, speeds[e]);
        for (size_t e = 0; e < c.size(); ++e)
            if (speeds[e] > fastest_[e]) {
                fastest_[e] = speeds[e] * 1.02f;
                double q = cost(e, fastest_[e]);
                slack_ += quickest_[e] - q;
                quickest_[e] = q;
            }
        if (marks_.empty()) pickLandmarks();
        if (slack_ > MOST_SLACK) measure(pool);
    }

    // Is a hierarchy worth preparing for this many searches? Preparing takes longer
    // the more roads there are; a search without one hardly does.
    bool many(size_t searches) const { return searches >= std::max<size_t>(3, arcs_.size() / 10000); }
    // Prepares it, at the prices last given. May run beside the simulation, before any findMany.
    void prepare(Prices which) {
        const std::vector<double>& price = pricesOf(which);
        ways_[(int)which].customize([&](size_t id) { const int e = arcs_[id].edge; return e < 0 ? jctCost_[-1 - e] : price[e]; });
    }
    // As find(), on a hierarchy prepared before.
    std::vector<RouteStep> findMany(int start, int dest, double maxCost, Prices which, double* outCost) const {
        thread_local std::vector<int> ids;
        if (start == dest || !ways_[(int)which].find(start, dest, maxCost, ids)) return {};
        const std::vector<double>& price = which == Prices::Live ? now_ : which == Prices::Advised ? advised_ : ev_;
        std::vector<RouteStep> steps;
        double total = 0;
        for (int id : ids) {
            const int e = arcs_[id].edge;
            total += e < 0 ? jctCost_[-1 - e] : price[e];
            steps.push_back(stepOf(e));
        }
        if (total >= maxCost) return {};
        if (outCost) *outCost = total;
        joinJunctionHops(rg_, steps);
        return steps;
    }

    // Cheapest route from one node to another, or empty if none costs less than maxCost.
    std::vector<RouteStep> find(int start, int dest, double maxCost, Prices which, double* outCost) const {
        return find(start, dest, maxCost, prices(which), outCost);
    }
    const std::vector<double>& prices(Prices which) const { return which == Prices::Live ? now_ : which == Prices::Advised ? advised_ : ev_; }
    // The same at somebody's own prices (seconds per road), none below those last given to price().
    std::vector<RouteStep> find(int start, int dest, double maxCost, const std::vector<double>& price, double* outCost) const {
        if (start == dest) return {};
        Work& w = work_;
        if (w.seen.size() != n_) { w.seen.assign(n_, 0); w.dist.resize(n_); w.est.resize(n_); w.from.resize(n_); w.edge.resize(n_); w.round = 0; }
        if (++w.round == 0) { std::fill(w.seen.begin(), w.seen.end(), 0); w.round = 1; }

        // The four landmarks that say most about this trip.
        int use[4]; int uses = 0;
        std::pair<float, int> best[2 * MARKS];
        for (int k = 0; k < 2 * MARKS; ++k) best[k] = {-bound(k, start, dest), k};
        std::partial_sort(best, best + 4, best + 2 * MARKS);
        for (; uses < 4; ++uses) use[uses] = best[uses].second;
        auto estimate = [&](int u) {
            float h = 0;
            for (int i = 0; i < uses; ++i) h = std::max(h, bound(use[i], u, dest));
            return std::max(0.0, (double)h - slack_ - 0.01); // 0.01 s: rounding
        };
        auto& heap = w.heap;
        heap.clear();
        auto later = [](const std::pair<double, int>& a, const std::pair<double, int>& b) { return a > b; };
        w.seen[start] = w.round; w.dist[start] = 0; w.est[start] = estimate(start);
        if (w.est[start] >= maxCost) return {};
        heap.push_back({w.est[start], start});
        bool found = false;
        while (!heap.empty()) {
            auto [f, u] = heap.front();
            std::pop_heap(heap.begin(), heap.end(), later);
            heap.pop_back();
            if (f > w.dist[u] + w.est[u] + 1e-9) continue; // a better way here was found since
            if (u == dest) { found = true; break; }
            const double du = w.dist[u];
            for (int k = first_[u]; k < first_[u + 1]; ++k) {
                const Arc& a = arcs_[k];
                const double nd = du + (a.edge < 0 ? jctCost_[-1 - a.edge] : price[a.edge]);
                const bool fresh = w.seen[a.to] != w.round;
                if (!fresh && nd >= w.dist[a.to]) continue;
                if (fresh) {
                    if (nd >= maxCost) continue;
                    w.est[a.to] = estimate(a.to);
                }
                if (nd + w.est[a.to] >= maxCost) { if (fresh) { w.seen[a.to] = w.round; w.dist[a.to] = 1e30; } continue; }
                w.seen[a.to] = w.round; w.dist[a.to] = nd; w.from[a.to] = u; w.edge[a.to] = a.edge;
                heap.push_back({nd + w.est[a.to], a.to});
                std::push_heap(heap.begin(), heap.end(), later);
            }
        }
        if (!found) return {};
        if (outCost) *outCost = w.dist[dest];
        std::vector<RouteStep> steps;
        for (int cur = dest; cur != start; cur = w.from[cur]) steps.push_back(stepOf(w.edge[cur]));
        std::reverse(steps.begin(), steps.end());
        joinJunctionHops(rg_, steps);
        return steps;
    }

    int timesMeasured() const { return measured_; }

private:
    static constexpr int MARKS = 12;
    static constexpr double MOST_SLACK = 5.0; // s
    static constexpr float UNREACHED = 1e30f;
    struct Arc { int to, edge; }; // edge: a chain edge, or -1 - a junction edge
    struct Work {
        std::vector<unsigned> seen;
        std::vector<double> dist, est;
        std::vector<int> from, edge;
        std::vector<std::pair<double, int>> heap;
        unsigned round;
    };
    inline static thread_local Work work_;

    static std::vector<std::pair<int, int>> arcsOf(const RoadGraph& rg) { // in the order of arcs_
        std::vector<std::pair<int, int>> all;
        for (size_t u = 0; u < rg.outAdj.size(); ++u)
            for (const OutEdgeRef& oe : rg.outAdj[u]) all.push_back({(int)u, oe.isJunction ? rg.junctionEdges[oe.index].to : rg.chainEdges[oe.index].to});
        return all;
    }
    RouteStep stepOf(int e) const { return e < 0 ? RouteStep{true, -1 - e, rg_.junctionEdges[-1 - e].lengthM} : RouteStep{false, e, rg_.chainEdges[e].lengthM}; }
    double cost(size_t e, float speed) const { // as liveEdgeCost
        const ChainEdge& ce = rg_.chainEdges[e];
        return ce.lengthM / std::max(0.25, std::min((double)speed, 1.5 * ce.freeFlowSpeedMps));
    }
    std::vector<double>& pricesOf(Prices p) { return p == Prices::Live ? now_ : p == Prices::Advised ? advised_ : ev_; }

    // Least time from u to dest by the triangle inequality; k < MARKS: times
    // from landmark k, otherwise times to it.
    float bound(int k, int u, int dest) const {
        const float a = times_[(size_t)u * 2 * MARKS + k], b = times_[(size_t)dest * 2 * MARKS + k];
        if (a >= UNREACHED || b >= UNREACHED) return 0;
        return k < MARKS ? b - a : a - b;
    }

    void dijkstra(int from, bool forwards, std::vector<double>& dist) const {
        dist.assign(n_, 1e30);
        std::vector<std::pair<double, int>> heap{{0.0, from}};
        auto later = [](const std::pair<double, int>& a, const std::pair<double, int>& b) { return a > b; };
        dist[from] = 0;
        const auto& first = forwards ? first_ : backFirst_;
        const auto& arcs = forwards ? arcs_ : back_;
        while (!heap.empty()) {
            auto [d, u] = heap.front();
            std::pop_heap(heap.begin(), heap.end(), later);
            heap.pop_back();
            if (d > dist[u]) continue;
            for (int k = first[u]; k < first[u + 1]; ++k) {
                const double nd = d + (arcs[k].edge < 0 ? jctCost_[-1 - arcs[k].edge] : quickest_[arcs[k].edge]);
                if (nd < dist[arcs[k].to]) { dist[arcs[k].to] = nd; heap.push_back({nd, arcs[k].to}); std::push_heap(heap.begin(), heap.end(), later); }
            }
        }
    }

    // Each landmark is the place farthest from the ones chosen before it.
    void pickLandmarks() {
        std::vector<double> dist, nearest(n_, 1e30);
        int at = 0;
        for (size_t u = 1; u < n_; ++u) if (first_[u + 1] - first_[u] > first_[at + 1] - first_[at]) at = (int)u;
        for (int k = -1; k < MARKS; ++k) { // the first round only finds a starting point at the edge
            dijkstra(at, true, dist);
            if (k >= 0) marks_.push_back(at);
            int farthest = at; double most = -1;
            for (size_t u = 0; u < n_; ++u) {
                if (dist[u] >= 1e30) continue;
                if (k >= 0) nearest[u] = std::min(nearest[u], dist[u]);
                double d = k >= 0 ? nearest[u] : dist[u];
                if (d > most && d < 1e30) { most = d; farthest = (int)u; }
            }
            at = farthest;
        }
        times_.assign(n_ * 2 * MARKS, UNREACHED);
        slack_ = 2 * MOST_SLACK; // not measured yet
    }

    void measure(WorkerPool& pool) {
        pool.start(2 * MARKS, [this](size_t k) {
            thread_local std::vector<double> dist;
            dijkstra(marks_[k % MARKS], k < MARKS, dist);
            for (size_t u = 0; u < n_; ++u) times_[u * 2 * MARKS + k] = dist[u] < 1e30 ? (float)dist[u] : UNREACHED;
        });
        pool.wait();
        slack_ = 0;
        measured_++;
    }

    const RoadGraph& rg_;
    size_t n_;
    LiveHierarchy hierarchy_;
    LiveHierarchy::Prices ways_[3] = {LiveHierarchy::Prices(hierarchy_), LiveHierarchy::Prices(hierarchy_), LiveHierarchy::Prices(hierarchy_)};
    std::vector<int> first_, backFirst_, marks_;
    std::vector<Arc> arcs_, back_;
    std::vector<double> jctCost_, now_, advised_, ev_;
    std::vector<float> fastest_;    // per road: fastest speed seen so far
    std::vector<double> quickest_;  // and what that makes it cost
    std::vector<float> times_;      // node by node: from and to every landmark
    double slack_ = 0;
    int measured_ = 0;
};
