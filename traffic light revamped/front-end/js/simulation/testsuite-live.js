// Live view of one running simulation of a test run (testsuite-live.html?run=…&sim=…).
//
// The simulations run many times faster than real time and without a screen.
// While this page is open it keeps asking serve.py for a look
// (/api/testsuite/live), which makes the simulation save the next few seconds
// of its traffic: a clip of up to 10 simulated seconds, half a second (SUMO: a
// second) between frames, described in backend/engine/traffic/live_view.hpp.
// The page plays a clip, smoothly, then goes on with the newest one. At real
// speed the test meanwhile gets ahead, so the clock jumps between clips.
(function () {
  "use strict";
  const $ = id => document.getElementById(id);
  const params = new URLSearchParams(location.search);
  const run = params.get("run") || "";
  let sim = params.get("sim") || "";
  const MODE = { default: "Fixed timings", emergency: "Fixed + emergency priority", density: "Adaptive + emergency priority", nco: "FEAR-NCO", planner: "FEAR-NCO full planner" };
  const ENGINE = { fear: "FEAR engine", sumo: "SUMO" };
  const SIZE = VehicleArt.SIZE;
  const TYPE_COLOUR = { car: "#4361ee", motorcycle: "#b5179e", bus: "#f77f00", truck: "#8a6d3b", ambulance: "#ef476f", firetruck: "#c1121f", police: "#118ab2" };
  const SPEED = [[0.5, "#ef476f", "Standing still"], [10 / 3.6, "#f77f00", "Slower than 10 km/h"], [Infinity, "#06a77d", "Moving"]];
  const LAMP = { G: "#06d6a0", Y: "#ffd166", R: "#ef476f" };
  const NOT_DRIVEN = new Set(["footway", "steps", "path", "track", "construction", "cycleway", "pedestrian", "corridor", "proposed"]);
  const num = v => Math.round(v).toLocaleString();
  const clock = (t, sec) => { const s = Math.floor(5 * 3600 + t), p = v => String(v).padStart(2, "0"); return `${p(Math.floor(s / 3600) % 24)}:${p(Math.floor(s / 60) % 60)}${sec ? ":" + p(s % 60) : ""}`; };
  const say = (text, link, label) => {
    const m = $("message");
    m.textContent = text;
    if (link) { const a = document.createElement("a"); a.href = link; a.textContent = label; m.append(" ", a); }
  };
  const simName = s => `${ENGINE[s.engine] || s.engine}: ${MODE[s.mode] || s.mode}`;

  // ---- map ----
  const canvas = $("map"), ctx = canvas.getContext("2d");
  const base = document.createElement("canvas"), bctx = base.getContext("2d"); // roads, redrawn only when the view moves
  const view = { scale: 1, x: 0, y: 0 };
  let roads = [], buildings = [], box = null, W = 0, H = 0, dpr = 1, stale = true, whole = true; // whole: the view still shows the whole map
  const sx = x => W / 2 + (x - view.x) * view.scale, sy = y => H / 2 - (y - view.y) * view.scale;

  function resize() {
    const r = $("stage").getBoundingClientRect();
    dpr = window.devicePixelRatio || 1; W = r.width; H = r.height;
    for (const c of [canvas, base]) { c.width = Math.round(W * dpr); c.height = Math.round(H * dpr); }
    stale = true;
    if (whole) fit();
  }
  function fit() {
    if (!box) return;
    view.scale = Math.min(W / (box.x1 - box.x0), H / (box.y1 - box.y0)) * 0.96;
    view.x = (box.x0 + box.x1) / 2; view.y = (box.y0 + box.y1) / 2;
    stale = whole = true;
  }
  function zoom(by, px = W / 2, py = H / 2) {
    const wx = view.x + (px - W / 2) / view.scale, wy = view.y - (py - H / 2) / view.scale;
    whole = false;
    view.scale = Math.min(40, Math.max(0.02, view.scale * by));
    view.x = wx - (px - W / 2) / view.scale; view.y = wy + (py - H / 2) / view.scale;
    stale = true;
  }

  async function loadMap() {
    const res = await fetch(`/testsuite-results/${encodeURIComponent(run)}/map_data.json`);
    if (!res.ok) throw new Error("This test run's map was not found.");
    const m = await res.json();
    const drawn = [];
    for (const w of m.ways) {
      const hw = (w.tags || {}).highway;
      if (!hw || NOT_DRIVEN.has(hw)) continue;
      const pts = (w.nodes || []).map(n => m.nodes[n]).filter(Boolean);
      if (pts.length < 2) continue;
      const t = w.tags, path = new Float32Array(pts.length * 2);
      let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
      pts.forEach((p, i) => { path[2 * i] = p.x; path[2 * i + 1] = p.y; x0 = Math.min(x0, p.x); x1 = Math.max(x1, p.x); y0 = Math.min(y0, p.y); y1 = Math.max(y1, p.y); });
      drawn.push({ path, x0, x1, y0, y1, width: (parseInt(t.lanes, 10) || 1) * (parseFloat(t.lane_width) || 3.2), big: /^(motorway|trunk|primary|secondary)/.test(hw), over: t.bridge === "yes" || +t.layer > 0, name: t.name || "" });
    }
    roads = drawn.sort((a, b) => a.over - b.over);
    buildings = (Array.isArray(m.buildings) ? m.buildings : Object.values(m.buildings || {})).map(b => b.polygon).filter(p => p && p.length > 2);
    box = roads.reduce((b, r) => ({ x0: Math.min(b.x0, r.x0), x1: Math.max(b.x1, r.x1), y0: Math.min(b.y0, r.y0), y1: Math.max(b.y1, r.y1) }), { x0: Infinity, x1: -Infinity, y0: Infinity, y1: -Infinity });
    fit();
  }

  function drawBase() {
    stale = false;
    bctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    bctx.fillStyle = "#f5f0e8"; bctx.fillRect(0, 0, W, H);
    const pad = 20 / view.scale, x0 = view.x - W / 2 / view.scale - pad, x1 = view.x + W / 2 / view.scale + pad, y0 = view.y - H / 2 / view.scale - pad, y1 = view.y + H / 2 / view.scale + pad;
    if (view.scale > 0.35) {
      bctx.fillStyle = "#e6dfd2"; bctx.beginPath();
      for (const p of buildings) {
        if (p[0].x < x0 - 200 || p[0].x > x1 + 200 || p[0].y < y0 - 200 || p[0].y > y1 + 200) continue;
        p.forEach((q, i) => i ? bctx.lineTo(sx(q.x), sy(q.y)) : bctx.moveTo(sx(q.x), sy(q.y)));
        bctx.closePath();
      }
      bctx.fill();
    }
    const seen = roads.filter(r => r.x1 > x0 && r.x0 < x1 && r.y1 > y0 && r.y0 < y1);
    bctx.lineCap = bctx.lineJoin = "round";
    const line = r => { bctx.beginPath(); for (let i = 0; i < r.path.length; i += 2) i ? bctx.lineTo(sx(r.path[i]), sy(r.path[i + 1])) : bctx.moveTo(sx(r.path[0]), sy(r.path[1])); bctx.stroke(); };
    for (const over of [false, true]) {
      const layer = seen.filter(r => r.over === over);
      if (view.scale > 0.8) { bctx.strokeStyle = "#8f879c"; for (const r of layer) { bctx.lineWidth = r.width * view.scale + 2; line(r); } }
      for (const r of layer) { bctx.strokeStyle = view.scale > 0.8 ? "#d5cfdb" : r.big ? "#a79fb5" : "#cfc7d6"; bctx.lineWidth = Math.max(r.big ? 1.8 : 0.9, r.width * view.scale); line(r); }
    }
  }

  // ---- clips ----
  let clip = null, next = null, at = 0, lastTick = 0, waiting = false, pace = null, lastClip = null, after = "", ended = false;

  function unpack(buf) {
    const d = new DataView(buf), size = d.getUint32(0, true);
    const head = JSON.parse(new TextDecoder().decode(new Uint8Array(buf, 4, size)));
    let p = 4 + size;
    const frames = head.frames.map(f => {
      const n = f.n, o = { t: f.t, n, lights: f.lights, id: new Int32Array(n), x: new Float32Array(n), y: new Float32Array(n), h: new Float32Array(n), v: new Float32Array(n), type: new Uint8Array(n), row: new Map() };
      for (let i = 0; i < n; i++, p += 16) {
        o.id[i] = d.getInt32(p, true); o.x[i] = d.getFloat32(p + 4, true); o.y[i] = d.getFloat32(p + 8, true);
        o.h[i] = d.getInt16(p + 12, true) / 10000; o.v[i] = d.getUint8(p + 14) / 4; o.type[i] = d.getUint8(p + 15);
        o.row.set(o.id[i], i);
      }
      return o;
    });
    return { types: head.types, lights: head.lights, frames, t0: frames[0].t, t1: frames[frames.length - 1].t, at: performance.now() };
  }

  async function ask() {
    if (waiting || next || ended || document.hidden) return;
    waiting = true;
    const forSim = sim;
    try {
      const res = await fetch(`/api/testsuite/live?run=${encodeURIComponent(run)}&sim=${encodeURIComponent(sim)}&after=${after}`);
      if (forSim !== sim) return;
      if (res.status === 410) { ended = true; await explainEnd(); return; }
      if (res.status === 404) { ended = true; say("The control room server was started before the live view was added. Close it and start it again, then reload this page."); return; }
      if (res.status !== 200) return; // not ready yet
      const id = res.headers.get("X-Clip"), got = unpack(await res.arrayBuffer());
      if (forSim !== sim) return;
      after = id;
      if (lastClip && got.t0 > lastClip.t0) pace = (got.t0 - lastClip.t0) / Math.max(0.2, (got.at - lastClip.at) / 1000);
      lastClip = got;
      next = got;
      if (!clip) advanceClip();
      say("");
    } catch (_) {
      say("The control room server isn't answering. Trying again…");
    } finally { waiting = false; }
  }
  function advanceClip() { if (next) { clip = next; next = null; at = clip.t0; } }
  function restart() { clip = next = lastClip = pace = null; after = ""; ended = false; picked = null; say("Waiting for the simulation…"); $("clock").textContent = "--:--:--"; ask(); refresh(); }

  async function explainEnd() {
    const data = await (await fetch("/api/testsuite/runs")).json().catch(() => ({}));
    const r = (data.runs || []).find(x => x.id === run), active = data.active && data.active.id === run ? data.active : null;
    if (active) say(active.phase === "simulating" ? "This simulation has reached the end of its day. Choose another one above." : "The simulations are over. Working out the results…");
    else if (r && r.hasDashboard) say("This test run is over.", `/testsuite-results/${encodeURIComponent(run)}/dashboard.html`, "See its results");
    else say("This simulation is not running.");
    if (active) setTimeout(() => { if (ended) explainEnd(); }, 5000);
  }

  // ---- drawing ----
  let picked = null;
  const speedColour = v => SPEED.find(s => v < s[0])[1];

  function where(t) { // the frames around time t, and how far between them
    const f = clip.frames;
    let k = 0;
    while (k + 2 < f.length && f[k + 1].t <= t) k++;
    const a = f[k], b = f[Math.min(k + 1, f.length - 1)];
    return [a, b, b.t > a.t ? Math.min(1, Math.max(0, (t - a.t) / (b.t - a.t))) : 0];
  }

  function draw(now) {
    requestAnimationFrame(draw);
    const dt = Math.min(0.25, (now - lastTick) / 1000); lastTick = now;
    if (clip) {
      // "As fast as the test runs": a clip is played in the time it took to get.
      const rate = +$("rate").value || Math.max(1, Math.min(60, (clip.t1 - clip.t0) / 1.3));
      at += dt * rate;
      const left = (clip.t1 - at) / rate;
      if (at >= clip.t1) { if (next) advanceClip(); else at = clip.t1; }
      if (left < 2.5 && !next && !waiting && now - lastAsk > 250) { lastAsk = now; ask(); }
    } else if (now - lastAsk > 400) { lastAsk = now; ask(); }

    if (clip && picked) { // keep the chosen vehicle in the middle
      const [a, b, s] = where(at), i = a.row.get(picked.id), j = b.row.get(picked.id);
      if (i !== undefined) {
        const k = j === undefined ? i : j, to = j === undefined ? a : b;
        const x = a.x[i] + (to.x[k] - a.x[i]) * s, y = a.y[i] + (to.y[k] - a.y[i]) * s;
        if (Math.abs(x - view.x) + Math.abs(y - view.y) > 0.01) { view.x = x; view.y = y; stale = true; }
      }
    }
    if (stale) drawBase();
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.drawImage(base, 0, 0);
    if (!clip) return;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const [a, b, s] = where(at), look = $("colour").value, byType = look !== "speed", big = view.scale > 1.2, flash = Math.floor(now / 300) % 2;

    if (view.scale > 0.12) clip.lights.forEach(([x, y, dx, dy], k) => {
      const px = sx(x), py = sy(y);
      if (px < -20 || py < -20 || px > W + 20 || py > H + 20) return;
      const c = LAMP[a.lights[k]] || "#888";
      if (big) { // a bar across the lane, at the stop line
        const half = 3 * view.scale;
        ctx.strokeStyle = "#1a1a2e"; ctx.lineWidth = Math.max(4, 1.2 * view.scale); ctx.lineCap = "butt";
        const nx = -dy, ny = dx, cx = x + nx * 3, cy = y + ny * 3; // traffic keeps left
        const line = () => { ctx.beginPath(); ctx.moveTo(sx(cx) - nx * half, sy(cy) + ny * half); ctx.lineTo(sx(cx) + nx * half, sy(cy) - ny * half); ctx.stroke(); };
        line(); ctx.strokeStyle = c; ctx.lineWidth -= 2; line();
      } else { ctx.fillStyle = c; ctx.strokeStyle = "#1a1a2e"; ctx.lineWidth = 1; ctx.beginPath(); ctx.arc(px, py, 2.6, 0, 7); ctx.fill(); ctx.stroke(); }
    });

    for (let i = 0; i < a.n; i++) {
      const j = b.row.get(a.id[i]);
      let x = a.x[i], y = a.y[i], h = a.h[i];
      if (j !== undefined) {
        const mx = b.x[j] - x, my = b.y[j] - y;
        if (mx * mx + my * my < 3600) { // (moved on past a standoff: no gliding across the map)
          x += mx * s; y += my * s;
          let turn = b.h[j] - h; if (turn > Math.PI) turn -= 2 * Math.PI; else if (turn < -Math.PI) turn += 2 * Math.PI;
          h += turn * s;
        }
      }
      const px = sx(x), py = sy(y);
      if (px < -30 || py < -30 || px > W + 30 || py > H + 30) continue;
      const type = clip.types[a.type[i] & 127], siren = a.type[i] & 128, colour = byType ? TYPE_COLOUR[type] || "#4361ee" : speedColour(a.v[i]);
      if (big) {
        if (VehicleArt.visible(view.scale)) VehicleArt.draw(ctx, type, px, py, -h, view.scale, { paint: look === "real" ? VehicleArt.paintOf(type, a.id[i]) : colour, flash: siren ? 1 + flash : 0, dpr });
        else {
        const [l, w] = SIZE[type] || SIZE.car, L = l * view.scale, D = Math.max(2.5, w * view.scale);
        ctx.save(); ctx.translate(px, py); ctx.rotate(-h);
        ctx.fillStyle = colour; ctx.strokeStyle = "#1a1a2e"; ctx.lineWidth = 0.8;
        ctx.beginPath(); ctx.rect(-L / 2, -D / 2, L, D); ctx.fill(); ctx.stroke();
        ctx.restore();
        }
      } else {
        const r = Math.max(1.5, Math.min(3, 2.2 * Math.sqrt(view.scale / 0.3)));
        ctx.fillStyle = colour; ctx.fillRect(px - r, py - r, 2 * r, 2 * r);
      }
      if (siren) {
        const r = Math.max(7, 5 * view.scale);
        ctx.strokeStyle = flash ? "#4361ee" : "#ef476f"; ctx.lineWidth = 3;
        ctx.beginPath(); ctx.arc(px, py, r, 0, 7); ctx.stroke();
      }
      if (picked && picked.id === a.id[i]) { ctx.strokeStyle = "#1a1a2e"; ctx.lineWidth = 3; ctx.beginPath(); ctx.arc(px, py, Math.max(12, 6 * view.scale), 0, 7); ctx.stroke(); }
    }
    if (now - lastFigures > 400) { lastFigures = now; figures(a); }
  }
  let lastAsk = 0, lastFigures = 0;

  // ---- figures ----
  const fill = (dl, rows) => dl.replaceChildren(...rows.flatMap(([k, v]) => { const a = document.createElement("dt"), b = document.createElement("dd"); a.textContent = k; b.textContent = v; return [a, b]; }));
  let status = null;

  function figures(f) {
    let sum = 0, still = 0, slow = 0, sirens = 0;
    for (let i = 0; i < f.n; i++) { sum += f.v[i]; if (f.v[i] < 0.5) still++; if (f.v[i] < 10 / 3.6) slow++; if (f.type[i] & 128) sirens++; }
    const share = v => f.n ? `${num(100 * v / f.n)}%` : "–";
    $("clock").textContent = clock(at, true);
    fill($("figures"), [["Vehicles on the road", num(f.n)], ["Average speed", f.n ? `${(sum / f.n * 3.6).toFixed(1)} km/h` : "–"], ["Standing still", share(still)], ["Slower than 10 km/h", share(slow)],
      ["On an emergency", num(sirens)], ...(status ? [["Trips finished", num(status.completed || 0)], ["Waiting to leave", num(status.waiting || 0)]] : [])]);
    $("pace").textContent = pace ? `The test runs at about ${pace >= 10 ? num(pace) : pace.toFixed(1)}× real time` : "";
    $("picked").hidden = !picked;
    if (picked) {
      const i = f.row.get(picked.id);
      if (i === undefined) fill($("pickedFigures"), [["Trip", `#${picked.id}`], ["Now", "has left the road"]]);
      else fill($("pickedFigures"), [["Trip", `#${picked.id}`], ["Vehicle", clip.types[f.type[i] & 127]], ["Speed", `${(f.v[i] * 3.6).toFixed(0)} km/h`], ["On an emergency", f.type[i] & 128 ? "yes" : "no"]]);
    }
  }

  function legend() {
    const rows = $("colour").value === "real" ? [] : $("colour").value === "type" ? Object.entries(TYPE_COLOUR).map(([k, c]) => [c, k[0].toUpperCase() + k.slice(1)]) : SPEED.map(s => [s[1], s[2]]);
    const item = (c, text, cls) => { const li = document.createElement("li"), i = document.createElement("i"); i.style.background = c; if (cls) i.className = cls; li.append(i, text); return li; };
    $("legend").replaceChildren(...rows.map(r => item(...r)), item("linear-gradient(90deg,#4361ee 50%,#ef476f 50%)", "Flashing ring: on an emergency"),
      item(LAMP.G, "Green light", "lamp"), item(LAMP.Y, "Yellow light", "lamp"), item(LAMP.R, "Red light", "lamp"));
  }

  function chart(svg, note, xs, ys, colour, text) {
    if (xs.length < 2) { note.textContent = "Not enough of the day yet"; return; }
    const top = Math.max(1, ...ys), x0 = xs[0], x1 = xs[xs.length - 1];
    const pts = xs.map((x, i) => `${(260 * (x - x0) / (x1 - x0)).toFixed(1)},${(66 - 62 * ys[i] / top).toFixed(1)}`).join(" ");
    svg.innerHTML = `<polyline points="${pts}" fill="none" stroke="${colour}" stroke-width="2" vector-effect="non-scaling-stroke"/>`;
    note.textContent = `${clock(x0)} to ${clock(x1)} · ${text(ys)}`;
  }

  async function refresh() { // the list of simulations, the totals and the charts
    try {
      const a = (await (await fetch("/api/testsuite/status")).json()).active;
      const modes = a && a.id === run ? (a.progress || {}).modes || {} : {};
      const keys = Object.keys(modes), sel = $("sim");
      if (keys.length) {
        if (!modes[sim]) sim = keys.find(k => modes[k].running) || keys[0];
        const label = k => simName(modes[k]) + (modes[k].running ? "" : " (finished)");
        if (keys.map(label).join() !== [...sel.options].map(o => o.textContent).join())
          sel.replaceChildren(...keys.map(k => new Option(label(k), k)));
        sel.value = sim;
        status = modes[sim];
        $("title").textContent = simName(status);
        document.title = `Live · ${simName(status)}`;
        const csv = await (await fetch(`/testsuite-results/${encodeURIComponent(run)}/${status.folder}/timeseries.csv`)).text();
        const rows = csv.trim().split("\n").slice(1).map(l => l.split(",").map(Number)).filter(r => r.length === 8);
        const every = Math.max(1, Math.ceil(rows.length / 260)), some = rows.filter((_, i) => i % every === 0 || i === rows.length - 1);
        chart($("chartRoad"), $("chartRoadNote"), some.map(r => r[0]), some.map(r => r[1]), "#4361ee", y => `most: ${num(Math.max(...y))}, now: ${num(y[y.length - 1])}`);
        chart($("chartSpeed"), $("chartSpeedNote"), some.map(r => r[0]), some.map(r => r[3]), "#06a77d", y => `now: ${y[y.length - 1].toFixed(1)}`);
      }
    } catch (_) { /* the server may be busy: next time */ }
  }

  // ---- controls ----
  $("sim").addEventListener("change", () => {
    sim = $("sim").value;
    history.replaceState(null, "", `?run=${encodeURIComponent(run)}&sim=${encodeURIComponent(sim)}`);
    restart();
  });
  $("colour").addEventListener("change", legend);
  $("fit").addEventListener("click", () => { picked = null; fit(); });
  $("zoomIn").addEventListener("click", () => zoom(1.5));
  $("zoomOut").addEventListener("click", () => zoom(1 / 1.5));
  $("unpick").addEventListener("click", () => { picked = null; $("picked").hidden = true; });
  window.addEventListener("resize", resize);

  const fingers = new Map();
  let moved = 0;
  canvas.addEventListener("pointerdown", e => { canvas.setPointerCapture(e.pointerId); fingers.set(e.pointerId, { x: e.offsetX, y: e.offsetY }); if (fingers.size === 1) moved = 0; canvas.classList.add("moving"); });
  canvas.addEventListener("pointermove", e => {
    const p = fingers.get(e.pointerId);
    if (!p) return;
    const other = [...fingers.entries()].find(([id]) => id !== e.pointerId);
    const dx = (e.offsetX - p.x) / fingers.size, dy = (e.offsetY - p.y) / fingers.size;
    if (other) zoom(Math.hypot(e.offsetX - other[1].x, e.offsetY - other[1].y) / Math.max(1, Math.hypot(p.x - other[1].x, p.y - other[1].y)), (e.offsetX + other[1].x) / 2, (e.offsetY + other[1].y) / 2);
    moved += Math.abs(dx) + Math.abs(dy);
    if (moved > 4) { view.x -= dx / view.scale; view.y += dy / view.scale; picked = null; stale = true; whole = false; }
    p.x = e.offsetX; p.y = e.offsetY;
  });
  const up = e => {
    if (!fingers.delete(e.pointerId)) return;
    if (!fingers.size) canvas.classList.remove("moving");
    if (e.type === "pointerup" && moved <= 4 && clip) { // a click: the nearest vehicle
      const [f] = where(at);
      let best = 15 * 15, id = null;
      for (let i = 0; i < f.n; i++) { const d = (sx(f.x[i]) - e.offsetX) ** 2 + (sy(f.y[i]) - e.offsetY) ** 2; if (d < best) { best = d; id = f.id[i]; } }
      picked = id === null ? null : { id };
      if (picked) whole = false;
      if (picked && view.scale < 2.5) { view.scale = 2.5; stale = true; }
      lastFigures = 0;
    }
  };
  canvas.addEventListener("pointerup", up);
  canvas.addEventListener("pointercancel", up);
  canvas.addEventListener("wheel", e => {
    e.preventDefault();
    // A mouse wheel and a pinch zoom; two fingers on a touchpad move the map.
    const step = e.deltaMode ? e.deltaY * 30 : e.deltaY;
    if (e.ctrlKey || e.deltaMode || (!e.deltaX && Math.abs(e.deltaY) >= 50 && Number.isInteger(e.deltaY))) zoom(Math.exp(-step * (e.ctrlKey ? 0.01 : 0.002)), e.offsetX, e.offsetY);
    else { view.x += e.deltaX / view.scale; view.y -= e.deltaY / view.scale; picked = null; stale = true; whole = false; }
  }, { passive: false });

  (async () => {
    resize(); legend();
    try { await loadMap(); } catch (e) { say(e.message); return; }
    await refresh();
    restart();
    requestAnimationFrame(t => { lastTick = t; draw(t); });
    setInterval(refresh, 5000);
  })();
})();
