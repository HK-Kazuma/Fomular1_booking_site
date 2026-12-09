"""㉑ E 席の前（NIPPO コーナー）：コースの両側の芝生・砂・縁石・タイヤ・ガードレール・金網・壁・看板と、
コースの内側（ピットビルの裏）のヘリポート・駐車場・大型画面・消防車・テント。.glb に書き出す。

  python model_e_stand_front.py   # → web/assets/models/e-stand-front.glb、models.json に登録

E 席からの写真・航空写真から（中心線の点 352〜440。その手前は model_d_stand_front.py。横の距離は中心線から。＋の側＝E 席の側、−の側＝コースの内側）。
幅は「中心線に沿ってまっすぐに伸ばした航空写真」の明るさの境目（白い壁・タイヤの線・影）で測った：
  ＋の側 … コースの縁に芝生（左コーナーの内。点 367〜390 は scene.json の縁石）。
           点 352〜388 は芝生が広く、白いタイヤの壁の前に砂の帯（写真：タイヤの手前の茶色い帯）。
           点 388 から先はコースの縁から 10m に白いガードレール。
           タイヤ・ガードレールのすぐ裏に緑の支柱と横に張ったワイヤーの金網（写真）。
           金網の裏に管理用の道（写真：ホイールローダー・オレンジの樽の通る道）、その先はスタンドまで芝生の斜面、
           スタンドの最前列の前に黄色い破線の通路と緑の低い金網。斜面にスピーカーの柱
  −の側 … 点 352〜377 はコースの縁から壁まで芝生、壁のコース側は赤・白・緑の帯、上に金網（写真）。
           点 377〜381 は壁の切れ目（ポストの小屋。番号の札）。
           点 381〜409（コーナーの出口の外）は芝生・広い砂・芝生、壁は白地の看板（架空の名前）、
           壁の後ろにもう1段高い看板の列（写真）。
           点 416〜436 は芝生と広い砂、壁は帯から黄色い看板へ、後ろに黒地の大きな看板（写真）
  ショートコースへの分かれ道（点 404〜415）… 舗装と入口の緑。入口の奥と両わきに帯の壁と金網、番号の札「10」・画面・テント
  OSM の壁は航空写真より 2〜3m コース寄りにずれているので、壁・タイヤの線は航空写真から取った。
  内側（ピットビルの北西の丸い端の前）… ヘリポート（航空写真の H の印ごと貼る）とヘリコプター、
           駐車場2つ（南東はテントの町、北西は区画に車）、E 席に向けた大型画面、赤い消防車、白いテント、
           ピットビルの横の切妻のテント・プレハブ・車
E 席の座席の色（白いベンチ・コンクリートの床）は js/scene/standStyle.js。
この範囲の自動の金網・OSM の壁・道路・縁石（structures.js・surroundings.js・track.js）は
models.json の replacesFence・replacesKerbs で隠す。看板の名前はすべて架空。
"""
import io
import json

import numpy as np
import shapely
import shapely.prepared
from PIL import Image, ImageDraw
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

import config as C
import signs
from blender_ref import Ground
from glb import Builder, Glb, srgb_to_linear
from model_a_stand_front import bar, frames, guardrail, low_fence
from model_d_stand_front import belts, check_no_fold, green_link_png, kerb_runs
from model_stand_front import LIFT, WALL_T, Strip, wall_and_fence
from model_paddock import grid_slots
from model_turn1 import (TYRE_D, Ortho, big_screen, drape, drape_textured, edge_stripes, layered, profile,
                         speaker_pole, stand_front, tyre_images, tyre_wall, utility_pole, vehicle, wires)

MODEL_ID = "e-stand-front"
NAME = "E席の前（NIPPOコーナーの芝生・砂・縁石・タイヤ・金網・看板の壁・ヘリポート・駐車場）"
FROM, TO = 352, 440        # 手前は model_d_stand_front.py（D 席の前）。境目の金網・壁はそちらの位置にそろえる
NEAR = 900                  # カメラがこの距離(m)より近いときだけ読む・見せる
STANDS = ("E",)
KERB_W = 1.5                # 縁石の幅（track.js と同じ）
EDGE_GRASS = 2.5            # コースの縁のすぐ外の芝生（砂の所でも）

# ── ＋の側（E 席の側） ──
# タイヤ・ガードレールの線（点の番号 → 横の距離 m）。航空写真の白い線から
BARRIER = [(352, 25.4), (355, 23.5), (360, 21.8), (365, 20.3), (370, 19.0), (375, 18.0), (380, 17.4),
           (385, 15.5), (388, 11.8), (390, 10.5), (395, 10.0), (400, 9.8), (410, 10.0), (420, 10.3), (440, 10.0)]
TYRES = (352, 388)          # 白いタイヤの壁（その先は白いガードレール）
DIRT_BAND = 3.0             # タイヤの壁の前の砂の帯の幅
ROAD_GAP, ROAD_W = 0.6, 4.5  # 金網の裏の管理用の道（金網からの距離・幅）
BANK_MAX = 12.0             # 道の先、これより近くにスタンドがあればスタンドまで芝生と通路
BANK_FREE = 6.0             # スタンドが遠い所は、道の先にこの幅だけ芝生の斜面（その先は自動の地面）
WALK = 2.5                  # スタンドの最前列の前の通路の幅
FENCE_H = 4.2               # 金網の高さ
CABLES = np.arange(0.5, 4.0, 0.42)   # 金網の横のワイヤーの高さ
POST_EVERY = 4.0
LOW_H = 1.5                 # 通路の前の緑の低い金網の高さ
SPEAKERS = (366, 392, 404)  # 斜面のスピーカーの柱（点の番号。道と通路のまん中）

# ── −の側（コースの内側） ──
# 壁の位置（点の番号 → 横の距離 m。航空写真の白い壁の線）。377〜381 は壁の切れ目
WALL_IN = [(352, 22.2), (355, 22.0), (360, 20.0), (365, 18.5), (370, 16.5), (374, 16.0), (377, 17.0), (379, 19.0),
           (381, 21.5), (385, 24.0), (390, 28.0), (395, 31.5), (400, 33.5), (405, 35.5), (409, 36.5)]
BELT_WALL = (352, 377)      # 赤・白・緑の帯の壁と上の金網
BOARD_WALL = (381, 409)     # 白地の看板の壁（その後ろにもう1段の看板）
DIRT_IN = (381, 409)        # 芝生・砂・芝生
GRASS_BEFORE_WALL = 4.0     # 砂の先、壁の前の芝生の幅
RUNOFF = (416, 436)         # 芝生・広い砂・芝生（前後はショートコースと道がコースへつながる所）
# その壁（航空写真の白い壁の線。コースから 40〜49m）。416〜426 は赤・白・緑の帯、426〜436 は黄色い看板（写真）
RUN_WALL = [(416, 50.0), (418, 49.0), (420, 47.5), (424, 44.0), (428, 43.5), (432, 42.0), (434, 40.0), (436, 39.0)]
RUN_BELT = (416, 426)
RUN_BOARDS = (426, 436)
BIG_SIGN = (421, 433, 7.0)  # 黄色い看板の壁の後ろの、黒地の大きな看板（点の番号の範囲・壁からの距離）
BOARD_LEN, BOARD_H = 3.0, 0.8     # 壁の看板1枚の長さ・高さ
BACK_ROW = (2.6, 1.0, 2.1)  # 後ろの看板の列：壁からの距離・下端・上端
POLES_IN = (356, 366, 376)  # 壁の裏の電柱（点の番号。壁から 2m 裏）
POST_HUT = (457.0, -94.3)   # ポストの小屋（OSM 184432634）。番号の札「09」を横に立てる

# ── ショートコース（東コース）への分かれ道 ──
# 点 404〜415 でコースの北の側へ分かれ、北のシケインの方へ向かう舗装の道（航空写真。幅 約9m）。
# レースの日は入口の少し奥をコース側と同じ帯の壁でふさぎ、道の両わきにも帯の壁（写真）
LINK_W = [(342.5, -183.0), (342.0, -195.0), (341.5, -210.0), (340.5, -225.0), (340.0, -240.0), (340.5, -255.0),
          (342.0, -268.0), (345.0, -279.0)]
LINK_E = [(352.5, -186.0), (351.0, -195.0), (350.5, -210.0), (349.5, -225.0), (349.0, -240.0), (349.5, -255.0),
          (351.0, -268.0), (354.0, -279.0)]
LINK_MOUTH = ((404, 415), [(356.0, -180.0), (364.0, -171.0)])   # 入口：コースの縁の点の範囲と、東の側の広がり
LINK_CLOSE_Z = -189.0       # 入口をふさぐ壁の位置
LINK_WALLS = (-191.0, -262.0)   # 道の両わきの壁（z の範囲）
POST10_HUT = (369.0, -194.0)    # ポストの小屋（OSM 184252581）。番号の札「10」
SCREEN2_AT = (357.0, -202.0)    # ショートコースの東の大型画面（E 席の北に向ける）
E_NORTH = (366.0, -123.0)
TENT_LINK = ((392.0, -190.0), (0.86, 0.51), 14.0, 8.0)          # その東の白い切妻のテント（中心・向き・長さ・幅）
# 遠くの大きな看板（写真ではスタンドの上の赤い2枚。架空の名前）：中心・向ける先
BILLBOARD_AT, BILLBOARD_FACE = (452.0, -340.0), (380.0, -100.0)

# ── 内側（ピットビルの北西の丸い端の前） ──
HELIPAD = [(481.0, -128.0), (514.0, -129.0), (517.0, -111.0), (501.0, -88.5), (481.0, -108.0)]
HELI_AT, HELI_DIR = (497.5, -116.0), (0.77, -0.64)
LOT_A = [(492, -74), (505, -79), (592, 26), (592, 44), (560, 46), (538, 21), (481, -44), (484, -62)]   # チームオフィスの南西
LOT_B = [(466, -20), (474, -37), (532, 26), (532, 48), (464, 48)]                                     # その西（白線だけ）
# 区画の並べ方（model_paddock.grid_slots）：通路の向き（建物の南西の面に平行）・並べ始める点・列の並び。
# 航空写真の車の列から。並べ始める点から南西へ、S＝区画の列（5m）、A＝通路（6.5m）
LOT_LAYOUT = {0: ((0.643, 0.766), (505.0, -78.4), "SASSASSASSASSA"), 1: ((0.643, 0.766), (476.0, -38.5), "SSASSASSASSASSA")}
SCREEN_AT, SCREEN_FACE = (469.0, -29.0), (380.0, -60.0)   # 大型画面（E 席に向ける）
FIRE_TRUCKS = [((532.0, -100.5), (0.643, 0.766)), ((534.5, -102.5), (0.643, 0.766)), ((537.0, -104.5), (0.643, 0.766))]
TENTS = [((527.0, -92.0), 5.0), ((541.0, -92.5), 4.0), ((546.5, -86.0), 4.0)]
# チームオフィスの南西の駐車場は、レースの日はテントの町（写真）：北は屋根のとがった 5m 角のテントを列に
# （model_paddock.grid_slots：S＝テントの列、A＝通路 4m）、南は大きな切妻のテント
TENT_SPLIT_Z = -12.0
TENT_LAYOUT = ((0.643, 0.766), (505.0, -78.4), "SSA")
MARQUEES = [((546.0, 0.0), (0.643, 0.766), 26.0, 12.0), ((566.0, 24.0), (0.643, 0.766), 26.0, 12.0)]
# ヘリポートの北（ピットビルの北西の端の横）：切妻のテント・プレハブ・車（写真）
PIT_SIDE_TENT = ((482.0, -171.0), (0.79, -0.61), 22.0, 8.0)
PIT_SIDE_CABINS = [(490.0, -163.5), (496.5, -163.5), (503.0, -163.5)]
PIT_SIDE_CARS = ((474.0, 507.0, 2.6), (-147.0, -153.0))     # x の始め・終わり・間隔、列の z
PIT_SIDE_ROAD = [(461, -146), (478, -156), (491, -166), (506, -177)]   # OSM の道（ここから 3m 以内には置かない）
BUILDINGS = ("184423963", "184422099", "184423960", "184423961")   # 駐車場から除く建物（チームオフィス・ピットビルほか）

COLORS = {                  # 色・金属らしさ・ざらつき
    "grass": ("#7d9850", 0.0, 1.0),          # model_turn1.py と同じ（つながって見えるように）
    "dirt": ("#b9a27c", 0.0, 1.0),
    "road": ("#6b7074", 0.0, 0.95),          # 金網の裏の管理用の道
    "walk": ("#a9aba6", 0.0, 0.95),          # スタンドの前の通路（コンクリート）
    "yellow": ("#e8c21c", 0.0, 0.8),         # 通路の黄色い破線
    "concrete": ("#bfc2bd", 0.0, 0.95),
    "wall": ("#e1e3df", 0.0, 0.9),
    "guard": ("#e8eae8", 0.3, 0.45),         # 白いガードレール
    "fence": ("#2f6a4b", 0.2, 0.55),         # 金網の支柱・ワイヤー（濃い緑）
    "post": ("#2f6a4b", 0.2, 0.55),          # 壁の上の金網の支柱（wall_and_fence の名前）
    "steel": ("#2f6a4b", 0.2, 0.55),
    "galv": ("#3c8a5e", 0.2, 0.55),          # 低い金網の横の棒（緑）
    "kerb_red": ("#c8102e", 0.0, 0.7),
    "kerb_white": ("#f2f2ef", 0.0, 0.7),
    "tyre": ("#e4e6e4", 0.0, 0.9),
    "belt_red": ("#c42a36", 0.0, 0.75),
    "belt_white": ("#eeeeea", 0.0, 0.75),
    "belt_green": ("#1f8f5a", 0.0, 0.75),
    "board_back": ("#d5d8d6", 0.0, 0.85),
    # 柱・画面（model_turn1 の関数の名前）
    "leg": ("#9da3a6", 0.3, 0.5),
    "frame": ("#5c6166", 0.4, 0.5),
    "screen": ("#141a22", 0.0, 0.3),
    "pole": ("#b3b5b1", 0.0, 0.9),
    "insulator": ("#e6e2da", 0.1, 0.4),
    "wire": ("#2a2d30", 0.3, 0.6),
    "lamp": ("#e9eee8", 0.1, 0.3),
    # 車・ヘリ・テント
    "car_white": ("#e9eaea", 0.2, 0.4),
    "car_silver": ("#a9adb1", 0.5, 0.35),
    "car_dark": ("#2b2f35", 0.3, 0.4),
    "car_blue": ("#2f5a8f", 0.3, 0.4),
    "car_red": ("#a3262c", 0.3, 0.4),
    "glass": ("#1d252c", 0.1, 0.2),
    "box_blue": ("#2c6fb5", 0.1, 0.6),
    "fire_red": ("#c41e1e", 0.2, 0.45),
    "heli_white": ("#eef0f0", 0.2, 0.4),
    "heli_red": ("#b8232b", 0.2, 0.45),
    "rotor": ("#2b2e31", 0.3, 0.5),
    "tent": ("#f3f4f2", 0.0, 0.8),
    "tent_side": ("#e3e5e3", 0.0, 0.85),
    "orange": ("#e8742a", 0.0, 0.7),         # 看板の壁の端の橙色の覆い（写真）
    "paint": ("#22a07a", 0.0, 0.8),          # ショートコースの入口の緑に塗った所
    "asphalt": ("#5f6366", 0.0, 0.95),       # ショートコースの舗装（コースの路面より少し明るい）
}
FLAT = ("grass", "dirt", "road", "walk", "yellow", "paint", "asphalt")
CAR_COLORS = ("car_white", "car_white", "car_white", "car_silver", "car_silver", "car_dark", "car_dark", "car_blue", "car_red")


# ── 画像 ──
def jpeg(im, q=88):
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=q)
    return buf.getvalue()


# 看板のアトラス（384×96 の看板を縦に並べる。名前はすべて作りもの）：
#   logo   … 白地の左に青い四角、色の字（コーナーの出口の看板の壁。写真の看板の雰囲気）
#   plain  … 地の色に字（ショートコースの横の黄色い看板・黒地の大きな看板・遠くの赤い大きな看板）
#   number … ポストの番号の札（白地に青い枠と字）
ATLAS = [("logo", "TAKAMIZU", "#ffffff", "#c8102e"), ("logo", "NEXARU", "#ffffff", "#1d4fa0"),
         ("logo", "TAKAMIZU", "#ffffff", "#c8102e"), ("logo", "KAMORI", "#ffffff", "#1d4fa0"),
         ("plain", "LUMATIQ", "#f2c300", "#c8102e"), ("plain", "TOVANI", "#15181c", "#f2c300"),
         ("plain", "ORVEX", "#c8102e", "#ffffff"), ("number", "09", "#ffffff", "#1d3f8f"),
         ("number", "10", "#ffffff", "#1d3f8f")]
LOGO_CELLS = [0, 1, 2, 3]
YELLOW_CELL, BLACK_CELL, RED_CELL = 4, 5, 6
NUMBER_CELL = {"09": 7, "10": 8}
BOARD_PX = (384, 96)


def board_atlas():
    w, h = BOARD_PX
    img = Image.new("RGB", (w, h * len(ATLAS)), "#ffffff")
    d = ImageDraw.Draw(img)
    for i, (kind, name, bg, fg) in enumerate(ATLAS):
        y = i * h
        d.rectangle([0, y, w, y + h], fill=bg)
        if kind == "logo":
            d.rectangle([10, y + 14, 92, y + h - 14], fill="#1d3f8f")        # 左の青い四角（ロゴのつもり。架空）
            d.ellipse([28, y + 28, 74, y + h - 28], fill="#ffffff")
            signs.draw_text(d, name, 100, w - 8, y + 10, y + h - 10, fg)
            d.rectangle([0, y, w, y + 3], fill="#c9cdd0")
            d.rectangle([0, y + h - 4, w, y + h], fill="#c9cdd0")
        elif kind == "plain":
            signs.draw_text(d, name, 12, w - 12, y + 12, y + h - 12, fg)
        else:
            d.rectangle([w // 2 - h // 2 - 20, y + 2, w // 2 + h // 2 + 20, y + h - 2], outline=fg, width=5)
            signs.draw_text(d, name, w // 2 - h // 2, w // 2 + h // 2, y + 6, y + h - 6, fg)
    return jpeg(img, 90)


def board_uv(i):
    h = BOARD_PX[1] * len(ATLAS)
    return (0.0, (i * BOARD_PX[1] + 2) / h, 1.0, ((i + 1) * BOARD_PX[1] - 2) / h)


def number_uv(i):
    """番号の札（その段のまん中の正方形）"""
    w, h = BOARD_PX
    u0, u1 = (w / 2 - h / 2 - 20) / w, (w / 2 + h / 2 + 20) / w
    _, v0, _, v1 = board_uv(i)
    return (u0, v0, u1, v1)


def surface_from_aerial(ortho, poly, base, line, white_min=165, k=4):
    """航空写真の白い所（白線・H の印）だけを残し、ほかを base の色でぬった路面の絵（1m に k 画素）。
    返り値：JPEG・画像の範囲・白い点（平面の座標。区画を探すのに使う）"""
    x0, z0, x1, z1 = [float(np.floor(v)) for v in poly.bounds]
    x1, z1 = x1 + 1, z1 + 1
    xs, zs, img = ortho.grid(x0, z0, x1, z1, 0.5)
    mx, mn, m = img.max(-1), img.min(-1), img.mean(-1)
    sat = (mx - mn) / np.maximum(mx, 1)
    X, Z = np.meshgrid(xs + 0.25, zs + 0.25)
    inside = shapely.contains_xy(poly.buffer(-0.6), X, Z)
    white = (m > white_min) & (sat < 0.16) & inside
    rng = np.random.default_rng(7)
    pic = np.where(white[..., None], np.array(line), np.array(base) + rng.normal(0, 3, img.shape[:2] + (1,)))
    im = Image.fromarray(pic.clip(0, 255).astype(np.uint8)).resize((pic.shape[1] * k // 2, pic.shape[0] * k // 2), Image.NEAREST)
    py, px = np.nonzero(white)
    return jpeg(im, 80), (x0, z0, x1, z1), np.c_[X[py, px], Z[py, px]]


# ── ＋の側の物 ──
def cable_fence(B, line, ground):
    """緑の支柱に、横のワイヤーを何本も張った金網（写真）。上に太い横の棒"""
    fr = frames(line, POST_EVERY, ground)
    for k, (p, s, g) in enumerate(fr):
        B.box("fence", [p[0], g + FENCE_H / 2, p[1]], (0.14, FENCE_H, 0.14), (s[1], -s[0]), "nobottom")
        if k % 4 == 2:          # ときどき裏（道の側）へ斜めの支え
            foot = p + s * 1.5
            sq = lambda c, y: [[c[0] + dx, y, c[1] + dz] for dx, dz in ((-0.04, -0.04), (0.04, -0.04), (0.04, 0.04), (-0.04, 0.04))]
            B.hexa("fence", sq(foot, float(ground.surface(*foot)) - 0.1), sq(p, g + FENCE_H * 0.7))
    for (pa, sa, ga), (pb, sb, gb) in zip(fr, fr[1:]):
        for y in CABLES:
            bar(B, "fence", pa, pb, ga, gb, y - 0.012, y + 0.012, 0.025, closed=False)
        bar(B, "fence", pa, pb, ga, gb, FENCE_H - 0.08, FENCE_H, 0.08, closed=False)


def dashes(B, strip, ground, lat, j0, j1, every=3.0, length=1.5, width=0.15):
    """通路のまん中の黄色い破線（横の距離 lat の線の上）"""
    line = LineString(strip.at(lat)[j0:j1 + 1])
    d = 0.5
    while d + length < line.length:
        a, b = np.array(line.interpolate(d).coords[0]), np.array(line.interpolate(d + length).coords[0])
        t = (b - a) / max(np.linalg.norm(b - a), 1e-6)
        n = np.array([-t[1], t[0]]) * width / 2
        q = [a - n, b - n, b + n, a + n]
        B.quad("yellow", *[[x, float(ground.surface(x, z)) + LIFT + 0.03, z] for x, z in q], [0, 1, 0])
        d += every


# ── −の側の物 ──
def line_frame(line, ground):
    """線の上の dist(m) の位置・横の向き（線の進む向きの左）・地面の高さ を返す関数"""
    L = line.length

    def frame(dist):
        x, z = line.interpolate(dist).coords[0]
        a = np.array(line.interpolate(max(0, dist - 1)).coords[0])
        b = np.array(line.interpolate(min(L, dist + 1)).coords[0])
        t = (b - a) / np.linalg.norm(b - a)
        return np.array([x, z]), np.array([t[1], -t[0]]), float(ground.surface(x, z))
    return frame


def plain_wall(B, line, ground, top=1.0, end_cap=None):
    """白いコンクリートの壁（2m ごとに地面に合わせる）。end_cap＝"start"・"end" の端に橙色の覆い（写真）"""
    L = line.length
    frame = line_frame(line, ground)
    k = max(1, int(np.ceil(L / 2)))
    fr = [frame(L * c / k) for c in range(k + 1)]
    for (pa, sa, ga), (pb, sb, gb) in zip(fr, fr[1:]):
        bar(B, "wall", pa, pb, ga, gb, -0.5, top, WALL_T)
    if end_cap:
        p, s, g = frame(0.6 if end_cap == "start" else L - 0.6)
        B.box("orange", [p[0], g + (top + 0.1) / 2, p[1]], (1.3, top + 0.1, WALL_T + 0.12), (s[1], -s[0]))
    return frame


def board_wall(B, line, ground, cells, back_cells=None, end_cap=None, uv=None):
    """白いコンクリートの壁（高さ 1.0m）のコース側に看板（cells をくり返す）。back_cells があれば後ろに BACK_ROW の高い看板の列。
    line はコースが進む向きの右（横の向きの −）にある前提（wall_and_fence と同じ）。uv＝看板の番号 → 画像の範囲（省略で E のアトラス）"""
    uv = uv or board_uv
    L = line.length
    frame = plain_wall(B, line, ground, end_cap=end_cap)
    # 看板（コース側）
    n = int(L // BOARD_LEN)
    pad = (L - n * BOARD_LEN) / 2
    off = WALL_T / 2 + 0.02
    for c in range(n):
        (pa, sa, ga), (pb, sb, gb) = frame(pad + c * BOARD_LEN + 0.04), frame(pad + (c + 1) * BOARD_LEN - 0.04)
        a, b = pa - sa * off, pb - sb * off
        B.textured_quad("boards", [a[0], ga + 0.12, a[1]], [b[0], gb + 0.12, b[1]], [b[0], gb + 0.12 + BOARD_H, b[1]],
                        [a[0], ga + 0.12 + BOARD_H, a[1]], uv(cells[c % len(cells)]), [-sa[0], 0, -sa[1]])
    if not back_cells:
        return
    # 後ろの高い看板の列（柱と板。コース側に看板、裏は灰色）
    back, y0, y1 = BACK_ROW
    for c in range(n):
        (pa, sa, ga), (pb, sb, gb) = frame(pad + c * BOARD_LEN + 0.05), frame(pad + (c + 1) * BOARD_LEN - 0.05)
        a, b = pa + sa * back, pb + sb * back
        ga, gb = float(ground.surface(*a)), float(ground.surface(*b))
        bar(B, "board_back", a, b, ga, gb, y0, y1, 0.08)
        q0, q1 = a - sa * 0.05, b - sb * 0.05
        B.textured_quad("boards", [q0[0], ga + y0 + 0.05, q0[1]], [q1[0], gb + y0 + 0.05, q1[1]], [q1[0], gb + y1 - 0.05, q1[1]],
                        [q0[0], ga + y1 - 0.05, q0[1]], uv(back_cells[(c + 2) % len(back_cells)]), [-sa[0], 0, -sa[1]])
        for p, g in ((a, ga), (b, gb)):
            B.box("frame", [p[0], g + y1 / 2, p[1]], (0.08, y1, 0.08), (sa[1], -sa[0]), "nobottom")


def belt_wall(B, line, ground):
    """白いコンクリートの壁（高さ 1.0m）のコース側（線の右）に赤・白・緑の帯"""
    plain_wall(B, line, ground)
    belts(B, line, ground, 0.0, line.length)


def fenced_belt_wall(B, Bmesh, line, ground):
    """赤・白・緑の帯の壁と、上の金網（ショートコースの両わき。写真）。コースは線の右"""
    wall_and_fence(B, Bmesh, list(line.coords), ground, cells_track=None, cells_back=None, post_every=5.0)
    belts(B, line, ground, 0.0, line.length)


def clip_z(points, z0, z1):
    """南北に伸びる線を z0〜z1（z0 > z1）で切る"""
    line = LineString(points)
    xs = [p[0] for p in points]
    part = line.intersection(shapely.box(min(xs) - 5, z1, max(xs) + 5, z0))
    return max(getattr(part, "geoms", [part]), key=lambda g: g.length)


def sign_panel(B, c, face, ground, cell, w, h, up, legs=2, uv=None):
    """柱の上の大きな看板（face へ向ける）。up＝看板の下端の地面からの高さ"""
    c = np.asarray(c, dtype=np.float64)
    f = np.asarray(face, dtype=np.float64) - c
    f /= np.linalg.norm(f)
    u = np.array([-f[1], f[0]])
    g = float(ground.surface(*c))
    B.box("board_back", [c[0], g + up + h / 2, c[1]], (w + 0.2, h + 0.2, 0.25), u)
    q = c + f * 0.14
    a, b = q - u * w / 2, q + u * w / 2
    B.textured_quad("boards", [a[0], g + up, a[1]], [b[0], g + up, b[1]], [b[0], g + up + h, b[1]], [a[0], g + up + h, a[1]],
                    (uv or board_uv)(cell), [f[0], 0, f[1]])
    for k in range(legs):
        p = c - f * 0.3 + u * w * ((k + 0.5) / legs - 0.5) * 0.9
        B.box("frame", [p[0], g + (up + 0.1) / 2, p[1]], (0.25, up + 0.1, 0.25), u, "nobottom")


def number_post(B, c, toward, ground, cell):
    """ポストの番号の札：細い柱の上の白い四角い札（コースに向ける）"""
    c = np.asarray(c, dtype=np.float64)
    f = np.asarray(toward, dtype=np.float64) - c
    f /= np.linalg.norm(f)
    u = np.array([-f[1], f[0]])
    g = float(ground.surface(*c))
    B.box("frame", [c[0], g + 1.6, c[1]], (0.1, 3.2, 0.1), u, "nobottom")
    q = c + f * 0.08
    w, h, y = 1.1, 0.75, g + 2.6
    a, b = q - u * w / 2, q + u * w / 2
    B.box("wall", [c[0], y, c[1]], (w + 0.1, h + 0.1, 0.1), u)
    B.textured_quad("boards", [a[0], y - h / 2, a[1]], [b[0], y - h / 2, b[1]], [b[0], y + h / 2, b[1]], [a[0], y + h / 2, a[1]],
                    number_uv(cell), [f[0], 0, f[1]])


# ── 内側の物 ──
def helicopter(B, c, d, ground):
    """ヘリコプター：白い胴体（前は黒いガラス）・赤い帯・細い尾・尾の翼・そり・4枚の羽根"""
    c, u = np.asarray(c, dtype=np.float64), np.asarray(d, dtype=np.float64) / np.linalg.norm(d)
    s = np.array([-u[1], u[0]])
    g = float(ground.surface(*c))
    at = lambda f, side=0.0: c + u * f + s * side
    B.box("heli_white", [c[0], g + 1.45, c[1]], (3.6, 1.5, 1.7), u)
    q = at(1.95)
    B.box("glass", [q[0], g + 1.55, q[1]], (0.5, 1.0, 1.5), u)
    B.box("heli_red", [c[0], g + 1.1, c[1]], (3.62, 0.25, 1.72), u)
    q = at(-0.4)
    B.box("heli_white", [q[0], g + 2.35, q[1]], (1.8, 0.4, 1.0), u)        # エンジンの覆い
    q = at(-3.7)
    B.box("heli_white", [q[0], g + 1.75, q[1]], (4.4, 0.35, 0.35), u)      # 尾
    q = at(-5.7)
    B.box("heli_red", [q[0], g + 2.3, q[1]], (0.7, 1.3, 0.1), u)           # 尾の翼
    for sd in (-1, 1):
        q = at(0.0, sd * 1.05)
        B.box("rotor", [q[0], g + 0.12, q[1]], (3.4, 0.08, 0.08), u)
        for f in (-0.9, 0.9):
            q = at(f, sd * 0.95)
            B.box("rotor", [q[0], g + 0.4, q[1]], (0.06, 0.6, 0.06), u)
    q = at(-0.4)
    B.box("rotor", [q[0], g + 2.7, q[1]], (0.18, 0.4, 0.18), u)
    for a in (0.3, 0.3 + np.pi / 2):
        r = u * np.cos(a) + s * np.sin(a)
        B.box("rotor", [q[0], g + 2.92, q[1]], (10.0, 0.05, 0.28), r)


def fire_truck(B, c, d, ground):
    """赤い消防車：前に運転台（窓）、後ろに箱、屋根に白い梯子の台"""
    c, u = np.asarray(c, dtype=np.float64), np.asarray(d, dtype=np.float64)
    g = float(ground.surface(*c))
    q = c + u * 2.7
    B.box("fire_red", [q[0], g + 1.45, q[1]], (1.8, 2.2, 2.4), u, "nobottom")
    q = c + u * 3.62
    B.box("glass", [q[0], g + 1.95, q[1]], (0.06, 0.8, 2.2), u, "nobottom")
    q = c - u * 1.0
    B.box("fire_red", [q[0], g + 1.6, q[1]], (5.6, 2.5, 2.45), u, "nobottom")
    B.box("heli_white", [q[0], g + 2.95, q[1]], (5.0, 0.2, 1.2), u)
    B.box("rotor", [c[0], g + 0.45, c[1]], (7.2, 0.5, 2.3), u)


def tent(B, c, size, ground, u=(1.0, 0.0), wall_h=2.3):
    """白いテント：四角い幕と、とがった四角すいの屋根（写真の、列に並んだテント）。u＝辺の向き"""
    c = np.asarray(c, dtype=np.float64)
    u = np.asarray(u, dtype=np.float64) / np.linalg.norm(u)
    v = np.array([-u[1], u[0]])
    g = float(ground.surface(*c))
    h, r = size / 2, size * 0.36
    B.box("tent_side", [c[0], g + wall_h / 2, c[1]], (size, wall_h, size), u, "nobottom")
    corners = [c + u * a * h + v * b * h for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    apex = [c[0], g + wall_h + r, c[1]]
    for a, b in zip(corners, corners[1:] + corners[:1]):
        m = (a + b) / 2 - c
        B.add("tent", [[[a[0], g + wall_h, a[1]], [b[0], g + wall_h, b[1]], apex]], [m[0], h * 0.8, m[1]])


def gable_tent(B, c, u, length, width, ground, wall_h=3.0, rise=2.2):
    """大きな切妻のテント：白い幕の壁と、両側へ下がる屋根、妻の三角"""
    c = np.asarray(c, dtype=np.float64)
    u = np.asarray(u, dtype=np.float64) / np.linalg.norm(u)
    v = np.array([-u[1], u[0]])
    g = float(ground.surface(*c))
    B.box("tent_side", [c[0], g + wall_h / 2, c[1]], (length, wall_h, width), u, "nobottom")
    y0, y1 = g + wall_h, g + wall_h + rise

    def P(a, b, y):
        q = c + u * a + v * b
        return [q[0], y, q[1]]
    L, W = length / 2, width / 2
    for sgn in (1, -1):
        B.quad("tent", P(-L, sgn * W, y0), P(L, sgn * W, y0), P(L, 0, y1), P(-L, 0, y1), [v[0] * sgn, 1.0, v[1] * sgn])
        B.add("tent", [[P(sgn * L, -W, y0), P(sgn * L, W, y0), P(sgn * L, 0, y1)]], [u[0] * sgn, 0, u[1] * sgn])


def tent_rows(B, lot, ground):
    """駐車場のテントの町：屋根のとがった 5m 角のテントを、背中合わせの2列ずつ並べる"""
    slots, a = grid_slots(lot, *TENT_LAYOUT, stall=5.0, depth=5.0, aisle=4.0)
    for c, _ in slots:
        tent(B, c, 4.96, ground, u=a)
    return len(slots)


def parked_cars(B, lot, slots, ground, rng, avoid, fill=0.85):
    """区画に車を置く（avoid＝建物などの多角形。重なる区画には置かない）"""
    ok = shapely.prepared.prep(lot.buffer(-1.0))
    bad = shapely.prepared.prep(avoid)
    n = 0
    for c, d in slots:
        if rng.random() > fill or not ok.contains(Point(*c)) or bad.intersects(Point(*c).buffer(2.4)):
            continue
        u = d if rng.random() < 0.5 else -d
        vehicle(B, "van" if rng.random() < 0.08 else "car", c + rng.normal(0, 0.12, 2), u, ground,
                CAR_COLORS[rng.integers(len(CAR_COLORS))])
        n += 1
    return n


def build():
    scene = json.loads((C.OUT / "scene.json").read_text(encoding="utf-8"))
    pts, widths = scene["track"]["points"], scene["track"]["widths"]
    idx = list(range(FROM, TO + 1))
    strip = Strip(pts, idx)
    half = np.array([widths[i] / 2 for i in idx])
    ground = Ground()
    st = np.array(idx)
    seg = lambda lo, hi: (st[:-1] >= lo) & (st[:-1] < hi)       # 区間（点 j〜j+1）が範囲内か
    jj = lambda s: int(np.searchsorted(st, s))
    B, Bmesh = Builder(up=FLAT), Builder()

    # 縁石（scene.json の縁石の区間）と、縁石のある所は芝生を縁石の外から
    kerbs = kerb_runs(scene, FROM, TO)
    on_kerb = {1: np.zeros(len(st), bool), -1: np.zeros(len(st), bool)}
    for side, a, b in kerbs:
        on_kerb[side][(st >= a) & (st <= b)] = True
        edge_stripes(B, strip, half, jj(a), jj(b), side, KERB_W, ("kerb_red", "kerb_white"), True, ground)
    start = {s: half + np.where(on_kerb[s], KERB_W - 0.1, 0.0) for s in (1, -1)}

    # ── ＋の側（E 席の側） ──
    barrier = profile(BARRIER, st)
    tyres = seg(*TYRES)
    front = stand_front(strip, STANDS)
    tyre_front = barrier - 0.3 - TYRE_D
    armco = barrier - 0.6
    edge_end = np.where(st <= TYRES[1], tyre_front, armco - 0.1)      # 芝生・砂の終わり（タイヤ・ガードレールの前）
    dirt_from = np.where(st <= TYRES[1], tyre_front - DIRT_BAND, edge_end)
    road0, road1 = barrier + ROAD_GAP, barrier + ROAD_GAP + ROAD_W
    near = np.isfinite(front) & (front - WALK - road1 <= BANK_MAX)
    walk0 = np.where(near, front - WALK, road1 + BANK_FREE)
    walk1 = np.where(near, front - 0.05, walk0)
    has_walk = near[:-1] & near[1:]
    layered(B, strip, ground, [
        (start[1], dirt_from, np.full(len(st) - 1, "grass", dtype=object)),
        (dirt_from, edge_end, np.where(tyres, "dirt", None)),
        (edge_end, barrier + 0.15, np.full(len(st) - 1, "grass", dtype=object)),
        (barrier + 0.15, road0, np.full(len(st) - 1, "grass", dtype=object)),
        (road0, road1, np.full(len(st) - 1, "road", dtype=object)),
        (road1, walk0, np.full(len(st) - 1, "grass", dtype=object)),
        (walk0, walk1, np.where(has_walk, "walk", None)),
    ])
    j_t = jj(TYRES[1])
    tyre_wall(B, strip, ground, tyre_front, 0, j_t)
    guardrail(B, LineString(strip.at(armco)[j_t:]), ground)
    fence_line = LineString(strip.at(barrier))
    cable_fence(B, fence_line, ground)
    # 通路：黄色い破線と、コース側の緑の低い金網（通路のある所ごと）
    k = 0
    while k < len(has_walk):
        if not has_walk[k]:
            k += 1
            continue
        e = k
        while e + 1 < len(has_walk) and has_walk[e + 1]:
            e += 1
        dashes(B, strip, ground, (walk0 + walk1) / 2, k, e + 1)
        low_fence(B, Bmesh, LineString(strip.at(walk0 + 0.15)[k:e + 2]), ground, LOW_H, "galv")
        k = e + 1
    for i in SPEAKERS:
        j = jj(i)
        speaker_pole(B, strip.at((road1 + walk0) / 2)[j], ground)

    # ── −の側（コースの内側） ──
    wall = profile(WALL_IN, st)
    run_w = profile(RUN_WALL, st)
    board_seg = seg(*DIRT_IN)
    run_seg = seg(*RUNOFF)
    has_in = seg(BELT_WALL[0], DIRT_IN[1]) | run_seg
    far = np.where(st <= DIRT_IN[1], wall - 0.2, run_w - 0.2)
    dirt_end = np.where(st <= DIRT_IN[1], wall - GRASS_BEFORE_WALL, run_w - GRASS_BEFORE_WALL)
    grass_m = np.where(has_in, "grass", None)
    layered(B, strip, ground, [
        (-start[-1], -(half + EDGE_GRASS), grass_m),
        (-(half + EDGE_GRASS), -dirt_end, np.where(board_seg | run_seg, "dirt", grass_m)),
        (-dirt_end, -far, grass_m),
    ])
    j0, j1, j2 = jj(BELT_WALL[0]), jj(BELT_WALL[1]), jj(BOARD_WALL[0])
    j3 = jj(BOARD_WALL[1])
    belt_line = LineString(strip.at(-wall)[j0:j1 + 1][::-1])        # コースが線の右（377 → 352）
    wall_and_fence(B, Bmesh, list(belt_line.coords), ground, cells_track=None, cells_back=None, post_every=5.0)
    belts(B, belt_line, ground, 0.0, belt_line.length)
    board_line = LineString(strip.at(-wall)[j2:j3 + 1][::-1])       # 409 → 381（409 の端はショートコースの入口：橙色の覆い）
    board_wall(B, board_line, ground, LOGO_CELLS, back_cells=LOGO_CELLS, end_cap="start")
    # 点 416〜436 の壁：赤・白・緑の帯、その先は黄色い看板。後ろに黒地の大きな看板
    r0, r1, r2 = jj(RUN_BELT[0]), jj(RUN_BELT[1]), jj(RUN_BOARDS[1])
    belt_wall(B, LineString(strip.at(-run_w)[r0:r1 + 1][::-1]), ground)
    board_wall(B, LineString(strip.at(-run_w)[r1:r2 + 1][::-1]), ground, [YELLOW_CELL], end_cap="end")
    s0, s1, back = BIG_SIGN
    js = jj((s0 + s1) // 2)
    sign_panel(B, strip.at(-(run_w + back))[js], strip.p[js], ground, BLACK_CELL, 11.0, 1.8, 1.6, legs=3)

    # ── ショートコースへの分かれ道：舗装・入口の緑・入口をふさぐ壁・両わきの壁と金網 ──
    e404, e415 = jj(LINK_MOUTH[0][0]), jj(LINK_MOUTH[0][1])
    edge = strip.at(-half)
    link_poly = Polygon([*edge[e404:e415 + 1], *LINK_W, *LINK_E[::-1], *LINK_MOUTH[1]]).buffer(0)
    link_poly = max(getattr(link_poly, "geoms", [link_poly]), key=lambda g: g.area)
    drape(B, "asphalt", link_poly, ground, lift=LIFT + 0.06)
    gore = Polygon([*edge[e415:jj(418) + 1], (338.5, -186.0), (342.4, -184.0)]).buffer(0)
    drape(B, "paint", gore, ground, lift=LIFT + 0.08)
    xw = float(LineString(LINK_W).intersection(LineString([(300, LINK_CLOSE_Z), (400, LINK_CLOSE_Z)])).x)
    xe = float(LineString(LINK_E).intersection(LineString([(300, LINK_CLOSE_Z), (400, LINK_CLOSE_Z)])).x)
    fenced_belt_wall(B, Bmesh, LineString([(xw - 0.3, LINK_CLOSE_Z), (xe + 0.3, LINK_CLOSE_Z)]), ground)   # 西 → 東（コースは南）
    west = clip_z(LINK_W, *LINK_WALLS)
    east = clip_z(LINK_E, *LINK_WALLS)
    if west.coords[0][1] < west.coords[-1][1]:
        west = LineString(list(west.coords)[::-1])
    if east.coords[0][1] > east.coords[-1][1]:
        east = LineString(list(east.coords)[::-1])
    fenced_belt_wall(B, Bmesh, west, ground)        # 南 → 北（道は東）
    fenced_belt_wall(B, Bmesh, east, ground)        # 北 → 南（道は西）
    number_post(B, np.array(POST10_HUT) + np.array([-2.0, 2.5]), E_NORTH, ground, NUMBER_CELL["10"])
    big_screen(B, SCREEN2_AT, E_NORTH, ground)
    c, u, L_, W_ = TENT_LINK
    gable_tent(B, c, u, L_, W_, ground)
    # 遠くの赤い大きな看板（2枚並べる）
    f = np.array(BILLBOARD_FACE) - np.array(BILLBOARD_AT)
    f /= np.linalg.norm(f)
    side = np.array([-f[1], f[0]])
    for k in (-1, 1):
        sign_panel(B, np.array(BILLBOARD_AT) + side * k * 4.8, BILLBOARD_FACE, ground, RED_CELL, 9.0, 3.0, 5.0)
    # 壁の裏の電柱と電線
    hooks = []
    for i in POLES_IN:
        j = jj(i)
        along = strip.p[min(j + 1, len(st) - 1)] - strip.p[max(j - 1, 0)]
        hooks.append(utility_pole(B, strip.at(-(wall + 2.0))[j], along / np.linalg.norm(along), ground))
    for ha, hb in zip(hooks, hooks[1:]):
        for a, b in zip(ha, hb):
            wires(B, a, b)
    number_post(B, POST_HUT + np.array([-1.5, 2.6]), strip.p[jj(379)], ground, NUMBER_CELL["09"])

    check_no_fold(strip, barrier)
    check_no_fold(Strip(pts, idx[j0:j3 + 1]), -wall[j0:j3 + 1])

    # ── 内側：ヘリポート・駐車場・画面・消防車・テント ──
    ortho = Ortho()
    sj = json.loads((C.OUT / "structures.json").read_text(encoding="utf-8"))
    houses = unary_union([Polygon(b["footprint"]).buffer(0) for b in sj["buildings"] if b["id"] in BUILDINGS])
    pad = Polygon(HELIPAD)
    pad_jpg, pad_bounds, _ = surface_from_aerial(ortho, pad, (84, 88, 92), (226, 228, 222), white_min=150)
    drape_textured(B, "helipad", pad, ground, pad_bounds, lift=LIFT + 0.02)
    helicopter(B, HELI_AT, HELI_DIR, ground)
    rng = np.random.default_rng(21)
    lots, n_cars, all_slots = [], 0, []
    for k, ring in enumerate((LOT_A, LOT_B)):
        lot = Polygon(ring).difference(houses.buffer(1.0))
        lot = max(getattr(lot, "geoms", [lot]), key=lambda g: g.area)
        jpg, bounds, _ = surface_from_aerial(ortho, lot, (123, 127, 130), (214, 214, 206))
        drape_textured(B, f"lot{k}", lot, ground, bounds)
        if k == 0:          # レースの日はテントの町（北はとがった屋根のテントの列、南は大きな切妻のテント）
            north = lot.intersection(shapely.box(400, -200, 700, TENT_SPLIT_Z))
            north = max(getattr(north, "geoms", [north]), key=lambda g: g.area)
            n = tent_rows(B, north, ground)
            for c, u, L_, W_ in MARQUEES:
                gable_tent(B, c, u, L_, W_, ground)
            lots.append((lot, jpg, bounds, n))
            continue
        slots, _ = grid_slots(lot, *LOT_LAYOUT[k])
        all_slots += slots
        n_cars += parked_cars(B, lot, slots, ground, rng, houses.buffer(0.5))
        lots.append((lot, jpg, bounds, len(slots)))
    big_screen(B, SCREEN_AT, SCREEN_FACE, ground)
    for c, d in FIRE_TRUCKS:
        fire_truck(B, c, d, ground)
    for c, size in TENTS:
        tent(B, c, size, ground)
    # ピットビルの北西の端の横：切妻のテント・プレハブ・車（道から 3m 以内と建物には置かない）
    c, u, L_, W_ = PIT_SIDE_TENT
    gable_tent(B, c, u, L_, W_, ground)
    keep_off = shapely.prepared.prep(LineString(PIT_SIDE_ROAD).buffer(3.0).union(houses.buffer(0.5)))
    for c in PIT_SIDE_CABINS:
        if not keep_off.intersects(Point(*c).buffer(1.5)):
            vehicle(B, "cabin", np.array(c), np.array([1.0, 0.0]), ground, "car_white")
    (x0, x1, dx), zs = PIT_SIDE_CARS
    for z in zs:
        for x in np.arange(x0, x1 + 0.01, dx):
            if rng.random() > 0.85 or keep_off.intersects(Point(x, z).buffer(2.3)):
                continue
            vehicle(B, "car", np.array([x, z]) + rng.normal(0, 0.08, 2), np.array([0.0, 1.0 if rng.random() < 0.5 else -1.0]),
                    ground, CAR_COLORS[rng.integers(len(CAR_COLORS))])
            n_cars += 1

    # 自動の金網・壁・道路・縁石を隠す範囲：＋の側は描いた所の少し先まで、−の側は壁の少し先まで（描かない所はコースの縁まで）
    ring_out = np.maximum(walk1, walk0) + 0.3
    in_pt = np.zeros(len(st), bool)
    for lo, hi in ((BELT_WALL[0], DIRT_IN[1]), RUNOFF):
        in_pt |= (st >= lo) & (st <= hi)
    ring_in = np.where(in_pt, -(np.where(st <= DIRT_IN[1], wall + 1.0, run_w + 1.0)), -(half + 1.0))
    # 2点手前から（D 席の前のモデルの範囲は点 FROM-1 まで。境目に自動の金網が残らないように重ねる）
    rs = Strip(pts, [FROM - 2, FROM - 1] + idx)
    pad = lambda a: np.r_[a[0], a[0], a]
    band_poly = Polygon([*rs.at(pad(ring_out)), *rs.at(pad(ring_in))[::-1]]).buffer(0)
    band_poly = unary_union([band_poly, link_poly.buffer(1.0), gore.buffer(0.5)])   # ショートコースの道も
    area = max(getattr(band_poly, "geoms", [band_poly]), key=lambda p: p.area)
    ring = list(Polygon(area.exterior).simplify(0.5).exterior.coords)[:-1]

    glb = Glb()
    mats = {k: glb.material(k, srgb_to_linear(c), metallic=m, roughness=r) for k, (c, m, r) in COLORS.items()}
    side_img, top_img = tyre_images()
    mats["tyre_side"] = glb.material("tyre_side", image=side_img, roughness=0.9, unlit=False)
    mats["tyre_top"] = glb.material("tyre_top", image=top_img, roughness=0.9, unlit=False)
    board_jpg = board_atlas()
    mats["boards"] = glb.material("boards", image=board_jpg, roughness=0.6, unlit=False)
    mats["helipad"] = glb.material("helipad", image=pad_jpg, roughness=0.95, unlit=False)
    for k, (_, jpg, _, _) in enumerate(lots):
        mats[f"lot{k}"] = glb.material(f"lot{k}", image=jpg, roughness=0.95, unlit=False)
    mats["mesh"] = glb.material("mesh", image=green_link_png(), mime="image/png", alpha="BLEND", double=True,
                                metallic=0.2, roughness=0.6, unlit=False)
    counts = {}
    for name, b_, extras in ((MODEL_ID, B, None), ("fence-mesh", Bmesh, {"noAO": True})):
        for k, v in b_.triangle_count().items():
            counts[k] = counts.get(k, 0) + v
        b_.rename(mats)
        b_.to_glb(glb, name, extras)
    info = {"barrier": (float(barrier.min()), float(barrier.max())), "wall": (float(wall.min()), float(wall.max())),
            "kerbs": kerbs, "cars": n_cars, "slots": [n for *_, n in lots], "lots": [round(l.area) for l, *_ in lots],
            "walk": int(has_walk.sum()),
            "debug": {"ring": ring, "barrier": strip.at(barrier).tolist(), "wall": strip.at(-wall).tolist(),
                      "road1": strip.at(road1).tolist(), "walk": strip.at(walk1).tolist(),
                      "slots": [list(map(float, c)) for c, _ in all_slots], "lots": [list(l.exterior.coords) for l, *_ in lots]}}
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
    print(f"タイヤ・ガードレール {info['barrier'][0]:.1f}〜{info['barrier'][1]:.1f}m  内側の壁 {info['wall'][0]:.1f}〜{info['wall'][1]:.1f}m  "
          f"通路 {info['walk']}区間  縁石 {info['kerbs']}  駐車場 {info['lots']}m²（区画 {info['slots']}・車 {info['cars']}台）  "
          f"{out}  {out.stat().st_size // 1024}KB")
    return info


if __name__ == "__main__":
    main()
