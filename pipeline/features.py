"""③ 抽出：コース中心線・ピットレーン・スタンドの形をメートル座標で取り出す。"""
import json
import math

import numpy as np

import config as C
from project import to_local

# OSMで観客スタンドを表すタグ
STAND_TAGS = {("leisure", "bleachers")}
# PoCでは扱わないもの（ホスピタリティ施設など）
SKIP_STANDS = {"VIP"}


def load_osm():
    return json.loads((C.CACHE / "osm.json").read_text(encoding="utf-8"))


def catmull_rom_closed(pts: np.ndarray, step: float) -> np.ndarray:
    """閉じた折れ線をなめらかな曲線にして、ほぼ等間隔(step m)の点列に置き直す。"""
    n = len(pts)
    dense = []
    for i in range(n):
        p0, p1, p2, p3 = pts[(i - 1) % n], pts[i], pts[(i + 1) % n], pts[(i + 2) % n]
        seg = np.linalg.norm(p2 - p1)
        k = max(2, int(seg / (step / 4)))
        for t in np.linspace(0, 1, k, endpoint=False):
            t2, t3 = t * t, t * t * t
            dense.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2
                                + (-p0 + 3 * p1 - 3 * p2 + p3) * t3))
    return resample(np.array(dense), step, closed=True)


def resample(pts: np.ndarray, step: float, closed=False) -> np.ndarray:
    if closed:
        pts = np.vstack([pts, pts[:1]])
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]
    s = np.arange(0, d[-1], step)
    out = np.c_[np.interp(s, d, pts[:, 0]), np.interp(s, d, pts[:, 1])]
    return out


def track_centerline(osm):
    """コース中心線（geojson）を4m間隔の点列に。幅は近くのOSMコース区間のwidthタグから取る。"""
    g = json.loads((C.CACHE / "track.geojson").read_text(encoding="utf-8"))
    coords = g["features"][0]["geometry"]["coordinates"]
    pts = np.array([to_local(lon, lat) for lon, lat, *_ in coords])
    if np.allclose(pts[0], pts[-1]):
        pts = pts[:-1]
    # 近すぎる点（8m未満）を間引く。曲線にしたとき小さなループができるのを防ぐ
    keep = [pts[0]]
    for p in pts[1:]:
        if np.linalg.norm(p - keep[-1]) >= 8.0:
            keep.append(p)
    pts = np.array(keep)
    line = catmull_rom_closed(pts, 4.0)

    # 幅つきのOSMコース区間の点を集める（本コースの区間には width タグがついている）
    wpts, wvals = [], []
    for w in osm["ways"].values():
        t = w["tags"]
        if t.get("highway") == "raceway" and "width" in t:
            for ref in w["nodes"]:
                if ref in osm["nodes"]:
                    wpts.append(to_local(*osm["nodes"][ref]))
                    wvals.append(float(t["width"]))
    wpts, wvals = np.array(wpts), np.array(wvals)
    widths = np.full(len(line), C.TRACK_WIDTH)
    for i, p in enumerate(line):
        d = np.linalg.norm(wpts - p, axis=1)
        j = d.argmin()
        if d[j] < 40:
            widths[i] = wvals[j]
    # 幅が急に変わらないようにならす
    k = 7
    widths = np.convolve(np.r_[widths[-k:], widths, widths[:k]], np.ones(2 * k + 1) / (2 * k + 1), "valid")
    return line, widths


def pit_lane(osm):
    for w in osm["ways"].values():
        if w["tags"].get("name") == "Pit Lane" and w["tags"].get("highway") == "raceway":
            pts = np.array([to_local(*osm["nodes"][r]) for r in w["nodes"] if r in osm["nodes"]])
            return resample(pts, 4.0)
    return None


def stands(osm):
    """名前のついたスタンドを {名前: [多角形(N×2), ...]} で返す。同じ名前の区画が複数あることもある。"""
    out = {}
    for w in osm["ways"].values():
        t = w["tags"]
        name = t.get("name")
        if not name or name in SKIP_STANDS:
            continue
        if not any(t.get(k) == v for k, v in STAND_TAGS):
            continue
        poly = np.array([to_local(*osm["nodes"][r]) for r in w["nodes"] if r in osm["nodes"]])
        if len(poly) >= 4:
            out.setdefault(name.replace("１～", "1〜"), []).append(poly[:-1])
    return out


def find_crossover(line: np.ndarray):
    """立体交差（コースが自分自身と交わる場所）の点番号ペアを探す。"""
    def cross(o, p, q):
        return (p[0] - o[0]) * (q[1] - o[1]) - (p[1] - o[1]) * (q[0] - o[0])
    n = len(line)
    for i in range(n):
        a, b = line[i], line[(i + 1) % n]
        for j in range(i + 50, n):
            if (j + 50) % n < i + 1 and j + 50 >= n:
                continue  # 近くの点どうし（道のり200m以内）は交差扱いしない
            c, d = line[j], line[(j + 1) % n]
            if cross(a, b, c) * cross(a, b, d) < 0 and cross(c, d, a) * cross(c, d, b) < 0:
                return i, j
    return None


# PoCで「コーナー名」として扱わないOSMのコース（カートコースなど）
_CORNER_SKIP = ("カート", "プッチ", "DREAM", "アクロ", "ene-1", "ツーリング", "チララ", "West Circuit", "Pit Lane", "国際南")


def named_corners(osm):
    """名前のついた本コースの区間（1コーナー、スプーンカーブ…）の点を集める。"""
    out = []
    for w in osm["ways"].values():
        t = w["tags"]
        name = t.get("name")
        if t.get("highway") != "raceway" or not name or "width" not in t:
            continue
        if any(k in name for k in _CORNER_SKIP):
            continue
        for ref in w["nodes"]:
            if ref in osm["nodes"]:
                out.append((name, to_local(*osm["nodes"][ref])))
    return out


def nearest_corner(corners, x, z):
    name, _ = min(corners, key=lambda c: (c[1][0] - x) ** 2 + (c[1][1] - z) ** 2)
    return {"日立オートモティブシステムズシケイン": "日立Astemoシケイン"}.get(name, name)
