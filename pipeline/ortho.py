"""⑨ 航空写真：国土地理院のシームレス空中写真を、地形グリッドに合わせて切り直す。

  python ortho.py   # web/assets/ortho/ と ortho.json だけを作り直す（build.py からも呼ばれる）

  ortho/{i}_{j}.jpg … 地形グリッドの ORTHO_CHUNK マス四方ずつの写真（北が上、1ピクセル ORTHO_RES m）
  ortho.json … 各写真が覆う範囲（メートル座標）と、地形グリッドの何マス目から何マス目か

写真には影・撮影した日の色味が焼き込まれている。なので路面や芝の色そのものには使わず、
「どこが何か」を見比べる下敷きと、建物の屋根のおおよその色（structures.py）にだけ使う。
"""
import json
import math

import numpy as np
import shapely
from PIL import Image
from shapely.geometry import Polygon

import config as C
from project import to_lonlat
from terrain import grid_axes

ATTRIBUTION = "国土地理院 シームレス空中写真"
STRIP = 256              # 写真を切り直すとき、一度に処理する行数（メモリを使いすぎないように）


class OrthoSampler:
    """航空写真タイルを1枚の大きな画像につなぎ、経度緯度から色を読めるようにする。"""

    def __init__(self):
        self.z = C.ORTHO_ZOOM
        tiles = sorted((C.CACHE / "ortho").glob(f"{self.z}_*.jpg"))
        if not tiles:
            raise FileNotFoundError("ortho")
        xy = [tuple(map(int, p.stem.split("_")[1:])) for p in tiles]
        self.tx0 = min(x for x, _ in xy)
        self.ty0 = min(y for _, y in xy)
        w = (max(x for x, _ in xy) - self.tx0 + 1) * 256
        h = (max(y for _, y in xy) - self.ty0 + 1) * 256
        self.img = np.zeros((h, w, 3), dtype=np.uint8)
        for p, (x, y) in zip(tiles, xy):
            oy, ox = (y - self.ty0) * 256, (x - self.tx0) * 256
            self.img[oy:oy + 256, ox:ox + 256] = np.asarray(Image.open(p).convert("RGB"))

    def sample(self, lon, lat):
        """経度緯度の配列 → 双一次補間した色（0〜255 の float、最後の軸が RGB）"""
        n = 2 ** self.z * 256
        px = (np.asarray(lon) + 180.0) / 360.0 * n - self.tx0 * 256 - 0.5
        lat_r = np.radians(np.asarray(lat))
        py = (1.0 - np.arcsinh(np.tan(lat_r)) / math.pi) / 2.0 * n - self.ty0 * 256 - 0.5
        h, w = self.img.shape[:2]
        x0 = np.clip(np.floor(px).astype(int), 0, w - 2)
        y0 = np.clip(np.floor(py).astype(int), 0, h - 2)
        fx = np.clip(px - x0, 0, 1)[..., None].astype(np.float32)
        fy = np.clip(py - y0, 0, 1)[..., None].astype(np.float32)
        im = self.img
        a, b = im[y0, x0].astype(np.float32), im[y0, x0 + 1].astype(np.float32)
        c, d = im[y0 + 1, x0].astype(np.float32), im[y0 + 1, x0 + 1].astype(np.float32)
        return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy

    def roof_color(self, ring):
        """建物の輪郭（メートル座標の多角形）の内側の色から、屋根の色を決めて "#rrggbb" で返す。

        ・輪郭から1m内側だけを見る（写真の建物は高さのぶん少しずれて写り、縁には壁や地面が混じる）
        ・暗い3割（影・設備の影）と明るい5%（光の反射）を捨てて平均する"""
        poly = Polygon(ring)
        if not poly.is_valid:
            poly = poly.buffer(0)
        inner = poly.buffer(-1.0)
        if inner.is_empty or inner.area < 4:
            inner = poly
        x0, z0, x1, z1 = inner.bounds
        step = 0.5
        gx, gz = np.meshgrid(np.arange(x0 + step / 2, x1, step), np.arange(z0 + step / 2, z1, step))
        m = shapely.contains_xy(inner, gx, gz)
        if m.sum() < 4:
            return None
        rgb = self.sample(*to_lonlat(gx[m], gz[m]))
        lum = rgb @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
        lo, hi = np.percentile(lum, [30, 95])
        keep = (lum >= lo) & (lum <= hi)
        c = rgb[keep].mean(0) if keep.sum() >= 4 else rgb.mean(0)
        return "#" + "".join(f"{int(round(v)):02x}" for v in np.clip(c, 0, 255))


def load():
    """航空写真を読み込む。まだ取得していなければ None（そのときは写真を使う処理を飛ばす）"""
    try:
        return OrthoSampler()
    except FileNotFoundError:
        return None


def render_chunk(sampler, x0, z0, w, h):
    """メートル座標の範囲を、1ピクセル ORTHO_RES m の写真に切り直す（行 = 南向き、北が上）"""
    res = C.ORTHO_RES
    px = x0 + (np.arange(w) + 0.5) * res
    out = np.empty((h, w, 3), dtype=np.uint8)
    for r in range(0, h, STRIP):
        pz = z0 + (np.arange(r, min(r + STRIP, h)) + 0.5) * res
        gx, gz = np.meshgrid(px, pz)
        rgb = sampler.sample(*to_lonlat(gx, gz))
        out[r:r + len(pz)] = np.clip(rgb + 0.5, 0, 255).astype(np.uint8)
    return out


def main(sampler=None):
    sampler = sampler or load()
    if sampler is None:
        print("ortho: 航空写真がまだ無いので飛ばします（python fetch.py で取得）")
        return None
    xs, zs = grid_axes()
    res, ch = C.ORTHO_RES, C.ORTHO_CHUNK
    out_dir = C.OUT / "ortho"
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("*.jpg"):
        old.unlink()

    chunks = []
    for cj, j0 in enumerate(range(0, len(zs) - 1, ch)):
        j1 = min(j0 + ch, len(zs) - 1)
        for ci, i0 in enumerate(range(0, len(xs) - 1, ch)):
            i1 = min(i0 + ch, len(xs) - 1)
            bx0, bx1, bz0, bz1 = float(xs[i0]), float(xs[i1]), float(zs[j0]), float(zs[j1])
            w, h = int(round((bx1 - bx0) / res)), int(round((bz1 - bz0) / res))
            name = f"{ci}_{cj}.jpg"
            img = render_chunk(sampler, bx0, bz0, w, h)
            Image.fromarray(img).save(out_dir / name, quality=80, optimize=True, progressive=True)
            chunks.append({"file": f"ortho/{name}", "i0": i0, "i1": i1, "j0": j0, "j1": j1,
                           "bounds": [round(bx0, 2), round(bz0, 2), round(bx1, 2), round(bz1, 2)],
                           "size": [w, h]})
    meta = {"res": res, "attribution": ATTRIBUTION, "chunks": chunks}
    (C.OUT / "ortho.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    total = sum((out_dir / c["file"].split("/")[1]).stat().st_size for c in chunks)
    print("ortho: chunks", len(chunks), "size MB", round(total / 1e6, 1))
    return meta


if __name__ == "__main__":
    main()
