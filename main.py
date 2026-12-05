#!/usr/bin/env python3
"""Cutest cat photo contest entry.

Renders one 1024x1024 illustration of an orange tabby kitten sitting in an
open cardboard box, using only the Python standard library. The image is
rendered at 2x resolution and downsampled (supersampling) for smooth edges,
then encoded to PNG with a hand-written encoder (IHDR / IDAT / IEND,
zlib compression). Fully deterministic: no randomness, no time, no I/O
besides writing /output/entry.png.
"""

import math
import os
import struct
import sys
import zlib

W = 1024
H = 1024
SS = 2                      # supersampling factor
SW = W * SS
SH = H * SS
OUT_DIR = "/output"
OUT_PATH = os.path.join(OUT_DIR, "entry.png")

# ---------------------------------------------------------------- palette
WALL_TOP = (255, 243, 222)
WALL_BOTTOM = (238, 212, 176)
FLOOR_TOP = (216, 180, 138)
FLOOR_BOTTOM = (192, 154, 112)
BOX = (186, 130, 72)
BOX_LIGHT = (203, 148, 88)
BOX_LIGHT2 = (192, 138, 80)
BOX_DARK = (128, 84, 44)
BOX_EDGE = (210, 152, 90)
TAPE = (198, 144, 84)
FUR = (245, 166, 84)
FUR_DARK = (214, 120, 40)
FUR_LIGHT = (250, 190, 120)
CREAM = (255, 236, 205)
PINK = (240, 150, 160)
PINK_INNER = (245, 170, 175)
NOSE = (236, 138, 150)
IRIS_RIM = (176, 102, 32)
IRIS = (232, 164, 60)
IRIS_INNER = (244, 182, 84)
PUPIL = (30, 20, 16)
WHITE = (255, 255, 255)
YARN = (214, 62, 62)
YARN_DARK = (168, 40, 40)
BUTTERFLY = (250, 208, 80)
BUTTERFLY_DARK = (220, 170, 50)
SHADOW = (90, 60, 35)

# Supersampled RGB buffer.
buf = bytearray(SW * SH * 3)


def _put(x, y, c):
    if 0 <= x < SW and 0 <= y < SH:
        i = (y * SW + x) * 3
        buf[i] = c[0]
        buf[i + 1] = c[1]
        buf[i + 2] = c[2]


def _blend(x, y, c, a):
    if 0 <= x < SW and 0 <= y < SH:
        i = (y * SW + x) * 3
        buf[i] = int(buf[i] + (c[0] - buf[i]) * a + 0.5)
        buf[i + 1] = int(buf[i + 1] + (c[1] - buf[i + 1]) * a + 0.5)
        buf[i + 2] = int(buf[i + 2] + (c[2] - buf[i + 2]) * a + 0.5)


def fill_circle(cx, cy, r, c, alpha=1.0):
    """Filled circle. Coordinates in 1024-space."""
    X = int(round(cx * SS))
    Y = int(round(cy * SS))
    R = int(round(r * SS))
    if R <= 0:
        return
    for y in range(max(0, Y - R), min(SH - 1, Y + R) + 1):
        dy = y - Y
        dx = int(math.sqrt(R * R - dy * dy))
        x0 = max(0, X - dx)
        x1 = min(SW - 1, X + dx)
        if alpha >= 1.0:
            base = y * SW * 3
            for x in range(x0, x1 + 1):
                i = base + x * 3
                buf[i] = c[0]
                buf[i + 1] = c[1]
                buf[i + 2] = c[2]
        else:
            for x in range(x0, x1 + 1):
                _blend(x, y, c, alpha)


def fill_ellipse(cx, cy, rx, ry, c, alpha=1.0):
    """Filled axis-aligned ellipse. Coordinates in 1024-space."""
    X = int(round(cx * SS))
    Y = int(round(cy * SS))
    RX = int(round(rx * SS))
    RY = int(round(ry * SS))
    if RX <= 0 or RY <= 0:
        return
    for y in range(max(0, Y - RY), min(SH - 1, Y + RY) + 1):
        dy = (y - Y) / RY
        dx = int(RX * math.sqrt(max(0.0, 1.0 - dy * dy)))
        x0 = max(0, X - dx)
        x1 = min(SW - 1, X + dx)
        if alpha >= 1.0:
            base = y * SW * 3
            for x in range(x0, x1 + 1):
                i = base + x * 3
                buf[i] = c[0]
                buf[i + 1] = c[1]
                buf[i + 2] = c[2]
        else:
            for x in range(x0, x1 + 1):
                _blend(x, y, c, alpha)


def fill_poly(pts, c, alpha=1.0):
    """Filled polygon (scanline). Points in 1024-space."""
    P = [(int(round(x * SS)), int(round(y * SS))) for x, y in pts]
    ys = [p[1] for p in P]
    y0 = max(0, min(ys))
    y1 = min(SH - 1, max(ys))
    n = len(P)
    for y in range(y0, y1 + 1):
        xs = []
        for i in range(n):
            x1, yy1 = P[i]
            x2, yy2 = P[(i + 1) % n]
            if (yy1 <= y < yy2) or (yy2 <= y < yy1):
                t = (y - yy1) / (yy2 - yy1)
                xs.append(x1 + t * (x2 - x1))
        xs.sort()
        for k in range(0, len(xs) - 1, 2):
            x0 = max(0, int(math.ceil(xs[k])))
            x1 = min(SW - 1, int(math.floor(xs[k + 1])))
            if alpha >= 1.0:
                base = y * SW * 3
                for x in range(x0, x1 + 1):
                    i = base + x * 3
                    buf[i] = c[0]
                    buf[i + 1] = c[1]
                    buf[i + 2] = c[2]
            else:
                for x in range(x0, x1 + 1):
                    _blend(x, y, c, alpha)


def draw_line(x1, y1, x2, y2, w, c, alpha=1.0):
    """Thick line with round caps. Coordinates in 1024-space."""
    dist = math.hypot(x2 - x1, y2 - y1)
    steps = max(1, int(dist * SS) + 1)
    for s in range(steps + 1):
        t = s / steps
        fill_circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, w / 2.0, c, alpha)


def draw_arc(cx, cy, r, a0, a1, w, c, alpha=1.0):
    """Thick arc (angles in radians)."""
    steps = max(2, int(abs(a1 - a0) * r * SS / 4) + 1)
    for s in range(steps + 1):
        a = a0 + (a1 - a0) * s / steps
        fill_circle(cx + r * math.cos(a), cy + r * math.sin(a), w / 2.0, c, alpha)


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t + 0.5) for i in range(3))


# ---------------------------------------------------------------- background
def render_background():
    """Warm cream wall with soft window light from the top-left, warm
    wooden floor, and a soft shadow under the box. Computed at 1024 and
    upscaled 2x into the supersampled buffer (gradients need no AA)."""
    bg = bytearray(W * H * 3)
    for y in range(H):
        for x in range(W):
            if y < 830:
                t = y / 829.0
                r, g, b = lerp(WALL_TOP, WALL_BOTTOM, t)
                # soft window light from top-left
                d = math.hypot(x - 170, y - 80)
                light = max(0.0, 1.0 - d / 950.0)
                add = int(22 * light)
                r = min(255, r + add)
                g = min(255, g + add)
                b = min(255, b + add)
            else:
                t = (y - 830) / 193.0
                r, g, b = lerp(FLOOR_TOP, FLOOR_BOTTOM, t)
                # soft shadow under the box
                ex = (x - 512) / 400.0
                ey = (y - 925) / 55.0
                f = 1.0 - ex * ex - ey * ey
                if f > 0:
                    dark = 0.20 * f
                    r = int(r * (1 - dark))
                    g = int(g * (1 - dark))
                    b = int(b * (1 - dark))
            i = (y * W + x) * 3
            bg[i] = r
            bg[i + 1] = g
            bg[i + 2] = b
    # upscale 2x (nearest neighbour: gradients stay smooth)
    for y in range(H):
        src = bg[y * W * 3:(y + 1) * W * 3]
        row = bytearray(SW * 3)
        for x in range(W):
            j = x * 3
            row[2 * j:2 * j + 3] = src[j:j + 3]
            row[2 * j + 3:2 * j + 6] = src[j:j + 3]
        buf[(2 * y) * SW * 3:(2 * y + 1) * SW * 3] = row
        buf[(2 * y + 1) * SW * 3:(2 * y + 2) * SW * 3] = row


# ------------------------------------------------------------------- kitten
def eye(cx, cy):
    fill_circle(cx, cy, 57, IRIS_RIM)
    fill_circle(cx, cy, 50, IRIS)
    fill_circle(cx, cy, 38, IRIS_INNER)
    fill_circle(cx, cy, 22, PUPIL)
    fill_circle(cx - 16, cy - 18, 12, WHITE)
    fill_circle(cx + 13, cy + 14, 5, WHITE)


def render_scene():
    # ---- cardboard box: open flaps + dark interior (behind the cat)
    fill_poly([(312, 600), (200, 548), (176, 652), (312, 716)], BOX_LIGHT)
    fill_poly([(712, 600), (824, 548), (848, 652), (712, 716)], BOX_LIGHT2)
    fill_poly([(312, 600), (712, 600), (712, 720), (312, 720)], BOX_DARK)

    # ---- tail: curled to the right of the body, striped
    tail_pts = [(730, 800), (770, 822), (822, 806), (848, 748), (832, 686),
                (800, 652)]
    for i in range(len(tail_pts) - 1):
        x1, y1 = tail_pts[i]
        x2, y2 = tail_pts[i + 1]
        draw_line(x1, y1, x2, y2, 56, FUR)
    # tail stripes (short bars across the tail)
    for (px, py, ang) in [(762, 818, 0.5), (806, 812, 0.9), (838, 772, 1.2),
                          (836, 716, 1.5), (812, 668, 1.8)]:
        dx = 30 * math.cos(ang)
        dy = 30 * math.sin(ang)
        draw_line(px - dx, py - dy, px + dx, py + dy, 14, FUR_DARK)
    fill_circle(800, 652, 27, FUR_DARK)  # tail tip

    # ---- body (sitting), soft outline, cream chest
    fill_ellipse(512, 690, 252, 217, FUR_DARK)
    fill_ellipse(512, 690, 245, 210, FUR)
    fill_ellipse(512, 705, 118, 135, CREAM)
    # body side stripes
    draw_line(300, 620, 340, 660, 10, FUR_DARK)
    draw_line(296, 672, 338, 700, 10, FUR_DARK)
    draw_line(724, 620, 684, 660, 10, FUR_DARK)
    draw_line(728, 672, 686, 700, 10, FUR_DARK)
    # chest stripes
    draw_line(470, 640, 500, 648, 8, FUR_DARK)
    draw_line(524, 640, 554, 648, 8, FUR_DARK)

    # ---- ears (behind the head so their bases are covered)
    fill_poly([(330, 300), (300, 140), (450, 215)], FUR_DARK)
    fill_poly([(694, 300), (724, 140), (574, 215)], FUR_DARK)
    fill_poly([(330, 300), (300, 140), (450, 215)], FUR)
    fill_poly([(694, 300), (724, 140), (574, 215)], FUR)
    # round the sharp ear tips so the ears read soft, not pointed
    fill_circle(300, 140, 15, FUR)
    fill_circle(724, 140, 15, FUR)
    fill_poly([(348, 272), (330, 178), (418, 226)], PINK_INNER)
    fill_poly([(676, 272), (694, 178), (606, 226)], PINK_INNER)

    # ---- head, soft outline, chubby cream muzzle
    fill_ellipse(512, 400, 242, 212, FUR_DARK)
    fill_ellipse(512, 400, 235, 205, FUR)
    fill_ellipse(512, 525, 108, 64, CREAM)

    # forehead tabby stripes
    for (x1, y1, x2, y2) in [(462, 232, 456, 282), (492, 218, 490, 272),
                             (522, 214, 524, 270), (552, 220, 556, 272),
                             (580, 234, 588, 282)]:
        draw_line(x1, y1, x2, y2, 10, FUR_DARK)
    # cheek stripes
    for (x1, y1, x2, y2) in [(306, 420, 352, 436), (300, 458, 348, 466),
                             (306, 496, 350, 492)]:
        draw_line(x1, y1, x2, y2, 8, FUR_DARK)
    for (x1, y1, x2, y2) in [(718, 420, 672, 436), (724, 458, 676, 466),
                             (718, 496, 674, 492)]:
        draw_line(x1, y1, x2, y2, 8, FUR_DARK)

    # blush
    fill_circle(368, 495, 38, PINK, alpha=0.28)
    fill_circle(656, 495, 38, PINK, alpha=0.28)

    # ---- eyes, nose, mouth
    eye(420, 390)
    eye(604, 390)
    fill_poly([(498, 462), (526, 462), (512, 484)], NOSE)
    draw_line(512, 484, 512, 500, 4, (190, 110, 90))
    draw_line(512, 500, 496, 512, 4, (190, 110, 90))
    draw_line(512, 500, 528, 512, 4, (190, 110, 90))

    # ---- whiskers (thin white, both cheeks)
    for (x1, y1, x2, y2) in [(350, 470, 212, 436), (348, 486, 206, 480),
                             (352, 502, 216, 516)]:
        draw_line(x1, y1, x2, y2, 3, WHITE, alpha=0.9)
    for (x1, y1, x2, y2) in [(674, 470, 812, 436), (676, 486, 818, 480),
                             (672, 502, 808, 516)]:
        draw_line(x1, y1, x2, y2, 3, WHITE, alpha=0.9)

    # ---- box front panel (in front of the body) + tape + top edge
    fill_poly([(292, 718), (732, 718), (758, 948), (266, 948)], BOX)
    fill_poly([(498, 718), (526, 718), (530, 948), (494, 948)], TAPE)
    draw_line(292, 718, 732, 718, 6, BOX_EDGE)

    # ---- little front paws resting on the box edge
    fill_ellipse(440, 738, 56, 40, FUR)
    fill_ellipse(584, 738, 56, 40, FUR)
    fill_ellipse(440, 748, 44, 26, CREAM)
    fill_ellipse(584, 748, 44, 26, CREAM)
    for px in (428, 452):
        draw_line(px, 748, px, 772, 4, FUR_DARK)
    for px in (572, 596):
        draw_line(px, 748, px, 772, 4, FUR_DARK)

    # ---- red yarn ball beside the box + loose thread
    draw_line(800, 902, 758, 938, 5, YARN_DARK)
    draw_line(758, 938, 706, 928, 5, YARN_DARK)
    fill_circle(852, 888, 58, YARN)
    draw_arc(852, 888, 44, math.radians(15), math.radians(165), 5, YARN_DARK)
    draw_arc(852, 888, 44, math.radians(195), math.radians(345), 5, YARN_DARK)
    draw_arc(852, 888, 30, math.radians(100), math.radians(260), 5, YARN_DARK)
    draw_arc(852, 888, 52, math.radians(300), math.radians(420), 5, YARN_DARK)
    fill_circle(832, 866, 14, WHITE, alpha=0.3)

    # ---- small yellow butterfly, top right (kept small, off the kitten)
    fill_ellipse(798, 136, 27, 18, BUTTERFLY_DARK)
    fill_ellipse(840, 136, 27, 18, BUTTERFLY_DARK)
    fill_ellipse(802, 164, 18, 13, BUTTERFLY_DARK)
    fill_ellipse(836, 164, 18, 13, BUTTERFLY_DARK)
    fill_ellipse(798, 136, 24, 15, BUTTERFLY)
    fill_ellipse(840, 136, 24, 15, BUTTERFLY)
    fill_ellipse(802, 164, 15, 11, BUTTERFLY)
    fill_ellipse(836, 164, 15, 11, BUTTERFLY)
    draw_line(819, 130, 819, 170, 6, (60, 45, 30))
    draw_line(819, 132, 806, 116, 3, (60, 45, 30))
    draw_line(819, 132, 832, 116, 3, (60, 45, 30))


# ---------------------------------------------------------------- PNG encode
def _chunk(tag, data):
    out = struct.pack(">I", len(data)) + tag + data
    out += struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    return out


def downsample():
    """Average each 2x2 supersampled block into one 1024x1024 RGB pixel."""
    rgb = bytearray(W * H * 3)
    for y in range(H):
        for x in range(W):
            sx = x * SS
            sy = y * SS
            base = (sy * SW + sx) * 3
            di = (y * W + x) * 3
            for ch in range(3):
                v = (buf[base + ch] + buf[base + 3 + ch] +
                     buf[base + SW * 3 + ch] + buf[base + SW * 3 + 3 + ch])
                rgb[di + ch] = (v + 2) // 4
    return rgb


def png_bytes(rgb):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)  # filter: None
        raw += rgb[y * stride:(y + 1) * stride]
    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n"
            + _chunk(b"IHDR", ihdr)
            + _chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + _chunk(b"IEND", b""))


def main():
    try:
        os.makedirs(OUT_DIR, exist_ok=True)
    except OSError as exc:
        print("error: cannot create %s: %s" % (OUT_DIR, exc), file=sys.stderr)
        return 1
    render_background()
    render_scene()
    data = png_bytes(downsample())
    try:
        with open(OUT_PATH, "wb") as f:
            f.write(data)
        os.chmod(OUT_PATH, 0o644)
    except OSError as exc:
        print("error: cannot write %s: %s" % (OUT_PATH, exc), file=sys.stderr)
        return 1
    print("entry.png %dx%d %d bytes" % (W, H, len(data)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
