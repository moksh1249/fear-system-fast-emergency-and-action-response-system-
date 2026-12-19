# Graph Report - F.E.A.R. System  (2026-12-19)

## Corpus Check
- 151 files · ~283,601 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 73 file(s) not represented in the graph (top: .xml 16, (none) 13, .bat 7)
- WARNING: 73 of 247 files seen (30%) have no supported extractor and are missing from this graph entirely. It may look complete while representing only part of the codebase.

## Summary
- 3828 nodes · 7618 edges · 162 communities (124 shown, 38 thin omitted)
- Extraction: 98% EXTRACTED · 2% INFERRED · 0% AMBIGUOUS · INFERRED: 153 edges (avg confidence: 0.85)
- Token cost: 109,244 input · 0 output

## Graph Freshness
- Built from commit: `ca177051`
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
- Dev Server Orchestration
- Map Data Loading
- json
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
- access.py
- SignalController
- JsonValue
- redlights.hpp
- responder.dart
- RoadGraph
- map.dart
- Way Drawing & Hit-Test
- project_map.dart
- DayRecorder
- TripSpec
- computeJunctionData
- CH Binary Reader
- location.dart
- navigation.dart
- public_api.py
- fear-command.js
- mapexport.py
- driver_home.dart
- Settings Panel
- main.py
- StatelessWidget
- Lane Decorations
- Route Test Tool
- ch_query.cpp
- buildPath
- voice.dart
- map_tab.dart
- Sim Bridge
- profile_api.py
- command_state.dart
- server.dart
- login.dart
- LiveHub
- Rotate Handles
- Tunnel
- osm_to_json.py
- renderSelectionFilters
- Graphify Instructions
- netinfo.py
- area-ops.js
- incident_panel.dart
- sos.dart
- registry_page.dart
- tabs.dart
- widgets.dart
- public_state.dart
- live_map_page.dart
- Act
- ai_dispatch.py
- realtime.dart
- sarvam.py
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
- triage.py
- manifest.json
- responder.py
- ChGraph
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
- .__init__
- .admit
- command_shell.dart
- map-import.js
- JunctionEdge
- ch_preprocess.cpp
- driver_profile.dart
- _extract
- FEAR - Fast Emergency and Action Response
- fear.ps1
- String?
- _SearchSheet
- EndpointRegistry
- downloads.py
- WorkerPool
- vehicles.hpp
- ContractionHierarchy
- now_iso
- EmergencyReport
- DriverProfile
- setup_permanent_link.py
- analyze.py
- math
- testsuite-ui.js
- shorten_and_group_junctions
- heatmap.py
- PreemptStatus
- TripRecord
- Traffic test suite
- Type
- Check
- buildStateJson

## God Nodes (most connected - your core abstractions)
1. `Vehicle` - 100 edges
2. `TrafficModel` - 62 edges
3. `get()` - 61 edges
4. `RoadGraph` - 47 edges
5. `now_iso()` - 45 edges
6. `audit()` - 44 edges
7. `main()` - 34 edges
8. `handleCommand()` - 33 edges
9. `renderInspector()` - 29 edges
10. `scheduleAutosave()` - 28 edges

## Surprising Connections (you probably didn't know these)
- `graphify Knowledge Graph Usage Rules` --conceptually_related_to--> `graphify skill trigger (/graphify)`  [INFERRED]
  CLAUDE.md → .claude/CLAUDE.md
- `describe()` --indirect_call--> `areaDisplayName()`  [INFERRED]
  traffic light revamped/front-end/area-tools.js → traffic light revamped/front-end/areas.js
- `apply()` --indirect_call--> `areaDisplayName()`  [INFERRED]
  traffic light revamped/front-end/area-tools.js → traffic light revamped/front-end/areas.js
- `init()` --indirect_call--> `redo()`  [INFERRED]
  traffic light revamped/front-end/area-tools.js → traffic light revamped/front-end/editor.js
- `init()` --indirect_call--> `undo()`  [INFERRED]
  traffic light revamped/front-end/area-tools.js → traffic light revamped/front-end/editor.js

## Import Cycles
- 2-file cycle: `traffic light revamped/backend/fear_backend/incidents.py -> traffic light revamped/backend/fear_backend/triage.py -> traffic light revamped/backend/fear_backend/incidents.py`
- 2-file cycle: `traffic light revamped/backend/fear_backend/ai_dispatch.py -> traffic light revamped/backend/fear_backend/incidents.py -> traffic light revamped/backend/fear_backend/ai_dispatch.py`
- 3-file cycle: `traffic light revamped/backend/fear_backend/ai_dispatch.py -> traffic light revamped/backend/fear_backend/triage.py -> traffic light revamped/backend/fear_backend/incidents.py -> traffic light revamped/backend/fear_backend/ai_dispatch.py`

## Hyperedges (group relationships)
- **Area classification feature set** — traffic_light_revamped_implementation_status_jurisdiction_hierarchy, traffic_light_revamped_implementation_status_land_use_zones, traffic_light_revamped_implementation_status_fuzzy_place_search, traffic_light_revamped_implementation_status_lod_area_loading, traffic_light_revamped_implementation_status_policing_station_assignment [EXTRACTED 1.00]
- **Emergency vehicle signal preemption flow** — traffic_light_revamped_implementation_status_emergency_flag, traffic_light_revamped_implementation_status_emergency_preemption, traffic_light_revamped_implementation_status_redlightcontroller_reportemergency, traffic_light_revamped_implementation_status_density_mode, traffic_light_revamped_implementation_status_emergency_only_mode, traffic_light_revamped_implementation_status_junction_conflict_compatibility [EXTRACTED 1.00]
- **Incident create/dispatch/recall lifecycle** — traffic_light_revamped_implementation_status_incident_preset_ui, traffic_light_revamped_implementation_status_dispatch_incident_command, traffic_light_revamped_implementation_status_cancel_emergency_command, traffic_light_revamped_implementation_status_emergency_depots, traffic_light_revamped_front_end_simulation_incidents_section [INFERRED 0.85]

## Communities (162 total, 38 thin omitted)

### Community 0 - "Map Editor Core"
Cohesion: 0.05
Nodes (83): addAmenityAt(), addNodeAt(), addRoadVertex(), AMENITY_DEFAULT_VEHICLE_TYPE, boot(), cancelBuildingDrawing(), cancelRoadDrawing(), cleanupOrphanNodes() (+75 more)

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
Cohesion: 0.08
Nodes (22): isNarrow(), TrafficModel, Idm, a, b, s0, T, inJct_ (+14 more)

### Community 6 - "Area Search UI"
Cohesion: 0.09
Nodes (47): addRingToPath(), areaLayerVisible(), areaVisible(), boundedLevenshtein(), childAreasOf(), clearSearchHighlight(), closeSearchResults(), drawAreaLabels() (+39 more)

### Community 7 - "Mobile Driver View"
Cohesion: 0.09
Nodes (47): FearMobile, initMobile(), Mobile, MOBILE_EMERGENCY_ICON, MOBILE_EMERGENCY_LABEL, MOBILE_NEAREST_KINDS, mobileBearing(), mobileBuildUI() (+39 more)

### Community 8 - "JPath"
Cohesion: 0.09
Nodes (22): JPath, len, N, s, x, y, Overlap, a0 (+14 more)

### Community 9 - "Dev Server Orchestration"
Cohesion: 0.07
Nodes (29): log(), _ch_log(), ensure_ch_binary(), ensure_ch_query_binary(), ensure_sim_engine_binary(), fear_backend_already_running(), _fear_log(), Handler (+21 more)

### Community 10 - "Map Data Loading"
Cohesion: 0.06
Nodes (28): AMENITY_TYPES, backfillRoadDefaults(), BUILDING_STYLE_DEFAULT, BUILDING_TYPES, canvas, ctx, DEFAULT_AMENITY_ICONS, findBuildingAt() (+20 more)

### Community 11 - "json"
Cohesion: 0.08
Nodes (18): can_view_traffic(), bearer(), current_citizen(), current_gov_user(), subject_for_token(), driver_state(), _parse_engine_state(), traffic_view() (+10 more)

### Community 12 - "Vehicle State Fields"
Cohesion: 0.03
Nodes (68): Vehicle, accel, act, active, admitted, aMax, arrivalAtStopLineTime, autoDotOn (+60 more)

### Community 13 - "Implementation Docs & Pages"
Cohesion: 0.08
Nodes (33): Editor Add tools menu (roads, signals, buildings, amenities), Editor Area Classification + Load By Area sections, Traffic Map Editor Page, Recalculate CH button, Traffic Map Landing Page, Emergency Control section (#incidentsSection), Live Vehicle Simulation controls (#liveSimSection), Phone map mode bootstrap (FEAR_MOBILE token) (+25 more)

### Community 14 - "Signal Control Example"
Cohesion: 0.25
Nodes (11): bodySaysOk(), describeStep(), extractField(), httpPost(), jsonEscape(), Lamp, movement, wayId (+3 more)

### Community 15 - "area-tools.js"
Cohesion: 0.15
Nodes (34): apply(), AreaDrawChoice, beginDrag(), beginMove(), blockShape(), cancel(), choice(), describe() (+26 more)

### Community 16 - "gov_api.py"
Cohesion: 0.07
Nodes (71): audit(), can_control_signals(), can_manage_alerts(), require_roles(), _active_assignment(), ActiveReq, AlertReq, analytics() (+63 more)

### Community 17 - "sim_engine.cpp"
Cohesion: 0.09
Nodes (27): appendJsonString(), base64Encode(), buildRouteJson(), buildVehicleInfoJson(), Clock, dispatchVehicleToIncident(), encodeWsFrame(), handleCommand() (+19 more)

### Community 18 - "generate_vehicles.py"
Cohesion: 0.10
Nodes (23): build_directed_edges(), day_fraction(), drawn_areas(), estimate_duration(), expected_on_road(), find_city(), find_depots(), find_emergency_depot_groups() (+15 more)

### Community 19 - "Canvas Rendering"
Cohesion: 0.18
Nodes (22): clearJunctionCache(), cssH(), cssW(), drawAmenities(), drawBuildings(), drawCirclePreview(), drawGrid(), drawJunctionShapes() (+14 more)

### Community 20 - "providers.py"
Cohesion: 0.39
Nodes (3): DevOutboxOtpSender, otp_sender(), OtpSender

### Community 22 - "Sim Relay WebSocket"
Cohesion: 0.10
Nodes (6): _build_frames(), _Client, _driver_for_token(), _finite(), _select_vehicles(), SimRelay

### Community 23 - "access.py"
Cohesion: 0.10
Nodes (25): can_dispatch(), can_enroll_phones(), can_handle_incident(), can_verify_citizen_vehicles(), dispatch_categories(), visible_categories(), visible_incident_kinds(), acknowledge() (+17 more)

### Community 24 - "SignalController"
Cohesion: 0.18
Nodes (4): _main(), _parse_lamp_arg(), SignalControlError, SignalController

### Community 25 - "JsonValue"
Cohesion: 0.13
Nodes (11): JsonParser, i, n, JsonValue, arrVal, boolVal, numVal, objVal (+3 more)

### Community 26 - "redlights.hpp"
Cohesion: 0.08
Nodes (38): autoVehicleWeight(), AutoWeightBoard, total_, computeLampColor(), getGroupTurnInfo(), getPairedColor(), getPlainColor(), GroupTurnInfo (+30 more)

### Community 27 - "responder.dart"
Cohesion: 0.04
Nodes (50): _ampSub, api, _apply, askReportMode, at, build, _close, _closing (+42 more)

### Community 28 - "RoadGraph"
Cohesion: 0.06
Nodes (40): buildLaneGeometry(), buildRoadGraph(), classifyMovement(), dist2d(), fallbackSpeedKmh(), highwayPriorityRank(), isMinorRoad(), isRoutableHighway() (+32 more)

### Community 29 - "map.dart"
Cohesion: 0.04
Nodes (50): animate, _arrow, build, _c, category, child, children, color (+42 more)

### Community 30 - "Way Drawing & Hit-Test"
Cohesion: 0.15
Nodes (17): buildClusterLegs(), distPointToSegment(), drawWayBase(), findWayAt(), getJunctionData(), junctionClearance(), nodeDegree(), roadLodVisible() (+9 more)

### Community 31 - "project_map.dart"
Cohesion: 0.02
Nodes (89): amenities, _amenityIcons, _apply, areas, _available, baseJunctions, baseRoads, _baseUrl (+81 more)

### Community 32 - "DayRecorder"
Cohesion: 0.10
Nodes (14): DayRecorder, BIN_SEC, bins_, CRAWL_MPS, dir_, edgeWay_, jctFlow_, jctHeat_ (+6 more)

### Community 33 - "TripSpec"
Cohesion: 0.10
Nodes (21): TripSpec, accelMps2, aggressiveness, calmness, departSec, driverAge, emergency, endNodeId (+13 more)

### Community 34 - "computeJunctionData"
Cohesion: 0.19
Nodes (14): buildJunctionRing(), clearSelection(), clusterCentroid(), computeJunctionData(), findClusterMarkerAt(), findJunctionMarkerAt(), isRingWellFormed(), junctionCluster() (+6 more)

### Community 35 - "CH Binary Reader"
Cohesion: 0.33
Nodes (5): BinReader, data, pos, chReadFile(), loadChGraph()

### Community 36 - "location.dart"
Cohesion: 0.05
Nodes (39): accuracyM, at, backgroundText, backgroundTitle, blocked, demo, _demoHeading, demoMode (+31 more)

### Community 37 - "navigation.dart"
Cohesion: 0.05
Nodes (37): active, after, alongM, arrived, build, color, _cum, dispose (+29 more)

### Community 38 - "public_api.py"
Cohesion: 0.07
Nodes (48): _availability(), _consider(), within_bounds(), active_alerts(), list_alerts(), meta(), citizen_view(), close() (+40 more)

### Community 39 - "fear-command.js"
Cohesion: 0.15
Nodes (42): act(), afterSignIn(), aiBarHtml(), aiLineHtml(), api(), applyModeVisibility(), bindDetail(), bindMode() (+34 more)

### Community 40 - "mapexport.py"
Cohesion: 0.10
Nodes (23): map_info(), _build(), _ensure(), _flat(), _gz(), gzipped(), gzipped_tile(), _hull() (+15 more)

### Community 41 - "driver_home.dart"
Cohesion: 0.04
Nodes (44): _alertNewTask, api, build, _busy, _camCenter, createState, _demoControls, _demoMenu (+36 more)

### Community 42 - "Settings Panel"
Cohesion: 0.33
Nodes (10): boolSetting(), Config, CONFIG_DEFAULTS, freshDefaults(), loadConfig(), numberSetting(), rangeSetting(), renderSettingsPanel() (+2 more)

### Community 43 - "main.py"
Cohesion: 0.07
Nodes (38): ActiveReq, create_session(), driver_login(), employee_login(), employer_login(), employer_register(), EmployerRegisterReq, ensure_sim_engine() (+30 more)

### Community 44 - "StatelessWidget"
Cohesion: 0.07
Nodes (28): FearMap, IncidentMarkerIcon, _MapControls, MeMarkerIcon, PreemptedSignalIcon, VehicleMarkerIcon, NavBanner, NavBottomBar (+20 more)

### Community 45 - "Lane Decorations"
Cohesion: 0.24
Nodes (11): centreLineCrossable(), drawArrowHead(), drawArrowsAlongPath(), drawLaneDecorations(), drawWayDecorations(), isUturnNode(), isYes(), offsetPolyline() (+3 more)

### Community 46 - "Route Test Tool"
Cohesion: 0.36
Nodes (9): ROUTE_FALLBACK_SPEED_KMH, routeBaseNodeId(), routeDividedWayBetween(), routeIsWayEndpointNode(), RouteTest, routeWayContainingInteriorNode(), routeWayEffectiveSpeedMps(), routeWayLegalDirections() (+1 more)

### Community 47 - "ch_query.cpp"
Cohesion: 0.11
Nodes (19): buildSeeds(), Clock, EndpointSpec, directions, distToA, distToB, isVirtual, nodeAId (+11 more)

### Community 48 - "buildPath"
Cohesion: 0.17
Nodes (7): buildPath(), chainPose(), Pose, hx, hy, x, y

### Community 49 - "voice.dart"
Cohesion: 0.06
Nodes (30): _ampSub, build, createState, describeByVoice, dispose, _error, initState, kind (+22 more)

### Community 50 - "map_tab.dart"
Cohesion: 0.03
Nodes (64): _arriveTimer, build, _center, _centeredOnce, _choose, _closePlanner, context, createState (+56 more)

### Community 52 - "profile_api.py"
Cohesion: 0.14
Nodes (28): anonymize_citizen(), _can_review(), _check_password(), citizen_password_login(), citizen_phone_change_request(), citizen_phone_change_verify(), citizen_request(), citizen_requests() (+20 more)

### Community 53 - "command_state.dart"
Cohesion: 0.06
Nodes (31): ai, alerts, api, can, corridors, dispatchCategories, dispose, engine (+23 more)

### Community 54 - "server.dart"
Cohesion: 0.17
Nodes (7): defaultPort, locate, normalize, probe, publicServer, ServerLocator, webOrigin

### Community 55 - "login.dart"
Cohesion: 0.06
Nodes (28): build, _busy, createState, dispose, _error, _obscure, _pass, session (+20 more)

### Community 56 - "LiveHub"
Cohesion: 0.08
Nodes (11): distance_m(), nearest_on_polyline(), polyline_length_m(), trim_polyline_ahead(), EngineView, LiveHub, Unit, nearby() (+3 more)

### Community 57 - "Rotate Handles"
Cohesion: 0.29
Nodes (7): clusterRotateHandleWorld(), drawClusterRotateHandle(), drawRotateHandle(), drawRotateHandleAt(), wayEvaluationPoints(), wayPoints(), wayRotateHandleWorld()

### Community 59 - "osm_to_json.py"
Cohesion: 0.07
Nodes (22): build_major_road_grid(), classify_building_type(), main(), nearest_major_road(), polygon_area_centroid(), retag_yes_buildings(), _approaches(), import_osm() (+14 more)

### Community 60 - "renderSelectionFilters"
Cohesion: 0.60
Nodes (5): applySelectionFilters(), el(), isItemSelectable(), renderSelectionFilters(), createFilterRow()

### Community 62 - "netinfo.py"
Cohesion: 0.07
Nodes (14): detect_lan_ipv4(), _instance_id(), _load_supabase_config(), _score_candidate(), build_reply(), LanDiscoveryResponder, ensure_public(), lan_addresses() (+6 more)

### Community 63 - "area-ops.js"
Cohesion: 0.17
Nodes (22): alongRing(), areaGroundChanged(), carveFromLayer(), claimGround(), DEFAULT_AREAS, followBorders(), joinsOnOverlap(), layerAreas() (+14 more)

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
Cohesion: 0.07
Nodes (26): alerts, api, approaching, dispose, feed, _lastPing, _lastPosSent, location (+18 more)

### Community 70 - "live_map_page.dart"
Cohesion: 0.04
Nodes (39): _ProjectMapPainter, build, camera, createIncidentDialog, createState, desc, _focus, incident (+31 more)

### Community 71 - "Act"
Cohesion: 0.20
Nodes (10): Act, ChangingLane, Crossing, Cruising, Following, GivingWay, MakingWay, NoRoomAhead (+2 more)

### Community 72 - "ai_dispatch.py"
Cohesion: 0.09
Nodes (21): ai_configure(), ai_status(), AiSettingsReq, _can_configure(), due_at(), _duplicate_of(), load_settings(), _now() (+13 more)

### Community 73 - "realtime.dart"
Cohesion: 0.07
Nodes (21): app, _backoff, baseUrl, _ch, _closed, _connect, dispose, _failedTries (+13 more)

### Community 74 - "sarvam.py"
Cohesion: 0.14
Nodes (13): ApiException, _question_text(), _say(), chat_json(), _http(), _post(), SarvamError, speech_to_text() (+5 more)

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
Cohesion: 0.05
Nodes (51): AuditPage, _AuditPageState, build, createState, _filter, initState, _load, OutboxPage (+43 more)

### Community 81 - "theme.dart"
Cohesion: 0.12
Nodes (14): brand, categories, category, demo, FearColors, FearIcons, fearTheme, incident (+6 more)

### Community 83 - "format.dart"
Cohesion: 0.14
Nodes (13): d, fmtAgo, fmtClock, fmtDistance, fmtDuration, m, parseTime, s (+5 more)

### Community 84 - "json"
Cohesion: 0.14
Nodes (12): ask(), clock(), EngineRun, ensure_engine(), fill_in_settings(), main(), parse_args(), parse_speed() (+4 more)

### Community 86 - "home.dart"
Cohesion: 0.10
Nodes (16): LocationService, SmoothFix, NavSession, ProjectMap, RealtimeFeed, Session, CommandState, _askTrafficConsent (+8 more)

### Community 88 - "triage.py"
Cohesion: 0.15
Nodes (14): _triage_of(), sos_details(), _triage_new(), ai_layer(), analyze(), clamp_needs(), _kind_from(), merge() (+6 more)

### Community 89 - "manifest.json"
Cohesion: 0.18
Nodes (10): background_color, description, display, icons, name, orientation, prefer_related_applications, short_name (+2 more)

### Community 90 - "responder.py"
Cohesion: 0.15
Nodes (19): _advance(), answer(), _caller_text(), _description(), _facts(), finish(), FinishReq, _gc() (+11 more)

### Community 92 - "ChGraph"
Cohesion: 0.08
Nodes (29): chFindEdge(), ChGraph, down, id, indexOf, n, rank, up (+21 more)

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

### Community 115 - ".__init__"
Cohesion: 0.14
Nodes (6): City, in_area(), NearestNode, point_in_polygon(), polygon_area(), WeightedPicker

### Community 116 - ".admit"
Cohesion: 0.20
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
Cohesion: 0.08
Nodes (34): BaseEdge, from, to, weight, bidirectionalDijkstra(), buildGraph(), Clock, CsrGraph (+26 more)

### Community 122 - "driver_profile.dart"
Cohesion: 0.12
Nodes (15): ApiClient, api, build, createState, _driver, _editContact, _error, initState (+7 more)

### Community 123 - "_extract"
Cohesion: 0.18
Nodes (6): _plan(), voice(), _conversation_text(), _direct(), _extract(), available()

### Community 124 - "FEAR - Fast Emergency and Action Response"
Cohesion: 0.09
Nodes (21): 1. Starting and stopping FEAR, 2. Other computers: FEAR Command in a browser, 3. Phones: installing the Android apps, 4. Moving FEAR to another server computer, 5. The internet address, 6. When something goes wrong, 7. For developers, Accounts for other admins (+13 more)

### Community 125 - "fear.ps1"
Cohesion: 0.28
Nodes (20): Build-Apps(), Copy-Apks(), Find-Adb(), Find-BasePython(), Get-DownloadPage(), Get-Json(), Get-PublicAddress(), Get-RunningAddresses() (+12 more)

### Community 126 - "String?"
Cohesion: 0.15
Nodes (11): build, _busy, _controller, createState, dispose, _error, _onDetect, open (+3 more)

### Community 129 - "downloads.py"
Cohesion: 0.16
Nodes (8): get_apk(), get_apps(), _path(), _qr_target(), main(), new_id(), now(), user()

### Community 130 - "WorkerPool"
Cohesion: 0.13
Nodes (11): WorkerPool, busy_, cv_, doneCv_, fn_, generation_, m_, n_ (+3 more)

### Community 131 - "vehicles.hpp"
Cohesion: 0.10
Nodes (34): elapsedMs(), main(), EdgeSnap, distAlongEdge, edgeIndex, found, isJunction, offRoadM (+26 more)

### Community 132 - "ContractionHierarchy"
Cohesion: 0.12
Nodes (13): ContractionHierarchy, active, CN_WEIGHT, contractedNeighbors, ED_WEIGHT, EvalResult, edgesRemoved, shortcutsAdded (+5 more)

### Community 135 - "now_iso"
Cohesion: 0.07
Nodes (43): can_manage_network(), now_iso(), org_subtree(), create_session(), load_gov_user(), ensure_super_admin(), _create_alert(), login() (+35 more)

### Community 136 - "EmergencyReport"
Cohesion: 0.18
Nodes (10): EmergencyReport, arrDirX, arrDirY, clearUntilSimClock, fromWayId, gpsX, gpsY, holdUntilSimClock (+2 more)

### Community 139 - "DriverProfile"
Cohesion: 0.25
Nodes (8): DriverProfile, aggressiveness, calmness, laneBias, reactionSec, speedFactor, visionHalfAngle, visionRangeM

### Community 144 - "setup_permanent_link.py"
Cohesion: 0.43
Nodes (3): main(), run(), build_route_index()

### Community 145 - "analyze.py"
Cohesion: 0.28
Nodes (12): analyze(), bottlenecks(), clock(), get(), main(), mean(), pct(), r1() (+4 more)

### Community 146 - "math"
Cohesion: 0.11
Nodes (21): bearing_deg(), centroid(), _origin(), to_latlon(), to_xy(), _bearing(), _edges(), _point_back() (+13 more)

### Community 147 - "testsuite-ui.js"
Cohesion: 0.39
Nodes (14): api(), buildPanel(), closePanel(), estimate(), fillCities(), fillRunSelects(), openPanel(), pollActive() (+6 more)

### Community 148 - "shorten_and_group_junctions"
Cohesion: 0.16
Nodes (9): path_length(), shorten_and_group_junctions(), find(), get_bbox(), group_id_for(), node_bbox(), union(), shorten_points() (+1 more)

### Community 149 - "heatmap.py"
Cohesion: 0.21
Nodes (4): load_heat(), MapNames, main(), write()

### Community 156 - "PreemptStatus"
Cohesion: 0.18
Nodes (11): PreemptPhase, Active, Clearing, None, PreemptStatus, arrDirX, arrDirY, fromWayId (+3 more)

### Community 158 - "TripRecord"
Cohesion: 0.22
Nodes (9): TripRecord, crawlSec, distM, freeFlowSec, lastJunctionStep, moving, redWaitSec, stoppedSec (+1 more)

### Community 159 - "Traffic test suite"
Cohesion: 0.22
Nodes (8): From a terminal, From the control room, How it is measured, How long it takes, How the day is made, Running it, Traffic test suite, What comes out

### Community 160 - "Type"
Cohesion: 0.29
Nodes (7): Type, Array, Bool, Null, Number, Object, String

### Community 163 - "Check"
Cohesion: 0.40
Nodes (4): Check, abreast, multiLane, overlaps

### Community 164 - "buildStateJson"
Cohesion: 0.10
Nodes (18): RedlightController, EmergencyHold, arrDirX, arrDirY, clearUntil, fromWayId, holdUntil, movement (+10 more)

## Knowledge Gaps
- **1277 isolated node(s):** `RoadStyle`, `RoadGroup`, `JunctionGroup`, `MapTile`, `MapArea` (+1272 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 1896 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **38 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `Vehicle` connect `Vehicle State Fields` to `DayRecorder`, `Check`, `buildStateJson`, `TrafficModel`, `vehicles.hpp`, `Act`, `JPath`, `DriverProfile`, `buildPath`, `sim_engine.cpp`, `.admit`, `TripRecord`?**
  _High betweenness centrality (0.033) - this node is a cross-community bridge._
- **What connects `RoadStyle`, `RoadGroup`, `JunctionGroup` to the rest of the system?**
  _1277 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `Map Editor Core` be split into smaller, more focused modules?**
  _Cohesion score 0.053289473684210525 - nodes in this community are weakly interconnected._
- **Why does `handleCommand()` connect `sim_engine.cpp` to `TripSpec`, `vehicles.hpp`, `buildStateJson`, `Vehicle State Fields`, `RoadGraph`, `buildPath`, `JsonValue`, `redlights.hpp`, `ChGraph`?**
  _High betweenness centrality (0.027) - this node is a cross-community bridge._
- **Should `Area Data Layer` be split into smaller, more focused modules?**
  _Cohesion score 0.060764587525150904 - nodes in this community are weakly interconnected._
- **Why does `WsClient` connect `sim_engine.cpp` to `netinfo.py`?**
  _High betweenness centrality (0.021) - this node is a cross-community bridge._
- **Should `package:flutter/material.dart` be split into smaller, more focused modules?**
  _Cohesion score 0.08307692307692308 - nodes in this community are weakly interconnected._