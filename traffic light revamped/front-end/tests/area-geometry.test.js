// node front-end/tests/area-geometry.test.js
"use strict";
const assert = require("assert");
const G = require("../js/areas/area-geometry.js");
let seed = 7;
const rnd = () => (seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648;
const sq = (x, y, w, h = w) => [[[{ x, y }, { x: x + w, y }, { x: x + w, y: y + h }, { x, y: y + h }]]];
const near = (a, b, tol, msg) => assert(Math.abs(a - b) <= tol, `${msg}: ${a} vs ${b}`);

// simple cases
near(G.area(G.union(sq(0, 0, 100), sq(50, 50, 100))), 17500, 1e-6, "union");
near(G.area(G.difference(sq(0, 0, 100), sq(50, 50, 100))), 7500, 1e-6, "difference");
near(G.area(G.intersection(sq(0, 0, 100), sq(50, 50, 100))), 2500, 1e-6, "intersection");
let s = G.difference(sq(0, 0, 100), sq(40, 40, 20));
assert.equal(s.length, 1); assert.equal(s[0].length, 2, "a zone drawn in the middle leaves a hole");
s = G.difference(sq(0, 0, 100), sq(40, -10, 20, 120));
assert.equal(s.length, 2, "a zone drawn right across leaves two parts");
s = G.union(sq(0, 0, 100), sq(100, 0, 100));
assert.equal(s.length, 1); assert.equal(s[0][0].length, 4, "joining along a shared border leaves no seam");
assert.equal(G.union(sq(0, 0, 100), sq(100, 100, 100)).length, 2, "touching at a corner stays two parts");
assert.equal(G.intersection(sq(0, 0, 100), sq(100, 0, 100)).length, 0);
assert.equal(G.difference(sq(0, 0, 100), sq(-1, -1, 200)).length, 0);
s = G.difference(sq(0, 0, 100), sq(0, 40, 20)); near(G.area(s), 9600, 1e-6, "bite from the edge");
s = G.difference(sq(0, 0, 90), sq(30, 30, 30), sq(0, 0, 30)); // hole touching at a corner
near(G.area(s), 8100 - 900 - 900, 1e-6, "hole touching a notch");
// bow tie drawn by hand
near(G.area(G.union([[[{ x: 0, y: 0 }, { x: 100, y: 100 }, { x: 100, y: 0 }, { x: 0, y: 100 }]]])), 5000, 1, "bow tie");

// random shapes: areas must add up, results must not overlap, land must be where it should
const blob = (cx, cy, r, n) => [[Array.from({ length: n }, (_, i) => {
  const a = (i / n) * Math.PI * 2, q = r * (0.4 + 0.6 * rnd());
  return { x: cx + q * Math.cos(a), y: cy + q * Math.sin(a) };
})]];
let checks = 0;
for (let k = 0; k < 3000; k++) {
  const big = k % 3 ? 300 : 20000, off = k % 3 ? 0 : -25000;
  const pt = () => off + (rnd() - 0.5) * big;
  let a = blob(pt(), pt(), big * 0.5, 3 + Math.floor(rnd() * 20));
  let b = blob(pt(), pt(), big * 0.5, 3 + Math.floor(rnd() * 20));
  if (k % 4 === 1) b = G.difference(b, a);           // shares a's border exactly
  if (k % 4 === 2) a = G.union(a, b);                // contains b, sharing parts of its border
  const u = G.union(a, b), i = G.intersection(a, b), d = G.difference(a, b), e = G.difference(b, a);
  const A = G.area(G.union(a)), B = G.area(G.union(b)), tol = 4 + big * 0.35;
  near(G.area(u) + G.area(i), A + B, tol, `#${k} inclusion-exclusion`);
  near(G.area(d) + G.area(i), A, tol, `#${k} a = (a-b)+(a∩b)`);
  near(G.area(d) + G.area(e) + G.area(i), G.area(u), tol, `#${k} pieces make the union`);
  assert.equal(G.intersection(d, b).length, 0, `#${k} what is left still overlaps the cutter`);
  for (let t = 0; t < 12; t++) {
    const p = { x: pt(), y: pt() };
    if (Math.min(G.edgeDist(a, p) || 9, G.edgeDist(b, p)) < 0.4) continue;
    const ia = a.length && G.contains(a, p), ib = b.length && G.contains(b, p);
    assert.equal(G.contains(u, p), !!(ia || ib)); assert.equal(G.contains(d, p), !!(ia && !ib)); assert.equal(G.contains(i, p), !!(ia && ib));
    checks++;
  }
}
// a long editing session: 400 zones cut into one sheet stay a perfect tiling
let sheet = sq(0, 0, 5000), tiles = [];
for (let k = 0; k < 400; k++) {
  const c = G.intersection(blob(rnd() * 5000, rnd() * 5000, 100 + rnd() * 500, 4 + Math.floor(rnd() * 8)), sq(0, 0, 5000));
  if (!c.length) continue;
  tiles = tiles.map(t => G.difference(t, c)).filter(t => t.length);
  tiles.push(c);
}
const left = G.difference(sheet, ...tiles);
const sum = tiles.reduce((t, z) => t + G.area(z), G.area(left));
near(sum, 25e6, 3000, "tiling");
// blocks: a 3x3 street grid with a dead end sticking into one block
const lines = [];
for (let i = 0; i <= 3; i++) { lines.push([{ x: 0, y: i * 100 }, { x: 300, y: i * 100 }], [{ x: i * 100, y: 0 }, { x: i * 100, y: 300 }]); }
lines.push([{ x: 150, y: 100 }, { x: 150, y: 160 }]);
const bl = G.blocks(lines);
assert.equal(bl.length, 9); for (const b of bl) near(b.area, 10000, 1e-6, "block");
const c = [[[{ x: 0, y: 0 }, { x: 100, y: 0 }, { x: 100, y: 10 }, { x: 10, y: 10 }, { x: 10, y: 90 }, { x: 100, y: 90 }, { x: 100, y: 100 }, { x: 0, y: 100 }]]];
assert(G.contains(c, G.insidePoint(c)), "label point of a C shape is inside it");
console.log(`area geometry: all passed (3000 random pairs, ${checks} point checks, ${tiles.length} tiles)`);
