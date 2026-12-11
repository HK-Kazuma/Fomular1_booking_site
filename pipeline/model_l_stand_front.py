"""㉖ L 席の前（スプーンカーブの入口の外）：コースの外の砂（ダート）・赤白の縁石・緑の帯・白い壁とタイヤの看板・金網・土の斜面と、
コースの内の舗装のランオフ・タイヤの壁。.glb に書き出す。

  python model_l_stand_front.py   # → web/assets/models/l-stand-front.glb、models.json に登録

航空写真と、M 席・N 席から L 席を向いて撮った写真（スプーンカーブの向こう側に L 席の斜面が写る）から
（中心線の点 812〜893。横の距離は中心線から、＋＝コースの外＝L 席の側。M 席の前のモデルと同じく Strip の横の向きを逆にしてある。
幅は「中心線に沿ってまっすぐに伸ばした航空写真」の境目で測った）：
  ＋の側（コーナーの外。点 893 から先は model_m_stand_front.py）
    コースの縁から壁・タイヤまで広い砂（写真：内の枯れた芝生より明るい薄茶色。航空写真でも芝生ではなく土の色）。
    赤白の縁石は点 822〜847（航空写真の白い帯）。点 886 から先は緑に塗った帯と濃いアスファルトのランオフ（M 席の前に続く）。
    壁は3つ（航空写真の線）：南の白い壁（点 812〜845）、ずらして置いた次の白い壁（点 845〜871。間は車の出入り口）、
    L 席の前は白いタイヤの壁（点 871〜893）。どれもコース側に青緑と紺の看板を交互に（写真。タイヤは看板をタイヤの前の面に巻く）。
    タイヤの前に砂利の帯。壁・タイヤのすぐ裏に灰色の金網（写真：看板の倍くらいの高さ）、その裏は L 席まで土の斜面。
    点 868 で管理用の道（OSM）が砂を横切って壁と金網の切れ目を抜け（写真：看板の切れ目と橙色の覆い）、壁の裏を南へ通る
  −の側（コーナーの内。点 852 から先は model_m_stand_front.py の芝生と黒い舗装）
    コースの縁からタイヤの壁まで薄い色の舗装のランオフ（航空写真の明るい舗装）。タイヤの壁は点 812〜848（白い線）
  黒い舗装の続き … M 席の前のモデルの黒い舗装（ロゴ）の南と東は、航空写真では同じ舗装の広場が OSM の管理用の道まで続く
    （写真：黒い舗装は奥の車・画面の所まで）。そこを黒い舗装で埋める（ロゴは無し）
L 席の座席の色（灰色の板のベンチ・土の段）は js/scene/standStyle.js。
この範囲の自動の金網・OSM の壁・道路・縁石は models.json の replacesFence・replacesKerbs で隠す。看板の名前はすべて架空。
"""
import json

import numpy as np
from PIL import Image
from shapely.geometry import LineString, Polygon
from shapely.ops import substring
from shapely.ops import unary_union

import config as C
from blender_ref import Ground
from glb import Builder, Glb, srgb_to_linear
from model_a_stand_front import bar, frames, mesh_panel
from model_d_stand_front import check_no_fold
from model_e_stand_front import BOARD_H, BOARD_LEN, board_wall, jpeg, line_frame
from model_g_stand_front import oriented
from model_m_stand_front import LOGO_RES, board_atlas, board_uv
from model_m_stand_front import BARRIER as M_BARRIER, DARK as M_DARK, GRASS_IN as M_GRASS_IN, GRAVEL, PAINT_TO, PAVE_SOUTH
from model_stand_front import LIFT, Strip, chain_link_png
from model_turn1 import TYRE_D, drape, drape_textured, edge_stripes, layered, profile, stand_front, tyre_images, tyre_wall

MODEL_ID = "l-stand-front"
NAME = "L席の前（スプーンカーブの入口の砂・縁石・緑の帯・壁とタイヤの看板・金網・内の舗装のランオフ）"
NEAR = 900
STANDS = ("L",)
FROM, TO = 812, 893         # 中心線の点の範囲（TO から先の外側は model_m_stand_front.py）
IN_TO = 852                 # 内側を描くのはここまで（この先は M 席の前のモデルの芝生と黒い舗装）
KERB_W = 1.5

# ── ＋の側（コーナーの外） ──
OUT_KERB = (822, 847)       # 赤白の縁石（航空写真の白い帯。scene.json の縁石 832〜862 の代わり）
# 壁・タイヤの壁の前の面（横の距離）。点 893 で M 席の前のモデルのタイヤの線（BARRIER）につなぐ
WALL_A = [(812, 11.5), (822, 12.0), (827, 13.5), (832, 17.5), (838, 22.0), (845, 26.5)]
WALL_B = [(845, 30.5), (852, 31.8), (860, 33.0), (871, 33.6)]
M_AT_TO = float(profile(M_BARRIER, [TO])[0])
TYRES = [(871, 34.3), (875, 34.6), (882, 34.7), (887, 34.9), (890, 36.6), (TO, M_AT_TO)]
SPLIT_AB, SPLIT_BT = 845, 871   # 壁 A → 壁 B（車の出入り口）、壁 B → タイヤの壁
# 緑に塗った帯と濃いアスファルトのランオフ（点 886 から。点 893 で M のモデルの幅にそろえる）
PAINT_FROM = 886
PAINT = [(PAINT_FROM, 6.0), (889, 8.6), (TO, PAINT_TO)]
DARK = [(887, 8.6), (889, 14.0), (891, 21.0), (TO, float(profile(M_DARK, [TO])[0]))]
FENCE_GAP = 0.35            # 壁・タイヤの裏から金網まで
FENCE_H = 2.4               # 灰色の金網の高さ（写真：看板の壁の倍くらい）
BANK_FREE = 8.0             # スタンドの無い所の、金網の先の土の斜面の幅
STAND_NEAR = 16.0           # 金網の先、これより近くにスタンドがあればスタンドまで土の斜面
BOARD_CELLS = [2, 0, 3, 1]  # 看板は青緑と紺を交互に（写真。名前は M 席の前のモデルと同じアトラス）
GATE = (867.3, 868.7)       # 壁 B と金網の切れ目（点の番号。OSM の管理用の道がここを抜ける）
ROAD = 33                   # surroundings.json の道の番号：砂を横切って切れ目を抜け、壁の裏を南へ通る管理用の道
ROAD_W = 4.5
ROAD_FREE = 2.5             # 道の外にこれだけ土の斜面
HIDE_FREE = 14.0            # スタンドの無い所は、土の斜面の先これだけ自動の金網・壁・道路を隠す

# ── −の側（コーナーの内） ──
IN_TYRE = [(812, 10.0), (815, 10.5), (817, 16.6), (825, 21.6), (835, 25.1), (840, 27.6), (845, 31.6), (848, 35.6)]
IN_TYRE_END = 848
IN_RUNOFF_END = [(848, 35.6), (850, 31.0), (IN_TO, 27.0)]   # タイヤの壁の終わりから先の舗装の縁（航空写真）
# 黒い舗装の続きの南と東の縁：OSM の管理用の道（surroundings.json の道 31。黒い舗装はこの道の手前まで）
PAD_ROAD = 31
PAD_ROAD_ENDS = ((-758.0, -381.0), (-896.0, -414.0))   # 道 31 のうち、この 2 点に一番近い点の間（東のランオフの終わり → 西の黒い舗装の角）

COLORS = {
    "dirt": ("#bba17a", 0.0, 1.0),          # コースの外の砂（写真の薄茶色）
    "bank": ("#a08a66", 0.0, 1.0),          # 金網の裏の土の斜面
    "gravel": ("#a89e8c", 0.0, 1.0),        # タイヤの前の砂利（M 席の前と同じ）
    "paint": ("#22a07a", 0.0, 0.8),
    "asphalt": ("#4b4f52", 0.0, 0.95),
    "runoff": ("#9a948a", 0.0, 0.95),       # 内の舗装のランオフ（M 席の前の薄い色のランオフと同じ）
    "road": ("#5d6266", 0.0, 0.95),         # 管理用の道
    "kerb_red": ("#c8102e", 0.0, 0.7),
    "kerb_white": ("#f2f2ef", 0.0, 0.7),
    "tyre": ("#e4e6e4", 0.0, 0.9),
    "wall": ("#e1e3df", 0.0, 0.9),
    "orange": ("#e8742a", 0.0, 0.7),
    "fence_post": ("#7d8386", 0.4, 0.5),    # 灰色の金網の支柱・横の棒（写真）
}
FLAT = ("dirt", "bank", "gravel", "paint", "asphalt", "runoff", "road")


def face_boards(B, line, ground, cells, y0=0.14):
    """タイヤの壁の前の面に巻いた看板（cells をくり返す）。line の左（frames の横の向き）がコースと反対を向く前提"""
    L = line.length
    frame = line_frame(line, ground)
    n = int(L // BOARD_LEN)
    pad = (L - n * BOARD_LEN) / 2
    for c in range(n):
        (pa, sa, ga), (pb, sb, gb) = frame(pad + c * BOARD_LEN + 0.04), frame(pad + (c + 1) * BOARD_LEN - 0.04)
        a, b = pa - sa * 0.03, pb - sb * 0.03
        B.textured_quad("boards", [a[0], ga + y0, a[1]], [b[0], gb + y0, b[1]], [b[0], gb + y0 + BOARD_H, b[1]],
                        [a[0], ga + y0 + BOARD_H, a[1]], board_uv(cells[c % len(cells)]), [-sa[0], 0, -sa[1]])


def grey_fence(B, Bmesh, line, ground, every=2.5):
    """灰色の金網：柱・上と下と中ほどの横の棒・網（写真：L 席の斜面の下の金網）"""
    fr = frames(line, every, ground)
    for p, s, g in fr:
        B.box("fence_post", [p[0], g + FENCE_H / 2, p[1]], (0.08, FENCE_H, 0.08), (s[1], -s[0]), "nobottom")
    walked = 0.0
    for (pa, sa, ga), (pb, sb, gb) in zip(fr, fr[1:]):
        walked = mesh_panel(Bmesh, pa, pb, ga, gb, 0.05, FENCE_H - 0.04, walked, -sa)
        for y in (0.08, FENCE_H * 0.5, FENCE_H - 0.03):
            bar(B, "fence_post", pa, pb, ga, gb, y - 0.03, y + 0.03, 0.05, closed=False)


def cut(strip, lat, a, b):
    """横の距離 lat（点ごと）の線の、点の番号 a〜b（小数も可）の部分。strip の最初の点を 0 とした番号ではなく、点の番号 st で渡す"""
    q = strip.at(lat)
    d = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))]
    k = np.arange(len(q)) + strip.first
    return substring(LineString(q), float(np.interp(a, k, d)), float(np.interp(b, k, d)))


def osm_road(k):
    sur = json.loads((C.OUT / "surroundings.json").read_text(encoding="utf-8"))
    return [(q[0], q[-1]) for q in sur["roads"][k]["points"]]


def all_roads():
    sur = json.loads((C.OUT / "surroundings.json").read_text(encoding="utf-8"))
    return [LineString([(q[0], q[-1]) for q in r["points"]]).buffer(r["width"] / 2 + 0.2) for r in sur["roads"] if len(r["points"]) > 1]


def pave_image(poly):
    """黒い舗装の続きの絵：M のモデルのロゴの舗装と同じ地の色と、かすかなむら（字・線は無し）。画像の範囲も返す"""
    x0, z0, x1, z1 = [float(v) for v in poly.bounds]
    w, h = int(np.ceil((x1 - x0) / LOGO_RES)), int(np.ceil((z1 - z0) / LOGO_RES))
    rng = np.random.default_rng(11)
    noise = rng.normal(0, 2.2, (h // 8 + 1, w // 8 + 1, 1))
    pic = np.array([38.0, 41.0, 44.0]) + np.kron(noise, np.ones((8, 8, 1)))[:h, :w]
    return jpeg(Image.fromarray(pic.clip(0, 255).astype(np.uint8)), 80), (x0, z0, x0 + w * LOGO_RES, z0 + h * LOGO_RES)


def build():
    scene = json.loads((C.OUT / "scene.json").read_text(encoding="utf-8"))
    pts, widths = scene["track"]["points"], scene["track"]["widths"]
    ground = Ground()
    B, Bmesh = Builder(up=FLAT), Builder()
    rings = []

    idx = list(range(FROM, TO + 1))
    S = Strip(pts, idx)
    S.side = -S.side                                  # ＋＝コースの外（L 席の側）
    S.first = FROM
    half = np.array([widths[i] / 2 for i in idx])
    st = np.array(idx)
    n = len(st)
    seg = lambda lo, hi: (st[:-1] >= lo) & (st[:-1] < hi)
    jj = lambda s: int(np.searchsorted(st, s))
    out_dir = S.side[n // 2]

    # 縁石（外。点 822〜847）
    on_kerb = np.zeros(n, bool)
    on_kerb[(st >= OUT_KERB[0]) & (st <= OUT_KERB[1])] = True
    edge_stripes(B, S, half, jj(OUT_KERB[0]), jj(OUT_KERB[1]), 1, KERB_W, ("kerb_red", "kerb_white"), True, ground)
    start = half + np.where(on_kerb, KERB_W - 0.1, 0.0)

    # ══ ＋の側（コーナーの外） ══
    wall_a, wall_b, tyres = profile(WALL_A, st), profile(WALL_B, st), profile(TYRES, st)
    front = np.where(st < SPLIT_AB, wall_a, np.where(st < SPLIT_BT, wall_b, tyres))     # 砂の外の端（壁・タイヤの前の面）
    has_tyre = seg(SPLIT_BT, TO + 1)
    gravel0 = np.where(st >= SPLIT_BT, tyres - GRAVEL, front)
    back = np.where(st < SPLIT_AB, wall_a + 0.4, np.where(st < SPLIT_BT, wall_b + 0.4, tyres + TYRE_D))
    fence = back + FENCE_GAP
    front_l = stand_front(S, STANDS)
    fence = np.minimum(fence, front_l - 0.4)
    near = np.isfinite(front_l) & (front_l - fence <= STAND_NEAR)
    bank_to = np.where(near, front_l - 0.05, fence + BANK_FREE)
    # 管理用の道（OSM）：コースの縁から砂を横切り、壁の切れ目を抜けて壁の裏を南へ。道の外まで土の斜面を広げる
    road_pts = osm_road(ROAD)
    j0 = int(np.linalg.norm(S.p - np.array(road_pts[0]), axis=1).argmin())
    road_line = LineString([tuple(S.at(half + 0.3)[j0]), *road_pts])
    dense = np.array([road_line.interpolate(t).coords[0] for t in np.arange(0.0, road_line.length, 1.0)])
    road_far = np.zeros(n)
    for j in range(n):
        rel = dense - S.p[j]
        along = np.abs(rel @ np.array([-S.side[j][1], S.side[j][0]]))
        lat = rel @ S.side[j]
        ok = (along < 2.0) & (lat > 0) & (lat < 80)
        road_far[j] = lat[ok].max() if ok.any() else 0.0
    bank_to = np.where(near, bank_to, np.maximum(bank_to, road_far + ROAD_W / 2 + ROAD_FREE))
    # 緑の帯・濃いアスファルト（点 886 から）
    paint_to = np.maximum(profile(PAINT, st), start)
    dark = np.maximum(profile(DARK, st), paint_to)
    has_paint = seg(PAINT_FROM, TO + 1)
    sand0 = np.where(st >= PAINT_FROM, dark, start)
    layered(B, S, ground, [
        (start, paint_to, np.where(has_paint, "paint", None)),
        (paint_to, dark, np.where(has_paint, "asphalt", None)),
        (gravel0, front + 0.05, np.where(has_tyre, "gravel", None)),
    ])
    check_no_fold(S, np.maximum(bank_to, fence))
    # 砂と土の斜面は、管理用の道を抜いて地形の三角形ごとに貼る（道と重なってちらつかないように）
    band = lambda a, b: Polygon([*S.at(a), *S.at(b)[::-1]]).buffer(0)
    road = road_line.buffer(ROAD_W / 2, cap_style="flat").intersection(band(half, np.maximum(bank_to, fence)))
    drape(B, "dirt", band(sand0, gravel0).union(band(front + 0.05, np.maximum(fence, front + 0.1))).difference(road), ground)
    drape(B, "bank", band(fence, bank_to).difference(road), ground)
    drape(B, "road", road, ground, lift=LIFT + 0.03)
    # 壁 A・壁 B（白いコンクリートの壁、コース側に看板）。線の左（裏）がコースと反対を向くように
    ja, jb, jt = jj(SPLIT_AB), jj(SPLIT_BT), n - 1
    board_wall(B, oriented(S.at(wall_a + 0.2)[:ja + 1], out_dir), ground, BOARD_CELLS, uv=board_uv, end_cap="end")
    board_wall(B, oriented(cut(S, wall_b + 0.2, SPLIT_AB, GATE[0]).coords, out_dir), ground, BOARD_CELLS[1:] + BOARD_CELLS[:1],
               uv=board_uv, end_cap="end")
    board_wall(B, oriented(cut(S, wall_b + 0.2, GATE[1], SPLIT_BT).coords, out_dir), ground, BOARD_CELLS, uv=board_uv,
               end_cap="start")
    # タイヤの壁（L 席の前）と、前の面に巻いた看板
    tyre_wall(B, S, ground, tyres, jb, jt)
    face_boards(B, oriented(S.at(tyres)[jb:], out_dir), ground, BOARD_CELLS)
    # 金網（壁 A の裏、壁 B の裏、切れ目の先〜タイヤの裏の 3 本。間は車の出入り口）
    grey_fence(B, Bmesh, oriented(S.at(fence)[:ja + 1], out_dir), ground)
    grey_fence(B, Bmesh, oriented(cut(S, fence, SPLIT_AB, GATE[0]).coords, out_dir), ground)
    grey_fence(B, Bmesh, oriented(cut(S, fence, GATE[1], TO).coords, out_dir), ground)
    # 隠す範囲：スタンドの前まで。スタンドの無い所は土の斜面の先 HIDE_FREE まで（その辺りの自動の金網も隠す）
    rings.append(band(np.zeros(n), np.where(near, np.maximum(bank_to, fence) + 0.5, np.maximum(bank_to, fence) + HIDE_FREE)))

    # ══ −の側（コーナーの内。点 812〜852） ══
    k = jj(IN_TO)
    Si = Strip(pts, idx[:k + 1])
    Si.side = -Si.side
    sti = st[:k + 1]
    in_tyre = profile(IN_TYRE, sti)
    runoff_to = np.where(sti <= IN_TYRE_END, in_tyre, profile(IN_RUNOFF_END, sti))
    layered(B, Si, ground, [(-half[:k + 1], -runoff_to, np.full(k, "runoff"))])
    check_no_fold(Strip(pts, idx[:k + 1]), runoff_to)
    # タイヤの壁：tyre_wall は＋の側に積むので、横を逆にした帯で
    Sn = Strip(pts, idx[:k + 1])
    jt_in = int(np.searchsorted(sti, IN_TYRE_END))
    tyre_wall(B, Sn, ground, in_tyre, 0, jt_in)
    inner = Polygon([*Si.p, *Si.at(-(runoff_to + TYRE_D + 0.5))[::-1]]).buffer(0)
    rings.append(inner)

    # 黒い舗装の続き：M のモデルの黒い舗装の南の縁（PAVE_SOUTH）・東の縁（点 852 の芝生の内の端へ）、
    # 内の舗装のランオフの終わり、OSM の管理用の道（道 31 の南の輪）で囲む
    r31 = np.array(osm_road(PAD_ROAD))
    ia, ib = (int(np.linalg.norm(r31 - np.array(e), axis=1).argmin()) for e in PAD_ROAD_ENDS)
    loop = [tuple(q) for q in (r31[ia:ib + 1] if ia <= ib else r31[ib:ia + 1][::-1])]
    e852 = Si.at(-profile(M_GRASS_IN, sti))[k]
    edge = [tuple(e852), *[tuple(q) for q in Si.at(-runoff_to)[k:jt_in - 1:-1]]]
    pad = Polygon([*PAVE_SOUTH, *edge, *loop]).buffer(0)
    pad = max(getattr(pad, "geoms", [pad]), key=lambda g_: g_.area)
    pad = pad.difference(unary_union(all_roads())).difference(inner.buffer(0.05))
    # M のモデルの黒い舗装の下へ少し重ねる（すき間に地面が見えないように。重なる所は M の舗装が上）
    pad = max(getattr(pad, "geoms", [pad]), key=lambda g_: g_.area).buffer(0.1)
    pad_jpg, pad_bounds = pave_image(pad)
    drape_textured(B, "pave", pad, ground, pad_bounds, lift=LIFT + 0.005)

    area = unary_union(rings)
    area = max(getattr(area, "geoms", [area]), key=lambda p: p.area)
    ring = list(Polygon(area.exterior).simplify(0.5).exterior.coords)[:-1]

    glb = Glb()
    mats = {k_: glb.material(k_, srgb_to_linear(c), metallic=m, roughness=r) for k_, (c, m, r) in COLORS.items()}
    side_img, top_img = tyre_images()
    mats["tyre_side"] = glb.material("tyre_side", image=side_img, roughness=0.9, unlit=False)
    mats["tyre_top"] = glb.material("tyre_top", image=top_img, roughness=0.9, unlit=False)
    mats["boards"] = glb.material("boards", image=board_atlas(), roughness=0.6, unlit=False)
    mats["pave"] = glb.material("pave", image=pad_jpg, roughness=0.95, unlit=False)
    mats["mesh"] = glb.material("mesh", image=chain_link_png(), mime="image/png", alpha="BLEND", double=True,
                                roughness=0.8, unlit=False)
    counts = {}
    for name, b_, extras in ((MODEL_ID, B, None), ("fence-mesh", Bmesh, {"noAO": True})):
        for k_, v in b_.triangle_count().items():
            counts[k_] = counts.get(k_, 0) + v
        b_.rename(mats)
        b_.to_glb(glb, name, extras)
    info = {"front": (float(front.min()), float(front.max())), "fence": (float(fence.min()), float(fence.max())),
            "stand": int(np.isfinite(front_l).sum()), "ring": len(ring), "pad": round(pad.area)}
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
    print(f"壁・タイヤ {info['front'][0]:.1f}〜{info['front'][1]:.1f}m  金網 {info['fence'][0]:.1f}〜{info['fence'][1]:.1f}m  "
          f"スタンドに当たる点 {info['stand']}  黒い舗装の続き {info['pad']}平方m  隠す範囲 {info['ring']}点  {out}  {out.stat().st_size // 1024}KB")
    return info


if __name__ == "__main__":
    main()
