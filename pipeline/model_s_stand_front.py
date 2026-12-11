"""㉔ S 席の前（最終コーナー）：コースの外の芝生の帯・広い砂（ダート）・タイヤの壁・上の折れた金網・青い防護の梁・
管理用の道・芝生の斜面と、コースの内のピット入口の分かれ目・看板の壁、内の駐車場のテント・車。.glb に書き出す。

  python model_s_stand_front.py   # → web/assets/models/s-stand-front.glb、models.json に登録

S 席からの写真・動画と、航空写真から（中心線の点 1316〜1392。その先は model_stand_front.py（メインスタンドの前）。
横の距離は中心線から、＋＝コースの外＝S 席・R 席の側。幅は「中心線に沿ってまっすぐに伸ばした航空写真」の色で測った）：
  ＋の側（コーナーの外）
    コースの縁に細い芝生の帯（写真：縁の緑の線）、その先はタイヤの壁まで広い砂（写真：薄茶色のダート。航空写真の砂の色）。
    白いタイヤの壁（航空写真の白い線。点 1333 で前後にずらして切れ目＝車の出入り口）。
    タイヤのすぐ裏に高い金網：濃い灰色の支柱、上の端はコースの側へ折れる、道の側へ斜めの支え（写真の手前の柱）、
    ところどころの柱にラッパ形のスピーカー。R 席の前（点 1336〜1358）はタイヤの上に青い防護の梁（写真の青い帯）。
    シケインの側（点 1316〜1332）はタイヤの裏に黒地に黄色い字の看板（写真の奥の黒い看板。名前は架空）。
    金網の裏に管理用の道（アスファルト。写真：黄色いホイールローダーとオレンジの服の係員）、スタンドまで芝生の斜面
  −の側（コーナーの内）
    赤白の縁石（scene.json の縁石の区間）。点 1339〜1346 はピットレーンの分かれ目（写真の V 字の白線と、間の斜めの縞）。
    点 1346 から先はコースとピットレーンの間に細い芝生と、赤と紫の看板の壁（写真。名前は架空）、上に金網
  内の駐車場（写真：白いテントと車の列）… レースの日の大きな切妻のテント、区画の車、ピットレーンの横の小さなテントの列
S 席の座席の色（白いベンチ・コンクリートの床）は js/scene/standStyle.js。
この範囲の自動の金網・OSM の壁・道路・縁石は models.json の replacesFence・replacesKerbs で隠す。看板の名前はすべて架空。
"""
import json

import numpy as np
import shapely.prepared
from PIL import Image, ImageDraw
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

import config as C
import signs
from blender_ref import Ground
from glb import Builder, Glb, srgb_to_linear
from model_a_stand_front import bar, frames, low_fence, mesh_panel
from model_d_stand_front import check_no_fold, kerb_runs
from model_e_stand_front import board_wall, gable_tent, jpeg, parked_cars, surface_from_aerial, tent
from model_g_stand_front import oriented
from model_paddock import grid_slots
from model_stand_front import LIFT, Strip, chain_link_png
from model_turn1 import (TYRE, TYRE_D, TYRE_H, Ortho, drape_textured, edge_stripes, horn, layered, profile, stand_front, tyre_images,
                         tyre_wall, vehicle)

MODEL_ID = "s-stand-front"
NAME = "S席の前（最終コーナーの砂・タイヤ・金網・青い梁・管理用の道・ピット入口・看板の壁・駐車場のテント）"
NEAR = 900
STANDS = ("S", "R", "Q1")
FROM, TO = 1316, 1392       # 中心線の点の範囲。TO から先は model_stand_front.py（その壁の線 MAIN_WALL に金網をつなぐ）
KERB_W = 1.5
MAIN_WALL = 14.5            # メインスタンドの前のモデルの、点 1392 の壁の横の距離（OSM の壁）

# ── ＋の側（コーナーの外） ──
EDGE_GRASS = 1.5            # コースの縁の芝生の帯（写真）
# タイヤの壁の前の面（航空写真の白い線の、コースの側の端）。点 1333 で前後にずらして切れ目（車の出入り口）
BARRIER_A = [(1316, 41.0), (1318, 37.0), (1320, 33.0), (1322, 29.5), (1324, 24.5), (1326, 21.0), (1328, 18.5),
             (1330, 16.5), (1332, 14.8), (1333, 14.5)]
BARRIER_B = [(1333, 16.8), (1336, 17.0), (1338, 18.0), (1340, 18.5), (1342, 19.5), (1344, 21.0), (1346, 23.5),
             (1348, 25.0), (1350, 25.5), (1354, 25.5), (1356, 24.5), (1358, 23.5), (1360, 22.5), (1362, 21.5),
             (1364, 19.0), (1366, 17.5), (1368, 16.5), (1370, 15.0), (1372, 14.0), (1374, 13.5), (1376, 13.0),
             (1378, 12.6), (1384, 12.2), (1392, MAIN_WALL - TYRE_D - 0.3)]
SPLIT = 1333                # 前のタイヤの壁はここまで、後ろはここから（間の 0.6 点ぶんは出入り口）
GATE = 0.6
FENCE_GAP = 0.3             # タイヤの裏から金網まで
FENCE_H = 3.9               # 金網のまっすぐな部分の高さ
FENCE_LEAN = (0.9, 0.6)     # 上の折れた部分：コース側へ・上へ
POST_EVERY = 4.0
BRACE_EVERY = 2             # この本数ごとに道の側へ斜めの支え（写真の手前の柱）
SPEAKER_EVERY = 7           # この本数ごとの柱にスピーカー
BLUE_BEAM = (1336, 1358)    # 青い防護の梁（写真の右の青い帯。R 席の前）
BEAM_Y = (0.95, 1.4)        # 梁の高さ（タイヤの上）
BLACK_BOARDS = (1316, 1332)  # タイヤの裏の黒地に黄色い字の看板（写真の奥）
# 金網の裏の管理用の道の幅（点の番号 → m。航空写真の濃い灰色の帯）
ROAD_W = [(1316, 4.5), (1334, 4.5), (1350, 5.0), (1362, 5.0), (1372, 5.5), (1380, 6.5), (1392, 6.5)]
ROAD_GAP = 0.4
SLOPE_FREE = 6.0            # スタンドの無い所の、道の先の芝生の斜面の幅
STAND_NEAR = 18.0           # 道の先、これより近くにスタンドがあればスタンドまで芝生
STAND_LOW_FENCE = 1.1       # スタンドの最前列の前の低い柵の高さ（写真の手すり）
LOADER_AT = (1357.0, 0.45)  # ホイールローダー（点の番号, 道の幅の中の位置 0〜1）
MARSHALS = [(1353.2, 0.15), (1354.0, 0.25)]   # オレンジの服の係員（写真の左下の2人）

# ── −の側（コーナーの内） ──
GORE = (1339, 1346)         # ピットレーンの分かれ目（白線の V と斜めの縞）。この先は看板の壁
GORE_STRIPE = 1.6           # 斜めの縞の間隔
BOARD_FROM = 1346
WALL_TOP_FENCE = 2.2        # 看板の壁の上の金網の高さ（壁の上から）
PIT_W = 8.0                 # ピットレーンの幅（scene.json の pit.width）

# ── 内の駐車場（写真：白いテントと車。位置は航空写真の駐車場に合わせる） ──
LOT = [(372.0, -216.0), (376.0, -233.0), (385.0, -243.0), (400.0, -247.5), (424.0, -246.0), (440.0, -237.0),
       (456.0, -225.0), (470.0, -216.0), (478.0, -197.0), (473.0, -186.0), (460.0, -170.0), (440.0, -178.0),
       (407.5, -191.0), (395.0, -199.0), (382.0, -200.5), (373.0, -208.0)]
LOT_ALONG = (0.92, 0.39)    # 区画の列の向き（航空写真の白線の列）
LOT_START = (380.0, -245.0)
MARQUEE = ((404.0, -221.0), LOT_ALONG, 26.0, 12.0)   # レースの日の大きな切妻のテント（中心・向き・長さ・幅）
SMALL_TENTS = [((483.5, -201.5), 5.5), ((490.5, -199.0), 5.5), ((486.0, -192.5), 5.5), ((493.5, -190.0), 5.5),
               ((497.0, -197.0), 4.5)]                # ピットレーンの横の小さなテント（航空写真の白い屋根）
TRUCKS = [((388.0, -231.0), (0.92, 0.39), "car_white"), ((391.0, -236.5), (0.92, 0.39), "car_white"),
          ((420.0, -238.0), (0.92, 0.39), "car_silver")]

COLORS = {
    "grass": ("#7d9850", 0.0, 1.0),          # model_turn1.py と同じ（つながって見えるように）
    "dirt": ("#c2ad88", 0.0, 1.0),           # 砂（写真：明るい薄茶色）
    "road": ("#6b7074", 0.0, 0.95),          # 管理用の道
    "asphalt": ("#5f6366", 0.0, 0.95),       # 分かれ目の舗装
    "line": ("#f2f2ef", 0.0, 0.8),           # 白線・斜めの縞
    "kerb_red": ("#c8102e", 0.0, 0.7),
    "kerb_white": ("#f2f2ef", 0.0, 0.7),
    "tyre": ("#e4e6e4", 0.0, 0.9),
    "wall": ("#e1e3df", 0.0, 0.9),
    "concrete": ("#bfc2bd", 0.0, 0.95),
    "post": ("#3b4044", 0.3, 0.55),          # 金網の支柱（写真：濃い灰色）
    "steel": ("#8d9397", 0.4, 0.45),
    "galv": ("#3c8a5e", 0.2, 0.55),          # スタンドの前の低い柵（緑）
    "blue": ("#1f5fb4", 0.2, 0.45),          # 青い防護の梁
    "board_back": ("#d5d8d6", 0.0, 0.85),
    "frame": ("#5c6166", 0.4, 0.5),
    "yellow": ("#f0b81c", 0.1, 0.6),         # ホイールローダー
    "black": ("#1c1f22", 0.0, 0.8),
    "glass": ("#1d252c", 0.1, 0.2),
    "orange": ("#f07a1e", 0.0, 0.7),         # 係員の服
    "helmet": ("#f2f2ef", 0.1, 0.4),
    "skin": ("#c99a7a", 0.0, 0.8),
    "tent": ("#f3f4f2", 0.0, 0.8),
    "tent_side": ("#e3e5e3", 0.0, 0.85),
    "car_white": ("#e9eaea", 0.2, 0.4),
    "car_silver": ("#a9adb1", 0.5, 0.35),
    "car_dark": ("#2b2f35", 0.3, 0.4),
    "car_blue": ("#2f5a8f", 0.3, 0.4),
    "car_red": ("#a3262c", 0.3, 0.4),
}
FLAT = ("grass", "dirt", "road", "asphalt", "line")

# 看板のアトラス（384×96。名前はすべて作りもの。色だけ写真に合わせる）
ATLAS = [("ORVEX", "#c8102e", "#ffffff"),       # 0 赤地に白（ピットレーンの横の看板の壁）
         ("MIRAKO", "#5a2a82", "#ffffff"),      # 1 紫地に白
         ("TOVANI", "#15181c", "#f2c300")]      # 2 黒地に黄（シケインの側のタイヤの裏）
BOARD_PX = (384, 96)
PIT_CELLS = [0, 0, 1]
BLACK_CELLS = [2]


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


# ── ＋の側の物 ──
def tyre_back(B, strip, ground, front, j0, j1):
    """タイヤの壁の裏（スタンドの側）の面。tyre_wall はコースの側と上の面だけなので、裏が見える所に足す（写真：金網の手前に白いタイヤ）"""
    walked = 0.0
    for j in range(j0, j1):
        for a in range(2):
            t0, t1 = a / 2, (a + 1) / 2
            P = lambda t, lat: strip.p[j] * (1 - t) + strip.p[j + 1] * t + (strip.side[j] * (1 - t) + strip.side[j + 1] * t) * lat
            bl = lambda t: front[j] * (1 - t) + front[j + 1] * t + TYRE_D
            b0, b1 = P(t0, bl(t0)), P(t1, bl(t1))
            g0, g1 = float(ground.surface(*b0)), float(ground.surface(*b1))
            d = float(np.linalg.norm(b1 - b0))
            u0, u1 = walked / TYRE, (walked + d) / TYRE
            walked += d
            s = strip.side[j]
            B.textured_quad("tyre_side", [b0[0], g0 - 0.2, b0[1]], [b1[0], g1 - 0.2, b1[1]], [b1[0], g1 + TYRE_H, b1[1]],
                            [b0[0], g0 + TYRE_H, b0[1]], (u0, 0.0, u1, 1.0), [s[0], 0, s[1]])


def debris_fence(B, Bmesh, line, ground, beam=None):
    """タイヤの裏の高い金網：濃い灰色の支柱（上の端はコースの側へ折れる）・網・上の横の棒、
    BRACE_EVERY 本ごとに道の側へ斜めの支え、SPEAKER_EVERY 本ごとにスタンドへ向けたスピーカー（写真）。
    line はコースの進む向き（横の向き s＝線の左＝コースと反対の側）。beam＝(始め, 終わり) の長さ(m) に青い梁"""
    fr = frames(line, POST_EVERY, ground)
    lean, rise = FENCE_LEAN
    sq = lambda c, y, r: [[c[0] + dx, y, c[1] + dz] for dx, dz in ((-r, -r), (r, -r), (r, r), (-r, r))]
    for k, (p, s, g) in enumerate(fr):
        B.box("post", [p[0], g + FENCE_H / 2 - 0.2, p[1]], (0.14, FENCE_H + 0.4, 0.14), (s[1], -s[0]), "nobottom")
        B.hexa("post", sq(p, g + FENCE_H - 0.05, 0.06), sq(p - s * lean, g + FENCE_H + rise, 0.05))
        if k % BRACE_EVERY == 1:
            foot = p + s * 1.7
            B.hexa("post", sq(foot, float(ground.surface(*foot)) - 0.1, 0.045), sq(p + s * 0.05, g + FENCE_H * 0.75, 0.045))
        if k % SPEAKER_EVERY == 3:
            horn(B, p + s * 0.1, s, g + FENCE_H - 0.6, length=0.5, r0=0.05, r1=0.17)
    walked = 0.0
    for (pa, sa, ga), (pb, sb, gb) in zip(fr, fr[1:]):
        d = float(np.linalg.norm(pb - pa))
        walked0 = walked
        walked = mesh_panel(Bmesh, pa, pb, ga, gb, 0.05, FENCE_H, walked, -sa)
        # 折れた部分の網
        ta, tb = pa - sa * lean, pb - sb * lean
        h = float(np.hypot(lean, rise))
        Bmesh.textured_quad("mesh", [pa[0], ga + FENCE_H, pa[1]], [pb[0], gb + FENCE_H, pb[1]], [tb[0], gb + FENCE_H + rise, tb[1]],
                            [ta[0], ga + FENCE_H + rise, ta[1]], (walked0 / 0.5, 0.0, (walked0 + d) / 0.5, h / 0.5), [-sa[0], 0.5, -sa[1]])
        bar(B, "steel", pa, pb, ga, gb, FENCE_H - 0.05, FENCE_H + 0.03, 0.06, closed=False)
        bar(B, "steel", ta, tb, ga, gb, FENCE_H + rise - 0.04, FENCE_H + rise + 0.03, 0.05, closed=False)
    if beam:
        blue_beam(B, line, ground, *beam)


def blue_beam(B, line, ground, d0, d1):
    """青い防護の梁：金網の柱の前（コースの側）に、タイヤの上の高さで横に通す厚い帯（写真の青い帯）"""
    L = line.length
    k = max(1, int(np.ceil((d1 - d0) / 2.0)))
    pts = []
    for c in range(k + 1):
        dist = min(L, d0 + (d1 - d0) * c / k)
        p = np.array(line.interpolate(dist).coords[0])
        a = np.array(line.interpolate(max(0, dist - 1)).coords[0])
        b = np.array(line.interpolate(min(L, dist + 1)).coords[0])
        t = (b - a) / np.linalg.norm(b - a)
        s = np.array([t[1], -t[0]])
        pts.append((p - s * 0.22, float(ground.surface(*p))))
    for (pa, ga), (pb, gb) in zip(pts, pts[1:]):
        bar(B, "blue", pa, pb, ga, gb, BEAM_Y[0], BEAM_Y[1], 0.22)


def wheel_loader(B, c, d, ground):
    """黄色いホイールローダー：大きな黒い車輪4つ・後ろの機関の箱・窓の多い運転台・前の腕とバケット（写真）"""
    c = np.asarray(c, dtype=np.float64)
    d = np.asarray(d, dtype=np.float64) / np.linalg.norm(d)
    s = np.array([-d[1], d[0]])
    g = float(ground.surface(*c))
    at = lambda f, side=0.0: c + d * f + s * side
    for f in (-1.3, 1.3):
        for sd in (-1.05, 1.05):
            q = at(f, sd)
            B.box("black", [q[0], g + 0.75, q[1]], (1.5, 1.5, 0.6), d, "nobottom")
            B.box("black", [q[0], g + 0.75, q[1]], (1.06, 1.06, 0.62), (d[0] * 0.7071 - s[0] * 0.7071, d[1] * 0.7071 - s[1] * 0.7071),
                  "nobottom")
    q = at(0.0)
    B.box("yellow", [q[0], g + 1.25, q[1]], (4.4, 0.7, 1.5), d)               # 車体
    q = at(-1.7)
    B.box("yellow", [q[0], g + 1.95, q[1]], (1.6, 1.2, 1.9), d)               # 後ろの機関
    q = at(-0.1)
    B.box("yellow", [q[0], g + 2.55, q[1]], (1.5, 1.9, 1.5), d)               # 運転台
    for sd in (-1, 1):
        w = at(-0.1, sd * 0.76)
        B.box("glass", [w[0], g + 2.8, w[1]], (1.2, 1.1, 0.02), d)
    w = at(0.66)
    B.box("glass", [w[0], g + 2.8, w[1]], (0.02, 1.1, 1.3), d)
    B.box("yellow", [q[0], g + 3.55, q[1]], (1.7, 0.1, 1.7), d)               # 屋根
    # 腕（運転台の前の両わきから前へ下がる）とバケット
    for sd in (-0.6, 0.6):
        a, b = at(0.6, sd), at(3.0, sd)
        r = 0.13
        ring = lambda m, y: [[m[0] + s[0] * dx, y + dy, m[1] + s[1] * dx] for dx, dy in ((-r, -r), (r, -r), (r, r), (-r, r))]
        B.hexa("yellow", ring(a, g + 1.9), ring(b, g + 0.9))
    q = at(3.25)
    B.box("yellow", [q[0], g + 0.75, q[1]], (0.9, 1.0, 2.5), d)


def marshal(B, c, face, ground):
    """オレンジの服の係員：脚・胴・腕・白いヘルメット（写真の左下）"""
    c = np.asarray(c, dtype=np.float64)
    f = np.asarray(face, dtype=np.float64) / np.linalg.norm(face)
    s = np.array([-f[1], f[0]])
    g = float(ground.surface(*c))
    for sd in (-0.11, 0.11):
        q = c + s * sd
        B.box("orange", [q[0], g + 0.42, q[1]], (0.16, 0.84, 0.18), s, "nobottom")
    B.box("orange", [c[0], g + 1.18, c[1]], (0.44, 0.7, 0.26), s)
    for sd in (-0.28, 0.28):
        q = c + s * sd
        B.box("orange", [q[0], g + 1.12, q[1]], (0.11, 0.62, 0.13), s)
    B.box("skin", [c[0], g + 1.66, c[1]], (0.2, 0.24, 0.22), s)
    B.box("helmet", [c[0], g + 1.81, c[1]], (0.25, 0.14, 0.27), s)


# ── −の側の物 ──
def gore_marks(B, strip, ground, inner, outer, j0, j1):
    """ピットレーンの分かれ目：コースの縁（inner）とピットレーンの縁（outer）の間に、縁の白線と斜めの縞（写真の V 字）"""
    lift = LIFT + 0.05
    y = lambda q: float(ground.surface(*q)) + lift
    for j in range(j0, j1):
        for a_lat, b_lat in ((inner, inner + 0.15), (outer - 0.15, outer)):
            if outer[j] - inner[j] < 0.2 and outer[j + 1] - inner[j + 1] < 0.2:
                continue
            q = [strip.p[j] + strip.side[j] * -a_lat[j], strip.p[j + 1] + strip.side[j + 1] * -a_lat[j + 1],
                 strip.p[j + 1] + strip.side[j + 1] * -b_lat[j + 1], strip.p[j] + strip.side[j] * -b_lat[j]]
            B.quad("line", *[[x, y([x, z]), z] for x, z in q], [0, 1, 0])
    # 斜めの縞：縁から縁へ、進む向きへ傾けて（GORE_STRIPE m おき）
    line_in = LineString(strip.at(-inner)[j0:j1 + 1])
    line_out = LineString(strip.at(-outer)[j0:j1 + 1])
    L = min(line_in.length, line_out.length)
    dist = GORE_STRIPE
    while dist + 1.2 < L:
        a = np.array(line_in.interpolate(dist).coords[0])
        b = np.array(line_out.interpolate(dist + 1.2).coords[0])
        if np.linalg.norm(b - a) > 0.5:
            t = (b - a) / np.linalg.norm(b - a)
            n = np.array([-t[1], t[0]]) * 0.13
            q = [a - n, b - n, b + n, a + n]
            B.quad("line", *[[x, y([x, z]), z] for x, z in q], [0, 1, 0])
        dist += GORE_STRIPE


def top_fence(B, Bmesh, line, ground, base=1.0, height=WALL_TOP_FENCE, every=5.0):
    """看板の壁の上の金網：支柱・網・上の横の棒"""
    fr = frames(line, every, ground)
    for p, s, g in fr:
        B.box("post", [p[0], g + base + height / 2, p[1]], (0.1, height, 0.1), (s[1], -s[0]))
    walked = 0.0
    for (pa, sa, ga), (pb, sb, gb) in zip(fr, fr[1:]):
        walked = mesh_panel(Bmesh, pa, pb, ga, gb, base, base + height, walked, sa)
        bar(B, "steel", pa, pb, ga, gb, base + height - 0.05, base + height + 0.02, 0.06, closed=False)


def lat_hit(strip, lines, sign, far=60.0):
    """点ごとに、横（sign の側）へ進んで最初に当たる線までの距離（当たらなければ nan）"""
    out = []
    for p, d in zip(strip.p, strip.side):
        ray = LineString([p, p + d * sign * far])
        best = np.nan
        for l in lines:
            x = ray.intersection(l)
            for g_ in getattr(x, "geoms", [x]):
                if not g_.is_empty:
                    best = np.nanmin([best, Point(p).distance(g_)])
        out.append(best)
    return np.array(out)


def build():
    scene = json.loads((C.OUT / "scene.json").read_text(encoding="utf-8"))
    sj = json.loads((C.OUT / "structures.json").read_text(encoding="utf-8"))
    pts, widths = scene["track"]["points"], scene["track"]["widths"]
    ground = Ground()
    B, Bmesh = Builder(up=FLAT), Builder()
    rings = []

    idx = list(range(FROM, TO + 1))
    S = Strip(pts, idx)
    half = np.array([widths[i] / 2 for i in idx])
    st = np.array(idx)
    n = len(st)
    seg = lambda lo, hi: (st[:-1] >= lo) & (st[:-1] < hi)
    jj = lambda s: int(np.searchsorted(st, s))
    every = np.full(n - 1, True)

    # 縁石（scene.json の区間）
    kerbs = kerb_runs(scene, FROM, TO)
    on_kerb = {1: np.zeros(n, bool), -1: np.zeros(n, bool)}
    for side, a, b in kerbs:
        on_kerb[side][(st >= a) & (st <= b)] = True
        edge_stripes(B, S, half, jj(a), jj(b), side, KERB_W, ("kerb_red", "kerb_white"), True, ground)
    start = {s: half + np.where(on_kerb[s], KERB_W - 0.1, 0.0) for s in (1, -1)}

    # ══ ＋の側（コーナーの外） ══
    j_split = jj(SPLIT)
    barrier = np.where(st <= SPLIT, profile(BARRIER_A, st), profile(BARRIER_B, st))
    fence = barrier + TYRE_D + FENCE_GAP
    road_w = profile(ROAD_W, st)
    front = stand_front(S, STANDS)
    front = np.where(front > fence + 3.0, front, np.inf)      # 斜めに端をかすめただけ（タイヤの線より手前）のスタンドは数えない
    road0 = fence + ROAD_GAP
    road1 = np.minimum(road0 + road_w, front - 0.4)
    near = np.isfinite(front) & (front - road1 <= STAND_NEAR)
    slope_to = np.where(near, front - 0.05, road1 + SLOPE_FREE)
    grass_to = start[1] + EDGE_GRASS
    layered(B, S, ground, [
        (start[1], grass_to, np.full(n - 1, "grass", dtype=object)),
        (grass_to, barrier + 0.1, np.full(n - 1, "dirt", dtype=object)),
        (barrier + 0.1, road0, np.full(n - 1, "grass", dtype=object)),
        (road0, road1, np.full(n - 1, "road", dtype=object)),
        (road1, slope_to, np.full(n - 1, "grass", dtype=object)),
    ])
    check_no_fold(S, barrier)
    check_no_fold(S, slope_to)
    # タイヤの壁（切れ目の前後で2つ）
    j_b = j_split + 1
    for j0, j1 in ((0, j_split), (j_b, n - 1)):
        tyre_wall(B, S, ground, barrier, j0, j1)
        tyre_back(B, S, ground, barrier, j0, j1)
    # 金網（前のタイヤの裏・後ろのタイヤの裏。後ろの金網の終わりはメインスタンドの前の壁の線へ）
    fence_a = LineString(S.at(fence)[:j_split + 1])
    fence_b = LineString(S.at(fence)[j_b:])
    beam_line = fence_b
    proj = lambda i: beam_line.project(Point(*S.at(fence)[jj(i)]))
    debris_fence(B, Bmesh, fence_a, ground)
    debris_fence(B, Bmesh, fence_b, ground, beam=(proj(BLUE_BEAM[0]), proj(BLUE_BEAM[1])))
    # シケインの側のタイヤの裏の黒い看板（線の左＝裏がコースと反対を向くように）
    a, b = jj(BLACK_BOARDS[0]), jj(BLACK_BOARDS[1])
    board_wall(B, oriented(S.at(barrier + TYRE_D + 0.05)[a:b + 1], S.side[(a + b) // 2]), ground, BLACK_CELLS, uv=board_uv)
    # スタンドの最前列の前の低い柵（スタンドのある所）
    k = 0
    has_front = near[:-1] & near[1:]
    while k < len(has_front):
        if not has_front[k]:
            k += 1
            continue
        e = k
        while e + 1 < len(has_front) and has_front[e + 1]:
            e += 1
        if e - k >= 2:
            low_fence(B, Bmesh, LineString(S.at(front - 0.25)[k:e + 2]), ground, STAND_LOW_FENCE, "galv")
        k = e + 1
    # ホイールローダーと係員（道の上）
    def on_road(i, f):
        j = jj(i)
        t = i - st[j - 1]
        p = S.p[j - 1] * (1 - t) + S.p[j] * t
        sd = S.side[j - 1] * (1 - t) + S.side[j] * t
        lat = float(np.interp(i, st, road0)) + float(np.interp(i, st, road1 - road0)) * f
        return p + sd * lat, S.p[j] - S.p[j - 1], sd
    c, d, sd = on_road(*LOADER_AT)
    wheel_loader(B, c, -d, ground)
    for i, f in MARSHALS:
        c, d, sd = on_road(i, f)
        marshal(B, c, -sd, ground)
    out_edge = np.maximum(slope_to, road1) + 0.3
    rings.append(Polygon([*S.at(out_edge), *S.at(np.zeros(n))[::-1]]).buffer(0))

    # ══ −の側（コーナーの内） ══
    pit = LineString([(p[0], p[2]) for p in scene["pit"]["points"]])
    pit_lat = lat_hit(S, [pit], -1)
    walls = [LineString(w["points"]) for w in sj["walls"]]
    wall_osm = lat_hit(S, walls, -1, far=14.0)
    pit_edge = pit_lat - PIT_W / 2
    # ピットレーンの分かれ目（白線の V と縞）
    g0, g1 = jj(GORE[0]), jj(GORE[1])
    inner = half.copy()
    outer = np.where(np.isfinite(pit_edge), np.maximum(pit_edge, half), half)
    gore_marks(B, S, ground, inner, outer, g0, g1)
    # 看板の壁（点 1346 から）：OSM の壁の線（ピットレーンにかからないよう、縁から 0.25m コース寄りまで）
    jw = jj(BOARD_FROM)
    wall_lat = np.where(np.isfinite(wall_osm), wall_osm, np.nan)
    wall_lat = np.minimum(wall_lat, pit_edge - 0.25)
    k = np.arange(n)
    ok = np.isfinite(wall_lat) & (st >= BOARD_FROM)
    wall_lat = np.interp(k, k[ok], wall_lat[ok])
    wall_lat = np.maximum(wall_lat, half + 1.0)
    layered(B, S, ground, [(-start[-1], -(wall_lat - 0.2), np.where(seg(BOARD_FROM, TO), "grass", None))])
    wall_line = oriented(S.at(-wall_lat)[jw:], -S.side[(jw + n) // 2])      # 裏（線の左）がピットレーンの側
    board_wall(B, wall_line, ground, PIT_CELLS, uv=board_uv)
    top_fence(B, Bmesh, wall_line, ground)
    in_edge = np.where(st >= BOARD_FROM, wall_lat + 0.6, np.where(on_kerb[-1], half + KERB_W + 0.5, half + 0.5))
    rings.append(Polygon([*S.p, *S.at(-in_edge)[::-1]]).buffer(0))

    # ══ 内の駐車場：路面の白線・レースの日の大きなテント・車・小さなテント・トラック ══
    ortho = Ortho()
    lot = Polygon(LOT).buffer(0)
    lot_jpg, lot_bounds, _ = surface_from_aerial(ortho, lot, (118, 122, 125), (214, 214, 206))
    drape_textured(B, "lot", lot, ground, lot_bounds, lift=LIFT)
    c, u, L_, W_ = MARQUEE
    gable_tent(B, c, u, L_, W_, ground)
    u = np.asarray(u) / np.linalg.norm(u)
    v = np.array([-u[1], u[0]])
    cc = np.asarray(c)
    tent_poly = Polygon([cc - u * L_ / 2 - v * W_ / 2, cc + u * L_ / 2 - v * W_ / 2, cc + u * L_ / 2 + v * W_ / 2, cc - u * L_ / 2 + v * W_ / 2])
    avoid = tent_poly.buffer(2.0)
    for c, d, col in TRUCKS:
        vehicle(B, "truck", np.array(c), np.array(d) / np.linalg.norm(d), ground, col)
        avoid = avoid.union(Point(*c).buffer(5.0))
    slots, _ = grid_slots(lot, LOT_ALONG, LOT_START)
    rng = np.random.default_rng(31)
    n_cars = parked_cars(B, lot, slots, ground, rng, avoid, fill=0.7)
    for c, size in SMALL_TENTS:
        tent(B, c, size, ground, u=(0.79, -0.61))

    area = unary_union(rings)
    area = max(getattr(area, "geoms", [area]), key=lambda p: p.area)
    ring = list(Polygon(area.exterior).simplify(0.5).exterior.coords)[:-1]

    glb = Glb()
    mats = {k_: glb.material(k_, srgb_to_linear(c_), metallic=m, roughness=r) for k_, (c_, m, r) in COLORS.items()}
    side_img, top_img = tyre_images()
    mats["tyre_side"] = glb.material("tyre_side", image=side_img, roughness=0.9, unlit=False)
    mats["tyre_top"] = glb.material("tyre_top", image=top_img, roughness=0.9, unlit=False)
    mats["boards"] = glb.material("boards", image=board_atlas(), roughness=0.6, unlit=False)
    mats["lot"] = glb.material("lot", image=lot_jpg, roughness=0.95, unlit=False)
    mats["mesh"] = glb.material("mesh", image=chain_link_png(), mime="image/png", alpha="BLEND", double=True,
                                roughness=0.8, unlit=False)
    counts = {}
    for name, b_, extras in ((MODEL_ID, B, None), ("fence-mesh", Bmesh, {"noAO": True})):
        for k_, v_ in b_.triangle_count().items():
            counts[k_] = counts.get(k_, 0) + v_
        b_.rename(mats)
        b_.to_glb(glb, name, extras)
    info = {"barrier": (float(barrier.min()), float(barrier.max())), "fence": (float(fence.min()), float(fence.max())),
            "wall": (float(wall_lat[jw:].min()), float(wall_lat[jw:].max())), "kerbs": kerbs, "cars": n_cars,
            "slots": len(slots), "ring": len(ring)}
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
          f"看板の壁 {info['wall'][0]:.1f}〜{info['wall'][1]:.1f}m  縁石 {info['kerbs']}  車 {info['cars']}台（区画 {info['slots']}）  "
          f"隠す範囲 {info['ring']}点  {out}  {out.stat().st_size // 1024}KB")
    return info


if __name__ == "__main__":
    main()
