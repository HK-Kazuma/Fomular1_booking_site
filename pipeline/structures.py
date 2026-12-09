"""⑦ 建物・設置物：OSMから、サーキットの敷地にある建物・壁・タイヤバリア・タワーを取り出す。

  python structures.py   # web/assets/structures.json だけを作り直す（build.py からも呼ばれる）

高さはOSMに height / building:levels があればそれを使い、無ければ名前・用途・広さから決める。
屋根の色は航空写真（ortho.py）から取る。写真がまだ無ければ色なし（ブラウザ側で白い模型の色）。
地面の高さはブラウザ側で地形から求めるので、ここでは平面の形と高さ(m)だけを出す。
ピット・フェンス・スタートの門などコースに沿った設置物は、ブラウザ側でコースの線から作る。
"""
import json

import numpy as np

import config as C
import features
import ortho
from project import to_local

NEAR = 150.0             # タワーはコース・ピットからこの距離(m)以内だけ（建物は範囲内すべて）
WALL_NEAR = 60.0         # 壁・タイヤバリアはコースの近くだけ
HEIGHT_BY_NAME = {       # 名前のわかる建物の高さ(m)
    "ピットビル": 14.0,
    "VIP": 12.0,
    "センターハウス": 10.0,
    "チームオフィス": 8.0,
    "西コントロールタワー": 12.0,
    "医務室": 6.0,
}
HEIGHT_BY_TYPE = {"industrial": 8.0, "warehouse": 8.0, "retail": 6.0}
TOWER_HEIGHT = 22.0      # リーダータワー（順位表示塔）
FACADE_NEAR = 25.0       # ピットレーンからこの距離以内で、ピットレーンと平行な壁面をガレージの面とする
# 作らない建物（OSM の way の番号 → 理由）。写真で見ると無い物
SKIP_BUILDINGS = {
    "469261666": "B 席の前（金網とスタンドのあいだ）の小さな箱。B 席の写真には無い",
}


def polygon_area(p):
    x, z = p[:, 0], p[:, 1]
    return 0.5 * abs(np.dot(x, np.roll(z, 1)) - np.dot(z, np.roll(x, 1)))


def inside(poly, x, z):
    """点が多角形の中にあるか（レイキャスト法）"""
    n, hit = len(poly), False
    for i in range(n):
        (x1, z1), (x2, z2) = poly[i], poly[(i + 1) % n]
        if (z1 > z) != (z2 > z) and x < x1 + (z - z1) * (x2 - x1) / (z2 - z1):
            hit = not hit
    return hit


def min_dist(pts, ref):
    """点の集まり pts から参照の点列 ref までの最短距離"""
    return float(np.sqrt(((pts[:, None, :] - ref[None, :, :]) ** 2).sum(-1)).min())


def height_of(tags, area):
    for key in ("height", "building:height"):
        if key in tags:
            try:
                return float(tags[key].replace("m", "").strip())
            except ValueError:
                pass
    if "building:levels" in tags:
        try:
            return float(tags["building:levels"]) * 3.5 + 1.0
        except ValueError:
            pass
    if tags.get("name") in HEIGHT_BY_NAME:
        return HEIGHT_BY_NAME[tags["name"]]
    if tags.get("amenity") == "toilets":
        return 4.0
    if tags.get("building") in HEIGHT_BY_TYPE:
        return HEIGHT_BY_TYPE[tags["building"]]
    # 広さから：小屋・売店・事務所・大きな施設
    return 3.0 if area < 60 else 4.5 if area < 400 else 6.5 if area < 1500 else 9.0


def garage_facades(poly, pit):
    """ピットビルの壁面のうち、ピットレーンに面している辺（ガレージの扉が並ぶ面）"""
    out = []
    n = len(poly)
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        e = b - a
        length = np.linalg.norm(e)
        if length < 12:
            continue
        mid = (a + b) / 2
        d = np.linalg.norm(pit - mid, axis=1)
        j = int(d.argmin())
        if d[j] > FACADE_NEAR:
            continue
        t = pit[min(j + 1, len(pit) - 1)] - pit[max(j - 1, 0)]
        t /= np.linalg.norm(t)
        if abs(np.dot(e / length, t)) < 0.95:
            continue
        normal = np.array([e[1], -e[0]]) / length
        if np.dot(pit[j] - mid, normal) < 0:     # ピットレーンの方を向く法線
            normal = -normal
        out.append({"a": rnd(a), "b": rnd(b), "normal": rnd(normal, 4)})
    return out


def rnd(p, k=2):
    return [round(float(v), k) for v in p]


def ring(w, osm):
    pts = np.array([to_local(*osm["nodes"][r]) for r in w["nodes"] if r in osm["nodes"]])
    closed = len(w["nodes"]) > 2 and w["nodes"][0] == w["nodes"][-1]
    return (pts[:-1] if closed else pts), closed


def build(osm, line, pit, photo=None):
    ref = line if pit is None else np.vstack([line, pit])
    stand_names = set(features.stands(osm).keys())
    stand_polys = [p for polys in features.stands(osm).values() for p in polys]

    buildings, walls, tyres, towers, roofed = [], [], [], [], set()
    for wid, w in osm["ways"].items():
        t = w["tags"]
        name = t.get("name")
        pts, closed = ring(w, osm)
        if len(pts) < 2:
            continue

        # 観客席の建物（屋根つきのスタンド）：スタンドとして席を置くので、建物としては作らず屋根だけ
        if "building" in t and t.get("leisure") == "bleachers":
            if name:
                roofed.add(name.replace("１～", "1〜"))
            continue

        if t.get("man_made") == "tower":
            if min_dist(pts, ref) < NEAR:
                c = pts.mean(0)
                towers.append({"name": name or "", "x": round(float(c[0]), 2), "z": round(float(c[1]), 2),
                               "height": TOWER_HEIGHT})
            continue

        if "building" in t and closed and len(pts) >= 3:
            if name in stand_names or str(wid) in SKIP_BUILDINGS:
                continue
            c = pts.mean(0)
            if any(inside(sp, c[0], c[1]) for sp in stand_polys):
                continue        # スタンドの上に重なる建物（スタンドそのもの）
            area = polygon_area(pts)
            b = {"id": wid, "name": name or "", "kind": "canopy" if t["building"] == "roof" else "building",
                 "footprint": [rnd(p) for p in pts],
                 "height": 5.0 if t["building"] == "roof" else height_of(t, area)}
            if photo is not None:
                color = photo.roof_color(pts)
                if color:
                    b["roofColor"] = color
            if name == "ピットビル" and pit is not None:
                b["kind"] = "pit"
                b["garages"] = garage_facades(pts, pit)
            buildings.append(b)
            continue

        if t.get("barrier") == "wall":
            near = np.sqrt(((pts[:, None, :] - ref[None, :, :]) ** 2).sum(-1)).min(1).mean()
            if near > WALL_NEAR:
                continue
            item = {"points": [rnd(p) for p in pts], "closed": closed}
            if "タイヤ" in (name or "") or "tire" in (t.get("name:en") or "").lower():
                tyres.append(item)
            else:
                walls.append(item)

    return {"buildings": buildings, "walls": walls, "tyres": tyres, "towers": towers,
            "roofedStands": sorted(roofed)}


def main(line=None, pit=None, photo=None):
    osm = features.load_osm()
    photo = photo or ortho.load()
    if line is None:
        # 単独で動かすときは、build.py が出力したコースの線を使う
        scene = json.loads((C.OUT / "scene.json").read_text(encoding="utf-8"))
        line = np.array([[p[0], p[2]] for p in scene["track"]["points"]])
        pit = None if not scene.get("pit") else np.array([[p[0], p[2]] for p in scene["pit"]["points"]])
    data = build(osm, line, pit, photo)
    (C.OUT / "structures.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    print("structures: buildings", len(data["buildings"]), "walls", len(data["walls"]),
          "tyres", len(data["tyres"]), "towers", len(data["towers"]), "roofed", data["roofedStands"],
          "roof colors", sum("roofColor" in b for b in data["buildings"]))
    pitb = [b for b in data["buildings"] if b["kind"] == "pit"]
    if pitb:
        print("pit building garage facades", len(pitb[0]["garages"]))


if __name__ == "__main__":
    main()
