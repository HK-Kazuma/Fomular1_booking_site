"""⑧ 周辺：サーキットの周りの木・地面の色分け・道路・観覧車・タンクを OSM から作る。

  python surroundings.py   # web/assets/surroundings.json と landcover.bin だけを作り直す（build.py からも呼ばれる）

  landcover.bin … 地形グリッドと同じ格子（行 = z方向, 列 = x方向）に、地面の種類を1バイトずつ
  surroundings.json … 木（位置・高さ・種類）、道路（折れ線と幅）、観覧車、タンク・煙突
"""
import glob
import json
import xml.etree.ElementTree as ET

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import polygonize, unary_union

import config as C
import features
from project import to_local
from structures import SKIP_BUILDINGS
from terrain import grid_axes

# 地面の種類（landcover.bin の値）。後に書いたものほど優先（上に塗る）
LANDCOVER = ["none", "farmland", "forest", "scrub", "grass", "pitch", "parking", "sand", "water"]
COVER_OF = {
    ("landuse", "farmland"): "farmland",
    ("landuse", "forest"): "forest", ("natural", "wood"): "forest",
    ("natural", "scrub"): "scrub",
    ("landuse", "grass"): "grass", ("leisure", "park"): "park", ("leisure", "garden"): "park",
    ("leisure", "pitch"): "pitch",
    ("amenity", "parking"): "parking",
    ("natural", "sand"): "sand",
    ("natural", "water"): "water", ("landuse", "basin"): "water", ("leisure", "swimming_pool"): "water",
}
PAINT_AS = {"park": "grass"}   # 公園・庭は芝と同じ色（木の置き方だけ違う）
# 木の置き方：(間隔 m, 種類の重み[広葉樹, 針葉樹, 低木], 高さの範囲 m)
# 芝（landuse=grass）には置かない：コースわきの芝はランオフ（はみ出したときの逃げ場）で、木は無い
TREES = {
    "forest": (10.0, (0.55, 0.45, 0.0), (8.0, 16.0)),
    "scrub": (7.0, (0.0, 0.0, 1.0), (1.5, 3.0)),
    "park": (26.0, (0.8, 0.2, 0.0), (6.0, 11.0)),    # 公園・庭にまばらに
}
RUNOFF = 30.0          # コースの縁からこの距離(m)まではランオフ（芝・砂利）とみなし、木を置かない
ROAD_WIDTH = {"trunk": 10.0, "trunk_link": 7.0, "secondary": 8.0, "tertiary": 7.0, "tertiary_link": 6.0,
              "unclassified": 5.0, "residential": 5.0, "service": 4.5}
WHEEL_DIAMETER = 44.0    # 観覧車の輪の直径(m)。ゴンドラはこの外側に付く（OSMの土台の長さ 約48m と航空写真から）
WHEEL_HUB = 27.0         # 軸の高さ(m)。いちばん下のゴンドラが地面に当たらない高さ（全体で約51m）


def cover_of(tags):
    for (k, v), name in COVER_OF.items():
        if tags.get(k) == v:
            return name
    return None


def way_coords(osm, w):
    return [to_local(*osm["nodes"][r]) for r in w["nodes"] if r in osm["nodes"]]


def relations():
    """キャッシュのXMLから、面（multipolygon）のリレーションを読む（osm.json には入っていない）"""
    out = {}
    for f in sorted(glob.glob(str(C.CACHE / "osm_*.xml"))):
        for r in ET.parse(f).getroot().iter("relation"):
            tags = {x.get("k"): x.get("v") for x in r.iter("tag")}
            if tags.get("type") != "multipolygon":
                continue
            members = [(m.get("ref"), m.get("role")) for m in r.iter("member") if m.get("type") == "way"]
            out[r.get("id")] = (tags, members)
    return list(out.values())


def cover_polygons(osm):
    """地面の種類ごとの多角形（ウェイの閉じた輪と、リレーションの外側−内側）"""
    polys = {name: [] for name in LANDCOVER + list(PAINT_AS)}
    for w in osm["ways"].values():
        name = cover_of(w["tags"])
        if not name or w["nodes"][0] != w["nodes"][-1]:
            continue
        p = way_coords(osm, w)
        if len(p) >= 4:
            polys[name].append(Polygon(p).buffer(0))
    for tags, members in relations():
        name = cover_of(tags)
        if not name:
            continue
        def rings(role):
            lines = [LineString(way_coords(osm, osm["ways"][ref])) for ref, r in members
                     if r == role and ref in osm["ways"] and len(osm["ways"][ref]["nodes"]) >= 2]
            return unary_union(list(polygonize(unary_union(lines)))) if lines else None
        outer, inner = rings("outer"), rings("inner")
        if outer is None or outer.is_empty:
            continue
        polys[name].append(outer.difference(inner) if inner is not None else outer)
    return {k: unary_union(v) for k, v in polys.items() if v}


def course_zone(line, widths):
    """木の無い所：コースの内側（8の字の2つの輪の中）と、コースの縁から RUNOFF m まで"""
    ring = LineString(np.vstack([line, line[:1]]))
    lobes = list(polygonize(unary_union(ring)))       # 立体交差で区切られた2つの輪
    band = ring.buffer(float(np.max(widths)) / 2 + RUNOFF)
    return unary_union(lobes + [band])


def landcover_grid(polys, no_trees):
    xs, zs = grid_axes()
    X, Z = np.meshgrid(xs, zs)
    grid = np.zeros(X.shape, dtype=np.uint8)
    for code, name in enumerate(LANDCOVER):
        for src in [name] + [k for k, v in PAINT_AS.items() if v == name]:
            if src in polys:
                grid[shapely.contains_xy(polys[src], X, Z)] = code
    # コースの内側とランオフでは、森・低木の色も芝にする
    woody = np.isin(grid, [LANDCOVER.index("forest"), LANDCOVER.index("scrub")])
    grid[woody & shapely.contains_xy(no_trees, X, Z)] = LANDCOVER.index("grass")
    return grid


def roads(osm, avoid):
    """車道の折れ線。コース・ピットの上（地下道でくぐる所）と、橋・トンネルの区間は除く"""
    out = []
    for w in osm["ways"].values():
        t = w["tags"]
        width = ROAD_WIDTH.get(t.get("highway"))
        if width is None or t.get("bridge") or t.get("tunnel") or t.get("layer") not in (None, "0"):
            continue
        p = np.array(way_coords(osm, w))
        if len(p) < 2:
            continue
        dense = features.resample(p, 4.0)
        dense = np.vstack([dense, p[-1:]])
        bad = shapely.contains_xy(avoid, dense[:, 0], dense[:, 1])
        run = []
        for q, b in zip(dense, bad):
            if b:
                if len(run) >= 2:
                    out.append({"points": [[round(float(a), 1) for a in x] for x in run], "width": width})
                run = []
            else:
                run.append(q)
        if len(run) >= 2:
            out.append({"points": [[round(float(a), 1) for a in x] for x in run], "width": width})
    return out


def skipped_footprint(osm, wid):
    w = osm["ways"].get(wid)
    if not w:
        return None
    pts = [to_local(*osm["nodes"][r]) for r in w["nodes"] if r in osm["nodes"]]
    return pts if len(pts) >= 3 else None


def stand_fronts(osm, line):
    """スタンドとコースのあいだ（スタンドの前の通路・金網の裏・芝生の斜面）：輪郭の辺ごとに、
    辺の両端からコースの中心線のいちばん近い点までを結んだ四角形を合わせた形（スタンドそのものも含む）"""
    track = LineString(np.vstack([line, line[:1]]))
    out = []
    for polys_ in features.stands(osm).values():
        for p in polys_:
            ring = np.asarray(p, dtype=np.float64)
            near = [np.array(track.interpolate(track.project(Point(*q))).coords[0]) for q in ring]
            for k in range(len(ring)):
                j = (k + 1) % len(ring)
                quad = Polygon([ring[k], ring[j], near[j], near[k]])
                if quad.is_valid and quad.area > 0.1:
                    out.append(quad)
                else:
                    out.append(quad.buffer(0))
            out.append(Polygon(ring).buffer(0))
    return unary_union(out).buffer(3.0)


def trees(polys, keep_out, rng, clear=None):
    """木の位置：植生の多角形の中に、ゆらした格子で並べる（道・建物・コースなどの近くは除く）。
    clear＝あとから除く所（スタンドの前）。乱数を引いたあとで除くので、ほかの木の位置・種類・高さは変わらない"""
    out = []
    for name, (spacing, weights, (h0, h1)) in TREES.items():
        if name not in polys:
            continue
        area = polys[name]
        x0, z0, x1, z1 = area.bounds
        gx, gz = np.meshgrid(np.arange(x0, x1, spacing), np.arange(z0, z1, spacing))
        x = gx.ravel() + rng.uniform(-0.45, 0.45, gx.size) * spacing
        z = gz.ravel() + rng.uniform(-0.45, 0.45, gx.size) * spacing
        ok = shapely.contains_xy(area, x, z) & ~shapely.contains_xy(keep_out, x, z)
        x, z = x[ok], z[ok]
        kind = rng.choice(3, size=len(x), p=weights)
        h = rng.uniform(h0, h1, len(x))
        keep = np.ones(len(x), dtype=bool) if clear is None else ~shapely.contains_xy(clear, x, z)
        out += [[round(float(a), 1), round(float(b), 1), round(float(c), 1), int(k)]
                for a, b, c, k in zip(x[keep], z[keep], h[keep], kind[keep])]
    return out


def wheel(osm):
    """観覧車：OSMの土台の形から、中心と車輪の面の向きを決める"""
    for w in osm["ways"].values():
        if w["tags"].get("attraction") != "big_wheel":
            continue
        p = np.array(way_coords(osm, w))
        c = p.mean(0)
        # 一番離れた2点を結ぶ向き = 車輪の面の向き（土台は車輪の面に沿って長い）
        d = np.linalg.norm(p[:, None] - p[None], axis=2)
        i, j = np.unravel_index(d.argmax(), d.shape)
        e = (p[j] - p[i]) / d[i, j]
        return {"name": w["tags"].get("name", ""), "x": round(float(c[0]), 2), "z": round(float(c[1]), 2),
                "dir": [round(float(e[0]), 4), round(float(e[1]), 4)],
                "diameter": WHEEL_DIAMETER, "hub": WHEEL_HUB}
    return None


def tanks(osm):
    """タンク（円柱）と煙突"""
    out = []
    for w in osm["ways"].values():
        mm = w["tags"].get("man_made")
        if mm not in ("storage_tank", "chimney"):
            continue
        p = np.array(way_coords(osm, w))
        c = p.mean(0)
        r = float(np.linalg.norm(p - c, axis=1).mean()) if len(p) > 2 else 1.0
        h = float(w["tags"].get("height", "0").replace("m", "") or 0) or (40.0 if mm == "chimney" else max(6.0, r * 1.2))
        out.append({"kind": mm, "x": round(float(c[0]), 2), "z": round(float(c[1]), 2),
                    "r": round(max(r, 1.0), 2), "height": round(h, 1)})
    return out


def build(osm, line, widths, pit, pit_w, structures):
    polys = cover_polygons(osm)
    no_trees = course_zone(line, widths)
    grid = landcover_grid(polys, no_trees)

    # 道路・木を置かない所：コース・ピットの路面と、その脇
    track_zone = LineString(np.vstack([line, line[:1]])).buffer(float(np.max(widths)) / 2 + 2)
    avoid = track_zone if pit is None else track_zone.union(LineString(pit).buffer(pit_w / 2 + 2))
    road_list = roads(osm, avoid)

    # 木を置かない所：コースまわり・道路・建物・スタンド・水・砂・駐車場・グラウンド
    blocks = [no_trees]
    if pit is not None:
        blocks.append(LineString(pit).buffer(pit_w / 2 + 6))
    blocks += [LineString(r["points"]).buffer(r["width"] / 2 + 1.5) for r in road_list]
    blocks += [Polygon(b["footprint"]).buffer(2.5) for b in structures["buildings"] if len(b["footprint"]) >= 3]
    # 作らないことにした建物（structures.SKIP_BUILDINGS）の場所も、今までどおり木を置かない所にする
    # （木を置かない所が変わると乱数の並びがずれて、ほかの木がすべて動くため）
    skipped = [skipped_footprint(osm, wid) for wid in SKIP_BUILDINGS]
    blocks += [Polygon(p).buffer(2.5) for p in skipped if p is not None]
    blocks += [Polygon(p).buffer(4) for polys_ in features.stands(osm).values() for p in polys_]
    for name in ("water", "sand", "parking", "pitch"):
        if name in polys:
            blocks.append(polys[name])
    keep_out = unary_union(blocks)
    # スタンドとコースのあいだにも木を置かない（席からの眺めをさえぎる。B 席の前の写真にも無い）
    tree_list = trees(polys, keep_out, np.random.default_rng(7), clear=stand_fronts(osm, line))

    return grid, {
        "landcover": {"file": "landcover.bin", "classes": LANDCOVER},
        "trees": tree_list,
        "roads": road_list,
        "wheel": wheel(osm),
        "tanks": tanks(osm),
    }


def main(line=None, widths=None, pit=None, pit_w=None):
    osm = features.load_osm()
    if line is None:
        scene = json.loads((C.OUT / "scene.json").read_text(encoding="utf-8"))
        line = np.array([[p[0], p[2]] for p in scene["track"]["points"]])
        widths = np.array(scene["track"]["widths"])
        if scene.get("pit"):
            pit = np.array([[p[0], p[2]] for p in scene["pit"]["points"]])
            pit_w = scene["pit"]["width"]
    structures = json.loads((C.OUT / "structures.json").read_text(encoding="utf-8"))
    grid, data = build(osm, line, widths, pit, pit_w, structures)
    grid.astype(np.uint8).tofile(C.OUT / "landcover.bin")
    (C.OUT / "surroundings.json").write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    kinds = np.bincount([t[3] for t in data["trees"]], minlength=3)
    print("surroundings: trees", len(data["trees"]), "(broadleaf/conifer/bush", *kinds, ")",
          "roads", len(data["roads"]), "wheel", bool(data["wheel"]), "tanks", len(data["tanks"]),
          "landcover", {n: int((grid == i).sum()) for i, n in enumerate(LANDCOVER) if (grid == i).any()})


if __name__ == "__main__":
    main()
