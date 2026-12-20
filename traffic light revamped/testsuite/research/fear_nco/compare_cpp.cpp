// Reads planning problems and prints the engine's plans for them. Built and run by compare_cpp.py.
#include <cstdio>
#include <iostream>
#include "../../../backend/engine/traffic/planner.hpp"

int main() {
    int cases; std::cin >> cases;
    while (cases--) {
        double spread; int lights, approaches, n;
        std::cin >> spread >> lights >> approaches >> n;
        std::vector<double> waitingAt(lights, 0.0);
        std::vector<joint::Approach> at(approaches);
        for (auto& a : at) { int light; std::cin >> light >> a.waiting >> a.inflow; if (light >= 0) waitingAt[light] += a.waiting; }
        std::vector<joint::EV> evs(n);
        for (auto& ev : evs) {
            int routes;
            std::cin >> ev.urgency >> ev.due >> ev.lead >> ev.served >> ev.offered >> routes;
            ev.routes.resize(routes);
            for (auto& r : ev.routes) {
                int links; std::cin >> links >> r.rest;
                r.links.resize(links);
                for (auto& l : r.links) std::cin >> l.light >> l.approach >> l.tail >> l.cars >> l.room;
            }
        }
        joint::Planner p; p.spread = spread; p.ruleNodes = joint::MAX_NODES;
        auto plan = p.plan(0.0, evs, at, waitingAt);
        if (plan.cost.risk == joint::NEVER) { puts("none"); continue; }
        printf("%g %.6f %zu", plan.cost.risk, plan.cost.traffic, plan.before.size());
        for (size_t i = 0; i < evs.size(); ++i) {
            printf(" | %d %g %.6f", evs[i].route, evs[i].lead, plan.finish[i]);
            for (auto& v : plan.visits[i]) printf(" %.6f %.6f", v.start, v.arrive);
        }
        printf("\n");
    }
}
