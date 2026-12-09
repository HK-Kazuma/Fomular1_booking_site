"""⑬ メインスタンドの屋根と、上のガラスの建物：ホームストレートの写真と航空写真から作って .glb に書き出す。

  python model_main_stand.py   # → web/assets/models/main-grandstand.glb、models.json に登録

席（V1・V2 のスタンド）は予約の仕組み（stands.json）が作るので、ここでは作らない。足すのは席の「上と後ろ」だけ：
  大屋根（V2 の上）… 奥から前（コース側）へ張り出す薄い屋根。前ほど薄く少し高い。上に骨組みのひれ（航空写真の縞）、
                     後ろに柱、最後列の後ろ・屋根の下に窓の帯
  ガラスの建物（OSM の「VIP」、V2 の南東の先、V1 の後ろ）… V1 の上の段の上へ張り出す箱。
                     下は太い柱と、厚い底（前ほど高く反った下面）。その上に2階ぶんのガラス（上ほどコース側へ傾く）。
                     上に前へ大きく張り出した薄い屋根（裏に横の筋）。
                     南東の端は「横向きのU字」：屋根の線は鋭い先まで伸び、下の線は曲線で先へ上がる。
                     前の面はU字の灰色の金属の帯がD字の窓を囲む。柱の前の梁に緑の看板（名前は架空）
  手すり            … V2 の最前列の前と、ガラスの建物の下の通路の前
寸法は写真からの目分量（屋根の高さ・張り出し、ガラスの階の高さなど）。

上から席を選ぶとき、屋根とガラスの建物は席を隠すので、そのスタンドを選んでいるあいだは隠す（models.json の hideWith）。
"""
import json

import numpy as np
import shapely
from shapely.geometry import Point, Polygon, box as sbox

import config as C
import ortho
import signs
from blender_ref import Ground
from glb import Builder, Glb, srgb_to_linear

MODEL_ID = "main-grandstand"
NAME = "メインスタンド"
UPPER, LOWER = "V2", "V1"      # 屋根のかかる上のスタンド、その前の下のスタンド
VIP_NAME = "VIP"               # ガラスの建物（OSM の名前）

# 大屋根（V2 の最後列の上面からの高さ、V2 の最前列からの奥行き）
ROOF_FRONT, ROOF_BACK = -7.0, 23.0     # 前へ7m張り出し、最後列の1.4m後ろまで
ROOF_END_PAD = (1.5, 4.0)              # 北西の端・南東の端をどれだけ延ばすか
UNDER_BACK, UNDER_FRONT = 3.6, 5.7     # 屋根の裏の高さ（後ろ・前）
TOP_BACK, TOP_FRONT = 5.8, 6.2         # 屋根の上面の高さ（後ろ・前）。前ほど薄い
RIB_EVERY = 9.5                        # 骨組みのひれ・後ろの柱の間隔(m)
RIB_HEIGHT = 1.8                       # ひれの高さ（後ろの端で。前に向かって低くなる）

# ガラスの建物（地面からではなく、前の V1 の最後列の高さから。d は V2 の最前列の線からの奥行き）
CONCOURSE = 0.3        # 下の通路（台座の上面）＝V1 の最後列の上面＋これ
PILOTIS = 6.0          # 通路から建物の下面（後ろ）まで
UNDER_RISE = 1.0       # 下面は前ほど高い（前の端で、後ろよりこれだけ上）
HULL = 2.5             # 下面（後ろ）から床まで
FLOOR = 5.0            # ガラスの階の高さ
FLOORS = 2
BOX_ROOF = 1.0
BOX_FRONT, BOX_BACK = -6.0, 20.0   # ガラスの足もとの線（V1 の上の段の上へ張り出す）、後ろの壁
GLASS_LEAN = 1.0       # ガラスの上の端は足もとよりコース側へ
BOX_ROOF_FRONT = -12.0 # 屋根の前の端（ガラスの上から約5m張り出す）
END_LEN = 18.0         # 南東の端の「横U字」の長さ
END_POW = 2.2          # 端の下の線の曲がり方（大きいほど先が鋭い）
U_BAND = 1.6           # U字の金属の帯の幅
COL_EVERY = 9.0        # 柱の間隔
COL_D = (3.0, 16.0)    # 柱の列（前・後ろ）の奥行き
PODIUM_FROM = 2.5      # 台座は、この奥行きより後ろ（前は V1 の席）
RIB_BOX_EVERY = 3.6    # 屋根の裏の横の筋の間隔
BEAM_SIGN = 11         # 柱の前の梁の看板（signs.py の緑地に白の架空の名前）

COLORS = {             # 画面の色・金属らしさ・ざらつき（屋根の上面は航空写真から）
    "soffit": ("#d3d7d9", 0.1, 0.6),
    "rib": ("#eceeed", 0.1, 0.5),
    "frame": ("#e4e6e5", 0.1, 0.5),
    "glass": ("#7ea3a6", 0.15, 0.15),
    "teal": ("#5fae9f", 0.1, 0.3),       # 下の階のガラスの手すりの帯
    "mullion": ("#dfe3e4", 0.1, 0.5),
    "panel": ("#a7adb1", 0.3, 0.45),     # 端のU字の金属の板
    "hull": ("#bcbfbe", 0.0, 0.85),      # 建物の下面・柱（コンクリート）
    "concrete": ("#d8d3c8", 0.0, 0.9),
    "dark": ("#3a3f44", 0.0, 0.7),
    "steel": ("#c3c8cb", 0.3, 0.4),      # 手すり
}


class Frame:
    """スタンドに沿った座標：s＝長さ方向（南東が＋）、d＝V2 の最前列の線から奥（コースから離れる向き）"""

    def __init__(self, section):
        self.o = np.array(section["origin"])[[0, 2]]
        self.t = -np.array(section["u"])
        self.n = np.array(section["v"])

    def w(self, s, d):
        return self.o + self.t * s + self.n * d

    def sd(self, p):
        q = np.asarray(p) - self.o
        return float(q @ self.t), float(q @ self.n)

    def poly(self, sd_poly):
        return Polygon([self.w(s, d) for s, d in np.array(sd_poly.exterior.coords)])


def edges(poly):
    pg = shapely.orient_polygons(poly)
    pts = np.array(pg.exterior.coords)[:-1]
    for k in range(len(pts)):
        a, b = pts[k], pts[(k + 1) % len(pts)]
        if np.linalg.norm(b - a) > 1e-6:
            yield a, b


def walls(B, poly, y0, y1, mat_of):
    """多角形の外周に壁を立てる。mat_of(辺の中点) で辺ごとに材質を選ぶ（上と下の面は作らない）"""
    for a, b in edges(poly):
        out = np.array([b[1] - a[1], 0, -(b[0] - a[0])])
        B.quad(mat_of((a + b) / 2), [a[0], y0, a[1]], [b[0], y0, b[1]], [b[0], y1, b[1]], [a[0], y1, a[1]], out)


def slab(B, poly, y0, y1, wall_mat, top_mat, bottom_mat=None):
    """多角形の板（壁＋上面＋下面）"""
    walls(B, poly, y0, y1, lambda m: wall_mat)
    for t in shapely.constrained_delaunay_triangles(shapely.orient_polygons(poly)).geoms:
        c = np.array(t.exterior.coords)[:3]
        B.add(top_mat, [[[x, y1, z] for x, z in c]], [0, 1, 0])
        B.add(bottom_mat or wall_mat, [[[x, y0, z] for x, z in c]], [0, -1, 0])


def main_roof(B_roof, B_base, frame, upper, ground):
    """V2 の上の大屋根・ひれ・後ろの柱・最後列の後ろの窓の帯"""
    s_all = []
    for sec in upper["sections"]:
        o = np.array(sec["origin"])[[0, 2]]
        s_all += [frame.sd(o)[0], frame.sd(o + np.array(sec["u"]) * sec["width"])[0]]
    s0, s1 = min(s_all) - ROOF_END_PAD[0], max(s_all) + ROOF_END_PAD[1]
    top = max(max(r) for sec in upper["sections"] for r in sec["rowTops"])     # 最後列の上面

    def y(d, back, front):
        f = (d - ROOF_BACK) / (ROOF_FRONT - ROOF_BACK)
        return top + back + (front - back) * f

    def p3(s, d, yy):
        x, z = frame.w(s, d)
        return [x, yy, z]

    corners = [(s0, ROOF_BACK), (s1, ROOF_BACK), (s1, ROOF_FRONT), (s0, ROOF_FRONT)]
    bottom = [p3(s, d, y(d, UNDER_BACK, UNDER_FRONT)) for s, d in corners]
    upper_face = [p3(s, d, y(d, TOP_BACK, TOP_FRONT)) for s, d in corners]
    B_roof.hexa("soffit", bottom, upper_face, top_mat="roof")

    n = max(2, int(round((s1 - s0) / RIB_EVERY)) + 1)
    for k in range(n):
        s = s0 + 0.6 + (s1 - s0 - 1.2) * k / (n - 1)
        # ひれ：屋根の上面に沿って、後ろほど高い薄い板
        d_from = ROOF_FRONT + 2.0
        hb = lambda d: RIB_HEIGHT * (d - d_from) / (ROOF_BACK - d_from) + 0.15
        bot = [p3(s - 0.18, d, y(d, TOP_BACK, TOP_FRONT)) for d in (ROOF_BACK, d_from)]
        bot += [p3(s + 0.18, d, y(d, TOP_BACK, TOP_FRONT)) for d in (d_from, ROOF_BACK)]
        tp = [[b[0], b[1] + hb(d), b[2]] for b, d in zip(bot, (ROOF_BACK, d_from, d_from, ROOF_BACK))]
        B_roof.hexa("rib", bot, tp)
        # 後ろの柱（地面から屋根の上面まで）
        x, z = frame.w(s, ROOF_BACK + 0.5)
        g = float(ground.at(x, z)) - 0.5
        yt = y(ROOF_BACK, TOP_BACK, TOP_FRONT)
        B_base.box("frame", [x, (g + yt) / 2, z], (0.8, yt - g, 0.8), frame.t, "nobottom")

    # 最後列の後ろの壁の上から屋根の裏まで：窓の帯（スタンドのエリアごと）
    depth = upper["sections"][0]["rows"] * 0.8
    for sec in upper["sections"]:
        o = np.array(sec["origin"])[[0, 2]]
        sa, sb = sorted([frame.sd(o)[0], frame.sd(o + np.array(sec["u"]) * sec["width"])[0]])
        wall_top = max(sec["rowTops"][-1]) + 1.2
        y_under = y(depth, UNDER_BACK, UNDER_FRONT)
        c = frame.w((sa + sb) / 2, depth + 0.3)
        B_base.box("glass", [c[0], (wall_top + y_under) / 2, c[1]], (sb - sa, y_under - wall_top, 0.12), frame.t)
        for i in range(int((sb - sa) / 3.0) + 1):
            m = frame.w(sa + i * (sb - sa) / int((sb - sa) / 3.0), depth + 0.22)
            B_base.box("mullion", [m[0], (wall_top + y_under) / 2, m[1]], (0.15, y_under - wall_top, 0.15), frame.t)
    return Polygon([frame.w(s, d) for s, d in corners])


def face(B, mat, poly, to3d, want):
    """平面の多角形（shapely、2D）を三角形に分けて、to3d(a, b) で立体の位置に置く"""
    for pg in getattr(poly, "geoms", [poly]):
        if pg.is_empty or pg.area < 1e-3:
            continue
        for t in shapely.constrained_delaunay_triangles(shapely.orient_polygons(pg)).geoms:
            c = np.array(t.exterior.coords)[:3]
            B.add(mat, [[to3d(a, b) for a, b in c]], want)


def section_range(frame, sec):
    o = np.array(sec["origin"])[[0, 2]]
    return sorted([frame.sd(o)[0], frame.sd(o + np.array(sec["u"]) * sec["width"])[0]])


def glass_box(B_box, B_base, frame, vip, lower, ground):
    """ガラスの建物：太い柱と厚い底の上に2階ぶんのガラス、前へ大きく張り出した屋根、南東の端は横U字"""
    sd = np.array([frame.sd(p) for p in vip["footprint"]])
    s0 = float(sd[:, 0].min())
    s_tip = float(sd[:, 0].max()) + 4.0
    s_e = s_tip - END_LEN                     # ガラスの面が終わり、横U字の端が始まる所

    # 高さ：前の V1 の最後列（この建物の下の範囲）の上面から
    tops = [max(sec["rowTops"][-1]) for sec in lower["sections"]
            if section_range(frame, sec)[1] > s0 and section_range(frame, sec)[0] < s_e]
    concourse = max(tops) + CONCOURSE
    y_hb = concourse + PILOTIS                # 下面（後ろ）
    y_f = y_hb + HULL                         # 床（ガラスの足もと）
    y_gt = y_f + FLOOR * FLOORS               # ガラスの上（屋根の下面）
    t3 = np.array([frame.t[0], 0.0, frame.t[1]])
    n3 = np.array([frame.n[0], 0.0, frame.n[1]])
    up = np.array([0.0, 1.0, 0.0])

    def P(s, d, y):
        x, z = frame.w(s, d)
        return [float(x), float(y), float(z)]

    def under(d):
        """下面の高さ：柱の前の列より後ろは平ら、前へ向かってなめらかに上がる"""
        f = np.clip((COL_D[0] - np.asarray(d, dtype=np.float64)) / (COL_D[0] - BOX_FRONT), 0, 1)
        return y_hb + UNDER_RISE * f ** 1.5

    def fd(y):
        """前の面の奥行き：床より下はまっすぐ、ガラスは上ほどコース側へ"""
        f = np.clip((np.asarray(y, dtype=np.float64) - y_f) / (y_gt - y_f), 0, 1)
        return BOX_FRONT - GLASS_LEAN * f

    ds = np.linspace(BOX_FRONT, BOX_BACK, 14)

    # ── 本体（s0〜s_e）──
    for d0, d1 in zip(ds, ds[1:]):           # 下面
        B_box.quad("hull", P(s0, d0, under(d0)), P(s_e, d0, under(d0)), P(s_e, d1, under(d1)), P(s0, d1, under(d1)), -up)
    yfb = float(under(BOX_FRONT))
    B_box.quad("hull", P(s0, BOX_FRONT, yfb), P(s_e, BOX_FRONT, yfb), P(s_e, BOX_FRONT, y_f), P(s0, BOX_FRONT, y_f), -n3)
    B_box.quad("glass", P(s0, BOX_FRONT, y_f), P(s_e, BOX_FRONT, y_f), P(s_e, fd(y_gt), y_gt), P(s0, fd(y_gt), y_gt), -n3)   # 上ほど前へ傾く面（表はコース側・少し下向き）
    B_box.quad("panel", P(s0, BOX_BACK, y_hb), P(s_e, BOX_BACK, y_hb), P(s_e, BOX_BACK, y_gt), P(s0, BOX_BACK, y_gt), n3)

    def band(mat, y0, y1, out, s_a=s0, s_b=s_e):
        """前の面に沿った横の帯（y0〜y1、面から out(m) 前へ。面の傾きに合わせる）"""
        dd = lambda y: float(fd(y)) - out
        bottom = [P(s_a, dd(y0) + 0.25, y0), P(s_b, dd(y0) + 0.25, y0), P(s_b, dd(y0), y0), P(s_a, dd(y0), y0)]
        top = [P(s_a, dd(y1) + 0.25, y1), P(s_b, dd(y1) + 0.25, y1), P(s_b, dd(y1), y1), P(s_a, dd(y1), y1)]
        B_box.hexa(mat, bottom, top)

    band("frame", y_f - 0.15, y_f + 0.2, 0.12)                       # 床の縁
    for f in range(1, FLOORS):
        band("frame", y_f + f * FLOOR - 0.2, y_f + f * FLOOR + 0.2, 0.12)
    band("teal", y_f + 0.2, y_f + 1.15, 0.06)                        # 下の階のガラスの手すりの帯（写真の青緑の帯）
    for s in np.arange(s0 + 2.4, s_e - 0.5, 2.4):                    # 縦の桟
        sq = lambda y: [P(s - 0.05, fd(y) - 0.08, y), P(s + 0.05, fd(y) - 0.08, y), P(s + 0.05, fd(y) + 0.02, y), P(s - 0.05, fd(y) + 0.02, y)]
        B_box.hexa("mullion", sq(y_f), sq(y_gt))
    # 北西の端：下は底（コンクリート）、上はガラス
    end = lambda d, y: P(s0, d, y)
    hull_end = Polygon([(d, float(under(d))) for d in ds] + [(BOX_BACK, y_f), (BOX_FRONT, y_f)])
    face(B_box, "hull", hull_end, end, -t3)
    face(B_box, "glass", Polygon([(BOX_FRONT, y_f), (BOX_BACK, y_f), (BOX_BACK, y_gt), (float(fd(y_gt)), y_gt)]), end, -t3)

    # ── 南東の端：横U字（s_e〜s_tip）。下の線は曲線で、屋根の高さの鋭い先へ上がる ──
    fs = np.linspace(0, 1, 19)
    ss = s_e + END_LEN * fs

    def yb(f, d):
        u = under(d)
        return u + (y_gt - u) * f ** END_POW

    def dfront(f):
        return float(fd(yb(f, BOX_FRONT)))   # 下の線が床より上へ上がった所は、前の面も傾ける

    for i in range(len(fs) - 1):
        for j in range(len(ds) - 1):
            def V(ii, jj):
                d = dfront(fs[ii]) if jj == 0 else ds[jj]
                return P(ss[ii], d, yb(fs[ii], ds[jj]))
            fm = (fs[i] + fs[i + 1]) / 2
            dm = (ds[j] + ds[j + 1]) / 2
            slope = (y_gt - under(dm)) * END_POW * fm ** (END_POW - 1) / END_LEN
            B_box.quad("panel", V(i, j), V(i + 1, j), V(i + 1, j + 1), V(i, j + 1), t3 * slope - up)
    # 前の面：灰色のU字の帯が、D字の窓（ガラス）を囲む。U字の開いた側は本体のガラスにつながる
    bottom = [(float(s), float(yb(f, BOX_FRONT))) for s, f in zip(ss, fs)]
    outline = Polygon(bottom + [(s_e, y_gt)])
    longer = Polygon([(s_e - 8, bottom[0][1])] + bottom + [(s_e - 8, y_gt)])
    window = longer.buffer(-U_BAND, quad_segs=6).intersection(outline)
    to_front = lambda s, y: P(s, fd(y), y)
    face(B_box, "glass", window, to_front, -n3)
    face(B_box, "panel", outline.difference(window), to_front, -n3)
    face(B_box, "panel", Polygon([(float(s), float(yb(f, BOX_BACK))) for s, f in zip(ss, fs)] + [(s_e, y_gt)]),
         lambda s, y: P(s, BOX_BACK, y), n3)

    # ── 屋根：前へ約5m張り出す（端の先へ向かって細くなる）。張り出しの裏に横の筋 ──
    top_front = float(fd(y_gt))
    roof_sd = Polygon([(s0 - 2, BOX_ROOF_FRONT), (s_e, BOX_ROOF_FRONT), (s_tip, top_front + 0.3),
                       (s_tip, BOX_BACK + 1), (s0 - 2, BOX_BACK + 1)])
    slab(B_box, frame.poly(roof_sd), y_gt, y_gt + BOX_ROOF, "frame", "box_roof", "soffit")
    for s in np.arange(s0 - 1.5, s_e, RIB_BOX_EVERY):
        a, b = BOX_ROOF_FRONT + 0.3, top_front
        c = frame.w(s, (a + b) / 2)
        B_box.box("rib", [c[0], y_gt - 0.15, c[1]], (0.2, 0.3, b - a), frame.t)

    # ── 下：台座・奥の暗い壁・太い柱・柱の前の梁（緑の看板）・通路の前の手すり ──
    podium = frame.poly(sbox(s0, PODIUM_FROM, s_tip - 4, BOX_BACK))
    pts = np.array(podium.exterior.coords)
    floor = float(ground.at(pts[:, 0], pts[:, 1]).min()) - 1.0
    slab(B_base, podium, floor, concourse, "concrete", "concrete")
    walls(B_base, frame.poly(sbox(s0 + 2, 8, s_e + 6, 18)), concourse, y_hb, lambda m: "dark")
    cols = np.arange(s0 + 3, s_e + 6.1, COL_EVERY)
    for s in cols:
        for d in COL_D:
            x, z = frame.w(s, d)
            B_base.prism("hull", "hull", Point(x, z).buffer(0.7, quad_segs=2), concourse - 0.2, float(under(d)) + 0.1)
    d_beam = COL_D[0]
    c = frame.w((cols[0] + cols[-1]) / 2, d_beam)
    B_box.box("hull", [c[0], y_hb - 0.55, c[1]], (cols[-1] - cols[0] + 1.4, 1.1, 0.7), frame.t, "nobottom")
    for sa, sb in zip(cols, cols[1:]):
        a, b = frame.w(sa + 0.9, d_beam - 0.37), frame.w(sb - 0.9, d_beam - 0.37)
        B_box.textured_quad("signs", [a[0], y_hb - 1.0, a[1]], [b[0], y_hb - 1.0, b[1]], [b[0], y_hb - 0.15, b[1]],
                            [a[0], y_hb - 0.15, a[1]], signs.cell_uv(BEAM_SIGN), -n3)
    B_base.railing("steel", frame.w(s0, PODIUM_FROM - 0.1), frame.w(s_tip - 4, PODIUM_FROM - 0.1), concourse, concourse)
    return frame.poly(roof_sd)


def stand_railings(B, upper):
    """V2 の最前列の前の腰壁（stands.js と同じ位置）の上の手すり"""
    for sec in upper["sections"]:
        o = np.array(sec["origin"])[[0, 2]]
        u, v = np.array(sec["u"]), np.array(sec["v"])
        a0 = sec["rowStart"][0] - 0.4
        a1 = sec["rowStart"][0] + sec["rowSeats"][0] * 0.5 + 0.4
        top = min(sec["rowTops"][0]) + 0.6
        B.railing("steel", o + u * a0 - v * 0.15, o + u * a1 - v * 0.15, top, top, height=1.0)


def build():
    stands = {s["id"]: s for s in json.loads((C.OUT / "stands.json").read_text(encoding="utf-8"))}
    st = json.loads((C.OUT / "structures.json").read_text(encoding="utf-8"))
    vip = next(b for b in st["buildings"] if b["name"] == VIP_NAME)
    upper, lower = stands[UPPER], stands[LOWER]
    frame = Frame(upper["sections"][0])
    ground, photo = Ground(), ortho.load()

    B_roof, B_box, B_base = Builder(), Builder(), Builder()
    roof_poly = main_roof(B_roof, B_base, frame, upper, ground)
    box_poly = glass_box(B_box, B_base, frame, vip, lower, ground)
    stand_railings(B_base, upper)

    def photo_color(poly, fallback):
        c = photo.roof_color(np.array(poly.exterior.coords)[:-1]) if photo else None
        return c or fallback

    glb = Glb()
    mats = {k: glb.material(k, srgb_to_linear(c), metallic=m, roughness=r) for k, (c, m, r) in COLORS.items()}
    roof_hex = photo_color(roof_poly, "#bfc4c6")
    box_hex = photo_color(box_poly, "#d6d9da")
    mats["roof"] = glb.material("roof", srgb_to_linear(roof_hex), metallic=0.2, roughness=0.5)
    mats["box_roof"] = glb.material("box_roof", srgb_to_linear(box_hex), roughness=0.7)
    atlas, _ = signs.atlas_jpeg()
    mats["signs"] = glb.material("signs", image=atlas, roughness=0.6, unlit=False)
    counts = {}
    # ノードの名前は models.json の hideWith で使う（three.js が使えない記号 . : / [ ] は入れない）
    for name, B in (("roof-V2", B_roof), ("box-V1", B_box), ("structure", B_base)):
        for k, v in B.triangle_count().items():
            counts[k] = counts.get(k, 0) + v
        B.rename(mats)
        B.to_glb(glb, name)
    return glb, vip, counts, (roof_hex, box_hex)


def register(vip_id):
    path = C.OUT / "models" / "models.json"
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"models": []}
    entry = {"id": MODEL_ID, "name": NAME, "file": f"{MODEL_ID}.glb", "replaces": [str(vip_id)],
             "replacesRoofs": [UPPER],
             "hideWith": {"roof-V2": [LOWER, UPPER], "box-V1": [LOWER]}}
    old = next((m for m in data["models"] if m["id"] == MODEL_ID), None)
    if old:
        entry = {**old, **entry}
    data["models"] = [m for m in data["models"] if m["id"] != MODEL_ID] + [entry]
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main():
    glb, vip, counts, colors = build()
    out = C.OUT / "models" / f"{MODEL_ID}.glb"
    out.parent.mkdir(parents=True, exist_ok=True)
    glb.write(out)
    register(vip["id"])
    print(f"{NAME}: 三角形 {sum(counts.values())}（{', '.join(f'{k} {v}' for k, v in counts.items())}）")
    print(f"材質 {len(counts)}  屋根の色 {colors[0]}（ガラスの建物 {colors[1]}）  {out}  {out.stat().st_size // 1024}KB")


if __name__ == "__main__":
    main()
