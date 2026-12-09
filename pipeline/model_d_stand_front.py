"""⑱ D 席の前（S字・逆バンク）：コースの両側の芝生・砂（ダート）・縁石・タイヤの壁・金網・壁。.glb に書き出す。

  python model_d_stand_front.py   # → web/assets/models/d-stand-front.glb、models.json に登録

D 席からの写真・航空写真から（中心線の点 228〜352。横の距離は中心線から。＋の側＝D 席の側、−の側＝コースの内側）。
点 352 から先（E 席の前）は model_e_stand_front.py。
航空写真は冬で芝生も砂も同じ薄茶に写るので、砂か芝生かは写真とコーナーの向き（外が砂）で決め、
幅は航空写真の明るさの境目（金網・壁・影の始まり）から測った：
  ＋の側 … S字の右コーナーの外（点 298〜352。D1〜D4 の前）は、コースの縁に少しの芝生、その先は金網まで広い砂。
           金網の前に白いタイヤを積んだ壁。左コーナーの内（点 262〜298。D1〜D4 の東の端・D5 の前）と
           その手前（点 240〜262）は芝生。縁石は scene.json の縁石の区間（赤白）。
           金網は緑の支柱と網・上と中ほどの横の棒・ときどきスタンドの側へ斜めの支え、下にコンクリートの土台。
           金網の裏はスタンドまで通路（D5・D1〜D4 の東の端の前はアスファルトの道で、その先はスタンドまで芝生）。
           スタンドの無い所は通路の先に芝生の斜面
  −の側 … 2コーナーの先の右コーナーの内（点 228〜262）は白い壁まで広い芝生
           （C 席からの写真。壁の線は航空写真の白い壁から）。左コーナーの外（点 262〜300）も芝生（C 席からの写真）、
           その先（点 300〜380）は壁まで芝生。壁は白いコンクリートで上に金網、
           点 228〜300 の壁のコース側は赤・白・緑の帯（写真）
  D 席の座席の色（ベージュのベンチ・コンクリートの床）は js/scene/standStyle.js、席の横の階段は seats.py の AISLE。
この範囲の自動の金網・OSM の壁・道路・縁石（structures.js・surroundings.js・track.js）は
models.json の replacesFence・replacesKerbs で隠す。
"""
import io
import json

import numpy as np
from PIL import Image, ImageDraw
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import substring, unary_union

import config as C
from blender_ref import Ground
from glb import Builder, Glb, srgb_to_linear
from model_a_stand_front import bar, frames, mesh_panel
from model_stand_front import WALL_T, Strip, wall_and_fence
from model_turn1 import C_SPLIT, TYRE_D, c_north_fill, drape, edge_stripes, layered, profile, stand_front, tyre_images, tyre_wall

MODEL_ID = "d-stand-front"
NAME = "D席の前（S字・逆バンクの芝生・砂・縁石・タイヤ・金網）"
FROM, TO = 228, 352            # 352 から先は model_e_stand_front.py（E 席の前）
PLUS_FROM = 240             # ＋の側はここから（手前は model_turn1.py の C 席の前）
NEAR = 900                  # カメラがこの距離(m)より近いときだけ読む・見せる
STANDS = ("D1〜D4", "D5")
KERB_W = 1.5                # 縁石の幅（track.js と同じ）
EDGE_GRASS = 2.0            # 砂の所でも、コースの縁のすぐ外は芝生（＋の側）
EDGE_GRASS_IN = 2.5         # 同じく −の側
DIRT_PLUS = (298, TO)       # ＋の側の砂（右コーナーの外。航空写真では 358 まで、352 から先は E 席の前のモデル）。金網の前にタイヤの壁
CORNER_TO = 262             # −の側：ここまでは壁が斜めに離れていくので、芝生は多角形で貼る
BELT_TO = 300               # −の側の壁のコース側を、ここまで赤・白・緑の帯にする
# ＋の側の金網の位置（点の番号 → 横の距離 m）。航空写真の砂の終わり（金網・タイヤの白い線）から。
# スタンドの影で見えない所（点 296〜320）は、スタンドの最前列から通路の幅だけ手前（下の WALK_MIN で決まる）
FENCE_PLUS = [(240, 21.5), (243, 19), (246, 19.5), (249, 15.5), (255, 15.5), (258, 17), (261, 20.5), (264, 21.5),
              (267, 22.5), (270, 23.5), (273, 25), (276, 24.5), (279, 25), (282, 23.5), (285, 21.5), (288, 19.5),
              (291, 17.5), (294, 17.5), (298, 20), (302, 20.5), (306, 19), (310, 18.5), (314, 18), (318, 19.5),
              (324, 20), (330, 20.5), (334, 21.5), (339, 26.5), (345, 27.5), (348, 26.5), (351, 25.5), (357, 25),
              (360, 23), (366, 21.5), (372, 21), (380, 20.5)]
WALK_MIN = 2.5              # 金網の裏からスタンドの最前列までの通路の幅（少なくとも）
ROAD_MAX = 7.0              # 金網の裏の通路・道の幅（スタンドが遠い所。その先はスタンドまで芝生）
WALK_FREE = 3.0             # スタンドの無い所の、金網の裏の通路の幅
BACK_GRASS = 10.0           # スタンドの無い所は、通路の先に芝生の斜面（写真：D5 の横の斜面）
# −の側の壁の位置（点の番号 → 横の距離 m）。航空写真の壁の白い線から（OSM の壁は 2〜4m コース寄りにずれている）
INNER_WALL = [(262, 17.5), (264, 16.5), (267, 16), (270, 15.5), (273, 15), (276, 14.5), (279, 16.5), (282, 19),
              (285, 22.5), (288, 23.5), (291, 26.5), (294, 27), (300, 28), (303, 27), (306, 26.5), (309, 28.5),
              (312, 29.5), (315, 29.5), (318, 28), (321, 26), (324, 24), (327, 22.5), (330, 20.5), (336, 20),
              (342, 20.5), (348, 21), (351, 21.5), (354, 23.5), (357, 23), (360, 22), (363, 21), (366, 20),
              (369, 18), (372, 14.5), (375, 14.5), (378, 16.5), (380, 18)]
# −の側の右コーナー（点 228〜262）の壁：航空写真の白い壁の線（平面の座標。228 の側から 262 の側へ）。
# 262 の側の端は INNER_WALL の最初の点につなぐ
CORNER_BARRIER = [(735.0, 282.5), (722.5, 276.25), (688.75, 263.75), (680.0, 259.5), (652.0, 251.0)]
FENCE_H = 3.6               # ＋の側の金網の高さ（土台の下から）
BASE_H = 0.35               # 金網の下のコンクリートの土台の高さ
POST_EVERY = 3.0
BRACE_EVERY = 4             # 斜めの支えを付ける支柱（何本ごと）
BELT_LEN = 3.0              # 壁の帯の1色の長さ

COLORS = {                  # 色・金属らしさ・ざらつき
    "grass": ("#7d9850", 0.0, 1.0),          # model_turn1.py と同じ（つながって見えるように）
    "dirt": ("#b9a27c", 0.0, 1.0),
    "path": ("#7b7f82", 0.0, 0.95),          # 金網の裏の通路・道（アスファルト）
    "concrete": ("#bfc2bd", 0.0, 0.95),
    "wall": ("#d9dbd7", 0.0, 0.9),
    "post": ("#3c8a5e", 0.2, 0.55),          # 金網の支柱・横の棒（写真では明るい緑）
    "steel": ("#3c8a5e", 0.2, 0.55),         # 壁の上の金網の手すり（同じ緑）
    "kerb_red": ("#c8102e", 0.0, 0.7),
    "kerb_white": ("#f2f2ef", 0.0, 0.7),
    "tyre": ("#e4e6e4", 0.0, 0.9),
    "belt_red": ("#c42a36", 0.0, 0.75),      # −の側の壁のコース側の帯
    "belt_white": ("#eeeeea", 0.0, 0.75),
    "belt_green": ("#1f8f5a", 0.0, 0.75),
}
FLAT = ("grass", "dirt", "path")
BELTS = ("belt_red", "belt_white", "belt_green", "belt_white")


def green_link_png():
    """緑に塗った金網の網目（菱形）。透ける PNG"""
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for a, b in (((0, 0), (64, 64)), ((64, 0), (0, 64))):
        d.line([a, b], fill=(46, 112, 76, 255), width=4)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def green_fence(B, Bmesh, line, ground):
    """＋の側の金網：コンクリートの土台・緑の支柱・網・上と中ほどの横の棒・BRACE_EVERY 本ごとに斜めの支え（線の左＝スタンドの側へ）"""
    fr = frames(line, POST_EVERY, ground)
    sq = lambda c, y, r: [[c[0] + dx, y, c[1] + dz] for dx, dz in ((-r, -r), (r, -r), (r, r), (-r, r))]
    for k, (p, s, g) in enumerate(fr):
        B.box("post", [p[0], g + FENCE_H / 2, p[1]], (0.09, FENCE_H, 0.09), (s[1], -s[0]), "nobottom")
        if k % BRACE_EVERY == 2:
            foot = p + s * 1.4
            B.hexa("post", sq(foot, float(ground.surface(*foot)) - 0.1, 0.035), sq(p, g + FENCE_H * 0.7, 0.035))
    walked = 0.0
    for (pa, sa, ga), (pb, sb, gb) in zip(fr, fr[1:]):
        bar(B, "concrete", pa, pb, ga, gb, -0.4, BASE_H, 0.3)
        walked = mesh_panel(Bmesh, pa, pb, ga, gb, BASE_H, FENCE_H - 0.05, walked, -sa)
        for y in (BASE_H + 0.1, FENCE_H * 0.55, FENCE_H - 0.03):
            bar(B, "post", pa, pb, ga, gb, y - 0.03, y + 0.03, 0.05, closed=False)


def belts(B, line, ground, d0, d1):
    """壁のコース側（線の右）に、赤・白・緑の帯（BELT_LEN m ごとに色を変える）"""
    part = substring(line, d0, d1)
    fr = frames(part, BELT_LEN, ground)
    off = WALL_T / 2 + 0.03
    for k, ((pa, sa, ga), (pb, sb, gb)) in enumerate(zip(fr, fr[1:])):
        a, b = pa - sa * off, pb - sb * off
        B.quad(BELTS[k % len(BELTS)], [a[0], ga + 0.05, a[1]], [b[0], gb + 0.05, b[1]], [b[0], gb + 0.95, b[1]],
               [a[0], ga + 0.95, a[1]], [-sa[0], 0, -sa[1]])


def kerb_runs(scene, lo, hi):
    """scene.json の縁石の区間のうち、点 lo〜hi に入る所：[(左右, 始まりの点, 終わりの点)]"""
    out = []
    for side, i0, n in scene["track"]["kerbs"]:
        a, b = max(i0, lo), min(i0 + n, hi)
        if a < b:
            out.append((side, a, b))
    return out


def check_no_fold(strip, lat):
    """横の距離 lat（点ごと）の線が、コーナーの内側で前後が入れかわっていないか（帯が裏返らないか）"""
    q = strip.at(lat)
    t = np.diff(strip.p, axis=0)
    assert (np.einsum("ij,ij->i", np.diff(q, axis=0), t) > 0).all(), "帯が折り返している"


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

    # 縁石（赤白）と、縁石のある所は芝生を縁石の外から
    kerbs = kerb_runs(scene, FROM, TO)
    on_kerb = {1: np.zeros(len(st), bool), -1: np.zeros(len(st), bool)}
    for side, a, b in kerbs:
        if side == 1 and b <= PLUS_FROM:
            continue
        a = max(a, PLUS_FROM) if side == 1 else a
        on_kerb[side][(st >= a) & (st <= b)] = True
        edge_stripes(B, strip, half, jj(a), jj(b), side, KERB_W, ("kerb_red", "kerb_white"), True, ground)
    start = {s: half + np.where(on_kerb[s], KERB_W - 0.1, 0.0) for s in (1, -1)}

    # ── ＋の側（D 席の側） ──
    plus = st[:-1] >= PLUS_FROM
    front = stand_front(strip, STANDS)
    has_stand = np.isfinite(front)
    fence = np.minimum(profile(FENCE_PLUS, st), np.where(has_stand, front - WALK_MIN, np.inf))
    dirt_p = seg(*DIRT_PLUS)
    tyre_front = fence - 0.2 - TYRE_D
    path_end = np.where(has_stand, np.minimum(front + 0.5, fence + 0.15 + ROAD_MAX), fence + 0.15 + WALK_FREE)
    back_end = np.where(has_stand, np.maximum(front + 0.5, path_end + 0.1), path_end + BACK_GRASS)
    has_back = (back_end[:-1] - path_end[:-1] > 0.3) & (back_end[1:] - path_end[1:] > 0.3)
    ground_mat = np.where(plus, np.where(dirt_p, "dirt", "grass"), None)
    layered(B, strip, ground, [
        (start[1], half + EDGE_GRASS, np.where(plus, "grass", None)),
        (half + EDGE_GRASS, tyre_front, ground_mat),
        (tyre_front, fence - 0.15, ground_mat),
        (fence + 0.15, path_end, np.where(plus, "path", None)),
        (path_end, back_end, np.where(plus & has_back, "grass", None)),
    ])
    j_plus = jj(PLUS_FROM)
    fence_line = LineString(strip.at(fence)[j_plus:])
    green_fence(B, Bmesh, fence_line, ground)
    tyre_wall(B, strip, ground, tyre_front, jj(DIRT_PLUS[0]), jj(DIRT_PLUS[1]))

    # ── −の側（コースの内側） ──
    wall = profile(INNER_WALL, st)
    corner = seg(FROM, CORNER_TO)
    layered(B, strip, ground, [
        (-start[-1], -(half + EDGE_GRASS_IN), np.full(len(st) - 1, "grass", dtype=object)),
        (-(half + EDGE_GRASS_IN), -wall, np.where(corner, None, "grass")),
    ])
    j_c = jj(CORNER_TO)
    barrier = [*CORNER_BARRIER, tuple(strip.at(-wall)[j_c])]
    corner_poly = Polygon([*strip.at(-(half + EDGE_GRASS_IN))[:j_c + 1], *barrier[::-1]]).buffer(0)
    drape(B, "grass", corner_poly, ground)
    inner_line = LineString([*strip.at(-wall)[j_c:][::-1], *barrier[::-1][1:]])   # 380 → 262 → 228（コースが線の右）
    wall_and_fence(B, Bmesh, list(inner_line.coords), ground, cells_track=None, cells_back=None, post_every=5.0)
    d_belt = inner_line.project(Point(strip.at(-wall)[jj(BELT_TO)]))
    belts(B, inner_line, ground, d_belt, inner_line.length)

    # C 席の北の端の前：このモデルの＋の側の芝生と C 席の間を芝生で埋める（点 C_SPLIT より手前は model_turn1.py）
    drawn_plus = Polygon([*strip.at(start[1])[j_plus:], *strip.at(np.maximum(path_end, back_end))[j_plus:][::-1]]).buffer(0)
    c_gap = c_north_fill(strip, jj(C_SPLIT), drawn_plus, before=False)
    drape(B, "grass", c_gap, ground)

    check_no_fold(Strip(pts, idx[j_plus:]), fence[j_plus:])
    check_no_fold(Strip(pts, idx[j_c:]), -wall[j_c:])

    # 自動の金網・壁・道路・縁石を隠す範囲：＋の側は描いた所の少し先まで、−の側は壁の少し先まで。右コーナーの内は芝生の多角形
    ring_out = np.where(st >= PLUS_FROM, np.maximum(path_end, back_end) + 0.3, half + 1.0)
    ring_in = np.where(st >= CORNER_TO, -(wall + 1.2), -(half + 1.0))
    a, b = 1, len(idx) - 1
    band_poly = Polygon([*strip.at(ring_out)[a:b], *strip.at(ring_in)[a:b][::-1]]).buffer(0)
    area = unary_union([band_poly, corner_poly.buffer(1.5), c_gap.buffer(0.5)])
    area = max(getattr(area, "geoms", [area]), key=lambda p: p.area)
    ring = list(Polygon(area.exterior).simplify(0.5).exterior.coords)[:-1]

    glb = Glb()
    mats = {k: glb.material(k, srgb_to_linear(c), metallic=m, roughness=r) for k, (c, m, r) in COLORS.items()}
    side_img, top_img = tyre_images()
    mats["tyre_side"] = glb.material("tyre_side", image=side_img, roughness=0.9, unlit=False)
    mats["tyre_top"] = glb.material("tyre_top", image=top_img, roughness=0.9, unlit=False)
    mats["mesh"] = glb.material("mesh", image=green_link_png(), mime="image/png", alpha="BLEND", double=True,
                                metallic=0.2, roughness=0.6, unlit=False)
    counts = {}
    for name, b_, extras in ((MODEL_ID, B, None), ("fence-mesh", Bmesh, {"noAO": True})):
        for k, v in b_.triangle_count().items():
            counts[k] = counts.get(k, 0) + v
        b_.rename(mats)
        b_.to_glb(glb, name, extras)
    info = {"fence": (float(fence[j_plus:].min()), float(fence[j_plus:].max())), "corner": corner_poly.area,
            "kerbs": kerbs, "debug": {"fence": list(fence_line.coords), "inner": list(inner_line.coords),
                                      "corner": list(corner_poly.exterior.coords), "ring": ring,
                                      "path_end": strip.at(path_end)[j_plus:].tolist(), "back_end": strip.at(back_end)[j_plus:].tolist()}}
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
    print(f"金網 {info['fence'][0]:.1f}〜{info['fence'][1]:.1f}m（中心線から）  右コーナーの内の芝生 {info['corner']:.0f}m²  "
          f"縁石 {info['kerbs']}  {out}  {out.stat().st_size // 1024}KB")
    return info


if __name__ == "__main__":
    main()
