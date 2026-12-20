"use strict";

/* ============================================================
   What the vehicles look like, seen from above. Used by the live
   simulation on the map (sim-client.js) and the test suite's live view
   (testsuite-live.js).

   Each kind is drawn once, in metres with its front towards +x, onto a small
   picture per size and paint colour; the map then only places pictures, so
   thousands of vehicles cost little. Zoomed out, where a car is a few pixels
   long, the pages draw plain blocks instead (see VehicleArt.visible).
   ============================================================ */

const VehicleArt = (() => {
  const INK = "#1a1a2e", GLASS = "#2b3a55", LAMP = "#fff3b0", TAIL = "#e5383b";
  // Usual size in metres. A vehicle's own length and width stretch its picture a little.
  const SIZE = { car: [4.5, 1.8], motorcycle: [2.1, 0.85], bus: [10.5, 2.5], truck: [8, 2.4], ambulance: [6, 2.1], firetruck: [9.5, 2.5], police: [4.8, 1.9] };
  // Cars, motorcycles, buses and trucks come in several colours; the vehicle's number picks one.
  const PAINT = {
    car: ["#f8f9fa", "#c9ced6", "#e63946", "#3a86ff", "#495057", "#f8f9fa", "#8d99ae", "#2a9d8f", "#f4a261", "#1d3557", "#c9ced6", "#a4161a"],
    motorcycle: ["#e63946", "#343a40", "#3a86ff", "#343a40", "#f77f00", "#6a4c93"],
    bus: ["#f4a300", "#2a9d8f", "#e76f51", "#f4a300"],
    truck: ["#e07a3f", "#3d5a80", "#e9b44c", "#6a994e"],
    ambulance: ["#ffffff"], firetruck: ["#d00000"], police: ["#14213d"],
  };
  const MARGIN = 1.5;                 // metres around the body, for mirrors and the glow of the light bar
  const DETAIL = [4, 8, 16, 32, 64, 128];  // picture sizes, pixels per metre

  const box = (g, x, y, w, h, r, fill) => { g.beginPath(); g.roundRect(x, y, w, h, r); if (fill) { g.fillStyle = fill; g.fill(); } };
  const outline = (g, w = 0.12) => { g.strokeStyle = INK; g.lineWidth = w; g.stroke(); };
  // A body: painted, with `inside` drawn on it but not beyond its edge, then outlined.
  function body(g, path, paint, w, inside) {
    g.fillStyle = paint; g.fill(path);
    g.save(); g.clip(path); inside(); g.restore();
    g.strokeStyle = INK; g.lineWidth = w; g.stroke(path);
  }
  const rounded = (x, y, w, h, r) => { const p = new Path2D(); p.roundRect(x, y, w, h, r); return p; };
  const both = fn => { fn(1); fn(-1); }; // the same on the left and the right side

  function lights(g, front, rear, y) {
    both(s => { box(g, front - 0.28, s * y - 0.2, 0.26, 0.4, 0.1, LAMP); box(g, rear + 0.03, s * y - 0.22, 0.16, 0.44, 0.05, TAIL); });
  }
  function wheels(g, xs, half, len = 0.62) {
    both(s => { for (const x of xs) box(g, x - len / 2, s * half - 0.13, len, 0.26, 0.08, INK); });
  }

  // A saloon: bonnet, glasshouse with the roof in the middle, boot.
  function saloon(g, L, W, paint, roof) {
    const l = L / 2, w = W / 2;
    wheels(g, [l * 0.6, -l * 0.6], w - 0.02);
    both(s => { g.beginPath(); g.ellipse(l * 0.26, s * (w + 0.1), 0.1, 0.16, s * 0.5, 0, 7); g.fillStyle = paint; g.fill(); outline(g, 0.07); });
    const p = new Path2D(); // narrower at the nose than at the tail
    p.moveTo(-l + 0.3, -w); p.lineTo(l * 0.45, -w);
    p.bezierCurveTo(l * 0.85, -w, l, -w * 0.8, l, 0);
    p.bezierCurveTo(l, w * 0.8, l * 0.85, w, l * 0.45, w);
    p.lineTo(-l + 0.3, w); p.quadraticCurveTo(-l, w, -l, w * 0.55); p.lineTo(-l, -w * 0.55); p.quadraticCurveTo(-l, -w, -l + 0.3, -w);
    p.closePath();
    body(g, p, paint, 0.13, () => lights(g, l, -l, w * 0.62));
    g.strokeStyle = "rgba(26,26,46,.28)"; g.lineWidth = 0.06; // bonnet lines
    both(s => { g.beginPath(); g.moveTo(l * 0.42, s * w * 0.58); g.lineTo(l * 0.86, s * w * 0.42); g.stroke(); });
    g.beginPath(); // glass all round ...
    g.moveTo(l * 0.4, -w * 0.62); g.quadraticCurveTo(l * 0.5, 0, l * 0.4, w * 0.62);
    g.lineTo(l * 0.14, w * 0.84); g.lineTo(-l * 0.52, w * 0.84); g.lineTo(-l * 0.74, w * 0.6);
    g.lineTo(-l * 0.74, -w * 0.6); g.lineTo(-l * 0.52, -w * 0.84); g.lineTo(l * 0.14, -w * 0.84); g.closePath();
    g.fillStyle = GLASS; g.fill();
    box(g, -l * 0.5, -w * 0.66, l * 0.64, w * 1.32, 0.16, roof || paint); // ... and the roof on top
    g.strokeStyle = "rgba(26,26,46,.45)"; g.lineWidth = 0.06; g.stroke();
    g.strokeStyle = "rgba(255,255,255,.35)"; g.lineWidth = 0.09; g.beginPath(); g.moveTo(l * 0.4, -w * 0.4); g.lineTo(l * 0.27, w * 0.1); g.stroke();
  }

  function van(g, L, W, paint) {
    const l = L / 2, w = W / 2;
    wheels(g, [l * 0.62, -l * 0.6], w - 0.02, 0.7);
    both(s => { g.beginPath(); g.ellipse(l * 0.6, s * (w + 0.12), 0.1, 0.2, 0, 0, 7); g.fillStyle = INK; g.fill(); });
    body(g, rounded(-l, -w, L, W, [0.2, 0.65, 0.65, 0.2]), paint, 0.14, () => lights(g, l, -l, w * 0.68));
    g.beginPath(); g.moveTo(l * 0.8, -w * 0.72); g.quadraticCurveTo(l * 0.9, 0, l * 0.8, w * 0.72); g.lineTo(l * 0.56, w * 0.84); g.lineTo(l * 0.56, -w * 0.84); g.closePath();
    g.fillStyle = GLASS; g.fill();
  }

  // The bar across the roof; flash 1 and 2 are the two halves of the blink.
  function bar(g, x, half, flash) {
    both(s => {
      const red = s > 0, on = flash && (flash === 1) === red;
      if (on) {
        const c = red ? "255,32,60" : "45,110,255", glow = g.createRadialGradient(x, s * half * 0.55, 0.1, x, s * half * 0.55, 1.7);
        glow.addColorStop(0, `rgba(${c},.85)`); glow.addColorStop(1, `rgba(${c},0)`);
        g.fillStyle = glow; g.fillRect(x - 1.7, s * half * 0.55 - 1.7, 3.4, 3.4);
      }
      box(g, x - 0.17, s > 0 ? 0 : -half, 0.34, half, 0.08, red ? (on ? "#ff5d73" : "#c1121f") : (on ? "#6ea8ff" : "#1d4ed8"));
    });
    box(g, x - 0.17, -half, 0.34, half * 2, 0.08); outline(g, 0.07);
  }

  const DRAW = {
    car: saloon,
    police(g, L, W, paint, flash) {
      saloon(g, L, W, paint, "#ffffff");
      both(s => box(g, -L * 0.3, s > 0 ? W * 0.43 : -W * 0.5, L * 0.5, W * 0.07, 0.03, "#ffffff")); // white doors
      bar(g, -L * 0.07, W * 0.36, flash);
    },
    motorcycle(g, L, W, paint) {
      const l = L / 2;
      box(g, l - 0.62, -0.09, 0.62, 0.18, 0.09, INK); box(g, -l, -0.11, 0.62, 0.22, 0.09, INK); // wheels
      g.beginPath(); g.ellipse(0.12, 0, 0.55, 0.17, 0, 0, 7); g.fillStyle = paint; g.fill(); outline(g, 0.06);
      box(g, -l + 0.3, -0.13, 0.5, 0.26, 0.1, "#343a40"); // seat
      g.strokeStyle = INK; g.lineWidth = 0.08; g.lineCap = "round";
      g.beginPath(); g.moveTo(0.34, -W / 2); g.quadraticCurveTo(0.56, 0, 0.34, W / 2); g.stroke(); // handlebar
      box(g, l - 0.5, -0.09, 0.12, 0.18, 0.05, LAMP);
      g.strokeStyle = "#6c757d"; g.lineWidth = 0.13; // the rider: arms, shoulders, helmet
      both(s => { g.beginPath(); g.moveTo(-0.15, s * 0.24); g.lineTo(0.32, s * W * 0.42); g.stroke(); });
      g.beginPath(); g.ellipse(-0.2, 0, 0.19, 0.34, 0, 0, 7); g.fillStyle = "#6c757d"; g.fill(); outline(g, 0.06);
      g.beginPath(); g.arc(-0.1, 0, 0.19, 0, 7); g.fillStyle = "#f8f9fa"; g.fill(); outline(g, 0.07);
      g.beginPath(); g.arc(-0.1, 0, 0.15, -0.8, 0.8); g.strokeStyle = GLASS; g.lineWidth = 0.09; g.stroke();
    },
    bus(g, L, W, paint) {
      const l = L / 2, w = W / 2;
      wheels(g, [l * 0.62, -l * 0.5, -l * 0.66], w - 0.02, 0.8);
      both(s => { g.beginPath(); g.ellipse(l - 0.1, s * (w + 0.16), 0.12, 0.2, 0, 0, 7); g.fillStyle = INK; g.fill(); });
      body(g, rounded(-l, -w, L, W, [0.25, 0.45, 0.45, 0.25]), paint, 0.15, () => {
        lights(g, l, -l, w * 0.76);
        both(s => { for (let x = -l + 0.7; x < l - 1.9; x += 1.25) box(g, x, s > 0 ? w - 0.26 : -w + 0.04, 1.02, 0.22, 0.04, GLASS); }); // side windows
        box(g, l - 0.85, -w * 0.84, 0.5, W * 0.84, 0.14, GLASS);
      });
      box(g, -l + 0.8, -w * 0.62, L - 2.2, W * 0.62, 0.22, "rgba(255,255,255,.82)"); // roof
      for (const x of [-l * 0.52, l * 0.22]) { box(g, x - 0.75, -0.48, 1.5, 0.96, 0.1, "#adb5bd"); outline(g, 0.06); for (const y of [-0.2, 0.2]) { g.beginPath(); g.arc(x, y, 0.13, 0, 7); g.fillStyle = "#6c757d"; g.fill(); } }
    },
    truck(g, L, W, paint) {
      const l = L / 2, w = W / 2, cab = Math.min(2.1, L * 0.28);
      wheels(g, [l - cab * 0.55, -l * 0.42, -l * 0.66], w - 0.02, 0.8);
      box(g, l - cab - 0.5, -0.45, 0.7, 0.9, 0.05, "#495057");
      both(s => { g.beginPath(); g.ellipse(l - cab * 0.45, s * (w + 0.15), 0.12, 0.22, 0, 0, 7); g.fillStyle = INK; g.fill(); });
      body(g, rounded(l - cab, -w * 0.94, cab, W * 0.94, [0.12, 0.4, 0.4, 0.12]), paint, 0.14,
        () => { lights(g, l, -l - 2, w * 0.7); box(g, l - cab * 0.46, -w * 0.8, cab * 0.24, W * 0.8, 0.1, GLASS); });
      const load = L - cab - 0.28;
      box(g, -l, -w, load, W, 0.1, "#ede0d4"); // the load, under a ribbed cover
      g.strokeStyle = "rgba(26,26,46,.3)"; g.lineWidth = 0.08;
      for (let x = -l + 0.75; x < -l + load - 0.3; x += 0.75) { g.beginPath(); g.moveTo(x, -w); g.lineTo(x, w); g.stroke(); }
      both(s => box(g, -l + 0.02, s * w * 0.7 - 0.2, 0.15, 0.4, 0.04, TAIL));
      box(g, -l, -w, load, W, 0.1); outline(g, 0.14);
    },
    ambulance(g, L, W, paint, flash) {
      van(g, L, W, paint);
      const l = L / 2, w = W / 2, red = "#e63946";
      both(s => box(g, -l + 0.15, s > 0 ? w * 0.74 : -w * 0.92, L * 0.7, w * 0.18, 0.03, red));
      box(g, -l * 0.5 - 0.6, -0.2, 1.2, 0.4, 0.04, red); box(g, -l * 0.5 - 0.2, -0.6, 0.4, 1.2, 0.04, red); // the cross
      bar(g, l * 0.4, w * 0.78, flash);
    },
    firetruck(g, L, W, paint, flash) {
      const l = L / 2, w = W / 2;
      wheels(g, [l * 0.68, -l * 0.45, -l * 0.66], w - 0.02, 0.85);
      both(s => { g.beginPath(); g.ellipse(l - 0.5, s * (w + 0.15), 0.12, 0.22, 0, 0, 7); g.fillStyle = INK; g.fill(); });
      body(g, rounded(-l, -w, L, W, [0.15, 0.35, 0.35, 0.15]), paint, 0.15, () => {
        lights(g, l, -l, w * 0.74);
        box(g, l - 0.85, -w * 0.82, 0.48, W * 0.82, 0.1, GLASS);
        both(s => { box(g, -l, s > 0 ? w * 0.74 : -w * 0.88, L * 0.72, w * 0.14, 0, "#ffffff"); box(g, l - 2.1, s > 0 ? w - 0.2 : -w, 0.8, 0.2, 0.04, GLASS); });
      });
      g.strokeStyle = "rgba(26,26,46,.4)"; g.lineWidth = 0.08; g.beginPath(); g.moveTo(l - 2.35, -w); g.lineTo(l - 2.35, w); g.stroke();
      const x0 = -l + 0.2, x1 = l - 2.6; // the ladder
      box(g, x0, -0.5, x1 - x0, 1, 0.06, "#ced4da"); outline(g, 0.08);
      g.strokeStyle = "#6c757d"; g.lineWidth = 0.1;
      for (let x = x0 + 0.4; x < x1 - 0.1; x += 0.5) { g.beginPath(); g.moveTo(x, -0.46); g.lineTo(x, 0.46); g.stroke(); }
      bar(g, l - 1.55, w * 0.8, flash);
    },
  };

  const pictures = new Map(); // "kind|paint|detail|flash" -> { canvas, ppm }
  function picture(kind, paint, detail, flash) {
    const key = `${kind}|${paint}|${detail}|${flash}`;
    let p = pictures.get(key);
    if (!p) {
      const [L, W] = SIZE[kind], c = document.createElement("canvas");
      c.width = Math.ceil((L + 2 * MARGIN) * detail); c.height = Math.ceil((W + 2 * MARGIN) * detail);
      const g = c.getContext("2d");
      g.setTransform(detail, 0, 0, detail, c.width / 2, c.height / 2);
      DRAW[kind](g, L, W, paint, kind === "car" ? undefined : flash);
      pictures.set(key, p = c);
    }
    return p;
  }

  return {
    SIZE,
    // Big enough on screen (pixels per metre) for a picture to show more than a block.
    visible: scale => scale >= 1.6,
    paintOf: (kind, id) => { const list = PAINT[kind] || PAINT.car; return list[Math.abs(Math.imul(id | 0, 2654435761) >>> 8) % list.length]; },
    // angle: the way it faces on screen, clockwise from right, in radians.
    // flash: 0 = light bar off, 1 or 2 = either half of the blink.
    draw(ctx, kind, x, y, angle, scale, { length, width, paint, flash = 0, dpr = 1 } = {}) {
      if (!SIZE[kind]) kind = "car";
      const [L, W] = SIZE[kind], detail = DETAIL.find(d => d >= scale * dpr) || DETAIL[DETAIL.length - 1];
      const pic = picture(kind, paint || PAINT[kind][0], detail, flash);
      const kx = scale / detail * ((length || L) / L), ky = scale / detail * ((width || W) / W);
      ctx.save();
      ctx.translate(x, y); ctx.rotate(angle); ctx.scale(kx, ky);
      ctx.drawImage(pic, -pic.width / 2, -pic.height / 2);
      ctx.restore();
    },
  };
})();
window.VehicleArt = VehicleArt;
