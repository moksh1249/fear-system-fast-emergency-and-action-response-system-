# Graph Report - F.E.A.R. System  (2026-12-20)

## Corpus Check
- 204 files · ~371,534 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 79 file(s) not represented in the graph (top: (none) 16, .xml 16, .bat 7)
- WARNING: 79 of 310 files seen (25%) have no supported extractor and are missing from this graph entirely. It may look complete while representing only part of the codebase.

## Summary
- 4963 nodes · 9833 edges · 270 communities (153 shown, 117 thin omitted)
- Extraction: 97% EXTRACTED · 3% INFERRED · 0% AMBIGUOUS · INFERRED: 271 edges (avg confidence: 0.87)
- Token cost: 109,244 input · 0 output

## Graph Freshness
- Built from commit: `a459fb0c`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- redlights.hpp
- gov_api.py
- home.dart
- editor.js
- sim-client.js
- Light
- Vehicle
- areas.js
- redlight.js
- serve.py
- TrafficModel
- json
- run.py
- Traffic Map Editor Page
- signal_control_example.cpp
- areas-ui.js
- main.py
- generate_vehicles.py
- mobile.js
- Run
- SignalController
- main
- responder.dart
- road_graph.hpp
- map.dart
- RoadGraph
- project_map.dart
- DayRecorder
- ai_dispatch.py
- public_api.py
- location.dart
- navigation.dart
- sim_engine.cpp
- fear-command.js
- ThreadTeam
- driver_home.dart
- map-core.js
- responder.py
- LiveRouter
- profile_api.py
- area-tools.js
- ch_query.cpp
- phones_api.py
- voice.dart
- map_tab.dart
- mapexport.py
- live.py
- now_iso
- CityPlanner
- login.dart
- random
- NcoController
- area-ops.js
- math
- significance.py
- Graphify Instructions
- JunctionEdge
- os
- incident_panel.dart
- sos.dart
- registry_page.dart
- tabs.dart
- widgets.dart
- public_state.dart
- live_map_page.dart
- ChainEdge
- PlannerMode
- realtime.dart
- JPath
- session.dart
- dependencies
- api.dart
- fear_gov/pubspec.yaml
- fear_public/pubspec.yaml
- State
- command_state.dart
- format.dart
- os
- testsuite/research/fear_nco/run.py
- manifest.json
- LiveView
- triage.py
- Planner
- FEAR apps
- FEAR demo credentials
- fear_core/README.md
- fear_gov/analysis_options.yaml
- fear_public/analysis_options.yaml
- phone_qr.dart
- fear_gov/MainActivity.kt
- fear_gov
- fear_public/MainActivity.kt
- fear_public
- CHANGELOG.md
- discovery_stub.dart
- area-geometry.test.js
- findWayAt
- places.py
- engines.py
- command_shell.dart
- DriverProfile
- _Client
- ContractionHierarchy
- .plan
- Stitcher
- FEAR - Fast Emergency and Action Response
- fear.ps1
- Prices
- days.py
- testsuite-ui.js
- dashboard.py
- sim_engine.cpp
- security.py
- computeJunctionData
- geo.py
- EndpointRegistry
- json
- analyze.py
- vector
- downloads.py
- Tunnel
- areasAtPoint
- render
- testsuite-live.js
- settings.js
- map-import.js
- tables.md
- BinReader
- Link
- Planner
- isYes
- Traffic test suite
- Act
- EV
- autoNumberHouses
- SimBridge
- areaPushUndo
- Work
- buildPath
- routetest.js
- _ProjectMapPainter
- TripRecord
- Light
- Before
- .eagerness
- ChQueryResult
- Call
- junctionPrimary
- Type
- .bodyOnPath
- drawClusterRotateHandle
- FEAR-NCO: method
- Check
- renderSelectionFilters
- Visit
- EmergencyHold
- Road
- areaDisplayName
- Seen
- vehicle-art.js
- providers.py
- simulation.js
- seed_demo.py
- .value
- Known
- Meeting
- TypeProfile
- .plan

## God Nodes (most connected - your core abstractions)
1. `Vehicle` - 127 edges
2. `TrafficModel` - 71 edges
3. `PlannerMode` - 55 edges
4. `RoadGraph` - 55 edges
5. `main()` - 54 edges
6. `now_iso()` - 45 edges
7. `audit()` - 44 edges
8. `LiveRouter` - 43 edges
9. `handleCommand()` - 38 edges
10. `NcoController` - 33 edges

## Surprising Connections (you probably didn't know these)
- `Area classification — jurisdictions, land-use zones, place search, level-of-detail loading (`front-end/js/areas/areas.js`, `front-end/js/areas/areas-ui.js`)` --references--> `State`  [INFERRED]
  traffic light revamped/docs/IMPLEMENTATION_STATUS.md → research/fear_nco/run.py
- `Known simplifications worth keeping in mind` --references--> `buildStateJson()`  [INFERRED]
  traffic light revamped/docs/IMPLEMENTATION_STATUS.md → traffic light revamped/backend/engine/traffic/sim_engine.cpp
- `Phase 5 — Ambulance/firetruck/police emergency incident system` --references--> `buildStateJson()`  [INFERRED]
  traffic light revamped/docs/IMPLEMENTATION_STATUS.md → traffic light revamped/backend/engine/traffic/sim_engine.cpp
- `Phase 5 — Ambulance/firetruck/police emergency incident system` --references--> `buildVehicleInfoJson()`  [INFERRED]
  traffic light revamped/docs/IMPLEMENTATION_STATUS.md → traffic light revamped/backend/engine/traffic/sim_engine.cpp
- `Phase 5 — Ambulance/firetruck/police emergency incident system` --references--> `dispatchVehicleToIncident()`  [INFERRED]
  traffic light revamped/docs/IMPLEMENTATION_STATUS.md → traffic light revamped/backend/engine/traffic/sim_engine.cpp

## Import Cycles
- 2-file cycle: `traffic light revamped/backend/fear_backend/emergency/incidents.py -> traffic light revamped/backend/fear_backend/emergency/triage.py -> traffic light revamped/backend/fear_backend/emergency/incidents.py`
- 2-file cycle: `traffic light revamped/backend/fear_backend/emergency/ai_dispatch.py -> traffic light revamped/backend/fear_backend/emergency/incidents.py -> traffic light revamped/backend/fear_backend/emergency/ai_dispatch.py`
- 3-file cycle: `traffic light revamped/backend/fear_backend/emergency/ai_dispatch.py -> traffic light revamped/backend/fear_backend/emergency/triage.py -> traffic light revamped/backend/fear_backend/emergency/incidents.py -> traffic light revamped/backend/fear_backend/emergency/ai_dispatch.py`

## Communities (270 total, 117 thin omitted)

### Community 0 - "redlights.hpp"
Cohesion: 0.05
Nodes (68): advisesDrivers(), autoVehicleWeight(), AutoWeightBoard, total_, computeLampColor(), EmergencyReport, arrDirX, arrDirY (+60 more)

### Community 1 - "gov_api.py"
Cohesion: 0.06
Nodes (73): can_control_signals(), can_dispatch(), can_handle_incident(), can_manage_alerts(), can_verify_citizen_vehicles(), dispatch_categories(), visible_categories(), visible_incident_kinds() (+65 more)

### Community 2 - "home.dart"
Cohesion: 0.14
Nodes (10): _askTrafficConsent, build, createState, dispose, initState, PublicHome, _PublicHomeState, session (+2 more)

### Community 3 - "editor.js"
Cohesion: 0.06
Nodes (77): addAmenityAt(), addNodeAt(), addRoadVertex(), AMENITY_DEFAULT_VEHICLE_TYPE, boot(), cancelBuildingDrawing(), cancelRoadDrawing(), cleanupOrphanNodes() (+69 more)

### Community 4 - "sim-client.js"
Cohesion: 0.07
Nodes (67): Phase 5 — Ambulance/firetruck/police emergency incident system, drawEmergencyPath(), EMERGENCY_VEHICLE_TYPES, fmtSec(), INCIDENT_CATALOG, initLiveSimUI(), LIVE_SIM_ACTS, LIVE_SIM_DEPOT_ICON (+59 more)

### Community 5 - "Light"
Cohesion: 0.40
Nodes (5): Light, Green, None, Red, Yellow

### Community 6 - "Vehicle"
Cohesion: 0.03
Nodes (77): Vehicle, accel, act, active, admitted, aMax, arrivalAtStopLineTime, autoDotOn (+69 more)

### Community 7 - "areas.js"
Cohesion: 0.08
Nodes (18): AreaCache, areaContains(), AreaFocus, AreaIndex, AreaView, isPoliceAmenity(), JURISDICTION_LABEL, JURISDICTION_LEVELS (+10 more)

### Community 8 - "redlight.js"
Cohesion: 0.07
Nodes (58): addRedlight(), applyOverrideSnapshot(), approachableWaysSorted(), buildRedlightSegments(), connectedWaysSorted(), convertToPairedScheme(), convertToPhaseScheme(), createRedlightGroup() (+50 more)

### Community 9 - "serve.py"
Cohesion: 0.05
Nodes (41): _ch_log(), ensure_ch_binary(), ensure_ch_query_binary(), ensure_sim_engine_binary(), fear_backend_already_running(), _fear_log(), Handler, lan_ipv4() (+33 more)

### Community 10 - "TrafficModel"
Cohesion: 0.08
Nodes (19): TrafficModel, active_, inJct_, laneChanges, LOOK_AHEAD_M, NEAR_M, nearJct_, onChain_ (+11 more)

### Community 11 - "json"
Cohesion: 0.08
Nodes (12): detect_lan_ipv4(), _instance_id(), _score_candidate(), build_reply(), LanDiscoveryResponder, ensure_public(), named_tunnel(), public_wanted() (+4 more)

### Community 12 - "run.py"
Cohesion: 0.05
Nodes (16): EV, Plan, Planner, Visit, emergencies(), Method, Net, Signal (+8 more)

### Community 13 - "Traffic Map Editor Page"
Cohesion: 0.20
Nodes (11): Editor Add tools menu (roads, signals, buildings, amenities), Editor Area Classification + Load By Area sections, Traffic Map Editor Page, Recalculate CH button, Traffic Map Landing Page, Emergency Control section (#incidentsSection), Live Vehicle Simulation controls (#liveSimSection), Phone map mode bootstrap (FEAR_MOBILE token) (+3 more)

### Community 14 - "signal_control_example.cpp"
Cohesion: 0.30
Nodes (11): bodySaysOk(), describeStep(), extractField(), httpPost(), jsonEscape(), Lamp, movement, wayId (+3 more)

### Community 15 - "areas-ui.js"
Cohesion: 0.09
Nodes (47): addRingToPath(), areaLayerVisible(), areaVisible(), boundedLevenshtein(), childAreasOf(), clearSearchHighlight(), closeSearchResults(), drawAreaLabels() (+39 more)

### Community 17 - "main.py"
Cohesion: 0.07
Nodes (24): get_conn(), init_db(), init_schema_v2(), ensure_sim_engine(), health(), list_employees(), list_my_vehicles(), live_stream() (+16 more)

### Community 18 - "generate_vehicles.py"
Cohesion: 0.07
Nodes (29): build_directed_edges(), City, day_fraction(), departures_per_minute(), drawn_areas(), estimate_duration(), expected_on_road(), find_city() (+21 more)

### Community 19 - "mobile.js"
Cohesion: 0.09
Nodes (47): FearMobile, initMobile(), Mobile, MOBILE_EMERGENCY_ICON, MOBILE_EMERGENCY_LABEL, MOBILE_NEAREST_KINDS, mobileBearing(), mobileBuildUI() (+39 more)

### Community 23 - "Run"
Cohesion: 0.05
Nodes (11): EV, extra_green(), hash01(), lateness(), LiveView, main(), risk(), Run (+3 more)

### Community 24 - "SignalController"
Cohesion: 0.18
Nodes (4): _main(), _parse_lamp_arg(), SignalControlError, SignalController

### Community 25 - "main"
Cohesion: 0.09
Nodes (25): JsonParser, i, n, JsonValue, arrVal, boolVal, numVal, objVal (+17 more)

### Community 27 - "responder.dart"
Cohesion: 0.03
Nodes (53): discoverOnLan, discoveryPort, socket, _ampSub, api, _apply, askReportMode, at (+45 more)

### Community 28 - "road_graph.hpp"
Cohesion: 0.07
Nodes (40): buildLaneGeometry(), buildRoadGraph(), classifyMovement(), dist2d(), fallbackSpeedKmh(), highwayPriorityRank(), isMinorRoad(), isRoutableHighway() (+32 more)

### Community 29 - "map.dart"
Cohesion: 0.04
Nodes (50): animate, _arrow, build, _c, category, child, children, color (+42 more)

### Community 30 - "RoadGraph"
Cohesion: 0.09
Nodes (26): EmergencyStats, count, sumResponseSec, sumTransportSec, EdgeSnap, distAlongEdge, edgeIndex, found (+18 more)

### Community 31 - "project_map.dart"
Cohesion: 0.02
Nodes (89): amenities, _amenityIcons, _apply, areas, _available, baseJunctions, baseRoads, _baseUrl (+81 more)

### Community 32 - "DayRecorder"
Cohesion: 0.05
Nodes (36): DayRecorder, BIN_SEC, bins_, CRAWL_MPS, dir_, edgeWay_, jctFlow_, jctHeat_ (+28 more)

### Community 33 - "ai_dispatch.py"
Cohesion: 0.08
Nodes (33): acknowledge(), ai_status(), _availability(), _can_configure(), _choose(), _consider(), dispatch_recommended(), due_at() (+25 more)

### Community 34 - "public_api.py"
Cohesion: 0.09
Nodes (33): add_vehicle(), alerts(), alerts_near(), cancel_sos(), CitizenVehicleReq, _covered(), DetailsReq, get_me() (+25 more)

### Community 36 - "location.dart"
Cohesion: 0.05
Nodes (39): accuracyM, at, backgroundText, backgroundTitle, blocked, demo, _demoHeading, demoMode (+31 more)

### Community 37 - "navigation.dart"
Cohesion: 0.05
Nodes (37): active, after, alongM, arrived, build, color, _cum, dispose (+29 more)

### Community 39 - "fear-command.js"
Cohesion: 0.15
Nodes (42): act(), afterSignIn(), aiBarHtml(), aiLineHtml(), api(), applyModeVisibility(), bindDetail(), bindMode() (+34 more)

### Community 40 - "ThreadTeam"
Cohesion: 0.07
Nodes (23): ThreadTeam, busy_, CHUNK, cv_, doneCv_, fn_, generation_, m_ (+15 more)

### Community 41 - "driver_home.dart"
Cohesion: 0.04
Nodes (44): _alertNewTask, api, build, _busy, _camCenter, createState, _demoControls, _demoMenu (+36 more)

### Community 42 - "map-core.js"
Cohesion: 0.06
Nodes (29): AMENITY_TYPES, backfillRoadDefaults(), BUILDING_STYLE_DEFAULT, BUILDING_TYPES, canvas, ctx, DEFAULT_AMENITY_ICONS, findBuildingAt() (+21 more)

### Community 43 - "responder.py"
Cohesion: 0.08
Nodes (36): _advance(), answer(), _caller_text(), _conversation_text(), _description(), _direct(), _extract(), _facts() (+28 more)

### Community 44 - "LiveRouter"
Cohesion: 0.07
Nodes (27): LiveRouter, advised_, Arc, edge, to, arcs_, back_, backFirst_ (+19 more)

### Community 45 - "profile_api.py"
Cohesion: 0.14
Nodes (29): anonymize_citizen(), _can_review(), _check_password(), citizen_password_login(), citizen_phone_change_request(), citizen_phone_change_verify(), citizen_request(), citizen_requests() (+21 more)

### Community 46 - "area-tools.js"
Cohesion: 0.15
Nodes (34): apply(), AreaDrawChoice, beginDrag(), beginMove(), blockShape(), cancel(), choice(), describe() (+26 more)

### Community 47 - "ch_query.cpp"
Cohesion: 0.07
Nodes (39): chFindEdge(), ChGraph, down, id, indexOf, n, rank, up (+31 more)

### Community 48 - "phones_api.py"
Cohesion: 0.11
Nodes (27): can_enroll_phones(), can_manage_network(), org_subtree(), create_session(), _allowed_orgs(), create_phone_login(), _hash(), _issue() (+19 more)

### Community 49 - "voice.dart"
Cohesion: 0.06
Nodes (32): _ampSub, build, createState, describeByVoice, dispose, _error, initState, kind (+24 more)

### Community 50 - "map_tab.dart"
Cohesion: 0.03
Nodes (66): _arriveTimer, build, _center, _centeredOnce, _choose, _closePlanner, context, createState (+58 more)

### Community 51 - "mapexport.py"
Cohesion: 0.12
Nodes (20): _build(), _ensure(), _flat(), _gz(), gzipped(), gzipped_tile(), _hull(), _r() (+12 more)

### Community 52 - "live.py"
Cohesion: 0.06
Nodes (18): can_view_traffic(), bearer(), current_citizen(), current_gov_user(), subject_for_token(), import_status(), map_info(), _require_super() (+10 more)

### Community 53 - "now_iso"
Cohesion: 0.11
Nodes (33): audit(), now_iso(), load_gov_user(), require_roles(), can_remove_user(), can_remove_vehicle(), remove_user(), remove_vehicle() (+25 more)

### Community 54 - "CityPlanner"
Cohesion: 0.07
Nodes (4): By, CityPlanner, price(), Link

### Community 55 - "login.dart"
Cohesion: 0.04
Nodes (44): build, _busy, _controller, createState, dispose, _error, _onDetect, open (+36 more)

### Community 56 - "random"
Cohesion: 0.19
Nodes (9): interval(), jobs(), load(), measures(), one(), recovery(), report(), run() (+1 more)

### Community 57 - "NcoController"
Cohesion: 0.07
Nodes (23): NcoCall, eta, je, need, rest, slot, NcoController, advised (+15 more)

### Community 58 - "area-ops.js"
Cohesion: 0.17
Nodes (22): alongRing(), areaGroundChanged(), carveFromLayer(), claimGround(), DEFAULT_AREAS, followBorders(), joinsOnOverlap(), layerAreas() (+14 more)

### Community 59 - "math"
Cohesion: 0.04
Nodes (32): _run_job(), log(), start_import(), build_major_road_grid(), classify_building_type(), main(), nearest_major_road(), polygon_area_centroid() (+24 more)

### Community 60 - "significance.py"
Cohesion: 0.11
Nodes (11): averages(), call_measures(), calls(), compare(), correct(), interval(), pairs_of(), pool_calls() (+3 more)

### Community 62 - "JunctionEdge"
Cohesion: 0.12
Nodes (17): JunctionEdge, arrDirX, arrDirY, depDirX, depDirY, from, fromWayId, inEdge (+9 more)

### Community 63 - "os"
Cohesion: 0.07
Nodes (20): demand(), network(), isRoutableHighway(), main(), day(), from_standby(), options(), simulate() (+12 more)

### Community 64 - "incident_panel.dart"
Cohesion: 0.05
Nodes (41): _ack, _addNote, askReason, _askReason, _askText, build, _callerContact, _close (+33 more)

### Community 65 - "sos.dart"
Cohesion: 0.06
Nodes (33): _addDetails, build, createState, dispose, existing, f, _fetch, _fetched (+25 more)

### Community 66 - "registry_page.dart"
Cohesion: 0.07
Nodes (28): _assign, build, context, _createDriver, _createOrg, createState, _createUser, _createVehicle (+20 more)

### Community 67 - "tabs.dart"
Cohesion: 0.06
Nodes (29): ActivityTab, _addVehicle, AlertsTab, build, _changePhone, createState, _date, _editDetails (+21 more)

### Community 68 - "widgets.dart"
Cohesion: 0.03
Nodes (67): FearMap, IncidentMarkerIcon, _MapControls, MeMarkerIcon, PreemptedSignalIcon, VehicleMarkerIcon, NavBanner, NavBottomBar (+59 more)

### Community 69 - "public_state.dart"
Cohesion: 0.06
Nodes (33): LocationService, SmoothFix, NavSession, ProjectMap, RealtimeFeed, CommandState, alerts, api (+25 more)

### Community 70 - "live_map_page.dart"
Cohesion: 0.05
Nodes (37): build, camera, createIncidentDialog, createState, desc, _focus, incident, _keyOpen (+29 more)

### Community 71 - "ChainEdge"
Cohesion: 0.09
Nodes (22): ChainEdge, carriagewayCenterOffsetM, crossable, dirX, dirY, endSpeedMps, freeFlowSpeedMps, from (+14 more)

### Community 72 - "PlannerMode"
Cohesion: 0.06
Nodes (31): PlannerMode, AHEAD, Approach, pieces, way, approaches_, arrivals, calls_ (+23 more)

### Community 73 - "realtime.dart"
Cohesion: 0.07
Nodes (21): app, _backoff, baseUrl, _ch, _closed, _connect, dispose, _failedTries (+13 more)

### Community 74 - "JPath"
Cohesion: 0.08
Nodes (26): JPath, len, N, s, x, x0, x1, y (+18 more)

### Community 75 - "session.dart"
Cohesion: 0.04
Nodes (41): ApiClient, api, app, baseUrl, connect, connected, connectError, enrollFromQr (+33 more)

### Community 76 - "dependencies"
Cohesion: 0.08
Nodes (24): dependencies, flutter, flutter_map, flutter_tts, geolocator, http, latlong2, mobile_scanner (+16 more)

### Community 77 - "api.dart"
Cohesion: 0.04
Nodes (39): ApiException, baseUrl, delete, _detail, _headers, message, patch, post (+31 more)

### Community 78 - "fear_gov/pubspec.yaml"
Cohesion: 0.10
Nodes (20): dependencies, cupertino_icons, fear_core, flutter, qr_flutter, url_launcher, description, dev_dependencies (+12 more)

### Community 79 - "fear_public/pubspec.yaml"
Cohesion: 0.09
Nodes (22): dependencies, audioplayers, cupertino_icons, fear_core, flutter, record, shared_preferences, url_launcher (+14 more)

### Community 80 - "State"
Cohesion: 0.05
Nodes (45): ServerScreen, _ServerScreenState, AuditPage, _AuditPageState, build, createState, _filter, initState (+37 more)

### Community 81 - "command_state.dart"
Cohesion: 0.06
Nodes (31): ai, alerts, api, can, corridors, dispatchCategories, dispose, engine (+23 more)

### Community 83 - "format.dart"
Cohesion: 0.14
Nodes (13): d, fmtAgo, fmtClock, fmtDistance, fmtDuration, m, parseTime, s (+5 more)

### Community 84 - "os"
Cohesion: 0.06
Nodes (35): build(), is_grid(), write(), ask(), build_route_index(), clock(), day_folder(), engine_folders() (+27 more)

### Community 86 - "testsuite/research/fear_nco/run.py"
Cohesion: 0.12
Nodes (6): emergencies(), Method, Net, Signal, simulate(), State

### Community 89 - "manifest.json"
Cohesion: 0.18
Nodes (10): background_color, description, display, icons, name, orientation, prefer_related_applications, short_name (+2 more)

### Community 90 - "LiveView"
Cohesion: 0.11
Nodes (14): LiveView, cars_, count_, dir_, filming_, FRAME_SEC, frames_, lamps_ (+6 more)

### Community 92 - "triage.py"
Cohesion: 0.11
Nodes (14): sos_details(), _triage_new(), connect(), get_db(), analyze(), clamp_needs(), _kind_from(), merge() (+6 more)

### Community 93 - "Planner"
Cohesion: 0.09
Nodes (4): EV, Plan, Planner, Visit

### Community 94 - "FEAR apps"
Cohesion: 0.08
Nodes (24): Adding an area to the map (super admin), AI dispatch agent (`fear_backend/emergency/ai_dispatch.py`), AI responder (voice SOS and reports), Connecting phones, FEAR apps, Map gestures, Me (both apps), More admins on other desktops (+16 more)

### Community 95 - "FEAR demo credentials"
Cohesion: 0.33
Nodes (5): FEAR Command - Command & Control and administration, FEAR Command - drivers (sign in on the phone), FEAR demo credentials, FEAR public app, Phones by QR code

### Community 96 - "fear_core/README.md"
Cohesion: 0.40
Nodes (4): Additional information, Features, Getting started, Usage

### Community 97 - "fear_gov/analysis_options.yaml"
Cohesion: 0.50
Nodes (3): include, linter, rules

### Community 98 - "fear_public/analysis_options.yaml"
Cohesion: 0.50
Nodes (3): include, linter, rules

### Community 99 - "phone_qr.dart"
Cohesion: 0.04
Nodes (46): AlertsPage, body, build, context, createAlertDialog, guarded, kind, minutes (+38 more)

### Community 112 - "area-geometry.test.js"
Cohesion: 0.14
Nodes (13): AreaGeo, assert, bl, blob(), c, left, lines, near() (+5 more)

### Community 113 - "findWayAt"
Cohesion: 0.33
Nodes (6): distPointToSegment(), findWayAt(), roadLodVisible(), traceMixedPath(), vertexTreatment(), wayEvaluationPointsMixed()

### Community 115 - "places.py"
Cohesion: 0.21
Nodes (12): centroid(), at(), describe(), _load(), nearest(), _nearest_pt(), _public(), receiving_hospitals() (+4 more)

### Community 116 - "engines.py"
Cohesion: 0.11
Nodes (16): agree(), combine(), compare(), correlation(), day_pairs(), mean(), places(), ranks() (+8 more)

### Community 118 - "command_shell.dart"
Cohesion: 0.09
Nodes (16): build, CommandShell, _CommandShellState, createState, dispose, _EngineChip, _FeedDot, icon (+8 more)

### Community 119 - "DriverProfile"
Cohesion: 0.11
Nodes (18): DriverProfile, aggressiveness, calmness, laneBias, reactionSec, speedFactor, visionCos, visionHalfAngle (+10 more)

### Community 120 - "_Client"
Cohesion: 0.11
Nodes (5): _build_frames(), _Client, _finite(), _select_vehicles(), SimRelay

### Community 121 - "ContractionHierarchy"
Cohesion: 0.05
Nodes (33): BaseEdge, from, to, weight, bidirectionalDijkstra(), ContractionHierarchy, active, CN_WEIGHT (+25 more)

### Community 122 - ".plan"
Cohesion: 0.15
Nodes (9): Choice, at, route, steps, tails, Unit, choices, ev (+1 more)

### Community 123 - "Stitcher"
Cohesion: 0.07
Nodes (11): base_id(), is_road(), Stitcher, _when(), shorten_and_group_junctions(), find(), get_bbox(), group_id_for() (+3 more)

### Community 124 - "FEAR - Fast Emergency and Action Response"
Cohesion: 0.04
Nodes (44): 1. Starting and stopping FEAR, 2. Other computers: FEAR Command in a browser, 3. Phones: installing the Android apps, 4. Setting FEAR up on a new computer, 5. The internet address, 6. When something goes wrong, 7. For developers, Accounts for other admins (+36 more)

### Community 125 - "fear.ps1"
Cohesion: 0.28
Nodes (20): Build-Apps(), Copy-Apks(), Find-Adb(), Find-BasePython(), Get-DownloadPage(), Get-Json(), Get-PublicAddress(), Get-RunningAddresses() (+12 more)

### Community 126 - "Prices"
Cohesion: 0.09
Nodes (20): LiveHierarchy, first_, head_, INF, n_, Place, arc, up (+12 more)

### Community 127 - "days.py"
Cohesion: 0.18
Nodes (10): main(), run(), average(), combine(), finished_days(), main(), mean(), saved_days() (+2 more)

### Community 128 - "testsuite-ui.js"
Cohesion: 0.28
Nodes (22): addDays(), api(), buildPanel(), closePanel(), copyLog(), estimate(), fillCities(), fillEngines() (+14 more)

### Community 129 - "dashboard.py"
Cohesion: 0.18
Nodes (8): main(), page(), write(), ghaziabad(), main(), spread(), sumo_study(), variants()

### Community 130 - "sim_engine.cpp"
Cohesion: 0.05
Nodes (49): appendJsonString(), base64Encode(), buildRouteJson(), buildVehicleInfoJson(), Clock, Depot, amenityId, name (+41 more)

### Community 135 - "security.py"
Cohesion: 0.11
Nodes (28): ensure_super_admin(), _new_login(), gen_password(), gen_username(), gen_vehicle_id(), hash_password(), verify_password(), ActiveReq (+20 more)

### Community 136 - "computeJunctionData"
Cohesion: 0.16
Nodes (14): buildClusterLegs(), buildJunctionRing(), computeJunctionData(), getJunctionData(), isRingWellFormed(), junctionClearance(), junctionCluster(), legCorners() (+6 more)

### Community 137 - "geo.py"
Cohesion: 0.07
Nodes (18): suggestions(), bearing_deg(), distance_m(), nearest_on_polyline(), _origin(), polyline_length_m(), to_latlon(), to_xy() (+10 more)

### Community 144 - "json"
Cohesion: 0.08
Nodes (23): day(), from_standby(), options(), report(), simulate(), spread(), km(), main() (+15 more)

### Community 145 - "analyze.py"
Cohesion: 0.12
Nodes (19): analyze(), bottlenecks(), clock(), get(), load_heat(), main(), MapNames, mean() (+11 more)

### Community 146 - "vector"
Cohesion: 0.21
Nodes (9): Order, first, light, second, Plan, before, cost, finish (+1 more)

### Community 147 - "downloads.py"
Cohesion: 0.20
Nodes (4): get_apk(), get_apps(), _path(), _qr_target()

### Community 149 - "areasAtPoint"
Cohesion: 0.18
Nodes (15): Area classification — jurisdictions, land-use zones, place search, level-of-detail loading (`front-end/js/areas/areas.js`, `front-end/js/areas/areas-ui.js`), areaBBox(), areaCentroid(), areasAtPoint(), areaSizeM2(), bboxContainsPoint(), bboxUnion(), ensureAreaIndex() (+7 more)

### Community 150 - "render"
Cohesion: 0.14
Nodes (28): clearJunctionCache(), cssH(), cssW(), drawAmenities(), drawBuildings(), drawCirclePreview(), drawGrid(), drawJunctionShapes() (+20 more)

### Community 151 - "testsuite-live.js"
Cohesion: 0.20
Nodes (15): advanceClip(), ask(), chart(), draw(), drawBase(), explainEnd(), figures(), fit() (+7 more)

### Community 152 - "settings.js"
Cohesion: 0.32
Nodes (11): boolSetting(), Config, CONFIG_DEFAULTS, freshDefaults(), loadConfig(), numberSetting(), rangeSetting(), renderSettingsPanel() (+3 more)

### Community 153 - "map-import.js"
Cohesion: 0.48
Nodes (11): api(), boot(), loadInfo(), loadSession(), poll(), render(), saveSession(), setPaused() (+3 more)

### Community 154 - "tables.md"
Cohesion: 0.18
Nodes (10): comply: 10 EVs, traffic x1.4, How far ahead the simple rules turn lights green: 10 EVs, traffic x1.0, How far ahead the simple rules turn lights green: 10 EVs, traffic x1.4, parts: 10 EVs, traffic x1.4, Traffic x1.0, incident (8 EVs to one place), 20 seeds, Traffic x1.0, one (1 EV), 20 seeds, Traffic x1.0, ten (10 EVs), 20 seeds, Traffic x1.4, incident (8 EVs to one place), 20 seeds (+2 more)

### Community 155 - "BinReader"
Cohesion: 0.33
Nodes (5): BinReader, data, pos, chReadFile(), loadChGraph()

### Community 156 - "Link"
Cohesion: 0.15
Nodes (11): Link, approach, before, cars, light, rate, room, tail (+3 more)

### Community 157 - "Planner"
Cohesion: 0.15
Nodes (12): Planner, approaches_, byLight_, evs_, finish_, horizon, now_, ruleNodes (+4 more)

### Community 158 - "isYes"
Cohesion: 0.24
Nodes (11): centreLineCrossable(), drawArrowHead(), drawArrowsAlongPath(), drawLaneDecorations(), drawWayDecorations(), isUturnNode(), isYes(), offsetPolyline() (+3 more)

### Community 159 - "Traffic test suite"
Cohesion: 0.17
Nodes (11): From a terminal, From the control room, How it is measured, How long it takes, How sure the differences are, How the day is made, Research statistics, Running it (+3 more)

### Community 160 - "Act"
Cohesion: 0.20
Nodes (10): Act, ChangingLane, Crossing, Cruising, Following, GivingWay, MakingWay, NoRoomAhead (+2 more)

### Community 161 - "EV"
Cohesion: 0.18
Nodes (11): EV, due, lead, offered, route, routes, served, urgency (+3 more)

### Community 162 - "autoNumberHouses"
Cohesion: 0.24
Nodes (13): autoNumberHouses(), buildingAddress(), buildingCentroid(), buildingsInsideArea(), currentStamp(), ensureAreaCaches(), ensureRoadIndex(), jurisdictionChainOfBuilding() (+5 more)

### Community 165 - "areaPushUndo"
Cohesion: 0.33
Nodes (11): areaEditable(), areaPushUndo(), areaSaved(), areasInvalidate(), assignStationToArea(), setAreaLevel(), setAreaName(), setAreaZoneType() (+3 more)

### Community 166 - "Work"
Cohesion: 0.20
Nodes (8): Work, dist, edge, est, from, heap, round, seen

### Community 167 - "buildPath"
Cohesion: 0.20
Nodes (7): buildPath(), chainPose(), Pose, hx, hy, x, y

### Community 168 - "routetest.js"
Cohesion: 0.36
Nodes (9): ROUTE_FALLBACK_SPEED_KMH, routeBaseNodeId(), routeDividedWayBetween(), routeIsWayEndpointNode(), RouteTest, routeWayContainingInteriorNode(), routeWayEffectiveSpeedMps(), routeWayLegalDirections() (+1 more)

### Community 170 - "TripRecord"
Cohesion: 0.22
Nodes (9): TripRecord, crawlSec, distM, freeFlowSec, lastJunctionStep, moving, redWaitSec, stoppedSec (+1 more)

### Community 172 - "Before"
Cohesion: 0.20
Nodes (8): Before, blinker, headOn, lat, latTarget, overtaking, No vehicle limit, trips per day, several days (session 10), wheelPans()

### Community 174 - "ChQueryResult"
Cohesion: 0.25
Nodes (8): ChQueryResult, distanceSec, exploredBackward, exploredBackwardSegments, exploredForward, exploredForwardSegments, found, path

### Community 175 - "Call"
Cohesion: 0.22
Nodes (9): Call, arrive, edge, id, light, queueSec, slot, start (+1 more)

### Community 176 - "junctionPrimary"
Cohesion: 0.38
Nodes (7): clearSelection(), clusterCentroid(), findClusterMarkerAt(), findJunctionMarkerAt(), junctionPrimary(), setSelection(), toggleInSelection()

### Community 177 - "Type"
Cohesion: 0.29
Nodes (7): Type, Array, Bool, Null, Number, Object, String

### Community 178 - ".bodyOnPath"
Cohesion: 0.28
Nodes (5): Idm, a, b, s0, T

### Community 179 - "drawClusterRotateHandle"
Cohesion: 0.29
Nodes (7): clusterRotateHandleWorld(), drawClusterRotateHandle(), drawRotateHandle(), drawRotateHandleAt(), wayEvaluationPoints(), wayPoints(), wayRotateHandleWorld()

### Community 180 - "FEAR-NCO: method"
Cohesion: 0.33
Nodes (5): 1. The problem, 2. Objective: lexicographic, not a weighted sum, 3. Deciding (every 5 s), 4. What is new and what is not, FEAR-NCO: method

### Community 181 - "Check"
Cohesion: 0.40
Nodes (4): Check, abreast, multiLane, overlaps

### Community 182 - "renderSelectionFilters"
Cohesion: 0.60
Nodes (5): applySelectionFilters(), el(), isItemSelectable(), renderSelectionFilters(), createFilterRow()

### Community 183 - "Visit"
Cohesion: 0.25
Nodes (8): Entry, ev, v, Visit, approach, arrive, light, start

### Community 188 - "EmergencyHold"
Cohesion: 0.25
Nodes (8): EmergencyHold, arrDirX, arrDirY, clearUntil, fromWayId, holdUntil, movement, toWayId

### Community 255 - "Road"
Cohesion: 0.33
Nodes (6): Road, before, endSpeed, length, meeting, speed

### Community 256 - "areaDisplayName"
Cohesion: 0.40
Nodes (6): areaDisplayName(), areaTypeLabel(), chainText(), deleteArea(), deleteAreaSilent(), zoneLabel()

### Community 257 - "Seen"
Cohesion: 0.25
Nodes (8): Seen, front, lat, oncoming, rear, sameRoad, speed, vi

### Community 260 - "providers.py"
Cohesion: 0.39
Nodes (3): DevOutboxOtpSender, otp_sender(), OtpSender

### Community 261 - "simulation.js"
Cohesion: 0.36
Nodes (6): loop(), boot(), buildLampCheckboxGrid(), renderAmenityAreaReadout(), renderExternalControlPanel(), renderInspector()

### Community 262 - "seed_demo.py"
Cohesion: 0.57
Nodes (4): main(), new_id(), now(), user()

### Community 263 - ".value"
Cohesion: 0.33
Nodes (4): classWeight(), Cost, risk, traffic

### Community 264 - "Known"
Cohesion: 0.29
Nodes (7): Known, from, lead, phase, predicted, seen, servedAt

### Community 265 - "Meeting"
Cohesion: 0.33
Nodes (6): Meeting, a, arriveA, arriveB, b, light

### Community 266 - "TypeProfile"
Cohesion: 0.33
Nodes (6): profileFor(), TypeProfile, aMax, bComfort, headwayT, minGap

### Community 267 - ".plan"
Cohesion: 0.40
Nodes (4): Approach, inflow, waiting, main()

## Knowledge Gaps
- **1510 isolated node(s):** `Live`, `Advised`, `Emergency`, `MARKS`, `MOST_SLACK` (+1505 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 2509 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **117 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `Phase 5 — Ambulance/firetruck/police emergency incident system` connect `sim-client.js` to `redlights.hpp`, `DayRecorder`, `sim_engine.cpp`, `Vehicle`, `junctionPrimary`, `generate_vehicles.py`, `render`, `DriverProfile`, `RoadGraph`?**
  _High betweenness centrality (0.151) - this node is a cross-community bridge._
- **What connects `Live`, `Advised`, `Emergency` to the rest of the system?**
  _1510 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `redlights.hpp` be split into smaller, more focused modules?**
  _Cohesion score 0.04588607594936709 - nodes in this community are weakly interconnected._
- **Why does `Area classification — jurisdictions, land-use zones, place search, level-of-detail loading (`front-end/js/areas/areas.js`, `front-end/js/areas/areas-ui.js`)` connect `areasAtPoint` to `editor.js`, `run.py`, `DriverProfile`, `areas-ui.js`?**
  _High betweenness centrality (0.091) - this node is a cross-community bridge._
- **Should `gov_api.py` be split into smaller, more focused modules?**
  _Cohesion score 0.0608250526949714 - nodes in this community are weakly interconnected._
- **Why does `find_depots()` connect `generate_vehicles.py` to `sim-client.js`?**
  _High betweenness centrality (0.068) - this node is a cross-community bridge._
- **Should `home.dart` be split into smaller, more focused modules?**
  _Cohesion score 0.14285714285714285 - nodes in this community are weakly interconnected._