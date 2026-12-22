#!/usr/bin/env python3
"""Corgi astronaut slurping ramen in zero gravity.

Pure standard library. The scene is drawn programmatically on a 2048x2048
canvas (2x supersampling) and box-downscaled to a 1024x1024 PNG.
"""
import math
import os
import struct
import zlib

S = 2                 # supersampling factor
W = H = 1024 * S      # internal canvas
OUT = 1024

buf = bytearray(W * H * 3)
CLIPS = []            # list of (cx, cy, r) in internal pixels; intersect


def C(hexs):
    return (int(hexs[1:3], 16), int(hexs[3:5], 16), int(hexs[5:7], 16))


INK = C("#232946")
CREAM = C("#fff6e9")


def put(x, y, col, alpha=1.0):
    if x < 0 or y < 0 or x >= W or y >= H:
        return
    for cx, cy, r in CLIPS:
        dx = x - cx
        dy = y - cy
        if dx * dx + dy * dy > r * r:
            return
    i = (y * W + x) * 3
    if alpha >= 1.0:
        buf[i], buf[i + 1], buf[i + 2] = col
    else:
        a = alpha
        buf[i] = int(buf[i] * (1 - a) + col[0] * a)
        buf[i + 1] = int(buf[i + 1] * (1 - a) + col[1] * a)
        buf[i + 2] = int(buf[i + 2] * (1 - a) + col[2] * a)


def span(y, x0, x1, col, alpha=1.0):
    """Fill one horizontal span, honouring circular clips, at C speed."""
    if y < 0 or y >= H:
        return
    x0 = max(0, int(x0))
    x1 = min(W - 1, int(x1))
    for ccx, ccy, r in CLIPS:
        dy = y - ccy
        if abs(dy) > r:
            return
        dxm = math.sqrt(r * r - dy * dy)
        x0 = max(x0, int(ccx - dxm))
        x1 = min(x1, int(ccx + dxm))
    if x1 < x0:
        return
    start = (y * W + x0) * 3
    end = (y * W + x1 + 1) * 3
    if alpha >= 1.0:
        buf[start:end] = bytes(col) * (x1 - x0 + 1)
    else:
        seg = buf[start:end]
        for ch in range(3):
            table = bytes(int(i * (1 - alpha) + col[ch] * alpha) for i in range(256))
            seg[ch::3] = seg[ch::3].translate(table)
        buf[start:end] = seg


def ellipse(cx, cy, rx, ry, col, rot=0.0, alpha=1.0):
    cx, cy, rx, ry = cx * S, cy * S, rx * S, ry * S
    cr, sr = math.cos(rot), math.sin(rot)
    ext_y = math.sqrt((rx * sr) ** 2 + (ry * cr) ** 2) + 1
    a_coef = (cr / rx) ** 2 + (sr / ry) ** 2
    for y in range(max(0, int(cy - ext_y)), min(H, int(cy + ext_y) + 1)):
        dy = y - cy
        b_coef = 2 * dy * cr * sr * (1 / rx ** 2 - 1 / ry ** 2)
        c_coef = dy * dy * ((sr / rx) ** 2 + (cr / ry) ** 2) - 1
        disc = b_coef * b_coef - 4 * a_coef * c_coef
        if disc < 0:
            continue
        root = math.sqrt(disc)
        span(y, cx + (-b_coef - root) / (2 * a_coef),
             cx + (-b_coef + root) / (2 * a_coef), col, alpha)


def circle(cx, cy, r, col, alpha=1.0):
    ellipse(cx, cy, r, r, col, 0.0, alpha)


def poly(points, col, alpha=1.0):
    pts = [(x * S, y * S) for x, y in points]
    ys = [p[1] for p in pts]
    y0, y1 = int(min(ys)), int(max(ys))
    n = len(pts)
    for y in range(max(0, y0), min(H, y1 + 1)):
        nodes = []
        for i in range(n):
            x1, yy1 = pts[i]
            x2, yy2 = pts[(i + 1) % n]
            if (yy1 <= y < yy2) or (yy2 <= y < yy1):
                nodes.append(x1 + (y - yy1) / (yy2 - yy1) * (x2 - x1))
        nodes.sort()
        for i in range(0, len(nodes) - 1, 2):
            span(y, nodes[i], nodes[i + 1], col, alpha)


def stamp(cx, cy, r, col, alpha=1.0):
    circle(cx, cy, r, col, alpha)


def thick(points, width, col, alpha=1.0):
    """Thick polyline with round caps/joins, points in 1024-space."""
    r = width / 2.0
    for i in range(len(points) - 1):
        x1, y1 = points[i]
        x2, y2 = points[i + 1]
        dist = math.hypot(x2 - x1, y2 - y1)
        steps = max(1, int(dist * S / max(1.0, r * S * 0.85)))
        for k in range(steps + 1):
            t = k / steps
            stamp(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, r, col, alpha)


def bez(p0, p1, p2, p3, n=60):
    pts = []
    for i in range(n + 1):
        t = i / n
        mt = 1 - t
        x = mt**3 * p0[0] + 3 * mt * mt * t * p1[0] + 3 * mt * t * t * p2[0] + t**3 * p3[0]
        y = mt**3 * p0[1] + 3 * mt * mt * t * p1[1] + 3 * mt * t * t * p2[1] + t**3 * p3[1]
        pts.append((x, y))
    return pts


def ring(cx, cy, rx, ry, width, col, rot=0.0, a0=0.0, a1=2 * math.pi, alpha=1.0):
    cr, sr = math.cos(rot), math.sin(rot)
    steps = max(24, int(abs(a1 - a0) * max(rx, ry) * S / 7))
    pts = []
    for i in range(steps + 1):
        a = a0 + (a1 - a0) * i / steps
        u, v = rx * math.cos(a), ry * math.sin(a)
        pts.append((cx + u * cr - v * sr, cy + u * sr + v * cr))
    thick(pts, width, col, alpha)


def rrect(cx, cy, w, h, r, col, rot=0.0, alpha=1.0):
    # rounded rectangle as many overlapping ellipses would be slow; use
    # polygon with arc corners, rotated about centre.
    pts = []
    for ccx, ccy, a0 in [(w/2-r, -h/2+r, -math.pi/2), (w/2-r, h/2-r, 0),
                         (-w/2+r, h/2-r, math.pi/2), (-w/2+r, -h/2+r, math.pi)]:
        for i in range(9):
            a = a0 + (math.pi / 2) * i / 8
            pts.append((ccx + r * math.cos(a), ccy + r * math.sin(a)))
    cr, sr = math.cos(rot), math.sin(rot)
    pts = [(cx + x * cr - y * sr, cy + x * sr + y * cr) for x, y in pts]
    poly(pts, col, alpha)
    return pts


def outlined_ellipse(cx, cy, rx, ry, col, rot=0.0, ow=5):
    ellipse(cx, cy, rx + ow, ry + ow, INK, rot)
    ellipse(cx, cy, rx, ry, col, rot)


def outlined_poly(points, col, ow=9):
    poly(points, col)
    thick(points + [points[0]], ow, INK)
    poly(points, col)


# tiny 5x7 bitmap font for the letters we need
FONT = {
    'R': ["####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"],
    'A': [".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    'M': ["#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#"],
    'E': ["#####", "#....", "#....", "####.", "#....", "#....", "#####"],
    'N': ["#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#", "#...#"],
    'C': [".####", "#....", "#....", "#....", "#....", "#....", ".####"],
    'O': [".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    'G': [".####", "#....", "#....", "#.###", "#...#", "#...#", ".###."],
    'I': ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "#####"],
    '1': ["..#..", ".##..", "..#..", "..#..", "..#..", "..#..", "#####"],
    '!': ["..#..", "..#..", "..#..", "..#..", "..#..", ".....", "..#.."],
    ' ': ["....."] * 7,
}


def text(cx, cy, s, px, col, rot=0.0):
    w = len(s) * 6 * px - px
    cr, sr = math.cos(rot), math.sin(rot)
    for ci, ch in enumerate(s):
        glyph = FONT.get(ch, FONT[' '])
        for gy, row in enumerate(glyph):
            for gx, bit in enumerate(row):
                if bit == '#':
                    lx = -w / 2 + (ci * 6 + gx) * px
                    ly = -3.5 * px + gy * px
                    x = cx + lx * cr - ly * sr
                    y = cy + lx * sr + ly * cr
                    ellipse(x, y, px * 0.62, px * 0.62, col)


def star(cx, cy, r, col, alpha=1.0):
    pts = []
    for i in range(10):
        a = -math.pi / 2 + i * math.pi / 5
        rr = r if i % 2 == 0 else r * 0.45
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    poly(pts, col, alpha)


def sparkle(cx, cy, r, col):
    thick([(cx - r, cy), (cx + r, cy)], 4, col)
    thick([(cx, cy - r), (cx, cy + r)], 4, col)
    circle(cx, cy, 4, col)


# ---------------------------------------------------------------- scene
def background():
    top, bot = C("#1b2a4a"), C("#2e5f6e")
    for y in range(H):
        t = y / H
        col = tuple(int(top[i] * (1 - t) + bot[i] * t) for i in range(3))
        row = bytes(col) * W
        buf[y * W * 3:(y + 1) * W * 3] = row
    # warm cabin glow on the right
    for r, a in [(520, 0.05), (380, 0.05), (260, 0.06)]:
        circle(920, 280, r, C("#ffb36b"), a)
    # wall panels
    for x in (60, 950):
        thick([(x, 0), (x, 1024)], 5, C("#16223c"), 0.55)
    thick([(0, 930), (1024, 930)], 5, C("#16223c"), 0.5)
    for x, y in [(60, 120), (60, 520), (60, 900), (950, 140), (950, 560), (950, 900)]:
        circle(x, y, 9, C("#8fa3bf"))
        circle(x - 3, y - 3, 3.5, C("#d7e3f2"))
    # little control panel, bottom right
    rrect(905, 800, 170, 210, 22, INK)
    rrect(905, 800, 156, 196, 18, C("#33506e"))
    rrect(905, 748, 120, 62, 10, C("#9fe8d8"))
    thick([(862, 762), (892, 738), (918, 756), (948, 730)], 5, C("#1d7a6b"))
    for i, col in enumerate(["#ff6b6b", "#ffd166", "#6ee7a0"]):
        circle(862 + i * 44, 812, 13, INK)
        circle(862 + i * 44, 812, 10, C(col))
        circle(858 + i * 44, 808, 3.5, CREAM)
    for i in range(3):
        rrect(905, 852 + i * 24, 118, 11, 5, C("#223d59"))


def porthole():
    cx, cy, r = 408, 392, 348
    circle(cx, cy + 14, r + 26, C("#101a30"), 0.45)          # soft shadow
    outlined_ellipse(cx, cy, r + 22, r + 22, C("#c98a4b"), ow=6)   # brass rim
    circle(cx, cy, r + 6, C("#e8b877"))
    circle(cx, cy, r - 14, C("#7a4a26"))
    # space + Earth, clipped to the glass
    CLIPS.append((cx * S, cy * S, (r - 26) * S))
    circle(cx, cy, r, C("#0a1230"))
    # stars
    import random
    rnd = random.Random(42)
    for _ in range(130):
        x = cx + rnd.uniform(-r, r)
        y = cy + rnd.uniform(-r, r * 0.55)
        if math.hypot(x - cx, y - cy) < r - 34:
            circle(x, y, rnd.choice([2, 2.5, 3.5]), CREAM, rnd.uniform(0.5, 1))
    sparkle(210, 190, 16, C("#ffe9a8"))
    sparkle(600, 150, 12, C("#ffe9a8"))
    # Earth rising from the bottom of the window
    ex, ey, er = 350, 700, 330
    circle(ex, ey, er + 16, C("#7fd4ff"), 0.35)              # atmosphere
    circle(ex, ey, er, C("#2f7fd0"))
    CLIPS.append((ex * S, ey * S, er * S))
    ellipse(ex - 90, ey - 190, 230, 130, C("#57b7e8"), 0.4)  # ocean light
    # continents: overlapping organic blobs, no hard outline
    for x, y, rx, ry, rot in [
        (205, 512, 98, 60, -0.3), (465, 572, 91, 58, 0.25), (300, 687, 75, 48, -0.15),
    ]:
        ellipse(x, y, rx, ry, C("#2e7d8f"), rot)
    for x, y, rx, ry, rot in [
        (205, 500, 95, 58, -0.3), (285, 465, 70, 46, 0.2), (255, 545, 62, 44, 0.5),
        (165, 555, 48, 34, 0.1), (465, 560, 88, 56, 0.25), (525, 610, 55, 40, -0.2),
        (420, 615, 52, 36, 0.4), (300, 675, 72, 46, -0.15), (365, 710, 50, 34, 0.3),
        (140, 660, 55, 36, 0.2),
    ]:
        ellipse(x, y, rx, ry, C("#3f9e6e"), rot)
    for x, y, rx, ry, rot in [
        (220, 488, 62, 34, -0.3), (300, 458, 40, 24, 0.2), (470, 548, 54, 30, 0.25),
        (305, 665, 44, 26, -0.15), (180, 545, 30, 18, 0.1),
    ]:
        ellipse(x, y, rx, ry, C("#7ed491"), rot)
    # clouds, kept wispy so Earth still reads
    for x, y, rx, rot in [(185, 432, 72, -0.15), (445, 462, 82, 0.1),
                          (315, 592, 88, -0.08), (530, 655, 62, 0.2),
                          (155, 618, 52, 0.1)]:
        ellipse(x, y, rx, rx * 0.26, CREAM, rot, 0.88)
        ellipse(x + rx * 0.4, y - rx * 0.14, rx * 0.52, rx * 0.20, CREAM, rot, 0.88)
    ellipse(ex + 150, ey + 60, 300, 300, C("#123a6e"), 0, 0.35)  # night side
    CLIPS.pop()
    # glass shine
    ellipse(cx - 150, cy - 190, 190, 62, CREAM, -0.6, 0.16)
    ellipse(cx - 205, cy - 120, 110, 34, CREAM, -0.6, 0.14)
    CLIPS.pop()
    # rim bolts
    for i in range(12):
        a = i * math.pi / 6 + 0.26
        x, y = cx + (r + 8) * math.cos(a), cy + (r + 8) * math.sin(a)
        circle(x, y, 11, INK)
        circle(x, y, 8.5, C("#f2cd96"))
        circle(x - 3, y - 3, 3, CREAM)


def floating_bits():
    # escaped narutomaki, lassoed by a noodle (drawn later), top right
    # orbiting egg yolk planet with a noodle ring, left
    ring(120, 760, 74, 24, 9, C("#f7c948"), -0.35)
    outlined_ellipse(120, 752, 40, 40, C("#ffb703"), ow=5)
    ellipse(104, 736, 15, 11, C("#ffe08a"), -0.5)
    circle(108, 748, 4, INK)
    circle(132, 748, 4, INK)
    ring(120, 756, 10, 7, 4, INK, 0, 0.15 * math.pi, 0.85 * math.pi)
    ring(120, 760, 74, 24, 9, C("#f7c948"), -0.35, 0.05 * math.pi, 0.95 * math.pi)
    # broth droplets drifting
    for x, y, r in [(250, 820, 13), (820, 190, 11), (905, 430, 14),
                    (180, 300, 9), (760, 880, 12), (300, 130, 10)]:
        circle(x, y, r + 3, INK)
        circle(x, y, r, C("#ffb36b"))
        circle(x - r * 0.35, y - r * 0.35, r * 0.32, CREAM)
    # tiny floating spring onion rings
    for x, y in [(880, 300), (215, 905), (690, 120)]:
        ring(x, y, 15, 15, 8, C("#57cc6e"))
        ring(x, y, 15, 15, 3, INK, 0, 0, 2 * math.pi, 0.35)


def backpack_and_hose():
    # backpack behind the torso, left side
    rrect(478, 640, 150, 230, 42, INK, 0.28)
    rrect(478, 640, 136, 216, 38, C("#e4572e"), 0.28)
    rrect(478, 585, 104, 66, 18, C("#f2f4f8"), 0.28)
    circle(452, 700, 17, INK)
    circle(452, 700, 13, C("#ffd166"))
    circle(505, 715, 17, INK)
    circle(505, 715, 13, C("#6ee7a0"))
    star(478, 585, 20, C("#e4572e"))
    # air hose looping up to the collar
    hose = bez((520, 545), (430, 470), (470, 380), (565, 405))
    thick(hose, 30, INK)
    thick(hose, 21, C("#8fa3bf"))
    for i in range(4, len(hose) - 4, 9):
        x, y = hose[i]
        circle(x, y, 5, C("#5d7290"))


def corgi_body():
    # stubby legs kicking, suit trousers + red boots
    for pts, boot in [([(660, 790), (640, 880)], (632, 905)),
                      ([(790, 765), (845, 845)], (862, 862))]:
        thick(pts, 74, INK)
        thick(pts, 60, C("#f2f4f8"))
        thick(pts, 60, C("#d9e2ef"), 0.0)
        bx, by = boot
        outlined_ellipse(bx, by, 52, 34, C("#e4572e"), -0.25, 5)
        ellipse(bx - 14, by - 12, 22, 11, C("#ff9e7a"), -0.25)
        thick([(bx - 46, by + 22), (bx + 44, by + 14)], 10, INK)
    # fluffy corgi butt peeking out on the left of the suit
    outlined_ellipse(528, 742, 62, 56, C("#e8893a"), 0.3, 5)
    ellipse(512, 730, 34, 30, C("#fff1dd"), 0.3)
    ellipse(540, 762, 26, 20, C("#fff1dd"), 0.3)
    # torso: chubby white suit, tilted as he drifts
    outlined_ellipse(678, 668, 178, 152, C("#f7f9fc"), -0.32, 6)
    CLIPS.append((678 * S, 668 * S, 178 * S))
    ellipse(600, 760, 190, 130, C("#c9d6e8"), -0.32, 0.55)   # shade
    ellipse(730, 565, 150, 95, CREAM, -0.32, 0.8)            # light
    CLIPS.pop()
    # belly panel + chest control box
    outlined_ellipse(700, 700, 104, 88, C("#eef3fa"), -0.32, 4)
    rrect(712, 640, 118, 84, 16, INK, -0.32)
    rrect(712, 640, 106, 72, 13, C("#33506e"), -0.32)
    for i, col in enumerate(["#ff6b6b", "#ffd166", "#6ee7a0"]):
        a = -0.32
        lx, ly = -32 + i * 32, -12
        x = 712 + lx * math.cos(a) - ly * math.sin(a)
        y = 640 + lx * math.sin(a) + ly * math.cos(a)
        circle(x, y, 11, C(col))
        circle(x - 3, y - 3, 3.5, CREAM)
    rrect(712, 668, 74, 12, 6, C("#9fe8d8"), -0.32)
    # mission patch on the belly panel, clear of collar and arms
    circle(648, 742, 36, INK)
    circle(648, 742, 31, C("#ffd166"))
    circle(648, 734, 16, C("#2f7fd0"))
    ellipse(641, 728, 9, 5, C("#4caf7d"), 0.4)
    ellipse(652, 730, 11, 4, CREAM, -0.1, 0.9)
    star(648, 760, 9, C("#e4572e"))
    # belt
    ring(678, 668, 172, 146, 20, C("#e4572e"), -0.32, 0.18 * math.pi, 0.72 * math.pi)
    rrect(742, 792, 44, 34, 8, INK, -0.32)
    rrect(742, 792, 34, 25, 6, C("#ffd166"), -0.32)


def arms_and_chopsticks():
    # right arm (viewer right) reaching up to grab the escaped narutomaki
    arm = bez((800, 600), (880, 540), (905, 460), (888, 392))
    thick(arm, 66, INK)
    thick(arm, 52, C("#f7f9fc"))
    thick(bez((812, 585), (882, 528), (902, 462), (890, 400)), 20, C("#c9d6e8"), 0.6)
    # paw with toe beans, grabbing
    outlined_ellipse(888, 378, 40, 36, C("#e8893a"), 0.3, 5)
    ellipse(888, 386, 22, 17, C("#fff1dd"), 0.3)
    for dx, dy in [(-24, -22), (0, -30), (24, -20)]:
        circle(888 + dx, 378 + dy, 11, INK)
        circle(888 + dx, 378 + dy, 8, C("#e8893a"))
    ellipse(888, 392, 12, 9, C("#ff9db0"))
    # left arm holding chopsticks down toward the cup
    arm2 = bez((565, 655), (500, 700), (470, 735), (462, 770))
    thick(arm2, 66, INK)
    thick(arm2, 52, C("#f7f9fc"))
    # chopsticks from paw up to the lifted noodle bundle
    thick([(462, 758), (348, 632)], 14, INK)
    thick([(462, 758), (348, 632)], 9, C("#b5651d"))
    thick([(492, 784), (386, 656)], 14, INK)
    thick([(492, 784), (386, 656)], 9, C("#d98a3d"))
    # paw gripping
    outlined_ellipse(474, 776, 38, 34, C("#e8893a"), -0.4, 5)
    ellipse(466, 784, 20, 15, C("#fff1dd"), -0.4)
    for dx, dy in [(-20, -18), (4, -24), (24, -12)]:
        circle(474 + dx, 776 + dy, 10, INK)
        circle(474 + dx, 776 + dy, 7.5, C("#e8893a"))


def ramen_cup():
    # cup floating lower-left, tilted, broth surface visible
    cx, cy = 330, 760
    body = [(cx - 118, cy - 62), (cx + 118, cy - 62),
            (cx + 86, cy + 128), (cx - 86, cy + 128)]
    outlined_poly(body, C("#e4572e"), 10)
    # cup shading + stripe
    poly([(cx + 40, cy - 62), (cx + 118, cy - 62), (cx + 86, cy + 128), (cx + 30, cy + 128)],
         C("#c23e1c"), 0.65)
    poly([(cx - 104, cy + 28), (cx + 104, cy + 28), (cx + 98, cy + 66), (cx - 98, cy + 66)],
         C("#ffd166"))
    thick([(cx - 104, cy + 28), (cx + 104, cy + 28)], 6, INK)
    thick([(cx - 98, cy + 66), (cx + 98, cy + 66)], 6, INK)
    text(cx, cy + 47, "RAMEN!", 4.6, C("#8a2b12"))
    # little paw print logo
    ellipse(cx, cy + 102, 17, 13, CREAM)
    for dx in (-22, -8, 8, 22):
        ellipse(cx + dx, cy + 84 - abs(dx) * 0.15, 7, 9, CREAM)
    # broth surface
    outlined_ellipse(cx, cy - 62, 122, 40, C("#f2a541"), 0, 6)
    ellipse(cx, cy - 66, 104, 31, C("#ffc15e"))
    # noodle mound in the cup
    for i in range(7):
        a = i * 0.9
        x = cx + 62 * math.cos(a + 0.5)
        y = cy - 70 + 15 * math.sin(a)
        ring(x, y, 30, 13, 11, C("#ffe29a"), a * 0.3)
        ring(x, y, 30, 13, 4, C("#e8a83e"), a * 0.3, 0, math.pi)
    # toppings: egg half + narutomaki in the cup
    outlined_ellipse(cx - 66, cy - 78, 30, 21, CREAM, -0.3, 4)
    circle(cx - 66, cy - 80, 12, C("#ffb703"))
    circle(cx + 72, cy - 72, 20, INK)
    circle(cx + 72, cy - 72, 17, CREAM)
    ring(cx + 72, cy - 72, 9, 9, 6, C("#ff7d9c"), 0, 0, 1.7 * math.pi)
    # steam hearts curling up
    for sx, sy, sc in [(cx - 60, cy - 150, 1.0), (cx + 52, cy - 175, 0.8)]:
        pts = bez((sx, sy + 34 * sc), (sx - 26 * sc, sy + 6 * sc),
                  (sx + 24 * sc, sy - 18 * sc), (sx, sy - 44 * sc))
        thick(pts, 11 * sc, CREAM, 0.75)


def noodles():
    noodle, shade = C("#ffe29a"), C("#e8a83e")
    # bundle lifted by the chopsticks, strands dangling back into the cup
    for off in (-30, -16, -3, 11, 25):
        pts = bez((366 + off, 640), (352 + off, 700), (338 + off, 716),
                  (326 + off, 700))
        thick(pts, 15, INK)
        thick(pts, 11, noodle)
        thick([(x - 2, y + 3) for x, y in pts], 4, shade, 0.7)
    # second strand escaping upward in a wavy S, lassoing the narutomaki
    esc = (bez((318, 688), (262, 560), (392, 470), (420, 368)) +
           bez((420, 368), (446, 286), (540, 300), (612, 258))[1:] +
           bez((612, 258), (686, 216), (760, 282), (862, 292))[1:])
    thick(esc, 19, INK)
    thick(esc, 13, noodle)
    thick([(x, y + 4) for x, y in esc], 4, shade, 0.8)
    # lasso loop around the narutomaki, clear of the grabbing paw
    ring(886, 296, 58, 46, 15, INK, -0.4)
    ring(886, 296, 58, 46, 10, noodle, -0.4)
    # narutomaki itself, making its getaway
    circle(886, 296, 43, INK)
    circle(886, 296, 38, CREAM)
    ring(886, 296, 20, 20, 13, C("#ff7d9c"), 0, 0.3, 0.3 + 1.65 * math.pi)
    ring(886, 296, 8, 8, 8, C("#ff7d9c"), 0, 2.2, 2.2 + 1.5 * math.pi)
    # motion lines
    for dx, dy in [(66, -40), (82, -4), (64, 34)]:
        thick([(886 + dx, 296 + dy), (886 + dx + 42, 296 + dy - 8)], 8, CREAM, 0.85)


def slurp_front():
    """The great slurp, drawn over the muzzle so it reads at a glance."""
    noodle, shade = C("#ffe29a"), C("#e8a83e")
    slurp = (bez((372, 648), (420, 690), (486, 664), (512, 600)) +
             bez((512, 600), (532, 552), (566, 526), (616, 508))[1:])
    thick(slurp, 21, INK)
    thick(slurp, 15, noodle)
    thick([(x, y + 5) for x, y in slurp], 5, shade, 0.8)
    # a second thinner strand alongside, whipping in zero gravity
    whip = (bez((352, 662), (404, 706), (478, 692), (506, 628)) +
            bez((506, 628), (526, 580), (556, 548), (600, 528))[1:])
    thick(whip, 13, INK)
    thick(whip, 9, noodle)


def corgi_head():
    hx, hy = 648, 428
    # ears: big corgi triangles with rounded tips, poking through the bubble
    for sgn, rot in [(-1, -0.38), (1, 0.42)]:
        ex = hx + sgn * 108
        ear = [(ex - 52, hy - 62), (ex + sgn * 30, hy - 196), (ex + 58, hy - 48)]
        outlined_poly(ear, C("#e8893a"), 10)
        inner = [(ex - 26, hy - 74), (ex + sgn * 24, hy - 160), (ex + 34, hy - 62)]
        poly(inner, C("#ffb3a0"))
        poly([(ex - 12, hy - 84), (ex + sgn * 20, hy - 138), (ex + 22, hy - 74)],
             C("#ff8f7a"))
    # face
    outlined_ellipse(hx, hy, 138, 122, C("#f09a44"), -0.06, 6)
    # white blaze + muzzle
    ellipse(hx - 6, hy - 62, 44, 66, CREAM, -0.06)
    outlined_ellipse(hx - 18, hy + 58, 86, 62, C("#fff1dd"), -0.06, 5)
    ellipse(hx - 92, hy + 34, 44, 52, C("#fff1dd"), 0.3)
    ellipse(hx + 66, hy + 40, 40, 48, C("#fff1dd"), -0.3)
    # cheek fluff tufts
    for sgn in (-1, 1):
        for i in range(3):
            pts = [(hx + sgn * (118 - i * 8), hy + 6 + i * 34),
                   (hx + sgn * (146 - i * 10), hy + 26 + i * 34),
                   (hx + sgn * (112 - i * 8), hy + 44 + i * 32)]
            poly(pts, C("#f09a44"))
            thick([pts[0], pts[1], pts[2]], 7, INK)
    # blush + freckles
    ellipse(hx - 104, hy + 44, 30, 17, C("#ff9d8a"), -0.2, 0.85)
    ellipse(hx + 92, hy + 48, 28, 16, C("#ff9d8a"), 0.2, 0.85)
    for dx, dy in [(-70, 30), (-56, 40), (52, 34), (66, 44)]:
        circle(hx + dx, hy + dy, 4, C("#c46a24"))
    # eyes: delighted, pupils darting toward the noodle (cross-eyed charm)
    for sgn in (-1, 1):
        ex = hx + sgn * 58
        ellipse(ex, hy - 22, 25, 30, CREAM)
        ring(ex, hy - 22, 25, 30, 6, INK)
        circle(ex - 9, hy - 12, 13, INK)          # pupil low-left, on the noodle
        circle(ex - 14, hy - 19, 4.5, CREAM)
        circle(ex - 4, hy - 5, 2.5, CREAM)
        # raised happy brow
        ring(ex, hy - 58, 26, 14, 8, C("#a85a1e"), sgn * 0.15,
             1.15 * math.pi, 1.85 * math.pi)
    # nose
    outlined_ellipse(hx - 20, hy + 34, 27, 20, C("#33334d"), -0.1, 4)
    ellipse(hx - 29, hy + 27, 9, 6, CREAM, -0.4, 0.9)
    # open slurping mouth around the noodle strand
    outlined_ellipse(hx - 30, hy + 82, 40, 30, C("#7a2e2e"), -0.15, 5)
    ellipse(hx - 30, hy + 94, 27, 15, C("#ff8fa3"), -0.1)      # tongue
    ellipse(hx - 44, hy + 88, 12, 8, C("#ffb3c1"), -0.3)
    # little fangs
    poly([(hx - 58, hy + 60), (hx - 44, hy + 60), (hx - 51, hy + 78)], CREAM)
    poly([(hx - 12, hy + 58), (hx + 2, hy + 60), (hx - 5, hy + 76)], CREAM)
    # noodle tip vanishing into the mouth + slurp splashes
    thick([(hx - 84, hy + 96), (hx - 38, hy + 84)], 13, C("#ffe29a"))
    for dx, dy, r in [(-96, 66, 7), (-104, 96, 5), (-78, 118, 6)]:
        circle(hx + dx, hy + dy, r, C("#ffc15e"))
        circle(hx + dx - 2, hy + dy - 2, r * 0.35, CREAM)


def helmet():
    hx, hy = 648, 428
    # glass bubble pushed back like an open hood: big ring behind the head,
    # drawn over the ears' bases but leaving the face clear
    ring(hx + 6, hy - 16, 196, 188, 15, INK, -0.05, -0.32 * math.pi, 1.18 * math.pi)
    ring(hx + 6, hy - 16, 196, 188, 9, C("#bfe9ff"), -0.05, -0.32 * math.pi, 1.18 * math.pi)
    ring(hx + 6, hy - 16, 178, 170, 5, CREAM, -0.05, 0.95 * math.pi, 1.5 * math.pi, 0.8)
    # shine streaks on the glass
    ring(hx + 6, hy - 16, 196, 188, 13, CREAM, -0.05, 1.04 * math.pi, 1.24 * math.pi, 0.45)
    # collar ring at the neck
    ring(hx - 6, hy + 138, 118, 40, 30, INK, -0.08, 0.02 * math.pi, 0.98 * math.pi)
    ring(hx - 6, hy + 138, 118, 40, 20, C("#c98a4b"), -0.08, 0.02 * math.pi, 0.98 * math.pi)
    for i in range(5):
        a = (0.15 + i * 0.175) * math.pi
        circle(hx - 6 + 118 * math.cos(a), hy + 138 + 40 * math.sin(a), 7, C("#f2cd96"))
    # antenna with a star, noodle wrapped around it (drawn in noodles pass order)
    thick([(hx + 128, hy - 150), (hx + 176, hy - 238)], 13, INK)
    thick([(hx + 128, hy - 150), (hx + 176, hy - 238)], 8, C("#8fa3bf"))
    star(hx + 182, hy - 252, 30, INK)
    star(hx + 182, hy - 252, 24, C("#ffd166"))
    circle(hx + 182, hy - 252, 6, C("#e4572e"))
    # noodle coils around the antenna
    for i in range(3):
        t = i / 2
        x = hx + 140 + 26 * t
        y = hy - 172 - 44 * t
        ring(x, y, 24, 11, 12, INK, -0.5)
        ring(x, y, 24, 11, 8, C("#ffe29a"), -0.5)


def foreground_sparkles():
    sparkle(150, 150, 18, C("#ffe9a8"))
    sparkle(930, 120, 14, C("#ffe9a8"))
    sparkle(120, 560, 12, CREAM)
    star(952, 640, 16, C("#ffd166"))
    star(88, 880, 14, C("#ffd166"))


def draw():
    background()
    porthole()
    floating_bits()
    backpack_and_hose()
    corgi_body()
    ramen_cup()
    noodles()          # escaping strand + lassoed narutomaki
    arms_and_chopsticks()
    corgi_head()
    slurp_front()
    helmet()
    foreground_sparkles()


def write_png(path):
    # box downscale 2x
    raw = bytearray()
    for y in range(OUT):
        raw.append(0)
        r0 = (2 * y) * W * 3
        r1 = (2 * y + 1) * W * 3
        for x in range(OUT):
            i0 = r0 + 6 * x
            i1 = r1 + 6 * x
            raw.append((buf[i0] + buf[i0 + 3] + buf[i1] + buf[i1 + 3]) >> 2)
            raw.append((buf[i0 + 1] + buf[i0 + 4] + buf[i1 + 1] + buf[i1 + 4]) >> 2)
            raw.append((buf[i0 + 2] + buf[i0 + 5] + buf[i1 + 2] + buf[i1 + 5]) >> 2)

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", OUT, OUT, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


if __name__ == "__main__":
    draw()
    here = os.path.dirname(os.path.abspath(__file__))
    size = write_png(os.path.join(here, "output", "entry.png"))
    print(f"output/entry.png 1024x1024 {size} bytes")
