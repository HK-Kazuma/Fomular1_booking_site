"""⑥ まとめ：全部の処理を順に実行し、ブラウザが読むファイルを web/assets/ に出力する。

  python fetch.py   # 最初の1回だけ（ダウンロード）
  python build.py   # 加工して出力
"""
import json

import numpy as np

import config as C
import features
import seats
import terrain as T
from project import bbox_local


def track_heights(line, terr, crossover):
    """コース中心線の路面の高さ。地形をなめらかにし、立体交差の上側を持ち上げる。"""
    y = T.smooth_closed(terr.height_at(line[:, 0], line[:, 1]), 8)  # 前後32mで平均
    bridge = np.zeros(len(line))
    if crossover:
        lo, hi = crossover          # 周回順で先に通る方(lo)が下、後で通る方(hi)が上（鈴鹿のレイアウト）
        need = y[lo] + 7.5 - y[hi]  # 下の路面から7.5m上を通す
        if need > 0:
            n = len(line)
            idx = np.arange(n)
            d = np.minimum(np.abs(idx - hi), n - np.abs(idx - hi)) * 4.0   # 交差点からの道のり(m)
            t = np.clip(1 - d / 180.0, 0, 1)                                 # 前後180mかけて上り下り
            bridge = need * t * t * (3 - 2 * t)
    return y + bridge, bridge


def main():
    C.OUT.mkdir(parents=True, exist_ok=True)
    osm = features.load_osm()
    terr = T.Terrain()

    line, widths = features.track_centerline(osm)
    crossover = features.find_crossover(line)
    ty, bridge = track_heights(line, terr, crossover)
    print("track points", len(line), "crossover", crossover, "bridge max", round(bridge.max(), 1))

    pit = features.pit_lane(osm)
    pit_y = T.smooth_closed(terr.height_at(pit[:, 0], pit[:, 1]), 4) if pit is not None else None

    xs, zs, H = terr.grid()
    print("terrain grid", H.shape, "height range", round(H.min(), 1), round(H.max(), 1))
    roads = [(line, ty, widths, bridge < 1.0)]
    if pit is not None:
        roads.append((pit, pit_y, np.full(len(pit), C.PIT_WIDTH), np.ones(len(pit), bool)))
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
                  "bridge": [round(float(b), 2) for b in bridge]},
        "pit": None if pit is None else {
            "points": [[round(float(p[0]), 2), round(float(y), 2), round(float(p[1]), 2)] for p, y in zip(pit, pit_y)],
            "width": C.PIT_WIDTH},
        "seatSpec": {"seatPitch": C.SEAT_PITCH, "rowDepth": C.ROW_DEPTH, "rowRise": C.ROW_RISE,
                     "eyeHeight": C.EYE_HEIGHT},
        "attribution": ["© OpenStreetMap contributors (ODbL)", "国土地理院 標高タイル",
                        "Circuit outline: bacinger/f1-circuits (MIT)"],
    }
    (C.OUT / "scene.json").write_text(json.dumps(scene, ensure_ascii=False), encoding="utf-8")
    (C.OUT / "stands.json").write_text(json.dumps(stand_list, ensure_ascii=False), encoding="utf-8")
    print("written to", C.OUT)


if __name__ == "__main__":
    main()
