// Headless traffic simulation engine for the "traffic light revamped" project
// (Phase 2 of the simulation plan - no networking yet, see the project's own
// plan doc; Phase 3 adds a WebSocket server + live rendering on top of this).
//
// Usage:
//   sim_engine.exe <map_data.json> <map_data.ch.bin> <vehicles.json>
//                  [--sim-seconds N] [--concurrency N] [--ramp-seconds N]
//                  [--stats-interval N] [--track-vehicle ID]
//                  [--schedule] [--report DIR] [--pace X]
//
//   --schedule   start each trip at its departSec (a day from
//                generate_vehicles.py) instead of whenever there is room;
//                --concurrency is then the most vehicles on the road at once
//                and trips due while it is full wait to leave.
//   --report DIR write the test-suite report there (see day_report.hpp).
//   --pace X     headless only: run no faster than X times real time.
//   --speed X    with the page connected: simulate X seconds per real second
//                (0.1-1000), or 'max' for as fast as the computer allows.
//   --start S    begin S seconds into the day; trips due before then are left
//                out.
//   --warm-until S  run as fast as possible up to here, whatever --speed says:
//                the roads fill up before the part somebody wants to watch.
//   --threads N  threads for route searches (default 1); results do not
//                depend on it.
//
// What this does:
//   - Loads the road network straight from map_data.json (nodes/ways/tags) -
//     NOT from map_data.ch.bin, which only stores a compact routing graph
//     with no per-edge metadata (wayId, lanes, highway class, signal
//     objects...) that the simulation physics/signals need. See
//     road_graph.hpp's RoadGraph.
//   - Loads map_data.ch.bin and runs the existing bidirectional-Dijkstra CH
//     query in-process (backend/engine/routes/ch_graph.hpp) to give each vehicle its
//     initial shortest route at the moment it spawns. That CH route is a
//     SUGGESTION, not gospel - see live_routes.hpp and this
//     file's own reroute step: a vehicle periodically (~every 30s, staggered)
//     and immediately when it gets stuck re-derives a fresh path toward the
//     SAME destination from live per-edge congestion, the way a phone GPS
//     re-routes around traffic. The destination itself never changes.
//   - Loads backend/tools/traffic/generate_vehicles.py's trip manifest (vehicles.json) and
//     spawns vehicles from it, ramping up to a target concurrent count.
//   - Runs a fixed-timestep (20 Hz) simulation in which every vehicle has its
//     own driver - see traffic_model.hpp for how they see, follow, overtake,
//     filter and share junctions, and vehicles.hpp's DriverProfile for who
//     they are. Signals follow redlights.hpp.
//   - Prints periodic stats to stdout/stderr and a final summary - no
//     websocket, no frontend, by design (see the plan's phase breakdown).
//
// Module layout (this file is the orchestrator/networking layer only):
//   - redlights.hpp  - the signal model (fixed-time phase math),
//     RedlightController (the live emergency-preemption arbiter), and
//     AutoWeightBoard (Density/"Auto" mode's live per-approach weight board -
//     rewritten from scratch 2026-09-02). Neither arbiter knows anything
//     about Vehicle or RoadGraph - RedlightController only ever sees small
//     EmergencyReport messages submitted below (see step 3), the same arms-
//     length signal a connected-vehicle GPS ping would give a physical
//     signal controller, and AutoWeightBoard only ever sees a plain
//     (junction, approach, vehicle type, seconds queued) tuple per queued
//     vehicle. This is deliberate: it's what makes Auto/Density mode a
//     genuine reactive/actuated approximation rather than a shortcut that
//     peeks at any vehicle's planned route.
//   - road_graph.hpp - the static map/graph model (RoadGraph, buildRoadGraph)
//     both other modules read.
//   - vehicles.hpp   - Vehicle/TripSpec, the driver's character
//     (DriverProfile) and routing (resolveRoute/LiveRouter).
//   - traffic_model.hpp - how drivers behave: perception, car following,
//     lateral movement, overtaking and junctions.
//   - sim_engine.cpp (this file) - the hand-rolled WebSocket server, JSON
//     wire format, control-message handling, and the main loop that ties
//     the three together tick by tick.
//
// Domain note this file MUST stay in lockstep with: real junctions in this
// map format are NOT shared node ids - osm_to_json.py pulls every road's end
// back a couple of metres from the junction it meets and tags all those
// pulled-back endpoints with a shared tags.join_group (a small clique per
// junction). backend/engine/routes/ch_preprocess.cpp's own header comment documents
// this and builds its routing graph the same way; road_graph.hpp's RoadGraph
// deliberately mirrors that exact topology (chain edges along each way +
// junction clique edges from shared join_group) so that every hop in a CH
// query's unpacked path is guaranteed to resolve to a real edge here - see
// vehicles.hpp's resolveRoute()'s "CH path hop not resolvable" error, which
// would only ever fire if this graph drifted out of sync with
// ch_preprocess.cpp's rules.

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <deque>
#include <functional>
#include <iomanip>
#include <iostream>
#include <limits>
#include <map>
#include <memory>
#include <mutex>
#include <optional>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <thread>
#include <unordered_map>
#include <unordered_set>
#include <vector>

#include <winsock2.h>
#include <ws2tcpip.h>
#include <timeapi.h>

#include "../common/json.hpp"
#include "../routes/ch_graph.hpp"
#include "redlights.hpp"
#include "road_graph.hpp"
#include "vehicles.hpp"
#include "traffic_model.hpp"
#include "nco.hpp"
#include "planner_mode.hpp"
#include "live_routes.hpp"
#include "day_report.hpp"
#include "live_view.hpp"
#include "worker_pool.hpp"

using Clock = std::chrono::steady_clock;
static double elapsedMs(Clock::time_point t0) {
    return std::chrono::duration<double, std::milli>(Clock::now() - t0).count();
}

// Windows' default scheduler timer granularity is commonly ~15ms, which
// std::this_thread::sleep_for rounds up to - even the main loop's ordinary
// per-tick sleep (see step 7) is a nominal ~50ms, so that overshoot alone
// was measured costing the real-time pacing loop a consistent ~15-20% of
// its target rate whatever the speed.
// timeBeginPeriod(1) requests 1ms system-wide scheduler resolution for as
// long as this process holds it (paired with timeEndPeriod in the
// destructor - RAII so it's released on every exit path, including an
// exception unwinding out of main's try block).
struct TimerResolutionGuard {
    TimerResolutionGuard() { timeBeginPeriod(1); }
    ~TimerResolutionGuard() { timeEndPeriod(1); }
};

// ---------------------------------------------------------------------------
// Minimal WebSocket server (RFC 6455), hand-rolled with plain Winsock -
// deliberately zero external dependencies, matching the project's existing
// self-contained g++ -static convention (see backend/engine/routes/ch_preprocess.cpp's
// own build-tooling comments in serve.py). Good enough for what this needs:
// a handful of localhost browser clients, one broadcast text frame per tick,
// and occasional small JSON control messages back.
// ---------------------------------------------------------------------------

// Public-domain-style SHA-1 (RFC 3174) - used only for the handshake's
// Sec-WebSocket-Accept per RFC 6455, not for anything security-sensitive.
static std::array<uint8_t, 20> sha1(const std::string& input) {
    uint32_t h0 = 0x67452301, h1 = 0xEFCDAB89, h2 = 0x98BADCFE, h3 = 0x10325476, h4 = 0xC3D2E1F0;
    std::string msg = input;
    uint64_t ml = (uint64_t)input.size() * 8;
    msg += (char)0x80;
    while (msg.size() % 64 != 56) msg += (char)0x00;
    for (int i = 7; i >= 0; --i) msg += (char)((ml >> (i * 8)) & 0xFF);

    for (size_t chunk = 0; chunk < msg.size(); chunk += 64) {
        uint32_t w[80];
        for (int i = 0; i < 16; ++i) {
            w[i] = ((uint8_t)msg[chunk + i * 4] << 24) | ((uint8_t)msg[chunk + i * 4 + 1] << 16) |
                   ((uint8_t)msg[chunk + i * 4 + 2] << 8) | (uint8_t)msg[chunk + i * 4 + 3];
        }
        for (int i = 16; i < 80; ++i) {
            uint32_t v = w[i - 3] ^ w[i - 8] ^ w[i - 14] ^ w[i - 16];
            w[i] = (v << 1) | (v >> 31);
        }
        uint32_t a = h0, b = h1, c = h2, d = h3, e = h4;
        for (int i = 0; i < 80; ++i) {
            uint32_t f, k;
            if (i < 20) { f = (b & c) | ((~b) & d); k = 0x5A827999; }
            else if (i < 40) { f = b ^ c ^ d; k = 0x6ED9EBA1; }
            else if (i < 60) { f = (b & c) | (b & d) | (c & d); k = 0x8F1BBCDC; }
            else { f = b ^ c ^ d; k = 0xCA62C1D6; }
            uint32_t temp = ((a << 5) | (a >> 27)) + f + e + k + w[i];
            e = d; d = c; c = (b << 30) | (b >> 2); b = a; a = temp;
        }
        h0 += a; h1 += b; h2 += c; h3 += d; h4 += e;
    }
    std::array<uint8_t, 20> out;
    uint32_t hs[5] = {h0, h1, h2, h3, h4};
    for (int i = 0; i < 5; ++i) {
        out[i * 4] = (hs[i] >> 24) & 0xFF; out[i * 4 + 1] = (hs[i] >> 16) & 0xFF;
        out[i * 4 + 2] = (hs[i] >> 8) & 0xFF; out[i * 4 + 3] = hs[i] & 0xFF;
    }
    return out;
}

static std::string base64Encode(const uint8_t* data, size_t len) {
    static const char* tbl = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    std::string out;
    out.reserve(((len + 2) / 3) * 4);
    size_t i = 0;
    for (; i + 2 < len; i += 3) {
        uint32_t n = ((uint32_t)data[i] << 16) | ((uint32_t)data[i + 1] << 8) | data[i + 2];
        out += tbl[(n >> 18) & 0x3F]; out += tbl[(n >> 12) & 0x3F]; out += tbl[(n >> 6) & 0x3F]; out += tbl[n & 0x3F];
    }
    size_t rem = len - i;
    if (rem == 1) {
        uint32_t n = (uint32_t)data[i] << 16;
        out += tbl[(n >> 18) & 0x3F]; out += tbl[(n >> 12) & 0x3F]; out += "==";
    } else if (rem == 2) {
        uint32_t n = ((uint32_t)data[i] << 16) | ((uint32_t)data[i + 1] << 8);
        out += tbl[(n >> 18) & 0x3F]; out += tbl[(n >> 12) & 0x3F]; out += tbl[(n >> 6) & 0x3F]; out += "=";
    }
    return out;
}

static std::string wsAcceptKey(const std::string& clientKey) {
    static const std::string GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11";
    auto digest = sha1(clientKey + GUID);
    return base64Encode(digest.data(), digest.size());
}

static std::string encodeWsFrame(uint8_t opcode, const std::string& payload) {
    std::string out;
    out.push_back((char)(0x80 | (opcode & 0x0F))); // FIN=1, no fragmentation - our messages are small/bounded
    size_t len = payload.size();
    if (len < 126) {
        out.push_back((char)len);
    } else if (len <= 0xFFFF) {
        out.push_back((char)126);
        out.push_back((char)((len >> 8) & 0xFF));
        out.push_back((char)(len & 0xFF));
    } else {
        out.push_back((char)127);
        for (int i = 7; i >= 0; --i) out.push_back((char)((len >> (i * 8)) & 0xFF));
    }
    out += payload; // server->client frames are never masked (RFC 6455 5.1)
    return out;
}

struct WsClient {
    SOCKET sock = INVALID_SOCKET;
    std::string recvBuf;
    std::string sendBuf; // what the socket has not taken yet
    bool handshakeDone = false;
    bool closed = false;
};

// Sends as much as the socket takes now; the rest goes out on the next ticks
// (a frame cut short would garble everything after it).
static void wsFlush(WsClient& c) {
    while (!c.closed && !c.sendBuf.empty()) {
        int n = send(c.sock, c.sendBuf.data(), (int)std::min<size_t>(c.sendBuf.size(), 1 << 20), 0);
        if (n > 0) { c.sendBuf.erase(0, (size_t)n); continue; }
        if (WSAGetLastError() != WSAEWOULDBLOCK) c.closed = true;
        break;
    }
}

// Unicast reply to a single client's own request (e.g. getRoute, see
// handleCommand) - broadcast() below is for the shared per-tick snapshot,
// this is for a one-off response only that one client asked for.
static void wsSendText(WsClient& c, const std::string& payload) {
    if (c.closed || !c.handshakeDone) return;
    c.sendBuf += encodeWsFrame(0x1, payload);
    wsFlush(c);
}

// Consumes header bytes from c.recvBuf up through "\r\n\r\n" once the full
// HTTP upgrade request has arrived (tolerates it arriving across multiple
// recv() calls - see WsServer::pump), extracts Sec-WebSocket-Key, and writes
// the 101 response directly to the socket. Malformed requests just close the
// connection rather than crash the server.
static void tryCompleteHandshake(WsClient& c) {
    size_t pos = c.recvBuf.find("\r\n\r\n");
    if (pos == std::string::npos) return; // wait for the rest
    std::string headerBlock = c.recvBuf.substr(0, pos);
    c.recvBuf.erase(0, pos + 4);

    std::string key;
    size_t lineStart = 0;
    while (lineStart < headerBlock.size()) {
        size_t lineEnd = headerBlock.find('\n', lineStart);
        if (lineEnd == std::string::npos) lineEnd = headerBlock.size();
        std::string line = headerBlock.substr(lineStart, lineEnd - lineStart);
        if (!line.empty() && line.back() == '\r') line.pop_back();
        std::string lower = line;
        for (auto& ch : lower) ch = (char)tolower((unsigned char)ch);
        if (lower.rfind("sec-websocket-key:", 0) == 0) {
            size_t cpos = line.find(':');
            key = line.substr(cpos + 1);
            size_t s = key.find_first_not_of(" \t");
            size_t e = key.find_last_not_of(" \t");
            key = (s == std::string::npos) ? "" : key.substr(s, e - s + 1);
        }
        lineStart = lineEnd + 1;
    }
    if (key.empty()) { c.closed = true; return; }

    std::string accept = wsAcceptKey(key);
    std::ostringstream resp;
    resp << "HTTP/1.1 101 Switching Protocols\r\n"
         << "Upgrade: websocket\r\n"
         << "Connection: Upgrade\r\n"
         << "Sec-WebSocket-Accept: " << accept << "\r\n\r\n";
    std::string respStr = resp.str();
    c.sendBuf += respStr;
    wsFlush(c);
    c.handshakeDone = true;
}

// Extracts and unmasks one complete client->server frame from c.recvBuf if
// one has fully arrived. Returns false if there isn't a complete frame yet
// (leaves recvBuf untouched so the caller can retry after the next recv()).
// A text frame's payload comes back via outText; ping is answered with pong
// internally; close sets shouldClose.
static bool tryReadWsFrame(WsClient& c, std::string& outText, bool& shouldClose) {
    shouldClose = false;
    if (c.recvBuf.size() < 2) return false;
    uint8_t b0 = (uint8_t)c.recvBuf[0], b1 = (uint8_t)c.recvBuf[1];
    bool fin = (b0 & 0x80) != 0;
    int opcode = b0 & 0x0F;
    bool masked = (b1 & 0x80) != 0;
    uint64_t len = b1 & 0x7F;
    size_t pos = 2;
    if (len == 126) {
        if (c.recvBuf.size() < 4) return false;
        len = ((uint8_t)c.recvBuf[2] << 8) | (uint8_t)c.recvBuf[3];
        pos = 4;
    } else if (len == 127) {
        if (c.recvBuf.size() < 10) return false;
        len = 0;
        for (int i = 0; i < 8; ++i) len = (len << 8) | (uint8_t)c.recvBuf[2 + i];
        pos = 10;
    }
    uint8_t maskKey[4] = {0, 0, 0, 0};
    if (masked) {
        if (c.recvBuf.size() < pos + 4) return false;
        for (int i = 0; i < 4; ++i) maskKey[i] = (uint8_t)c.recvBuf[pos + i];
        pos += 4;
    }
    if (c.recvBuf.size() < pos + (size_t)len) return false;
    std::string payload = c.recvBuf.substr(pos, (size_t)len);
    if (masked) for (size_t i = 0; i < payload.size(); ++i) payload[i] = (char)((uint8_t)payload[i] ^ maskKey[i % 4]);
    c.recvBuf.erase(0, pos + (size_t)len);

    if (opcode == 0x8) { shouldClose = true; return true; }
    if (opcode == 0x9) { // ping -> pong, same payload
        c.sendBuf += encodeWsFrame(0xA, payload);
        wsFlush(c);
        return true;
    }
    if (opcode == 0x1 && fin) outText = std::move(payload); // text frame, unfragmented (our clients never fragment)
    return true;
}

class WsServer {
public:
    bool start(int port) {
        WSADATA wsa;
        if (WSAStartup(MAKEWORD(2, 2), &wsa) != 0) return false;
        listenSock_ = socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
        if (listenSock_ == INVALID_SOCKET) return false;
        // Deliberately NOT setting SO_REUSEADDR: each run is a fresh process
        // (no quick-restart-same-process case to work around), and on
        // Windows SO_REUSEADDR's looser semantics can let a second process
        // silently bind the same port instead of a real conflict failing
        // loudly here - serve.py's start_sim_engine() is the actual guard
        // against a duplicate launch, but a plain exclusive bind is a good
        // second line of defense against anything started outside it.
        sockaddr_in addr{};
        addr.sin_family = AF_INET;
        addr.sin_port = htons((u_short)port);
        addr.sin_addr.s_addr = inet_addr("127.0.0.1");
        if (bind(listenSock_, (sockaddr*)&addr, sizeof(addr)) != 0) return false;
        if (listen(listenSock_, 16) != 0) return false;
        u_long mode = 1;
        ioctlsocket(listenSock_, FIONBIO, &mode);
        return true;
    }

    // Accepts any pending connections, drains available bytes from every
    // client, advances handshakes, and dispatches complete text messages to
    // onCommand. Non-blocking throughout - safe to call once per simulation
    // tick without ever stalling the physics loop on network I/O.
    void pump(const std::function<void(const std::string&, WsClient&)>& onCommand) {
        while (true) {
            SOCKET s = accept(listenSock_, nullptr, nullptr);
            if (s == INVALID_SOCKET) break;
            u_long mode = 1;
            ioctlsocket(s, FIONBIO, &mode);
            auto c = std::make_unique<WsClient>();
            c->sock = s;
            clients_.push_back(std::move(c));
        }

        for (auto& cp : clients_) {
            WsClient& c = *cp;
            wsFlush(c);
            if (c.closed) continue;
            char buf[16384];
            while (true) {
                int n = recv(c.sock, buf, sizeof(buf), 0);
                if (n > 0) { c.recvBuf.append(buf, n); if (n < (int)sizeof(buf)) break; continue; }
                if (n == 0) { c.closed = true; }
                else if (WSAGetLastError() != WSAEWOULDBLOCK) { c.closed = true; }
                break;
            }
            if (c.closed) continue;
            if (!c.handshakeDone) { tryCompleteHandshake(c); continue; }
            std::string text; bool shouldClose;
            while (tryReadWsFrame(c, text, shouldClose)) {
                if (shouldClose) { c.closed = true; break; }
                if (!text.empty()) { onCommand(text, c); text.clear(); }
            }
        }

        clients_.erase(std::remove_if(clients_.begin(), clients_.end(), [](std::unique_ptr<WsClient>& cp) {
            if (cp->closed) { closesocket(cp->sock); return true; }
            return false;
        }), clients_.end());
    }

    // A client still taking in an earlier snapshot misses this one: the next
    // supersedes it anyway. So a slow reader never holds the simulation up.
    static bool ready(const WsClient& c) { return c.handshakeDone && !c.closed && c.sendBuf.empty(); }
    bool anyReady() const { return std::any_of(clients_.begin(), clients_.end(), [](const auto& c) { return ready(*c); }); }
    void broadcast(const std::string& json) {
        std::string frame;
        for (auto& cp : clients_) {
            if (!ready(*cp)) continue;
            if (frame.empty()) frame = encodeWsFrame(0x1, json);
            cp->sendBuf = frame;
            wsFlush(*cp);
        }
    }
    // Before the engine ends: gives every client up to a second to take what is left.
    void drain() {
        for (int i = 0; i < 100; ++i) {
            bool left = false;
            for (auto& cp : clients_) { wsFlush(*cp); left |= !cp->closed && !cp->sendBuf.empty(); }
            if (!left) break;
            std::this_thread::sleep_for(std::chrono::milliseconds(10));
        }
    }

    size_t clientCount() const { return clients_.size(); }

private:
    SOCKET listenSock_ = INVALID_SOCKET;
    std::vector<std::unique_ptr<WsClient>> clients_;
};

static void appendJsonString(std::string& out, const std::string& s) {
    out += '"';
    for (char c : s) {
        switch (c) {
            case '"': out += "\\\""; break;
            case '\\': out += "\\\\"; break;
            case '\n': out += "\\n"; break;
            case '\r': out += "\\r"; break;
            case '\t': out += "\\t"; break;
            default:
                if ((unsigned char)c < 0x20) { char buf[8]; snprintf(buf, sizeof(buf), "\\u%04x", c); out += buf; }
                else out += c;
        }
    }
    out += '"';
}

// How the engine sources the vehicles it simulates. Orthogonal to SignalMode
// (which decides how traffic LIGHTS behave) - this decides who is on the road
// at all:
//
//   Simulation - the original behaviour. The engine spawns the synthetic
//     trips listed in the vehicles.json manifest ("already positioned
//     vehicles": each trip has a fixed start/end node decided ahead of time by
//     generate_vehicles.py) and drives them with the full IDM/lane-change/
//     gating model. Real GPS-tracked vehicles, if any device happens to be
//     reporting, are still accepted and rendered alongside them.
//
//   Realistic - the map reflects only the physical world. NO synthetic trip is
//     ever spawned, and any synthetic vehicle still on the road at the moment
//     the mode is entered is removed immediately (not left to finish its trip)
//     so the operator never sees a manifest vehicle in this mode. The only
//     vehicles that exist are the externally tracked ones fed in by
//     fear_backend's liveVehicleUpdate - one per real device reporting GPS.
//     The engine deliberately keeps running with zero vehicles here, waiting
//     for a device to connect, instead of treating an empty map as
//     end-of-run (see the main loop's allDone check).
//
// Set at launch with --mode, and switchable live with
// {"cmd":"setSimMode","value":"simulation"|"realistic"}. Switching back to
// Simulation rewinds the spawn cursor so the manifest repopulates the map
// rather than resuming a half-consumed trip list.
enum class SimMode { Simulation, Realistic };

static SimMode simModeFromString(const std::string& s) {
    if (s == "realistic" || s == "real" || s == "live") return SimMode::Realistic;
    return SimMode::Simulation;
}
static const char* simModeToString(SimMode m) {
    return m == SimMode::Realistic ? "realistic" : "simulation";
}

struct TypeStats { long long count = 0; double sumTripSec = 0; };
struct EmergencyStats { long long count = 0; double sumResponseSec = 0, sumTransportSec = 0; };

// Compact JSON build (hand-rolled, matching ch_preprocess.cpp/ch_query.cpp's
// own approach - no library) for the per-tick broadcast. vehicleType is
// always one of this project's own small fixed set (never externally
// supplied), so no escaping is needed for it.
// How the engine's clock runs while a page is connected.
struct LiveClock {
    double speed = 1.0;      // simulated seconds per real second, 0 = as fast as possible
    double rate = 0.0;       // what it really does, measured over the last second
    double warmUntil = 0.0;  // up to here as fast as possible (--warm-until)
    double end = 0.0;        // when the run ends
    bool day = false;        // a day of trips (--schedule): clock 0 is 05:00
    bool paused = false;
};
static double parseSpeed(const std::string& s) {
    return s == "max" ? 0.0 : std::max(0.1, std::min(1000.0, std::stod(s)));
}

// Stations emergency vehicles can be sent from, by vehicle type (from the
// trip file's meta.depots).
struct Depot { std::string amenityId, name, nodeId; double x, y; };
using Depots = std::unordered_map<std::string, std::vector<Depot>>;

static std::string buildStateJson(double simClock, const LiveClock& clock, const std::vector<Vehicle>& vehicles, const RoadGraph& rg,
                                   long long totalSpawned, long long totalCompleted, size_t totalTrips, SignalMode signalMode,
                                   const RedlightController& redlights, const AutoWeightBoard& autoWeights,
                                   const std::unordered_map<std::string, TypeStats>& completedByType,
                                   const EmergencyStats& emergencyStats, long long totalStuckVehicles, SimMode simMode,
                                   bool isFinal = false) {
    std::string out;
    out.reserve(vehicles.size() * 72 + 128);
    char buf[64];
    auto appendNum = [&](double v, int decimals) {
        snprintf(buf, sizeof(buf), "%.*f", decimals, v);
        out += buf;
    };
    out += "{\"type\":\"state\",\"t\":"; appendNum(simClock, 2);
    // Sent once, right before the engine's main loop actually exits (natural
    // end-of-run OR a manual stop) - see main()'s closing broadcast, sent
    // unconditionally so sim-client.js's end-of-run popup (see
    // showSimStatsModal) reliably fires even when nobody clicked Stop.
    if (isFinal) out += ",\"final\":true";
    out += ",\"spawned\":"; out += std::to_string(totalSpawned);
    out += ",\"completed\":"; out += std::to_string(totalCompleted);
    out += ",\"total\":"; out += std::to_string(totalTrips);
    out += ",\"mode\":\""; out += signalModeToString(signalMode); out += "\"";
    out += ",\"clock\":{\"speed\":"; appendNum(clock.speed, 2);
    out += ",\"rate\":"; appendNum(clock.rate, 2);
    out += ",\"end\":"; appendNum(clock.end, 0);
    if (clock.day) out += ",\"day\":1";
    if (clock.paused) out += ",\"paused\":1";
    if (simClock < clock.warmUntil) { out += ",\"warmUntil\":"; appendNum(clock.warmUntil, 0); }
    out += "}";
    // Which vehicle source the engine is running on (see SimMode) plus how
    // many real, GPS-tracked devices are currently on the map. Both are sent
    // every tick rather than only on change: sim-client.js can attach to an
    // already-running engine at any time (see its reconnect path), so the
    // stream itself has to be self-describing - there is no "current mode"
    // handshake to miss.
    out += ",\"simMode\":\""; out += simModeToString(simMode); out += "\"";
    {
        long long liveNow = 0;
        for (const Vehicle& lv : vehicles) if (lv.active && lv.externallyTracked) liveNow++;
        out += ",\"liveVehicles\":"; out += std::to_string(liveNow);
    }
    // Under EmergencyOnly/Density mode a signalized junction's lamp colors
    // are decided live, server-side from RedlightController (see the main
    // loop's step 3 and redlights.hpp's SignalMode comment), not the
    // fixed-time math front-end/js/core/redlight.js runs locally from the clock
    // alone - so those colors have to be streamed explicitly here for the
    // client to render correctly (see sim-client.js's handling of this
    // field). Only ever non-empty for this map's 41 signalized junctions.
    //   - EmergencyOnly mode with no preemption (Clearing or Active - see
    //     redlights.hpp's PreemptPhase) currently pending for a given
    //     junction is deliberately SKIPPED here entirely (not just "colored
    //     the same as default") - that junction is left out of this array so
    //     the client falls back to its own ordinary fixed-time computation
    //     (same math, kept in lockstep via Sim.clockSec - see sim-client.js),
    //     which is what lets it show a genuine countdown timer rather than a
    //     frozen "0".
    //   - Density mode always emits every signalized junction (it has no
    //     fixed-time fallback to defer to).
    //   - Either mode, the preempted approach itself is forced green for the
    //     WHOLE preemption episode (see the main loop's step 3 - an
    //     emergency-capable vehicle within its preemption lead time of
    //     arriving, or currently crossing) - Clearing included, not just
    //     Active, so the emergency vehicle is never made to wait on its own
    //     preemption. Every OTHER approach is untouched (ordinary logic
    //     still decides it, a currently-green one relabelled yellow as an
    //     early warning) until the junction reaches Active, at which point
    //     every other approach that would genuinely CONFLICT with the
    //     priority movement is forced red (movementsCompatible, same rule
    //     Density's own arbitration trusts) - real preemption, not just a
    //     priority nudge, but not a blanket stop for approaches that
    //     provably can't collide with it either (see redlights.hpp's
    //     PreemptPhase comment for the real gridlock this avoids).
    if (signalMode != SignalMode::Default) {
        out += ",\"lamps\":[";
        bool firstLamp = true;
        for (size_t ji = 0; ji < rg.junctions.size(); ++ji) {
            const JunctionInfo& jn = rg.junctions[ji];
            if (!jn.signal.present) continue;
            PreemptStatus preempt = redlights.preemptStatus((int)ji, simClock);
            bool preempted = preempt.phase != PreemptPhase::None;
            bool clearing = preempt.phase == PreemptPhase::Clearing;
            if (signalMode == SignalMode::EmergencyOnly && preempt.phase == PreemptPhase::None) continue;
            std::unordered_set<std::string> seen;
            std::vector<const JunctionEdge*> approaches;
            for (int edgeIdx : jn.edgeIndices) {
                const JunctionEdge& je = rg.junctionEdges[edgeIdx];
                if (!seen.insert(je.fromWayId + "|" + je.movement).second) continue;
                approaches.push_back(&je);
            }
            const char* reason = preempted ? "emergency" : "density";
            std::vector<std::string> colors(approaches.size());
            // Step 1: each approach's ORDINARY color, ignoring preemption
            // entirely - the fallback for whichever approaches preemption
            // doesn't override below (every approach during Clearing except
            // the winner, and - see step 2 - any Active approach that's
            // provably compatible with the priority movement, not just the
            // winner itself).
            if (signalMode == SignalMode::EmergencyOnly) {
                // Only reachable at all here as Clearing or Active (a fully
                // idle EmergencyOnly junction already hit the `continue`
                // above) - the SAME fixed-time math the client's own local
                // fallback uses when a junction isn't streamed at all.
                for (size_t i = 0; i < approaches.size(); ++i)
                    colors[i] = computeLampColor(jn.signal, rg.nodeId[jn.primaryNodeIdx], rg.redlightGroups,
                                                  approaches[i]->fromWayId, approaches[i]->movement, simClock);
            } else {
                // One approach green at a time (the rule this project's signals
                // follow - see backend/tools/maps/signal_rules.py): the main loop's
                // Density admission serves a single approach, jn.densityWay,
                // and this renders exactly that - green for it, red for every
                // other approach, and yellow for it while a switch waits for
                // the junction to clear (jn.densityPending).
                for (size_t i = 0; i < approaches.size(); ++i) {
                    bool served = !jn.densityWay.empty() && approaches[i]->fromWayId == jn.densityWay;
                    colors[i] = served ? (jn.densityPending.empty() ? "green" : "yellow") : "red";
                }
            }
            // Step 2: preemption overrides on top of the ordinary colors
            // above - matching the main loop's step 3 gating exactly (see
            // redlights.hpp's PreemptPhase comment).
            if (preempted) {
                // One approach green at a time under preemption too: the
                // emergency vehicle's approach is green for the whole episode
                // (see the main loop's step 3 for why Clearing included);
                // while Clearing, whatever else had the green finishes on
                // yellow; once Active, every other approach is red.
                for (size_t i = 0; i < approaches.size(); ++i) {
                    if (approaches[i]->fromWayId == preempt.fromWayId) colors[i] = "green";
                    else if (clearing) { if (colors[i] == "green") colors[i] = "yellow"; }
                    else colors[i] = "red";
                }
            }
            for (size_t i = 0; i < approaches.size(); ++i) {
                if (!firstLamp) out += ",";
                firstLamp = false;
                out += "{\"nodeId\":"; appendJsonString(out, rg.nodeId[jn.primaryNodeIdx]);
                out += ",\"wayId\":"; appendJsonString(out, approaches[i]->fromWayId);
                out += ",\"movement\":"; appendJsonString(out, approaches[i]->movement);
                out += ",\"color\":\""; out += colors[i]; out += "\"";
                out += ",\"r\":\""; out += reason; out += "\"}";
            }
        }
        out += "]";
    }
    // Auto/Density mode's live per-approach weight (seconds-queued x
    // vehicle-type weight, summed per approach - see redlights.hpp's
    // AutoWeightBoard) - streamed unkeyed by movement (one entry per
    // fromWayId, not per lamp) purely for display: the frontend's node
    // inspector shows this when a signalized junction is selected, so a user
    // can see WHY a given approach is winning (or not). Only ever non-empty
    // in Auto/Density mode; harmless/empty otherwise.
    if (followsQueues(signalMode)) {
        out += ",\"approachWeights\":[";
        bool firstWeightEntry = true;
        for (size_t ji = 0; ji < rg.junctions.size(); ++ji) {
            const JunctionInfo& jn = rg.junctions[ji];
            if (!jn.signal.present) continue;
            std::unordered_set<std::string> seenApproachWay;
            for (int edgeIdx : jn.edgeIndices) {
                const JunctionEdge& je = rg.junctionEdges[edgeIdx];
                if (!seenApproachWay.insert(je.fromWayId).second) continue;
                double weight = autoWeights.weightFor((int)ji, je.fromWayId);
                if (!firstWeightEntry) out += ",";
                firstWeightEntry = false;
                out += "{\"nodeId\":"; appendJsonString(out, rg.nodeId[jn.primaryNodeIdx]);
                out += ",\"wayId\":"; appendJsonString(out, je.fromWayId);
                out += ",\"weight\":"; appendNum(weight, 1);
                out += "}";
            }
        }
        out += "]";
    }
    // Live "currently stuck right now" snapshot (see Vehicle::stoppedDurationSec)
    // - computed as its own quick pass since the per-vehicle loop that also
    // emits each one's "stk" flag runs AFTER this stats block below.
    long long stuckNow = 0;
    for (auto& v : vehicles) if (v.active && v.stoppedDurationSec > 5.0) stuckNow++;

    out += ",\"stats\":{";
    {
        long long allCount = 0; double allSum = 0;
        for (auto& [ty, ts] : completedByType) { allCount += ts.count; allSum += ts.sumTripSec; }
        out += "\"completedTotal\":"; out += std::to_string(allCount);
        out += ",\"avgTripSec\":"; appendNum(allCount ? allSum / allCount : 0.0, 1);
        out += ",\"byType\":{";
        bool firstTy = true;
        for (auto& [ty, ts] : completedByType) {
            if (!firstTy) out += ",";
            firstTy = false;
            out += "\""; out += ty; out += "\":{\"count\":"; out += std::to_string(ts.count);
            out += ",\"avgTripSec\":"; appendNum(ts.count ? ts.sumTripSec / ts.count : 0.0, 1);
            out += "}";
        }
        out += "}";
        out += ",\"emergency\":{\"count\":"; out += std::to_string(emergencyStats.count);
        out += ",\"avgResponseSec\":"; appendNum(emergencyStats.count ? emergencyStats.sumResponseSec / emergencyStats.count : 0.0, 1);
        out += ",\"avgTransportSec\":"; appendNum(emergencyStats.count ? emergencyStats.sumTransportSec / emergencyStats.count : 0.0, 1);
        out += "}";
        // Two distinct numbers, both wanted in the end-of-run report (see
        // sim-client.js's showSimStatsModal): stuckTotal is a monotonically
        // increasing count of DISTINCT vehicles that were ever stuck >5s at
        // any point in the run (Vehicle::stuckCounted latches this); stuckNow
        // is a live snapshot of how many are stuck AT THIS EXACT MOMENT -
        // the number that matters when the run stops.
        out += ",\"stuckTotal\":"; out += std::to_string(totalStuckVehicles);
        out += ",\"stuckNow\":"; out += std::to_string(stuckNow);
    }
    out += "}";
    out += ",\"vehicles\":[";
    bool first = true;
    for (auto& v : vehicles) {
        if (!v.active) continue;
        // x/y is the centre of the body exactly where it is on the road, lane
        // position included; h is the way the body points.
        if (!first) out += ",";
        first = false;
        out += "{\"id\":"; out += std::to_string(v.id);
        out += ",\"x\":"; appendNum(v.cx, 2);
        out += ",\"y\":"; appendNum(v.cy, 2);
        out += ",\"h\":"; appendNum(v.heading, 3);
        out += ",\"s\":"; appendNum(v.speed * 3.6, 1);
        out += ",\"l\":"; appendNum(v.length, 1);
        out += ",\"w\":"; appendNum(v.width, 1);
        out += ",\"ty\":\""; out += v.vehicleType; out += "\"";
        // Auto/Density mode's green queue-chain dot (see vehicles.hpp's
        // Vehicle::autoDotOn/autoDotSince and the main loop's step 3) - the
        // actual number of seconds THIS vehicle has personally been queued,
        // the same number AutoWeightBoard is scoring it by, so the frontend
        // dot can reflect real elapsed time rather than a bare on/off flag.
        // Omitted rather than sent as 0 for every other vehicle, matching
        // this function's existing sparse-field convention.
        // Mood right now (0 calm - 100 worked up) and what the driver is doing
        // (the Act enum's number) - shown in the selected vehicle's panel.
        if (!v.externallyTracked) {
            out += ",\"fr\":"; out += std::to_string((int)std::lround(v.frustration * 100));
            out += ",\"ac\":"; out += std::to_string((int)v.act);
        }
        if (v.autoDotOn) { out += ",\"aw\":"; appendNum(std::max(0.0, simClock - v.autoDotSince), 1); }
        // "ep" (emergencyPhase, only while v.emergency): 1 = still en route
        // to the incident, 2 = incident reached, now en route to its home
        // depot - lets the frontend's Emergency Control sidebar know when a
        // dispatched vehicle has actually ARRIVED (see this file's own
        // emergencyPhase comment on vehicles.hpp's Vehicle struct) and keep
        // its incident card visible until then, rather than just going by
        // "em" alone, which stays 1 for the WHOLE round trip including the
        // way home.
        if (v.emergency) { out += ",\"em\":1,\"ep\":"; out += std::to_string(v.emergencyPhase); }
        // Live "stuck >5s" flag - drives sim-client.js's magenta dot; the
        // SAME condition stuckNow above already counted, computed here per
        // vehicle rather than threaded through as a precomputed set.
        if (v.stoppedDurationSec > 5.0) out += ",\"stk\":1";
        // Real, GPS-tracked vehicle (see Vehicle::externallyTracked /
        // handleCommand's liveVehicleUpdate) - "vid" is fear_backend's own
        // external vehicle id string, for the frontend to label it with
        // instead of the engine-internal placeholder "id".
        if (v.externallyTracked) { out += ",\"live\":1,\"vid\":"; appendJsonString(out, v.externalVehicleId); }
        out += "}";
    }
    out += "]}";
    return out;
}

// Response to a {"cmd":"getRoute","id":N} request (see handleCommand) - the
// vehicle's full planned route as a polyline of real map coordinates, for
// the frontend's click-a-vehicle-to-see-its-path feature, and "at", the step
// it is on now. The page asks again while a vehicle is selected, since routes
// change with the traffic. `v` null (vehicle not found, or finished/not active) yields
// an empty points array rather than an error - the client treats that as
// "nothing to draw", not a failure.
static std::string buildRouteJson(int id, const Vehicle* v, const RoadGraph& rg) {
    std::string out;
    char buf[64];
    auto appendNum = [&](double val) { snprintf(buf, sizeof(buf), "%.2f", val); out += buf; };
    out += "{\"type\":\"route\",\"id\":"; out += std::to_string(id); out += ",\"points\":[";
    if (v) {
        bool first = true;
        auto emit = [&](int nodeIdx) {
            if (!first) out += ",";
            first = false;
            out += "["; appendNum(rg.nodeX[nodeIdx]); out += ","; appendNum(rg.nodeY[nodeIdx]); out += "]";
        };
        for (const RouteStep& s : v->route) { // (one point per step, then the end)
            emit(s.isJunction ? rg.junctionEdges[s.edgeIndex].from : rg.chainEdges[s.edgeIndex].from);
        }
        if (!v->route.empty()) {
            const RouteStep& last = v->route.back();
            emit(last.isJunction ? rg.junctionEdges[last.edgeIndex].to : rg.chainEdges[last.edgeIndex].to);
        }
    }
    out += "],\"at\":"; out += std::to_string(v ? v->routeIdx : 0); out += "}";
    return out;
}

// Response to a {"cmd":"getVehicleInfo","id":N} request - the vehicle's full
// generated tag set (see generate_vehicles.py's per-vehicle record) for the
// frontend's click-to-inspect detail panel. These are all static, decided
// once at generation time, so a plain read of the already-loaded TripSpec is
// enough - no need to touch the live Vehicle state (the per-tick broadcast
// already carries that: x/y/h/s/o/l/w). `t` null (id not found) yields a
// bare object with just the id, matching buildRouteJson's "missing means
// empty, not an error" convention.
static std::string buildVehicleInfoJson(int id, const TripSpec* t) {
    std::string out;
    char buf[64];
    auto appendNum = [&](double val, int decimals) { snprintf(buf, sizeof(buf), "%.*f", decimals, val); out += buf; };
    out += "{\"type\":\"vehicleInfo\",\"id\":"; out += std::to_string(id);
    if (t) {
        out += ",\"vehicleType\":"; appendJsonString(out, t->vehicleType);
        out += ",\"startNodeId\":"; appendJsonString(out, t->startNodeId);
        out += ",\"endNodeId\":"; appendJsonString(out, t->endNodeId);
        out += ",\"length\":"; appendNum(t->length, 2);
        out += ",\"width\":"; appendNum(t->width, 2);
        if (t->height > 0) { out += ",\"height\":"; appendNum(t->height, 2); }
        if (t->weightKg > 0) { out += ",\"weightKg\":"; appendNum(t->weightKg, 0); }
        out += ",\"maxSpeedKmh\":"; appendNum(t->maxSpeedKmh, 1);
        if (t->accelMps2 > 0) { out += ",\"accelMps2\":"; appendNum(t->accelMps2, 2); }
        if (t->driverAge > 0) { out += ",\"driverAge\":"; appendNum(t->driverAge, 0); }
        if (t->responseTimeSec > 0) { out += ",\"responseTimeSec\":"; appendNum(t->responseTimeSec, 2); }
        const DriverProfile d = makeDriver(*t);
        out += ",\"driver\":{\"aggressiveness\":"; appendNum(d.aggressiveness, 2);
        out += ",\"calmness\":"; appendNum(d.calmness, 2);
        out += ",\"speedFactor\":"; appendNum(d.speedFactor, 2);
        out += ",\"visionRangeM\":"; appendNum(d.visionRangeM, 0);
        out += ",\"visionHalfAngle\":"; appendNum(d.visionHalfAngle, 3); out += "}";
        if (!t->homeAmenityId.empty()) { out += ",\"homeAmenityId\":"; appendJsonString(out, t->homeAmenityId); }
        if (!t->homeDepotName.empty()) { out += ",\"homeDepotName\":"; appendJsonString(out, t->homeDepotName); }
    }
    out += "}";
    return out;
}

// Splices a freshly CH-resolved route from `v`'s current position onto
// `incidentNodeId`, then flags it emergency/phase 1 (see stepToNode/
// resolveRoute) - the dispatch mechanics shared by both triggerEmergency
// (manual, one already-selected vehicle) and dispatchIncident (auto, nearest
// N per requested type) below. Flagging emergency is what EmergencyOnly/
// Density mode's junction preemption keys off of (via an EmergencyReport -
// see the main loop's step 3), and dispatchTime is what lets the eventual
// incident/depot arrivals report response/transport times (see the
// edge-transition step and buildStateJson's "stats" field). Returns false
// (leaving `v` untouched) if no route could be resolved.
static bool dispatchVehicleToIncident(Vehicle& v, const RoadGraph& rg, const ChGraph& chg,
                                       const std::string& incidentNodeId, double simClock, std::string& err) {
    std::string fromNodeId = rg.nodeId[stepToNode(rg, v.route[v.routeIdx])];
    std::vector<RouteStep> newRoute = resolveRoute(rg, chg, fromNodeId, incidentNodeId, err);
    if (newRoute.empty()) return false;
    v.route.resize(v.routeIdx + 1);
    v.route.insert(v.route.end(), newRoute.begin(), newRoute.end());
    v.admitted = false;
    v.emergency = true;
    v.emergencyPhase = 1;
    v.dispatchTime = simClock;
    v.incidentArrivalTime = -1.0;
    return true;
}

// Control messages from the frontend - setSpeed/stop/getRoute/getVehicleInfo/
// setSignalMode/triggerEmergency/dispatchIncident all do
// something now. triggerEmergency dispatches one already-selected, already-
// active emergency-capable vehicle (ambulance/firetruck/police) to a clicked
// map point. dispatchIncident (Phase 5's incident-preset system) is the auto
// version: given a per-type requested count, it ranks every active,
// not-already-`emergency` vehicle of each requested type by straight-line
// distance to the incident and dispatches the closest N of each - a plain
// O(n) scan + sort, fine since this fires roughly every couple of
// sim-minutes (a periodic frontend prompt), never per tick. Both funnel into
// dispatchVehicleToIncident above for the actual route-splice + flag work.
static void handleCommand(const std::string& text, WsClient& fromClient, LiveClock& clock, bool& stopRequested,
                           SignalMode& signalMode, std::vector<Vehicle>& vehicles,
                           const RoadGraph& rg, const ChGraph& chg, std::vector<TripSpec>& trips, std::deque<size_t>& urgent,
                           const std::unordered_map<std::string, std::string>& depotNodeByAmenityId, const Depots& depots,
                           double simClock, size_t liveVehicleSlotBase, int maxLiveVehicles,
                           std::unordered_map<std::string, int>& liveSlotByExternalId, SimMode& simMode) {
    try {
        JsonValue msg = JsonParser(text).parse();
        auto cmd = msg.str("cmd");
        if (!cmd) return;
        if (*cmd == "setSpeed") {
            auto name = msg.str("value"); // "max", or a number
            clock.speed = name ? parseSpeed(*name) : std::max(0.1, std::min(1000.0, msg.num("value").value_or(1.0)));
            if (clock.speed > 0) std::cerr << "[sim] speed set to " << clock.speed << "x\n";
            else std::cerr << "[sim] speed set to as fast as possible\n";
        } else if (*cmd == "pause") {
            const JsonValue* on = msg.find("value");
            clock.paused = on && on->type == JsonValue::Type::Bool && on->boolVal;
            std::cerr << "[sim] " << (clock.paused ? "paused" : "resumed") << "\n";
        } else if (*cmd == "stop") {
            stopRequested = true;
        } else if (*cmd == "setSignalMode") {
            auto val = msg.str("value");
            if (val) signalMode = signalModeFromString(*val);
            std::cerr << "[sim] signal-control mode set to " << signalModeToString(signalMode) << "\n";
        } else if (*cmd == "getRoute") {
            int id = (int)msg.num("id").value_or(-1);
            const Vehicle* found = nullptr;
            for (auto& v : vehicles) if (v.id == id && v.active) { found = &v; break; }
            wsSendText(fromClient, buildRouteJson(id, found, rg));
        } else if (*cmd == "getVehicleInfo") {
            int id = (int)msg.num("id").value_or(-1);
            const TripSpec* found = nullptr;
            for (auto& t : trips) if (t.id == id) { found = &t; break; }
            wsSendText(fromClient, buildVehicleInfoJson(id, found));
        } else if (*cmd == "triggerEmergency") {
            int id = (int)msg.num("id").value_or(-1);
            double x = msg.num("x").value_or(0.0), y = msg.num("y").value_or(0.0);
            Vehicle* found = nullptr;
            for (auto& v : vehicles) if (v.id == id && v.active) { found = &v; break; }
            if (!found) { std::cerr << "[sim] triggerEmergency ignored: vehicle " << id << " not active\n"; return; }
            if (found->externallyTracked) { std::cerr << "[sim] triggerEmergency ignored: vehicle " << id << " is a real GPS vehicle (dispatched via fear_backend)\n"; return; }
            if (!isEmergencyCapable(found->vehicleType)) {
                std::cerr << "[sim] triggerEmergency ignored: vehicle " << id << " (" << found->vehicleType << ") is not emergency-capable\n";
                return;
            }
            std::string incidentNodeId = nearestRoutableNodeId(rg, x, y);
            std::string err;
            if (!dispatchVehicleToIncident(*found, rg, chg, incidentNodeId, simClock, err)) {
                std::cerr << "[sim] WARN emergency dispatch route failed for vehicle " << id << ": " << err << "\n";
                return;
            }
            std::cerr << "[sim] emergency dispatch: vehicle " << id << " -> incident near node " << incidentNodeId << "\n";
        } else if (*cmd == "dispatchIncident") {
            double x = msg.num("x").value_or(0.0), y = msg.num("y").value_or(0.0);
            std::string incidentNodeId = nearestRoutableNodeId(rg, x, y);
            const JsonValue* countsVal = msg.find("counts");
            if (!countsVal || countsVal->type != JsonValue::Type::Object) {
                std::cerr << "[sim] dispatchIncident ignored: missing 'counts'\n";
                return;
            }
            // incidentId is a purely client-side correlation token (the
            // sidebar incident card's own local id) - opaque to the engine,
            // just echoed straight back in the ack so the frontend can match
            // this response to the right card even if several dispatch
            // requests are in flight at once (see sim-client.js's
            // liveSimHandleDispatchAck).
            auto incidentIdVal = msg.num("incidentId");
            std::string ack = "{\"type\":\"dispatchAck\"";
            if (incidentIdVal) { ack += ",\"incidentId\":"; ack += std::to_string((long long)*incidentIdVal); }
            ack += ",\"dispatched\":{";
            bool firstType = true;
            for (auto& kv : countsVal->objVal) {
                const std::string& type = kv.first;
                const JsonValue& countVal = kv.second;
                if (countVal.type != JsonValue::Type::Number) continue;
                int requested = (int)countVal.numVal;
                if (requested <= 0) continue;
                if (!isEmergencyCapable(type)) {
                    std::cerr << "[sim] dispatchIncident ignored non-emergency-capable type: " << type << "\n";
                    continue;
                }
                // Nearest-first: every active, not-already-responding
                // vehicle of this type, ranked by straight-line distance to
                // the incident (a real route-cost ranking would be truer but
                // isn't worth a CH query per candidate here - this already
                // only fires a few times a sim-minute).
                std::vector<std::pair<double, size_t>> candidates;
                for (size_t i = 0; i < vehicles.size(); ++i) {
                    Vehicle& v = vehicles[i];
                    if (!v.active || v.emergency || v.externallyTracked || v.vehicleType != type) continue; // a real GPS vehicle is dispatched by fear_backend, never by the sim
                    double dx = v.cx - x, dy = v.cy - y;
                    candidates.emplace_back(dx * dx + dy * dy, i);
                }
                std::sort(candidates.begin(), candidates.end(),
                          [](const auto& a, const auto& b) { return a.first < b.first; });

                // Tracks each dispatched vehicle's own index into vehicles[]/
                // trips[] (the two arrays are spawned parallel - see the main
                // loop's trySpawnIndex) alongside its id, purely so the ack
                // below can look up trips[idx].homeDepotName/homeAmenityId -
                // the hospital (or station) it'll head to once it reaches
                // this incident (see the phase 1->2 hand-off) - without a
                // second linear scan by id.
                std::vector<std::pair<int, size_t>> dispatchedList;
                for (auto& cand : candidates) {
                    if ((int)dispatchedList.size() >= requested) break;
                    std::string err;
                    if (dispatchVehicleToIncident(vehicles[cand.second], rg, chg, incidentNodeId, simClock, err)) {
                        dispatchedList.push_back({vehicles[cand.second].id, cand.second});
                    }
                }
                // Nobody free on the road: the rest leave from the nearest
                // station, like the emergencies planned into the day.
                std::vector<const TripSpec*> fromStation;
                auto stations = depots.find(type);
                if (stations != depots.end() && !stations->second.empty()) {
                    const Depot& d = *std::min_element(stations->second.begin(), stations->second.end(), [&](const Depot& a, const Depot& b) {
                        return std::hypot(a.x - x, a.y - y) < std::hypot(b.x - x, b.y - y); });
                    std::string err;
                    if (d.nodeId != incidentNodeId && !resolveRoute(rg, chg, d.nodeId, incidentNodeId, err).empty()) {
                        int id = 0;
                        for (auto& t : trips) id = std::max(id, t.id);
                        const size_t first = trips.size();
                        for (int k = (int)dispatchedList.size(); k < requested; ++k) {
                            TripSpec t{};
                            t.id = t.personId = ++id;
                            t.vehicleType = type; t.startNodeId = d.nodeId; t.endNodeId = incidentNodeId;
                            t.length = type == "firetruck" ? 9.5 : type == "ambulance" ? 6.0 : 4.8;
                            t.width = type == "firetruck" ? 2.5 : type == "ambulance" ? 2.1 : 1.9;
                            t.maxSpeedKmh = type == "firetruck" ? 100 : type == "ambulance" ? 120 : 140; t.accelMps2 = -1;
                            t.homeAmenityId = d.amenityId; t.homeDepotName = d.name;
                            t.purpose = "emergency"; t.emergency = true; t.departSec = simClock;
                            urgent.push_back(trips.size());
                            trips.push_back(std::move(t));
                        }
                        for (size_t k = first; k < trips.size(); ++k) fromStation.push_back(&trips[k]);
                    }
                }
                std::cerr << "[sim] dispatchIncident: " << type << " requested=" << requested
                          << " dispatched=" << dispatchedList.size() << " from a station=" << fromStation.size() << " -> incident near node " << incidentNodeId << "\n";

                if (!firstType) ack += ",";
                firstType = false;
                appendJsonString(ack, type);
                ack += ":{\"requested\":"; ack += std::to_string(requested);
                ack += ",\"ids\":[";
                for (size_t i = 0; i < dispatchedList.size(); ++i) {
                    if (i) ack += ",";
                    ack += "{\"id\":"; ack += std::to_string(dispatchedList[i].first);
                    const Vehicle& dv = vehicles[dispatchedList[i].second];
                    if (dv.tripIdx < 0) { ack += "}"; continue; }
                    const TripSpec& dt = trips[dv.tripIdx];
                    // "the hospital the ambulance is taking the patient to" -
                    // known from the moment of dispatch (its assigned home
                    // depot never changes), so the client can show/mark it
                    // well before the vehicle actually reaches phase 2 (see
                    // sim-client.js's LiveSim.depotDestinations).
                    if (!dt.homeAmenityId.empty()) { ack += ",\"homeAmenityId\":"; appendJsonString(ack, dt.homeAmenityId); }
                    if (!dt.homeDepotName.empty()) { ack += ",\"homeDepotName\":"; appendJsonString(ack, dt.homeDepotName); }
                    ack += "}";
                }
                for (const TripSpec* t : fromStation) {
                    if (ack.back() != '[') ack += ",";
                    ack += "{\"id\":"; ack += std::to_string(t->id);
                    ack += ",\"fromStation\":1,\"homeAmenityId\":"; appendJsonString(ack, t->homeAmenityId);
                    ack += ",\"homeDepotName\":"; appendJsonString(ack, t->homeDepotName);
                    ack += "}";
                }
                ack += "]}";
            }
            ack += "}}";
            wsSendText(fromClient, ack);
        } else if (*cmd == "cancelEmergency") {
            // Recalls a dispatched vehicle - frees it from the incident it
            // was sent to (see the frontend's "Recall" button on a
            // responding incident card) by clearing emergency/emergencyPhase
            // (stops EmergencyOnly/Density preemption and the responding
            // red/blue beacon immediately) and, if a home depot is known,
            // sending it there the same way it would have gone automatically
            // on reaching the incident (see the main loop's phase 1->2
            // hand-off) - so recalling mid-route to the incident doesn't
            // strand it there, it just heads home a leg early. No known
            // depot/route: falls through and just clears the flags in
            // place, letting it finish out whatever route it already had.
            int id = (int)msg.num("id").value_or(-1);
            Vehicle* found = nullptr;
            for (auto& v : vehicles) if (v.id == id && v.active) { found = &v; break; }
            if (!found) { std::cerr << "[sim] cancelEmergency ignored: vehicle " << id << " not active\n"; return; }
            if (!found->emergency) { std::cerr << "[sim] cancelEmergency ignored: vehicle " << id << " is not currently responding\n"; return; }
            auto hit = depotNodeByAmenityId.find(found->homeAmenityId);
            if (hit != depotNodeByAmenityId.end()) {
                std::string fromNodeId = rg.nodeId[stepToNode(rg, found->route[found->routeIdx])];
                std::string err;
                std::vector<RouteStep> toDepot = resolveRoute(rg, chg, fromNodeId, hit->second, err);
                if (!toDepot.empty()) {
                    found->route.resize(found->routeIdx + 1); // carry on from where it is, not from the next node
                    found->route.insert(found->route.end(), toDepot.begin(), toDepot.end());
                    found->admitted = false;
                }
            }
            found->emergency = false;
            found->emergencyPhase = 0;
            std::cerr << "[sim] emergency cancelled: vehicle " << id << " recalled\n";
        } else if (*cmd == "liveVehicleUpdate") {
            // A real, GPS-tracked vehicle reporting its position - see
            // fear_backend/streaming/sim_bridge.py, which forwards each driver-app
            // location fix here verbatim. vehicleId is an opaque external
            // string id (fear_backend's own generated vehicle id, e.g.
            // "FV-XXXXXX"), never one of the ordinary int trip ids. Allocates
            // a slot from the slots reserved for live vehicles (see main()'s
            // liveVehicleSlotBase) on first sight of a given vehicleId, and
            // reuses the same slot for every later update - see
            // Vehicle::externallyTracked's own comment for why this vehicle
            // then flows through grouping/gating like any other but skips
            // every physics/routing mutation step.
            auto vehicleId = msg.str("vehicleId");
            auto latOpt = msg.num("lat");
            auto lonOpt = msg.num("lon");
            if (!vehicleId || vehicleId->empty() || !latOpt || !lonOpt) {
                std::cerr << "[sim] liveVehicleUpdate ignored: missing vehicleId/lat/lon\n";
                return;
            }
            std::string vehicleType = msg.str("vehicleType").value_or("car");
            auto headingOpt = msg.num("headingDeg");
            double speedKmh = msg.num("speedKmh").value_or(0.0);

            int slot;
            auto slotIt = liveSlotByExternalId.find(*vehicleId);
            if (slotIt != liveSlotByExternalId.end()) {
                slot = slotIt->second;
            } else {
                slot = -1;
                for (int i = 0; i < maxLiveVehicles; ++i) {
                    size_t idx = liveVehicleSlotBase + (size_t)i;
                    if (!vehicles[idx].active) { slot = (int)idx; break; }
                }
                if (slot < 0) {
                    std::cerr << "[sim] liveVehicleUpdate ignored: no free live-vehicle slot (max " << maxLiveVehicles << " reached)\n";
                    return;
                }
                liveSlotByExternalId[*vehicleId] = slot;
            }

            double x, y;
            latLonToXY(rg, *latOpt, *lonOpt, x, y);
            EdgeSnap snap = nearestEdgeSnap(rg, x, y, headingOpt ? &(*headingOpt) : nullptr);
            // A phone that isn't on (or right next to) a mapped road - outside
            // the map's coverage, or far from any road - is not part of the
            // traffic picture: leave it off the map (and take it off if it
            // just drove out of coverage) rather than snapping it onto
            // whichever road happens to be nearest, possibly kilometres away.
            constexpr double LIVE_MAX_OFF_ROAD_M = 75.0;
            if (!snap.found || snap.offRoadM > LIVE_MAX_OFF_ROAD_M) {
                Vehicle& stale = vehicles[(size_t)slot];
                if (stale.active && stale.externallyTracked) stale = Vehicle{};
                liveSlotByExternalId.erase(*vehicleId);
                return;
            }
            std::vector<RouteStep> route = liveVehicleRouteFromSnap(rg, snap);

            // A real emergency vehicle on an authorized assignment (fear_backend
            // only sends these fields once it has verified the vehicle, its
            // organization and the driver's active assignment) carries its
            // destination too. Its route then becomes the snapped edge plus the
            // full CH route from that edge's end node onward, so the main loop's
            // step-3 preemption lookahead - which already walks fv.route for any
            // emergency vehicle, live or simulated - finds the next signalized
            // junction on the real vehicle's path exactly as it does for a
            // dispatched sim vehicle. Rebuilt on every fix (the vehicle never
            // advances along it itself - see Vehicle::externallyTracked); the
            // destination's nearest node is cached per vehicle so only the CH
            // query repeats, not the node scan.
            static std::unordered_map<std::string, std::pair<std::pair<double, double>, std::string>> liveEmergencyDestNode;
            bool liveEmergency = false;
            {
                const JsonValue* emVal = msg.find("emergency");
                auto destLatOpt = msg.num("destLat");
                auto destLonOpt = msg.num("destLon");
                if (emVal && emVal->type == JsonValue::Type::Bool && emVal->boolVal && isEmergencyCapable(vehicleType)) {
                    liveEmergency = true;
                    if (destLatOpt && destLonOpt) {
                        auto& cached = liveEmergencyDestNode[*vehicleId];
                        if (cached.second.empty() || cached.first.first != *destLatOpt || cached.first.second != *destLonOpt) {
                            double dx, dy;
                            latLonToXY(rg, *destLatOpt, *destLonOpt, dx, dy);
                            cached = {{*destLatOpt, *destLonOpt}, nearestRoutableNodeId(rg, dx, dy)};
                        }
                        // From the snapped edge's exit node - a chain edge's or a
                        // junction-crossing edge's alike (GPS near a junction
                        // cluster often snaps onto one of its short crossing edges).
                        if (!route.empty() && !cached.second.empty()) {
                            std::string err;
                            std::string fromNodeId = rg.nodeId[stepToNode(rg, route[0])];
                            if (fromNodeId != cached.second) {
                                std::vector<RouteStep> onward = resolveRoute(rg, chg, fromNodeId, cached.second, err);
                                if (!onward.empty()) {
                                    route.resize(1);
                                    route.insert(route.end(), onward.begin(), onward.end());
                                }
                            }
                        }
                    }
                } else {
                    liveEmergencyDestNode.erase(*vehicleId);
                }
            }

            Vehicle& v = vehicles[(size_t)slot];
            if (liveEmergency && !v.emergency) v.dispatchTime = simClock;
            v.emergency = liveEmergency;
            v.emergencyPhase = liveEmergency ? 1 : 0;
            v.id = -1000000 - slot; // stays out of the ordinary positive trip-id space
            v.vehicleType = vehicleType;
            const TypeProfile& prof = profileFor(vehicleType);
            v.length = 4.5; v.width = 1.8; // real vehicle - exact hitbox unknown, ordinary type default is close enough for rendering/queueing
            v.aMax = prof.aMax; v.bComfort = prof.bComfort; v.headwayT = prof.headwayT; v.minGap = prof.minGap;
            v.maxSpeedMps = 38.9;
            v.route = std::move(route);
            v.routeIdx = 0;
            v.distAlongEdge = snap.distAlongEdge;
            v.lat = 0.0; // GPS cannot tell lanes apart: middle of its own carriageway
            for (auto& c : v.cross) c.valid = false;
            v.inCrossing = snap.isJunction;
            if (snap.isJunction) {
                const JunctionEdge& je = rg.junctionEdges[snap.edgeIndex];
                Crossing& c = v.cross[0];
                c.valid = true; c.idx = 0; c.junction = je.junctionIdx; c.edge = snap.edgeIndex;
                c.latIn = c.latOut = 0; c.enteredAt = simClock;
                c.path = buildPath(rg, je, 0, 0);
                c.prog = v.distAlongEdge = snap.distAlongEdge / std::max(0.1, je.lengthM) * c.path.len;
                v.route[0].length = c.path.len;
            }
            v.speed = std::max(0.0, speedKmh / 3.6);
            v.accel = 0.0;
            v.active = true;
            v.externallyTracked = true;
            v.externalVehicleId = *vehicleId;
            v.lastReportedLat = *latOpt;
            v.lastReportedLon = *lonOpt;
            v.lastGpsUpdateSimTime = simClock;
            if (v.spawnSimTime == 0.0) v.spawnSimTime = simClock;
        } else if (*cmd == "liveVehicleRemove") {
            auto vehicleId = msg.str("vehicleId");
            if (!vehicleId) return;
            auto slotIt = liveSlotByExternalId.find(*vehicleId);
            if (slotIt == liveSlotByExternalId.end()) return;
            vehicles[(size_t)slotIt->second] = Vehicle{};
            liveSlotByExternalId.erase(slotIt);
            std::cerr << "[sim] live vehicle removed: " << *vehicleId << "\n";
        } else if (*cmd == "setSimMode") {
            // Switch the engine's vehicle source live (see SimMode). Only the
            // flag is written here - the actual consequences of entering
            // Realistic (purging every synthetic vehicle already on the road)
            // or returning to Simulation (rewinding the spawn cursor) are
            // applied by the main loop, which is the only place that owns
            // activeCount / spawnCursor / spawnRetryQueue; see its step 0.6.
            auto val = msg.str("value");
            if (val) simMode = simModeFromString(*val);
            std::cerr << "[sim] vehicle-source mode set to " << simModeToString(simMode) << "\n";
        } else {
            std::cerr << "[sim] control message noted (no effect until a later phase): " << text << "\n";
        }
    } catch (const std::exception& ex) {
        std::cerr << "[sim] WARN malformed control message ignored: " << ex.what() << "\n";
    }
}

int main(int argc, char** argv) {
    if (argc < 4) {
        std::cerr << "usage: sim_engine <map_data.json> <map_data.ch.bin> <vehicles.json> "
                     "[--sim-seconds N] [--concurrency N] [--ramp-seconds N] [--stats-interval N] "
                     "[--track-vehicle ID] [--port N] [--speed N|max] [--start S] [--warm-until S] [--headless] "
                     "[--signal-mode default|emergency|density|nco|planner] [--comply P] [--target-scale F] [--warn-ahead METRES] [--mode simulation|realistic] "
                     "[--schedule] [--report DIR] [--pace X] [--threads N]\n";
        return 2;
    }
    std::string mapPath = argv[1], chPath = argv[2], vehiclesPath = argv[3];
    double simSeconds = 300, rampSeconds = 60, statsInterval = 10, pace = 0.0, startAt = 0.0;
    LiveClock clock;
    bool schedule = false;
    int threads = 1;
    double checkpointSec = 600;
    std::string reportDir;
    long long concurrency = -1;
    int trackId = -1, port = 8766;
    bool headless = false; // --headless skips the websocket server + real-time pacing (Phase 2's original mode - runs flat out, for scripted testing)
    // Phase 4 - see redlights.hpp's SignalMode comment. Toggleable live via
    // {"cmd":"setSignalMode","value":"default"|"emergency"|"density"|"nco"|"planner"}.
    NcoController nco;
    double warnAheadM = 0; // early warning to drivers ahead of an emergency vehicle, 0 = only the siren
    SignalMode signalMode = SignalMode::Default;
    // Which vehicles the engine puts on the road - see SimMode. Also
    // switchable live via {"cmd":"setSimMode","value":"simulation"|"realistic"}.
    SimMode simMode = SimMode::Simulation;
    for (int i = 4; i < argc; ++i) {
        std::string a = argv[i];
        auto nextVal = [&](const char* name) -> std::string {
            if (i + 1 >= argc) throw std::runtime_error(std::string("missing value for ") + name);
            return argv[++i];
        };
        if (a == "--sim-seconds") simSeconds = std::stod(nextVal(a.c_str()));
        else if (a == "--concurrency") concurrency = std::stoll(nextVal(a.c_str()));
        else if (a == "--ramp-seconds") rampSeconds = std::stod(nextVal(a.c_str()));
        else if (a == "--stats-interval") statsInterval = std::stod(nextVal(a.c_str()));
        else if (a == "--track-vehicle") trackId = std::stoi(nextVal(a.c_str()));
        else if (a == "--port") port = std::stoi(nextVal(a.c_str()));
        else if (a == "--speed") clock.speed = parseSpeed(nextVal(a.c_str()));
        else if (a == "--start") startAt = std::max(0.0, std::stod(nextVal(a.c_str())));
        else if (a == "--warm-until") clock.warmUntil = std::stod(nextVal(a.c_str()));
        else if (a == "--headless") headless = true;
        else if (a == "--schedule") schedule = true;
        else if (a == "--report") reportDir = nextVal(a.c_str());
        else if (a == "--pace") pace = std::stod(nextVal(a.c_str()));
        else if (a == "--checkpoint") checkpointSec = std::stod(nextVal(a.c_str()));
        else if (a == "--threads") threads = std::max(1, std::stoi(nextVal(a.c_str())));
        else if (a == "--signal-mode") signalMode = signalModeFromString(nextVal(a.c_str()));
        else if (a == "--warn-ahead") warnAheadM = std::stod(nextVal(a.c_str()));
        else if (a == "--comply") nco.comply = std::stod(nextVal(a.c_str()));
        else if (a == "--target-scale") NcoController::targetScale = std::stod(nextVal(a.c_str()));
        else if (a == "--mode") simMode = simModeFromString(nextVal(a.c_str()));
        else { std::cerr << "unknown argument: " << a << "\n"; return 2; }
    }

    try {
        TimerResolutionGuard timerGuard;
        auto t0 = Clock::now();
        JsonValue mapRoot = JsonParser(chReadFile(mapPath)).parse();
        RoadGraph rg = buildRoadGraph(mapRoot);
        parseRedlightGroups(mapRoot, rg);

        ChGraph chg = loadChGraph(chPath);
        std::cerr << "[sim] CH graph: " << chg.n << " nodes\n";

        JsonValue vehiclesRoot; // everything in the file but the trips
        std::vector<TripSpec> trips = loadTrips(vehiclesPath, vehiclesRoot);
        std::cerr << "[sim] loaded " << trips.size() << " trip specs (setup " << elapsedMs(t0) << " ms)\n";

        // Emergency depot -> routable node lookup (generate_vehicles.py's own
        // depot-snapping, already done once at generation time - see
        // find_emergency_depot_groups there - persisted into vehicles.json's
        // meta.depots) so an emergency dispatch's phase 1->2 handoff (see the
        // main loop's edge-transition step) can route a responding vehicle on
        // to its OWN home depot by amenity id, not just anywhere. One flat
        // map for all 3 emergency-capable types (hospital/fire/police), since
        // each vehicle's own homeAmenityId already points at the right one -
        // the lookup itself doesn't need to know or care which type it is.
        std::unordered_map<std::string, std::string> depotNodeByAmenityId;
        Depots depots;
        if (const JsonValue* metaVal = vehiclesRoot.find("meta")) {
            if (const JsonValue* depotsArr = metaVal->find("depots")) {
                if (depotsArr->type == JsonValue::Type::Array) {
                    for (auto& d : depotsArr->arrVal) {
                        auto did = d.str("id"), dNode = d.str("nodeId");
                        if (!did || !dNode) continue;
                        depotNodeByAmenityId[*did] = *dNode;
                        const JsonValue* types = d.find("types");
                        if (types && types->type == JsonValue::Type::Array)
                            for (auto& ty : types->arrVal)
                                depots[ty.strVal].push_back({*did, d.str("name").value_or(""), *dNode, d.num("x").value_or(0), d.num("y").value_or(0)});
                    }
                }
            }
        }

        if (concurrency < 0) concurrency = (long long)trips.size();
        concurrency = std::min<long long>(concurrency, (long long)trips.size());

        // Vehicles live in slots, reused as trips end: a day can hold millions
        // of trips but only some are driving at once. The first
        // MAX_LIVE_VEHICLES slots are kept for real, GPS-tracked vehicles (see
        // handleCommand's liveVehicleUpdate; liveSlotByExternalId says which
        // vehicle id owns which slot). The rest grow as needed, so nothing
        // but --concurrency limits how many vehicles can be on the road.
        const size_t liveVehicleSlotBase = 0;
        const int MAX_LIVE_VEHICLES = 64;
        std::vector<size_t> freeSlots;
        std::unordered_map<std::string, int> liveSlotByExternalId;
        // Mirrors simMode as of the previous tick, so the main loop can act
        // once on a mode CHANGE (see step 0.6) rather than every tick.
        SimMode lastSimMode = simMode;

        std::vector<Vehicle> vehicles(MAX_LIVE_VEHICLES);
        std::unique_ptr<DayRecorder> recorder;
        if (!reportDir.empty()) recorder = std::make_unique<DayRecorder>(rg, reportDir, simSeconds);
        const double dt = 1.0 / 20.0;
        long long spawnBudgetPerTick = std::max<long long>(1, (long long)std::ceil((double)concurrency / std::max(1.0, rampSeconds / dt)));
        if (schedule) spawnBudgetPerTick = 100; // trips leave when due; this only bounds a burst
        std::deque<size_t> urgent; // emergency trips due to leave: they do not wait for room
        // Reroute searches chosen on one tick run in the background and are
        // applied on the next (see step 5.6).
        struct Reroute { size_t slot; int tripIdx; size_t routeIdx; int from, to; double currentCost, newCost; std::vector<RouteStep> route; bool advised = false, emergency = false; };
        std::vector<Reroute> reroutes;
        LiveRouter router(rg);
        std::unique_ptr<PlannerMode> planner; // made when first needed (Planner)
        std::unique_ptr<std::once_flag> prepared[3];
        std::vector<float> advisedSpeeds; // the same, with roads an EV needs priced up (Nco)
        std::vector<float> evSpeeds;      // and at what an emergency vehicle can drive (Nco)
        std::map<int, std::vector<NcoCall>> ncoCalls; // by junction
        double nextNcoAt = 0;
        WorkerPool pool(threads); // declared after what its threads use, so it stops first
        ThreadTeam team(threads); // shares out the driving itself (see traffic_model.hpp)
        // Trips waiting for room to start: the first step of their route, and
        // the whole route for the first BLOCKED_ROUTES_KEPT of them (a jammed
        // day can have hundreds of thousands waiting; the others' routes are
        // worked out again when they leave, with the same result).
        struct Blocked { RouteStep first; std::vector<RouteStep> route; };
        const size_t BLOCKED_ROUTES_KEPT = 20000;
        std::unordered_map<size_t, Blocked> blockedAt;

        double simClock = startAt;
        size_t spawnCursor = 0;
        // The trips in the file; units sent out by hand are added after them.
        const size_t plannedTrips = trips.size();
        size_t tripsToday = plannedTrips;
        auto skipTripsBefore = [&](double t) { while (spawnCursor < plannedTrips && trips[spawnCursor].departSec < t) ++spawnCursor; };
        if (schedule) {
            skipTripsBefore(startAt);
            tripsToday = (size_t)std::count_if(trips.begin(), trips.end(), [&](const TripSpec& t) { return t.departSec >= startAt && t.departSec < simSeconds; });
        }
        clock.day = schedule;
        clock.end = simSeconds;
        std::deque<size_t> spawnRetryQueue; // trip indices blocked by SPAWN_CLEARANCE_M - see the spawn step's own comment
        long long activeCount = 0, totalSpawned = 0, totalCompleted = 0, totalFailedRoute = 0;
        long long totalStuckVehicles = 0; // distinct vehicles ever stuck >5s - see the integrate step's stuck-detection block
        double nextStatsAt = startAt, nextTrackAt = startAt;
        double nextUntangleAt = 0.0;
        long long untangled = 0; // vehicles moved out of a standoff (step 5.5)
        bool stopRequested = false;
        double ticksDue = 0.0; // see LiveClock and step 7
        auto lastBatch = Clock::now(), lastBroadcast = lastBatch, rateFrom = lastBatch;
        double rateFromSim = simClock;

        WsServer server;
        if (!headless) {
            if (!server.start(port)) throw std::runtime_error("failed to start websocket server on 127.0.0.1:" + std::to_string(port) + " (port already in use?)");
            std::cerr << "[sim] websocket server listening on ws://127.0.0.1:" << port << "\n";
        }

        std::unordered_map<std::string, TypeStats> completedByType;
        EmergencyStats emergencyStats;
        // Live signal-control arbiters (see redlights.hpp) - the only things
        // in this whole file that decide emergency preemption
        // (RedlightController) and Auto/Density-mode ranking (AutoWeightBoard,
        // rewritten from scratch 2026-09-02), each built purely from values
        // submitted fresh each physics tick in step 3 below. Declared here
        // (outside the per-tick rep loop) so the last tick's values are still
        // in scope for step 7's broadcast, which only runs once per OUTER
        // iteration.
        RedlightController redlights;
        AutoWeightBoard autoWeights;
        TrafficModel traffic(rg, vehicles, team);
        // The colour a movement faces. Preemption wins; then density mode's
        // served approach; otherwise the fixed timetable.
        auto lightFor = [&](const JunctionEdge& je, double clock) -> Light {
            const JunctionInfo& jn = rg.junctions[je.junctionIdx];
            if (!jn.signal.present) return Light::None;
            PreemptStatus preempt = redlights.preemptStatus(je.junctionIdx, simClock);
            if (preempt.phase != PreemptPhase::None && je.fromWayId == preempt.fromWayId) return Light::Green;
            if (preempt.phase == PreemptPhase::Active) return Light::Red;
            if (followsQueues(signalMode)) {
                if (je.fromWayId != jn.densityWay) return Light::Red;
                return jn.densityPending.empty() ? Light::Green : Light::Yellow;
            }
            std::string color = computeLampColor(jn.signal, rg.nodeId[jn.primaryNodeIdx], rg.redlightGroups, je.fromWayId, je.movement, clock);
            return color == "green" ? Light::Green : color == "yellow" ? Light::Yellow : Light::Red;
        };

        // Persistent per-tick scratch buffers for the live per-chain-edge
        // congestion tracking (see RoadGraph::chainEdgeLiveSpeed's own
        // comment) - allocated ONCE here rather than freshly inside the
        // per-tick rep loop below, since that loop can run several reps per
        // outer iteration at a high speed multiplier and rg.chainEdges.size()
        // can be in the tens of thousands; std::fill-ing these each tick is
        // far cheaper than reallocating them.
        std::vector<double> chainEdgeSpeedSum(rg.chainEdges.size(), 0.0);
        std::vector<int> chainEdgeSpeedCount(rg.chainEdges.size(), 0);
        std::vector<int> changingEdges;                              // roads with traffic, or still getting back to free flow
        std::vector<char> edgeChanging(rg.chainEdges.size(), 0);

        bool allDone = false;
        const auto runStart = Clock::now();
        auto writeReport = [&](bool checkpoint) {
            long long unfinished = activeCount, notStarted = (long long)(urgent.size() + spawnRetryQueue.size());
            if (!schedule) notStarted += (long long)(plannedTrips - spawnCursor); // (with --schedule the rest are not due yet)
            double wall = std::chrono::duration<double>(Clock::now() - runStart).count();
            std::ostringstream extra;
            extra << ",\"wallSeconds\":" << wall << ",\"trips\":" << trips.size() << ",\"completed\":" << totalCompleted
                  << ",\"unfinished\":" << unfinished << ",\"notStarted\":" << notStarted << ",\"noRoute\":" << totalFailedRoute
                  << ",\"advised\":" << nco.advised << ",\"followedAdvice\":" << nco.followed << ",\"emergencyMeetings\":" << nco.met.size();
            if (planner)
                extra << ",\"plans\":" << planner->plans << ",\"planMs\":" << (planner->plans ? planner->planMs / planner->plans : 0.0) << ",\"worstPlanMs\":" << planner->worstMs
                      << ",\"plannedRoutes\":" << planner->newRoutes << ",\"ordersSettled\":" << planner->ordersSettled
                      << ",\"timeAgainstPlan\":" << (planner->arrivals ? planner->errorSum / planner->arrivals : 0.0);
            extra
                  << ",\"redEntries\":" << traffic.redEntries << ",\"overtakes\":" << traffic.overtakes << ",\"laneChanges\":" << traffic.laneChanges
                  << ",\"maxOnRoad\":" << concurrency << ",\"untangled\":" << untangled;
            recorder->finish(simClock, signalModeToString(signalMode), extra.str(), checkpoint, [&](auto&& trip) {
                for (auto& v : vehicles)
                    if (v.active && !v.externallyTracked && v.tripIdx >= 0) trip(trips[v.tripIdx], &v, "unfinished");
                for (size_t idx : urgent) trip(trips[idx], nullptr, "notStarted");
                for (size_t idx : spawnRetryQueue) trip(trips[idx], nullptr, "notStarted");
                if (!schedule)
                    for (size_t idx = spawnCursor; idx < plannedTrips; ++idx) trip(trips[idx], nullptr, "notStarted");
            });
        };
        std::unique_ptr<LiveView> live;
        if (recorder) live = std::make_unique<LiveView>(rg, reportDir);
        auto lamp = [&](const JunctionEdge& je, double clock) { Light c = lightFor(je, clock); return c == Light::Green ? 'G' : c == Light::Yellow ? 'Y' : 'R'; };
        auto nextCheckpoint = runStart + std::chrono::duration_cast<Clock::duration>(std::chrono::duration<double>(checkpointSec));

        // Realistic mode shows what is on the roads now: it goes on until it is
        // stopped, at real speed.
        auto realTime = [&] { return !headless && simMode == SimMode::Realistic; };
        while ((simClock < simSeconds || realTime()) && !stopRequested && !allDone) {
            auto tickWallStart = Clock::now();
            if (!headless) server.pump([&](const std::string& text, WsClient& fc) { handleCommand(text, fc, clock, stopRequested, signalMode, vehicles, rg, chg, trips, urgent, depotNodeByAmenityId, depots, simClock, liveVehicleSlotBase, MAX_LIVE_VEHICLES, liveSlotByExternalId, simMode); });

            // How many 1/20 s steps to simulate before the next look at the
            // clock. Headless: one. With a page connected: what is due at the
            // chosen speed since the last time, or as many as fit in the slice
            // of time when running as fast as possible. A slice is short, so
            // the page stays responsive however much there is to work out.
            long long ticksThisIteration = 1;
            const double SLICE_SEC = 0.08;
            const bool flatOut = !headless && !realTime() && (clock.speed <= 0 || simClock < clock.warmUntil);
            if (!headless) {
                double sinceLast = std::chrono::duration<double>(tickWallStart - lastBatch).count();
                lastBatch = tickWallStart;
                double speed = realTime() ? 1.0 : clock.speed;
                if (clock.paused && !realTime()) ticksThisIteration = 0, ticksDue = 0;
                else if (flatOut) ticksThisIteration = std::numeric_limits<long long>::max(), ticksDue = 0;
                else {
                    // What could not be done in time is dropped, not caught up on.
                    ticksDue = std::min(ticksDue + speed * sinceLast / dt, std::max(4.0, 2 * speed * SLICE_SEC / dt));
                    ticksThisIteration = (long long)std::floor(ticksDue + 0.5);
                    ticksDue -= (double)ticksThisIteration;
                }
            }

            long long ticksDone = 0;
            for (; ticksDone < ticksThisIteration && (simClock < simSeconds || realTime()); ++ticksDone) {
            if (ticksDone && !headless && (std::chrono::duration<double>(Clock::now() - tickWallStart).count() > SLICE_SEC
                                           || (flatOut && clock.speed > 0 && simClock >= clock.warmUntil))) break;

            // 0.5. Live-vehicle staleness sweep - a real device that stopped
            // reporting (app closed, phone lost signal) must not leave a
            // ghost vehicle parked on the map/occupying a gating slot
            // forever. Cheap: at most MAX_LIVE_VEHICLES entries, checked
            // every tick.
            {
                constexpr double LIVE_VEHICLE_TIMEOUT_SEC = 20.0;
                for (int i = 0; i < MAX_LIVE_VEHICLES; ++i) {
                    size_t idx = liveVehicleSlotBase + (size_t)i;
                    Vehicle& lv = vehicles[idx];
                    if (!lv.active || !lv.externallyTracked) continue;
                    if (simClock - lv.lastGpsUpdateSimTime > LIVE_VEHICLE_TIMEOUT_SEC) {
                        std::cerr << "[sim] live vehicle timed out: " << lv.externalVehicleId << "\n";
                        liveSlotByExternalId.erase(lv.externalVehicleId);
                        lv = Vehicle{};
                    }
                }
            }

            // 0.6. Vehicle-source mode transition (see SimMode). Runs here,
            // in the main loop, rather than in handleCommand, because this is
            // the only scope that owns activeCount / spawnCursor /
            // spawnRetryQueue - the three pieces of state a mode switch has to
            // correct. Fires only on an actual change, not every tick.
            if (simMode != lastSimMode) {
                if (simMode == SimMode::Realistic) {
                    // Realistic means "the map shows the physical world only",
                    // so every synthetic manifest vehicle comes off the road
                    // right now. The first MAX_LIVE_VEHICLES slots hold
                    // the real GPS-tracked vehicles, which are exactly what this
                    // mode exists to show.
                    long long purged = 0;
                    for (size_t vi = MAX_LIVE_VEHICLES; vi < vehicles.size(); ++vi) {
                        Vehicle& sv = vehicles[vi];
                        if (!sv.active || sv.externallyTracked) continue;
                        sv = Vehicle{};
                        freeSlots.push_back(vi);
                        purged++;
                    }
                    activeCount = std::max<long long>(0, activeCount - purged);
                    spawnRetryQueue.clear(); blockedAt.clear();
                    std::cerr << "[sim] realistic mode: removed " << purged
                              << " synthetic vehicle(s); map now shows GPS-tracked vehicles only" << "\n";
                } else {
                    // Back to Simulation: a day of trips goes on from the
                    // present time; without one, rewind the spawn cursor so
                    // the whole manifest repopulates the map.
                    spawnCursor = 0;
                    if (schedule) skipTripsBefore(simClock);
                    spawnRetryQueue.clear(); blockedAt.clear();
                    std::cerr << "[sim] simulation mode: respawning from the vehicle manifest" << "\n";
                }
                lastSimMode = simMode;
            }

            // 1. Spawn, paced so a large target concurrency ramps up over
            // rampSeconds instead of bursting thousands of CH queries into
            // tick 0. trySpawnIndex refuses to spawn on top of a vehicle
            // already sitting near the start of the route's first edge/lane
            // (see SPAWN_CLEARANCE_M) - without that, two trips starting on
            // the same road could spawn overlapping/collided, since spawning
            // otherwise never checked for existing traffic. A blocked trip
            // goes on spawnRetryQueue rather than being dropped or stalling
            // every OTHER trip this tick - each tick gives every currently-
            // queued retry exactly one more attempt (the size() snapshot
            // below bounds that to one pass, so a still-blocked one goes to
            // the BACK of the queue instead of being retried again
            // immediately, which would spin forever on a single persistently
            // busy road instead of moving on to try other trips).
            long long spawnedThisTick = 0;
            std::set<std::pair<bool, int>> spawnedOn; // one new vehicle per road segment per tick
            auto trySpawnIndex = [&](size_t idx) -> bool {
                const TripSpec& t = trips[idx];
                std::string err;
                std::vector<RouteStep> route;
                auto waiting = blockedAt.find(idx);
                if (waiting != blockedAt.end()) route = {waiting->second.first};
                else route = resolveRoute(rg, chg, t.startNodeId, t.endNodeId, err);
                if (route.empty()) {
                    totalSpawned++;
                    totalFailedRoute++;
                    if (recorder) recorder->trip(t, nullptr, "noRoute", -1.0);
                    std::cerr << "[sim] WARN vehicle " << t.id << " route failed: " << err << "\n";
                    return true;
                }
                // Start in any lane that has room, nearest the kerb first.
                Vehicle probe; probe.width = t.width; probe.driver = makeDriver(t);
                double lat = 0; bool placed = false;
                int lanesHere = route[0].isJunction ? 1 : rg.chainEdges[route[0].edgeIndex].lanesPerDirection;
                for (int l = 0; l < lanesHere && !placed; ++l) {
                    if (!route[0].isJunction) lat = traffic.laneCentre(rg.chainEdges[route[0].edgeIndex], l, probe);
                    placed = spawnedOn.count({route[0].isJunction, route[0].edgeIndex}) == 0 && traffic.startIsFree(route, lat, t.width, t.length);
                }
                if (!placed) {
                    if (waiting == blockedAt.end()) {
                        Blocked b{route[0], {}};
                        if (blockedAt.size() < BLOCKED_ROUTES_KEPT) b.route = std::move(route);
                        blockedAt.emplace(idx, std::move(b));
                    }
                    return false; // blocked - caller re-queues
                }
                if (waiting != blockedAt.end()) {
                    route = std::move(waiting->second.route);
                    if (route.empty()) route = resolveRoute(rg, chg, t.startNodeId, t.endNodeId, err);
                    blockedAt.erase(waiting);
                }
                spawnedOn.insert({route[0].isJunction, route[0].edgeIndex});
                totalSpawned++;
                if (freeSlots.empty()) { freeSlots.push_back(vehicles.size()); vehicles.emplace_back(); }
                Vehicle& v = vehicles[freeSlots.back()];
                freeSlots.pop_back();
                v = Vehicle{};
                v.tripIdx = (int)idx;
                v.driver = probe.driver;
                v.id = t.id; v.vehicleType = t.vehicleType; v.length = t.length; v.width = t.width;
                v.maxSpeedMps = t.maxSpeedKmh / 3.6;
                const TypeProfile& prof = profileFor(t.vehicleType);
                v.aMax = t.accelMps2 > 0 ? t.accelMps2 : prof.aMax; // per-vehicle if generate_vehicles.py provided one, else the type default
                v.bComfort = prof.bComfort; v.headwayT = prof.headwayT; v.minGap = prof.minGap;
                v.route = std::move(route);
                v.routeIdx = 0; v.distAlongEdge = 0; v.speed = 0; v.active = true;
                v.lat = v.latTarget = lat;
                if (v.route[0].isJunction) traffic.enterJunction(v, 0, 0, 0, 0, simClock);
                v.spawnSimTime = simClock; v.waitTimeSec = 0; v.arrivalAtStopLineTime = -1;
                v.homeAmenityId = t.homeAmenityId;
                v.emergency = t.emergency; v.emergencyPhase = t.emergency ? 1 : 0;
                v.dispatchTime = t.emergency ? (schedule && t.departSec >= 0 ? t.departSec : simClock) : -1; v.incidentArrivalTime = -1;
                if (recorder) v.rec.freeFlowSec = recorder->freeFlowSec(v.route, 0, v.maxSpeedMps);
                v.autoDotOn = false; v.autoDotSince = -1;
                // Live-traffic rerouting - destNodeId anchors every future
                // reroute to the SAME destination. nextRerouteAt is
                // staggered per-vehicle across the FULL ~30s cadence
                // (t.id % 29, not a narrow slice of it) - too narrow a
                // stagger here (an earlier version used only an 11s spread)
                // let hundreds of concurrently-spawned vehicles all requery
                // LiveRouter within the same few seconds, so they'd
                // all see the SAME congestion snapshot and could all pile
                // onto the SAME "currently least-congested" alternative at
                // once - a real, measured regression at moderate load (more
                // real distance travelled for no actual time saved, since
                // the "better" alternative promptly got swamped by everyone
                // who just reroute onto it together). A full-cadence spread
                // means only ~1/30th of active vehicles ever reroute in the
                // same tick, and that spread is preserved on every
                // subsequent cycle too (each reroute is scheduled exactly
                // 30s after the last, never resetting the phase).
                v.destNodeId = t.endNodeId;
                v.nextRerouteAt = simClock + 15.0 + (double)(t.id % 29);
                v.ncoTold = false;
                v.nextStuckRerouteAt = 0.0; // eligible for an immediate stuck-triggered reroute the very first time
                v.stoppedDurationSec = 0.0; v.stuckCounted = false;
                activeCount++;
                return true;
            };

            // Realistic mode (see SimMode) issues no synthetic spawns at
            // all - neither freshly-cursored trips nor ones already waiting in
            // the retry queue - so the map shows only real, GPS-tracked
            // vehicles. Unlike the setLiveOnly flag this replaced, vehicles
            // already on the road are not left to finish their trips either:
            // step 0.6 above removes them the moment the mode is entered.
            if (simMode != SimMode::Realistic) {
                if (schedule) // trips whose time has come join the queue to leave
                    for (; spawnCursor < plannedTrips && trips[spawnCursor].departSec <= simClock; ++spawnCursor)
                        (trips[spawnCursor].emergency ? urgent : spawnRetryQueue).push_back(spawnCursor);
                for (size_t i = 0, n = urgent.size(); i < n; ++i) {
                    size_t idx = urgent.front();
                    urgent.pop_front();
                    if (!trySpawnIndex(idx)) urgent.push_back(idx);
                }
                size_t retryRounds = std::min<size_t>(spawnRetryQueue.size(), 400);
                for (size_t i = 0; i < retryRounds && activeCount < concurrency && spawnedThisTick < spawnBudgetPerTick; ++i) {
                    size_t idx = spawnRetryQueue.front();
                    spawnRetryQueue.pop_front();
                    if (trySpawnIndex(idx)) spawnedThisTick++;
                    else spawnRetryQueue.push_back(idx);
                }
                // Blocked trips don't use up the budget, so the number of tries is
                // bounded as well: the file may hold a million trips.
                for (int tries = 0; tries < 2000 && !schedule && activeCount < concurrency && spawnCursor < plannedTrips && spawnedThisTick < spawnBudgetPerTick; ++tries) {
                    size_t idx = spawnCursor++;
                    if (trySpawnIndex(idx)) spawnedThisTick++;
                    else spawnRetryQueue.push_back(idx);
                }
            }

            // 2. Where everyone is.
            traffic.begin();
            if (warnAheadM > 0) traffic.warnAhead(warnAheadM, nco.comply);

            // 2.5. Live per-chain-edge congestion tracking ("the CH path is
            // a suggestion" - see live_routes.hpp and
            // RoadGraph::chainEdgeLiveSpeed's own comment). A simple per-tick
            // EMA toward this tick's observed average speed on each edge,
            // decaying back toward free-flow when the edge is empty so a
            // cleared jam doesn't linger in the data forever. Uses the
            // persistent chainEdgeSpeedSum/Count buffers declared before the
            // main loop rather than fresh vectors, since this runs every
            // physics tick.
            {
                for (int ei : changingEdges) { chainEdgeSpeedSum[ei] = 0.0; chainEdgeSpeedCount[ei] = 0; }
                for (auto& v : vehicles) {
                    if (!v.active || v.route[v.routeIdx].isJunction) continue;
                    int ei = v.route[v.routeIdx].edgeIndex;
                    chainEdgeSpeedSum[ei] += v.speed;
                    chainEdgeSpeedCount[ei]++;
                    if (!edgeChanging[ei]) { edgeChanging[ei] = 1; changingEdges.push_back(ei); }
                }
                const double LIVE_SPEED_EMA_ALPHA = 0.1;
                size_t keep = 0;
                for (int ei : changingEdges) {
                    double observed = chainEdgeSpeedCount[ei] > 0 ? chainEdgeSpeedSum[ei] / chainEdgeSpeedCount[ei] : rg.chainEdges[ei].freeFlowSpeedMps;
                    float was = rg.chainEdgeLiveSpeed[ei];
                    rg.chainEdgeLiveSpeed[ei] = (float)(was * (1.0 - LIVE_SPEED_EMA_ALPHA) + observed * LIVE_SPEED_EMA_ALPHA);
                    // An empty road that has settled at free flow needs no more looking after.
                    if (chainEdgeSpeedCount[ei] == 0 && rg.chainEdgeLiveSpeed[ei] == was) edgeChanging[ei] = 0;
                    else changingEdges[keep++] = ei;
                }
                changingEdges.resize(keep);
            }

            // 3. Signals, then who may enter each junction.

            // Clears last tick's Auto/Density weight tally (see
            // AutoWeightBoard::beginTick) before this tick submits fresh
            // ones below - RedlightController's own emergency-preemption
            // state deliberately has nothing to clear here (see its own
            // header comment), so only AutoWeightBoard needs this.
            autoWeights.beginTick();

            // Emergency preemption (EmergencyOnly AND Density mode - Default
            // mode has no emergency-vehicle-awareness at all, see
            // redlights.hpp's SignalMode comment): rather than reacting only
            // once an emergency-capable vehicle (isEmergencyCapable -
            // ambulance/firetruck/police) with emergency==true is already
            // the front of its approach queue immediately next to a
            // signalized junction, this looks AHEAD along each such
            // vehicle's remaining route every tick for the next SIGNALIZED
            // junction and estimates its time-to-arrival there (remaining
            // distance / current speed, floored so a momentarily slow or
            // stopped vehicle doesn't read as "never arriving"). Preemption
            // engages once that estimate is within PREEMPT_LEAD_SEC - "green
            // 10 seconds before it reaches the intersection" - giving cross
            // traffic time to actually clear before the emergency vehicle
            // gets there, not just once it's already sitting at the line.
            // Preemption itself opens with a PREEMPT_YELLOW_SEC "Clearing"
            // window (see redlights.hpp's PreemptPhase) before the hard
            // green/red cutover ("Active") - conflicting traffic gets a
            // yellow warning instead of an instant stop, so anything already
            // moving through the junction can still get where it's going.
            // redlights.hpp's RedlightController holds a preempted junction
            // open until a per-report deadline rather than clearing it every
            // tick the way Density's weights do; every tick this loop still
            // needs a given junction (still approaching within the lead
            // window, OR currently transiting its junction edge) it pushes
            // that deadline back out to simClock + PREEMPT_GRACE_SEC. Ticks
            // are far more frequent than that grace period, so the deadline
            // never actually elapses while still needed - it only starts
            // counting down for real from the LAST tick anything refreshed
            // it, which is the tick the vehicle finishes crossing the
            // junction edge. That's what makes the junction "resume like
            // before, PREEMPT_GRACE_SEC seconds after the vehicle crosses"
            // with no separate crossing-time bookkeeping anywhere.
            if (signalMode == SignalMode::Nco) {
                if (nco.evSpeed.empty() || simClock >= nextNcoAt) nco.updateSpeeds(rg, chainEdgeSpeedCount);
                ncoCalls.clear();
                for (size_t slot = 0; slot < vehicles.size(); ++slot) {
                    Vehicle& fv = vehicles[slot];
                    if (!fv.active || !fv.emergency || !isEmergencyCapable(fv.vehicleType) || fv.routeIdx >= fv.route.size()) continue;
                    auto hold = [&](const JunctionEdge& je) {
                        redlights.reportEmergency(je.junctionIdx, {je.fromWayId, je.movement, je.toWayId, je.arrDirX, je.arrDirY,
                                                                   fv.cx, fv.cy, simClock + 5.0, simClock + 5.0}, simClock);
                    };
                    const RouteStep& cur = fv.route[fv.routeIdx];
                    if (cur.isJunction) { // crossing: the light stays
                        const JunctionEdge& je = rg.junctionEdges[cur.edgeIndex];
                        if (rg.junctions[je.junctionIdx].signal.present) { ncoCalls[je.junctionIdx].clear(); ncoCalls[je.junctionIdx].push_back({slot, nullptr}); hold(je); }
                        continue;
                    }
                    if (fv.stoppedDurationSec > 5.0) continue; // held up by traffic a green can't clear (see below)
                    double dist = cur.length - fv.distAlongEdge, eta = dist / std::max(3.0, fv.speed);
                    for (size_t k = fv.routeIdx + 1; k < fv.route.size() && dist < 1500.0 && eta < 90.0; ++k) {
                        const RouteStep& s = fv.route[k];
                        if (s.isJunction && rg.junctions[rg.junctionEdges[s.edgeIndex].junctionIdx].signal.present) {
                            const JunctionEdge& je = rg.junctionEdges[s.edgeIndex];
                            int queue = 0;
                            for (int vi : traffic.approaching(je.junctionIdx)) {
                                const Vehicle& o = vehicles[vi];
                                if (o.nextJ && o.stopDist < dist && !o.emergency && rg.junctionEdges[o.route[o.nextJ].edgeIndex].fromWayId == je.fromWayId) queue++;
                            }
                            double rest = nco.remaining(rg, fv.route, k + 1);
                            double need = queue / NcoController::SAT;
                            double finish = simClock + std::max(eta, need) + rest;
                            if (eta <= NcoController::CHANGE + need + NcoController::lead(fv, simClock, finish)) {
                                auto& calls = ncoCalls[je.junctionIdx];
                                if (calls.empty() || calls[0].je) calls.push_back({slot, &je, eta, need, rest});
                            }
                            break;
                        }
                        dist += s.length;
                        eta += s.length / std::max(3.0, s.isJunction ? rg.junctionEdges[s.edgeIndex].speedMps : (double)nco.evSpeed[s.edgeIndex]);
                    }
                }
                for (auto& [j, calls] : ncoCalls) {
                    if (calls.empty() || !calls[0].je) continue;
                    const NcoCall c = calls[nco.first(vehicles, calls, redlights.preemptStatus(j, simClock).fromWayId, simClock)];
                    const Vehicle& fv = vehicles[c.slot];
                    redlights.reportEmergency(j, {c.je->fromWayId, c.je->movement, c.je->toWayId, c.je->arrDirX, c.je->arrDirY,
                                                  fv.cx, fv.cy, simClock + 5.0, simClock + 5.0}, simClock);
                }
            } else if (signalMode == SignalMode::Planner) {
                if (planner)
                    planner->greens(vehicles, redlights, nco.met, simClock, [&](const Vehicle& fv, const JunctionEdge& je) {
                        redlights.reportEmergency(je.junctionIdx, {je.fromWayId, je.movement, je.toWayId, je.arrDirX, je.arrDirY,
                                                                   fv.cx, fv.cy, simClock + 5.0, simClock + 5.0}, simClock);
                    });
            } else if (signalMode != SignalMode::Default) {
                const double PREEMPT_LEAD_SEC = 10.0;
                const double PREEMPT_YELLOW_SEC = 5.0;
                const double PREEMPT_GRACE_SEC = 5.0;
                // Comfortably more than PREEMPT_LEAD_SEC's worth of distance
                // at this project's fastest emergency-vehicle speeds (police,
                // up to 140 km/h =~ 39 m/s -> ~390m in 10s) - just bounds how
                // far this scan walks a route looking for the next
                // signalized junction, not the trigger distance itself
                // (that's still purely the ETA check below).
                const double PREEMPT_LOOKAHEAD_M = 600.0;
                for (auto& fv : vehicles) {
                    if (!fv.active || !fv.emergency || !isEmergencyCapable(fv.vehicleType)) continue;
                    if (fv.route.empty() || fv.routeIdx >= fv.route.size()) continue;
                    // Genuinely stuck (this project's own >5s-stopped
                    // definition - see Vehicle::stoppedDurationSec) - not by
                    // its own light (that's already forced open the instant
                    // preemption engages, Clearing included), but by real
                    // traffic physically ahead of it that a green light can't
                    // clear on its own (a slow-discharging queue, or
                    // downstream congestion). Continuing to hold every OTHER
                    // approach at this junction fully red does this vehicle
                    // no good at all while that's true, and actively makes
                    // things worse - a real, observed effect: a long enough
                    // lockout backs up cross traffic badly enough to spill
                    // back and physically block the emergency vehicle's own
                    // path too, the opposite of what preemption is for. So
                    // simply stop refreshing the hold while stuck, letting it
                    // lapse via the existing grace-period expiry - the
                    // instant this vehicle starts moving again
                    // (stoppedDurationSec resets to 0), the very next tick's
                    // ETA check re-engages preemption fresh.
                    if (fv.stoppedDurationSec > 5.0) continue;
                    const RouteStep& cur = fv.route[fv.routeIdx];
                    if (cur.isJunction) {
                        // Already transiting a junction edge this tick -
                        // bridge the gap between the lead-time trigger below
                        // and the post-crossing grace period so the light
                        // never drops back to red mid-crossing.
                        const JunctionEdge& je = rg.junctionEdges[cur.edgeIndex];
                        if (rg.junctions[je.junctionIdx].signal.present) {
                            redlights.reportEmergency(je.junctionIdx, {je.fromWayId, je.movement, je.toWayId, je.arrDirX, je.arrDirY,
                                                                        fv.cx, fv.cy, simClock + PREEMPT_YELLOW_SEC, simClock + PREEMPT_GRACE_SEC}, simClock);
                        }
                        continue;
                    }
                    double dist = cur.length - fv.distAlongEdge;
                    size_t k = fv.routeIdx + 1;
                    while (k < fv.route.size() && dist < PREEMPT_LOOKAHEAD_M) {
                        const RouteStep& s = fv.route[k];
                        if (s.isJunction) {
                            const JunctionEdge& je = rg.junctionEdges[s.edgeIndex];
                            if (rg.junctions[je.junctionIdx].signal.present) {
                                double refSpeed = std::max(fv.speed, 3.0); // floor: a vehicle briefly stopped/crawling on approach still preempts, instead of reading as an infinite ETA
                                double etaSec = dist / refSpeed;
                                if (etaSec <= PREEMPT_LEAD_SEC) {
                                            redlights.reportEmergency(je.junctionIdx, {je.fromWayId, je.movement, je.toWayId, je.arrDirX, je.arrDirY,
                                                                                fv.cx, fv.cy, simClock + PREEMPT_YELLOW_SEC, simClock + PREEMPT_GRACE_SEC}, simClock);
                                }
                                break; // only the NEXT signalized junction ahead matters
                            }
                            // unsignalized junction (~99.9% of them) - not a "red light", keep scanning past it for the next one
                        }
                        dist += s.length;
                        ++k;
                    }
                }
            }

            // Density mode. Every queued vehicle (autoDotOn, set just below on the
            // previous tick) adds its own waiting time to its approach's weight.
            // One approach is served at a time: it keeps the green for at least
            // MIN while it has traffic and at most MAX while others wait; the
            // next one starts once the junction is clear of the last, or after
            // CLEARANCE at most, as a real controller's yellow and all-red
            // would: a vehicle stalled in the junction behind a full exit must
            // not hold every approach on red. (Drivers still check their path
            // is clear before they go - see TrafficModel::pathClear.)
            if (followsQueues(signalMode)) {
                constexpr double DENSITY_MIN_GREEN_SEC = 6.0;
                constexpr double DENSITY_MAX_GREEN_SEC = 30.0;
                constexpr double DENSITY_CLEARANCE_SEC = 6.0;
                for (auto& v : vehicles) {
                    if (!v.active || !v.autoDotOn || !v.nextJ) continue;
                    if (advisesDrivers(signalMode) && nco.headingFor(v, 250.0) >= 0) continue; // don't feed a road kept free for an EV
                    const JunctionEdge& je = rg.junctionEdges[v.route[v.nextJ].edgeIndex];
                    autoWeights.addWait(je.junctionIdx, je.fromWayId, v.vehicleType, std::max(0.0, simClock - v.autoDotSince));
                }
                for (int j : traffic.junctionsWithTraffic()) {
                    JunctionInfo& jn = rg.junctions[j];
                    if (!jn.signal.present) continue;
                    // Busiest approach with somebody there to use it, the
                    // current one apart; ties go to the first in map order.
                    bool currentInUse = false;
                    std::string next; double nextWeight = -1;
                    for (int vi : traffic.approaching(j)) {
                        const Vehicle& v = vehicles[vi];
                        if (!v.nextJ || v.stopDist > std::max(15.0, v.speed * 4.0)) continue;
                        const JunctionEdge& ahead = rg.junctionEdges[v.route[v.nextJ].edgeIndex];
                        if (ahead.junctionIdx != j) continue; // has just taken another route
                        const std::string& way = ahead.fromWayId;
                        if (way == jn.densityWay) { currentInUse = true; continue; }
                        double w = autoWeights.weightFor(j, way);
                        if (signalMode == SignalMode::Planner && planner) w *= planner->owed(j, way);
                        if (w > nextWeight || (w == nextWeight && way < next)) { nextWeight = w; next = way; }
                    }
                    if (signalMode == SignalMode::Planner && planner && !jn.densityWay.empty()) {
                        PreemptStatus ps = redlights.preemptStatus(j, simClock);
                        planner->account(j, jn.densityWay, ps.phase == PreemptPhase::None ? jn.densityWay : ps.fromWayId, dt);
                    }
                    double held = jn.densitySince < 0 ? 1e9 : simClock - jn.densitySince;
                    bool change = !next.empty() && (jn.densityWay.empty() || !jn.densityPending.empty()
                                  || (!currentInUse && held >= DENSITY_MIN_GREEN_SEC) || held >= DENSITY_MAX_GREEN_SEC);
                    if (!change) { jn.densityPending.clear(); jn.densityPendingSince = -1; continue; }
                    if (jn.densityPending.empty()) jn.densityPendingSince = simClock;
                    if (traffic.clearOfOthers(j, next) || simClock - jn.densityPendingSince >= DENSITY_CLEARANCE_SEC) {
                        jn.densityWay = next; jn.densitySince = simClock; jn.densityPending.clear(); jn.densityPendingSince = -1;
                    } else jn.densityPending = next; // shown as yellow until the junction has emptied
                }
            }

            traffic.planJunctions(simClock, lightFor);
            traffic.admit(simClock, lightFor);

            for (auto& v : vehicles) {
                bool queued = followsQueues(signalMode) && v.active && v.redAhead && v.nextJ && v.speed < 0.5 && v.nodeDist < 120.0;
                if (queued && !v.autoDotOn) v.autoDotSince = simClock;
                if (!queued) v.autoDotSince = -1;
                v.autoDotOn = queued;
            }

            // 4. Everyone looks, decides and presses a pedal.
            traffic.drive(simClock, dt);

            // 5. Move.
            for (auto& v : vehicles) {
                if (!v.active || v.externallyTracked) continue; // a live vehicle only moves on a GPS fix
                if (traffic.advance(v, simClock, dt)) {
                    // End of route. A responding vehicle that has reached the
                    // incident (phase 1) goes on to its own depot; reaching
                    // that (phase 2), or any ordinary destination, ends the trip.
                    if (v.emergency && v.emergencyPhase == 1) {
                        v.incidentArrivalTime = simClock;
                        if (planner) planner->arrived(v, simClock);
                        auto hit = depotNodeByAmenityId.find(v.homeAmenityId);
                        std::vector<RouteStep> toDepot;
                        std::string err;
                        if (hit != depotNodeByAmenityId.end()) toDepot = resolveRoute(rg, chg, rg.nodeId[stepToNode(rg, v.route.back())], hit->second, err);
                        if (!toDepot.empty()) {
                            v.distAlongEdge = v.route.back().length; // waits at the end of this step; moves on next tick
                            v.route.insert(v.route.end(), toDepot.begin(), toDepot.end());
                            v.emergencyPhase = 2;
                        }
                    } else if (v.emergency && v.emergencyPhase == 2) {
                        emergencyStats.count++;
                        emergencyStats.sumResponseSec += std::max(0.0, v.incidentArrivalTime - v.dispatchTime);
                        emergencyStats.sumTransportSec += std::max(0.0, simClock - v.incidentArrivalTime);
                    }
                    if (v.routeIdx + 1 >= v.route.size()) {
                        v.active = false; activeCount--; totalCompleted++;
                        if (v.tripIdx >= 0) {
                            if (recorder) recorder->trip(trips[v.tripIdx], &v, "done", simClock);
                            freeSlots.push_back((size_t)(&v - vehicles.data()));
                        }
                        auto& ts = completedByType[v.vehicleType];
                        ts.count++; ts.sumTripSec += simClock - v.spawnSimTime;
                        continue;
                    }
                }
                // Stuck = under 0.5 m/s for over 5 s. The first time, the driver
                // looks for another way round at once (step 5.6).
                if (v.speed < 0.5) {
                    v.waitTimeSec += dt;
                    v.stoppedDurationSec += dt;
                    if (!v.stuckCounted && v.stoppedDurationSec > 5.0) {
                        v.stuckCounted = true;
                        totalStuckVehicles++;
                        if (simClock >= v.nextStuckRerouteAt) {
                            v.nextRerouteAt = std::min(v.nextRerouteAt, simClock);
                            v.nextStuckRerouteAt = simClock + 15.0;
                        }
                    }
                } else v.stoppedDurationSec = 0.0;
            }

            if (recorder) recorder->tick(vehicles, simClock, dt, (long long)(spawnRetryQueue.size() + urgent.size()), totalCompleted);
            if (recorder && Clock::now() >= nextCheckpoint) {
                writeReport(true);
                nextCheckpoint = Clock::now() + std::chrono::duration_cast<Clock::duration>(std::chrono::duration<double>(checkpointSec));
            }
            if (live && live->tick(simClock, vehicles, lamp)) stopRequested = true; // (after this tick)

            // 5.5. Standoffs. Now and then a few drivers end up waiting for
            // each other in a circle (an overtaker nose to nose with somebody
            // who cannot back off, queues closing a loop round a block) and
            // nothing in the model can ever free them; everything behind
            // them stops for good. Real drivers reverse, squeeze past or get
            // waved through. Here, as in SUMO's "teleport", one of them is
            // moved on along its own route to the first free place past the
            // next junction: a member of such a circle after
            // UNTANGLE_LOOP_SEC, or the head of a queue that has not moved
            // for UNTANGLE_STUCK_SEC with no red light to explain it.
            // Counted, and reported as "untangled" in the run summary.
            if (simClock >= nextUntangleAt) {
                nextUntangleAt = simClock + 1.0;
                constexpr double UNTANGLE_LOOP_SEC = 120.0, UNTANGLE_STUCK_SEC = 300.0;
                auto waiting = [&](int i, double sec) {
                    const Vehicle& w = vehicles[i];
                    return w.active && !w.externallyTracked && w.stoppedDurationSec > sec && w.act != Act::RedLight && !w.redAhead;
                };
                std::vector<int> chain;
                std::set<int> landedOn; // roads already used this pass (the per-road lists refresh next tick)
                for (size_t i = 0; i < vehicles.size(); ++i) {
                    if (!waiting((int)i, UNTANGLE_LOOP_SEC)) continue;
                    chain.clear();
                    int at = (int)i;
                    while (at >= 0 && chain.size() < 64 && waiting(at, 20.0) && std::find(chain.begin(), chain.end(), at) == chain.end()) {
                        chain.push_back(at);
                        at = vehicles[at].heldBy;
                    }
                    int pick = -1;
                    auto loop = std::find(chain.begin(), chain.end(), at);
                    if (at >= 0 && loop != chain.end()) { // a circle: everyone in it has waited long enough
                        bool all = true;
                        for (auto it = loop; it != chain.end(); ++it) all = all && waiting(*it, UNTANGLE_LOOP_SEC);
                        if (all) pick = *std::max_element(loop, chain.end(), [&](int a, int b) { return vehicles[a].stoppedDurationSec < vehicles[b].stoppedDurationSec; });
                    } else if (!chain.empty() && waiting(chain.back(), UNTANGLE_STUCK_SEC)) {
                        pick = chain.back();
                    }
                    if (pick < 0) continue;
                    Vehicle& v = vehicles[pick];
                    // The first stretch of road past the next junction with room to stand.
                    bool pastJunction = false;
                    for (size_t k = v.routeIdx + 1; k < v.route.size(); ++k) {
                        if (v.route[k].isJunction) { pastJunction = true; continue; }
                        if (!pastJunction) continue;
                        std::vector<RouteStep> rest(v.route.begin() + (long)k, v.route.end());
                        if (landedOn.count(rest[0].edgeIndex)) continue;
                        const ChainEdge& e = rg.chainEdges[rest[0].edgeIndex];
                        double lat = 0; bool free = false;
                        for (int l = 0; l < e.lanesPerDirection && !free; ++l) {
                            lat = traffic.laneCentre(e, l, v);
                            free = traffic.startIsFree(rest, lat, v.width, v.length);
                        }
                        if (!free) continue;
                        landedOn.insert(rest[0].edgeIndex);
                        v.route = std::move(rest);
                        v.routeIdx = 0; v.distAlongEdge = 0; v.placedDist = -1.0; v.speed = 0; v.accel = 0;
                        v.lat = v.latTarget = lat; v.latVel = 0; v.blinker = 0;
                        v.overtaking = false; v.headOn = false; v.overtakeVi = -1; v.wedged = 0; v.frustration = 0;
                        for (auto& c : v.cross) c.valid = false;
                        v.inCrossing = false;
                        v.nextJ = 0; v.admitted = false; v.arrivalAtStopLineTime = -1; v.act = Act::Cruising; v.heldBy = -1;
                        v.stoppedDurationSec = 0; v.stuckCounted = false;
                        v.rec.lastJunctionStep = -1; v.rec.moving = false;
                        v.nextRerouteAt = simClock + 5.0;
                        untangled++;
                        break;
                    }
                }
            }

            // 5.6. Live-traffic rerouting ("the CH path is a suggestion, not
            // gospel" - see live_routes.hpp and
            // Vehicle::destNodeId/nextRerouteAt's own comment). Only
            // reconsiders a vehicle's PATH from wherever it currently is
            // toward the SAME destination it was already spawned for - never
            // invents a new trip, never touches an emergency-dispatch
            // vehicle's own route (that mechanism already owns its route for
            // the duration of a response - see handleCommand's
            // triggerEmergency). Only reroutes from a chain edge (mirrors
            // triggerEmergency's own constraint) - mid-junction is not a
            // sensible place to splice a new path. Staggered per-vehicle via
            // nextRerouteAt (and, on a fresh stuck episode, brought forward
            // to right now - see step 5's stuck-detection block) so the
            // whole fleet doesn't hit LiveRouter in the
            // same tick.
            // A real, not just nonzero-better, improvement is required before
            // actually swapping (see REROUTE_IMPROVEMENT_FACTOR) - a live-
            // weighted "alternative" that's only marginally cheaper is often
            // just measurement noise (a single momentarily-stopped vehicle
            // on a short edge swings its live speed hard), and unconditionally
            // chasing every marginal gain is exactly what caused hundreds of
            // vehicles to simultaneously pile onto the SAME "currently best"
            // alternative at once - a real, measured regression at moderate
            // load (net LOSS: more real distance for no actual time saved,
            // since the alternative promptly got swamped by everyone who
            // just rerouted onto it together). Requiring a clear margin means
            // only vehicles with a genuinely worthwhile detour take it.
            static constexpr double REROUTE_IMPROVEMENT_FACTOR = 0.85; // must be >=15% cheaper to bother
            // Last tick's searches: apply those still valid (the vehicle has
            // not moved on to the next road or committed to a manoeuvre).
            pool.wait();
            for (auto& rr : reroutes) {
                Vehicle& v = vehicles[rr.slot];
                if (!v.active || v.tripIdx != rr.tripIdx || v.routeIdx != rr.routeIdx || v.admitted || v.overtaking) continue;
                if (rr.route.empty()) continue; // keep the existing route rather than strand the vehicle
                if (rr.newCost >= rr.currentCost * (rr.advised ? 1.0 : REROUTE_IMPROVEMENT_FACTOR)) continue; // not worth the churn
                v.takeRoute(rr.route);
            }
            reroutes.clear();
            if (advisesDrivers(signalMode) && simClock >= nextNcoAt) {
                nextNcoAt = simClock + 5.0;
                if (signalMode == SignalMode::Planner) {
                    if (!planner) planner = std::make_unique<PlannerMode>(rg);
                    planner->plan(vehicles, chainEdgeSpeedCount, router, pool, nco, simClock);
                } else nco.markRoutes(rg, vehicles, chainEdgeSpeedCount);
                advisedSpeeds = rg.chainEdgeLiveSpeed;
                for (size_t i = 0; i < nco.wanted.size(); ++i) if (nco.wanted[i]) advisedSpeeds[i] *= 0.2f;
                for (auto& v : vehicles) {
                    if (!v.active || v.emergency || v.externallyTracked || v.ncoTold || v.admitted || v.overtaking) continue;
                    int road = nco.headingFor(v, 400.0);
                    if (road < 0 || nco.left(road) <= 0) continue;
                    v.ncoTold = true;
                    nco.left(road)--;
                    nco.advised++;
                    if (hash01((uint32_t)v.id, 91) >= nco.comply) continue;
                    nco.followed++;
                    int from = stepToNode(rg, v.route[v.routeIdx]), to = rg.indexOf.at(v.destNodeId);
                    if (from == to) continue;
                    v.nextRerouteAt = simClock + 30.0;
                    double cost = 0;
                    for (size_t k = v.routeIdx + 1; k < v.route.size(); ++k) cost += liveEdgeCost(rg, v.route[k].isJunction, v.route[k].edgeIndex, &advisedSpeeds);
                    reroutes.push_back({(size_t)(&v - vehicles.data()), v.tripIdx, v.routeIdx, from, to, cost, 0.0, {}, true});
                }
                // Emergency vehicles look for a faster way too, each every 10 s.
                if (signalMode == SignalMode::Nco) for (auto& v : vehicles) { // (the planner has seen to that itself)
                    if (!v.active || !v.emergency || v.externallyTracked || v.admitted || v.overtaking || simClock < v.nextRerouteAt) continue;
                    if (v.route[v.routeIdx].isJunction || v.routeIdx + 1 >= v.route.size()) continue;
                    v.nextRerouteAt = simClock + 10.0;
                    int from = stepToNode(rg, v.route[v.routeIdx]), to = stepToNode(rg, v.route.back());
                    if (from == to) continue;
                    reroutes.push_back({(size_t)(&v - vehicles.data()), v.tripIdx, v.routeIdx, from, to, nco.remaining(rg, v.route, v.routeIdx + 1), 0.0, {}, false, true});
                }
                evSpeeds = nco.evSpeed;
            }
            for (auto& v : vehicles) {
                if (!v.active || v.emergency || v.externallyTracked) continue;
                if (v.route[v.routeIdx].isJunction) continue;
                if (v.routeIdx + 1 >= v.route.size()) continue;
                if (simClock < v.nextRerouteAt) continue;
                if (v.admitted || v.overtaking) continue; // committed to this manoeuvre
                v.nextRerouteAt = simClock + 30.0;
                int from = stepToNode(rg, v.route[v.routeIdx]), to = rg.indexOf.at(v.destNodeId);
                if (from == to) continue;
                reroutes.push_back({(size_t)(&v - vehicles.data()), v.tripIdx, v.routeIdx, from, to, liveWeightedRemainingCost(rg, v.route, v.routeIdx + 1), 0.0, {}});
            }
            if (!reroutes.empty()) {
                using P = LiveRouter::Prices;
                router.price(P::Live, rg.chainEdgeLiveSpeed, pool);
                size_t searches[3] = {0, 0, 0}; // by kind of price
                auto kind = [](const Reroute& rr) { return rr.emergency ? P::Emergency : rr.advised ? P::Advised : P::Live; };
                for (auto& rr : reroutes) searches[(int)kind(rr)]++;
                if (searches[(int)P::Advised]) router.price(P::Advised, advisedSpeeds, pool);
                if (searches[(int)P::Emergency]) router.price(P::Emergency, evSpeeds, pool);
                std::array<bool, 3> many;
                for (int k = 0; k < 3; ++k) { many[k] = router.many(searches[k]); prepared[k] = std::make_unique<std::once_flag>(); }
                pool.start(reroutes.size(), [&, many, kind](size_t i) {
                    Reroute& rr = reroutes[i];
                    const P p = kind(rr);
                    const double limit = rr.currentCost * (rr.advised ? 1.0 : REROUTE_IMPROVEMENT_FACTOR);
                    if (!many[(int)p]) { rr.route = router.find(rr.from, rr.to, limit, p, &rr.newCost); return; }
                    std::call_once(*prepared[(int)p], [&] { router.prepare(p); }); // the first one there prepares it for all
                    rr.route = router.findMany(rr.from, rr.to, limit, p, &rr.newCost);
                });
            }

            // 6. Periodic stats + optional single-vehicle speed trace (proof
            // of acceleration/deceleration behaviour for verification).
            if (simClock >= nextStatsAt) {
                nextStatsAt += statsInterval;
                double sumSpeed = 0; long long nActive = 0;
                for (auto& v : vehicles) if (v.active) { sumSpeed += v.speed; nActive++; }
                long long allCount = 0; double allSum = 0;
                for (auto& [ty, ts] : completedByType) { allCount += ts.count; allSum += ts.sumTripSec; }
                auto ambIt = completedByType.find("ambulance");
                double avgAmbTrip = (ambIt != completedByType.end() && ambIt->second.count) ? ambIt->second.sumTripSec / ambIt->second.count : 0.0;
                std::string checkSummary;
                if (headless) {
                    auto c = traffic.check();
                    checkSummary = " overlaps=" + std::to_string(c.overlaps) + " multiLane=" + std::to_string(c.multiLane) + " abreast=" + std::to_string(c.abreast);
                }
                std::cerr << "[sim t=" << std::fixed << std::setprecision(1) << simClock << "s] active=" << nActive
                          << " spawned=" << totalSpawned << "/" << trips.size() << " waiting=" << (spawnRetryQueue.size() + urgent.size())
                          << " completed=" << totalCompleted
                          << " avgSpeed=" << (nActive ? (sumSpeed / nActive) * 3.6 : 0.0) << "km/h"
                          << " avgTrip=" << (allCount ? allSum / allCount : 0.0) << "s"
                          << " avgAmbTrip=" << avgAmbTrip << "s"
                          << " emergencies=" << emergencyStats.count
                          << " avgResponse=" << (emergencyStats.count ? emergencyStats.sumResponseSec / emergencyStats.count : 0.0) << "s"
                          << " avgTransport=" << (emergencyStats.count ? emergencyStats.sumTransportSec / emergencyStats.count : 0.0) << "s"
                          << " failedRoutes=" << totalFailedRoute
                          << " laneChanges=" << traffic.laneChanges << " overtakes=" << traffic.overtakes
                          << " viaOncoming=" << traffic.oncomingOvertakes << " redEntries=" << traffic.redEntries << " untangled=" << untangled << checkSummary
                          << (headless ? "" : (" wsClients=" + std::to_string(server.clientCount()))) << "\n";
            }
            if (trackId >= 0 && simClock >= nextTrackAt) {
                nextTrackAt += 1.0;
                for (auto& v : vehicles) {
                    if (v.id == trackId && v.active) {
                        std::cerr << "[track " << trackId << "] t=" << simClock << "s speed=" << v.speed * 3.6
                                  << "km/h accel=" << v.accel << "m/s2 routeIdx=" << v.routeIdx << "/" << v.route.size() << "\n";
                        break;
                    }
                }
            }

            simClock += dt;
            // Realistic mode is exempt: with no synthetic trips ever spawned
            // the map is legitimately empty until a real device reports in,
            // and the engine has to stay up waiting for one rather than
            // treating that as end-of-run.
            if (simMode != SimMode::Realistic
                && activeCount == 0 && spawnCursor >= plannedTrips && spawnRetryQueue.empty() && urgent.empty()) { allDone = true; break; }
            } // end of per-tick batch (rep loop)

            // 7. Show the page where everything is now, at most 20 times a
            // second whatever the speed, and only if it has taken in the last
            // snapshot - then wait until the next steps are due. The speed
            // decides how much is simulated in between (see above); Windows
            // cannot sleep precisely for less than a few milliseconds, so it
            // is the number of steps that changes and not the wait.
            if (!headless) {
                auto now = Clock::now();
                double rateFor = std::chrono::duration<double>(now - rateFrom).count();
                if (rateFor >= 1.0) { clock.rate = (simClock - rateFromSim) / rateFor; rateFrom = now; rateFromSim = simClock; }
                double quiet = std::chrono::duration<double>(now - lastBroadcast).count();
                if ((ticksDone ? quiet > 0.9 * dt : quiet > 0.25) && server.anyReady()) {
                    lastBroadcast = now;
                    server.broadcast(buildStateJson(simClock, clock, vehicles, rg, totalSpawned, totalCompleted, tripsToday, signalMode,
                                                     redlights, autoWeights, completedByType, emergencyStats, totalStuckVehicles, simMode));
                }
                double elapsed = std::chrono::duration<double>(Clock::now() - tickWallStart).count();
                if (elapsed < dt && !(flatOut && ticksDone)) std::this_thread::sleep_for(std::chrono::duration<double>(dt - elapsed));
            } else if (pace > 0) { // keep to X times real time
                double ahead = simClock / pace - std::chrono::duration<double>(Clock::now() - runStart).count();
                if (ahead > 0.002) std::this_thread::sleep_for(std::chrono::duration<double>(ahead));
            }
        }
        // One extra broadcast, explicitly marked final:true, right before the
        // engine actually stops - covers BOTH a natural end (simClock reached
        // simSeconds, or allDone) and a manual Stop, so sim-client.js's
        // end-of-run popup (see showSimStatsModal) reliably fires either way
        // instead of only when someone happened to click Stop.
        if (!headless) {
            server.drain(); // (a client still taking in the last snapshot would miss this one)
            server.broadcast(buildStateJson(simClock, clock, vehicles, rg, totalSpawned, totalCompleted, tripsToday, signalMode,
                                             redlights, autoWeights, completedByType, emergencyStats, totalStuckVehicles, simMode, /*isFinal=*/true));
            server.drain();
        }
        if (recorder) {
            writeReport(false);
            std::cerr << "[sim] report written to " << reportDir << "\n";
        }
        if (!headless) std::cerr << "[sim] stopping (t=" << simClock << "s, stopRequested=" << stopRequested << ")\n";

        std::cerr << "\n[sim] FINAL SUMMARY at t=" << std::fixed << std::setprecision(1) << simClock << "s\n";
        std::cerr << "  trips in manifest: " << trips.size() << ", spawned: " << totalSpawned
                  << ", completed: " << totalCompleted << ", failed-to-route: " << totalFailedRoute
                  << ", still active: " << activeCount << "\n";
        {
            long long stuckNowFinal = 0;
            for (auto& v : vehicles) if (v.active && v.stoppedDurationSec > 5.0) stuckNowFinal++;
            std::cerr << "  stuck vehicles: " << totalStuckVehicles << " ever stuck >5s during the run, "
                      << stuckNowFinal << " stuck right now\n";
        }
        if (headless) { // what the head of every long jam is waiting for
            static const char* ACT[] = {"cruising", "following", "red light", "giving way", "crossing", "changing lane", "overtaking", "no room ahead", "making way"};
            std::map<std::string, int> why;
            std::map<int, int> roots; // vehicle at the root of a jam -> how many wait behind it
            for (size_t i = 0; i < vehicles.size(); ++i) {
                if (!vehicles[i].active || vehicles[i].stoppedDurationSec < 60) continue;
                why[ACT[(int)vehicles[i].act]]++;
                std::vector<int> chain;
                int at = (int)i;
                while (at >= 0 && vehicles[at].active && vehicles[at].stoppedDurationSec > 20 && std::find(chain.begin(), chain.end(), at) == chain.end()
                       && (chain.empty() || vehicles[chain.back()].act != Act::RedLight)) { chain.push_back(at); at = vehicles[at].heldBy; }
                auto loop = std::find(chain.begin(), chain.end(), at);
                roots[loop != chain.end() ? *std::min_element(loop, chain.end()) : chain.back()]++;
            }
            for (auto& [root, waiting] : roots) {
                if (waiting < 2 && vehicles[root].act == Act::RedLight) continue;
                std::cerr << "  jam of " << waiting << ":";
                int at = root;
                for (int n = 0; n < 5 && at >= 0; ++n) {
                    const Vehicle& v = vehicles[at];
                    std::cerr << " [#" << v.id << " " << v.vehicleType << " " << ACT[(int)v.act] << (v.route[v.routeIdx].isJunction ? " in junction" : " on road")
                              << (v.overtaking ? " OVERTAKING" : "") << " stopped=" << (int)v.stoppedDurationSec << " lat=" << v.lat << ">" << v.latTarget << " node=" << v.nodeDist
                              << " adm=" << v.admitted << " at=" << v.cx << "," << v.cy << " h=" << v.heading << "]";
                    at = v.heldBy;
                    if (at == root) { std::cerr << " <- loop"; break; }
                }
                std::cerr << "\n";
            }
            for (auto& [k, n] : why) std::cerr << "  stopped over 60 s, " << k << ": " << n << "\n";
            if (const char* dump = std::getenv("FEAR_SIM_DUMP")) { // "x,y,radius": every vehicle there, for debugging
                double dx = 0, dy = 0, dr = 0;
                if (std::sscanf(dump, "%lf,%lf,%lf", &dx, &dy, &dr) == 3)
                    for (size_t i = 0; i < vehicles.size(); ++i) {
                        const Vehicle& v = vehicles[i];
                        if (!v.active || std::hypot(v.cx - dx, v.cy - dy) > dr) continue;
                        const RouteStep& s = v.route[v.routeIdx];
                        std::cerr << "  DUMP #" << i << " " << v.vehicleType << " " << ACT[(int)v.act] << " held=" << v.heldBy
                                  << " v=" << v.speed << " stopped=" << (int)v.stoppedDurationSec << " " << (s.isJunction ? "J " + rg.junctions[rg.junctionEdges[s.edgeIndex].junctionIdx].joinGroupId : "way " + rg.chainEdges[s.edgeIndex].wayId)
                                  << " d=" << v.distAlongEdge << "/" << s.length << " lat=" << v.lat;
                        if (v.nextJ) {
                            const JunctionEdge& je = rg.junctionEdges[v.route[v.nextJ].edgeIndex];
                            std::cerr << " next=" << rg.junctions[je.junctionIdx].joinGroupId << " out=" << (je.outEdge >= 0 ? rg.chainEdges[je.outEdge].wayId : "-")
                                      << " node=" << v.nodeDist << " stop=" << v.stopDist << " adm=" << v.admitted << " rank=" << je.priorityRank
                                      << " arrived=" << v.arrivalAtStopLineTime;
                        }
                        std::cerr << " at=" << v.cx << "," << v.cy << "\n";
                    }
            }
        }
        for (auto& [ty, ts] : completedByType)
            std::cerr << "  " << ty << ": " << ts.count << " completed, avg trip " << (ts.count ? ts.sumTripSec / ts.count : 0.0) << "s\n";
        if (emergencyStats.count)
            std::cerr << "  emergencies: " << emergencyStats.count
                      << ", avg response (dispatch->incident) " << emergencyStats.sumResponseSec / emergencyStats.count << "s"
                      << ", avg transport (incident->hospital) " << emergencyStats.sumTransportSec / emergencyStats.count << "s\n";
        return 0;
    } catch (const std::exception& ex) {
        std::cerr << "[sim] FATAL: " << ex.what() << "\n";
        return 1;
    }
}
