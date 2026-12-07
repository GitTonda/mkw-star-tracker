/* Star Tracker art, Delta style: track maps drawn from your own driving line, and the
   eight cup icons. Plain SVG strings; window.StarArt = {track, cupIcon, kart}. */
"use strict";
(function () {
  const COURSES = ["Mario Circuit", "Moo Moo Meadows", "Mushroom Gorge", "Grumble Volcano", "Toad's Factory", "Coconut Mall",
    "DK Summit", "Wario's Gold Mine", "Luigi Circuit", "Daisy Circuit", "Moonview Highway", "Maple Treeway", "Bowser's Castle",
    "Rainbow Road", "Dry Dry Ruins", "Koopa Cape", "GCN Peach Beach", "GCN Mario Circuit", "GCN Waluigi Stadium",
    "GCN DK Mountain", "DS Yoshi Falls", "DS Desert Hills", "DS Peach Gardens", "DS Delfino Square", "SNES Mario Circuit 3",
    "SNES Ghost Valley 2", "N64 Mario Raceway", "N64 Sherbet Land", "N64 Bowser's Castle", "N64 DK's Jungle Parkway",
    "GBA Bowser Castle 3", "GBA Shy Guy Beach"];
  const ICONS = [
    '<path d="M4 12a8 8 0 0 1 16 0z"/><path d="M9 12v5a3 3 0 0 0 6 0v-5"/>',
    '<circle cx="12" cy="9" r="2.5"/><path d="M12 6.5a3 3 0 1 1 2.6 1.2M12 6.5a3 3 0 1 0-2.6 1.2M9.6 10.5a3 3 0 1 0 1.2 2.6M14.4 10.5a3 3 0 1 1-1.2 2.6"/><path d="M12 12v9"/>',
    '<path d="M12 3l2.6 5.6 6 .7-4.5 4.1 1.2 6L12 16.5 6.7 19.4l1.2-6L3.4 9.3l6-.7z"/>',
    '<path d="M4 18h16l-2-10-4 4-2-6-2 6-4-4z"/>',
    '<path d="M5 15a7 7 0 0 1 14 0z"/><path d="M4 15h16v3H4z"/>',
    '<path d="M6 5c-1 7 3 13 12 13M6 5c3 1 5 5 5 9"/>',
    '<path d="M5 19c0-9 5-14 14-14 0 9-5 14-14 14z"/><path d="M5 19l9-9"/>',
    '<path d="M13 3L6 13h5l-1 8 7-10h-5z"/>'];
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));

  const KIND = {
    kart: '<path d="M3 14h18l-2-5H8L6 7H4z"/><circle cx="7" cy="16.5" r="2"/><circle cx="17" cy="16.5" r="2"/>',
    bike: '<circle cx="5.5" cy="16" r="3"/><circle cx="18.5" cy="16" r="3"/><path d="M5.5 16l4-7h5l4 7M9.5 9h-3M14.5 9l1.5-3h2"/>',
    character: '<circle cx="12" cy="8" r="4"/><path d="M4 21c1-5 4-7 8-7s7 2 8 7"/>',
    mode: '<path d="M12 3l2.6 5.6 6 .7-4.5 4.1 1.2 6L12 16.5 6.7 19.4l1.2-6L3.4 9.3l6-.7z"/>',
  };
  function kindIcon(kind, cls = "icon") {
    return `<svg class="${cls}" viewBox="0 0 24 24" aria-hidden="true">${KIND[kind] || KIND.mode}</svg>`;
  }

  function cupIcon(cup, cls = "icon") {
    return `<svg class="${cls}" viewBox="0 0 24 24" aria-hidden="true">${ICONS[cup] || ICONS[2]}</svg>`;
  }

  // A course like a broadcast track graphic: a wide dark band, a thin white line on it, a gold
  // start tick, optionally a kart that laps it. Without a recorded race: a name plate.
  function track(points, opts = {}) {
    const name = opts.name || "";
    if (!points || points.length < 4) {
      return `<div class="noplate">${opts.cup !== undefined ? cupIcon(opts.cup) : ""}<span>${esc(name)}</span><small>${opts.empty || "not raced yet"}</small></div>`;
    }
    const xs = points.map(p => p[0]), zs = points.map(p => p[1]);
    const x0 = Math.min(...xs), x1 = Math.max(...xs), z0 = Math.min(...zs), z1 = Math.max(...zs);
    const w = Math.max(x1 - x0, z1 - z0, 1), pad = w * 0.08;
    const d = "M" + points.map(p => p[0] + " " + p[1]).join("L") + "Z";
    const [sx, sz] = points[0];
    return `<svg class="trk" viewBox="${x0 - pad} ${z0 - pad} ${x1 - x0 + 2 * pad} ${z1 - z0 + 2 * pad}" preserveAspectRatio="xMidYMid meet" role="img" aria-label="${esc(name)} track map">
      <path d="${d}" fill="none" stroke="var(--line)" stroke-width="${(w * 0.07).toFixed(0)}" stroke-linejoin="round"/>
      <path class="trk-line" d="${d}" fill="none" stroke="var(--ink)" stroke-width="${(w * (opts.thin || 0.014)).toFixed(0)}" stroke-linejoin="round"/>
      <line x1="${sx - w * 0.05}" y1="${sz}" x2="${sx + w * 0.05}" y2="${sz}" stroke="var(--gold)" stroke-width="${(w * 0.02).toFixed(0)}"/>
      ${opts.kart ? `<circle class="kart" r="${(w * 0.024).toFixed(0)}" cx="${sx}" cy="${sz}" fill="var(--gold)"/>` : ""}</svg>`;
  }

  // Karts lap their tracks while the page is visible; one shared animation frame, none when hidden.
  const karts = new Set();
  let raf = 0;
  function frame(now) {
    raf = 0;
    for (const k of karts) {
      if (!k.line.isConnected) { karts.delete(k); continue; }
      if (k.off) continue;
      const p = k.line.getPointAtLength(((now / 9000) % 1) * k.len);
      k.dot.setAttribute("cx", p.x); k.dot.setAttribute("cy", p.y);
    }
    if (karts.size && !document.hidden) raf = requestAnimationFrame(frame);
  }
  const seen = new IntersectionObserver(es => es.forEach(e => { for (const k of karts) if (k.svg === e.target) k.off = !e.isIntersecting; }));
  function kart(root) {
    root.querySelectorAll("svg.trk").forEach(svg => {
      const line = svg.querySelector(".trk-line"), dot = svg.querySelector(".kart");
      const len = line.getTotalLength();
      line.style.setProperty("--len", len);
      line.classList.add("draw");
      requestAnimationFrame(() => requestAnimationFrame(() => line.classList.remove("draw")));
      if (!dot || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
      karts.add({svg, line, dot, len, off: false});
      seen.observe(svg);
    });
    if (karts.size && !raf) raf = requestAnimationFrame(frame);
  }
  document.addEventListener("visibilitychange", () => { if (!document.hidden && karts.size && !raf) raf = requestAnimationFrame(frame); });

  window.StarArt = {COURSES, track, cupIcon, kindIcon, kart};
})();
