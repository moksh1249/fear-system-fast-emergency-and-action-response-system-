# Graph Report - F.E.A.R. System  (2026-12-18)

## Corpus Check
- 136 files · ~250,967 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 68 file(s) not represented in the graph (top: .xml 16, (none) 12, .bat 6)
- WARNING: 68 of 227 files seen (30%) have no supported extractor and are missing from this graph entirely. It may look complete while representing only part of the codebase.

## Summary
- 3564 nodes · 7072 edges · 146 communities (108 shown, 38 thin omitted)
- Extraction: 98% EXTRACTED · 2% INFERRED · 0% AMBIGUOUS · INFERRED: 131 edges (avg confidence: 0.85)
- Token cost: 109,244 input · 0 output

## Graph Freshness
- Built from commit: `d9e594a7`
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
- secrets
- gov_api.py
- sim_engine.cpp
- netinfo.py
- Canvas Rendering
- now_iso
- Sim Relay WebSocket
- sarvam.py
- generate_vehicles.py
- JSON Parser
- redlights.hpp
- responder.dart
- RoadGraph
- map.dart
- Way Drawing & Hit-Test
- project_map.dart
- add_buildings.py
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
- .eagerness
- buildPath
- voice.dart
- map_tab.dart
- Sim Bridge
- profile_api.py
- command_state.dart
- server.dart
- login.dart
- math
- Rotate Handles
- Tunnel
- osm_to_json.py
- junctionPrimary
- Graphify Instructions
- LanDiscoveryResponder
- DateTime?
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
- command_shell.dart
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
- alerts_page.dart
- fear_gov/MainActivity.kt
- fear_gov
- fear_public/MainActivity.kt
- fear_public
- CHANGELOG.md
- discovery_stub.dart
- Idm
- Seen
- simulation.js
- Light
- command_shell.dart
- map-import.js
- JunctionEdge
- ch_preprocess.cpp
- driver_profile.dart
- _MapTabState
- FEAR - Fast Emergency and Action Response
- fear.ps1
- String?
- _SearchSheet
- EndpointRegistry
- downloads.py
- vehicles.hpp
- phones_api.py
- _ProjectMapPainter
- phone_qr.dart

## God Nodes (most connected - your core abstractions)
1. `Vehicle` - 95 edges
2. `TrafficModel` - 62 edges
3. `get()` - 61 edges
4. `now_iso()` - 45 edges
5. `RoadGraph` - 44 edges
6. `audit()` - 44 edges
7. `handleCommand()` - 33 edges
8. `main()` - 29 edges
9. `renderInspector()` - 29 edges
10. `ChainEdge` - 28 edges

## Surprising Connections (you probably didn't know these)
- `graphify Knowledge Graph Usage Rules` --conceptually_related_to--> `graphify skill trigger (/graphify)`  [INFERRED]
  CLAUDE.md → .claude/CLAUDE.md
- `nearestEdgeSnap()` --calls--> `dist2d()`  [INFERRED]
  traffic light revamped/backend/sim/vehicles.hpp → traffic light revamped/backend/sim/road_graph.hpp
- `handleCommand()` --calls--> `latLonToXY()`  [INFERRED]
  traffic light revamped/backend/sim/sim_engine.cpp → traffic light revamped/backend/sim/road_graph.hpp
- `buildRoadGraph()` --calls--> `parseSignal()`  [INFERRED]
  traffic light revamped/backend/sim/road_graph.hpp → traffic light revamped/backend/sim/redlights.hpp
- `main()` --calls--> `buildRoadGraph()`  [INFERRED]
  traffic light revamped/backend/sim/sim_engine.cpp → traffic light revamped/backend/sim/road_graph.hpp

## Import Cycles
- 2-file cycle: `traffic light revamped/backend/fear_backend/ai_dispatch.py -> traffic light revamped/backend/fear_backend/incidents.py -> traffic light revamped/backend/fear_backend/ai_dispatch.py`
- 2-file cycle: `traffic light revamped/backend/fear_backend/incidents.py -> traffic light revamped/backend/fear_backend/triage.py -> traffic light revamped/backend/fear_backend/incidents.py`
- 3-file cycle: `traffic light revamped/backend/fear_backend/ai_dispatch.py -> traffic light revamped/backend/fear_backend/triage.py -> traffic light revamped/backend/fear_backend/incidents.py -> traffic light revamped/backend/fear_backend/ai_dispatch.py`

## Hyperedges (group relationships)
- **Area classification feature set** — traffic_light_revamped_implementation_status_jurisdiction_hierarchy, traffic_light_revamped_implementation_status_land_use_zones, traffic_light_revamped_implementation_status_fuzzy_place_search, traffic_light_revamped_implementation_status_lod_area_loading, traffic_light_revamped_implementation_status_policing_station_assignment [EXTRACTED 1.00]
- **Emergency vehicle signal preemption flow** — traffic_light_revamped_implementation_status_emergency_flag, traffic_light_revamped_implementation_status_emergency_preemption, traffic_light_revamped_implementation_status_redlightcontroller_reportemergency, traffic_light_revamped_implementation_status_density_mode, traffic_light_revamped_implementation_status_emergency_only_mode, traffic_light_revamped_implementation_status_junction_conflict_compatibility [EXTRACTED 1.00]
- **Incident create/dispatch/recall lifecycle** — traffic_light_revamped_implementation_status_incident_preset_ui, traffic_light_revamped_implementation_status_dispatch_incident_command, traffic_light_revamped_implementation_status_cancel_emergency_command, traffic_light_revamped_implementation_status_emergency_depots, traffic_light_revamped_front_end_simulation_incidents_section [INFERRED 0.85]

## Communities (146 total, 38 thin omitted)

### Community 0 - "Map Editor Core"
Cohesion: 0.06
Nodes (78): addAmenityAt(), addNodeAt(), addRoadVertex(), AMENITY_DEFAULT_VEHICLE_TYPE, AREA_TOOL_HINTS, AreaDrawChoice, boot(), cancelBuildingDrawing() (+70 more)

### Community 1 - "Area Data Layer"
Cohesion: 0.06
Nodes (63): areaBBox(), AreaCache, areaCentroid(), areaDisplayName(), areaEditable(), AreaFocus, AreaIndex, areaPushUndo() (+55 more)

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
Cohesion: 0.07
Nodes (20): TrafficModel, Check, abreast, multiLane, overlaps, inJct_, laneChanges, LOOK_AHEAD_M (+12 more)

### Community 6 - "Area Search UI"
Cohesion: 0.09
Nodes (45): areaLayerVisible(), areaVisible(), boundedLevenshtein(), childAreasOf(), clearSearchHighlight(), closeSearchResults(), drawAreaLabels(), drawAreas() (+37 more)

### Community 7 - "Mobile Driver View"
Cohesion: 0.09
Nodes (47): FearMobile, initMobile(), Mobile, MOBILE_EMERGENCY_ICON, MOBILE_EMERGENCY_LABEL, MOBILE_NEAREST_KINDS, mobileBearing(), mobileBuildUI() (+39 more)

### Community 8 - "JPath"
Cohesion: 0.09
Nodes (22): JPath, len, N, s, x, y, Overlap, a0 (+14 more)

### Community 9 - "Dev Server Orchestration"
Cohesion: 0.09
Nodes (18): _ch_log(), ensure_ch_binary(), ensure_ch_query_binary(), ensure_sim_engine_binary(), fear_backend_already_running(), _fear_log(), Handler, lan_ipv4() (+10 more)

### Community 10 - "Map Data Loading"
Cohesion: 0.07
Nodes (21): AMENITY_TYPES, backfillRoadDefaults(), BUILDING_STYLE_DEFAULT, BUILDING_TYPES, canvas, ctx, DEFAULT_AMENITY_ICONS, findBuildingAt() (+13 more)

### Community 11 - "json"
Cohesion: 0.06
Nodes (29): can_view_traffic(), visible_categories(), bearer(), create_session(), current_citizen(), current_gov_user(), load_gov_user(), subject_for_token() (+21 more)

### Community 12 - "Vehicle State Fields"
Cohesion: 0.03
Nodes (66): Vehicle, accel, act, active, admitted, aMax, arrivalAtStopLineTime, autoDotOn (+58 more)

### Community 13 - "Implementation Docs & Pages"
Cohesion: 0.08
Nodes (33): Editor Add tools menu (roads, signals, buildings, amenities), Editor Area Classification + Load By Area sections, Traffic Map Editor Page, Recalculate CH button, Traffic Map Landing Page, Emergency Control section (#incidentsSection), Live Vehicle Simulation controls (#liveSimSection), Phone map mode bootstrap (FEAR_MOBILE token) (+25 more)

### Community 14 - "Signal Control Example"
Cohesion: 0.23
Nodes (11): bodySaysOk(), describeStep(), extractField(), httpPost(), jsonEscape(), Lamp, movement, wayId (+3 more)

### Community 15 - "secrets"
Cohesion: 0.54
Nodes (4): main(), new_id(), now(), user()

### Community 16 - "gov_api.py"
Cohesion: 0.06
Nodes (89): audit(), can_control_signals(), can_dispatch(), can_handle_incident(), can_manage_alerts(), can_verify_citizen_vehicles(), dispatch_categories(), visible_incident_kinds() (+81 more)

### Community 17 - "sim_engine.cpp"
Cohesion: 0.06
Nodes (47): chReadFile(), SignalMode, Default, Density, EmergencyOnly, signalModeFromString(), signalModeToString(), parseRedlightGroups() (+39 more)

### Community 18 - "netinfo.py"
Cohesion: 0.21
Nodes (9): v2_servers(), lan_addresses(), named_tunnel(), public_wanted(), _save_state(), server_urls(), set_named_tunnel(), set_public_wanted() (+1 more)

### Community 19 - "Canvas Rendering"
Cohesion: 0.17
Nodes (20): cssH(), cssW(), drawAmenities(), drawCirclePreview(), drawGrid(), drawJunctionShapes(), fitView(), getIconImage() (+12 more)

### Community 20 - "now_iso"
Cohesion: 0.15
Nodes (17): now_iso(), ensure_super_admin(), _create_alert(), citizen_view(), close(), create(), dispatch(), event() (+9 more)

### Community 22 - "Sim Relay WebSocket"
Cohesion: 0.13
Nodes (3): _Client, _finite(), SimRelay

### Community 23 - "sarvam.py"
Cohesion: 0.13
Nodes (14): ApiException, _plan(), voice(), available(), chat_json(), _http(), _post(), SarvamError (+6 more)

### Community 24 - "generate_vehicles.py"
Cohesion: 0.08
Nodes (21): apportion_counts(), build_directed_edges(), dist(), find_depots(), find_emergency_depot_groups(), generate(), isRoutableHighway(), kosaraju_scc() (+13 more)

### Community 25 - "JSON Parser"
Cohesion: 0.13
Nodes (16): JsonParser, i, n, JsonValue, arrVal, boolVal, numVal, objVal (+8 more)

### Community 26 - "redlights.hpp"
Cohesion: 0.04
Nodes (64): autoVehicleWeight(), AutoWeightBoard, total_, computeLampColor(), EmergencyReport, arrDirX, arrDirY, clearUntilSimClock (+56 more)

### Community 27 - "responder.dart"
Cohesion: 0.04
Nodes (50): _ampSub, api, _apply, askReportMode, at, build, _close, _closing (+42 more)

### Community 28 - "RoadGraph"
Cohesion: 0.07
Nodes (39): buildLaneGeometry(), buildRoadGraph(), classifyMovement(), dist2d(), fallbackSpeedKmh(), highwayPriorityRank(), isMinorRoad(), isRoutableHighway() (+31 more)

### Community 29 - "map.dart"
Cohesion: 0.04
Nodes (46): animate, _arrow, build, _c, category, child, children, color (+38 more)

### Community 30 - "Way Drawing & Hit-Test"
Cohesion: 0.15
Nodes (19): clearJunctionCache(), distPointToSegment(), drawBuildings(), drawRubberBand(), drawWayBase(), findWayAt(), isSelected(), nodeDegree() (+11 more)

### Community 31 - "project_map.dart"
Cohesion: 0.02
Nodes (89): amenities, _amenityIcons, _apply, areas, _available, baseJunctions, baseRoads, _baseUrl (+81 more)

### Community 32 - "add_buildings.py"
Cohesion: 0.23
Nodes (5): build_major_road_grid(), classify_building_type(), nearest_major_road(), polygon_area_centroid(), retag_yes_buildings()

### Community 33 - "TripSpec"
Cohesion: 0.12
Nodes (17): TripSpec, accelMps2, aggressiveness, calmness, driverAge, endNodeId, height, homeAmenityId (+9 more)

### Community 34 - "computeJunctionData"
Cohesion: 0.16
Nodes (14): buildClusterLegs(), buildJunctionRing(), computeJunctionData(), getJunctionData(), isRingWellFormed(), junctionClearance(), junctionCluster(), legCorners() (+6 more)

### Community 35 - "CH Binary Reader"
Cohesion: 0.37
Nodes (4): BinReader, data, pos, loadChGraph()

### Community 36 - "location.dart"
Cohesion: 0.05
Nodes (39): accuracyM, at, backgroundText, backgroundTitle, blocked, demo, _demoHeading, demoMode (+31 more)

### Community 37 - "navigation.dart"
Cohesion: 0.05
Nodes (37): active, after, alongM, arrived, build, color, _cum, dispose (+29 more)

### Community 38 - "public_api.py"
Cohesion: 0.08
Nodes (44): within_bounds(), active_alerts(), meta(), search_places(), get(), health(), map_roads(), my_vehicle() (+36 more)

### Community 39 - "fear-command.js"
Cohesion: 0.15
Nodes (42): act(), afterSignIn(), aiBarHtml(), aiLineHtml(), api(), applyModeVisibility(), bindDetail(), bindMode() (+34 more)

### Community 40 - "mapexport.py"
Cohesion: 0.10
Nodes (23): map_info(), _build(), _ensure(), _flat(), _gz(), gzipped(), gzipped_tile(), _hull() (+15 more)

### Community 41 - "driver_home.dart"
Cohesion: 0.04
Nodes (46): _alertNewTask, api, build, _busy, _camCenter, createState, _demoControls, _demoMenu (+38 more)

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
Cohesion: 0.13
Nodes (31): anonymize_citizen(), _can_review(), _check_password(), citizen_password_login(), citizen_phone_change_request(), citizen_phone_change_verify(), citizen_request(), citizen_requests() (+23 more)

### Community 53 - "command_state.dart"
Cohesion: 0.06
Nodes (31): ai, alerts, api, can, corridors, dispatchCategories, dispose, engine (+23 more)

### Community 54 - "server.dart"
Cohesion: 0.17
Nodes (7): defaultPort, locate, normalize, probe, publicServer, ServerLocator, webOrigin

### Community 55 - "login.dart"
Cohesion: 0.06
Nodes (29): Session, build, _busy, createState, dispose, _error, _obscure, _pass (+21 more)

### Community 56 - "math"
Cohesion: 0.05
Nodes (33): bearing_deg(), centroid(), distance_m(), nearest_on_polyline(), _origin(), polyline_length_m(), to_latlon(), to_xy() (+25 more)

### Community 57 - "Rotate Handles"
Cohesion: 0.29
Nodes (7): clusterRotateHandleWorld(), drawClusterRotateHandle(), drawRotateHandle(), drawRotateHandleAt(), wayEvaluationPoints(), wayPoints(), wayRotateHandleWorld()

### Community 58 - "Tunnel"
Cohesion: 0.25
Nodes (3): ensure_public(), Tunnel, pump()

### Community 59 - "osm_to_json.py"
Cohesion: 0.09
Nodes (18): _approaches(), import_osm(), _num_suffix(), apply_lane_policy(), extract_buildings_and_amenities(), main(), parse_osm(), path_length() (+10 more)

### Community 60 - "junctionPrimary"
Cohesion: 0.23
Nodes (12): applySelectionFilters(), clearSelection(), clusterCentroid(), el(), findClusterMarkerAt(), findJunctionMarkerAt(), isItemSelectable(), junctionPrimary() (+4 more)

### Community 62 - "LanDiscoveryResponder"
Cohesion: 0.16
Nodes (3): detect_lan_ipv4(), build_reply(), LanDiscoveryResponder

### Community 63 - "DateTime?"
Cohesion: 0.21
Nodes (3): _instance_id(), _load_supabase_config(), _score_candidate()

### Community 64 - "incident_panel.dart"
Cohesion: 0.05
Nodes (41): _ack, _addNote, askReason, _askReason, _askText, build, _callerContact, _close (+33 more)

### Community 65 - "sos.dart"
Cohesion: 0.06
Nodes (31): _addDetails, build, createState, dispose, existing, f, _fetch, _fetched (+23 more)

### Community 66 - "registry_page.dart"
Cohesion: 0.07
Nodes (28): _assign, build, context, _createDriver, _createOrg, createState, _createUser, _createVehicle (+20 more)

### Community 67 - "tabs.dart"
Cohesion: 0.06
Nodes (29): ActivityTab, _addVehicle, AlertsTab, build, _changePhone, createState, _date, _editDetails (+21 more)

### Community 68 - "widgets.dart"
Cohesion: 0.04
Nodes (39): _addr, appName, build, caps, confirm, createState, ctls, dense (+31 more)

### Community 69 - "public_state.dart"
Cohesion: 0.07
Nodes (26): alerts, api, approaching, dispose, feed, _lastPing, _lastPosSent, location (+18 more)

### Community 70 - "live_map_page.dart"
Cohesion: 0.05
Nodes (37): build, camera, createIncidentDialog, createState, desc, _focus, incident, _keyOpen (+29 more)

### Community 71 - "Act"
Cohesion: 0.20
Nodes (10): Act, ChangingLane, Crossing, Cruising, Following, GivingWay, MakingWay, NoRoomAhead (+2 more)

### Community 72 - "ai_dispatch.py"
Cohesion: 0.11
Nodes (21): acknowledge(), ai_configure(), ai_status(), AiSettingsReq, _availability(), _can_configure(), _choose(), _consider() (+13 more)

### Community 73 - "realtime.dart"
Cohesion: 0.07
Nodes (21): app, _backoff, baseUrl, _ch, _closed, _connect, dispose, _failedTries (+13 more)

### Community 74 - "command_shell.dart"
Cohesion: 0.10
Nodes (19): AnalyticsPage, _AnalyticsPageState, _bar, build, _category, createState, _d, _days (+11 more)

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
Nodes (38): Pulse, _PulseState, SmoothHeading, _SmoothHeadingState, ServerScreen, _ServerScreenState, AuditPage, _AuditPageState (+30 more)

### Community 81 - "theme.dart"
Cohesion: 0.12
Nodes (14): brand, categories, category, demo, FearColors, FearIcons, fearTheme, incident (+6 more)

### Community 83 - "format.dart"
Cohesion: 0.14
Nodes (13): d, fmtAgo, fmtClock, fmtDistance, fmtDuration, m, parseTime, s (+5 more)

### Community 84 - "json"
Cohesion: 0.16
Nodes (8): main(), main(), run(), _approach_bearings(), _cycle(), _f(), main(), normalize_signals()

### Community 86 - "home.dart"
Cohesion: 0.10
Nodes (15): LocationService, SmoothFix, NavSession, ProjectMap, RealtimeFeed, CommandState, _askTrafficConsent, build (+7 more)

### Community 88 - "triage.py"
Cohesion: 0.15
Nodes (14): _triage_of(), create_incident(), summary(), _triage_new(), analyze(), clamp_needs(), _kind_from(), merge() (+6 more)

### Community 89 - "manifest.json"
Cohesion: 0.18
Nodes (10): background_color, description, display, icons, name, orientation, prefer_related_applications, short_name (+2 more)

### Community 90 - "responder.py"
Cohesion: 0.11
Nodes (25): _advance(), answer(), _caller_text(), _conversation_text(), _description(), _direct(), _extract(), _facts() (+17 more)

### Community 92 - "ChGraph"
Cohesion: 0.06
Nodes (47): chFindEdge(), ChGraph, down, id, indexOf, n, rank, up (+39 more)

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

### Community 99 - "alerts_page.dart"
Cohesion: 0.12
Nodes (14): AlertsPage, body, build, context, createAlertDialog, guarded, kind, minutes (+6 more)

### Community 112 - "Idm"
Cohesion: 0.25
Nodes (5): Idm, a, b, s0, T

### Community 113 - "Seen"
Cohesion: 0.25
Nodes (8): Seen, front, lat, oncoming, rear, sameRoad, speed, vi

### Community 115 - "simulation.js"
Cohesion: 0.36
Nodes (6): loop(), boot(), buildLampCheckboxGrid(), renderAmenityAreaReadout(), renderExternalControlPanel(), renderInspector()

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
Nodes (48): path, BaseEdge, from, to, weight, bidirectionalDijkstra(), buildGraph(), Clock (+40 more)

### Community 122 - "driver_profile.dart"
Cohesion: 0.12
Nodes (15): ApiClient, api, build, createState, _driver, _editContact, _error, initState (+7 more)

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
Cohesion: 0.24
Nodes (4): get_apk(), get_apps(), _path(), _qr_target()

### Community 131 - "vehicles.hpp"
Cohesion: 0.07
Nodes (37): DriverProfile, aggressiveness, calmness, laneBias, reactionSec, speedFactor, visionHalfAngle, visionRangeM (+29 more)

### Community 135 - "phones_api.py"
Cohesion: 0.10
Nodes (25): can_enroll_phones(), can_manage_network(), org_subtree(), remove_user(), remove_vehicle(), _allowed_orgs(), create_phone_login(), _hash() (+17 more)

### Community 144 - "phone_qr.dart"
Cohesion: 0.12
Nodes (14): app, body, confirmRemove, context, e, payload, r, showDialog (+6 more)

## Knowledge Gaps
- **1240 isolated node(s):** `from`, `to`, `wayId`, `lengthM`, `freeFlowSpeedMps` (+1235 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 1806 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **38 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `Vehicle` connect `Vehicle State Fields` to `vehicles.hpp`, `TrafficModel`, `Act`, `JPath`, `.eagerness`, `buildPath`, `sim_engine.cpp`, `Idm`?**
  _High betweenness centrality (0.054) - this node is a cross-community bridge._
- **What connects `from`, `to`, `wayId` to the rest of the system?**
  _1240 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `Map Editor Core` be split into smaller, more focused modules?**
  _Cohesion score 0.05873340143003064 - nodes in this community are weakly interconnected._
- **Why does `handleCommand()` connect `sim_engine.cpp` to `TripSpec`, `vehicles.hpp`, `Vehicle State Fields`, `RoadGraph`, `buildPath`, `ch_preprocess.cpp`, `ChGraph`?**
  _High betweenness centrality (0.040) - this node is a cross-community bridge._
- **Should `Area Data Layer` be split into smaller, more focused modules?**
  _Cohesion score 0.058126619770455384 - nodes in this community are weakly interconnected._
- **Why does `WsClient` connect `sim_engine.cpp` to `netinfo.py`?**
  _High betweenness centrality (0.036) - this node is a cross-community bridge._
- **Should `package:flutter/material.dart` be split into smaller, more focused modules?**
  _Cohesion score 0.08307692307692308 - nodes in this community are weakly interconnected._