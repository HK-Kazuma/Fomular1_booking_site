"""㉕ S 席の上のグループ席「S-BOX」：3段のボックス席（木の床・イス・テーブル・ベンチ・手すり・日よけ）。.glb に書き出す。

  python model_s_box.py   # → web/assets/models/s-box.glb、models.json に登録

公式のページ（ボックスの図・設備の表・完成予想の絵）と写真から：
  ・S 席の後ろの 10 列（奥行き 8m）を、3段のボックス席にしてある（pipeline/seats.py の BOX_ROWS。その列は席を作らず、
    段の高さを stands.json の section.box に残す）。段の床の高さは、元の列の段の上面（その段の後ろの端の列）
      1段目（前）… S-BOX M ワイド（幅 3.3m × 奥行き 1.6m）。前に 0.4m のコンクリートの縁
      2段目     … S-BOX L（3.3 × 2.4）と S-BOX M（2.2 × 2.4）。L 2つの所と M 3つの所を交互に
      3段目（後ろ）… S-BOX XL（3.3 × 3.6）。四隅の柱に日よけの幕（写真：茶色の柱と薄茶色の幕。XL だけ日よけあり）
    後ろの端は、スタンドの上の通路（トイレの建物の前）と同じ高さ
  ・ボックスは2つ（2段目の M は3つ）ごとに、前の段から後ろの通路まで上る階段（完成予想の絵）。
    スタンドの段が 0.8m ずれる所（D と E の境）も階段
  ・段の前の面は白いコンクリートの壁。ボックスの前と横に手すり（写真：亜鉛めっきの管）、前の手すりにボックスの番号の札
  ・設備（公式の表・図）：
      XL … イス 8（左右の列に 4 脚ずつ内向き）、ベンチ（2人用。後ろ）、テーブル 4（まん中の列）
      L  … イス 6（左右に 3 脚ずつ）、ベンチ（後ろ）、テーブル 2（まん中）
      M  … イス 6（後ろに 2・左右に 2 ずつ）、テーブル 1
      M ワイド … イス 6（後ろに 4・左右の端に 1 ずつ）、テーブル 2（前）
    イスは木の板の座面と背もたれに黒い枠、テーブルは灰色の天板に黒い脚（写真）
"""
import io
import json

import numpy as np
from PIL import Image, ImageDraw

import config as C
import signs
from blender_ref import Ground
from glb import Builder, Glb, srgb_to_linear

MODEL_ID = "s-box"
NAME = "S席のグループ席 S-BOX（3段のボックス・イス・テーブル・手すり・日よけ）"
STAND = "S"
NEAR = 900

ROW_D = C.ROW_DEPTH
LEDGE = 0.4                 # 1段目の前のコンクリートの縁
TIERS = [("MW", 1.6), ("LM", 2.4), ("XL", 3.6)]   # 段ごとのボックスの種類と奥行き（前から）
BOX_W = 3.3                 # XL・L・M ワイドの幅
M_W = 2.2                   # M の幅
STAIR_W = 1.2               # 階段の幅
STEP_D = 0.4                # 階段の1段の奥行き
RAIL_H = 1.05
SAIL_POLE = (2.7, 3.3)      # 日よけの柱の高さ（前・後ろ。床から）
FLOOR_T = 0.08              # 木の床の厚さ（白い台の上）

COLORS = {
    "concrete": ("#d9dad6", 0.0, 0.92),      # 段の壁・台（完成予想の絵：白いコンクリート）
    "step": ("#c9cac5", 0.0, 0.95),          # 階段の段
    "galv": ("#b7bdc1", 0.6, 0.4),           # 手すり（亜鉛めっき）
    "frame": ("#1f2225", 0.3, 0.5),          # イス・テーブル・ベンチの黒い枠
    "wood": ("#8a5a3a", 0.0, 0.7),           # イスの座面・背もたれ（木の板）
    "table": ("#6f7276", 0.1, 0.5),          # テーブルの天板（灰色）
    "pole": ("#6b4a35", 0.2, 0.6),           # 日よけの柱（写真：茶色）
    "sail": ("#c4a173", 0.0, 0.85),          # 日よけの幕（薄茶色）
    "sail_under": ("#f2dcae", 0.0, 0.9),     # 幕の裏（下から見ると日が透けて明るい）
    "sign_back": ("#1a1c1f", 0.0, 0.7),
}


# ── 画像 ──
def jpeg(im, q=85):
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=q)
    return buf.getvalue()


def deck_png():
    """木の床（明るい橙色がかった茶色の板。写真）：1 枚で 1.2m 四方、板は 0.15m ごと"""
    w = 256
    rng = np.random.default_rng(4)
    img = np.zeros((w, w, 3))
    base = np.array([196, 128, 74])
    for k in range(8):
        tone = base + rng.normal(0, 7, 3)
        img[k * 32:(k + 1) * 32] = tone
        img[k * 32:k * 32 + 2] = base * 0.55                       # 板の継ぎ目
    img += rng.normal(0, 3, (w, w, 1))
    return jpeg(Image.fromarray(img.clip(0, 255).astype(np.uint8)), 85)


LABEL_PX = (192, 96)
LABEL_COLS = 8


def label_atlas(labels):
    """ボックスの番号の札：黒地に白い「S-BOX」（S は赤）と番号（写真の札）"""
    w, h = LABEL_PX
    rows = (len(labels) + LABEL_COLS - 1) // LABEL_COLS
    img = Image.new("RGB", (w * LABEL_COLS, h * rows), "#1a1c1f")
    d = ImageDraw.Draw(img)
    f1, f2 = signs.font(30), signs.font(34)
    for i, text in enumerate(labels):
        x, y = (i % LABEL_COLS) * w, (i // LABEL_COLS) * h
        d.text((x + 14, y + 8), "S", font=f1, fill="#e8323c")
        sw = d.textlength("S", font=f1)
        d.text((x + 14 + sw, y + 8), "-BOX", font=f1, fill="#ffffff")
        d.text((x + 14, y + 46), text, font=f2, fill="#ffffff")
    return jpeg(img, 88), rows


def label_uv(i, rows):
    w, h = LABEL_PX
    c, r = i % LABEL_COLS, i // LABEL_COLS
    W, H = w * LABEL_COLS, h * rows
    return ((c * w + 2) / W, (r * h + 2) / H, ((c + 1) * w - 2) / W, ((r + 1) * h - 2) / H)


# ── スタンドの座標 ──
class Frame:
    """S 席の平面の座標：s＝スタンドの長い向き（A の端から I の端へ）、b＝最前列の線から後ろへ"""

    def __init__(self, stand):
        secs = stand["sections"]
        s0 = secs[0]
        self.u = np.array(s0["u"])                  # エリアの中の席の向き（A の側へ）
        self.a = -self.u
        self.v = np.array(s0["v"])
        o = np.array(s0["origin"])[[0, 2]]
        self.G = o + self.u * s0["width"]           # A の端の最前列の角
        self.secs = []
        for sec in secs:
            so = float((np.array(sec["origin"])[[0, 2]] - self.G) @ self.a)
            box = sec["box"]
            tops = [float(np.mean(t)) for t in box["rowTops"]]
            self.secs.append({"id": sec["id"], "s": (so - sec["width"], so), "b0": box["fromRow"] * ROW_D,
                              "front_top": float(np.mean(sec["rowTops"][-1])), "tops": tops})
        self.length = self.secs[-1]["s"][1]

    def at(self, s, b):
        return self.G + self.a * s + self.v * b

    def sec(self, s):
        for x in self.secs:
            if s < x["s"][1]:
                return x
        return self.secs[-1]


# ── 家具 ──
def chair(B, c, f, y):
    """イス：木の座面と背もたれ、黒い左右の枠（脚）。f＝座った人が向く向き"""
    c, f = np.asarray(c, dtype=np.float64), np.asarray(f, dtype=np.float64) / np.linalg.norm(f)
    r = np.array([-f[1], f[0]])
    for sd in (-0.2, 0.2):
        q = c + r * sd + f * 0.19                                   # 前の脚
        B.box("frame", [q[0], y + 0.22, q[1]], (0.03, 0.44, 0.03), (r[0], r[1]), "nobottom")
        q = c + r * sd - f * 0.2                                    # 後ろの脚（背もたれの枠まで）
        B.box("frame", [q[0], y + 0.45, q[1]], (0.03, 0.9, 0.03), (r[0], r[1]), "nobottom")
    B.box("wood", [c[0], y + 0.46, c[1]], (0.44, 0.04, 0.44), (r[0], r[1]))
    q = c - f * 0.2
    B.box("wood", [q[0], y + 0.75, q[1]], (0.38, 0.26, 0.025), (r[0], r[1]))


def table(B, c, y, size=(0.6, 0.6), f=(1.0, 0.0)):
    c, f = np.asarray(c, dtype=np.float64), np.asarray(f, dtype=np.float64)
    B.box("table", [c[0], y + 0.71, c[1]], (size[0], 0.035, size[1]), f)
    B.box("frame", [c[0], y + 0.36, c[1]], (0.06, 0.7, 0.06), f, "nobottom")
    for g in (f, np.array([-f[1], f[0]])):
        B.box("frame", [c[0], y + 0.025, c[1]], (0.5, 0.05, 0.05), g, "nobottom")


def bench(B, c, f, y, width=1.2):
    """2人用のベンチ（背もたれつき）"""
    c, f = np.asarray(c, dtype=np.float64), np.asarray(f, dtype=np.float64) / np.linalg.norm(f)
    r = np.array([-f[1], f[0]])
    for sd in (-width / 2 + 0.03, width / 2 - 0.03):
        q = c + r * sd
        B.box("frame", [q[0], y + 0.23, q[1]], (0.03, 0.46, 0.44), (r[0], r[1]), "nobottom")
    B.box("wood", [c[0], y + 0.46, c[1]], (width, 0.05, 0.44), (r[0], r[1]))
    q = c - f * 0.2
    B.box("wood", [q[0], y + 0.72, q[1]], (width, 0.32, 0.03), (r[0], r[1]))


# ボックスの中の物：(種類, x（左の端から）, y（前の端から）, 向き) 。向き：F＝前（コース）、L＝左へ、R＝右へ、
# FL・FR＝斜め。x・y は m（ボックスの図から）
FURNITURE = {
    "XL": [("bench", 1.65, 3.25, "F")] + [("table", 1.65, y, None) for y in (0.75, 1.4, 2.05, 2.7)] +
          [("chair", 0.85, y, "R") for y in (0.75, 1.4, 2.05, 2.7)] + [("chair", 2.45, y, "L") for y in (0.75, 1.4, 2.05, 2.7)],
    "L": [("bench", 1.65, 2.05, "F"), ("table", 1.35, 1.0, None), ("table", 1.95, 1.0, None)] +
         [("chair", 0.75, y, "R") for y in (0.45, 1.0, 1.55)] + [("chair", 2.55, y, "L") for y in (0.45, 1.0, 1.55)],
    "M": [("chair", 0.8, 1.95, "F"), ("chair", 1.4, 1.95, "F"), ("table", 1.1, 1.05, None),
          ("chair", 0.45, 1.25, "R"), ("chair", 0.45, 0.6, "R"), ("chair", 1.75, 1.25, "L"), ("chair", 1.75, 0.6, "FL")],
    "MW": [("chair", x, 1.2, "F") for x in (0.75, 1.35, 1.95, 2.55)] + [("table", 1.35, 0.5, None), ("table", 1.95, 0.5, None),
           ("chair", 0.4, 0.45, "R"), ("chair", 2.9, 0.45, "L")],
}
SIZE = {"XL": (BOX_W, 3.6), "L": (BOX_W, 2.4), "M": (M_W, 2.4), "MW": (BOX_W, 1.6)}
LABEL = {"XL": "XL", "L": "L", "M": "M", "MW": "MW"}


def layout(F):
    """段ごとの並び：[(s0, s1, 種類)]。種類は "stair"・"plain"（台だけ）・ボックスの種類。
    段のずれる所（D と E の境）に階段を置き、そこから両側へ「ボックス2つ（2段目は L 2つか M 3つ）・階段」をくり返す"""
    edges = [x["s"][0] for x in F.secs[1:]]
    shift = next(e for e, a, b in zip(edges, F.secs, F.secs[1:]) if abs(a["b0"] - b["b0"]) > 0.1)
    st0, st1 = shift - STAIR_W / 2, shift + STAIR_W / 2
    group = 2 * BOX_W
    out = {k: [] for k, _ in TIERS}
    out_stairs = [(st0, st1)]
    for direction in (-1, 1):
        pos = st0 if direction < 0 else st1
        limit = 0.0 if direction < 0 else F.length
        g = 0
        while True:
            room = (pos - limit) * -direction
            if room < BOX_W:
                if room > 0.05:
                    for k, _ in TIERS:
                        out[k].append((min(pos, limit), max(pos, limit), "plain"))
                break
            n = 2 if room >= group else 1
            a, b = (pos - n * BOX_W, pos) if direction < 0 else (pos, pos + n * BOX_W)
            for k, _ in TIERS:
                if k == "LM":
                    if n == 2 and g % 2 == 1:
                        out[k] += [(a + i * M_W, a + (i + 1) * M_W, "M") for i in range(3)]
                    else:
                        out[k] += [(a + i * BOX_W, a + (i + 1) * BOX_W, "L") for i in range(n)]
                else:
                    out[k] += [(a + i * BOX_W, a + (i + 1) * BOX_W, k) for i in range(n)]
            pos = a if direction < 0 else b
            g += 1
            room = (pos - limit) * -direction
            if room >= STAIR_W + BOX_W:
                s0, s1 = (pos - STAIR_W, pos) if direction < 0 else (pos, pos + STAIR_W)
                out_stairs.append((s0, s1))
                pos = s0 if direction < 0 else s1
    for k in out:
        out[k].sort()
    return out, sorted(out_stairs)


def build():
    stands = json.loads((C.OUT / "stands.json").read_text(encoding="utf-8"))
    stand = next(s for s in stands if s["id"] == STAND)
    F = Frame(stand)
    ground = Ground()
    B = Builder(up=("deck",))
    tiers, stairs = layout(F)

    def tier_geom(sec, t):
        """段 t の前の端・後ろの端（b）と床の高さ（後ろの端の列の段の上面）"""
        b = sec["b0"] + LEDGE
        for k, (_, depth) in enumerate(TIERS):
            b0, b1 = b, b + depth
            if k == t:
                row = min(len(sec["tops"]) - 1, int((b1 - sec["b0"]) / ROW_D - 1e-6))
                return b0, b1, sec["tops"][row]
            b = b1

    def block(s0, s1, b0, b1, top, mat="concrete", top_mat=None):
        """白い台：平面の (s0..s1, b0..b1) を地面の下から top まで"""
        corners = [F.at(s0, b0), F.at(s1, b0), F.at(s1, b1), F.at(s0, b1)]
        g = min(float(ground.surface(*p)) for p in corners) - 0.4
        B.hexa(mat, [[p[0], g, p[1]] for p in corners], [[p[0], top, p[1]] for p in corners], top_mat)

    def rail(s0, b0, s1, b1, y0, y1):
        B.railing("galv", F.at(s0, b0), F.at(s1, b1), y0, y1, height=RAIL_H, every=1.1, rails=(0.5, RAIL_H), post=0.045, tube=0.045)

    front = -F.v                                    # コースの向き
    labels, label_spots = [], []
    counts = {}
    n_chairs = 0
    for t, (kind, depth) in enumerate(TIERS):
        for s0, s1, k in tiers[kind]:
            sec = F.sec((s0 + s1) / 2)
            b0, b1, top = tier_geom(sec, t)
            prev_top = sec["front_top"] if t == 0 else tier_geom(sec, t - 1)[2]
            if t == 0:
                block(s0, s1, sec["b0"], b0, top)           # 前の縁
            block(s0, s1, b0, b1, top - FLOOR_T)
            if k == "plain":
                rail(s0, b0, s1, b0, top - FLOOR_T, top - FLOOR_T)
                continue
            # 木の床（板は s の向き）
            P = [F.at(s0, b0), F.at(s1, b0), F.at(s1, b1), F.at(s0, b1)]
            B.textured_quad("deck", *[[p[0], top, p[1]] for p in P], (s0 / 1.2, b0 / 1.2, s1 / 1.2, b1 / 1.2), [0, 1, 0])
            # 前と左右の手すり（となりのボックスとの境・階段の側）
            rail(s0, b0 + 0.05, s1, b0 + 0.05, top, top)
            rail(s0 + 0.03, b0, s0 + 0.03, b1, top, top)
            rail(s1 - 0.03, b0, s1 - 0.03, b1, top, top)
            # 家具（ボックスの図の位置。x は左（コースを向いて）＝ s の大きい側から）
            w, d = SIZE[k]
            right = -F.a                            # コースを向いて右（s の小さい側）
            turn = {"F": front, "L": F.a, "R": right, "FL": (front + F.a) / np.sqrt(2), "FR": (front + right) / np.sqrt(2)}
            for what, x, y, face in FURNITURE[k]:
                c = F.at(s1 - x * (s1 - s0) / w, b0 + y)
                if what == "chair":
                    chair(B, c, turn[face], top)
                    n_chairs += 1
                elif what == "table":
                    table(B, c, top, f=F.a)
                else:
                    bench(B, c, turn[face], top)
            counts[k] = counts.get(k, 0) + 1
            labels.append(f"{LABEL[k]}-{counts[k]:02d}")
            label_spots.append((F.at((s0 + s1) / 2, b0 + 0.05), top))
            # 日よけ（XL だけ）：四隅の柱と、ねじれた幕（ふちは内側へたるむ）
            if k == "XL":
                corners = [(s0 + 0.08, b0 + 0.12), (s1 - 0.08, b0 + 0.12), (s1 - 0.08, b1 - 0.1), (s0 + 0.08, b1 - 0.1)]
                heights = [SAIL_POLE[0] + 0.25, SAIL_POLE[0] - 0.2, SAIL_POLE[1] - 0.25, SAIL_POLE[1] + 0.25]
                tips = []
                for (cs, cb), h in zip(corners, heights):
                    p = F.at(cs, cb)
                    B.box("pole", [p[0], top + h / 2, p[1]], (0.08, h, 0.08), F.a, "nobottom")
                    tips.append(np.array([p[0], top + h - 0.05, p[1]]))
                sail(B, tips)
            # 段の前の壁は台の面（block）。前の段との段差がないときは何もしない
            del prev_top
    # 階段：前の段（最後の列の上面）から後ろの通路まで、まっすぐ上る
    for s0, s1 in stairs:
        sec = F.sec((s0 + s1) / 2)
        b_end = sec["b0"] + LEDGE + sum(dp for _, dp in TIERS)
        y0, y1 = sec["front_top"], tier_geom(sec, len(TIERS) - 1)[2]
        n = int(round((b_end - sec["b0"]) / STEP_D))
        for i in range(n):
            ba, bb = sec["b0"] + i * STEP_D, sec["b0"] + (i + 1) * STEP_D
            block(s0, s1, ba, bb, y0 + (y1 - y0) * (i + 1) / n, "step")
    # ボックスの番号の札（前の手すりのまん中、コースの側）
    atlas, rows = label_atlas(labels)
    r = F.a
    for i, (p, top) in enumerate(label_spots):
        q = p + front * 0.04
        a, b = q + r * 0.3, q - r * 0.3
        y0, y1 = top + 0.45, top + 0.75
        B.box("sign_back", [p[0], (y0 + y1) / 2, p[1]], (0.62, 0.32, 0.03), r)
        B.textured_quad("labels", [a[0], y0, a[1]], [b[0], y0, b[1]], [b[0], y1, b[1]], [a[0], y1, a[1]], label_uv(i, rows),
                        [front[0], 0, front[1]])

    glb = Glb()
    mats = {k: glb.material(k, srgb_to_linear(c), metallic=m, roughness=rr) for k, (c, m, rr) in COLORS.items()}
    mats["deck"] = glb.material("deck", image=deck_png(), roughness=0.75, unlit=False)
    mats["labels"] = glb.material("labels", image=atlas, roughness=0.6, unlit=False)
    tri = B.triangle_count()
    B.rename(mats)
    B.to_glb(glb, MODEL_ID)
    return glb, tri, {"boxes": counts, "chairs": n_chairs, "stairs": len(stairs), "length": F.length}


def sail(B, tips, n=6, sag=0.22):
    """四隅 tips（3D・前左・前右・後右・後左）に張った幕：両面、ふちは内側へ sag だけたるむ"""
    P = np.array(tips)
    c = P.mean(0)
    grid = np.zeros((n + 1, n + 1, 3))
    for i in range(n + 1):
        for j in range(n + 1):
            u, v = i / n, j / n
            p = (P[0] * (1 - u) * (1 - v) + P[1] * u * (1 - v) + P[2] * u * v + P[3] * (1 - u) * v)
            # ふちほど中心へ引く（四隅は動かさない）
            pull = sag * (np.sin(np.pi * u) * (1 - abs(2 * v - 1)) ** 4 + np.sin(np.pi * v) * (1 - abs(2 * u - 1)) ** 4)
            d = c - p
            d[1] = 0
            grid[i, j] = p + d / max(np.linalg.norm(d), 1e-6) * pull - np.array([0, 0.08 * np.sin(np.pi * u) * np.sin(np.pi * v), 0])
    for i in range(n):
        for j in range(n):
            q = [grid[i, j], grid[i + 1, j], grid[i + 1, j + 1], grid[i, j + 1]]
            B.quad("sail", *q, [0, 1, 0])
            B.quad("sail_under", *q, [0, -1, 0])


def register():
    path = C.OUT / "models" / "models.json"
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"models": []}
    entry = {"id": MODEL_ID, "name": NAME, "file": f"{MODEL_ID}.glb", "near": NEAR}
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
    path.write_text(text + "\n", encoding="utf-8")


def main():
    glb, tri, info = build()
    out = C.OUT / "models" / f"{MODEL_ID}.glb"
    out.parent.mkdir(parents=True, exist_ok=True)
    glb.write(out)
    register()
    print(f"{NAME}: 三角形 {sum(tri.values())}（{', '.join(f'{k} {v}' for k, v in tri.items())}）")
    print(f"ボックス {info['boxes']}  イス {info['chairs']}脚  階段 {info['stairs']}  スタンドの長さ {info['length']:.1f}m  "
          f"{out}  {out.stat().st_size // 1024}KB")


if __name__ == "__main__":
    main()
