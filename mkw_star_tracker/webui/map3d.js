// The 3D course map: the course's collision mesh (decoded from your own disc by course3d.py)
// with Time Trial runs on top, their focal points, and playback. Plain WebGL, no library.
// Drag to turn, right-drag or Shift-drag to move, wheel or pinch to zoom; arrow keys and +/-
// do the same from the keyboard, 0 resets.
"use strict";
window.Map3D = (() => {
  // surface kinds from course3d.py: ROAD, OFFROAD, BOOST, WALL, HAZARD, RAMP, JUMP_PAD
  const SURF = [[0.70, 0.71, 0.74], [0.33, 0.50, 0.34], [1.00, 0.62, 0.18], [0.42, 0.45, 0.52], [0.22, 0.20, 0.23], [0.25, 0.80, 0.95], [0.25, 0.80, 0.95]];
  const ROAD = 0, BOOST = 2, WALL = 3, RAMP = 5, JUMP_PAD = 6;
  const BG = [0.043, 0.051, 0.063];
  const AIR = 260, AIR_MIN = 2;   // a jump: at least AIR_MIN points this far above the ground under them

  function b64(s) { const b = atob(s), u = new Uint8Array(b.length); for (let i = 0; i < b.length; i++) u[i] = b.charCodeAt(i); return u; }
  function hex(c) { const m = /^#?([0-9a-f]{6})$/i.exec((c || "").trim()); const n = m ? parseInt(m[1], 16) : 0xffffff; return [(n >> 16 & 255) / 255, (n >> 8 & 255) / 255, (n & 255) / 255]; }
  const mix = (a, b, t) => a.map((v, i) => v + (b[i] - v) * t);

  // 4x4 matrices, column-major
  function persp(fov, asp, n, f) { const t = 1 / Math.tan(fov / 2), r = 1 / (n - f); return [t / asp, 0, 0, 0, 0, t, 0, 0, 0, 0, (n + f) * r, -1, 0, 0, 2 * n * f * r, 0]; }
  function lookAt(e, c, up) {
    let z = [e[0] - c[0], e[1] - c[1], e[2] - c[2]]; const zl = Math.hypot(...z); z = z.map(v => v / zl);
    let x = [up[1] * z[2] - up[2] * z[1], up[2] * z[0] - up[0] * z[2], up[0] * z[1] - up[1] * z[0]]; const xl = Math.hypot(...x) || 1; x = x.map(v => v / xl);
    const y = [z[1] * x[2] - z[2] * x[1], z[2] * x[0] - z[0] * x[2], z[0] * x[1] - z[1] * x[0]];
    const d = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
    return [x[0], y[0], z[0], 0, x[1], y[1], z[1], 0, x[2], y[2], z[2], 0, -d(x, e), -d(y, e), -d(z, e), 1];
  }
  function mul(a, b) { const o = new Array(16); for (let c = 0; c < 4; c++) for (let r = 0; r < 4; r++) { let s = 0; for (let k = 0; k < 4; k++) s += a[k * 4 + r] * b[c * 4 + k]; o[c * 4 + r] = s; } return o; }

  // one program for everything: lit (mesh) or flat (lines, pins, karts); a vertex time dims what
  // playback hasn't reached yet
  const VS = `attribute vec3 p; attribute vec3 n; attribute vec3 c; attribute float t;
    uniform mat4 m; uniform vec3 eye; uniform float now;
    varying vec3 vc; varying vec3 vn; varying float vd; varying float vt;
    void main(){ vc = c; vn = n; vd = distance(p, eye); vt = (now >= 0.0 && t > now) ? 1.0 : 0.0; gl_Position = m * vec4(p, 1.0); }`;
  const FS = `precision mediump float;
    varying vec3 vc; varying vec3 vn; varying float vd; varying float vt;
    uniform float a; uniform float lit; uniform vec3 bg; uniform float fog; uniform float ahead;
    void main(){
      vec3 col = vc;
      if (lit > 0.5) {
        vec3 nn = normalize(vn); if (nn.y < 0.0) nn = -nn;
        float hemi = 0.55 + 0.45 * nn.y;
        float key = max(dot(nn, normalize(vec3(0.45, 0.8, 0.35))), 0.0);
        col = vc * (0.35 * hemi + 0.75 * key) + vec3(0.03, 0.035, 0.05);
      }
      float f = clamp((vd - fog) / (fog * 1.6), 0.0, 0.85);
      col = mix(col, bg, f);
      gl_FragColor = vec4(col, a * mix(1.0, ahead, vt));
    }`;

  function mount(canvas, mesh, opt = {}) {
    const gl = canvas.getContext("webgl", {antialias: true, alpha: true, premultipliedAlpha: false});
    if (!gl) return null;
    const sh = (t, s) => { const o = gl.createShader(t); gl.shaderSource(o, s); gl.compileShader(o); return o; };
    const prog = gl.createProgram();
    gl.attachShader(prog, sh(gl.VERTEX_SHADER, VS)); gl.attachShader(prog, sh(gl.FRAGMENT_SHADER, FS)); gl.linkProgram(prog);
    const A = {p: gl.getAttribLocation(prog, "p"), n: gl.getAttribLocation(prog, "n"), c: gl.getAttribLocation(prog, "c"), t: gl.getAttribLocation(prog, "t")};
    const U = {}; for (const k of ["m", "eye", "now", "a", "lit", "bg", "fog", "ahead"]) U[k] = gl.getUniformLocation(prog, k);

    // course space -> view space: centred, the longest side 2 units, x flipped on Mirror
    const [x0, y0, z0, x1, y1, z1] = mesh.bounds, sx = x1 - x0, sy = y1 - y0, sz = z1 - z0;
    const S = 2 / Math.max(sx, sz, 1), cx = (x0 + x1) / 2, cy = y0, cz = (z0 + z1) / 2, fx = opt.mirror ? -1 : 1;
    const W = (x, y, z) => [fx * (x - cx) * S, (y - cy) * S, (z - cz) * S];

    // vertices: p(3) n(3) c(3) t(1)
    const V = (out, p, n, c, t = -1) => out.push(p[0], p[1], p[2], n[0], n[1], n[2], c[0], c[1], c[2], t);
    const UP = [0, 1, 0];

    // the mesh, and a grid of ground triangles (game units) for "what's under this point"
    const q = new Uint16Array(b64(mesh.pos).buffer), kind = b64(mesh.kind), n = mesh.count;
    const solid = [], wall = [];
    const CELL = 2500, grid = new Map(), key = (i, j) => i * 100003 + j;
    for (let t = 0; t < n; t++) {
      const g = [];
      for (let k = 0; k < 3; k++) { const o = (t * 3 + k) * 3; g.push([x0 + q[o] / 65535 * sx, y0 + q[o + 1] / 65535 * sy, z0 + q[o + 2] / 65535 * sz]); }
      const v = g.map(p => W(...p));
      const u = [v[1][0] - v[0][0], v[1][1] - v[0][1], v[1][2] - v[0][2]], w = [v[2][0] - v[0][0], v[2][1] - v[0][1], v[2][2] - v[0][2]];
      const nr = [u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0]], nl = Math.hypot(...nr) || 1;
      const nn = nr.map(x => x / nl), kd = kind[t];
      let col = SURF[kd] || SURF[ROAD];
      if (kd === ROAD || kd === 1) col = mix(col, [0.95, 0.93, 0.88], Math.min(0.25, (g[0][1] - y0) / (sy || 1) * 0.25));   // higher ground a touch lighter
      for (const p of v) V(kd === WALL ? wall : solid, p, nn, col);
      if (kd !== WALL) {
        const tri = {g, kd};
        const ia = Math.floor(Math.min(g[0][0], g[1][0], g[2][0]) / CELL), ib = Math.floor(Math.max(g[0][0], g[1][0], g[2][0]) / CELL);
        const ja = Math.floor(Math.min(g[0][2], g[1][2], g[2][2]) / CELL), jb = Math.floor(Math.max(g[0][2], g[1][2], g[2][2]) / CELL);
        for (let i = ia; i <= ib; i++) for (let j = ja; j <= jb; j++) { const k = key(i, j); if (!grid.has(k)) grid.set(k, []); grid.get(k).push(tri); }
      }
    }
    // the ground under (x, z) at or below height y: {y, kd} or null
    function ground(x, z, y) {
      const cell = grid.get(key(Math.floor(x / CELL), Math.floor(z / CELL)));
      if (!cell) return null;
      let best = null;
      for (const {g: [a, b, c], kd} of cell) {
        const d = (b[2] - c[2]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[2] - c[2]);
        if (!d) continue;
        const l1 = ((b[2] - c[2]) * (x - c[0]) + (c[0] - b[0]) * (z - c[2])) / d, l2 = ((c[2] - a[2]) * (x - c[0]) + (a[0] - c[0]) * (z - c[2])) / d, l3 = 1 - l1 - l2;
        if (l1 < -0.001 || l2 < -0.001 || l3 < -0.001) continue;
        const h = l1 * a[1] + l2 * b[1] + l3 * c[1];
        if (h <= y + 150 && (!best || h > best.y)) best = {y: h, kd};
      }
      return best;
    }

    // floor grid under the course, and the finish line as a checkered band
    const deco = [], floorY = -0.02;
    const half = Math.max(sx, sz) * S * 0.75, step = half / 12, gc = [0.15, 0.17, 0.21];
    for (let i = -12; i <= 12; i++) {
      const s = i * step, wdt = step * 0.02;
      for (const [ax, az, bx, bz] of [[s - wdt, -half, s + wdt, half], [-half, s - wdt, half, s + wdt]]) {
        for (const p of [[ax, floorY, az], [bx, floorY, az], [ax, floorY, bz], [bx, floorY, az], [bx, floorY, bz], [ax, floorY, bz]]) V(deco, p, UP, gc);
      }
    }
    const finishVerts = [];
    if (mesh.finish) {
      const [[ax, az], [bx, bz]] = mesh.finish;
      const sy0 = mesh.start ? mesh.start.pos[1] : y0;
      const mid = ground((ax + bx) / 2, (az + bz) / 2, sy0 + 2000);
      const fy = (mid ? mid.y : sy0) + 25;
      const dx = bx - ax, dz = bz - az, len = Math.hypot(dx, dz) || 1, nx = -dz / len, nz = dx / len, depth = 260, cells = 12;
      for (let i = 0; i < cells; i++) for (let r = 0; r < 2; r++) {
        const t0 = i / cells, t1 = (i + 1) / cells, o0 = (r - 1) * depth / 2, o1 = r * depth / 2;
        const P = (t, o) => W(ax + dx * t + nx * o, fy, az + dz * t + nz * o);
        const c = (i + r) % 2 ? [0.05, 0.05, 0.06] : [0.97, 0.97, 0.97];
        for (const p of [P(t0, o0), P(t1, o0), P(t0, o1), P(t1, o0), P(t1, o1), P(t0, o1)]) V(finishVerts, p, UP, c);
      }
    }

    const bufs = {};
    const upload = (name, arr, dynamic) => {
      const b = bufs[name] || (bufs[name] = {b: gl.createBuffer(), n: 0});
      gl.bindBuffer(gl.ARRAY_BUFFER, b.b); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(arr), dynamic ? gl.DYNAMIC_DRAW : gl.STATIC_DRAW);
      b.n = arr.length / 10;
    };
    upload("solid", solid); upload("wall", wall); upload("deco", deco); upload("finish", finishVerts);

    // ---- runs ----
    let runs = [], focusId = null, speedColour = false, now = -1, followId = null, labels = [];
    const SPEED = [hex("#FF5A4F"), hex("#F2C94C"), hex("#2FBF9B")];
    const speedCol = v => v < 0.5 ? mix(SPEED[0], SPEED[1], v * 2) : mix(SPEED[1], SPEED[2], (v - 0.5) * 2);

    function ribbon(out, pts, colOf, width, lift) {
      for (let i = 0; i + 1 < pts.length; i++) {
        const a = pts[i], b = pts[i + 1], dx = b[0] - a[0], dz = b[2] - a[2], d = Math.hypot(dx, dz);
        if (!d || d > 6000) continue;   // a respawn: leave a gap
        const ox = -dz / d * width / 2, oz = dx / d * width / 2, ca = colOf(i), cb = colOf(i + 1);
        const ta = a.length > 3 ? a[3] : -1, tb = b.length > 3 ? b[3] : -1;
        const P = (p, s) => W(p[0] + ox * s, p[1] + lift, p[2] + oz * s);
        const A1 = P(a, 1), A2 = P(a, -1), B1 = P(b, 1), B2 = P(b, -1);
        V(out, A1, UP, ca, ta); V(out, A2, UP, ca, ta); V(out, B1, UP, cb, tb);
        V(out, A2, UP, ca, ta); V(out, B2, UP, cb, tb); V(out, B1, UP, cb, tb);
      }
    }
    function octa(out, ctr, r, c) {
      const P = [[r, 0, 0], [-r, 0, 0], [0, r * 1.4, 0], [0, -r * 1.4, 0], [0, 0, r], [0, 0, -r]].map(o => [ctr[0] + o[0], ctr[1] + o[1], ctr[2] + o[2]]);
      const F = [[0, 2, 4], [4, 2, 1], [1, 2, 5], [5, 2, 0], [0, 4, 3], [4, 1, 3], [1, 5, 3], [5, 0, 3]];
      F.forEach(([i, j, k], f) => { const cc = f < 4 ? c : c.map(v => v * 0.6); V(out, P[i], UP, cc); V(out, P[j], UP, cc); V(out, P[k], UP, cc); });
    }
    function pin(out, x, y, z, c, h = 700) {
      const base = W(x, y, z), top = W(x, y + h, z), r = 22 * S;
      for (const [ox, oz] of [[r, 0], [0, r]]) {
        const a = [base[0] - ox, base[1], base[2] - oz], b = [base[0] + ox, base[1], base[2] + oz], c2 = [top[0] + ox, top[1], top[2] + oz], d2 = [top[0] - ox, top[1], top[2] - oz];
        for (const p of [a, b, c2, a, c2, d2]) V(out, p, UP, c.map(v => v * 0.8));
      }
      octa(out, top, 150 * S, c);
    }

    // a run's focal points, worked out from its line, the mesh and the finish line
    function analyze(run) {
      const pts = run.path, timed = pts.length > 0 && pts[0].length > 3;
      const out = {laps: [], jumps: [], boosts: [], mts: (run.events || []).map(e => ({frame: e[0], kind: e[1], x: e[2], y: e[3], z: e[4]}))};
      let air = null;   // jumps: points well above the ground under them
      for (let i = 0; i < pts.length; i++) {
        const [x, y, z] = pts[i], g = ground(x, z, y), up = g ? y - g.y : 0;
        if (up > AIR) {
          if (!air) { const pv = i ? pts[i - 1] : null, pg = pv ? ground(pv[0], pv[2], pv[1]) : null; air = {i, from: pg ? pg.kd : null, peak: up}; }
          else air.peak = Math.max(air.peak, up);
        } else if (air) {
          if (i - air.i >= AIR_MIN) { const s = pts[Math.max(0, air.i - 1)]; out.jumps.push({frame: timed ? s[3] : null, x: s[0], y: s[1], z: s[2], frames: timed ? pts[i][3] - s[3] : null, ramp: air.from === RAMP || air.from === JUMP_PAD, peak: Math.round(air.peak)}); }
          air = null;
        }
      }
      let onBoost = false;   // boost panels: what the line runs over, looked at every 120 units
      for (let i = 0; i + 1 < pts.length; i++) {
        const a = pts[i], b = pts[i + 1], d = Math.hypot(b[0] - a[0], b[2] - a[2]), steps = Math.max(1, Math.ceil(d / 120));
        if (d > 6000) continue;
        for (let s = 0; s < steps; s++) {
          const t = s / steps, x = a[0] + (b[0] - a[0]) * t, y = a[1] + (b[1] - a[1]) * t, z = a[2] + (b[2] - a[2]) * t;
          const g = ground(x, z, y), on = !!g && g.kd === BOOST && y - g.y < AIR;
          if (on && !onBoost) out.boosts.push({frame: timed ? a[3] + (b[3] - a[3]) * t : null, x, y, z});
          onBoost = on;
        }
      }
      if (mesh.finish && timed) {   // laps: forward crossings of the finish line
        const [[ax, az], [bx, bz]] = mesh.finish, ex = bx - ax, ez = bz - az;
        const cross = [];
        for (let i = 0; i + 1 < pts.length; i++) {
          const p = pts[i], r = pts[i + 1], dx = r[0] - p[0], dz = r[2] - p[2], den = dx * ez - dz * ex;
          if (!den || Math.hypot(dx, dz) > 6000) continue;
          const t = ((ax - p[0]) * ez - (az - p[2]) * ex) / den, u = ((ax - p[0]) * dz - (az - p[2]) * dx) / den;
          if (t >= 0 && t <= 1 && u >= 0 && u <= 1) cross.push({frame: p[3] + (r[3] - p[3]) * t, side: Math.sign(den), x: p[0] + dx * t, y: p[1] + (r[1] - p[1]) * t, z: p[2] + dz * t});
        }
        const fwd = cross.length ? (Math.sign(cross.reduce((s, c) => s + c.side, 0)) || cross[cross.length - 1].side) : 0;
        let ok = cross.filter(c => c.side === fwd);
        if (ok.length && ok[0].frame < 300) ok = ok.slice(1);   // the start line itself, just after GO
        let prev = 0;
        ok.forEach((c, i) => { out.laps.push({lap: i + 1, frame: c.frame, ms: Math.round((c.frame - prev) / 59.94 * 1000), x: c.x, y: c.y, z: c.z}); prev = c.frame; });
        // the last sample comes up to a tenth of a second before the line: the run's own time closes the last lap
        const end = run.ms ? run.ms / 1000 * 59.94 : 0, last = pts[pts.length - 1];
        if (end && ok.length && end - prev > 60) out.laps.push({lap: ok.length + 1, frame: end, ms: run.ms - Math.round(prev / 59.94 * 1000), x: (ax + bx) / 2, y: ok[ok.length - 1].y, z: (az + bz) / 2});
      }
      return out;
    }

    function rebuild() {
      const lines = [], glow = [], pins = [];
      labels = [];
      for (const r of runs) {
        if (!r.show) continue;
        const base = hex(r.color), focus = r.id === focusId;
        let colOf = () => base;
        if (focus && speedColour && r.path.length > 2 && r.path[0].length > 3) {
          const v = r.path.map((p, i) => { const b = r.path[Math.min(i + 1, r.path.length - 1)], a = r.path[Math.max(i - 1, 0)], df = b[3] - a[3]; return df > 0 ? Math.hypot(b[0] - a[0], b[1] - a[1], b[2] - a[2]) / df : 0; });
          const sorted = v.filter(x => x > 0).sort((a, b) => a - b), lo = sorted[Math.floor(sorted.length * 0.05)] || 0, hi = sorted[Math.floor(sorted.length * 0.95)] || 1;
          colOf = i => speedCol(Math.max(0, Math.min(1, (v[i] - lo) / ((hi - lo) || 1))));
        }
        ribbon(lines, r.path, colOf, focus ? 190 : 120, focus ? 45 : 35);
        ribbon(glow, r.path, () => base, focus ? 560 : 320, 20);
        if (focus) {
          const f = r.focal || (r.focal = analyze(r)), MT = {mt: hex("#5AB4FF"), smt: hex("#FF8A3D")};
          for (const e of f.mts) pin(pins, e.x, e.y, e.z, MT[e.kind] || MT.mt, 420);
          for (const j of f.jumps) pin(pins, j.x, j.y, j.z, hex("#B9FFB0"), 900);
          for (const b of f.boosts) pin(pins, b.x, b.y, b.z, hex("#FFB13D"), 560);
          for (const l of f.laps) { pin(pins, l.x, l.y, l.z, [1, 1, 1], 1300); labels.push({x: l.x, y: l.y + 1450, z: l.z, text: `Lap ${l.lap} · ${(l.ms / 1000).toFixed(3)}`}); }
        }
      }
      upload("lines", lines); upload("glow", glow); upload("pins", pins);
      if (layer) layer.innerHTML = labels.map(l => `<span class="m3l">${l.text}</span>`).join("");
      redraw();
    }
    const layer = opt.labels || null;   // lap split labels, placed over the canvas

    // where a run is at the playback time
    function at(r, f) {
      const p = r.path;
      if (!p.length || p[0].length < 4 || f < p[0][3]) return null;
      let lo = 0, hi = p.length - 1;
      if (f >= p[hi][3]) return p[hi];
      while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (p[mid][3] <= f) lo = mid; else hi = mid; }
      const a = p[lo], b = p[hi], t = (f - a[3]) / ((b[3] - a[3]) || 1);
      if (Math.hypot(b[0] - a[0], b[2] - a[2]) > 6000) return a;
      return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t, f];
    }
    function karts() {
      const out = [];
      if (now < 0) return out;
      for (const r of runs) {
        if (!r.show) continue;
        const p = at(r, now);
        if (!p) continue;
        const c = W(p[0], p[1] + 520, p[2]);
        octa(out, c, (r.id === focusId ? 420 : 320) * S, hex(r.color));
        if (r.id === followId) { cam.tx += (c[0] - cam.tx) * 0.3; cam.ty += (c[1] - cam.ty) * 0.3; cam.tz += (c[2] - cam.tz) * 0.3; }
      }
      return out;
    }

    const home = {yaw: -0.6, pitch: 0.95, dist: 2.0, tx: 0, ty: Math.min(sy * S, 1) / 2, tz: 0};
    let cam = {...home}, raf = 0, mvp = null, size = [0, 0];
    function draw() {
      raf = 0;
      const dpr = window.devicePixelRatio || 1, w = Math.max(1, Math.round(canvas.clientWidth * dpr)), h = Math.max(1, Math.round(canvas.clientHeight * dpr));
      if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
      size = [canvas.clientWidth, canvas.clientHeight];
      gl.viewport(0, 0, w, h);
      gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      upload("karts", karts(), true);
      const e = [cam.tx + cam.dist * Math.cos(cam.pitch) * Math.sin(cam.yaw), cam.ty + cam.dist * Math.sin(cam.pitch), cam.tz + cam.dist * Math.cos(cam.pitch) * Math.cos(cam.yaw)];
      mvp = mul(persp(0.75, w / h, 0.01, 40), lookAt(e, [cam.tx, cam.ty, cam.tz], [0, 1, 0]));
      gl.useProgram(prog); gl.uniformMatrix4fv(U.m, false, new Float32Array(mvp));
      gl.uniform3fv(U.eye, e); gl.uniform3fv(U.bg, BG); gl.uniform1f(U.fog, Math.max(cam.dist, 0.6) * 1.1); gl.uniform1f(U.now, now); gl.uniform1f(U.ahead, 0.28);
      gl.enable(gl.DEPTH_TEST); gl.disable(gl.CULL_FACE); gl.depthFunc(gl.LEQUAL);
      const go = (x, alpha, lit) => {
        if (!x || !x.n) return;
        gl.bindBuffer(gl.ARRAY_BUFFER, x.b);
        gl.enableVertexAttribArray(A.p); gl.vertexAttribPointer(A.p, 3, gl.FLOAT, false, 40, 0);
        gl.enableVertexAttribArray(A.n); gl.vertexAttribPointer(A.n, 3, gl.FLOAT, false, 40, 12);
        gl.enableVertexAttribArray(A.c); gl.vertexAttribPointer(A.c, 3, gl.FLOAT, false, 40, 24);
        gl.enableVertexAttribArray(A.t); gl.vertexAttribPointer(A.t, 1, gl.FLOAT, false, 40, 36);
        gl.uniform1f(U.a, alpha); gl.uniform1f(U.lit, lit ? 1 : 0); gl.drawArrays(gl.TRIANGLES, 0, x.n);
      };
      gl.disable(gl.BLEND); gl.depthMask(true);
      go(bufs.deco, 1, false);
      go(bufs.solid, 1, true);
      gl.enable(gl.POLYGON_OFFSET_FILL); gl.polygonOffset(-2, -4);
      go(bufs.finish, 1, false);
      gl.enable(gl.BLEND); gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
      go(bufs.lines, 1, false);   // alpha < 1 only where playback hasn't got to yet
      gl.disable(gl.POLYGON_OFFSET_FILL);
      gl.disable(gl.BLEND);
      go(bufs.pins, 1, false); go(bufs.karts, 1, false);
      gl.enable(gl.BLEND); gl.depthMask(false);
      gl.blendFunc(gl.SRC_ALPHA, gl.ONE); go(bufs.glow, 0.14, false);   // soft glow along the lines
      gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA); go(bufs.wall, 0.3, true);
      gl.depthFunc(gl.GREATER); go(bufs.lines, 0.2, false); go(bufs.karts, 0.4, false); gl.depthFunc(gl.LEQUAL);   // behind walls: faint
      gl.depthMask(true);
      placeLabels();
    }
    function placeLabels() {
      if (!layer || !mvp) return;
      const els = layer.children, m = mvp;
      labels.forEach((l, i) => {
        const el = els[i]; if (!el) return;
        const p = W(l.x, l.y, l.z);
        const X = m[0] * p[0] + m[4] * p[1] + m[8] * p[2] + m[12], Y = m[1] * p[0] + m[5] * p[1] + m[9] * p[2] + m[13], Wc = m[3] * p[0] + m[7] * p[1] + m[11] * p[2] + m[15];
        if (Wc <= 0) { el.style.display = "none"; return; }
        el.style.display = ""; el.style.transform = `translate(${((X / Wc + 1) / 2 * size[0]).toFixed(1)}px, ${((1 - Y / Wc) / 2 * size[1]).toFixed(1)}px) translate(-50%, -100%)`;
      });
    }
    const redraw = () => { if (!raf) raf = requestAnimationFrame(draw); };
    const clampCam = () => { cam.pitch = Math.max(0.06, Math.min(1.55, cam.pitch)); cam.dist = Math.max(0.08, Math.min(8, cam.dist)); };
    const pan = (dx, dy) => {
      const k = cam.dist * 0.0016, s = Math.sin(cam.yaw), c = Math.cos(cam.yaw);
      cam.tx -= (c * dx + s * dy) * k; cam.tz -= (-s * dx + c * dy) * k;
    };

    const pts = new Map();
    let pinch = 0;
    const down = e => { canvas.setPointerCapture(e.pointerId); pts.set(e.pointerId, [e.clientX, e.clientY, e.button === 2 || e.shiftKey]); };
    const move = e => {
      const p = pts.get(e.pointerId); if (!p) return;
      const dx = e.clientX - p[0], dy = e.clientY - p[1];
      if (pts.size === 2) {
        p[0] = e.clientX; p[1] = e.clientY;
        const [u, v] = [...pts.values()], nd = Math.hypot(u[0] - v[0], u[1] - v[1]) || 1;
        if (pinch) cam.dist *= pinch / nd;
        pinch = nd; clampCam(); redraw(); return;
      }
      p[0] = e.clientX; p[1] = e.clientY;
      if (p[2]) { pan(dx, dy); followId = null; if (opt.onUnfollow) opt.onUnfollow(); } else { cam.yaw -= dx * 0.008; cam.pitch += dy * 0.006; clampCam(); }
      redraw();
    };
    const up = e => { pts.delete(e.pointerId); if (pts.size < 2) pinch = 0; };
    const wheel = e => { e.preventDefault(); cam.dist *= Math.exp(e.deltaY * 0.0012); clampCam(); redraw(); };
    const keyd = e => {
      const k = e.key, st = e.shiftKey ? 0.3 : 0.1;
      if (k === "ArrowLeft") cam.yaw += st; else if (k === "ArrowRight") cam.yaw -= st;
      else if (k === "ArrowUp") cam.pitch += st; else if (k === "ArrowDown") cam.pitch -= st;
      else if (k === "+" || k === "=") cam.dist *= 0.85; else if (k === "-" || k === "_") cam.dist /= 0.85;
      else if (k === "0" || k === "Home") cam = {...home};
      else return;
      e.preventDefault(); clampCam(); redraw();
    };
    const menu = e => e.preventDefault();
    canvas.addEventListener("pointerdown", down); canvas.addEventListener("pointermove", move);
    canvas.addEventListener("pointerup", up); canvas.addEventListener("pointercancel", up);
    canvas.addEventListener("wheel", wheel, {passive: false}); canvas.addEventListener("keydown", keyd);
    canvas.addEventListener("contextmenu", menu);
    const ro = new ResizeObserver(redraw); ro.observe(canvas);

    let alive = true;
    if (!opt.still) {   // a short swoop in, unless motion is reduced
      const goal = {...cam}, t0 = performance.now();
      const stepIn = () => { if (!alive) return; const k = Math.min(1, (performance.now() - t0) / 1100), e = 1 - Math.pow(1 - k, 3);
        cam.dist = goal.dist * (1.6 - 0.6 * e); cam.yaw = goal.yaw - 0.7 * (1 - e); cam.pitch = 1.35 + (goal.pitch - 1.35) * e;
        redraw(); if (k < 1) requestAnimationFrame(stepIn); };
      stepIn();
    } else redraw();

    return {
      setRuns(list, focus) { runs = list; focusId = focus; rebuild(); },
      setSpeedColour(on) { speedColour = !!on; rebuild(); },
      setTime(f) { now = f == null ? -1 : f; redraw(); },
      follow(id) { followId = id; if (id != null) cam.dist = Math.min(cam.dist, 0.3); redraw(); },
      focal(run) { return run.focal || (run.focal = analyze(run)); },
      reset() { cam = {...home}; followId = null; redraw(); },
      destroy() {
        alive = false;
        ro.disconnect(); if (raf) cancelAnimationFrame(raf);
        for (const x of Object.values(bufs)) gl.deleteBuffer(x.b);
        gl.deleteProgram(prog);
        const lose = gl.getExtension("WEBGL_lose_context"); if (lose) lose.loseContext();   // browsers cap live contexts
        if (layer) layer.innerHTML = "";
      },
    };
  }
  return {mount};
})();
