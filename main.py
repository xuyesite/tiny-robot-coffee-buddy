#!/usr/bin/env python3
"""Tiny Robot Coffee Buddy Art Jam -- Brewster, a tiny robot holding coffee.

Draws one 1024x1024 PNG of a small rust-orange robot sitting at a wooden
cafe table, both hands wrapped around a dark-blue mug of hot coffee, steam
curling up, warm window light behind. Everything is drawn from scratch with
plain geometry on a pixel buffer; no images, no text, no network, no
randomness, deterministic output.

Coordinate space: a single 1024x1024 design space. All drawing helpers take
design coordinates and scale them internally by SS (supersample factor 2),
so nothing can drift between scaled and unscaled positions. The 2048x2048
render is downsampled 2x2 to the final 1024x1024 PNG.

Only the Python standard library is used (math, os, struct, zlib), because
the grading sandbox is python:3.13-slim with no Pillow or numpy.
"""

import math
import os
import struct
import zlib

DESIGN = 1024          # design space, square
SS = 2                 # supersample factor
W = DESIGN * SS        # render width (2048)
H = DESIGN * SS        # render height (2048)
OUT = 1024             # final PNG size


# ---------------------------------------------------------------- colours
def hx(s):
    """'#rrggbb' -> (r, g, b)."""
    s = s.lstrip("#")
    return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))


def mix(a, b, t):
    """Linear blend of two rgb colours; t=0 -> a, t=1 -> b."""
    return (round(a[0] + (b[0] - a[0]) * t),
            round(a[1] + (b[1] - a[1]) * t),
            round(a[2] + (b[2] - a[2]) * t))


# Palette -- warm cafe, rust-orange robot, cyan glowing eyes.
BG_TOP = hx("#1f2e25")       # deep forest green, top of background
BG_MID = hx("#3a4a36")       # olive green, middle
BG_LOW = hx("#54402c")       # warm brown where wall meets table
GLOW = hx("#ffb852")         # golden window light
GLOW_SOFT = hx("#e08a28")
TABLE = hx("#6b4226")         # wooden table
TABLE_EDGE = hx("#8b5e3c")    # table top edge highlight
TABLE_DARK = hx("#4a2d18")    # plank lines / table shade
BODY = hx("#b85228")          # rust-orange shell
BODY_DARK = hx("#8a3a1a")     # shell shade
BODY_LIGHT = hx("#d2691e")    # shell top light (approx, blended)
BELLY = hx("#f0e5cb")         # cream belly panel
BELLY_SHADE = hx("#d1be9a")
SCREEN = hx("#161e24")        # charcoal face screen
EYE = hx("#36f0e6")           # glowing cyan eye
EYE_DEEP = hx("#1cbfae")      # eye lower half
CREAM = hx("#f5ead0")         # highlights / smile / brows
BLUSH = hx("#f08a8a")
JOINT = hx("#4a3e3d")         # dark iron grey (arms, ears, feet)
JOINT_LIGHT = hx("#6a5a55")
MUG = hx("#1e405a")           # dark blue ceramic mug
MUG_LIGHT = hx("#4d82a3")     # mug highlight
COFFEE = hx("#3d1a04")        # coffee surface
COFFEE_LIGHT = hx("#5a2c0e")
ANTENNA_BALL = hx("#ffb852")
GOLD = hx("#e8a33d")
STEAM = (255, 250, 235)
BLACK = (0, 0, 0)


# ---------------------------------------------------------------- canvas
class Canvas:
    """RGB pixel buffer with scanline shape fills.

    The buffer is one bytearray of W*H*3. Fills are done row by row with
    slice assignment, which keeps the pure-Python render fast.
    """

    def __init__(self, w, h, bg):
        self.w = w
        self.h = h
        self.buf = bytearray(bytes(bg) * (w * h))

    def _row(self, y):
        return y * self.w * 3

    def span(self, y, x0, x1, colour):
        """Fill one horizontal run [x0, x1) on render row y."""
        if y < 0 or y >= self.h or x1 <= x0:
            return
        x0 = max(0, x0)
        x1 = min(self.w, x1)
        if x1 <= x0:
            return
        base = self._row(y) + x0 * 3
        n = x1 - x0
        self.buf[base:base + n * 3] = bytes(colour) * n

    def px(self, x, y, colour):
        if 0 <= x < self.w and 0 <= y < self.h:
            base = self._row(y) + x * 3
            self.buf[base:base + 3] = bytes(colour)

    def blend_px(self, x, y, colour, alpha):
        """Alpha-blend one pixel over what is already there."""
        if 0 <= x < self.w and 0 <= y < self.h and 0.0 < alpha <= 1.0:
            base = self._row(y) + x * 3
            b = self.buf
            ia = 1.0 - alpha
            b[base] = round(colour[0] * alpha + b[base] * ia)
            b[base + 1] = round(colour[1] * alpha + b[base + 1] * ia)
            b[base + 2] = round(colour[2] * alpha + b[base + 2] * ia)

    def rect(self, x0, y0, x1, y1, colour):
        for y in range(y0, y1):
            self.span(y, x0, x1, colour)

    def ellipse(self, cx, cy, rx, ry, colour):
        """Filled ellipse, centre/radii in render pixels."""
        if rx <= 0 or ry <= 0:
            return
        for y in range(max(0, cy - ry), min(self.h, cy + ry + 1)):
            dy = (y - cy) / ry
            half = rx * math.sqrt(max(0.0, 1.0 - dy * dy))
            self.span(y, int(cx - half), int(cx + half) + 1, colour)

    def ellipse_alpha(self, cx, cy, rx, ry, colour, alpha):
        """Filled ellipse blended over the background (soft shapes)."""
        if rx <= 0 or ry <= 0 or alpha <= 0.0:
            return
        for y in range(max(0, cy - ry), min(self.h, cy + ry + 1)):
            dy = (y - cy) / ry
            half = rx * math.sqrt(max(0.0, 1.0 - dy * dy))
            for x in range(max(0, int(cx - half)), min(self.w, int(cx + half) + 1)):
                self.blend_px(x, y, colour, alpha)

    def soft_disc(self, cx, cy, r, colour, peak):
        """A disc whose alpha falls off towards the rim (glow / bokeh)."""
        if r <= 0:
            return
        for y in range(max(0, cy - r), min(self.h, cy + r + 1)):
            dy = (y - cy) / r
            half = r * math.sqrt(max(0.0, 1.0 - dy * dy))
            for x in range(max(0, int(cx - half)), min(self.w, int(cx + half) + 1)):
                d = math.sqrt(((x - cx) / r) ** 2 + dy * dy)
                a = peak * max(0.0, 1.0 - d * d)
                if a > 0.01:
                    self.blend_px(x, y, colour, a)

    def radial_glow(self, cx, cy, r, colour, peak):
        """Smooth radial glow, alpha falling to zero at the rim.

        Evaluated on a 2x2 render-pixel grid (one final output pixel per
        block, so no blockiness survives the downsample) to keep the
        pure-Python loop fast over a large radius.
        """
        if r <= 0 or peak <= 0.0:
            return
        buf = self.buf
        w3 = self.w * 3
        r2 = float(r * r)
        x0 = max(0, cx - r)
        x1 = min(self.w, cx + r)
        y0 = max(0, cy - r)
        y1 = min(self.h, cy + r)
        cr, cg, cb = colour
        for y in range(y0, y1, 2):
            dy = y - cy
            dy2 = dy * dy
            for x in range(x0, x1, 2):
                dx = x - cx
                d2 = dx * dx + dy2
                if d2 >= r2:
                    continue
                fall = 1.0 - d2 / r2
                a = peak * fall * fall
                if a < 0.01:
                    continue
                ia = 1.0 - a
                for yy in (y, y + 1):
                    if yy >= self.h:
                        continue
                    for xx in (x, x + 1):
                        if xx >= self.w:
                            continue
                        base = yy * w3 + xx * 3
                        buf[base] = round(cr * a + buf[base] * ia)
                        buf[base + 1] = round(cg * a + buf[base + 1] * ia)
                        buf[base + 2] = round(cb * a + buf[base + 2] * ia)

    def roundrect(self, x0, y0, x1, y1, r, colour):
        """Filled rounded rectangle, render-pixel coordinates."""
        r = min(r, (x1 - x0) // 2, (y1 - y0) // 2)
        for y in range(y0, y1):
            if y < y0 + r:                      # top corners
                dy = (y0 + r) - y
                inset = r - int(r * math.sqrt(max(0.0, 1.0 - (dy / r) ** 2)))
                self.span(y, x0 + inset, x1 - inset, colour)
            elif y >= y1 - r:                   # bottom corners
                dy = y - (y1 - r - 1)
                inset = r - int(r * math.sqrt(max(0.0, 1.0 - (dy / r) ** 2)))
                self.span(y, x0 + inset, x1 - inset, colour)
            else:                               # straight middle
                self.span(y, x0, x1, colour)

    def polygon(self, points, colour):
        """Filled polygon (even-odd scanline), render-pixel points."""
        if len(points) < 3:
            return
        ys = [p[1] for p in points]
        for y in range(max(0, min(ys)), min(self.h, max(ys) + 1)):
            xs = []
            n = len(points)
            for i in range(n):
                x0, y0 = points[i]
                x1, y1 = points[(i + 1) % n]
                if (y0 <= y < y1) or (y1 <= y < y0):
                    t = (y - y0) / (y1 - y0)
                    xs.append(x0 + t * (x1 - x0))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.span(y, int(xs[i]), int(xs[i + 1]) + 1, colour)

    def thick_line(self, x0, y0, x1, y1, width, colour):
        """A line with round caps, drawn as a quad plus end discs."""
        dx, dy = x1 - x0, y1 - y0
        length = math.hypot(dx, dy)
        if length == 0:
            self.ellipse(x0, y0, width // 2, width // 2, colour)
            return
        nx, ny = -dy / length * width / 2, dx / length * width / 2
        self.polygon([(int(x0 + nx), int(y0 + ny)), (int(x1 + nx), int(y1 + ny)),
                      (int(x1 - nx), int(y1 - ny)), (int(x0 - nx), int(y0 - ny))],
                     colour)
        self.ellipse(x0, y0, width // 2, width // 2, colour)
        self.ellipse(x1, y1, width // 2, width // 2, colour)


# Design-space helpers: every shape below is placed in the 1024 design
# space; the helpers scale by SS so the whole picture shares one space.
def S(v):
    return int(round(v * SS))


def D_ellipse(cv, cx, cy, rx, ry, colour):
    cv.ellipse(S(cx), S(cy), S(rx), S(ry), colour)


def D_ellipse_alpha(cv, cx, cy, rx, ry, colour, alpha):
    cv.ellipse_alpha(S(cx), S(cy), S(rx), S(ry), colour, alpha)


def D_disc(cv, cx, cy, r, colour, peak):
    cv.soft_disc(S(cx), S(cy), S(r), colour, peak)


def D_roundrect(cv, x, y, w, h, r, colour):
    cv.roundrect(S(x), S(y), S(x + w), S(y + h), S(r), colour)


def D_line(cv, x0, y0, x1, y1, width, colour):
    cv.thick_line(S(x0), S(y0), S(x1), S(y1), S(width), colour)


def D_poly(cv, points, colour):
    cv.polygon([(S(x), S(y)) for x, y in points], colour)


# ---------------------------------------------------------------- scene
def vertical_gradient(cv):
    """Warm cafe wall: forest green at the top melting into warm brown."""
    for y in range(H):
        t = y / H
        if t < 0.45:
            c = mix(BG_TOP, BG_MID, t / 0.45)
        else:
            c = mix(BG_MID, BG_LOW, (t - 0.45) / 0.55)
        cv.span(y, 0, W, c)


def background(cv):
    vertical_gradient(cv)
    # Golden window light, upper right: one smooth radial glow that fades
    # to nothing at its rim, so no ring edge shows against the wall.
    cv.radial_glow(S(745), S(215), S(470), GLOW, 0.62)
    cv.radial_glow(S(745), S(215), S(210), mix(GLOW, (255, 240, 200), 0.35), 0.35)
    # Bokeh bubbles drifting in the warm light.
    D_disc(cv, 880, 120, 46, (255, 214, 130), 0.28)
    D_disc(cv, 620, 110, 30, (255, 214, 130), 0.22)
    D_disc(cv, 930, 300, 34, (255, 190, 110), 0.20)
    D_disc(cv, 130, 180, 40, (255, 205, 120), 0.16)
    D_disc(cv, 210, 90, 24, (255, 220, 150), 0.20)


def table(cv):
    D_rect = cv.rect
    D_rect(S(0), S(762), S(1024), S(1024), TABLE)
    D_rect(S(0), S(762), S(1024), S(776), TABLE_EDGE)
    # Plank seams.
    D_rect(S(0), S(862), S(1024), S(868), TABLE_DARK)
    D_rect(S(0), S(948), S(1024), S(954), TABLE_DARK)
    # Soft shadow where the robot sits.
    D_ellipse_alpha(cv, 512, 846, 250, 32, BLACK, 0.30)
    D_ellipse_alpha(cv, 512, 846, 190, 24, BLACK, 0.25)


def antenna(cv):
    # Stem first (behind the body), then the glowing amber ball on top.
    D_line(cv, 512, 330, 512, 232, 14, JOINT)
    D_disc(cv, 512, 212, 56, ANTENNA_BALL, 0.22)
    D_ellipse(cv, 512, 212, 27, 27, ANTENNA_BALL)
    D_ellipse(cv, 512, 212, 16, 16, mix(ANTENNA_BALL, (255, 255, 255), 0.45))
    D_ellipse(cv, 506, 205, 6, 6, (255, 255, 255))
    # Two tiny sparkles beside the antenna.
    sparkle(cv, 606, 176, 13)
    sparkle(cv, 424, 196, 10)


def sparkle(cv, cx, cy, r):
    D_poly(cv, [(cx, cy - r), (cx + r * 0.28, cy - r * 0.28),
                (cx + r, cy), (cx + r * 0.28, cy + r * 0.28),
                (cx, cy + r), (cx - r * 0.28, cy + r * 0.28),
                (cx - r, cy), (cx - r * 0.28, cy - r * 0.28)],
           mix(GOLD, (255, 255, 255), 0.35))


def feet(cv):
    D_roundrect(cv, 428, 792, 78, 46, 18, JOINT)
    D_roundrect(cv, 518, 792, 78, 46, 18, JOINT)
    D_roundrect(cv, 428, 792, 78, 12, 6, JOINT_LIGHT)
    D_roundrect(cv, 518, 792, 78, 12, 6, JOINT_LIGHT)


def body(cv):
    # Shade rim: a slightly larger, darker egg peeking out bottom-right.
    D_ellipse(cv, 522, 572, 208, 258, BODY_DARK)
    # Main egg body.
    D_ellipse(cv, 512, 560, 205, 255, BODY)
    # Warm top-left light falling on the shell (soft radial falloff, so no
    # hard crescent edge shows on the orange).
    D_disc(cv, 438, 420, 110, (255, 225, 170), 0.20)
    D_disc(cv, 430, 400, 60, (255, 238, 205), 0.18)
    # Cream belly panel.
    D_ellipse(cv, 512, 662, 126, 132, BELLY_SHADE)
    D_ellipse(cv, 512, 656, 122, 126, BELLY)
    # A couple of tiny belly rivets.
    D_ellipse(cv, 512, 760, 7, 7, BELLY_SHADE)
    D_ellipse(cv, 512, 786, 7, 7, BELLY_SHADE)


def ears(cv):
    for cx in (300, 724):
        D_ellipse(cv, cx, 470, 30, 30, JOINT)
        D_ellipse(cv, cx, 470, 14, 14, GOLD)
        D_ellipse(cv, cx - 4, 466, 5, 5, (255, 240, 190))


def face(cv):
    # Charcoal face screen.
    D_roundrect(cv, 372, 380, 280, 180, 44, SCREEN)
    D_roundrect(cv, 372, 380, 280, 14, 7, hx("#232e38"))
    # Big glowing cyan eyes.
    for cx in (448, 576):
        D_ellipse(cv, cx, 468, 40, 56, EYE)
        D_ellipse(cv, cx, 492, 38, 34, EYE_DEEP)
        D_ellipse(cv, cx - 12, 446, 12, 14, (255, 255, 255))
        D_ellipse(cv, cx + 12, 486, 5, 5, (255, 255, 255))
    # Happy raised brows.
    D_line(cv, 414, 402, 482, 392, 9, CREAM)
    D_line(cv, 542, 392, 610, 402, 9, CREAM)
    # Little smile low on the screen.
    smile(cv, 512, 522, 34, 16)
    # Pink blush on the cheeks, just below the screen's lower corners
    # (soft discs, so the blush melts into the shell).
    D_disc(cv, 392, 566, 22, BLUSH, 0.50)
    D_disc(cv, 632, 566, 22, BLUSH, 0.50)


def smile(cv, cx, cy, rx, ry):
    """A small downward arc (the smile), as a chain of round dots."""
    steps = 24
    for i in range(steps + 1):
        t = math.pi * i / steps
        x = cx - rx * math.cos(t)
        y = cy + ry * math.sin(t) * 0.9 - ry * 0.25
        D_ellipse(cv, x, y, 5, 5, CREAM)


def arms(cv):
    # Arms reach from the shoulders forward to the mug; drawn before the
    # mug so the mug sits in front, hands drawn after it to grip the sides.
    D_line(cv, 336, 636, 400, 690, 34, JOINT)
    D_line(cv, 400, 690, 452, 714, 34, JOINT)
    D_line(cv, 688, 636, 624, 690, 34, JOINT)
    D_line(cv, 624, 690, 572, 714, 34, JOINT)


def mug(cv):
    # Handle first (right side), overlapping the mug's edge; the hole shows
    # the robot's orange shell behind it, as it would in real life.
    cv.ellipse(S(614), S(736), S(40), S(50), MUG)
    cv.ellipse(S(614), S(736), S(20), S(30), BODY)
    # Mug body.
    D_roundrect(cv, 412, 660, 200, 152, 26, MUG)
    # Coffee surface seen from above the rim.
    D_ellipse(cv, 512, 666, 100, 18, COFFEE)
    D_ellipse(cv, 512, 664, 82, 13, COFFEE_LIGHT)
    D_ellipse(cv, 486, 662, 22, 5, hx("#7a4520"))
    # Rim and side highlights.
    D_roundrect(cv, 412, 660, 200, 12, 6, MUG_LIGHT)
    D_roundrect(cv, 424, 690, 16, 96, 8, mix(MUG, (255, 255, 255), 0.35))
    # Hands gripping the mug's sides, on top of the body.
    D_ellipse(cv, 448, 718, 27, 27, JOINT)
    D_ellipse(cv, 576, 718, 27, 27, JOINT)
    D_ellipse(cv, 440, 710, 8, 8, JOINT_LIGHT)
    D_ellipse(cv, 568, 710, 8, 8, JOINT_LIGHT)


def steam(cv):
    """Three curling steam wisps above the mug, as chains of soft discs."""
    # Shorter wisps, so the steam stays clear of the smile on the screen.
    for base_x, phase, height in ((468, 0.0, 88), (512, 2.1, 100), (556, 4.2, 88)):
        steps = 16
        for i in range(steps + 1):
            t = i / steps
            y = 652 - t * height
            x = base_x + 13 * math.sin(phase + t * 3.4)
            r = 13 - 5 * t
            a = 0.34 * (1.0 - t * 0.65)
            D_ellipse_alpha(cv, x, y, r, r * 1.35, STEAM, a)


def draw():
    cv = Canvas(W, H, BG_TOP)
    background(cv)
    table(cv)
    antenna(cv)
    feet(cv)
    body(cv)
    ears(cv)
    face(cv)
    arms(cv)
    mug(cv)
    steam(cv)
    return cv


# ---------------------------------------------------------------- PNG out
def downsample(cv):
    """Average each 2x2 block of the 2048 render into one 1024 pixel."""
    src = cv.buf
    w = cv.w
    out = bytearray(OUT * OUT * 3)
    for oy in range(OUT):
        sy = oy * 2
        srow0 = sy * w * 3
        srow1 = (sy + 1) * w * 3
        orow = oy * OUT * 3
        for ox in range(OUT):
            sx = ox * 2 * 3
            i0 = srow0 + sx
            i1 = srow1 + sx
            for c in range(3):
                out[orow + ox * 3 + c] = (
                    src[i0 + c] + src[i0 + 3 + c]
                    + src[i1 + c] + src[i1 + 3 + c] + 2) // 4
    return out


def png_bytes(rgb, width, height):
    """Encode RGB bytes as a PNG. Tries the Up filter and no filter, keeps
    whichever compresses smaller; deterministic (fixed zlib level)."""
    raw_up = bytearray()
    raw_none = bytearray()
    prev = bytes(width * 3)
    for y in range(height):
        row = rgb[y * width * 3:(y + 1) * width * 3]
        raw_none.append(0)
        raw_none += row
        raw_up.append(2)
        raw_up += bytes((b - p) & 0xFF for b, p in zip(row, prev))
        prev = row
    data_up = zlib.compress(bytes(raw_up), 6)
    data_none = zlib.compress(bytes(raw_none), 6)
    data = data_up if len(data_up) <= len(data_none) else data_none

    def chunk(kind, payload):
        return (struct.pack(">I", len(payload)) + kind + payload +
                struct.pack(">I", zlib.crc32(kind + payload) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", data) + chunk(b"IEND", b""))


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    png = png_bytes(downsample(draw()), OUT, OUT)
    path = os.path.join(out_dir, "entry.png")
    with open(path, "wb") as f:
        f.write(png)
    print("wrote %s (%d bytes)" % (path, len(png)))


if __name__ == "__main__":
    main()
