"""㉒ G 席の前（130R の手前・立体交差）：西ストレートの終わり（G 席の南の翼の前）と、その下をくぐるコース（G 席の西の翼の前）の
芝生・舗装のランオフ・緑に塗った帯・縁石・看板の壁・金網と、立体交差の橋（欄干・金網・横の看板・下の壁）。.glb に書き出す。

  python model_g_stand_front.py   # → web/assets/models/g-stand-front.glb、models.json に登録

G 席からの写真・航空写真から（横の距離は中心線から。どちらの道も ＋の側＝G 席の側にそろえる）。
幅は「中心線に沿ってまっすぐに伸ばした航空写真」の明るさの境目（白い壁・緑の帯・影）で測った：
  上の道（点 1160〜1246。点 1167〜1177 が橋）
    ＋の側（南の翼）… コースの縁から芝生、ガードレールと緑の支柱・横のワイヤーの金網（写真。スタンドが近い所は
             下の段の最前列から FRONT_GAP の所）、芝生
    −の側 … コースの縁に緑に塗った帯（点 1207 から先は赤白の縁石も）、広い舗装のランオフ（コース寄りは濃い色、
             その先は薄い色）、黄色い看板を貼った壁、その裏に金網と照明の柱（写真）
  下の道（点 568〜626。点 571〜587 が橋の下）
    ＋の側（西の翼）… 芝生、ガードレールと金網、芝生、通路
    −の側 … 芝生、看板の壁（青、北の方は黒）、白いポストの小屋。その先の斜面に航空写真の濃淡を薄く貼り、池（水面・葦・取水塔）
  橋 … 外の面に青い大きな看板（写真）、下の道の両わきに橋の下だけの橋台の壁。
       欄干と高い金網は西の盛り土の上まで両側に伸ばす。南の欄干の内側にえんじ色の看板
  南の翼の席のまわり（south_wing。stands.json のエリアの位置から）
    上の段 … 最前列の腰壁の上の灰色の管の手すりと外の灰色の幕、最後列の後ろの緑の通路と白い壁（上に手すり）
    下の段 … 最前列の前のコンクリートの縁、最後列の後ろのコンクリートの通路
  G 席の左端（西の翼の南の端）… 西の翼の前の通路から土手の上へ上る階段と、両わきの柱と白いロープ（bank_stair。写真）
G 席の座席の色（青いベンチ・コンクリートの床。南の翼の上の段・下の段はエリアごと）は js/scene/standStyle.js。
この範囲の自動の金網・OSM の壁・道路・縁石は models.json の replacesFence・replacesKerbs で隠す。看板の名前はすべて架空。
"""
import io
import json

import numpy as np
import shapely
from PIL import Image, ImageDraw
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

import config as C
import signs
from blender_ref import Ground
from glb import Builder, Glb, srgb_to_linear
from model_a_stand_front import bar, frames, guardrail
from model_d_stand_front import check_no_fold, kerb_runs
from model_e_stand_front import FENCE_H, board_wall, cable_fence, jpeg, plain_wall
from model_stand_front import LIFT, Strip
from model_turn1 import Ortho, drape_textured, drape_tris, edge_stripes, layered, profile, speaker_pole, stand_front

MODEL_ID = "g-stand-front"
NAME = "G席の前（130R の手前の舗装のランオフ・看板の壁・金網と、立体交差の橋）"
NEAR = 900
STANDS = ("G",)
KERB_W = 1.5
WALK = 3.0                  # スタンドの最前列の前の通路の幅
BANK_MAX = 15.0             # 金網の先、これより近くにスタンドがあればスタンドまで芝生と通路
BANK_FREE = 6.0
FAR_GRASS = 3.0             # 看板の壁の裏の芝生の幅（その先に金網）

# ── 上の道（西ストレートの終わり） ──
UP = (1160, 1246)
BRIDGE = (1163, 1181)       # 橋の欄干・金網・看板を付ける範囲（点 1167〜1177 が持ち上がった所）
UP_DRAW = 1178              # 地面の帯・壁はここから（手前は橋の上）
# ＋の側：ガードレールと金網の線（点の番号 → 横の距離 m。航空写真の影の線）
UP_FENCE = [(1178, 11.0), (1185, 15.5), (1190, 18.5), (1195, 20.5), (1200, 21.5), (1206, 22.5), (1210, 22.5),
            (1215, 20.5), (1220, 17.5), (1225, 15.5), (1230, 14.0), (1235, 13.0), (1246, 12.0)]
# −の側：緑の帯・濃い舗装の終わり・看板の壁（航空写真の白い帯。点 1200〜1205 で折れて外へ張り出す）
UP_PAINT = (1184, 1246)
PAINT_TO = 9.2
UP_KERB = (1207, 1246)      # −の側の赤白の縁石（写真）
UP_DARK = [(1178, 8.0), (1184, 10.0), (1190, 17.0), (1195, 22.0), (1200, 25.0), (1205, 23.5), (1210, 21.0),
           (1215, 19.0), (1220, 17.0), (1230, 16.0), (1240, 17.0), (1246, 19.0)]
UP_BARRIER = [(1178, 8.6), (1181, 10.0), (1184, 14.0), (1187, 20.0), (1190, 27.0), (1193, 34.0), (1196, 41.0),
              (1199, 47.0), (1202, 50.0), (1205, 49.0), (1208, 45.0), (1212, 40.0), (1216, 36.0), (1220, 33.0),
              (1225, 30.5), (1230, 28.5), (1235, 27.0), (1240, 25.5), (1246, 24.0)]
UP_LIGHTS = (1196, 1214, 1230, 1244)   # 看板の壁の裏の照明の柱（点の番号）
UP_SPEAKERS = (1200, 1226)

# ── G 席の南の翼（A 系のブロック）の席のまわり（写真） ──
#   上の段（U〜Y・AA〜AI）… 最前列の腰壁の上に灰色の管の手すり（外に灰色の幕）、最後列の後ろに緑に塗った通路と白い壁（上に手すり）
#   下の段（AJ〜AW）… 最前列の前に最前列と同じ高さのコンクリートの縁（腰壁は無し：standStyle.js の parapet: 0）、
#                    その前の芝生の先に高い金網（網・横のワイヤー）とガードレール、
#                    最後列の後ろに上の段の前までのコンクリートの通路
UPPER_TIER = r"^G-(?:[U-Y]|A[A-I])$"
LOWER_TIER = r"^G-A[J-W]$"
FRONT_GAP = 3.9             # 下の段の最前列の前から高い金網まで
APRON = 1.4                 # 下の段の最前列の前のコンクリートの縁の幅
TIER_RAIL = 1.1             # 上の段の手すりの高さ（最前列の段の上から）
BACK_WALK = (2.2, 2.4)      # 上の段の後ろの通路の幅・その奥の壁の高さ（通路から）

# ── G 席の左端（西の翼の南の端・橋が見える所）：土手を下りる階段（写真） ──
#   西の翼の前の通路から、土手の上までまっすぐ上る。段は地面に沿わせる（蹴上げ一定・踏み面は地面の傾きで決まる）。
#   両わきに短い柱と白いロープ。下は西の翼の前の通路（下の道に沿って横に伸びる）につながる
STAIR_AT = ("G-J", 5.0)     # エリア・その南の端（a0）から外（南）へ、階段の中心までの距離
STAIR_V = (-0.2, 18.0)      # 階段の下の端・上の端（エリアの前からの距離。下の端＝通路の奥の縁、上の端＝土手の上）
STAIR_W = 1.8               # 階段の幅
STAIR_RISE = 0.18           # 蹴上げ
ROPE = (3.0, 0.85, 0.15)    # ロープの柱の間隔・高さ・たるみ

# ── 下の道（橋の下をくぐって北へ） ──
LOW = (568, 626)
UNDER = (571, 587)          # 橋の下（両わきに橋台の壁）
LOW_DRAW = 584              # 地面の帯・壁・金網はここから
LOW_FENCE = [(584, 14.0), (586, 12.5), (590, 10.5), (595, 9.0), (600, 8.2), (605, 7.7), (612, 7.4), (620, 7.1), (626, 7.0)]
LOW_BOARDS = [(584, 10.5), (586, 10.0), (590, 9.6), (595, 9.0), (600, 8.5), (605, 7.8), (610, 7.4), (626, 7.1)]
LOW_SPEAKERS = (598, 616)
LOW_BLUE = (584, 610)       # 向こう側の看板：橋から点 610 までは青、その先は黒（写真）
LOW_HUT = (592, 3.4)        # 向こう側の白いポストの小屋（点の番号・看板の壁からの距離）

# ── 上の道の橋の前後：欄干と高い金網を奥（西）の盛り土の上まで伸ばす（写真） ──
EXT = (1100, 1182)
SOUTH_BOARDS = 1150         # 南の欄干は、ここから橋の東の端まで内側にえんじ色の看板（写真）
EXT_FENCE_H = 4.0

# ── 向こう側（下の道の西）：池と起伏のある斜面 ──
# 池：航空写真の青緑の所（この範囲から探す）。水面は池の縁の地面の高さ（下から 25%）。中に取水塔（写真）
POND_BOX = (-290.0, -175.0, -210.0, -100.0)
INTAKE = (-247.5, -130.0)
# 斜面：この範囲（下の道・上の道の近くは除く）に航空写真を薄く色を合わせて貼る（小道・階段・草の濃淡。縁はぼかす）
SLOPE_BOX = (-335.0, -224.0, -200.0, -100.0)
SLOPE_FEATHER = 10.0

COLORS = {
    "grass": ("#7d9850", 0.0, 1.0),
    "walk": ("#a9aba6", 0.0, 0.95),
    "asphalt": ("#55595c", 0.0, 0.95),       # コース寄りの濃い舗装
    "runoff": ("#8e8b83", 0.0, 0.95),        # その先の薄い舗装（写真：少し茶色がかった灰色）
    "paint": ("#22a07a", 0.0, 0.8),          # コースの縁の緑に塗った帯
    "concrete": ("#bfc2bd", 0.0, 0.95),
    "wall": ("#e1e3df", 0.0, 0.9),
    "guard": ("#c9cccb", 0.3, 0.45),         # ガードレール（写真：灰色）
    "fence": ("#2f6a4b", 0.2, 0.55),
    "frame": ("#5c6166", 0.4, 0.5),
    "board_back": ("#d5d8d6", 0.0, 0.85),
    "orange": ("#e8742a", 0.0, 0.7),
    "kerb_red": ("#c8102e", 0.0, 0.7),
    "kerb_white": ("#f2f2ef", 0.0, 0.7),
    "leg": ("#9da3a6", 0.3, 0.5),
    "pole": ("#b3b5b1", 0.0, 0.9),
    "lamp": ("#e9eee8", 0.1, 0.3),
    "abut": ("#7d807c", 0.0, 0.95),          # 橋台の壁（橋の下の影の中）
    "water": ("#6a7368", 0.1, 0.12),         # 濁った池（写真）
    "mud": ("#7a6b55", 0.0, 1.0),
    "reed": ("#b59c6a", 0.0, 1.0),           # 枯れた葦（写真）
    "reed_green": ("#5f7f45", 0.0, 1.0),
    "hut": ("#eef0ee", 0.0, 0.8),
    "glass": ("#1d252c", 0.1, 0.2),
    "step": ("#b9b5ab", 0.0, 0.95),          # 土手の階段のコンクリート
    "rope": ("#efefea", 0.0, 0.8),           # 階段のわきの白いロープ
    "rail": ("#a9adaf", 0.5, 0.4),           # 灰色の管の手すり
    "tarp": ("#b3b6b4", 0.0, 0.9),           # 手すりにかけた灰色の幕（写真）
    "floor_green": ("#3f9c7e", 0.0, 0.85),   # 上の段の床・通路の緑（standStyle.js と同じ）
    "white_wall": ("#e6e4de", 0.0, 0.85),    # 上の段の後ろの白い壁
}
FLAT = ("grass", "walk", "asphalt", "runoff", "paint")
SEAT_SPEC = {"rowDepth": 0.8, "seatPitch": 0.5}

# 看板のアトラス（384×96。名前はすべて作りもの）
ATLAS = [("LUMATIQ", "#f2c300", "#c8102e"),      # 0 黄色地に赤（ランオフの先の壁）
         ("TOVANI", "#15181c", "#f2c300"),       # 1 黒地に黄色
         ("KAMORI", "#1f62c4", "#ffffff"),       # 2 青地に白（橋の横の大きな看板・下の道の壁）
         ("NEXARU", "#1b2a4a", "#ffffff"),       # 3 紺地に白（下の道の壁）
         ("ORVEX", "#5a1a36", "#ffffff"),        # 4 えんじ地に白
         ("TAKAMIZU", "#f2c300", "#15181c"),     # 5 黄色地に黒
         ("VELTRA", "#15181c", "#e10600")]       # 6 黒地に赤（下の道の壁の北の方）
BOARD_PX = (384, 96)
FAR_CELLS = [0, 0, 0, 0, 1, 0, 0, 0, 0, 5]
LOW_CELLS = ([2], [6, 6, 6, 3])    # 青の所・黒の所
SOUTH_CELLS = [4]
BANNER_CELL, BANNER_LEN = 2, 7.5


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


class DeckGround:
    """橋の上の「地面」：一番近い上の道の点の路面の高さ（欄干・金網を橋の上に立てるため）"""

    def __init__(self, p, y):
        self.p, self.y = np.asarray(p), np.asarray(y)

    def surface(self, x, z):
        k = int(np.argmin(np.hypot(self.p[:, 0] - x, self.p[:, 1] - z)))
        return float(self.y[k]) + 0.08


def oriented(points, back):
    """線の向きを、横の向き（線の進む向きの左。frames・board_wall の「裏」）が back を向くようにそろえる"""
    q = np.asarray(points, dtype=np.float64)
    m = len(q) // 2
    t = q[min(m + 1, len(q) - 1)] - q[max(m - 1, 0)]
    s = np.array([t[1], -t[0]])
    return LineString(q if s @ np.asarray(back) > 0 else q[::-1])


def flood_light(B, c, ground, height=16.0):
    """照明の柱：細い柱の上に、横に長い灯具（写真の、看板の壁の裏の柱）"""
    g = float(ground.surface(*c))
    B.box("pole", [c[0], g + height / 2, c[1]], (0.35, height, 0.35), (1.0, 0.0), "nobottom")
    B.box("frame", [c[0], g + height + 0.3, c[1]], (2.4, 0.6, 0.5), (1.0, 0.0))
    B.box("lamp", [c[0], g + height + 0.3, c[1] + 0.27], (2.2, 0.45, 0.04), (1.0, 0.0))


def banner(B, line, deck, y0, y1, out_off):
    """橋の外の面の大きな看板（BANNER_LEN m ごとに1枚）。line は横の向きが橋の内側を向く"""
    L = line.length
    n = max(1, int(L // BANNER_LEN))
    pad = (L - n * BANNER_LEN) / 2
    for c in range(n):
        d0, d1 = pad + c * BANNER_LEN, pad + (c + 1) * BANNER_LEN
        pa, pb = [np.array(line.interpolate(d).coords[0]) for d in (d0, d1)]
        t = (pb - pa) / np.linalg.norm(pb - pa)
        s = np.array([t[1], -t[0]])                    # 内側
        a, b = pa - s * out_off, pb - s * out_off
        ga, gb = deck.surface(*pa), deck.surface(*pb)
        B.box("frame", [(a[0] + b[0]) / 2 + s[0] * 0.1, (ga + gb) / 2 + (y0 + y1) / 2, (a[1] + b[1]) / 2 + s[1] * 0.1],
              (BANNER_LEN, y1 - y0 + 0.1, 0.16), t)
        B.textured_quad("boards", [a[0], ga + y0, a[1]], [b[0], gb + y0, b[1]], [b[0], gb + y1, b[1]], [a[0], ga + y1, a[1]],
                        board_uv(BANNER_CELL), [-s[0], 0, -s[1]])


def underpass_walls(B, lstrip, lhalf, j0, j1, upper_line, upper_half, deck, ground):
    """下の道の両わきの橋台の壁：橋の下だけ、地面から橋の裏まで"""
    for sgn in (1, -1):
        line = LineString(lstrip.at(sgn * (lhalf + 1.0))[j0:j1 + 1])
        L = line.length
        k = max(1, int(np.ceil(L)))
        for c in range(k):
            pa, pb = [np.array(line.interpolate(L * f).coords[0]) for f in (c / k, (c + 1) / k)]
            m = (pa + pb) / 2
            dist = upper_line.distance(Point(*m))
            bottom = deck.surface(*m) - 1.2
            if dist > upper_half + 0.3:
                continue
            ga, gb = float(ground.surface(*pa)), float(ground.surface(*pb))
            if bottom - max(ga, gb) < 0.6:
                continue
            bar(B, "abut", pa, pb, ga, gb, -0.5, bottom - (ga + gb) / 2, 0.8)


def tall_fence(B, line, ground, height=EXT_FENCE_H, every=4.0):
    """高い金網（支柱と横のワイヤー。斜めの支えなし：道の上・橋の上に立てるので）"""
    fr = frames(line, every, ground)
    for p, s, g in fr:
        B.box("fence", [p[0], g + height / 2, p[1]], (0.14, height, 0.14), (s[1], -s[0]), "nobottom")
    for (pa, sa, ga), (pb, sb, gb) in zip(fr, fr[1:]):
        for y in np.arange(1.2, height, 0.42):
            bar(B, "fence", pa, pb, ga, gb, y - 0.012, y + 0.012, 0.025, closed=False)
        bar(B, "fence", pa, pb, ga, gb, height - 0.08, height, 0.08, closed=False)


def post_hut(B, c, u, toward, ground):
    """白いポストの小屋：箱・コース側の窓・平らな屋根（写真）"""
    u = np.asarray(u) / np.linalg.norm(u)
    f = np.asarray(toward) - c
    f = f / np.linalg.norm(f)
    g = float(ground.surface(*c))
    B.box("hut", [c[0], g + 1.25, c[1]], (2.6, 2.5, 2.2), u, "nobottom")
    q = c + f * 1.11
    B.box("glass", [q[0], g + 1.6, q[1]], (2.0, 0.8, 0.04), u, "nobottom")
    B.box("frame", [c[0], g + 2.58, c[1]], (2.9, 0.16, 2.5), u)


def pond(B, ortho, ground):
    """池：航空写真の青緑の所を水面に。縁の地面が水面より低い所は泥の縁、まわりに葦、中に取水塔"""
    from scipy import ndimage
    x0, z0, x1, z1 = POND_BOX
    xs, zs, img = ortho.grid(x0, z0, x1, z1, 0.5)
    r, g, b = img[..., 0], img[..., 1], img[..., 2]
    m = img.mean(-1)
    w = (g - r > 7) & (np.abs(b - g) < 12) & (m > 72) & (m < 125)
    w = ndimage.binary_closing(ndimage.binary_opening(w, iterations=2), iterations=3)
    lab, n = ndimage.label(w)
    k = int(np.argmax(ndimage.sum(np.ones_like(lab), lab, range(1, n + 1)))) + 1
    py, px = np.nonzero(lab == k)
    poly = unary_union([box(xs[x], zs[y], xs[x] + 0.5, zs[y] + 0.5) for y, x in zip(py, px)]).buffer(1).buffer(-1).simplify(1.0)
    ring = np.array(poly.exterior.coords)
    level = float(np.percentile(ground.surface(ring[:, 0], ring[:, 1]), 25))
    # 水面：平ら。地面がすっかり水面より高い三角形は置かない（岸の地面が水面を隠す）
    for t in drape_tris(poly, ground, 0.0):
        if min(y for _, y, _ in t) > level + 0.15:
            continue
        B.add("water", [[[x, level + 0.05, z] for x, _, z in t]], [0, 1, 0])
    # 縁：水面より低い地面との間を泥の壁でふさぐ
    edge = LineString(ring)
    L = edge.length
    k = int(np.ceil(L))
    rng = np.random.default_rng(5)
    for c in range(k):
        pa, pb = [np.array(edge.interpolate(L * f).coords[0]) for f in (c / k, (c + 1) / k)]
        ga, gb = float(ground.surface(*pa)), float(ground.surface(*pb))
        if level - min(ga, gb) > 0.05:
            bar(B, "mud", pa, pb, ga, gb, -0.3, level + 0.1 - (ga + gb) / 2, 0.3)
    # 葦：縁の内側に2列。高さはなめらかに変える。コース側（東）は緑の草、ほかは枯れた葦（写真）
    cen = np.array(poly.centroid.coords[0])
    for inset, phase in ((0.7, 0.0), (1.7, 2.1)):
        reeds = LineString(np.array(poly.buffer(-inset).exterior.coords))
        L = reeds.length
        k = int(L // 1.4)
        for c in range(k):
            pa, pb = [np.array(reeds.interpolate(L * f).coords[0]) for f in (c / k, (c + 1) / k)]
            d = L * c / k
            m = (pa + pb) / 2 - cen
            east = m[0] / max(np.linalg.norm(m), 1e-6) > 0.35
            h = (0.9 if east else 1.5) + 0.45 * np.sin(d / 6.0 + phase) + 0.25 * np.sin(d / 2.1) + rng.random() * 0.15
            bar(B, "reed_green" if east else "reed", pa, pb, level, level, -0.2, h, 0.7)
    # 取水塔（四角いコンクリートの柱）
    B.box("concrete", [INTAKE[0], level + 1.4, INTAKE[1]], (2.4, 3.8, 2.4), (1.0, 0.0), "nobottom")
    B.box("frame", [INTAKE[0], level + 3.35, INTAKE[1]], (2.7, 0.15, 2.7), (1.0, 0.0))
    return poly, level


def slope_overlay(ortho, poly):
    """斜面に貼る絵：航空写真を、写真の枯れ草の色へ少し寄せて明るく。縁は SLOPE_FEATHER m かけて透明に（PNG）"""
    x0, z0, x1, z1 = [float(np.floor(v)) for v in poly.bounds]
    x1, z1 = x1 + 1, z1 + 1
    xs, zs, img = ortho.grid(x0, z0, x1, z1, 0.5)
    # 明るさの濃淡（小道・草・裸地）だけを残し、色は枯れ草とまわりの地面の間の色に。木の影は浅く
    lum = img.mean(-1)
    ratio = np.clip(lum / np.median(lum), 0.82, 1.35)[..., None]
    base = np.array([176.0, 170.0, 132.0])
    pic = base * ratio * 0.72 + img * 0.28 + 10
    X, Z = np.meshgrid(xs + 0.25, zs + 0.25)
    d = shapely.distance(poly.boundary, shapely.points(X.ravel(), Z.ravel())).reshape(X.shape)
    inside = shapely.contains_xy(poly, X, Z)
    alpha = np.where(inside, np.clip(d / SLOPE_FEATHER, 0, 1), 0) * 225
    rgba = np.dstack([pic.clip(0, 255), alpha]).astype(np.uint8)
    im = Image.fromarray(rgba, "RGBA").resize((rgba.shape[1] * 2, rgba.shape[0] * 2), Image.BILINEAR)
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue(), (x0, z0, x1, z1)


def net_png():
    """高い金網の網（細かい菱形。濃い緑で少し透ける）"""
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for k in range(0, 64, 16):
        for a, b in (((k, 0), (k + 64, 64)), ((k - 64, 0), (k, 64)), ((k + 64, 0), (k, 64)), ((k, 0), (k - 64, 64))):
            d.line([a, b], fill=(34, 62, 46, 120), width=1)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def net_panels(Bmesh, line, ground, height, every=4.0):
    """高い金網の網の面（支柱の間に1枚ずつ。網目 1m）"""
    fr = frames(line, every, ground)
    walked = 0.0
    for (pa, sa, ga), (pb, sb, gb) in zip(fr, fr[1:]):
        d = float(np.linalg.norm(pb - pa))
        Bmesh.textured_quad("net", [pa[0], ga + 0.1, pa[1]], [pb[0], gb + 0.1, pb[1]], [pb[0], gb + height, pb[1]],
                            [pa[0], ga + height, pa[1]], (walked, 0.0, walked + d, height - 0.1), [-sa[0], 0, -sa[1]])
        walked += d


class Sec:
    """スタンドのエリアの枠組み：u＝列の向き、v＝後ろ（上の列）への向き。a0〜a1＝席の並ぶ範囲（u の方向）"""

    def __init__(self, s):
        self.s, self.id = s, s["id"]
        self.o = np.array(s["origin"])[[0, 2]]
        self.u, self.v = np.array(s["u"]), np.array(s["v"])
        self.a0 = min(s["rowStart"]) - 0.2
        self.a1 = max(a + n * SEAT_SPEC["seatPitch"] for a, n in zip(s["rowStart"], s["rowSeats"])) + 0.2
        self.depth = s["rows"] * SEAT_SPEC["rowDepth"]
        self.top0 = min(s["rowTops"][0])
        self.top_last = max(s["rowTops"][-1])

    def at(self, a, b):
        return self.o + self.u * a + self.v * b


def wing_line(secs, b):
    """いくつかのエリアの、v＝b の線をつないだ線（エリアを列の向きにならべる）"""
    u = secs[0].u
    pts = []
    for sc in sorted(secs, key=lambda sc: float(sc.at((sc.a0 + sc.a1) / 2, 0) @ u)):
        ends = sorted([sc.at(sc.a0, b), sc.at(sc.a1, b)], key=lambda q: float(q @ u))
        pts += ends
    return np.array(pts)


def pipe_rail(B, line, ys, height, every=1.6):
    """灰色の管の手すり：柱と上・中の横の管。ys＝線の点ごとの足もとの高さ（関数）"""
    L = line.length
    k = max(1, int(round(L / every)))
    pts = [np.array(line.interpolate(L * c / k).coords[0]) for c in range(k + 1)]
    for a, b in zip(pts, pts[1:]):
        ya, yb = ys(a), ys(b)
        B.box("rail", [a[0], ya + height / 2, a[1]], (0.06, height, 0.06), (1.0, 0.0), "nobottom")
        for h in (height * 0.5, height):
            bar(B, "rail", a, b, ya, yb, h - 0.03, h + 0.03, 0.06, closed=False)
    B.box("rail", [pts[-1][0], ys(pts[-1]) + height / 2, pts[-1][1]], (0.06, height, 0.06), (1.0, 0.0), "nobottom")


def south_wing(B, Bmesh, ground):
    """南の翼の席のまわり：上の段の手すり・幕・後ろの通路と壁、下の段の前の縁・後ろの通路"""
    import re
    stands = json.loads((C.OUT / "stands.json").read_text(encoding="utf-8"))
    secs = [Sec(s) for st in stands if st["id"] in STANDS for s in st["sections"]]
    upper = [sc for sc in secs if re.match(UPPER_TIER, sc.id)]
    lower = [sc for sc in secs if re.match(LOWER_TIER, sc.id)]
    upper_fp = unary_union([Polygon(sc.s["footprint"]).buffer(0) for sc in upper])
    for sc in upper:
        L = sc.a1 - sc.a0
        mid = (sc.a0 + sc.a1) / 2
        # 最前列の腰壁（stands.js：段の上 0.6m、厚さ 0.3m）の上の手すりと、外の灰色の幕
        y0 = sc.top0 + 0.6
        rail = LineString([sc.at(sc.a0, -0.15), sc.at(sc.a1, -0.15)])
        pipe_rail(B, rail, lambda q: y0, TIER_RAIL - 0.6)
        a, b = sc.at(sc.a0, -0.33), sc.at(sc.a1, -0.33)
        B.textured_quad("tarp", [a[0], y0 - 1.5, a[1]], [b[0], y0 - 1.5, b[1]], [b[0], y0 + TIER_RAIL - 0.65, b[1]],
                        [a[0], y0 + TIER_RAIL - 0.65, a[1]], (0, 0, 1, 1), [-sc.v[0], 0, -sc.v[1]])
        # 最後列の後ろ：緑の通路（最後列の段の高さ）と白い壁、壁の上の手すり
        w, wall_h = BACK_WALK
        c = sc.at(mid, sc.depth + w / 2)
        gs = [float(ground.surface(*sc.at(x, sc.depth + y))) for x in np.linspace(sc.a0, sc.a1, 5) for y in (0, w / 2, w)]
        g, top = min(gs), max(sc.top_last, max(gs)) + 0.05
        B.box("floor_green", [c[0], (top + g - 0.4) / 2, c[1]], (L + 0.3, top - g + 0.4, w), sc.u, "nobottom")
        c = sc.at(mid, sc.depth + w + 0.15)
        B.box("white_wall", [c[0], (top + wall_h + g - 0.5) / 2, c[1]], (L + 0.3, top + wall_h - g + 0.5, 0.3), sc.u, "nobottom")
        pipe_rail(B, LineString([sc.at(sc.a0, sc.depth + w + 0.15), sc.at(sc.a1, sc.depth + w + 0.15)]), lambda q: top + wall_h, 1.0)
    for sc in lower:
        L = sc.a1 - sc.a0
        mid = (sc.a0 + sc.a1) / 2
        # 最後列の後ろ：上の段の前までのコンクリートの通路
        gap = upper_fp.distance(Point(*sc.at(mid, sc.depth)))
        w = max(1.5, min(gap - 0.9, 2.6))
        c = sc.at(mid, sc.depth + w / 2)
        top = max(sc.top_last, float(ground.surface(*sc.at(mid, sc.depth + w * 0.5)))) + 0.05
        g = min(float(ground.surface(*sc.at(x, sc.depth + y))) for x in (sc.a0, sc.a1) for y in (0, w))
        B.box("walk_slab", [c[0], (top + g - 0.4) / 2, c[1]], (L + 0.02, top - g + 0.4, w), sc.u, "nobottom")
    # 下の段の最前列の前：最前列の段と同じ高さのコンクリートの縁（金網は前の高い金網だけ）
    for sc in lower:
        L = sc.a1 - sc.a0
        c = sc.at((sc.a0 + sc.a1) / 2, -(APRON + 0.3) / 2)
        g = min(float(ground.surface(*sc.at(x, -APRON))) for x in (sc.a0, sc.a1))
        B.box("walk_slab", [c[0], (sc.top0 + g - 0.4) / 2, c[1]], (L + 0.3, sc.top0 - g + 0.4, APRON - 0.3), sc.u, "nobottom")

    return upper, lower


def bank_stair(B, ground):
    """G 席の左端の土手の階段（写真）：西の翼の前の通路から土手の上へ。両わきに柱と白いロープ"""
    stands = json.loads((C.OUT / "stands.json").read_text(encoding="utf-8"))
    sid, off = STAIR_AT
    sc = next(Sec(s) for st in stands if st["id"] in STANDS for s in st["sections"] if s["id"] == sid)
    a = sc.a0 - off
    v0, v1 = STAIR_V
    vs = np.linspace(v0, v1, int((v1 - v0) / 0.05) + 1)
    # 階段の幅の中でいちばん高い地面（段が地面に埋もれない）。上りだけにならす
    gs = np.array([max(float(ground.surface(*sc.at(a + d, v))) for d in (-STAIR_W / 2, 0.0, STAIR_W / 2)) for v in vs])
    gs = np.maximum.accumulate(gs) + 0.08
    # 段 k の上面 y：その前の縁は1つ前の段の後ろの縁、後ろの縁は地面が y に届く所（地面の傾きで踏み面の奥行きが決まる）
    y, front, n = gs[0], v0, 0
    while front < v1 - 0.05:
        k = int(np.searchsorted(gs, y + 0.005))
        back = v1 if k >= len(vs) else max(float(vs[k]), front + 0.25)
        g_lo = float(min(ground.surface(*sc.at(a + d, front)) for d in (-STAIR_W / 2, STAIR_W / 2)))
        c = sc.at(a, (front + back) / 2)
        B.box("step", [c[0], (y + g_lo - 0.3) / 2, c[1]], (STAIR_W, y - g_lo + 0.3, back - front), sc.u, "nobottom")
        front, y, n = back, y + STAIR_RISE, n + 1
    # 上の端の踊り場
    c = sc.at(a, v1 + 0.75)
    g_lo = float(ground.surface(*c))
    top = y - STAIR_RISE
    B.box("step", [c[0], (top + g_lo - 0.3) / 2, c[1]], (STAIR_W, top - g_lo + 0.3, 1.5), sc.u, "nobottom")
    # 両わきの柱と、たるんだ白いロープ
    every, h, sag = ROPE
    m = max(1, int(round((v1 - v0) / every)))
    for side in (-1, 1):
        d = side * (STAIR_W / 2 + 0.3)
        ps = [sc.at(a + d, v0 + (v1 - v0) * c / m) for c in range(m + 1)]
        gp = [float(ground.surface(*q)) for q in ps]
        for q, g in zip(ps, gp):
            B.box("pole", [q[0], g + h / 2, q[1]], (0.05, h, 0.05), sc.u, "nobottom")
        for (qa, ga), (qb, gb) in zip(zip(ps, gp), zip(ps[1:], gp[1:])):
            qm, gm = (qa + qb) / 2, (ga + gb) / 2 - sag
            bar(B, "rope", qa, qm, ga, gm, h - 0.06, h - 0.03, 0.03, closed=False)
            bar(B, "rope", qm, qb, gm, gb, h - 0.06, h - 0.03, 0.03, closed=False)
    return n


def side_bands(strip, half, st, fence, ids):
    """＋の側（スタンドの側）の芝生・通路の境目：金網の先にスタンドが近ければ通路、遠ければ BANK_FREE の芝生"""
    front = stand_front(strip, ids)
    near = np.isfinite(front) & (front - WALK - fence <= BANK_MAX)
    walk0 = np.where(near, front - WALK, fence + BANK_FREE)
    walk1 = np.where(near, front - 0.05, walk0)
    return walk0, walk1, near[:-1] & near[1:]


def build():
    scene = json.loads((C.OUT / "scene.json").read_text(encoding="utf-8"))
    pts, widths = scene["track"]["points"], scene["track"]["widths"]
    ground = Ground()
    B, Bmesh = Builder(up=FLAT), Builder()
    rings, info = [], {}

    # ══ 上の道（＋の側＝G 席の南の翼。Strip の向きのまま） ══
    idx = list(range(UP[0], UP[1] + 1))
    S = Strip(pts, idx)
    half = np.array([widths[i] / 2 for i in idx])
    st = np.array(idx)
    seg = lambda lo, hi: (st[:-1] >= lo) & (st[:-1] < hi)
    jj = lambda s: int(np.searchsorted(st, s))
    drawn = seg(UP_DRAW, UP[1])
    on_kerb = {1: np.zeros(len(st), bool), -1: np.zeros(len(st), bool)}
    kerbs = kerb_runs(scene, UP_DRAW, UP[1]) + [(-1, *UP_KERB)]
    for side, a, b in kerbs:
        on_kerb[side][(st >= a) & (st <= b)] = True
        edge_stripes(B, S, half, jj(a), jj(b), side, KERB_W, ("kerb_red", "kerb_white"), True, ground)
    start = {s: half + np.where(on_kerb[s], KERB_W - 0.1, 0.0) for s in (1, -1)}
    # ＋の側
    fence0 = profile(UP_FENCE, st)
    walk0, walk1, has_walk = side_bands(S, half, st, fence0, STANDS)
    # スタンドが近い所は、高い金網とガードレールを下の段の最前列のすぐ前に（写真）。前は芝生の斜面
    near_pt = walk1 > walk0 + 0.1
    fence = np.where(near_pt, walk1 + 0.05 - FRONT_GAP, fence0)
    grass = np.where(drawn, "grass", None)
    layered(B, S, ground, [
        (start[1], fence, grass),
        (fence, np.where(near_pt, walk1, walk0), grass),
    ])
    j_d = jj(UP_DRAW)
    guardrail(B, LineString(S.at(fence - 0.3)[j_d:]), ground)
    fence_line = LineString(S.at(fence)[j_d:])
    cable_fence(B, fence_line, ground)
    net_panels(Bmesh, fence_line, ground, FENCE_H - 0.1)
    for i in UP_SPEAKERS:
        speaker_pole(B, S.at(fence - 3.0)[jj(i)], ground)
    upper_secs, lower_secs = south_wing(B, Bmesh, ground)
    # −の側：緑の帯・濃い舗装・薄い舗装・看板の壁・芝生・金網
    barrier = profile(UP_BARRIER, st)
    dark = np.minimum(profile(UP_DARK, st), barrier - 0.4)
    paint_to = np.minimum(PAINT_TO, dark - 0.1)
    painted = seg(*UP_PAINT)
    layered(B, S, ground, [
        (-start[-1], -paint_to, np.where(painted, "paint", np.where(drawn, "asphalt", None))),
        (-paint_to, -dark, np.where(drawn, "asphalt", None)),
        (-dark, -(barrier - 0.2), np.where(drawn, "runoff", None)),
        (-(barrier + 0.2), -(barrier + FAR_GRASS), grass),
    ])
    wall_line = oriented(S.at(-barrier)[j_d:], -S.side[(j_d + len(st)) // 2])
    board_wall(B, wall_line, ground, FAR_CELLS, end_cap="start", uv=board_uv)
    cable_fence(B, oriented(S.at(-(barrier + FAR_GRASS - 0.3))[j_d:], -S.side[(j_d + len(st)) // 2]), ground)
    for i in UP_LIGHTS:
        flood_light(B, S.at(-(barrier + FAR_GRASS + 2.0))[jj(i)], ground)
    check_no_fold(Strip(pts, idx[j_d:]), barrier[j_d:])
    check_no_fold(Strip(pts, idx[j_d:]), -barrier[j_d:])
    # 隠す範囲
    out_up = np.where(st >= UP_DRAW, np.maximum(walk1, walk0) + 0.3, half + 2.0)
    in_up = np.where(st >= UP_DRAW, barrier + FAR_GRASS + 1.0, half + 2.0)
    rings.append(Polygon([*S.at(out_up), *S.at(-in_up)[::-1]]).buffer(0))

    # ── 橋と、その西の盛り土の上：欄干・高い金網（奥まで）・外の面の看板・南の欄干の内側の看板 ──
    b0, b1 = jj(BRIDGE[0]), jj(BRIDGE[1])
    eidx = list(range(EXT[0], EXT[1] + 1))
    E = Strip(pts, eidx)
    ehalf = np.array([widths[i] / 2 for i in eidx])
    est = np.array(eidx)
    deck = DeckGround(E.p, E.y)
    e_south = int(np.searchsorted(est, SOUTH_BOARDS))
    for sgn in (1, -1):
        outward = E.side[len(est) // 2] * sgn
        rail = E.at(sgn * (ehalf + 0.15))
        if sgn > 0:
            plain_wall(B, oriented(rail, outward), deck, top=1.0)
        else:
            plain_wall(B, oriented(rail[:e_south + 1], outward), deck, top=1.0)
            board_wall(B, oriented(rail[e_south:], outward), deck, SOUTH_CELLS, uv=board_uv)
        tall_fence(B, oriented(E.at(sgn * (ehalf + 0.35)), outward), deck)
        inward = -S.side[(b0 + b1) // 2] * sgn
        banner(B, oriented(S.at(sgn * (half + 0.15))[b0:b1 + 1], inward), deck, -1.45, 0.95, 0.32)
    rings.append(Polygon([*E.at(ehalf + 3.0), *E.at(-(ehalf + 3.0))[::-1]]).buffer(0))
    upper_line = LineString(S.p[b0:b1 + 1])
    upper_half = float(half[b0:b1 + 1].max())

    # ══ 下の道（Strip の横を逆にして、＋の側＝G 席の西の翼） ══
    lidx = list(range(LOW[0], LOW[1] + 1))
    T = Strip(pts, lidx)
    T.side = -T.side
    lhalf = np.array([widths[i] / 2 for i in lidx])
    lst = np.array(lidx)
    lseg = lambda lo, hi: (lst[:-1] >= lo) & (lst[:-1] < hi)
    lj = lambda s: int(np.searchsorted(lst, s))
    ldrawn = lseg(LOW_DRAW, LOW[1])
    lon = {1: np.zeros(len(lst), bool), -1: np.zeros(len(lst), bool)}
    lkerbs = [(-side, a, b) for side, a, b in kerb_runs(scene, LOW[0], LOW[1])]     # 横を逆にしたので左右も逆
    for side, a, b in lkerbs:
        lon[side][(lst >= a) & (lst <= b)] = True
        edge_stripes(B, T, lhalf, lj(a), lj(b), side, KERB_W, ("kerb_red", "kerb_white"), True, ground)
    lstart = {s: lhalf + np.where(lon[s], KERB_W - 0.1, 0.0) for s in (1, -1)}
    lfence = profile(LOW_FENCE, lst)
    lwalk0, lwalk1, lhas_walk = side_bands(T, lhalf, lst, lfence, STANDS)
    lgrass = np.where(ldrawn, "grass", None)
    lboards = profile(LOW_BOARDS, lst)
    layered(B, T, ground, [
        (lstart[1], lfence, lgrass),
        (lfence, lwalk0, lgrass),
        (lwalk0, lwalk1, np.where(ldrawn & lhas_walk, "walk", None)),
        (-lstart[-1], -(lboards - 0.2), lgrass),
        (-(lboards + 0.2), -(lboards + FAR_GRASS), lgrass),
    ])
    k_d = lj(LOW_DRAW)
    mid = (k_d + len(lst)) // 2
    guardrail(B, oriented(T.at(lfence - 0.5)[k_d:], T.side[mid]), ground)
    cable_fence(B, oriented(T.at(lfence)[k_d:], T.side[mid]), ground)
    k_b = lj(LOW_BLUE[1])
    board_wall(B, oriented(T.at(-lboards)[k_d:k_b + 1], -T.side[mid]), ground, LOW_CELLS[0], uv=board_uv)
    board_wall(B, oriented(T.at(-lboards)[k_b:], -T.side[mid]), ground, LOW_CELLS[1], uv=board_uv)
    i_h, off = LOW_HUT
    jh = lj(i_h)
    post_hut(B, T.at(-(lboards + off))[jh], T.p[jh + 1] - T.p[jh - 1], T.p[jh], ground)
    for i in LOW_SPEAKERS:
        speaker_pole(B, T.at((lfence + lwalk0) / 2)[lj(i)], ground)
    check_no_fold(T, lfence)
    check_no_fold(T, -lboards)
    underpass_walls(B, T, lhalf, lj(UNDER[0]), lj(UNDER[1]), upper_line, upper_half, deck, ground)
    n_steps = bank_stair(B, ground)
    out_low = np.where(lst >= LOW_DRAW, np.maximum(lwalk1, lwalk0) + 0.3, lhalf + 2.0)
    in_low = np.where(lst >= LOW_DRAW, lboards + FAR_GRASS + 0.5, lhalf + 2.0)
    rings.append(Polygon([*T.at(out_low), *T.at(-in_low)[::-1]]).buffer(0))

    # ══ 向こう側：池と斜面 ══
    ortho = Ortho()
    pond_poly, level = pond(B, ortho, ground)
    keep_off = unary_union([LineString(T.at(-lboards)).buffer(FAR_GRASS + 0.5), LineString(T.p).buffer(float(lboards.max()) + 1.0),
                            LineString(E.p).buffer(float(ehalf.max()) + 4.0)])
    slope = box(*SLOPE_BOX).difference(keep_off)
    slope = max(getattr(slope, "geoms", [slope]), key=lambda g: g.area)
    slope_png, slope_bounds = slope_overlay(ortho, slope)
    drape_textured(B, "slope", slope, ground, slope_bounds, lift=LIFT + 0.03)
    rings.append(slope.buffer(1.0))

    # 自動の金網・壁・道路・縁石を隠す範囲（2本の帯は橋で重なる → 1つの多角形）
    area = unary_union(rings)
    area = max(getattr(area, "geoms", [area]), key=lambda p: p.area)
    ring = list(Polygon(area.exterior).simplify(0.5).exterior.coords)[:-1]

    glb = Glb()
    mats = {k: glb.material(k, srgb_to_linear(c), metallic=m, roughness=r) for k, (c, m, r) in COLORS.items()}
    mats["boards"] = glb.material("boards", image=board_atlas(), roughness=0.6, unlit=False)
    mats["slope"] = glb.material("slope", image=slope_png, mime="image/png", alpha="BLEND", roughness=1.0, unlit=False)
    mats["walk_slab"] = mats["walk"]
    mats["net"] = glb.material("net", image=net_png(), mime="image/png", alpha="BLEND", double=True, roughness=0.8, unlit=False)
    counts = {}
    for name, b_, extras in ((MODEL_ID, B, None), ("fence-mesh", Bmesh, {"noAO": True})):
        for k, v in b_.triangle_count().items():
            counts[k] = counts.get(k, 0) + v
        b_.rename(mats)
        b_.to_glb(glb, name, extras)
    info = {"階段": f"{n_steps}段", "fence": (float(fence.min()), float(fence.max())), "barrier": (float(barrier.min()), float(barrier.max())),
            "kerbs": kerbs + lkerbs, "walk": int(has_walk.sum() + lhas_walk.sum()), "ring": len(ring),
            "pond": (round(pond_poly.area), round(level, 2)), "slope": round(slope.area)}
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
    print(f"金網 {info['fence'][0]:.1f}〜{info['fence'][1]:.1f}m  看板の壁 {info['barrier'][0]:.1f}〜{info['barrier'][1]:.1f}m  "
          f"通路 {info['walk']}区間  池 {info['pond'][0]}m²（水面 {info['pond'][1]}m）  斜面 {info['slope']}m²  縁石 {info['kerbs']}  階段 {info['階段']}  隠す範囲 {info['ring']}点  {out}  {out.stat().st_size // 1024}KB")
    return info


if __name__ == "__main__":
    main()
