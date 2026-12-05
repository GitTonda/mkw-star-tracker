"""Anti-aliased sprites for the Tk overlay.

Tk's canvas draws polygons and round line caps without anti-aliasing on X11,
so stars and rounded ends look jagged. These helpers pre-render the curved bits
(stars, circles, rounded corners) once with Pillow at 4x and downscale, then
cache them as PhotoImages. Straight parts stay plain canvas rectangles, which
are always crisp. Without Pillow, `available()` is False and callers fall back
to plain canvas drawing.
"""
from __future__ import annotations

import math

try:
    from PIL import Image, ImageDraw, ImageTk
    _HAVE_PIL = True
except ImportError:  # optional dependency
    _HAVE_PIL = False

SS = 4  # supersampling factor


def available() -> bool:
    return _HAVE_PIL


def _rgba(color: str, alpha: int = 255) -> tuple[int, int, int, int]:
    c = color.lstrip("#")
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16), alpha


def star_points(cx: float, cy: float, r: float, inner: float = 0.45) -> list[tuple[float, float]]:
    pts = []
    for i in range(10):
        a = -math.pi / 2 + i * math.pi / 5
        rr = r if i % 2 == 0 else r * inner
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    return pts


class Sprites:
    def __init__(self, master) -> None:
        self.master = master
        self._cache: dict = {}

    def _make(self, key, w: int, h: int, draw):
        img = self._cache.get(key)
        if img is None:
            big = Image.new("RGBA", (max(1, w) * SS, max(1, h) * SS), (0, 0, 0, 0))
            draw(ImageDraw.Draw(big), SS)
            small = big.resize((max(1, w), max(1, h)), Image.LANCZOS)
            img = ImageTk.PhotoImage(small, master=self.master)
            self._cache[key] = img
            if len(self._cache) > 600:  # sizes animate; keep the cache bounded
                self._cache.pop(next(iter(self._cache)))
        return img

    def star(self, r: float, fill: str = "", outline: str = "", width: float = 0):
        """A star centred in its image; image size 2*(r + width) + 2."""
        r = round(r * 2) / 2
        pad = width + 1
        size = int(math.ceil(2 * (r + pad)))

        def draw(d, s):
            c = size * s / 2
            pts = [(x, y) for x, y in star_points(c, c, r * s)]
            if fill:
                d.polygon(pts, fill=_rgba(fill))
            if outline and width:
                d.line(pts + [pts[0]], fill=_rgba(outline), width=max(1, round(width * s)), joint="curve")
        return self._make(("star", r, fill, outline, width), size, size, draw)

    def circle(self, d_px: float, color: str):
        d_px = max(1, round(d_px))

        def draw(d, s):
            d.ellipse((0, 0, d_px * s - 1, d_px * s - 1), fill=_rgba(color))
        return self._make(("circle", d_px, color), d_px, d_px, draw)

    def corner(self, r: float, color: str, which: str):
        """A quarter disc of radius r for a rounded-rectangle corner (nw/ne/sw/se)."""
        r = max(1, round(r))

        def draw(d, s):
            R = r * s
            # the disc centre sits at the inner corner of this quarter
            cx, cy = (0 if which in ("ne", "se") else R), (0 if which in ("sw", "se") else R)
            d.ellipse((cx - R, cy - R, cx + R - 1, cy + R - 1), fill=_rgba(color))
        return self._make(("corner", r, color, which), r, r, draw)


def rounded_rect(canvas, sprites: Sprites, x0, y0, x1, y1, r, color, tags=()):
    """A smooth rounded rectangle: three crisp rectangles plus four AA corners.
    Returns the list of item ids."""
    r = max(0, min(r, (x1 - x0) / 2, (y1 - y0) / 2))
    x0, y0, x1, y1 = round(x0), round(y0), round(x1), round(y1)
    ri = round(r)
    items = [
        canvas.create_rectangle(x0 + ri, y0, x1 - ri, y1, fill=color, outline="", tags=tags),
        canvas.create_rectangle(x0, y0 + ri, x0 + ri, y1 - ri, fill=color, outline="", tags=tags),
        canvas.create_rectangle(x1 - ri, y0 + ri, x1, y1 - ri, fill=color, outline="", tags=tags),
    ]
    if ri:
        for which, x, y in (("nw", x0, y0), ("ne", x1 - ri, y0), ("sw", x0, y1 - ri), ("se", x1 - ri, y1 - ri)):
            items.append(canvas.create_image(x, y, image=sprites.corner(ri, color, which), anchor="nw", tags=tags))
    return items


def pill_line(canvas, sprites: Sprites, xa, ya, xb, yb, thickness, color, tags=()):
    """A horizontal or vertical bar with round ends (like capstyle=round, but smooth)."""
    t = thickness
    if abs(yb - ya) < 0.5:  # horizontal
        x0, x1 = min(xa, xb), max(xa, xb)
        if x1 - x0 < t:
            return [canvas.create_image((x0 + x1) / 2, ya, image=sprites.circle(t, color), tags=tags)]
        return [canvas.create_rectangle(round(x0 + t / 2), round(ya - t / 2), round(x1 - t / 2), round(ya + t / 2),
                                        fill=color, outline="", tags=tags),
                canvas.create_image(x0 + t / 2, ya, image=sprites.circle(t, color), tags=tags),
                canvas.create_image(x1 - t / 2, ya, image=sprites.circle(t, color), tags=tags)]
    y0, y1 = min(ya, yb), max(ya, yb)  # vertical
    return [canvas.create_rectangle(round(xa - t / 2), round(y0 + t / 2), round(xa + t / 2), round(y1 - t / 2),
                                    fill=color, outline="", tags=tags),
            canvas.create_image(xa, y0 + t / 2, image=sprites.circle(t, color), tags=tags),
            canvas.create_image(xa, y1 - t / 2, image=sprites.circle(t, color), tags=tags)]
