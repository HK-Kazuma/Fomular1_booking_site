"""⑰ 池とパドック（ピットビルの裏。C 席から見て、コースの内側の池とその向こう）：.glb に書き出す。

  python model_paddock.py   # → web/assets/models/pond-paddock.glb、models.json に登録（今の箱と差し替わる）

航空写真（国土地理院）・OSM・C 席からの写真から：
  池 …… 1・2コーナーの先、コースの内側の大きな池（航空写真の泥の色の範囲）。水面・岸の土・葦。
         西と東の岸は木と草むら（航空写真の濃い緑の所）、ほかは芝生
  池の西 … 白線の駐車場（航空写真の白線から区画を描き、車を置く）
  池の北 … 道の脇の平屋の小さな建物
  パドック（池の北、ピットビルの裏）…
         チームオフィス 2 棟（OSM）：白い 2 階建て、かまぼこ形の屋根（写真では白い丸屋根に見える）。
           パドックの側の 1 階はシャッター、ほかは窓の帯。池に向いた南東の端はガラスと緑の看板（架空の名前）。
           斜面に建つので、低い側（南東）は下にもう 1 階ぶん窓がある
         センターハウス（OSM）：D の字の 3 階建て。丸い側は全面ガラス、屋上に設備の箱
         ピットビルとチームオフィスの間の舗装：チームのトランスポーター（トレーラー）・モーターホーム・
           2 段に積んだホスピタリティの箱を、ピットビルに沿って 2 列
         チームオフィスの南西：白線の駐車場と車、平屋の倉庫（OSM）、小屋（OSM）
  池の東 … 医務室（OSM）：白い 2 階建て
看板の名前はすべて架空（signs.py）。
地形の高さは格子（6m）なので、池の水面は地形に沿わせて貼る（1・2コーナーの池 model_turn1.py と同じ）。
"""
import io
import json

import numpy as np
import shapely
import shapely.prepared
from PIL import Image, ImageDraw
from scipy import ndimage
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union

import config as C
import signs
from blender_ref import Ground
from glb import Builder, Glb, srgb_to_linear
from model_stand_front import LIFT
from model_turn1 import Ortho, drape, drape_textured, mask_polygon, reeds, vehicle

MODEL_ID = "pond-paddock"
NAME = "池とパドック（チームオフィス・センターハウス・医務室）"
NEAR = 1100                 # カメラがこの距離より近いときだけ読む・見せる（C 席・メインスタンド・1コーナーから見える）

# 差し替える建物（structures.json の id。OSM の way）
TEAM_W, TEAM_E = "184430911", "184430909"     # チームオフィス（西・東）
CENTER_HOUSE = "184430907"
MEDICAL = "184429429"
STORE = "469650857"                           # チームオフィスの南西の平屋の倉庫
HUT = "184430910"                             # 駐車場の西の小屋
REPLACES = [TEAM_W, TEAM_E, CENTER_HOUSE, MEDICAL, STORE, HUT]
PIT = "184422099"                             # ピットビル（形は model_pit.py。ここでは近くに物を置かないために使う）

# 範囲（平面の座標 x, z。航空写真・OSM の道と壁から）
# 池のくぼみ：北は道、東は医務室の前の道、南はコースの内側の壁、西は駐車場までの、道と壁に囲まれた所
BASIN = [(684, 154), (706, 151.5), (730, 147.5), (748, 141.5), (756, 143), (757, 148), (764, 158), (771, 168), (778, 178),
         (785, 187), (793, 196), (801, 206), (808, 215), (803, 228), (798, 245), (793, 262), (783, 276), (768, 284), (751, 285),
         (691, 246.5), (685, 244.5), (662, 240), (660, 198), (683, 197)]
# 水面（航空写真の泥の色の範囲。写真の日は水が抜けていたが、池として水を張る）
POND = [(698, 166), (715, 160), (745, 158), (762, 163), (768, 172), (766, 188), (760, 196), (775, 205), (790, 212), (793, 228),
        (789, 248), (778, 264), (765, 274), (752, 276), (735, 269), (712, 259), (695, 250), (690, 236), (689, 215), (690, 195),
        (693, 178)]
LOT_W = [(641, 154), (681, 153), (681.5, 196), (644, 196)]            # 池の西の駐車場（白線の区画）
LOT_W_LAYOUT = ((0.0, 1.0), (681.5, 153.0), "SASSASS")       # 区画の列は南北（航空写真の白線）。東の端から西へ
LOT_P = [(602, 104), (636, 72), (668, 111), (694, 145), (689, 148.5), (668, 149.5), (648, 146.5), (636, 141), (606, 108)]  # チームオフィスの南西
LOT_P_LAYOUT = ((0.637, 0.771), (634.9, 73.23), "ASSASSASS")   # チームオフィスに沿った列（西のオフィスの南西の面から）
# パドックの舗装（ピットビルの裏〜チームオフィス〜センターハウスのまわり。ピットビルの形は除く）
PAVED = [(566, 62), (598, 35), (612, 10), (619, -8), (650, 33), (724, 125.5), (729, 131), (718, 141.5), (706, 149), (694, 150.5),
         (683, 151.5), (668, 152), (648, 151), (636, 146), (604, 109), (590, 93), (576, 77)]
PIT_REAR = ((650.0, 31.0), (726.0, 124.0))   # ピットビルの裏（パドック側）の面の線
PIT_REAR_NW = ((566.0, -69.0), (646.0, 26.0))  # その北西の続き（センターハウスの北）
NORTH_HUT = ((735.0, 150.5), (0.98, -0.2), (15.0, 3.6, 6.0))           # 池の北の道の脇の平屋（中心・向き・大きさ）
# 池の東の岸（医務室の前の道と池のあいだ）。航空写真では背の高い木が切れ目なく並び、A 席からの動画でも池は木に隠れて見えない。
# ここだけ木を密に・高く植える（ほかの岸は C 席から池が見えるよう、今までどおりまばら）
EAST_BANK = [(745, 128), (840, 128), (840, 300), (760, 300), (783, 262), (791, 236), (788, 214), (770, 204), (760, 192), (764, 166)]
TENT_CABINS = [((664.0, 196.0), (0.0, 1.0)), ((664.5, 203.0), (0.0, 1.0))]  # 駐車場の南の白い箱（航空写真の白い物）

COLORS = {
    # 地面
    "grass": ("#7d9850", 0.0, 1.0),
    "scrub": ("#66803f", 0.0, 1.0),
    "bank": ("#a48f68", 0.0, 1.0),
    "water": ("#4c6b68", 0.0, 0.25),
    "paving": ("#8f9395", 0.0, 0.95),        # パドックの舗装（航空写真の明るい灰色）
    # 建物
    "wall": ("#eef0ee", 0.0, 0.85),
    "wall2": ("#d9dcda", 0.0, 0.9),          # 腰壁・倉庫
    "roof": ("#c9cdce", 0.3, 0.5),           # かまぼこ屋根（金属）
    "roof_flat": ("#b9bdbd", 0.0, 0.9),
    "parapet": ("#e3e6e4", 0.0, 0.85),
    "unit": ("#a7adb0", 0.2, 0.6),           # 屋上の設備
    "dark": ("#2e3439", 0.1, 0.6),
    # 車・トレーラー（model_turn1.vehicle と同じ名前）
    "car_white": ("#e9eaea", 0.2, 0.4),
    "car_silver": ("#a9adb1", 0.5, 0.35),
    "car_dark": ("#2b2f35", 0.3, 0.4),
    "car_blue": ("#2f5a8f", 0.3, 0.4),
    "car_red": ("#a3262c", 0.3, 0.4),
    "glass": ("#1d252c", 0.1, 0.2),
    "box_blue": ("#2c6fb5", 0.1, 0.6),
    "navy": ("#1f2a44", 0.2, 0.5),           # チームのトレーラー（架空の色）
    "teal": ("#167a6a", 0.2, 0.5),
    "chassis": ("#3a3d40", 0.3, 0.6),
    # 木・葦
    "trunk": ("#7a6a55", 0.0, 1.0),
    "bush": ("#56732f", 0.0, 1.0),
    "bush2": ("#6b8a3a", 0.0, 1.0),
    "bush3": ("#4a6530", 0.0, 1.0),
    "reed": ("#7f9a45", 0.0, 1.0),
    "reed2": ("#a2a35c", 0.0, 1.0),
}
FLAT = ("grass", "scrub", "bank", "water", "paving")
CAR_COLORS = ("car_white", "car_white", "car_silver", "car_silver", "car_dark", "car_blue", "car_red")
SIGN_CELL = signs.GARAGE_CELLS[11]           # 東のチームオフィスの南東の端の緑の看板（架空の名前）


# ── 画像（窓・シャッター） ──
def jpeg(im, q=88):
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=q)
    return buf.getvalue()


def window_image():
    """窓の帯 1 枚分（横 3m・縦 1 帯）：暗いガラスを白い縦の枠で 2 枚に分け、上に横の枠"""
    w, h = 128, 96
    im = Image.new("RGB", (w, h), (60, 76, 88))
    d = ImageDraw.Draw(im)
    for y in range(h):     # 上ほど明るい（空の映り込み）
        c = int(52 + 40 * (1 - y / h))
        d.line([(0, y), (w, y)], fill=(c, c + 14, c + 24))
    for x in (0, w // 2):
        d.rectangle([x, 0, x + 4, h], fill=(222, 226, 226))
    d.rectangle([0, 0, w, 5], fill=(222, 226, 226))
    d.rectangle([0, h - 4, w, h], fill=(200, 205, 206))
    return jpeg(im)


def curtain_image():
    """全面ガラス（センターハウスの丸い側）：細い縦の枠を細かく"""
    w, h = 128, 128
    im = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(im)
    for y in range(h):
        c = int(70 + 50 * (1 - y / h))
        d.line([(0, y), (w, y)], fill=(c - 6, c + 12, c + 20))
    for x in range(0, w, 32):
        d.rectangle([x, 0, x + 2, h], fill=(205, 212, 214))
    d.rectangle([0, h // 2, w, h // 2 + 1], fill=(170, 180, 184))
    return jpeg(im)


def shutter_image():
    """シャッター（横の筋の入った明るい灰色）と、まわりの枠"""
    w, h = 128, 128
    im = Image.new("RGB", (w, h), (206, 210, 211))
    d = ImageDraw.Draw(im)
    for y in range(6, h, 6):
        d.line([(0, y), (w, y)], fill=(176, 181, 183))
    d.rectangle([0, 0, 5, h], fill=(150, 156, 158))
    d.rectangle([w - 6, 0, w, h], fill=(150, 156, 158))
    d.rectangle([0, 0, w, 7], fill=(140, 146, 148))
    return jpeg(im)


def trailer_side_image():
    """トランスポーターの横の面：白地に、架空の色の帯（下の方）"""
    w, h = 256, 64
    im = Image.new("RGB", (w, h), (238, 239, 238))
    d = ImageDraw.Draw(im)
    d.rectangle([0, h - 18, w, h - 10], fill=(31, 42, 68))
    d.rectangle([0, h - 10, w, h], fill=(22, 122, 106))
    return jpeg(im)


# ── 建物 ──
def ring_of(poly):
    pg = shapely.orient_polygons(poly)
    return np.array(pg.exterior.coords)[:-1]


def outward(a, b):
    L = float(np.hypot(*(b - a)))
    return np.array([b[1] - a[1], -(b[0] - a[0])]) / L, L


def walls(B, poly, base, top, mat="wall"):
    """多角形の外周の壁（base〜top）"""
    pts = ring_of(poly)
    for k in range(len(pts)):
        a, b = pts[k], pts[(k + 1) % len(pts)]
        if np.hypot(*(b - a)) < 0.05:
            continue
        n, _ = outward(a, b)
        B.quad(mat, [a[0], base, a[1]], [b[0], base, b[1]], [b[0], top, b[1]], [a[0], top, a[1]], [n[0], 0, n[1]])


def bands(B, poly, ground, rule, step=3.0, out=0.05):
    """外周の壁に貼る帯（窓・シャッター）。rule(辺の番号, 辺の長さ, 外向き) → [(下, 上, 材質), …]（高さは絶対値）。
    辺を step m ごとに分け、帯の下が地面より 0.3m 以上上にある所だけ貼る（斜面で地面に埋まる所は描かない）"""
    pts = ring_of(poly)
    for k in range(len(pts)):
        a, b = pts[k], pts[(k + 1) % len(pts)]
        if np.hypot(*(b - a)) < 0.8:
            continue
        n, L = outward(a, b)
        m = max(1, int(round(L / step)))
        for y0, y1, mat in rule(k, L, n):
            for i in range(m):
                p0, p1 = a + (b - a) * i / m, a + (b - a) * (i + 1) / m
                g = max(float(ground.surface(*p0)), float(ground.surface(*p1)))
                if y0 < g + 0.3:
                    continue
                q0, q1 = p0 + n * out, p1 + n * out
                B.textured_quad(mat, [q0[0], y0, q0[1]], [q1[0], y0, q1[1]], [q1[0], y1, q1[1]], [q0[0], y1, q0[1]],
                                (0.0, 0.0, 1.0, 1.0), [n[0], 0, n[1]])


def flat_roof(B, poly, top, parapet=0.5, inset=0.35, roof_mat="roof_flat"):
    """平らな屋上：外周の上に低い立ち上がり（パラペット）、内側の床は少し下"""
    pg = shapely.orient_polygons(poly)
    walls(B, pg, top, top + parapet, "parapet")
    inner = pg.buffer(-inset, join_style="mitre")
    for t in shapely.constrained_delaunay_triangles(inner).geoms:
        c = np.array(t.exterior.coords)[:3]
        B.add(roof_mat, [[[x, top + 0.05, z] for x, z in c]], [0, 1, 0])
    # パラペットの上と内側
    ring = ring_of(pg)
    rin = ring_of(inner) if inner.geom_type == "Polygon" else None
    for t in shapely.constrained_delaunay_triangles(pg.difference(inner)).geoms:
        c = np.array(t.exterior.coords)[:3]
        B.add("parapet", [[[x, top + parapet, z] for x, z in c]], [0, 1, 0])
    if rin is not None:
        for k in range(len(rin)):
            a, b = rin[k], rin[(k + 1) % len(rin)]
            n, _ = outward(a, b)
            B.quad("parapet", [a[0], top, a[1]], [b[0], top, b[1]], [b[0], top + parapet, b[1]], [a[0], top + parapet, a[1]],
                   [-n[0], 0, -n[1]])
    return ring


def rect_axes(corners):
    """4 つの角の長方形 → 中心, 長い辺の向き u, 短い辺の向き v, 長さ, 幅"""
    p = np.asarray(corners, dtype=np.float64)
    e1, e2 = p[1] - p[0], p[2] - p[1]
    if np.hypot(*e1) < np.hypot(*e2):
        e1, e2 = e2, e1
    L, W = float(np.hypot(*e1)), float(np.hypot(*e2))
    return p.mean(0), e1 / L, e2 / W, L, W


def barrel_roof(B, c, u, v, L, W, y, rise, over=0.6, n=10):
    """かまぼこ形の屋根（長い辺 u に沿って、幅 v の方向に弧）。y＝壁の上端。妻（両端）の壁も作る"""
    hw = W / 2 + over
    s = np.linspace(-hw, hw, n + 1)
    h = y + rise * (1 - (s / hw) ** 2)
    up = np.array([0.0, 1.0, 0.0])
    U, V = np.array([u[0], 0, u[1]]), np.array([v[0], 0, v[1]])
    C3 = np.array([c[0], 0, c[1]])
    ends = (-(L / 2 + over), L / 2 + over)
    for i in range(n):
        p = [C3 + V * s[i] + U * ends[0] + up * h[i], C3 + V * s[i + 1] + U * ends[0] + up * h[i + 1],
             C3 + V * s[i + 1] + U * ends[1] + up * h[i + 1], C3 + V * s[i] + U * ends[1] + up * h[i]]
        nrm = up * (s[i + 1] - s[i]) - V * (h[i + 1] - h[i])
        B.quad("roof", *p, nrm)
        B.quad("roof", *[q - up * 0.12 for q in p], -nrm)          # 軒の裏
        for e, sgn in ((ends[0], -1), (ends[1], 1)):                  # 屋根の端の厚み
            a, b = C3 + V * s[i] + U * e, C3 + V * s[i + 1] + U * e
            B.quad("roof", a + up * (h[i] - 0.12), b + up * (h[i + 1] - 0.12), b + up * h[i + 1], a + up * h[i], U * sgn)
    for k, sgn in ((0, -1), (n, 1)):                                  # 軒先の厚み
        a, b = C3 + V * s[k] + U * ends[0], C3 + V * s[k] + U * ends[1]
        B.quad("roof", a + up * (h[k] - 0.12), b + up * (h[k] - 0.12), b + up * h[k], a + up * h[k], V * sgn)
    # 妻の壁（壁の上端から屋根の下まで）
    sw = np.linspace(-W / 2, W / 2, n + 1)
    hw_ = y + rise * (1 - (sw / hw) ** 2) - 0.1
    for e, sgn in ((-L / 2, -1), (L / 2, 1)):
        base = C3 + U * e
        for i in range(n):
            a, b = base + V * sw[i], base + V * sw[i + 1]
            B.quad("wall", a + up * y, b + up * y, b + up * hw_[i + 1], a + up * hw_[i], U * sgn)


def team_office(B, corners, ground, pit_line, sign=None):
    """チームオフィス：白い 2 階建て＋かまぼこ屋根。パドック（ピットビル）の側の 1 階はシャッター、ほかは窓の帯。
    斜面の低い側には下の階の窓。sign＝(南東の端に看板を付けるか)"""
    c, u, v, L, W = rect_axes(corners)
    poly = Polygon(corners)
    g = np.array([float(ground.surface(*p)) for p in corners])
    F = (g.max() + g.min()) / 2 + 0.5                 # 1 階の床（斜面の中ほど）
    top = F + 8.0
    walls(B, poly, g.min() - 0.5, top)
    a0, a1 = np.asarray(pit_line[0]), np.asarray(pit_line[1])
    pit_dir = (a1 - a0) / np.linalg.norm(a1 - a0)

    def rule(k, Lk, n):
        out = []
        facing_pit = Lk > W + 1 and float(n @ np.array([pit_dir[1], -pit_dir[0]])) > 0.7
        out.append((F + 0.15, F + 3.5, "shutter") if facing_pit else (F + 0.9, F + 3.1, "win"))
        out.append((F + 4.5, F + 6.9, "win"))
        out.append((F - 3.3, F - 1.1, "win"))           # 低い側だけ（地面より上の所だけ描かれる）
        return out
    bands(B, poly, ground, rule)
    # 1 階と 2 階の間の細い庇（窓の帯の上）
    for k, (y, d) in enumerate(((F + 4.1, 0.6),)):
        ring = ring_of(poly)
        for i in range(len(ring)):
            a, b = ring[i], ring[(i + 1) % len(ring)]
            n, Lk = outward(a, b)
            m = (a + b) / 2 + n * d / 2
            B.box("parapet", [m[0], y, m[1]], (Lk + d * 2, 0.18, d), (b - a) / Lk)
    barrel_roof(B, c, u, v, L, W, top, rise=1.7)
    # 南東の端（池の側）：ガラスの入口と緑の看板
    if sign is not None:
        ring = ring_of(poly)
        ends = []
        for i in range(len(ring)):
            a, b = ring[i], ring[(i + 1) % len(ring)]
            n, Lk = outward(a, b)
            if Lk < W + 1:
                ends.append((float(ground.surface(*((a + b) / 2))), a, b, n, Lk))
        _, a, b, n, Lk = min(ends, key=lambda e: e[0])  # 低い方の端
        q0, q1 = a + (b - a) * 0.15 + n * 0.06, a + (b - a) * 0.85 + n * 0.06
        B.textured_quad("sign", [q0[0], top - 1.6, q0[1]], [q1[0], top - 1.6, q1[1]], [q1[0], top - 0.4, q1[1]],
                        [q0[0], top - 0.4, q0[1]], signs.cell_uv(sign), [n[0], 0, n[1]])
    return poly


def center_house(B, corners, ground):
    """センターハウス：D の字（丸い側は全面ガラス、まっすぐな側は窓の帯）の 3 階建て、屋上に設備の箱"""
    poly = Polygon(corners)
    g = np.array([float(ground.surface(*p)) for p in corners])
    F = g.max() + 0.1
    top = F + 10.5
    walls(B, poly, g.min() - 0.5, top)

    def rule(k, Lk, n):
        if Lk < 9:                                        # 丸い側（短い辺が並ぶ）
            return [(F + 0.2, F + 3.6, "curtain"), (F + 4.0, F + 6.9, "curtain"), (F + 7.3, F + 10.0, "curtain")]
        return [(F + 0.8, F + 3.2, "win"), (F + 4.4, F + 6.6, "win"), (F + 7.7, F + 9.9, "win")]
    bands(B, poly, ground, rule, step=3.2)
    flat_roof(B, poly, top, parapet=0.8)
    # 屋上の設備（航空写真の東の四角い側の箱）
    rect = [p for p in corners[:3]]
    c = np.mean(rect, axis=0)
    u = np.asarray(corners[1]) - np.asarray(corners[0])
    u = u / np.linalg.norm(u)
    v = np.array([-u[1], u[0]])
    for du, dv, size in ((-6, 4, (6.0, 2.4, 3.5)), (3, 6, (4.0, 2.0, 4.0)), (6, -2, (3.0, 1.6, 3.0)), (-2, -3, (5.0, 1.2, 2.0))):
        p = c + u * du + v * dv
        B.box("unit", [p[0], top + 0.05 + size[1] / 2, p[1]], size, u, "nobottom")
    return poly


def simple_building(B, corners, ground, height, bands_rule, roof_mat="roof_flat", parapet=0.4):
    """平らな屋根の建物（OSM の輪郭）。高さは低い角の地面から"""
    poly = Polygon(corners)
    if not poly.is_valid:
        poly = poly.buffer(0)
    g = np.array([float(ground.surface(*p)) for p in poly.exterior.coords[:-1]])
    top = max(g.min() + height, g.max() + min(height, 2.5))
    walls(B, poly, g.min() - 0.5, top)
    bands(B, poly, ground, lambda k, Lk, n: bands_rule(k, Lk, n, g.min(), top))
    flat_roof(B, poly, top, parapet=parapet, roof_mat=roof_mat)
    return poly


# ── パドックの車 ──
def ground_y(ground, c, u, half):
    """長い車の下の地面：前後と中央の高い方（地面に埋まらないように）"""
    pts = [c - u * half, c, c + u * half]
    return max(float(ground.surface(*p)) for p in pts)


def transporter(B, c, u, ground, color):
    """チームのトランスポーター（運転台＋箱形のトレーラー、全長 16.5m）。u＝前の向き"""
    c, u = np.asarray(c, dtype=np.float64), np.asarray(u, dtype=np.float64)
    g = ground_y(ground, c, u, 8.0)
    cab = c + u * 7.0
    B.box(color if color != "car_white" else "car_dark", [cab[0], g + 1.85, cab[1]], (2.4, 2.9, 2.5), u, "nobottom")
    win = c + u * 8.2
    B.box("glass", [win[0], g + 2.5, win[1]], (0.06, 1.0, 2.3), u, "nobottom")
    tr = c - u * 1.2
    B.box("chassis", [tr[0], g + 0.75, tr[1]], (13.0, 0.9, 2.3), u, "nobottom")
    side = np.array([-u[1], u[0]])
    # 箱（上・前後は白、横の面は帯の絵）
    lo, hi, L, Wd = g + 1.2, g + 4.0, 13.6, 2.55
    f, b = tr + u * L / 2, tr - u * L / 2
    for sgn in (1, -1):
        o = side * Wd / 2 * sgn
        B.textured_quad("trailer_side" if color == "car_white" else color, [b[0] + o[0], lo, b[1] + o[1]], [f[0] + o[0], lo, f[1] + o[1]],
                        [f[0] + o[0], hi, f[1] + o[1]], [b[0] + o[0], hi, b[1] + o[1]], (0.0, 0.0, 1.0, 1.0), [side[0] * sgn, 0, side[1] * sgn])
    top_mat = "car_white" if color == "car_white" else color
    B.quad(top_mat, [f[0] + side[0] * Wd / 2, hi, f[1] + side[1] * Wd / 2], [f[0] - side[0] * Wd / 2, hi, f[1] - side[1] * Wd / 2],
           [b[0] - side[0] * Wd / 2, hi, b[1] - side[1] * Wd / 2], [b[0] + side[0] * Wd / 2, hi, b[1] + side[1] * Wd / 2], [0, 1, 0])
    for e, sgn in ((f, 1), (b, -1)):
        B.quad(top_mat, [e[0] + side[0] * Wd / 2, lo, e[1] + side[1] * Wd / 2], [e[0] - side[0] * Wd / 2, lo, e[1] - side[1] * Wd / 2],
               [e[0] - side[0] * Wd / 2, hi, e[1] - side[1] * Wd / 2], [e[0] + side[0] * Wd / 2, hi, e[1] + side[1] * Wd / 2], [u[0] * sgn, 0, u[1] * sgn])
    return 16.5


def motorhome(B, c, u, ground, color):
    """モーターホーム（大型のバス形、12.5m）：車体の上の方に暗い窓の帯"""
    c, u = np.asarray(c, dtype=np.float64), np.asarray(u, dtype=np.float64)
    g = ground_y(ground, c, u, 6.0)
    B.box(color, [c[0], g + 2.0, c[1]], (12.5, 3.4, 2.55), u, "nobottom")
    B.box("glass", [c[0], g + 2.55, c[1]], (11.6, 0.9, 2.6), u, "nobottom")
    f = c + u * 6.2
    B.box("glass", [f[0], g + 2.3, f[1]], (0.12, 1.6, 2.3), u, "nobottom")
    return 12.5


def cabin_stack(B, c, u, ground):
    """ホスピタリティの箱：白い箱を 2 段に積み、前（u に直角）はガラス。上に手すり"""
    c, u = np.asarray(c, dtype=np.float64), np.asarray(u, dtype=np.float64)
    g = ground_y(ground, c, u, 3.0)
    side = np.array([-u[1], u[0]])
    for lv in range(2):
        y = g + 0.15 + lv * 2.75
        B.box("car_white", [c[0], y + 1.35, c[1]], (6.0, 2.7, 2.6), u, "nobottom")
        q = c + side * 1.31
        B.box("glass", [q[0], y + 1.45, q[1]], (5.2, 1.7, 0.04), u, "nobottom")
    B.railing("parapet", c - u * 2.9 + side * 1.2, c + u * 2.9 + side * 1.2, g + 5.65, g + 5.65, height=1.0, every=1.45)
    return 6.0


def paddock_rows(B, allowed, ground, rng, line, rows):
    """ピットビルの裏の線（line）に沿って、横 lat の列に車を並べる。rows＝[(横の距離, 始め s, 終わり s, 種類の候補), …]"""
    a0, a1 = np.asarray(line[0]), np.asarray(line[1])
    u = (a1 - a0) / np.linalg.norm(a1 - a0)
    m = np.array([-u[1], u[0]])
    if (np.array([660.0, 80.0]) - a0) @ m < 0:          # 横の向きをチームオフィスの側にそろえる
        m = -m
    prep = shapely.prepared.prep(allowed)
    n = 0
    for lat, s0, s1, kinds in rows:
        s = s0
        while s < s1:
            kind = kinds[int(rng.integers(len(kinds)))]
            if kind is None:                                # 空ける（通り道）
                s += 8.0
                continue
            length = {"transporter": 16.5, "motorhome": 12.5, "cabin": 6.0}[kind]
            c = a0 + u * (s + length / 2) + m * lat
            fwd = u if rng.random() < 0.5 or kind != "transporter" else -u
            half_w = 1.4
            fp = Polygon([c - u * length / 2 - m * half_w, c + u * length / 2 - m * half_w, c + u * length / 2 + m * half_w,
                          c - u * length / 2 + m * half_w])
            if prep.contains(fp) and rng.random() < 0.88:
                if kind == "transporter":
                    transporter(B, c, fwd, ground, str(rng.choice(["car_white", "car_white", "car_white", "navy", "teal", "car_dark"])))
                elif kind == "motorhome":
                    motorhome(B, c, u, ground, str(rng.choice(["car_white", "car_white", "car_dark", "navy"])))
                else:
                    cabin_stack(B, c, u, ground)
                n += 1
            s += length + rng.uniform(1.2, 2.6)
    return n


# ── 木 ──
def blob(B, rng, center, rx, ry, mat):
    """ゆがめた丸い形（八面体を 1 回細かくする）。木の葉のかたまり"""
    v = np.array([[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]], dtype=np.float64)
    faces = [(0, 2, 4), (4, 2, 1), (1, 2, 5), (5, 2, 0), (4, 3, 0), (1, 3, 4), (5, 3, 1), (0, 3, 5)]
    verts, tris, mid = list(v), [], {}

    def m(a, b):
        key = (min(a, b), max(a, b))
        if key not in mid:
            p = verts[a] + verts[b]
            verts.append(p / np.linalg.norm(p))
            mid[key] = len(verts) - 1
        return mid[key]
    for a, b, c_ in faces:
        ab, bc, ca = m(a, b), m(b, c_), m(c_, a)
        tris += [(a, ab, ca), (ab, b, bc), (ca, bc, c_), (ab, bc, ca)]
    verts = np.array(verts) * (1 + rng.uniform(-0.15, 0.15, (len(verts), 1)))
    pos = verts * [rx, ry, rx * rng.uniform(0.8, 1.2)] + center
    tri = pos[np.array(tris)]
    B.add(mat, tri, tri.mean(1) - center)


def tree(B, rng, c, ground, h):
    g = float(ground.surface(*c))
    B.box("trunk", [c[0], g + h * 0.22, c[1]], (0.3, h * 0.48, 0.3), (1, 0), "nobottom")
    mat = ("bush", "bush2", "bush3")[rng.integers(3)]
    blob(B, rng, np.array([c[0], g + h * 0.62, c[1]]), h * rng.uniform(0.28, 0.36), h * 0.36, mat)


def bush(B, rng, c, ground, size):
    g = float(ground.surface(*c))
    mat = ("bush", "bush2", "bush3")[rng.integers(3)]
    blob(B, rng, np.array([c[0], g + size * 0.45, c[1]]), size, size * rng.uniform(0.55, 0.75), mat)


def plant(B, area, mask, ground, rng, every, p_tree, p_bush, heights=(4.5, 7.5), p_tree_light=0.0):
    """area の中に、mask（濃い緑）の所は木を、それ以外はまばらに植え込みを置く。
    heights＝木の高さの範囲、p_tree_light＝濃い緑でない所にも木を置く割合"""
    xs, zs, dk = mask
    inner = area.buffer(-1.0)
    if inner.is_empty:
        return 0, 0
    prep = shapely.prepared.prep(inner)
    minx, minz, maxx, maxz = inner.bounds
    nt = nb = 0
    for x in np.arange(minx, maxx, every):
        for z in np.arange(minz, maxz, every):
            p = np.array([x, z]) + rng.uniform(-every * 0.4, every * 0.4, 2)
            if not prep.contains(Point(*p)):
                continue
            i, j = int((p[1] - zs[0])), int((p[0] - xs[0]))
            dark = 0 <= i < dk.shape[0] and 0 <= j < dk.shape[1] and dk[i, j]
            r = rng.random()
            if r < (p_tree if dark else p_tree_light):
                tree(B, rng, p, ground, rng.uniform(*heights))
                nt += 1
            elif r < (p_bush if dark else p_bush * 0.25):
                bush(B, rng, p, ground, rng.uniform(1.0, 2.0))
                nb += 1
    return nt, nb


# ── 組み立て ──
def footprint(st, bid):
    return next(b for b in st["buildings"] if str(b["id"]) == bid)["footprint"]


def grid_slots(poly, along, start, pattern="SSA", stall=2.5, depth=5.0, aisle=6.5):
    """区画を並べる：along＝通路の向き（区画は通路に沿って stall m おき）、start＝並べ始める点。
    通路に直角な向きに pattern（S＝区画の列 depth m、A＝通路 aisle m）をくり返す。
    多角形の中に収まる区画だけ。返り値：[(区画の中心, 車の向き（通路に直角）), …]"""
    a = np.asarray(along, dtype=np.float64)
    a = a / np.linalg.norm(a)
    d = np.array([-a[1], a[0]])
    start = np.asarray(start, dtype=np.float64)
    pts = np.array(poly.exterior.coords) if poly.geom_type == "Polygon" else np.vstack([np.array(g.exterior.coords) for g in poly.geoms])
    qa, qd = (pts - start) @ a, (pts - start) @ d
    inside = shapely.prepared.prep(poly.buffer(-0.3))
    out, x = [], 0.0
    while x < qd.max():
        for ch in pattern:
            if ch == "A":
                x += aisle
                continue
            for y in np.arange(np.floor(qa.min() / stall) * stall, qa.max(), stall):
                c = start + d * (x + depth / 2) + a * (y + stall / 2)
                rect = Polygon([c - a * stall / 2 - d * depth / 2, c + a * stall / 2 - d * depth / 2,
                                c + a * stall / 2 + d * depth / 2, c - a * stall / 2 + d * depth / 2])
                if inside.contains(rect):
                    out.append((c, d))
            x += depth
    return out, a


def lot_lines(poly, slots, a):
    """駐車場の路面の絵：灰色の舗装に区画の白線（区画の両わき、車の向きに 5m）。1m に 4 画素"""
    x0, z0, x1, z1 = [float(np.floor(v)) for v in poly.bounds]
    x1, z1 = x1 + 1, z1 + 1
    k = 4
    W, H = int((x1 - x0) * k), int((z1 - z0) * k)
    rng = np.random.default_rng(5)
    base = np.array([118, 122, 125]) + rng.normal(0, 3, (H, W, 1))
    im = Image.fromarray(base.clip(0, 255).astype(np.uint8))
    dr = ImageDraw.Draw(im)
    P = lambda q: ((q[0] - x0) * k, (q[1] - z0) * k)
    for c, d in slots:
        for sgn in (-1, 1):
            q = c + a * 1.25 * sgn
            dr.line([P(q - d * 2.5), P(q + d * 2.5)], fill=(224, 224, 216), width=2)
    return jpeg(im, 82), (x0, z0, x1, z1)


def lot(B, poly, layout, ground, rng, name, fill=0.62):
    """白線の駐車場：区画の線を描いた路面と、区画に置く車（fill の割合）"""
    slots, a = grid_slots(poly, *layout)
    jpg, bounds = lot_lines(poly, slots, a)
    cars = 0
    for c, d in slots:
        if rng.random() > fill:
            continue
        kind = "van" if rng.random() < 0.15 else "car"
        color = str(rng.choice(CAR_COLORS)) if kind == "car" else "car_white"
        vehicle(B, kind, c, d if rng.random() < 0.5 else -d, ground, color)
        cars += 1
    drape_textured(B, name, poly, ground, bounds, LIFT + 0.03)
    return jpg, cars


def build():
    st = json.loads((C.OUT / "structures.json").read_text(encoding="utf-8"))
    ground = Ground()
    ortho = Ortho()
    rng = np.random.default_rng(11)
    B = Builder(up=FLAT)

    fp = {bid: footprint(st, bid) for bid in [*REPLACES, PIT]}
    pit = Polygon(fp[PIT]).buffer(0)

    # 建物
    houses = []
    houses.append(team_office(B, fp[TEAM_W], ground, PIT_REAR))
    houses.append(team_office(B, fp[TEAM_E], ground, PIT_REAR, sign=SIGN_CELL))
    houses.append(center_house(B, fp[CENTER_HOUSE], ground))

    def med_rule(k, Lk, n, g0, top):
        return [(g0 + 0.9, g0 + 2.7, "win"), (top - 2.9, top - 1.0, "win")] if Lk > 4 else []
    houses.append(simple_building(B, fp[MEDICAL], ground, 6.5, med_rule))

    def store_rule(k, Lk, n, g0, top):
        return [(top - 4.1, top - 0.9, "shutter")] if Lk > 20 else []
    houses.append(simple_building(B, fp[STORE], ground, 4.5, store_rule, parapet=0.3))
    houses.append(simple_building(B, fp[HUT], ground, 3.0, lambda *a: [], parapet=0.2))
    # 池の北の平屋
    (hx, hz), hu, (hl, hh, hd) = NORTH_HUT
    hu = np.array(hu) / np.linalg.norm(hu)
    hv = np.array([-hu[1], hu[0]])
    c = np.array([hx, hz])
    hut = Polygon([c - hu * hl / 2 - hv * hd / 2, c + hu * hl / 2 - hv * hd / 2, c + hu * hl / 2 + hv * hd / 2, c - hu * hl / 2 + hv * hd / 2])
    houses.append(simple_building(B, list(hut.exterior.coords)[:-1], ground, hh,
                                  lambda k, Lk, n, g0, top: [(top - 2.6, top - 1.0, "win")] if Lk > 10 else [], parapet=0.3))
    for (x, z), d in TENT_CABINS:
        vehicle(B, "cabin", np.array([x, z]), np.array(d), ground, "car_white")
    buildings = unary_union(houses)

    # 地面：パドックの舗装・駐車場
    lot_w, lot_p = Polygon(LOT_W), Polygon(LOT_P).difference(buildings.buffer(1.2))
    paved = Polygon(PAVED).difference(pit.buffer(0.3)).difference(buildings).difference(lot_p)
    drape(B, "paving", paved, ground)
    lot_w_jpg, cars_w = lot(B, lot_w, LOT_W_LAYOUT, ground, rng, "lot_w", 0.45)
    lot_p_jpg, cars_p = lot(B, lot_p, LOT_P_LAYOUT, ground, rng, "lot_p", 0.7)

    # パドックの車（ピットビルの裏に沿って 2 列。チームオフィスの側の列は、オフィスの前を空けて）
    allowed = Polygon(PAVED).difference(pit.buffer(1.2)).difference(buildings.buffer(1.5))
    rows = [(4.3, 2, 118, ["transporter", "transporter", "motorhome"]),
            (10.0, 26, 112, ["motorhome", "cabin", "transporter", None]),
            (17.2, 4, 118, ["transporter", "motorhome", "cabin", "cabin"])]
    paddock = paddock_rows(B, allowed, ground, rng, PIT_REAR, rows)
    paddock += paddock_rows(B, allowed, ground, rng, PIT_REAR_NW, [(4.3, 55, 125, ["transporter", "transporter", "motorhome"]),
                                                                   (10.0, 60, 125, ["motorhome", "transporter", None])])

    # 池のくぼみ：水面・岸の土・草むら（濃い緑）・芝生、木と植え込み・葦
    basin = Polygon(BASIN).buffer(0)
    pond = Polygon(POND).buffer(0).intersection(basin.buffer(-1.0))
    xs, zs, img = ortho.grid(640, 140, 820, 300, 1.0)
    mx, mn, m = img.max(-1), img.min(-1), img.mean(-1)
    sat = (mx - mn) / np.maximum(mx, 1)
    green = (img[..., 1] >= img[..., 0]) & (sat > 0.08) & (m < 135)
    dark = ndimage.binary_closing(ndimage.binary_opening(green, iterations=1), iterations=2)
    bank = pond.buffer(2.5).difference(pond).intersection(basin)
    land = basin.difference(pond.buffer(2.5)).difference(lot_w.buffer(0.5))
    scrub = mask_polygon(dark, xs, zs, 1.0, 20).buffer(0.8).buffer(-1.2).simplify(0.6).intersection(land)
    grass = land.difference(scrub)
    drape(B, "water", pond, ground, LIFT + 0.02)
    drape(B, "bank", bank, ground)
    drape(B, "scrub", scrub, ground)
    drape(B, "grass", grass, ground)
    mask = (xs, zs, dark)
    east = land.intersection(Polygon(EAST_BANK).buffer(0))
    trees, bushes = plant(B, land.difference(east), mask, ground, rng, 4.2, 0.45, 0.45)
    t2, b2 = plant(B, east, mask, ground, rng, 3.0, 0.95, 0.4, heights=(7.0, 11.5), p_tree_light=0.6)
    trees, bushes = trees + t2, bushes + b2
    # センターハウスの南の植え込みの木（航空写真）
    for p in ((597, 84), (604, 90), (611, 86), (589, 80)):
        tree(B, rng, np.array(p, dtype=np.float64), ground, rng.uniform(5.0, 7.0))
        trees += 1
    n_reeds = reeds(B, pond, ground, rng, pond.centroid.y)

    glb = Glb()
    mats = {k: glb.material(k, srgb_to_linear(c), metallic=m_, roughness=r) for k, (c, m_, r) in COLORS.items()}
    mats["win"] = glb.material("win", image=window_image(), roughness=0.25, unlit=False)
    mats["curtain"] = glb.material("curtain", image=curtain_image(), roughness=0.2, unlit=False)
    mats["shutter"] = glb.material("shutter", image=shutter_image(), roughness=0.7, unlit=False)
    mats["trailer_side"] = glb.material("trailer_side", image=trailer_side_image(), roughness=0.5, unlit=False)
    atlas, _ = signs.atlas_jpeg()
    mats["sign"] = glb.material("sign", image=atlas, roughness=0.6, unlit=False)
    mats["lot_w"] = glb.material("lot_w", image=lot_w_jpg, roughness=0.95, unlit=False)
    mats["lot_p"] = glb.material("lot_p", image=lot_p_jpg, roughness=0.95, unlit=False)
    counts = B.triangle_count()
    B.rename(mats)
    B.to_glb(glb, MODEL_ID)
    info = {"pond": pond.area, "scrub": scrub.area, "grass": grass.area, "paved": paved.area, "trees": trees, "bushes": bushes,
            "reeds": n_reeds, "cars": cars_w + cars_p, "paddock": paddock}
    return glb, counts, info


def register():
    path = C.OUT / "models" / "models.json"
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"models": []}
    entry = {"id": MODEL_ID, "name": NAME, "file": f"{MODEL_ID}.glb", "replaces": REPLACES, "near": NEAR}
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
    glb, counts, info = build()
    out = C.OUT / "models" / f"{MODEL_ID}.glb"
    out.parent.mkdir(parents=True, exist_ok=True)
    glb.write(out)
    register()
    print(f"{NAME}: 三角形 {sum(counts.values())}（{', '.join(f'{k} {v}' for k, v in sorted(counts.items(), key=lambda kv: -kv[1]))}）")
    print(f"池 {info['pond']:.0f}m²  草むら {info['scrub']:.0f}m²  芝生 {info['grass']:.0f}m²  舗装 {info['paved']:.0f}m²  "
          f"木 {info['trees']}  植え込み {info['bushes']}  葦 {info['reeds']}  車 {info['cars']}  パドックの車 {info['paddock']}  "
          f"{out}  {out.stat().st_size // 1024}KB")


if __name__ == "__main__":
    main()
