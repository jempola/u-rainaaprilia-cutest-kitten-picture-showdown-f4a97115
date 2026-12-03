#!/usr/bin/env python3
"""Cutest Kitten Picture Showdown — u-rainaaprilia-cutest-kitten-picture-showdown-f4a97115.

A self-contained Python 3.13 (stdlib only) program that draws one
AI-generated kitten picture and writes it to /output/entry.png.

Scene: a tiny ginger tabby kitten with huge melting amber eyes peeks out of
an open cardboard box, paws draped over the rim, striped tail curled up
beside it and a red ball of yarn at its side. Warm cream light, soft bokeh.

Gate: whole PNG, 1024 x 1024, at most 1 MiB. The program is fully
deterministic (no randomness, no clock, no network, no files outside this
one) and renders in a few seconds at 2x supersampling with a box downsample.
"""

import math
import os
import struct
import zlib

W = H = 1024
S = 2  # supersampling factor
SW, SH = W * S, H * S

buf = bytearray(SW * SH * 3)


# ---------------------------------------------------------------- raster core
def fill_span(y, x0, x1, rgb):
    """Fill supersampled row y over [x0, x1) with a solid colour."""
    if x1 <= x0 or y < 0 or y >= SH:
        return
    x0 = max(0, x0)
    x1 = min(SW, x1)
    n = x1 - x0
    if n <= 0:
        return
    o = (y * SW + x0) * 3
    buf[o:o + 3 * n] = bytes(rgb) * n


def blend_px(o, rgb, alpha):
    ia = 1.0 - alpha
    buf[o] = int(rgb[0] * alpha + buf[o] * ia + 0.5)
    buf[o + 1] = int(rgb[1] * alpha + buf[o + 1] * ia + 0.5)
    buf[o + 2] = int(rgb[2] * alpha + buf[o + 2] * ia + 0.5)


def ellipse(cx, cy, rx, ry, rgb, clip=None):
    """Solid ellipse. Coords in 1024-space. clip=(x0,y0,x1,y1) optional."""
    cx, cy, rx, ry = cx * S, cy * S, rx * S, ry * S
    y0 = max(0, int(math.floor(cy - ry)))
    y1 = min(SH - 1, int(math.ceil(cy + ry)))
    if clip is not None:
        y0 = max(y0, int(clip[1] * S))
        y1 = min(y1, int(clip[3] * S) - 1)
    for y in range(y0, y1 + 1):
        dy = (y + 0.5 - cy) / ry
        if abs(dy) >= 1.0:
            continue
        dx = rx * math.sqrt(1.0 - dy * dy)
        xa = int(math.ceil(cx - dx))
        xb = int(math.floor(cx + dx)) + 1
        if clip is not None:
            xa = max(xa, int(clip[0] * S))
            xb = min(xb, int(clip[2] * S))
        fill_span(y, xa, xb, rgb)


def ellipse_alpha(cx, cy, rx, ry, rgb, alpha):
    """Translucent ellipse (per-pixel blend). Coords in 1024-space."""
    cx, cy, rx, ry = cx * S, cy * S, rx * S, ry * S
    y0 = max(0, int(math.floor(cy - ry)))
    y1 = min(SH - 1, int(math.ceil(cy + ry)))
    for y in range(y0, y1 + 1):
        dy = (y + 0.5 - cy) / ry
        if abs(dy) >= 1.0:
            continue
        dx = rx * math.sqrt(1.0 - dy * dy)
        xa = max(0, int(math.ceil(cx - dx)))
        xb = min(SW, int(math.floor(cx + dx)) + 1)
        o = (y * SW + xa) * 3
        for _ in range(xa, xb):
            blend_px(o, rgb, alpha)
            o += 3


def disc_radial(cx, cy, r, rgb, alpha_max, bg):
    """Soft radial glow disc, stepped into solid sub-spans (fast, no
    per-pixel loop). bg(y1024) gives the background colour at that row."""
    cx, cy, r = cx * S, cy * S, r * S
    nseg = 26
    y0 = max(0, int(math.floor(cy - r)))
    y1 = min(SH - 1, int(math.ceil(cy + r)))
    for y in range(y0, y1 + 1):
        dy = (y + 0.5 - cy) / r
        if abs(dy) >= 1.0:
            continue
        dx = r * math.sqrt(1.0 - dy * dy)
        xa = int(math.ceil(cx - dx))
        xb = int(math.floor(cx + dx)) + 1
        span = xb - xa
        if span <= 0:
            continue
        seg = max(1, span // nseg)
        brow = bg((y + 0.5) / S)
        x = xa
        while x < xb:
            xe = min(xb, x + seg)
            mx = (x + xe) / 2.0
            d = math.hypot(mx - cx, y + 0.5 - cy) / r
            a = alpha_max * (1.0 - d) * (1.0 - d)
            col = tuple(
                int(rgb[i] * a + brow[i] * (1.0 - a) + 0.5) for i in range(3)
            )
            fill_span(y, x, xe, col)
            x = xe


def polygon(pts, rgb):
    """Scanline-filled polygon. pts in 1024-space."""
    pts = [(x * S, y * S) for x, y in pts]
    ys = [p[1] for p in pts]
    y0 = max(0, int(math.floor(min(ys))))
    y1 = min(SH - 1, int(math.ceil(max(ys))))
    n = len(pts)
    for y in range(y0, y1 + 1):
        yc = y + 0.5
        xs = []
        for i in range(n):
            x0, y0p = pts[i]
            x1, y1p = pts[(i + 1) % n]
            if (y0p <= yc < y1p) or (y1p <= yc < y0p):
                t = (yc - y0p) / (y1p - y0p)
                xs.append(x0 + t * (x1 - x0))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            fill_span(y, int(math.ceil(xs[i])), int(math.floor(xs[i + 1])) + 1, rgb)


def rrect(x, y, w, h, r, rgb):
    """Solid rounded rectangle. Coords in 1024-space."""
    # central horizontal band + vertical band + corner quarter-ellipses
    for yy in range(int(y * S), int((y + h) * S)):
        pass  # replaced below by explicit spans
    # horizontal band (full width, middle height)
    y0 = int((y + r) * S)
    y1 = int((y + h - r) * S)
    for yy in range(y0, y1):
        fill_span(yy, int(x * S), int((x + w) * S), rgb)
    # vertical band (middle width, full height)
    x0 = int((x + r) * S)
    x1 = int((x + w - r) * S)
    for yy in range(int(y * S), int((y + h) * S)):
        fill_span(yy, x0, x1, rgb)
    # four corner quarter-ellipses
    ellipse(x + r, y + r, r, r, rgb, clip=(x, y, x + r, y + r))
    ellipse(x + w - r, y + r, r, r, rgb, clip=(x + w - r, y, x + w, y + r))
    ellipse(x + r, y + h - r, r, r, rgb, clip=(x, y + h - r, x + r, y + h))
    ellipse(x + w - r, y + h - r, r, r, rgb,
            clip=(x + w - r, y + h - r, x + w, y + h))


def stroke_line(x0, y0, x1, y1, width, rgb):
    """Thick line drawn as overlapping circles along the segment."""
    dist = math.hypot(x1 - x0, y1 - y0)
    steps = max(1, int(dist * S * 1.5))
    for i in range(steps + 1):
        t = i / steps
        ellipse(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t,
                width / 2.0, width / 2.0, rgb)


def stroke_arc(cx, cy, r, a0, a1, width, rgb):
    steps = max(2, int(abs(a1 - a0) * r * S / 2.0))
    for i in range(steps + 1):
        a = a0 + (a1 - a0) * i / steps
        ellipse(cx + r * math.cos(a), cy + r * math.sin(a),
                width / 2.0, width / 2.0, rgb)


def bez(p0, p1, p2, t):
    u = 1.0 - t
    return (u * u * p0[0] + 2 * u * t * p1[0] + t * t * p2[0],
            u * u * p0[1] + 2 * u * t * p1[1] + t * t * p2[1])


# ------------------------------------------------------------------- colours
GINGER = (246, 178, 104)
GINGER_DARK = (221, 138, 53)
CREAM = (255, 246, 230)
CREAM_CHEST = (255, 242, 220)
PINK_NOSE = (239, 143, 143)
PINK_INNER = (247, 168, 160)
PINK_BLUSH = (242, 160, 160)
BOX_TOP = (210, 154, 88)
BOX_BOT = (189, 131, 72)
BOX_FLAP = (217, 164, 94)
BOX_DARK = (138, 90, 40)
AMBER = (232, 161, 58)
AMBER_LIGHT = (242, 185, 90)
DARK = (36, 22, 16)
RED_YARN = (217, 79, 79)
RED_YARN_DARK = (176, 58, 58)
HEART = (217, 106, 90)
WHISKER = (255, 246, 232)


def bg_color(y):
    """Warm vertical gradient: cream at top, deeper peach at bottom."""
    t = max(0.0, min(1.0, y / (H - 1)))
    top = (255, 230, 196)
    bot = (246, 205, 158)
    return tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3))


# --------------------------------------------------------------------- scene
def draw_scene():
    # 1. background gradient
    for y in range(SH):
        fill_span(y, 0, SW, bg_color((y + 0.5) / S))

    # 2. warm glow behind the kitten
    disc_radial(512, 480, 430, (255, 244, 214), 0.16, bg_color)

    # 3. soft bokeh
    for (bx, by, br, al) in [
        (150, 180, 55, 0.14), (880, 140, 70, 0.12), (920, 420, 45, 0.12),
        (90, 480, 40, 0.12), (860, 300, 30, 0.14), (200, 320, 28, 0.12),
        (760, 90, 35, 0.12),
    ]:
        disc_radial(bx, by, br, (255, 240, 200), al, bg_color)

    # 4. soft ground shadow under the box
    ellipse_alpha(512, 928, 360, 32, (120, 70, 30), 0.10)
    ellipse_alpha(512, 926, 290, 20, (120, 70, 30), 0.08)

    # 5. tail: curled up on the right, drawn as circles along a bezier
    tail_pts = [bez((810, 730), (895, 600), (860, 470), t / 24.0)
                for t in range(25)]
    tail_pts.append(bez((810, 730), (895, 600), (860, 470), 1.0))
    for i, (tx, ty) in enumerate(tail_pts):
        r = 36 - 10 * (i / (len(tail_pts) - 1))
        ellipse(tx, ty, r, r, GINGER)
    # tail stripes: short thick lines across the tail at intervals
    for t, wdt in [(0.30, 62), (0.50, 58), (0.70, 52), (0.88, 46)]:
        px, py = bez((810, 730), (895, 600), (860, 470), t)
        qx, qy = bez((810, 730), (895, 600), (860, 470), min(1.0, t + 0.03))
        dx, dy = qx - px, qy - py
        L = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / L, dx / L
        stroke_line(px - nx * wdt / 2, py - ny * wdt / 2,
                    px + nx * wdt / 2, py + ny * wdt / 2, 13, GINGER_DARK)

    # 6. box: left flap, dark interior, front face with vertical gradient
    polygon([(205, 645), (115, 600), (135, 690), (205, 690)], BOX_FLAP)
    for yy in range(int(624 * S), int(652 * S)):
        fill_span(yy, int(218 * S), int(806 * S), BOX_DARK)
    # front face, rounded corners, top lighter than bottom
    for y in range(int(648 * S), int(918 * S)):
        t = (y / S - 648) / (918 - 648)
        col = tuple(int(BOX_TOP[i] + (BOX_BOT[i] - BOX_TOP[i]) * t)
                    for i in range(3))
        xa, xb = 205, 819
        dtop = y / S - 648
        dbot = 918 - y / S
        for d in (dtop, dbot):
            if d < 10:
                inset = 10 - math.sqrt(max(0.0, 100 - d * d))
                xa = max(xa, 205 + inset)
                xb = min(xb, 819 - inset)
        fill_span(y, int(xa * S), int(xb * S), col)
    # rim highlight
    for yy in range(int(648 * S), int(652 * S)):
        fill_span(yy, int(210 * S), int(814 * S), (226, 175, 110))

    # 7. kitten chest fluff above the rim
    ellipse(512, 705, 135, 85, CREAM_CHEST)
    for fx in (400, 450, 512, 574, 624):
        ellipse(fx, 640, 34, 30, CREAM_CHEST)

    # 8. yarn thread from the ball up to the right paw (over the box)
    for (ax, ay, bx, by) in [(762, 842, 720, 800), (720, 800, 690, 740),
                             (690, 740, 665, 700), (665, 700, 648, 688)]:
        stroke_line(ax, ay, bx, by, 4, RED_YARN)

    # 9. head
    ellipse(512, 505, 168, 168, GINGER)
    # cheek fluff along the jaw
    for (fx, fy, fr) in [(360, 600, 26), (392, 640, 24), (632, 640, 24),
                         (664, 600, 26), (352, 545, 22), (672, 545, 22)]:
        ellipse(fx, fy, fr, fr, GINGER)

    # 10. ears (outer ginger, inner pink): wide triangles rooted in the head
    polygon([(348, 432), (420, 312), (492, 420)], GINGER)
    polygon([(378, 412), (422, 348), (468, 406)], PINK_INNER)
    polygon([(676, 432), (604, 312), (532, 420)], GINGER)
    polygon([(646, 412), (602, 348), (556, 406)], PINK_INNER)

    # 11. forehead + cheek tabby stripes
    rrect(478, 375, 12, 52, 6, GINGER_DARK)
    rrect(506, 372, 12, 58, 6, GINGER_DARK)
    rrect(534, 375, 12, 52, 6, GINGER_DARK)
    stroke_line(368, 505, 402, 522, 9, GINGER_DARK)
    stroke_line(372, 540, 404, 550, 9, GINGER_DARK)
    stroke_line(656, 505, 622, 522, 9, GINGER_DARK)
    stroke_line(652, 540, 620, 550, 9, GINGER_DARK)

    # 12. muzzle patch
    ellipse(512, 590, 62, 40, CREAM)

    # 13. eyes: big amber irises, round dark pupils, glossy highlights
    for ex in (448, 576):
        ellipse(ex, 512, 37, 43, (58, 36, 23))          # dark outline
        ellipse(ex, 512, 31, 37, AMBER)                 # iris
        ellipse(ex, 510, 22, 28, AMBER_LIGHT)           # iris light
        ellipse(ex, 508, 13, 17, DARK)                  # pupil
        ellipse(ex - 10, 496, 9, 9, (255, 255, 255))    # catchlight
        ellipse(ex + 10, 526, 4, 4, (255, 255, 255))    # small glint

    # 14. nose, mouth, whiskers, blush
    polygon([(496, 570), (528, 570), (512, 590)], PINK_NOSE)
    ellipse(507, 575, 4, 3, (255, 220, 220))
    stroke_arc(500, 590, 12, math.radians(15), math.radians(165), 3.5,
               (138, 90, 58))
    stroke_arc(524, 590, 12, math.radians(15), math.radians(165), 3.5,
               (138, 90, 58))
    for (wx0, wy0, wx1, wy1) in [(455, 582, 348, 556), (455, 592, 342, 590),
                                 (458, 602, 356, 620)]:
        stroke_line(wx0, wy0, wx1, wy1, 2.5, WHISKER)
        stroke_line(1024 - wx0, wy0, 1024 - wx1, wy1, 2.5, WHISKER)
    ellipse_alpha(392, 572, 24, 18, PINK_BLUSH, 0.30)
    ellipse_alpha(632, 572, 24, 18, PINK_BLUSH, 0.30)

    # 15. paws draped over the rim
    for px in (395, 630):
        ellipse(px, 662, 42, 26, GINGER)
        for dx in (-14, 0, 14):
            ellipse(px + dx, 676, 6, 5, PINK_NOSE)

    # 16. yarn ball with wound-thread bands (diagonal wraps, not a face)
    ellipse(800, 878, 54, 54, RED_YARN)
    stroke_arc(800, 878, 44, math.radians(295), math.radians(25), 4,
               RED_YARN_DARK)
    stroke_arc(800, 878, 44, math.radians(115), math.radians(205), 4,
               RED_YARN_DARK)
    stroke_arc(800, 878, 30, math.radians(140), math.radians(225), 4,
               RED_YARN_DARK)

    # 17. small heart stamped on the box front
    ellipse(697, 832, 11, 11, HEART)
    ellipse(713, 832, 11, 11, HEART)
    polygon([(686, 838), (724, 838), (705, 862)], HEART)


# ------------------------------------------------------------------ png out
def downsample():
    out = bytearray(W * H * 3)
    for oy in range(H):
        r0 = buf[(oy * 2) * SW * 3:(oy * 2 + 1) * SW * 3]
        r1 = buf[(oy * 2 + 1) * SW * 3:(oy * 2 + 2) * SW * 3]
        o = oy * W * 3
        for ox in range(W):
            i = ox * 6
            out[o + ox * 3] = (r0[i] + r0[i + 3] + r1[i] + r1[i + 3] + 2) // 4
            out[o + ox * 3 + 1] = (r0[i + 1] + r0[i + 4] + r1[i + 1]
                                   + r1[i + 4] + 2) // 4
            out[o + ox * 3 + 2] = (r0[i + 2] + r0[i + 5] + r1[i + 2]
                                   + r1[i + 5] + 2) // 4
    return out


def _chunk(kind, data):
    c = struct.pack(">I", len(data)) + kind + data
    return c + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)


def png_bytes(img):
    raw = bytearray()
    prev = bytes(W * 3)
    for y in range(H):
        row = bytes(img[y * W * 3:(y + 1) * W * 3])
        if y == 0:
            raw.append(0)
            raw += row
        else:
            raw.append(2)
            raw += bytes((a - b) & 0xFF for a, b in zip(row, prev))
        prev = row
    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr)
            + _chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + _chunk(b"IEND", b""))


def main():
    draw_scene()
    img = downsample()
    data = png_bytes(img)
    outdir = "/output" if os.path.isdir("/output") else "."
    path = os.path.join(outdir, "entry.png")
    with open(path, "wb") as f:
        f.write(data)
    print("wrote %s %d bytes (gate: <= 1048576, 1024x1024)" % (path, len(data)))
    assert len(data) <= 1048576, "entry.png over the 1 MiB gate"


if __name__ == "__main__":
    main()
