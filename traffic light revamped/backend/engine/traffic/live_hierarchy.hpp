#pragma once

// A customizable contraction hierarchy (Dibbelt, Strasser & Wagner 2016) over
// the road graph, for ticks on which many drivers look for a better way.
//
// Built once from the shape of the network alone: nodes are ranked, and for
// every lower node its higher neighbours are joined by shortcuts. Giving the
// shortcuts the prices of the moment (customize) takes about a millisecond;
// after that each search only climbs from both ends to the top of the ranking
// and looks at a few hundred nodes instead of thousands. The answers are exact.

#include <algorithm>
#include <set>
#include <utility>
#include <vector>

class LiveHierarchy {
public:
    static constexpr double INF = 1e30;

    // Arcs of the road graph: from, to. Their position in the list is their id.
    LiveHierarchy(size_t nodes, const std::vector<std::pair<int, int>>& arcs) : n_((int)nodes) {
        std::vector<std::vector<int>> nb(n_);
        for (auto& [a, b] : arcs) if (a != b) { nb[a].push_back(b); nb[b].push_back(a); }
        for (auto& l : nb) { std::sort(l.begin(), l.end()); l.erase(std::unique(l.begin(), l.end()), l.end()); }
        // Rank: always the node with the fewest neighbours left next.
        std::set<std::pair<int, int>> queue;
        for (int u = 0; u < n_; ++u) queue.insert({(int)nb[u].size(), u});
        rank_.assign(n_, 0);
        std::vector<std::vector<int>> up(n_); // by node
        std::vector<int> node(n_), merged;
        for (int r = 0; r < n_; ++r) {
            const int u = queue.begin()->second;
            queue.erase(queue.begin());
            rank_[u] = r; node[r] = u;
            up[u] = nb[u];
            for (int v : up[u]) {
                queue.erase({(int)nb[v].size(), v});
                merged.clear();
                std::set_union(nb[v].begin(), nb[v].end(), up[u].begin(), up[u].end(), std::back_inserter(merged));
                merged.erase(std::remove_if(merged.begin(), merged.end(), [&](int w) { return w == u || w == v; }), merged.end());
                nb[v] = merged;
                queue.insert({(int)nb[v].size(), v});
            }
            std::vector<int>().swap(nb[u]);
        }
        // From here on nodes go by rank.
        first_.assign(n_ + 1, 0);
        for (int r = 0; r < n_; ++r) {
            std::vector<int> l;
            for (int v : up[node[r]]) l.push_back(rank_[v]);
            std::sort(l.begin(), l.end());
            first_[r] = (int)head_.size();
            head_.insert(head_.end(), l.begin(), l.end());
        }
        first_[n_] = (int)head_.size();
        for (int r = 0; r < n_; ++r) {
            for (int i = first_[r]; i < first_[r + 1]; ++i) {
                int at = first_[head_[i]];
                for (int j = i + 1; j < first_[r + 1]; ++j) {
                    while (head_[at] != head_[j]) ++at; // always there: r joined these two
                    tri_.push_back(at);
                }
            }
        }
        for (auto& [a, b] : arcs) {
            if (a == b) { place_.push_back({-1, true}); continue; }
            const bool goesUp = rank_[a] < rank_[b];
            place_.push_back({find(std::min(rank_[a], rank_[b]), std::max(rank_[a], rank_[b])), goesUp});
        }
    }

    size_t shortcuts() const { return head_.size(); }
    size_t triangles() const { return tri_.size(); }

    // The hierarchy with one set of prices.
    class Prices {
    public:
        explicit Prices(const LiveHierarchy& h) : h_(h) {}

        // cost(id) is what arc `id` costs now.
        template <class Cost> void customize(const Cost& cost) {
            const size_t m = h_.head_.size();
            cost_.assign(m, {INF, INF});
            via_.resize(m);
            for (size_t id = 0; id < h_.place_.size(); ++id) {
                const auto& p = h_.place_[id];
                if (p.arc < 0) continue;
                const double c = cost(id);
                if (c < cost_[p.arc].dir[p.up]) { cost_[p.arc].dir[p.up] = c; via_[p.arc].dir[p.up] = {(int)id, -1}; }
            }
            const int* t = h_.tri_.data();
            for (int r = 0; r < h_.n_; ++r) {
                const int end = h_.first_[r + 1];
                for (int i = h_.first_[r]; i < end; ++i) {
                    const double in = cost_[i].dir[0], out = cost_[i].dir[1];
                    for (int j = i + 1; j < end; ++j) {
                        const int a = *t++;
                        const double c = in + cost_[j].dir[1], d = cost_[j].dir[0] + out;
                        if (c < cost_[a].dir[1]) { cost_[a].dir[1] = c; via_[a].dir[1] = {i, j}; } // head(i) -> r -> head(j)
                        if (d < cost_[a].dir[0]) { cost_[a].dir[0] = d; via_[a].dir[0] = {j, i}; } // head(j) -> r -> head(i)
                    }
                }
            }
        }

        // Ids of the arcs of the cheapest way from one node to another; false
        // if none costs less than maxCost.
        bool find(int from, int to, double maxCost, std::vector<int>& arcs) const {
            arcs.clear();
            Work& w = work_;
            if ((int)w.f.size() != h_.n_) { w.f.assign(h_.n_, INF); w.b.assign(h_.n_, INF); w.fv.resize(h_.n_); w.bv.resize(h_.n_); }
            int s = h_.rank_[from], t = h_.rank_[to], meet = -1;
            double best = maxCost;
            w.f[s] = 0; w.b[t] = 0;
            // Both climb the same tree, so they meet on the way to the top.
            for (int a = s, b = t; a >= 0 || b >= 0;) {
                if (a >= 0 && (b < 0 || a < b)) { climb(a, w.f, w.fv, 1, best); a = parent(a); }
                else if (b >= 0 && (a < 0 || b < a)) { climb(b, w.b, w.bv, 0, best); b = parent(b); }
                else {
                    const double c = w.f[a] + w.b[a];
                    if (c < best) { best = c; meet = a; }
                    climb(a, w.f, w.fv, 1, best); climb(a, w.b, w.bv, 0, best);
                    a = b = parent(a);
                }
            }
            if (meet >= 0) {
                std::vector<std::pair<int, int>> way; // (arc, lower node it was reached from)
                for (int v = meet; v != s; v = way.back().second) way.push_back({w.fv[v].first, w.fv[v].second});
                for (size_t i = way.size(); i-- > 0;) unpack(way[i].first, 1, arcs);
                for (int v = meet; v != t; v = w.bv[v].second) unpack(w.bv[v].first, 0, arcs);
            }
            for (int a = s; a >= 0; a = parent(a)) w.f[a] = INF;
            for (int b = t; b >= 0; b = parent(b)) w.b[b] = INF;
            return meet >= 0;
        }

    private:
        // Per arc and direction: [1] from its lower to its higher node, [0] back.
        struct Cost { double dir[2]; };
        struct Via { std::pair<int, int> dir[2]; }; // (road-graph arc, -1), or a shortcut: down the first arc, then up the second
        struct Work { std::vector<double> f, b; std::vector<std::pair<int, int>> fv, bv; };
        inline static thread_local Work work_;

        int parent(int r) const { return h_.first_[r] < h_.first_[r + 1] ? h_.head_[h_.first_[r]] : -1; }
        void climb(int r, std::vector<double>& dist, std::vector<std::pair<int, int>>& via, int up, double best) const {
            const double d = dist[r];
            if (d >= best) return;
            for (int i = h_.first_[r]; i < h_.first_[r + 1]; ++i) {
                const double c = d + cost_[i].dir[up];
                if (c < dist[h_.head_[i]]) { dist[h_.head_[i]] = c; via[h_.head_[i]] = {i, r}; }
            }
        }
        void unpack(int arc, int up, std::vector<int>& arcs) const {
            const auto v = via_[arc].dir[up];
            if (v.second < 0) { arcs.push_back(v.first); return; }
            unpack(v.first, 0, arcs);
            unpack(v.second, 1, arcs);
        }

        const LiveHierarchy& h_;
        std::vector<Cost> cost_;
        std::vector<Via> via_;
    };

private:
    int find(int low, int high) const {
        return (int)(std::lower_bound(head_.begin() + first_[low], head_.begin() + first_[low + 1], high) - head_.begin());
    }
    struct Place { int arc; bool up; };
    int n_;
    std::vector<int> rank_, first_, head_, tri_; // tri_: for each two higher neighbours of a node, the arc between them
    std::vector<Place> place_;
};
