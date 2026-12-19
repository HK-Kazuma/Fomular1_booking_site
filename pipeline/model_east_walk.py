"""㉓ GPスクエアから1コーナー経由で A席裏・B席裏へ向かう道と、1コーナーゲート：.glb に書き出す。

  python model_east_walk.py   # → web/assets/models/east-walk.glb、models.json に登録

写真（公式の「GPスクエア〜D席」の動画の切り抜き・2026-12-19 かずま）と航空写真から：
  GPスクエアの東 … 広い赤茶の舗装（動画の 00:00）。右手にコンクリートの低い壁
  A席裏 ……… 細いアスファルトの道（動画の 00:03「A席裏 通過中」）。
              左（北東）は芝の土手と、細い杭にロープの柵。右（コース側）は白い板の壁と、その上の高い金網。照明の柱
  交通教育センターの広場 … A席裏の道の北東の、大きな舗装の広場（航空写真。教習コースの線は OSM の道のまま上に出る）
  東の臨時駐車場 … 1コーナーゲートの東の、砂利の広い空き地（航空写真の明るい灰色）
  1コーナーゲート … 臨時のゲート。白いテントの手荷物検査のレーンと柵（位置も形も推定。写真なし）
道の線は、席までのルート（routes.json）と同じ中継点。道幅・壁の高さは写真からの目分量（推定）。
"""
import io
import json

import numpy as np
from PIL import Image
from scipy import ndimage
from shapely.geometry import LineString
from shapely.ops import unary_union

import config as C
from blender_ref import Ground
from glb import Builder, Glb, srgb_to_linear
from model_stand_front import LIFT
from model_turn1 import Ortho, drape, drape_textured
from model_pit_infield import paved_texture

MODEL_ID = "east-walk"
NAME = "1コーナー経由の道（GPスクエアの東・A席裏・B席裏）と1コーナーゲート"
NEAR = 1500

# 道の中心の線（行きの向き。GPスクエアの東の端 → A席裏 → B席裏）
WIDE = [(788, -118), (800, -80), (808, -30), (815, 20)]                   # 広い赤茶の舗装
NARROW = [(815, 20), (835, 85), (875, 135), (915, 175), (950, 210), (985, 250), (1005, 290), (1022, 340),
          (1036, 388), (1041, 440), (1044, 482)]                          # A席裏・B席裏の細い道
GATE_PATH = [(1003, 150), (990, 200), (985, 250)]                         # 1コーナーゲートから A席裏の道へ
GATE = ((1003.0, 150.0), (0.26, -0.97))                                   # ゲートの位置と、外（稲生駅の側）へ向く向き
# 交通教育センターの広場（舗装）と、東の臨時駐車場（砂利）。航空写真から
LOT = [(848, -150), (990, -150), (1003, -90), (1003, 165), (990, 195), (968, 208), (930, 182), (886, 138), (858, 100), (848, 30)]
GRAVEL = [(1012, -40), (1100, -40), (1100, 120), (1205, 120), (1205, 270), (1120, 290), (1060, 300), (1015, 250)]
WIDE_W, NARROW_W = 10.0, 4.5
WALL_H, FENCE_H = 1.2, 3.2       # コース側の白い壁と、その上の金網（壁の上から）

COLORS = {
    "paving_red": ("#9a6455", 0.0, 0.95),
    "asphalt": ("#62676a", 0.0, 0.95),
    "lot": ("#7f8487", 0.0, 0.95),
    "gravel": ("#b8b2a4", 0.0, 1.0),
    "curb": ("#b6b9b5", 0.0, 0.9),
    "grass_bank": ("#86a253", 0.0, 1.0),
    "wall_white": ("#e8e9e5", 0.0, 0.85),
    "concrete": ("#a9ada9", 0.0, 0.9),
    "post": ("#8a9094", 0.4, 0.5),
    "rope": ("#d8c9a0", 0.0, 1.0),
    "lamp": ("#e8e2c8", 0.0, 0.6),
    "tent": ("#f4f4f1", 0.0, 0.85),
    "barrier": ("#2f6fb5", 0.1, 0.6),        # 青い柵（写真の青いコーン・柵の色）
    "steel": ("#c5c9cb", 0.4, 0.45),
}
FLAT = ("paving_red", "asphalt", "grass_bank", "lot", "gravel")


def frames(line, every, ground):
    L = line.length
    k = max(1, int(round(L / every)))
    out = []
    for c in range(k + 1):
        d = L * c / k
        p = np.array(line.interpolate(d).coords[0])
        a = np.array(line.interpolate(max(0, d - 1)).coords[0])
        b = np.array(line.interpolate(min(L, d + 1)).coords[0])
        t = (b - a) / np.linalg.norm(b - a)
        out.append((p, t, np.array([-t[1], t[0]]), float(ground.surface(*p))))   # 位置・進む向き・左・地面
    return out


def offset_line(line, dist):
    """進む向きの左を + にした平行な線（画面で見たときの左。z は南向きなので shapely の左右とは逆になる）"""
    off = line.offset_curve(-dist, join_style="round")
    return off


def wall_and_fence(B, Bmesh, line, ground):
    """コース側（進む向きの右）の白い板の壁と、その上の金網（支柱 3m ごと）"""
    fr = frames(line, 3.0, ground)
    for (pa, ta, la, ga), (pb, tb, lb, gb) in zip(fr, fr[1:]):
        a, b = pa, pb
        n = -la                                      # 右（コース側）を向く面
        B.quad("wall_white", [a[0], ga - 0.3, a[1]], [b[0], gb - 0.3, b[1]], [b[0], gb + WALL_H, b[1]], [a[0], ga + WALL_H, a[1]], [n[0], 0, n[1]])
        B.quad("wall_white", [a[0], ga - 0.3, a[1]], [b[0], gb - 0.3, b[1]], [b[0], gb + WALL_H, b[1]], [a[0], ga + WALL_H, a[1]], [-n[0], 0, -n[1]])
        B.quad("concrete", [a[0], ga + WALL_H, a[1]], [b[0], gb + WALL_H, b[1]], [b[0] + n[0] * 0.15, gb + WALL_H, b[1] + n[1] * 0.15],
               [a[0] + n[0] * 0.15, ga + WALL_H, a[1] + n[1] * 0.15], [0, 1, 0])
        d = float(np.linalg.norm(b - a))
        Bmesh.textured_quad("mesh", [a[0], ga + WALL_H, a[1]], [b[0], gb + WALL_H, b[1]], [b[0], gb + WALL_H + FENCE_H, b[1]],
                            [a[0], ga + WALL_H + FENCE_H, a[1]], (0.0, 0.0, d / 0.5, FENCE_H / 0.5), [n[0], 0, n[1]])
    for p, t, l, g in fr:
        B.box("post", [p[0], g + WALL_H + FENCE_H / 2, p[1]], (0.08, FENCE_H, 0.08), (t[0], t[1]), "nobottom")


def rope_fence(B, line, ground):
    """土手の側（左）の細い杭とロープ（杭 4m ごと）"""
    fr = frames(line, 4.0, ground)
    for p, t, l, g in fr:
        B.box("post", [p[0], g + 0.45, p[1]], (0.05, 0.9, 0.05), (t[0], t[1]), "nobottom")
    for (pa, ta, la, ga), (pb, tb, lb, gb) in zip(fr, fr[1:]):
        w = la * 0.015
        B.hexa("rope", [[pa[0] - w[0], ga + 0.78, pa[1] - w[1]], [pa[0] + w[0], ga + 0.78, pa[1] + w[1]],
                        [pb[0] + w[0], gb + 0.78, pb[1] + w[1]], [pb[0] - w[0], gb + 0.78, pb[1] - w[1]]],
               [[pa[0] - w[0], ga + 0.81, pa[1] - w[1]], [pa[0] + w[0], ga + 0.81, pa[1] + w[1]],
                [pb[0] + w[0], gb + 0.81, pb[1] + w[1]], [pb[0] - w[0], gb + 0.81, pb[1] - w[1]]])


def lamp_posts(B, line, ground, every=45.0):
    for p, t, l, g in frames(line, every, ground)[1:-1]:
        B.box("post", [p[0], g + 5.0, p[1]], (0.22, 10.0, 0.22), (t[0], t[1]), "nobottom")
        head = p - l * 0.6
        B.box("lamp", [head[0], g + 10.0, head[1]], (0.5, 0.35, 1.4), (t[0], t[1]), "all")


def gate(B, ground):
    """1コーナーゲート（臨時）：白いテントの手荷物検査のレーン5つと、両わきの青い柵"""
    (cx, cz), out = GATE
    c = np.array([cx, cz])
    o = np.array(out) / np.linalg.norm(out)
    s = np.array([-o[1], o[0]])
    for k in range(-2, 3):
        p = c + s * k * 4.0
        g = float(ground.surface(*p))
        cor = [p + s * a * 1.8 + o * b * 2.2 for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        for q in cor:
            B.box("steel", [q[0], g + 1.2, q[1]], (0.08, 2.4, 0.08), (s[0], s[1]), "nobottom")
        apex = [p[0], g + 3.6, p[1]]
        for j in range(4):
            a, b = cor[j], cor[(j + 1) % 4]
            mid = (a + b) / 2 - p
            B.add("tent", [[[a[0], g + 2.4, a[1]], [b[0], g + 2.4, b[1]], apex]], [mid[0], 1.2, mid[1]])
        # 検査の台
        B.box("steel", [p[0], g + 0.45, p[1]], (1.2, 0.9, 0.6), (s[0], s[1]), "nobottom")
    for side in (-1, 1):
        a = c + s * side * 10.5 - o * 2.0
        b = a + s * side * 16.0
        L = LineString([a, b])
        for p, t, l, g in frames(L, 2.0, ground):
            B.box("barrier", [p[0], g + 0.55, p[1]], (2.0, 1.1, 0.12), (t[0], t[1]), "nobottom")


def half_jpeg(jpg):
    """絵を半分の大きさに（1m に 2 画素。広い広場なのでファイルを小さく）"""
    im = Image.open(io.BytesIO(jpg))
    im = im.resize((im.width // 2, im.height // 2), Image.BILINEAR)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=80)
    return buf.getvalue()


def gravel_texture(ortho, poly):
    """砂利の空き地の絵：砂利の色に、作った細かい粒と、ゆるい濃淡（航空写真は使わない。にじんで安っぽく見えるため）。1m に 2 画素"""
    x0, z0, x1, z1 = [float(np.floor(v)) for v in poly.bounds]
    x1, z1 = x1 + 1, z1 + 1
    h, w = int((z1 - z0) * 2), int((x1 - x0) * 2)
    rng = np.random.default_rng(7)
    soft = ndimage.gaussian_filter(rng.normal(0, 1, (h, w)), 18)
    soft = soft / max(np.abs(soft).max(), 1e-6)
    k = (1.0 + 0.05 * soft)[..., None]
    base = np.array([178, 172, 158]) * k + rng.normal(0, 7, (h, w, 1))
    im = Image.fromarray(base.clip(0, 255).astype(np.uint8))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=80)
    return buf.getvalue(), (x0, z0, x1, z1)


def build():
    ground = Ground()
    B = Builder(up=FLAT)
    Bmesh = Builder()
    wide = LineString(WIDE)
    narrow = LineString(NARROW)
    gp = LineString(GATE_PATH)
    from shapely.geometry import Polygon
    ortho = Ortho()
    lot_poly, gravel_poly = Polygon(LOT).buffer(0), Polygon(GRAVEL).buffer(0)
    lot_jpg, lot_bounds, _ = paved_texture(ortho, lot_poly)       # 舗装の濃淡と白線（教習コースの線）
    drape_textured(B, "lot_tex", lot_poly, ground, lot_bounds, LIFT)
    gravel_jpg, gravel_bounds = gravel_texture(ortho, gravel_poly)
    drape_textured(B, "gravel_tex", gravel_poly, ground, gravel_bounds, LIFT)
    # 地面：広い赤茶の舗装・細いアスファルトの道・土手の芝（道の左 6m）・縁石
    drape(B, "paving_red", wide.buffer(WIDE_W / 2, cap_style="round"), ground, LIFT + 0.12)
    drape(B, "asphalt", narrow.buffer(NARROW_W / 2, cap_style="flat").union(gp.buffer(2.0, cap_style="round")), ground, LIFT + 0.12)
    bank = offset_line(narrow, NARROW_W / 2 + 3.2).buffer(3.0, cap_style="flat")
    drape(B, "grass_bank", bank.difference(narrow.buffer(NARROW_W / 2 + 0.3)), ground, LIFT + 0.11)
    # コース側の白い壁と金網（細い道の右の端）、土手の側のロープの柵（左の端）
    wall_and_fence(B, Bmesh, offset_line(narrow, -(NARROW_W / 2 + 0.2)), ground)
    rope_fence(B, offset_line(narrow, NARROW_W / 2 + 0.3), ground)
    # 広い舗装の右（コース側）の低いコンクリートの壁
    fr = frames(offset_line(wide, -(WIDE_W / 2 + 0.2)), 3.0, ground)
    for (pa, ta, la, ga), (pb, tb, lb, gb) in zip(fr, fr[1:]):
        B.hexa("concrete", [[pa[0], ga - 0.3, pa[1]], [pb[0], gb - 0.3, pb[1]], [pb[0] - lb[0] * 0.3, gb - 0.3, pb[1] - lb[1] * 0.3],
                            [pa[0] - la[0] * 0.3, ga - 0.3, pa[1] - la[1] * 0.3]],
               [[pa[0], ga + 1.0, pa[1]], [pb[0], gb + 1.0, pb[1]], [pb[0] - lb[0] * 0.3, gb + 1.0, pb[1] - lb[1] * 0.3],
                [pa[0] - la[0] * 0.3, ga + 1.0, pa[1] - la[1] * 0.3]])
    lamp_posts(B, offset_line(narrow, NARROW_W / 2 + 0.8), ground)
    gate(B, ground)

    from model_stand_front import chain_link_png
    glb = Glb()
    mats = {k: glb.material(k, srgb_to_linear(c), metallic=m, roughness=r) for k, (c, m, r) in COLORS.items()}
    mats["lot_tex"] = glb.material("lot_tex", image=lot_jpg, unlit=False, roughness=0.95)
    mats["gravel_tex"] = glb.material("gravel_tex", image=gravel_jpg, unlit=False, roughness=1.0)
    mats["mesh"] = glb.material("mesh", image=chain_link_png(), mime="image/png", alpha="BLEND", double=True,
                                metallic=0.3, roughness=0.6, unlit=False)
    counts = {}
    for name, b_, extras in ((MODEL_ID, B, None), ("east-walk-mesh", Bmesh, {"noAO": True})):
        for k, v in b_.triangle_count().items():
            counts[k] = counts.get(k, 0) + v
        b_.rename(mats)
        b_.to_glb(glb, name, extras)
    return glb, counts, round(wide.length + narrow.length)


def corridor():
    """道に沿った細い帯。この内側の OSM の道路（道と重なる歩道・道を横切る通路）を隠す（replacesFence）"""
    band = unary_union([LineString(WIDE).buffer(WIDE_W / 2 + 0.5), LineString(NARROW).buffer(NARROW_W / 2 + 1.0),
                        LineString(GATE_PATH).buffer(3.0)]).simplify(0.8)
    return [[round(x, 1), round(z, 1)] for x, z in list(band.exterior.coords)[:-1]]


def register():
    path = C.OUT / "models" / "models.json"
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"models": []}
    entry = {"id": MODEL_ID, "name": NAME, "file": f"{MODEL_ID}.glb", "near": NEAR, "replacesFence": corridor()}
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
    glb, counts, length = build()
    out = C.OUT / "models" / f"{MODEL_ID}.glb"
    out.parent.mkdir(parents=True, exist_ok=True)
    glb.write(out)
    register()
    print(f"{NAME}: 三角形 {sum(counts.values())}（{', '.join(f'{k} {v}' for k, v in counts.items())}）")
    print(f"道の長さ 約{length}m  {out}  {out.stat().st_size // 1024}KB")


if __name__ == "__main__":
    main()
