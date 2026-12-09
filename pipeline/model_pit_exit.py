"""⑮ ホームストレートの先（スタンドの前の範囲の続き〜ピット出口）の芝生と看板：.glb に書き出す。

  python model_pit_exit.py   # → web/assets/models/pit-exit.glb、models.json に登録

写真・航空写真から（中心線の点 16〜90。スタンドの前の範囲 model_stand_front.py の続き）：
  スタンドの側 … コースの縁から約2.5mの舗装、その先は壁（OSM）まで芝生
  ピットの側   … コースとピット出口のレーンの間の芝生（点 60〜97。レーンがコースから離れる所から、合流の手前の丸い先まで。
                 レーンの形は features.PIT_EXIT）。レーンの外は model_pit_infield.py（看板の壁・駐車場）
  看板         … 芝生に立てる小さな看板（架空の名前。signs.py の BOARD_SIGNS）
ピットレーンの白線・合流の破線・黄と黒の縞・ピット出口の信号は web/js/scene/track.js・structures.js が描く。
"""
import json

import numpy as np
from shapely.geometry import LineString

import config as C
import signs
from blender_ref import Ground
from glb import Builder, Glb, srgb_to_linear
from model_stand_front import LIFT, PAVED, WALL_T, Strip, band, fill, ray_hit, smooth

MODEL_ID = "pit-exit"
NAME = "ピット出口の芝生と看板"
FROM, TO = 16, 90           # 中心線の点（スタンドの前の範囲の最後の点から、1コーナーの範囲 model_turn1.py の手前まで）
PIT_FROM, PIT_TO = 44, 99   # ピットの側（コースとレーンの間の芝生）を調べる範囲。芝生はすき間が ISLAND_MIN より広い所だけ
ISLAND_MIN = 1.25           # これより狭いすき間は芝生にしない（track.js が黄と黒の縞を描く）
ISLAND_TIP = 96.5           # 芝生の先（合流の手前）。航空写真の丸い先
STAND_MAX = 12.0            # スタンドの側：OSM の壁が見つからないときの芝生の幅（コースの縁から）
BOARD = (3.2, 0.8)          # 看板の幅・高さ
BOARD_LEAN = 0.18           # 看板の上の端を後ろへ傾ける量
BOARD_EVERY = {1: 16.0, -1: 11.0}   # 看板の間隔（m）。スタンドの側・ピットの側

COLORS = {
    "runoff": ("#8e9290", 0.0, 0.95),
    "grass": ("#7d9850", 0.0, 1.0),
    "back": ("#3a3f44", 0.0, 0.8),
    "leg": ("#9da3a6", 0.3, 0.5),
}


def measure():
    scene = json.loads((C.OUT / "scene.json").read_text(encoding="utf-8"))
    st = json.loads((C.OUT / "structures.json").read_text(encoding="utf-8"))
    pts, widths = scene["track"]["points"], scene["track"]["widths"]
    idx = list(range(FROM, TO + 1))
    strip = Strip(pts, idx)
    half = np.array([widths[i] / 2 for i in idx])
    walls = [LineString(w["points"]) for w in st["walls"]]
    # スタンドの側の壁（中心線から 30m 以内）。無い所は前後の値で埋め、それも無ければ STAND_MAX
    hits = [ray_hit(strip.p[j], strip.side[j], walls, 30) for j in range(len(idx))]
    # コースのすぐ外（縁から3〜9.5m）の壁だけ。通路の向こうの別の壁は使わない（金網の線が途切れた所で外へ飛ばないように）
    hits = [h if h is not None and half[j] + 3 < h < half[j] + 9.5 else None for j, h in enumerate(hits)]
    wall = smooth(fill(hits)) if any(h is not None for h in hits) else half + STAND_MAX
    wall = np.minimum(wall, half + STAND_MAX)
    return strip, idx, half, wall, *pit_side(scene, strip, idx)


def pit_side(scene, strip, idx):
    """点ごとの、ピットレーンの中心までの横の距離（ピットの側は −）と、レーンの幅の半分。
    ピットレーンが終わった所はコースの中（0）"""
    pts = np.array([[p[0], p[2]] for p in scene["pit"]["points"]])
    widths = np.array(scene["pit"].get("widths") or [scene["pit"]["width"]] * len(pts))
    pit = LineString(pts)
    pit_lat, pit_half = [], []
    for j in range(len(idx)):
        d = ray_hit(strip.p[j], -strip.side[j], [pit], 40)
        pit_lat.append(-d if d is not None else 0.0)
        if d is None:
            pit_half.append(scene["pit"]["width"] / 2)
            continue
        q = strip.p[j] - strip.side[j] * d
        k = int(np.argmin(np.linalg.norm(pts - q, axis=1)))
        pit_half.append(float(widths[k]) / 2)
    return np.array(pit_lat), np.array(pit_half)


def boards(B, strip, ground, lat_fn, sign, every, j0, start_cell):
    """芝生に立てる看板：コースの方を向いて、上の端を少し後ろへ傾ける。lat_fn(j) = 看板の足もとの横の距離"""
    seg = np.linalg.norm(np.diff(strip.p, axis=0), axis=1)
    s = np.concatenate([[0], np.cumsum(seg)])
    k = start_cell
    d = s[j0] + every / 2
    while d < s[-1] - every / 2:
        j = int(np.searchsorted(s, d)) - 1
        f = (d - s[j]) / seg[j]
        p = strip.p[j] * (1 - f) + strip.p[j + 1] * f
        side = strip.side[j] * (1 - f) + strip.side[j + 1] * f
        side /= np.linalg.norm(side)
        fwd = np.array([-side[1], side[0]])     # side = [tz, -tx] なので、進む向き t = [-side_z, side_x]
        lat = lat_fn(j) * (1 - f) + lat_fn(j + 1) * f
        out = side * sign                        # コースから外へ
        c = p + side * lat
        g = float(ground.surface(*c))
        w, h = BOARD
        y0, y1 = g + 0.2, g + 0.2 + h
        a, b = c - fwd * w / 2, c + fwd * w / 2
        top = lambda q: q + out * BOARD_LEAN
        face = [[a[0], y0, a[1]], [b[0], y0, b[1]], [top(b)[0], y1, top(b)[1]], [top(a)[0], y1, top(a)[1]]]
        want = np.array([-out[0], BOARD_LEAN / h, -out[1]])          # 正面＝コースの方
        B.textured_quad("signs", *face, signs.board_uv(k % len(signs.BOARD_SIGNS)), want)
        # 裏の板と脚
        back = [np.array(q) + np.array([out[0], 0, out[1]]) * 0.04 for q in face]
        B.hexa("back", [face[0], face[1], back[1], back[0]], [face[3], face[2], back[2], back[3]])
        for e in (a + fwd * 0.3, b - fwd * 0.3):
            q = e + out * (BOARD_LEAN + 0.45)
            B.box("leg", [q[0], g + 0.5, q[1]], (0.06, 1.0, 0.06), fwd, "nobottom")
        k += 1
        d += every


def island(scene):
    """ピットの側の芝生（コースの縁とピット出口のレーンの内側の縁の間）。返り値：帯の座標と、芝生の内・外の横の距離"""
    pts, widths = scene["track"]["points"], scene["track"]["widths"]
    idx = list(range(PIT_FROM, PIT_TO + 1))
    sub = Strip(pts, idx)
    half = np.array([widths[i] / 2 for i in idx])
    pit_lat, pit_half = pit_side(scene, sub, idx)
    lane_in = np.minimum(-half, pit_lat + pit_half)          # レーンのコース側の縁（コースに重なった所はコースの縁）
    gap = -half - lane_in
    keep = np.flatnonzero((gap >= ISLAND_MIN) & (np.array(idx) <= ISLAND_TIP))
    j0, j1 = int(keep[0]), int(keep[-1])
    # 芝生の先（ISLAND_TIP）は、すき間の点を足して丸く閉じる
    st = np.array(idx, dtype=np.float64)
    t = np.clip((ISLAND_TIP - st) / 2.0, 0, 1)                # 先の 2 点ぶんで幅を 0 に
    outer = -half - 0.1
    inner = outer - (gap - 0.25) * np.sqrt(t)
    ok = slice(j0, min(j1 + 2, len(idx)))
    s2 = Strip.__new__(Strip)
    s2.p, s2.y, s2.side = sub.p[ok], sub.y[ok], sub.side[ok]
    return s2, inner[ok], outer[ok], (idx[j0], idx[ok.stop - 1])


def build():
    scene = json.loads((C.OUT / "scene.json").read_text(encoding="utf-8"))
    strip, idx, half, wall, _, _ = measure()
    ground = Ground()
    B = Builder(up=("runoff", "grass"))
    # スタンドの側：舗装の帯と芝生（model_stand_front.py と同じ分け方）
    paved = half + np.minimum(PAVED, (wall - WALL_T / 2 - half) * 0.45)
    band(B, "runoff", strip, ground, half, paved, along=2)
    band(B, "grass", strip, ground, paved, wall - WALL_T / 2, along=2)
    # ピットの側：コースとピット出口のレーンの間の芝生
    sub, inner, outer, span = island(scene)
    band(B, "grass", sub, ground, inner, outer, along=2)
    # 看板（ピットの側は芝生の上、コースの縁から 2m）
    boards(B, strip, ground, lambda j: paved[j] + 1.6, 1, BOARD_EVERY[1], 0, 0)
    tips = len(sub.p) - 3
    sub_b = Strip.__new__(Strip)
    sub_b.p, sub_b.y, sub_b.side = sub.p[:tips], sub.y[:tips], sub.side[:tips]
    boards(B, sub_b, ground, lambda j: outer[j] - 2.0, -1, BOARD_EVERY[-1], 0, 1)

    glb = Glb()
    mats = {k: glb.material(k, srgb_to_linear(c), metallic=m, roughness=r) for k, (c, m, r) in COLORS.items()}
    atlas, _ = signs.board_atlas_jpeg()
    mats["signs"] = glb.material("signs", image=atlas, roughness=0.6, unlit=False)
    counts = B.triangle_count()
    B.rename(mats)
    B.to_glb(glb, "pit-exit")
    info = {"wall": (float((wall - half).min()), float((wall - half).max())), "island": span,
            "island_w": float((outer - inner).max())}
    return glb, counts, info


def register():
    path = C.OUT / "models" / "models.json"
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"models": []}
    entry = {"id": MODEL_ID, "name": NAME, "file": f"{MODEL_ID}.glb"}
    old = next((m for m in data["models"] if m["id"] == MODEL_ID), None)
    if old:
        entry = {**old, **entry}
    data["models"] = [m for m in data["models"] if m["id"] != MODEL_ID] + [entry]
    text = json.dumps(data, ensure_ascii=False, indent=2)
    # replacesFence（ほかのモデル）の点は1行に
    for m in data["models"]:
        if "replacesFence" in m:
            ring = m["replacesFence"]
            text = text.replace(json.dumps(ring, ensure_ascii=False, indent=2).replace("\n", "\n      "), json.dumps(ring, ensure_ascii=False))
    path.write_text(text + "\n", encoding="utf-8")


def main():
    glb, counts, info = build()
    out = C.OUT / "models" / f"{MODEL_ID}.glb"
    out.parent.mkdir(parents=True, exist_ok=True)
    glb.write(out)
    register()
    print(f"{NAME}: 三角形 {sum(counts.values())}（{', '.join(f'{k} {v}' for k, v in counts.items())}）")
    print(f"スタンドの側の芝生の外の端：コースの縁から {info['wall'][0]:.1f}〜{info['wall'][1]:.1f}m  "
          f"ピットの側の芝生 点 {info['island'][0]}〜{info['island'][1]}（幅 最大 {info['island_w']:.1f}m）  {out}  {out.stat().st_size // 1024}KB")


if __name__ == "__main__":
    main()
