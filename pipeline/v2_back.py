"""V2（メインスタンドの上の段）の裏側：GPスクエアから見える面と、その前の広い石段・植え込み。model_main_stand.py から使う。

写真4枚（GPスクエアから、かずま 2026-12-19）とゲートの正面の写真・航空写真から：
  屋根 …… 後ろの縁に平らな縁側（航空写真で色のちがう帯）。その上に白い柱が 6.05m おきに31本。先はとがり、斜めの棒が縁と屋根へ下りる
  上の階 … 外へ張り出した庇の先に明るい板の腰壁、その奥に灰色の壁。庇の裏は、外へ傾いた細い支柱（柱と同じ間隔）が支える
  中の階 … コンクリートの角柱と丸柱が交互に並び、間は暗い開口。奥に客席の下の斜めの梁が見える
  1階 …… 看板の帯（名前はすべて架空。signs.py）の下に店先。柱に赤い「V」の札
  塔と階段 … 白いエレベーターの塔（腰壁の高さで橋がつながる）、鉄骨の外階段3か所、庇から下がる白い箱
  前の広場 … 広い石段、低い白い縁の植え込み、青緑のごみ箱、白いテーブル、赤い枠の案内板
位置は航空写真（高い物は傾いて写るぶん約6m直した）、高さはゲートの写真のカメラの逆算から。奥行きは支柱の間隔が 6.05m になるように決めた。
座標は model_main_stand.Frame：s＝長さ方向（南東が＋）、d＝V2 の最前列の線から広場の側へ。y は標高。
"""
import numpy as np
from PIL import Image, ImageDraw
from shapely.geometry import Polygon

import signs
from gp_gate import TRACK, beam, fillet, tube
from labels import font, png
from model_stand_front import LIFT
from model_turn1 import drape
from vip_suite import Space, stair_tower

S0, S1 = -188.2, 0.4
PITCH = 6.05
BAYS = [-189.5 + PITCH * k for k in range(31)]      # 屋根の柱・斜めの支柱の位置（航空写真）
WALL = 21.95                                         # 客席の後ろの壁の面（stands.js）のすぐ外
# 断面（d, y）
FLOOR = 40.3
COL_D, EDGE = 24.2, 27.6                             # 柱の列・庇の先
SIGN_Y = (42.6, 44.6)
OPEN_TOP, LINTEL_TOP = 47.9, 49.8                    # 開口の上・梁の上
PARAPET = (50.7, 52.3)
DECK = (53.5, 53.85)                                 # 屋根の後ろの平らな縁側
DECK_D = (22.5, 28.1)
MAST_D, MAST_TOP = 24.3, 59.0
STAIRS = [(-24.3, -18.8), (-56.0, -50.5), (-168.5, -163.0)]
STAIR_LEVELS = [43.0, 45.7, 48.4, 51.1]
STAIR_OUT, STAIR_IN = (31.6, 33.1), (27.8, 28.9)
TOWER_S, TOWER_D, TOWER_TOP = (-137.0, -131.0), (29.5, 33.5), 55.6
HANG = ((-36.8, -33.5), (25.6, 28.4), (44.9, 50.6))
# 看板：(s の範囲, signs.py の番号)。長い帯は3枚つづき
BOARDS = [((-114.5, -100.5), 1), ((-100.5, -86.5), 0), ((-86.5, -72.5), 7), ((-66.2, -58.2), 8), ((-49.8, -42.0), 3), ((-41.4, -33.4), 5),
          ((-127.6, -119.6), 6), ((-159.5, -146.5), 4)]
V_TAGS = [-32.0, -68.3, -98.6, -147.0]
STEPS = ((-72.0, -46.0), 33.4, 8, 0.7)               # 広い石段：s の範囲・上の端の d・段数・1段の奥行き
RAMP = (-74.9, -72.4)                                # 石段の北西のわきのスロープ
BEDS = [(-45.0, -8.5, 38.6), (-122.5, -75.4, 38.6), (-160.0, -139.5, 36.5)]    # 植え込み：s の範囲・前の端の d
BINS = [-79.0, -93.0, -106.0, -118.0]
FENCE = ((-163.0, -129.5), 37.6)                     # 塔の前の金網
TABLES = [-112.0 + 3.4 * k for k in range(11)]

COLORS = {
    "v2_concrete": ("#a3a4a1", 0.0, 0.9),
    "v2_soffit": ("#cfd1cf", 0.0, 0.85),     # 庇の裏
    "v2_band": ("#dde3e7", 0.1, 0.6),        # 明るい板の腰壁
    "v2_wall": ("#b3b8bb", 0.0, 0.8),
    "v2_dark": ("#34383c", 0.0, 0.85),
    "v2_shutter": ("#9aa0a4", 0.1, 0.7),
    "mast": ("#f3f5f6", 0.05, 0.5),
    "paving": ("#6f7376", 0.0, 0.95),        # GPスクエアの舗装と同じ色
    "step": ("#a9aaa7", 0.0, 0.9),
    "lawn": ("#8f9a5c", 0.0, 1.0),
    "hedge": ("#55703c", 0.0, 1.0),
    "bin": ("#31b79d", 0.0, 0.6),
    "tower_pink": ("#cf2f7c", 0.0, 0.6),
    "v2_red": ("#c5242b", 0.0, 0.6),
}
FLAT = ("paving", "lawn")


# ── 札の画像 ──
def v_tag_png():
    im = Image.new("RGB", (128, 96), (197, 36, 43))
    d = ImageDraw.Draw(im)
    d.line([(6, 10), (122, 10)], fill="white", width=3)
    for x in (36, 92):
        d.text((x, 55), "V", font=font(56), fill="white", anchor="mm")
    return png(im)


def board_png():
    """赤い枠の案内板：黒い地にコースの形と、説明の行（字は描かない）"""
    w, h = 384, 448
    im = Image.new("RGB", (w, h), (197, 36, 43))
    d = ImageDraw.Draw(im)
    d.rectangle([14, 14, w - 15, 230], fill=(42, 44, 47))
    q = fillet([p[:2] for p in TRACK], [p[2] for p in TRACK])
    q = (q - q.min(0)) / np.ptp(q, axis=0).max()
    q = q * 280 + [52, 75]
    d.line([tuple(p) for p in q] + [tuple(q[0])], fill=(96, 170, 224), width=7, joint="curve")
    d.rectangle([140, 250, 244, h - 15], fill=(42, 44, 47))
    for x in (30, 262):
        for k in range(8):
            d.rectangle([x, 290 + 17 * k, x + 60 + (k * 23) % 34, 295 + 17 * k], fill=(244, 224, 224))
    for x, s in ((36, -1), (w - 36, 1)):
        d.ellipse([x - 16, 250, x + 16, 282], fill="white")
        d.line([(x - 8, 266), (x + 8, 266)], fill=(197, 36, 43), width=4)
        d.line([(x + s * 2, 259), (x + s * 8, 266), (x + s * 2, 273)], fill=(197, 36, 43), width=4)
    return png(im)


def tower_png():
    """エレベーターの塔の暗い面：白い矢じり2つ（実物の催しの名前は描かない）"""
    im = Image.new("RGB", (128, 512), (46, 48, 51))
    d = ImageDraw.Draw(im)
    for x in (34, 68):
        d.polygon([(x, 372), (x + 12, 372), (x + 28, 390), (x + 12, 408), (x, 408), (x + 16, 390)], fill="white")
    return png(im)


def materials(glb):
    m = lambda name, image: glb.material(name, image=image, mime="image/png", unlit=False, roughness=0.7)
    return {"v_tag": m("v_tag", v_tag_png()), "info_board": m("info_board", board_png()), "tower_face": m("tower_face", tower_png())}


OUT = lambda dd, dy: (1, 0)                # 広場の側を向く面
DOWN = lambda dd, dy: (0, -1)
UP = lambda dd, dy: (0, 1)


def picture(B, S, mat, s, d, y, uv=(0, 0, 1, 1)):
    """広場の側を向く画像の板（s の大きい側が、正面から見て左）"""
    B.textured_quad(mat, S.p(s[1], d, y[0]), S.p(s[0], d, y[0]), S.p(s[0], d, y[1]), S.p(s[1], d, y[1]), uv, S.n)


# ── 屋根の後ろの縁側と白い柱 ──
def roof_edge(B, S, roof_y):
    """roof_y(d)：大屋根の上面の高さ"""
    S.box(B, "v2_band", (S0 - 1.8, S1 + 1.0), DECK_D, DECK)
    S.box(B, "mast", (S0 - 1.8, S1 + 1.0), (DECK_D[1] - 0.12, DECK_D[1] + 0.1), (DECK[0] - 0.1, DECK[1] + 0.2))      # 縁のとい
    y0 = DECK[1]
    for s in BAYS:
        tube(B, "mast", S.p(s, MAST_D, y0 - 0.1), S.p(s, MAST_D, MAST_TOP - 0.6), 0.27, seg=10)
        cone(B, "mast", S.p(s, MAST_D, MAST_TOP - 0.6), 0.36, 0.75)
        tube(B, "mast", S.p(s, MAST_D, MAST_TOP), S.p(s, MAST_D, MAST_TOP + 0.9), 0.05, seg=4)
        hi = S.p(s, MAST_D, MAST_TOP - 0.75)
        tube(B, "mast", hi, S.p(s, 9.0, roof_y(9.0)), 0.09, seg=6)                       # 屋根の上を前へ引く棒
        for o in (-2.5, 2.5):                                                            # 縁へ下りる太い棒と、その受け
            if s + o - 0.45 < S0 - 1.8:
                continue                                                                 # 北西の端は、外側に縁がない
            tube(B, "mast", hi, S.p(s + o, DECK_D[1] - 0.35, y0 + 0.4), 0.16, seg=6)
            S.box(B, "mast", (s + o - 0.45, s + o + 0.45), (DECK_D[1] - 0.6, DECK_D[1] - 0.1), (y0, y0 + 0.4))


def cone(B, mat, base, r, h, seg=10):
    base = np.array(base)
    tip = base + [0, h, 0]
    a = 2 * np.pi * np.arange(seg + 1) / seg
    ring = base + r * np.stack([np.cos(a), np.zeros(seg + 1), np.sin(a)], 1)
    for p, q in zip(ring[:-1], ring[1:]):
        B.add(mat, [[p, q, tip]], (p + q) / 2 - base + [0, 0.3 * r, 0])
        B.add(mat, [[p, q, base]], [0, -1, 0])


def shrub(B, mat, base, r, h, seg=7):
    """丸く刈った低木（2段の輪と頂の点）"""
    base = np.array(base)
    a = 2 * np.pi * np.arange(seg + 1) / seg
    ring = lambda k, y: base + np.stack([k * r * np.cos(a), np.full(seg + 1, y * h), k * r * np.sin(a)], 1)
    lo, mid, hi = ring(0.85, 0.0), ring(1.0, 0.5), ring(0.6, 0.9)
    tip = base + [0, h, 0]
    for k in range(seg):
        out = (mid[k] + mid[k + 1]) / 2 - base
        B.quad(mat, lo[k], lo[k + 1], mid[k + 1], mid[k], out * [1, 0, 1])
        B.quad(mat, mid[k], mid[k + 1], hi[k + 1], hi[k], out * [1, 0, 1] + [0, 0.6 * r, 0])
        B.add(mat, [[hi[k], hi[k + 1], tip]], [0, 1, 0])


# ── 裏の面 ──
def facade(B, S):
    low = FLOOR - 0.8
    # 上の階：奥の壁・腰壁・庇
    S.run(B, "v2_wall", [(EDGE - 1.2, PARAPET[1] - 1.0), (EDGE - 1.2, DECK[0])], S0, S1, OUT)
    cut = TOWER_S[0] + 3.4                                                                                          # 塔より北西は、腰壁の上が窓の帯
    S.run(B, "glass", [(EDGE - 0.1, PARAPET[1]), (EDGE - 0.1, DECK[0])], S0, cut, OUT)
    for s in np.arange(S0 + 1.5, cut, 1.5125):
        S.box(B, "v2_band", (s - 0.05, s + 0.05), (EDGE - 0.1, EDGE), (PARAPET[1], DECK[0]))
    S.box(B, "v2_band", (S0, S1), (EDGE - 0.12, EDGE), PARAPET)
    S.run(B, "v2_concrete", [(EDGE - 1.2, PARAPET[1] - 1.0), (EDGE - 0.12, PARAPET[1] - 1.0)], S0, S1, UP)
    S.run(B, "v2_soffit", [(EDGE, PARAPET[0]), (COL_D, LINTEL_TOP)], S0, S1, DOWN)
    S.box(B, "v2_soffit", (S0, S1), (EDGE - 0.75, EDGE - 0.3), (PARAPET[0] - 0.55, PARAPET[0]))                      # 支柱の頭をつなぐ梁
    for s in np.arange(S0 + 1.5, S1, 1.5125):                                                                       # 腰壁の板の継ぎ目
        S.run(B, "v2_wall", [(EDGE + 0.01, PARAPET[0]), (EDGE + 0.01, PARAPET[1])], s - 0.025, s + 0.025, OUT)
    # 中の階：開口の上の梁、奥の斜めの面（客席の裏）と暗い壁
    S.box(B, "v2_concrete", (S0, S1), (COL_D - 0.5, COL_D), (OPEN_TOP, LINTEL_TOP))
    S.run(B, "v2_dark", [(WALL + 0.02, 46.0), (COL_D - 0.4, OPEN_TOP)], S0, S1, DOWN)
    S.run(B, "v2_dark", [(WALL + 0.02, low), (WALL + 0.02, 46.0)], S0, S1, OUT)
    S.box(B, "v2_concrete", (S0, S1), (WALL, COL_D + 0.1), (SIGN_Y[1] - 0.45, SIGN_Y[1] - 0.1))                      # 中の階の床
    B.railing("stair", S.f.w(S0, COL_D), S.f.w(S1, COL_D), SIGN_Y[1] - 0.1, SIGN_Y[1] - 0.1, height=1.1, every=1.5, rails=(0.4, 0.75, 1.1))
    for k, s in enumerate(BAYS):
        if not S0 < s < S1:
            continue
        # 角柱と丸柱を交互に、外へ傾いた支柱
        if k % 2:
            S.box(B, "v2_concrete", (s - 0.45, s + 0.45), (COL_D - 0.6, COL_D + 0.3), (low, LINTEL_TOP), "nobottom")
        else:
            tube(B, "v2_soffit", S.p(s, COL_D, low), S.p(s, COL_D, LINTEL_TOP), 0.34, seg=12)
        e = s + 0.75
        tube(B, "v2_soffit", S.p(e, COL_D + 0.45, SIGN_Y[1] - 0.4), S.p(e, EDGE - 0.5, PARAPET[0] - 0.5), 0.17, seg=8)
        S.box(B, "v2_soffit", (e - 0.14, e + 0.14), (COL_D, EDGE - 0.3), (PARAPET[0] - 0.85, PARAPET[0] - 0.5))
        # 客席の下の斜めの梁（開口の奥に見える）
        for o in (1.6, 4.4):
            beam(B, "v2_concrete", S.f.w(s + o, WALL + 0.05), S.f.w(s + o, COL_D - 0.4), 0.45, (45.1, 47.2), (45.9, 48.0))
        # 1階：シャッターと暗い入口
        a, b = s + 0.5, min(s + PITCH - 0.5, S1)
        if k % 3 == 1:
            S.run(B, "v2_dark", [(COL_D - 0.9, low), (COL_D - 0.9, 43.2)], a, b, OUT)
            S.box(B, "v2_red", (a, b), (COL_D - 0.9, COL_D - 0.8), (42.6, 43.2))
        else:
            S.run(B, "v2_shutter", [(COL_D - 0.9, low), (COL_D - 0.9, 44.2)], a, b, OUT)
            m = (a + b) / 2
            S.box(B, "v2_soffit", (m - 0.05, m + 0.05), (COL_D - 0.92, COL_D - 0.82), (FLOOR, 43.2))
    for s in (-87.0, -117.0, -44.5):                                                                                # 開口の中の黒い箱
        S.box(B, "black", (s - 3.2, s + 3.2), (COL_D - 1.2, COL_D - 0.6), (SIGN_Y[1], SIGN_Y[1] + 1.4))
    # 両端の小口
    for s, o in ((S0, -1), (S1, 1)):
        S.cap(B, "v2_concrete", Polygon([(WALL, low), (COL_D, low), (COL_D, LINTEL_TOP), (EDGE, PARAPET[0]), (EDGE, PARAPET[1]), (EDGE - 1.2, PARAPET[1]),
                                         (EDGE - 1.2, DECK[0]), (WALL, DECK[0])]), s, o)
    # 南東の端の、縦の筋の入った高い白い板
    S.box(B, "v2_band", (-13.5, S1 + 0.3), (EDGE, EDGE + 0.15), (PARAPET[0] - 0.3, DECK[0]))
    for s in np.arange(-13.0, S1, 0.9):
        S.run(B, "v2_wall", [(EDGE + 0.16, PARAPET[0] - 0.3), (EDGE + 0.16, DECK[0])], s - 0.03, s + 0.03, OUT)


def boards(B, S):
    """1階と中の階の境の看板（架空の名前。字がつぶれないように、画像のまん中だけを板の縦横比で切り出す）"""
    d = COL_D + 0.5
    h = SIGN_Y[1] - SIGN_Y[0]
    for (a, b), cell in BOARDS:
        S.box(B, "white_panel", (a, b), (d, d + 0.12), SIGN_Y)
        u0, v0, u1, v1 = signs.cell_uv(cell)
        part = min(1.0, (b - a) / h * signs.CELL_H / signs.CELL_W * 1.15)
        m = (u0 + u1) / 2
        picture(B, S, "signs", (a, b), d + 0.13, SIGN_Y, (m - (u1 - u0) * part / 2, v0, m + (u1 - u0) * part / 2, v1))
    for s in V_TAGS:
        S.box(B, "v2_red", (s - 0.75, s + 0.75), (COL_D + 0.35, COL_D + 0.43), (41.45, 42.55))
        picture(B, S, "v_tag", (s - 0.75, s + 0.75), COL_D + 0.44, (41.45, 42.55))


def towers(B, S):
    """エレベーターの白い塔と橋、庇から下がる白い箱、外階段3か所"""
    (a, b), dr = TOWER_S, TOWER_D
    base = min(S.g(s, d) for s in (a, b) for d in dr) - 0.5
    S.box(B, "tower", (a, b), dr, (base, TOWER_TOP), "nobottom")
    for y in np.arange(base + 1.5, TOWER_TOP - 0.3, 0.95):
        S.run(B, "seam", [(dr[1] + 0.01, y), (dr[1] + 0.01, y + 0.035)], a, b, OUT)
        for s, o in ((a - 0.01, -1), (b + 0.01, 1)):
            S.cap(B, "seam", Polygon([(dr[0], y), (dr[1], y), (dr[1], y + 0.035), (dr[0], y + 0.035)]), s, o)
    cut = b - 2.4                                                    # 正面から見て左に白い板、右に暗い面
    picture(B, S, "tower_face", (a, cut), dr[1] + 0.03, (FLOOR - 0.3, TOWER_TOP - 0.05))
    S.box(B, "tower_pink", (cut, b + 0.03), (dr[1], dr[1] + 0.04), (FLOOR + 2.4, FLOOR + 3.7))
    for s in (cut + 0.75, cut + 1.65):                 # 昇降機・車いすの白い札
        S.box(B, "white_panel", (s - 0.35, s + 0.35), (dr[1] + 0.04, dr[1] + 0.06), (FLOOR + 2.95, FLOOR + 3.6))
    S.box(B, "tower", (a, a + 3.4), (EDGE, dr[0]), (PARAPET[0] - 0.3, 53.2))
    S.box(B, "tower", *HANG)
    for a, b in STAIRS:
        g = S.g((a + b) / 2, STAIR_IN[0]) + LIFT
        stair_tower(B, S, a, b, STAIR_OUT, STAIR_IN, STAIR_LEVELS, g, every=0.9)
        S.box(B, "stair", (a, b), (EDGE, STAIR_IN[0]), (STAIR_LEVELS[-1] - 0.2, STAIR_LEVELS[-1]))


# ── 前の広場 ──
def forecourt(B, S):
    ring = lambda pts: Polygon([S.f.w(s, d) for s, d in pts])
    # 店先の通路と、北西へ上る道（GPスクエアの舗装につながる）
    pave = ring([(-190, WALL), (3.2, WALL), (3.2, 31.0), (-100, 34.5), (-104, 45.5), (-128, 46.0), (-160, 42.0), (-190, 41.0)])
    drape(B, "paving", pave, S.ground, LIFT - 0.03)
    # 広い石段（上の段から広場へ下りる）
    (a, b), d0, n, run = STEPS
    top = FLOOR + LIFT + 0.02
    end = max(S.g(s, d0 + n * run) for s in np.linspace(a, b, 14)) + LIFT + 0.04        # いちばん高い所に合わせる（地面が突き出ない）
    S.box(B, "step", (a, b), (28.5, d0), (top - 1.0, top), "nobottom")
    for k in range(n):
        y = top + (end - top) * (k + 1) / n
        S.box(B, "step", (a, b), (d0 + run * k, d0 + run * (k + 1)), (y - 1.0, y), "nobottom")
    B.railing("stair", S.f.w(b, d0), S.f.w(b, d0 + n * run), top, end, height=1.0, every=1.6, rails=(0.5, 1.0))
    (r0, r1), far = RAMP, d0 + n * run + 1.6
    low = max(S.g(s, far) for s in (r0, r1)) + LIFT
    mid = (r0 + r1) / 2
    beam(B, "step", S.f.w(mid, d0 - 0.4), S.f.w(mid, far), r1 - r0, (top - 1.5, low - 1.5), (top, low))
    for s in (r0 + 0.1, r1 - 0.1):
        B.railing("stair", S.f.w(s, d0 - 0.4), S.f.w(s, far), top, low, height=1.0, every=1.6, rails=(0.5, 1.0))
    # 植え込み：低い白い縁・芝・生け垣・丸い低木
    rng = np.random.default_rng(7)
    for s0, s1, front in BEDS:
        drape(B, "lawn", ring([(s0, 32.2), (s1, 32.2), (s1 - 1.5, front), (s0 + 1.5, front)]), S.ground, LIFT + 0.12)
        m = int(np.ceil((s1 - s0) / 3.0))
        for k in range(m):
            u0, u1 = s0 + (s1 - s0) * k / m, s0 + (s1 - s0) * (k + 1) / m
            ya, yb = S.g(u0, 32.1), S.g(u1, 32.1)
            beam(B, "white_panel", S.f.w(u0, 32.05), S.f.w(u1, 32.05), 0.3, (ya - 0.3, yb - 0.3), (ya + 0.6, yb + 0.6))
            if k in (0, m - 1):
                continue
            ya, yb = S.g(u0, front - 0.6), S.g(u1, front - 0.6)
            beam(B, "hedge", S.f.w(u0, front - 0.6), S.f.w(u1, front - 0.6), 0.9, (ya, yb), (ya + 0.75, yb + 0.75))
        for s in np.arange(s0 + 4, s1 - 3, 4.2):
            d = 35.0 + rng.uniform(-0.6, 0.6)
            p = S.p(s, d, S.g(s, d) + LIFT)
            shrub(B, "hedge", p, 0.62, 0.6)
    for s in BINS:                                                   # 青緑のごみ箱（2つ1組、上が丸い）
        for o in (-0.8, 0.8):
            y = S.g(s, 31.2) + LIFT
            body = Polygon([(30.7, y), (31.7, y), (31.7, y + 1.0), (31.55, y + 1.3), (31.2, y + 1.42), (30.85, y + 1.3), (30.7, y + 1.0)])
            a, b = s + o - 0.7, s + o + 0.7
            S.cap(B, "bin", body, a, -1)
            S.cap(B, "bin", body, b, 1)
            q = list(body.exterior.coords)
            c = np.array(body.centroid.coords[0])
            for p0, p1 in zip(q[:-1], q[1:]):
                want = (np.array(p0) + p1) / 2 - c
                S.run(B, "bin", [p0, p1], a, b, lambda dd, dy: tuple(want))
    for s in TABLES:                                                 # 白いテーブルと両わきの長いす
        y = S.g(s, 28.6) + LIFT
        S.box(B, "white_panel", (s - 0.9, s + 0.9), (28.2, 28.95), (y + 0.68, y + 0.74))
        for d in (27.7, 29.2):
            S.box(B, "white_panel", (s - 0.9, s + 0.9), (d, d + 0.27), (y + 0.4, y + 0.45))
        for e in (-0.6, 0.6):
            S.box(B, "white_panel", (s + e - 0.04, s + e + 0.04), (27.8, 29.4), (y + 0.3, y + 0.37))
            S.box(B, "white_panel", (s + e - 0.04, s + e + 0.04), (28.5, 28.65), (y, y + 0.68), "nobottom")
    (a, b), d = FENCE                                                # 金網（横の線だけを細かく）
    m = 8
    for k in range(m):
        u0, u1 = a + (b - a) * k / m, a + (b - a) * (k + 1) / m
        B.railing("stair", S.f.w(u0, d), S.f.w(u1, d), S.g(u0, d) + LIFT, S.g(u1, d) + LIFT, height=1.6, every=2.1, rails=(0.15, 0.4, 0.65, 0.9, 1.15, 1.4, 1.6), post=0.05)
    # 赤い枠の案内板（石段の南東のわき）
    s, d = -43.2, 39.6
    y = S.g(s, d) + LIFT
    S.box(B, "v2_red", (s - 1.5, s + 1.5), (d - 0.15, d), (y, y + 3.7), "nobottom")
    picture(B, S, "info_board", (s - 1.42, s + 1.42), d + 0.02, (y + 0.35, y + 3.62))


def build_v2_back(B_roof, B_base, frame, ground, roof_y):
    S = Space(frame, ground)
    roof_edge(B_roof, S, roof_y)
    facade(B_base, S)
    boards(B_base, S)
    towers(B_base, S)
    forecourt(B_base, S)
