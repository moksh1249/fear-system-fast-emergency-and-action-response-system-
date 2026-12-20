#pragma once

// Road network model for the "traffic light revamped" simulation engine
// (backend/engine/traffic/sim_engine.cpp) - the map/graph data BOTH vehicles.hpp
// (routing/physics) and sim_engine.cpp's own main loop (junction
// arbitration) read, built once at startup and never mutated except for
// each JunctionInfo's own density-signal state. Deliberately
// depends on redlights.hpp only for the static SignalConfig/
// RedlightGroupConfig types (a junction's own configuration is map data);
// it does NOT depend on vehicles.hpp - nothing here knows a Vehicle or
// RouteStep exists, keeping the dependency graph one-directional:
// redlights.hpp <- road_graph.hpp <- vehicles.hpp <- sim_engine.cpp.
//
// Domain note this file MUST stay in lockstep with: real junctions in this
// map format are NOT shared node ids - osm_to_json.py pulls every road's end
// back a couple of metres from the junction it meets and tags all those
// pulled-back endpoints with a shared tags.join_group (a small clique per
// junction). backend/engine/routes/ch_preprocess.cpp's own header comment documents
// this and builds its routing graph the same way; RoadGraph below
// deliberately mirrors that exact topology (chain edges along each way +
// junction clique edges from shared join_group) so that every hop in a CH
// query's unpacked path is guaranteed to resolve to a real edge here - see
// vehicles.hpp's resolveRoute()'s "CH path hop not resolvable" error, which
// would only ever fire if this graph drifted out of sync with
// ch_preprocess.cpp's rules. (Unlike ch_preprocess.cpp, this file does NOT
// need the divided-road #fwd/#bwd twin-node splitting - that only existed to
// keep the CH's OWN search from switching carriageway mid-way; once a path
// is fully resolved, walking it by real node id is equivalent and simpler
// here.)

#include <algorithm>
#include <cmath>
#include <iostream>
#include <optional>
#include <stdexcept>
#include <string>
#include <tuple>
#include <unordered_map>
#include <unordered_set>
#include <vector>

#include "../common/json.hpp"
#include "redlights.hpp"

static double dist2d(double ax, double ay, double bx, double by) {
    double dx = ax - bx, dy = ay - by;
    return std::sqrt(dx * dx + dy * dy);
}

// ---------------------------------------------------------------------------
// Domain rules shared with backend/engine/routes/ch_preprocess.cpp's buildGraph() - kept
// as an intentional, documented duplication (see file header) rather than a
// shared header, since ch_preprocess.cpp's own Graph type has no room for the
// richer per-edge metadata (wayId, lanes, highway class) this file needs and
// is explicitly "permanent, standalone routing infrastructure" not meant to
// be reshaped for a second consumer. If either copy's rules change, the
// other must change with it.
// ---------------------------------------------------------------------------

static bool isRoutableHighway(const std::string& hw) {
    static const std::unordered_set<std::string> excluded = {
        "footway", "path", "steps", "track", "cycleway", "pedestrian",
        "bridleway", "construction", "proposed", "platform", "elevator",
        "corridor", "razed", "raceway",
    };
    if (hw.empty()) return false;
    return excluded.find(hw) == excluded.end();
}

static double fallbackSpeedKmh(const std::string& hw) {
    static const std::unordered_map<std::string, double> table = {
        {"motorway", 90}, {"trunk", 60}, {"primary", 60}, {"secondary", 60},
        {"tertiary", 60}, {"unclassified", 60},
        {"motorway_link", 45}, {"trunk_link", 30}, {"primary_link", 30},
        {"secondary_link", 30}, {"tertiary_link", 30},
        {"residential", 35}, {"living_street", 27}, {"service", 35},
    };
    auto it = table.find(hw);
    return it != table.end() ? it->second : 30.0;
}

static double parseSpeedTag(const std::optional<std::string>& s) {
    if (!s) return -1.0;
    try {
        size_t pos = 0;
        double v = std::stod(*s, &pos);
        return v > 0 ? v : -1.0;
    } catch (...) {
        return -1.0;
    }
}

// New in this file (ch_preprocess.cpp has no concept of this - CH routing
// only cares about travel time, not who yields to whom): a coarse road-class
// priority ranking used by unsignalized-junction arbitration in
// sim_engine.cpp's main loop. Higher wins.
static int highwayPriorityRank(const std::string& hw) {
    static const std::unordered_map<std::string, int> table = {
        {"motorway", 6}, {"motorway_link", 6},
        {"trunk", 5}, {"trunk_link", 5},
        {"primary", 4}, {"primary_link", 4},
        {"secondary", 3}, {"secondary_link", 3},
        {"tertiary", 2}, {"tertiary_link", 2},
        {"unclassified", 1}, {"residential", 1}, {"living_street", 1}, {"service", 1},
    };
    auto it = table.find(hw);
    return it != table.end() ? it->second : 0;
}

static constexpr double TURN_SPEED_MPS = 15.0 / 3.6;         // matches ch_preprocess.cpp's TURN_SPEED_KMH
static constexpr double DEFAULT_LANE_WIDTH_M = 3.2;           // matches front-end/js/core/settings.js's Config.defaultLaneWidth - a way's own tags.lane_width (see buildRoadGraph) overrides this exactly as map-core.js's wayPhysicalWidth does
// A vehicle's effective priority at an unsignalized junction climbs the
// longer it's waited (see sim_engine.cpp's main loop step 3), so a low-class
// approach isn't starved forever behind a busier cross-street - a real,
// impatient driver eventually just goes. This is also what makes the
// simulation useful for spotting where a real traffic light is needed: a
// junction that still backs up even with drivers this willing to push in is
// a genuine candidate, not an artifact of overly-polite simulated drivers.
static constexpr double IMPATIENCE_SEC = 6.0;
// Shortest distance between a stop line and the junction node it guards. Wide
// crossings push it further back - see buildLaneGeometry's stopSetbackM.
static constexpr double STOP_LINE_SETBACK_M = 1.5;
static constexpr double STOP_LINE_MAX_SETBACK_M = 12.0;
// Minimum clearance a route's first edge/lane must have near position 0
// before a new trip is allowed to spawn onto it - see vehicles.hpp/
// sim_engine.cpp's spawn step. Sized to comfortably clear even a long
// truck/bus, not just a car.
static constexpr double SPAWN_CLEARANCE_M = 10.0;

// New in this file: classifies a turn at a junction as "through" (straight
// or the traffic-keeps-left-side turn, which in this left-hand-traffic map -
// see osm_to_json.py's project(), x east-positive/y north-positive, and this
// map's real-world location - never crosses oncoming traffic) or "right"
// (crosses oncoming traffic, needs the dedicated protected lamp) - matching
// the two lamps front-end/js/core/redlight.js's paired4way scheme actually has. The
// source project never needed this itself (a human places lamps by hand in
// the editor); this is a geometric convention this file introduces so a
// simulated vehicle's actual turn can be matched to the right lamp. A CCW
// turn from the arrival direction to the departure direction is a left turn
// (through-compatible); anything meaningfully CW is a right turn. A small
// epsilon avoids misclassifying a nearly-straight move as "right" from
// floating-point noise.
// The u-turn check comes first and uses the dot product directly: near
// dot=-1 (arrival and departure nearly opposite) the cross-product's SIGN is
// dominated by floating-point noise, which used to misclassify u-turns as
// "right" or "through" at random - a real bug, not just cosmetic, since
// movement also drives the signal-timing lookup (see redlights.hpp's
// getPairedColor) and, now, lane choice (see TrafficModel's
// steer() in traffic_model.hpp). U-turns happen at this map's divided roads, where the
// two carriageways are separate ways that still share a join_group at the
// crossing point.
static std::string classifyMovement(double arrDirX, double arrDirY, double depDirX, double depDirY) {
    double dot = arrDirX * depDirX + arrDirY * depDirY;
    if (dot < -0.7) return "uturn";
    double cross = arrDirX * depDirY - arrDirY * depDirX;
    double angle = std::atan2(cross, dot);
    return (angle < -0.1) ? "right" : "through";
}

// The physical speed a vehicle can carry through a junction crossing depends
// on how sharp the turn is, not just the junction's approach roads' own
// speed (see JunctionInfo::approachSpeedMps, the average of those) - through
// traffic barely needs to slow, a right turn crosses oncoming traffic and
// must slow more, a u-turn is the sharpest turn there is.
static double movementSpeedFactor(const std::string& movement) {
    if (movement == "through") return 1.0;
    if (movement == "uturn") return 0.35;
    return 0.55; // "right"
}

// ---------------------------------------------------------------------------
// RoadGraph: nodes + directed edges built straight from map_data.json,
// mirroring ch_preprocess.cpp's buildGraph topology (see file header) but
// carrying the extra per-edge metadata simulation physics/signals need.
// ---------------------------------------------------------------------------

struct ChainEdge {
    int from, to;
    std::string wayId;
    double lengthM;
    double freeFlowSpeedMps;
    int lanes;              // raw tags.lanes - total across BOTH directions on a two-way road (matches map-core.js's wayPhysicalWidth convention), or this direction's own count on a one-way road
    int lanesPerDirection;  // lanes actually usable going THIS way - see buildRoadGraph
    double laneWidthM;
    // Offset from the way's own node-chain (its geometric centreline) to the
    // centre of THIS direction's carriageway, toward the LEFT of travel
    // (this map's left-hand-traffic convention) - 0 for a one-way road
    // (the whole road is "my" carriageway, no divider to sit on top of).
    // See buildRoadGraph's own comment for why this exists.
    double carriagewayCenterOffsetM;
    int highwayRank;
    // May a driver cross to the oncoming side to overtake here? True on minor
    // two-way roads, where the centre line is paint and not a median. The map
    // view draws the line dotted there (map-core.js's centreLineCrossable) -
    // keep the two rules in step.
    bool crossable = false;
    // Filled by buildLaneGeometry():
    int prevChain = -1, nextChain = -1; // neighbouring edges of the same way, same direction
    int reverse = -1;                   // same segment, opposite direction (two-way roads)
    double dirX = 1, dirY = 0;          // unit direction of travel
    double nfx = 0, nfy = 1, ntx = 0, nty = 1; // left normals at the two ends, blended over bends
    double endSpeedMps = 1e9;           // speed the bend at the far end allows
};

struct JunctionEdge {
    int from, to;
    std::string fromWayId;   // arrival approach - signal/priority lookup key
    std::string toWayId;     // departure approach
    std::string movement;    // "through" | "right" | "uturn"
    double lengthM;
    double speedMps;
    int junctionIdx;
    int priorityRank;        // = highway rank of fromWayId
    // Unit tangent direction the vehicle is already travelling in on
    // arrival (same as the departing-way direction used by
    // classifyMovement) and the one it needs to be travelling in on
    // departure - these shape the real curved path (see buildPath).
    double arrDirX = 0, arrDirY = 0, depDirX = 0, depDirY = 0;
    double turnRad = 0;              // signed turn angle, + = left
    int inEdge = -1, outEdge = -1;   // chain edges the movement arrives on / leaves by
};

struct OutEdgeRef { bool isJunction; int index; };

struct JunctionInfo {
    std::string joinGroupId;
    int primaryNodeIdx;
    std::vector<int> memberIndices;
    SignalConfig signal;
    // Average free-flow speed of the roads that actually meet here (see
    // buildRoadGraph) - the basis for each JunctionEdge's own speed cap
    // (movementSpeedFactor scales it down per turn sharpness). Defaults to
    // the old flat constant if no approach way was found.
    double approachSpeedMps = TURN_SPEED_MPS;
    // Density ("Auto") signal state - one approach green at a time: the
    // approach being served, since when, and an approach waiting for the
    // junction to clear before it takes over (see sim_engine.cpp's main loop).
    std::string densityWay;
    double densitySince = -1.0;
    std::string densityPending;
    double densityPendingSince = -1.0;
    // This junction's own JunctionEdges, by index into rg.junctionEdges -
    // filled in buildRoadGraph.
    std::vector<int> edgeIndices;
};

struct RoadGraph {
    std::vector<std::string> nodeId;
    std::vector<double> nodeX, nodeY;
    std::unordered_map<std::string, int> indexOf;
    std::vector<ChainEdge> chainEdges;
    std::vector<JunctionEdge> junctionEdges;
    std::vector<std::vector<OutEdgeRef>> outAdj;
    std::vector<JunctionInfo> junctions;
    std::unordered_map<std::string, int> junctionIndexByGroupId;
    std::unordered_map<std::string, RedlightGroupConfig> redlightGroups;
    // Live per-chain-edge speed, parallel to chainEdges - starts at each
    // edge's freeFlowSpeedMps and is nudged every tick by sim_engine.cpp's
    // main loop toward the average speed of whatever's actually on it right now
    // (see that update site's own comment). Feeds vehicles.hpp's
    // LiveRouter so a vehicle's periodic reroute ("the CH path is a
    // suggestion" - see Vehicle::destNodeId/nextRerouteAt) actually reacts
    // to live congestion instead of the same static weights the one-time CH
    // query already used.
    std::vector<float> chainEdgeLiveSpeed;
    // Per node: how far before it an arriving vehicle must stop so that it
    // stays clear of the roads crossing in front (see buildLaneGeometry).
    std::vector<double> stopSetbackM;

    // map_data.json's own meta.origin - the equirectangular projection anchor
    // osm_to_json.py's project() used to turn every node's real lat/lon into
    // this graph's local x/y metres (see that function's own docstring).
    // Populated below in buildRoadGraph; used by sim_engine.cpp's
    // handleCommand to turn a live-tracked vehicle's real GPS fix (see
    // liveLatLonToXY below) into a point on this same x/y plane, so it can be
    // snapped onto the road graph exactly like any other position here.
    double originLat = 0.0, originLon = 0.0;
};

// Mirrors osm_to_json.py's project(lat, lon, lat0, lon0) exactly (same
// equirectangular approximation - flat, metres, centred on the map's own
// origin - same EARTH_RADIUS_M), so a live-tracked vehicle's real GPS fix
// projects onto EXACTLY the same x/y plane every node in this graph already
// lives on. See RoadGraph::originLat/originLon above for where lat0/lon0 come
// from.
static constexpr double EARTH_RADIUS_M = 6378137.0;
// Locally-scoped degrees->radians constant (deliberately not named PI/M_PI -
// vehicles.hpp, included alongside this file in sim_engine.cpp, defines its
// own file-scope PI, and this header must stay includable standalone without
// colliding with it).
static constexpr double RG_DEG2RAD = 3.14159265358979323846 / 180.0;
static void latLonToXY(const RoadGraph& rg, double lat, double lon, double& outX, double& outY) {
    outX = (lon - rg.originLon) * RG_DEG2RAD * std::cos(rg.originLat * RG_DEG2RAD) * EARTH_RADIUS_M;
    outY = (lat - rg.originLat) * RG_DEG2RAD * EARTH_RADIUS_M;
}


// Roads whose centre line is only paint: an ordinary driver may cross it to
// overtake when the oncoming side is clear. Anything bigger has a real median.
static bool isMinorRoad(const std::string& hw) {
    return hw == "residential" || hw == "service" || hw == "living_street" || hw == "unclassified";
}

// Second pass over the finished graph: links each edge to its neighbours and
// works out everything the lane model needs but map_data.json does not state -
// smooth lane lines around bends, bend speeds, turn angles and stop lines.
static void buildLaneGeometry(RoadGraph& rg) {
    const size_t nNodes = rg.nodeId.size();
    std::vector<std::vector<int>> out(nNodes), in(nNodes);
    for (size_t i = 0; i < rg.chainEdges.size(); ++i) {
        ChainEdge& e = rg.chainEdges[i];
        double dx = rg.nodeX[e.to] - rg.nodeX[e.from], dy = rg.nodeY[e.to] - rg.nodeY[e.from];
        double len = std::max(1e-6, std::hypot(dx, dy));
        e.dirX = dx / len; e.dirY = dy / len;
        e.nfx = e.ntx = -e.dirY; e.nfy = e.nty = e.dirX;
        out[e.from].push_back((int)i); in[e.to].push_back((int)i);
    }
    for (size_t i = 0; i < rg.chainEdges.size(); ++i) {
        ChainEdge& e = rg.chainEdges[i];
        for (int o : out[e.to]) {
            const ChainEdge& f = rg.chainEdges[o];
            if (f.to == e.from && f.wayId == e.wayId) e.reverse = o;
            else if (f.wayId == e.wayId && e.nextChain < 0) e.nextChain = o;
        }
        if (e.nextChain >= 0) rg.chainEdges[e.nextChain].prevChain = (int)i;
    }
    for (auto& e : rg.chainEdges) {
        if (e.nextChain < 0) continue;
        ChainEdge& f = rg.chainEdges[e.nextChain];
        double dot = e.dirX * f.dirX + e.dirY * f.dirY, cross = e.dirX * f.dirY - e.dirY * f.dirX;
        double turn = std::fabs(std::atan2(cross, dot));
        if (dot > -0.5) { // same averaged normal map-core.js's offsetPolyline draws the lane lines with
            double sx = -e.dirY - f.dirY, sy = e.dirX + f.dirX, sl = std::max(1e-6, std::hypot(sx, sy));
            e.ntx = f.nfx = sx / sl; e.nty = f.nfy = sy / sl;
        }
        if (turn > 0.3) {
            double radius = std::min(12.0, 0.5 * (e.lengthM + f.lengthM)) / turn;
            e.endSpeedMps = std::max(2.5, std::sqrt(2.6 * radius));
        }
    }

    rg.stopSetbackM.assign(nNodes, 0.0);
    for (auto& je : rg.junctionEdges) {
        je.turnRad = std::atan2(je.arrDirX * je.depDirY - je.arrDirY * je.depDirX, je.arrDirX * je.depDirX + je.arrDirY * je.depDirY);
        for (int i : in[je.from]) if (je.inEdge < 0 || rg.chainEdges[i].wayId == je.fromWayId) je.inEdge = i;
        for (int o : out[je.to]) if (je.outEdge < 0 || rg.chainEdges[o].wayId == je.toWayId) je.outEdge = o;
        if (je.inEdge < 0) continue;
        // The stop line must clear the near side of every road crossing this one.
        double sinA = std::fabs(std::sin(je.turnRad));
        double back = STOP_LINE_SETBACK_M;
        int other = je.outEdge;
        if (other < 0) for (int i : in[je.to]) other = i; // an incoming-only arm still crosses in front of us
        if (other >= 0 && sinA > 0.5) {
            const ChainEdge& oe = rg.chainEdges[other];
            double dx = rg.nodeX[je.to] - rg.nodeX[je.from], dy = rg.nodeY[je.to] - rg.nodeY[je.from];
            double ahead = dx * je.arrDirX + dy * je.arrDirY;
            back = std::max(back, 0.5 * oe.lanes * oe.laneWidthM / sinA - ahead + 0.8);
        }
        double avail = 0; // never swallow a short road whole
        for (int i = je.inEdge, guard = 0; i >= 0 && guard < 50; i = rg.chainEdges[i].prevChain, ++guard) avail += rg.chainEdges[i].lengthM;
        back = std::min({back, STOP_LINE_MAX_SETBACK_M, avail * 0.4});
        rg.stopSetbackM[je.from] = std::max(rg.stopSetbackM[je.from], back);
    }
}

static RoadGraph buildRoadGraph(const JsonValue& root) {
    RoadGraph rg;
    const JsonValue* nodesJson = root.find("nodes");
    const JsonValue* waysJson = root.find("ways");
    if (!nodesJson || nodesJson->type != JsonValue::Type::Object) throw std::runtime_error("map_data.json missing 'nodes' object");
    if (!waysJson || waysJson->type != JsonValue::Type::Array) throw std::runtime_error("map_data.json missing 'ways' array");

    if (const JsonValue* metaVal = root.find("meta")) {
        if (const JsonValue* originVal = metaVal->find("origin")) {
            rg.originLat = originVal->num("lat").value_or(0.0);
            rg.originLon = originVal->num("lon").value_or(0.0);
        }
    }

    std::unordered_map<std::string, const JsonValue*> nodeById;
    nodeById.reserve(nodesJson->objVal.size() * 2);
    for (auto& kv : nodesJson->objVal) nodeById.emplace(kv.first, &kv.second);

    auto getOrCreateNode = [&](const std::string& id) -> int {
        auto it = rg.indexOf.find(id);
        if (it != rg.indexOf.end()) return it->second;
        int idx = (int)rg.nodeId.size();
        rg.indexOf.emplace(id, idx);
        rg.nodeId.push_back(id);
        auto nit = nodeById.find(id);
        rg.nodeX.push_back(nit != nodeById.end() ? nit->second->num("x").value_or(0.0) : 0.0);
        rg.nodeY.push_back(nit != nodeById.end() ? nit->second->num("y").value_or(0.0) : 0.0);
        rg.outAdj.emplace_back();
        return idx;
    };

    // Per node, the (wayId, outwardDirX, outwardDirY) of every way for which
    // this node is a terminal (way-endpoint) vertex - "outward" meaning away
    // from this endpoint, further into the way. A join_group member should
    // always be the terminal of exactly one routable way (that's what makes
    // it "the pulled-back point for that approach"); a vector defends against
    // the rare/malformed case of more than one.
    std::unordered_map<int, std::vector<std::tuple<std::string, double, double>>> terminalOutward;
    std::unordered_map<std::string, int> wayHighwayRank;
    std::unordered_map<std::string, double> wayFreeFlowSpeed;

    long long chainEdgeCount = 0, skippedWays = 0;
    for (auto& wayVal : waysJson->arrVal) {
        const JsonValue* tags = wayVal.find("tags");
        const JsonValue* nodesArr = wayVal.find("nodes");
        if (!nodesArr || nodesArr->type != JsonValue::Type::Array || nodesArr->arrVal.size() < 2) continue;
        auto wayIdOpt = wayVal.str("id");
        std::string wayId = wayIdOpt.value_or("");

        std::string highway = tags ? tags->str("highway").value_or("") : "";
        if (!isRoutableHighway(highway)) { skippedWays++; continue; }
        std::string access = tags ? tags->str("access").value_or("") : "";
        if (access == "no") { skippedWays++; continue; }

        double speedKmh = -1.0;
        if (tags) {
            speedKmh = parseSpeedTag(tags->str("avg_max_speed"));
            if (speedKmh < 0) speedKmh = parseSpeedTag(tags->str("maxspeed"));
        }
        if (speedKmh < 0) speedKmh = fallbackSpeedKmh(highway);
        double speedMps = speedKmh / 3.6;
        if (speedMps < 0.1) { skippedWays++; continue; }

        int lanes = 1;
        if (tags) {
            auto lv = tags->str("lanes");
            if (lv) { try { lanes = std::max(1, std::stoi(*lv)); } catch (...) {} }
        }
        double laneWidthM = DEFAULT_LANE_WIDTH_M;
        if (tags) {
            auto lw = tags->str("lane_width");
            if (lw) { try { double v = std::stod(*lw); if (v > 0) laneWidthM = v; } catch (...) {} }
        }
        int rank = highwayPriorityRank(highway);
        wayHighwayRank[wayId] = rank;
        wayFreeFlowSpeed[wayId] = speedMps;

        std::string oneway = tags ? tags->str("oneway").value_or("") : "";
        std::string junction = tags ? tags->str("junction").value_or("") : "";
        bool forward = true, backward = true;
        if (oneway == "yes") backward = false;
        else if (oneway == "-1") forward = false;
        else if (oneway != "no" && junction == "roundabout") backward = false;

        // `lanes` is the road's TOTAL lane count across both directions on a
        // two-way road (matching map-core.js's wayPhysicalWidth, which this
        // mirrors so vehicles line up with what the map actually draws) -
        // NOT how many lanes are usable going any one way. A two-way road's
        // own node chain runs down its geometric centreline (the same
        // points map-core.js draws a divider ON, for a divided=yes road),
        // so without carriagewayCenterOffsetM a vehicle going either
        // direction would render straddling that centreline/divider -
        // exactly the "cars sit on top of the divider" bug this fixes.
        bool twoWay = forward && backward;
        bool crossable = twoWay && isMinorRoad(highway);
        // Lanes each way. An odd count gives the spare lane to the way's own
        // direction; a one-lane two-way street is shared by both.
        int lanesFwd = twoWay ? std::max(1, (lanes + 1) / 2) : lanes;
        int lanesBwd = twoWay ? std::max(1, lanes / 2) : lanes;
        // On a one-lane two-way street drivers meeting each other use the
        // shoulders, so each side sits a little outside the painted lane.
        auto sideOffset = [&](int n) {
            if (!twoWay) return 0.0;
            if (lanes == 1) return std::max(laneWidthM / 4.0, 1.1);
            return lanes * laneWidthM / 2.0 - n * laneWidthM / 2.0;
        };

        std::vector<int> chain;
        chain.reserve(nodesArr->arrVal.size());
        bool ok = true;
        for (auto& nv : nodesArr->arrVal) {
            if (nv.type != JsonValue::Type::String || !nodeById.count(nv.strVal)) { ok = false; break; }
            chain.push_back(getOrCreateNode(nv.strVal));
        }
        if (!ok || chain.size() < 2) { skippedWays++; continue; }

        for (size_t k = 0; k + 1 < chain.size(); ++k) {
            double d = dist2d(rg.nodeX[chain[k]], rg.nodeY[chain[k]], rg.nodeX[chain[k + 1]], rg.nodeY[chain[k + 1]]);
            if (forward) {
                rg.chainEdges.push_back({chain[k], chain[k + 1], wayId, d, speedMps, lanes, lanesFwd, laneWidthM, sideOffset(lanesFwd), rank, crossable});
                rg.outAdj[chain[k]].push_back({false, (int)rg.chainEdges.size() - 1});
                chainEdgeCount++;
            }
            if (backward) {
                rg.chainEdges.push_back({chain[k + 1], chain[k], wayId, d, speedMps, lanes, lanesBwd, laneWidthM, sideOffset(lanesBwd), rank, crossable});
                rg.outAdj[chain[k + 1]].push_back({false, (int)rg.chainEdges.size() - 1});
                chainEdgeCount++;
            }
        }

        auto recordTerminal = [&](int nodeIdx, int neighborIdx) {
            double dx = rg.nodeX[neighborIdx] - rg.nodeX[nodeIdx], dy = rg.nodeY[neighborIdx] - rg.nodeY[nodeIdx];
            double len = std::max(1e-6, std::hypot(dx, dy));
            terminalOutward[nodeIdx].push_back({wayId, dx / len, dy / len});
        };
        recordTerminal(chain[0], chain[1]);
        recordTerminal(chain.back(), chain[chain.size() - 2]);
    }

    // Junction cliques from shared tags.join_group - see file header. Only
    // nodes already registered (touched by a routable way) participate,
    // matching ch_preprocess.cpp's own rule.
    std::unordered_map<std::string, std::vector<int>> groups;
    for (auto& kv : rg.indexOf) {
        auto nit = nodeById.find(kv.first);
        if (nit == nodeById.end()) continue;
        const JsonValue* tags = nit->second->find("tags");
        if (!tags) continue;
        auto jg = tags->str("join_group");
        if (jg) groups[*jg].push_back(kv.second);
    }

    rg.junctions.reserve(groups.size());
    long long junctionEdgeCount = 0;
    for (auto& [gid, membersRaw] : groups) {
        std::vector<int> members = membersRaw;
        std::sort(members.begin(), members.end(), [&](int a, int b) { return rg.nodeId[a] < rg.nodeId[b]; });

        // Primary: whichever member carries a `signal` object (matches
        // front-end/js/core/map-core.js's junctionPrimary); else the lowest id.
        int primary = members[0];
        for (int idx : members) {
            auto nit = nodeById.find(rg.nodeId[idx]);
            if (nit != nodeById.end() && nit->second->find("signal")) { primary = idx; break; }
        }

        JunctionInfo info;
        info.joinGroupId = gid;
        info.primaryNodeIdx = primary;
        info.memberIndices = members;
        auto pnit = nodeById.find(rg.nodeId[primary]);
        info.signal = parseSignal(pnit != nodeById.end() ? pnit->second->find("signal") : nullptr);

        // Max intersection speed = the average free-flow speed of the roads
        // that actually meet here (this map's real junctions are typically
        // 3-4 approaches - see terminalOutward) rather than a flat constant,
        // so a junction of two 60kph roads lets through traffic move faster
        // than one between two 30kph residential streets.
        {
            std::unordered_set<std::string> approachWays;
            for (int m : members) {
                auto it = terminalOutward.find(m);
                if (it != terminalOutward.end())
                    for (auto& entry : it->second) approachWays.insert(std::get<0>(entry));
            }
            double sumSpeed = 0; int nSpeed = 0;
            for (auto& wid : approachWays) {
                auto sit = wayFreeFlowSpeed.find(wid);
                if (sit != wayFreeFlowSpeed.end()) { sumSpeed += sit->second; nSpeed++; }
            }
            if (nSpeed > 0) info.approachSpeedMps = sumSpeed / nSpeed;
        }

        int junctionIdx = (int)rg.junctions.size();
        rg.junctionIndexByGroupId[gid] = junctionIdx;
        rg.junctions.push_back(std::move(info));

        if (members.size() < 2) continue; // a lone member has nothing to cross to

        double approachSpeedMps = rg.junctions[junctionIdx].approachSpeedMps;
        for (int a : members) {
            for (int b : members) {
                if (a == b) continue;
                double d = dist2d(rg.nodeX[a], rg.nodeY[a], rg.nodeX[b], rg.nodeY[b]);

                std::string fromWayId, toWayId;
                double arrDirX = 0, arrDirY = 0, depDirX = 0, depDirY = 0;
                auto itA = terminalOutward.find(a);
                if (itA != terminalOutward.end() && !itA->second.empty()) {
                    auto& [wid, ox, oy] = itA->second[0];
                    fromWayId = wid; arrDirX = -ox; arrDirY = -oy; // arrival = opposite of outward-away-from-junction
                }
                auto itB = terminalOutward.find(b);
                if (itB != terminalOutward.end() && !itB->second.empty()) {
                    auto& [wid, ox, oy] = itB->second[0];
                    toWayId = wid; depDirX = ox; depDirY = oy;
                }

                JunctionEdge je;
                je.from = a; je.to = b;
                je.fromWayId = fromWayId; je.toWayId = toWayId;
                je.arrDirX = arrDirX; je.arrDirY = arrDirY; je.depDirX = depDirX; je.depDirY = depDirY;
                je.movement = classifyMovement(arrDirX, arrDirY, depDirX, depDirY);
                je.lengthM = d;
                je.speedMps = std::max(TURN_SPEED_MPS * 0.5, movementSpeedFactor(je.movement) * approachSpeedMps);
                je.junctionIdx = junctionIdx;
                je.priorityRank = fromWayId.empty() ? 0 : wayHighwayRank[fromWayId];

                rg.junctionEdges.push_back(je);
                rg.junctions[junctionIdx].edgeIndices.push_back((int)rg.junctionEdges.size() - 1);
                rg.outAdj[a].push_back({true, (int)rg.junctionEdges.size() - 1});
                junctionEdgeCount++;
            }
        }
    }

    buildLaneGeometry(rg);

    // Live congestion tracking starts at each edge's own free-flow speed
    // (i.e. "no congestion observed yet") - see RoadGraph::chainEdgeLiveSpeed's
    // own comment for who updates this per tick and who reads it.
    rg.chainEdgeLiveSpeed.resize(rg.chainEdges.size());
    for (size_t i = 0; i < rg.chainEdges.size(); ++i) rg.chainEdgeLiveSpeed[i] = (float)rg.chainEdges[i].freeFlowSpeedMps;

    std::cerr << "[sim] road graph: " << rg.nodeId.size() << " nodes, " << chainEdgeCount << " chain edges, "
              << junctionEdgeCount << " junction edges, " << rg.junctions.size() << " junctions ("
              << std::count_if(rg.junctions.begin(), rg.junctions.end(), [](const JunctionInfo& j) { return j.signal.present; })
              << " signalized), " << skippedWays << " ways skipped (non-routable/invalid)\n";
    return rg;
}

// ---------------------------------------------------------------------------
// Positions on the road. A vehicle is located by how far along an edge it is
// and by its lateral offset `lat` from the centre of its own carriageway
// (metres, + = left of travel). Continuous offsets, rather than lane numbers,
// are what let vehicles sit side by side, drift across and use gaps.
// ---------------------------------------------------------------------------
struct Pose { double x, y, hx, hy; };

// s may run past either end; the edge is then extended in a straight line.
static Pose chainPose(const RoadGraph& rg, const ChainEdge& e, double s, double lat) {
    double t = e.lengthM > 1e-6 ? std::max(0.0, std::min(1.0, s / e.lengthM)) : 0.0;
    double nx = e.nfx + (e.ntx - e.nfx) * t, ny = e.nfy + (e.nty - e.nfy) * t;
    double off = e.carriagewayCenterOffsetM + lat;
    return {rg.nodeX[e.from] + e.dirX * s + nx * off, rg.nodeY[e.from] + e.dirY * s + ny * off, e.dirX, e.dirY};
}

// The curve one vehicle actually drives through a junction, from its own
// position across the approach to its own position across the exit. Two
// vehicles turning side by side therefore get two different paths.
struct JPath {
    static constexpr int N = 13;
    double x[N] = {}, y[N] = {}, s[N] = {};
    double len = 0.5;
    double x0 = 0, x1 = 0, y0 = 0, y1 = 0; // the box around it
    Pose at(double d) const {
        int i = 0;
        while (i < N - 2 && s[i + 1] < d) ++i;
        double seg = std::max(1e-6, s[i + 1] - s[i]), hx = (x[i + 1] - x[i]) / seg, hy = (y[i + 1] - y[i]) / seg;
        return {x[i] + hx * (d - s[i]), y[i] + hy * (d - s[i]), hx, hy};
    }
};

static JPath buildPath(const RoadGraph& rg, const JunctionEdge& je, double latIn, double latOut) {
    double ci = je.inEdge >= 0 ? rg.chainEdges[je.inEdge].carriagewayCenterOffsetM : 0.0;
    double co = je.outEdge >= 0 ? rg.chainEdges[je.outEdge].carriagewayCenterOffsetM : 0.0;
    double ax = rg.nodeX[je.from] - je.arrDirY * (ci + latIn), ay = rg.nodeY[je.from] + je.arrDirX * (ci + latIn);
    double bx = rg.nodeX[je.to] - je.depDirY * (co + latOut), by = rg.nodeY[je.to] + je.depDirX * (co + latOut);
    double d = std::hypot(bx - ax, by - ay);
    // Handle length that makes a cubic Bezier approximate the right arc:
    // 0.39 of the chord for a quarter turn, 0.67 for a half turn.
    double k = d * (0.33 + 0.34 * std::min(1.0, std::fabs(je.turnRad) / 3.1416) * std::min(1.0, std::fabs(je.turnRad) / 3.1416));
    if (std::fabs(je.turnRad) > 2.3) k = std::max(k, 2.0);
    double p1x = ax + je.arrDirX * k, p1y = ay + je.arrDirY * k, p2x = bx - je.depDirX * k, p2y = by - je.depDirY * k;
    JPath p;
    for (int i = 0; i < JPath::N; ++i) {
        double t = (double)i / (JPath::N - 1), m = 1 - t;
        double a = m * m * m, b = 3 * m * m * t, c = 3 * m * t * t, e = t * t * t;
        p.x[i] = a * ax + b * p1x + c * p2x + e * bx;
        p.y[i] = a * ay + b * p1y + c * p2y + e * by;
        p.s[i] = i ? p.s[i - 1] + std::max(1e-4, std::hypot(p.x[i] - p.x[i - 1], p.y[i] - p.y[i - 1])) : 0.0;
    }
    p.len = p.s[JPath::N - 1];
    p.x0 = *std::min_element(p.x, p.x + JPath::N); p.x1 = *std::max_element(p.x, p.x + JPath::N);
    p.y0 = *std::min_element(p.y, p.y + JPath::N); p.y1 = *std::max_element(p.y, p.y + JPath::N);
    return p;
}

static void parseRedlightGroups(const JsonValue& root, RoadGraph& rg) {
    const JsonValue* arr = root.find("redlightGroups");
    if (!arr || arr->type != JsonValue::Type::Array) return;
    for (auto& g : arr->arrVal) {
        auto id = g.str("id");
        if (!id) continue;
        RedlightGroupConfig cfg;
        cfg.turnSec = g.num("turnSec").value_or(30.0);
        const JsonValue* members = g.find("memberIds");
        if (members && members->type == JsonValue::Type::Array)
            for (auto& m : members->arrVal) if (m.type == JsonValue::Type::String) cfg.memberIds.push_back(m.strVal);
        rg.redlightGroups[*id] = std::move(cfg);
    }
}

