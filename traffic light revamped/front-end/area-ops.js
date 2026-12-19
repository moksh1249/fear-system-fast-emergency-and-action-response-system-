"use strict";

/* ============================================================
   The rules areas follow when one is drawn, cut, joined or moved
   Loaded by BOTH pages after areas.js (the simulation page only needs
   the default areas). Zones and jurisdictions use the same code; the
   only differences are listed in sameKind() and joinsOnOverlap().

     - A LAYER is every zone, or every jurisdiction of one level. Areas
       in one layer never overlap.
     - New ground is taken from whatever held it in that layer. An area
       cut in two stays one area with two parts; one that is covered
       completely disappears.
     - A zone drawn over a zone of the SAME type joins it instead. Two
       jurisdictions never join by themselves.
     - What is left over belongs to the layer's default area: "Unzoned
       land" over the whole map, "Unassigned district/locality" over
       the rest of every city. Those are worked out, never edited.
   ============================================================ */

const MIN_OVERLAP_M2 = 2; // less than this is two borders touching

const DEFAULT_AREAS = [
  { id: "default_zone", kind: "zone", zoneType: "unzoned", name: "Unzoned land" },
  { id: "default_district", kind: "jurisdiction", level: "district", name: "Unassigned district" },
  { id: "default_locality", kind: "jurisdiction", level: "locality", name: "Unassigned locality" },
];

const sameKind = (a, b) => a.kind === b.kind && (a.kind === "zone" || a.level === b.level);
const joinsOnOverlap = (a, b) => a.kind === "zone" && b.kind === "zone" && a.zoneType === b.zoneType;

// The real (drawn) areas sharing a layer with `like` ({kind, level}).
function layerAreas(like) {
  return Array.from(State.areas.values()).filter(a => !a.isDefault && sameKind(a, like));
}

/* ---------------- Default areas ---------------- */

const DEFAULT_ZONE_MARGIN_M = 100;

// Everything on the map plus a margin: the ground the default zone covers.
function wholeMapShape() {
  const b = { minX: Infinity, minY: Infinity, maxX: -Infinity, maxY: -Infinity };
  const add = p => {
    if (p.x < b.minX) b.minX = p.x; if (p.x > b.maxX) b.maxX = p.x;
    if (p.y < b.minY) b.minY = p.y; if (p.y > b.maxY) b.maxY = p.y;
  };
  for (const n of State.nodes.values()) add(n);
  for (const x of State.buildings.values()) x.polygon.forEach(add);
  for (const a of State.areas.values()) if (!a.isDefault) for (const part of a.parts) part[0].forEach(add);
  if (!(b.maxX > b.minX)) return [];
  const m = DEFAULT_ZONE_MARGIN_M;
  return [[[
    { x: Math.floor(b.minX - m), y: Math.floor(b.minY - m) }, { x: Math.ceil(b.maxX + m), y: Math.floor(b.minY - m) },
    { x: Math.ceil(b.maxX + m), y: Math.ceil(b.maxY + m) }, { x: Math.floor(b.minX - m), y: Math.ceil(b.maxY + m) },
  ]]];
}

function refreshDefaultAreas() {
  const cities = layerAreas({ kind: "jurisdiction", level: "city" }).map(a => a.parts);
  for (const d of DEFAULT_AREAS) {
    const ground = d.kind === "zone" ? wholeMapShape() : (cities.length ? AreaGeo.union(...cities) : []);
    const parts = ground.length ? AreaGeo.difference(ground, ...layerAreas(d).map(a => a.parts)) : [];
    if (!parts.length) { State.areas.delete(d.id); continue; }
    const area = State.areas.get(d.id) || { ...d, isDefault: true, stations: [], tags: {} };
    setAreaParts(area, parts);
    State.areas.set(d.id, area);
  }
}

/* ---------------- Taking ground ---------------- */

function overlapM2(a, b) {
  if (!AreaGeo.boundsMeet(AreaGeo.bounds(a), AreaGeo.bounds(b))) return 0;
  return AreaGeo.area(AreaGeo.intersection(a, b));
}

// Take `parts` away from every other area in `area`'s layer.
function carveFromLayer(area, parts, only = null) {
  const res = { trimmed: [], removed: [] };
  for (const other of only || layerAreas(area)) {
    if (other === area || other.id === area.id || overlapM2(other.parts, parts) < MIN_OVERLAP_M2) continue;
    const left = AreaGeo.difference(other.parts, parts);
    if (left.length) { setAreaParts(other, left); res.trimmed.push(other); }
    else { State.areas.delete(other.id); res.removed.push(other); }
  }
  return res;
}

// Let `shape` be ground of `target`, or of a new area described by `like`
// ({kind, level|zoneType}) when there is no target. `replace` swaps the
// target's whole outline for `shape` (reshape, move) instead of adding to it.
// The caller has already pushed the undo step.
function claimGround(shape, { target = null, like = null, replace = false } = {}) {
  shape = AreaGeo.union(shape); // tidies a hand-drawn outline that crosses itself
  if (!shape.length) return null;
  const want = target || like;
  const joined = layerAreas(want).filter(a => a !== target && joinsOnOverlap(a, want) && overlapM2(a.parts, shape) >= MIN_OVERLAP_M2);
  // Joining keeps the area that was there first, with its name.
  const area = target || joined.find(a => a.name) || joined[0] || {
    id: newId(like.kind === "zone" ? "z" : "j"),
    kind: like.kind,
    level: like.kind === "jurisdiction" ? like.level : undefined,
    zoneType: like.kind === "zone" ? like.zoneType : undefined,
    name: "", stations: [], tags: {},
  };
  const isNew = !State.areas.has(area.id);
  const pieces = [shape, ...joined.filter(a => a !== area).map(a => a.parts)];
  if (!isNew && !replace) pieces.push(area.parts);
  setAreaParts(area, pieces.length > 1 ? AreaGeo.union(...pieces) : shape);
  for (const a of joined) if (a !== area) { if (!area.name) area.name = a.name; State.areas.delete(a.id); }
  State.areas.set(area.id, area);
  const res = carveFromLayer(area, shape);
  areaGroundChanged();
  return { area, isNew, joined: joined.length, ...res };
}

// Give ground back to the default area: out of `targets`, or out of every
// area in the layer of `like`.
function releaseGround(shape, { targets = null, like = null }) {
  shape = AreaGeo.union(shape);
  if (!shape.length) return { trimmed: [], removed: [] };
  const res = carveFromLayer({ ...(like || targets[0]), id: null }, shape, targets);
  if (res.trimmed.length || res.removed.length) areaGroundChanged();
  return res;
}

// Why these areas can't become one, or "" when they can.
function mergeProblem(areas) {
  if (areas.length < 2) return "Pick at least two areas to merge";
  if (areas.some(a => a.isDefault)) return "A default area can't be merged - use Erase or Delete to give ground back to it";
  if (areas.some(a => a.kind !== areas[0].kind)) return "A land-use zone and a jurisdiction can't be merged";
  if (areas.some(a => !sameKind(a, areas[0]))) return "Only jurisdictions of the same level can be merged";
  return "";
}

// Join `areas` into `keeper`, which keeps its name and type.
function mergeAreas(areas, keeper) {
  const problem = mergeProblem(areas);
  if (problem) { toast(problem); return null; }
  areaPushUndo();
  const others = areas.filter(a => a !== keeper);
  setAreaParts(keeper, AreaGeo.union(...areas.map(a => a.parts)));
  for (const a of others) {
    if (!keeper.name) keeper.name = a.name;
    for (const s of a.stations || []) if (!keeper.stations.includes(s)) keeper.stations.push(s);
    State.areas.delete(a.id);
  }
  areaGroundChanged();
  return keeper;
}

// Turn each separate part of an area into an area of its own.
function splitAreaParts(area) {
  areaPushUndo();
  const made = [area];
  const [first, ...rest] = area.parts;
  setAreaParts(area, [first]);
  for (const part of rest) {
    const copy = { ...area, id: newId(area.kind === "zone" ? "z" : "j"), stations: (area.stations || []).slice(), tags: { ...area.tags } };
    setAreaParts(copy, [part]);
    State.areas.set(copy.id, copy);
    made.push(copy);
  }
  areaGroundChanged();
  return made;
}

function areaGroundChanged() {
  refreshDefaultAreas();
  areasInvalidate();
  if (AreaFocus.active && Array.from(AreaFocus.ids).some(id => !State.areas.has(id))) {
    const rest = Array.from(AreaFocus.ids).filter(id => State.areas.has(id));
    if (rest.length) AreaFocus.set(rest); else AreaFocus.clear();
  }
  areaSaved();
  markDirty();
}

/* ---------------- Maps drawn before these rules ---------------- */

// Pairs in one layer that still overlap, from before areas cut each other.
function overlappingAreaPairs() {
  const out = [];
  const list = Array.from(State.areas.values()).filter(a => !a.isDefault);
  for (let i = 0; i < list.length; i++) for (let j = i + 1; j < list.length; j++) {
    if (sameKind(list[i], list[j]) && overlapM2(list[i].parts, list[j].parts) >= MIN_OVERLAP_M2) out.push([list[i], list[j]]);
  }
  return out;
}

// Apply the rules as if every area had been drawn again in its old order.
function tidyOverlaps() {
  areaPushUndo();
  for (const a of Array.from(State.areas.values())) {
    if (a.isDefault || !State.areas.has(a.id)) continue;
    const earlier = [];
    for (const b of State.areas.values()) { if (b === a) break; if (!b.isDefault && sameKind(a, b)) earlier.push(b); }
    const twin = earlier.find(b => joinsOnOverlap(a, b) && overlapM2(a.parts, b.parts) >= MIN_OVERLAP_M2);
    carveFromLayer(a, a.parts, earlier.filter(b => b !== twin));
    if (twin) {
      setAreaParts(twin, AreaGeo.union(twin.parts, a.parts));
      if (!twin.name) twin.name = a.name;
      State.areas.delete(a.id);
    }
  }
  areaGroundChanged();
}

/* ---------------- Snapping to existing borders ---------------- */

// Every border a new outline in this layer may stick to: the layer's own
// areas, and for jurisdictions the other levels too, so a locality can follow
// the edge of its city.
function snapRings(like, exceptId = null) {
  const rings = [];
  for (const a of State.areas.values()) {
    if (a.isDefault || a.id === exceptId || a.kind !== like.kind) continue;
    for (const part of a.parts) rings.push(...part);
  }
  return rings;
}

// The spot on a border within `tol` metres of `p`: a corner if there is one,
// otherwise the closest point along an edge. `on` remembers where that is.
function snapToRings(p, rings, tol) {
  let best = null, bestD = tol, corner = null, cornerD = tol;
  for (const ring of rings) {
    for (let i = 0; i < ring.length; i++) {
      const a = ring[i], b = ring[(i + 1) % ring.length];
      if (Math.min(a.x, b.x) - tol > p.x || Math.max(a.x, b.x) + tol < p.x
        || Math.min(a.y, b.y) - tol > p.y || Math.max(a.y, b.y) + tol < p.y) continue;
      const dc = Math.hypot(p.x - a.x, p.y - a.y);
      if (dc < cornerD) { cornerD = dc; corner = { x: a.x, y: a.y, on: { ring, i, t: 0 } }; }
      const dx = b.x - a.x, dy = b.y - a.y, l2 = dx * dx + dy * dy;
      if (!l2) continue;
      const t = Math.max(0, Math.min(1, ((p.x - a.x) * dx + (p.y - a.y) * dy) / l2));
      const q = { x: a.x + dx * t, y: a.y + dy * t };
      const d = Math.hypot(p.x - q.x, p.y - q.y);
      if (d < bestD) { bestD = d; best = { ...q, on: { ring, i, t } }; }
    }
  }
  return corner || best;
}

// The corners of `ring` between two spots on it, the short way round - or
// null when that is a detour, meaning the line was not following the border.
function alongRing(from, to, gap) {
  const { ring } = from.on, n = ring.length;
  const fwd = [], back = [];
  const a = from.on.i + from.on.t, b = to.on.i + to.on.t;
  const span = (b - a + n) % n;
  for (let k = Math.floor(a) + 1; k < a + span - 1e-9; k++) fwd.push(ring[k % n]);
  for (let k = Math.ceil(a) - 1; k > a - (n - span) + 1e-9; k--) back.push(ring[((k % n) + n) % n]);
  const length = pts => {
    let d = 0, q = from;
    for (const p of [...pts, to]) { d += Math.hypot(p.x - q.x, p.y - q.y); q = p; }
    return d;
  };
  const [path, len] = length(fwd) <= length(back) ? [fwd, length(fwd)] : [back, length(back)];
  const direct = Math.hypot(to.x - from.x, to.y - from.y);
  return len <= direct * 1.5 + gap ? path : null;
}

// A closed outline through `points` (some snapped, see snapToRings) that
// shares the borders it runs along instead of crossing them by a hair:
// between two spots on one border it follows that border, and any corner of
// an existing border that a long edge would just miss becomes part of it.
function followBorders(points, rings, tol) {
  const out = [];
  for (let i = 0; i < points.length; i++) {
    const a = points[i], b = points[(i + 1) % points.length];
    out.push({ x: a.x, y: a.y });
    if (tol <= 0) continue;
    if (a.on && b.on && a.on.ring === b.on.ring) {
      const path = alongRing(a, b, tol);
      if (path) { for (const p of path) out.push({ x: p.x, y: p.y }); continue; }
    }
    const dx = b.x - a.x, dy = b.y - a.y, l2 = dx * dx + dy * dy, len = Math.sqrt(l2);
    if (len <= 2 * tol) continue;
    const hits = [];
    for (const ring of rings) for (const p of ring) {
      const t = ((p.x - a.x) * dx + (p.y - a.y) * dy) / l2;
      if (t * len <= tol || (1 - t) * len <= tol) continue;
      if (Math.abs((p.x - a.x) * dy - (p.y - a.y) * dx) / len <= tol) hits.push({ t, x: p.x, y: p.y });
    }
    hits.sort((p, q) => p.t - q.t);
    for (const h of hits) out.push({ x: h.x, y: h.y });
  }
  return out;
}

/* ---------------- Road blocks ---------------- */

// Roads that don't divide one block from the next: lanes inside a compound,
// paths on foot, and anything not built yet.
const NOT_A_BLOCK_EDGE = new Set(["service", "footway", "path", "steps", "cycleway", "pedestrian", "corridor", "track", "bridleway", "construction", "proposed"]);

const RoadBlocks = { stamp: null, list: [] };

function roadBlocks() {
  // Keyed on the roads alone: drawing zones must not rebuild it every click.
  let h = `${State.nodes.size}|${State.ways.size}`, sum = 0;
  for (const n of State.nodes.values()) sum += n.x * 1.37 + n.y;
  for (const w of State.ways.values()) { const hw = (w.tags && w.tags.highway) || ""; sum += w.nodes.length * 3 + hw.length * 7 + (hw.charCodeAt(0) || 0); }
  h += `|${sum}`;
  if (RoadBlocks.stamp === h) return RoadBlocks.list;
  const lines = [];
  for (const w of State.ways.values()) {
    const hw = w.tags && w.tags.highway;
    if (hw && !NOT_A_BLOCK_EDGE.has(hw)) lines.push(wayEvaluationPointsMixed(w));
  }
  // The roads meeting at a joined intersection each end at their own point;
  // tie those ends together at its centre.
  for (const ids of State.joinGroupIndex.values()) {
    const pts = ids.map(id => State.nodes.get(id)).filter(Boolean);
    if (pts.length < 2) continue;
    const c = { x: pts.reduce((s, p) => s + p.x, 0) / pts.length, y: pts.reduce((s, p) => s + p.y, 0) / pts.length };
    for (const p of pts) lines.push([p, c]);
  }
  RoadBlocks.list = AreaGeo.blocks(lines);
  RoadBlocks.stamp = h;
  return RoadBlocks.list;
}

// The smallest block of roads around a point, as a ring, or null.
function roadBlockAt(p) {
  const hit = roadBlocks().find(b => bboxContainsPoint(b.bbox, p) && AreaGeo.contains([[b.ring]], p)); // smallest first
  return hit ? hit.ring : null;
}
