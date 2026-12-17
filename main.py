#!/usr/bin/env python3
"""Deny Everything: The Cat on the Keyboard.

Pure-stdlib rasterizer + PNG encoder. Draws a cat caught sitting on a
keyboard, one paw raised in a "wasn't me" gesture, while the monitor
behind glows with gibberish it just typed (and sent).
Writes one PNG to /output/entry.png (override with OUTPUT_PATH).
"""
import math
import os
import struct
import zlib

SS = 2                      # supersampling factor
W, H = 1024, 1024          # final size
IW, IH = W * SS, H * SS    # internal size
buf = bytearray(IW * IH * 3)


def C(hexstr):
    h = hexstr.lstrip("#")
    return bytes((int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)))


def span(y, x0, x1, col):
    if y < 0 or y >= IH:
        return
    x0 = max(0, int(x0)); x1 = min(IW, int(x1))
    if x1 <= x0:
        return
    i = (y * IW + x0) * 3
    buf[i:i + (x1 - x0) * 3] = col * (x1 - x0)


def rect(x, y, w, h, col):
    x, y, w, h = x * SS, y * SS, w * SS, h * SS
    for yy in range(int(y), int(y + h)):
        span(yy, x, x + w, col)


def rrect(x, y, w, h, r, col):
    x, y, w, h, r = x * SS, y * SS, w * SS, h * SS, r * SS
    for yy in range(int(y), int(y + h)):
        dy = 0
        if yy < y + r:
            dy = (y + r) - yy
        elif yy > y + h - r:
            dy = yy - (y + h - r)
        inset = 0
        if dy:
            inset = r - math.sqrt(max(0.0, r * r - dy * dy))
        span(yy, x + inset, x + w - inset, col)


def ellipse(cx, cy, rx, ry, col):
    cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
    for yy in range(int(cy - ry), int(cy + ry) + 1):
        t = (yy - cy) / ry
        if abs(t) > 1:
            continue
        dx = rx * math.sqrt(1 - t * t)
        span(yy, cx - dx, cx + dx, col)


def polygon(pts, col):
    pts = [(x * SS, y * SS) for x, y in pts]
    ys = [p[1] for p in pts]
    for yy in range(int(min(ys)), int(max(ys)) + 1):
        xs = []
        n = len(pts)
        for i in range(n):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % n]
            if (y1 <= yy < y2) or (y2 <= yy < y1):
                xs.append(x1 + (yy - y1) * (x2 - x1) / (y2 - y1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            span(yy, xs[i], xs[i + 1], col)


def thick_line(x1, y1, x2, y2, w, col):
    dx, dy = x2 - x1, y2 - y1
    ln = math.hypot(dx, dy) or 1
    nx, ny = -dy / ln * w / 2, dx / ln * w / 2
    polygon([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
             (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], col)
    ellipse(x1, y1, w / 2, w / 2, col)
    ellipse(x2, y2, w / 2, w / 2, col)


def arc(cx, cy, rx, ry, a0, a1, w, col, steps=40):
    px = py = None
    for i in range(steps + 1):
        a = math.radians(a0 + (a1 - a0) * i / steps)
        x, y = cx + rx * math.cos(a), cy + ry * math.sin(a)
        if px is not None:
            thick_line(px, py, x, y, w, col)
        px, py = x, y


# ---- tiny 5x7 bitmap font (only the glyphs we need) -----------------------
FONT = {
    "A": [".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "B": ["####.", "#...#", "#...#", "####.", "#...#", "#...#", "####."],
    "C": [".####", "#....", "#....", "#....", "#....", "#....", ".####"],
    "D": ["####.", "#...#", "#...#", "#...#", "#...#", "#...#", "####."],
    "E": ["#####", "#....", "#....", "####.", "#....", "#....", "#####"],
    "F": ["#####", "#....", "#....", "####.", "#....", "#....", "#...."],
    "G": [".####", "#....", "#....", "#.###", "#...#", "#...#", ".###."],
    "H": ["#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "I": [".###.", "..#..", "..#..", "..#..", "..#..", "..#..", ".###."],
    "J": ["..###", "...#.", "...#.", "...#.", "...#.", "#..#.", ".##.."],
    "K": ["#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#"],
    "L": ["#....", "#....", "#....", "#....", "#....", "#....", "#####"],
    "M": ["#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#"],
    "N": ["#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#", "#...#"],
    "O": [".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "P": ["####.", "#...#", "#...#", "####.", "#....", "#....", "#...."],
    "Q": [".###.", "#...#", "#...#", "#...#", "#.#.#", "#..#.", ".##.#"],
    "R": ["####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"],
    "S": [".####", "#....", "#....", ".###.", "....#", "....#", "####."],
    "T": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."],
    "U": ["#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "V": ["#...#", "#...#", "#...#", "#...#", "#...#", ".#.#.", "..#.."],
    "W": ["#...#", "#...#", "#...#", "#.#.#", "#.#.#", "##.##", "#...#"],
    "X": ["#...#", ".#.#.", "..#..", "..#..", "..#..", ".#.#.", "#...#"],
    "Y": ["#...#", "#...#", ".#.#.", "..#..", "..#..", "..#..", "..#.."],
    "Z": ["#####", "....#", "...#.", "..#..", ".#...", "#....", "#####"],
    ";": [".....", "..#..", "..#..", ".....", "..#..", "..#..", ".#..."],
    "!": ["..#..", "..#..", "..#..", "..#..", "..#..", ".....", "..#.."],
    ".": [".....", ".....", ".....", ".....", ".....", ".....", "..#.."],
    " ": ["....."] * 7,
}


def text(x, y, s, scale, col):
    cx = x
    for ch in s.upper():
        glyph = FONT.get(ch, FONT[" "])
        for row, line in enumerate(glyph):
            for ci, bit in enumerate(line):
                if bit == "#":
                    rect(cx + ci * scale, y + row * scale, scale, scale, col)
        cx += 6 * scale
    return cx


def text_w(s, scale):
    return len(s) * 6 * scale - scale


# ---- palette ---------------------------------------------------------------
NAVY_TOP, NAVY_BOT = (23, 32, 64), (13, 18, 38)
BEZEL = C("#1b2233")
SCREEN = C("#bfeef2")
SCREEN_D = C("#9fdce8")
INK = C("#175263")
DESK = C("#4a3226")
DESK_L = C("#5d4030")
KB = C("#232a3d")
KB_EDGE = C("#39445f")
KEY = C("#dfe7f2")
KEY_D = C("#b9c6da")
KEY_HOT = C("#ffd34d")
ORANGE = C("#f59a3c")
ORANGE_D = C("#d97706")
ORANGE_DD = C("#b45309")
CREAM = C("#fff3df")
PINK = C("#f78fb3")
PINK_D = C("#e35d8f")
DARK = C("#26202a")
WHITE = C("#ffffff")
RED = C("#e63946")


def draw():
    # wall gradient
    for y in range(H):
        t = y / H
        col = bytes(int(NAVY_TOP[i] + (NAVY_BOT[i] - NAVY_TOP[i]) * t)
                    for i in range(3))
        rect(0, y, W, 1, col)

    # ---- monitor behind ----------------------------------------------------
    rrect(78, 44, 868, 500, 34, C("#2c3a5e"))          # glow halo
    rrect(96, 60, 832, 468, 26, BEZEL)
    rrect(122, 86, 780, 416, 16, SCREEN)
    rect(122, 86, 780, 44, SCREEN_D)                    # title bar
    for i, col in enumerate((RED, KEY_HOT, C("#57cc6a"))):
        ellipse(156 + i * 40, 108, 13, 13, col)
    # gibberish the cat typed
    lines = [
        "ASDFGHJKL;;;;",
        "QWERTYUIOP ASDF",
        "ZXCVBNM,,,, JKL;",
        "ASDF ASDFGHJKL",
        ";;;;LLLLKKKKJJJJ",
        "QAZWSXEDCRFVTGB",
    ]
    for i, line in enumerate(lines):
        text(158, 156 + i * 52, line, 6, INK)
    # more gibberish peeking out on the right of the cat's head
    text(758, 284, "JKL;;", 6, INK)
    text(758, 336, "ASDF", 6, INK)
    # blinking cursor block after it
    rect(758, 388, 30, 42, INK)
    # the twist: it already sent
    rrect(726, 152, 164, 56, 28, RED)
    text(726 + (164 - text_w("SENT!", 5)) // 2, 152 + 10, "SENT!", 5, WHITE)
    # monitor stand
    polygon([(462, 528), (562, 528), (592, 600), (432, 600)], BEZEL)

    # ---- desk ---------------------------------------------------------------
    rect(0, 742, W, H - 742, DESK)
    rect(0, 742, W, 14, DESK_L)

    # ---- keyboard (perspective trapezoid) -----------------------------------
    polygon([(96, 726), (928, 726), (1004, 992), (20, 992)], KB_EDGE)
    polygon([(110, 738), (914, 738), (986, 978), (38, 978)], KB)
    rows = [(752, 34, 128, 820), (798, 40, 104, 856),
            (850, 46, 76, 892), (908, 52, 56, 916)]
    for ri, (ky, kh, x0, x1) in enumerate(rows):
        n = 13
        kw = (x1 - x0) / n
        for ki in range(n):
            kx = x0 + ki * kw
            # a few keys glow where the paw is mashing them
            hot = (ri >= 2 and 9 <= ki <= 11)
            rrect(kx + 4, ky, kw - 8, kh, 8, KEY_HOT if hot else
                  (KEY if (ki + ri) % 3 else KEY_D))
    # spacebar
    rrect(330, 908, 300, 52, 10, KEY)

    # ---- tail curling out on the left ---------------------------------------
    arc(268, 800, 150, 96, 150, 335, 54, ORANGE)
    arc(268, 800, 150, 96, 215, 250, 56, ORANGE_D)
    arc(268, 800, 150, 96, 285, 318, 56, ORANGE_D)

    # ---- body ---------------------------------------------------------------
    ellipse(512, 668, 262, 252, ORANGE)
    ellipse(512, 724, 168, 176, CREAM)                 # belly
    # side stripes
    for sx, sy, ex, ey in [(292, 600, 352, 622), (282, 668, 344, 682),
                           (732, 600, 672, 622), (742, 668, 680, 682)]:
        thick_line(sx, sy, ex, ey, 22, ORANGE_D)

    # ---- ears ---------------------------------------------------------------
    polygon([(330, 268), (300, 96), (468, 178)], ORANGE)
    polygon([(694, 268), (724, 96), (556, 178)], ORANGE)
    polygon([(346, 238), (332, 142), (432, 190)], PINK)
    polygon([(678, 238), (692, 142), (592, 190)], PINK)

    # ---- head ---------------------------------------------------------------
    ellipse(512, 376, 238, 208, ORANGE)
    ellipse(512, 452, 150, 104, CREAM)                 # muzzle patch
    # forehead stripes
    for x in (452, 512, 572):
        thick_line(x, 196, x, 252, 24, ORANGE_D)
    thick_line(336, 330, 396, 344, 20, ORANGE_D)
    thick_line(688, 330, 628, 344, 20, ORANGE_D)

    # raised brows (innocent!)
    arc(414, 314, 64, 36, 200, 340, 14, ORANGE_DD)
    arc(610, 314, 64, 36, 200, 340, 14, ORANGE_DD)

    # wide eyes, pupils darting up-and-sideways
    for ex in (414, 610):
        ellipse(ex, 368, 62, 70, WHITE)
        ellipse(ex + 26, 340, 30, 38, DARK)
        ellipse(ex + 36, 326, 11, 13, WHITE)

    # nose + tiny "o" mouth of denial
    polygon([(488, 448), (536, 448), (512, 476)], PINK_D)
    ellipse(512, 512, 27, 34, DARK)
    ellipse(512, 522, 15, 18, C("#8a4b5e"))

    # whiskers
    for x1, y1, x2, y2 in [(372, 452, 238, 428), (372, 482, 246, 494),
                           (652, 452, 786, 428), (652, 482, 778, 494)]:
        thick_line(x1, y1, x2, y2, 7, C("#e8dcc8"))

    # blush
    ellipse(338, 452, 40, 24, C("#f6b17a"))
    ellipse(686, 452, 40, 24, C("#f6b17a"))

    # sweat drops of guilt
    for dx, dy in [(266, 238), (764, 244)]:
        polygon([(dx, dy - 34), (dx - 20, dy + 16), (dx + 20, dy + 16)],
                C("#7fd4f7"))
        ellipse(dx, dy + 14, 20, 18, C("#7fd4f7"))

    # ---- raised paw: "wasn't me!" -------------------------------------------
    thick_line(322, 640, 196, 452, 104, ORANGE)
    ellipse(182, 408, 82, 92, ORANGE)                  # paw pad facing viewer
    ellipse(182, 432, 46, 40, PINK)                    # main pad
    for tx, ty in [(122, 362), (164, 338), (208, 338), (244, 364)]:
        ellipse(tx, ty, 21, 27, PINK)                  # toe beans

    # ---- planted paw mashing the keys ---------------------------------------
    thick_line(676, 676, 772, 856, 108, ORANGE)
    ellipse(786, 892, 96, 62, ORANGE)
    for tx in (726, 786, 846):
        ellipse(tx, 924, 27, 21, CREAM)                # toes on keys
    # impact marks where keys are being mashed
    for x1, y1, x2, y2 in [(676, 806, 646, 766), (786, 788, 786, 742),
                           (896, 806, 926, 766)]:
        thick_line(x1, y1, x2, y2, 12, KEY_HOT)


def downsample():
    out = bytearray(W * H * 3)
    for y in range(H):
        for x in range(W):
            r = g = b = 0
            for dy in range(SS):
                base = ((y * SS + dy) * IW + x * SS) * 3
                for dx in range(SS):
                    i = base + dx * 3
                    r += buf[i]; g += buf[i + 1]; b += buf[i + 2]
            o = (y * W + x) * 3
            n = SS * SS
            out[o] = r // n; out[o + 1] = g // n; out[o + 2] = b // n
    return bytes(out)


def write_png(path, pixels):
    raw = b"".join(b"\x00" + pixels[y * W * 3:(y + 1) * W * 3]
                   for y in range(H))

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 9))
           + chunk(b"IEND", b""))
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "wb") as f:
        f.write(png)


def main():
    draw()
    out = os.environ.get("OUTPUT_PATH", "/output/entry.png")
    write_png(out, downsample())
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
