/*
 * Star Tracker — original scene art.
 *
 * Everything here is drawn in code: generic landscapes (beach, snow, lava…)
 * and simple cup glyphs on Material 3 "cookie" shapes. No game assets.
 *
 * API (window.StarArt):
 *   THEMES                       -> array of theme keys
 *   courseTheme(courseId)        -> theme key for retail course ids 0..31
 *   postcard(theme, roles, opts) -> SVG string, viewBox 0 0 400 240
 *        opts.animate  (default true)  gentle CSS motion, reduced-motion aware
 *        opts.vignette (default true)  soft edge fade into roles.surface
 *        opts.title    optional accessible title
 *   emblem(cupIndex, roles, size) -> SVG string (size px square, default 48)
 *
 * roles: Material You colours as #rrggbb (primary, onPrimary, primaryContainer,
 * onPrimaryContainer, secondary, secondaryContainer, tertiary, tertiaryContainer,
 * surface, surfaceContainer, surfaceContainerHigh, onSurface, outlineVariant).
 * Each scene hue is blended with the roles in OKLab so scenes read as
 * beach/snow/lava yet sit inside any palette, light or dark.
 */
(function () {
  'use strict';

  var DEFAULT_ROLES = {
    primary: '#9bd0cc', onPrimary: '#0d4845',
    primaryContainer: '#255b58', onPrimaryContainer: '#b8ede9',
    secondary: '#b0ccc9', secondaryContainer: '#324b49',
    tertiary: '#d5efff', tertiaryContainer: '#b6e3fe',
    surface: '#0a0f0f', surfaceContainer: '#131b1a',
    surfaceContainerHigh: '#192120', onSurface: '#dce8e6',
    outlineVariant: '#3f4a49'
  };

  var THEMES = ['circuit', 'meadow', 'gorge', 'volcano', 'factory', 'mall',
    'snow', 'mine', 'nightcity', 'space', 'desert', 'coast', 'jungle',
    'ghost', 'stadium', 'garden', 'castle', 'autumn'];

  // Retail course id -> theme.
  var COURSE_THEMES = [
    'circuit',   // 0  Mario Circuit
    'meadow',    // 1  Moo Moo Meadows
    'gorge',     // 2  Mushroom Gorge
    'volcano',   // 3  Grumble Volcano
    'factory',   // 4  Toad's Factory
    'mall',      // 5  Coconut Mall
    'snow',      // 6  DK Summit
    'mine',      // 7  Wario's Gold Mine
    'circuit',   // 8  Luigi Circuit
    'garden',    // 9  Daisy Circuit
    'nightcity', // 10 Moonview Highway
    'autumn',    // 11 Maple Treeway
    'castle',    // 12 Bowser's Castle
    'space',     // 13 Rainbow Road
    'desert',    // 14 Dry Dry Ruins
    'coast',     // 15 Koopa Cape
    'coast',     // 16 GCN Peach Beach
    'circuit',   // 17 GCN Mario Circuit
    'stadium',   // 18 GCN Waluigi Stadium
    'jungle',    // 19 GCN DK Mountain
    'jungle',    // 20 DS Yoshi Falls
    'desert',    // 21 DS Desert Hills
    'garden',    // 22 DS Peach Gardens
    'coast',     // 23 DS Delfino Square
    'circuit',   // 24 SNES Mario Circuit 3
    'ghost',     // 25 SNES Ghost Valley 2
    'circuit',   // 26 N64 Mario Raceway
    'snow',      // 27 N64 Sherbet Land
    'castle',    // 28 N64 Bowser's Castle
    'jungle',    // 29 N64 DK's Jungle Parkway
    'castle',    // 30 GBA Bowser Castle 3
    'coast'      // 31 GBA Shy Guy Beach
  ];

  /* ---------------- colour (OKLab) ---------------- */

  function hexToRgb(h) {
    h = String(h || '').trim();
    if (h.charAt(0) === '#') h = h.slice(1);
    if (h.length === 3) h = h.replace(/(.)/g, '$1$1');
    var n = parseInt(h.slice(0, 6), 16);
    if (isNaN(n)) return [0.5, 0.5, 0.5];
    return [(n >> 16 & 255) / 255, (n >> 8 & 255) / 255, (n & 255) / 255];
  }
  function toLin(c) { return c <= 0.04045 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4); }
  function fromLin(c) { return c <= 0.0031308 ? 12.92 * c : 1.055 * Math.pow(c, 1 / 2.4) - 0.055; }
  function toLab(hex) {
    var c = hexToRgb(hex), r = toLin(c[0]), g = toLin(c[1]), b = toLin(c[2]);
    var l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b);
    var m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b);
    var s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);
    return [0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s,
      1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
      0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s];
  }
  function fromLab(L) {
    var l = Math.pow(L[0] + 0.3963377774 * L[1] + 0.2158037573 * L[2], 3);
    var m = Math.pow(L[0] - 0.1055613458 * L[1] - 0.0638541728 * L[2], 3);
    var s = Math.pow(L[0] - 0.0894841775 * L[1] - 1.2914855480 * L[2], 3);
    var rgb = [4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
      -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
      -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s];
    return '#' + rgb.map(function (v) {
      var x = Math.round(Math.max(0, Math.min(1, fromLin(v))) * 255);
      return (x < 16 ? '0' : '') + x.toString(16);
    }).join('');
  }
  function mix(a, b, t) {
    var A = toLab(a), B = toLab(b);
    return fromLab([A[0] + (B[0] - A[0]) * t, A[1] + (B[1] - A[1]) * t, A[2] + (B[2] - A[2]) * t]);
  }
  function lightness(hex) { return toLab(hex)[0]; }

  /* ---------------- helpers ---------------- */

  var uid = 0;
  function F(n) { return String(Math.round(n * 10) / 10); }
  function hash(s) {
    var h = 2166136261;
    for (var i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); }
    return h >>> 0;
  }
  function rng(seed) {
    return function () {
      seed |= 0; seed = seed + 0x6D2B79F5 | 0;
      var t = Math.imul(seed ^ seed >>> 15, 1 | seed);
      t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t;
      return ((t ^ t >>> 14) >>> 0) / 4294967296;
    };
  }
  function esc(s) {
    return String(s).replace(/[&<>"]/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c];
    });
  }
  // Catmull-Rom through points -> cubic path (no leading M handled by caller flag)
  function smooth(p) {
    var d = 'M' + F(p[0][0]) + ' ' + F(p[0][1]);
    for (var i = 0; i < p.length - 1; i++) {
      var p0 = p[i - 1] || p[i], p1 = p[i], p2 = p[i + 1], p3 = p[i + 2] || p2;
      d += 'C' + F(p1[0] + (p2[0] - p0[0]) / 6) + ' ' + F(p1[1] + (p2[1] - p0[1]) / 6) + ' ' +
        F(p2[0] - (p3[0] - p1[0]) / 6) + ' ' + F(p2[1] - (p3[1] - p1[1]) / 6) + ' ' +
        F(p2[0]) + ' ' + F(p2[1]);
    }
    return d;
  }
  // M3 "cookie": a circle with soft rounded lobes.
  function cookie(cx, cy, r, lobes, depth, rot) {
    var n = 144, d = '';
    rot = (rot || 0) * Math.PI / 180;
    for (var i = 0; i < n; i++) {
      var a = i / n * Math.PI * 2;
      var rr = r * (1 + depth * Math.cos(lobes * a)) / (1 + depth);
      d += (i ? 'L' : 'M') + F(cx + rr * Math.cos(a + rot)) + ' ' + F(cy + rr * Math.sin(a + rot));
    }
    return d + 'Z';
  }
  function sparkleD(x, y, r) {
    return 'M' + F(x) + ' ' + F(y - r) + 'Q' + F(x) + ' ' + F(y) + ' ' + F(x + r) + ' ' + F(y) +
      'Q' + F(x) + ' ' + F(y) + ' ' + F(x) + ' ' + F(y + r) +
      'Q' + F(x) + ' ' + F(y) + ' ' + F(x - r) + ' ' + F(y) +
      'Q' + F(x) + ' ' + F(y) + ' ' + F(x) + ' ' + F(y - r) + 'Z';
  }

  /* ---------------- scene kit ---------------- */

  function Kit(roles, opts, key) {
    var R = {}, k;
    for (k in DEFAULT_ROLES) R[k] = DEFAULT_ROLES[k];
    if (roles) for (k in roles) if (roles[k]) R[k] = roles[k];
    this.R = R;
    this.P = 'sa' + (++uid).toString(36) + Math.floor(Math.random() * 1e6).toString(36);
    this.dark = lightness(R.surface) < 0.6;
    this.rnd = rng(hash(key));
    this.defs = [];
  }
  var K = Kit.prototype;

  // Tone helpers: blend a scene hue with palette roles.
  K.sky = function (h) {
    var c = mix(h, this.R.tertiaryContainer, 0.16);
    return mix(c, this.R.surface, this.dark ? 0.22 : 0.08);
  };
  K.land = function (h, alt) {
    var c = mix(h, alt ? this.R.secondaryContainer : this.R.primaryContainer, 0.24);
    return this.dark ? mix(c, this.R.surface, 0.08) : c;
  };
  K.acc = function (h) { return mix(h, this.R.tertiary, 0.14); };
  K.pri = function (h, t) { return mix(h, this.R.primary, t == null ? 0.35 : t); };
  K.neutral = function (h) {
    var c = mix(h, this.R.surfaceContainerHigh, 0.24);
    return this.dark ? mix(c, this.R.surface, 0.1) : c;
  };
  K.cls = function (n) { return ' class="' + this.P + n + '"'; };
  K.delay = function (s) { return ' style="animation-delay:' + F(s) + 's"'; };
  K.r = function (a, b) { return a + (b - a) * this.rnd(); };

  K.skyRect = function (top, bottom, mid) {
    var id = this.P + 'sky';
    this.defs.push('<linearGradient id="' + id + '" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="0" y2="200">' +
      '<stop offset="0" stop-color="' + this.sky(top) + '"/>' +
      (mid ? '<stop offset=".55" stop-color="' + this.sky(mid) + '"/>' : '') +
      '<stop offset="1" stop-color="' + this.sky(bottom) + '"/></linearGradient>');
    return '<rect x="-10" y="-10" width="420" height="260" fill="url(#' + id + ')"/>';
  };
  K.glow = function (x, y, r, col, op, anim) {
    var id = this.P + 'gl' + this.defs.length;
    this.defs.push('<radialGradient id="' + id + '"><stop offset="0" stop-color="' + col + '" stop-opacity="' + (op || 0.55) + '"/>' +
      '<stop offset="1" stop-color="' + col + '" stop-opacity="0"/></radialGradient>');
    return '<circle cx="' + F(x) + '" cy="' + F(y) + '" r="' + F(r) + '" fill="url(#' + id + ')"' + (anim ? this.cls('pulse') : '') + '/>';
  };
  K.sun = function (x, y, r, col, rays) {
    var s = this.glow(x, y, r * 3.2, col, 0.5, true);
    if (rays !== false) {
      s += '<g' + this.cls('spin') + '><path d="' + cookie(x, y, r * 1.55, 12, 0.12) + '" fill="' + col + '" opacity=".28"/></g>';
    }
    return s + '<circle cx="' + F(x) + '" cy="' + F(y) + '" r="' + F(r) + '" fill="' + col + '"/>';
  };
  K.moon = function (x, y, r, col) {
    return this.glow(x, y, r * 3, col, 0.35, true) +
      '<circle cx="' + F(x) + '" cy="' + F(y) + '" r="' + F(r) + '" fill="' + col + '"/>' +
      '<circle cx="' + F(x + r * 0.45) + '" cy="' + F(y - r * 0.3) + '" r="' + F(r * 0.85) + '" fill="url(#' + this.P + 'sky)"/>';
  };
  K.stars = function (n, ymax, col) {
    var s = '';
    for (var i = 0; i < n; i++) {
      var x = this.r(4, 396), y = this.r(4, ymax), big = this.rnd() < 0.18;
      if (big) {
        s += '<path d="' + sparkleD(x, y, this.r(3, 5)) + '" fill="' + col + '"' + this.cls('tw') + this.delay(-this.r(0, 4)) + '/>';
      } else {
        s += '<circle cx="' + F(x) + '" cy="' + F(y) + '" r="' + F(this.r(0.5, 1.3)) + '" fill="' + col + '"' +
          (this.rnd() < 0.5 ? this.cls('tw') + this.delay(-this.r(0, 4)) : ' opacity=".7"') + '/>';
      }
    }
    return s;
  };
  K.cloud = function (x, y, sc, col, slow) {
    return '<g' + this.cls(slow ? 'drift2' : 'drift') + this.delay(-this.r(0, 20)) + '><g transform="translate(' + F(x) + ' ' + F(y) + ') scale(' + F(sc * 100) / 100 + ')" fill="' + col + '">' +
      '<rect x="-24" y="-6" width="48" height="13" rx="6.5"/><circle cx="-8" cy="-5" r="9"/><circle cx="7" cy="-8" r="11.5"/><circle cx="17" cy="-1" r="6"/></g></g>';
  };
  // Rolling hills via smooth curve.
  K.roll = function (y0, amp, n, col, extra) {
    var pts = [], ph = this.r(0, 6.28);
    for (var i = 0; i <= n; i++) {
      var x = -30 + i * 460 / n;
      pts.push([x, y0 - amp * (0.5 + 0.5 * Math.sin(i * 1.9 + ph)) - this.r(0, amp * 0.25)]);
    }
    return '<path d="' + smooth(pts) + 'L430 260L-30 260Z" fill="' + col + '"' + (extra || '') + '/>';
  };
  // M3 scalloped hills: domes meeting in soft cusps.
  K.scallop = function (y0, n, amp, col, extra) {
    var w = 470 / n, x = -35, d = 'M-35 260L-35 ' + F(y0);
    for (var i = 0; i < n; i++) {
      var h = amp * this.r(0.6, 1), yv = y0 + this.r(-amp * 0.15, amp * 0.15), ww = w * this.r(0.8, 1.2);
      if (i === n - 1) ww = 435 - x;
      d += 'C' + F(x + ww * 0.03) + ' ' + F(y0 - h * 1.33) + ' ' + F(x + ww * 0.97) + ' ' + F(y0 - h * 1.33) + ' ' + F(x + ww) + ' ' + F(yv);
      x += ww; y0 = yv;
    }
    return '<path d="' + d + 'L435 260Z" fill="' + col + '"' + (extra || '') + '/>';
  };
  // Mountain peaks with rounded tips (stroke-linejoin round in the same colour).
  K.peaks = function (list, base, col, cap) {
    var s = '';
    for (var i = 0; i < list.length; i++) {
      var p = list[i], x = p[0], h = p[1], w = p[2];
      s += '<path d="M' + F(x - w / 2) + ' ' + F(base) + 'L' + F(x) + ' ' + F(base - h) + 'L' + F(x + w / 2) + ' ' + F(base) + 'Z" fill="' + col + '" stroke="' + col + '" stroke-width="8" stroke-linejoin="round"/>';
      if (cap) {
        var ch = h * 0.3, t = ch / h, lx = x - w / 2 * t, rx = x + w / 2 * t, by = base - h + ch;
        s += '<path d="M' + F(x) + ' ' + F(base - h) + 'L' + F(rx) + ' ' + F(by) + 'Q' + F((x + rx) / 2) + ' ' + F(by - ch * 0.35) + ' ' + F(x) + ' ' + F(by + 1) +
          'Q' + F((x + lx) / 2) + ' ' + F(by - ch * 0.35) + ' ' + F(lx) + ' ' + F(by) + 'Z" fill="' + cap + '" stroke="' + cap + '" stroke-width="6" stroke-linejoin="round"/>';
      }
    }
    return s;
  };
  /* Curving road from the bottom edge to the horizon.
     c: [x0,y0, x1,y1, x2,y2, x3,y3] cubic, t=0 near (bottom). */
  K.road = function (c, w0, w1, fill, edge, line, o) {
    o = o || {};
    var N = 30, Lp = [], Rp = [], Le = [], Re = [], C = [];
    for (var i = 0; i <= N; i++) {
      var t = i / N, u = 1 - t;
      var x = u * u * u * c[0] + 3 * u * u * t * c[2] + 3 * u * t * t * c[4] + t * t * t * c[6];
      var y = u * u * u * c[1] + 3 * u * u * t * c[3] + 3 * u * t * t * c[5] + t * t * t * c[7];
      var dx = 3 * u * u * (c[2] - c[0]) + 6 * u * t * (c[4] - c[2]) + 3 * t * t * (c[6] - c[4]);
      var dy = 3 * u * u * (c[3] - c[1]) + 6 * u * t * (c[5] - c[3]) + 3 * t * t * (c[7] - c[5]);
      var len = Math.sqrt(dx * dx + dy * dy) || 1, nx = 0.72 - 0.28 * dy / len, ny = 0.28 * dx / len, nl = Math.sqrt(nx * nx + ny * ny);
      nx /= nl; ny /= nl; // mostly horizontal width reads as perspective
      var w = (w0 + (w1 - w0) * Math.pow(t, 0.75)) / 2, we = w * (o.edgeW || 1.16);
      Lp.push([x + nx * w, y + ny * w]); Rp.push([x - nx * w, y - ny * w]);
      Le.push([x + nx * we, y + ny * we]); Re.push([x - nx * we, y - ny * we]);
      C.push([x, y]);
    }
    function poly(a, b) {
      var s = '';
      a.forEach(function (p, j) { s += (j ? 'L' : 'M') + F(p[0]) + ' ' + F(p[1]); });
      b.slice().reverse().forEach(function (p) { s += 'L' + F(p[0]) + ' ' + F(p[1]); });
      return s + 'Z';
    }
    function pl(a) { return a.map(function (p) { return F(p[0]) + ',' + F(p[1]); }).join(' '); }
    var s = '';
    if (o.bands) {
      // rainbow-ish ribbon: nested bands
      for (var b = 0; b < o.bands.length; b++) {
        var f = 1 - b / o.bands.length, Lb = [], Rb = [];
        for (var j = 0; j <= N; j++) {
          Lb.push([C[j][0] + (Le[j][0] - C[j][0]) * f, C[j][1] + (Le[j][1] - C[j][1]) * f]);
          Rb.push([C[j][0] + (Re[j][0] - C[j][0]) * f, C[j][1] + (Re[j][1] - C[j][1]) * f]);
        }
        s += '<path d="' + poly(Lb, Rb) + '" fill="' + o.bands[b] + '"/>';
      }
    } else {
      if (edge) s += '<path d="' + poly(Le, Re) + '" fill="' + edge + '" stroke="' + edge + '" stroke-width="1.5" stroke-linejoin="round"/>';
      if (o.kerb) {
        var dash = ' fill="none" stroke="' + o.kerb + '" stroke-width="' + F(w0 * 0.045) + '" stroke-dasharray="9 7"';
        s += '<polyline points="' + pl(Le) + '"' + dash + '/><polyline points="' + pl(Re) + '"' + dash + '/>';
      }
      s += '<path d="' + poly(Lp, Rp) + '" fill="' + fill + '"/>';
    }
    if (line) {
      s += '<polyline points="' + pl(C) + '" fill="none" stroke="' + line + '" stroke-width="' + F(o.lineW || 2.2) + '" stroke-linecap="round" stroke-dasharray="10 9" opacity=".85"' + this.cls('dash') + '/>';
    }
    return s;
  };

  /* ---------------- props ---------------- */

  K.palm = function (x, y, s, trunk, leaf) {
    var tx = x + 5 * s, ty = y - 46 * s, out = '';
    out += '<path d="M' + F(x) + ' ' + F(y) + 'Q' + F(x + 9 * s) + ' ' + F(y - 24 * s) + ' ' + F(tx) + ' ' + F(ty) + '" fill="none" stroke="' + trunk + '" stroke-width="' + F(4.2 * s) + '" stroke-linecap="round"/>';
    var leafD = 'M0 0C8 -11 22 -11 31 3C20 -3 9 -3 0 0Z';
    out += '<g' + this.cls('sway') + this.delay(-this.r(0, 5)) + '>';
    [-1, 1].forEach(function (dir) {
      [-42, -8, 24].forEach(function (a) {
        out += '<path d="' + leafD + '" fill="' + leaf + '" transform="translate(' + F(tx) + ' ' + F(ty) + ') scale(' + F(dir * s) + ' ' + F(s) + ') rotate(' + a + ')"/>';
      });
    });
    return out + '<circle cx="' + F(tx) + '" cy="' + F(ty) + '" r="' + F(3 * s) + '" fill="' + leaf + '"/></g>';
  };
  K.pine = function (x, y, s, col, snow) {
    var out = '<rect x="' + F(x - 2 * s) + '" y="' + F(y - 6 * s) + '" width="' + F(4 * s) + '" height="' + F(6 * s) + '" rx="' + F(s) + '" fill="' + mix(col, '#3a2a1e', 0.5) + '"/>';
    for (var i = 0; i < 3; i++) {
      var w = (13 - i * 3.2) * s, by = y - 5 * s - i * 9 * s, h = 13 * s;
      out += '<path d="M' + F(x - w) + ' ' + F(by) + 'L' + F(x) + ' ' + F(by - h) + 'L' + F(x + w) + ' ' + F(by) + 'Z" fill="' + col + '" stroke="' + col + '" stroke-width="' + F(3 * s) + '" stroke-linejoin="round"/>';
      if (snow) out += '<path d="M' + F(x - w * 0.35) + ' ' + F(by - h * 0.62) + 'L' + F(x) + ' ' + F(by - h) + 'L' + F(x + w * 0.35) + ' ' + F(by - h * 0.62) + 'Q' + F(x) + ' ' + F(by - h * 0.5) + ' ' + F(x - w * 0.35) + ' ' + F(by - h * 0.62) + 'Z" fill="' + snow + '" stroke="' + snow + '" stroke-width="' + F(2 * s) + '" stroke-linejoin="round"/>';
    }
    return out;
  };
  K.tree = function (x, y, s, col, trunk, hi) {
    return '<rect x="' + F(x - 1.8 * s) + '" y="' + F(y - 12 * s) + '" width="' + F(3.6 * s) + '" height="' + F(12 * s) + '" rx="' + F(1.5 * s) + '" fill="' + trunk + '"/>' +
      '<circle cx="' + F(x - 5 * s) + '" cy="' + F(y - 15 * s) + '" r="' + F(7 * s) + '" fill="' + col + '"/>' +
      '<circle cx="' + F(x + 5 * s) + '" cy="' + F(y - 16 * s) + '" r="' + F(7.5 * s) + '" fill="' + col + '"/>' +
      '<circle cx="' + F(x) + '" cy="' + F(y - 23 * s) + '" r="' + F(8 * s) + '" fill="' + col + '"/>' +
      (hi ? '<circle cx="' + F(x - 2.5 * s) + '" cy="' + F(y - 26 * s) + '" r="' + F(3 * s) + '" fill="' + hi + '" opacity=".55"/>' : '');
  };
  K.cactus = function (x, y, s, col) {
    var st = ' fill="none" stroke="' + col + '" stroke-width="' + F(6 * s) + '" stroke-linecap="round" stroke-linejoin="round"';
    return '<path d="M' + F(x) + ' ' + F(y) + 'V' + F(y - 30 * s) + '"' + st + '/>' +
      '<path d="M' + F(x) + ' ' + F(y - 12 * s) + 'H' + F(x - 8 * s) + 'V' + F(y - 21 * s) + '"' + st + '/>' +
      '<path d="M' + F(x) + ' ' + F(y - 18 * s) + 'H' + F(x + 7 * s) + 'V' + F(y - 27 * s) + '"' + st + '/>';
  };
  K.pyramid = function (x, y, w, h, c1, c2) {
    var a = ' stroke-width="4" stroke-linejoin="round"';
    return '<path d="M' + F(x - w / 2) + ' ' + F(y) + 'L' + F(x) + ' ' + F(y - h) + 'L' + F(x + w * 0.08) + ' ' + F(y) + 'Z" fill="' + c1 + '" stroke="' + c1 + '"' + a + '/>' +
      '<path d="M' + F(x) + ' ' + F(y - h) + 'L' + F(x + w / 2) + ' ' + F(y) + 'L' + F(x + w * 0.08) + ' ' + F(y) + 'Z" fill="' + c2 + '" stroke="' + c2 + '"' + a + '/>';
  };
  K.mushroom = function (x, y, s, cap, stem, spot, bob) {
    var out = '<g' + (bob ? this.cls('bob') + this.delay(-this.r(0, 4)) : '') + '>';
    out += '<rect x="' + F(x - 5 * s) + '" y="' + F(y - 20 * s) + '" width="' + F(10 * s) + '" height="' + F(20 * s) + '" rx="' + F(4.5 * s) + '" fill="' + stem + '"/>';
    out += '<path d="M' + F(x - 17 * s) + ' ' + F(y - 17 * s) + 'C' + F(x - 17 * s) + ' ' + F(y - 34 * s) + ' ' + F(x + 17 * s) + ' ' + F(y - 34 * s) + ' ' + F(x + 17 * s) + ' ' + F(y - 17 * s) + 'Z" fill="' + cap + '" stroke="' + cap + '" stroke-width="' + F(4 * s) + '" stroke-linejoin="round"/>';
    out += '<circle cx="' + F(x - 7 * s) + '" cy="' + F(y - 24 * s) + '" r="' + F(3.4 * s) + '" fill="' + spot + '"/>' +
      '<circle cx="' + F(x + 5 * s) + '" cy="' + F(y - 27 * s) + '" r="' + F(2.6 * s) + '" fill="' + spot + '"/>' +
      '<circle cx="' + F(x + 11 * s) + '" cy="' + F(y - 20 * s) + '" r="' + F(2 * s) + '" fill="' + spot + '"/>';
    return out + '</g>';
  };
  K.tower = function (x, y, w, h, col, roof, win) {
    var out = '<rect x="' + F(x - w / 2) + '" y="' + F(y - h) + '" width="' + F(w) + '" height="' + F(h) + '" fill="' + col + '"/>';
    if (roof) {
      out += '<path d="M' + F(x - w / 2 - 3) + ' ' + F(y - h) + 'L' + F(x) + ' ' + F(y - h - w * 1.1) + 'L' + F(x + w / 2 + 3) + ' ' + F(y - h) + 'Z" fill="' + roof + '" stroke="' + roof + '" stroke-width="3" stroke-linejoin="round"/>';
    } else {
      var n = Math.max(2, Math.round(w / 7)), cw = w / (2 * n - 1);
      for (var i = 0; i < n; i++) out += '<rect x="' + F(x - w / 2 + i * 2 * cw) + '" y="' + F(y - h - cw * 1.2) + '" width="' + F(cw) + '" height="' + F(cw * 1.4) + '" rx="1" fill="' + col + '"/>';
    }
    if (win) out += '<path d="M' + F(x - w * 0.15) + ' ' + F(y - h * 0.45) + 'V' + F(y - h * 0.62) + 'A' + F(w * 0.15) + ' ' + F(w * 0.15) + ' 0 0 1 ' + F(x + w * 0.15) + ' ' + F(y - h * 0.62) + 'V' + F(y - h * 0.45) + 'Z" fill="' + win + '"' + this.cls('flick') + this.delay(-this.r(0, 3)) + '/>';
    return out;
  };
  K.building = function (x, y, w, h, col, win, p) {
    var out = '<rect x="' + F(x) + '" y="' + F(y - h) + '" width="' + F(w) + '" height="' + F(h + 2) + '" rx="2" fill="' + col + '"/>';
    if (win) {
      for (var wy = y - h + 5; wy < y - 5; wy += 7) {
        for (var wx = x + 4; wx < x + w - 4; wx += 6) {
          var r = this.rnd();
          if (r < (p || 0.35)) out += '<rect x="' + F(wx) + '" y="' + F(wy) + '" width="2.6" height="3.2" rx=".6" fill="' + win + '"' + (r < 0.06 ? this.cls('tw') + this.delay(-this.r(0, 4)) : '') + '/>';
        }
      }
    }
    return out;
  };
  K.smoke = function (x, y, s, col, n) {
    var out = '';
    for (var i = 0; i < (n || 3); i++) {
      out += '<circle cx="' + F(x + i * 2 * s) + '" cy="' + F(y - i * 3 * s) + '" r="' + F((4 + i * 1.6) * s) + '" fill="' + col + '" opacity=".5"' + this.cls('rise') + this.delay(-i * 2) + '/>';
    }
    return out;
  };
  K.gear = function (x, y, r, teeth, col, hole) {
    return '<g' + this.cls('spin') + '><path d="' + cookie(x, y, r, teeth, 0.13) + '" fill="' + col + '"/>' +
      '<circle cx="' + F(x) + '" cy="' + F(y) + '" r="' + F(r * 0.32) + '" fill="' + hole + '"/></g>';
  };
  K.sparkle = function (x, y, r, col) {
    return '<path d="' + sparkleD(x, y, r) + '" fill="' + col + '"' + this.cls('tw') + this.delay(-this.r(0, 4)) + '/>';
  };
  K.lantern = function (x, y, s, glow, body) {
    return this.glow(x, y - 20 * s, 13 * s, glow, 0.6, true) +
      '<path d="M' + F(x) + ' ' + F(y) + 'V' + F(y - 17 * s) + '" stroke="' + body + '" stroke-width="' + F(1.6 * s) + '" stroke-linecap="round"/>' +
      '<rect x="' + F(x - 3.2 * s) + '" y="' + F(y - 25 * s) + '" width="' + F(6.4 * s) + '" height="' + F(8 * s) + '" rx="' + F(2.2 * s) + '" fill="' + glow + '" stroke="' + body + '" stroke-width="' + F(1.2 * s) + '"/>';
  };
  K.gulls = function (list, col) {
    var out = '<g' + this.cls('drift2') + '>';
    list.forEach(function (g) {
      var x = g[0], y = g[1], s = g[2] || 1;
      out += '<path d="M' + F(x - 5 * s) + ' ' + F(y) + 'Q' + F(x - 2.5 * s) + ' ' + F(y - 3 * s) + ' ' + F(x) + ' ' + F(y) + 'Q' + F(x + 2.5 * s) + ' ' + F(y - 3 * s) + ' ' + F(x + 5 * s) + ' ' + F(y) + '" fill="none" stroke="' + col + '" stroke-width="1.4" stroke-linecap="round"/>';
    });
    return out + '</g>';
  };

  /* ---------------- themes ---------------- */

  var SCENES = {};

  SCENES.circuit = function (k) {
    var s = k.skyRect('#5fb4f0', '#d9f1ff');
    s += k.sun(326, 50, 18, k.acc('#ffe07a'));
    s += k.cloud(90, 46, 1.1, k.sky('#ffffff')) + k.cloud(230, 30, 0.8, k.sky('#ffffff'), true) + k.cloud(380, 82, 0.7, k.sky('#ffffff'));
    s += k.scallop(150, 5, 34, k.land('#9fd98f'));
    s += k.tree(52, 140, 0.8, k.land('#4f9e58'), k.land('#7a5a3c')) + k.tree(330, 138, 0.9, k.land('#4f9e58'), k.land('#7a5a3c'));
    s += k.roll(178, 18, 6, k.land('#6cc06a', true));
    // grandstand
    s += '<rect x="282" y="146" width="74" height="22" rx="5" fill="' + k.neutral('#e7eef5') + '"/>' +
      '<path d="M278 148Q319 132 360 148Z" fill="' + k.pri('#e8534a', 0.3) + '" stroke="' + k.pri('#e8534a', 0.3) + '" stroke-width="3" stroke-linejoin="round"/>';
    for (var i = 0; i < 6; i++) s += '<rect x="' + (288 + i * 11) + '" y="153" width="7" height="10" rx="2" fill="' + k.neutral('#9fb0c2') + '"/>';
    s += k.roll(204, 8, 5, k.land('#4aa357'));
    s += k.road([150, 250, 175, 200, 285, 196, 238, 150], 150, 6, k.neutral('#5f6874'), k.neutral('#f4f6f8'), k.neutral('#ffffff'), { kerb: k.pri('#e5483f', 0.25) });
    // bunting
    s += '<path d="M8 74Q74 104 150 84" fill="none" stroke="' + k.neutral('#ffffff') + '" stroke-width="1.2" opacity=".8"/>';
    var cols = [k.pri('#ef5a4f', 0.3), k.acc('#ffd25a'), k.pri('#4aa3f0', 0.3), k.land('#5fc46a')];
    for (var j = 0; j < 8; j++) {
      var t = (j + 0.5) / 8, x = (1 - t) * (1 - t) * 8 + 2 * (1 - t) * t * 74 + t * t * 150, y = (1 - t) * (1 - t) * 74 + 2 * (1 - t) * t * 104 + t * t * 84;
      s += '<path d="M' + F(x - 5) + ' ' + F(y - 1) + 'L' + F(x + 5) + ' ' + F(y - 1) + 'L' + F(x) + ' ' + F(y + 10) + 'Z" fill="' + cols[j % 4] + '" stroke="' + cols[j % 4] + '" stroke-width="2" stroke-linejoin="round"' + k.cls('sway') + k.delay(-j * 0.4) + '/>';
    }
    return s;
  };

  SCENES.meadow = function (k) {
    var s = k.skyRect('#7cc6f2', '#eef9ff');
    s += k.sun(70, 48, 16, k.acc('#fff0a0'));
    s += k.cloud(170, 40, 1, k.sky('#ffffff')) + k.cloud(330, 56, 1.2, k.sky('#ffffff'), true);
    s += k.scallop(148, 4, 30, k.land('#b4e08f'));
    // windmill
    var wx = 300, wy = 118, body = k.neutral('#f6efe4');
    s += '<path d="M' + (wx - 9) + ' 148L' + (wx - 5) + ' ' + wy + 'L' + (wx + 5) + ' ' + wy + 'L' + (wx + 9) + ' 148Z" fill="' + body + '" stroke="' + body + '" stroke-width="3" stroke-linejoin="round"/>';
    s += '<path d="M' + (wx - 7) + ' ' + wy + 'Q' + wx + ' ' + (wy - 10) + ' ' + (wx + 7) + ' ' + wy + 'Z" fill="' + k.pri('#d9604f', 0.3) + '"/>';
    s += '<g' + k.cls('spin') + '>';
    for (var b = 0; b < 4; b++) s += '<rect x="' + (wx - 2.5) + '" y="' + (wy - 26) + '" width="5" height="22" rx="2.5" fill="' + k.neutral('#ffffff') + '" transform="rotate(' + (b * 90 + 20) + ' ' + wx + ' ' + (wy - 3) + ')"/>';
    s += '<circle cx="' + wx + '" cy="' + (wy - 3) + '" r="3" fill="' + k.pri('#d9604f', 0.3) + '"/></g>';
    s += k.roll(176, 20, 5, k.land('#86cc6c', true));
    // barn
    var barn = k.pri('#d65a4a', 0.25);
    s += '<path d="M66 172V156L80 146L94 156V172Z" fill="' + barn + '" stroke="' + barn + '" stroke-width="3" stroke-linejoin="round"/>' +
      '<rect x="75" y="161" width="10" height="11" rx="1.5" fill="' + k.neutral('#ffffff') + '" opacity=".85"/>';
    // fence
    var fc = k.neutral('#f4ece0');
    s += '<path d="M100 182Q150 176 200 180" fill="none" stroke="' + fc + '" stroke-width="1.6"/><path d="M100 187Q150 181 200 185" fill="none" stroke="' + fc + '" stroke-width="1.6"/>';
    for (var f = 0; f < 9; f++) s += '<rect x="' + (100 + f * 12.5) + '" y="' + (176 + Math.abs(f - 4) * 0.6) + '" width="2.4" height="14" rx="1" fill="' + fc + '"/>';
    s += k.roll(206, 8, 4, k.land('#5fb45a'));
    s += k.road([240, 250, 250, 205, 150, 190, 176, 158], 130, 5, k.neutral('#b9a28a'), k.land('#4a9a4c'), null);
    for (var i = 0; i < 26; i++) {
      var x = k.r(0, 400), y = k.r(208, 238);
      if (Math.abs(x - 230) < 60) continue;
      s += '<circle cx="' + F(x) + '" cy="' + F(y) + '" r="' + F(k.r(1.2, 2.2)) + '" fill="' + (i % 3 ? k.neutral('#ffffff') : k.acc('#ffd84d')) + '"/>';
    }
    return s;
  };

  SCENES.gorge = function (k) {
    var s = k.skyRect('#79c6ec', '#f6e3c6');
    s += k.sun(200, 70, 15, k.acc('#fff1b8'));
    s += k.cloud(120, 44, 0.8, k.sky('#ffffff'), true) + k.cloud(300, 36, 1, k.sky('#ffffff'));
    var rock1 = k.land('#d89a68', true), rock2 = k.land('#b8724a'), rock3 = k.land('#94553a');
    // mesas left and right
    s += '<path d="M-20 240V96Q-20 84 -8 84H48Q60 84 62 96L76 150Q90 160 96 240Z" fill="' + rock1 + '"/>';
    s += '<path d="M420 240V80Q420 66 406 66H352Q340 66 338 78L322 140Q306 156 300 240Z" fill="' + rock1 + '"/>';
    s += '<path d="M-20 116Q20 124 66 116M-20 138Q30 146 72 138M420 100Q370 108 330 100M420 124Q370 132 326 124" fill="none" stroke="' + rock2 + '" stroke-width="3" stroke-linecap="round" opacity=".7"/>';
    s += k.scallop(168, 4, 18, rock2);
    s += k.mushroom(54, 92, 1.3, k.pri('#f0743f', 0.25), k.neutral('#fbefd9'), k.neutral('#ffffff'), true);
    s += k.mushroom(366, 74, 1.6, k.pri('#5aa0f0', 0.3), k.neutral('#fbefd9'), k.neutral('#ffffff'), true);
    s += k.mushroom(150, 166, 0.8, k.acc('#ffc04d'), k.neutral('#fbefd9'), k.neutral('#ffffff'), true);
    s += k.roll(208, 10, 4, rock3);
    s += k.road([170, 250, 180, 210, 250, 200, 210, 168], 120, 6, k.neutral('#6a5650'), k.neutral('#e9d6bf'), k.neutral('#fff3df'));
    s += k.mushroom(300, 236, 1.1, k.pri('#e8514a', 0.25), k.neutral('#fbefd9'), k.neutral('#ffffff'), true);
    return s;
  };

  SCENES.volcano = function (k) {
    var s = k.skyRect('#2a1420', '#c4523a', '#6e2a2e');
    s += k.stars(14, 70, k.acc('#ffd9b0'));
    var lava = k.acc('#ffa040'), rock = k.land('#4a2a2c'), rock2 = k.land('#3a2024', true);
    s += k.glow(250, 70, 90, lava, 0.45, true);
    // volcano cone
    s += '<path d="M120 170L222 72Q250 60 278 72L380 170Z" fill="' + k.land('#5a3032') + '" stroke="' + k.land('#5a3032') + '" stroke-width="8" stroke-linejoin="round"/>';
    s += '<path d="M228 70Q250 80 272 70Q250 62 228 70Z" fill="' + lava + '"/>';
    s += '<path d="M244 74Q236 100 250 120T240 170M262 74Q272 110 286 130T300 170" fill="none" stroke="' + lava + '" stroke-width="3.5" stroke-linecap="round" opacity=".9"' + k.cls('pulse') + '/>';
    for (var i = 0; i < 4; i++) {
      s += '<circle cx="' + (246 + i * 4) + '" cy="' + (58 - i * 2) + '" r="' + (7 + i * 2) + '" fill="' + k.sky('#7a4a48') + '" opacity=".5"' + k.cls('rise') + k.delay(-i * 1.5) + '/>';
    }
    s += k.scallop(170, 5, 22, rock);
    s += k.roll(206, 10, 5, rock2);
    // lava pool glow bottom
    s += '<path d="M-10 226Q60 214 130 226T290 224T410 220V250H-10Z" fill="' + lava + '" opacity=".85"' + k.cls('pulse') + '/>';
    s += k.road([200, 250, 230, 212, 160, 196, 186, 168], 120, 5, k.neutral('#3a3035'), lava, k.acc('#ffcf8a'));
    for (var e = 0; e < 10; e++) s += '<circle cx="' + F(k.r(140, 360)) + '" cy="' + F(k.r(30, 150)) + '" r="' + F(k.r(0.8, 1.8)) + '" fill="' + lava + '"' + k.cls('ember') + k.delay(-k.r(0, 6)) + '/>';
    return s;
  };

  SCENES.factory = function (k) {
    var s = k.skyRect('#93a6bf', '#e6ebf1');
    s += k.sun(90, 54, 14, k.acc('#fff4d6'), false);
    var wall = k.neutral('#8a97ab'), wall2 = k.neutral('#6f7c92'), smoke = k.sky('#ffffff');
    // chimneys
    s += '<rect x="70" y="80" width="14" height="80" rx="3" fill="' + wall2 + '"/><rect x="70" y="92" width="14" height="5" fill="' + k.pri('#e8a33a', 0.25) + '"/>' + k.smoke(77, 74, 1.5, smoke, 3);
    s += '<rect x="340" y="70" width="12" height="90" rx="3" fill="' + wall2 + '"/><rect x="340" y="82" width="12" height="5" fill="' + k.pri('#e8a33a', 0.25) + '"/>' + k.smoke(346, 64, 1.3, smoke, 3);
    // sawtooth building
    var d = 'M30 168V128';
    for (var i = 0; i < 6; i++) d += 'L' + (30 + i * 28) + ' 108L' + (30 + (i + 1) * 28) + ' 128';
    s += '<path d="' + d + 'V168Z" fill="' + wall + '" stroke="' + wall + '" stroke-width="3" stroke-linejoin="round"/>';
    for (var j = 0; j < 6; j++) s += '<path d="M' + (31 + j * 28) + ' 126L' + (31 + j * 28) + ' 111L' + (40 + j * 28) + ' 117V126Z" fill="' + k.sky('#d6e9ff') + '" opacity=".8"/>';
    s += '<rect x="230" y="112" width="96" height="56" rx="6" fill="' + wall2 + '"/>';
    s += k.gear(300, 104, 26, 10, k.acc('#f2b84a'), wall2);
    s += k.gear(258, 120, 14, 8, k.pri('#e07a4a', 0.3), wall2).replace(k.P + 'spin', k.P + 'spinr');
    // pipes
    s += '<path d="M200 168V140Q200 130 210 130H236" fill="none" stroke="' + k.pri('#5aa0d8', 0.3) + '" stroke-width="7" stroke-linecap="round"/>';
    s += '<rect x="-10" y="166" width="420" height="80" fill="' + k.neutral('#a2adbd') + '"/>';
    s += '<path d="M-10 166H410" stroke="' + k.neutral('#c7d0dc') + '" stroke-width="3"/>';
    s += k.road([200, 250, 200, 215, 210, 195, 205, 168], 190, 34, k.neutral('#59606e'), k.acc('#f2c13a'), k.neutral('#f2f4f7'), { kerb: k.neutral('#2c2f36') });
    // crates
    s += '<rect x="40" y="190" width="22" height="18" rx="3" fill="' + k.acc('#d9a066') + '"/><rect x="330" y="196" width="26" height="20" rx="3" fill="' + k.acc('#d9a066') + '"/>';
    return s;
  };

  SCENES.mall = function (k) {
    var s = k.skyRect('#6fcbf7', '#fff1dc');
    s += k.sun(340, 44, 15, k.acc('#ffe48a'));
    s += k.cloud(80, 40, 0.9, k.sky('#ffffff'));
    var wall = k.neutral('#f7ecde'), glass = k.sky('#bfe6ff');
    // glass dome
    s += '<path d="M150 104A50 46 0 0 1 250 104Z" fill="' + glass + '" stroke="' + wall + '" stroke-width="3"/>';
    s += '<path d="M200 58V104M175 64Q180 84 178 104M225 64Q220 84 222 104" stroke="' + wall + '" stroke-width="2" fill="none"/>';
    s += '<rect x="40" y="104" width="320" height="64" rx="10" fill="' + wall + '"/>';
    // storefronts with scalloped awnings
    var aw = [k.pri('#ef6a5a', 0.25), k.acc('#ffc94d'), k.pri('#4cb3a8', 0.35), k.pri('#7a8cf0', 0.3), k.pri('#f08cc0', 0.25)];
    for (var i = 0; i < 5; i++) {
      var x = 52 + i * 61;
      s += '<rect x="' + (x + 3) + '" y="132" width="44" height="36" rx="4" fill="' + glass + '" opacity=".9"/>';
      var d = 'M' + x + ' 120H' + (x + 50) + 'V128';
      for (var j = 4; j >= 0; j--) d += 'A5 5 0 0 1 ' + (x + j * 10) + ' 128';
      s += '<path d="' + d + 'Z" fill="' + aw[i] + '"/>';
    }
    s += k.roll(170, 2, 3, k.neutral('#efe0cc'));
    s += k.road([150, 250, 170, 214, 250, 200, 236, 170], 150, 18, k.neutral('#cbbba8'), k.neutral('#f6eee4'), k.pri('#4cb3a8', 0.35));
    s += k.palm(28, 196, 1, k.land('#a37a54'), k.land('#3ea76a'));
    s += k.palm(370, 200, 1.1, k.land('#a37a54'), k.land('#3ea76a'));
    // balloons
    var bc = [k.pri('#ef6a5a', 0.25), k.acc('#ffc94d'), k.pri('#7a8cf0', 0.3)];
    for (var b = 0; b < 3; b++) {
      var bx = 120 + b * 12, by = 66 + (b % 2) * 8;
      s += '<g' + k.cls('bob') + k.delay(-b) + '><path d="M' + bx + ' ' + (by + 8) + 'q2 8 -1 16" stroke="' + wall + '" fill="none" stroke-width="1"/><ellipse cx="' + bx + '" cy="' + by + '" rx="5.5" ry="7" fill="' + bc[b] + '"/></g>';
    }
    return s;
  };

  SCENES.snow = function (k) {
    var s = k.skyRect('#8fbde6', '#f1f7ff');
    s += k.sun(300, 46, 13, k.acc('#ffffff'), false);
    var snow = k.neutral('#f6faff'), shade = k.sky('#c7dbef'), rock = k.land('#7d97b8', true);
    s += k.peaks([[70, 90, 150], [180, 70, 120], [320, 104, 170]], 150, rock, snow);
    s += k.scallop(156, 4, 20, shade);
    s += k.pine(40, 162, 1, k.land('#2f6f62'), snow) + k.pine(62, 166, 0.75, k.land('#2f6f62'), snow) + k.pine(352, 162, 1.1, k.land('#2f6f62'), snow);
    s += k.roll(186, 14, 5, snow);
    s += k.road([250, 250, 260, 210, 160, 194, 190, 160], 130, 5, k.neutral('#a9bfd4'), k.neutral('#ffffff'), k.neutral('#ffffff'));
    s += k.pine(330, 232, 1.4, k.land('#2a6458'), snow) + k.pine(60, 238, 1.6, k.land('#2a6458'), snow);
    for (var i = 0; i < 22; i++) {
      s += '<circle cx="' + F(k.r(0, 400)) + '" cy="' + F(k.r(0, 200)) + '" r="' + F(k.r(0.8, 2)) + '" fill="' + k.neutral('#ffffff') + '"' + k.cls('fall') + k.delay(-k.r(0, 8)) + '/>';
    }
    return s;
  };

  SCENES.mine = function (k) {
    var s = k.skyRect('#231a3a', '#d27a4c', '#5a3550');
    s += k.stars(16, 70, k.acc('#ffe9c8'));
    s += k.sun(320, 128, 22, k.acc('#ffc874'), false);
    var hill = k.land('#5c3a32'), hill2 = k.land('#45292a', true), wood = k.land('#8a5a3a');
    s += k.peaks([[60, 70, 140], [170, 50, 110], [370, 60, 120]], 150, k.land('#6a4038'));
    s += k.scallop(150, 4, 18, hill);
    // trestle bridge
    s += '<path d="M-10 118Q120 96 220 116T410 108" fill="none" stroke="' + wood + '" stroke-width="4"/>';
    for (var i = 0; i < 12; i++) {
      var x = i * 36 - 4, y = 112 - Math.sin(i / 11 * Math.PI) * 6;
      s += '<path d="M' + x + ' ' + y + 'L' + (x + 8) + ' 160M' + (x + 18) + ' ' + y + 'L' + (x + 10) + ' 160" stroke="' + wood + '" stroke-width="2" opacity=".85"/>';
    }
    // mine entrance
    s += '<path d="M40 176V150A22 22 0 0 1 84 150V176Z" fill="' + k.land('#2a1a1c') + '" stroke="' + wood + '" stroke-width="5" stroke-linejoin="round"/>';
    s += k.roll(190, 12, 5, hill2);
    s += k.road([180, 250, 200, 214, 260, 200, 236, 176], 130, 6, k.neutral('#4a3a36'), k.neutral('#8a6a52'), k.acc('#ffd27a'));
    s += k.lantern(118, 196, 1.1, k.acc('#ffcc66'), wood) + k.lantern(320, 214, 1.3, k.acc('#ffcc66'), wood);
    // crystals
    var cr = k.pri('#9ad8ff', 0.4);
    [[28, 222, 1.2], [372, 226, 1], [356, 230, 0.7]].forEach(function (c) {
      var x = c[0], y = c[1], z = c[2];
      s += '<path d="M' + F(x - 5 * z) + ' ' + F(y) + 'L' + F(x - 6 * z) + ' ' + F(y - 12 * z) + 'L' + F(x) + ' ' + F(y - 20 * z) + 'L' + F(x + 6 * z) + ' ' + F(y - 12 * z) + 'L' + F(x + 5 * z) + ' ' + F(y) + 'Z" fill="' + cr + '" stroke="' + cr + '" stroke-width="2" stroke-linejoin="round"/>';
      s += k.sparkle(x + 3 * z, y - 15 * z, 4 * z, k.neutral('#ffffff'));
    });
    return s;
  };

  SCENES.nightcity = function (k) {
    var s = k.skyRect('#0c1236', '#4a4a9a', '#22266a');
    s += k.stars(40, 110, k.acc('#ffffff'));
    s += k.moon(80, 50, 17, k.acc('#fff2c4'));
    var far = k.land('#2e3274', true), near = k.land('#1c1f4e'), win = k.acc('#ffd77a');
    var x = -4;
    while (x < 404) { var w = k.r(18, 34), h = k.r(34, 80); s += k.building(x, 160, w, h, far, k.sky('#8a90e0'), 0.25); x += w + k.r(1, 5); }
    x = -8;
    while (x < 408) { var w2 = k.r(22, 40), h2 = k.r(22, 58); s += k.building(x, 176, w2, h2, near, win, 0.4); x += w2 + k.r(2, 8); }
    s += '<rect x="263" y="70" width="4" height="40" fill="' + far + '"/><circle cx="265" cy="68" r="2" fill="' + k.pri('#ff6a6a', 0.2) + '"' + k.cls('tw') + '/>';
    s += '<rect x="-10" y="174" width="420" height="80" fill="' + k.land('#151838') + '"/>';
    s += k.road([110, 250, 160, 210, 320, 200, 300, 174], 170, 14, k.neutral('#2e3140'), k.neutral('#565a70'), k.acc('#ffd25a'));
    // street lamps
    [[60, 214, 1.2], [126, 190, 0.8], [372, 224, 1.3]].forEach(function (l) {
      s += k.glow(l[0], l[1] - 30 * l[2], 16 * l[2], k.acc('#ffe2a0'), 0.55, true) +
        '<path d="M' + F(l[0]) + ' ' + F(l[1]) + 'V' + F(l[1] - 30 * l[2]) + '" stroke="' + k.neutral('#4a4e66') + '" stroke-width="' + F(2 * l[2]) + '"/>' +
        '<circle cx="' + F(l[0]) + '" cy="' + F(l[1] - 30 * l[2]) + '" r="' + F(3 * l[2]) + '" fill="' + k.acc('#fff0c8') + '"/>';
    });
    return s;
  };

  SCENES.space = function (k) {
    var s = k.skyRect('#05051a', '#2c1858', '#120c36');
    s += k.glow(90, 70, 110, k.pri('#b25cff', 0.3), 0.35) + k.glow(330, 160, 120, k.pri('#3ab0ff', 0.3), 0.3);
    s += k.stars(70, 236, k.acc('#ffffff'));
    // ringed planet
    var pl = k.pri('#ff9a6a', 0.3), ring = k.acc('#ffe0a8');
    s += '<g' + k.cls('bob') + '><circle cx="320" cy="56" r="22" fill="' + pl + '"/>' +
      '<path d="M300 50Q320 46 340 50" stroke="' + k.pri('#ffffff', 0.2) + '" stroke-width="3" opacity=".35" fill="none" stroke-linecap="round"/>' +
      '<ellipse cx="320" cy="58" rx="40" ry="8" fill="none" stroke="' + ring + '" stroke-width="3" transform="rotate(-14 320 58)"/>' +
      '<path d="M298 58A22 22 0 0 0 342 58" fill="' + pl + '" transform="rotate(-14 320 58)"/></g>';
    s += '<circle cx="60" cy="40" r="7" fill="' + k.pri('#8ad8ff', 0.3) + '"/><circle cx="58" cy="38" r="2" fill="' + k.neutral('#ffffff') + '" opacity=".5"/>';
    // shooting star
    s += '<path d="M150 30L190 18" stroke="' + k.acc('#ffffff') + '" stroke-width="1.6" stroke-linecap="round"' + k.cls('shoot') + '/>';
    var bands = [k.pri('#ff5a6a', 0.25), k.pri('#ffa24a', 0.25), k.pri('#ffe14a', 0.25), k.pri('#5ae08a', 0.25), k.pri('#4ab4ff', 0.25), k.pri('#a46aff', 0.25)];
    s += '<g opacity=".95">' + k.road([60, 260, 140, 180, 360, 220, 250, 120], 140, 6, null, null, null, { bands: bands, edgeW: 1 }) + '</g>';
    // floating rocks
    s += '<path d="' + cookie(360, 200, 12, 5, 0.12, 20) + '" fill="' + k.land('#3a2f6a') + '"' + k.cls('bob') + '/>';
    s += '<path d="' + cookie(40, 150, 8, 4, 0.14) + '" fill="' + k.land('#3a2f6a') + '"' + k.cls('bob') + k.delay(-2) + '/>';
    return s;
  };

  SCENES.desert = function (k) {
    var s = k.skyRect('#f2b468', '#ffefcf', '#ffd59a');
    s += k.sun(280, 74, 30, k.acc('#fff3c4'));
    var d1 = k.land('#f0c27a', true), d2 = k.land('#e0a25e'), d3 = k.land('#c98446');
    s += k.scallop(150, 3, 22, d1);
    s += k.pyramid(96, 146, 110, 66, k.acc('#f4cf8e'), k.land('#c98a50'));
    s += k.pyramid(170, 150, 62, 36, k.acc('#f4cf8e'), k.land('#c98a50'));
    s += k.roll(176, 18, 4, d2);
    // ruined columns
    var col = k.neutral('#f0dcbc');
    s += '<rect x="312" y="140" width="10" height="34" rx="2" fill="' + col + '"/><rect x="309" y="137" width="16" height="5" rx="2" fill="' + col + '"/>' +
      '<rect x="336" y="152" width="10" height="22" rx="2" fill="' + col + '"/><path d="M336 152L346 148V152Z" fill="' + col + '"/>';
    s += k.roll(208, 10, 4, d3);
    s += k.road([160, 250, 180, 208, 250, 194, 232, 168], 130, 6, k.neutral('#a87a52'), k.neutral('#f4dcb4'), k.neutral('#fff2d8'));
    s += k.cactus(46, 222, 1.3, k.land('#5a9a5c')) + k.cactus(352, 226, 1.1, k.land('#5a9a5c')) + k.cactus(276, 188, 0.6, k.land('#6aa46a'));
    s += '<g' + k.cls('drift2') + '><path d="M30 60Q60 56 90 60" stroke="' + k.sky('#ffffff') + '" stroke-width="3" stroke-linecap="round" opacity=".6"/><path d="M200 40Q230 36 260 40" stroke="' + k.sky('#ffffff') + '" stroke-width="2.5" stroke-linecap="round" opacity=".5"/></g>';
    return s;
  };

  SCENES.coast = function (k) {
    var s = k.skyRect('#5ec3ef', '#e9f9ff');
    s += k.sun(90, 52, 17, k.acc('#fff0a0'));
    s += k.cloud(240, 36, 1, k.sky('#ffffff')) + k.cloud(360, 62, 0.7, k.sky('#ffffff'), true);
    s += k.gulls([[180, 58, 1], [196, 50, 0.8], [300, 80, 0.7]], k.neutral('#ffffff'));
    var sea = k.land('#2fa9c9', true), sea2 = k.land('#4cc3d8', true);
    s += '<rect x="-10" y="118" width="420" height="80" fill="' + sea + '"/>';
    // island
    s += '<path d="M300 120Q320 98 344 104Q360 96 376 120Z" fill="' + k.land('#4e9e72') + '"/>';
    s += '<g' + k.cls('wave') + '>';
    for (var i = 0; i < 4; i++) {
      var y = 128 + i * 10, d = 'M-30 ' + y;
      for (var x = -30; x < 440; x += 24) d += 'q6 -3 12 0t12 0';
      s += '<path d="' + d + '" fill="none" stroke="' + sea2 + '" stroke-width="1.6" stroke-linecap="round" opacity="' + (0.9 - i * 0.15) + '"/>';
    }
    s += '</g>';
    s += k.scallop(168, 5, 10, k.land('#f2dba2'));
    s += k.roll(196, 8, 4, k.land('#ecca88'));
    s += k.road([290, 250, 300, 212, 220, 194, 250, 166], 110, 8, k.neutral('#dcdfe2'), k.neutral('#ffffff'), k.pri('#ef8a5a', 0.3));
    // umbrella
    var u1 = k.pri('#ef6a5a', 0.25), u2 = k.neutral('#ffffff');
    s += '<path d="M110 220V190" stroke="' + k.neutral('#8a7a6a') + '" stroke-width="2"/>' +
      '<path d="M90 192A20 14 0 0 1 130 192Q125 188 120 192Q115 188 110 192Q105 188 100 192Q95 188 90 192Z" fill="' + u1 + '"/>' +
      '<path d="M104 192Q106 180 110 178Q106 184 104 192ZM116 192Q114 180 110 178Q114 184 116 192Z" fill="' + u2 + '"/>';
    s += k.palm(40, 210, 1.1, k.land('#a37a54'), k.land('#3a9a62')) + k.palm(370, 236, 1.3, k.land('#a37a54'), k.land('#3a9a62')) + k.palm(350, 180, 0.7, k.land('#a37a54'), k.land('#3a9a62'));
    return s;
  };

  SCENES.jungle = function (k) {
    var s = k.skyRect('#8fd8c0', '#eefae8');
    s += k.sun(250, 48, 14, k.acc('#fff6c0'));
    var cliff = k.land('#6f8f6a', true), water = k.sky('#d8f4ff');
    // cliff + waterfall
    s += '<path d="M118 150C120 110 126 70 146 52C160 40 178 46 192 40C210 34 232 38 248 50C268 64 278 110 284 150Z" fill="' + cliff + '"/>';
    s += '<path d="M132 74C150 56 170 60 190 50C212 42 236 46 262 70C246 62 222 58 204 64C180 72 160 68 132 74Z" fill="' + k.land('#4e9a5a') + '"/>';
    s += '<path d="M188 56Q199 52 212 56L222 152H178Z" fill="' + water + '" opacity=".92"/>';
    s += '<path d="M192 60L186 150M200 58V150M208 60L214 150" stroke="' + k.neutral('#ffffff') + '" stroke-width="1.6" stroke-dasharray="8 10" stroke-linecap="round"' + k.cls('fallw') + '/>';
    s += k.glow(199, 150, 30, k.neutral('#ffffff'), 0.7, true);
    s += k.scallop(150, 4, 26, k.land('#4c9a5a'));
    s += k.roll(178, 16, 5, k.land('#3a8550', true));
    s += k.road([190, 250, 210, 212, 236, 192, 206, 156], 110, 6, k.neutral('#a87c52'), k.land('#6a5034'), null);
    // big framing leaves
    var lf = k.land('#2e7a48'), lf2 = k.land('#3f9a58');
    var leaf = function (x, y, rot, sc, c) {
      return '<g' + k.cls('sway') + k.delay(-k.r(0, 5)) + '><path d="M0 0C10 -18 40 -22 64 -8C40 -6 18 -2 0 0Z" fill="' + c + '" transform="translate(' + x + ' ' + y + ') rotate(' + rot + ') scale(' + sc + ')"/></g>';
    };
    s += leaf(-6, 70, -10, 1.3, lf) + leaf(-6, 120, 12, 1.1, lf2) + leaf(-4, 200, -24, 1.4, lf) + leaf(406, 60, 190, 1.3, lf) + leaf(406, 110, 168, 1.2, lf2) + leaf(406, 210, 200, 1.4, lf);
    // vines
    s += '<path d="M60 -4Q66 30 58 60" fill="none" stroke="' + lf2 + '" stroke-width="2.4" stroke-linecap="round"' + k.cls('sway') + '/>' +
      '<path d="M340 -4Q332 24 342 48" fill="none" stroke="' + lf2 + '" stroke-width="2.4" stroke-linecap="round"' + k.cls('sway') + k.delay(-2) + '/>';
    s += k.tree(110, 160, 0.9, k.land('#2f7a46'), k.land('#6a4a30')) + k.tree(300, 158, 1, k.land('#2f7a46'), k.land('#6a4a30'));
    return s;
  };

  SCENES.ghost = function (k) {
    var s = k.skyRect('#1c1436', '#8a6aa8', '#3e2c66');
    s += k.stars(26, 100, k.acc('#ffffff'));
    s += k.moon(300, 54, 20, k.acc('#f6eeff'));
    var sil = k.land('#2e2250'), sil2 = k.land('#1e1638', true);
    s += k.scallop(150, 4, 18, k.land('#4a3a72'));
    // spires
    [[60, 150, 14, 70], [86, 150, 10, 46], [330, 150, 12, 60]].forEach(function (t) {
      s += k.tower(t[0], t[1], t[2], t[3], sil, sil, k.acc('#ffd88a'));
    });
    // bare tree
    s += '<path d="M200 152V118M200 130L186 116M200 124L214 108M214 108L220 112M186 116L180 108" fill="none" stroke="' + sil + '" stroke-width="3" stroke-linecap="round"/>';
    s += k.roll(182, 12, 5, sil2);
    // plank road: edge dashes
    s += k.road([220, 250, 250, 212, 160, 196, 190, 160], 120, 6, k.neutral('#6a5a7a'), k.neutral('#4a3c5c'), k.neutral('#9a88aa'), { kerb: k.neutral('#5a4a6c') });
    // wisps
    var wisp = k.pri('#b8f0ff', 0.4);
    [[120, 120], [280, 110], [360, 186], [60, 196]].forEach(function (w, i) {
      s += '<g' + k.cls('float') + k.delay(-i * 1.7) + '>' + k.glow(w[0], w[1], 12, wisp, 0.6) + '<path d="M' + w[0] + ' ' + (w[1] - 5) + 'a4 4 0 0 1 4 4q0 5 -4 9q-4 -4 -4 -9a4 4 0 0 1 4 -4z" fill="' + wisp + '" opacity=".9"/></g>';
    });
    return s;
  };

  SCENES.stadium = function (k) {
    var s = k.skyRect('#16203e', '#4e5f92', '#2a3866');
    s += k.stars(20, 80, k.acc('#ffffff'));
    var bowl = k.land('#3a3f6a', true), crowd = k.neutral('#6a72a0');
    // floodlights with beams
    [[50, 40], [350, 40]].forEach(function (f, i) {
      var dir = i ? -1 : 1;
      s += '<g opacity=".13"><path d="M' + f[0] + ' ' + (f[1] + 4) + 'L' + (f[0] + dir * 170) + ' 190L' + (f[0] + dir * 90) + ' 200Z" fill="' + k.acc('#fff4c8') + '"' + k.cls('pulse') + '/></g>';
      s += '<path d="M' + f[0] + ' ' + f[1] + 'V150" stroke="' + k.neutral('#7a82a8') + '" stroke-width="3"/>' +
        '<rect x="' + (f[0] - 12) + '" y="' + (f[1] - 8) + '" width="24" height="12" rx="3" fill="' + k.neutral('#9aa2c2') + '"/>';
      for (var j = 0; j < 3; j++) s += '<circle cx="' + (f[0] - 7 + j * 7) + '" cy="' + (f[1] - 2) + '" r="2.4" fill="' + k.acc('#fffbe8') + '"/>';
      s += k.glow(f[0], f[1] - 2, 24, k.acc('#fff4c8'), 0.5, true);
    });
    // stands
    s += '<path d="M0 150Q200 74 400 150V170H0Z" fill="' + bowl + '"/>';
    for (var i = 0; i < 90; i++) {
      var t = k.rnd(), x = t * 400, top = 150 - Math.sin(t * Math.PI) * 60;
      var y = k.r(top + 4, 160);
      s += '<circle cx="' + F(x) + '" cy="' + F(y) + '" r="1.3" fill="' + (i % 7 ? crowd : k.acc('#ffd25a')) + '"' + (i % 9 ? '' : k.cls('tw') + k.delay(-k.r(0, 4))) + '/>';
    }
    s += '<rect x="-10" y="158" width="420" height="8" fill="' + k.pri('#9a5ad8', 0.3) + '"/>';
    // dirt mounds
    var dirt = k.land('#b07848'), dirt2 = k.land('#9a6640', true);
    s += '<rect x="-10" y="166" width="420" height="80" fill="' + dirt2 + '"/>';
    s += k.scallop(196, 6, 14, dirt);
    s += k.road([200, 250, 190, 214, 220, 190, 200, 168], 160, 30, mix(dirt, '#5a3a22', 0.25), null, k.neutral('#f6e6d0'));
    return s;
  };

  SCENES.garden = function (k) {
    var s = k.skyRect('#8ccff0', '#fdf3e6');
    s += k.sun(330, 46, 15, k.acc('#fff0b8'));
    s += k.cloud(90, 40, 0.9, k.sky('#ffffff'), true);
    var wall = k.neutral('#f8eadf'), roof = k.pri('#e892b0', 0.3);
    // palace
    s += '<rect x="130" y="96" width="140" height="60" rx="6" fill="' + wall + '"/>';
    s += '<path d="M176 96A24 24 0 0 1 224 96Z" fill="' + roof + '"/><rect x="198" y="58" width="4" height="16" rx="2" fill="' + roof + '"/>';
    [[130, 82], [270, 82]].forEach(function (t) {
      s += '<rect x="' + (t[0] - 10) + '" y="' + t[1] + '" width="20" height="74" rx="4" fill="' + wall + '"/><path d="M' + (t[0] - 12) + ' ' + t[1] + 'A12 14 0 0 1 ' + (t[0] + 12) + ' ' + t[1] + 'Z" fill="' + roof + '"/>';
    });
    for (var w = 0; w < 5; w++) s += '<path d="M' + (150 + w * 24) + ' 140V128A4 4 0 0 1 ' + (158 + w * 24) + ' 128V140Z" fill="' + k.sky('#a8d4f0') + '"/>';
    s += k.roll(160, 6, 4, k.land('#8fcf7a'));
    // hedge balls
    var hedge = k.land('#4f9a58'), hedge2 = k.land('#3e8a4c', true);
    [[40, 162, 12], [70, 166, 9], [334, 162, 12], [362, 166, 9]].forEach(function (h) {
      s += '<path d="' + cookie(h[0], h[1] - h[2], h[2], 8, 0.08) + '" fill="' + hedge + '"/>';
    });
    s += k.roll(190, 6, 4, hedge2);
    s += k.road([230, 250, 240, 214, 180, 190, 200, 160], 110, 16, k.neutral('#eadfce'), k.neutral('#ffffff'), null);
    // fountain
    var water = k.sky('#bfe8ff');
    s += '<ellipse cx="80" cy="214" rx="30" ry="8" fill="' + wall + '"/><ellipse cx="80" cy="212" rx="24" ry="5" fill="' + water + '"/>';
    s += '<path d="M80 210Q66 180 60 206M80 210Q94 180 100 206M80 210V186" fill="none" stroke="' + water + '" stroke-width="2.2" stroke-linecap="round" stroke-dasharray="5 4"' + k.cls('dash') + '/>';
    // flower beds
    for (var f = 0; f < 22; f++) {
      var fx = f < 11 ? k.r(260, 400) : k.r(0, 140), fy = k.r(206, 238);
      if (f >= 11 && Math.abs(fx - 80) < 34 && fy < 222) continue;
      s += '<circle cx="' + F(fx) + '" cy="' + F(fy) + '" r="' + F(k.r(1.6, 2.6)) + '" fill="' + [roof, k.acc('#ffd25a'), k.neutral('#ffffff')][f % 3] + '"/>';
    }
    return s;
  };

  SCENES.castle = function (k) {
    var s = k.skyRect('#1e1012', '#9a3a26', '#4a1a1c');
    s += k.stars(10, 60, k.acc('#ffc8a0'));
    s += k.moon(70, 46, 14, k.acc('#ffd0a0'));
    var stone = k.land('#40343a'), stone2 = k.land('#2e2428', true), fire = k.acc('#ff9a3a');
    // fortress
    s += k.tower(200, 156, 40, 96, stone, null, fire);
    s += k.tower(150, 156, 30, 66, stone, null, fire) + k.tower(250, 156, 30, 66, stone, null, fire);
    s += k.tower(112, 156, 20, 44, stone) + k.tower(288, 156, 20, 44, stone);
    s += '<rect x="112" y="122" width="176" height="34" fill="' + stone + '"/>';
    s += '<path d="M188 156V138A12 12 0 0 1 212 138V156Z" fill="' + mix(fire, stone, 0.5) + '"/>';
    // banner
    s += '<path d="M200 60V40" stroke="' + stone + '" stroke-width="2"/><path d="M200 40H216L212 45L216 50H200Z" fill="' + k.pri('#d84a3a', 0.25) + '"' + k.cls('sway') + '/>';
    s += k.glow(200, 170, 160, fire, 0.4, true);
    s += k.scallop(170, 5, 14, stone2);
    // lava moat
    s += '<path d="M-10 196Q100 186 200 196T410 192V250H-10Z" fill="' + fire + '"' + k.cls('pulse') + '/>';
    s += k.road([200, 250, 200, 220, 200, 190, 200, 160], 100, 26, k.neutral('#5a4a4c'), k.neutral('#2a2022'), k.neutral('#8a7a7a'), { kerb: k.acc('#ffb45a') });
    for (var e = 0; e < 10; e++) s += '<circle cx="' + F(k.r(10, 390)) + '" cy="' + F(k.r(120, 200)) + '" r="' + F(k.r(0.8, 1.8)) + '" fill="' + fire + '"' + k.cls('ember') + k.delay(-k.r(0, 6)) + '/>';
    return s;
  };

  SCENES.autumn = function (k) {
    var s = k.skyRect('#f2b47a', '#fdebd2', '#f8cf9e');
    s += k.sun(90, 60, 18, k.acc('#fff2c8'));
    var c1 = k.land('#e0703a'), c2 = k.land('#d84a3a', true), c3 = k.acc('#f2b03a'), trunk = k.land('#6a4630');
    s += k.scallop(150, 5, 26, k.land('#e8a060', true));
    // distant canopies
    [[150, 132, 16, c3], [260, 128, 20, c1], [360, 138, 14, c2]].forEach(function (t) {
      s += '<path d="' + cookie(t[0], t[1], t[2], 7, 0.1, 10) + '" fill="' + mix(t[3], k.sky('#fbe3c6'), 0.35) + '"/>';
    });
    s += k.roll(182, 12, 5, k.land('#c8673a'));
    // wooden track
    s += k.road([170, 250, 190, 212, 270, 196, 240, 164], 120, 6, k.neutral('#a0704a'), k.neutral('#6a4630'), k.neutral('#f2d8b0'));
    // giant framing trees: trunks + soft cookie canopies
    s += '<path d="M30 250V120Q30 104 40 96M30 150Q14 140 6 128" fill="none" stroke="' + trunk + '" stroke-width="12" stroke-linecap="round"/>';
    s += '<path d="M372 250V110Q372 96 362 86M372 160Q390 150 398 140" fill="none" stroke="' + trunk + '" stroke-width="13" stroke-linecap="round"/>';
    [[30, 70, 52, c2, 9], [-6, 128, 30, c1, 7], [372, 56, 58, c1, 9], [404, 132, 30, c3, 7]].forEach(function (t) {
      s += '<g' + k.cls('sway') + k.delay(-k.r(0, 5)) + '><path d="' + cookie(t[0], t[1], t[2], t[4], 0.08, k.r(0, 40)) + '" fill="' + t[3] + '"/>' +
        '<path d="' + cookie(t[0] - t[2] * 0.25, t[1] - t[2] * 0.3, t[2] * 0.45, t[4], 0.1) + '" fill="' + k.acc('#ffd08a') + '" opacity=".35"/></g>';
    });
    // falling leaves
    var lc = [c1, c2, c3];
    for (var i = 0; i < 12; i++) {
      var x = k.r(10, 390), y = k.r(0, 140);
      s += '<path d="M' + F(x) + ' ' + F(y) + 'q3 -4 6 0q-3 4 -6 0z" fill="' + lc[i % 3] + '"' + k.cls('leaf') + k.delay(-k.r(0, 9)) + '/>';
    }
    return s;
  };

  /* ---------------- motion ---------------- */

  function motionCss(P) {
    var a = function (n, kf, dur, ease, extra) {
      return '.' + P + n + '{animation:' + P + kf + ' ' + dur + 's ' + (ease || 'ease-in-out') + ' infinite' + (extra || '') + '}';
    };
    return '<style>' +
      '.' + P + 'spin,.' + P + 'spinr,.' + P + 'sway,.' + P + 'bob,.' + P + 'leaf,.' + P + 'float{transform-box:fill-box;transform-origin:center}' +
      '.' + P + 'sway{transform-origin:50% 100%}' +
      '@media (prefers-reduced-motion:no-preference){' +
      a('drift', 'dr', 22, null, ' alternate') + a('drift2', 'dr', 34, null, ' alternate-reverse') +
      a('tw', 'tw', 3.2) + a('spin', 'sp', 40, 'linear') + a('spinr', 'spr', 26, 'linear') +
      a('pulse', 'pu', 5) + a('sway', 'sw', 5, null, ' alternate') + a('bob', 'bo', 4.5) +
      a('rise', 'ri', 6, 'ease-out') + a('fall', 'fa', 8, 'linear') + a('fallw', 'fw', 1.2, 'linear') +
      a('dash', 'da', 3, 'linear') + a('wave', 'wa', 6) + a('ember', 'em', 6, 'ease-out') +
      a('flick', 'fl', 3.5) + a('float', 'fo', 6) + a('leaf', 'lf', 9, 'linear') + a('shoot', 'sh', 9, 'ease-in') +
      '@keyframes ' + P + 'dr{from{transform:translateX(-14px)}to{transform:translateX(14px)}}' +
      '@keyframes ' + P + 'tw{0%,100%{opacity:1}50%{opacity:.25}}' +
      '@keyframes ' + P + 'sp{to{transform:rotate(360deg)}}' +
      '@keyframes ' + P + 'spr{to{transform:rotate(-360deg)}}' +
      '@keyframes ' + P + 'pu{0%,100%{opacity:1}50%{opacity:.72}}' +
      '@keyframes ' + P + 'sw{from{transform:rotate(-3deg)}to{transform:rotate(3deg)}}' +
      '@keyframes ' + P + 'bo{0%,100%{transform:translateY(0)}50%{transform:translateY(-3px)}}' +
      '@keyframes ' + P + 'ri{0%{transform:translate(0,4px) scale(.7);opacity:0}25%{opacity:.85}100%{transform:translate(6px,-22px) scale(1.4);opacity:0}}' +
      '@keyframes ' + P + 'fa{0%{transform:translate(0,-10px);opacity:0}15%{opacity:1}85%{opacity:1}100%{transform:translate(-14px,44px);opacity:0}}' +
      '@keyframes ' + P + 'fw{to{stroke-dashoffset:-18}}' +
      '@keyframes ' + P + 'da{to{stroke-dashoffset:38}}' +
      '@keyframes ' + P + 'wa{0%,100%{transform:translateX(0)}50%{transform:translateX(-12px)}}' +
      '@keyframes ' + P + 'em{0%{transform:translateY(0);opacity:0}20%{opacity:1}100%{transform:translateY(-30px);opacity:0}}' +
      '@keyframes ' + P + 'fl{0%,100%{opacity:1}40%{opacity:.75}60%{opacity:.95}}' +
      '@keyframes ' + P + 'fo{0%,100%{transform:translateY(0);opacity:.9}50%{transform:translateY(-6px);opacity:.55}}' +
      '@keyframes ' + P + 'lf{0%{transform:translate(0,-6px) rotate(0);opacity:0}15%{opacity:1}85%{opacity:1}100%{transform:translate(-22px,60px) rotate(300deg);opacity:0}}' +
      '@keyframes ' + P + 'sh{0%,82%{transform:translate(0,0);opacity:0}86%{opacity:1}100%{transform:translate(-90px,30px);opacity:0}}' +
      '}</style>';
  }

  /* ---------------- public ---------------- */

  function postcard(theme, roles, opts) {
    opts = opts || {};
    if (!SCENES[theme]) theme = 'circuit';
    var k = new Kit(roles, opts, theme);
    var body = SCENES[theme](k);
    var P = k.P, anim = opts.animate !== false, vig = opts.vignette !== false;
    if (vig) {
      k.defs.push('<radialGradient id="' + P + 'vg" cx=".5" cy=".45" r=".75"><stop offset=".6" stop-color="' + k.R.surface + '" stop-opacity="0"/><stop offset="1" stop-color="' + k.R.surface + '" stop-opacity="' + (k.dark ? 0.32 : 0.16) + '"/></radialGradient>');
    }
    return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 240" preserveAspectRatio="xMidYMid slice" width="100%" height="100%" role="img"' +
      (opts.title ? ' aria-label="' + esc(opts.title) + '"' : ' aria-hidden="true"') + ' class="' + P + ' star-art-postcard" data-theme="' + theme + '">' +
      (anim ? motionCss(P) : '') +
      '<defs>' + k.defs.join('') + '</defs>' + body +
      (vig ? '<rect x="-10" y="-10" width="420" height="260" fill="url(#' + P + 'vg)" pointer-events="none"/>' : '') +
      '</svg>';
  }

  // Cup emblems: original rounded glyphs on M3 cookie shapes.
  var EMBLEMS = [
    { lobes: 9, depth: 0.07, glyph: function (g, c) { // mushroom
      return '<path d="M11.5 25C11.5 15.5 17.5 10.5 24 10.5S36.5 15.5 36.5 25Z" fill="' + g + '" stroke="' + g + '" stroke-width="2.5" stroke-linejoin="round"/>' +
        '<rect x="19" y="25.5" width="10" height="11" rx="4" fill="' + g + '"/>' +
        '<circle cx="19" cy="18" r="2.8" fill="' + c + '"/><circle cx="28.5" cy="16.5" r="2.2" fill="' + c + '"/><circle cx="32" cy="22.5" r="1.5" fill="' + c + '"/>';
    } },
    { lobes: 6, depth: 0.1, glyph: function (g, c) { // flower
      var s = '';
      for (var i = 0; i < 5; i++) {
        var a = -Math.PI / 2 + i * Math.PI * 2 / 5;
        s += '<circle cx="' + F(24 + 6.8 * Math.cos(a)) + '" cy="' + F(24 + 6.8 * Math.sin(a)) + '" r="5.6" fill="' + g + '"/>';
      }
      return s + '<circle cx="24" cy="24" r="4" fill="' + c + '"/><circle cx="24" cy="24" r="1.8" fill="' + g + '"/>';
    } },
    { lobes: 12, depth: 0.06, glyph: function (g, c) { // star
      var d = '';
      for (var i = 0; i < 10; i++) {
        var a = -Math.PI / 2 + i * Math.PI / 5, r = i % 2 ? 5.8 : 12.5;
        d += (i ? 'L' : 'M') + F(24 + r * Math.cos(a)) + ' ' + F(25 + r * Math.sin(a));
      }
      return '<path d="' + d + 'Z" fill="' + g + '" stroke="' + g + '" stroke-width="3" stroke-linejoin="round"/>' +
        '<circle cx="21.5" cy="24" r="1.3" fill="' + c + '"/><circle cx="26.5" cy="24" r="1.3" fill="' + c + '"/>';
    } },
    { lobes: 8, depth: 0.08, glyph: function (g, c) { // crown
      return '<path d="M13 33V19L19 25L24 15L29 25L35 19V33Z" fill="' + g + '" stroke="' + g + '" stroke-width="2.6" stroke-linejoin="round"/>' +
        '<circle cx="13" cy="17.5" r="2.2" fill="' + g + '"/><circle cx="24" cy="13" r="2.2" fill="' + g + '"/><circle cx="35" cy="17.5" r="2.2" fill="' + g + '"/>' +
        '<rect x="13" y="28" width="22" height="2.4" rx="1.2" fill="' + c + '"/><circle cx="24" cy="23.5" r="1.8" fill="' + c + '"/>';
    } },
    { lobes: 7, depth: 0.09, glyph: function (g, c) { // scallop shell
      var d = 'M24 36L12.5 22', n = 5;
      for (var i = 0; i < n; i++) {
        var a0 = Math.PI + i * Math.PI / n, a1 = Math.PI + (i + 1) * Math.PI / n;
        var x1 = 24 + 12 * Math.cos(a1), y1 = 22 + 11 * Math.sin(a1);
        d += 'A' + F(12 * Math.sin(Math.PI / n / 2) + 0.4) + ' ' + F(12 * Math.sin(Math.PI / n / 2) + 0.4) + ' 0 0 1 ' + F(x1 - (i === n - 1 ? 0.5 : 0)) + ' ' + F(y1);
      }
      d += 'Z';
      var ribs = '';
      for (var j = 1; j < n; j++) {
        var a = Math.PI + j * Math.PI / n;
        ribs += 'M24 34L' + F(24 + 10 * Math.cos(a)) + ' ' + F(22 + 9.5 * Math.sin(a));
      }
      return '<path d="' + d + '" fill="' + g + '" stroke="' + g + '" stroke-width="2" stroke-linejoin="round"/>' +
        '<path d="' + ribs + '" stroke="' + c + '" stroke-width="1.6" stroke-linecap="round"/>' +
        '<rect x="20" y="33.5" width="8" height="4" rx="2" fill="' + g + '"/>';
    } },
    { lobes: 10, depth: 0.06, glyph: function (g, c) { // banana
      return '<path d="M17 15C16.5 25 22 32 33 32.5C31.5 36.5 24.5 38 19 34.5C12.5 30.5 11 22 13 15Z" fill="' + g + '" stroke="' + g + '" stroke-width="3" stroke-linejoin="round"/>' +
        '<path d="M13.2 15.5L12.6 10.5Q14.8 9.2 16.8 10.4L16.8 15.5Z" fill="' + g + '" stroke="' + g + '" stroke-width="1.6" stroke-linejoin="round"/>' +
        '<circle cx="34.2" cy="33.6" r="1.6" fill="' + c + '"/>' +
        '<path d="M15.6 21C16.6 27.5 21 32 27.5 34" fill="none" stroke="' + c + '" stroke-width="1.5" stroke-linecap="round"/>';
    } },
    { lobes: 5, depth: 0.12, glyph: function (g, c) { // leaf
      return '<path d="M13.5 34.5C11.5 21 21 12 35.5 12C36.5 26 28 35 13.5 34.5Z" fill="' + g + '" stroke="' + g + '" stroke-width="2" stroke-linejoin="round"/>' +
        '<path d="M12 36.5L30 18M20 28.5H26M24 24.5V19.5" fill="none" stroke="' + c + '" stroke-width="1.7" stroke-linecap="round"/>';
    } },
    { lobes: 4, depth: 0.14, glyph: function (g, c) { // lightning
      return '<path d="M27.5 10L15 27H23L20 38L33.5 20.5H25.5Z" fill="' + g + '" stroke="' + g + '" stroke-width="2.6" stroke-linejoin="round"/>';
    } }
  ];

  function emblem(cupIndex, roles, size) {
    var R = {}, k;
    for (k in DEFAULT_ROLES) R[k] = DEFAULT_ROLES[k];
    if (roles) for (k in roles) if (roles[k]) R[k] = roles[k];
    var e = EMBLEMS[((cupIndex | 0) % 8 + 8) % 8];
    size = size || 48;
    var shape = cookie(24, 24, 22.5, e.lobes, e.depth, -90 / e.lobes * (e.lobes % 2 ? 1 : 0));
    return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48" width="' + size + '" height="' + size + '" aria-hidden="true" class="star-art-emblem">' +
      '<path d="' + shape + '" fill="' + R.primaryContainer + '"/>' +
      '<path d="' + cookie(24, 24, 19.5, e.lobes, e.depth, -90 / e.lobes * (e.lobes % 2 ? 1 : 0)) + '" fill="none" stroke="' + R.primary + '" stroke-opacity=".28" stroke-width="1"/>' +
      e.glyph(R.onPrimaryContainer, R.primaryContainer) + '</svg>';
  }

  function courseTheme(courseId) {
    var i = courseId | 0;
    return COURSE_THEMES[i] || 'circuit';
  }

  window.StarArt = {
    THEMES: THEMES.slice(),
    COURSE_THEMES: COURSE_THEMES.slice(),
    courseTheme: courseTheme,
    postcard: postcard,
    emblem: emblem,
    mix: mix
  };
})();
