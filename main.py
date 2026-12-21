#!/usr/bin/env python3
"""One Image: A Snowman Waiting in Line for Hot Coffee -- v5.

Everyone in the queue has turned to stare at the puddle spreading
from under the snowman. Everyone except the snowman, who is waving
at the barista, eyes closed, in pure anticipation. Nearly there.

Pure standard library: a small scanline rasterizer supersampled 2x and
box-downsampled, plus a hand-rolled PNG encoder (zlib + struct).
Deterministic; writes $MAKEFUN_OUTPUT_DIR/entry.png (default /output),
1024x1024.
"""
import math, os, struct, zlib

W, SS = 1024, 2
S = W * SS
OUT = (43, 36, 58)            # bold ink outline, readable at thumbnail size
WALL_T = (255, 224, 178)
WALL_B = (255, 199, 143)
FLOOR = (146, 96, 66)
FLOOR_D = (118, 74, 48)
WOOD = (122, 76, 44)
WOOD_L = (168, 112, 70)
CREAM = (255, 248, 232)
SNOW = (250, 253, 255)
SNOW_SH = (203, 226, 248)
ICE = (140, 205, 250)
WATER = (86, 168, 240)
WATER_L = (178, 226, 255)
CARROT = (245, 124, 32)
COAL = (40, 38, 52)
RED = (226, 62, 72)
RED_D = (178, 40, 54)
TEAL = (36, 166, 166)
YELLOW = (255, 205, 66)
PINK = (250, 156, 184)
PURPLE = (146, 116, 230)
GREEN = (84, 184, 96)
COFFEE = (96, 54, 30)
STEAM = (255, 255, 255)
SKIN = (255, 205, 160)
SKIN2 = (198, 138, 96)
SKIN3 = (140, 92, 60)
HAIR = (84, 52, 36)


def lerp(c0, c1, t):
    return tuple(int(a + (b - a) * t) for a, b in zip(c0, c1))


def rot_pt(x, y, cx, cy, ang):
    c, s = math.cos(ang), math.sin(ang)
    dx, dy = x - cx, y - cy
    return (cx + dx * c - dy * s, cy + dx * s + dy * c)


class Canvas:
    def __init__(self):
        self.buf = bytearray(S * S * 3)

    def span(self, y, x0, x1, col):
        if y < 0 or y >= S:
            return
        x0, x1 = max(0, x0), min(S - 1, x1)
        if x1 < x0:
            return
        i = (y * S + x0) * 3
        self.buf[i:i + (x1 - x0 + 1) * 3] = bytes(col) * (x1 - x0 + 1)

    def rect(self, x0, y0, x1, y1, col):
        for y in range(int(y0 * SS), int(y1 * SS)):
            self.span(y, int(x0 * SS), int(x1 * SS), col)

    def vgrad(self, y0, y1, c0, c1):
        for y in range(int(y0 * SS), int(y1 * SS)):
            t = min(1.0, max(0.0, (y / SS - y0) / max(1.0, y1 - y0)))
            self.span(y, 0, S - 1, lerp(c0, c1, t))

    def ellipse(self, cx, cy, rx, ry, col, rot=0.0):
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        c, s = math.cos(rot), math.sin(rot)
        ey = math.sqrt((rx * s) ** 2 + (ry * c) ** 2)
        a = (c / rx) ** 2 + (s / ry) ** 2
        for y in range(int(cy - ey), int(cy + ey) + 1):
            dy = y + 0.5 - cy
            b = 2 * dy * c * s * (1 / rx ** 2 - 1 / ry ** 2)
            k = dy * dy * ((s / rx) ** 2 + (c / ry) ** 2) - 1
            disc = b * b - 4 * a * k
            if disc < 0:
                continue
            root = math.sqrt(disc)
            self.span(y, int(cx + (-b - root) / (2 * a)),
                      int(cx + (-b + root) / (2 * a)), col)

    def poly(self, pts, col):
        p = [(x * SS, y * SS) for x, y in pts]
        ys = [q[1] for q in p]
        for y in range(int(min(ys)), int(max(ys)) + 1):
            yc = y + 0.5
            xs = []
            for i in range(len(p)):
                x1, y1 = p[i]
                x2, y2 = p[(i + 1) % len(p)]
                if (y1 <= yc < y2) or (y2 <= yc < y1):
                    xs.append(x1 + (yc - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.span(y, int(xs[i]), int(xs[i + 1]), col)

    def line(self, x1, y1, x2, y2, r, col):
        dx, dy = x2 - x1, y2 - y1
        ln = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / ln * r, dx / ln * r
        self.poly([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
                   (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], col)
        self.ellipse(x1, y1, r, r, col)
        self.ellipse(x2, y2, r, r, col)

    def path(self, pts, r, col):
        for i in range(len(pts) - 1):
            self.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], r, col)

    def arc(self, cx, cy, rx, ry, a0, a1, r, col, rot=0.0):
        steps = max(8, int(abs(a1 - a0) * max(rx, ry) / 6))
        pts = []
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            pts.append(rot_pt(cx + rx * math.cos(a), cy + ry * math.sin(a), cx, cy, rot))
        self.path(pts, r, col)

    def blob(self, cx, cy, rx, ry, col, wobble=0.13, phase=0.0):
        pts = []
        for i in range(72):
            a = i / 72 * 2 * math.pi
            m = 1 + wobble * math.sin(3 * a + phase) + wobble * 0.6 * math.sin(5 * a + phase * 2)
            pts.append((cx + rx * m * math.cos(a), cy + ry * m * math.sin(a)))
        self.poly(pts, col)

    def drop(self, cx, cy, r, col=WATER):
        pts = []
        for i in range(40):
            a = i / 40 * 2 * math.pi
            x = r * 0.72 * math.sin(a)
            y = -r * math.cos(a) - r * 0.55 * math.cos(a) ** 3
            pts.append((cx + x, cy + y))
        self.poly(pts, col)
        self.ellipse(cx - r * 0.24, cy + r * 0.34, r * 0.17, r * 0.28, WATER_L)

    def save(self, path):
        raw = bytearray()
        buf = self.buf
        for y in range(W):
            raw.append(0)
            r0 = (2 * y) * S * 3
            r1 = r0 + S * 3
            for x in range(W):
                i, j = r0 + x * 6, r1 + x * 6
                raw.append((buf[i] + buf[i + 3] + buf[j] + buf[j + 3] + 2) >> 2)
                raw.append((buf[i + 1] + buf[i + 4] + buf[j + 1] + buf[j + 4] + 2) >> 2)
                raw.append((buf[i + 2] + buf[i + 5] + buf[j + 2] + buf[j + 5] + 2) >> 2)

        def chunk(tag, data):
            return (struct.pack(">I", len(data)) + tag + data
                    + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

        png = (b"\x89PNG\r\n\x1a\n"
               + chunk(b"IHDR", struct.pack(">IIBBBBB", W, W, 8, 2, 0, 0, 0))
               + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
               + chunk(b"IEND", b""))
        with open(path, "wb") as f:
            f.write(png)
        os.chmod(path, 0o644)


def oe(cv, cx, cy, rx, ry, col, rot=0.0, w=6):
    cv.ellipse(cx, cy, rx + w, ry + w, OUT, rot)
    cv.ellipse(cx, cy, rx, ry, col, rot)


def orect(cv, x0, y0, x1, y1, col, w=6):
    cv.rect(x0 - w, y0 - w, x1 + w, y1 + w, OUT)
    cv.rect(x0, y0, x1, y1, col)


def cafe(cv, ground=852):
    """Warm cafe interior: wall, floorboards, window with snow outside,
    hanging lamps. The cold is outside; the coffee is in here."""
    cv.vgrad(0, ground, WALL_T, WALL_B)
    cv.rect(0, ground, W, W, FLOOR)
    cv.rect(0, ground, W, ground + 14, FLOOR_D)
    for i, x in enumerate(range(-80, 1120, 150)):
        cv.line(x, W, x + 90, ground, 5, FLOOR_D)
    # window, top-left: blue winter outside, snow falling
    orect(cv, 46, 52, 330, 330, (168, 216, 248), w=10)
    cv.rect(46, 250, 330, 330, SNOW)
    cv.ellipse(150, 272, 104, 40, SNOW)
    cv.ellipse(272, 286, 62, 34, SNOW_SH)
    state = 424243
    for _ in range(46):
        state = (state * 1103515245 + 12345) % 2147483648
        fx = 60 + state % 256
        state = (state * 1103515245 + 12345) % 2147483648
        fy = 66 + state % 190
        cv.ellipse(fx, fy, 7, 7, SNOW)
    cv.line(188, 52, 188, 330, 9, WOOD)
    cv.line(46, 190, 330, 190, 9, WOOD)
    # hanging lamps
    for x in (470, 700, 920):
        cv.line(x, 0, x, 74, 6, OUT)
        cv.poly([(x - 52, 128), (x + 52, 128), (x + 26, 70), (x - 26, 70)], OUT)
        cv.poly([(x - 44, 122), (x + 44, 122), (x + 22, 76), (x - 22, 76)], RED_D)
        oe(cv, x, 138, 24, 20, YELLOW, w=5)
        cv.ellipse(x, 170, 66, 26, (255, 232, 160))


def cup(cv, cx, cy, s, col=CREAM, sleeve=RED, steam=True, lid=True):
    """Takeaway coffee cup centred at (cx, cy); s ~ half height."""
    w_top, w_bot = s * 0.78, s * 0.52
    body = [(cx - w_top, cy - s), (cx + w_top, cy - s),
            (cx + w_bot, cy + s), (cx - w_bot, cy + s)]
    cv.poly([(x + (x - cx) * 0.14, y - 7) for x, y in body], OUT)
    cv.poly(body, col)
    # sleeve with a bean
    sl = [(cx - w_top * 0.92, cy - s * 0.34), (cx + w_top * 0.92, cy - s * 0.34),
          (cx + w_bot * 1.14, cy + s * 0.44), (cx - w_bot * 1.14, cy + s * 0.44)]
    cv.poly(sl, sleeve)
    oe(cv, cx, cy + s * 0.05, s * 0.3, s * 0.36, COFFEE, w=4)
    cv.arc(cx, cy + s * 0.05, s * 0.16, s * 0.34, math.pi * 0.6, math.pi * 1.45, max(3, s * 0.07), CREAM)
    if lid:
        orect(cv, cx - w_top - 6, cy - s - s * 0.3, cx + w_top + 6, cy - s + 4, (250, 240, 220), w=5)
    else:
        cv.ellipse(cx, cy - s, w_top, s * 0.2, OUT)
        cv.ellipse(cx, cy - s, w_top - 7, s * 0.15, COFFEE)
        cv.ellipse(cx - w_top * 0.3, cy - s - 2, w_top * 0.34, s * 0.07, (170, 110, 66))
    if steam:
        for dx, ph in ((-0.36, 0.0), (0.36, 0.55)):
            pts = []
            for i in range(17):
                t = i / 16
                pts.append((cx + dx * s + s * 0.18 * math.sin(ph + t * math.pi * 1.5),
                            cy - s * 1.55 - t * s * 1.25))
            cv.path(pts, max(6, s * 0.14), (196, 218, 238))
            cv.path(pts, max(3, s * 0.08), STEAM)


def menu_board(cv, x0, y0, x1, y1, big_flame=False):
    """Chalk menu: rows of cup icons, sizes and steam growing downward.
    No words needed -- the bottom row is clearly the dangerous one."""
    orect(cv, x0, y0, x1, y1, (52, 64, 72), w=9)
    cv.rect(x0, y0, x1, y0 + 34, WOOD)
    # little cup glyph on the header
    cup(cv, (x0 + x1) / 2, y0 + 17, 15, steam=False)
    rows = 3
    for i in range(rows):
        ry = y0 + 88 + i * ((y1 - y0 - 118) / max(1, rows - 1))
        s = 19 + i * 9
        cup(cv, x0 + 58, ry, s, steam=False)
        # chalk price lines
        for k in range(2):
            cv.line(x0 + 118, ry - 14 + k * 30, x1 - 92 - k * 44, ry - 14 + k * 30, 7, (220, 232, 238))
        # heat marks: one, two, three flames
        for f in range(i + 1):
            fx = x1 - 44 - f * 34
            cv.blob(fx, ry + 6, 13, 22, CARROT, 0.3, f * 1.7)
            cv.blob(fx, ry + 13, 7, 12, YELLOW, 0.3, f)
    if big_flame:
        cv.blob(x1 - 168, y1 - 72, 36, 60, CARROT, 0.32, 0.6)
        cv.blob(x1 - 168, y1 - 50, 20, 36, YELLOW, 0.3, 2.0)


def counter(cv, x0=700, top=600, ground=900, barista=True, expr="smile"):
    """Coffee counter on the right with machine, cups and a barista."""
    if barista:
        bx = x0 + 216
        # torso behind counter
        torso = [(bx - 74, top + 6), (bx + 74, top + 6), (bx + 62, top - 128), (bx - 62, top - 128)]
        cv.poly([(x + (x - bx) * 0.1, y - 6) for x, y in torso], OUT)
        cv.poly(torso, TEAL)
        apron = [(bx - 46, top + 4), (bx + 46, top + 4), (bx + 40, top - 118), (bx - 40, top - 118)]
        cv.poly(apron, CREAM)
        cv.line(bx - 40, top - 118, bx + 40, top - 118, 6, OUT)
        # head
        oe(cv, bx, top - 196, 62, 66, SKIN2, w=7)
        cv.arc(bx, top - 222, 62, 52, math.pi * 1.02, math.pi * 1.98, 30, COAL)
        oe(cv, bx, top - 268, 30, 22, COAL, w=5)
        for s in (-1, 1):
            if expr == "alarm":
                oe(cv, bx + s * 24, top - 198, 14, 17, SNOW, w=5)
                cv.ellipse(bx + s * 24 - 6, top - 196, 6, 8, OUT)
                cv.line(bx + s * 38, top - 240, bx + s * 12, top - 228, 7, OUT)
            else:
                cv.arc(bx + s * 24, top - 200, 13, 11, math.pi * 1.05, math.pi * 1.95, 6, OUT)
        if expr == "alarm":
            oe(cv, bx, top - 152, 15, 19, (130, 55, 55), w=5)
        else:
            cv.arc(bx, top - 168, 26, 20, math.pi * 0.15, math.pi * 0.85, 7, OUT)
        cv.ellipse(bx - 40, top - 166, 14, 9, PINK)
        cv.ellipse(bx + 40, top - 166, 14, 9, PINK)
    # counter body
    orect(cv, x0, top, 1010, ground, WOOD, w=8)
    cv.rect(x0 - 18, top - 26, 1024, top + 8, OUT)
    cv.rect(x0 - 12, top - 20, 1024, top + 2, WOOD_L)
    for x in range(x0 + 34, 1000, 74):
        cv.line(x, top + 34, x, ground - 26, 7, FLOOR_D)
    cv.rect(x0, ground - 34, 1010, ground, FLOOR_D)
    # espresso machine silhouette behind, left end of counter
    mx = x0 + 66
    orect(cv, mx - 58, top - 168, mx + 58, top - 26, (96, 104, 120), w=7)
    cv.rect(mx - 58, top - 168, mx + 58, top - 128, (64, 70, 88))
    for dx in (-30, 30):
        cv.ellipse(mx + dx, top - 148, 11, 11, YELLOW)
        cv.line(mx + dx, top - 96, mx + dx, top - 62, 10, OUT)
        cup(cv, mx + dx, top - 44, 20, steam=False)
    # stack of spare cups + pastry dome on the counter top
    for i in range(3):
        orect(cv, x0 + 238, top - 52 - i * 26, x0 + 292, top - 28 - i * 26, CREAM, w=4)
    oe(cv, x0 + 132, top - 52, 52, 40, (196, 232, 250), w=5)
    cv.ellipse(x0 + 112, top - 34, 26, 18, (240, 180, 96))
    cv.ellipse(x0 + 152, top - 34, 26, 18, (226, 140, 80))
    cv.rect(x0 + 74, top - 18, x0 + 190, top - 6, OUT)


def person(cv, cx, ground, h, coat, skin=SKIN, hair=HAIR, expr="bored",
           look=(0.7, 0.0), holding="cup", turn=0):
    """Queue customer, front-ish, facing the counter to the right.
    turn=-1 twists the head back toward the snowman."""
    r = h * 0.155
    hip_y = ground - h * 0.4
    sh_y = ground - h * 0.7
    head_cy = sh_y - r * 1.18
    # legs + shoes
    for s in (-1, 1):
        cv.line(cx + s * h * 0.07, hip_y, cx + s * h * 0.1, ground - 10, h * 0.07, OUT)
        cv.line(cx + s * h * 0.07, hip_y, cx + s * h * 0.1, ground - 10, h * 0.048, (64, 70, 96))
        cv.ellipse(cx + s * h * 0.1 + 16, ground - 8, h * 0.08, h * 0.034, OUT)
    # coat
    torso = [(cx - h * 0.17, sh_y), (cx + h * 0.17, sh_y),
             (cx + h * 0.2, hip_y + h * 0.1), (cx - h * 0.2, hip_y + h * 0.1)]
    cv.poly([(x + (x - cx) * 0.1, y - 6) for x, y in torso], OUT)
    cv.poly(torso, coat)
    cv.line(cx, sh_y + 8, cx, hip_y + h * 0.08, 6, OUT)
    for t in (0.3, 0.55, 0.8):
        cv.ellipse(cx + h * 0.045, sh_y + (hip_y - sh_y) * t, 7, 7, OUT)
    # scarf
    cv.arc(cx, sh_y + 2, h * 0.12, h * 0.065, math.pi * 0.05, math.pi * 0.95, h * 0.045, YELLOW)
    # arms: one bent up holding something, one down
    hx, hy = cx + h * 0.3, sh_y + h * 0.22
    cv.line(cx + h * 0.16, sh_y + h * 0.05, hx, hy, h * 0.075, OUT)
    cv.line(cx + h * 0.16, sh_y + h * 0.05, hx, hy, h * 0.052, coat)
    oe(cv, hx, hy, h * 0.05, h * 0.05, skin, w=5)
    cv.line(cx - h * 0.16, sh_y + h * 0.05, cx - h * 0.24, hip_y, h * 0.075, OUT)
    cv.line(cx - h * 0.16, sh_y + h * 0.05, cx - h * 0.24, hip_y, h * 0.052, coat)
    oe(cv, cx - h * 0.24, hip_y + 6, h * 0.05, h * 0.05, skin, w=5)
    if holding == "cup":
        cup(cv, hx + 6, hy - h * 0.09, h * 0.085)
    elif holding == "phone":
        orect(cv, hx - 4, hy - h * 0.17, hx + h * 0.09, hy - h * 0.02, COAL, w=4)
        cv.rect(hx + 2, hy - h * 0.15, hx + h * 0.09 - 6, hy - h * 0.05, (170, 220, 255))
    # head
    oe(cv, cx, head_cy, r, r * 1.05, skin, w=7)
    cv.arc(cx, head_cy - r * 0.3, r * 0.94, r * 0.82, math.pi * 1.04, math.pi * 1.96, r * 0.3, hair)
    lx = look[0] * r * 0.34 * (1 if turn == 0 else -1)
    for s in (-1, 1):
        ex, ey = cx + s * r * 0.36 + lx * 0.4, head_cy - r * 0.05
        if expr == "stare":
            oe(cv, ex, ey, r * 0.2, r * 0.25, SNOW, w=5)
            cv.ellipse(ex + lx * 0.5, ey + look[1] * r * 0.1, r * 0.09, r * 0.13, OUT)
            cv.arc(ex, ey - r * 0.36, r * 0.2, r * 0.13, math.pi * 1.1, math.pi * 1.9, 6, OUT)
        elif expr == "smile":
            cv.arc(ex, ey, r * 0.17, r * 0.15, math.pi * 1.05, math.pi * 1.95, 6, OUT)
        else:  # bored half-lidded, queue face
            oe(cv, ex, ey, r * 0.18, r * 0.2, SNOW, w=5)
            cv.ellipse(ex + lx * 0.5, ey + r * 0.05, r * 0.08, r * 0.11, OUT)
            cv.line(ex - r * 0.18, ey - r * 0.16, ex + r * 0.18, ey - r * 0.16, 7, OUT)
    if expr == "stare":
        oe(cv, cx + lx * 0.4, head_cy + r * 0.52, r * 0.16, r * 0.21, (130, 55, 55), w=5)
    elif expr == "smile":
        cv.arc(cx, head_cy + r * 0.3, r * 0.36, r * 0.28, math.pi * 0.15, math.pi * 0.85, 6, OUT)
    else:
        cv.line(cx - r * 0.24, head_cy + r * 0.52, cx + r * 0.24, head_cy + r * 0.52, 6, OUT)
    cv.ellipse(cx - r * 0.6, head_cy + r * 0.34, r * 0.18, r * 0.11, (250, 175, 155))
    cv.ellipse(cx + r * 0.6, head_cy + r * 0.34, r * 0.18, r * 0.11, (250, 175, 155))
    return (hx, hy)


def snowman(cv, cx, ground, h, expr="eager", arm_l=(-0.42, -0.1),
            arm_r=(0.46, -0.34), lean=0.0, slump=0.0, hat=True, scarf=RED):
    """Hero snowman. h = total height; slump melts the right side down;
    arms are (dx, dy) hand offsets from the shoulders, in units of h."""
    base_r = h * 0.30
    mid_r = h * 0.225
    head_r = h * 0.165
    base_cy = ground - base_r * 0.82
    mid_cy = base_cy - base_r * 0.78 - mid_r * 0.62 + slump * h * 0.05
    head_cx = cx + lean * h + slump * h * 0.06
    head_cy = mid_cy - mid_r * 0.72 - head_r * 0.66 + slump * h * 0.07
    # stick arms behind body
    sh_y = mid_cy - mid_r * 0.34
    hands = []
    for s, (adx, ady) in ((-1, arm_l), (1, arm_r)):
        sx, sy = cx + s * mid_r * 0.82, sh_y
        hx, hy = sx + adx * h, sy + ady * h
        mx, my = sx + adx * h * 0.55, sy + ady * h * 0.55 - h * 0.03
        cv.path([(sx, sy), (mx, my), (hx, hy)], max(7, h * 0.016), OUT)
        cv.path([(sx, sy), (mx, my), (hx, hy)], max(4, h * 0.01), WOOD)
        for da in (-0.7, 0.0, 0.7):
            ang = math.atan2(hy - my, hx - mx) + da
            cv.line(hx, hy, hx + h * 0.075 * math.cos(ang),
                    hy + h * 0.075 * math.sin(ang), max(4, h * 0.009), WOOD)
        hands.append((hx, hy))
    # body: three snowballs, shaded crescent on the warm side
    oe(cv, cx, base_cy, base_r, base_r * 0.86, SNOW, w=8)
    cv.arc(cx, base_cy, base_r * 0.86, base_r * 0.72, math.pi * 0.25, math.pi * 0.8,
           base_r * 0.16, SNOW_SH)
    oe(cv, cx + slump * h * 0.03, mid_cy, mid_r, mid_r * (0.92 - slump * 0.16), SNOW, w=8)
    cv.arc(cx, mid_cy, mid_r * 0.84, mid_r * 0.76, math.pi * 0.25, math.pi * 0.8,
           mid_r * 0.18, SNOW_SH)
    for t in (0.32, 0.62):
        cv.ellipse(cx + slump * h * 0.03, mid_cy - mid_r * 0.4 + mid_r * t,
                   h * 0.022, h * 0.022, COAL)
    # head
    oe(cv, head_cx, head_cy, head_r, head_r * (0.96 - slump * 0.12), SNOW, w=8)
    cv.arc(head_cx, head_cy, head_r * 0.84, head_r * 0.76, math.pi * 0.3,
           math.pi * 0.75, head_r * 0.18, SNOW_SH)
    # scarf: wrap + tail flying back
    tail = [(cx - mid_r * 0.7, mid_cy - mid_r * 0.86),
            (cx - mid_r * 1.42, mid_cy - mid_r * 0.6),
            (cx - mid_r * 1.36, mid_cy - mid_r * 0.16),
            (cx - mid_r * 0.66, mid_cy - mid_r * 0.34)]
    cv.poly([(x - 5, y - 5) for x, y in tail], OUT)
    cv.poly(tail, scarf)
    for i in range(3):
        cv.line(cx - mid_r * 1.4, mid_cy - mid_r * (0.54 - i * 0.14),
                cx - mid_r * 1.58, mid_cy - mid_r * (0.48 - i * 0.14), 6, RED_D)
    cv.arc(head_cx, head_cy + head_r * 0.78, head_r * 0.94, head_r * 0.42,
           math.pi * 0.1, math.pi * 0.9, head_r * 0.36, OUT)
    cv.arc(head_cx, head_cy + head_r * 0.78, head_r * 0.94, head_r * 0.42,
           math.pi * 0.1, math.pi * 0.9, head_r * 0.25, scarf)
    # carrot nose, pointing at the coffee
    droop = slump * head_r * 0.55
    nose = [(head_cx + head_r * 0.1, head_cy - head_r * 0.16),
            (head_cx + head_r * 1.55, head_cy + head_r * 0.1 + droop),
            (head_cx + head_r * 0.16, head_cy + head_r * 0.34)]
    cv.poly([(x + 4, y - 4) for x, y in nose], OUT)
    cv.poly(nose, CARROT)
    cv.line(head_cx + head_r * 0.5, head_cy - head_r * 0.02,
            head_cx + head_r * 0.56, head_cy + head_r * 0.22, 5, (196, 88, 20))
    # eyes + mouth by expression
    for s in (-1, 1):
        ex, ey = head_cx + s * head_r * 0.38, head_cy - head_r * 0.34
        if expr == "bliss":
            cv.arc(ex, ey, head_r * 0.19, head_r * 0.16, math.pi * 1.05, math.pi * 1.95, 7, COAL)
        elif expr == "worry":
            oe(cv, ex, ey, head_r * 0.19, head_r * 0.24, SNOW, w=5)
            cv.ellipse(ex + head_r * 0.07, ey - head_r * 0.04, head_r * 0.085, head_r * 0.12, COAL)
            cv.line(ex - s * head_r * 0.2, ey - head_r * 0.48,
                    ex + s * head_r * 0.2, ey - head_r * 0.32, 7, COAL)
        else:  # eager: big coal eyes locked on the counter
            cv.ellipse(ex, ey, head_r * 0.13, head_r * 0.17, COAL)
            cv.ellipse(ex + head_r * 0.05, ey - head_r * 0.07, head_r * 0.045, head_r * 0.06, SNOW)
    if expr == "bliss":
        cv.arc(head_cx - head_r * 0.1, head_cy + head_r * 0.3, head_r * 0.42,
               head_r * 0.36, math.pi * 0.1, math.pi * 0.9, 8, COAL)
    elif expr == "worry":
        pts = [(head_cx - head_r * 0.42 + i * head_r * 0.21,
                head_cy + head_r * 0.52 + (head_r * 0.08 if i % 2 else -head_r * 0.08))
               for i in range(5)]
        cv.path(pts, 7, COAL)
    else:
        # delighted grin under the carrot, tongue out in anticipation
        cv.arc(head_cx - head_r * 0.12, head_cy + head_r * 0.22, head_r * 0.44,
               head_r * 0.38, math.pi * 0.08, math.pi * 0.92, 9, COAL)
        oe(cv, head_cx - head_r * 0.12, head_cy + head_r * 0.62,
           head_r * 0.2, head_r * 0.16, PINK, w=5)
    cv.ellipse(head_cx - head_r * 0.66, head_cy + head_r * 0.3, head_r * 0.2, head_r * 0.12, (255, 182, 196))
    if hat:
        hx, hy = head_cx - head_r * 0.12, head_cy - head_r * 0.92
        cv.ellipse(hx, hy, head_r * 1.06, head_r * 0.24, OUT)
        orect(cv, hx - head_r * 0.66, hy - head_r * 1.02, hx + head_r * 0.66, hy, COAL, w=6)
        cv.rect(hx - head_r * 0.66, hy - head_r * 0.34, hx + head_r * 0.66, hy, RED)
    return {"head": (head_cx, head_cy, head_r), "hands": hands,
            "nose_tip": (head_cx + head_r * 1.55, head_cy + head_r * 0.1 + droop)}


def puddle(cv, cx, cy, rx, ry=22):
    cv.blob(cx, cy, rx, ry, WATER, 0.1, cx * 0.01)
    cv.blob(cx - rx * 0.24, cy - ry * 0.24, rx * 0.52, ry * 0.5, WATER_L, 0.12, 1.0)


def drips(cv, pts, r=17):
    for x, y in pts:
        cv.drop(x, y, r, WATER)


def radiator(cv, x0, y0, x1, y1):
    """Glowing cafe radiator: finned columns, heat waves, a warning
    blush of orange on the wall behind it."""
    cv.ellipse((x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) * 0.85, (y1 - y0) * 0.62,
               (255, 196, 130))
    n = 6
    for i in range(n):
        fx = x0 + (x1 - x0) * (i + 0.5) / n
        fw = (x1 - x0) / n * 0.36
        orect(cv, fx - fw, y0, fx + fw, y1, (232, 110, 52), w=5)
        cv.rect(fx - fw, y0 + 26, fx + fw, y0 + 44, (255, 170, 80))
        cv.rect(fx - fw, y1 - 44, fx + fw, y1 - 26, (196, 76, 36))
    cv.rect(x0 - 8, y0 + 8, x1 + 8, y0 + 26, OUT)
    cv.rect(x0 - 8, y1 - 26, x1 + 8, y1 - 8, OUT)
    for fx in (x0 + 16, x1 - 16):
        cv.line(fx, y1, fx, y1 + 44, 10, OUT)
    # heat waves rising off the top
    for i, fx in enumerate((x0 + 24, (x0 + x1) / 2, x1 - 24)):
        pts = []
        for k in range(15):
            t = k / 14
            pts.append((fx + 14 * math.sin(i * 1.9 + t * math.pi * 1.6),
                        y0 - 14 - t * 108))
        cv.path(pts, 7, CARROT)
        cv.path(pts, 3, YELLOW)


def scene(cv):
    # v5: the whole queue stares at his puddle; he waves, oblivious.
    cafe(cv)
    menu_board(cv, 762, 104, 992, 354)
    counter(cv, x0=730, top=624, ground=926, expr="alarm")
    # ahead of him: two customers twisted right around to stare back
    person(cv, 664, 938, 384, GREEN, skin=SKIN2, hair=COAL, expr="stare",
           look=(0.8, 0.5), holding="cup", turn=-1)
    person(cv, 556, 926, 374, PURPLE, skin=SKIN3, hair=COAL, expr="stare",
           look=(0.8, 0.5), holding="none", turn=-1)
    # behind him: one more, phone forgotten
    person(cv, 110, 924, 390, RED, skin=SKIN, expr="stare",
           look=(0.8, 0.5), holding="phone")
    # the puddle has become a small lake with its own warning sign
    puddle(cv, 348, 962, 216, 40)
    # hero in bliss, waving at the barista with one twig
    info = snowman(cv, 356, 950, 560, expr="bliss", slump=0.3,
                   arm_l=(-0.24, 0.26), arm_r=(0.34, -0.46))
    drips(cv, [(252, 676), (462, 730), (286, 838)], r=18)
    # wet-floor warning sign planted in his own puddle
    sign = [(478, 968), (540, 968), (509, 892)]
    cv.poly([(x, y - 7) for x, y in sign], OUT)
    cv.poly(sign, YELLOW)
    cv.drop(509, 940, 17, WATER)
    # motion arcs on the waving twig
    wx, wy = info["hands"][1]
    for rr in (42, 68):
        cv.arc(wx, wy, rr, rr, -1.25, -0.25, 7, RED)
    # the prize steaming on the counter
    cup(cv, 776, 574, 44, steam=True)


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    cv = Canvas()
    scene(cv)
    cv.save(os.path.join(out_dir, "entry.png"))


if __name__ == "__main__":
    main()
