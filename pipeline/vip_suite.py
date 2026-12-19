"""V1（エリア10〜12）の後ろの建物（VIPスイート・VIPテラス。OSM の「VIP」）と、その裏のパドックトンネルの入口。model_main_stand.py から使う。

広場（GPスクエア）から見た写真3枚とゲートの正面の写真（かずま、2026-12-19）・航空写真から：
  上の建物 … 断面が翼の形。後ろの縁が高く鋭くとがり、底は広場の側の縁から前（コース側）へ大きく湾曲して下りる。
             両端の壁は灰色の金属の板で、前寄りに D 字のガラス、後ろ寄りに2本の細い換気口。前の面は2階ぶんのガラス
  塔 ……… 後ろの縁を突き抜ける四角い塔が2本（建物をほぼ3等分）。屋根より約2m高い
  外の階段 … 塔の間と両端の3か所。外の踊り場から内へ1階ずつ下りる鉄骨の階段（5層）と、丸いコンクリートの柱
  下の建物 … コンクリートの2階（暗い開口が並ぶ）と、前へ下る段々のテラス。1階に丸いガラスの玄関
  屋根の上 … 2本組の柱と、斜めの引っ張り棒
  パドックトンネルの入口 … 前へ傾いた口のコンクリートの門、黒い帯「パドック方面」、屋根の上に黒い円柱「パドックトンネル」
寸法の出どころ：ゲートの写真のカメラを逆算し（gp_gate.py と同じ。この建物の角も合わせた）、視線から断面・塔・階段の位置を出した。
航空写真の屋根は、高い建物が傾いて写るぶん約7mコース側へずれている（影の長さから計算しても同じくらい）。奥行きはそのぶん直してある。
階段の内側・下の建物の中・前の面の細部は推定。
座標は model_main_stand.Frame：s＝長さ方向（南東が＋）、d＝V2 の最前列の線から広場の側へ。y は標高。
"""
import numpy as np
import shapely
from PIL import Image, ImageDraw
from scipy.interpolate import CubicSpline
from shapely.geometry import LineString, Point, Polygon, box

import signs
from gp_gate import beam, tube
from labels import font, png



def smooth(pts, n=28):
    """点をなめらかな曲線でつなぐ（n 区切り）"""
    q = np.array(pts, dtype=np.float64)
    u = np.r_[0, np.cumsum(np.hypot(*np.diff(q, axis=0).T))]
    return [tuple(v) for v in CubicSpline(u, q)(np.linspace(0, u[-1], n + 1))]


S0, S1 = 7.3, 68.3
# 上の建物の断面 (d, y)：後ろの縁 → 底の湾曲 → 前の下の先 → ガラス → 屋根の前の先
PEAK = (30.6, 56.6)
UNDER = smooth([(30.6, 56.45), (28.3, 54.4), (25.9, 52.45), (23.8, 51.15), (21.4, 50.05), (18.3, 49.25), (15.0, 48.85), (12.0, 48.75), (9.0, 48.85), (5.8, 49.05)])
GLASS_D, GLASS_Y = 7.6, (49.4, 58.0)
ROOF_TIP = (4.5, 59.2)
WINDOW = smooth([(7.6, 49.6), (11.0, 49.75), (14.5, 50.2), (17.2, 51.2), (19.1, 52.8), (19.9, 54.5), (19.5, 56.1), (17.8, 57.0), (14.5, 57.4), (7.6, 57.95)])
LOUVERS = [((23.0, 25.4), (55.1, 55.45)), ((23.0, 25.4), (55.75, 56.1))]
FLOOR2 = 53.8               # 前のガラスの2階の床
TOWERS = [(24.6, 28.1), (49.2, 52.7)]
TOWER_D, TOWER_TOP = (27.0, 31.3), 58.6
STAIRS = [(12.3, 17.8), (36.6, 42.1), (61.2, 66.7)]
LEVELS = [42.0, 44.75, 47.5, 50.25, 53.0]   # 外の踊り場の高さ
OUT_D, IN_D = (28.6, 30.9), (22.6, 24.3)     # 外の踊り場・内の踊り場の奥行き
BODY = (2.5, 11.5, 20.5, 25.5)               # 下の建物：前の端・段々の下・段々の上・後ろの面
BODY_TOP = 46.1
MASTS = [9.5 + 11.7 * k for k in range(5)]
LOBBY = ((32.0, 28.8), 4.0, 3.3)             # 丸いガラスの玄関（中心・半径・高さ）
ANNEX = ((53.5, 60.5), (29.0, 35.5), 3.2)    # 塔の足もとの白い箱
# パドックトンネルの入口：s の範囲・後ろの端・前の下の端・前の上の端
TUNNEL_S, TUNNEL_D, TUNNEL_H = (3.6, 11.9), (32.3, 41.8, 43.2), (2.9, 4.4)
TUBE = ((7.7, 38.5), 0.95, 6.8)              # 黒い円柱（中心・半径・屋根からの高さ）

COLORS = {
    "soffit_dark": ("#a3a9ad", 0.0, 0.8),    # 湾曲した底
    "seam": ("#878e92", 0.0, 0.7),           # 板の継ぎ目
    "tower": ("#c6cccf", 0.15, 0.55),
    "stair": ("#94a1aa", 0.1, 0.6),
    "body": ("#b1afa8", 0.0, 0.9),           # 下の建物のコンクリート
    "black": ("#26282a", 0.0, 0.7),
    "white_panel": ("#e8ebec", 0.0, 0.6),
    "lobby_glass": ("#a9cfc9", 0.1, 0.2),
}


# ── 札の画像 ──
def _arrow(d, cx, cy, r):
    """赤い丸に白い下向きの矢印"""
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(206, 32, 40))
    w = max(3, int(r * 0.2))
    d.line([(cx, cy - r * 0.6), (cx, cy + r * 0.5)], fill="white", width=w)
    d.line([(cx - r * 0.45, cy + r * 0.08), (cx, cy + r * 0.55), (cx + r * 0.45, cy + r * 0.08)], fill="white", width=w, joint="curve")


def header_png():
    im = Image.new("RGB", (1024, 128), (44, 45, 47))
    d = ImageDraw.Draw(im)
    d.text((512, 50), "パドック方面", font=font(54, True), fill="white", anchor="mm")
    d.text((512, 100), "to Paddock Area", font=font(26), fill="white", anchor="mm")
    for x in (180, 850):
        _arrow(d, x, 64, 50)
    return png(im)


def tube_png():
    """円柱の4分の1周ぶん：縦書きの「パドックトンネル」と、横に寝かせた Paddock Tunnel、下に赤い丸（その下は、入口の屋根に隠れる余白）"""
    w, h = 256, 1110
    im = Image.new("RGB", (w, h), (52, 53, 55))
    d = ImageDraw.Draw(im)
    f = font(66, True)
    for k, ch in enumerate("パドックトンネル"):
        small = ch == "ッ"
        d.text((150 + (6 if small else 0), 118 + 66 * k - (4 if small else 0)), ch, font=f, fill="white", anchor="mm")
    en = Image.new("RGBA", (340, 48), (0, 0, 0, 0))
    ImageDraw.Draw(en).text((0, 24), "Paddock Tunnel", font=font(36), fill="white", anchor="lm")
    en = en.rotate(-90, expand=True)
    im.paste(en, (62, 190), en)
    _arrow(d, 140, 720, 62)
    return png(im)


def round_png():
    """入口の横の壁の、黒い丸い札"""
    im = Image.new("RGBA", (384, 384), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse([2, 2, 381, 381], fill=(30, 31, 33, 255))
    d.text((192, 150), "パドックトンネル", font=font(42, True), fill="white", anchor="mm")
    d.text((192, 205), "to Paddock Area", font=font(28), fill="white", anchor="mm")
    _arrow(d, 192, 290, 42)
    return png(im)


def materials(glb):
    """札の材質（名前 → glb の番号）"""
    m = lambda name, image, **k: glb.material(name, image=image, mime="image/png", unlit=False, roughness=0.7, **k)
    return {"tunnel_header": m("tunnel_header", header_png()), "tunnel_tube": m("tunnel_tube", tube_png()),
            "tunnel_round": m("tunnel_round", round_png(), alpha="BLEND")}


# ── 形の小道具（s・d・y で考える） ──
class Space:
    def __init__(self, frame, ground):
        self.f, self.ground = frame, ground
        self.t = np.array([frame.t[0], 0.0, frame.t[1]])
        self.n = np.array([frame.n[0], 0.0, frame.n[1]])

    def p(self, s, d, y):
        x, z = self.f.w(s, d)
        return [float(x), float(y), float(z)]

    def g(self, s, d):
        return float(self.ground.surface(*self.f.w(s, d)))

    def box(self, B, mat, s, d, y, sides="all"):
        """s・d・y の範囲の箱"""
        B.box(mat, self.p(sum(s) / 2, sum(d) / 2, sum(y) / 2), (s[1] - s[0], y[1] - y[0], d[1] - d[0]), self.f.t, sides)

    def cap(self, B, mat, poly, s, out):
        """断面（d・y の多角形）を、長さ方向の位置 s に立てる。out＝+1 なら南東向き"""
        for pg in getattr(poly, "geoms", [poly]):
            if pg.geom_type != "Polygon" or pg.area < 1e-4:
                continue
            for t in shapely.constrained_delaunay_triangles(shapely.orient_polygons(pg)).geoms:
                B.add(mat, [[self.p(s, d, y) for d, y in list(t.exterior.coords)[:3]]], self.t * out)

    def run(self, B, mat, line, s0, s1, want):
        """断面の折れ線を s0〜s1 に引きのばした面。want(d の差, y の差) → 面の向き (d, y)"""
        for (d0, y0), (d1, y1) in zip(line[:-1], line[1:]):
            a, b = want(d1 - d0, y1 - y0)
            B.quad(mat, self.p(s0, d0, y0), self.p(s1, d0, y0), self.p(s1, d1, y1), self.p(s0, d1, y1), self.n * a + np.array([0.0, b, 0.0]))


def under_y(d):
    q = np.array(UNDER[::-1])
    return float(np.interp(d, q[:, 0], q[:, 1]))


def roof_y(d):
    return float(np.interp(d, [ROOF_TIP[0], PEAK[0]], [ROOF_TIP[1], PEAK[1]]))


# ── 上の建物 ──
def hull(B, S):
    down = lambda dd, dy: (abs(dy) + 1e-6, -abs(dd))          # 底：下と広場の側を向く
    S.run(B, "soffit_dark", UNDER, S0, S1, lambda dd, dy: (-dy, dd) if dd < 0 else (0, -1))
    S.run(B, "box_roof", [PEAK, ROOF_TIP], S0, S1, lambda dd, dy: (0, 1))
    S.run(B, "panel", [UNDER[0], PEAK], S0, S1, lambda dd, dy: (1, 0))
    S.run(B, "soffit", [(ROOF_TIP[0], ROOF_TIP[1] - 0.25), (GLASS_D, GLASS_Y[1])], S0, S1, lambda dd, dy: (0, -1))     # 屋根の前の張り出しの裏
    S.run(B, "frame", [ROOF_TIP, (ROOF_TIP[0], ROOF_TIP[1] - 0.25)], S0, S1, lambda dd, dy: (-1, 0))
    S.run(B, "panel", [UNDER[-1], (GLASS_D, GLASS_Y[0])], S0, S1, lambda dd, dy: (-0.2, 1))                           # 下の先の上面
    S.run(B, "glass", [(GLASS_D, GLASS_Y[0]), (GLASS_D, GLASS_Y[1])], S0, S1, lambda dd, dy: (-1, 0))
    # 前のガラスの桟・床の帯・手すりの帯、屋根の裏の横の筋
    for y0, y1, mat, o in ((GLASS_Y[0], GLASS_Y[0] + 0.25, "frame", 0.12), (GLASS_Y[0] + 0.25, GLASS_Y[0] + 1.2, "teal", 0.06),
                           (FLOOR2 - 0.2, FLOOR2 + 0.2, "frame", 0.12)):
        S.box(B, mat, (S0, S1), (GLASS_D - o, GLASS_D + 0.1), (y0, y1))
    for s in np.arange(S0 + 2.4, S1 - 0.5, 2.4):
        S.box(B, "mullion", (s - 0.05, s + 0.05), (GLASS_D - 0.08, GLASS_D + 0.02), GLASS_Y)
    for s in np.arange(S0 + 1.2, S1, 3.6):
        a, b = S.f.w(s, ROOF_TIP[0] + 0.3), S.f.w(s, GLASS_D)
        beam(B, "rib", a, b, 0.2, (ROOF_TIP[1] - 0.45, GLASS_Y[1] - 0.2), (ROOF_TIP[1] - 0.2, GLASS_Y[1] + 0.05))
    # 両端の壁：金属の板、D 字のガラス、換気口、縦の継ぎ目
    wall = Polygon([PEAK, *UNDER, (GLASS_D, GLASS_Y[0]), (GLASS_D, GLASS_Y[1]), (ROOF_TIP[0], ROOF_TIP[1] - 0.25), ROOF_TIP])
    curve = LineString(WINDOW)
    window = Polygon(WINDOW)
    rim = curve.buffer(0.07).intersection(wall)
    louvers = [box(d[0], y[0], d[1], y[1]) for d, y in LOUVERS]
    seams = [box(d - 0.025, 40, d + 0.025, 70).intersection(wall).difference(window) for d in np.arange(9.5, 30, 2.1)]
    for s, out in ((S0, -1), (S1, 1)):
        S.cap(B, "panel", wall.difference(window), s, out)
        S.cap(B, "glass", window, s, out)
        S.cap(B, "dark", rim, s + out * 0.03, out)
        for lv in louvers:
            S.cap(B, "dark", lv, s + out * 0.03, out)
        for sm in seams:
            S.cap(B, "seam", sm, s + out * 0.015, out)
        for d in (9.8, 12.2, 14.6, 17.0):      # 窓の桟
            S.cap(B, "mullion", box(d - 0.04, 40, d + 0.04, 70).intersection(window), s + out * 0.02, out)
        S.cap(B, "mullion", box(0, FLOOR2 - 0.15, 40, FLOOR2 + 0.15).intersection(window), s + out * 0.025, out)
    # 底の板の継ぎ目（長さ方向の1本と、区切り）・階段の上の暗い開口
    off = lambda d: under_y(d) - 0.03
    side = lambda dd, dy: (0.6, -0.8)
    S.run(B, "seam", [(28.35, off(28.35)), (28.25, off(28.25))], S0, S1, side)
    for s in np.linspace(S0, S1, 12)[1:-1]:
        S.run(B, "seam", [(d, y - 0.03) for d, y in UNDER[::3]], s - 0.03, s + 0.03, down)
    for a, b in STAIRS:
        m = (a + b) / 2
        S.run(B, "dark", [(27.6, off(27.6)), (25.9, off(25.9)), (25.4, off(25.4))], m - 1.2, m + 1.2, down)
    # 屋根の上の2本組の柱と引っ張り棒
    for s in MASTS:
        for e in (-1.6, 1.6):
            foot, top = S.p(s + e, 23.0, roof_y(23.0) - 0.1), S.p(s + e, 23.0, 60.4)
            tube(B, "seam", foot, top, 0.3, seg=8, cap=True)
            tube(B, "seam", S.p(s + e, 23.0, 60.0), S.p(s + e, 23.0, 60.35), 0.5, seg=8, cap=True)
            ends = [(s + e * 4.2, 23.0), (s + e, 12.0)]
            for s1, d1 in ends:
                tube(B, "seam", S.p(s + e, 23.0, 60.2), S.p(np.clip(s1, S0 + 0.3, S1 - 0.3), d1, roof_y(d1)), 0.06, seg=4)


# ── 塔・階段・下の建物 ──
def towers(B, S):
    for a, b in TOWERS:
        base = min(S.g(a, TOWER_D[1]), S.g(b, TOWER_D[1])) - 0.5
        S.box(B, "tower", (a, b), TOWER_D, (base, TOWER_TOP), "nobottom")
        for y in np.arange(base + 1.6, TOWER_TOP - 0.3, 1.2):        # 板の横の継ぎ目
            S.run(B, "seam", [(TOWER_D[1] + 0.015, y), (TOWER_D[1] + 0.015, y + 0.04)], a, b, lambda dd, dy: (1, 0))
            for s, o in ((a - 0.015, -1), (b + 0.015, 1)):
                S.cap(B, "seam", box(TOWER_D[0], y, TOWER_D[1], y + 0.04), s, o)


def stair_tower(B, S, a, b, out_d, in_d, levels, ground, every=0.6):
    """鉄骨の外階段（s の範囲 a〜b、外と内の踊り場の奥行き、踊り場の高さ、足もとの高さ）。外の踊り場（d の大きい側）から、内の踊り場へ1階ぶん下りる階段を重ねる。内と外は同じ高さの通路でつながる"""
    rail = dict(height=1.1, every=every, rails=(0.12, 1.1), post=0.035)
    w = lambda s, d: S.f.w(s, d)
    lane = (a + 0.1, a + 1.5)                                      # 階段
    path = (a + 1.7, a + 2.9)                                      # 内と外をつなぐ通路
    for k, y in enumerate(levels):
        top = k == len(levels) - 1
        S.box(B, "stair", (a, b), out_d, (y - 0.28, y))
        for p, q in (((a, out_d[1]), (b, out_d[1])), ((b, out_d[0]), (b, out_d[1])), ((a, out_d[0]), (a, out_d[1])),
                     ((path[1], out_d[0]), (b, out_d[0]))):
            B.railing("stair", w(*p), w(*q), y, y, **rail)
        if not top:
            S.box(B, "stair", (a, path[1]), in_d, (y - 0.25, y))
            S.box(B, "stair", path, (in_d[1], out_d[0]), (y - 0.2, y))
            B.railing("stair", w(a, in_d[0]), w(a, in_d[1]), y, y, **rail)
            B.railing("stair", w(path[1], in_d[0]), w(path[1], out_d[0]), y, y, **rail)
        low = levels[k - 1] if k else ground
        n = max(4, int(round((y - low) / 0.23)))
        for j in range(n):                                        # 段
            f0 = (j + 0.5) / n
            d = out_d[0] + (in_d[1] - out_d[0]) * f0
            h = y + (low - y) * (j + 1) / n
            S.box(B, "stair", lane, (d - 0.17, d + 0.17), (h - 0.05, h))
        for s in lane:
            p, q = w(s, out_d[0]), w(s, in_d[1])
            beam(B, "stair", p, q, 0.07, (y - 0.32, low - 0.32), (y - 0.02, low - 0.02))
            B.railing("stair", p, q, y, low, **rail)
    for s in (a, path[1] + 0.1, b):
        for d in (out_d[0], out_d[1] - 0.1):
            if s == path[1] + 0.1 and d != out_d[0]:
                continue
            S.box(B, "stair", (s - 0.11, s + 0.11), (d - 0.11, d + 0.11), (S.g(s, d) - 0.3, levels[-1] - 0.05), "nobottom")


def stairs(B, S):
    for a, b in STAIRS:
        stair_tower(B, S, a, b, OUT_D, IN_D, LEVELS, S.g((a + b) / 2, IN_D[0]) + 0.15)
        # 階段の奥：白い縦の箱（エレベーター）と、丸いコンクリートの柱
        if b + 3 < S1:
            S.box(B, "white_panel", (b + 0.3, b + 2.6), (24.0, 26.6), (S.g(b, 25) - 0.5, under_y(24.0) - 0.05), "nobottom")
        for s in (a - 1.1, b + 4.2):
            if S0 + 0.8 < s < S1 - 0.8:
                tube(B, "body", S.p(s, 26.6, S.g(s, 26.6) - 0.5), S.p(s, 26.6, under_y(26.6) + 0.3), 0.6, seg=12)


def body(B_box, B, S, concourse):
    """下の建物：後ろはコンクリートの2階（暗い開口）、前は段々のテラス。上の建物との間は暗い壁と柱"""
    a, b = S0 + 0.3, S1 - 0.3
    d0, d1, d2, d3 = BODY
    low = min(S.g(s, d) for s in np.linspace(a, b, 9) for d in (d0, d3)) - 1.0
    n = 8                                                             # テラスの段
    terrace = [(d0, low), (d0, concourse), (d1, concourse)]
    for k in range(n):
        y = concourse + (BODY_TOP - concourse) * (k + 1) / n
        terrace += [(d1 + (d2 - d1) * k / n, y), (d1 + (d2 - d1) * (k + 1) / n, y)]
    S.run(B, "body", terrace, a, b, lambda dd, dy: (-abs(dy), abs(dd)))
    S.run(B, "body", [(d2, BODY_TOP), (d3, BODY_TOP), (d3, low)], a, b, lambda dd, dy: (abs(dy), abs(dd)))
    section = Polygon([*terrace, (d3, BODY_TOP), (d3, low)])
    rows = [(42.95, 45.3), (40.75, 42.35)]                            # 2階・1階の開口の高さ
    for s, o in ((a, -1), (b, 1)):
        S.cap(B, "body", section, s, o)
        S.cap(B, "dark", box(d2 + 0.7, rows[0][0], d3 - 0.7, rows[0][1]), s + o * 0.03, o)
        S.cap(B, "dark", box(d2 + 0.7, rows[1][0], d3 - 0.7, rows[1][1]), s + o * 0.03, o)
        # テラスの横の手すり
        B.railing("steel", S.f.w(s - o * 0.1, d1), S.f.w(s - o * 0.1, d2), concourse, BODY_TOP, height=1.1, every=1.2)
        B.railing("stair", S.f.w(s - o * 0.1, d2), S.f.w(s - o * 0.1, d3 - 0.1), BODY_TOP, BODY_TOP, height=1.1, every=0.6, rails=(0.12, 1.1), post=0.035)
        S.box(B, "white_panel", sorted((s - o * 1.0, s - o * 3.4)), (22.6, 24.9), (BODY_TOP, BODY_TOP + 2.2), "nobottom")      # 空調の箱
    bays = 12
    L = (b - a) / bays
    for k in range(bays):
        for y0, y1 in rows:
            S.run(B, "dark", [(d3 + 0.03, y0), (d3 + 0.03, y1)], a + L * k + 0.55, a + L * (k + 1) - 0.55, lambda dd, dy: (1, 0))
    S.box(B, "body", (a, b), (d3, d3 + 0.12), (42.45, 42.75))         # 階の境の帯
    B.railing("stair", S.f.w(a, d3 - 0.1), S.f.w(b, d3 - 0.1), BODY_TOP, BODY_TOP, height=1.1, every=0.8, rails=(0.12, 1.1), post=0.035)
    # 上の建物との間：奥の暗い壁と、その前の梁
    S.box(B, "dark", (S0 + 5, S1 - 5), (21.0, 22.2), (BODY_TOP, under_y(21.0)), "nobottom")
    S.box(B, "body", (S0 + 5, S1 - 5), (22.2, 22.5), (48.3, 48.8))
    # 前の柱と、緑の看板の梁（名前は架空）
    cols = np.arange(S0 + 3, S1 - 1, 9.0)
    for s in cols:
        tube(B, "hull", S.p(s, 12.0, concourse - 0.2), S.p(s, 12.0, under_y(12.0) + 0.1), 0.65, seg=10)
    y = under_y(12.0)
    S.box(B_box, "hull", (cols[0] - 0.7, cols[-1] + 0.7), (11.3, 12.0), (y - 1.1, y))
    for s0, s1 in zip(cols, cols[1:]):
        B_box.textured_quad("signs", S.p(s0 + 0.9, 11.27, y - 1.0), S.p(s1 - 0.9, 11.27, y - 1.0), S.p(s1 - 0.9, 11.27, y - 0.15),
                            S.p(s0 + 0.9, 11.27, y - 0.15), signs.cell_uv(11), -S.n)
    B.railing("steel", S.f.w(a, d0 - 0.1), S.f.w(b, d0 - 0.1), concourse, concourse)


def annexes(B, S):
    """1階の丸いガラスの玄関と、塔の足もとの白い箱"""
    (s, d), r, h = LOBBY
    g = min(S.g(s, d + r), S.g(s, d)) - 0.3
    y = S.g(s, d) + h
    c = S.f.w(s, d)
    B.prism("lobby_glass", "white_panel", Point(*c).buffer(r, quad_segs=8), g, y)
    B.prism("white_panel", "white_panel", Point(*c).buffer(r + 0.12, quad_segs=8), y - 0.02, y + 0.22)
    for k in range(16):
        e = np.array([np.cos(np.pi * k / 8), np.sin(np.pi * k / 8)]) * (r + 0.02)
        B.box("white_panel", [c[0] + e[0], (g + y) / 2, c[1] + e[1]], (0.07, y - g, 0.07), (1, 0), "nobottom")
    sr, dr, h = ANNEX
    S.box(B, "white_panel", sr, dr, (min(S.g(p, q) for p in sr for q in dr) - 0.5, S.g(sr[0], dr[0]) + h), "nobottom")


# ── パドックトンネルの入口 ──
def tunnel(B, S):
    """前へ傾いた口のコンクリートの門（側面は前が高く後ろが低い台形）、黒い帯の札、左に扉、右にトンネルの口、屋根の上に黒い円柱"""
    a, b = TUNNEL_S
    db, df, dt = TUNNEL_D                                             # 後ろ・前の下・前の上
    g = S.g((a + b) / 2, df) + 0.15
    low = g - 0.6
    top_f, top_b = g + TUNNEL_H[1], max(g + TUNNEL_H[0], max(S.g(a, db), S.g(b, db)) + 1.2)
    th = 0.45                                                         # 壁と屋根の厚み
    side = Polygon([(db, low), (db, top_b), (dt, top_f), (df - (dt - df) * 0.6 / TUNNEL_H[1], low)])
    ytop = lambda d: top_b + (top_f - top_b) * (d - db) / (dt - db)
    dfront = lambda y: df + (dt - df) * (y - g) / TUNNEL_H[1]
    up = lambda dd, dy: (0, 1)
    S.run(B, "body", [(db, top_b), (dt, top_f)], a, b, up)
    S.run(B, "body", [(db, low), (db, top_b)], a, b, lambda dd, dy: (-1, 0))
    for s, o in ((a, -1), (b, 1)):
        S.cap(B, "body", side, s, o)
        # 口の縁の小口と、内側の壁
        B.quad("body", S.p(s, dfront(low), low), S.p(s - o * th, dfront(low), low), S.p(s - o * th, dt, top_f), S.p(s, dt, top_f), S.n)
        S.cap(B, "body", Polygon([(df - 3.0, low), (df - 3.0, ytop(df - 3.0) - th), (dfront(top_f - th), top_f - th), (dfront(low), low)]), s - o * th, -o)
    B.quad("body", S.p(a, dfront(top_f - th), top_f - th), S.p(b, dfront(top_f - th), top_f - th), S.p(b, dt, top_f), S.p(a, dt, top_f), S.n)
    S.run(B, "body", [(dfront(top_f - th), top_f - th), (df - 3.0, ytop(df - 3.0) - th)], a + th, b - th, lambda dd, dy: (0, -1))
    # 奥まった面：上に黒い帯の札、左（南東の側）に壁と扉、右にトンネルの口
    d = df - 1.3
    ia, ib = a + th, b - th
    y_head = (g + 2.65, g + 3.6)
    S.run(B, "body", [(d, y_head[1]), (d, ytop(d) - th)], ia, ib, lambda dd, dy: (1, 0))
    B.textured_quad("tunnel_header", S.p(ib, d + 0.05, y_head[0]), S.p(ia, d + 0.05, y_head[0]), S.p(ia, d + 0.05, y_head[1]),
                    S.p(ib, d + 0.05, y_head[1]), (0, 0, 1, 1), S.n)
    S.box(B, "black", (ia, ib), (d - 0.4, d), y_head)
    mid = ia + (ib - ia) * 0.5                                        # 口は右半分（s の小さい側）
    face = lambda mat, s0, s1, y0, y1, dd=d: S.run(B, mat, [(dd, y0), (dd, y1)], s0, s1, lambda p, q: (1, 0))
    face("body", mid, ib, low, y_head[0])
    face("body", ia, ia + 0.5, low, y_head[0])
    face("stair", ib - 2.35, ib - 1.35, g, g + 2.0, d + 0.03)         # 扉
    face("white_panel", ib - 2.35, ib - 1.35, g + 2.0, y_head[0], d + 0.03)
    # 口の中：暗い奥・横の壁・天井の灯
    S.box(B, "black", (ia + 0.5, mid), (db + 0.5, db + 0.7), (low, y_head[0]))
    for s, o in ((ia + 0.5, 1), (mid, -1)):
        S.cap(B, "body", box(db + 0.6, low, d, y_head[0]), s, o)
    S.run(B, "body", [(db + 0.6, y_head[0]), (d, y_head[0])], ia + 0.5, mid, lambda dd, dy: (0, -1))
    S.run(B, "body", [(db + 0.6, g + 0.03), (d + 0.1, g + 0.03)], ia, mid, up)
    for k in (0.33, 0.66):
        s = ia + 0.5 + (mid - ia - 0.5) * k
        S.box(B, "white_panel", (s - 0.08, s + 0.08), (d - 4.0, d - 2.6), (y_head[0] - 0.08, y_head[0] - 0.02))
    # 北西の側の壁の丸い札
    r, c = 1.05, (df - 1.9, g + 2.35)
    B.textured_quad("tunnel_round", S.p(a - 0.04, c[0] - r, c[1] - r), S.p(a - 0.04, c[0] + r, c[1] - r), S.p(a - 0.04, c[0] + r, c[1] + r),
                    S.p(a - 0.04, c[0] - r, c[1] + r), (0, 0, 1, 1), -S.t)
    # 屋根の上の黒い円柱（上は丸い）。字は4方向に1周
    (s, dc), r, h = TUBE
    y0 = ytop(dc) - 0.15
    y1 = ytop(dc) + h - r * 0.6
    ctr = np.array(S.f.w(s, dc))
    base = np.arctan2(S.f.n[1], S.f.n[0])                             # 字の1つは広場の正面を向く
    seg = 32
    at = lambda k, rr, y: [ctr[0] + np.cos(base - np.pi / 4 + 2 * np.pi * k / seg) * rr, y, ctr[1] + np.sin(base - np.pi / 4 + 2 * np.pi * k / seg) * rr]
    for k in range(seg):
        m = base - np.pi / 4 + 2 * np.pi * (k + 0.5) / seg
        out = np.array([np.cos(m), 0.0, np.sin(m)])
        j = 7 - k % 8                                                  # 外から見て左 → 右が画像の左 → 右
        B.textured_quad("tunnel_tube", at(k, r, y0), at(k + 1, r, y0), at(k + 1, r, y1), at(k, r, y1), (j / 8, 0.0, (j + 1) / 8, 1.0), out)
        for q in range(5):                                            # 丸い頭
            e0, e1 = np.pi / 2 * q / 5, np.pi / 2 * (q + 1) / 5
            ring = lambda kk, e: at(kk, r * np.cos(e), y1 + r * 0.6 * np.sin(e))
            B.quad("black", ring(k, e0), ring(k + 1, e0), ring(k + 1, e1), ring(k, e1), out + np.array([0.0, np.tan(min(e1, 1.4)), 0.0]))
    for s1 in (a + 0.3, b - 0.3):                                     # 張り綱
        for d1 in (db + 1.0, dt - 0.5):
            tube(B, "steel", S.p(s, dc, y1 - 0.8), S.p(s1, d1, ytop(d1)), 0.012, seg=3)


def build_vip(B_box, B_base, frame, ground, concourse):
    S = Space(frame, ground)
    hull(B_box, S)
    towers(B_base, S)
    stairs(B_base, S)
    body(B_box, B_base, S, concourse)
    annexes(B_base, S)
    tunnel(B_base, S)
