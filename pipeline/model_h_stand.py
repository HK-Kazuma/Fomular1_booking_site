"""㉗ H 席（110R から NISSIN ブレーキヘアピンへの道の東の斜面に建つ仮設席）の足場・手すり・階段と、その前のコースまわり。
.glb に書き出す。

  python model_h_stand.py   # → web/assets/models/h-stand.glb、models.json に登録（先に seats.py）

H 席の写真・H 席からの動画・航空写真・OSM から（中心線の点 626〜662。手前は model_g_stand_front.py の下の道。
横の距離は中心線から、＋＝H 席の側（東。コースの進む向きの右）。Strip の横の向きを逆にしてある）：
  H 席 … 足場の段。青い長いベンチ・緑に塗った鉄の床は js/scene/standStyle.js、段の高さは seats.py の SCAFFOLD
         （1列 0.40m ずつ一定に上がる、厚さ 0.5m の床）。航空写真の青い段（約 30m × 10m。features.py の EXTRA_STANDS）の位置。
         床の下は亜鉛めっきの足場（2m ごとの柱・横の管・筋かい）。前・南の横・後ろに銀色の手すり（縦の格子。写真）。
         北の端の外に、前の斜面から後ろの通路まで上る階段（緑の踏み板。写真の右の端の緑の段）。
         最後列の後ろに緑の通路と、裏の平らな所へ下りる階段
  ＋の側（H 席の側。110R の内）… 赤白の縁石（点 631〜643。航空写真の白い縞）、芝生、灰色のガードレールと緑の支柱の
         ワイヤーの金網（OSM の壁 183999765 の線。G 席の前から続く）、観客の斜面の前の低い金網（OSM の壁 184004014。点 650 まで）。
         斜面（芝生）は国土地理院の標高で作る：サイトの地形（terrain.py）はコースの縁から 8m を平らにならし、30m かけて元へ戻すので、
         ここではガードレールのすぐ裏から上がる斜面が遠ざかり、H 席の前で 3m 低い。写真ではガードレールの裏から斜面が H 席まで上がる。
         端（点 626〜631・654〜662、奥、道路と建物のまわり）はサイトの地形へなめらかに戻す。電灯の柱（写真）
  −の側（110R の外）… G 席の前から続く黒い看板の壁（点 628.5 まで）、白いポストの小屋、芝生。点 634.5 から広いダート
         （写真：薄い灰色がかったベージュ。コースの縁に細い芝生、壁の前に細い芝生）。ダートの先に緑の看板の壁
         （OSM の壁 183999771 の線。南の端は赤・白・緑の帯）、その裏に高い金網（黒い支柱）と芝生。電灯の柱（写真）
看板の名前はすべて架空。この範囲の自動の金網・OSM の壁・縁石は models.json の replacesFence・replacesKerbs で隠す（道路は残す）。
"""
import io
import json

import numpy as np
import shapely
import shapely.prepared
from PIL import Image, ImageDraw
from shapely.geometry import LineString, Polygon, box
from shapely.ops import unary_union

import config as C
import signs
import terrain as T
from blender_ref import Ground
from glb import Builder, Glb, srgb_to_linear
from model_a_stand_front import catch_fence, frames, guardrail, low_fence
from model_d_stand_front import check_no_fold
from model_e_stand_front import belt_wall, board_wall, cable_fence, jpeg
from model_g_stand_front import oriented, post_hut
from model_l_stand_front import cut
from model_stand_front import LIFT, Strip, chain_link_png
from model_turn1 import drape, edge_stripes, layered, profile

MODEL_ID = "h-stand"
NAME = "H席（足場・手すり・階段）と前（斜面・縁石・ダート・看板の壁・金網）"
NEAR = 900
STAND = "H"
FROM, TO = 626, 662         # 中心線の点の範囲（手前は G 席の前のモデル、先はヘアピン）
KERB = (631, 643)           # ＋の側の赤白の縁石（航空写真の白い縞。scene.json の縁石 632〜650 の代わり）
KERB_W = 1.2

# ── ＋の側（H 席の側） ──
# ワイヤーの金網の線（OSM の壁 183999765。点 626 は G 席の前のモデルの金網の終わり 7.0m）。ガードレールはその GUARD_GAP 手前
FENCE = [(626, 7.0), (632, 7.8), (640, 7.3), (648, 6.9), (652, 6.6), (656, 7.5), (660, 10.0), (662, 10.8)]
GUARD_GAP = 0.5
LOW = [(626, 12.2), (632, 12.5), (638, 12.3), (644, 11.8), (650, 11.2)]   # 観客の斜面の前の低い金網（OSM の壁 184004014）
LOW_H = 1.2
# 斜面を作る範囲の奥の端（点の番号 → 横の距離 m）。H 席の後ろの通路・階段と、観客の斜面（OSM の観客席 184004012）まで。
# 点 650 から先は奥の道（OSM 183953748）の手前まで
BANK_FAR = [(626, 40.0), (632, 50.0), (648, 50.0), (650, 44.0), (652, 38.0), (654, 34.0), (656, 30.0), (658, 27.0), (662, 24.0)]
BLEND_S = ((626, 631), (654, 662))   # 点の番号でサイトの地形 → 国土地理院の標高 → サイトの地形へ移る所
BLEND_FAR = 8.0             # 奥の端からこの幅でサイトの地形へ戻す
BLEND_OBST = (1.0, 7.0)     # 道路・建物から (この距離まではサイトの地形, この距離から先は標高)
GRID = 1.5                  # 斜面の格子の間隔(m)
LAMPS_E = (634, 647, 658)   # ＋の側の電灯の柱（点の番号。低い金網・ワイヤーの金網の裏）

# ── −の側（ダートの側） ──
BLACK = 7.1                 # G 席の前から続く黒い看板の壁の横の距離
BLACK_TO = 628.5            # 黒い看板の壁の終わり（点の番号）
HUT = (629.6, 11.8)         # 白いポストの小屋（点の番号・横の距離。航空写真の白い屋根）
# 緑の看板の壁（OSM の壁 183999771 と航空写真の白い線。点 629.6 から）
WALL_FROM = 629.6
WALL = [(629.6, 18.0), (634, 18.0), (638, 19.6), (644, 20.6), (652, 22.6), (658, 24.0), (662, 26.0)]
BELT_TO = 631.6             # 壁の南の端の赤・白・緑の帯（写真）
DIRT_FROM = 635             # ダートの始まり（航空写真の明るい四角の南の端。点 634.5）
VERGE = 1.3                 # コースの縁からダートまでの細い芝生
DIRT_GAP = 0.9              # ダートの先、壁の前の細い芝生
FAR_GAP = 0.6               # 壁の裏から高い金網まで
FAR_GRASS = 6.0             # 壁の裏の芝生の幅
LAMPS_W = (641, 655)        # −の側の電灯の柱（壁の裏）
# 向こう側の斜面（ヘアピンの内。H 席から見えるコースの向こう。写真：緑の草地が奥のコース（ヘアピンの出口）まで上る）。
# −の側の芝生の先（点 626〜658）から、ヘアピンの出口の道（点 690〜726）の縁の INFIELD_EDGE m 手前まで、サイトの地形に芝生を貼る
INFIELD_NEAR = 658
INFIELD_RET = (690, 726)
INFIELD_EDGE = 4.0

# ── H 席の足場・手すり・階段（stands.json の H のエリアの位置・段の高さから） ──
BAY = 2.0                   # 足場の柱の間隔（u の向き）
POST_B = (0.1, 1.6, 3.2, 4.8, 6.4, 8.0, 9.5)   # 足場の柱の列（v の向き。最前列の前からの距離。2 列ごと）
TUBE = 0.06                 # 足場の管の太さ
RAIL_H = 1.1                # 手すりの高さ
BAR_SP = 0.13               # 手すりの縦の格子の間隔
STAIR_W = 1.2               # 北の端の外の階段の幅
STEP = (0.2, 0.3)           # 前・後ろの階段の蹴上げ・踏み面
WALK_D = 1.4                # 最後列の後ろの通路の奥行き
BACK_STAIR_W = 1.6          # 後ろの通路から下りる階段の幅（通路のまん中）

COLORS = {
    "grass": ("#7d9850", 0.0, 1.0),
    "meadow": ("#77924a", 0.0, 1.0),        # 向こう側の草地（少し濃い緑）
    "dirt": ("#c2b59b", 0.0, 1.0),          # ダート（写真：薄い灰色がかったベージュ）
    "kerb_red": ("#c8102e", 0.0, 0.7),
    "kerb_white": ("#f2f2ef", 0.0, 0.7),
    "guard": ("#c9cccb", 0.3, 0.45),        # ガードレール（G 席の前と同じ）
    "fence": ("#2f6a4b", 0.2, 0.55),        # ワイヤーの金網の緑の支柱（G 席の前と同じ）
    "galv": ("#aeb4b7", 0.5, 0.45),         # 低い金網の柱と横の棒
    "post": ("#2d3236", 0.2, 0.55),         # 壁の裏の高い金網の黒い支柱（写真）
    "wall": ("#e1e3df", 0.0, 0.9),
    "orange": ("#e8742a", 0.0, 0.7),
    "board_back": ("#d5d8d6", 0.0, 0.85),
    "frame": ("#5c6166", 0.4, 0.5),
    "belt_red": ("#c42a36", 0.0, 0.75),
    "belt_white": ("#eeeeea", 0.0, 0.75),
    "belt_green": ("#1f8f5a", 0.0, 0.75),
    "hut": ("#eef0ee", 0.0, 0.8),
    "glass": ("#1d252c", 0.1, 0.2),
    "scaffold": ("#a3aaae", 0.55, 0.45),    # 亜鉛めっきの足場の管
    "rail": ("#c5cacd", 0.6, 0.35),         # 銀色の手すり（写真）
    "deck": ("#5fa784", 0.0, 0.85),         # 緑に塗った鉄の床（standStyle.js の H の floor と同じ）
    "pole": ("#9da3a6", 0.35, 0.5),         # 電灯の柱
    "lamp": ("#e9eee8", 0.1, 0.3),
}
FLAT = ("grass", "meadow", "dirt")

# 看板のアトラス（384×96。名前はすべて作りもの）
ATLAS = [("VELTRA", "#15181c", "#e10600"),      # 0 黒地に赤（G 席の前の下の道の黒い看板の壁の続き）
         ("MIDORIA", "#0f5a3c", "#ffffff"),     # 1 濃い緑地に白（ダートの先の緑の看板の壁。写真）
         ("SORANE", "#13704a", "#f2f2ea")]      # 2 緑地に白
BOARD_PX = (384, 96)
BLACK_CELLS = [0]
GREEN_CELLS = [1, 2]


def board_atlas():
    w, h = BOARD_PX
    img = Image.new("RGB", (w, h * len(ATLAS)), "#ffffff")
    d = ImageDraw.Draw(img)
    for i, (name, bg, fg) in enumerate(ATLAS):
        y = i * h
        d.rectangle([0, y, w, y + h], fill=bg)
        d.rectangle([14, y + 30, 50, y + h - 30], fill=fg)      # 左の小さな四角（ロゴのつもり。架空）
        signs.draw_text(d, name, 64, w - 12, y + 12, y + h - 12, fg)
    return jpeg(img, 90)


def board_uv(i):
    h = BOARD_PX[1] * len(ATLAS)
    return (0.0, (i * BOARD_PX[1] + 2) / h, 1.0, ((i + 1) * BOARD_PX[1] - 2) / h)


def bars_png():
    """手すりの縦の格子（1本ぶん。透ける PNG を横にくり返す）"""
    img = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
    ImageDraw.Draw(img).rectangle([12, 0, 19, 31], fill=(205, 210, 213, 255))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def smoothstep(t):
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3 - 2 * t)


# ── ＋の側の斜面の地面 ──
class BankGround:
    """＋の側の斜面の地面：GRID m の格子の点ごとに、サイトの地形（整地したあと）から国土地理院の標高へ寄せた高さ。
    高さは格子の三角形の面で返す（貼る芝生の面と同じ）。斜面の範囲（poly）の外はサイトの地形"""

    def __init__(self, ground, poly, x0, z0, nx, nz, h):
        self.ground, self.poly = ground, poly
        self.x0, self.z0, self.nx, self.nz, self.h = x0, z0, nx, nz, h
        self.prep = shapely.prepared.prep(poly)

    def grid_surface(self, x, z):
        fx = np.clip((np.asarray(x, dtype=np.float64) - self.x0) / GRID, 0, self.nx - 1.001)
        fz = np.clip((np.asarray(z, dtype=np.float64) - self.z0) / GRID, 0, self.nz - 1.001)
        i, j = np.floor(fx).astype(int), np.floor(fz).astype(int)
        a, b = fx - i, fz - j
        h = self.h
        h00, h10, h01, h11 = h[j, i], h[j, i + 1], h[j + 1, i], h[j + 1, i + 1]
        lower = h00 + (h10 - h00) * a + (h01 - h00) * b
        upper = h11 + (h01 - h11) * (1 - a) + (h10 - h11) * (1 - b)
        return np.where(a + b <= 1, lower, upper)

    def surface(self, x, z):
        x, z = np.asarray(x, dtype=np.float64), np.asarray(z, dtype=np.float64)
        inside = shapely.contains_xy(self.poly, x, z)
        out = np.where(inside, self.grid_surface(x, z), self.ground.surface(x, z))
        return float(out) if out.ndim == 0 else out

    at = surface

    def tris(self, poly):
        """poly を格子の三角形ごとに切った三角形（高さは格子の面）"""
        prep = shapely.prepared.prep(poly)
        minx, minz, maxx, maxz = poly.bounds
        for i in range(max(0, int((minx - self.x0) // GRID)), min(self.nx - 1, int((maxx - self.x0) // GRID) + 1)):
            for j in range(max(0, int((minz - self.z0) // GRID)), min(self.nz - 1, int((maxz - self.z0) // GRID) + 1)):
                ax, az = self.x0 + i * GRID, self.z0 + j * GRID
                cell = box(ax, az, ax + GRID, az + GRID)
                if not prep.intersects(cell):
                    continue
                for tri in (Polygon([(ax, az), (ax + GRID, az), (ax, az + GRID)]),
                            Polygon([(ax + GRID, az + GRID), (ax, az + GRID), (ax + GRID, az)])):
                    piece = tri if prep.contains(tri) else tri.intersection(poly)
                    for pg in getattr(piece, "geoms", [piece]):
                        if pg.geom_type != "Polygon" or pg.area < 1e-3:
                            continue
                        for t in shapely.constrained_delaunay_triangles(pg).geoms:
                            c = np.array(t.exterior.coords)[:3]
                            cen = c.mean(0)
                            q = c * 0.999 + cen * 0.001      # 三角形の境目で隣の面の高さを拾わないように
                            y = self.grid_surface(q[:, 0], q[:, 1])
                            yield [[x, float(yy), z] for (x, z), yy in zip(c, y)]


def project(strip, st, pts):
    """平面の点 → (点の番号（小数）, 横の距離)。中心線の折れ線の一番近い所で測る"""
    a, d = strip.p[:-1], np.diff(strip.p, axis=0)
    rel = pts[:, None, :] - a[None]
    t = np.clip(np.einsum("nkc,kc->nk", rel, d) / np.einsum("kc,kc->k", d, d), 0.0, 1.0)
    foot = a[None] + d[None] * t[..., None]
    dist = np.linalg.norm(pts[:, None, :] - foot, axis=2)
    k = dist.argmin(1)
    n = np.arange(len(pts))
    tk = t[n, k]
    side = strip.side[k] * (1 - tk)[:, None] + strip.side[k + 1] * tk[:, None]
    side /= np.linalg.norm(side, axis=1, keepdims=True)
    lat = np.einsum("nc,nc->n", pts - foot[n, k], side)
    return st[k] + tk, lat


def bank_ground(ground, strip, st, half, poly, obstacles):
    """＋の側の斜面（poly）の地面。コースの縁では路面の高さ、ガードレールの裏からは国土地理院の標高、
    範囲の端・道路と建物のまわりはサイトの地形（＋LIFT。ほかの貼った地面と同じ高さ）"""
    minx, minz, maxx, maxz = poly.bounds
    x0, z0 = np.floor(minx / GRID) * GRID - GRID, np.floor(minz / GRID) * GRID - GRID
    nx, nz = int(np.ceil((maxx - x0) / GRID)) + 2, int(np.ceil((maxz - z0) / GRID)) + 2
    X, Z = np.meshgrid(x0 + np.arange(nx) * GRID, z0 + np.arange(nz) * GRID)
    P = np.c_[X.ravel(), Z.ravel()]
    s, lat = project(strip, st, P)
    base = ground.surface(P[:, 0], P[:, 1]) + LIFT
    dem = T.Terrain().height_at(P[:, 0], P[:, 1])
    y_edge = np.interp(s, st, strip.y) + 0.04
    h0 = np.interp(s, st, half)
    fence = profile(FENCE, s)
    near = smoothstep((lat - h0) / np.maximum(fence + 1.0 - h0, 1.0))
    target = y_edge + (dem - y_edge) * near
    (s0, s1), (s2, s3) = BLEND_S
    w = smoothstep((s - s0) / (s1 - s0)) * smoothstep((s3 - s) / (s3 - s2))
    w *= smoothstep((profile(BANK_FAR, s) - lat) / BLEND_FAR)
    w *= (lat > h0).astype(float)
    if obstacles is not None and not obstacles.is_empty:
        d = shapely.distance(obstacles, shapely.points(P))
        w *= smoothstep((d - BLEND_OBST[0]) / (BLEND_OBST[1] - BLEND_OBST[0]))
    h = base + w * np.maximum(target - base, 0.0)
    return BankGround(ground, poly, x0, z0, nx, nz, h.reshape(nz, nx)), float((h - base).max())


# ── 小道具 ──
def tube(B, mat, p0, p1, t=TUBE):
    """2点を結ぶ角の管（足場の筋かいなど）"""
    p0, p1 = np.asarray(p0, dtype=np.float64), np.asarray(p1, dtype=np.float64)
    d = p1 - p0
    d /= np.linalg.norm(d)
    e1 = np.cross(d, [0.0, 1.0, 0.0])
    e1 = e1 / np.linalg.norm(e1) if np.linalg.norm(e1) > 1e-6 else np.array([1.0, 0.0, 0.0])
    e2 = np.cross(e1, d)
    sq = lambda c: [c + (e1 * sx + e2 * sy) * t / 2 for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    B.hexa(mat, sq(p0), sq(p1))


def bar_rail(B, Bbars, a, b, ya, yb):
    """銀色の手すり：柱・上と中ほどと下の横の棒（Builder.railing）と、縦の格子の面（透ける画像）"""
    a, b = np.asarray(a, dtype=np.float64), np.asarray(b, dtype=np.float64)
    L = float(np.linalg.norm(b - a))
    if L < 0.2:
        return
    B.railing("rail", a, b, ya, yb, height=RAIL_H, every=2.0, rails=(0.12, 0.55, RAIL_H - 0.02), post=0.05, tube=0.045)
    t = (b - a) / L
    Bbars.textured_quad("bars", [a[0], ya + 0.12, a[1]], [b[0], yb + 0.12, b[1]], [b[0], yb + RAIL_H - 0.04, b[1]],
                        [a[0], ya + RAIL_H - 0.04, a[1]], (0.0, 0.0, L / BAR_SP, 1.0), [-t[1], 0, t[0]])


def street_lamp(B, c, toward, g, height=8.5, arm=1.8):
    """電灯の柱：細い柱と、コースの側へ上がって伸びる腕、先の灯具（写真）"""
    d = np.asarray(toward, dtype=np.float64) - c
    d /= np.linalg.norm(d)
    B.box("pole", [c[0], g + height / 2, c[1]], (0.16, height, 0.16), (d[1], -d[0]), "nobottom")
    top = np.array([c[0], g + height - 0.2, c[1]])
    tip = np.array([c[0] + d[0] * arm, g + height + 0.35, c[1] + d[1] * arm])
    tube(B, "pole", top, tip, 0.09)
    B.box("lamp", [tip[0] + d[0] * 0.25, tip[1] - 0.05, tip[2] + d[1] * 0.25], (0.32, 0.14, 0.62), (d[1], -d[0]))


def stand_info():
    """stands.json の H：原点・向き・席のある範囲（u の向き）・列ごとの段の高さ・床の厚さ"""
    stands = json.loads((C.OUT / "stands.json").read_text(encoding="utf-8"))
    st = next(s for s in stands if s["id"] == STAND)
    secs = st["sections"]
    o = np.array(secs[0]["origin"], dtype=np.float64)[[0, 2]]
    u, v = np.array(secs[0]["u"]), np.array(secs[0]["v"])
    a0, a1 = [], []
    for sec in secs:
        off = float((np.array(sec["origin"])[[0, 2]] - o) @ u)
        for start, n in zip(sec["rowStart"], sec["rowSeats"]):
            if n:
                a0.append(off + start - 0.2)
                a1.append(off + start + n * C.SEAT_PITCH + 0.2)
    tops = [t[0] for t in secs[0]["rowTops"]]
    for sec in secs:
        assert [t[0] for t in sec["rowTops"]] == tops and all(len(set(t)) == 1 for t in sec["rowTops"]), \
            "H のエリアの段の高さがそろっていない（seats.py の SCAFFOLD）"
    return o, u, v, min(a0), max(a1), tops, float(secs[0]["deckDepth"])


def h_stand(B, Bbars, bank):
    """H 席の足場・手すり・北の端の階段・後ろの通路と階段。段そのもの（床・ベンチ）は stands.js"""
    o, u, v, A0, A1, tops, deck = stand_info()
    rows = len(tops)
    depth = rows * C.ROW_DEPTH
    P = lambda a, b: o + u * a + v * b
    g = lambda p: float(bank.surface(*p))
    row_of = lambda b: int(np.clip(np.ceil(b / C.ROW_DEPTH - 1e-6) - 1, 0, rows - 1))
    under = lambda b: tops[row_of(b)] - deck
    gaps = []

    # ── 足場：柱（地面から床の裏まで）・床の裏の横の管（u・v の向き）・下の横の管・筋かい ──
    na = max(1, int(round((A1 - A0) / BAY)))
    a_lines = np.linspace(A0 + 0.1, A1 - 0.1, na + 1)
    stair_a = A1 + STAIR_W - 0.1
    grid = {}
    for a in [*a_lines, stair_a]:
        for b in POST_B:
            p = P(a, b)
            top = under(b) if a <= A1 else tops[row_of(b)] - 0.2 - 0.3     # 階段は前半の段の踏み板の裏
            gp = g(p)
            gaps.append(top - gp)
            if top - gp > 0.15:
                B.box("scaffold", [p[0], (gp + top) / 2 - 0.05, p[1]], (TUBE, top - gp + 0.1, TUBE), u, "nobottom")
                grid[(a, b)] = (p, gp, top)
    for a in a_lines:                                   # v の向き：床の裏の管（床と同じ傾き）と、地面の近くの管
        for b0, b1 in zip(POST_B, POST_B[1:]):
            if (a, b0) in grid and (a, b1) in grid:
                (p0, g0, t0), (p1, g1, t1) = grid[(a, b0)], grid[(a, b1)]
                tube(B, "scaffold", [p0[0], t0 - 0.12, p0[1]], [p1[0], t1 - 0.12, p1[1]])
                if min(t0 - g0, t1 - g1) > 0.7:
                    tube(B, "scaffold", [p0[0], g0 + 0.25, p0[1]], [p1[0], g1 + 0.25, p1[1]])
    for b in POST_B:                                    # u の向き：床の裏の管と、地面の近くの管
        line = [grid[(a, b)] for a in [*a_lines, stair_a] if (a, b) in grid]
        for (p0, g0, t0), (p1, g1, t1) in zip(line, line[1:]):
            tube(B, "scaffold", [p0[0], t0 - 0.08, p0[1]], [p1[0], t1 - 0.08, p1[1]])
            if min(t0 - g0, t1 - g1) > 0.7:
                tube(B, "scaffold", [p0[0], g0 + 0.25, p0[1]], [p1[0], g1 + 0.25, p1[1]])
    # 筋かい：前の面（1つおきの間）と、南・北の横の面
    front = [grid[(a, POST_B[0])] for a in a_lines if (a, POST_B[0]) in grid]
    for k, ((p0, g0, t0), (p1, g1, t1)) in enumerate(zip(front, front[1:])):
        if k % 2 == 0 and min(t0 - g0, t1 - g1) > 0.6:
            tube(B, "scaffold", [p0[0], g0 + 0.2, p0[1]], [p1[0], t1 - 0.2, p1[1]], 0.05)
    for a in (a_lines[0], stair_a):
        side = [grid[(a, b)] for b in POST_B if (a, b) in grid]
        for (p0, g0, t0), (p1, g1, t1) in zip(side, side[1:]):
            if min(t0 - g0, t1 - g1) > 0.6:
                tube(B, "scaffold", [p0[0], g0 + 0.2, p0[1]], [p1[0], t1 - 0.2, p1[1]], 0.05)

    # ── 北の端の外の階段：列ごとに半分の高さの段をはさむ（1列2段）。前は斜面から最前列の高さまで ──
    ac = A1 + STAIR_W / 2
    for r in range(rows):
        for half_step, y in ((0, tops[r] - 0.2), (1, tops[r])):
            b0 = r * C.ROW_DEPTH + half_step * C.ROW_DEPTH / 2
            c = P(ac, b0 + C.ROW_DEPTH / 4)
            B.box("deck", [c[0], y - 0.15, c[1]], (STAIR_W, 0.3, C.ROW_DEPTH / 2), u)
    y, b, k = tops[0] - 0.2, 0.0, 0
    entry = [(b, y)]
    while True:
        y -= STEP[0]
        b -= STEP[1]
        if y < g(P(ac, b - STEP[1] / 2)) + 0.05 or k > 24:
            break
        c = P(ac, b + STEP[1] / 2)
        B.box("deck", [c[0], y - 0.12, c[1]], (STAIR_W, 0.3, STEP[1]), u)
        entry.append((b, y))
        k += 1
    b_entry, y_entry = entry[-1]
    # 階段の外の手すり（前の段は急、列の横は列の傾き）と、通路の北の端
    ao = A1 + STAIR_W + 0.02
    bar_rail(B, Bbars, P(ao, b_entry), P(ao, 0.0), y_entry, tops[0] - 0.2)
    bar_rail(B, Bbars, P(ao, 0.0), P(ao, depth), tops[0] - 0.2, tops[-1])
    bar_rail(B, Bbars, P(ao, depth), P(ao, depth + WALK_D), tops[-1], tops[-1])

    # ── 手すり：最前列の前・南の横（段の傾き）・後ろの通路の南の端 ──
    bar_rail(B, Bbars, P(A0, -0.03), P(A1, -0.03), tops[0], tops[0])
    bar_rail(B, Bbars, P(A0 - 0.03, 0.0), P(A0 - 0.03, depth), tops[0], tops[-1])
    bar_rail(B, Bbars, P(A0 - 0.03, depth), P(A0 - 0.03, depth + WALK_D), tops[-1], tops[-1])

    # ── 最後列の後ろの通路（緑の床）と、まん中から裏の平らな所へ下りる階段 ──
    wa0, wa1 = A0, A1 + STAIR_W
    c = P((wa0 + wa1) / 2, depth + WALK_D / 2)
    B.box("deck", [c[0], tops[-1] - 0.15, c[1]], (wa1 - wa0, 0.3, WALK_D), u)
    for a in np.linspace(wa0 + 0.1, wa1 - 0.1, max(2, int(round((wa1 - wa0) / BAY)) + 1)):
        p = P(a, depth + WALK_D - 0.1)
        top, gp = tops[-1] - 0.3, g(P(a, depth + WALK_D - 0.1))
        gaps.append(top - gp)
        if top - gp > 0.15:
            B.box("scaffold", [p[0], (gp + top) / 2 - 0.05, p[1]], (TUBE, top - gp + 0.1, TUBE), u, "nobottom")
    sm = (wa0 + wa1) / 2
    s0, s1 = sm - BACK_STAIR_W / 2, sm + BACK_STAIR_W / 2
    bar_rail(B, Bbars, P(wa0, depth + WALK_D + 0.03), P(s0, depth + WALK_D + 0.03), tops[-1], tops[-1])
    bar_rail(B, Bbars, P(s1, depth + WALK_D + 0.03), P(wa1, depth + WALK_D + 0.03), tops[-1], tops[-1])
    y, b, n_back = tops[-1], depth + WALK_D, 0
    while n_back < 12:
        y -= STEP[0]
        if y < g(P(sm, b + STEP[1] / 2)) + 0.05:
            break
        c = P(sm, b + STEP[1] / 2)
        B.box("deck", [c[0], y - 0.12, c[1]], (BACK_STAIR_W, 0.3, STEP[1]), u)
        b += STEP[1]
        n_back += 1
    for a in (s0 - 0.03, s1 + 0.03):
        bar_rail(B, Bbars, P(a, depth + WALK_D), P(a, b), tops[-1], y + STEP[0])
    return {"gap": (round(min(gaps), 2), round(max(gaps), 2)), "width": round(A1 - A0, 1), "front": tops[0],
            "back": tops[-1], "entry": k, "backStair": n_back}


def build():
    scene = json.loads((C.OUT / "scene.json").read_text(encoding="utf-8"))
    pts, widths = scene["track"]["points"], scene["track"]["widths"]
    ground = Ground()
    B, Bmesh, Bbars = Builder(up=FLAT), Builder(), Builder()
    idx = list(range(FROM, TO + 1))
    S = Strip(pts, idx)
    S.side = -S.side                                  # ＋＝H 席の側（東）
    S.first = FROM
    half = np.array([widths[i] / 2 for i in idx])
    st = np.array(idx, dtype=np.float64)
    n = len(st)
    jj = lambda s: int(np.searchsorted(st, s))
    seg = lambda lo, hi: (st[:-1] >= lo) & (st[:-1] < hi)
    mid = n // 2
    band = lambda a, b: Polygon([*S.at(a), *S.at(b)[::-1]]).buffer(0)

    # 道路と建物（斜面はそのまわりでサイトの地形に戻し、隠す範囲からも抜く）
    sur = json.loads((C.OUT / "surroundings.json").read_text(encoding="utf-8"))
    roads = unary_union([LineString([(q[0], q[-1]) for q in r["points"]]).buffer(r["width"] / 2 + 0.3)
                         for r in sur["roads"] if len(r["points"]) > 1])
    stc = json.loads((C.OUT / "structures.json").read_text(encoding="utf-8"))
    buildings = unary_union([Polygon(b_["footprint"]).buffer(0.5) for b_ in stc["buildings"]])
    obstacles = unary_union([roads, buildings])

    # ══ ＋の側：斜面（国土地理院の標高）・縁石・ガードレールとワイヤーの金網・低い金網・電灯 ══
    far = profile(BANK_FAR, st)
    bank_poly = band(half + 0.05, far).difference(obstacles.buffer(0.3))
    bank_poly = max(getattr(bank_poly, "geoms", [bank_poly]), key=lambda g_: g_.area)
    bank, raised = bank_ground(ground, S, st, half, bank_poly, obstacles)
    for t in bank.tris(bank_poly):
        B.add("grass", [t], [0, 1, 0])
    edge_stripes(B, S, half, jj(KERB[0]), jj(KERB[1]), 1, KERB_W, ("kerb_red", "kerb_white"), True, bank)
    fence = profile(FENCE, st)
    check_no_fold(S, fence)
    guardrail(B, oriented(S.at(fence - GUARD_GAP), S.side[mid]), bank)
    cable_fence(B, oriented(S.at(fence), S.side[mid]), bank)
    k_low = jj(LOW[-1][0])
    low = profile(LOW, st)
    low_fence(B, Bmesh, oriented(S.at(low)[:k_low + 1], S.side[mid]), bank, LOW_H, "galv")
    for i in LAMPS_E:
        j = jj(i)
        lat = (low[j] + 1.0) if i <= LOW[-1][0] else fence[j] + 3.0
        c = S.at(lat)[j]
        street_lamp(B, c, S.p[j], float(bank.surface(*c)))

    # ══ H 席の足場・手すり・階段 ══
    info = h_stand(B, Bbars, bank)

    # ══ −の側：芝生・ダート・黒い看板の壁・ポストの小屋・緑の看板の壁・高い金網・電灯 ══
    wall = profile(WALL, st)
    dirt = seg(DIRT_FROM, TO + 1)
    layered(B, S, ground, [
        (-half, -(half + VERGE), np.full(n - 1, "grass")),
        (-(half + VERGE), -(wall - DIRT_GAP), np.where(dirt, "dirt", "grass")),
        (-(wall - DIRT_GAP), -(wall - 0.2), np.full(n - 1, "grass")),
        (-(wall + 0.2), -(wall + FAR_GRASS), np.full(n - 1, "grass")),
    ])
    check_no_fold(S, -(wall + FAR_GRASS))
    away = -S.side[mid]
    board_wall(B, oriented(cut(S, -np.full(n, BLACK), FROM, BLACK_TO).coords, away), ground, BLACK_CELLS, uv=board_uv,
               end_cap="end")
    jh = jj(HUT[0])
    post_hut(B, S.at(-HUT[1])[jh], S.p[jh + 1] - S.p[jh - 1], S.p[jh], ground)
    belt_wall(B, oriented(cut(S, -wall, WALL_FROM, BELT_TO).coords, away), ground)
    board_wall(B, oriented(cut(S, -wall, BELT_TO, TO).coords, away), ground, GREEN_CELLS, uv=board_uv)
    catch_fence(B, Bmesh, oriented(cut(S, -(wall + FAR_GAP), WALL_FROM, TO).coords, away), ground)
    for i in LAMPS_W:
        j = jj(i)
        c = S.at(-(wall[j] + FAR_GAP + 1.2))[j]
        street_lamp(B, c, S.p[j], float(ground.surface(*c)))

    # 向こう側の斜面（ヘアピンの内）：−の側の芝生の先から、ヘアピンの出口の道の縁の手前まで（道路は抜く）
    R = Strip(pts, list(range(INFIELD_RET[0], INFIELD_RET[1] + 1)))     # 横の＋＝ヘアピンの内（コースの進む向きの左）
    r_half = np.array([widths[i] / 2 for i in range(INFIELD_RET[0], INFIELD_RET[1] + 1)])
    near_line = S.at(-(wall + FAR_GRASS))[:jj(INFIELD_NEAR) + 1]
    infield = Polygon([*near_line, *R.at(r_half + INFIELD_EDGE)]).buffer(0)
    infield = infield.difference(band(-(wall + FAR_GRASS), far)).difference(roads)
    infield = max(getattr(infield, "geoms", [infield]), key=lambda g_: g_.area)
    drape(B, "meadow", infield, ground)

    # 隠す範囲：ダートの側の芝生の先から、斜面の奥の端まで（道路は残す）
    area = band(-(wall + FAR_GRASS + 0.5), far).difference(roads)
    area = max(getattr(area, "geoms", [area]), key=lambda p: p.area)
    ring = list(Polygon(area.exterior).simplify(0.5).exterior.coords)[:-1]

    glb = Glb()
    mats = {k_: glb.material(k_, srgb_to_linear(c), metallic=m, roughness=r) for k_, (c, m, r) in COLORS.items()}
    mats["boards"] = glb.material("boards", image=board_atlas(), roughness=0.6, unlit=False)
    mats["mesh"] = glb.material("mesh", image=chain_link_png(), mime="image/png", alpha="BLEND", double=True,
                                roughness=0.8, unlit=False)
    mats["bars"] = glb.material("bars", image=bars_png(), mime="image/png", alpha="MASK", double=True,
                                metallic=0.6, roughness=0.35, unlit=False)
    counts = {}
    for name, b_, extras in ((MODEL_ID, B, None), ("fence-mesh", Bmesh, {"noAO": True}), ("rail-bars", Bbars, {"noAO": True})):
        for k_, v_ in b_.triangle_count().items():
            counts[k_] = counts.get(k_, 0) + v_
        b_.rename(mats)
        b_.to_glb(glb, name, extras)
    info.update({"raised": round(raised, 2), "ring": len(ring), "bank": round(bank_poly.area), "infield": round(infield.area)})
    return glb, counts, [[round(float(x), 1), round(float(z), 1)] for x, z in ring], info


def register(ring):
    path = C.OUT / "models" / "models.json"
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"models": []}
    entry = {"id": MODEL_ID, "name": NAME, "file": f"{MODEL_ID}.glb", "near": NEAR, "replacesFence": ring, "replacesKerbs": ring}
    old = next((m for m in data["models"] if m["id"] == MODEL_ID), None)
    if old:
        entry = {**old, **entry}
    data["models"] = [m for m in data["models"] if m["id"] != MODEL_ID] + [entry]
    text = json.dumps(data, ensure_ascii=False, indent=2)
    # 多角形の点は1行に（ファイルが縦に長くならないように）
    for m in data["models"]:
        for key in ("replacesFence", "replacesKerbs"):
            if key in m:
                r = m[key]
                text = text.replace(json.dumps(r, ensure_ascii=False, indent=2).replace("\n", "\n      "), json.dumps(r, ensure_ascii=False))
    path.write_text(text + "\n", encoding="utf-8")


def main():
    glb, counts, ring, info = build()
    out = C.OUT / "models" / f"{MODEL_ID}.glb"
    out.parent.mkdir(parents=True, exist_ok=True)
    glb.write(out)
    register(ring)
    print(f"{NAME}: 三角形 {sum(counts.values())}（{', '.join(f'{k} {v}' for k, v in counts.items())}）")
    print(f"H 席：席のある幅 {info['width']}m・最前列 {info['front']}m・最後列 {info['back']}m・"
          f"床の裏と地面のすき間 {info['gap'][0]}〜{info['gap'][1]}m・前の階段 {info['entry']}段・後ろの階段 {info['backStair']}段")
    print(f"斜面 {info['bank']}平方m（サイトの地形より最大 {info['raised']}m 高い）  向こう側の草地 {info['infield']}平方m  隠す範囲 {info['ring']}点  "
          f"{out}  {out.stat().st_size // 1024}KB")
    return info


if __name__ == "__main__":
    main()
