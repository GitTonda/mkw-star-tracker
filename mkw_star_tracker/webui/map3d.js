// The 3D course map: the course's collision mesh (decoded from your own disc by course3d.py)
// with racing lines on top. Plain WebGL, no library. Drag to turn, right-drag or Shift-drag to
// move, wheel or pinch to zoom; arrow keys and +/- do the same from the keyboard.
"use strict";
window.Map3D = (() => {
  // surface kinds from course3d.py: ROAD, OFFROAD, BOOST, WALL, HAZARD
  const SURF = [[0.62, 0.65, 0.70], [0.30, 0.42, 0.30], [0.95, 0.62, 0.22], [0.36, 0.39, 0.45], [0.24, 0.22, 0.24]];
  const WALL = 3;

  function b64(s) { const b = atob(s), u = new Uint8Array(b.length); for (let i = 0; i < b.length; i++) u[i] = b.charCodeAt(i); return u; }
  function hex(c) { const m = /^#?([0-9a-f]{6})$/i.exec(c.trim()); const n = m ? parseInt(m[1], 16) : 0xffffff; return [(n >> 16 & 255) / 255, (n >> 8 & 255) / 255, (n & 255) / 255]; }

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

  const VS = `attribute vec3 p; attribute vec3 c; uniform mat4 m; varying vec3 vc; void main(){ vc = c; gl_Position = m * vec4(p, 1.0); }`;
  const FS = `precision mediump float; varying vec3 vc; uniform float a; void main(){ gl_FragColor = vec4(vc, a); }`;

  function mount(canvas, mesh, lines, opt = {}) {
    const gl = canvas.getContext("webgl", {antialias: true, alpha: true});
    if (!gl) return null;
    const sh = (t, s) => { const o = gl.createShader(t); gl.shaderSource(o, s); gl.compileShader(o); return o; };
    const prog = gl.createProgram();
    gl.attachShader(prog, sh(gl.VERTEX_SHADER, VS)); gl.attachShader(prog, sh(gl.FRAGMENT_SHADER, FS)); gl.linkProgram(prog);
    const aP = gl.getAttribLocation(prog, "p"), aC = gl.getAttribLocation(prog, "c");
    const uM = gl.getUniformLocation(prog, "m"), uA = gl.getUniformLocation(prog, "a");

    // course space -> view space: centred, the longest side 2 units, x flipped on Mirror
    const [x0, y0, z0, x1, y1, z1] = mesh.bounds, sx = x1 - x0, sy = y1 - y0, sz = z1 - z0;
    const S = 2 / Math.max(sx, sz, 1), cx = (x0 + x1) / 2, cy = y0, cz = (z0 + z1) / 2, fx = opt.mirror ? -1 : 1;
    const W = (x, y, z) => [fx * (x - cx) * S, (y - cy) * S, (z - cz) * S];

    // the mesh: flat-shaded triangles, coloured by surface; walls drawn see-through afterwards
    const q = new Uint16Array(b64(mesh.pos).buffer), kind = b64(mesh.kind), n = mesh.count;
    const solid = [], wall = [];
    const L = [0.35, 0.85, 0.4], ll = Math.hypot(...L), light = L.map(v => v / ll);
    for (let t = 0; t < n; t++) {
      const v = [];
      for (let k = 0; k < 3; k++) {
        const o = (t * 3 + k) * 3;
        v.push(W(x0 + q[o] / 65535 * sx, y0 + q[o + 1] / 65535 * sy, z0 + q[o + 2] / 65535 * sz));
      }
      const u = [v[1][0] - v[0][0], v[1][1] - v[0][1], v[1][2] - v[0][2]], w = [v[2][0] - v[0][0], v[2][1] - v[0][1], v[2][2] - v[0][2]];
      const nr = [u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0]], nl = Math.hypot(...nr) || 1;
      const lit = 0.45 + 0.55 * Math.abs((nr[0] * light[0] + nr[1] * light[1] + nr[2] * light[2]) / nl);
      const col = SURF[kind[t]] || SURF[0], out = kind[t] === WALL ? wall : solid;
      for (const p of v) out.push(p[0], p[1], p[2], col[0] * lit, col[1] * lit, col[2] * lit);
    }

    // racing lines: flat ribbons a little above the road, so they read from any angle
    const ribbon = [], RW = 180 * S, LIFT = 40 * S;
    for (const ln of lines) {
      const c = hex(ln.color), P = ln.path.map(([x, y, z]) => W(x, y, z));
      for (let i = 0; i + 1 < P.length; i++) {
        const a = P[i], b = P[i + 1], dx = b[0] - a[0], dz = b[2] - a[2], d = Math.hypot(dx, dz);
        if (!d || d > 6000 * S) continue;   // a respawn jump: leave a gap
        const ox = -dz / d * RW / 2, oz = dx / d * RW / 2;
        const A = [a[0] + ox, a[1] + LIFT, a[2] + oz], B = [a[0] - ox, a[1] + LIFT, a[2] - oz];
        const C = [b[0] + ox, b[1] + LIFT, b[2] + oz], D = [b[0] - ox, b[1] + LIFT, b[2] - oz];
        for (const p of [A, B, C, B, D, C]) ribbon.push(p[0], p[1], p[2], c[0], c[1], c[2]);
      }
    }
    const buf = arr => { const b = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(arr), gl.STATIC_DRAW); return {b, n: arr.length / 6}; };
    const bufs = {solid: buf(solid), wall: buf(wall), ribbon: buf(ribbon)};

    const home = {yaw: -0.6, pitch: 0.95, dist: 2.0, tx: 0, ty: Math.min(sy * S, 1) / 2, tz: 0};
    let cam = {...home}, raf = 0;
    function draw() {
      raf = 0;
      const dpr = window.devicePixelRatio || 1, w = Math.max(1, Math.round(canvas.clientWidth * dpr)), h = Math.max(1, Math.round(canvas.clientHeight * dpr));
      if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
      gl.viewport(0, 0, w, h);
      gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      const e = [cam.tx + cam.dist * Math.cos(cam.pitch) * Math.sin(cam.yaw), cam.ty + cam.dist * Math.sin(cam.pitch), cam.tz + cam.dist * Math.cos(cam.pitch) * Math.cos(cam.yaw)];
      const m = mul(persp(0.75, w / h, 0.02, 40), lookAt(e, [cam.tx, cam.ty, cam.tz], [0, 1, 0]));
      gl.useProgram(prog); gl.uniformMatrix4fv(uM, false, new Float32Array(m));
      gl.enable(gl.DEPTH_TEST); gl.disable(gl.CULL_FACE);
      const go = (x, alpha) => {
        if (!x.n) return;
        gl.bindBuffer(gl.ARRAY_BUFFER, x.b);
        gl.enableVertexAttribArray(aP); gl.vertexAttribPointer(aP, 3, gl.FLOAT, false, 24, 0);
        gl.enableVertexAttribArray(aC); gl.vertexAttribPointer(aC, 3, gl.FLOAT, false, 24, 12);
        gl.uniform1f(uA, alpha); gl.drawArrays(gl.TRIANGLES, 0, x.n);
      };
      gl.disable(gl.BLEND); gl.depthMask(true);
      go(bufs.solid, 1);
      gl.enable(gl.POLYGON_OFFSET_FILL); gl.polygonOffset(-2, -2); go(bufs.ribbon, 1); gl.disable(gl.POLYGON_OFFSET_FILL);
      gl.enable(gl.BLEND); gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA); gl.depthMask(false);
      go(bufs.wall, 0.35);
      gl.depthFunc(gl.GREATER); go(bufs.ribbon, 0.25); gl.depthFunc(gl.LESS);   // lines behind walls still show faintly
      gl.depthMask(true);
    }
    const redraw = () => { if (!raf) raf = requestAnimationFrame(draw); };
    const clampCam = () => { cam.pitch = Math.max(0.08, Math.min(1.55, cam.pitch)); cam.dist = Math.max(0.15, Math.min(8, cam.dist)); };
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
      if (p[2]) pan(dx, dy); else { cam.yaw -= dx * 0.008; cam.pitch += dy * 0.006; clampCam(); }
      redraw();
    };
    const up = e => { pts.delete(e.pointerId); if (pts.size < 2) pinch = 0; };
    const wheel = e => { e.preventDefault(); cam.dist *= Math.exp(e.deltaY * 0.0012); clampCam(); redraw(); };
    const key = e => {
      const k = e.key, step = e.shiftKey ? 0.3 : 0.1;
      if (k === "ArrowLeft") cam.yaw += step; else if (k === "ArrowRight") cam.yaw -= step;
      else if (k === "ArrowUp") cam.pitch += step; else if (k === "ArrowDown") cam.pitch -= step;
      else if (k === "+" || k === "=") cam.dist *= 0.85; else if (k === "-" || k === "_") cam.dist /= 0.85;
      else if (k === "0" || k === "Home") cam = {...home};
      else return;
      e.preventDefault(); clampCam(); redraw();
    };
    const menu = e => e.preventDefault();
    canvas.addEventListener("pointerdown", down); canvas.addEventListener("pointermove", move);
    canvas.addEventListener("pointerup", up); canvas.addEventListener("pointercancel", up);
    canvas.addEventListener("wheel", wheel, {passive: false}); canvas.addEventListener("keydown", key);
    canvas.addEventListener("contextmenu", menu);
    const ro = new ResizeObserver(redraw); ro.observe(canvas);
    redraw();
    return {
      reset() { cam = {...home}; redraw(); },
      destroy() {
        ro.disconnect(); if (raf) cancelAnimationFrame(raf);
        for (const x of Object.values(bufs)) gl.deleteBuffer(x.b);
        gl.deleteProgram(prog);
        const lose = gl.getExtension("WEBGL_lose_context"); if (lose) lose.loseContext();   // browsers cap live contexts
      },
    };
  }
  return {mount};
})();
