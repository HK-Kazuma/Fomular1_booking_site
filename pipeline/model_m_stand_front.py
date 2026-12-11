"""㉓ M 席の前（スプーンカーブの後半）：コースの外の緑の帯・アスファルトのランオフ・タイヤの壁・金網・通路と、
コースの内の芝生・ロゴを描いた黒い舗装・看板の壁、電柱と電線・照明の塔・送電鉄塔。.glb に書き出す。

  python model_m_stand_front.py   # → web/assets/models/m-stand-front.glb、models.json に登録

M 席からの写真・航空写真から（中心線の点 852〜995。横の距離は中心線から、＋＝コースの外＝M 席の側。
Strip の横の向きを逆にしてある。幅は「中心線に沿ってまっすぐに伸ばした航空写真」の明るさの境目で測った）：
  ＋の側（コーナーの外。点 893〜995）
    コースの縁に緑に塗った帯（PAINT_TO まで）、濃いアスファルトのランオフ（点 947 まで。その先は無し）、
    薄い色のランオフ（写真：茶色がかった灰色にタイヤの跡）、タイヤの前の砂利の帯、白いタイヤの壁（点 915〜918 は切れ目）。
    タイヤの裏：L 席の側（点 893〜915）は青緑の看板の壁、M 席の前は無し、N 席の側（点 945〜）は紺の看板の壁（写真）。
    その裏に緑の低い金網（写真）、通路（アスファルト）、スタンドまで枯れた芝生の斜面。
    通路のわきにコンクリートの電柱（スピーカー・照明つき）と電線、照明の鉄塔（写真）。タイヤの切れ目に黄色いクレーン車
  −の側（コーナーの内）
    赤白の縁石（scene.json の縁石の区間）、枯れた芝生（写真）、ロゴを描いた黒い舗装（航空写真の舗装の広場。
    今は黒く塗り直して白い線で鈴鹿サーキット全体のコースの図と 2 行の字「SUZUKA」「CIRCUIT」）、点 950 から先は紺の看板の壁、
    点 952 のあたりで芝生を横切る管理用の道
  送電鉄塔 … OSM の鉄塔 3 基（M 席の裏・北東・南）と電線
M 席の座席の色（灰色のベンチ・枯れた芝生の色の床）は js/scene/standStyle.js。
この範囲の自動の金網・OSM の壁・道路・縁石は models.json の replacesFence・replacesKerbs で隠す。看板の名前はすべて架空。
"""
import io
import json

import numpy as np
from PIL import Image, ImageDraw
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

import config as C
import signs
from blender_ref import Ground
from glb import Builder, Glb, srgb_to_linear
from model_a_stand_front import bar, frames, mesh_panel
from model_b_stand import pylon
from model_d_stand_front import check_no_fold, green_link_png, kerb_runs
from model_e_stand_front import board_wall, jpeg
from model_g_stand_front import oriented
from model_stand_front import LIFT, Strip
from model_turn1 import (TYRE_D, drape, drape_textured, edge_stripes, horn, layered, profile, stand_front, tyre_images,
                         tyre_wall, wires)

MODEL_ID = "m-stand-front"
NAME = "M席の前（スプーンカーブの後半のランオフ・タイヤ・金網・ロゴの黒い舗装・電柱・送電鉄塔）"
NEAR = 900
STANDS = ("M",)
OTHER_STANDS = ("L", "N")   # 金網・通路がこのスタンドの区画に入らないようにする
FROM, TO = 852, 995         # 中心線の点の範囲（内側の芝生と黒い舗装はここから）
OUT_FROM = 893              # 外側（M 席の側）を描くのはここから（手前は L 席の前。OSM の L 席の輪郭がタイヤの線まで来ている）
KERB_W = 1.5

# ── ＋の側（コーナーの外） ──
PAINT_TO = 10.5             # 緑に塗った帯の外の端
# 濃いアスファルトのランオフの外の端（点の番号 → 横の距離 m）。点 947 から先は無し（薄い色のランオフだけ）
DARK = [(885, 28.0), (900, 30.0), (905, 30.5), (910, 31.0), (915, 31.5), (920, 32.0), (925, 31.5), (930, 30.0),
        (935, 27.0), (940, 23.0), (944, 17.0), (947, PAINT_TO)]
DARK_END = 947
# タイヤの壁の前の面（航空写真の白い線。点 915〜918 は切れ目）
BARRIER = [(885, 40.0), (890, 41.0), (895, 41.0), (900, 40.0), (905, 40.0), (910, 37.0), (915, 34.0), (918, 37.0),
           (920, 38.0), (925, 39.5), (930, 41.5), (935, 41.5), (940, 38.5), (945, 33.5), (950, 32.0), (955, 30.0),
           (960, 28.5), (965, 27.0), (970, 24.0), (975, 21.0), (980, 18.0), (985, 15.0), (990, 13.0), (995, 12.0)]
TYRE_GAP = (915.5, 918.0)   # タイヤの壁の切れ目（ランオフへの出入り口。黄色いクレーン車を置く）
GRAVEL = 1.6                # タイヤの前の砂利の帯（写真）
L_BOARDS = (893, 915)       # タイヤの裏の看板の壁：L 席の側（青緑）
N_BOARDS = (945, 995)       #                      N 席の側（紺。端は青緑）
FENCE_GAP = 0.6             # タイヤ（看板の壁）の裏から金網まで
FENCE_H = 1.9               # 緑の低い金網の高さ（写真：人の背くらい）
WALK = (0.4, 3.2)           # 金網の裏の通路（金網からの距離）
SLOPE_FREE = 8.0            # スタンドの無い所の、通路の先の芝生の幅
STAND_NEAR = 30.0           # 通路の先、これより近くにスタンドがあればスタンドまで芝生
POLES = (903, 921, 936, 951, 966)   # 通路のわきのコンクリートの電柱（点の番号。写真）
SPEAKER_POLES = (921, 951)          # うち、スピーカーを付ける柱
LIGHT_TOWER = 897                   # 照明の鉄塔（写真の左の格子の塔）
CRANE_AT = 916.7                    # タイヤの切れ目の黄色いクレーン車

# ── −の側（コーナーの内） ──
# 枯れた芝生の内の端＝黒い舗装の縁（航空写真の、芝生と舗装の広場の境目）
GRASS_IN = [(852, 13.0), (860, 13.5), (870, 14.5), (880, 19.0), (890, 24.0), (900, 24.5), (910, 25.5), (920, 26.0),
            (930, 27.0), (935, 29.0), (940, 33.0), (945, 38.0), (947, 40.0)]
GRASS_END = 947             # ここから先は看板の壁まで芝生
# 黒い舗装の南西の縁（点 947 から先。航空写真の舗装の縁の線）と、その先の南の縁（平面の座標）。
# 南の縁はロゴの字の南の端より先まで（写真では舗装は OSM の管理用の道 31 まで続く。その間は L 席の前のモデルの黒い舗装）
PAVE_EDGE = [(947, 40.0), (950, 39.5), (955, 37.5), (960, 34.0), (966, 31.0)]
PAVE_SOUTH = [(-905.0, -431.0), (-894.0, -420.0), (-885.0, -410.0), (-868.0, -402.0), (-852.0, -397.0), (-838.0, -404.0),
              (-826.0, -418.0), (-815.0, -432.0), (-806.0, -436.0)]
# 看板の壁（点 950 から先。航空写真の白い壁の線。写真では紺の看板）
INNER_WALL = [(950, 37.0), (953, 34.5), (957, 29.0), (961, 23.0), (965, 17.5), (968, 14.0), (972, 12.5), (980, 11.5),
              (985, 10.3), (990, 9.3), (995, 8.5)]
BEHIND_WALL = 8.0           # 看板の壁の裏の芝生の幅（点 966 から先。手前は黒い舗装まで）
SERVICE_ROAD = ((955, 6.5), (946, 39.0), 4.0)   # 芝生を横切る管理用の道：コースの縁の点 → 黒い舗装の縁の点、幅

# ── ロゴ（黒い舗装に白い線。M 席からの写真を真上から見た形に直して測った：鈴鹿サーキット全体のコースの図と、
#    その南西に 2 行の字。字は北西から南東へ読む向きで、字の上は北東＝コースの図の側） ──
# コースの図：長い向きの両端（北の端がヘアピン・スプーンの側、南の端が 1・2 コーナーの側）、幅。写真の図は横に強くつぶした形（8 の字の輪が
# 細い棒になり、立体交差のあたりが折れ目になる）なので、縦横の倍率は別々にする
LOGO_OUTLINE = ((-875.0, -511.0), (-834.0, -432.0), 14.0)
OUTLINE_BAND = 6.4          # コースの図の帯の幅（白い線はこの帯の縁。写真：太い帯の輪郭）
OUTLINE_LINE = 1.7          # 白い線の太さ
LOGO_LINES = [("SUZUKA", (-894.0, -483.0), (-844.5, -429.0)),   # 字と、その行の中心の線の両端
              ("CIRCUIT", (-902.0, -474.0), (-855.0, -417.0))]
TEXT_H = 9.5                # 字の高さ
LOGO_RES = 0.12             # 黒い舗装の画像の 1 ピクセル（m）
TEXT_STRETCH = 1.8          # 字を横へ伸ばす上限（写真の字は横長）

# ── 送電鉄塔（OSM の power=tower）と、腕の向き（電線に直角） ──
PYLONS = [(-871.0, -643.0), (-1029.0, -520.0), (-1019.0, -340.0)]
PYLON_SPAN_END = [(-760.0, -730.0), (-1010.0, -160.0)]   # 両端の鉄塔から先へ伸ばす電線の向かう先（画面の外へ）

COLORS = {
    "dry_grass": ("#a3966a", 0.0, 1.0),      # 枯れた芝生（写真：冬の薄茶色）
    "asphalt": ("#4b4f52", 0.0, 0.95),       # 濃いアスファルトのランオフ
    "runoff": ("#9a948a", 0.0, 0.95),        # 薄い色のランオフ（写真：茶色がかった灰色）
    "gravel": ("#a89e8c", 0.0, 1.0),         # タイヤの前の砂利
    "paint": ("#22a07a", 0.0, 0.8),          # コースの縁の緑の帯
    "walk": ("#6d7175", 0.0, 0.95),          # 金網の裏の通路（アスファルト）
    "road": ("#3a3d40", 0.0, 0.95),          # 芝生を横切る管理用の道
    "kerb_red": ("#c8102e", 0.0, 0.7),
    "kerb_white": ("#f2f2ef", 0.0, 0.7),
    "tyre": ("#e4e6e4", 0.0, 0.9),
    "wall": ("#e1e3df", 0.0, 0.9),
    "orange": ("#e8742a", 0.0, 0.7),
    "post": ("#2f6a4b", 0.2, 0.55),          # 緑の金網の支柱・横の棒
    "pole": ("#b3b5b1", 0.0, 0.9),           # コンクリートの電柱
    "insulator": ("#e6e2da", 0.1, 0.4),
    "wire": ("#2a2d30", 0.3, 0.6),
    "frame": ("#5c6166", 0.4, 0.5),
    "lamp": ("#e9eee8", 0.1, 0.3),
    "lattice": ("#9aa1a5", 0.6, 0.45),       # 照明の鉄塔（亜鉛めっき）
    "pylon": ("#a9b0b3", 0.6, 0.45),         # 送電鉄塔
    "crane": ("#f0b81c", 0.1, 0.6),          # 黄色いクレーン車
    "glass": ("#1d252c", 0.1, 0.2),
    "black": ("#1c1f22", 0.0, 0.8),
}
FLAT = ("dry_grass", "asphalt", "runoff", "gravel", "paint", "walk", "road")

# 看板のアトラス（384×96。名前はすべて作りもの。色だけ写真に合わせる）
ATLAS = [("NEXARU", "#1b2a4a", "#ffffff"),      # 0 紺地に白（N 席の側・内側の壁。写真の紺の看板）
         ("MIRAKO", "#22325e", "#ffffff"),      # 1 紺地に白
         ("OKUSORA", "#0f8f9c", "#ffffff"),     # 2 青緑地に白（L 席の側・N 席の側の端。写真の青緑の看板）
         ("TOVANI", "#0b7f8c", "#e8f6f3")]      # 3 青緑地に薄い字
BOARD_PX = (384, 96)
NAVY_CELLS = [0, 1]
TEAL_CELLS = [2, 3]
N_TEAL_FROM = 982           # N 席の側の看板の壁は、ここから先は青緑（写真の右端）


def board_atlas():
    w, h = BOARD_PX
    img = Image.new("RGB", (w, h * len(ATLAS)), "#ffffff")
    d = ImageDraw.Draw(img)
    for i, (name, bg, fg) in enumerate(ATLAS):
        y = i * h
        d.rectangle([0, y, w, y + h], fill=bg)
        signs.draw_text(d, name, 12, w - 12, y + 12, y + h - 12, fg)
    return jpeg(img, 90)


def board_uv(i):
    h = BOARD_PX[1] * len(ATLAS)
    return (0.0, (i * BOARD_PX[1] + 2) / h, 1.0, ((i + 1) * BOARD_PX[1] - 2) / h)


# ── ロゴの黒い舗装 ──
def track_outline(pts):
    """鈴鹿サーキット全体のコースの図の形（平面）：中心線を LOGO_OUTLINE の枠（長い向きの両端・幅）に回して縮めた点の列。
    長い向き・幅の向きをそれぞれ枠に合わせる（裏返しにはしない）。1・2 コーナーの側（点 150 のあたり）を枠の終わりの端に向ける"""
    (ax, az), (bx, bz), width = LOGO_OUTLINE
    q = np.array([[p[0], p[2]] for p in pts])
    q = q - q.mean(0)
    _, _, vt = np.linalg.svd(q, full_matrices=False)
    a = vt[0]
    rot = np.array([a, [-a[1], a[0]]])                      # 回すだけ（行列式 1）
    q = q @ rot.T
    if q[150][0] < 0:                                       # 1・2 コーナーの側を長い向きの＋の端に
        q = -q
    q = q - (q.min(0) + q.max(0)) / 2
    size = q.max(0) - q.min(0)
    u = np.array([bx - ax, bz - az])
    length = float(np.linalg.norm(u))
    u = u / length
    m = np.array([u, [-u[1], u[0]]])                        # 枠の向きへ回す（行列式 1）
    return (q * [length / size[0], width / size[1]]) @ m + [(ax + bx) / 2, (az + bz) / 2]


def logo_image(poly, pts):
    """黒い舗装の絵：濃い黒にかすかなむら、白い線でコースの図と2行の字。画像の範囲（x0, z0, x1, z1）も返す"""
    x0, z0, x1, z1 = [float(v) for v in poly.bounds]
    w, h = int(np.ceil((x1 - x0) / LOGO_RES)), int(np.ceil((z1 - z0) / LOGO_RES))
    rng = np.random.default_rng(7)
    base = np.array([38.0, 41.0, 44.0])
    noise = rng.normal(0, 2.2, (h // 8 + 1, w // 8 + 1, 1))
    pic = base + np.kron(noise, np.ones((8, 8, 1)))[:h, :w]
    img = Image.fromarray(pic.clip(0, 255).astype(np.uint8))
    d = ImageDraw.Draw(img)
    white = (236, 236, 230)
    px = lambda x, z: ((x - x0) / LOGO_RES, (z - z0) / LOGO_RES)
    # コースの図：太い帯（中心線を OUTLINE_BAND の幅に）の縁を、帯の内側へ OUTLINE_LINE の太さの白い線で（写真）。
    # とても小さい穴は帯に埋める。白＝帯の中で、帯を細らせた形の外
    q = track_outline(pts)
    band = LineString([*q, q[0]]).simplify(0.15).buffer(OUTLINE_BAND / 2)
    band = unary_union([Polygon(pg.exterior, [r for r in pg.interiors if Polygon(r).area > 6.0])
                        for pg in getattr(band, "geoms", [band])])
    inner = band.buffer(-OUTLINE_LINE)
    mask = Image.new("L", img.size, 0)
    dm = ImageDraw.Draw(mask)
    ring = lambda c: [px(x, z) for x, z in c]
    for shape, on, off in ((band, 255, 0), (inner, 0, 255)):
        for pg in getattr(shape, "geoms", [shape]):
            dm.polygon(ring(pg.exterior.coords), fill=on)
            for hole in pg.interiors:
                dm.polygon(ring(hole.coords), fill=off)
    for pg in getattr(band, "geoms", [band]):
        for hole in pg.interiors:
            dm.polygon(ring(hole.coords), fill=0)
    img.paste(white, (0, 0), mask)
    # 字：行の中心の線に沿って（字の上は線の向きの左＝北東）。高さ TEXT_H、横は TEXT_STRETCH 倍まで伸ばして線の長さに収める
    for text, (sx, sz), (ex, ez) in LOGO_LINES:
        f = signs.font(200)
        l, t, r, b = d.textbbox((0, 0), text, font=f)
        layer = Image.new("L", (r - l + 4, b - t + 4), 0)
        ImageDraw.Draw(layer).text((2 - l, 2 - t), text, font=f, fill=255)
        length = float(np.hypot(ex - sx, ez - sz))
        th = int(TEXT_H / LOGO_RES)
        tw = min(int(length / LOGO_RES), int(layer.width * th / layer.height * TEXT_STRETCH))
        layer = layer.resize((tw, th), Image.BILINEAR)
        angle = np.degrees(np.arctan2(ez - sz, ex - sx))     # 画像の下＝南なので、時計回りの角
        layer = layer.rotate(-angle, resample=Image.BICUBIC, expand=True)
        c = px((sx + ex) / 2, (sz + ez) / 2)
        img.paste(Image.new("RGB", layer.size, white), (int(c[0] - layer.width / 2), int(c[1] - layer.height / 2)), layer)
    return jpeg(img, 85), (x0, z0, x0 + w * LOGO_RES, z0 + h * LOGO_RES)


# ── ＋の側の物 ──
def low_green_fence(B, Bmesh, line, ground, every=2.5):
    """緑の低い金網：柱・上と下と中ほどの横の棒・網（写真）"""
    fr = frames(line, every, ground)
    for p, s, g in fr:
        B.box("post", [p[0], g + FENCE_H / 2, p[1]], (0.07, FENCE_H, 0.07), (s[1], -s[0]), "nobottom")
    walked = 0.0
    for (pa, sa, ga), (pb, sb, gb) in zip(fr, fr[1:]):
        walked = mesh_panel(Bmesh, pa, pb, ga, gb, 0.06, FENCE_H - 0.04, walked, -sa)
        for y in (0.08, FENCE_H * 0.5, FENCE_H - 0.03):
            bar(B, "post", pa, pb, ga, gb, y - 0.03, y + 0.03, 0.05, closed=False)


def concrete_pole(B, c, along, ground, height=12.0):
    """コンクリートの電柱：上へ細くなる柱・腕木と碍子（写真）。返り値：電線をかける点（3本）と、柱の足もとの高さ"""
    c = np.asarray(c, dtype=np.float64)
    along = np.asarray(along, dtype=np.float64) / np.linalg.norm(along)
    g = float(ground.surface(*c)) - 0.3
    sq = lambda r, y: [[c[0] + dx * r, y, c[1] + dz * r] for dx, dz in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    B.hexa("pole", sq(0.17, g), sq(0.1, g + height + 0.3))
    side = np.array([-along[1], along[0]])          # 腕木の向き（電線に直角）
    hooks = []
    y = g + height - 0.4
    B.box("frame", [c[0], y, c[1]], (2.2, 0.1, 0.1), side)
    for f in (-0.45, 0.0, 0.45):
        q = c + side * f * 2.2
        B.box("insulator", [q[0], y + 0.14, q[1]], (0.1, 0.18, 0.1), side, "nobottom")
        hooks.append(np.array([q[0], y + 0.23, q[1]]))
    return hooks, g


def pole_fixtures(B, c, toward, g, speakers, height=12.0):
    """電柱の照明（コースへ向けた灯具2つ）と、speakers ならラッパ形のスピーカー・中継カメラの箱。toward＝コースの向き"""
    c = np.asarray(c, dtype=np.float64)
    t = np.asarray(toward, dtype=np.float64)
    u = np.array([-t[1], t[0]])
    y = g + height - 2.0
    q = c + t * 0.55
    B.box("frame", [(c[0] + q[0]) / 2, y, (c[1] + q[1]) / 2], (0.08, 0.08, 1.1), u)
    for k in (-1, 1):
        p = q + u * k * 0.35
        B.box("frame", [p[0], y, p[1]], (0.6, 0.5, 0.25), u)
        f = p + t * 0.13
        B.box("lamp", [f[0], y - 0.02, f[1]], (0.5, 0.4, 0.03), u)
    if speakers:
        for k, ang in enumerate((-35.0, 35.0)):
            a = np.radians(ang)
            d = t * np.cos(a) + u * np.sin(a)
            horn(B, c, d, g + height - 3.6 - k * 0.1)
        B.box("frame", [c[0], g + height - 3.6, c[1]], (0.5, 0.08, 0.5), u)
        # 中継カメラの箱（写真の電柱の白い箱）
        p = c + t * 0.3
        B.box("lamp", [p[0], g + height - 5.0, p[1]], (0.35, 0.45, 0.45), u)


def light_tower(B, c, toward, ground, height=20.0, base=0.9):
    """照明の鉄塔：三角でなく四角の細い格子の塔、上に足場と灯具の列（写真の左の塔）"""
    c = np.asarray(c, dtype=np.float64)
    t = np.asarray(toward, dtype=np.float64) / np.linalg.norm(toward)
    u = np.array([-t[1], t[0]])
    g = float(ground.surface(*c)) - 0.2
    half = lambda y: float(np.interp(y, [0, height], [base, 0.45]))
    corners = lambda y: [c + (t * sx + u * sz) * half(y) for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1))]

    def member(p, yp, q, yq, r):
        sq = lambda m, y: [[m[0] + dx, y, m[1] + dz] for dx, dz in ((-r, -r), (r, -r), (r, r), (-r, r))]
        B.hexa("lattice", sq(p, g + yp), sq(q, g + yq))
    levels = np.linspace(0, height, 9)
    for ya, yb in zip(levels, levels[1:]):
        ca, cb = corners(ya), corners(yb)
        for i in range(4):
            j = (i + 1) % 4
            member(ca[i], ya, cb[i], yb, 0.07)
            member(cb[i], yb, cb[j], yb, 0.035)
            member(ca[i], ya, cb[j], yb, 0.025)
    # 上の足場と手すり、コースへ向けた灯具の列
    top = g + height
    B.box("frame", [c[0], top, c[1]], (2.4, 0.12, 2.0), u)
    B.railing("lattice", c - u * 1.2 - t * 1.0, c + u * 1.2 - t * 1.0, top, top, height=1.0, every=1.2, rails=(0.5, 1.0))
    for k in (-1, 0, 1):
        p = c + u * k * 0.75 + t * 0.9
        B.box("frame", [p[0], top + 1.1, p[1]], (0.65, 0.65, 0.3), u)
        f = p + t * 0.16
        B.box("lamp", [f[0], top + 1.1, f[1]], (0.55, 0.55, 0.03), u)


def crane_truck(B, c, d, ground):
    """黄色いクレーン車（コースから車を吊り上げる回収車）：運転台・荷台・折りたたんだ腕（写真の左の黄色い車）"""
    c = np.asarray(c, dtype=np.float64)
    d = np.asarray(d, dtype=np.float64) / np.linalg.norm(d)
    s = np.array([-d[1], d[0]])
    g = float(ground.surface(*c))
    B.box("black", [c[0], g + 0.55, c[1]], (7.0, 0.6, 2.2), d)
    q = c + d * 2.6
    B.box("crane", [q[0], g + 1.9, q[1]], (1.8, 2.1, 2.4), d)
    w = q + d * 0.91
    B.box("glass", [w[0], g + 2.3, w[1]], (0.02, 0.9, 2.1), d)
    q = c - d * 0.8
    B.box("crane", [q[0], g + 1.3, q[1]], (4.6, 0.9, 2.3), d)
    q = c - d * 1.6
    B.box("crane", [q[0], g + 2.2, q[1]], (1.2, 0.9, 1.2), d)      # 腕の根もと
    # 腕：根もとから前（運転台の上）へ斜めに
    a, b = q, c + d * 3.0
    sqr = lambda m, y, r: [[m[0] + s[0] * r * sx + d[0] * r * sz, y + r * sy, m[1] + s[1] * r * sx + d[1] * r * sz]
                           for sx, sy, sz in ((-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0))]
    B.hexa("crane", sqr(a, g + 2.7, 0.3), sqr(b, g + 3.4, 0.22))
    B.box("frame", [b[0], g + 2.9, b[1]], (0.25, 0.9, 0.25), d)


def pylon_line(B, ground):
    """送電鉄塔と電線：腕は前後の鉄塔の向きの二等分に直角。電線は腕の先どうし（3段×両側）とてっぺんの架空地線"""
    import model_b_stand as MB
    P = [np.asarray(p, dtype=np.float64) for p in PYLONS]
    ends = [np.asarray(p, dtype=np.float64) for p in PYLON_SPAN_END]
    chain = [ends[0], *P, ends[1]]
    tips = []
    for k, p in enumerate(P):
        a = chain[k + 1] - chain[k]
        b = chain[k + 2] - chain[k + 1]
        t = a / np.linalg.norm(a) + b / np.linalg.norm(b)
        t /= np.linalg.norm(t)
        arms = np.array([-t[1], t[0]])                 # 腕＝電線の向きに直角
        pylon(B, p, ground, arms=arms)
        g = float(ground.surface(*p)) - 0.3
        half = lambda y: float(np.interp(y, [0, 30, MB.PYLON_H], [MB.PYLON_BASE, 1.3, 0.9]))
        pts = []
        for y, reach in ((30.0, 6.5), (35.0, 6.0), (40.0, 5.5)):
            for sgn in (-1, 1):
                q = p + arms * sgn * (half(y) + reach)
                pts.append(np.array([q[0], g + y - 2.0, q[1]]))
        for sgn in (-1, 1):
            q = p + arms * sgn * (half(MB.PYLON_H) + 2.5)
            pts.append(np.array([q[0], g + MB.PYLON_H + 1.5, q[1]]))
        tips.append(pts)
    for a, b in zip(tips, tips[1:]):
        for pa, pb in zip(a, b):
            span = float(np.linalg.norm(pb - pa))
            wires(B, pa, pb, sag=span * 0.025, pieces=14)
    # 両端の鉄塔から先：同じ高さのまま、遠くへ（下がりながら）伸ばす
    for k, end in ((0, ends[0]), (len(P) - 1, ends[1])):
        p = P[k]
        d = (end - p) / np.linalg.norm(end - p)
        for q in tips[k]:
            far = q + np.array([d[0], 0.0, d[1]]) * 120.0 + np.array([0.0, -3.0, 0.0])
            wires(B, q, far, sag=2.5, pieces=8)


def build():
    scene = json.loads((C.OUT / "scene.json").read_text(encoding="utf-8"))
    pts, widths = scene["track"]["points"], scene["track"]["widths"]
    ground = Ground()
    B, Bmesh = Builder(up=FLAT), Builder()
    rings = []

    idx = list(range(FROM, TO + 1))
    S = Strip(pts, idx)
    S.side = -S.side                                  # ＋＝コースの外（M 席の側）
    half = np.array([widths[i] / 2 for i in idx])
    st = np.array(idx)
    seg = lambda lo, hi: (st[:-1] >= lo) & (st[:-1] < hi)
    jj = lambda s: int(np.searchsorted(st, s))
    outside = seg(OUT_FROM, TO)

    # 縁石（scene.json の区間。横を逆にしたので左右も逆）
    on_kerb = {1: np.zeros(len(st), bool), -1: np.zeros(len(st), bool)}
    kerbs = [(-side, a, b) for side, a, b in kerb_runs(scene, FROM, TO)]
    for side, a, b in kerbs:
        if side > 0 and b <= OUT_FROM:
            continue
        a = max(a, OUT_FROM) if side > 0 else a
        on_kerb[side][(st >= a) & (st <= b)] = True
        edge_stripes(B, S, half, jj(a), jj(b), side, KERB_W, ("kerb_red", "kerb_white"), True, ground)
    start = {s: half + np.where(on_kerb[s], KERB_W - 0.1, 0.0) for s in (1, -1)}

    # ══ ＋の側（コーナーの外） ══
    barrier = profile(BARRIER, st)
    dark = np.maximum(profile(DARK, st), start[1] + 0.1)
    has_dark = seg(OUT_FROM, DARK_END)
    paint_to = np.minimum(PAINT_TO, barrier - GRAVEL - 0.5)
    gravel0 = barrier - GRAVEL
    runoff0 = np.where(st < DARK_END, dark, paint_to)
    behind = barrier + TYRE_D                                     # タイヤの壁の裏
    boards = seg(*L_BOARDS) | seg(*N_BOARDS)
    fence = behind + FENCE_GAP + np.where(np.r_[boards, boards[-1]], 0.3, 0.0)
    # スタンド（M・N）の区画に金網・通路が入らないように
    front_m = stand_front(S, STANDS)
    front_n = stand_front(S, OTHER_STANDS)
    front = np.minimum(front_m, front_n)
    fence = np.minimum(fence, front - 0.6)
    walk0 = fence + WALK[0]
    walk1 = np.minimum(fence + WALK[1], front - 0.3)
    has_walk = (walk1 - walk0 > 1.0)
    near = np.isfinite(front) & (front - walk1 <= STAND_NEAR)
    slope_to = np.where(near, front - 0.05, walk1 + SLOPE_FREE)
    out_mat = lambda m: np.where(outside, m, None)
    layered(B, S, ground, [
        (start[1], paint_to, out_mat("paint")),
        (paint_to, runoff0, np.where(has_dark, "asphalt", None)),
        (runoff0, gravel0, out_mat("runoff")),
        (gravel0, barrier + 0.05, out_mat("gravel")),
        (barrier + 0.05, fence, out_mat("dry_grass")),
        (fence, walk0, out_mat("dry_grass")),
        (walk0, walk1, np.where(outside & has_walk[:-1] & has_walk[1:], "walk", out_mat("dry_grass"))),
        (walk1, slope_to, out_mat("dry_grass")),
    ])
    j0 = jj(OUT_FROM)
    T = Strip(pts, idx[j0:])
    T.side = -T.side
    check_no_fold(T, np.maximum(slope_to, barrier)[j0:])
    g0, g1 = jj(TYRE_GAP[0]), jj(TYRE_GAP[1])
    tyre_wall(B, S, ground, barrier, j0, g0)
    tyre_wall(B, S, ground, barrier, g1, len(st) - 1)
    # タイヤの裏の看板の壁（線の左＝裏がコースと反対を向くように）
    out_dir = S.side[len(st) // 2]
    for (lo, hi), cells in ((L_BOARDS, TEAL_CELLS), ((N_BOARDS[0], N_TEAL_FROM), NAVY_CELLS), ((N_TEAL_FROM, N_BOARDS[1]), TEAL_CELLS)):
        a, b = jj(lo), jj(hi)
        board_wall(B, oriented(S.at(behind + 0.25)[a:b + 1], S.side[(a + b) // 2]), ground, cells, uv=board_uv)
    fence_line = oriented(S.at(fence)[j0:], out_dir)
    low_green_fence(B, Bmesh, fence_line, ground)
    # 電柱と電線（通路の金網側のわき）
    hooks = []
    for i in POLES:
        j = jj(i)
        c = S.at(fence + 0.35)[j]
        along = S.p[min(j + 1, len(st) - 1)] - S.p[max(j - 1, 0)]
        hk, g = concrete_pole(B, c, along, ground)
        pole_fixtures(B, c, -S.side[j], g, i in SPEAKER_POLES)
        hooks.append(hk)
    for a, b in zip(hooks, hooks[1:]):
        for pa, pb in zip(a, b):
            wires(B, pa, pb, sag=0.45, pieces=8)
    j = jj(LIGHT_TOWER)
    light_tower(B, S.at(walk1 + 2.5)[j], -S.side[j], ground)
    # タイヤの切れ目の黄色いクレーン車
    j = jj(CRANE_AT)
    f = CRANE_AT - st[j - 1]
    c = S.p[j - 1] * (1 - f) + S.p[j] * f
    s = S.side[j - 1] * (1 - f) + S.side[j] * f
    lat = float(np.interp(CRANE_AT, st, barrier)) + 1.1
    crane_truck(B, c + s * lat, S.p[j] - S.p[j - 1], ground)
    # 隠す範囲（外側）
    out_edge = np.where(st >= OUT_FROM, np.maximum(slope_to, walk1) + 0.3, half + 2.0)
    out_ring = Polygon([*S.at(out_edge)[j0:], *S.at(np.zeros(len(st)))[j0:][::-1]]).buffer(0)
    rings.append(out_ring)

    # ══ −の側（コーナーの内） ══
    grass_in = profile(GRASS_IN, st)
    wall_in = profile(INNER_WALL, st)
    k_end = jj(GRASS_END)
    j_wall = jj(INNER_WALL[0][0])
    pave_edge = profile(PAVE_EDGE, st)
    inner_end = np.where(st < GRASS_END, grass_in, np.where(st < INNER_WALL[0][0], pave_edge, wall_in - 0.2))
    layered(B, S, ground, [
        (-start[-1], -inner_end, np.where(seg(FROM, TO), "dry_grass", None)),
    ])
    check_no_fold(Strip(pts, idx[:k_end + 1]), grass_in[:k_end + 1])
    # 看板の壁（点 950〜）。裏（線の左）がコースの内側（−の側）を向くように
    wall_line = oriented(S.at(-wall_in)[j_wall:], -S.side[(j_wall + len(st)) // 2])
    board_wall(B, wall_line, ground, NAVY_CELLS, uv=board_uv)
    # 看板の壁の裏：黒い舗装の縁（点 966 まで）か、BEHIND_WALL の幅まで芝生
    j_pe = jj(PAVE_EDGE[-1][0])
    back_to = np.where(st <= PAVE_EDGE[-1][0], np.maximum(pave_edge, wall_in + 0.3), wall_in + BEHIND_WALL)
    layered(B, S, ground, [(-(wall_in + 0.2), -back_to, np.where(seg(INNER_WALL[0][0], TO), "dry_grass", None))])
    # 芝生を横切る管理用の道
    (ia, la), (ib, lb), rw = SERVICE_ROAD
    pa = S.at(-la)[jj(ia)]
    pb = S.at(-lb)[jj(ib)]
    road = LineString([pa, pb]).buffer(rw / 2, cap_style="flat")
    drape(B, "road", road, ground, lift=LIFT + 0.03)

    # 黒い舗装（ロゴ）：芝生の内の端（点 852〜947）→ 南西の縁（〜966）→ 南の縁 で囲む
    edge_pts = list(S.at(-grass_in)[:k_end + 1]) + list(S.at(-pave_edge)[k_end:j_pe + 1])
    pave = Polygon([*edge_pts, *PAVE_SOUTH]).buffer(0)
    pave = max(getattr(pave, "geoms", [pave]), key=lambda g_: g_.area).buffer(-0.05)
    logo_jpg, logo_bounds = logo_image(pave, pts)
    drape_textured(B, "logo", pave, ground, logo_bounds, lift=LIFT + 0.01)
    in_edge = np.where(st < GRASS_END, grass_in, back_to) + 0.5
    rings.append(Polygon([*S.p, *S.at(-in_edge)[::-1]]).buffer(0))
    rings.append(pave.buffer(1.0))

    # ══ 送電鉄塔 ══
    pylon_line(B, ground)

    area = unary_union(rings)
    area = max(getattr(area, "geoms", [area]), key=lambda p: p.area)
    ring = list(Polygon(area.exterior).simplify(0.5).exterior.coords)[:-1]

    glb = Glb()
    mats = {k: glb.material(k, srgb_to_linear(c), metallic=m, roughness=r) for k, (c, m, r) in COLORS.items()}
    side_img, top_img = tyre_images()
    mats["tyre_side"] = glb.material("tyre_side", image=side_img, roughness=0.9, unlit=False)
    mats["tyre_top"] = glb.material("tyre_top", image=top_img, roughness=0.9, unlit=False)
    mats["boards"] = glb.material("boards", image=board_atlas(), roughness=0.6, unlit=False)
    mats["logo"] = glb.material("logo", image=logo_jpg, roughness=0.95, unlit=False)
    mats["mesh"] = glb.material("mesh", image=green_link_png(), mime="image/png", alpha="BLEND", double=True,
                                roughness=0.8, unlit=False)
    counts = {}
    for name, b_, extras in ((MODEL_ID, B, None), ("fence-mesh", Bmesh, {"noAO": True})):
        for k, v in b_.triangle_count().items():
            counts[k] = counts.get(k, 0) + v
        b_.rename(mats)
        b_.to_glb(glb, name, extras)
    info = {"barrier": (float(barrier[j0:].min()), float(barrier[j0:].max())), "fence": (float(fence[j0:].min()), float(fence[j0:].max())),
            "walk": int(has_walk[j0:].sum()), "kerbs": kerbs, "pave": round(pave.area), "ring": len(ring)}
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
    print(f"タイヤ {info['barrier'][0]:.1f}〜{info['barrier'][1]:.1f}m  金網 {info['fence'][0]:.1f}〜{info['fence'][1]:.1f}m  "
          f"通路 {info['walk']}点  黒い舗装 {info['pave']}m²  縁石 {info['kerbs']}  隠す範囲 {info['ring']}点  {out}  {out.stat().st_size // 1024}KB")
    return info


if __name__ == "__main__":
    main()
