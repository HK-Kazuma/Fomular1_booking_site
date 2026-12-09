"""⑳ ピット出口の内側（二つの池のあいだ）：レーンの外の看板の壁・駐車場・車・木・平屋。.glb に書き出す。

  python model_pit_infield.py            # → web/assets/models/pit-infield.glb、models.json に登録
  python model_pit_infield.py --debug 図.png   # 航空写真に範囲・地面の分け方・車の置き場を重ねた図も書く

先に build.py（ピット出口のレーンの形 features.PIT_EXIT）と model_turn1.py・model_paddock.py（となりの範囲）を作っておく。
A 席からの写真・動画、航空写真（国土地理院）、OSM から：
  看板の壁 … ピット出口のレーンの外の縁に、高さ約 1.1m の看板の壁（赤地に白い字と紫の区切り。名前は架空 signs.py）。
             点 58〜104 はコースの中心線から 21.7m（航空写真の壁の影の線。最後は 1コーナーの内側の壁へ寄る）、
             その手前（ピットウォールの先、点 38〜55）は OSM の壁の位置。間の出入り口は白い低い手すり
  地面     … 航空写真の色から：濃い緑は木の下の草むら、色の濃い所は芝生、ほかは舗装（駐車場・道）。
             舗装の白線は航空写真の白い細い線から描く（白い車・屋根の塊は除く）
  車       … 看板の壁の裏（A 席の動画）：点 58〜72 にマイクロバスと高所作業車、点 73〜95 に機材の箱（チームの貨物）と
             フォークリフト・清掃車。ピットウォールの先の舗装（点 33〜56）にトラック・バスの列と、レッカー車・積載車。
             平屋のまわりの駐車場：航空写真の白線の区画に車
  木       … 航空写真の濃い緑の所に背の高い木（池の東の岸の木は model_paddock.py。A 席から池は木に隠れて見えない）
  建物     … OSM の平屋 4 棟（2 棟はオレンジの屋根）を窓・シャッターつきに。医務室の東に大きな画面（A 席の写真）、
             駐車場に照明の柱
この範囲の自動の金網・OSM の壁・道路は models.json の replacesFence で、OSM の平屋は replaces で隠す。
カメラが近いときだけ読む・見せる（near）。
"""
import io
import json
import sys

import numpy as np
import shapely
import shapely.prepared
from PIL import Image, ImageDraw
from scipy import ndimage
from scipy.spatial import cKDTree
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

import config as C
import signs
from blender_ref import Ground
from glb import Builder, Glb, srgb_to_linear
from model_a_stand_front import frames
from model_paddock import bush, grid_slots, shutter_image, simple_building, tree, window_image
from model_pit_exit import pit_side
from model_stand_front import LIFT, Strip, ray_hit
from model_turn1 import Ortho, drape, drape_textured, mask_polygon, vehicle

MODEL_ID = "pit-infield"
NAME = "ピット出口の内側（看板の壁・駐車場・車・木）"
NEAR = 900
FROM, TO = 30, 108          # 調べるコースの点
# 範囲のおおよその形（平面の座標）。ここから、ピットレーンとコースの側・池（model_paddock.py）・1コーナー（model_turn1.py）・
# S字（model_d_stand_front.py）の範囲を除く
HAND = [(762, 150), (800, 136), (990, 330), (960, 345), (830, 372), (795, 352), (778, 300), (760, 285)]
# 看板の壁（コースの点 → 横の距離 m。ピットの側が −）。点 58〜104。間は直線で補う
WALL_B = [(57.6, -21.7), (97.0, -21.7), (100.0, -21.0), (104.0, -17.6)]
WALL_A_OSM = (820.0, 177.0)            # ピットウォールの先の壁（OSM の壁のうち、この点の近くのもの）
WALL_H = 1.1                # 看板の壁の高さ
WALL_T = 0.25
PANEL = 4.5                 # 看板 1 枚（赤 3.5m ＋ 紫の区切り 1m）の長さ
BOARD_NAME = "ORVEX"        # 看板の字（架空。signs.py の GARAGE_SIGNS の名前）
BOARD_RED, BOARD_PURPLE = "#c8102e", "#5a2a82"
# OSM の平屋（ID → 屋根の材質, 窓の帯の向き）。高さは OSM（structures.json）
HOUSES = {"184429425": "roof_terra", "184429426": "roof_terra", "184429427": "roof_flat", "184429428": "roof_flat"}
MEDICAL = "184429429"       # 医務室（形は model_paddock.py）。大きな画面はこの東
# 車の置き場（コースの点 s0〜s1、横の距離 lat の線に沿って並べる。種類の候補を順に）
ROWS = [
    (33, 47, -24.6, ["truck", "bus", "truck", "truck", "bus"]),                   # ピットウォールの先：白いトラック・バス
    (47.5, 55.5, -31.5, ["wrecker", "flatbed", "wrecker_w", "car"]),             # 医務室の東：レッカー車・積載車（写真の黄色い車）
    (58.5, 72, -24.2, ["bus", "bus", "bus", "bus"]),                              # 看板の壁の裏（動画）：マイクロバス
    (58.5, 71, -29.8, ["car", "car", "scissor", "car", "van"]),
]
CRATES = [(73, 95, -23.2, -32.0)]                       # 機材の箱を積む所（コースの点 s0〜s1、横の距離）
CRATE_EXTRA = [(73, 95, -27.6, ["forklift", "sweeper", "forklift"])]
SCREEN_AT = (44.5, -29.5)                               # 大きな画面（コースの点, 横の距離）
SCREEN = (6.4, 3.6, 3.4)                                # 画面の幅・高さ・下の端の高さ（写真では医務室の屋根の高さ）
LAMPS = [(812.0, 300.0), (868.0, 318.0), (906.0, 318.0)]   # 駐車場の照明の柱
# 白線の駐車場（航空写真）。車を置く
#   平屋の西 … 航空写真では区画の線が止まった車に隠れているので、車の列から測った並び（列の向き・始めの点・列と通路の順。
#              model_paddock.grid_slots の書き方）に置く
#   平屋の南 … 航空写真の白線から区画を探す（stall_slots）
LOT_WEST = [(779, 236), (801, 232), (814, 252), (813, 296), (792, 300), (780, 280)]
LOT_WEST_LAYOUT = ((0.6, -0.8), (781.0, 277.0), "SASSAS")
LOT_SOUTH = [(812, 296), (842, 278), (866, 300), (933, 324), (930, 338), (842, 362), (816, 330)]
LOT_FILL = (0.75, 0.4)      # 区画に車を置く割合（平屋の西、南）
# 木と植え込み（航空写真をなぞった形。航空写真は霞んで青く、木と舗装を色だけでは分けられないため）
TREE_BELT = [(806, 221), (818, 224), (832, 232), (842, 244), (852, 254), (862, 262), (868, 276), (872, 292), (866, 300),
             (856, 294), (850, 280), (838, 270), (832, 258), (818, 252), (810, 242), (804, 232)]   # 道と駐車場の間の木の帯
SHRUBS = [[(872, 286), (884, 290), (900, 306), (912, 322), (906, 336), (892, 330), (878, 312), (870, 300)],   # 斜面の植え込み
          [(803, 200), (812, 204), (818, 214), (812, 218), (804, 210)]]                                     # 出入り口の植え込み

COLORS = {
    "grass": ("#7d9850", 0.0, 1.0),
    "scrub": ("#66803f", 0.0, 1.0),
    "concrete": ("#bfc2bd", 0.0, 0.95),
    "back": ("#3a3f44", 0.0, 0.8),
    "rail_white": ("#eef0ee", 0.2, 0.5),
    # 建物
    "wall": ("#eef0ee", 0.0, 0.85),
    "roof_flat": ("#b9bdbd", 0.0, 0.9),
    "roof_terra": ("#b2684a", 0.0, 0.85),
    "parapet": ("#e3e6e4", 0.0, 0.85),
    # 車（model_turn1.vehicle と同じ名前も）
    "car_white": ("#e9eaea", 0.2, 0.4),
    "car_silver": ("#a9adb1", 0.5, 0.35),
    "car_dark": ("#2b2f35", 0.3, 0.4),
    "car_blue": ("#2f5a8f", 0.3, 0.4),
    "car_red": ("#a3262c", 0.3, 0.4),
    "glass": ("#1d252c", 0.1, 0.2),
    "box_blue": ("#2c6fb5", 0.1, 0.6),
    "chassis": ("#2f3236", 0.3, 0.6),
    "tyre": ("#1b1d1f", 0.0, 0.9),
    "stripe_green": ("#2f8a4c", 0.1, 0.5),       # マイクロバスの帯
    "yellow": ("#f0b800", 0.1, 0.5),             # レッカー車・フォークリフト
    "beacon": ("#ff7a00", 0.0, 0.4),
    "lift_blue": ("#2463b8", 0.2, 0.5),          # 高所作業車
    "steel": ("#8a9095", 0.5, 0.45),
    # 機材の箱
    "crate_black": ("#1f2226", 0.2, 0.6),
    "crate_grey": ("#7c8288", 0.4, 0.5),
    "crate_white": ("#dfe2e2", 0.1, 0.6),
    "crate_blue": ("#2b5ea8", 0.1, 0.6),
    "crate_red": ("#c42b31", 0.1, 0.6),
    "crate_pink": ("#e86f8c", 0.1, 0.6),
    # 画面・柱
    "screen": ("#141a22", 0.0, 0.3),
    "frame": ("#5c6166", 0.4, 0.5),
    "leg": ("#9da3a6", 0.3, 0.5),
    "lamp": ("#e9eee8", 0.1, 0.3),
    # 木
    "trunk": ("#7a6a55", 0.0, 1.0),
    "bush": ("#56732f", 0.0, 1.0),
    "bush2": ("#6b8a3a", 0.0, 1.0),
    "bush3": ("#4a6530", 0.0, 1.0),
}
FLAT = ("grass", "scrub")
CAR_COLORS = ("car_white", "car_white", "car_silver", "car_silver", "car_dark", "car_blue", "car_red")
CRATE_COLORS = ("crate_black", "crate_black", "crate_black", "crate_grey", "crate_grey", "crate_white", "crate_white",
                "crate_blue", "crate_red", "crate_pink")
CRATE_SIZES = [(1.2, 1.0, 0.8), (1.6, 1.2, 1.0), (2.0, 1.3, 1.2), (1.0, 0.8, 0.8), (2.4, 1.1, 1.2), (1.2, 1.6, 1.2)]
LOT_GREY = np.array([123, 127, 130])
LOT_LINE = np.array([214, 214, 206])


# ── コースに沿った座標 ──
class Track:
    def __init__(self, scene):
        pts, widths = scene["track"]["points"], scene["track"]["widths"]
        self.idx = list(range(FROM, TO + 1))
        self.strip = Strip(pts, self.idx)
        self.half = np.array([widths[i] / 2 for i in self.idx])
        pit_lat, pit_half = pit_side(scene, self.strip, self.idx)
        # レーンの外の縁（レーンが終わった所はコースの縁）
        self.lane_out = np.where(pit_lat < -0.5, np.minimum(pit_lat - pit_half, -self.half), -self.half)

    def j(self, s):
        return float(s) - FROM

    def line(self, s0, s1, lat, step=1.0):
        """コースの点 s0〜s1（小数も）の、横の距離 lat（数か関数 lat(s)）の線（平面の点の列）"""
        ss = np.arange(s0, s1 + 1e-6, step / 4.0)
        out = []
        for s in ss:
            j = min(int(np.floor(self.j(s))), len(self.idx) - 2)
            f = self.j(s) - j
            p = self.strip.p[j] * (1 - f) + self.strip.p[j + 1] * f
            sd = self.strip.side[j] * (1 - f) + self.strip.side[j + 1] * f
            sd /= np.linalg.norm(sd)
            out.append(p + sd * (lat(s) if callable(lat) else lat))
        return np.array(out)

    def rect(self, s0, s1, lat0, lat1):
        a, b = self.line(s0, s1, lat0), self.line(s0, s1, lat1)
        return Polygon([*a, *b[::-1]]).buffer(0)

    def frame(self, s, lat):
        """点 s・横 lat の位置と、進む向き（コースの進む向き）"""
        j = min(int(np.floor(self.j(s))), len(self.idx) - 2)
        f = self.j(s) - j
        p = self.strip.p[j] * (1 - f) + self.strip.p[j + 1] * f
        sd = self.strip.side[j] * (1 - f) + self.strip.side[j + 1] * f
        sd /= np.linalg.norm(sd)
        return p + sd * lat, np.array([-sd[1], sd[0]]), sd


def profile(table, s):
    st, v = np.array(table, dtype=np.float64).T
    return float(np.interp(s, st, v))


# ── 範囲 ──
def region(T, st, models):
    lane = Polygon([*T.strip.at(T.lane_out), *T.strip.at(np.full(len(T.idx), 80.0))[::-1]]).buffer(0)
    from model_paddock import BASIN, PAVED
    cut = [lane, Polygon(BASIN).buffer(0), Polygon(PAVED).buffer(0)]
    # 1コーナーの範囲は、自動の物を隠す多角形（土地の 3m 外まで）を 3m 縮めた所（そのモデルが地面を描く所）
    cut.append(Polygon(models["turn1"]["replacesFence"]).buffer(0).buffer(-3.0))
    cut.append(Polygon(models["d-stand-front"]["replacesFence"]).buffer(0))
    for b in st["buildings"]:
        if b["id"] in ("184422099", MEDICAL):
            cut.append(Polygon(b["footprint"]).buffer(0.6))
    area = Polygon(HAND).difference(unary_union(cut))
    return max(getattr(area, "geoms", [area]), key=lambda g: g.area)


def ground_cover(ortho, area, keep_paved):
    """地面の分け方：木の帯・植え込み（TREE_BELT・SHRUBS）、芝生（航空写真の色の濃い所）、ほかは舗装。
    keep_paved は必ず舗装（車を置く所）。返り値：舗装・芝生・木の下・植え込み"""
    x0, z0, x1, z1 = [float(np.floor(v)) for v in area.bounds]
    xs, zs, img = ortho.grid(x0, z0, x1 + 1, z1 + 1, 0.5)
    mx, mn = img.max(-1), img.min(-1)
    sat = (mx - mn) / np.maximum(mx, 1)
    grass = ndimage.binary_closing(ndimage.binary_opening(sat > 0.12, iterations=2), iterations=2)
    trees = Polygon(TREE_BELT).intersection(area).difference(keep_paved)
    shrubs = unary_union([Polygon(p) for p in SHRUBS]).intersection(area).difference(keep_paved).difference(trees)
    lawn = mask_polygon(grass, xs, zs, 0.5, 40).buffer(0.6).buffer(-1.0).simplify(0.5).intersection(area)
    lawn = unary_union([lawn, shrubs]).difference(trees).difference(keep_paved)
    paved = area.difference(trees).difference(lawn)
    return paved, lawn, trees, shrubs


def paved_texture(ortho, poly):
    """舗装の絵：灰色（航空写真の明るさを広くならした濃淡。道は暗く、駐車場は明るい）に、白線（航空写真の白い細い線）。
    1m に 4 画素。返り値：JPEG・画像の範囲"""
    x0, z0, x1, z1 = [float(np.floor(v)) for v in poly.bounds]
    x1, z1 = x1 + 1, z1 + 1
    xs, zs, img = ortho.grid(x0, z0, x1, z1, 0.5)
    mx, mn, m = img.max(-1), img.min(-1), img.mean(-1)
    sat = (mx - mn) / np.maximum(mx, 1)
    X, Z = np.meshgrid(xs + 0.25, zs + 0.25)
    inside = shapely.contains_xy(poly.buffer(-0.4), X, Z)
    white = (m > 165) & (sat < 0.16) & inside
    # 白い車・屋根の塊（2m 四方より太い白）は線ではない
    blobs = ndimage.binary_dilation(ndimage.binary_opening(white, structure=np.ones((4, 4))), iterations=1)
    line = white & ~blobs
    # 線の形（細長い）のかたまりだけ残す。小さな点・ずんぐりした塊（車の屋根の照り返し・縁石など）は除く
    lab, n = ndimage.label(line, structure=np.ones((3, 3)))
    keep = np.zeros(n + 1, bool)
    for k, sl in enumerate(ndimage.find_objects(lab), start=1):
        iy, ix = np.nonzero(lab[sl] == k)
        if len(iy) < 5:
            continue
        q = np.c_[ix, iy] * 0.5
        c = q.mean(0)
        _, v = np.linalg.eigh(np.cov((q - c).T))
        L, W = np.ptp((q - c) @ v[:, 1]) + 0.5, np.ptp((q - c) @ v[:, 0]) + 0.5
        keep[k] = L >= 2.0 and W <= 2.2 and L > W * 1.8
    line = keep[lab]
    # 明るさの濃淡：車より広い窓（4.5m）の中央値でならす
    lum = ndimage.median_filter(m, size=9)
    ref = np.median(lum[inside]) if inside.any() else 128.0
    k = np.clip(lum / max(ref, 1.0), 0.82, 1.12)[..., None]
    rng = np.random.default_rng(5)
    base = LOT_GREY * k + rng.normal(0, 3, img.shape[:2] + (1,))
    pic = np.where(line[..., None], LOT_LINE, base).clip(0, 255).astype(np.uint8)
    im = Image.fromarray(pic).resize((pic.shape[1] * 2, pic.shape[0] * 2), Image.NEAREST)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=82)
    return buf.getvalue(), (x0, z0, x1, z1), (X, Z, line)


def stall_slots(lines):
    """白線から駐車の区画を探す。区画の線は長さ 2.5〜7.5m の細い線（航空写真ではにじんで幅 2m ほど）で、
    となりの線と 2〜3.4m 離れて平行に並ぶ。線を 1 本ずつ（つながった白い点のかたまり）調べ、平行でとなり合う 2 本の間を 1 台分にする。
    そこから列に沿って 2.5m ずつ、両わきに白線が見える限り区画を延ばす（線がほかの線とつながって 1 本に見えない所も拾う）。
    返り値：[(中心, 車の向き), …]（車の向きは線の向き）"""
    X, Z, mask = lines
    lab, n = ndimage.label(mask, structure=np.ones((3, 3)))
    segs = []
    for k in range(1, n + 1):
        iy, ix = np.nonzero(lab == k)
        if len(iy) < 5:
            continue
        q = np.c_[X[iy, ix], Z[iy, ix]]
        c = q.mean(0)
        w, v = np.linalg.eigh(np.cov((q - c).T))
        axis = v[:, 1]
        along, across = (q - c) @ axis, (q - c) @ v[:, 0]
        L, W = along.max() - along.min() + 0.5, across.max() - across.min() + 0.5
        if 2.5 <= L <= 7.5 and W <= 2.2 and L > W * 1.8:
            segs.append((c, axis))
    slots = []
    for i, (ci, ai) in enumerate(segs):
        ni = np.array([-ai[1], ai[0]])
        best = None
        for j, (cj, aj) in enumerate(segs):
            if i == j or abs(ai @ aj) < 0.95:
                continue
            r = cj - ci
            if abs(r @ ai) < 1.4 and 2.0 <= r @ ni <= 3.4 and (best is None or r @ ni < best[0]):
                best = (r @ ni, cj)
        if best is not None:
            slots.append(((ci + best[1]) / 2, ai))
    # 列に沿って延ばす
    iy, ix = np.nonzero(mask)
    near = cKDTree(np.c_[X[iy, ix], Z[iy, ix]])
    found = [c for c, _ in slots]
    out = list(slots)
    has_line = lambda p, a: all(len(near.query_ball_point(p + a * f, 0.9)) >= 2 for f in (-1.2, 1.2))
    for c, a in slots:
        n = np.array([-a[1], a[0]])
        for sgn in (1, -1):
            for k in range(1, 16):
                q = c + n * 2.5 * k * sgn
                if not (has_line(q - n * 1.25, a) and has_line(q + n * 1.25, a)):
                    break
                if min(np.linalg.norm(np.array(found) - q, axis=1)) < 1.2:
                    continue
                found.append(q)
                out.append((q, a))
    return out


# ── 看板の壁 ──
def board_image():
    """看板の壁の 1 枚ぶん：赤地に白い字、右の端に紫の区切り（横:縦 ＝ 4.5:1.1）"""
    w, h = 1024, 256
    im = Image.new("RGB", (w, h), BOARD_RED)
    d = ImageDraw.Draw(im)
    split = int(w * 3.5 / PANEL)
    d.rectangle([split, 0, w, h], fill=BOARD_PURPLE)
    signs.draw_text(d, BOARD_NAME, 0, split, 40, h - 40, "#ffffff")
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=88)
    return buf.getvalue()


def board_wall(B, pts, ground, face_sign):
    """看板の壁：pts（平面の点の列）に沿って、厚さ WALL_T・高さ WALL_H。face_sign＝看板を向ける側（線の左が +1）。
    看板は PANEL m ごとに 1 枚。裏は濃い灰色、上はコンクリート"""
    line = LineString(pts)
    L = line.length
    n = max(1, int(round(L / PANEL)))
    for k in range(n):
        a = np.array(line.interpolate(L * k / n).coords[0])
        b = np.array(line.interpolate(L * (k + 1) / n).coords[0])
        d = (b - a) / np.linalg.norm(b - a)
        left = np.array([-d[1], d[0]])
        face = left * face_sign
        ga, gb = float(ground.surface(*a)) - 0.1, float(ground.surface(*b)) - 0.1
        fa, fb = a + face * WALL_T / 2, b + face * WALL_T / 2
        ba, bb = a - face * WALL_T / 2, b - face * WALL_T / 2
        B.textured_quad("wall_board", [fa[0], ga, fa[1]], [fb[0], gb, fb[1]], [fb[0], gb + WALL_H + 0.1, fb[1]],
                        [fa[0], ga + WALL_H + 0.1, fa[1]], (0.0, 0.0, 1.0, 1.0), [face[0], 0, face[1]])
        B.quad("back", [ba[0], ga, ba[1]], [bb[0], gb, bb[1]], [bb[0], gb + WALL_H + 0.1, bb[1]], [ba[0], ga + WALL_H + 0.1, ba[1]],
               [-face[0], 0, -face[1]])
        B.quad("concrete", [fa[0], ga + WALL_H + 0.1, fa[1]], [fb[0], gb + WALL_H + 0.1, fb[1]],
               [bb[0], gb + WALL_H + 0.1, bb[1]], [ba[0], ga + WALL_H + 0.1, ba[1]], [0, 1, 0])
    # 両端の小口
    for p, q in ((pts[0], pts[1]), (pts[-1], pts[-2])):
        p, q = np.asarray(p), np.asarray(q)
        d = (p - q) / np.linalg.norm(p - q)
        g = float(ground.surface(*p))
        B.box("back", [p[0], g + WALL_H / 2, p[1]], (0.04, WALL_H + 0.1, WALL_T), (d[1], -d[0]), "nobottom")


def wall_a_line(T, st):
    """ピットウォールの先の壁（OSM の細長い多角形）の、レーンの側の縁：点ごとの横の距離（無い所は None）"""
    target = Point(*WALL_A_OSM)
    wall = min((Polygon(w["points"]).buffer(0) for w in st["walls"] if w.get("closed") and len(w["points"]) > 3),
               key=lambda p: p.distance(target))
    out = []
    for k in range(len(T.idx)):
        d = ray_hit(T.strip.p[k], -T.strip.side[k], [wall.exterior], 40)
        out.append(None if d is None else -d)
    return out


# ── 車・機材 ──
def lift_y(ground, c, u, half):
    return max(float(ground.surface(*p)) for p in (c - u * half, c, c + u * half))


def special(B, kind, c, u, ground, color=None):
    """このモデルで足す車：マイクロバス・レッカー車・積載車・高所作業車・フォークリフト・清掃車。u＝前の向き。返り値：長さ"""
    c, u = np.asarray(c, dtype=np.float64), np.asarray(u, dtype=np.float64)
    side = np.array([-u[1], u[0]])
    at = lambda f, s=0.0: c + u * f + side * s
    if kind == "bus":                                     # マイクロバス（白、窓の帯、緑の帯）
        g = lift_y(ground, c, u, 3.3)
        B.box("car_white", [c[0], g + 1.55, c[1]], (6.99, 2.3, 2.03), u, "nobottom")
        B.box("glass", [at(0.2)[0], g + 1.95, at(0.2)[1]], (5.6, 0.72, 2.06), u, "nobottom")
        B.box("stripe_green", [c[0], g + 1.0, c[1]], (7.0, 0.22, 2.05), u, "nobottom")
        B.box("glass", [at(3.48)[0], g + 1.85, at(3.48)[1]], (0.06, 0.9, 1.9), u, "nobottom")
        return 7.0
    if kind in ("wrecker", "wrecker_w"):                  # レッカー車：運転台、荷台、斜めに上がるクレーンの腕、回転灯
        body = "yellow" if kind == "wrecker" else "car_white"
        g = lift_y(ground, c, u, 3.5)
        B.box("chassis", [c[0], g + 0.75, c[1]], (7.0, 0.5, 2.1), u, "nobottom")
        q = at(2.4)
        B.box(body, [q[0], g + 1.7, q[1]], (2.1, 2.2, 2.25), u, "nobottom")
        q = at(3.42)
        B.box("glass", [q[0], g + 2.15, q[1]], (0.06, 0.8, 2.1), u, "nobottom")
        q = at(2.4)
        B.box("beacon", [q[0], g + 2.9, q[1]], (0.25, 0.2, 1.2), u, "nobottom")
        q = at(-1.0)
        B.box(body, [q[0], g + 1.35, q[1]], (4.6, 0.7, 2.25), u, "nobottom")
        # クレーンの腕（後ろへ斜めに上がる）
        a, b = at(0.6), at(-3.2)
        sq = lambda p, y, r: [[p[0] + side[0] * dx * r + u[0] * dz * r, y, p[1] + side[1] * dx * r + u[1] * dz * r]
                              for dx, dz in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        B.hexa("steel", sq(a, g + 1.7, 0.22), sq(b, g + 3.4, 0.16))
        q = at(-3.3)
        B.box("chassis", [q[0], g + 2.4, q[1]], (0.08, 1.9, 0.08), u, "nobottom")      # 吊り具のワイヤ
        q = at(-3.5)
        B.box("chassis", [q[0], g + 0.9, q[1]], (0.5, 0.3, 1.9), u, "nobottom")         # 後ろの吊り上げ具
        return 7.2
    if kind == "flatbed":                                 # 積載車：運転台と、少し後ろへ下がる平らな荷台（白）
        g = lift_y(ground, c, u, 4.0)
        B.box("chassis", [c[0], g + 0.75, c[1]], (8.0, 0.5, 2.1), u, "nobottom")
        q = at(3.0)
        B.box("car_white", [q[0], g + 1.7, q[1]], (2.0, 2.2, 2.25), u, "nobottom")
        q = at(4.02)
        B.box("glass", [q[0], g + 2.15, q[1]], (0.06, 0.8, 2.1), u, "nobottom")
        q = at(3.0)
        B.box("beacon", [q[0], g + 2.9, q[1]], (0.25, 0.2, 1.2), u, "nobottom")
        w = side * 1.18
        f, b = at(1.8), at(-4.0)
        deck = lambda p, y: [[p[0] - w[0], y, p[1] - w[1]], [p[0] + w[0], y, p[1] + w[1]]]
        B.hexa("steel", deck(f, g + 1.25) + deck(b, g + 0.95)[::-1], deck(f, g + 1.45) + deck(b, g + 1.15)[::-1])
        return 8.2
    if kind == "scissor":                                 # 高所作業車（青い台、×の腕、手すりつきの床）
        g = lift_y(ground, c, u, 1.3)
        B.box("lift_blue", [c[0], g + 0.55, c[1]], (2.5, 0.8, 1.2), u, "nobottom")
        for s in (-0.5, 0.5):
            for lv in range(3):
                y0 = g + 1.0 + lv * 0.75
                for sgn in (1, -1):
                    p0, p1 = at(-1.0 * sgn, s), at(1.0 * sgn, s)
                    B.hexa("lift_blue", [[p0[0] - 0.03, y0, p0[1] - 0.03], [p0[0] + 0.03, y0, p0[1] - 0.03],
                                         [p0[0] + 0.03, y0, p0[1] + 0.03], [p0[0] - 0.03, y0, p0[1] + 0.03]],
                           [[p1[0] - 0.03, y0 + 0.75, p1[1] - 0.03], [p1[0] + 0.03, y0 + 0.75, p1[1] - 0.03],
                            [p1[0] + 0.03, y0 + 0.75, p1[1] + 0.03], [p1[0] - 0.03, y0 + 0.75, p1[1] + 0.03]])
        top = g + 3.3
        B.box("lift_blue", [c[0], top, c[1]], (2.6, 0.12, 1.25), u)
        B.railing("yellow", at(-1.25, -0.6), at(1.25, -0.6), top + 0.06, top + 0.06, height=1.0, every=0.85, rails=(0.5, 1.0))
        B.railing("yellow", at(-1.25, 0.6), at(1.25, 0.6), top + 0.06, top + 0.06, height=1.0, every=0.85, rails=(0.5, 1.0))
        return 2.6
    if kind == "forklift":                                # フォークリフト（黄色の車体、黒い柱と爪、屋根）
        g = lift_y(ground, c, u, 1.2)
        B.box("yellow", [c[0], g + 0.75, c[1]], (2.2, 1.0, 1.1), u, "nobottom")
        q = at(1.25)
        B.box("chassis", [q[0], g + 1.25, q[1]], (0.12, 2.5, 0.9), u, "nobottom")
        q = at(1.75)
        B.box("chassis", [q[0], g + 0.12, q[1]], (1.0, 0.06, 0.9), u)
        for f in (-0.6, 0.6):
            for s in (-0.5, 0.5):
                q = at(f, s)
                B.box("chassis", [q[0], g + 1.65, q[1]], (0.06, 1.0, 0.06), u, "nobottom")
        B.box("chassis", [c[0], g + 2.15, c[1]], (1.3, 0.06, 1.1), u)
        return 2.8
    if kind == "sweeper":                                 # 清掃車（白い運転台と箱、下に黒いブラシ）
        g = lift_y(ground, c, u, 2.7)
        q = at(1.9)
        B.box("car_white", [q[0], g + 1.4, q[1]], (1.8, 2.0, 2.1), u, "nobottom")
        q = at(2.82)
        B.box("glass", [q[0], g + 1.75, q[1]], (0.06, 0.8, 1.95), u, "nobottom")
        q = at(-0.8)
        B.box("car_white", [q[0], g + 1.55, q[1]], (3.4, 2.3, 2.2), u, "nobottom")
        q = at(0.6)
        B.box("tyre", [q[0], g + 0.25, q[1]], (1.0, 0.5, 2.3), u, "nobottom")
        q = at(1.9)
        B.box("beacon", [q[0], g + 2.5, q[1]], (0.25, 0.2, 1.0), u, "nobottom")
        return 5.6
    raise ValueError(kind)


LENGTH = {"car": 4.4, "van": 4.9, "truck": 9.0, "bus": 7.0, "wrecker": 7.2, "wrecker_w": 7.2, "flatbed": 8.2,
          "scissor": 2.6, "forklift": 2.8, "sweeper": 5.6}


def put(B, kind, c, u, ground, rng):
    if kind in ("car", "van", "truck"):
        color = str(rng.choice(CAR_COLORS)) if kind == "car" else ("car_white" if kind == "van" else str(rng.choice(["car_white", "car_white", "box_blue"])))
        vehicle(B, kind, c, u, ground, color)
    else:
        special(B, kind, c, u, ground)


def vehicle_row(B, T, ground, rng, allowed, s0, s1, lat, kinds):
    """コースの点 s0〜s1 の、横 lat の線に沿って、kinds を順に並べる（はみ出す物は置かない）"""
    line = LineString(T.line(s0, s1, lat))
    prep = shapely.prepared.prep(allowed)
    d, k, n = 1.0, 0, 0
    while d < line.length - 2:
        kind = kinds[k % len(kinds)]
        L = LENGTH[kind]
        if d + L > line.length:
            break
        c = np.array(line.interpolate(d + L / 2).coords[0])
        a, b = np.array(line.interpolate(d).coords[0]), np.array(line.interpolate(d + L).coords[0])
        u = (b - a) / np.linalg.norm(b - a)
        side = np.array([-u[1], u[0]])
        fp = Polygon([a - side * 1.2, b - side * 1.2, b + side * 1.2, a + side * 1.2])
        if prep.contains(fp):
            put(B, kind, c, u if rng.random() < 0.7 else -u, ground, rng)
            n += 1
        d += L + rng.uniform(0.8, 1.8)
        k += 1
    return n


def crate_yard(B, T, ground, rng, allowed, s0, s1, lat0, lat1):
    """機材の箱：列（コースに沿った向き）に、大きさ・色の違う箱を 1〜2 段に積む。ところどころ通り道を空ける"""
    prep = shapely.prepared.prep(allowed.buffer(-0.3))
    n = 0
    for r, lat in enumerate(np.arange(lat0 - 0.8, lat1, -1.7)):
        if r % 3 == 2:                                   # 2 列ごとに通り道
            continue
        line = LineString(T.line(s0, s1, lat))
        d = rng.uniform(0, 2)
        while d < line.length - 1:
            if rng.random() < 0.06:                      # 列の切れ目
                d += rng.uniform(2.5, 4.5)
                continue
            w, h, dep = CRATE_SIZES[int(rng.integers(len(CRATE_SIZES)))]
            a, b = np.array(line.interpolate(d).coords[0]), np.array(line.interpolate(min(line.length, d + w)).coords[0])
            if np.linalg.norm(b - a) < 0.5:
                break
            u = (b - a) / np.linalg.norm(b - a)
            c = (a + b) / 2
            side = np.array([-u[1], u[0]])
            fp = Polygon([a - side * dep / 2, b - side * dep / 2, b + side * dep / 2, a + side * dep / 2])
            if prep.contains(fp):
                g = lift_y(ground, c, u, w / 2)
                color = str(rng.choice(CRATE_COLORS))
                B.box(color, [c[0], g + h / 2, c[1]], (w * 0.97, h, dep), u, "nobottom")
                n += 1
                if rng.random() < 0.45:                  # 2 段目
                    w2, h2, d2 = CRATE_SIZES[int(rng.integers(len(CRATE_SIZES)))]
                    w2, d2 = min(w2, w), min(d2, dep)
                    B.box(str(rng.choice(CRATE_COLORS)), [c[0], g + h + h2 / 2, c[1]], (w2 * 0.97, h2, d2), u, "nobottom")
                    n += 1
            d += w + rng.uniform(0.05, 0.25)
    return n


def screen(B, c, face, ground):
    """大きな画面：黒い面と灰色の枠を、4 本の脚と後ろの支えで持ち上げる。face＝向ける先"""
    w, h, up = SCREEN
    c = np.asarray(c, dtype=np.float64)
    f = np.asarray(face, dtype=np.float64) - c
    f /= np.linalg.norm(f)
    u = np.array([-f[1], f[0]])
    g = float(ground.surface(*c))
    B.box("frame", [c[0], g + up + h / 2, c[1]], (w + 0.4, h + 0.4, 0.6), u)
    q = c + f * 0.31
    B.box("screen", [q[0], g + up + h / 2, q[1]], (w, h, 0.04), u)
    for sgn in (-1, 1):
        for back in (0.0, -1.4):
            p = c + u * sgn * w * 0.36 + f * back
            B.box("frame", [p[0], g + up / 2 + 0.1, p[1]], (0.3, up + 0.2, 0.3), u, "nobottom")
    p = c - f * 0.7
    B.box("frame", [p[0], g + 0.2, p[1]], (w * 0.85, 0.4, 2.0), u, "nobottom")


def lamp_post(B, c, ground, height=10.0, face=(1.0, 0.0)):
    """照明の柱：細い柱と、上の短い腕の先に灯具 2 つ"""
    c = np.asarray(c, dtype=np.float64)
    g = float(ground.surface(*c))
    B.box("leg", [c[0], g + height / 2, c[1]], (0.22, height, 0.22), (1, 0), "nobottom")
    f = np.asarray(face, dtype=np.float64)
    f /= np.linalg.norm(f)
    for s in (1, -1):
        q = c + f * 0.8 * s
        B.box("frame", [(c[0] + q[0]) / 2, g + height - 0.2, (c[1] + q[1]) / 2], (0.8, 0.1, 0.1), f)
        B.box("lamp", [q[0], g + height - 0.3, q[1]], (0.7, 0.18, 0.45), f)


def scatter_bushes(B, area, ground, rng, every=2.6):
    """植え込み：低い木のかたまりを散らす"""
    prep = shapely.prepared.prep(area.buffer(-0.5))
    minx, minz, maxx, maxz = area.bounds
    n = 0
    for x in np.arange(minx, maxx, every):
        for z in np.arange(minz, maxz, every):
            p = np.array([x, z]) + rng.uniform(-every * 0.4, every * 0.4, 2)
            if prep.contains(Point(*p)) and rng.random() < 0.7:
                bush(B, rng, p, ground, rng.uniform(0.9, 1.7))
                n += 1
    return n


def plant_trees(B, trees, ground, rng, every=3.0):
    """木の帯：背の高い木を密に。縁は植え込み"""
    inner = trees.buffer(-0.8)
    prep_in, prep_all = shapely.prepared.prep(inner), shapely.prepared.prep(trees)
    minx, minz, maxx, maxz = trees.bounds
    nt = nb = 0
    for x in np.arange(minx, maxx, every):
        for z in np.arange(minz, maxz, every):
            p = np.array([x, z]) + rng.uniform(-every * 0.4, every * 0.4, 2)
            if prep_in.contains(Point(*p)) and rng.random() < 0.85:
                tree(B, rng, p, ground, rng.uniform(6.0, 10.5))
                nt += 1
            elif prep_all.contains(Point(*p)) and rng.random() < 0.6:
                bush(B, rng, p, ground, rng.uniform(1.0, 1.8))
                nb += 1
    return nt, nb


def build(debug=None):
    scene = json.loads((C.OUT / "scene.json").read_text(encoding="utf-8"))
    st = json.loads((C.OUT / "structures.json").read_text(encoding="utf-8"))
    models = {m["id"]: m for m in json.loads((C.OUT / "models" / "models.json").read_text(encoding="utf-8"))["models"]}
    T = Track(scene)
    ground = Ground()
    ortho = Ortho()
    rng = np.random.default_rng(23)
    B = Builder(up=FLAT)

    area = region(T, st, models)
    fp = {b["id"]: Polygon(b["footprint"]).buffer(0) for b in st["buildings"] if b["id"] in (*HOUSES, MEDICAL)}
    houses = unary_union([fp[h] for h in HOUSES])

    # 車・機材を置く所（必ず舗装）
    zones = [T.rect(s0, s1, lat + 1.4, lat - 1.4) for s0, s1, lat, _ in ROWS]
    zones += [T.rect(s0, s1, lat0, lat1) for s0, s1, lat0, lat1 in CRATES]
    # 看板の壁の裏（壁から 1.5m）も舗装
    zones.append(T.rect(WALL_B[0][0], 100, WALL_B[0][1], WALL_B[0][1] - 1.5))
    keep_paved = unary_union(zones).intersection(area)
    paved, lawn, trees, shrubs = ground_cover(ortho, area.difference(houses.buffer(0.3)), keep_paved)

    # 地面
    pave_jpg, pave_bounds, lines = paved_texture(ortho, paved)
    drape_textured(B, "pave", paved, ground, pave_bounds)
    drape(B, "grass", lawn, ground)
    drape(B, "scrub", trees, ground)

    # 平屋（OSM の輪郭。窓とシャッター）
    for hid, roof in HOUSES.items():
        h = next(b for b in st["buildings"] if b["id"] == hid)
        rule = (lambda k, Lk, n, g0, top: [(g0 + 0.9, g0 + 2.3, "win")] if Lk > 6 else
                ([(g0 + 0.1, top - 1.1, "shutter")] if Lk > 3.5 else []))
        simple_building(B, h["footprint"], ground, h["height"], rule, roof_mat=roof, parapet=0.3)

    # 看板の壁：ピットウォールの先（OSM の壁）→ 出入り口の白い手すり → 点 58〜104
    st_arr = np.array(T.idx, dtype=np.float64)
    wa = wall_a_line(T, st)
    have = [k for k, v in enumerate(wa) if v is not None and 36 <= T.idx[k] <= 56]
    wall_a = None
    if have:
        k0, k1 = have[0], have[-1]
        lat_a = np.array([wa[k] for k in range(k0, k1 + 1)], dtype=np.float64) - WALL_T / 2
        wall_a = T.strip.p[k0:k1 + 1] + T.strip.side[k0:k1 + 1] * lat_a[:, None]
        board_wall(B, wall_a, ground, face_sign=-1)
    s_b0, s_b1 = WALL_B[0][0], WALL_B[-1][0]
    wall_b = T.line(s_b0, s_b1, lambda s: profile(WALL_B, s), step=2.0)
    board_wall(B, wall_b, ground, face_sign=-1)
    if wall_a is not None:
        a, b = wall_a[-1], wall_b[0]
        B.railing("rail_white", a, b, float(ground.surface(*a)), float(ground.surface(*b)), height=1.0, every=2.0, rails=(0.5, 0.95))

    # 車・機材（舗装の上、建物にかからない所）
    allowed = paved.difference(houses.buffer(1.0)).buffer(0.3).intersection(area)
    n_veh = 0
    for s0, s1, lat, kinds in ROWS:
        n_veh += vehicle_row(B, T, ground, rng, allowed, s0, s1, lat, kinds)
    n_crates = 0
    for s0, s1, lat0, lat1 in CRATES:
        n_crates += crate_yard(B, T, ground, rng, allowed.difference(
            unary_union([T.rect(a, b, lat - 1.6, lat + 1.6) for a, b, lat, _ in CRATE_EXTRA])), s0, s1, lat0, lat1)
    for s0, s1, lat, kinds in CRATE_EXTRA:
        n_veh += vehicle_row(B, T, ground, rng, allowed, s0, s1, lat, kinds)

    # 白線の駐車場の車
    taken = unary_union(zones).buffer(1.0)
    west = Polygon(LOT_WEST).intersection(allowed).difference(taken)
    west_slots, _ = grid_slots(max(getattr(west, "geoms", [west]), key=lambda g: g.area), *LOT_WEST_LAYOUT)
    n_cars = 0
    for lot, slots, fill in ((Polygon(LOT_WEST), west_slots, LOT_FILL[0]), (Polygon(LOT_SOUTH), stall_slots(lines), LOT_FILL[1])):
        park = shapely.prepared.prep(lot.intersection(allowed).difference(taken).buffer(-1.0))
        for c, d in slots:
            if not park.contains(Point(*c)) or rng.random() > fill:
                continue
            kind = "van" if rng.random() < 0.15 else "car"
            put(B, kind, c, d if rng.random() < 0.5 else -d, ground, rng)
            n_cars += 1

    # 木と植え込み
    n_trees, n_bushes = plant_trees(B, trees, ground, rng)
    n_bushes += scatter_bushes(B, shrubs, ground, rng)

    # 大きな画面（医務室の東、A 席の方を向ける）・照明の柱
    sc, _, _ = T.frame(*SCREEN_AT)
    stands = {s_["id"]: s_ for s_ in json.loads((C.OUT / "stands.json").read_text(encoding="utf-8"))}
    a1 = np.mean([np.array(sec["origin"])[[0, 2]] for sec in stands["A1"]["sections"]], axis=0)
    screen(B, sc, a1, ground)
    for p in LAMPS:
        lamp_post(B, p, ground)

    # 自動の金網・OSM の壁・道路を隠す範囲：この範囲と、看板の壁の線（レーンの外の縁から壁まで）
    wall_band = T.rect(44, 104, -T.half.max() - 0.5, -22.5).difference(
        Polygon([*T.strip.at(T.lane_out + 0.3), *T.strip.at(np.full(len(T.idx), 80.0))[::-1]]).buffer(0))
    hide = unary_union([area, wall_band.buffer(0.3)]).buffer(0.5).buffer(-0.5)
    hide = max(getattr(hide, "geoms", [hide]), key=lambda g: g.area)
    ring = list(Polygon(hide.exterior).simplify(0.6).exterior.coords)[:-1]

    if debug:
        debug_image(debug, ortho, area, paved, lawn, trees, zones, wall_a, wall_b, ring, T)

    glb = Glb()
    mats = {k: glb.material(k, srgb_to_linear(c), metallic=m, roughness=r) for k, (c, m, r) in COLORS.items()}
    mats["pave"] = glb.material("pave", image=pave_jpg, roughness=0.95, unlit=False)
    mats["wall_board"] = glb.material("wall_board", image=board_image(), roughness=0.6, unlit=False)
    mats["win"] = glb.material("win", image=window_image(), roughness=0.25, unlit=False)
    mats["shutter"] = glb.material("shutter", image=shutter_image(), roughness=0.7, unlit=False)
    counts = B.triangle_count()
    B.rename(mats)
    B.to_glb(glb, MODEL_ID)
    info = {"area": area.area, "paved": paved.area, "lawn": lawn.area, "trees_area": trees.area, "vehicles": n_veh,
            "crates": n_crates, "cars": n_cars, "trees": n_trees, "bushes": n_bushes}
    return glb, counts, [[round(float(x), 1), round(float(z), 1)] for x, z in ring], info


def debug_image(path, ortho, area, paved, lawn, trees, zones, wall_a, wall_b, ring, T):
    x0, z0, x1, z1 = 730, 110, 990, 380
    S = 4
    xs, zs, img = ortho.grid(x0, z0, x1, z1, 0.5)
    im = Image.fromarray(img.clip(0, 255).astype(np.uint8)).resize(((x1 - x0) * S, (z1 - z0) * S))
    ov = Image.new("RGBA", im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    P = lambda x, z: ((x - x0) * S, (z - z0) * S)
    for poly, col in ((lawn, (220, 220, 0, 70)), (trees, (0, 160, 0, 90)), (paved, (120, 120, 255, 40))):
        for g in getattr(poly, "geoms", [poly]):
            if g.geom_type == "Polygon" and not g.is_empty:
                d.polygon([P(*q) for q in g.exterior.coords], fill=col)
    for z in zones:
        for g in getattr(z, "geoms", [z]):
            d.line([P(*q) for q in g.exterior.coords], fill=(255, 128, 0, 255), width=2)
    for lot in (LOT_WEST, LOT_SOUTH):
        d.line([P(*q) for q in lot + [lot[0]]], fill=(255, 255, 255, 255), width=2)
    for w in (wall_a, wall_b):
        if w is not None:
            d.line([P(*q) for q in w], fill=(255, 0, 255, 255), width=3)
    d.line([P(*q) for q in ring + [ring[0]]], fill=(255, 0, 0, 255), width=2)
    for k, i in enumerate(T.idx):
        if i % 5 == 0:
            d.text(P(*T.strip.p[k]), str(i), fill=(255, 255, 0, 255))
    Image.alpha_composite(im.convert("RGBA"), ov).convert("RGB").save(path)


def register(ring):
    path = C.OUT / "models" / "models.json"
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"models": []}
    entry = {"id": MODEL_ID, "name": NAME, "file": f"{MODEL_ID}.glb", "replaces": list(HOUSES), "near": NEAR, "replacesFence": ring}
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
    debug = sys.argv[sys.argv.index("--debug") + 1] if "--debug" in sys.argv else None
    glb, counts, ring, info = build(debug)
    out = C.OUT / "models" / f"{MODEL_ID}.glb"
    out.parent.mkdir(parents=True, exist_ok=True)
    glb.write(out)
    register(ring)
    print(f"{NAME}: 三角形 {sum(counts.values())}（{', '.join(f'{k} {v}' for k, v in counts.items())}）")
    print(f"範囲 {info['area']:.0f}m²（舗装 {info['paved']:.0f}・芝生 {info['lawn']:.0f}・木の下 {info['trees_area']:.0f}）  "
          f"車・作業車 {info['vehicles']}  駐車場の車 {info['cars']}  機材の箱 {info['crates']}  木 {info['trees']}  植え込み {info['bushes']}  "
          f"{out}  {out.stat().st_size // 1024}KB")


if __name__ == "__main__":
    main()
