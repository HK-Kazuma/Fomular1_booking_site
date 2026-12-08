"""⑮ ホームストレートの先（スタンドの前の範囲の続き〜ピット出口）の芝生と看板：.glb に書き出す。

  python model_pit_exit.py   # → web/assets/models/pit-exit.glb、models.json に登録

写真・航空写真から（中心線の点 16〜90。スタンドの前の範囲 model_stand_front.py の続き）：
  スタンドの側 … コースの縁から約2.5mの舗装、その先は壁（OSM）まで芝生
  ピットの側   … ピット出口のレーンの外側（ピットウォールが終わる所から先）に、幅約9mの芝生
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
PIT_FROM = 37               # ピットの側の芝生はここから（ピットウォールが終わる所）
PIT_GRASS = 9.0             # ピットの側の芝生の幅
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
    # ピットレーンの中心までの横の距離（ピットの側は −）。ピットレーンが終わった所はコースの中
    pit = LineString([[p[0], p[2]] for p in scene["pit"]["points"]])
    pit_half = scene["pit"]["width"] / 2
    pit_lat = []
    for j in range(len(idx)):
        d = ray_hit(strip.p[j], -strip.side[j], [pit], 40)
        pit_lat.append(-d if d is not None else 0.0)
    pit_lat = np.array(pit_lat)
    return strip, idx, half, wall, pit_lat, pit_half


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


def build():
    strip, idx, half, wall, pit_lat, pit_half = measure()
    ground = Ground()
    B = Builder(up=("runoff", "grass"))
    # スタンドの側：舗装の帯と芝生（model_stand_front.py と同じ分け方）
    paved = half + np.minimum(PAVED, (wall - WALL_T / 2 - half) * 0.45)
    band(B, "runoff", strip, ground, half, paved, along=2)
    band(B, "grass", strip, ground, paved, wall - WALL_T / 2, along=2)
    # ピットの側：ピット出口のレーン（コースに重なった所はコース）の外側
    j0 = PIT_FROM - FROM
    sub = Strip.__new__(Strip)
    sub.p, sub.y, sub.side = strip.p[j0:], strip.y[j0:], strip.side[j0:]
    inner = np.minimum(-half, pit_lat - pit_half)[j0:] - 0.1
    band(B, "grass", sub, ground, inner - PIT_GRASS, inner, along=2)
    # 看板
    boards(B, strip, ground, lambda j: paved[j] + 1.6, 1, BOARD_EVERY[1], 0, 0)
    boards(B, sub, ground, lambda j: inner[j] - 2.0, -1, BOARD_EVERY[-1], 0, 1)

    glb = Glb()
    mats = {k: glb.material(k, srgb_to_linear(c), metallic=m, roughness=r) for k, (c, m, r) in COLORS.items()}
    atlas, _ = signs.board_atlas_jpeg()
    mats["signs"] = glb.material("signs", image=atlas, roughness=0.6, unlit=False)
    counts = B.triangle_count()
    B.rename(mats)
    B.to_glb(glb, "pit-exit")
    info = {"wall": (float((wall - half).min()), float((wall - half).max())), "pit": (float(pit_lat[j0]), float(pit_lat[-1]))}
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
          f"ピットレーンの中心 {info['pit'][0]:.1f}→{info['pit'][1]:.1f}m  {out}  {out.stat().st_size // 1024}KB")


if __name__ == "__main__":
    main()
