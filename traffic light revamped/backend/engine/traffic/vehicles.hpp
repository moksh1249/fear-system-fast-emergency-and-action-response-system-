#pragma once

// Vehicles, routing, and car-following (IDM) physics for the "traffic light
// revamped" simulation engine (backend/engine/traffic/sim_engine.cpp). Depends on
// road_graph.hpp for the map model but deliberately knows nothing about
// redlights.hpp/RedlightController/AutoWeightBoard - a Vehicle only ever
// tracks its OWN "am I currently showing the Auto/Density-mode green dot"
// state (autoDotOn/autoDotSince, set by sim_engine.cpp's main loop from the
// gate outcome); it never calls into the signal-control layer itself.
// sim_engine.cpp's main loop is the only code that reads a Vehicle's state
// to feed AutoWeightBoard/build an EmergencyReport - see redlights.hpp's own
// header comment for why that boundary exists.

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <functional>
#include <optional>
#include <limits>
#include <queue>
#include <string>
#include <unordered_map>
#include <utility>
#include <vector>

#include "../common/json.hpp"
#include "../routes/ch_graph.hpp"
#include "road_graph.hpp"

// Local, self-contained (no M_PI dependency - not guaranteed available
// without a compiler-specific define) - see visionCone's bearing wraparound.
static constexpr double PI = 3.14159265358979323846;

struct RouteStep { bool isJunction; int edgeIndex; double length; };

// The RoadGraph node index a step ENDS at, regardless of whether it's a
// chain or junction edge - used by emergency dispatch (see sim_engine.cpp's
// handleCommand::triggerEmergency and its main loop's edge-transition step)
// to splice a fresh route on from wherever a vehicle currently is.
static int stepToNode(const RoadGraph& rg, const RouteStep& s) {
    return s.isJunction ? rg.junctionEdges[s.edgeIndex].to : rg.chainEdges[s.edgeIndex].to;
}

static std::string stripDirectionSuffix(const std::string& id) {
    if (id.size() > 4 && id.compare(id.size() - 4, 4, "#fwd") == 0) return id.substr(0, id.size() - 4);
    if (id.size() > 4 && id.compare(id.size() - 4, 4, "#bwd") == 0) return id.substr(0, id.size() - 4);
    return id;
}

// A plain existing node id can seed up to three CH graph entries: the id
// itself, and (for an interior vertex of a DIVIDED road - see
// ch_preprocess.cpp's #fwd/#bwd splitting, road_graph.hpp's own file header)
// its directional twins, which is where such a vertex's real edges actually
// live - the plain id alone can be a degree-0 dead end there. Mirrors
// ch_query.cpp's own buildSeeds() for the non-virtual case exactly (this
// project's vehicles.json start/end are always plain node ids, never a
// mid-road virtual point, so that's the only case this needs).
static std::vector<ChSeed> plainNodeSeeds(const ChGraph& chg, const std::string& nodeId) {
    std::vector<ChSeed> seeds;
    auto tryAdd = [&](const std::string& id) {
        auto it = chg.indexOf.find(id);
        if (it != chg.indexOf.end()) seeds.push_back({it->second, 0.0});
    };
    tryAdd(nodeId);
    tryAdd(nodeId + "#fwd");
    tryAdd(nodeId + "#bwd");
    return seeds;
}

// A shortest path may cross one junction as two hops (arm A to B, then B to
// C) because the costs tie or the second turn looks cheaper. Nobody drives
// that: they would stop in the middle for the light they just passed. Joins
// such hops into the one direct crossing.
static void joinJunctionHops(const RoadGraph& rg, std::vector<RouteStep>& steps) {
    std::vector<RouteStep> out;
    for (const RouteStep& s : steps) {
        if (!out.empty() && s.isJunction && out.back().isJunction
            && rg.junctionEdges[s.edgeIndex].junctionIdx == rg.junctionEdges[out.back().edgeIndex].junctionIdx) {
            int from = rg.junctionEdges[out.back().edgeIndex].from, to = rg.junctionEdges[s.edgeIndex].to;
            out.pop_back();
            if (from == to) continue;
            for (const OutEdgeRef& oe : rg.outAdj[from])
                if (oe.isJunction && rg.junctionEdges[oe.index].to == to) { out.push_back({true, oe.index, rg.junctionEdges[oe.index].lengthM}); break; }
            continue;
        }
        out.push_back(s);
    }
    steps = std::move(out);
}

// Route computation via the existing CH query engine, run in-process (never
// shells out - that wouldn't scale to spawning up to 10k vehicles). Used for
// a vehicle's initial spawn-time route and for emergency-dispatch splicing
// (see sim_engine.cpp's handleCommand::triggerEmergency) - both genuinely
// want the STATIC shortest path (an ambulance mid-response isn't rerouting
// around traffic, and a spawn has no live data yet anyway). See
// LiveRouter (live_routes.hpp) for the live-traffic-aware version an ordinary
// vehicle's periodic reroute uses instead. See road_graph.hpp's file header
// for why every hop is guaranteed resolvable against RoadGraph.
static std::vector<RouteStep> resolveRoute(const RoadGraph& rg, const ChGraph& chg, const std::string& startId, const std::string& endId, std::string& err) {
    std::vector<ChSeed> ss = plainNodeSeeds(chg, startId);
    std::vector<ChSeed> es = plainNodeSeeds(chg, endId);
    if (ss.empty() || es.empty()) { err = "start/end node not in CH graph"; return {}; }
    ChQueryResult res = runChQuery(chg, ss, es, false);
    if (!res.found) { err = "no route found between " + startId + " and " + endId; return {}; }

    std::vector<int> rgPath;
    rgPath.reserve(res.path.size());
    for (int idx : res.path) {
        std::string id = stripDirectionSuffix(chg.id[idx]);
        auto it = rg.indexOf.find(id);
        if (it == rg.indexOf.end()) { err = "path node not in road graph: " + id; return {}; }
        if (!rgPath.empty() && rgPath.back() == it->second) continue; // collapsed #fwd/#bwd no-op hop
        rgPath.push_back(it->second);
    }

    std::vector<RouteStep> steps;
    steps.reserve(rgPath.size());
    for (size_t k = 0; k + 1 < rgPath.size(); ++k) {
        int u = rgPath[k], v = rgPath[k + 1];
        bool found = false;
        for (auto& oe : rg.outAdj[u]) {
            if (oe.isJunction) {
                const JunctionEdge& je = rg.junctionEdges[oe.index];
                if (je.to == v) { steps.push_back({true, oe.index, je.lengthM}); found = true; break; }
            } else {
                const ChainEdge& ce = rg.chainEdges[oe.index];
                if (ce.to == v) { steps.push_back({false, oe.index, ce.lengthM}); found = true; break; }
            }
        }
        if (!found) { err = "CH path hop not resolvable in road graph (" + rg.nodeId[u] + " -> " + rg.nodeId[v] + ")"; return {}; }
    }
    joinJunctionHops(rg, steps);
    return steps;
}

// Live-traffic-aware routing ("the CH path is a suggestion, not gospel" -
// see sim_engine.cpp's reroute step, Vehicle::destNodeId/nextRerouteAt). A
// plain Dijkstra directly over RoadGraph's own adjacency (rg.outAdj) -
// deliberately NOT through backend/engine/routes's contraction-hierarchy shortcuts,
// which are only valid for the STATIC weights ch_preprocess.cpp baked in at
// preprocess time (free-flow speed limits); reweighting them live would
// silently produce wrong shortest paths, since a shortcut edge represents a
// whole precomputed subpath under the OLD weights. This is a full graph
// search rather than a bounded/local one - correctness over cleverness -
// but it's only ever called a few times per minute per vehicle, staggered
// (see nextRerouteAt), on a graph of a few tens of thousands of nodes, so a
// plain priority-queue Dijkstra with early-exit on reaching the destination
// is comfortably fast enough without needing an A* heuristic. Returns the
// same RouteStep shape resolveRoute does, so callers splice it on exactly
// the same way handleCommand::triggerEmergency already does.
// Same live-traffic edge cost LiveRouter uses internally,
// hoisted out so a caller can also price an EXISTING route's remaining
// steps on the same scale (see liveWeightedRemainingCost) - what makes it
// possible to ask "is switching actually worth it", not just "does the
// alternative look nonzero-better".
static double liveEdgeCost(const RoadGraph& rg, bool isJunction, int edgeIndex, const std::vector<float>* liveSpeeds = nullptr) {
    if (isJunction) {
        const JunctionEdge& je = rg.junctionEdges[edgeIndex];
        return je.lengthM / std::max(0.1, je.speedMps);
    }
    const ChainEdge& ce = rg.chainEdges[edgeIndex];
    const std::vector<float>& live = liveSpeeds ? *liveSpeeds : rg.chainEdgeLiveSpeed;
    double liveSpeed = (size_t)edgeIndex < live.size() ? (double)live[edgeIndex] : ce.freeFlowSpeedMps;
    // Floored, not infinite: a jam is strongly penalized, never impossible.
    // The floor is low (0.25 m/s, a queue creeping forward) so that standing
    // traffic costs what it really does: at the old 2 m/s a stopped 17 m link
    // looked like 8.5 s of delay, nobody stuck in a gridlocked one-way ring
    // ever found it worth taking another exit, and the ring never cleared.
    // Capped at 1.5x the limit, the fastest LiveRouter's estimate allows for.
    return ce.lengthM / std::max(0.25, std::min(liveSpeed, 1.5 * ce.freeFlowSpeedMps));
}

// Live-weighted cost of an already-resolved route's steps from fromIdx
// onward - used by sim_engine.cpp's reroute step to compare "stick with the
// current plan" against a freshly-queried LiveRouter on the exact
// same scale, since both are priced with liveEdgeCost.
static double liveWeightedRemainingCost(const RoadGraph& rg, const std::vector<RouteStep>& route, size_t fromIdx) {
    double cost = 0.0;
    for (size_t k = fromIdx; k < route.size(); ++k) cost += liveEdgeCost(rg, route[k].isJunction, route[k].edgeIndex);
    return cost;
}

// Nearest RoadGraph node with at least one outgoing edge (a real routable
// point, not e.g. a lone building-corner node with no road attached) to a
// clicked map point - used to turn an emergency-dispatch click's world x/y
// (see sim_engine.cpp's handleCommand::triggerEmergency) into a real
// start/end node for resolveRoute. Plain linear scan over this map's ~15k
// nodes: only ever called on a manual dispatch click, not a per-tick hot
// path, so no spatial index is worth the complexity.
static std::string nearestRoutableNodeId(const RoadGraph& rg, double x, double y) {
    int best = -1;
    double bestD2 = 1e30;
    for (size_t i = 0; i < rg.nodeId.size(); ++i) {
        if (rg.outAdj[i].empty()) continue;
        double dx = rg.nodeX[i] - x, dy = rg.nodeY[i] - y;
        double d2 = dx * dx + dy * dy;
        if (d2 < bestD2) { bestD2 = d2; best = (int)i; }
    }
    return best >= 0 ? rg.nodeId[best] : std::string();
}

// ---------------------------------------------------------------------------
// Live-vehicle GPS -> road-graph snap (see sim_engine.cpp's handleCommand
// liveVehicleUpdate). The snapped vehicle is placed in the middle of its own
// carriageway: consumer GPS (commonly 3-5m+) cannot tell which ~3m lane it is
// in, so pretending otherwise would be false precision.
// A plain O(edges) scan, same reasoning as nearestRoutableNodeId above: this
// only runs once per incoming GPS fix (a few times a minute per vehicle at
// most), never a per-tick hot path.
// ---------------------------------------------------------------------------

struct EdgeSnap {
    bool found = false;
    bool isJunction = false;
    int edgeIndex = -1;
    double distAlongEdge = 0.0;       // of the FRONT bumper
    double offRoadM = 1e30; // straight-line distance from the point to the snapped edge
};

static EdgeSnap nearestEdgeSnap(const RoadGraph& rg, double x, double y, const double* headingDeg = nullptr) {
    EdgeSnap best;
    double bestScore = 1e30;
    auto consider = [&](bool isJunction, int idx, int fromNode, int toNode, double lengthM) {
        double fx = rg.nodeX[fromNode], fy = rg.nodeY[fromNode];
        double tx = rg.nodeX[toNode], ty = rg.nodeY[toNode];
        double ex = tx - fx, ey = ty - fy;
        double segLen2 = ex * ex + ey * ey;
        double t = segLen2 > 1e-9 ? ((x - fx) * ex + (y - fy) * ey) / segLen2 : 0.0;
        t = std::max(0.0, std::min(1.0, t));
        double px = fx + ex * t, py = fy + ey * t;
        double score = dist2d(x, y, px, py);
        // A reported course, when present, breaks the tie between a divided
        // road's two directional edges (they share the same centerline
        // geometry, so plain nearest-point distance alone can't tell them
        // apart) - an edge pointing roughly opposite the reported heading is
        // heavily penalized rather than ruled out entirely, so this still
        // degrades gracefully to plain-nearest when every candidate is a
        // similarly poor heading match (e.g. a vehicle stopped at a sharp turn).
        if (headingDeg && segLen2 > 1e-9) {
            double edgeBearing = std::atan2(ex, ey) * 180.0 / PI; // clockwise from north, matching GPS course convention (x=east, y=north)
            if (edgeBearing < 0) edgeBearing += 360.0;
            double diff = std::fabs(*headingDeg - edgeBearing);
            if (diff > 180.0) diff = 360.0 - diff;
            if (diff > 100.0) score += 1e6;
        }
        if (score < bestScore) {
            bestScore = score;
            best.found = true;
            best.isJunction = isJunction;
            best.edgeIndex = idx;
            best.distAlongEdge = std::max(0.0, std::min(lengthM, t * lengthM));
            best.offRoadM = dist2d(x, y, px, py);
        }
    };
    for (size_t i = 0; i < rg.chainEdges.size(); ++i) {
        const ChainEdge& ce = rg.chainEdges[i];
        consider(false, (int)i, ce.from, ce.to, ce.lengthM);
    }
    for (size_t i = 0; i < rg.junctionEdges.size(); ++i) {
        const JunctionEdge& je = rg.junctionEdges[i];
        consider(true, (int)i, je.from, je.to, je.lengthM);
    }
    return best;
}

// Builds a live vehicle's synthetic "route" from a fresh GPS snap: always the
// snapped edge itself, plus the junction crossing it leads into, if any. The
// vehicle never drives along it (see Vehicle::externallyTracked); the second
// step is what lets a live vehicle waiting at a light count towards that
// approach. GPS cannot tell which way the driver means to turn, so straight
// on is assumed.
static std::vector<RouteStep> liveVehicleRouteFromSnap(const RoadGraph& rg, const EdgeSnap& snap) {
    std::vector<RouteStep> route;
    if (!snap.found) return route;
    double len = snap.isJunction ? rg.junctionEdges[snap.edgeIndex].lengthM : rg.chainEdges[snap.edgeIndex].lengthM;
    route.push_back({snap.isJunction, snap.edgeIndex, len});
    if (snap.isJunction) return route; // already mid-junction - no further lookahead needed
    int toNode = rg.chainEdges[snap.edgeIndex].to;
    int fallbackIdx = -1;
    for (const OutEdgeRef& oe : rg.outAdj[toNode]) {
        if (!oe.isJunction) continue;
        if (fallbackIdx < 0) fallbackIdx = oe.index;
        if (rg.junctionEdges[oe.index].movement == "through") {
            route.push_back({true, oe.index, rg.junctionEdges[oe.index].lengthM});
            return route;
        }
    }
    if (fallbackIdx >= 0) route.push_back({true, fallbackIdx, rg.junctionEdges[fallbackIdx].lengthM});
    return route;
}

struct TypeProfile { double aMax, bComfort, headwayT, minGap; };

// What the VEHICLE can do, for an average driver. The driver's own character
// (DriverProfile below) then stretches or tightens every one of these.
static const TypeProfile& profileFor(const std::string& type) {
    static const std::unordered_map<std::string, TypeProfile> table = {
        {"car", {2.8, 3.0, 1.0, 1.5}},
        {"motorcycle", {4.0, 3.5, 0.7, 1.0}},
        {"bus", {1.4, 2.0, 1.5, 2.5}},
        {"truck", {1.2, 2.0, 1.5, 2.5}},
        {"ambulance", {3.2, 3.5, 0.9, 1.6}},
        // Firetruck: heavy and not especially nimble (lower aMax/bComfort
        // than a car), but still an urgent responder - slightly tighter
        // headway than an ordinary truck, wider minGap than a car/ambulance
        // since its own length makes a tight gap riskier to matter as much.
        {"firetruck", {1.8, 2.2, 1.2, 2.2}},
        // Police: the most aggressive profile of the 3 (pursuit-tuned) -
        // tighter headway and higher accel than even the ambulance.
        {"police", {3.6, 3.8, 0.85, 1.3}},
    };
    auto it = table.find(type);
    return it != table.end() ? it->second : table.at("car");
}

// Vehicle types capable of being dispatched to an emergency incident (see
// sim_engine.cpp's triggerEmergency/dispatchIncident) - deliberately an
// ALLOWLIST, not "anything that isn't car/bus/etc", so adding a new
// ordinary vehicle type later never accidentally makes it dispatchable.
static bool isEmergencyCapable(const std::string& vehicleType) {
    return vehicleType == "ambulance" || vehicleType == "firetruck" || vehicleType == "police";
}

struct TripSpec {
    int id;
    std::string vehicleType, startNodeId, endNodeId;
    double length, width, maxSpeedKmh, accelMps2;
    // Present only for the frontend's click-a-vehicle-to-inspect detail
    // panel (see sim_engine.cpp's buildVehicleInfoJson) - never consumed by
    // the physics/routing here, so no default beyond "field absent" matters.
    double aggressiveness = -1.0, calmness = -1.0; // 0..1, optional; derived from the trip when absent - see makeDriver
    double height = -1.0, weightKg = -1.0, driverAge = -1.0, responseTimeSec = -1.0;
    std::string homeAmenityId, homeDepotName; // empty = not an emergency-capable type / no depot assigned
    // A day of traffic (generate_vehicles.py): when the trip is due to leave,
    // seconds after the start of the run (-1 = whenever there is room), why
    // it is made, and who makes it - the same person drives out and back.
    double departSec = -1.0;
    std::string purpose;
    int personId = -1;
    bool emergency = false; // dispatched to an incident: drives there, then back to homeAmenityId
};

// Reads the trips one at a time: a day can hold millions. `rest` receives the
// file's other contents ("meta").
static std::vector<TripSpec> loadTrips(const std::string& path, JsonValue& rest) {
    std::vector<TripSpec> out;
    const std::string text = chReadFile(path);
    rest = JsonParser(text).parseStreaming("vehicles", [&](const JsonValue& v) {
        TripSpec t;
        t.id = (int)v.num("id").value_or(0);
        t.vehicleType = v.str("vehicleType").value_or("car");
        t.startNodeId = v.str("startNodeId").value_or("");
        t.endNodeId = v.str("endNodeId").value_or("");
        t.length = v.num("length").value_or(4.5);
        t.width = v.num("width").value_or(1.8);
        t.maxSpeedKmh = v.num("maxSpeedKmh").value_or(140.0);
        t.accelMps2 = v.num("accelMps2").value_or(-1.0); // -1 = not present, fall back to profileFor's type default
        t.height = v.num("height").value_or(-1.0);
        t.weightKg = v.num("weightKg").value_or(-1.0);
        t.driverAge = v.num("driverAge").value_or(-1.0);
        t.aggressiveness = v.num("aggressiveness").value_or(-1.0);
        t.calmness = v.num("calmness").value_or(-1.0);
        t.responseTimeSec = v.num("responseTimeSec").value_or(-1.0);
        t.homeAmenityId = v.str("homeAmenityId").value_or("");
        t.homeDepotName = v.str("homeDepotName").value_or("");
        t.departSec = v.num("departSec").value_or(-1.0);
        t.purpose = v.str("purpose").value_or("");
        t.personId = (int)v.num("personId").value_or(t.id);
        const JsonValue* em = v.find("emergency");
        t.emergency = em && em->type == JsonValue::Type::Bool && em->boolVal && isEmergencyCapable(t.vehicleType);
        out.push_back(std::move(t));
    });
    if (out.empty()) throw std::runtime_error("no trips in " + path);
    return out;
}

// ---------------------------------------------------------------------------
// Who is driving. Two independent traits describe every driver for the whole
// trip, and everything else about their behaviour follows from them:
//
//   aggressiveness - how hard they push: speed, following distance, size of
//     gap they accept, how small an advantage is worth a lane change.
//   calmness - how well they cope with delay: an uncalm driver's frustration
//     grows while held up and makes them act more aggressively until traffic
//     flows again; a calm driver also lets others merge.
//
// Seeded from the person (or, failing that, the trip id), so the same person
// always drives the same way.
// ---------------------------------------------------------------------------
struct DriverProfile {
    double aggressiveness = 0.5, calmness = 0.5;
    double speedFactor = 1.0;       // of the speed limit
    double visionRangeM = 80.0;     // how far ahead they take traffic in
    double visionHalfAngle = 1.05;  // half the visual cone while driving, radians
    double visionCos = std::cos(1.05); // and its cosine
    double reactionSec = 1.0;       // moving off after a light or gap opens
    double laneBias = 0.0;          // habitual position within the lane, -1..1
};

static double hash01(uint32_t id, uint32_t salt) {
    uint32_t h = id * 2654435761u ^ (salt * 0x9E3779B9u + 0x7F4A7C15u);
    h ^= h >> 16; h *= 0x85EBCA6Bu; h ^= h >> 13; h *= 0xC2B2AE35u; h ^= h >> 16;
    return h / 4294967295.0;
}

static DriverProfile makeDriver(const TripSpec& trip) {
    TripSpec t = trip;
    if (trip.personId >= 0) t.id = trip.personId;
    auto clamp01 = [](double v) { return std::max(0.0, std::min(1.0, v)); };
    auto bell = [&](uint32_t salt) { return (hash01(t.id, salt) + hash01(t.id, salt + 1) + hash01(t.id, salt + 2)) / 3.0; }; // 0..1, mean 0.5
    double mean = 0.5;
    if (t.vehicleType == "motorcycle") mean = 0.62;
    else if (t.vehicleType == "bus" || t.vehicleType == "truck") mean = 0.38;
    else if (isEmergencyCapable(t.vehicleType)) mean = 0.6;
    if (t.driverAge > 0) mean += std::max(-0.15, std::min(0.12, (38.0 - t.driverAge) * 0.006)); // younger drivers push harder on average
    DriverProfile d;
    d.aggressiveness = t.aggressiveness >= 0 ? clamp01(t.aggressiveness) : clamp01(mean + (bell(1) - 0.5) * 1.5);
    d.calmness = t.calmness >= 0 ? clamp01(t.calmness) : clamp01(0.55 + (bell(11) - 0.5) * 1.6 - 0.3 * (d.aggressiveness - 0.5));
    d.speedFactor = 0.84 + 0.30 * d.aggressiveness + 0.06 * (hash01(t.id, 21) - 0.5);
    if (t.vehicleType == "bus" || t.vehicleType == "truck") d.speedFactor *= 0.85;
    d.visionRangeM = 65.0 + 50.0 * hash01(t.id, 22);
    d.visionHalfAngle = 0.95 + 0.25 * hash01(t.id, 23);
    d.visionCos = std::cos(d.visionHalfAngle);
    d.reactionSec = t.responseTimeSec > 0 ? std::max(0.4, std::min(2.0, t.responseTimeSec)) : 1.3 - 0.6 * d.aggressiveness;
    d.laneBias = 2.0 * hash01(t.id, 24) - 1.0;
    return d;
}

// What a driver is doing right now, for the map's vehicle panel.
enum class Act { Cruising, Following, RedLight, GivingWay, Crossing, ChangingLane, Overtaking, NoRoomAhead, MakingWay };

// One trip through one junction: the curve driven and how far along it the
// front bumper is. `prog` keeps counting after the front has left, until the
// tail has cleared too.
struct Crossing {
    bool valid = false;
    size_t idx = 0;        // route step
    int junction = -1, edge = -1;
    double latIn = 0, latOut = 0, prog = 0, enteredAt = 0;
    JPath path;
};

// Running totals for one trip, for the test-suite report (day_report.hpp).
struct TripRecord {
    double distM = 0, crawlSec = 0, stoppedSec = 0, redWaitSec = 0, freeFlowSec = 0;
    int stops = 0;
    int lastJunctionStep = -1; // route step of the last junction counted as driven through
    bool moving = false;
};

struct Vehicle {
    // Replaces the route from the next step on. The junction noted as next may
    // not be on the new one; it is looked up again when the vehicle moves.
    template <typename Steps> void takeRoute(const Steps& steps) {
        route.resize(routeIdx + 1);
        route.insert(route.end(), steps.begin(), steps.end());
        if (nextJ >= route.size() || !route[nextJ].isJunction) nextJ = 0;
    }

    // First what is looked at for every vehicle on every tick, the driver's own
    // and what others see of it: together it fits a few cache lines. The comments
    // further down explain the less obvious ones where their group is.
    double distAlongEdge = 0.0;
    double speed = 0.0;
    double accel = 0.0;
    bool active = false;
    double lat = 0.0, latTarget = 0.0, latVel = 0.0;
    double length = 4.5, width = 1.8, maxSpeedMps = 38.9;
    std::vector<RouteStep> route;
    size_t routeIdx = 0;
    size_t nextJ = 0;                 // route step, 0 = none near
    double nodeDist = 1e9, stopDist = 1e9; // front bumper to the junction node / stop line
    int blinker = 0;                  // +1 left, -1 right while moving across
    bool overtaking = false;          // out on the oncoming side
    bool headOn = false;              // stopped by somebody coming the other way
    bool admitted = false;            // has the right to cross
    bool redAhead = false;
    bool inCrossing = false;          // any part of it still in a junction: one of `cross` is valid
    bool emergency = false;
    int emergencyPhase = 0;
    bool externallyTracked = false;
    double stoppedDurationSec = 0.0;
    int id = -1;
    int tripIdx = -1;                 // which TripSpec this slot is driving (-1 for a GPS-tracked vehicle)
    double fx = 0, fy = 0, rx = 0, ry = 0, cx = 0, cy = 0, heading = 0; // on the map: front and rear bumper, centre
    double placedDist = -1.0, placedLat = 0.0; size_t placedIdx = 0;    // where it was when those were worked out (-1: redo them)
    TripRecord rec;
    std::string vehicleType;
    double aMax = 2.5, bComfort = 3.0, headwayT = 1.4, minGap = 2.0;
    DriverProfile driver;
    double frustration = 0.0;         // 0..1, builds up while held back - see DriverProfile
    Act act = Act::Cruising;
    int heldBy = -1;                  // vehicle that made the driver give way, for diagnostics

    // Position across the road: metres from the centre of this direction's
    // carriageway, + = left. Moves continuously towards latTarget.
    double nextLaneEvalAt = 0.0;      // next time the driver reconsiders their position
    int overtakeVi = -1;
    double wedged = 0.0;              // seconds spent face to face with somebody who cannot move either

    // Next junction ahead, refreshed every tick (see TrafficModel::planJunctions)
    double goAt = 0.0;                // reaction delay after being admitted
    double junctionSpeed = 1e9;

    double spawnSimTime = 0.0;
    double waitTimeSec = 0.0;
    double arrivalAtStopLineTime = -1.0;

    // Emergency dispatch ("emergency state" toggle, set by either a manual
    // triggerEmergency or an auto dispatchIncident - see sim_engine.cpp's
    // handleCommand) - independent of isEmergencyCapable(vehicleType) alone,
    // per the "currently responding" flag the project's own status notes
    // called for: a plain, non-dispatched ambulance/firetruck/police trip
    // does NOT get preemption, only one actually dispatched to an incident
    // does. emergencyPhase: 0 = not responding, 1 = en route to the
    // incident, 2 = incident reached, en route to the home depot - see
    // sim_engine.cpp's main loop edge-transition step for how a vehicle
    // moves from phase 1 to 2 instead of just ending its trip.
    double dispatchTime = -1.0, incidentArrivalTime = -1.0;
    std::string homeAmenityId; // copied from TripSpec at spawn - depot lookup for the phase 1->2 handoff

    // Auto/Density mode's queue dot: on while stopped in a queue for a light
    // that is not green for this approach; autoDotSince is when THIS vehicle
    // started queuing. Feeds AutoWeightBoard.
    bool autoDotOn = false;
    double autoDotSince = -1.0;

    // Live-traffic rerouting ("the CH path is a suggestion, not gospel" -
    // see sim_engine.cpp's reroute step and live_routes.hpp).
    // destNodeId is copied from TripSpec at spawn so a mid-trip reroute
    // always still terminates at the originally-planned destination - it
    // never invents a new trip, only a fresh PATH to the same one.
    // nextRerouteAt/nextStuckRerouteAt are staggered per-vehicle at spawn so
    // the whole fleet doesn't hit LiveRouter in the same
    // tick; nextStuckRerouteAt additionally throttles the stuck-triggered
    // immediate reroute (see sim_engine.cpp's stuck-detection step) so a
    // vehicle stuck with genuinely no better alternative doesn't retry every
    // single tick.
    std::string destNodeId;
    double nextRerouteAt = 0.0;
    double nextStuckRerouteAt = 0.0;

    bool warned = false;              // told that an emergency vehicle is coming up behind (TrafficModel::warnAhead)
    bool ncoTold = false;             // has been advised to avoid a road an emergency vehicle needs (nco.hpp)

    // Stuck-vehicle tracking (>5s spent below near-zero speed) - see
    // sim_engine.cpp's integrate step for stoppedDurationSec's accumulation
    // and buildStateJson's "stk"/stuckNow/stuckTotal reporting. stuckCounted
    // latches so the once-ever "stuckTotal" tally counts distinct vehicles
    // that were EVER stuck, not repeated stop/go episodes at the same light.
    bool stuckCounted = false;

    // Live-tracked ("real") vehicle: position only ever comes from GPS fixes
    // (handleCommand's liveVehicleUpdate), never from the driver model. Other
    // drivers and density signals still see and react to it.
    std::string externalVehicleId;
    double lastReportedLat = 0.0, lastReportedLon = 0.0;
    double lastGpsUpdateSimTime = -1e18;

    // Last the big ones, only needed near a junction.
    double planOut = 0.0;             // where across the exit road the intended path comes out
    JPath plan;                       // intended path through the next junction
    int planEdge = -1; double planLatIn = 0.0, planLatOut = 0.0; // what it was drawn for
    Crossing cross[2];                // [0] latest junction, [1] the one before (its tail may still be in it)
};
