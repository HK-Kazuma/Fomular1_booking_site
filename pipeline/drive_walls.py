"""走行モード（web/js/drive/）の壁：コースの各点の左右で、中心線から壁・金網・タイヤまでの距離を測る。

  python drive_walls.py   → web/assets/drive.json

ブラウザで見えている物にぶつかるように、モデル（assets/models/*.glb）の立った面と、OSM の壁・タイヤ（structures.json）を、
路面のすぐ上の高さで切って線分にし、コースの点から真横へ伸ばした線と交わる一番近い所を取る。
自動の金網（structures.js）はブラウザで計算しているので、ここには入れない（web/js/drive/ground.js が合わせる）。
モデルや金網を作り直したら、これも作り直す。
"""
import json
import struct

import numpy as np
import shapely
from shapely.geometry import LineString

import config as C
from blender_ref import Ground

REACH = 45.0           # 中心線からこの距離(m)まで調べる
BODY = 0.55            # この高さ(m)をふさぐ面だけを壁とみなす（縁石・芝の段差は壁にしない）
INSIDE = 2.0           # 白線よりこの距離(m)内側から探す（壁が路面の端にかかっている所がある）
NEAR = 3.0             # 路面の端からこの距離までは路面の高さを、その外は地面の高さを基準にする（盛り土・橋の壁）
SKIP = {"main-grandstand.glb", "gp-square.glb", "f1-car.glb"}   # コースに面していない物・車
TYPES = {5126: ("<f4", 4), 5125: ("<u4", 4), 5123: ("<u2", 2)}


def triangles(path):
    """glb の三角形 (N,3,3)。glb.py が書いた物（変形・圧縮なし）だけを読む"""
    raw = path.read_bytes()
    n = struct.unpack_from("<I", raw, 12)[0]
    doc = json.loads(raw[20:20 + n])
    data = memoryview(raw)[20 + n + 8:]
    if doc.get("extensionsRequired") or any(k in nd for nd in doc["nodes"] for k in ("matrix", "translation", "rotation", "scale")):
        raise SystemExit(f"{path.name}：圧縮か変形つきなので読めません")

    def read(i, width):
        a = doc["accessors"][i]
        v = doc["bufferViews"][a["bufferView"]]
        t, _ = TYPES[a["componentType"]]
        off = v.get("byteOffset", 0) + a.get("byteOffset", 0)
        return np.frombuffer(data, t, a["count"] * width, off).reshape(-1, width)
    out = []
    for m in doc["meshes"]:
        for p in m["primitives"]:
            pos = read(p["attributes"]["POSITION"], 3).astype(float)
            idx = read(p["indices"], 1)[:, 0] if "indices" in p else np.arange(len(pos))
            out.append(pos[idx].reshape(-1, 3, 3))
    return np.concatenate(out)


def standing(tri, ground):
    """立った面を真上から見た線分 (N,2,2) と、その下端・上端の高さ・地面の高さ (N,3)"""
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
    g = ground.at(tri[:, :, 0].mean(1), tri[:, :, 2].mean(1))
    up = np.abs(n[:, 1]) < 0.5
    h = np.c_[tri[:, :, 1].min(1), tri[:, :, 1].max(1), g][up]
    t = tri[up][:, :, [0, 2]]
    # 3辺のうち真上から見て一番長い辺
    e = np.stack([np.linalg.norm(t[:, (k + 1) % 3] - t[:, k], axis=1) for k in range(3)], 1).argmax(1)
    r = np.arange(len(t))
    return np.stack([t[r, e], t[r, (e + 1) % 3]], 1), h


def main():
    ground = Ground()
    scene = json.loads((C.OUT / "scene.json").read_text(encoding="utf-8"))["track"]
    pts, W = np.array(scene["points"]), np.array(scene["widths"])
    segs, hs = [], []
    for p in sorted((C.OUT / "models").glob("*.glb")):
        if p.name not in SKIP:
            s, h = standing(triangles(p), ground)
            segs.append(s)
            hs.append(h)
    st = json.loads((C.OUT / "structures.json").read_text(encoding="utf-8"))
    for w in st["walls"] + st["tyres"]:
        q = np.array(w["points"])
        if w.get("closed", True):
            q = np.r_[q, q[:1]]
        segs.append(np.stack([q[:-1], q[1:]], 1))
        g = ground.at(q[:, 0], q[:, 1])        # 線分が長いと両端の高さが違うので、低い方から高い方までをふさぐとみなす
        lo, hi = np.minimum(g[:-1], g[1:]), np.maximum(g[:-1], g[1:])
        hs.append(np.c_[lo, hi + 1.1, lo])
    segs, hs = np.concatenate(segs), np.concatenate(hs)
    keep = np.linalg.norm(segs[:, 1] - segs[:, 0], axis=1) > 0.05
    segs, hs = segs[keep], hs[keep]
    lines = shapely.linestrings(segs)
    tree = shapely.STRtree(lines)

    c = pts[:, [0, 2]]
    t = np.roll(c, -1, 0) - np.roll(c, 1, 0)
    t /= np.linalg.norm(t, axis=1, keepdims=True)
    side = np.c_[t[:, 1], -t[:, 0]]            # track.js と同じ左右の向き
    out = {}
    for name, sg in (("plus", 1), ("minus", -1)):
        dist = np.full(len(c), REACH)
        for i in range(len(c)):
            a, b = c[i] + side[i] * sg * (W[i] / 2 - INSIDE), c[i] + side[i] * sg * REACH
            ray = LineString([a, b])
            hit = tree.query(ray, predicate="intersects")
            if not len(hit):
                continue
            d = W[i] / 2 - INSIDE + shapely.distance(shapely.Point(a), shapely.intersection(ray, lines[hit]))
            base = np.where(d < W[i] / 2 + NEAR, pts[i, 1], hs[hit, 2])
            d = d[(hs[hit, 0] < base + BODY) & (hs[hit, 1] > base + BODY)]
            if len(d):
                dist[i] = d.min()
        # 点のあいだ（4m）の角を通り抜けないように、となりの点の近い方に寄せる
        near = np.minimum(dist, np.minimum(np.roll(dist, 1), np.roll(dist, -1)))
        out[name] = [round(float(v), 1) for v in near]
        print(name, "壁あり", int((near < REACH).sum()), "/", len(near), "点　一番近い余白", round(float((near - W / 2).min()), 1), "m")
    out = {"_about": "コースの各点（scene.json の track.points と同じ順）で、中心線から左右の壁までの距離(m)。pipeline/drive_walls.py が書く", "reach": REACH, **out}
    (C.OUT / "drive.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
