# Graph Report - F.E.A.R. System  (2026-12-20)

## Corpus Check
- 174 files · ~306,445 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 79 file(s) not represented in the graph (top: .xml 16, (none) 14, .bat 7)
- WARNING: 79 of 278 files seen (28%) have no supported extractor and are missing from this graph entirely. It may look complete while representing only part of the codebase.

## Summary
- 4143 nodes · 8190 edges · 255 communities (134 shown, 121 thin omitted)
- Extraction: 97% EXTRACTED · 3% INFERRED · 0% AMBIGUOUS · INFERRED: 219 edges (avg confidence: 0.87)
- Token cost: 109,244 input · 0 output

## Graph Freshness
- Built from commit: `fa878667`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- redlights.hpp
- gov_api.py
- package:flutter/material.dart
- editor.js
- sim-client.js
- .planJunction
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
- generate_vehicles.py
- mobile.js
- ops_pages.dart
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
- ai_configure
- fear-command.js
- ThreadTeam
- driver_home.dart
- map-core.js
- responder.py
- StatelessWidget
- profile_api.py
- area-tools.js
- ch_query.cpp
- phones_api.py
- voice.dart
- map_tab.dart
- mapexport.py
- live.py
- command_state.dart
- login_screen.dart
- login.dart
- random
- NcoController
- area-ops.js
- sys
- _scope
- Graphify Instructions
- JunctionEdge
- ContractionHierarchy
- incident_panel.dart
- sos.dart
- registry_page.dart
- tabs.dart
- widgets.dart
- public_state.dart
- live_map_page.dart
- ChainEdge
- math
- realtime.dart
- JPath
- session.dart
- dependencies
- api.dart
- fear_gov/pubspec.yaml
- fear_public/pubspec.yaml
- State
- theme.dart
- format.dart
- json
- home.dart
- manifest.json
- sarvam.py
- TripSpec
- triage.py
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
- render
- places.py
- days.py
- command_shell.dart
- vector
- _Client
- ch_preprocess.cpp
- driver_profile.dart
- testsuite_active
- FEAR - Fast Emergency and Action Response
- fear.ps1
- String?
- map_import.py
- testsuite-ui.js
- netinfo.py
- sim_engine.cpp
- main.py
- computeJunctionData
- LiveHub
- EndpointRegistry
- os
- analyze.py
- Unit
- BinReader
- Tunnel
- aiosqlite
- markDirty
- settings.js
- map-import.js
- tables.md
- navigation.py
- run_ch_preprocess
- now_iso
- isYes
- Traffic test suite
- Act
- start_sim_engine
- _instance_id
- SimBridge
- .do_POST
- .do_GET
- routetest.js
- _ProjectMapPainter
- TripRecord
- Before
- Seen
- providers.py
- drawJunctionShapes
- simulation.js
- Type
- get_road_map
- drawClusterRotateHandle
- FEAR-NCO: method
- Check
- renderSelectionFilters
- EngineView

## God Nodes (most connected - your core abstractions)
1. `Vehicle` - 111 edges
2. `TrafficModel` - 69 edges
3. `RoadGraph` - 50 edges
4. `now_iso()` - 45 edges
5. `audit()` - 44 edges
6. `main()` - 43 edges
7. `handleCommand()` - 34 edges
8. `renderInspector()` - 29 edges
9. `JsonValue` - 28 edges
10. `ChGraph` - 28 edges

## Surprising Connections (you probably didn't know these)
- `Area classification — jurisdictions, land-use zones, place search, level-of-detail loading (`front-end/js/areas/areas.js`, `front-end/js/areas/areas-ui.js`)` --references--> `State`  [INFERRED]
  traffic light revamped/docs/IMPLEMENTATION_STATUS.md → research/fear_nco/run.py
- `simulate()` --indirect_call--> `log()`  [INFERRED]
  research/fear_nco/ghaziabad.py → traffic light revamped/backend/fear_backend/api/mapadmin_api.py
- `Phase 5 — Ambulance/firetruck/police emergency incident system` --references--> `buildStateJson()`  [INFERRED]
  traffic light revamped/docs/IMPLEMENTATION_STATUS.md → traffic light revamped/backend/engine/traffic/sim_engine.cpp
- `Phase 5 — Ambulance/firetruck/police emergency incident system` --references--> `buildVehicleInfoJson()`  [INFERRED]
  traffic light revamped/docs/IMPLEMENTATION_STATUS.md → traffic light revamped/backend/engine/traffic/sim_engine.cpp
- `Phase 5 — Ambulance/firetruck/police emergency incident system` --references--> `dispatchVehicleToIncident()`  [INFERRED]
  traffic light revamped/docs/IMPLEMENTATION_STATUS.md → traffic light revamped/backend/engine/traffic/sim_engine.cpp

## Import Cycles
- 2-file cycle: `traffic light revamped/backend/fear_backend/emergency/ai_dispatch.py -> traffic light revamped/backend/fear_backend/emergency/incidents.py -> traffic light revamped/backend/fear_backend/emergency/ai_dispatch.py`
- 2-file cycle: `traffic light revamped/backend/fear_backend/emergency/incidents.py -> traffic light revamped/backend/fear_backend/emergency/triage.py -> traffic light revamped/backend/fear_backend/emergency/incidents.py`
- 3-file cycle: `traffic light revamped/backend/fear_backend/emergency/ai_dispatch.py -> traffic light revamped/backend/fear_backend/emergency/triage.py -> traffic light revamped/backend/fear_backend/emergency/incidents.py -> traffic light revamped/backend/fear_backend/emergency/ai_dispatch.py`

## Communities (255 total, 121 thin omitted)

### Community 0 - "redlights.hpp"
Cohesion: 0.04
Nodes (78): autoVehicleWeight(), AutoWeightBoard, total_, computeLampColor(), EmergencyReport, arrDirX, arrDirY, clearUntilSimClock (+70 more)

### Community 1 - "gov_api.py"
Cohesion: 0.07
Nodes (79): audit(), can_control_signals(), can_dispatch(), can_handle_incident(), can_manage_alerts(), can_verify_citizen_vehicles(), dispatch_categories(), visible_categories() (+71 more)

### Community 2 - "package:flutter/material.dart"
Cohesion: 0.08
Nodes (18): build, CommandLogo, createState, FearCommandApp, _FearCommandAppState, initState, main, session (+10 more)

### Community 3 - "editor.js"
Cohesion: 0.06
Nodes (77): addAmenityAt(), addNodeAt(), addRoadVertex(), AMENITY_DEFAULT_VEHICLE_TYPE, boot(), cancelBuildingDrawing(), cancelRoadDrawing(), cleanupOrphanNodes() (+69 more)

### Community 4 - "sim-client.js"
Cohesion: 0.05
Nodes (67): DriverProfile, aggressiveness, calmness, laneBias, reactionSec, speedFactor, visionHalfAngle, visionRangeM (+59 more)

### Community 5 - ".planJunction"
Cohesion: 0.19
Nodes (5): Light, Green, None, Red, Yellow

### Community 6 - "Vehicle"
Cohesion: 0.03
Nodes (70): Vehicle, accel, act, active, admitted, aMax, arrivalAtStopLineTime, autoDotOn (+62 more)

### Community 7 - "areas.js"
Cohesion: 0.06
Nodes (63): Area classification — jurisdictions, land-use zones, place search, level-of-detail loading (`front-end/js/areas/areas.js`, `front-end/js/areas/areas-ui.js`), areaBBox(), AreaCache, areaCentroid(), areaContains(), areaDisplayName(), areaEditable(), AreaFocus (+55 more)

### Community 8 - "redlight.js"
Cohesion: 0.07
Nodes (58): addRedlight(), applyOverrideSnapshot(), approachableWaysSorted(), buildRedlightSegments(), connectedWaysSorted(), convertToPairedScheme(), convertToPhaseScheme(), createRedlightGroup() (+50 more)

### Community 9 - "serve.py"
Cohesion: 0.19
Nodes (8): fear_backend_already_running(), _fear_log(), lan_ipv4(), main(), Server, start_fear_backend(), stop_fear_backend(), stop_sim_engine()

### Community 10 - "TrafficModel"
Cohesion: 0.07
Nodes (24): isNarrow(), TrafficModel, active_, Idm, a, b, s0, T (+16 more)

### Community 11 - "json"
Cohesion: 0.07
Nodes (8): summary(), view(), detect_lan_ipv4(), _score_candidate(), build_reply(), LanDiscoveryResponder, _build_frames(), _select_vehicles()

### Community 12 - "run.py"
Cohesion: 0.07
Nodes (13): EV, Plan, Planner, Visit, emergencies(), Method, Net, Signal (+5 more)

### Community 13 - "Traffic Map Editor Page"
Cohesion: 0.20
Nodes (11): Editor Add tools menu (roads, signals, buildings, amenities), Editor Area Classification + Load By Area sections, Traffic Map Editor Page, Recalculate CH button, Traffic Map Landing Page, Emergency Control section (#incidentsSection), Live Vehicle Simulation controls (#liveSimSection), Phone map mode bootstrap (FEAR_MOBILE token) (+3 more)

### Community 14 - "signal_control_example.cpp"
Cohesion: 0.20
Nodes (11): bodySaysOk(), describeStep(), extractField(), httpPost(), jsonEscape(), Lamp, movement, wayId (+3 more)

### Community 15 - "areas-ui.js"
Cohesion: 0.09
Nodes (47): addRingToPath(), areaLayerVisible(), areaVisible(), boundedLevenshtein(), childAreasOf(), clearSearchHighlight(), closeSearchResults(), drawAreaLabels() (+39 more)

### Community 18 - "generate_vehicles.py"
Cohesion: 0.07
Nodes (30): build_directed_edges(), City, day_fraction(), departures_per_minute(), drawn_areas(), estimate_duration(), expected_on_road(), find_city() (+22 more)

### Community 19 - "mobile.js"
Cohesion: 0.09
Nodes (47): FearMobile, initMobile(), Mobile, MOBILE_EMERGENCY_ICON, MOBILE_EMERGENCY_LABEL, MOBILE_NEAREST_KINDS, mobileBearing(), mobileBuildUI() (+39 more)

### Community 23 - "ops_pages.dart"
Cohesion: 0.10
Nodes (19): AnalyticsPage, _AnalyticsPageState, _bar, build, _category, createState, _d, _days (+11 more)

### Community 24 - "SignalController"
Cohesion: 0.18
Nodes (4): _main(), _parse_lamp_arg(), SignalControlError, SignalController

### Community 25 - "main"
Cohesion: 0.12
Nodes (18): JsonParser, i, n, JsonValue, arrVal, boolVal, numVal, objVal (+10 more)

### Community 27 - "responder.dart"
Cohesion: 0.04
Nodes (50): _ampSub, api, _apply, askReportMode, at, build, _close, _closing (+42 more)

### Community 28 - "road_graph.hpp"
Cohesion: 0.08
Nodes (31): buildLaneGeometry(), buildPath(), buildRoadGraph(), chainPose(), classifyMovement(), dist2d(), fallbackSpeedKmh(), highwayPriorityRank() (+23 more)

### Community 29 - "map.dart"
Cohesion: 0.04
Nodes (46): animate, _arrow, build, _c, category, child, children, color (+38 more)

### Community 30 - "RoadGraph"
Cohesion: 0.07
Nodes (44): RoadGraph, chainEdgeLiveSpeed, chainEdges, indexOf, junctionEdges, junctionIndexByGroupId, junctions, nodeId (+36 more)

### Community 31 - "project_map.dart"
Cohesion: 0.02
Nodes (89): amenities, _amenityIcons, _apply, areas, _available, baseJunctions, baseRoads, _baseUrl (+81 more)

### Community 32 - "DayRecorder"
Cohesion: 0.10
Nodes (14): DayRecorder, BIN_SEC, bins_, CRAWL_MPS, dir_, edgeWay_, jctFlow_, jctHeat_ (+6 more)

### Community 33 - "ai_dispatch.py"
Cohesion: 0.09
Nodes (30): sos_details(), acknowledge(), ai_status(), _availability(), _can_configure(), _choose(), _consider(), dispatch_recommended() (+22 more)

### Community 34 - "public_api.py"
Cohesion: 0.10
Nodes (31): _ago(), alerts(), alerts_near(), cancel_sos(), CitizenVehicleReq, _covered(), DetailsReq, get_me() (+23 more)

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
Nodes (26): AMENITY_TYPES, backfillRoadDefaults(), BUILDING_STYLE_DEFAULT, BUILDING_TYPES, canvas, ctx, DEFAULT_AMENITY_ICONS, findBuildingAt() (+18 more)

### Community 43 - "responder.py"
Cohesion: 0.12
Nodes (23): _advance(), answer(), _caller_text(), _conversation_text(), _description(), _direct(), _extract(), _facts() (+15 more)

### Community 44 - "StatelessWidget"
Cohesion: 0.07
Nodes (28): FearMap, IncidentMarkerIcon, _MapControls, MeMarkerIcon, PreemptedSignalIcon, VehicleMarkerIcon, NavBanner, NavBottomBar (+20 more)

### Community 45 - "profile_api.py"
Cohesion: 0.14
Nodes (28): anonymize_citizen(), _can_review(), _check_password(), citizen_password_login(), citizen_phone_change_request(), citizen_phone_change_verify(), citizen_request(), citizen_requests() (+20 more)

### Community 46 - "area-tools.js"
Cohesion: 0.15
Nodes (34): apply(), AreaDrawChoice, beginDrag(), beginMove(), blockShape(), cancel(), choice(), describe() (+26 more)

### Community 47 - "ch_query.cpp"
Cohesion: 0.06
Nodes (48): chFindEdge(), ChGraph, down, id, indexOf, n, rank, up (+40 more)

### Community 48 - "phones_api.py"
Cohesion: 0.12
Nodes (22): can_enroll_phones(), can_manage_network(), org_subtree(), load_gov_user(), _allowed_orgs(), create_phone_login(), _hash(), _issue() (+14 more)

### Community 49 - "voice.dart"
Cohesion: 0.06
Nodes (30): _ampSub, build, createState, describeByVoice, dispose, _error, initState, kind (+22 more)

### Community 50 - "map_tab.dart"
Cohesion: 0.03
Nodes (64): _arriveTimer, build, _center, _centeredOnce, _choose, _closePlanner, context, createState (+56 more)

### Community 51 - "mapexport.py"
Cohesion: 0.12
Nodes (21): _build(), _ensure(), _flat(), _gz(), gzipped(), gzipped_tile(), _hull(), _r() (+13 more)

### Community 52 - "live.py"
Cohesion: 0.07
Nodes (18): can_view_traffic(), bearer(), current_citizen(), current_gov_user(), subject_for_token(), import_status(), map_info(), _require_super() (+10 more)

### Community 53 - "command_state.dart"
Cohesion: 0.06
Nodes (31): ai, alerts, api, can, corridors, dispatchCategories, dispose, engine (+23 more)

### Community 54 - "login_screen.dart"
Cohesion: 0.08
Nodes (17): defaultPort, locate, normalize, probe, publicServer, ServerLocator, webOrigin, build (+9 more)

### Community 55 - "login.dart"
Cohesion: 0.10
Nodes (18): build, _busy, callEmergency, _code, createState, _devMode, dispose, _error (+10 more)

### Community 56 - "random"
Cohesion: 0.11
Nodes (14): report(), spread(), km(), main(), places(), interval(), jobs(), load() (+6 more)

### Community 57 - "NcoController"
Cohesion: 0.10
Nodes (15): NcoController, advised, CHANGE, COMMIT, comply, conflicts, CROWDED, evSpeed (+7 more)

### Community 58 - "area-ops.js"
Cohesion: 0.17
Nodes (22): alongRing(), areaGroundChanged(), carveFromLayer(), claimGround(), DEFAULT_AREAS, followBorders(), joinsOnOverlap(), layerAreas() (+14 more)

### Community 59 - "sys"
Cohesion: 0.07
Nodes (22): build_major_road_grid(), classify_building_type(), main(), nearest_major_road(), polygon_area_centroid(), retag_yes_buildings(), import_osm(), apply_lane_policy() (+14 more)

### Community 60 - "_scope"
Cohesion: 0.12
Nodes (19): require_roles(), can_remove_user(), can_remove_vehicle(), remove_vehicle(), ActiveReq, assign(), AssignReq, audit_log() (+11 more)

### Community 62 - "JunctionEdge"
Cohesion: 0.09
Nodes (23): NcoCall, eta, je, need, rest, slot, JunctionEdge, arrDirX (+15 more)

### Community 63 - "ContractionHierarchy"
Cohesion: 0.12
Nodes (13): ContractionHierarchy, active, CN_WEIGHT, contractedNeighbors, ED_WEIGHT, EvalResult, edgesRemoved, shortcutsAdded (+5 more)

### Community 64 - "incident_panel.dart"
Cohesion: 0.05
Nodes (41): _ack, _addNote, askReason, _askReason, _askText, build, _callerContact, _close (+33 more)

### Community 65 - "sos.dart"
Cohesion: 0.06
Nodes (35): _addDetails, build, _Countdown, _CountdownState, createState, dispose, existing, f (+27 more)

### Community 66 - "registry_page.dart"
Cohesion: 0.07
Nodes (28): _assign, build, context, _createDriver, _createOrg, createState, _createUser, _createVehicle (+20 more)

### Community 67 - "tabs.dart"
Cohesion: 0.06
Nodes (29): ActivityTab, _addVehicle, AlertsTab, build, _changePhone, createState, _date, _editDetails (+21 more)

### Community 68 - "widgets.dart"
Cohesion: 0.04
Nodes (41): _addr, appName, build, caps, confirm, createState, ctls, dense (+33 more)

### Community 69 - "public_state.dart"
Cohesion: 0.06
Nodes (34): LocationService, SmoothFix, NavSession, ProjectMap, RealtimeFeed, Session, CommandState, alerts (+26 more)

### Community 70 - "live_map_page.dart"
Cohesion: 0.05
Nodes (37): build, camera, createIncidentDialog, createState, desc, _focus, incident, _keyOpen (+29 more)

### Community 71 - "ChainEdge"
Cohesion: 0.09
Nodes (22): ChainEdge, carriagewayCenterOffsetM, crossable, dirX, dirY, endSpeedMps, freeFlowSpeedMps, from (+14 more)

### Community 72 - "math"
Cohesion: 0.24
Nodes (9): bearing_deg(), distance_m(), nearest_on_polyline(), _origin(), polyline_length_m(), to_latlon(), to_xy(), trim_polyline_ahead() (+1 more)

### Community 73 - "realtime.dart"
Cohesion: 0.07
Nodes (21): app, _backoff, baseUrl, _ch, _closed, _connect, dispose, _failedTries (+13 more)

### Community 74 - "JPath"
Cohesion: 0.09
Nodes (22): JPath, len, N, s, x, y, Overlap, a0 (+14 more)

### Community 75 - "session.dart"
Cohesion: 0.07
Nodes (24): api, app, baseUrl, connect, connected, connectError, enrollFromQr, forgetServer (+16 more)

### Community 76 - "dependencies"
Cohesion: 0.08
Nodes (24): dependencies, flutter, flutter_map, flutter_tts, geolocator, http, latlong2, mobile_scanner (+16 more)

### Community 77 - "api.dart"
Cohesion: 0.07
Nodes (21): ApiException, baseUrl, delete, _detail, _headers, message, patch, post (+13 more)

### Community 78 - "fear_gov/pubspec.yaml"
Cohesion: 0.10
Nodes (20): dependencies, cupertino_icons, fear_core, flutter, qr_flutter, url_launcher, description, dev_dependencies (+12 more)

### Community 79 - "fear_public/pubspec.yaml"
Cohesion: 0.09
Nodes (22): dependencies, audioplayers, cupertino_icons, fear_core, flutter, record, shared_preferences, url_launcher (+14 more)

### Community 80 - "State"
Cohesion: 0.07
Nodes (36): Pulse, _PulseState, SmoothHeading, _SmoothHeadingState, AuditPage, _AuditPageState, build, createState (+28 more)

### Community 81 - "theme.dart"
Cohesion: 0.12
Nodes (14): brand, categories, category, demo, FearColors, FearIcons, fearTheme, incident (+6 more)

### Community 83 - "format.dart"
Cohesion: 0.14
Nodes (13): d, fmtAgo, fmtClock, fmtDistance, fmtDuration, m, parseTime, s (+5 more)

### Community 84 - "json"
Cohesion: 0.10
Nodes (22): ask(), build_route_index(), clock(), compress(), day_folder(), EngineRun, extend_run(), fill_in_settings() (+14 more)

### Community 86 - "home.dart"
Cohesion: 0.14
Nodes (10): _askTrafficConsent, build, createState, dispose, initState, PublicHome, _PublicHomeState, session (+2 more)

### Community 89 - "manifest.json"
Cohesion: 0.18
Nodes (10): background_color, description, display, icons, name, orientation, prefer_related_applications, short_name (+2 more)

### Community 90 - "sarvam.py"
Cohesion: 0.14
Nodes (14): voice(), _plan(), _question_text(), available(), chat_json(), _http(), _post(), SarvamError (+6 more)

### Community 92 - "TripSpec"
Cohesion: 0.10
Nodes (21): TripSpec, accelMps2, aggressiveness, calmness, departSec, driverAge, emergency, endNodeId (+13 more)

### Community 93 - "triage.py"
Cohesion: 0.17
Nodes (10): ai_layer(), analyze(), clamp_needs(), _kind_from(), merge(), _negated(), _refine(), rules() (+2 more)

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
Cohesion: 0.06
Nodes (28): AlertsPage, body, build, context, createAlertDialog, guarded, kind, minutes (+20 more)

### Community 112 - "area-geometry.test.js"
Cohesion: 0.14
Nodes (13): AreaGeo, assert, bl, blob(), c, left, lines, near() (+5 more)

### Community 113 - "render"
Cohesion: 0.16
Nodes (20): clearJunctionCache(), distPointToSegment(), drawAmenities(), drawBuildings(), drawCirclePreview(), drawRubberBand(), drawWayBase(), findWayAt() (+12 more)

### Community 115 - "places.py"
Cohesion: 0.20
Nodes (13): centroid(), at(), describe(), _load(), meta(), nearest(), _nearest_pt(), _public() (+5 more)

### Community 116 - "days.py"
Cohesion: 0.17
Nodes (10): main(), page(), write(), average(), combine(), finished_days(), main(), mean() (+2 more)

### Community 118 - "command_shell.dart"
Cohesion: 0.10
Nodes (16): build, CommandShell, _CommandShellState, createState, dispose, _EngineChip, _FeedDot, icon (+8 more)

### Community 119 - "vector"
Cohesion: 0.13
Nodes (13): BaseEdge, from, to, weight, bidirectionalDijkstra(), CsrGraph, down, up (+5 more)

### Community 120 - "_Client"
Cohesion: 0.13
Nodes (3): _Client, _finite(), SimRelay

### Community 121 - "ch_preprocess.cpp"
Cohesion: 0.12
Nodes (21): buildGraph(), Clock, dist2d(), elapsedMs(), fallbackSpeedKmh(), fnv1a64(), Graph, edges (+13 more)

### Community 122 - "driver_profile.dart"
Cohesion: 0.12
Nodes (15): ApiClient, api, build, createState, _driver, _editContact, _error, initState (+7 more)

### Community 123 - "testsuite_active"
Cohesion: 0.20
Nodes (11): log(), _pid_alive(), _read_json(), testsuite_active(), testsuite_add_days(), testsuite_launch(), testsuite_list(), testsuite_options() (+3 more)

### Community 124 - "FEAR - Fast Emergency and Action Response"
Cohesion: 0.09
Nodes (21): 1. Starting and stopping FEAR, 2. Other computers: FEAR Command in a browser, 3. Phones: installing the Android apps, 4. Moving FEAR to another server computer, 5. The internet address, 6. When something goes wrong, 7. For developers, Accounts for other admins (+13 more)

### Community 125 - "fear.ps1"
Cohesion: 0.28
Nodes (20): Build-Apps(), Copy-Apks(), Find-Adb(), Find-BasePython(), Get-DownloadPage(), Get-Json(), Get-PublicAddress(), Get-RunningAddresses() (+12 more)

### Community 126 - "String?"
Cohesion: 0.15
Nodes (11): build, _busy, _controller, createState, dispose, _error, _onDetect, open (+3 more)

### Community 127 - "map_import.py"
Cohesion: 0.17
Nodes (7): _approaches(), _num_suffix(), _approach_bearings(), _cycle(), _f(), main(), normalize_signals()

### Community 128 - "testsuite-ui.js"
Cohesion: 0.36
Nodes (16): addDays(), api(), buildPanel(), closePanel(), estimate(), fillCities(), fillRunSelects(), followFrame() (+8 more)

### Community 129 - "netinfo.py"
Cohesion: 0.10
Nodes (13): get_apk(), get_apps(), _path(), _qr_target(), ensure_public(), lan_addresses(), named_tunnel(), public_wanted() (+5 more)

### Community 130 - "sim_engine.cpp"
Cohesion: 0.07
Nodes (30): latLonToXY(), appendJsonString(), base64Encode(), buildRouteJson(), buildVehicleInfoJson(), Clock, encodeWsFrame(), handleCommand() (+22 more)

### Community 135 - "main.py"
Cohesion: 0.07
Nodes (37): ActiveReq, create_session(), driver_login(), employee_login(), employer_login(), employer_register(), EmployerRegisterReq, ensure_sim_engine() (+29 more)

### Community 136 - "computeJunctionData"
Cohesion: 0.16
Nodes (16): buildClusterLegs(), buildJunctionRing(), clearSelection(), clusterCentroid(), computeJunctionData(), findClusterMarkerAt(), findJunctionMarkerAt(), isRingWellFormed() (+8 more)

### Community 144 - "os"
Cohesion: 0.13
Nodes (9): day(), from_standby(), options(), simulate(), demand(), network(), main(), run() (+1 more)

### Community 145 - "analyze.py"
Cohesion: 0.14
Nodes (16): analyze(), bottlenecks(), clock(), get(), load_heat(), main(), MapNames, mean() (+8 more)

### Community 147 - "BinReader"
Cohesion: 0.37
Nodes (4): BinReader, data, pos, loadChGraph()

### Community 149 - "aiosqlite"
Cohesion: 0.21
Nodes (7): get_conn(), init_db(), init_schema_v2(), run_forever(), on_shutdown(), on_startup(), _driver_for_token()

### Community 150 - "markDirty"
Cohesion: 0.29
Nodes (12): cssH(), cssW(), drawGrid(), fitView(), getIconImage(), markDirty(), panByScreen(), resizeCanvas() (+4 more)

### Community 152 - "settings.js"
Cohesion: 0.32
Nodes (11): boolSetting(), Config, CONFIG_DEFAULTS, freshDefaults(), loadConfig(), numberSetting(), rangeSetting(), renderSettingsPanel() (+3 more)

### Community 153 - "map-import.js"
Cohesion: 0.48
Nodes (11): api(), boot(), loadInfo(), loadSession(), poll(), render(), saveSession(), setPaused() (+3 more)

### Community 154 - "tables.md"
Cohesion: 0.18
Nodes (10): comply: 10 EVs, traffic x1.4, How far ahead the simple rules turn lights green: 10 EVs, traffic x1.0, How far ahead the simple rules turn lights green: 10 EVs, traffic x1.4, parts: 10 EVs, traffic x1.4, Traffic x1.0, incident (8 EVs to one place), 20 seeds, Traffic x1.0, one (1 EV), 20 seeds, Traffic x1.0, ten (10 EVs), 20 seeds, Traffic x1.4, incident (8 EVs to one place), 20 seeds (+2 more)

### Community 155 - "navigation.py"
Cohesion: 0.25
Nodes (6): _bearing(), _edges(), _point_back(), steps_for(), latlon(), _strip()

### Community 156 - "run_ch_preprocess"
Cohesion: 0.29
Nodes (5): _ch_log(), ensure_ch_binary(), ensure_ch_query_binary(), run_ch_preprocess(), _run_ch_preprocess_locked()

### Community 157 - "now_iso"
Cohesion: 0.14
Nodes (24): now_iso(), create_session(), ensure_super_admin(), main(), new_id(), now(), user(), remove_user() (+16 more)

### Community 158 - "isYes"
Cohesion: 0.24
Nodes (11): centreLineCrossable(), drawArrowHead(), drawArrowsAlongPath(), drawLaneDecorations(), drawWayDecorations(), isUturnNode(), isYes(), offsetPolyline() (+3 more)

### Community 159 - "Traffic test suite"
Cohesion: 0.22
Nodes (8): From a terminal, From the control room, How it is measured, How long it takes, How the day is made, Running it, Traffic test suite, What comes out

### Community 160 - "Act"
Cohesion: 0.20
Nodes (10): Act, ChangingLane, Crossing, Cruising, Following, GivingWay, MakingWay, NoRoomAhead (+2 more)

### Community 161 - "start_sim_engine"
Cohesion: 0.33
Nodes (4): ensure_sim_engine_binary(), sim_engine_status(), _sim_log(), start_sim_engine()

### Community 167 - ".do_GET"
Cohesion: 0.40
Nodes (3): testsuite_last_failure(), testsuite_log_tail(), testsuite_status_is_current()

### Community 168 - "routetest.js"
Cohesion: 0.36
Nodes (9): ROUTE_FALLBACK_SPEED_KMH, routeBaseNodeId(), routeDividedWayBetween(), routeIsWayEndpointNode(), RouteTest, routeWayContainingInteriorNode(), routeWayEffectiveSpeedMps(), routeWayLegalDirections() (+1 more)

### Community 170 - "TripRecord"
Cohesion: 0.22
Nodes (9): TripRecord, crawlSec, distM, freeFlowSec, lastJunctionStep, moving, redWaitSec, stoppedSec (+1 more)

### Community 172 - "Before"
Cohesion: 0.25
Nodes (8): Before, blinker, headOn, lat, latTarget, overtaking, No vehicle limit, trips per day, several days (session 10), wheelPans()

### Community 173 - "Seen"
Cohesion: 0.25
Nodes (8): Seen, front, lat, oncoming, rear, sameRoad, speed, vi

### Community 174 - "providers.py"
Cohesion: 0.39
Nodes (3): DevOutboxOtpSender, otp_sender(), OtpSender

### Community 175 - "drawJunctionShapes"
Cohesion: 0.29
Nodes (8): drawJunctionShapes(), getJunctionData(), junctionClearance(), nodeHasLodVisibleWay(), shortenPath(), shouldShowIntersections(), wayLayer(), waysAtNodeByLayer()

### Community 176 - "simulation.js"
Cohesion: 0.36
Nodes (6): loop(), boot(), buildLampCheckboxGrid(), renderAmenityAreaReadout(), renderExternalControlPanel(), renderInspector()

### Community 177 - "Type"
Cohesion: 0.29
Nodes (7): Type, Array, Bool, Null, Number, Object, String

### Community 178 - "get_road_map"
Cohesion: 0.33
Nodes (4): _build(), get_road_map(), RoadMap, _parse_engine_state()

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

## Knowledge Gaps
- **1319 isolated node(s):** `voice`, `points`, `steps`, `durationSec`, `totalM` (+1314 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 2096 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **121 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `Area classification — jurisdictions, land-use zones, place search, level-of-detail loading (`front-end/js/areas/areas.js`, `front-end/js/areas/areas-ui.js`)` connect `areas.js` to `editor.js`, `run.py`, `sim-client.js`, `areas-ui.js`?**
  _High betweenness centrality (0.125) - this node is a cross-community bridge._
- **What connects `voice`, `points`, `steps` to the rest of the system?**
  _1319 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `redlights.hpp` be split into smaller, more focused modules?**
  _Cohesion score 0.03670411985018727 - nodes in this community are weakly interconnected._
- **Why does `Phase 5 — Ambulance/firetruck/police emergency incident system` connect `sim-client.js` to `redlights.hpp`, `sim_engine.cpp`, `Vehicle`, `computeJunctionData`, `generate_vehicles.py`, `markDirty`, `main`, `TripSpec`, `RoadGraph`?**
  _High betweenness centrality (0.121) - this node is a cross-community bridge._
- **Should `gov_api.py` be split into smaller, more focused modules?**
  _Cohesion score 0.06843718079673136 - nodes in this community are weakly interconnected._
- **Why does `Vehicle` connect `Vehicle` to `DayRecorder`, `redlights.hpp`, `sim_engine.cpp`, `Act`, `sim-client.js`, `.planJunction`, `ThreadTeam`, `TrafficModel`, `JPath`, `TripRecord`, `Check`, `NcoController`, `road_graph.hpp`, `RoadGraph`?**
  _High betweenness centrality (0.076) - this node is a cross-community bridge._
- **Should `package:flutter/material.dart` be split into smaller, more focused modules?**
  _Cohesion score 0.08262108262108261 - nodes in this community are weakly interconnected._