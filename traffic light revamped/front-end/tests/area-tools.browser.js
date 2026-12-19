// Paste-free check of the area tools with real pointer events. Serve the
// front-end, open editor.html, then in the console:
//   await import("/tests/area-tools.browser.js").then(m => m.run())
// It works on an empty patch south of the map, never saves, and undoes itself.
export async function run() {
  const E = (0, eval); // the editor's own globals are lexical, so reach them by name
  const [State, AreaGeo, setTool, undo, w2s, choice, Config] =
    ["State", "AreaGeo", "setTool", "undo", "worldToScreen", "AreaDrawChoice", "Config"].map(E);
  const canvas = document.getElementById("mapCanvas");
  const log = [];
  const ok = (name, cond, info = "") => log.push(`${cond ? "ok  " : "FAIL"} ${name}${info !== "" ? "  " + info : ""}`);
  const at = (type, x, y, o = {}) => {
    const s = w2s(X + x, Y + y), r = canvas.getBoundingClientRect();
    (type === "mouseup" ? window : canvas).dispatchEvent(new MouseEvent(type, { clientX: r.left + s.x, clientY: r.top + s.y, bubbles: true, button: 0, ...o }));
  };
  const click = (x, y, o) => { at("mousemove", x, y, o); at("mousedown", x, y, o); at("mouseup", x, y, o); };
  const dragTo = (a, b, o) => { at("mousemove", ...a, o); at("mousedown", ...a, o); at("mousemove", (a[0] + b[0]) / 2, (a[1] + b[1]) / 2, o); at("mousemove", ...b, o); at("mouseup", ...b, o); };
  const press = key => window.dispatchEvent(new KeyboardEvent("keydown", { key, bubbles: true }));
  const X = 5000, Y = -12000; // nothing is mapped here
  const size = a => Math.round(AreaGeo.area(a.parts));
  const draw = (kind, which, pts, o) => {
    choice.kind = kind; choice[kind === "zone" ? "zoneType" : "level"] = which;
    setTool("areaDraw");
    for (const p of pts) click(...p, o);
    press("Enter");
    return State.areas.get(State.selected[0] && State.selected[0].id);
  };
  const box = (x, y, w, h = w) => [[x, y], [x + w, y], [x + w, y + h], [x, y + h]];
  const here = () => [...State.areas.values()].filter(a => !a.isDefault && a.polygon[0].y < -9000);
  const unzoned = () => size(State.areas.get("default_zone"));
  const start = State.areas.size, startView = { ...State.view }, undos = State.undoStack.length, snap = Config.areaSnap;
  State.view.cx = X + 500; State.view.cy = Y + 300; State.view.scale = 0.7; State.view.rotation = State.view.rotation || 0;
  Config.areaSnap = true;

  const free = unzoned();
  const a = draw("zone", "residential", box(0, 0, 400));
  ok("draw a zone", a && size(a) === 160000, a && size(a));
  ok("it is cut out of the default zone", free - unzoned() === 160000);
  const b = draw("zone", "commercial", box(300, 100, 300, 200));
  ok("a different type takes the overlap", size(a) === 140000 && size(b) === 60000, `${size(a)} ${size(b)}`);
  const c = draw("zone", "commercial", box(100, 150, 50));
  ok("a zone inside another leaves a hole", a.parts[0].length === 2 && size(a) === 137500);
  const n = State.areas.size;
  const j = draw("zone", "residential", box(-200, 300, 300, 200));
  ok("the same type joins into one zone", j === a && State.areas.size === n && size(a) === 137500 + 60000 - 10000, size(a));
  const s1 = draw("zone", "industrial", [[608, 95], [900, 95], [900, 308], [606, 306]]);
  ok("a near miss snaps to the old border", size(s1) > 59000 && AreaGeo.intersection(s1.parts, b.parts).length === 0
    && s1.polygon.some(p => p.x === b.polygon.find(q => Math.abs(q.x - X - 600) < 1).x), JSON.stringify(s1.polygon.map(p => [p.x - X, p.y - Y])));
  const free2 = draw("zone", "industrial", [[608, -200], [900, -200], [900, -20], [608, -20]], { altKey: true });
  ok("Alt switches snapping off", Math.abs(free2.polygon[0].x - X - 608) < 1.5);
  const t = draw("zone", "military", box(950, 95, 100, 100), { altKey: true });
  ok("far enough away it stays apart", here().length === 6, here().length);

  // a wiggly shared border
  setTool("areaReshape"); click(1000, 150);
  dragTo([1050, 195], [1100, 260], { altKey: true });
  ok("reshape a corner", size(t) > 10000, size(t));
  const corners = t.polygon.length;
  const m = [(t.polygon[0].x + t.polygon[1].x) / 2 - X, (t.polygon[0].y + t.polygon[1].y) / 2 - Y];
  dragTo(m, [m[0], m[1] - 40], { altKey: true });
  ok("pull a new corner out of an edge", t.polygon.length === corners + 1);
  const p = t.polygon.find(q => q.y === Math.min(...t.polygon.map(r => r.y)));
  click(p.x - X, p.y - Y); press("Delete");
  ok("Delete removes that corner", State.areas.has(t.id) && t.polygon.length === corners);

  setTool("select"); click(1000, 150);
  ok("Select picks a zone from inside it", State.selected.length === 1 && State.selected[0].id === t.id);
  const before = t.polygon[0].x;
  dragTo([1000, 150], [1040, 190]);
  ok("Select never moves a zone", t.polygon[0].x === before);
  setTool("select"); click(1000, 150); setTool("move");
  dragTo([1000, 150], [1000, 420], { altKey: true });
  ok("Move carries a zone whole", Math.abs(t.polygon[0].x - before) < 1.5, t.polygon[0].x - before);

  setTool("select"); click(450, 200); setTool("areaExtend");
  const was = size(b);
  for (const q of box(590, 100, 60, 100)) click(...q, { altKey: true });
  press("Enter");
  ok("Extend adds ground and the neighbour gives way", size(b) > was + 4500 && AreaGeo.intersection(b.parts, s1.parts).length === 0, size(b) - was);

  State.selected = []; choice.kind = "zone"; setTool("areaErase");
  const u0 = unzoned();
  for (const q of box(350, 0, 20, 500)) click(...q, { altKey: true });
  press("Enter");
  ok("Erase gives ground back to the default zone", unzoned() > u0 + 7000 && b.parts.length === 2, `${unzoned() - u0} m2, ${b.parts.length} parts`);

  setTool("areaMerge"); click(450, 200); click(750, 200);
  ok("Merge picks with clicks", State.selected.length === 2);
  const sum = size(b) + size(s1), count = State.areas.size;
  press("Enter");
  ok("Merge joins them into the first one", State.areas.size === count - 1 && State.selected[0].id === b.id && b.zoneType === "commercial" && Math.abs(size(b) - sum) < 5);
  const u1 = unzoned(), gone = size(b);
  press("Delete");
  ok("deleting a zone gives its ground back", unzoned() - u1 === gone);
  undo();
  ok("undo brings it back", State.areas.has(b.id) && unzoned() === u1);

  // jurisdictions: same rules, but the new one always takes the ground
  const city = draw("jurisdiction", "city", box(0, 0, 1000, 600), { altKey: true });
  const un = () => size(State.areas.get("default_locality"));
  const u2 = un();
  const l1 = draw("jurisdiction", "locality", box(0, 0, 400, 600), { altKey: true });
  ok("a locality comes out of Unassigned locality", Math.abs(u2 - un() - 240000) < 1500, u2 - un());
  const l2 = draw("jurisdiction", "locality", box(300, 0, 400, 600), { altKey: true });
  ok("a new locality takes the overlap, no joining", l1 !== l2 && size(State.areas.get(l1.id)) < 182000 && size(l2) > 235000);
  ok("the city itself is not cut", Math.abs(size(State.areas.get(city.id)) - 600000) < 2500);
  ok("zones are not cut by jurisdictions", State.areas.has(b.id));

  // file round trip
  const file = JSON.parse(JSON.stringify(E("serializeAreas")()));
  const key = () => [...State.areas.values()].map(q => `${q.id}:${size(q)}:${q.parts.length}:${!!q.isDefault}`).sort().join();
  const k = key();
  E("loadAreas")(file);
  ok("save and load give the same areas", key() === k);

  while (State.undoStack.length > undos) undo();
  ok("undoing everything restores the map", State.areas.size === start && unzoned() === free);
  State.redoStack = []; Object.assign(State.view, startView); Config.areaSnap = snap;
  E("updateUndoButtons")();
  setTool("pan");
  return log.join("\n");
}
