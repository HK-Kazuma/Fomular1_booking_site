"""㉒ GPスクエア（グランドスタンドの裏の広場）：広場の舗装・GPエントランスの屋根・赤い歩道橋・
パドックトンネルの建物・ステージとテント。.glb に書き出す。

  python model_gp_square.py   # → web/assets/models/gp-square.glb、models.json に登録（OSM の箱と差し替わる）

航空写真（国土地理院）・OSM・写真（かずまの参考写真、2026-12-19）から：
  広場 …… グランドスタンドの裏から GPエントランスの屋根まで、一面のアスファルト（写真では濃い灰色・継ぎ目が少しある）
  GPエントランス … 広場の北の端、平面で弓なりに曲がった長い屋根（OSM の 466560669・466560667）。
           細い柱の列で持ち上げた薄い屋根。裏は白く、斜めの梁が並ぶ。屋根の上に枠と「SUZUKA CIRCUIT」の文字、旗の柱。
           屋根の下の中ほどに赤い札「GPエントランス」。東の半分は屋根の下に部屋（OSM では建物）
  赤い歩道橋 … 広場の北西から北へ、道路をまたいでパークへ渡る（OSM の 466813348。写真では赤い舗装に灰色の手すり）
  パドックトンネルの建物 … 広場の北西の角（グランドスタンドの北西の端の裏）。コンクリートの箱に、上へ反った大きなひさし、
           外の階段の塔（OSM の 466813346 のギザギザの輪郭）、入口の前に白い円柱の看板（「パドックトンネル」）
  ステージとテント … 広場の西に赤いステージ（トラスの枠）、白い三角屋根のテントの列（イベントの日の形。名前は描かない）
位置と寸法は写真からの目分量（推定）。看板の文字は、場所の名前（SUZUKA CIRCUIT・GPエントランス・パドックトンネル）だけ。
"""
import io
import json

import numpy as np
import shapely
from PIL import Image, ImageDraw, ImageFont
from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union

import config as C
from blender_ref import Ground
from glb import Builder, Glb, srgb_to_linear
from model_stand_front import LIFT
from model_turn1 import drape

MODEL_ID = "gp-square"
NAME = "GPスクエア（広場・GPエントランス・歩道橋・パドックトンネルの建物）"
NEAR = 1500                 # ルートを上空から見ても出るように、遠めから読む

CANOPY_W, CANOPY_E = "466560669", "466560667"   # GPエントランスの屋根（西の半分・東の半分）
RAMP = "466813348"                              # 赤い歩道橋のたもと
TUNNEL_STAIRS, TUNNEL_SIDE, TUNNEL_SMALL = "466813346", "466813347", "466889596"
REPLACES = [CANOPY_W, CANOPY_E, RAMP, TUNNEL_STAIRS, TUNNEL_SIDE, TUNNEL_SMALL]

# 広場（グランドスタンドの裏の線から 4m、北は GPエントランスの屋根の下まで、東は駐車場の手前まで）
PLAZA = [(668, -146), (684, -166), (700, -176), (712, -186), (738, -188), (760, -196), (776, -202), (792, -194), (800, -170),
         (800, -130), (793, -84), (780, -56), (757, -40), (744, -38), (731, -62), (700, -102)]
# 歩道橋のたもととパドックトンネルの建物の前（広場から続く舗装）
PLAZA_NW = [(688, -192), (700, -176), (712, -186), (715, -200), (703, -206), (692, -201)]
# GPエントランスの屋根の中心の線（OSM の輪郭の真ん中。西 → 東）と幅
ARC = [(711, -181.5), (718, -180), (726, -179), (734, -178.5), (742, -179.5), (750, -182), (757, -185), (763, -189), (769, -193.5)]
ARC_W = 10.0
ARC_H = 7.6                 # 屋根の下の面の高さ（広場から）
ROOM_FROM = 0.55            # 屋根の中心の線のこの割合から東は、屋根の下に部屋（OSM の建物の半分）
# 赤い歩道橋：広場のたもと → 道路の上 → パークの側（中心の線と高さ。高さは足もとの地面からではなく絶対値で決める）
BRIDGE = [(709, -192), (715, -207), (720, -222), (724, -236), (727, -250), (730, -262)]
BRIDGE_W = 6.0
# パドックトンネルの建物（中心・長い辺の向き・長さ・奥行き・高さ）
TUNNEL_C = (684.0, -207.0)
TUNNEL_U = (0.64, 0.77)     # グランドスタンドに平行
TUNNEL_SIZE = (24.0, 13.0, 10.0)
STAGE = ((722.0, -158.0), (0.77, -0.64))      # 赤いステージ（中心・正面の向き）
TENTS = [(740.0 + 6.0 * k, -170.0 + 1.6 * k) for k in range(6)] + [(712.0 + 5.5 * k, -136.0 + 6.6 * k) for k in range(4)]

COLORS = {
    "asphalt": ("#6f7376", 0.0, 0.95),
    "asphalt2": ("#7b7f82", 0.0, 0.95),     # 継ぎ目の帯
    "concrete": ("#b8bbb8", 0.0, 0.9),
    "concrete_dark": ("#8d918f", 0.0, 0.9),
    "roof_top": ("#9aa0a4", 0.4, 0.45),     # 屋根の上（金属）
    "roof_under": ("#e6e7e3", 0.0, 0.8),    # 屋根の裏（白）
    "steel": ("#c5c9cb", 0.4, 0.45),        # 柱・梁
    "sign_frame": ("#d7dadb", 0.3, 0.5),
    "glass": ("#3f4d57", 0.2, 0.2),
    "bridge": ("#a95c4c", 0.0, 0.9),        # 赤い舗装
    "rail": ("#8d9396", 0.4, 0.5),
    "white": ("#f1f2ef", 0.0, 0.8),
    "red": ("#c5242b", 0.1, 0.6),
    "truss": ("#3b3f43", 0.4, 0.5),
    "tent": ("#f4f4f1", 0.0, 0.85),
    "flag": ("#f2f2f2", 0.0, 0.9),
    "wing": ("#7f878c", 0.3, 0.5),          # パドックトンネルの建物のひさし（灰色の金属）
}
FLAT = ("asphalt", "asphalt2", "bridge")


# ── 画像（文字の札） ──
def _font(size, jp=False):
    names = (["C:/Windows/Fonts/meiryob.ttc", "C:/Windows/Fonts/YuGothB.ttc", "/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf"]
             if jp else ["C:/Windows/Fonts/arialbd.ttf", "DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"])
    for f in names:
        try:
            return ImageFont.truetype(f, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def _png(im):
    buf = io.BytesIO()
    im.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def logo_png():
    """屋根の上の文字（黒い字・透明な地）。字の間を少し空ける"""
    im = Image.new("RGBA", (1024, 96), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    f = _font(74)
    text = "S U Z U K A   C I R C U I T"
    l, t, r, b = d.textbbox((0, 0), text, font=f)
    d.text(((1024 - (r - l)) / 2 - l, (96 - (b - t)) / 2 - t), text, font=f, fill=(24, 26, 28, 255))
    return _png(im)


def label_png(text, bg, fg=(255, 255, 255), size=(512, 128), jp=True, round_=True):
    im = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if round_:
        d.rounded_rectangle([2, 2, size[0] - 3, size[1] - 3], radius=size[1] // 2 - 4, fill=bg)
    else:
        d.rectangle([0, 0, size[0], size[1]], fill=bg)
    f = _font(int(size[1] * 0.46), jp)
    l, t, r, b = d.textbbox((0, 0), text, font=f)
    d.text(((size[0] - (r - l)) / 2 - l, (size[1] - (b - t)) / 2 - t), text, font=f, fill=fg)
    return _png(im)


def vertical_label_png(text):
    """白い円柱の看板の文字（縦書き・赤い矢印の丸）"""
    w, h = 128, 512
    im = Image.new("RGB", (w, h), (243, 243, 240))
    d = ImageDraw.Draw(im)
    f = _font(52, True)
    y = 30
    for ch in text:
        l, t, r, b = d.textbbox((0, 0), ch, font=f)
        d.text(((w - (r - l)) / 2 - l, y - t), ch, font=f, fill=(30, 30, 30))
        y += 58
    d.ellipse([w / 2 - 34, h - 96, w / 2 + 34, h - 28], fill=(200, 40, 44))
    d.polygon([(w / 2 - 16, h - 72), (w / 2 + 16, h - 72), (w / 2, h - 48)], fill=(255, 255, 255))
    return _png(im)


# ── 形 ──
def resample(line, step):
    L = line.length
    n = max(1, int(round(L / step)))
    return [np.array(line.interpolate(L * k / n).coords[0]) for k in range(n + 1)]


def side_of(pts, k):
    a, b = pts[max(0, k - 1)], pts[min(len(pts) - 1, k + 1)]
    t = (b - a) / np.linalg.norm(b - a)
    return t, np.array([-t[1], t[0]])          # 進む向き・左


def plaza(B, ground):
    """広場のアスファルト。12m ごとの継ぎ目の帯（写真で見える舗装の継ぎ目）"""
    poly = unary_union([Polygon(PLAZA).buffer(0), Polygon(PLAZA_NW).buffer(0)])
    drape(B, "asphalt", poly, ground, LIFT)
    minx, minz, maxx, maxz = poly.bounds
    u = np.array([0.64, 0.77])                 # グランドスタンドに平行な継ぎ目
    n = np.array([0.77, -0.64])
    c = np.array([(minx + maxx) / 2, (minz + maxz) / 2])
    for k in range(-8, 9):
        p = c + n * k * 12.0
        strip = LineString([p - u * 200, p + u * 200]).buffer(0.25, cap_style="flat")
        drape(B, "asphalt2", strip.intersection(poly), ground, LIFT + 0.02)
    return poly


def entrance_canopy(B, Bsign, ground):
    """GPエントランスの弓なりの屋根：柱の列・薄い屋根（裏は白、上は金属）・斜めの梁・屋根の上の文字の枠と旗"""
    line = LineString(ARC)
    pts = resample(line, 2.0)
    base = min(float(ground.surface(*p)) for p in pts)
    y_under = base + ARC_H
    y_top = y_under + 0.45
    half = ARC_W / 2
    # 屋根の板（区切りごとに四角を作る）
    L = []
    R = []
    for k, p in enumerate(pts):
        _, left = side_of(pts, k)
        L.append(p + left * half)
        R.append(p - left * half)
    for k in range(len(pts) - 1):
        a0, a1, b0, b1 = L[k], L[k + 1], R[k], R[k + 1]
        B.quad("roof_top", [a0[0], y_top, a0[1]], [a1[0], y_top, a1[1]], [b1[0], y_top, b1[1]], [b0[0], y_top, b0[1]], [0, 1, 0])
        B.quad("roof_under", [a0[0], y_under, a0[1]], [a1[0], y_under, a1[1]], [b1[0], y_under, b1[1]], [b0[0], y_under, b0[1]], [0, -1, 0])
        for e0, e1, s in ((a0, a1, 1), (b0, b1, -1)):
            _, left = side_of(pts, k)
            B.quad("steel", [e0[0], y_under, e0[1]], [e1[0], y_under, e1[1]], [e1[0], y_top, e1[1]], [e0[0], y_top, e0[1]],
                   [left[0] * s, 0, left[1] * s])
    for e, k in ((L, 0), (L, -1)):
        pass
    # 両端の小口
    for k, s in ((0, -1), (len(pts) - 1, 1)):
        t, _ = side_of(pts, k)
        a, b = L[k], R[k]
        B.quad("steel", [a[0], y_under, a[1]], [b[0], y_under, b[1]], [b[0], y_top, b[1]], [a[0], y_top, a[1]], [t[0] * s, 0, t[1] * s])
    # 屋根の裏の梁（2m ごとに横の梁、写真の斜めの梁は、柱から両側の端へ下がる形にする）
    for k, p in enumerate(pts):
        t, left = side_of(pts, k)
        B.box("steel", [p[0], y_under - 0.25, p[1]], (0.18, 0.5, ARC_W - 0.4), (t[0], t[1]), "all")
    # 柱：中心の線に 10m ごと。柱の上から屋根の両側の端へ斜めの支え
    posts = resample(line, 10.0)
    for k, p in enumerate(posts):
        g = float(ground.surface(*p))
        t, left = side_of(posts, k)
        B.box("steel", [p[0], (g + y_under) / 2, p[1]], (0.5, y_under - g + 0.2, 0.5), (t[0], t[1]), "nobottom")
        for s in (1, -1):
            top = p + left * s * (half - 0.6)
            foot = p + left * s * 0.3
            sq = lambda c, y: [[c[0] + dx, y, c[1] + dz] for dx, dz in ((-0.1, -0.1), (0.1, -0.1), (0.1, 0.1), (-0.1, 0.1))]
            B.hexa("steel", sq(foot, y_under - 2.6), sq(top, y_under - 0.3))
    # 東の半分は屋根の下に部屋（ガラスと灰色の壁。OSM では建物）
    room_line = shapely.ops.substring(line, line.length * ROOM_FROM, line.length)
    room = room_line.buffer(half - 1.2, cap_style="flat")
    rp = shapely.orient_polygons(room)
    ring = np.array(rp.exterior.coords)[:-1]
    for k in range(len(ring)):
        a, b = ring[k], ring[(k + 1) % len(ring)]
        d = b - a
        Ld = float(np.hypot(*d))
        if Ld < 0.05:
            continue
        n = np.array([d[1], -d[0]]) / Ld
        ga = float(ground.surface(*a)) - 0.3
        gb = float(ground.surface(*b)) - 0.3
        mat = "glass" if n @ np.array([0.5, 0.85]) > 0.3 else "concrete_dark"     # 広場に向いた面はガラス
        B.quad(mat, [a[0], ga, a[1]], [b[0], gb, b[1]], [b[0], y_under, b[1]], [a[0], y_under, a[1]], [n[0], 0, n[1]])
    # 屋根の上の文字の枠（屋根の中ほど、広場の側を向く）
    mid = line.interpolate(0.42, normalized=True)
    c = np.array(mid.coords[0])
    t, left = side_of([np.array(line.interpolate(0.40, normalized=True).coords[0]), c,
                       np.array(line.interpolate(0.44, normalized=True).coords[0])], 1)
    W, H = 30.0, 2.6
    y0 = y_top + 1.0
    a, b = c - t * W / 2, c + t * W / 2
    for p in (a, b, c - t * W / 6, c + t * W / 6):
        B.box("sign_frame", [p[0], y_top + (H + 1.0) / 2, p[1]], (0.15, H + 1.0, 0.15), (t[0], t[1]), "nobottom")
    for y in (y0, y0 + H):
        B.box("sign_frame", [c[0], y, c[1]], (W, 0.12, 0.12), (t[0], t[1]), "all")
    face = -left if left @ np.array([0.77, 0.64]) < 0 else left      # 広場（南）を向く面
    off = face * 0.08
    Bsign.textured_quad("logo", [a[0] + off[0], y0 + 0.1, a[1] + off[1]], [b[0] + off[0], y0 + 0.1, b[1] + off[1]],
                        [b[0] + off[0], y0 + H - 0.1, b[1] + off[1]], [a[0] + off[0], y0 + H - 0.1, a[1] + off[1]],
                        (0.0, 0.0, 1.0, 1.0), [face[0], 0, face[1]])
    Bsign.textured_quad("logo", [b[0] - off[0], y0 + 0.1, b[1] - off[1]], [a[0] - off[0], y0 + 0.1, a[1] - off[1]],
                        [a[0] - off[0], y0 + H - 0.1, a[1] - off[1]], [b[0] - off[0], y0 + H - 0.1, b[1] - off[1]],
                        (0.0, 0.0, 1.0, 1.0), [-face[0], 0, -face[1]])
    # 赤い札「GPエントランス」（屋根の下、広場の側の端）
    sc = c + face * (half - 0.3)
    sw, sh = 5.6, 1.4
    pa, pb = sc - t * sw / 2, sc + t * sw / 2
    Bsign.textured_quad("gp_label", [pa[0], y_under - 0.2 - sh, pa[1]], [pb[0], y_under - 0.2 - sh, pb[1]],
                        [pb[0], y_under - 0.2, pb[1]], [pa[0], y_under - 0.2, pa[1]], (0.0, 0.0, 1.0, 1.0), [face[0], 0, face[1]])
    # 旗の柱（屋根の上、文字の枠の前後に並ぶ）
    for f in (0.12, 0.26, 0.58, 0.72, 0.86):
        p = np.array(line.interpolate(f, normalized=True).coords[0]) + face * (half - 1.0)
        B.box("steel", [p[0], y_top + 4.5, p[1]], (0.12, 9.0, 0.12), (1, 0), "nobottom")
        B.quad("flag", [p[0], y_top + 6.6, p[1]], [p[0] + 0.9, y_top + 6.6, p[1] + 0.2], [p[0] + 0.9, y_top + 8.8, p[1] + 0.2],
               [p[0], y_top + 8.8, p[1]], [0.2, 0, -0.9])
        B.quad("flag", [p[0], y_top + 6.6, p[1]], [p[0] + 0.9, y_top + 6.6, p[1] + 0.2], [p[0] + 0.9, y_top + 8.8, p[1] + 0.2],
               [p[0], y_top + 8.8, p[1]], [-0.2, 0, 0.9])
    return y_under


def footbridge(B, ground):
    """赤い歩道橋：広場のたもとから上って、道路の上を渡り、パークの側へ。柱・灰色の手すり"""
    line = LineString(BRIDGE)
    pts = resample(line, 2.0)
    g0 = float(ground.surface(*pts[0]))
    road_top = max(float(ground.surface(*p)) for p in pts) + 0.0
    deck = max(g0, road_top) + 4.8              # 道路の上の高さ（車の上 4.5m 以上）
    L = line.length
    rise = min(30.0, L * 0.45)                  # 上り坂の長さ
    ys = []
    walked = 0.0
    for k, p in enumerate(pts):
        if k:
            walked += float(np.linalg.norm(p - pts[k - 1]))
        f = min(1.0, walked / rise)
        ys.append(g0 + LIFT + (deck - g0) * (0.5 - 0.5 * np.cos(np.pi * f)))
    half = BRIDGE_W / 2
    for k in range(len(pts) - 1):
        _, l0 = side_of(pts, k)
        _, l1 = side_of(pts, k + 1)
        a0, b0 = pts[k] + l0 * half, pts[k] - l0 * half
        a1, b1 = pts[k + 1] + l1 * half, pts[k + 1] - l1 * half
        y0, y1 = ys[k], ys[k + 1]
        B.quad("bridge", [a0[0], y0, a0[1]], [a1[0], y1, a1[1]], [b1[0], y1, b1[1]], [b0[0], y0, b0[1]], [0, 1, 0])
        th = 0.8
        B.quad("concrete", [a0[0], y0 - th, a0[1]], [a1[0], y1 - th, a1[1]], [b1[0], y1 - th, b1[1]], [b0[0], y0 - th, b0[1]], [0, -1, 0])
        for e0, e1, l, s in ((a0, a1, l0, 1), (b0, b1, l0, -1)):
            B.quad("concrete", [e0[0], y0 - th, e0[1]], [e1[0], y1 - th, e1[1]], [e1[0], y1 + 0.15, e1[1]], [e0[0], y0 + 0.15, e0[1]],
                   [l[0] * s, 0, l[1] * s])
            B.railing("rail", e0 - l * s * 0.15, e1 - l * s * 0.15, y0 + 0.1, y1 + 0.1, height=1.2, every=2.0, rails=(0.3, 0.7, 1.2))
    # 橋脚（足もとから 1.5m より高い所だけ、8m ごと）
    for k in range(0, len(pts), 4):
        p = pts[k]
        g = float(ground.surface(*p))
        if ys[k] - g < 1.5:
            continue
        t, _ = side_of(pts, k)
        B.box("concrete", [p[0], (g + ys[k] - 0.8) / 2, p[1]], (1.0, ys[k] - 0.8 - g + 0.3, BRIDGE_W - 1.6), (t[0], t[1]), "nobottom")
    return deck


def tunnel_building(B, Bsign, ground):
    """パドックトンネルの建物：コンクリートの箱、上へ反った大きなひさし、外の階段の塔、白い円柱の看板"""
    c = np.array(TUNNEL_C)
    u = np.array(TUNNEL_U) / np.linalg.norm(TUNNEL_U)
    v = np.array([u[1], -u[0]])                 # 広場（北東）の側
    Lb, Db, Hb = TUNNEL_SIZE
    corners = [c + u * su * Lb / 2 + v * sv * Db / 2 for su, sv in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    g = min(float(ground.surface(*p)) for p in corners) - 0.3
    gt = float(ground.surface(*(c + v * Db / 2)))     # 広場の側の地面（後ろは斜面で高い）
    top = gt + Hb
    B.hexa("concrete", [[p[0], g, p[1]] for p in corners], [[p[0], top, p[1]] for p in corners], top_mat="concrete_dark")
    # 入口の口（広場の側の面に暗い開口）
    ent = c + v * (Db / 2 + 0.05)
    B.box("glass", [ent[0], gt + 1.6, ent[1]], (6.0, 3.2, 0.1), (u[0], u[1]), "all")
    # 2階の窓の帯
    B.box("glass", [ent[0], gt + 6.0, ent[1]], (Lb - 4.0, 1.6, 0.1), (u[0], u[1]), "all")
    # ひさし：屋上から広場の側へ 9m 張り出し、先が上へ反る（厚い先端）
    n = 6
    prev = None
    for k in range(n + 1):
        f = k / n
        out = -1.0 + f * 10.0                   # 箱の広場の側の面からの距離
        y = top + 0.6 + 2.4 * f ** 2
        a = c + v * (Db / 2 + out) - u * (Lb / 2 + 1.0)
        b = c + v * (Db / 2 + out) + u * (Lb / 2 + 1.0)
        thick = 0.5 + 0.9 * f
        cur = (a, b, y, thick)
        if prev:
            pa, pb, py, pt = prev
            B.quad("wing", [pa[0], py + pt, pa[1]], [pb[0], py + pt, pb[1]], [b[0], y + thick, b[1]], [a[0], y + thick, a[1]], [0, 1, 0])
            B.quad("roof_under", [pa[0], py, pa[1]], [pb[0], py, pb[1]], [b[0], y, b[1]], [a[0], y, a[1]], [0, -1, 0])
            for e0, e1, s in ((pa, a, -1), (pb, b, 1)):
                B.quad("wing", [e0[0], py, e0[1]], [e1[0], y, e1[1]], [e1[0], y + thick, e1[1]], [e0[0], py + pt, e0[1]], [u[0] * s, 0, u[1] * s])
        prev = cur
    a, b, y, thick = prev
    B.quad("wing", [a[0], y, a[1]], [b[0], y, b[1]], [b[0], y + thick, b[1]], [a[0], y + thick, a[1]], [v[0], 0, v[1]])
    # ひさしの付け根の上の箱（屋上の機械室）
    rc = c - v * 2.0
    B.box("concrete", [rc[0], top + 1.5, rc[1]], (Lb * 0.6, 3.0, Db * 0.5), (u[0], u[1]), "nobottom")
    # 外の階段の塔（北西の端と南東の端。鉄骨の枠と踊り場）
    for su in (-1, 1):
        sc = c + u * su * (Lb / 2 + 2.2) + v * 1.5
        gs = float(ground.surface(*sc))
        for y in np.arange(gs + 3.0, top + 0.1, 3.0):
            B.box("steel", [sc[0], y, sc[1]], (4.0, 0.25, 5.0), (u[0], u[1]), "all")
            B.railing("steel", sc - u * 2.0 + v * 2.5, sc + u * 2.0 + v * 2.5, y + 0.12, y + 0.12, height=1.1, every=1.0, rails=(0.5, 1.1))
        for dx in (-1.9, 1.9):
            for dz in (-2.4, 2.4):
                p = sc + u * dx + v * dz
                B.box("steel", [p[0], (gs + top) / 2, p[1]], (0.18, top - gs, 0.18), (u[0], u[1]), "nobottom")
    # 白い円柱の看板（入口の左の前）
    pc = c + v * (Db / 2 + 3.5) - u * (Lb / 2 - 3.0)
    gp = float(ground.surface(*pc))
    r, h = 1.5, 9.0
    seg = 16
    for k in range(seg):
        a0, a1 = 2 * np.pi * k / seg, 2 * np.pi * (k + 1) / seg
        p0 = pc + np.array([np.cos(a0), np.sin(a0)]) * r
        p1 = pc + np.array([np.cos(a1), np.sin(a1)]) * r
        nrm = np.array([np.cos((a0 + a1) / 2), 0, np.sin((a0 + a1) / 2)])
        # 広場の側を向く4面に文字、ほかは白
        facing = np.array([nrm[0], nrm[2]]) @ v
        if facing > 0.75:
            j = k % 2
            Bsign.textured_quad("tunnel_label", [p0[0], gp, p0[1]], [p1[0], gp, p1[1]], [p1[0], gp + h, p1[1]], [p0[0], gp + h, p0[1]],
                                (j * 0.5, 0.0, j * 0.5 + 0.5, 1.0), nrm)
        else:
            B.quad("white", [p0[0], gp, p0[1]], [p1[0], gp, p1[1]], [p1[0], gp + h, p1[1]], [p0[0], gp + h, p0[1]], nrm)
        B.add("white", [[[pc[0], gp + h, pc[1]], [p0[0], gp + h, p0[1]], [p1[0], gp + h, p1[1]]]], [0, 1, 0])
    return top


def stage_and_tents(B, ground):
    """赤いステージ（トラスの枠と屋根）と、白い三角屋根のテントの列"""
    (cx, cz), f = STAGE
    c = np.array([cx, cz])
    fwd = np.array(f) / np.linalg.norm(f)
    side = np.array([-fwd[1], fwd[0]])
    g = float(ground.surface(*c))
    W, D, H = 12.0, 8.0, 7.5
    B.box("red", [c[0], g + 0.6, c[1]], (W, 1.2, D), (side[0], side[1]), "nobottom")          # 舞台の床
    back = c - fwd * (D / 2 - 0.2)
    B.box("red", [back[0], g + 1.2 + (H - 1.2) / 2, back[1]], (W, H - 1.2, 0.3), (side[0], side[1]), "all")   # 後ろの幕
    for sx in (-1, 1):
        for sz in (-1, 1):
            p = c + side * sx * (W / 2) + fwd * sz * (D / 2)
            B.box("truss", [p[0], g + H / 2, p[1]], (0.4, H, 0.4), (side[0], side[1]), "nobottom")
    B.box("truss", [c[0], g + H, c[1]], (W + 0.4, 0.5, D + 0.4), (side[0], side[1]), "all")
    B.box("red", [c[0] + fwd[0] * (D / 2), g + H - 1.0, c[1] + fwd[1] * (D / 2)], (W, 1.4, 0.15), (side[0], side[1]), "all")  # 前の横の幕
    # テント（5m 四方、三角屋根）
    for (x, z) in TENTS:
        p = np.array([x, z])
        gt = float(ground.surface(*p))
        s = 2.5
        cor = [p + np.array(d) * s for d in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        for q in cor:
            B.box("steel", [q[0], gt + 1.25, q[1]], (0.08, 2.5, 0.08), (1, 0), "nobottom")
        apex = [p[0], gt + 4.2, p[1]]
        for k in range(4):
            a, b = cor[k], cor[(k + 1) % 4]
            mid = (a + b) / 2 - p
            B.add("tent", [[[a[0], gt + 2.5, a[1]], [b[0], gt + 2.5, b[1]], apex]], [mid[0], 1.2, mid[1]])
            B.quad("tent", [a[0], gt + 2.1, a[1]], [b[0], gt + 2.1, b[1]], [b[0], gt + 2.5, b[1]], [a[0], gt + 2.5, a[1]], [mid[0], 0, mid[1]])


def build():
    ground = Ground()
    B = Builder(up=FLAT)
    Bsign = Builder()
    plaza_poly = plaza(B, ground)
    y_canopy = entrance_canopy(B, Bsign, ground)
    deck = footbridge(B, ground)
    top = tunnel_building(B, Bsign, ground)
    stage_and_tents(B, ground)

    glb = Glb()
    mats = {k: glb.material(k, srgb_to_linear(c), metallic=m, roughness=r) for k, (c, m, r) in COLORS.items()}
    mats["logo"] = glb.material("logo", image=logo_png(), mime="image/png", alpha="BLEND", double=False, unlit=False, roughness=0.7)
    mats["gp_label"] = glb.material("gp_label", image=label_png("GPエントランス", (200, 32, 40)), mime="image/png", alpha="BLEND",
                                    unlit=False, roughness=0.6)
    mats["tunnel_label"] = glb.material("tunnel_label", image=vertical_label_png("パドックトンネル"), mime="image/png",
                                        unlit=False, roughness=0.8)
    counts = {}
    for name, b_ in ((MODEL_ID, B), ("gp-square-signs", Bsign)):
        for k, v in b_.triangle_count().items():
            counts[k] = counts.get(k, 0) + v
        b_.rename(mats)
        b_.to_glb(glb, name)
    ring = [[round(float(x), 1), round(float(z), 1)] for x, z in list(plaza_poly.simplify(0.3).exterior.coords)[:-1]]
    return glb, counts, ring, {"canopy": round(y_canopy, 1), "bridge": round(deck, 1), "tunnel": round(top, 1)}


def register(ring):
    path = C.OUT / "models" / "models.json"
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"models": []}
    # replacesFence：広場の中を横切る OSM の道路（構内の通路）を隠す
    entry = {"id": MODEL_ID, "name": NAME, "file": f"{MODEL_ID}.glb", "near": NEAR, "replaces": REPLACES, "replacesFence": ring}
    old = next((m for m in data["models"] if m["id"] == MODEL_ID), None)
    if old:
        entry = {**old, **entry}
    data["models"] = [m for m in data["models"] if m["id"] != MODEL_ID] + [entry]
    text = json.dumps(data, ensure_ascii=False, indent=2)
    for m in data["models"]:
        for key in ("replacesFence", "replacesKerbs"):
            if key in m:
                r = m[key]
                text = text.replace(json.dumps(r, ensure_ascii=False, indent=2).replace("\n", "\n      "), json.dumps(r, ensure_ascii=False))
    path.write_bytes((text + "\n").replace("\n", "\r\n").encode("utf-8"))   # models.json は CRLF


def main():
    glb, counts, ring, info = build()
    out = C.OUT / "models" / f"{MODEL_ID}.glb"
    out.parent.mkdir(parents=True, exist_ok=True)
    glb.write(out)
    register(ring)
    print(f"{NAME}: 三角形 {sum(counts.values())}（{', '.join(f'{k} {v}' for k, v in counts.items())}）")
    print(f"屋根の下 {info['canopy']}m  歩道橋 {info['bridge']}m  パドックトンネルの建物の屋上 {info['tunnel']}m  {out}  {out.stat().st_size // 1024}KB")


if __name__ == "__main__":
    main()
