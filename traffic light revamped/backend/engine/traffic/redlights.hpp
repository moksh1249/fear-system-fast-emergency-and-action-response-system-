#pragma once

// Traffic-light control logic for the "traffic light revamped" simulation
// engine (backend/engine/traffic/sim_engine.cpp) - deliberately split out of that file
// so this module has NO access to Vehicle, RouteStep, or RoadGraph internals
// (see road_graph.hpp/vehicles.hpp for those). Everything it knows about a
// live emergency vehicle comes in through one narrow channel: EmergencyReport,
// submitted by the caller once an ambulance/firetruck/police vehicle is
// already responding and either approaching a signalized junction or crossing
// one - the same kind of arms-length signal a connected-vehicle GPS ping
// would give a physical signal controller. This module never sees a
// vehicle's route or destination, so it has no way to "know" what's about to
// arrive before it's actually there - only to react to what's currently
// reported.
//
// Three independent things live here:
//   - The static signal MODEL (SignalConfig/RedlightGroupConfig/parseSignal)
//     and its fixed-time math (getPlainColor/getPairedColor/computeLampColor,
//     a direct port of front-end/js/core/redlight.js) - this is map DATA (how a
//     junction's lamps are configured), not live vehicle state.
//   - RedlightController: the live, per-tick emergency-preemption state (see
//     sim_engine.cpp's own SignalMode comment), built purely from
//     EmergencyReports submitted this tick.
//   - AutoWeightBoard (bottom of this file): SignalMode::Density's live
//     per-approach weight board - rewritten from scratch 2026-09-02 per an
//     explicit request to replace the old density-weight design rather than
//     patch it further. Deliberately its own small class, separate from
//     RedlightController, since it tracks a completely different kind of
//     thing (a per-approach tally rebuilt fresh every tick) on a completely
//     different lifecycle (RedlightController's preemption deadlines
//     deliberately persist across ticks - see its own beginTick() comment).

#include <algorithm>
#include <array>
#include <cmath>
#include <optional>
#include <string>
#include <unordered_map>
#include <vector>

#include "../common/json.hpp"

// ---------------------------------------------------------------------------
// Signal model - a direct port of front-end/js/core/redlight.js's fixed-time phase
// math (buildRedlightSegments/getRedlightState, the "paired 4-way"
// choreography, and intersection-group turn-taking). Only the "default"
// static-light mode; SignalMode below adds the other two signal-control
// modes as alternate implementations of a lamp's colour decision.
// ---------------------------------------------------------------------------

struct PlainPhase { std::vector<std::string> wayIds; double greenSec = 0, yellowSec = 0; };
struct PairCfg { std::string wayA, wayB; double stepSec = 15; };

struct SignalConfig {
    bool present = false;
    bool isPaired = false;
    double allRedSec = 0;
    std::vector<PlainPhase> phases;      // plain scheme
    std::array<PairCfg, 2> pairs;        // paired4way scheme
    double pairedYellowSec = 3;
    std::string groupId;                 // redlightGroups membership, if any
};

struct RedlightGroupConfig { std::vector<std::string> memberIds; double turnSec = 30; };

static SignalConfig parseSignal(const JsonValue* signalVal) {
    SignalConfig cfg;
    if (!signalVal || signalVal->type != JsonValue::Type::Object) return cfg;
    cfg.present = true;
    cfg.allRedSec = signalVal->num("allRedSec").value_or(0.0);
    auto scheme = signalVal->str("scheme");
    if (scheme && *scheme == "paired4way") {
        cfg.isPaired = true;
        const JsonValue* paired = signalVal->find("paired");
        if (paired) {
            cfg.pairedYellowSec = paired->num("yellowSec").value_or(3.0);
            const JsonValue* pairsArr = paired->find("pairs");
            if (pairsArr && pairsArr->type == JsonValue::Type::Array) {
                for (size_t i = 0; i < pairsArr->arrVal.size() && i < 2; ++i) {
                    const JsonValue& p = pairsArr->arrVal[i];
                    const JsonValue* wids = p.find("wayIds");
                    if (wids && wids->type == JsonValue::Type::Array && wids->arrVal.size() >= 2) {
                        cfg.pairs[i].wayA = wids->arrVal[0].strVal;
                        cfg.pairs[i].wayB = wids->arrVal[1].strVal;
                    }
                    cfg.pairs[i].stepSec = p.num("stepSec").value_or(15.0);
                }
            }
        }
    } else {
        const JsonValue* phasesArr = signalVal->find("phases");
        if (phasesArr && phasesArr->type == JsonValue::Type::Array) {
            for (auto& ph : phasesArr->arrVal) {
                PlainPhase pp;
                pp.greenSec = ph.num("greenSec").value_or(0.0);
                pp.yellowSec = ph.num("yellowSec").value_or(0.0);
                const JsonValue* wids = ph.find("wayIds");
                if (wids && wids->type == JsonValue::Type::Array)
                    for (auto& w : wids->arrVal) if (w.type == JsonValue::Type::String) pp.wayIds.push_back(w.strVal);
                cfg.phases.push_back(std::move(pp));
            }
        }
    }
    auto gid = signalVal->str("groupId");
    if (gid) cfg.groupId = *gid;
    return cfg;
}

// Port of redlight.js's getApproachCountdown/buildRedlightSegments (the
// plain phase-list scheme): rebuilds the flat [start,end) segment list each
// call, same as the original - call frequency is bounded (at most once per
// signalized junction's front vehicle per tick) so this is not a hot path.
static std::string getPlainColor(const SignalConfig& cfg, double clockSec, const std::string& wayId) {
    double allRed = std::max(0.0, cfg.allRedSec);
    struct Seg { double start, end; int color; const std::vector<std::string>* wayIds; }; // color: 0 green,1 yellow,2 red
    std::vector<Seg> segs;
    double cursor = 0;
    for (auto& ph : cfg.phases) {
        double green = std::max(0.0, ph.greenSec), yellow = std::max(0.0, ph.yellowSec);
        if (green > 0) { segs.push_back({cursor, cursor + green, 0, &ph.wayIds}); cursor += green; }
        if (yellow > 0) { segs.push_back({cursor, cursor + yellow, 1, &ph.wayIds}); cursor += yellow; }
        if (allRed > 0) { segs.push_back({cursor, cursor + allRed, 2, nullptr}); cursor += allRed; }
    }
    double cycle = cursor;
    if (segs.empty() || cycle <= 0) return "red";
    double t = std::fmod(std::fmod(clockSec, cycle) + cycle, cycle);
    int found = -1;
    for (size_t i = 0; i < segs.size(); ++i) if (t >= segs[i].start && t < segs[i].end) { found = (int)i; break; }
    const Seg& cur = segs[found >= 0 ? found : (int)segs.size() - 1];
    if (cur.color == 2) return "red";
    bool has = cur.wayIds && std::find(cur.wayIds->begin(), cur.wayIds->end(), wayId) != cur.wayIds->end();
    if (!has) return "red";
    return cur.color == 0 ? "green" : "yellow";
}

// Port of redlight.js's pairedMovementState.
static std::string pairedMovementState(double redStart, double redDur, double yellowSec, double cycleLen, double t) {
    if (cycleLen <= 0) return "red";
    t = std::fmod(std::fmod(t, cycleLen) + cycleLen, cycleLen);
    double intoRed = std::fmod(std::fmod(t - redStart, cycleLen) + cycleLen, cycleLen);
    if (intoRed < redDur) return "red";
    double greenDur = cycleLen - redDur;
    double remGreen = greenDur - (intoRed - redDur);
    if (remGreen <= yellowSec) return "yellow";
    return "green";
}

static double pairedPairCycleLen(const PairCfg& p) { return 4.0 * std::max(1.0, p.stepSec); }

// Port of redlight.js's getPairedIntersectionState + getPairedMovementCountdown.
static std::string getPairedColor(const SignalConfig& cfg, double clockSec, const std::string& wayId, const std::string& movement) {
    int pairIdx = -1;
    if (cfg.pairs[0].wayA == wayId || cfg.pairs[0].wayB == wayId) pairIdx = 0;
    else if (cfg.pairs[1].wayA == wayId || cfg.pairs[1].wayB == wayId) pairIdx = 1;
    if (pairIdx < 0) return "red";

    double allRed = std::max(0.0, cfg.allRedSec);
    double cyc0 = pairedPairCycleLen(cfg.pairs[0]), cyc1 = pairedPairCycleLen(cfg.pairs[1]);
    double master = cyc0 + allRed + cyc1 + allRed;
    if (master <= 0) return "red";
    double tMaster = std::fmod(std::fmod(clockSec, master) + master, master);
    int activePairIndex = -1;
    double localT = 0;
    if (tMaster < cyc0) { activePairIndex = 0; localT = tMaster; }
    else if (tMaster < cyc0 + allRed) { activePairIndex = -1; }
    else if (tMaster < cyc0 + allRed + cyc1) { activePairIndex = 1; localT = tMaster - (cyc0 + allRed); }
    if (activePairIndex != pairIdx) return "red";

    const PairCfg& pair = cfg.pairs[pairIdx];
    double stepSec = std::max(1.0, pair.stepSec);
    double cycleLen = 4 * stepSec;
    double yellowSec = std::max(0.0, cfg.pairedYellowSec);
    bool isA = (wayId == pair.wayA);
    double redStart, redDur;
    if (movement == "right" || movement == "uturn") { redStart = isA ? stepSec : 3 * stepSec; redDur = 3 * stepSec; }
    else { redStart = isA ? 2 * stepSec : 0; redDur = stepSec; }
    return pairedMovementState(redStart, redDur, yellowSec, cycleLen, localT);
}

struct GroupTurnInfo { bool valid = false; std::string activeNodeId; double localClock = 0; };

// Port of redlight.js's getGroupTurnInfo.
static GroupTurnInfo getGroupTurnInfo(const RedlightGroupConfig& g, double clockSec) {
    if (g.memberIds.size() < 2) return {};
    double turnSec = std::max(1.0, g.turnSec);
    double cycle = turnSec * (double)g.memberIds.size();
    double t = std::fmod(std::fmod(clockSec, cycle) + cycle, cycle);
    int activeIdx = std::min((int)g.memberIds.size() - 1, (int)(t / turnSec));
    return {true, g.memberIds[activeIdx], t - activeIdx * turnSec};
}

// Phase 4: the other two signal-control modes, runtime-switchable (CLI
// --signal-mode, or live via {"cmd":"setSignalMode","value":...} - see
// sim_engine.cpp's handleCommand).
//   - EmergencyOnly: a signalized junction runs the EXACT SAME fixed-time
//     math as Default mode (computeLampColor, complete with its normal
//     phase timer) UNLESS one of its approaches is currently held under
//     preemption (see sim_engine.cpp's main loop step 3 and handleCommand's
//     triggerEmergency/dispatchIncident - a manual/auto "responding" toggle,
//     deliberately distinct from merely being vehicleType=="ambulance"), in
//     which case that whole approach is forced green and every other
//     approach forced red. Preemption engages ahead of arrival (once a
//     responding vehicle's estimated time to reach the junction drops under
//     a lead threshold, not only once it's already sitting at the line) and
//     releases a fixed grace period after it finishes crossing - real
//     Opticom-style preemption, not a rank bonus fed into ordinary
//     arbitration. See sim_engine.cpp's buildStateJson (which is why a
//     NON-preempted EmergencyOnly junction is deliberately left out of its
//     lamps array - letting the client's identical fixed-time math render a
//     real countdown timer instead of a frozen placeholder).
//   - Density ("Auto" in the UI): reuses the unsignalized-junction admission
//     already built in sim_engine.cpp's main loop for the "width of the
//     intersection" fix (movementsCompatible, in road_graph.hpp) instead of
//     a fixed phase table - a signalized junction's rank is its approach's
//     live weight from AutoWeightBoard (bottom of this file): for every
//     vehicle currently queued at that approach (see sim_engine.cpp's main
//     loop for the queue-chain that flags them), its OWN elapsed wait time
//     in seconds times autoVehicleWeight(vehicleType), summed across the
//     whole queue - so the busiest-AND-longest-waiting-AND-heaviest-class
//     approach simply outranks the others every tick, a live actuated-signal
//     approximation with deliberately no fixed phase table/timer to advance
//     or hold, and no knowledge of any vehicle's route beyond "it is here,
//     right now, queued."
// Both modes' signalized junctions are ALSO subject to the same
// emergency-preemption override described above (an emergency vehicle wins
// outright regardless of mode); only Default mode has no ambulance-awareness
// at all. Every genuinely unsignalized junction (~99.9% of this map's
// junctions) is unaffected by mode either way - there is no fixed phase
// there for either mode to replace.
enum class SignalMode { Default, EmergencyOnly, Density, Nco, Planner };

// Modes in which the green goes to the approach with the most waiting (Nco: see nco.hpp, Planner: planner_mode.hpp).
static bool followsQueues(SignalMode m) { return m == SignalMode::Density || m == SignalMode::Nco || m == SignalMode::Planner; }
// Modes that advise drivers to keep off the roads an emergency vehicle needs.
static bool advisesDrivers(SignalMode m) { return m == SignalMode::Nco || m == SignalMode::Planner; }

static SignalMode signalModeFromString(const std::string& s) {
    if (s == "emergency") return SignalMode::EmergencyOnly;
    if (s == "density") return SignalMode::Density;
    if (s == "nco") return SignalMode::Nco;
    if (s == "planner") return SignalMode::Planner;
    return SignalMode::Default;
}
static const char* signalModeToString(SignalMode m) {
    switch (m) {
        case SignalMode::EmergencyOnly: return "emergency";
        case SignalMode::Density: return "density";
        case SignalMode::Nco: return "nco";
        case SignalMode::Planner: return "planner";
        default: return "default";
    }
}

// Top-level per-lamp color dispatch - port of redlight.js's getRedlightCountdown
// (minus the external-override branch, which has no equivalent in this
// headless engine). Only ever consulted for SignalMode::Default/EmergencyOnly
// (with no active preemption) - see SignalMode's own comment for Density's
// completely different, report-driven path. Deliberately takes only the
// static signal config + group table rather than a RoadGraph/JunctionInfo,
// so this stays free of any dependency on the road-graph or vehicle layers.
static std::string computeLampColor(const SignalConfig& signal, const std::string& primaryNodeId,
                                     const std::unordered_map<std::string, RedlightGroupConfig>& redlightGroups,
                                     const std::string& wayId, const std::string& movement, double clockSec) {
    if (!signal.present) return "green"; // unsignalized junctions are gated by arbitration, not this function
    double effectiveClock = clockSec;
    if (!signal.groupId.empty()) {
        auto it = redlightGroups.find(signal.groupId);
        if (it != redlightGroups.end()) {
            GroupTurnInfo info = getGroupTurnInfo(it->second, clockSec);
            if (info.valid) {
                if (info.activeNodeId != primaryNodeId) return "red";
                effectiveClock = info.localClock;
            }
        }
    }
    if (signal.isPaired) return getPairedColor(signal, effectiveClock, wayId, movement);
    return getPlainColor(signal, effectiveClock, wayId);
}

// ---------------------------------------------------------------------------
// Live emergency-preemption reporting interface - the ONLY way
// RedlightController learns about traffic. A vehicle (see vehicles.hpp)
// never talks to this module directly; the simulation's main loop
// (sim_engine.cpp) observes an emergency vehicle is approaching/transiting a
// signalized junction and submits a report on its behalf. It carries no
// vehicle id, route, or destination - just enough to answer "who needs this
// junction held, for what movement, and since when." (AutoWeightBoard, at
// the bottom of this file, has its own separate, simpler feed - see its own
// comment - since it isn't a "report" in this same sense.)
// ---------------------------------------------------------------------------

// An emergency-capable vehicle's (ambulance/firetruck/police) self-report
// while "responding" (see handleCommand's triggerEmergency/dispatchIncident)
// and either approaching a signalized junction within the preemption lead
// time or currently transiting one - see sim_engine.cpp's main loop step 3
// for how both cases are detected via a route lookahead + ETA estimate,
// rather than only reacting once the vehicle is already sitting at the line.
struct EmergencyReport {
    std::string fromWayId;
    // The exact movement/departure+arrival-direction the emergency vehicle
    // is using - carried through purely so a caller can ask "is THIS other
    // approach actually a real conflict with that" (via road_graph.hpp's
    // movementsCompatible, which this module deliberately never calls
    // itself - see this file's own header comment on why it stays free of
    // RoadGraph). What that buys: an Active preemption only needs to force
    // red the approaches that would genuinely collide with the priority
    // movement, not blanket-stop every other one - see PreemptStatus's own
    // comment for why that matters in practice.
    std::string movement, toWayId;
    double arrDirX = 0, arrDirY = 0;
    double gpsX = 0, gpsY = 0;
    // Only actually adopted by RedlightController::reportEmergency on a
    // FRESH preemption episode for this junction (never pushed later by a
    // repeat report the way holdUntilSimClock is) - the deadline at which
    // Clearing hands off to Active. See PreemptPhase's own comment.
    double clearUntilSimClock = 0.0;
    // Preemption for this approach stays active until at least this sim-
    // clock time, even with no further report - see
    // RedlightController::reportEmergency's own comment for why a plain
    // per-tick refresh of this deadline is enough to make preemption behave
    // as "on continuously for as long as it's still needed, plus a fixed
    // grace period after the last tick it was".
    double holdUntilSimClock = 0.0;
};

// The two phases a preempted junction now proceeds through, requested by the
// user so conflicting traffic gets a warning window instead of an instant
// stop when preemption engages. Both phases force the preempted approach
// itself open (see sim_engine.cpp's main loop step 3 and buildStateJson) -
// the emergency vehicle is NEVER made to wait on its own preemption, in
// either phase; only how every OTHER approach is treated differs:
//   - Clearing: the window right after an emergency vehicle's lead-time
//     trigger first fires for a junction. Every OTHER approach is UNCHANGED
//     from no preemption at all - nothing is forced closed yet, so no
//     conflicting vehicle that wasn't already going to stop is forced to.
//     The only effect there is cosmetic: an approach the ordinary logic
//     currently shows green is reported to the client as yellow instead
//     (see sim_engine.cpp's buildStateJson), an early warning that a hard
//     cutover is coming. A real bug this fixed: forcing the preempted
//     approach through the SAME ordinary logic as everyone else during
//     Clearing (an earlier version of this) could show it red at the exact
//     moment the emergency vehicle reached it - most visibly on a route
//     crossing a multi-leg junction cluster (road_graph.hpp's junction-
//     merging), where a second leg's fresh Clearing episode can begin with
//     only a second or two of real lead time left.
//   - Active: every other approach is forced red too, UNLESS the caller
//     determines (via movementsCompatible, using the movement/toWayId/
//     arrDirX/arrDirY carried below) that a specific other approach can't
//     actually conflict with the priority movement - e.g. genuinely
//     opposite-direction through traffic - in which case it's left
//     untouched instead. Added after a real, observed problem: forcing
//     EVERY other approach red for as long as an emergency vehicle takes to
//     cross a large, busy multi-approach junction (routinely 15+ seconds at
//     a big cluster) could back cross traffic up badly enough to spill back
//     and physically block the emergency vehicle's own path too - the
//     opposite of what preemption exists for. Sparing the genuinely
//     non-conflicting approaches reduces how much traffic gets needlessly
//     stopped without weakening the emergency vehicle's own priority at all.
enum class PreemptPhase { None, Clearing, Active };

struct PreemptStatus {
    PreemptPhase phase = PreemptPhase::None;
    // Only meaningful when phase != None - the priority movement, kept
    // alongside its own approach/direction so a caller can run
    // movementsCompatible against any OTHER approach (see this comment's own
    // note on Active above).
    std::string fromWayId, movement, toWayId;
    double arrDirX = 0, arrDirY = 0;
};

// Live, per-tick emergency-preemption state. Constructed once and kept for
// the whole run. Deliberately plain data + reports in, queries out - no
// Vehicle/RoadGraph type ever appears in this class's interface.
class RedlightController {
public:
    // emergencyPreempt_ is a set of DEADLINES, not a per-tick tally, and it
    // prunes itself lazily via preemptStatus()'s own simClock check - so,
    // unlike AutoWeightBoard's per-tick board below, there is nothing to
    // clear at the start of a tick here. See reportEmergency's own comment
    // for why that's what lets a short post-crossing grace period survive
    // across ticks with no separate crossing-time bookkeeping in the caller.

    // Real preemption, not a rank bonus: only one approach can hold an
    // emergency vehicle at a time for a given junction, so last-writer-wins
    // is fine here. holdUntilSimClock is a DEADLINE, not a duration - the
    // caller (sim_engine.cpp's main loop step 3) calls this every single
    // physics tick it still needs the junction (still approaching within the
    // lead-time window, or currently transiting it), each time pushing the
    // deadline out to "now + grace period". Ticks are far more frequent than
    // that grace period, so the deadline never actually gets a chance to
    // elapse while still needed - it only starts counting down for real from
    // the LAST tick anything refreshed it, which is exactly the tick an
    // emergency vehicle finishes crossing the junction. That single rule is
    // what produces both halves of the desired behaviour (green ahead of
    // arrival, red resuming a fixed delay after crossing) with no separate
    // "has this vehicle crossed yet" state anywhere.
    // simClock is needed here (not just inside the deadlines themselves) to
    // detect a FRESH episode: an existing entry whose holdUntil has already
    // elapsed is a stale leftover from a past preemption at this junction,
    // not a still-running one, so clearUntil gets re-anchored to THIS
    // report's value exactly as if the map entry didn't exist yet - without
    // this check, a junction preempted a second time later in the run would
    // find its old (long-expired) entry and skip straight to Active with no
    // new Clearing window at all.
    void reportEmergency(int junctionIdx, const EmergencyReport& r, double simClock) {
        auto it = emergencyPreempt_.find(junctionIdx);
        bool freshEpisode = (it == emergencyPreempt_.end()) || simClock >= it->second.holdUntil;
        EmergencyHold& h = emergencyPreempt_[junctionIdx];
        h.fromWayId = r.fromWayId; h.movement = r.movement; h.toWayId = r.toWayId;
        h.arrDirX = r.arrDirX; h.arrDirY = r.arrDirY;
        if (freshEpisode) h.clearUntil = r.clearUntilSimClock;
        h.holdUntil = r.holdUntilSimClock;
    }

    // None/Clearing/Active (see PreemptPhase's own comment) + the relevant
    // approach/movement for `junctionIdx` right now.
    PreemptStatus preemptStatus(int junctionIdx, double simClock) const {
        auto it = emergencyPreempt_.find(junctionIdx);
        if (it == emergencyPreempt_.end() || simClock >= it->second.holdUntil) return {};
        PreemptPhase phase = simClock < it->second.clearUntil ? PreemptPhase::Clearing : PreemptPhase::Active;
        return {phase, it->second.fromWayId, it->second.movement, it->second.toWayId, it->second.arrDirX, it->second.arrDirY};
    }

private:
    struct EmergencyHold {
        std::string fromWayId, movement, toWayId;
        double arrDirX = 0, arrDirY = 0;
        double clearUntil = -1.0, holdUntil = -1.0;
    };

    std::unordered_map<int, EmergencyHold> emergencyPreempt_;
};

// ---------------------------------------------------------------------------
// SignalMode::Density ("Auto" in the UI) - rewritten from scratch 2026-09-02
// per an explicit request to replace the previous density-weight design
// rather than continue patching it. Everything below is new: the per-type
// weight table, the board that tallies it per approach, and the wire-format
// pieces in sim_engine.cpp that feed and consume it.
//
// The rule, exactly as specified: every vehicle currently queued at a red
// light contributes (how many seconds IT has personally been queued) times
// (its own vehicle-type weight) to its approach's total; the approach with
// the highest total is the one sim_engine.cpp's main loop lets through, via
// the same movementsCompatible-gated admission every unsignalized junction
// already uses (that admission mechanism is shared infrastructure, not part
// of this rewrite - see road_graph.hpp).
//
// The "queued" determination and the per-vehicle green-dot chain (first
// vehicle stopped at the light gets the dot, each vehicle that stops behind
// it picks up its own dot too, each tracking its OWN wait time) live in
// sim_engine.cpp's main loop, since that is the only code with access to
// Vehicle/lane-group state - this file never sees a Vehicle, only the
// (junction, approach, vehicle type, wait seconds) numbers the caller
// chooses to feed in below.
// ---------------------------------------------------------------------------

// Per-vehicle-type weight for the Auto/Density formula. A bus full of
// passengers is worth clearing far more than one car (10x); a truck can sit
// a while longer than everyone else (0.1x); a motorcycle takes up a fraction
// of a car's road space and queues briefly (0.5x); a plain car is the
// baseline (1x). Anything not listed (ambulance/firetruck/police not
// currently preempting, or any future type) also falls back to the car
// baseline - the least surprising default for a type this formula was never
// told anything special about.
static double autoVehicleWeight(const std::string& vehicleType) {
    if (vehicleType == "bus") return 10.0;
    if (vehicleType == "truck") return 0.1;
    if (vehicleType == "motorcycle") return 0.5;
    return 1.0;
}

// The live per-approach weight board for Auto/Density mode. Rebuilt fresh
// every tick (unlike RedlightController's deadline-based preemption state
// above, there is no "grace period" concept here - an approach with nobody
// queued this tick is worth exactly 0, immediately, no decay needed since
// there's nothing to decay from). One board instance is kept for the whole
// run; beginTick() must be called once per physics tick before any
// addWait() calls, so a queue that has fully cleared doesn't keep scoring
// points from a tick that's no longer true.
class AutoWeightBoard {
public:
    void beginTick() { total_.clear(); }

    // Called once per currently-queued vehicle (see sim_engine.cpp's main
    // loop) with how many seconds THAT vehicle has personally been queued -
    // not the queue's oldest vehicle, not a flat per-vehicle count. A vehicle
    // that only just stopped this instant contributes 0 for now and starts
    // adding real weight from the next tick it's still there, which is
    // exactly "weighing time of each vehicle, in seconds" as specified.
    void addWait(int junctionIdx, const std::string& fromWayId, const std::string& vehicleType, double waitedSeconds) {
        if (waitedSeconds <= 0) return;
        total_[approachKey(junctionIdx, fromWayId)] += waitedSeconds * autoVehicleWeight(vehicleType);
    }

    double weightFor(int junctionIdx, const std::string& fromWayId) const {
        auto it = total_.find(approachKey(junctionIdx, fromWayId));
        return it != total_.end() ? it->second : 0.0;
    }

private:
    static std::string approachKey(int junctionIdx, const std::string& fromWayId) {
        return std::to_string(junctionIdx) + "|" + fromWayId;
    }

    std::unordered_map<std::string, double> total_;
};
