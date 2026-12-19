"""㉒ GPスクエア（グランドスタンドの裏の広場）：広場の舗装・GPエントランスの屋根・赤い屋根の通路・
北西の建物・ステージとテント。.glb に書き出す。

  python model_gp_square.py   # → web/assets/models/gp-square.glb、models.json に登録（OSM の箱と差し替わる）

航空写真（国土地理院）・OSM・写真（かずまの参考写真、2026-12-19）から：
  広場 …… グランドスタンドの裏から GPエントランスの屋根まで、一面のアスファルト（写真では濃い灰色・継ぎ目が少しある）
  GPエントランス … 広場の北の端の入口のゲート（弓なりの屋根・コースの形と SUZUKA CIRCUIT の看板・旗・赤い札）と、
           東どなりの2階建ての建物。形と寸法の出どころは gp_gate.py
  赤い屋根の通路 … ゲートの西の端から北の道路の手前へ下る、幅 約3m・長さ 約30m の屋根つきの通路（OSM の 466813348、航空写真の桃色の屋根）。
           赤い舗装、細い柱、東側の路面に赤白のしま、西側に白い柵。屋根の高さ（約2.4m）はゲートの写真から（gp_gate.py と同じカメラ）
  北西の建物 … 広場の北西の、白い平らな屋根の建物（航空写真。用途は不明なので形だけ）。パドックトンネルの入口は vip_suite.py（V1 の後ろ）
  ステージとテント … 広場の西に赤いステージ（トラスの枠）、白い三角屋根のテントの列（イベントの日の形。名前は描かない）
位置と寸法は写真からの目分量（推定）。看板の文字は、場所の名前（SUZUKA CIRCUIT・GPエントランス）だけ。
"""
import json

import numpy as np
from PIL import Image, ImageDraw
from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union

import config as C
from blender_ref import Ground
from gp_gate import COLORS as GATE_COLORS, EDGE_TOP, beam, build_gate, tube
from glb import Builder, Glb, srgb_to_linear
from labels import font, png
from model_stand_front import LIFT
from model_turn1 import drape

MODEL_ID = "gp-square"
NAME = "GPスクエア（広場・GPエントランス・赤い屋根の通路・ステージ）"
NEAR = 1500                 # ルートを上空から見ても出るように、遠めから読む

CANOPY_W, CANOPY_E = "466560669", "466560667"   # GPエントランスの屋根（東は別の建物：gp_gate.py）
RAMP = "466813348"                              # 赤い屋根の通路
TUNNEL_STAIRS, TUNNEL_SIDE, TUNNEL_SMALL = "466813346", "466813347", "466889596"
REPLACES = [CANOPY_W, CANOPY_E, RAMP, TUNNEL_STAIRS, TUNNEL_SIDE, TUNNEL_SMALL]

# 広場（グランドスタンドの裏の線から 4m、北は GPエントランスの屋根の下まで、東は駐車場の手前まで）
PLAZA = [(668, -146), (684, -166), (700, -176), (712, -186), (738, -188), (760, -196), (776, -202), (792, -194), (800, -170),
         (800, -130), (793, -84), (798, -45), (796, -16), (783, -12), (770, -21), (757, -37), (744, -44), (731, -62), (700, -102)]
# 北西の建物の前（広場から続く舗装。通路との間は芝の斜面）
PLAZA_NW = [(688, -192), (700, -176), (710, -184), (708.5, -206), (703, -206), (692, -201)]
# ゲートの外（北）の舗装：道路からゲートまでの灰色のアスファルト（航空写真から）
PLAZA_OUT = [(712, -186), (714.6, -190), (716.9, -192), (720.9, -201.3), (728.4, -218.6), (725.4, -220), (723.8, -226), (727, -229.5), (735, -230), (741, -229), (743.5, -222), (740.5, -212),
             (738.8, -202), (740, -196), (746, -194), (752, -195), (760, -199), (766, -198), (757, -186), (738, -183)]
# 赤い屋根の通路：屋根の西の縁と東の縁（航空写真から。ゲートの下 → 道路の手前）
PASSAGE_W = [(714.3, -190.6), (715.5, -196.3), (725.67, -219.7)]
PASSAGE_E = [(717.1, -191.8), (721.1, -201.1), (728.65, -218.8)]
PASSAGE_H = 2.35            # 床のまん中から屋根の下まで
ZEBRA = [(0.07, 0.32), (0.68, 0.86)]          # 東側の路面の赤白のしま（通路の長さの割合。航空写真の白い点の列）
# 北西の建物（航空写真の白い屋根の角と高さ）
NW_HOUSE = [(689.0, -218.5), (703.3, -215.5), (699.5, -196.8), (685.2, -199.5)]
NW_HOUSE_H = 6.0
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
    "passage": ("#8f423e", 0.0, 0.9),       # 赤い舗装
    "passage_roof": ("#c4606c", 0.0, 0.6),  # 通路の屋根（上）
    "passage_under": ("#a3483f", 0.0, 0.8),
    "passage_rim": ("#8e2445", 0.1, 0.5),   # 屋根の縁
    "passage_post": ("#59646e", 0.3, 0.5),
    "rail": ("#8d9396", 0.4, 0.5),
    "white": ("#f1f2ef", 0.0, 0.8),
    "red": ("#c5242b", 0.1, 0.6),
    "truss": ("#3b3f43", 0.4, 0.5),
    "tent": ("#f4f4f1", 0.0, 0.85),
    "flag": ("#f2f2f2", 0.0, 0.9),
    **GATE_COLORS,
}
FLAT = ("asphalt", "asphalt2", "passage")


# ── 画像（文字の札） ──
def gate_label_png():
    """入口の赤い札の白い字（透明な地）：GPエントランス／GP Entrance"""
    w, h = 704, 128
    im = Image.new("RGBA", (w, h), (255, 255, 255, 0))
    d = ImageDraw.Draw(im)
    for text, f, y in (("GPエントランス", font(58, True), 50), ("GP Entrance", font(27), 99)):
        d.text((w / 2, y), text, font=f, fill=(255, 255, 255, 255), anchor="mm")
    return png(im)


def info_png():
    """案内所の「？」の印（濃い灰色に白い丸）"""
    im = Image.new("RGB", (128, 128), (58, 64, 70))
    d = ImageDraw.Draw(im)
    d.ellipse([14, 14, 114, 114], fill=(240, 241, 240))
    d.text((64, 66), "?", font=font(92), fill=(58, 64, 70), anchor="mm")
    return png(im)


# ── 形 ──
def plaza(B, ground):
    """広場のアスファルト。12m ごとの継ぎ目の帯（写真で見える舗装の継ぎ目）"""
    poly = unary_union([Polygon(PLAZA).buffer(0), Polygon(PLAZA_NW).buffer(0), Polygon(PLAZA_OUT).buffer(0)])
    poly = poly.difference(Polygon([*PASSAGE_W, *PASSAGE_E[::-1]]).buffer(0.3, join_style="mitre"))      # 通路の床の下は切り抜く
    poly = max(getattr(poly, "geoms", [poly]), key=lambda p: p.area)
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


def red_passage(B, ground):
    """赤い屋根の通路：斜面に沿って下る赤い床、左右の細い柱と横梁、縁の丸い薄い屋根、西の白い柵、東の路面の赤白のしま"""
    west, east = LineString(PASSAGE_W), LineString(PASSAGE_E)
    at = lambda line, f: np.array(line.interpolate(f, normalized=True).coords[0])
    surf = lambda p: float(ground.surface(*p))
    n = 30
    fs = np.linspace(0, 1, n + 1)
    W, E = [at(west, f) for f in fs], [at(east, f) for f in fs]
    side = [(e - w) / np.linalg.norm(e - w) for w, e in zip(W, E)]      # 西 → 東
    # 床は左右の地面の高さに合わせる（まん中の地面が高い所は、その分を足す）。東の縁は路面（地面 + LIFT）から 12cm 上がる
    FW, FE = W, [e + s * 0.35 for e, s in zip(E, side)]
    yw, ye = [], []
    for w, e in zip(FW, FE):
        a, b = surf(w) + LIFT, surf(e) + LIFT + 0.12
        bump = max(surf(w + (e - w) * k) + LIFT - (a + (b - a) * k) for k in (0.25, 0.5, 0.75))
        yw.append(a + max(0.0, bump))
        ye.append(b + max(0.0, bump))
    # 屋根は左右は水平、長さ方向はなめらかな坂
    roof = np.poly1d(np.polyfit(fs, [(a + b) / 2 for a, b in zip(yw, ye)], 2)) + PASSAGE_H
    for k in range(n):
        a0, a1, b0, b1 = FW[k], FW[k + 1], FE[k], FE[k + 1]
        s = side[k]
        B.quad("passage", [a0[0], yw[k], a0[1]], [a1[0], yw[k + 1], a1[1]], [b1[0], ye[k + 1], b1[1]], [b0[0], ye[k], b0[1]], [0, 1, 0])
        B.quad("passage_under", [b0[0], ye[k] - 0.5, b0[1]], [b1[0], ye[k + 1] - 0.5, b1[1]], [b1[0], ye[k + 1], b1[1]], [b0[0], ye[k], b0[1]],
               [s[0], 0, s[1]])
        # 西の縁石と白い柵
        w0, w1 = a0 - s * 0.15, a1 - s * 0.15
        beam(B, "concrete", w0, w1, 0.3, (yw[k] - 0.5, yw[k + 1] - 0.5), (yw[k] + 0.2, yw[k + 1] + 0.2))
        B.railing("white", w0, w1, yw[k] + 0.2, yw[k + 1] + 0.2, height=1.1, every=0.5, rails=(0.1, 1.1), post=0.035)
        # 屋根
        y0, y1 = roof(fs[k]), roof(fs[k + 1])
        c0, c1, d0, d1 = W[k], W[k + 1], E[k], E[k + 1]
        B.quad("passage_roof", [c0[0], y0 + 0.12, c0[1]], [c1[0], y1 + 0.12, c1[1]], [d1[0], y1 + 0.12, d1[1]], [d0[0], y0 + 0.12, d0[1]], [0, 1, 0])
        B.quad("passage_under", [c0[0], y0, c0[1]], [c1[0], y1, c1[1]], [d1[0], y1, d1[1]], [d0[0], y0, d0[1]], [0, -1, 0])
        for p, q in ((c0, c1), (d0, d1)):
            tube(B, "passage_rim", [p[0], y0 + 0.06, p[1]], [q[0], y1 + 0.06, q[1]], 0.08, seg=8)
    for k in (0, n):                               # 南北の端の縁と、床の端
        y = roof(fs[k]) + 0.06
        tube(B, "passage_rim", [W[k][0], y, W[k][1]], [E[k][0], y, E[k][1]], 0.08, seg=8)
        d = (W[0] - W[1]) if k == 0 else (W[n] - W[n - 1])
        B.quad("passage_under", [FW[k][0], yw[k] - 0.5, FW[k][1]], [FE[k][0], ye[k] - 0.5, FE[k][1]], [FE[k][0], ye[k], FE[k][1]],
               [FW[k][0], yw[k], FW[k][1]], [d[0], 0, d[1]])
    # 柱と横梁（約3.6m おき）
    for f in np.linspace(0.03, 0.97, 9):
        a, b = at(west, f), at(east, f)
        s = (b - a) / np.linalg.norm(b - a)
        y = float(roof(f))
        a, b = a + s * 0.4, b - s * 0.4
        for p in (a, b):
            tube(B, "passage_post", [p[0], surf(p) - 0.2, p[1]], [p[0], y - 0.1, p[1]], 0.05, seg=8)
        beam(B, "passage_post", a - s * 0.3, b + s * 0.3, 0.1, (y - 0.14,) * 2, (y,) * 2)
    # 東側の路面のしま（長さ約1m ずつ、斜めに切った赤と白）
    edge = LineString(FE)
    for f0, f1 in ZEBRA:
        m = int(round((f1 - f0) * edge.length))
        for k in range(m):
            p, q = at(edge, f0 + (f1 - f0) * k / m), at(edge, f0 + (f1 - f0) * (k + 1) / m)
            t = q - p
            o = np.array([-t[1], t[0]]) / np.linalg.norm(t)
            o = o if o @ side[0] > 0 else -o
            quad = [p + o * 0.3, q + o * 0.3, q + o * 1.0 + t * 0.4, p + o * 1.0 + t * 0.4]
            drape(B, "red" if k % 2 else "white", Polygon(quad), ground, LIFT + 0.04)
    return float(roof(0.0)) + 0.12


def nw_house(B, ground):
    """広場の北西の建物：コンクリートの箱に白い平らな屋根、広場の側に窓の帯"""
    poly = Polygon(NW_HOUSE)
    gs = [float(ground.surface(*p)) for p in NW_HOUSE]
    top = max(gs) + NW_HOUSE_H
    B.prism("concrete", "roof_under", poly, min(gs) - 0.3, top)
    B.prism("roof_under", "roof_under", poly.buffer(0.3, join_style="mitre"), top, top + 0.35)
    a, b = np.array(NW_HOUSE[2]), np.array(NW_HOUSE[3])
    d = (b - a) / np.linalg.norm(b - a)
    c = (a + b) / 2
    B.box("glass", [c[0], top - 1.6, c[1]], (float(np.linalg.norm(b - a)) - 2.0, 1.4, 0.1), d, "all")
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
    gate = build_gate(B, Bsign, ground)
    passage = red_passage(B, ground)
    top = nw_house(B, ground)
    stage_and_tents(B, ground)

    glb = Glb()
    mats = {k: glb.material(k, srgb_to_linear(c), metallic=m, roughness=r) for k, (c, m, r) in COLORS.items()}
    mats["gp_label"] = glb.material("gp_label", image=gate_label_png(), mime="image/png", alpha="BLEND", unlit=False, roughness=0.6)
    mats["info"] = glb.material("info", image=info_png(), mime="image/png", unlit=False, roughness=0.7)
    counts = {}
    for name, b_ in ((MODEL_ID, B), ("gp-square-signs", Bsign)):
        for k, v in b_.triangle_count().items():
            counts[k] = counts.get(k, 0) + v
        b_.rename(mats)
        b_.to_glb(glb, name)
    ring = [[round(float(x), 1), round(float(z), 1)] for x, z in list(plaza_poly.simplify(0.3).exterior.coords)[:-1]]
    return glb, counts, ring, {"canopy": round(gate.y(EDGE_TOP), 1), "passage": round(passage, 1), "house": round(top, 1)}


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
    print(f"ゲートの屋根 {info['canopy']}m  通路の屋根 {info['passage']}m  北西の建物 {info['house']}m  {out}  {out.stat().st_size // 1024}KB")


if __name__ == "__main__":
    main()
