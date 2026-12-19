# Graph Report - F.E.A.R. System  (2026-12-19)

## Corpus Check
- 152 files · ~290,470 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 73 file(s) not represented in the graph (top: .xml 16, (none) 13, .bat 7)
- WARNING: 73 of 248 files seen (29%) have no supported extractor and are missing from this graph entirely. It may look complete while representing only part of the codebase.

## Summary
- 3896 nodes · 7797 edges · 172 communities (125 shown, 47 thin omitted)
- Extraction: 98% EXTRACTED · 2% INFERRED · 0% AMBIGUOUS · INFERRED: 160 edges (avg confidence: 0.85)
- Token cost: 109,244 input · 0 output

## Graph Freshness
- Built from commit: `f228bfde`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- Map Editor Core
- Area Data Layer
- package:flutter/material.dart
- Signal Group UI
- Live Sim Client
- TrafficModel
- Area Search UI
- Mobile Driver View
- JPath
- serve.py
- Map Data Loading
- main.py
- Vehicle State Fields
- Implementation Docs & Pages
- Signal Control Example
- area-tools.js
- gov_api.py
- sim_engine.cpp
- generate_vehicles.py
- Canvas Rendering
- providers.py
- Sim Relay WebSocket
- ops_pages.dart
- SignalController
- JsonValue
- redlights.hpp
- responder.dart
- road_graph.hpp
- map.dart
- drawJunctionShapes
- project_map.dart
- DayRecorder
- TripSpec
- computeJunctionData
- CH Binary Reader
- location.dart
- navigation.dart
- get
- fear-command.js
- mapexport.py
- driver_home.dart
- Settings Panel
- _no_stale_apps
- StatelessWidget
- Lane Decorations
- Route Test Tool
- sim_engine.cpp
- buildPath
- voice.dart
- map_tab.dart
- Sim Bridge
- public_api.py
- command_state.dart
- login_screen.dart
- login.dart
- Unit
- Rotate Handles
- Tunnel
- osm_to_json.py
- renderSelectionFilters
- Graphify Instructions
- LanDiscoveryResponder
- area-ops.js
- incident_panel.dart
- sos.dart
- registry_page.dart
- tabs.dart
- widgets.dart
- public_state.dart
- live_map_page.dart
- Act
- math
- realtime.dart
- .eagerness
- session.dart
- dependencies
- api.dart
- fear_gov/pubspec.yaml
- fear_public/pubspec.yaml
- State
- theme.dart
- format.dart
- json
- map_import.py
- home.dart
- triage.py
- manifest.json
- responder.py
- ChQueryResult
- ChainEdge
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
- Seen
- LiveHub
- Light
- command_shell.dart
- map-import.js
- JunctionEdge
- ch_preprocess.cpp
- driver_profile.dart
- testsuite_active
- FEAR - Fast Emergency and Action Response
- fear.ps1
- String?
- add_buildings.py
- EndpointRegistry
- downloads.py
- WorkerPool
- vehicles.hpp
- JunctionInfo
- phones_api.py
- markDirty
- DriverProfile
- setup_permanent_link.py
- analyze.py
- places.py
- testsuite-ui.js
- navigation.py
- days.py
- simulation.js
- run_ch_preprocess
- seed_demo.py
- TripRecord
- Traffic test suite
- Type
- start_sim_engine
- _instance_id
- Before
- .do_POST
- .do_GET
- TypeProfile
- _ProjectMapPainter
- EngineView

## God Nodes (most connected - your core abstractions)
1. `Vehicle` - 101 edges
2. `TrafficModel` - 68 edges
3. `get()` - 61 edges
4. `RoadGraph` - 47 edges
5. `now_iso()` - 45 edges
6. `audit()` - 44 edges
7. `main()` - 34 edges
8. `handleCommand()` - 33 edges
9. `renderInspector()` - 29 edges
10. `JsonValue` - 28 edges

## Surprising Connections (you probably didn't know these)
- `graphify Knowledge Graph Usage Rules` --conceptually_related_to--> `graphify skill trigger (/graphify)`  [INFERRED]
  CLAUDE.md → .claude/CLAUDE.md
- `buildStateJson()` --calls--> `computeLampColor()`  [INFERRED]
  traffic light revamped/backend/sim/sim_engine.cpp → traffic light revamped/backend/sim/redlights.hpp
- `buildVehicleInfoJson()` --calls--> `makeDriver()`  [INFERRED]
  traffic light revamped/backend/sim/sim_engine.cpp → traffic light revamped/backend/sim/vehicles.hpp
- `dispatchVehicleToIncident()` --calls--> `resolveRoute()`  [INFERRED]
  traffic light revamped/backend/sim/sim_engine.cpp → traffic light revamped/backend/sim/vehicles.hpp
- `handleCommand()` --calls--> `buildPath()`  [INFERRED]
  traffic light revamped/backend/sim/sim_engine.cpp → traffic light revamped/backend/sim/road_graph.hpp

## Import Cycles
- 2-file cycle: `traffic light revamped/backend/fear_backend/ai_dispatch.py -> traffic light revamped/backend/fear_backend/incidents.py -> traffic light revamped/backend/fear_backend/ai_dispatch.py`
- 2-file cycle: `traffic light revamped/backend/fear_backend/incidents.py -> traffic light revamped/backend/fear_backend/triage.py -> traffic light revamped/backend/fear_backend/incidents.py`
- 3-file cycle: `traffic light revamped/backend/fear_backend/ai_dispatch.py -> traffic light revamped/backend/fear_backend/triage.py -> traffic light revamped/backend/fear_backend/incidents.py -> traffic light revamped/backend/fear_backend/ai_dispatch.py`

## Hyperedges (group relationships)
- **Area classification feature set** — traffic_light_revamped_implementation_status_jurisdiction_hierarchy, traffic_light_revamped_implementation_status_land_use_zones, traffic_light_revamped_implementation_status_fuzzy_place_search, traffic_light_revamped_implementation_status_lod_area_loading, traffic_light_revamped_implementation_status_policing_station_assignment [EXTRACTED 1.00]
- **Emergency vehicle signal preemption flow** — traffic_light_revamped_implementation_status_emergency_flag, traffic_light_revamped_implementation_status_emergency_preemption, traffic_light_revamped_implementation_status_redlightcontroller_reportemergency, traffic_light_revamped_implementation_status_density_mode, traffic_light_revamped_implementation_status_emergency_only_mode, traffic_light_revamped_implementation_status_junction_conflict_compatibility [EXTRACTED 1.00]
- **Incident create/dispatch/recall lifecycle** — traffic_light_revamped_implementation_status_incident_preset_ui, traffic_light_revamped_implementation_status_dispatch_incident_command, traffic_light_revamped_implementation_status_cancel_emergency_command, traffic_light_revamped_implementation_status_emergency_depots, traffic_light_revamped_front_end_simulation_incidents_section [INFERRED 0.85]

## Communities (172 total, 47 thin omitted)

### Community 0 - "Map Editor Core"
Cohesion: 0.06
Nodes (77): addAmenityAt(), addNodeAt(), addRoadVertex(), AMENITY_DEFAULT_VEHICLE_TYPE, boot(), cancelBuildingDrawing(), cancelRoadDrawing(), cleanupOrphanNodes() (+69 more)

### Community 1 - "Area Data Layer"
Cohesion: 0.06
Nodes (62): areaBBox(), AreaCache, areaCentroid(), areaContains(), areaDisplayName(), areaEditable(), AreaFocus, AreaIndex (+54 more)

### Community 2 - "package:flutter/material.dart"
Cohesion: 0.08
Nodes (18): build, CommandLogo, createState, FearCommandApp, _FearCommandAppState, initState, main, session (+10 more)

### Community 3 - "Signal Group UI"
Cohesion: 0.07
Nodes (58): addRedlight(), applyOverrideSnapshot(), approachableWaysSorted(), buildRedlightSegments(), connectedWaysSorted(), convertToPairedScheme(), convertToPhaseScheme(), createRedlightGroup() (+50 more)

### Community 4 - "Live Sim Client"
Cohesion: 0.08
Nodes (47): EMERGENCY_VEHICLE_TYPES, fmtSec(), INCIDENT_CATALOG, initLiveSimUI(), LIVE_SIM_ACTS, LIVE_SIM_DEPOT_ICON, LIVE_SIM_INFO_FIELDS, LIVE_SIM_STYLE (+39 more)

### Community 5 - "TrafficModel"
Cohesion: 0.06
Nodes (22): TrafficModel, active_, Check, abreast, multiLane, overlaps, inJct_, laneChanges (+14 more)

### Community 6 - "Area Search UI"
Cohesion: 0.09
Nodes (47): addRingToPath(), areaLayerVisible(), areaVisible(), boundedLevenshtein(), childAreasOf(), clearSearchHighlight(), closeSearchResults(), drawAreaLabels() (+39 more)

### Community 7 - "Mobile Driver View"
Cohesion: 0.09
Nodes (47): FearMobile, initMobile(), Mobile, MOBILE_EMERGENCY_ICON, MOBILE_EMERGENCY_LABEL, MOBILE_NEAREST_KINDS, mobileBearing(), mobileBuildUI() (+39 more)

### Community 8 - "JPath"
Cohesion: 0.09
Nodes (22): JPath, len, N, s, x, y, Overlap, a0 (+14 more)

### Community 9 - "serve.py"
Cohesion: 0.19
Nodes (8): fear_backend_already_running(), _fear_log(), lan_ipv4(), main(), Server, start_fear_backend(), stop_fear_backend(), stop_sim_engine()

### Community 10 - "Map Data Loading"
Cohesion: 0.06
Nodes (23): AMENITY_TYPES, backfillRoadDefaults(), BUILDING_STYLE_DEFAULT, BUILDING_TYPES, canvas, ctx, DEFAULT_AMENITY_ICONS, findBuildingAt() (+15 more)

### Community 11 - "main.py"
Cohesion: 0.04
Nodes (45): can_view_traffic(), visible_categories(), get_conn(), init_db(), detect_lan_ipv4(), _score_candidate(), driver_state(), visible_units() (+37 more)

### Community 12 - "Vehicle State Fields"
Cohesion: 0.03
Nodes (68): Vehicle, accel, act, active, admitted, aMax, arrivalAtStopLineTime, autoDotOn (+60 more)

### Community 13 - "Implementation Docs & Pages"
Cohesion: 0.08
Nodes (33): Editor Add tools menu (roads, signals, buildings, amenities), Editor Area Classification + Load By Area sections, Traffic Map Editor Page, Recalculate CH button, Traffic Map Landing Page, Emergency Control section (#incidentsSection), Live Vehicle Simulation controls (#liveSimSection), Phone map mode bootstrap (FEAR_MOBILE token) (+25 more)

### Community 14 - "Signal Control Example"
Cohesion: 0.30
Nodes (11): bodySaysOk(), describeStep(), extractField(), httpPost(), jsonEscape(), Lamp, movement, wayId (+3 more)

### Community 15 - "area-tools.js"
Cohesion: 0.15
Nodes (34): apply(), AreaDrawChoice, beginDrag(), beginMove(), blockShape(), cancel(), choice(), describe() (+26 more)

### Community 16 - "gov_api.py"
Cohesion: 0.06
Nodes (94): audit(), can_control_signals(), can_dispatch(), can_handle_incident(), can_manage_alerts(), can_verify_citizen_vehicles(), dispatch_categories(), visible_incident_kinds() (+86 more)

### Community 17 - "sim_engine.cpp"
Cohesion: 0.07
Nodes (43): SignalMode, Default, Density, EmergencyOnly, signalModeFromString(), signalModeToString(), appendJsonString(), base64Encode() (+35 more)

### Community 18 - "generate_vehicles.py"
Cohesion: 0.07
Nodes (30): build_directed_edges(), City, day_fraction(), departures_per_minute(), drawn_areas(), estimate_duration(), expected_on_road(), find_city() (+22 more)

### Community 19 - "Canvas Rendering"
Cohesion: 0.14
Nodes (23): clearJunctionCache(), distPointToSegment(), drawAmenities(), drawBuildings(), drawCirclePreview(), drawRubberBand(), drawWayBase(), findWayAt() (+15 more)

### Community 20 - "providers.py"
Cohesion: 0.39
Nodes (3): DevOutboxOtpSender, otp_sender(), OtpSender

### Community 22 - "Sim Relay WebSocket"
Cohesion: 0.13
Nodes (3): _Client, _finite(), SimRelay

### Community 23 - "ops_pages.dart"
Cohesion: 0.10
Nodes (19): AnalyticsPage, _AnalyticsPageState, _bar, build, _category, createState, _d, _days (+11 more)

### Community 24 - "SignalController"
Cohesion: 0.18
Nodes (4): _main(), _parse_lamp_arg(), SignalControlError, SignalController

### Community 25 - "JsonValue"
Cohesion: 0.21
Nodes (9): JsonParser, i, n, JsonValue, arrVal, boolVal, numVal, objVal (+1 more)

### Community 26 - "redlights.hpp"
Cohesion: 0.04
Nodes (63): autoVehicleWeight(), AutoWeightBoard, total_, computeLampColor(), EmergencyReport, arrDirX, arrDirY, clearUntilSimClock (+55 more)

### Community 27 - "responder.dart"
Cohesion: 0.04
Nodes (50): _ampSub, api, _apply, askReportMode, at, build, _close, _closing (+42 more)

### Community 28 - "road_graph.hpp"
Cohesion: 0.18
Nodes (16): chReadFile(), parseSignal(), buildLaneGeometry(), buildRoadGraph(), classifyMovement(), dist2d(), fallbackSpeedKmh(), highwayPriorityRank() (+8 more)

### Community 29 - "map.dart"
Cohesion: 0.04
Nodes (46): animate, _arrow, build, _c, category, child, children, color (+38 more)

### Community 30 - "drawJunctionShapes"
Cohesion: 0.29
Nodes (8): drawJunctionShapes(), getJunctionData(), junctionClearance(), nodeHasLodVisibleWay(), shortenPath(), shouldShowIntersections(), wayLayer(), waysAtNodeByLayer()

### Community 31 - "project_map.dart"
Cohesion: 0.02
Nodes (89): amenities, _amenityIcons, _apply, areas, _available, baseJunctions, baseRoads, _baseUrl (+81 more)

### Community 32 - "DayRecorder"
Cohesion: 0.11
Nodes (14): DayRecorder, BIN_SEC, bins_, CRAWL_MPS, dir_, edgeWay_, jctFlow_, jctHeat_ (+6 more)

### Community 33 - "TripSpec"
Cohesion: 0.09
Nodes (21): TripSpec, accelMps2, aggressiveness, calmness, departSec, driverAge, emergency, endNodeId (+13 more)

### Community 34 - "computeJunctionData"
Cohesion: 0.16
Nodes (16): buildClusterLegs(), buildJunctionRing(), clearSelection(), clusterCentroid(), computeJunctionData(), findClusterMarkerAt(), findJunctionMarkerAt(), isRingWellFormed() (+8 more)

### Community 35 - "CH Binary Reader"
Cohesion: 0.37
Nodes (4): BinReader, data, pos, loadChGraph()

### Community 36 - "location.dart"
Cohesion: 0.05
Nodes (39): accuracyM, at, backgroundText, backgroundTitle, blocked, demo, _demoHeading, demoMode (+31 more)

### Community 37 - "navigation.dart"
Cohesion: 0.05
Nodes (37): active, after, alongM, arrived, build, color, _cum, dispose (+29 more)

### Community 38 - "get"
Cohesion: 0.05
Nodes (47): acknowledge(), ai_configure(), ai_status(), AiSettingsReq, _availability(), _can_configure(), _choose(), _consider() (+39 more)

### Community 39 - "fear-command.js"
Cohesion: 0.15
Nodes (42): act(), afterSignIn(), aiBarHtml(), aiLineHtml(), api(), applyModeVisibility(), bindDetail(), bindMode() (+34 more)

### Community 40 - "mapexport.py"
Cohesion: 0.12
Nodes (21): _build(), _ensure(), _flat(), _gz(), gzipped(), gzipped_tile(), _hull(), _r() (+13 more)

### Community 41 - "driver_home.dart"
Cohesion: 0.04
Nodes (44): _alertNewTask, api, build, _busy, _camCenter, createState, _demoControls, _demoMenu (+36 more)

### Community 42 - "Settings Panel"
Cohesion: 0.32
Nodes (11): boolSetting(), Config, CONFIG_DEFAULTS, freshDefaults(), loadConfig(), numberSetting(), rangeSetting(), renderSettingsPanel() (+3 more)

### Community 44 - "StatelessWidget"
Cohesion: 0.07
Nodes (27): FearMap, IncidentMarkerIcon, _MapControls, MeMarkerIcon, PreemptedSignalIcon, VehicleMarkerIcon, NavBanner, NavBottomBar (+19 more)

### Community 45 - "Lane Decorations"
Cohesion: 0.24
Nodes (11): centreLineCrossable(), drawArrowHead(), drawArrowsAlongPath(), drawLaneDecorations(), drawWayDecorations(), isUturnNode(), isYes(), offsetPolyline() (+3 more)

### Community 46 - "Route Test Tool"
Cohesion: 0.36
Nodes (9): ROUTE_FALLBACK_SPEED_KMH, routeBaseNodeId(), routeDividedWayBetween(), routeIsWayEndpointNode(), RouteTest, routeWayContainingInteriorNode(), routeWayEffectiveSpeedMps(), routeWayLegalDirections() (+1 more)

### Community 47 - "sim_engine.cpp"
Cohesion: 0.05
Nodes (43): chFindEdge(), ChGraph, down, id, indexOf, n, rank, up (+35 more)

### Community 48 - "buildPath"
Cohesion: 0.20
Nodes (7): buildPath(), chainPose(), Pose, hx, hy, x, y

### Community 49 - "voice.dart"
Cohesion: 0.06
Nodes (30): _ampSub, build, createState, describeByVoice, dispose, _error, initState, kind (+22 more)

### Community 50 - "map_tab.dart"
Cohesion: 0.03
Nodes (64): _arriveTimer, build, _center, _centeredOnce, _choose, _closePlanner, context, createState (+56 more)

### Community 52 - "public_api.py"
Cohesion: 0.07
Nodes (59): now_iso(), active_alerts(), create(), anonymize_citizen(), _can_review(), _check_password(), citizen_password_login(), citizen_phone_change_request() (+51 more)

### Community 53 - "command_state.dart"
Cohesion: 0.06
Nodes (31): ai, alerts, api, can, corridors, dispatchCategories, dispose, engine (+23 more)

### Community 54 - "login_screen.dart"
Cohesion: 0.08
Nodes (17): defaultPort, locate, normalize, probe, publicServer, ServerLocator, webOrigin, build (+9 more)

### Community 55 - "login.dart"
Cohesion: 0.10
Nodes (18): build, _busy, callEmergency, _code, createState, _devMode, dispose, _error (+10 more)

### Community 57 - "Rotate Handles"
Cohesion: 0.29
Nodes (7): clusterRotateHandleWorld(), drawClusterRotateHandle(), drawRotateHandle(), drawRotateHandleAt(), wayEvaluationPoints(), wayPoints(), wayRotateHandleWorld()

### Community 59 - "osm_to_json.py"
Cohesion: 0.10
Nodes (17): main(), import_osm(), apply_lane_policy(), extract_buildings_and_amenities(), main(), parse_osm(), path_length(), project() (+9 more)

### Community 60 - "renderSelectionFilters"
Cohesion: 0.60
Nodes (5): applySelectionFilters(), el(), isItemSelectable(), renderSelectionFilters(), createFilterRow()

### Community 63 - "area-ops.js"
Cohesion: 0.17
Nodes (22): alongRing(), areaGroundChanged(), carveFromLayer(), claimGround(), DEFAULT_AREAS, followBorders(), joinsOnOverlap(), layerAreas() (+14 more)

### Community 64 - "incident_panel.dart"
Cohesion: 0.05
Nodes (42): _ack, _addNote, AiCard, askReason, _askReason, _askText, build, _callerContact (+34 more)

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

### Community 71 - "Act"
Cohesion: 0.20
Nodes (10): Act, ChangingLane, Crossing, Cruising, Following, GivingWay, MakingWay, NoRoomAhead (+2 more)

### Community 72 - "math"
Cohesion: 0.16
Nodes (15): bearing_deg(), distance_m(), nearest_on_polyline(), _origin(), polyline_length_m(), to_latlon(), to_xy(), trim_polyline_ahead() (+7 more)

### Community 73 - "realtime.dart"
Cohesion: 0.07
Nodes (21): app, _backoff, baseUrl, _ch, _closed, _connect, dispose, _failedTries (+13 more)

### Community 74 - ".eagerness"
Cohesion: 0.18
Nodes (6): isNarrow(), Idm, a, b, s0, T

### Community 75 - "session.dart"
Cohesion: 0.07
Nodes (24): api, app, baseUrl, connect, connected, connectError, enrollFromQr, forgetServer (+16 more)

### Community 76 - "dependencies"
Cohesion: 0.08
Nodes (24): dependencies, flutter, flutter_map, flutter_tts, geolocator, http, latlong2, mobile_scanner (+16 more)

### Community 77 - "api.dart"
Cohesion: 0.07
Nodes (20): baseUrl, delete, _detail, _headers, message, patch, post, postBytes (+12 more)

### Community 78 - "fear_gov/pubspec.yaml"
Cohesion: 0.10
Nodes (20): dependencies, cupertino_icons, fear_core, flutter, qr_flutter, url_launcher, description, dev_dependencies (+12 more)

### Community 79 - "fear_public/pubspec.yaml"
Cohesion: 0.09
Nodes (22): dependencies, audioplayers, cupertino_icons, fear_core, flutter, record, shared_preferences, url_launcher (+14 more)

### Community 80 - "State"
Cohesion: 0.07
Nodes (38): Pulse, _PulseState, SmoothHeading, _SmoothHeadingState, QrScanScreen, _QrScanScreenState, AuditPage, _AuditPageState (+30 more)

### Community 81 - "theme.dart"
Cohesion: 0.12
Nodes (14): brand, categories, category, demo, FearColors, FearIcons, fearTheme, incident (+6 more)

### Community 83 - "format.dart"
Cohesion: 0.14
Nodes (13): d, fmtAgo, fmtClock, fmtDistance, fmtDuration, m, parseTime, s (+5 more)

### Community 84 - "json"
Cohesion: 0.10
Nodes (23): ask(), build_route_index(), clock(), compress(), day_folder(), EngineRun, ensure_engine(), extend_run() (+15 more)

### Community 85 - "map_import.py"
Cohesion: 0.18
Nodes (7): _approaches(), _num_suffix(), _approach_bearings(), _cycle(), _f(), main(), normalize_signals()

### Community 86 - "home.dart"
Cohesion: 0.14
Nodes (10): _askTrafficConsent, build, createState, dispose, initState, PublicHome, _PublicHomeState, session (+2 more)

### Community 88 - "triage.py"
Cohesion: 0.13
Nodes (14): _triage_of(), sos_details(), _triage_new(), voice(), analyze(), clamp_needs(), _kind_from(), merge() (+6 more)

### Community 89 - "manifest.json"
Cohesion: 0.18
Nodes (10): background_color, description, display, icons, name, orientation, prefer_related_applications, short_name (+2 more)

### Community 90 - "responder.py"
Cohesion: 0.07
Nodes (39): ApiException, _plan(), _covered(), _advance(), answer(), _caller_text(), _conversation_text(), _description() (+31 more)

### Community 92 - "ChQueryResult"
Cohesion: 0.22
Nodes (9): ChQueryResult, distanceSec, exploredBackward, exploredBackwardSegments, exploredForward, exploredForwardSegments, found, path (+1 more)

### Community 93 - "ChainEdge"
Cohesion: 0.09
Nodes (22): ChainEdge, carriagewayCenterOffsetM, crossable, dirX, dirY, endSpeedMps, freeFlowSpeedMps, from (+14 more)

### Community 94 - "FEAR apps"
Cohesion: 0.08
Nodes (24): Adding an area to the map (super admin), AI dispatch agent (`fear_backend/ai_dispatch.py`), AI responder (voice SOS and reports), Connecting phones, FEAR apps, Map gestures, Me (both apps), More admins on other desktops (+16 more)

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

### Community 113 - "Seen"
Cohesion: 0.22
Nodes (8): Seen, front, lat, oncoming, rear, sameRoad, speed, vi

### Community 116 - "Light"
Cohesion: 0.40
Nodes (5): Light, Green, None, Red, Yellow

### Community 118 - "command_shell.dart"
Cohesion: 0.10
Nodes (16): build, CommandShell, _CommandShellState, createState, dispose, _EngineChip, _FeedDot, icon (+8 more)

### Community 119 - "map-import.js"
Cohesion: 0.48
Nodes (11): api(), boot(), loadInfo(), loadSession(), poll(), render(), saveSession(), setPaused() (+3 more)

### Community 120 - "JunctionEdge"
Cohesion: 0.12
Nodes (17): JunctionEdge, arrDirX, arrDirY, depDirX, depDirY, from, fromWayId, inEdge (+9 more)

### Community 121 - "ch_preprocess.cpp"
Cohesion: 0.05
Nodes (45): BaseEdge, from, to, weight, bidirectionalDijkstra(), buildGraph(), ContractionHierarchy, active (+37 more)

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
Cohesion: 0.17
Nodes (9): build, _busy, _controller, createState, dispose, _error, _onDetect, open (+1 more)

### Community 127 - "add_buildings.py"
Cohesion: 0.23
Nodes (5): build_major_road_grid(), classify_building_type(), nearest_major_road(), polygon_area_centroid(), retag_yes_buildings()

### Community 129 - "downloads.py"
Cohesion: 0.23
Nodes (4): get_apk(), get_apps(), _path(), _qr_target()

### Community 130 - "WorkerPool"
Cohesion: 0.07
Nodes (23): ThreadTeam, busy_, CHUNK, cv_, doneCv_, fn_, generation_, m_ (+15 more)

### Community 131 - "vehicles.hpp"
Cohesion: 0.08
Nodes (41): latLonToXY(), parseRedlightGroups(), RoadGraph, chainEdgeLiveSpeed, chainEdges, indexOf, junctionEdges, junctionIndexByGroupId (+33 more)

### Community 132 - "JunctionInfo"
Cohesion: 0.17
Nodes (11): JunctionInfo, approachSpeedMps, densityPending, densityPendingSince, densitySince, densityWay, edgeIndices, joinGroupId (+3 more)

### Community 135 - "phones_api.py"
Cohesion: 0.06
Nodes (57): can_enroll_phones(), can_manage_network(), org_subtree(), bearer(), create_session(), current_citizen(), current_gov_user(), load_gov_user() (+49 more)

### Community 136 - "markDirty"
Cohesion: 0.29
Nodes (12): cssH(), cssW(), drawGrid(), fitView(), getIconImage(), markDirty(), panByScreen(), resizeCanvas() (+4 more)

### Community 139 - "DriverProfile"
Cohesion: 0.25
Nodes (8): DriverProfile, aggressiveness, calmness, laneBias, reactionSec, speedFactor, visionHalfAngle, visionRangeM

### Community 145 - "analyze.py"
Cohesion: 0.14
Nodes (16): analyze(), bottlenecks(), clock(), get(), load_heat(), main(), MapNames, mean() (+8 more)

### Community 146 - "places.py"
Cohesion: 0.20
Nodes (13): centroid(), at(), describe(), _load(), meta(), nearest(), _nearest_pt(), _public() (+5 more)

### Community 147 - "testsuite-ui.js"
Cohesion: 0.36
Nodes (16): addDays(), api(), buildPanel(), closePanel(), estimate(), fillCities(), fillRunSelects(), followFrame() (+8 more)

### Community 148 - "navigation.py"
Cohesion: 0.29
Nodes (5): _bearing(), _edges(), _point_back(), steps_for(), _strip()

### Community 149 - "days.py"
Cohesion: 0.17
Nodes (10): main(), page(), write(), average(), combine(), finished_days(), main(), mean() (+2 more)

### Community 152 - "simulation.js"
Cohesion: 0.36
Nodes (6): loop(), boot(), buildLampCheckboxGrid(), renderAmenityAreaReadout(), renderExternalControlPanel(), renderInspector()

### Community 156 - "run_ch_preprocess"
Cohesion: 0.29
Nodes (5): _ch_log(), ensure_ch_binary(), ensure_ch_query_binary(), run_ch_preprocess(), _run_ch_preprocess_locked()

### Community 157 - "seed_demo.py"
Cohesion: 0.57
Nodes (4): main(), new_id(), now(), user()

### Community 158 - "TripRecord"
Cohesion: 0.22
Nodes (9): TripRecord, crawlSec, distM, freeFlowSec, lastJunctionStep, moving, redWaitSec, stoppedSec (+1 more)

### Community 159 - "Traffic test suite"
Cohesion: 0.22
Nodes (8): From a terminal, From the control room, How it is measured, How long it takes, How the day is made, Running it, Traffic test suite, What comes out

### Community 160 - "Type"
Cohesion: 0.29
Nodes (7): Type, Array, Bool, Null, Number, Object, String

### Community 161 - "start_sim_engine"
Cohesion: 0.33
Nodes (4): ensure_sim_engine_binary(), sim_engine_status(), _sim_log(), start_sim_engine()

### Community 163 - "Before"
Cohesion: 0.33
Nodes (6): Before, blinker, headOn, lat, latTarget, overtaking

### Community 167 - ".do_GET"
Cohesion: 0.40
Nodes (3): testsuite_last_failure(), testsuite_log_tail(), testsuite_status_is_current()

### Community 168 - "TypeProfile"
Cohesion: 0.40
Nodes (5): TypeProfile, aMax, bComfort, headwayT, minGap

## Knowledge Gaps
- **1295 isolated node(s):** `Null`, `Bool`, `Number`, `String`, `Array` (+1290 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 1925 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **47 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `Vehicle` connect `Vehicle State Fields` to `DayRecorder`, `TripSpec`, `vehicles.hpp`, `TrafficModel`, `Act`, `JPath`, `.eagerness`, `DriverProfile`, `buildPath`, `sim_engine.cpp`, `TripRecord`?**
  _High betweenness centrality (0.048) - this node is a cross-community bridge._
- **What connects `Null`, `Bool`, `Number` to the rest of the system?**
  _1295 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `Map Editor Core` be split into smaller, more focused modules?**
  _Cohesion score 0.06060606060606061 - nodes in this community are weakly interconnected._
- **Why does `WsClient` connect `sim_engine.cpp` to `main.py`, `sim_engine.cpp`?**
  _High betweenness centrality (0.029) - this node is a cross-community bridge._
- **Should `Area Data Layer` be split into smaller, more focused modules?**
  _Cohesion score 0.060764587525150904 - nodes in this community are weakly interconnected._
- **Why does `TrafficModel` connect `TrafficModel` to `WorkerPool`, `vehicles.hpp`, `Before`, `JPath`, `.eagerness`, `Vehicle State Fields`, `sim_engine.cpp`, `buildPath`, `Seen`?**
  _High betweenness centrality (0.028) - this node is a cross-community bridge._
- **Should `package:flutter/material.dart` be split into smaller, more focused modules?**
  _Cohesion score 0.08262108262108261 - nodes in this community are weakly interconnected._