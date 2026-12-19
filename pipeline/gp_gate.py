"""GPスクエアの入口のゲート（GPエントランス）と、東どなりの2階建ての建物の形。model_gp_square.py から使う。

参考写真4枚（かずま、2026-12-19）と航空写真・OSM から：
  屋根 …… 平面で弓なり（外＝北の側がへこむ）の、長さ約30m・奥行き約9m の屋根（OSM の 466560669 だけ。東の 466560667 は別の建物）。
        まん中の太い桁から、先の細い腕（梁）が前後の端へ上がっていく。桁を、前後2本組の丸い柱5組で支える
  看板 …… 屋根の上の2本の横棒の枠に、コースの形と「SUZUKA CIRCUIT」の切り文字（濃紺）。屋根の弓なりに沿って曲がる。
        字は外（北）から読める向き。広場の側からは裏返しに見える（実物どおり）
  旗の柱 6本、前の端の下の赤い札「GPエントランス／GP Entrance」
寸法の出どころ：OSM の輪郭に合うように写真1のカメラの位置・向き・画角を逆算し（誤差 約1ピクセル）、その視線から高さと位置を出した。
コースの形と文字の形は、写真3の画素から写した。屋根の後ろ半分（写真に写らない）は前半分と対称とした推定。
"""
import numpy as np
from shapely.geometry import LineString, Polygon, box
from shapely.ops import unary_union
import shapely
import shapely.affinity

# 屋根の前の端（北・外の側）と後ろの端（南・広場の側）。西 → 東
NORTH = LineString([(714.4, -189.4), (717.56, -187.7), (721.14, -185.98), (724.34, -184.7), (728.93, -183.53), (731.71, -183.21),
                    (735.54, -182.9), (739.3, -183.3)])
SOUTH = LineString([(710.14, -181.47), (711.67, -180.54), (713.63, -179.49), (716.51, -177.99), (720.4, -176.5), (724.02, -175.64),
                    (727.97, -174.89), (732.35, -174.04), (735.44, -173.83), (737.89, -173.94), (739.06, -174.0)])
# 高さ（柱の足もとから、m）
EDGE_TOP, EDGE_BOTTOM = 5.64, 5.42         # 前後の端の薄い鼻板
MID_TOP, MID_UNDER = 5.36, 5.14            # まん中（桁の上）の屋根の板の上と下
GIRDER_BOTTOM = 4.57
MID = 0.51                                  # 桁と柱の列の位置（0＝前の端、1＝後ろの端）
POSTS = [0.988 - 0.242 * k for k in range(5)]             # 柱（0＝西の端、1＝東の端）
RIBS = [0.998] + [0.988 - 0.0605 * k for k in range(17)] + [0.004]   # 腕：柱の間を4つに割る
# 看板：写真3の画素の座標をそのまま使う（x は左の端 361 から、1画素 SIGN_PX m）
SIGN_W = 0.45                               # 看板の枠の位置（前の端からの割合）
SIGN_FROM = 0.771                           # 枠の左の端（屋根の東西の割合）
SIGN_PX = 0.01724
SIGN_LEFT, SIGN_RIGHT = 361, 1225
BAR_LOW, BAR_HIGH = 7.18, 7.64
SUPPORTS = [375, 480, 585, 690, 792, 896, 999, 1102, 1212]           # 枠の脚（2・5・8番めの足もとに灰色の箱）
LETTERS = [("S", 641), ("U", 689), ("Z", 737), ("U", 785), ("K", 832), ("A", 880.5),
           ("C", 950), ("I", 1000.5), ("R", 1016), ("C", 1065), ("U", 1114.5), ("I", 1166), ("T", 1182)]
LETTER_H = 27.3
# コースの形の中心の線（写真3の画素、角と丸みの半径）。8の字に1度交わる
TRACK = [(370.2, 203.2, 7.8), (427.0, 234.5, 7.9), (439.3, 222.8, 8.5), (479.7, 244.8, 8.4), (494.0, 225.4, 8.9), (585.5, 274.1, 8.1),
         (599.5, 254.7, 6.8), (494.4, 198.6, 8.4), (442.9, 261.4, 8.8), (361.9, 217.0, 7.7)]
TRACK_W = 6.5                               # 線の太さ（画素）
POLES = [0.900, 0.743, 0.583, 0.422, 0.263, 0.105]
POLE_TOP = 9.35
LABEL = (0.556, 0.443, 4.63, 5.17)          # 赤い札（東の端・西の端・下・上）
# 東どなりの建物：2階が張り出す。平面は OSM（西の壁はゲートの屋根の端に接する）
HOUSE = [(739.7, -186.2), (745.64, -186.72), (751.52, -188.68), (757.04, -191.25), (761.94, -195.04), (765.37, -197.86), (774.19, -188.31),
         (771.13, -185.86), (766.72, -183.04), (762.67, -180.58), (759.0, -178.87), (754.1, -176.66), (748.58, -175.81), (743.19, -174.83),
         (740.3, -173.6)]
HOUSE_UNDER, HOUSE_SILL, HOUSE_HEAD, HOUSE_SOFFIT, HOUSE_TOP = 3.1, 4.0, 6.2, 7.3, 8.9

COLORS = {
    "fascia": ("#d3d7d9", 0.2, 0.5),        # 鼻板
    "gate_steel": ("#aeb4b8", 0.3, 0.5),    # 柱・桁・腕
    "soffit": ("#767c80", 0.2, 0.7),        # 屋根の裏の折板
    "purlin": ("#5b6165", 0.2, 0.7),
    "letter": ("#17202f", 0.1, 0.5),        # 切り文字・コースの形（濃紺）
    "gate_red": ("#b3191f", 0.0, 0.6),
    "panel": ("#a4aaad", 0.2, 0.6),         # 東の建物の外壁
    "panel_dark": ("#343a40", 0.2, 0.6),
}


# ── 屋根の上の座標 ──
class Roof:
    """(f, w) → 平面の点。f＝西の端 0 〜 東の端 1、w＝前（北）の端 0 〜 後ろ（南）の端 1"""
    N = 80

    def __init__(self, ground):
        cut = lambda line: np.array([line.interpolate(k / self.N, normalized=True).coords[0] for k in range(self.N + 1)])
        self.n, self.s = cut(NORTH), cut(SOUTH)
        m = self.n * (1 - SIGN_W) + self.s * SIGN_W
        self.sign_len = float(np.hypot(*np.diff(m, axis=0).T).sum())
        self.base = float(np.mean([ground.surface(*self.at(f, MID)) for f in POSTS]))

    def at(self, f, w):
        t = np.clip(f, 0, 1) * self.N
        k = min(int(t), self.N - 1)
        n = self.n[k] + (self.n[k + 1] - self.n[k]) * (t - k)
        s = self.s[k] + (self.s[k + 1] - self.s[k]) * (t - k)
        return n * (1 - w) + s * w

    def front(self, f):
        """前（外＝北）への向き"""
        a, b = self.at(max(0, f - 0.02), SIGN_W), self.at(min(1, f + 0.02), SIGN_W)
        t = (b - a) / np.linalg.norm(b - a)
        v = np.array([t[1], -t[0]])
        return v if v @ (self.at(f, 0) - self.at(f, 1)) > 0 else -v

    def y(self, h):
        return self.base + h

    def top(self, w):
        d = abs(w - MID) / (MID if w < MID else 1 - MID)
        return MID_TOP + (EDGE_TOP - MID_TOP) * d

    def under(self, w):
        return self.top(w) - (EDGE_TOP - EDGE_BOTTOM)

    def p3(self, f, w, h):
        x, z = self.at(f, w)
        return [x, self.y(h), z]

    def sign(self, px, h, out=0.0):
        """看板の面の点：px＝写真3の横の画素、h＝高さ、out＝前への出"""
        f = SIGN_FROM - (px - SIGN_LEFT) * SIGN_PX / self.sign_len
        x, z = self.at(f, SIGN_W) + self.front(f) * out
        return np.array([x, self.y(h), z])


# ── 小道具 ──
def fillet(pts, radii, closed=True, n=5):
    """折れ線の角を円弧で丸める"""
    P = np.asarray(pts, dtype=np.float64)
    m = len(P)
    out = []
    for k in range(m):
        if not closed and k in (0, m - 1):
            out.append(P[k])
            continue
        b = P[k]
        u, v = P[k - 1] - b, P[(k + 1) % m] - b
        lu, lv = np.hypot(*u), np.hypot(*v)
        u, v = u / lu, v / lv
        half = np.arccos(np.clip(u @ v, -1, 1)) / 2
        t = min(radii[k] / np.tan(half), lu / 2, lv / 2)
        c = b + (u + v) / np.hypot(*(u + v)) * t / np.cos(half)
        s, e = b + u * t - c, b + v * t - c
        a0 = np.arctan2(s[1], s[0])
        da = (np.arctan2(e[1], e[0]) - a0 + np.pi) % (2 * np.pi) - np.pi
        r = np.hypot(*s)
        out += [c + r * np.array([np.cos(a0 + da * i / n), np.sin(a0 + da * i / n)]) for i in range(n + 1)]
    return np.array(out)


def glyph(ch):
    """SUZUKA CIRCUIT の字体（幅 41・高さ 27.3・線 5.2 の、角の丸い横長の字。写真3の画素）。縦の線は横の線より少し太い"""
    H, t = LETTER_H, 5.2
    hi, lo, sx = H - t / 2, t / 2, 1.13                # 横を縮めた座標で描いてから sx 倍（縦の線だけ太くなる）
    L, R, E = t / 2, 41 / sx - t / 2, 41 / sx
    stroke = lambda pts, r=2.6: LineString(fillet(pts, [r] * len(pts), closed=False, n=4)).buffer(t / 2, cap_style="flat", join_style="mitre")
    mid = H / 2
    if ch == "S":
        g = stroke([(E, hi), (L, hi), (L, mid), (R, mid), (R, lo), (0, lo)])
    elif ch == "U":
        g = stroke([(L, H), (L, lo), (R, lo), (R, H)])
    elif ch == "Z":
        g = stroke([(0, hi), (R, hi), (R, 16.6), (L, 10.7), (L, lo), (E, lo)], 1.4)
    elif ch == "K":
        arms = [stroke([(L, mid), (13.5, mid), (44, mid + s * 23.5)], 0.1) for s in (1, -1)]
        g = unary_union([stroke([(L, 0), (L, H)]), *arms]).intersection(box(0, 0, E, H))
    elif ch == "A":
        g = unary_union([stroke([(L, 0), (L, hi), (R, hi), (R, 0)]), stroke([(10.2, 11.2), (R, 11.2)])])
    elif ch == "C":
        g = stroke([(E, hi), (L, hi), (L, lo), (E, lo)])
    elif ch == "I":
        g = stroke([(L, 0), (L, H)])
    elif ch == "R":
        g = unary_union([stroke([(L, 0), (L, hi), (R, hi), (R, 10.6), (10.2, 10.6)]),
                         Polygon([(23.5, 9.5), (30.5, 9.5), (39.5, 0), (32, 0)])])
        g = unary_union([g, box(0, hi, 5, H)])             # 左上の角は丸めない
    elif ch == "T":
        g = unary_union([box(0, H - t, 43 / sx, H), stroke([(21.8 / sx, 0), (21.8 / sx, hi)])])
    return shapely.affinity.scale(g, sx, 1, origin=(0, 0))


def extrude(B, mat, poly, point, depth):
    """平面の形（shapely。u＝右、v＝上）を、point(u, v, 前への出) の曲面に沿わせて厚みをつける"""
    for pg in getattr(poly, "geoms", [poly]):
        pg = shapely.orient_polygons(pg)
        for t in shapely.constrained_delaunay_triangles(pg).geoms:
            c = np.array(t.exterior.coords)[:3]
            fr = [point(u, v, depth) for u, v in c]
            bk = [point(u, v, 0.0) for u, v in c]
            B.add(mat, [fr], fr[0] - bk[0])
            B.add(mat, [bk], bk[0] - fr[0])
        for ring in [pg.exterior, *pg.interiors]:
            pts = np.array(ring.coords)
            for (u0, v0), (u1, v1) in zip(pts[:-1], pts[1:]):
                if np.hypot(u1 - u0, v1 - v0) < 1e-6:
                    continue
                a, b = point(u0, v0, 0.0), point(u1, v1, 0.0)
                eps = 0.01 / np.hypot(u1 - u0, v1 - v0)          # 外は進む向きの右
                want = point(u0 + (v1 - v0) * eps, v0 - (u1 - u0) * eps, 0.0) - a
                B.quad(mat, a, b, point(u1, v1, depth), point(u0, v0, depth), want)


def tube(B, mat, a, b, r, seg=10, cap=False):
    """丸い棒（3次元の点 a → b）"""
    a, b = np.asarray(a, dtype=np.float64), np.asarray(b, dtype=np.float64)
    d = (b - a) / np.linalg.norm(b - a)
    u = np.cross(d, [1.0, 0.0, 0.0] if abs(d[0]) < 0.7 else [0.0, 0.0, 1.0])
    u /= np.linalg.norm(u)
    v = np.cross(d, u)
    ring = [u * np.cos(2 * np.pi * k / seg) + v * np.sin(2 * np.pi * k / seg) for k in range(seg + 1)]
    for p, q in zip(ring[:-1], ring[1:]):
        B.quad(mat, a + p * r, a + q * r, b + q * r, b + p * r, p + q)
        if cap:
            B.add(mat, [[b, b + p * r, b + q * r]], d)


def beam(B, mat, a, b, width, y_low, y_high):
    """平面の点 a → b の梁。y_low・y_high は両端の (下, 上) の高さ"""
    a, b = np.asarray(a), np.asarray(b)
    d = (b - a) / np.linalg.norm(b - a)
    s = np.array([-d[1], d[0]]) * width / 2
    B.hexa(mat, *[[[p[0] + s[0] * k, y, p[1] + s[1] * k] for p, k, y in ((a, -1, y0), (a, 1, y0), (b, 1, y1), (b, -1, y1))]
                  for y0, y1 in (y_low, y_high)])


# ── ゲート ──
def roof(B, R):
    fs = np.linspace(0, 1, 25)
    for f0, f1 in zip(fs[:-1], fs[1:]):
        for w0, w1 in ((0, MID), (MID, 1)):
            for mat, h, up in (("roof_top", R.top, 1), ("soffit", R.under, -1)):
                B.quad(mat, R.p3(f0, w0, h(w0)), R.p3(f1, w0, h(w0)), R.p3(f1, w1, h(w1)), R.p3(f0, w1, h(w1)), [0, up, 0])
        fr = R.front((f0 + f1) / 2)
        for w, s in ((0, 1), (1, -1)):
            B.quad("fascia", R.p3(f0, w, EDGE_BOTTOM), R.p3(f1, w, EDGE_BOTTOM), R.p3(f1, w, EDGE_TOP), R.p3(f0, w, EDGE_TOP), [fr[0] * s, 0, fr[1] * s])
        # 前後の端の近くの横梁と、折板の筋
        for w in (0.13, 0.87):
            beam(B, "gate_steel", R.at(f0, w), R.at(f1, w), 0.12, (R.y(R.under(w) - 0.16),) * 2, (R.y(R.under(w)),) * 2)
        for w in (0.06, 0.22, 0.31, 0.40, 0.62, 0.74, 0.94):
            beam(B, "purlin", R.at(f0, w), R.at(f1, w), 0.1, (R.y(R.under(w) - 0.06),) * 2, (R.y(R.under(w)),) * 2)
        # まん中の太い桁
        beam(B, "gate_steel", R.at(f0, MID), R.at(f1, MID), 0.36, (R.y(GIRDER_BOTTOM),) * 2, (R.y(MID_UNDER),) * 2)
    for f, s in ((0, -1), (1, 1)):                 # 東西の小口
        e = R.at(1, MID) - R.at(0.97, MID) if f else R.at(0.03, MID) - R.at(0, MID)
        for w0, w1 in ((0, MID), (MID, 1)):
            B.quad("fascia", R.p3(f, w0, R.under(w0)), R.p3(f, w1, R.under(w1)), R.p3(f, w1, R.top(w1)), R.p3(f, w0, R.top(w0)), [e[0] * s, 0, e[1] * s])
    for f in RIBS:                                 # 桁から前後の端へ、先が細くなりながら上がる腕
        for w in (0.012, 0.988):
            beam(B, "gate_steel", R.at(f, MID), R.at(f, w), 0.17, (R.y(GIRDER_BOTTOM + 0.04), R.y(EDGE_BOTTOM - 0.1)),
                 (R.y(MID_UNDER), R.y(R.under(w))))


def posts(B, R, ground):
    for k, f in enumerate(POSTS):
        fr = R.front(f)
        a = R.at(f, MID)
        b = a - fr * 1.05                          # 後ろの細い柱
        for p, r in ((a, 0.2), (b, 0.15)):
            g = float(ground.surface(*p)) - 0.2
            tube(B, "gate_steel", [p[0], g, p[1]], [p[0], R.y(GIRDER_BOTTOM + 0.02), p[1]], r, seg=14)
            tube(B, "gate_steel", [p[0], R.y(2.95), p[1]], [p[0], R.y(3.07), p[1]], r + 0.05, seg=14, cap=True)
        beam(B, "gate_steel", a + fr * 0.2, b - fr * 0.2, 0.3, (R.y(GIRDER_BOTTOM - 0.12),) * 2, (R.y(GIRDER_BOTTOM + 0.03),) * 2)
        t = np.array([-fr[1], fr[0]])
        if k in (1, 3):                            # スピーカーの灰色の箱（2番めと4番めの柱）
            c = a + fr * 0.2
            B.box("sign_frame", [c[0], R.y(3.8), c[1]], (0.62, 0.45, 0.3), t, "all")


def sign(B, R):
    """屋根の上の看板：2本の横棒の枠・A 形の脚・コースの形・SUZUKA CIRCUIT の切り文字"""
    xs = np.linspace(SIGN_LEFT, SIGN_RIGHT, 19)
    for x0, x1 in zip(xs[:-1], xs[1:]):
        for h in (BAR_LOW, BAR_HIGH):
            a, b = R.sign(x0, h), R.sign(x1, h)
            beam(B, "sign_frame", a[[0, 2]], b[[0, 2]], 0.06, (a[1] - 0.03,) * 2, (a[1] + 0.03,) * 2)
    for x in (SIGN_LEFT + 1, SIGN_RIGHT - 1):
        tube(B, "sign_frame", R.sign(x, BAR_LOW), R.sign(x, BAR_HIGH), 0.03, seg=6)
    for k, x in enumerate(SUPPORTS):
        foot = R.top(SIGN_W) - 0.02
        tube(B, "sign_frame", R.sign(x, foot, -0.03), R.sign(x, BAR_HIGH, -0.03), 0.045, seg=6)
        tube(B, "sign_frame", R.sign(x, foot, -0.65), R.sign(x, BAR_LOW, -0.06), 0.035, seg=6)
        if k in (1, 4, 7):                         # 看板を照らす灯の箱
            c = R.sign(x, foot + 0.35, 0.3)
            fr = R.front(SIGN_FROM - (x - SIGN_LEFT) * SIGN_PX / R.sign_len)
            B.box("sign_frame", c, (0.36, 0.7, 0.3), np.array([-fr[1], fr[0]]), "nobottom")
    # 切り文字（枠の前へ 4cm、厚み 8cm）
    for ch, x in LETTERS:
        point = lambda u, v, d, x=x: R.sign(x + u, BAR_LOW + v * (BAR_HIGH - BAR_LOW) / LETTER_H, 0.04 + d)
        extrude(B, "letter", glyph(ch), point, 0.08)
    # コースの形（写真3では枠が右へ少し下がって写るので、その傾きを戻して枠からの高さにする）
    line = fillet([p[:2] for p in TRACK], [p[2] for p in TRACK])
    x, y = line[:, 0], line[:, 1]
    v = (241.0 + (x - 365) * 0.0417 - y) * SIGN_PX           # 下の横棒からの高さ（m）
    u = (x - SIGN_LEFT)
    loop = LineString(np.c_[np.r_[u, u[0]] * SIGN_PX, np.r_[v, v[0]]]).buffer(TRACK_W * SIGN_PX / 2, join_style="round", quad_segs=3)
    extrude(B, "letter", loop.simplify(0.002), lambda a, b, d: R.sign(SIGN_LEFT + a / SIGN_PX, BAR_LOW + b, 0.04 + d), 0.08)


def flags(B, R):
    for f in POLES:
        x, z = R.at(f, 0.53)
        tube(B, "gate_steel", [x, R.y(R.top(0.53) - 0.02), z], [x, R.y(POLE_TOP), z], 0.06, seg=8, cap=True)
        tube(B, "gate_steel", [x, R.y(POLE_TOP), z], [x, R.y(POLE_TOP + 0.05), z], 0.1, seg=8, cap=True)
        # 東へなびく白い旗（裏と表）
        wave = [(0.06, 0.0, 0.0), (0.4, 0.1, -0.05), (0.75, -0.06, -0.12), (1.15, 0.08, -0.22)]
        for (u0, s0, d0), (u1, s1, d1) in zip(wave[:-1], wave[1:]):
            q = [[x + u, R.y(POLE_TOP - 0.1 + d - h), z + s] for u, s, d, h in ((u0, s0, d0, 0.85), (u1, s1, d1, 0.85), (u1, s1, d1, 0), (u0, s0, d0, 0))]
            for s in (1, -1):
                B.quad("flag", *q, [0, 0, s])


def label(B, Bsign, R):
    """前の端の下の赤い札（両はしの丸い板）。字は外の側だけ"""
    fe, fw, y0, y1 = LABEL
    a, b = R.at(fe, 0.06), R.at(fw, 0.06)
    d = b - a
    W, H = float(np.linalg.norm(d)), y1 - y0
    d /= W
    n = R.front((fe + fw) / 2)
    pill = LineString([(H / 2, H / 2), (W - H / 2, H / 2)]).buffer(H / 2, quad_segs=6)

    def point(u, v, out):
        p = a + d * u + n * out
        return np.array([p[0], R.y(y0 + v), p[1]])
    extrude(B, "gate_red", pill, point, 0.08)
    Bsign.textured_quad("gp_label", point(0, 0, 0.09), point(W, 0, 0.09), point(W, H, 0.09), point(0, H, 0.09), (0, 0, 1, 1), [n[0], 0, n[1]])
    for u in (W * 0.25, W * 0.75):                 # 屋根から吊る棒
        tube(B, "gate_steel", point(u, H, 0.04), point(u, R.under(0.06) - y0, 0.04), 0.025, seg=6)


# ── 東どなりの建物 ──
def house(B, Bsign, R, ground):
    """2階が張り出した灰色の建物：1階は奥まった壁、2階は手すりと窓の帯、上に高い外壁。西の壁の端に「？」（案内所）の印"""
    poly = shapely.orient_polygons(Polygon(HOUSE))
    ring = np.array(poly.exterior.coords)[:-1]
    inner = poly.buffer(-1.1, join_style="mitre")
    y = R.y
    low = min(float(ground.surface(*p)) for p in ring) - 0.3
    B.prism("panel_dark", "panel_dark", poly.buffer(-2.6, join_style="mitre"), low, y(HOUSE_UNDER))
    B.prism("glass", "panel", inner, y(HOUSE_SILL), y(HOUSE_HEAD + 0.9))
    B.prism("panel", "roof_top", poly, y(HOUSE_SOFFIT), y(HOUSE_TOP))
    B.prism("panel", "concrete_dark", poly, y(HOUSE_UNDER), y(HOUSE_SILL))
    for h in (HOUSE_UNDER, HOUSE_SOFFIT):          # 張り出しの裏
        for t in shapely.constrained_delaunay_triangles(poly).geoms:
            B.add("panel", [[[x, y(h), z] for x, z in np.array(t.exterior.coords)[:3]]], [0, -1, 0])
    m = len(ring)
    north = np.array([-0.35, -0.94])
    for k in range(m):
        a, b = ring[k], ring[(k + 1) % m]
        d = b - a
        L = float(np.hypot(*d))
        out = np.array([d[1], -d[0]]) / L
        if out @ north > 0.6:                      # 外（北）の面は、窓の帯も濃い灰色の板でふさがる
            p, q = a + out * 0.04, b + out * 0.04
            B.quad("panel_dark", [p[0], y(HOUSE_SILL + 0.2), p[1]], [q[0], y(HOUSE_SILL + 0.2), q[1]],
                   [q[0], y(HOUSE_TOP - 0.25), q[1]], [p[0], y(HOUSE_TOP - 0.25), p[1]], [out[0], 0, out[1]])
        else:
            B.railing("rail", a - out * 0.1, b - out * 0.1, y(HOUSE_SILL), y(HOUSE_SILL), height=1.1, every=2.0, rails=(0.3, 0.57, 0.84, 1.1))
            p = a + d / L * 0.2 - out * 0.2        # 窓の帯の前の柱
            B.box("panel", [p[0], y((HOUSE_SILL + HOUSE_SOFFIT) / 2), p[1]], (0.3, HOUSE_SOFFIT - HOUSE_SILL, 0.3), d / L, "all")
    # 張り出しを受ける柱（外の角の内側）
    for p in np.array(poly.buffer(-0.9, join_style="mitre").exterior.coords)[:-1]:
        tube(B, "gate_steel", [p[0], float(ground.surface(*p)) - 0.2, p[1]], [p[0], y(HOUSE_UNDER), p[1]], 0.16)
    # 西の壁の南の端の「？」
    a, b = np.array(HOUSE[0]), np.array(HOUSE[-1])
    d = (b - a) / np.linalg.norm(b - a)
    n = np.array([-1.0, 0.0])
    q, p = b - d * 0.15 + n * 0.08, b - d * 1.5 + n * 0.08
    Bsign.textured_quad("info", [p[0], y(7.45), p[1]], [q[0], y(7.45), q[1]], [q[0], y(8.7), q[1]], [p[0], y(8.7), p[1]], (0, 0, 1, 1), [n[0], 0, n[1]])


def build_gate(B, Bsign, ground):
    R = Roof(ground)
    roof(B, R)
    posts(B, R, ground)
    sign(B, R)
    flags(B, R)
    label(B, Bsign, R)
    house(B, Bsign, R, ground)
    return R
