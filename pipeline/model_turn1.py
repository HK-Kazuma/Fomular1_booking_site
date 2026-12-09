"""⑯ 1・2コーナー（ホームストレートの先のヘアピンのような U 字）：.glb に書き出す。

  python model_turn1.py   # → web/assets/models/turn1.glb、models.json に登録

航空写真・写真から（中心線の点 90〜240。コーナーの外側が横の距離の ＋。内側は 104〜202。
その手前の内側はピット出口のレーンの合流で、model_pit_exit.py（芝生）・model_pit_infield.py（看板の壁・駐車場）が描く）：
  外側 … コースの縁に赤白の縁石、その外に緑に塗った舗装（約3.5m）、アスファルトの逃げ場（最大約15m）、その先は砂（ダート）。
         壁（OSM の壁の位置）の前に白いタイヤを積んだ壁、壁の上に金網（黒い支柱）。コーナーの前後は芝生
  B 席の前（写真から） … 金網の裏にアスファルトの通路、芝生の斜面（電柱と電線）、青緑の手すりを載せたコンクリートの壁、
         コンクリートの歩道、1階席（B1）の最前列の前に青緑の板の柵（2階席の前は model_b_stand.py）
  C 席の前 … C 席の始まり（点 156）から先は、コースの縁から金網まで広い芝生（C 席からの写真。航空写真の金網の影の線まで）。
         金網の裏に通路（B 席の前から続く）、スタンドの前に緑の低い柵。通路にスピーカーの柱。
         スタンドの北の端の斜めの所の前も芝生（C_NORTH。点 240 から先は model_d_stand_front.py）
  内側 … コースの縁に黄と黒の縞、芝生、看板つきの壁と金網、管理用の道。点 178〜228（C 席から見える所）の壁は
         看板ではなくコース側に赤・白・緑の帯（C 席からの写真。D 席の前の壁に続く）。
         壁の裏（点 202〜262）は道と、池の岸（model_paddock.py の BASIN）までの芝生。
         その内側は池（航空写真の水の色から形を取った）と、まわりの土手・葦・草むら・植え込み。芝生に立てる看板
  池のまわり（B 席からの写真） … 北西の駐車場（航空写真の白線から区画を描き、列に車を並べる）、
         南西の舗装の広場（トラック・コンテナ・事務所の箱）、大きな画面、スピーカーの柱、池の南の芝生に黄色い箱
この範囲の自動の金網・OSM の壁・道路・縁石（structures.js・surroundings.js・track.js）は
models.json の replacesFence・replacesKerbs で隠す。
看板の名前はすべて架空（signs.py）。
"""
import io
import json

import numpy as np
import shapely
import shapely.prepared
from PIL import Image, ImageDraw
from scipy import ndimage
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

import config as C
import signs
from blender_ref import Ground
from glb import Builder, Glb, srgb_to_linear
from model_a_stand_front import bar, frames, low_fence
from model_stand_front import LIFT, WALL_T, Strip, chain_link_png, wall_and_fence

MODEL_ID = "turn1"
NAME = "1・2コーナー（池・芝生・砂・縁石）"
FROM, TO = 90, 240
IN_FROM = 104               # 内側（池の側）を描く範囲の始め。その手前はピット出口のレーンの合流（model_pit_infield.py・model_pit_exit.py）
IN_TO = 228                 # 内側（池の側）の芝生・壁・道を描く範囲の終わり。この先は model_d_stand_front.py
IN_LAND = 202               # 内側の土地（池・駐車場）の形はここまで（この先の壁の裏はパドック・ピット出口の内側のモデル）
BELT_FROM = 178             # 内側の壁：ここから先は看板ではなく、コース側に赤・白・緑の帯（C 席からの写真。D 席の前の壁に続く）

# 壁の位置（中心線から。点の番号 → 横の距離 m）。OSM の壁と航空写真から。間は直線で補う
OUTER_WALL = [(90, 15.5), (108, 15.5), (114, 22), (118, 32.5), (126, 32), (130, 33.5), (134, 35.5), (138, 38.5),
              (142, 40.5), (146, 43), (150, 43), (154, 41.5), (158, 35.5), (162, 24.5), (166, 20.5), (170, 27),
              (174, 34.3), (177, 37.6), (180, 40.7), (183, 43.8), (186, 46.9), (189, 50), (192, 53.2), (195, 56.3),
              (198, 57), (210, 57.5), (222, 57.5), (226, 56.5), (228, 54.5), (230, 49.5), (232, 46), (234, 39),
              (236, 31.5), (238, 26), (240, 23.5)]   # 195 から先は OSM に無いので、航空写真の金網の影の線から
INNER_WALL = [(90, 17.5), (104, 17.5), (110, 16), (114, 15), (118, 14), (122, 13.2), (126, 12.8), (130, 12.5), (134, 11.8),
              (138, 11.3), (142, 13.5), (146, 19), (150, 25), (154, 27), (162, 27), (166, 25.5), (170, 22),
              (174, 18), (178, 15.5), (182, 14.5), (202, 14.5), (210, 14.8), (214, 15.5), (218, 16.5), (220, 17.5),
              (222, 19), (224, 21), (226, 23.5), (228, 26.5)]   # 202 から先は航空写真の白い壁の線から
PAINT = (118, 178)          # 外側の緑の舗装（この間は砂、前後は芝生）
PAINT_W = 3.5
# 緑の舗装の外のアスファルトの逃げ場の幅（点の番号 → m。航空写真の濃い灰色。その先が砂）
RUNOFF = [(90, 0), (124, 0), (128, 4), (132, 8), (136, 12), (140, 14), (150, 15), (156, 14), (160, 9), (164, 5),
          (168, 2), (170, 0), (202, 0)]
TYRES = (116, 176)          # 外側の壁の前のタイヤ
TYRE_D, TYRE_H, TYRE = 1.8, 1.0, 0.6   # タイヤの壁の奥行き・高さ、タイヤ1本の直径
KERB_OUT = (100, 186)       # 外側の赤白の縁石
STRIPE_IN = (106, 176)      # 内側の黄と黒の縞
KERB_W, STRIPE_W = 1.2, 0.9
ROAD_W = 5.0                # 内側の管理用の道
LAWN = 156                  # 外側：ここから先は砂ではなく芝生（C 席の前。C 席からの写真）
PATH = (128, 240)           # 外側の金網の裏の通路（B 席の前から C 席の前まで）
PATH_W = [(128, 3.5), (164, 3.5), (172, 5.0), (240, 5.0)]   # 通路の幅（点の番号 → m）
C_LOW_H = 1.2               # C 席の前の低い柵の高さ
B_WALK_W = 2.6              # B 席の最前列の前のコンクリートの歩道の幅
B_WALL_H = 0.9              # 歩道の端の壁の高さ（上に青緑の手すり）
C_SPEAKERS = (192, 220)     # C 席の前の通路に立てるスピーカーの柱（点の番号）
B_POLES = (132, 143, 154, 165)   # B 席の前の電柱（コンクリートの柱。通路とスタンドのあいだの芝生の斜面。B 席の写真から）
POLE_H = 13.0
NEAR = 900                  # カメラがこの距離より近いときだけ読む・見せる（遠くは自動の金網・縁石）
BOARDS_AT = [(124, 0), (138, 1), (152, 0), (166, 1)]   # 内側の芝生に立てる看板（点の番号, 看板の番号）

COLORS = {
    "grass": ("#7d9850", 0.0, 1.0),
    "scrub": ("#66803f", 0.0, 1.0),
    "dirt": ("#b9a27c", 0.0, 1.0),
    "paint": ("#22a07a", 0.0, 0.8),
    "concrete": ("#bfc2bd", 0.0, 0.95),
    "road": ("#6b7074", 0.0, 0.95),
    "bank": ("#a48f68", 0.0, 1.0),
    "water": ("#4c6b68", 0.0, 0.25),
    "yellow": ("#f2c300", 0.0, 0.8),
    "black": ("#1c1f22", 0.0, 0.8),
    "belt_red": ("#c42a36", 0.0, 0.75),       # 内側の壁のコース側の帯（model_d_stand_front.py と同じ色）
    "belt_white": ("#eeeeea", 0.0, 0.75),
    "belt_green": ("#1f8f5a", 0.0, 0.75),
    "kerb_red": ("#c8102e", 0.0, 0.7),
    "kerb_white": ("#f2f2ef", 0.0, 0.7),
    "tyre": ("#e4e6e4", 0.0, 0.9),
    "wall": ("#d9dbd7", 0.0, 0.9),
    "post": ("#33383c", 0.2, 0.55),          # 金網の支柱（写真では黒）
    "galv": ("#aeb4b7", 0.5, 0.45),          # 低い柵の横の棒
    "rail": ("#3f9470", 0.1, 0.55),          # C 席の前の低い柵の柱（緑）
    "teal": ("#2c9c88", 0.1, 0.5),           # B 席の前の手すり・板（青緑）
    "steel": ("#c3c8cb", 0.3, 0.4),
    "bush": ("#56732f", 0.0, 1.0),
    "bush2": ("#6b8a3a", 0.0, 1.0),
    "bush3": ("#4a6530", 0.0, 1.0),
    "back": ("#3a3f44", 0.0, 0.8),
    "leg": ("#9da3a6", 0.3, 0.5),
    "reed": ("#7f9a45", 0.0, 1.0),
    "reed2": ("#a2a35c", 0.0, 1.0),
    "yard": ("#b4b4ad", 0.0, 0.95),          # 南西の明るい舗装の広場
    "car_white": ("#e9eaea", 0.2, 0.4),
    "car_silver": ("#a9adb1", 0.5, 0.35),
    "car_dark": ("#2b2f35", 0.3, 0.4),
    "car_blue": ("#2f5a8f", 0.3, 0.4),
    "car_red": ("#a3262c", 0.3, 0.4),
    "glass": ("#1d252c", 0.1, 0.2),
    "box_blue": ("#2c6fb5", 0.1, 0.6),       # コンテナ・ブルーシート
    "screen": ("#141a22", 0.0, 0.3),
    "frame": ("#5c6166", 0.4, 0.5),
    "yellow_box": ("#f0c419", 0.0, 0.7),
    "pole": ("#b3b5b1", 0.0, 0.9),           # コンクリートの電柱
    "insulator": ("#e6e2da", 0.1, 0.4),
    "wire": ("#2a2d30", 0.3, 0.6),
    "lamp": ("#e9eee8", 0.1, 0.3),
}
FLAT = ("grass", "scrub", "dirt", "paint", "concrete", "road", "bank", "water", "yellow", "black", "yard")
CAR_COLORS = ("car_white", "car_white", "car_silver", "car_silver", "car_dark", "car_blue", "car_red")
# 池のまわりの物（写真から。位置は航空写真に合わせた平面の座標）
SCREEN_AT, SCREEN_FACE = (903.0, 459.0), (990.0, 535.0)   # 大きな画面の位置と、向ける先（B 席）
SCREEN_W, SCREEN_H, SCREEN_UP = 9.0, 5.2, 3.0
SPEAKERS_AT = [(915.0, 451.0)]                              # 内側のスピーカーの柱（外側は B 席の前に1本、build で置く）
YELLOW_AREA = (918, 445, 950, 467)                          # 池の南の芝生の黄色い箱を並べる範囲


def profile(table, idx):
    st, v = np.array(table, dtype=np.float64).T
    return np.interp(idx, st, v)


# ── 航空写真 ──
class Ortho:
    def __init__(self):
        o = json.loads((C.OUT / "ortho.json").read_text(encoding="utf-8"))
        self.chunks = [(c["bounds"], np.asarray(Image.open(C.OUT / c["file"]).convert("RGB")).astype(np.int32)) for c in o["chunks"]]

    def grid(self, x0, z0, x1, z1, step=1.0):
        """(x0,z0)〜(x1,z1) を step m ごとに区切った色の配列 [z, x, rgb]"""
        xs, zs = np.arange(x0, x1, step), np.arange(z0, z1, step)
        out = np.zeros((len(zs), len(xs), 3))
        for b, im in self.chunks:
            for i, z in enumerate(zs):
                if not (b[1] <= z < b[3] - 1):
                    continue
                for j, x in enumerate(xs):
                    if b[0] <= x < b[2] - 1:
                        r, c = int((z - b[1]) * 2), int((x - b[0]) * 2)
                        out[i, j] = im[r:r + 2, c:c + 2].reshape(-1, 3).mean(0)
        return xs, zs, out


def mask_polygon(mask, xs, zs, step, min_cells=1):
    lab, n = ndimage.label(mask)
    sizes = ndimage.sum(mask, lab, range(1, n + 1))
    keep = np.isin(lab, [k + 1 for k, s in enumerate(sizes) if s >= min_cells])
    ys, xi = np.nonzero(keep)
    cells = [box(xs[j], zs[i], xs[j] + step, zs[i] + step) for i, j in zip(ys, xi)]
    return unary_union(cells)


def infield_cover(ortho, infield):
    """内側の地面：池（水の色）・駐車場（色の薄い舗装の大きな塊）・草むら（暗い緑・茶）。残りは芝生"""
    xs, zs, img = ortho.grid(860, 340, 1000, 480, 0.5)
    r, g, b = img[..., 0], img[..., 1], img[..., 2]
    m = img.mean(-1)
    water = (m < 112) & (b >= g - 6) & (b > r + 10)
    water = ndimage.binary_closing(ndimage.binary_opening(water, iterations=2), iterations=3)
    lab, _ = ndimage.label(water)
    k = lab[int((405 - 340) / 0.5), int((935 - 860) / 0.5)]
    pond = mask_polygon(ndimage.binary_fill_holes(lab == k), xs, zs, 0.5)
    pond = pond.intersection(box(901, 370, 970, 442))          # 南西の影（暗い植え込み）を外す
    pond = max(getattr(pond, "geoms", [pond]), key=lambda p: p.area).buffer(1.0).buffer(-1.5).simplify(0.6)

    xs, zs, img = ortho.grid(800, 260, 1010, 520, 1.0)
    mx, mn, m = img.max(-1), img.min(-1), img.mean(-1)
    sat = (mx - mn) / np.maximum(mx, 1)
    pave = ndimage.binary_closing(ndimage.binary_opening((sat < 0.09) & (m > 95), iterations=2), iterations=2)
    parking = mask_polygon(pave, xs, zs, 1.0, 300).buffer(2.0).buffer(-2.0).simplify(0.8).intersection(infield)
    # 池の南（B 席の側）の明るい所は冬の枯れた芝生（写真では芝生で、黄色い箱が並ぶ）。駐車場から外す
    parking = unary_union([p for p in getattr(parking, "geoms", [parking])
                           if p.area > 300 and not (p.centroid.x > 912 and p.centroid.y > 440)])
    dark = (m < 118) & (sat > 0.1)
    veg = ndimage.binary_closing(ndimage.binary_opening(dark, iterations=1), iterations=2)
    land = infield.difference(parking).difference(pond.buffer(3.0))
    scrub = mask_polygon(veg, xs, zs, 1.0, 30).buffer(0.8).buffer(-1.2).simplify(0.6).intersection(land)
    grass = land.difference(scrub)
    return pond, parking, scrub, grass, (xs, zs, dark)


# ── 地面に貼る板 ──
def layered(B, strip, ground, layers, along=2, step=3.0):
    """コースに沿った帯を、横に何層か重ねて貼る。layers＝[(l0, l1, 材質の配列（区間ごと、None なら貼らない)), …]。
    層の境目の点は両側で同じなので、すき間ができない"""
    m = len(strip.p)
    for l0, l1, mats in layers:
        k = max(1, int(np.ceil(float(np.max(np.abs(l1 - l0))) / step)))
        for j in range(m - 1):
            mat = mats[j]
            if mat is None:
                continue
            for a in range(along):
                t0, t1 = a / along, (a + 1) / along
                P = lambda t, lat: strip.p[j] * (1 - t) + strip.p[j + 1] * t + (strip.side[j] * (1 - t) + strip.side[j + 1] * t) * lat
                L = lambda t, l: l[j] * (1 - t) + l[j + 1] * t
                for c in range(k):
                    f0, f1 = c / k, (c + 1) / k
                    q = [P(t0, L(t0, l0) + (L(t0, l1) - L(t0, l0)) * f0), P(t0, L(t0, l0) + (L(t0, l1) - L(t0, l0)) * f1),
                         P(t1, L(t1, l0) + (L(t1, l1) - L(t1, l0)) * f1), P(t1, L(t1, l0) + (L(t1, l1) - L(t1, l0)) * f0)]
                    B.quad(mat, *[[x, float(ground.surface(x, z)) + LIFT, z] for x, z in q], [0, 1, 0])


def drape(B, mat, poly, ground, lift=LIFT):
    """多角形を地形の三角形ごとに切って貼る（地形の面とぴったり重なる）"""
    for pts in drape_tris(poly, ground, lift):
        B.add(mat, [pts], [0, 1, 0])


def drape_textured(B, mat, poly, ground, bounds, lift=LIFT):
    """drape と同じ切り方で、画像を平面の位置で貼る（bounds＝画像の範囲 (x0, z0, x1, z1)）"""
    x0, z0, x1, z1 = bounds
    tris = np.array(list(drape_tris(poly, ground, lift)), dtype=np.float64)
    if not len(tris):
        return
    tris = flip_up(tris)
    uv = np.stack([(tris[..., 0] - x0) / (x1 - x0), (tris[..., 2] - z0) / (z1 - z0)], -1)
    B.uv_tris[mat].append((tris, uv))


def flip_up(tri):
    """三角形を上向きの回り方にそろえる"""
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    down = n[:, 1] < 0
    tri[down] = tri[down][:, [0, 2, 1]]
    return tri


def drape_tris(poly, ground, lift):
    if poly.is_empty:
        return
    sp, x0, z0 = ground.sp, ground.x0, ground.z0
    minx, minz, maxx, maxz = poly.bounds
    prep = shapely.prepared.prep(poly)
    for i in range(int((minx - x0) // sp), int((maxx - x0) // sp) + 1):
        for j in range(int((minz - z0) // sp), int((maxz - z0) // sp) + 1):
            ax, az = x0 + i * sp, z0 + j * sp
            cell = box(ax, az, ax + sp, az + sp)
            if not prep.intersects(cell):
                continue
            # terrain.js と同じ割り方：(i,j)(i+1,j)(i,j+1) と (i+1,j+1)(i,j+1)(i+1,j)
            for tri in (Polygon([(ax, az), (ax + sp, az), (ax, az + sp)]), Polygon([(ax + sp, az + sp), (ax, az + sp), (ax + sp, az)])):
                piece = tri if prep.contains(tri) else tri.intersection(poly)
                for pg in getattr(piece, "geoms", [piece]):
                    if pg.geom_type != "Polygon" or pg.area < 1e-3:
                        continue
                    for t in shapely.constrained_delaunay_triangles(pg).geoms:
                        c = np.array(t.exterior.coords)[:3]
                        # 三角形の中心を少し内へ寄せて高さを取る（地形の三角形の境目で、隣の面の高さを拾わないように）
                        cen = c.mean(0)
                        yield [[x, float(ground.surface(x * 0.999 + cen[0] * 0.001, z * 0.999 + cen[1] * 0.001)) + lift, z] for x, z in c]


# ── 縁石・縞 ──
def edge_stripes(B, strip, half, j0, j1, sign, width, mats, raised, ground):
    """コースの縁に沿った 1m ごとの縞。raised なら縁石（コース面より少し高い箱）、そうでなければ地面に貼る"""
    k = 0
    for j in range(j0, j1):
        a, b = strip.p[j], strip.p[j + 1]
        L = float(np.linalg.norm(b - a))
        pieces = max(1, int(round(L)))
        for m in range(pieces):
            f0, f1 = m / pieces, (m + 1) / pieces
            def at(f, lat):
                p = a * (1 - f) + b * f
                s = strip.side[j] * (1 - f) + strip.side[j + 1] * f
                return p + s * sign * lat
            h = lambda f: half[j] * (1 - f) + half[j + 1] * f
            mat = mats[k % 2]
            k += 1
            if raised:
                y = lambda f: strip.y[j] * (1 - f) + strip.y[j + 1] * f + 0.1
                ia, ib = at(f0, h(f0) - 0.05), at(f1, h(f1) - 0.05)
                oa, ob = at(f0, h(f0) + width), at(f1, h(f1) + width)
                g = min(float(ground.surface(*oa)), float(ground.surface(*ob)), y(f0), y(f1)) - 0.3
                top = [[ia[0], y(f0) + 0.07, ia[1]], [ib[0], y(f1) + 0.07, ib[1]], [ob[0], y(f1) + 0.03, ob[1]], [oa[0], y(f0) + 0.03, oa[1]]]
                out_dir = [at(f0, 1.0)[0] - at(f0, 0.0)[0], 0, at(f0, 1.0)[1] - at(f0, 0.0)[1]]
                B.quad(mat, *top, [0, 1, 0])
                B.quad(mat, top[3], top[2], [ob[0], g, ob[1]], [oa[0], g, oa[1]], out_dir)        # 外の側面
                B.quad(mat, top[0], top[1], [ib[0], g, ib[1]], [ia[0], g, ia[1]], [-v for v in out_dir])  # コース側の側面
            else:
                q = [at(f0, h(f0)), at(f1, h(f1)), at(f1, h(f1) + width), at(f0, h(f0) + width)]
                B.quad(mat, *[[x, float(ground.surface(x, z)) + LIFT + 0.04, z] for x, z in q], [0, 1, 0])


# ── タイヤの壁 ──
def tyre_images():
    """タイヤの壁の絵：横から（4段に積んだ1列）と上から（奥へ3本）。白く塗ったタイヤ"""
    side = Image.new("RGB", (64, 128), (40, 42, 44))
    d = ImageDraw.Draw(side)
    for r in range(4):
        y0 = r * 32
        d.rounded_rectangle([1, y0 + 2, 62, y0 + 29], radius=10, fill=(236, 238, 236))
        d.rectangle([1, y0 + 13, 62, y0 + 17], fill=(205, 208, 206))
    top = Image.new("RGB", (64, 192), (48, 50, 52))
    d = ImageDraw.Draw(top)
    for r in range(3):
        cy = r * 64 + 32
        d.ellipse([2, cy - 30, 62, cy + 30], fill=(236, 238, 236))
        d.ellipse([16, cy - 16, 48, cy + 16], fill=(38, 40, 42))
    out = []
    for im in (side, top):
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=88)
        out.append(buf.getvalue())
    return out


def tyre_wall(B, strip, ground, front, j0, j1):
    """壁の前（コース側）にタイヤの壁：front＝タイヤの壁の前の面の横の距離（点ごと）"""
    walked = 0.0
    prev = None
    for j in range(j0, j1):
        for a in range(2):
            t0, t1 = a / 2, (a + 1) / 2
            P = lambda t, lat: strip.p[j] * (1 - t) + strip.p[j + 1] * t + (strip.side[j] * (1 - t) + strip.side[j + 1] * t) * lat
            fl = lambda t: front[j] * (1 - t) + front[j + 1] * t
            f0, f1 = P(t0, fl(t0)), P(t1, fl(t1))
            b0, b1 = P(t0, fl(t0) + TYRE_D), P(t1, fl(t1) + TYRE_D)
            g0, g1 = float(ground.surface(*f0)), float(ground.surface(*f1))
            d = float(np.linalg.norm(f1 - f0))
            u0, u1 = walked / TYRE, (walked + d) / TYRE
            walked += d
            s = strip.side[j]
            B.textured_quad("tyre_side", [f0[0], g0 - 0.2, f0[1]], [f1[0], g1 - 0.2, f1[1]], [f1[0], g1 + TYRE_H, f1[1]],
                            [f0[0], g0 + TYRE_H, f0[1]], (u0, 0.0, u1, 1.0), [-s[0], 0, -s[1]])
            B.textured_quad("tyre_top", [f0[0], g0 + TYRE_H, f0[1]], [f1[0], g1 + TYRE_H, f1[1]], [b1[0], g1 + TYRE_H, b1[1]],
                            [b0[0], g0 + TYRE_H, b0[1]], (u0, 0.0, u1, 1.0), [0, 1, 0])
            if prev is None:
                prev = (f0, b0, g0, -1, j)
            last = (f1, b1, g1, 1, j)
    # 端のふた（前後の向き）
    for f, b, g, sgn, j in (prev, last):
        t = np.array([-strip.side[j][1], strip.side[j][0]]) * sgn
        B.quad("tyre", [f[0], g - 0.2, f[1]], [b[0], g - 0.2, b[1]], [b[0], g + TYRE_H, b[1]], [f[0], g + TYRE_H, f[1]], [t[0], 0, t[1]])


# ── 植え込み ──
def bush(B, rng, c, ground, size):
    """低い多面体の植え込み（八面体を1回細かくして、少しゆがめる）"""
    v = np.array([[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]], dtype=np.float64)
    faces = [(0, 2, 4), (4, 2, 1), (1, 2, 5), (5, 2, 0), (4, 3, 0), (1, 3, 4), (5, 3, 1), (0, 3, 5)]
    verts, tris = list(v), []
    mid = {}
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
    verts = np.array(verts) * (1 + rng.uniform(-0.12, 0.12, (len(verts), 1)))
    rx, ry = size, size * rng.uniform(0.55, 0.8)
    g = float(ground.surface(*c))
    pos = verts * [rx, ry, rx * rng.uniform(0.8, 1.2)] + [c[0], g + ry * 0.75, c[1]]
    mat = ("bush", "bush2", "bush3")[rng.integers(3)]
    tri = pos[np.array(tris)]
    tri = tri[tri[:, :, 1].max(1) > g - 0.05]          # 地面の下に隠れる三角形は省く
    B.add(mat, tri, tri.mean(1) - [c[0], g + ry * 0.75, c[1]])


def scatter_bushes(B, scrub, dark, ground, rng, every=3.2, chance=(0.8, 0.3)):
    xs, zs, dk = dark
    inner = scrub.buffer(-0.8)
    if inner.is_empty:
        return 0
    prep = shapely.prepared.prep(inner)
    n = 0
    minx, minz, maxx, maxz = inner.bounds
    for x in np.arange(minx, maxx, every):
        for z in np.arange(minz, maxz, every):
            p = np.array([x, z]) + rng.uniform(-1.3, 1.3, 2)
            if not prep.contains(shapely.Point(*p)):
                continue
            i, j = int(p[1] - zs[0]), int(p[0] - xs[0])
            is_dark = 0 <= i < dk.shape[0] and 0 <= j < dk.shape[1] and dk[i, j]
            if rng.random() > (chance[0] if is_dark else chance[1]):
                continue
            bush(B, rng, p, ground, rng.uniform(0.9, 2.0) * (1.25 if is_dark else 1.0))
            n += 1
    return n


# ── 芝生に立てる看板 ──
def stand_board(B, c, fwd, out, ground, cell):
    w, h, lean = 3.6, 1.0, 0.22
    g = float(ground.surface(*c))
    a, b = c - fwd * w / 2, c + fwd * w / 2
    top = lambda q: q + out * lean
    face = [[a[0], g + 0.25, a[1]], [b[0], g + 0.25, b[1]], [top(b)[0], g + 0.25 + h, top(b)[1]], [top(a)[0], g + 0.25 + h, top(a)[1]]]
    B.textured_quad("boards", *face, signs.board_uv(cell), np.array([-out[0], lean / h, -out[1]]))
    back = [np.array(q) + np.array([out[0], 0, out[1]]) * 0.05 for q in face]
    B.hexa("back", [face[0], face[1], back[1], back[0]], [face[3], face[2], back[2], back[3]])
    for e in (a + fwd * 0.4, b - fwd * 0.4):
        q = e + out * (lean + 0.5)
        B.box("leg", [q[0], g + 0.6, q[1]], (0.07, 1.2, 0.07), fwd, "nobottom")


# ── 池のまわり：駐車場と広場 ──
LOT_GREY = np.array([123, 127, 130])
LOT_LINE = np.array([214, 214, 206])


def lot_surface(ortho, lot):
    """駐車場の路面の絵：灰色の舗装に、航空写真の白線（明るく色の薄い所）。1m に 4 画素。
    返り値：JPEG・画像の範囲・白線の点（平面の座標 (N,2)。区画の列を探すのに使う）"""
    x0, z0, x1, z1 = [float(np.floor(v)) for v in lot.bounds]
    x1, z1 = x1 + 1, z1 + 1
    xs, zs, img = ortho.grid(x0, z0, x1, z1, 0.5)
    mx, mn, m = img.max(-1), img.min(-1), img.mean(-1)
    sat = (mx - mn) / np.maximum(mx, 1)
    X, Z = np.meshgrid(xs + 0.25, zs + 0.25)
    inside = shapely.contains_xy(lot.buffer(-0.6), X, Z)
    white = (m > 165) & (sat < 0.16) & inside
    rng = np.random.default_rng(3)
    base = LOT_GREY + rng.normal(0, 3, img.shape[:2] + (1,))
    pic = np.where(white[..., None], LOT_LINE, base).clip(0, 255).astype(np.uint8)
    im = Image.fromarray(pic).resize((pic.shape[1] * 2, pic.shape[0] * 2), Image.NEAREST)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=80)
    py, px = np.nonzero(white)
    return buf.getvalue(), (x0, z0, x1, z1), np.c_[X[py, px], Z[py, px]]


def parking_slots(dots):
    """白線（区画の線）の点から、車を置く位置と向きを探す。
    区画の線は平行な短い線（約2.5mおき）。線に直角な向き e に点を並べると、線ごとに鋭い山ができる → e を探す。
    線の向き d に並べると、背中合わせの2列ぶん（約12m）の帯が通路をはさんで並ぶ → 帯ごとに2列。
    列の中では、となり合う線のまん中に1台"""
    best = None
    for th in np.arange(0, 180, 1.0):
        e = np.array([np.cos(np.radians(th)), np.sin(np.radians(th))])
        q = dots @ e
        h, _ = np.histogram(q, bins=np.arange(q.min(), q.max() + 0.5, 0.5))
        score = float((h.astype(float) ** 2).sum())
        if best is None or score > best[0]:
            best = (score, e)
    e = best[1]
    d = np.array([-e[1], e[0]])
    qd, qe = dots @ d, dots @ e
    edges = np.arange(qd.min() - 1, qd.max() + 2, 1.0)
    h, _ = np.histogram(qd, bins=edges)
    on = h > max(8, h.max() * 0.15)
    slots = []
    k = 0
    while k < len(on):
        if not on[k]:
            k += 1
            continue
        j = k
        while j + 1 < len(on) and on[j + 1]:
            j += 1
        a, b = edges[k], edges[j + 1]
        if b - a >= 4:
            rows = [(a + b) / 2] if b - a < 8 else [a + (b - a) / 4, a + 3 * (b - a) / 4]
            sel = (qd >= a) & (qd <= b)
            he, ee = np.histogram(qe[sel], bins=np.arange(qe[sel].min() - 1, qe[sel].max() + 1.5, 0.5))
            # 線の位置：山（となりより多く、数が少なすぎない所）
            peaks = [ee[i] + 0.25 for i in range(1, len(he) - 1) if he[i] >= max(3, he[i - 1], he[i + 1]) and he[i] > 0]
            for p0, p1 in zip(peaks, peaks[1:]):
                if 1.8 <= p1 - p0 <= 3.4:
                    for r in rows:
                        slots.append((d * r + e * (p0 + p1) / 2, d))
        k = j + 1
    return slots, e, d


def vehicle(B, kind, c, d, ground, color):
    """車・バン・トラック・コンテナ・事務所の箱。c＝平面の中心、d＝前後の向き"""
    g = float(ground.surface(*c))
    u = np.array([d[0], d[1]])
    side = np.array([-d[1], d[0]])
    at = lambda f: c + u * f
    if kind == "car":
        B.box(color, [c[0], g + 0.72, c[1]], (4.4, 0.75, 1.8), u, "nobottom")
        q = at(-0.25)
        B.box("glass", [q[0], g + 1.32, q[1]], (2.3, 0.48, 1.6), u, "nobottom")
    elif kind == "van":
        B.box(color, [c[0], g + 1.25, c[1]], (4.9, 1.8, 1.9), u, "nobottom")
        q = at(1.9)
        B.box("glass", [q[0], g + 1.6, q[1]], (0.9, 0.7, 1.92), u, "nobottom")
    elif kind == "truck":
        q = at(3.6)
        B.box("car_white", [q[0], g + 1.6, q[1]], (2.0, 2.6, 2.4), u, "nobottom")
        B.box("glass", [at(4.62)[0], g + 2.1, at(4.62)[1]], (0.06, 0.9, 2.2), u, "nobottom")
        q = at(-0.8)
        B.box(color, [q[0], g + 2.05, q[1]], (6.6, 3.1, 2.45), u, "nobottom")
    elif kind == "container":
        B.box(color, [c[0], g + 1.3, c[1]], (6.06, 2.6, 2.44), u, "nobottom")
    elif kind == "cabin":
        B.box("car_white", [c[0], g + 1.35, c[1]], (5.5, 2.7, 2.4), u, "nobottom")
        for sgn in (1, -1):
            q = c + side * sgn * 1.21
            B.box("glass", [q[0], g + 1.7, q[1]], (3.6, 0.8, 0.04), u, "nobottom")


def yard_vehicles(B, yard, ground, rng, avoid=()):
    """南西の広場：トラック・コンテナ・事務所の箱を、広場の向きにそろえて並べる。avoid＝(点, 半径) の列の近くには置かない"""
    n = 0
    for poly in getattr(yard, "geoms", [yard]):
        rect = np.array(poly.minimum_rotated_rectangle.exterior.coords)[:4]
        e1, e2 = rect[1] - rect[0], rect[2] - rect[1]
        u = (e1 if np.linalg.norm(e1) >= np.linalg.norm(e2) else e2)
        u = u / np.linalg.norm(u)
        v = np.array([-u[1], u[0]])
        inner = shapely.prepared.prep(poly.buffer(-2.2))
        c0 = np.array(poly.centroid.coords[0])
        for a in np.arange(-60, 60, 7.5):
            for b in np.arange(-40, 40, 3.6):
                p = c0 + u * a + v * b + rng.uniform(-0.3, 0.3, 2)
                if not inner.contains(Point(*p)) or rng.random() > 0.7 or any(np.hypot(*(p - np.asarray(q))) < r for q, r in avoid):
                    continue
                kind = rng.choice(["truck", "truck", "container", "cabin", "van"])
                color = rng.choice(["car_white", "box_blue", "car_silver"]) if kind != "van" else "car_white"
                vehicle(B, kind, p, u, ground, color)
                n += 1
    return n


# ── 池のまわり：画面・スピーカー・黄色い箱・葦 ──
def big_screen(B, c, face, ground):
    """大きな画面：黒い面と灰色の枠を、トラスの脚で持ち上げる（写真の池の左）"""
    c = np.asarray(c, dtype=np.float64)
    f = np.asarray(face, dtype=np.float64) - c
    f /= np.linalg.norm(f)
    u = np.array([-f[1], f[0]])
    g = float(ground.surface(*c))
    y0 = g + SCREEN_UP
    B.box("frame", [c[0], y0 + SCREEN_H / 2, c[1]], (SCREEN_W + 0.5, SCREEN_H + 0.5, 0.7), u)
    q = c + f * 0.36
    B.box("screen", [q[0], y0 + SCREEN_H / 2, q[1]], (SCREEN_W, SCREEN_H, 0.04), u)
    for s in (-1, 1):
        for back in (0.0, -1.6):
            p = c + u * s * SCREEN_W * 0.38 + f * back
            B.box("frame", [p[0], g + SCREEN_UP / 2 + 0.1, p[1]], (0.35, SCREEN_UP + 0.2, 0.35), u, "nobottom")
    p = c - f * 0.8
    B.box("frame", [p[0], g + 0.25, p[1]], (SCREEN_W * 0.9, 0.5, 2.4), u, "nobottom")


def horn(B, c, d, y, length=0.75, r0=0.08, r1=0.28):
    """ラッパ形（細い後ろから広い口へ）。hexa は bottom→top の向きなので、前後の4つの角で作る"""
    s = np.array([-d[1], d[0]])
    ring = lambda p, r, yy: [[p[0] + s[0] * dx * r, yy + dy * r, p[1] + s[1] * dx * r] for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    back, mouth = c + d * 0.12, c + d * (0.12 + length)
    B.hexa("frame", ring(back, r0, y), ring(mouth, r1, y - 0.08))


def speaker_pole(B, c, ground, height=11.0):
    """スピーカーの柱：細い柱の上の方に、4方向を向いたラッパ形のスピーカーを2段（下の段は少し下を向く）"""
    c = np.asarray(c, dtype=np.float64)
    g = float(ground.surface(*c))
    B.box("leg", [c[0], g + height / 2, c[1]], (0.22, height, 0.22), (1, 0), "nobottom")
    for y, turn in ((g + height - 0.5, 0), (g + height - 1.5, 45)):
        B.box("frame", [c[0], y, c[1]], (0.9, 0.08, 0.9), (1, 0))
        for k in range(4):
            a = np.radians(turn + 90 * k)
            horn(B, c, np.array([np.cos(a), np.sin(a)]), y + 0.25)


def utility_pole(B, c, along, ground):
    """コンクリートの電柱：上へ細くなる柱、上の方に2段の腕木と碍子、腕木の下に街灯。返り値：電線をかける点（3本）"""
    c = np.asarray(c, dtype=np.float64)
    g = float(ground.surface(*c)) - 0.3
    sq = lambda r, y: [[c[0] + dx * r, y, c[1] + dz * r] for dx, dz in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    B.hexa("pole", sq(0.17, g), sq(0.1, g + POLE_H + 0.3))
    side = np.array([-along[1], along[0]])
    hooks = []
    for y, w in ((g + POLE_H - 0.4, 2.4), (g + POLE_H - 1.6, 1.8)):
        B.box("frame", [c[0], y, c[1]], (w, 0.1, 0.1), side)
        for f in ((-0.45, 0.0, 0.45) if w > 2 else (-0.4, 0.4)):
            q = c + side * f * w
            B.box("insulator", [q[0], y + 0.14, q[1]], (0.1, 0.18, 0.1), side, "nobottom")
            if w > 2:
                hooks.append(np.array([q[0], y + 0.23, q[1]]))
    # 街灯（通路の側へ伸ばした腕と、下向きの灯具）
    q = c - side * 1.4
    B.box("frame", [(c[0] + q[0]) / 2, g + 8.0, (c[1] + q[1]) / 2], (1.4, 0.08, 0.08), side)
    B.box("lamp", [q[0], g + 7.92, q[1]], (0.6, 0.12, 0.3), side)
    return hooks


def wires(B, a, b, sag=0.35, pieces=6):
    """電線：a→b を少したるませた細い棒"""
    pts = [a + (b - a) * t + np.array([0, -sag * 4 * t * (1 - t), 0]) for t in np.linspace(0, 1, pieces + 1)]
    for p, q in zip(pts, pts[1:]):
        d = q - p
        s = np.array([-d[2], 0.0, d[0]]) / max(float(np.hypot(d[0], d[2])), 1e-6) * 0.015   # 横（電線に直角）
        sq = lambda c: [c - s + [0, dy, 0] if k < 2 else c + s + [0, dy, 0] for k, dy in enumerate((-0.015, 0.015, 0.015, -0.015))]
        B.hexa("wire", sq(p), sq(q))


def yellow_box(B, c, d, ground):
    """池の南の芝生に並ぶ黄色い箱（脚つき）"""
    g = float(ground.surface(*c))
    B.box("yellow_box", [c[0], g + 0.85, c[1]], (1.1, 0.7, 0.75), d)
    B.box("yellow_box", [c[0], g + 1.22, c[1]], (1.18, 0.05, 0.83), d, "nobottom")   # ふた
    s = np.array([-d[1], d[0]])
    for a in (-0.45, 0.45):
        for b in (-0.28, 0.28):
            p = c + np.asarray(d) * a + s * b
            B.box("leg", [p[0], g + 0.25, p[1]], (0.05, 0.5, 0.05), d, "nobottom")


def yellow_boxes(B, area, ground, rng):
    minx, minz, maxx, maxz = area.bounds
    prep = shapely.prepared.prep(area.buffer(-1.0))
    d = np.array([1.0, 0.35]) / np.hypot(1.0, 0.35)
    n = 0
    for x in np.arange(minx, maxx, 4.6):
        for z in np.arange(minz, maxz, 4.0):
            p = np.array([x, z]) + rng.uniform(-1.2, 1.2, 2)
            if prep.contains(Point(*p)) and rng.random() < 0.6:
                yellow_box(B, p, d, ground)
                n += 1
    return n


def reeds(B, pond, ground, rng, north_z):
    """池の縁の葦：細い葉を何本か立てた株。北側（B 席から見て奥）ほど多い"""
    ring = pond.exterior
    L = ring.length
    n = 0
    for dist in np.arange(0, L, 1.1):
        p = np.array(ring.interpolate(dist).coords[0])
        if rng.random() > (0.95 if p[1] < north_z else 0.45):
            continue
        p = p + rng.uniform(-0.8, 0.8, 2)
        g = float(ground.surface(*p))
        mat = "reed" if rng.random() < 0.65 else "reed2"
        for _ in range(4):
            a = rng.uniform(0, np.pi)
            s = np.array([np.cos(a), np.sin(a)]) * rng.uniform(0.18, 0.3)
            h = rng.uniform(0.9, 1.7)
            lean = rng.uniform(-0.25, 0.25, 2)
            tip = [p[0] + lean[0], g + LIFT + h, p[1] + lean[1]]
            tri = [[p[0] - s[0], g + LIFT, p[1] - s[1]], [p[0] + s[0], g + LIFT, p[1] + s[1]], tip]
            nrm = np.array([-s[1], 0.0, s[0]])
            B.add(mat, [tri], nrm)
            B.add(mat, [[tri[0], tri[2], tri[1]]], -nrm)
        n += 1
    return n


def runs(mask, min_len=3):
    """True が続く区間（点の番号の配列）の列"""
    out = []
    for run in np.split(np.arange(len(mask)), np.nonzero(np.diff(mask.astype(int)))[0] + 1):
        if mask[run[0]] and len(run) >= min_len:
            out.append(run)
    return out


def walk_wall(B, line, ground, every=2.0):
    """B 席の前の歩道の端：コンクリートの壁と、上の青緑の手すり（柱と2本の横の管）"""
    fr = frames(line, every, ground)
    for (pa, sa, ga), (pb, sb, gb) in zip(fr, fr[1:]):
        bar(B, "concrete", pa, pb, ga, gb, -0.3, B_WALL_H, 0.2)
        for y in (B_WALL_H + 0.45, B_WALL_H + 0.9):
            bar(B, "teal", pa, pb, ga, gb, y - 0.03, y + 0.03, 0.06, closed=False)
    for p, s, g in fr:
        B.box("teal", [p[0], g + B_WALL_H + 0.45, p[1]], (0.06, 0.9, 0.06), (s[1], -s[0]), "nobottom")


def stand_panels(B, stand, spec, height=1.0, every=2.0):
    """スタンドの最前列の前（stands.js の腰壁の上）の青緑の柵：柱・上の手すり・下半分の板"""
    for sec in stand["sections"]:
        o = np.array(sec["origin"])[[0, 2]]
        u, v = np.array(sec["u"]), np.array(sec["v"])
        a0 = sec["rowStart"][0] - 0.4
        a1 = sec["rowStart"][0] + sec["rowSeats"][0] * spec["seatPitch"] + 0.4
        top = min(sec["rowTops"][0]) + 0.6
        pa, pb = o + u * a0 - v * 0.15, o + u * a1 - v * 0.15
        k = max(1, int(round(float(np.linalg.norm(pb - pa)) / every)))
        for c in range(k + 1):
            p = pa + (pb - pa) * c / k
            B.box("teal", [p[0], top + height / 2, p[1]], (0.07, height, 0.07), u, "nobottom")
        bar(B, "teal", pa, pb, top, top, height - 0.06, height, 0.07)
        bar(B, "teal", pa, pb, top, top, 0.05, height * 0.55, 0.03)


C_NORTH = [(668, 312), (706, 318), (706, 351), (692, 352), (670, 355), (652, 347), (652, 326)]
# C 席の北の端の前（コースの外側の芝生と C 席の間。外形は航空写真から、C 席の裏の道の手前まで）。
# 点 240（C_SPLIT）の横断線より手前はこのモデル、先は model_d_stand_front.py が、それぞれ描いた所と C 席の区画を除いて芝生で埋める
C_SPLIT = 240


def c_north_fill(strip, j_split, drawn, before):
    """C_NORTH のうち、点 j_split の横断線より手前（before）か先で、drawn と C 席の区画を除いた所"""
    stands = json.loads((C.OUT / "stands.json").read_text(encoding="utf-8"))
    secs = [Polygon([(q[0], q[-1]) for q in sec["footprint"]]).buffer(0.3)
            for s in stands if s["id"] == "C" for sec in s["sections"] if sec.get("footprint")]
    p, d = strip.p[j_split], strip.side[j_split]
    t = strip.p[min(j_split + 1, len(strip.p) - 1)] - strip.p[max(j_split - 1, 0)]
    t = t / np.linalg.norm(t) * (-1.0 if before else 1.0)
    half_plane = Polygon([p - d * 200, p + d * 200, p + d * 200 + t * 200, p - d * 200 + t * 200])
    gap = Polygon(C_NORTH).intersection(half_plane).difference(unary_union([drawn, *secs]))
    return unary_union([g for g in getattr(gap, "geoms", [gap]) if g.area > 2.0])


BEHIND_W = 30.0             # 内側の壁の裏を描く範囲（壁からの距離。その先は池の岸）
BEHIND_ROAD = (0.8, 6.5)    # 壁の裏の道（壁からの距離。航空写真の濃い灰色の帯）


def behind_wall(strip, half, inner, j_land, j_in, infield):
    """内側の壁（D 席の前の壁の斜めの所 CORNER_BARRIER と、このモデルの壁の点 IN_LAND〜IN_TO）の裏から、
    池の岸（model_paddock.py の BASIN）・ピット出口の内側のモデルまでの土地。{"road", "grass", "all"}"""
    from model_d_stand_front import CORNER_BARRIER
    from model_paddock import BASIN
    line = LineString([*CORNER_BARRIER[::-1], *strip.at(-inner)[j_land:j_in][::-1]])   # 西 → 東 → 南東
    side = lambda d: line.buffer(d, single_sided=True, cap_style="flat")
    models = json.loads((C.OUT / "models" / "models.json").read_text(encoding="utf-8"))["models"]
    others = [Polygon(m["replacesFence"]).buffer(0) for m in models
              if m["id"] == "pit-infield" and m.get("replacesFence")]   # 壁のコース側は片側の buffer で除く
    drawn = Polygon([*strip.at(-half)[j_land:j_in + 1],
                     *strip.at(-(inner + 0.8 + ROAD_W))[j_land:j_in + 1][::-1]]).buffer(0)    # このモデルの壁の前後の帯
    taken = unary_union([Polygon(BASIN).buffer(0), infield, drawn, *others])
    if side(5.0).intersection(taken).area > side(-5.0).intersection(taken).area:   # 池の側（左）でなければ逆向き
        line = LineString(line.coords[::-1])
    allp = side(BEHIND_W).difference(taken).difference(line.buffer(WALL_T / 2))
    allp = unary_union([g for g in getattr(allp, "geoms", [allp]) if g.area > 4.0 and g.distance(line) < 1.0])
    road = side(BEHIND_ROAD[1]).difference(side(BEHIND_ROAD[0])).intersection(allp)
    return {"road": road, "grass": allp.difference(road), "all": allp}


def stand_front(strip, ids, far=120.0):
    """点ごとに、横（＋の側）へ進んで最初に当たるスタンド（ids）の区画までの距離。当たらなければ inf"""
    stands = json.loads((C.OUT / "stands.json").read_text(encoding="utf-8"))
    polys = [Polygon([(q[0], q[-1]) for q in sec["footprint"]]).buffer(0)
             for s in stands if s["id"] in ids for sec in s["sections"] if sec.get("footprint")]
    out = []
    for p, d in zip(strip.p, strip.side):
        ray = LineString([p, p + d * far])
        hits = [Point(p).distance(ray.intersection(pg)) for pg in polys if ray.intersects(pg)]
        out.append(min(hits) if hits else np.inf)
    out = np.array(out)
    # 区画のすき間を抜けた光線で遠くに当たった点は、前後 2 点の近い方にそろえる
    return np.array([out[max(0, k - 2):k + 3].min() for k in range(len(out))])


def build():
    scene = json.loads((C.OUT / "scene.json").read_text(encoding="utf-8"))
    pts, widths = scene["track"]["points"], scene["track"]["widths"]
    idx = list(range(FROM, TO + 1))
    strip = Strip(pts, idx)
    half = np.array([widths[i] / 2 for i in idx])
    ground = Ground()
    rng = np.random.default_rng(7)
    st = np.array(idx)
    seg = lambda lo, hi: (st[:-1] >= lo) & (st[:-1] < hi)            # 区間（点 j〜j+1）が範囲内か
    jj = lambda s: int(np.searchsorted(st, s))

    outer, inner = profile(OUTER_WALL, st), profile(INNER_WALL, st)
    B = Builder(up=FLAT)
    Bmesh = Builder()

    # 外側：芝生／緑の舗装 → アスファルトの逃げ場 → 砂／芝生 → タイヤの下（砂）／壁の前のコンクリート（C 席の前は芝生）
    paint, tyres, lawn = seg(*PAINT), seg(*TYRES), st[:-1] >= LAWN
    l_paint = half + PAINT_W
    run_w = profile(RUNOFF, st)
    l_run = l_paint + run_w
    has_run = (run_w[:-1] > 0.3) | (run_w[1:] > 0.3)
    l_tyre = outer - WALL_T / 2 - TYRE_D
    layered(B, strip, ground, [
        (half, l_paint, np.where(paint, "paint", "grass")),
        (l_paint, l_run, np.where(has_run, "road", None)),
        (l_run, l_tyre, np.where(paint & ~lawn, "dirt", "grass")),
        (l_tyre, outer - WALL_T / 2, np.where(tyres & ~lawn, "dirt", np.where(lawn, "grass", "concrete"))),
    ])
    # B 席・C 席の前：金網の裏の通路 → 芝生 →（B 席）壁と歩道 → スタンド（スタンドの無い所は芝生を少しだけ）
    b_front = np.where((st >= PATH[0]) & (st < 168), stand_front(strip, ["B1", "B2"]), np.inf)
    c_front = stand_front(strip, ["C"])
    path_in = outer + WALL_T / 2
    path_out = np.minimum(path_in + profile(PATH_W, st), np.minimum(b_front, c_front) - 0.6)
    on_path = seg(*PATH)
    has_b = np.isfinite(b_front)
    walk_in = np.where(has_b, np.maximum(b_front - B_WALK_W, path_out + 1.5), np.inf)
    grass_to = np.where(has_b, walk_in, np.where(np.isfinite(c_front), np.maximum(c_front - 0.1, path_out + 1.5), path_out + 1.5))
    hb = has_b[:-1] & has_b[1:]
    layered(B, strip, ground, [
        (path_in, path_out, np.where(on_path, "road", None)),
        (path_out, grass_to, np.where(on_path, "grass", None)),
        (grass_to, np.where(has_b, b_front - 0.05, grass_to + 0.1), np.where(hb, "concrete", None)),
    ])
    # 内側：芝生 → 壁の前のコンクリート → 壁の後ろの土 → 管理用の道（IN_TO まで）
    n_in = -(inner - WALL_T / 2)
    in_ok = (st[:-1] >= IN_FROM) & (st[:-1] < IN_TO)
    layered(B, strip, ground, [
        (-half, n_in + 1.0, np.where(in_ok, "grass", None)),
        (n_in + 1.0, n_in, np.where(in_ok, "concrete", None)),
        (-(inner + WALL_T / 2), -(inner + 0.8), np.where(in_ok, "grass", None)),
        (-(inner + 0.8), -(inner + 0.8 + ROAD_W), np.where(in_ok, "road", None)),
    ])

    # 縁石（外側の赤白）・縞（内側の黄と黒）
    edge_stripes(B, strip, half, jj(KERB_OUT[0]), jj(KERB_OUT[1]), 1, KERB_W, ("kerb_red", "kerb_white"), True, ground)
    edge_stripes(B, strip, half, jj(STRIPE_IN[0]), jj(STRIPE_IN[1]), -1, STRIPE_W, ("yellow", "black"), False, ground)

    # 壁と金網（外側は順に、内側は逆向きに並べて、コースが線の右に来るようにする）
    wall_and_fence(B, Bmesh, strip.at(outer), ground, cells_track=None, cells_back=None, post_every=6.5)
    j_in, j_from = jj(IN_TO), jj(IN_FROM)
    j_belt = jj(BELT_FROM)
    wall_and_fence(B, Bmesh, strip.at(-inner)[j_from:j_belt + 1][::-1], ground, cells_track=[signs.GARAGE_CELLS[3], signs.GARAGE_CELLS[11]], cells_back=None,
                   post_every=6.5)
    # 看板の無い壁（C 席から見える所）：D 席の前の壁の始まり（CORNER_BARRIER の最初の点）につなぐ
    from model_d_stand_front import CORNER_BARRIER, belts
    belt_line = LineString([CORNER_BARRIER[0], *strip.at(-inner)[j_belt:j_in][::-1]])
    wall_and_fence(B, Bmesh, list(belt_line.coords), ground, cells_track=None, cells_back=None, post_every=6.5)
    belts(B, belt_line, ground, 0.0, belt_line.length)
    tyre_wall(B, strip, ground, l_tyre, jj(TYRES[0]), jj(TYRES[1]))
    # C 席の前の低い柵（通路のスタンドの側。スタンドのある所だけ）。B 席の前は歩道の端の壁と手すり
    has_c = np.isfinite(c_front) & (st >= 168) & (st <= PATH[1])
    for run in runs(has_c):
        low_fence(B, Bmesh, LineString(strip.at(path_out + 0.2)[run]), ground, C_LOW_H, "rail")
    for run in runs(has_b):
        walk_wall(B, LineString(strip.at(walk_in)[run]), ground)
    stands = {s_["id"]: s_ for s_ in json.loads((C.OUT / "stands.json").read_text(encoding="utf-8"))}
    spec = json.loads((C.OUT / "scene.json").read_text(encoding="utf-8"))["seatSpec"]
    # B2（2階席）の前の手すりは model_b_stand.py（張り出しの先）
    stand_panels(B, stands["B1"], spec)
    # B 席の前の電柱（通路とスタンドの前の壁のあいだの芝生）と電線
    hooks = []
    for s_ in B_POLES:
        j = jj(s_)
        lat = (path_out[j] + walk_in[j]) / 2 if np.isfinite(walk_in[j]) else path_out[j] + 1.2
        along = np.array([-strip.side[j][1], strip.side[j][0]])
        hooks.append(utility_pole(B, strip.p[j] + strip.side[j] * lat, along, ground))
    for ha, hb in zip(hooks, hooks[1:]):
        for a, b in zip(ha, hb):
            wires(B, a, b)

    # 内側の池・土手・草むら・植え込み（管理用の道の内側）
    road_out = strip.at(-(inner + 0.8 + ROAD_W))
    # 内側の土地の形は点 93 から（駐車場の北の端の線。壁・芝生の帯を描くのは IN_FROM から）
    infield = Polygon(road_out[3:jj(IN_LAND) - 2]).buffer(0)
    ortho = Ortho()
    pond, parking, scrub, grass, dark = infield_cover(ortho, infield)
    bank = pond.buffer(3.0).difference(pond).intersection(infield).difference(parking)
    drape(B, "water", pond, ground, LIFT + 0.02)
    drape(B, "bank", bank, ground)
    drape(B, "scrub", scrub, ground)
    drape(B, "grass", grass, ground)
    bushes = scatter_bushes(B, scrub, dark, ground, rng, 2.6, (0.85, 0.5))
    bushes += scatter_bushes(B, grass.intersection(pond.buffer(14)), dark, ground, rng, 4.0, (0.45, 0.12))
    n_reeds = reeds(B, pond, ground, rng, pond.centroid.y)

    # 池のまわり（B 席からの写真）：北西の駐車場（白線の区画に車）と、ほかの舗装の広場（トラック・コンテナ・事務所の箱）
    lots = list(getattr(parking, "geoms", [parking]))
    lot = max(lots, key=lambda p: p.area)
    yard = unary_union([p for p in lots if p is not lot])
    lot_jpg, lot_bounds, dots = lot_surface(ortho, lot)
    drape_textured(B, "lot", lot, ground, lot_bounds)
    drape(B, "yard", yard, ground)
    slots, _, _ = parking_slots(dots)
    park_in = shapely.prepared.prep(lot.buffer(-1.5))
    cars = 0
    for c, d in slots:
        if rng.random() > 0.72 or not park_in.contains(Point(*c)):
            continue
        kind = "van" if rng.random() < 0.18 else "car"
        color = str(rng.choice(CAR_COLORS)) if kind == "car" else "car_white"
        vehicle(B, kind, c, d if rng.random() < 0.5 else -d, ground, color)
        cars += 1
    trucks = yard_vehicles(B, yard, ground, rng, avoid=[(SCREEN_AT, SCREEN_W * 0.75)])
    big_screen(B, SCREEN_AT, SCREEN_FACE, ground)
    for c in SPEAKERS_AT:
        speaker_pole(B, c, ground)
    j = jj(148)
    speaker_pole(B, strip.p[j] + strip.side[j] * (path_out[j] + 0.8), ground)  # B 席の前（写真の手前。通路の外の芝生）
    for s in C_SPEAKERS:                                                       # C 席の前の通路
        j = jj(s)
        speaker_pole(B, strip.p[j] + strip.side[j] * (outer[j] + 1.2), ground)
    yellow = yellow_boxes(B, grass.intersection(box(*YELLOW_AREA)).difference(pond.buffer(4.0)), ground, rng)

    # 芝生に立てる看板（内側、コースの方を向く）
    for s, cell in BOARDS_AT:
        j = jj(s)
        c = strip.p[j] - strip.side[j] * (half[j] + 3.2)
        fwd = np.array([-strip.side[j][1], strip.side[j][0]])
        stand_board(B, c, fwd, -strip.side[j], ground, cell)

    # C 席の北の端の前（スタンドの斜めの端とコースの外の芝生の間）
    j0 = jj(220)
    lat_end = np.where(has_b, b_front - 0.05, grass_to + 0.1)
    drawn_out = Polygon([*strip.at(half)[j0:], *strip.at(np.maximum(lat_end, path_out))[j0:][::-1]]).buffer(0)
    c_north = c_north_fill(strip, jj(C_SPLIT), drawn_out, before=True)
    drape(B, "grass", c_north, ground)

    # 内側の壁の裏（点 202〜262。C 席から見える所）：壁の裏の道と、池の岸（model_paddock.py の BASIN）までの芝生
    behind = behind_wall(strip, half, inner, jj(IN_LAND), j_in, infield)
    drape(B, "road", behind["road"], ground)
    drape(B, "grass", behind["grass"], ground)

    # 自動の金網・壁・道路・縁石を隠す範囲：コースに沿った帯（外は通路の少し先、内は管理用の道の先）と、
    # 内側の土地（駐車場も。駐車場の路面はこのモデルが描く）・壁の裏をあわせた形。IN_TO の先は外側だけ（コースの縁から）
    ring_out = np.where(st >= 172, np.maximum(58.0, np.minimum(outer + 8.0, c_front)),
                        np.where(st >= PATH[0], np.maximum(outer + 4.0, np.where(has_b, b_front - 0.3, path_out + 2.3)), outer + 4.0))
    ring_in = np.where((st >= IN_FROM) & (st <= IN_TO), -(inner + 0.8 + ROAD_W + 3.0), half + 1.5)
    a, b = 2, len(idx) - 3
    band_poly = Polygon([*strip.at(ring_out)[a:b], *strip.at(ring_in)[a:b][::-1]]).buffer(0)
    area = unary_union([band_poly, infield.buffer(3.0), behind["all"].buffer(0.5), c_north.buffer(0.5)])
    area = max(getattr(area, "geoms", [area]), key=lambda p: p.area)
    ring = list(Polygon(area.exterior).simplify(0.5).exterior.coords)[:-1]

    glb = Glb()
    mats = {k: glb.material(k, srgb_to_linear(c), metallic=m, roughness=r) for k, (c, m, r) in COLORS.items()}
    atlas, _ = signs.atlas_jpeg()
    mats["signs"] = glb.material("signs", image=atlas, roughness=0.6, unlit=False)
    board_atlas, _ = signs.board_atlas_jpeg()
    mats["boards"] = glb.material("boards", image=board_atlas, roughness=0.6, unlit=False)
    side_img, top_img = tyre_images()
    mats["tyre_side"] = glb.material("tyre_side", image=side_img, roughness=0.9, unlit=False)
    mats["tyre_top"] = glb.material("tyre_top", image=top_img, roughness=0.9, unlit=False)
    mats["mesh"] = glb.material("mesh", image=chain_link_png(), mime="image/png", alpha="BLEND", double=True,
                                metallic=0.3, roughness=0.6, unlit=False)
    mats["lot"] = glb.material("lot", image=lot_jpg, roughness=0.95, unlit=False)
    counts = {}
    for name, b_, extras in (("turn1", B, None), ("fence-mesh", Bmesh, {"noAO": True})):
        for k, v in b_.triangle_count().items():
            counts[k] = counts.get(k, 0) + v
        b_.rename(mats)
        b_.to_glb(glb, name, extras)
    info = {"pond": pond.area, "scrub": scrub.area, "grass": grass.area, "parking": parking.area, "bushes": bushes,
            "reeds": n_reeds, "cars": cars, "slots": len(slots), "trucks": trucks, "yellow": yellow}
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
    print(f"池 {info['pond']:.0f}m²  草むら {info['scrub']:.0f}m²  芝生 {info['grass']:.0f}m²  駐車場 {info['parking']:.0f}m²  "
          f"植え込み {info['bushes']}  葦 {info['reeds']}  車 {info['cars']}/{info['slots']}区画  広場 {info['trucks']}台  "
          f"黄色い箱 {info['yellow']}  {out}  {out.stat().st_size // 1024}KB")


if __name__ == "__main__":
    main()
