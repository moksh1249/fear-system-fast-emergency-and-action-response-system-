"use strict";

/* ============================================================
   Editor tools for areas: draw, extend, erase, reshape, move, merge
   Loaded by editor.html only, before editor.js (which forwards mouse
   and key events here and boots this file through AreaTools.init()).
   What an action DOES to the map is decided in area-ops.js; this file
   is the pointer handling, the previews, the bar above the map and the
   toolbar on the right.

   Every tool works on one LAYER at a time - land use, or jurisdictions
   of one level - chosen in the bar. A new outline comes either from
   clicked points or from a whole road block.
   ============================================================ */

const AreaDrawChoice = { kind: "zone", level: "locality", zoneType: "residential" };

window.AreaTools = (() => {
  const SNAP_PX = 14, SNAP_MAX_M = 60; // how near a border the pointer sticks to it
  const BLOCK_SNAP_M = 8;              // same, for the corners of a road block
  const HANDLE_PX = 9, MOVED_PX = 3;
  const OUTLINE_TOOLS = new Set(["areaDraw", "areaExtend", "areaErase"]);
  const INSPECTOR_TOOLS = new Set(["select", "move", "areaReshape", "areaMerge"]);

  let method = "points";   // "points" | "block"
  let targetId = null;     // the area Extend, or a run of road-block clicks, adds to
  let drag = null;         // reshape or move in progress: { areaId, parts, moved, ... }
  let corner = null;       // last corner clicked with Reshape: { part, ring, i }
  let pointer = null;      // last pointer position in the world
  let noSnap = false;      // Alt is held

  const like = () => ({ kind: AreaDrawChoice.kind, level: AreaDrawChoice.level, zoneType: AreaDrawChoice.zoneType });
  const isAreaTool = t => OUTLINE_TOOLS.has(t) || t === "areaReshape" || t === "areaMerge";
  const tolerance = () => (Config.areaSnap && !noSnap ? Math.min(SNAP_MAX_M, SNAP_PX / State.view.scale) : 0);
  const word = a => (a.kind === "zone" ? "zone" : "jurisdiction");
  const plural = (n, w) => `${n} ${w}${n === 1 ? "" : "s"}`;
  const selectedAreas = () => State.selected.filter(s => s.type === "area").map(s => State.areas.get(s.id)).filter(Boolean);

  function soleSelected() {
    const a = State.selected.length === 1 ? selectedAreas()[0] : null;
    return a && !a.isDefault ? a : null;
  }
  const target = () => (targetId && State.areas.get(targetId)) || null;

  // Show the layer an area belongs to, so drawing next continues in it.
  function followLayer(area) {
    AreaDrawChoice.kind = area.kind;
    if (area.kind === "jurisdiction") AreaDrawChoice.level = area.level;
    else if (ZONE_TYPES.includes(area.zoneType)) AreaDrawChoice.zoneType = area.zoneType;
  }

  // The area a click in open ground means: in the active layer, the one whose
  // ground it is (for jurisdictions: the chosen level, else the finest).
  function pick(world) {
    if (!SelectionFilters.areas) return null;
    const hits = areasAtPoint(world).filter(a => a.kind === AreaDrawChoice.kind && !a.isDefault && areaVisible(a));
    hits.sort((a, b) => (b.level === AreaDrawChoice.level) - (a.level === AreaDrawChoice.level)
      || (areaRank(b) || 0) - (areaRank(a) || 0) || areaSizeM2(a) - areaSizeM2(b));
    return hits[0] ? hits[0].id : null;
  }

  /* ---------------- Doing it ---------------- */

  function describe(res) {
    const bits = [];
    if (res.joined) bits.push(`joined with ${plural(res.joined, "zone")} of the same type`);
    if (res.trimmed.length) bits.push(`cut out of ${res.trimmed.map(areaDisplayName).slice(0, 2).join(" and ")}${res.trimmed.length > 2 ? ` and ${res.trimmed.length - 2} more` : ""}`);
    if (res.removed.length) bits.push(`${res.removed.map(areaDisplayName).join(", ")} was covered completely and is gone`);
    return bits.length ? ` — ${bits.join("; ")}` : "";
  }

  function dropUndoStep() { State.undoStack.pop(); updateUndoButtons(); }

  function apply(shape) {
    const tool = State.tool;
    if (tool === "areaErase") {
      const only = soleSelected();
      pushUndo();
      const res = releaseGround(shape, only ? { targets: [only] } : { like: like() });
      const n = res.trimmed.length + res.removed.length;
      if (!n) { dropUndoStep(); toast(only ? `That isn't part of ${areaDisplayName(only)}` : "Nothing to erase there in this layer"); return null; }
      if (only && res.removed.length) clearSelection();
      toast(res.removed.length === n ? `${res.removed.map(areaDisplayName).join(", ")} erased completely` : `Erased from ${plural(n, word(like()))}`);
      refreshAreaPanels(); renderBar();
      return res;
    }
    const to = target();
    pushUndo();
    const res = claimGround(shape, { target: to, like: like() });
    if (!res) { dropUndoStep(); toast("That outline has no area - try again with the points further apart"); return null; }
    toast(`${to ? areaDisplayName(res.area) + " extended" : res.isNew ? `${areaTypeLabel(res.area)} created` : areaDisplayName(res.area) + " extended"}${describe(res)}`);
    refreshAreaPanels();
    return res;
  }

  // Give an area a whole new outline (after reshaping or moving it).
  function replaceOutline(area, parts, verb) {
    pushUndo();
    const res = claimGround(parts, { target: area, replace: true });
    if (!res) { dropUndoStep(); return; }
    toast(`${areaDisplayName(area)} ${verb}${describe(res)}`);
    refreshAreaPanels();
    renderInspector();
  }

  function mergeSelection(keeperId = null) {
    const areas = selectedAreas();
    if (areas.length < 2 || areas.length !== State.selected.length) return false;
    const keeper = mergeAreas(areas, areas.find(a => a.id === keeperId) || areas[0]);
    if (!keeper) return true;
    refreshAreaPanels();
    setTool("select");
    setSelection([{ type: "area", id: keeper.id }]);
    toast(`Merged ${plural(areas.length, word(keeper))} into ${areaDisplayName(keeper)}${keeper.parts.length > 1 ? ` — in ${keeper.parts.length} separate parts, as they don't touch` : ""}`);
    return true;
  }

  /* ---------------- Outlines ---------------- */

  // The other areas' borders, for the pointer to stick to.
  const rings = () => snapRings(like(), State.tool === "areaExtend" ? null : targetId);

  function snapped(world) {
    const tol = tolerance();
    return (tol && snapToRings(world, rings(), tol)) || { x: world.x, y: world.y };
  }

  function outline(extra) {
    const pts = (State.drawingArea ? State.drawingArea.points : []).slice();
    if (extra) pts.push(extra);
    return followBorders(pts, rings(), tolerance());
  }

  function blockShape(world) {
    const ring = roadBlockAt(world);
    if (!ring) return null;
    const rs = Config.areaSnap && !noSnap ? rings() : [];
    const pts = rs.length ? ring.map(p => snapToRings(p, rs, BLOCK_SNAP_M) || p) : ring;
    return [[rs.length ? followBorders(pts, rs, BLOCK_SNAP_M) : ring]];
  }

  function finish() {
    const d = State.drawingArea;
    if (!d) return;
    if (d.points.length < 3) { toast("An area needs at least 3 points"); return; }
    const shape = [[outline()]];
    State.drawingArea = { points: [] };
    State.ghostPoint = null;
    const res = apply(shape);
    if (res && State.tool !== "areaErase") {
      setTool("select");
      setSelection([{ type: "area", id: res.area.id }]);
    }
    renderBar();
    markDirty();
  }

  function cancel() {
    if (State.drawingArea && State.drawingArea.points.length) { State.drawingArea.points = []; State.ghostPoint = null; }
    else if (targetId && State.tool === "areaDraw") targetId = null; // end this run of road blocks
    else setTool("select");
    renderBar();
    markDirty();
  }

  /* ---------------- Pointer ---------------- */

  const px = (p, sx, sy) => { const q = worldToScreen(p.x, p.y); return Math.hypot(q.x - sx, q.y - sy); };

  function down(world, sx, sy, e) {
    const tool = State.tool;
    noSnap = e.altKey;
    if (!isAreaTool(tool)) return false;

    if (tool === "areaMerge") {
      const id = pick(world);
      if (id) toggleInSelection("area", id);
      else toast("Click inside an area of the chosen layer");
      renderBar();
      return true;
    }
    if (tool === "areaReshape") { reshapeDown(world, sx, sy); return true; }

    if (tool === "areaExtend" && !target()) {
      const id = pick(world);
      if (!id) { toast("First click the area you want to make bigger"); return true; }
      targetId = id;
      followLayer(State.areas.get(id));
      setSelection([{ type: "area", id }]);
      renderBar();
      return true;
    }

    if (method === "block") {
      const shape = blockShape(world);
      if (!shape) { toast("No closed block of roads here - use Points instead"); return true; }
      const res = apply(shape);
      if (res && tool !== "areaErase") {
        targetId = res.area.id; // the next block joins the same area
        setSelection([{ type: "area", id: targetId }]);
      }
      renderBar();
      return true;
    }

    const pts = State.drawingArea.points;
    if (pts.length >= 3 && px(pts[0], sx, sy) < HANDLE_PX) { finish(); return true; }
    const p = snapped(world);
    const last = pts[pts.length - 1];
    if (!last || px(last, ...Object.values(worldToScreen(p.x, p.y))) > 2) pts.push(p); // a double-click is one point
    renderBar();
    markDirty();
    return true;
  }

  function move(world, e) {
    pointer = world;
    noSnap = e.altKey;
    if (drag) { dragTo(world); return true; }
    if (!OUTLINE_TOOLS.has(State.tool)) return false;
    if (method === "points") State.ghostPoint = snapped(world);
    markDirty();
    return true;
  }

  function up() {
    if (!drag) return;
    const d = drag;
    drag = null;
    canvas.classList.remove("dragging");
    const area = State.areas.get(d.areaId);
    if (area && d.moved) replaceOutline(area, d.parts, d.corner ? "reshaped" : "moved");
    if (d.moved) corner = null; // the outline was worked out again, so corner numbers changed
    markDirty();
  }

  function dragTo(world) {
    const d = drag;
    if (!d.moved && Math.hypot(world.x - d.start.x, world.y - d.start.y) * State.view.scale < MOVED_PX) return;
    d.moved = true;
    const tol = tolerance();
    if (d.corner) {
      const { part, ring, i } = d.corner;
      const at = (tol && snapToRings(world, d.rings, tol)) || { x: world.x, y: world.y };
      const pts = d.base[part][ring].slice();
      const n = pts.length;
      pts[i] = at;
      // Only the two edges that move may stick to borders.
      const chain = [pts[(i - 1 + n) % n], at, pts[(i + 1) % n]].map(p => (p.on || !tol ? p : snapToRings(p, d.rings, 0.02) || p));
      const a = followBorders([chain[0], chain[1]], d.rings, tol), b = followBorders([chain[1], chain[2]], d.rings, tol);
      const upTo = (path, end) => path.slice(1, path.findIndex((p, k) => k && p.x === end.x && p.y === end.y));
      const before = tol ? upTo(a, chain[1]) : [], after = tol ? upTo(b, chain[2]) : [];
      const out = [];
      pts.forEach((p, k) => {
        if (k === i) out.push(...before, { x: at.x, y: at.y }, ...after);
        else out.push({ x: p.x, y: p.y });
      });
      d.parts = d.base.map((pt, pi) => pt.map((r, ri) => (pi === part && ri === ring ? out : r)));
    } else {
      let dx = world.x - d.start.x, dy = world.y - d.start.y, best = tol, fix = null;
      if (tol) for (const part of d.base) for (const p of part[0]) {
        const q = { x: p.x + dx, y: p.y + dy };
        const s = snapToRings(q, d.rings, best);
        if (!s) continue;
        const dist = Math.hypot(s.x - q.x, s.y - q.y);
        if (dist < best) { best = dist; fix = { x: s.x - q.x, y: s.y - q.y }; }
      }
      if (fix) { dx += fix.x; dy += fix.y; }
      d.parts = d.base.map(part => part.map(ring => ring.map(p => ({ x: p.x + dx, y: p.y + dy }))));
    }
    markDirty();
  }

  function beginDrag(area, world, cornerRef = null, base = area.parts) {
    drag = { areaId: area.id, start: world, corner: cornerRef, base, parts: base, moved: false, rings: snapRings(area, area.id) };
    canvas.classList.add("dragging");
  }

  // Move tool: pick up an area whole. True when there was one to pick up.
  function beginMove(world, id = null) {
    const sel = soleSelected();
    const area = State.areas.get(id) || (sel && areaContains(sel, world) ? sel : null) || State.areas.get(pick(world));
    if (!area || area.isDefault) return false;
    if (area !== sel) setSelection([{ type: "area", id: area.id }]);
    beginDrag(area, world);
    return true;
  }

  function eachCorner(area, fn) {
    area.parts.forEach((part, pi) => part.forEach((ring, ri) => ring.forEach((p, i) => fn(p, ring[(i + 1) % ring.length], { part: pi, ring: ri, i }))));
  }

  function reshapeDown(world, sx, sy) {
    const area = soleSelected();
    corner = null;
    if (area) {
      let hit = null, best = HANDLE_PX;
      eachCorner(area, (p, _q, ref) => { const d = px(p, sx, sy); if (d < best) { best = d; hit = ref; } });
      if (hit) { corner = hit; beginDrag(area, world, hit); markDirty(); return; }
      eachCorner(area, (p, q, ref) => {
        if (!edgeHasHandle(p, q)) return;
        const d = px({ x: (p.x + q.x) / 2, y: (p.y + q.y) / 2 }, sx, sy);
        if (d < best) { best = d; hit = ref; }
      });
      if (hit) { // a new corner, pulled out of the middle of an edge
        const ref = { ...hit, i: hit.i + 1 };
        const base = area.parts.map((part, pi) => part.map((ring, ri) => {
          if (pi !== ref.part || ri !== ref.ring) return ring;
          const r = ring.slice(); r.splice(ref.i, 0, { x: world.x, y: world.y }); return r;
        }));
        beginDrag(area, world, ref, base);
        return;
      }
    }
    const id = pick(world);
    if (id) followLayer(State.areas.get(id));
    setSelection(id ? [{ type: "area", id }] : []);
    renderBar();
  }

  function removeCorner() {
    const area = soleSelected();
    const ring = area && corner && area.parts[corner.part] && area.parts[corner.part][corner.ring];
    if (!ring) return false;
    const { part, ring: ri, i } = corner;
    corner = null;
    if (ring.length <= 3 && ri === 0) { toast("An area needs at least 3 corners"); return true; }
    const parts = area.parts.map((pt, pi) => pt.map((r, k) => {
      if (pi !== part || k !== ri) return r;
      return r.length <= 3 ? null : r.filter((_, n) => n !== i); // a hole down to nothing closes
    }).filter(Boolean));
    replaceOutline(area, parts, "reshaped");
    return true;
  }

  function key(e) {
    const tool = State.tool;
    if (e.ctrlKey || e.metaKey) {
      // Ctrl+Z halfway through an outline takes back its last point.
      if (e.key.toLowerCase() !== "z" || e.shiftKey || !State.drawingArea || !State.drawingArea.points.length) return false;
      State.drawingArea.points.pop(); renderBar(); markDirty();
      return true;
    }
    if (isAreaTool(tool)) {
      if (e.key === "Enter") {
        if (tool === "areaMerge") { if (!mergeSelection()) toast("Pick at least two areas to merge"); }
        else if (method === "points") finish();
        else { targetId = tool === "areaDraw" ? null : targetId; renderBar(); }
        return true;
      }
      if (e.key === "Escape") { cancel(); return true; }
      if (e.key === "Backspace" || e.key === "Delete") {
        if (State.drawingArea && State.drawingArea.points.length) { State.drawingArea.points.pop(); renderBar(); markDirty(); return true; }
        if (tool === "areaReshape" && removeCorner()) return true;
        return OUTLINE_TOOLS.has(tool); // never delete the area by accident mid-tool
      }
    }
    const next = { h: "pan", v: "select", m: "move", d: "areaDraw", e: "areaExtend", x: "areaErase", r: "areaReshape", j: "areaMerge" }[e.key.toLowerCase()];
    if (next && !e.altKey && !State.drawingWay && !State.drawingBuilding) { setTool(next); return true; }
    return false;
  }

  /* ---------------- Entering and leaving a tool ---------------- */

  function enter(tool) {
    State.drawingArea = null;
    State.ghostPoint = null;
    targetId = null; drag = null; corner = null;
    if (isAreaTool(tool)) {
      const areas = selectedAreas().filter(a => !a.isDefault);
      const sel = areas.length === 1 && State.selected.length === 1 ? areas[0] : null;
      if (sel && tool !== "areaDraw") followLayer(sel);
      if (tool === "areaExtend" && sel) targetId = sel.id;
      if (tool === "areaDraw") State.selected = [];
      else State.selected = areas.map(a => ({ type: "area", id: a.id }));
      if (OUTLINE_TOOLS.has(tool)) State.drawingArea = { points: [] };
      showLayer();
    }
    renderBar();
  }

  // Never work on a layer that is switched off.
  function showLayer() {
    const { kind, level } = AreaDrawChoice;
    if (kind === "zone" ? Config.showZones : Config.showJurisdictions && (Config.jurisdictionLevels || {})[level] !== false) return;
    if (kind === "zone") Config.showZones = true;
    else { Config.showJurisdictions = true; Config.jurisdictionLevels[level] = true; }
    saveConfig();
    renderAreasPanel();
  }

  /* ---------------- Drawing on the map ---------------- */

  const ERASE = { stroke: "#ef476f", fill: "rgba(239, 71, 111, 0.22)" };

  function pendingStyle() {
    if (State.tool === "areaErase") return ERASE;
    const s = areaStyle(target() || like());
    return { stroke: s.stroke, fill: s.fill || "rgba(67, 97, 238, 0.08)" };
  }

  function dot(p, r, fill, stroke, square = false) {
    const s = worldToScreen(p.x, p.y);
    ctx.beginPath();
    if (square) ctx.rect(s.x - r, s.y - r, 2 * r, 2 * r); else ctx.arc(s.x, s.y, r, 0, Math.PI * 2);
    ctx.fillStyle = fill; ctx.fill();
    ctx.lineWidth = 2; ctx.strokeStyle = stroke; ctx.stroke();
  }

  const edgeHasHandle = (p, q) => Math.hypot(q.x - p.x, q.y - p.y) * State.view.scale > 34;

  function draw() {
    ctx.save();
    if (OUTLINE_TOOLS.has(State.tool)) {
      const style = pendingStyle();
      let shape = null;
      if (method === "block") shape = pointer && !(State.tool === "areaExtend" && !target()) ? blockShape(pointer) : null;
      else if (State.drawingArea && State.drawingArea.points.length) shape = [[outline(State.ghostPoint)]];
      if (shape) {
        traceAreaShape(shape);
        ctx.setLineDash([6, 4]);
        ctx.lineWidth = 2.6; ctx.strokeStyle = style.stroke; ctx.fillStyle = style.fill;
        if (shape[0][0].length > 2) ctx.fill("evenodd");
        ctx.stroke();
        ctx.setLineDash([]);
      }
      if (method === "points") {
        const pts = State.drawingArea ? State.drawingArea.points : [];
        pts.forEach((p, i) => dot(p, i ? 4 : 5.5, i ? style.stroke : "#fff", style.stroke));
        const g = State.ghostPoint;
        if (g && g.on) dot(g, 6.5, "#ffd166", "#1a1a2e", g.on.t === 0); // stuck to a border: square = its corner
      }
    }
    if (State.tool === "areaReshape") {
      const area = soleSelected();
      if (area) {
        const parts = drag ? drag.parts : area.parts;
        const vis = visibleWorldBounds();
        const seen = p => p.x >= vis.minX && p.x <= vis.maxX && p.y >= vis.minY && p.y <= vis.maxY;
        eachCorner({ parts }, (p, q, ref) => {
          const mid = { x: (p.x + q.x) / 2, y: (p.y + q.y) / 2 };
          if (!drag && edgeHasHandle(p, q) && seen(mid)) dot(mid, 3.5, "rgba(255,255,255,0.85)", "#4361ee");
          if (!seen(p)) return;
          const on = !drag && corner && corner.part === ref.part && corner.ring === ref.ring && corner.i === ref.i;
          dot(p, 5, on ? "#ffd166" : "#fff", "#1a1a2e", true);
        });
      }
    }
    ctx.restore();
  }

  // While an area is dragged or reshaped, what to draw in its place.
  const liveParts = area => (drag && drag.moved && drag.areaId === area.id ? drag.parts : null);

  /* ---------------- The bar above the map ---------------- */

  function choice(items, value, onPick) {
    return el("div", { class: "ao-seg" }, ...items.map(([v, label, title]) => el("button", {
      type: "button", class: v === value ? "on" : "", title: title || "", "aria-pressed": String(v === value), onclick: () => onPick(v),
    }, label)));
  }

  function layerChanged() {
    targetId = null; corner = null;
    if (State.drawingArea) State.drawingArea.points = [];
    if (State.selected.length) clearSelection();
    showLayer();
    renderBar();
    markDirty();
  }

  function renderBar() {
    const bar = $("#areaOptions");
    if (!bar) return;
    const tool = State.tool;
    bar.hidden = !isAreaTool(tool);
    bar.innerHTML = "";
    if (bar.hidden) return;

    const zone = AreaDrawChoice.kind === "zone";
    const to = target();
    const row = el("div", { class: "ao-row" });
    bar.append(row);
    if (tool === "areaExtend" && to) {
      row.append(el("span", { class: "ao-name" }, `Extending ${areaDisplayName(to)}`));
    } else {
      row.append(choice([["zone", "Land use"], ["jurisdiction", "Jurisdiction"]], AreaDrawChoice.kind, v => { AreaDrawChoice.kind = v; layerChanged(); }));
      // For zones the type only matters when drawing: the rest of the tools work on all zones alike.
      if (!zone || tool === "areaDraw") {
        row.append(el("span", { class: "area-swatch", style: `background:${areaStyle(like()).fill || "transparent"};border-color:${areaStyle(like()).stroke}` }));
        row.append(el("select", {
          "aria-label": zone ? "Land-use type" : "Jurisdiction level",
          onchange: (e) => {
            if (zone) { AreaDrawChoice.zoneType = e.target.value; targetId = null; renderBar(); markDirty(); }
            else { AreaDrawChoice.level = e.target.value; layerChanged(); }
            e.target.blur();
          },
        }, ...(zone ? ZONE_TYPES.map(t => el("option", { value: t, selected: t === AreaDrawChoice.zoneType ? "selected" : null }, zoneLabel(t)))
          : JURISDICTION_LEVELS.map(l => el("option", { value: l, selected: l === AreaDrawChoice.level ? "selected" : null }, JURISDICTION_LABEL[l])))));
      }
    }
    if (OUTLINE_TOOLS.has(tool)) {
      row.append(choice([["points", "Points", "Click the corners one by one"], ["block", "Road block", "Click inside a block to fill it up to the roads around it"]], method,
        v => { method = v; if (State.drawingArea) State.drawingArea.points = []; if (tool === "areaDraw") targetId = null; renderBar(); markDirty(); }));
    }
    if (tool !== "areaMerge") {
      row.append(el("button", {
        type: "button", class: "ao-btn" + (Config.areaSnap ? " on" : ""), "aria-pressed": String(!!Config.areaSnap),
        title: "Stick to existing borders nearby. Hold Alt to switch it off for a moment.",
        onclick: () => { Config.areaSnap = !Config.areaSnap; saveConfig(); renderBar(); },
      }, Config.areaSnap ? "Snap on" : "Snap off"));
    }

    const pts = State.drawingArea ? State.drawingArea.points.length : 0;
    if (pts) {
      row.append(el("button", { type: "button", class: "ao-btn ao-go", disabled: pts < 3 ? "" : null, onclick: finish }, "Finish"));
      row.append(el("button", { type: "button", class: "ao-btn", onclick: cancel }, "Cancel"));
    }
    if (tool === "areaDraw" && method === "block" && to) {
      row.append(el("button", { type: "button", class: "ao-btn", onclick: () => { targetId = null; clearSelection(); renderBar(); } }, `Start another ${word(to)}`));
    }
    const picked = selectedAreas();
    if (tool === "areaMerge" && picked.length > 1) {
      row.append(el("button", { type: "button", class: "ao-btn ao-go", onclick: () => mergeSelection() }, `Merge ${picked.length} into ${areaDisplayName(picked[0])}`));
    }
    bar.append(el("div", { class: "ao-hint" }, hint(tool, pts, to, picked)));
  }

  function hint(tool, pts, to, picked) {
    const it = word(like());
    if (tool === "areaMerge") return picked.length ? "Click more areas to add or drop them, then press Enter. The first one picked keeps its name and type." : `Click the ${it}s to merge.`;
    if (tool === "areaReshape") {
      return soleSelected() ? "Drag a corner, or pull a new one out of the middle of an edge. Click a corner and press Delete to remove it. Neighbours give way."
        : `Click the ${it} you want to reshape.`;
    }
    if (tool === "areaExtend" && !to) return "Click the area you want to make bigger.";
    if (method === "block") {
      if (tool === "areaErase") return "Click a block to take it out.";
      return to ? `Each block you click joins ${areaDisplayName(to)}.${tool === "areaDraw" ? " Press Enter to finish it." : ""}` : "Click a block to fill it up to the roads around it.";
    }
    if (pts) return "Enter, double-click or the first point closes the outline. Backspace takes back a point, Esc starts over.";
    if (tool === "areaErase") { const only = soleSelected(); return `Outline the ground to take ${only ? `out of ${areaDisplayName(only)}` : `away from every ${it} under it`}.`; }
    if (tool === "areaExtend") return "Outline the ground to add.";
    return AreaDrawChoice.kind === "zone" ? "Click corner points. The new zone is cut out of what is there; over the same type, it joins it."
      : `Click corner points. A new ${JURISDICTION_LABEL[AreaDrawChoice.level].toLowerCase()} takes its ground from the others at that level.`;
  }

  function init() {
    const click = (id, fn) => { const b = $(id); if (b) b.addEventListener("click", fn); };
    click("#tbUndo", undo); click("#tbRedo", redo);
    click("#tbDelete", () => { if (!key({ key: "Delete" }) && State.selected.length) deleteSelected(); });
    click("#tbZoomIn", () => $("#zoomInBtn").click());
    click("#tbZoomOut", () => $("#zoomOutBtn").click());
    click("#tbFit", () => $("#fitBtn").click());
    renderBar();
  }

  return {
    init, enter, down, move, up, key, finish, draw, liveParts, pick, beginMove, mergeSelection, renderBar,
    workingOn: area => isAreaTool(State.tool) && sameKind(area, like()),
    usesInspector: tool => INSPECTOR_TOOLS.has(tool),
  };
})();
