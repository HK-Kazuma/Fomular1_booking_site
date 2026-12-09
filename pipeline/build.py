"""⑥ まとめ：全部の処理を順に実行し、ブラウザが読むファイルを web/assets/ に出力する。

  python fetch.py   # 最初の1回だけ（ダウンロード）
  python build.py   # 加工して出力
"""
import json

import numpy as np

import config as C
import features
import ortho
import racing
import seats
import structures
import surroundings
import terrain as T
from project import bbox_local


def road_profile(line, widths, terr, closed=True):
    """路面の高さ：道幅の中央と左右（幅の1/4）で地形を測って平均し、
    狭いくぼみ（コースの下をくぐる地下道・橋の下の地面）を埋めてから、なめらかにする。"""
    nxt = np.roll(line, -1, 0) if closed else np.vstack([line[1:], 2 * line[-1] - line[-2]])
    prv = np.roll(line, 1, 0) if closed else np.vstack([2 * line[0] - line[1], line[:-1]])
    t = nxt - prv
    t /= np.linalg.norm(t, axis=1, keepdims=True)
    left = np.c_[t[:, 1], -t[:, 0]]
    q = np.asarray(widths)[:, None] / 4
    raw = np.mean([terr.height_at(*(line + left * q * o).T) for o in (-1, 0, 1)], axis=0)
    y = T.fill_dips(raw, int(round(C.DIP_FILL / 4.0)), closed)
    y = T.gauss1d(y, C.ELEV_SMOOTH / 4.0, closed)
    return y, raw


def track_heights(line, widths, terr, crossover):
    """コース中心線の路面の高さと、橋の高さ（路面と下の地面の差。立体交差の上側だけ）。

    立体交差の上側の路面は、標高データでは橋の下（下側の路面）の高さになっているが、
    幅64m未満のくぼみとして埋まるので、両側の路面の高さでそのままつながる。"""
    n = len(line)
    y, raw = road_profile(line, widths, terr)
    bridge = np.zeros(n)
    if crossover:
        a, b = crossover
        up = a if y[a] - raw[a] > y[b] - raw[b] else b   # 地面より持ち上がっている方が上
        low = b if up == a else a
        need = 5.5 - (y[up] - y[low])                    # 下の路面から最低5.5mは空ける
        if need > 0:
            idx = np.arange(n)
            d = np.minimum(np.abs(idx - up), n - np.abs(idx - up)) * 4.0
            tt = np.clip(1 - d / 150.0, 0, 1)
            y = y + need * tt * tt * (3 - 2 * tt)
        idx = np.arange(n)
        near = np.minimum(np.abs(idx - up), n - np.abs(idx - up)) <= 40
        bridge = np.where(near, np.maximum(0, y - raw), 0)
    return y, bridge


def pit_heights(pit, pit_w, track_line, track_y, terr):
    """ピットレーンの路面の高さ。入口と出口はコースに合流するので、コースの高さに寄せる。"""
    y, _ = road_profile(pit, np.full(len(pit), pit_w), terr, closed=False)
    _, d = T.nearest(pit, track_line)
    j, _ = T.nearest(pit, track_line)
    t = np.clip((d - 10.0) / 30.0, 0, 1)       # コースから10m以内はコースの高さ、40mで地形どおり
    t = t * t * (3 - 2 * t)
    # 合流部で一番近いコースの点が飛ぶ所の段差をならす（両端はコースの高さのまま）
    blended = track_y[j] + (y - track_y[j]) * t
    smooth = T.gauss1d(blended, 3.0, closed=False)
    keep = np.clip(1 - d / 6.0, 0, 1)          # コースに重なる所はコースの高さそのもの
    return blended * keep + smooth * (1 - keep)


def main():
    C.OUT.mkdir(parents=True, exist_ok=True)
    osm = features.load_osm()
    terr = T.Terrain()

    line, widths = features.track_centerline(osm)
    crossover = features.find_crossover(line)
    ty, bridge = track_heights(line, widths, terr, crossover)
    print("track points", len(line), "crossover", crossover, "bridge max", round(bridge.max(), 1))
    kerb_runs, alpha = racing.kerbs(line, widths, bridge)
    print("kerbs", len(kerb_runs), "total m", sum(r[2] for r in kerb_runs) * 4)

    pit_w = features.pit_width(osm)
    pit, pit_ws = features.pit_lane(osm, line, pit_w)     # 出口は航空写真の形（features.PIT_EXIT）。幅は点ごと
    pit_y = pit_heights(pit, pit_w, line, ty, terr) if pit is not None else None

    xs, zs, H = terr.grid()
    print("terrain grid", H.shape, "height range", round(H.min(), 1), round(H.max(), 1))
    roads = [(line, ty, widths, bridge < 1.0)]
    if pit is not None:
        roads.append((pit, pit_y, pit_ws, np.ones(len(pit), bool)))
    Hc = T.carve_roads(xs, zs, H, roads)

    stand_list = seats.build_stands(features.stands(osm), line, terr)
    corners = features.named_corners(osm)
    for st in stand_list:
        st["corner"] = features.nearest_corner(corners, *st["center"])
    print("stands", len(stand_list), "seats total", sum(s["capacity"] for s in stand_list))

    # 地形は Float32 のバイナリ（行 = z方向, 列 = x方向）
    Hc.astype("<f4").tofile(C.OUT / "terrain.bin")

    x0, z0, x1, z1 = bbox_local()
    scene = {
        "circuit": C.CIRCUIT_ID,
        "name": "Suzuka International Racing Course",
        "origin": {"lon": C.ORIGIN_LON, "lat": C.ORIGIN_LAT},
        "bounds": [round(x0, 1), round(z0, 1), round(x1, 1), round(z1, 1)],
        "terrain": {"file": "terrain.bin", "x0": float(xs[0]), "z0": float(zs[0]),
                    "spacing": C.TERRAIN_SPACING, "nx": len(xs), "nz": len(zs)},
        "track": {"points": [[round(float(p[0]), 2), round(float(y), 2), round(float(p[1]), 2)]
                             for p, y in zip(line, ty)],
                  "widths": [round(float(w), 1) for w in widths],
                  "bridge": [round(float(b), 2) for b in bridge],
                  # 縁石：[左右(+1/-1), 始まりの点, 点の数]。左右は track.js の左右の軸の向き
                  "kerbs": [[int(s), int(i), int(n)] for s, i, n in kerb_runs],
                  # 走行ライン（曲率最小）：中心線からの横ずれ(m)
                  "racingLine": [round(float(a), 2) for a in alpha]},
        "pit": None if pit is None else {
            "points": [[round(float(p[0]), 2), round(float(y), 2), round(float(p[1]), 2)] for p, y in zip(pit, pit_y)],
            # width：一番広い所の幅（金網・木の位置決めの目安）。widths：点ごとの幅（出口は狭い。track.js が路面を描く）
            "width": pit_w,
            "widths": [round(float(w), 2) for w in pit_ws]},
        "seatSpec": {"seatPitch": C.SEAT_PITCH, "rowDepth": C.ROW_DEPTH, "rowRise": C.ROW_RISE,
                     "eyeHeight": C.EYE_HEIGHT, "blockSeats": C.BLOCK_SEATS},
        "attribution": ["© OpenStreetMap contributors (ODbL)", "国土地理院 標高タイル", ortho.ATTRIBUTION,
                        "Circuit outline: bacinger/f1-circuits (MIT)"],
    }
    (C.OUT / "scene.json").write_text(json.dumps(scene, ensure_ascii=False), encoding="utf-8")
    (C.OUT / "stands.json").write_text(json.dumps(stand_list, ensure_ascii=False), encoding="utf-8")
    photo = ortho.load()
    ortho.main(photo)
    structures.main(line, pit, photo)
    surroundings.main(line, widths, pit, pit_w)
    print("written to", C.OUT)


if __name__ == "__main__":
    main()
