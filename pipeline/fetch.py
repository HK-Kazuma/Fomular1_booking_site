"""① 取得：OSM・国土地理院の標高タイル・コース中心線をダウンロードして cache/ に保存する。

一度取得したファイルは再ダウンロードしない（OSMや国土地理院のサーバーに負荷をかけないため）。
"""
import json
import math
import time
import xml.etree.ElementTree as ET

import requests

import config as C

session = requests.Session()
session.headers["User-Agent"] = C.USER_AGENT


def lonlat_to_tile(lon, lat, z):
    """経度緯度 → Webメルカトルのタイル番号(x, y)。地図タイルの共通ルール。"""
    n = 2 ** z
    x = (lon + 180.0) / 360.0 * n
    lat_r = math.radians(lat)
    y = (1.0 - math.asinh(math.tan(lat_r)) / math.pi) / 2.0 * n
    return int(x), int(y)


def get(url, path, binary=False):
    if path.exists():
        return path
    r = session.get(url, timeout=60)
    r.raise_for_status()
    path.parent.mkdir(parents=True, exist_ok=True)
    if binary:
        path.write_bytes(r.content)
    else:
        path.write_text(r.text, encoding="utf-8")
    time.sleep(0.3)
    return path


def fetch_track():
    return get(C.TRACK_GEOJSON_URL, C.CACHE / "track.geojson")


def fetch_osm():
    """OSM API は1回の取得量に上限があるので、範囲を2×2に分けて取り、1つにまとめる。"""
    out = C.CACHE / "osm.json"
    if out.exists():
        return out
    w, s, e, n = C.BBOX
    nodes, ways = {}, {}
    for i in range(2):
        for j in range(2):
            bw, be = w + (e - w) * i / 2, w + (e - w) * (i + 1) / 2
            bs, bn = s + (n - s) * j / 2, s + (n - s) * (j + 1) / 2
            p = get(C.OSM_API.format(w=bw, s=bs, e=be, n=bn), C.CACHE / f"osm_{i}{j}.xml")
            root = ET.parse(p).getroot()
            for nd in root.iter("node"):
                nodes[nd.get("id")] = (float(nd.get("lon")), float(nd.get("lat")))
            for wy in root.iter("way"):
                ways[wy.get("id")] = {
                    "nodes": [x.get("ref") for x in wy.iter("nd")],
                    "tags": {t.get("k"): t.get("v") for t in wy.iter("tag")},
                }
    out.write_text(json.dumps({"nodes": nodes, "ways": ways}, ensure_ascii=False), encoding="utf-8")
    return out


def fetch_dem():
    """範囲をカバーする標高タイルを全部取る。5mメッシュと10mメッシュの両方を用意しておく。"""
    w, s, e, n = C.BBOX
    result = []
    for name, z in C.DEM_SOURCES:
        x0, y0 = lonlat_to_tile(w, n, z)
        x1, y1 = lonlat_to_tile(e, s, z)
        for x in range(x0, x1 + 1):
            for y in range(y0, y1 + 1):
                url = C.GSI_TILE_URL.format(name=name, z=z, x=x, y=y)
                path = C.CACHE / name / f"{z}_{x}_{y}.png"
                try:
                    get(url, path, binary=True)
                    result.append(path)
                except requests.HTTPError:
                    pass  # その場所にタイルが無い（5mメッシュ未整備など）
    return result


def fetch_ortho():
    """範囲をカバーする航空写真タイルを全部取る（ズーム18で400枚ほど。初回は数分かかる）。"""
    w, s, e, n = C.BBOX
    z = C.ORTHO_ZOOM
    x0, y0 = lonlat_to_tile(w, n, z)
    x1, y1 = lonlat_to_tile(e, s, z)
    result = []
    for x in range(x0, x1 + 1):
        for y in range(y0, y1 + 1):
            path = C.CACHE / "ortho" / f"{z}_{x}_{y}.jpg"
            try:
                get(C.ORTHO_URL.format(z=z, x=x, y=y), path, binary=True)
                result.append(path)
            except requests.HTTPError:
                pass
    return result


if __name__ == "__main__":
    print("track:", fetch_track())
    print("osm:", fetch_osm())
    print("dem tiles:", len(fetch_dem()))
    print("ortho tiles:", len(fetch_ortho()))
