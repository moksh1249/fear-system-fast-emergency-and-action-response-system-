"use strict";

/* ============================================================
   Polygon engine for areas (zones and jurisdictions)
   Loaded by BOTH pages, before areas.js. Pure geometry: knows nothing
   about the map, the DOM or State, so it also runs under node (see
   tests/area-geometry.test.js).

   A SHAPE is a list of parts; a part is [outer ring, hole, hole, ...];
   a ring is [{x,y}, ...] in metres without a repeated closing point.

   Neighbouring areas share borders, so nearly every operation here is
   the awkward case for polygon clipping: edges lying exactly on top of
   each other. Instead of nudging things by an epsilon, everything is
   rounded to a 1 cm grid and worked out in whole numbers:
     1. cut every edge wherever it meets another one,
     2. for each piece, work out which shapes lie on either side,
     3. keep the pieces where "in the result" changes across the edge,
     4. join those into rings.
   Coordinates up to ~400 km stay exact in a double.
   ============================================================ */

const AreaGeo = (() => {
  const GRID = 100;          // grid steps per metre (1 cm)
  const NEAR2 = 0.75 * 0.75; // a point this close to an edge (grid steps) lies on it
  const MIN_PART_M2 = 2;     // smaller leftovers are rounding crumbs, not land
  const MIN_WIDTH_M = 0.3;   // so are slivers thinner than this

  const cross = (ax, ay, bx, by, px, py) => (bx - ax) * (py - ay) - (by - ay) * (px - ax);

  function near(s, px, py) {
    if ((px === s.ax && py === s.ay) || (px === s.bx && py === s.by)) return false;
    const dx = s.bx - s.ax, dy = s.by - s.ay, l2 = dx * dx + dy * dy;
    const t = (px - s.ax) * dx + (py - s.ay) * dy;
    if (t <= 0 || t >= l2) return false;
    const c = cross(s.ax, s.ay, s.bx, s.by, px, py);
    return c * c <= NEAR2 * l2;
  }

  // Merge identical edges. `tags` is the set of shapes the edge bounds; a
  // shape that has the same edge twice does not have a border there at all.
  function dedupe(segs) {
    const m = new Map();
    for (const s of segs) {
      let { ax, ay, bx, by } = s;
      if (ax === bx && ay === by) continue;
      if (ax > bx || (ax === bx && ay > by)) { [ax, bx] = [bx, ax]; [ay, by] = [by, ay]; }
      const k = `${ax},${ay},${bx},${by}`;
      const e = m.get(k);
      if (!e) m.set(k, { ax, ay, bx, by, tags: new Set(s.tags) });
      else for (const t of s.tags) { if (e.tags.has(t)) e.tags.delete(t); else e.tags.add(t); }
    }
    const out = [];
    for (const e of m.values()) if (e.tags.size) out.push(e);
    return out;
  }

  // Cut every edge at every meeting point. Rounding a crossing to the grid
  // can bend an edge onto another one, hence the repeat until nothing moves.
  function splitAll(input) {
    let segs = dedupe(input);
    for (let pass = 0; pass < 40; pass++) {
      if (!segs.length) return segs;
      let len = 0;
      for (const s of segs) len += Math.max(s.bx - s.ax, Math.abs(s.by - s.ay));
      const cell = Math.max(200, Math.ceil((len / segs.length) * 1.5));
      const grid = new Map();
      const cuts = new Map();
      const cut = (i, x, y) => {
        const s = segs[i];
        if ((x === s.ax && y === s.ay) || (x === s.bx && y === s.by)) return;
        let c = cuts.get(i);
        if (!c) cuts.set(i, c = []);
        c.push([x, y]);
      };
      const test = (i, j) => {
        const s = segs[i], u = segs[j];
        if (Math.max(s.ax, u.ax) > Math.min(s.bx, u.bx) + 1) return;
        const sy0 = Math.min(s.ay, s.by), sy1 = Math.max(s.ay, s.by);
        const uy0 = Math.min(u.ay, u.by), uy1 = Math.max(u.ay, u.by);
        if (Math.max(sy0, uy0) > Math.min(sy1, uy1) + 1) return;
        let touched = false;
        if (near(s, u.ax, u.ay)) { cut(i, u.ax, u.ay); touched = true; }
        if (near(s, u.bx, u.by)) { cut(i, u.bx, u.by); touched = true; }
        if (near(u, s.ax, s.ay)) { cut(j, s.ax, s.ay); touched = true; }
        if (near(u, s.bx, s.by)) { cut(j, s.bx, s.by); touched = true; }
        if (touched) return;
        const d1 = cross(s.ax, s.ay, s.bx, s.by, u.ax, u.ay), d2 = cross(s.ax, s.ay, s.bx, s.by, u.bx, u.by);
        const d3 = cross(u.ax, u.ay, u.bx, u.by, s.ax, s.ay), d4 = cross(u.ax, u.ay, u.bx, u.by, s.bx, s.by);
        if (((d1 > 0 && d2 < 0) || (d1 < 0 && d2 > 0)) && ((d3 > 0 && d4 < 0) || (d3 < 0 && d4 > 0))) {
          const t = d3 / (d3 - d4);
          const x = Math.round(s.ax + (s.bx - s.ax) * t), y = Math.round(s.ay + (s.by - s.ay) * t);
          cut(i, x, y); cut(j, x, y);
        }
      };
      const seen = new Set();
      segs.forEach((s, i) => {
        // Walk the cells the edge actually passes through, column by column.
        const c0 = Math.floor((s.ax - 1) / cell), c1 = Math.floor((s.bx + 1) / cell);
        for (let c = c0; c <= c1; c++) {
          let y0, y1;
          if (s.bx === s.ax) { y0 = Math.min(s.ay, s.by); y1 = Math.max(s.ay, s.by); }
          else {
            const x0 = Math.max(s.ax, c * cell - 1), x1 = Math.min(s.bx, (c + 1) * cell + 1);
            const g = (s.by - s.ay) / (s.bx - s.ax);
            const ya = s.ay + (x0 - s.ax) * g, yb = s.ay + (x1 - s.ax) * g;
            y0 = Math.min(ya, yb); y1 = Math.max(ya, yb);
          }
          const r0 = Math.floor((y0 - 2) / cell), r1 = Math.floor((y1 + 2) / cell);
          for (let r = r0; r <= r1; r++) {
            const k = c * 4194304 + r;
            const b = grid.get(k);
            if (!b) { grid.set(k, [i]); continue; }
            for (const j of b) {
              const pk = j * segs.length + i;
              if (j === i || seen.has(pk)) continue;
              seen.add(pk);
              test(i, j);
            }
            b.push(i);
          }
        }
      });
      if (!cuts.size) return segs;
      const next = [];
      segs.forEach((s, i) => {
        const c = cuts.get(i);
        if (!c) { next.push(s); return; }
        const dx = s.bx - s.ax, dy = s.by - s.ay;
        c.sort((p, q) => (p[0] - q[0]) * dx + (p[1] - q[1]) * dy);
        let x = s.ax, y = s.ay;
        for (const [px, py] of [...c, [s.bx, s.by]]) {
          if (px === x && py === y) continue;
          next.push({ ax: x, ay: y, bx: px, by: py, tags: s.tags });
          x = px; y = py;
        }
      });
      segs = dedupe(next);
    }
    return segs;
  }

  function toSegs(shapes) {
    const segs = [];
    shapes.forEach((shape, tag) => {
      for (const part of shape) for (const ring of part) {
        const n = ring.length;
        for (let i = 0; i < n; i++) {
          const a = ring[i], b = ring[(i + 1) % n];
          segs.push({ ax: Math.round(a.x * GRID), ay: Math.round(a.y * GRID), bx: Math.round(b.x * GRID), by: Math.round(b.y * GRID), tags: [tag] });
        }
      }
    });
    return segs;
  }

  // Which shapes cover the ground just above an edge's midpoint (just right
  // of it, for a vertical edge): shoot a ray upwards and count borders.
  function coverFinder(segs) {
    let min = Infinity, max = -Infinity;
    for (const s of segs) { min = Math.min(min, s.ax); max = Math.max(max, s.bx); }
    const n = Math.max(1, Math.min(4096, segs.length));
    const w = Math.max(1, (max - min) / n);
    const cols = Array.from({ length: n + 1 }, () => []);
    const col = x => Math.max(0, Math.min(n, Math.floor((x - min) / w)));
    for (const s of segs) {
      if (s.ax === s.bx) continue;
      for (let c = col(s.ax); c <= col(s.bx); c++) cols[c].push(s);
    }
    return (e) => {
      const mx = e.ax + e.bx, my = e.ay + e.by; // doubled, so the midpoint is a whole number
      const inside = new Set();
      for (const f of cols[col(mx / 2)]) {
        if (f === e || 2 * f.ax > mx || 2 * f.bx <= mx) continue;
        if (cross(2 * f.ax, 2 * f.ay, 2 * f.bx, 2 * f.by, mx, my) >= 0) continue; // not above
        for (const t of f.tags) { if (inside.has(t)) inside.delete(t); else inside.add(t); }
      }
      return inside;
    };
  }

  const ringArea2 = r => {
    let a = 0;
    for (let i = 0, j = r.length - 1; i < r.length; j = i++) a += r[j][0] * r[i][1] - r[i][0] * r[j][1];
    return a;
  };

  // Follow directed edges (land on their left) into simple rings.
  function link(edges) {
    const out = new Map();
    edges.forEach((e, i) => {
      const k = `${e[0]},${e[1]}`;
      if (!out.has(k)) out.set(k, []);
      out.get(k).push(i);
    });
    const used = new Uint8Array(edges.length);
    const rings = [];
    for (let i = 0; i < edges.length; i++) {
      if (used[i]) continue;
      const path = [];
      let cur = i;
      while (!used[cur]) {
        used[cur] = 1;
        const e = edges[cur];
        path.push([e[0], e[1]]);
        const opts = (out.get(`${e[2]},${e[3]}`) || []).filter(o => !used[o]);
        if (!opts.length) break;
        if (opts.length === 1) { cur = opts[0]; continue; }
        // Sharpest left turn keeps each ring around its own piece of land.
        const dx = e[2] - e[0], dy = e[3] - e[1];
        let best = -Infinity;
        for (const o of opts) {
          const g = edges[o], gx = g[2] - g[0], gy = g[3] - g[1];
          const turn = Math.atan2(dx * gy - dy * gx, dx * gx + dy * gy);
          if (turn > best) { best = turn; cur = o; }
        }
      }
      // A ring that passes a point twice is really two rings touching there.
      const at = new Map(), stack = [];
      for (const p of path) {
        const k = `${p[0]},${p[1]}`;
        if (at.has(k)) {
          const cutAt = at.get(k);
          const loop = stack.splice(cutAt);
          for (const q of loop) at.delete(`${q[0]},${q[1]}`);
          if (loop.length > 2) rings.push(loop);
        }
        at.set(k, stack.length);
        stack.push(p);
      }
      if (stack.length > 2) rings.push(stack);
    }
    return rings;
  }

  // Drop points that sit on the straight line between their neighbours.
  function straighten(ring) {
    let r = ring, changed = true;
    while (changed && r.length > 3) {
      changed = false;
      const out = [];
      for (let i = 0; i < r.length; i++) {
        const a = out.length ? out[out.length - 1] : r[r.length - 1], b = r[i], c = r[(i + 1) % r.length];
        const dx = c[0] - a[0], dy = c[1] - a[1], l2 = dx * dx + dy * dy;
        const k = cross(a[0], a[1], c[0], c[1], b[0], b[1]);
        const t = (b[0] - a[0]) * dx + (b[1] - a[1]) * dy;
        if (l2 > 0 && t > 0 && t < l2 && k * k <= l2) { changed = true; continue; }
        out.push(b);
      }
      if (out.length < 3) return r;
      r = out;
    }
    return r;
  }

  const crumb = r => {
    const area = Math.abs(ringArea2(r)) / 2 / (GRID * GRID);
    let per = 0;
    for (let i = 0, j = r.length - 1; i < r.length; j = i++) per += Math.hypot(r[i][0] - r[j][0], r[i][1] - r[j][1]);
    return area < MIN_PART_M2 || (2 * area) / (per / GRID) < MIN_WIDTH_M;
  };

  const ringHas = (r, dx, dy) => { // dx,dy doubled
    let c = false;
    for (let i = 0, j = r.length - 1; i < r.length; j = i++) {
      const ay = 2 * r[j][1], by = 2 * r[i][1];
      if ((ay > dy) === (by > dy)) continue;
      const k = cross(2 * r[j][0], ay, 2 * r[i][0], by, dx, dy);
      if (by > ay ? k > 0 : k < 0) c = !c;
    }
    return c;
  };

  function assemble(rings) {
    const outers = [], holes = [];
    for (const r of rings) (ringArea2(r) > 0 ? outers : holes).push(r);
    const parts = outers.filter(r => !crumb(r)).map(r => ({ r, a: ringArea2(r), holes: [] }));
    parts.sort((p, q) => p.a - q.a);
    for (const h of holes) {
      if (crumb(h)) continue;
      const mx = h[0][0] + h[1][0], my = h[0][1] + h[1][1];
      const home = parts.find(p => p.a > -ringArea2(h) && ringHas(p.r, mx, my));
      if (home) home.holes.push(h);
    }
    const toM = r => straighten(r).map(p => ({ x: p[0] / GRID, y: p[1] / GRID }));
    return parts.reverse().map(p => [toM(p.r), ...p.holes.map(toM)]); // biggest part first
  }

  // The general operation: `keep(inside)` says whether ground covered by
  // exactly the shapes in the set `inside` (by index) is in the result.
  function overlay(shapes, keep) {
    const segs = splitAll(toSegs(shapes));
    if (!segs.length) return [];
    const cover = coverFinder(segs);
    const edges = [];
    for (const s of segs) {
      const a = cover(s);
      const b = new Set(a);
      for (const t of s.tags) { if (b.has(t)) b.delete(t); else b.add(t); }
      const inA = !!keep(a), inB = !!keep(b);
      if (inA === inB) continue;
      // `a` is the side above a left-to-right edge = its left; for a vertical
      // (upward) edge it is the right-hand side.
      const landLeft = s.ax === s.bx ? inB : inA;
      edges.push(landLeft ? [s.ax, s.ay, s.bx, s.by] : [s.bx, s.by, s.ax, s.ay]);
    }
    return assemble(link(edges));
  }

  const union = (...shapes) => overlay(shapes, s => s.size > 0);
  const difference = (a, ...rest) => overlay([a, ...rest], s => s.has(0) && s.size === 1);
  const intersection = (a, b) => overlay([a, b], s => s.size === 2);

  function ringAreaM2(ring) {
    let a = 0;
    for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) a += ring[j].x * ring[i].y - ring[i].x * ring[j].y;
    return Math.abs(a / 2);
  }
  const area = shape => shape.reduce((t, part) => t + part.reduce((s, r, i) => s + (i ? -1 : 1) * ringAreaM2(r), 0), 0);

  function bounds(shape) {
    const b = { minX: Infinity, minY: Infinity, maxX: -Infinity, maxY: -Infinity };
    for (const part of shape) for (const p of part[0]) {
      b.minX = Math.min(b.minX, p.x); b.maxX = Math.max(b.maxX, p.x);
      b.minY = Math.min(b.minY, p.y); b.maxY = Math.max(b.maxY, p.y);
    }
    return b;
  }
  const boundsMeet = (a, b) => a.minX <= b.maxX && b.minX <= a.maxX && a.minY <= b.maxY && b.minY <= a.maxY;

  function contains(shape, p) {
    let c = false;
    for (const part of shape) for (const r of part) {
      for (let i = 0, j = r.length - 1; i < r.length; j = i++) {
        if ((r[i].y > p.y) !== (r[j].y > p.y)
          && p.x < ((r[j].x - r[i].x) * (p.y - r[i].y)) / (r[j].y - r[i].y) + r[i].x) c = !c;
      }
    }
    return c;
  }

  function segDist(p, a, b) {
    const dx = b.x - a.x, dy = b.y - a.y, l2 = dx * dx + dy * dy;
    const t = l2 > 0 ? Math.max(0, Math.min(1, ((p.x - a.x) * dx + (p.y - a.y) * dy) / l2)) : 0;
    return Math.hypot(p.x - a.x - dx * t, p.y - a.y - dy * t);
  }
  function edgeDist(shape, p) {
    let d = Infinity;
    for (const part of shape) for (const r of part)
      for (let i = 0, j = r.length - 1; i < r.length; j = i++) d = Math.min(d, segDist(p, r[j], r[i]));
    return d;
  }

  // A point well inside the biggest part: its centroid when that is inside,
  // otherwise the roomiest spot found on a coarse-to-fine search.
  function insidePoint(shape) {
    const part = [shape[0]];
    const r = shape[0][0];
    const o = r[0];
    let a = 0, cx = 0, cy = 0;
    for (let i = 0, j = r.length - 1; i < r.length; j = i++) {
      const k = (r[j].x - o.x) * (r[i].y - o.y) - (r[i].x - o.x) * (r[j].y - o.y);
      a += k; cx += (r[j].x + r[i].x - 2 * o.x) * k; cy += (r[j].y + r[i].y - 2 * o.y) * k;
    }
    const c = a ? { x: o.x + cx / (3 * a), y: o.y + cy / (3 * a) } : { ...o };
    if (contains(part, c)) return c;
    const b = bounds(part);
    let best = null, bestD = -1, x0 = b.minX, y0 = b.minY, w = b.maxX - b.minX, h = b.maxY - b.minY;
    for (let round = 0; round < 4; round++) {
      const N = 14;
      for (let i = 0; i < N; i++) for (let j = 0; j < N; j++) {
        const p = { x: x0 + (w * (i + 0.5)) / N, y: y0 + (h * (j + 0.5)) / N };
        if (!contains(part, p)) continue;
        const d = edgeDist(part, p);
        if (d > bestD) { bestD = d; best = p; }
      }
      if (!best) continue;
      w /= 5; h /= 5; x0 = best.x - w / 2; y0 = best.y - h / 2;
    }
    return best || c;
  }

  // Every enclosed block of a street network, as rings. Dead ends are
  // trimmed first: they stick into a block without bounding it.
  function blocks(lines) {
    const raw = [];
    for (const l of lines) for (let i = 1; i < l.length; i++) {
      raw.push({ ax: Math.round(l[i - 1].x * GRID), ay: Math.round(l[i - 1].y * GRID), bx: Math.round(l[i].x * GRID), by: Math.round(l[i].y * GRID), tags: [raw.length] });
    }
    const segs = splitAll(raw);
    const nodes = new Map();
    const node = (x, y) => {
      const k = `${x},${y}`;
      let n = nodes.get(k);
      if (!n) nodes.set(k, n = { x, y, out: [] });
      return n;
    };
    const half = [];
    for (const s of segs) {
      const a = node(s.ax, s.ay), b = node(s.bx, s.by);
      const h = { from: a, to: b, live: true }, g = { from: b, to: a, live: true };
      h.twin = g; g.twin = h; a.out.push(h); b.out.push(g); half.push(h, g);
    }
    const queue = [...nodes.values()].filter(n => n.out.length === 1);
    while (queue.length) {
      const n = queue.pop();
      const h = n.out.find(e => e.live);
      if (!h || n.out.filter(e => e.live).length !== 1) continue;
      h.live = h.twin.live = false;
      if (h.to.out.filter(e => e.live).length === 1) queue.push(h.to);
    }
    for (const n of nodes.values()) {
      n.out = n.out.filter(e => e.live);
      n.out.sort((p, q) => Math.atan2(p.to.y - n.y, p.to.x - n.x) - Math.atan2(q.to.y - n.y, q.to.x - n.x));
      n.out.forEach((e, i) => { e.slot = i; });
    }
    const out = [];
    for (const start of half) {
      if (!start.live || start.done) continue;
      const pts = [];
      let h = start;
      do {
        h.done = true;
        pts.push([h.from.x, h.from.y]);
        const n = h.to; // next edge clockwise from the way back = hug the left side
        h = n.out[(h.twin.slot - 1 + n.out.length) % n.out.length];
      } while (h !== start);
      if (pts.length < 3 || ringArea2(pts) <= 0) continue;
      const ring = straighten(pts).map(p => ({ x: p[0] / GRID, y: p[1] / GRID }));
      out.push({ ring, bbox: bounds([[ring]]), area: ringAreaM2(ring) });
    }
    out.sort((p, q) => p.area - q.area);
    return out;
  }

  return { overlay, union, difference, intersection, area, bounds, boundsMeet, contains, edgeDist, insidePoint, blocks, segDist };
})();

if (typeof module !== "undefined") module.exports = AreaGeo;
