"""④ 地形：国土地理院の標高タイルから、等間隔グリッドの高さデータを作る。

標高PNGタイルの読み方（国土地理院の仕様）：
  x = R×65536 + G×256 + B
  x < 2^23  → 標高 = x × 0.01 m
  x = 2^23  → データなし
  x > 2^23  → 標高 = (x − 2^24) × 0.01 m
"""
import math

import numpy as np
from PIL import Image

import config as C
from project import bbox_local, to_lonlat


class DemSampler:
    """1つの解像度の標高タイル群をつないで、経度緯度から標高を読めるようにする。"""

    def __init__(self, name, z):
        self.z = z
        tiles = sorted((C.CACHE / name).glob(f"{z}_*.png"))
        if not tiles:
            raise FileNotFoundError(name)
        xy = [tuple(map(int, p.stem.split("_")[1:])) for p in tiles]
        self.tx0 = min(x for x, _ in xy)
        self.ty0 = min(y for _, y in xy)
        w = (max(x for x, _ in xy) - self.tx0 + 1) * 256
        h = (max(y for _, y in xy) - self.ty0 + 1) * 256
        self.h = np.full((h, w), np.nan, dtype=np.float64)
        for p, (x, y) in zip(tiles, xy):
            rgb = np.asarray(Image.open(p).convert("RGB")).astype(np.int64)
            v = rgb[..., 0] * 65536 + rgb[..., 1] * 256 + rgb[..., 2]
            m = np.where(v < 2 ** 23, v * 0.01, np.where(v > 2 ** 23, (v - 2 ** 24) * 0.01, np.nan))
            oy, ox = (y - self.ty0) * 256, (x - self.tx0) * 256
            self.h[oy:oy + 256, ox:ox + 256] = m

    def sample(self, lon, lat):
        """配列で受け取り、双一次補間した標高を返す（データなしは nan）。"""
        n = 2 ** self.z * 256
        px = (np.asarray(lon) + 180.0) / 360.0 * n - self.tx0 * 256 - 0.5
        lat_r = np.radians(np.asarray(lat))
        py = (1.0 - np.arcsinh(np.tan(lat_r)) / math.pi) / 2.0 * n - self.ty0 * 256 - 0.5
        x0 = np.clip(np.floor(px).astype(int), 0, self.h.shape[1] - 2)
        y0 = np.clip(np.floor(py).astype(int), 0, self.h.shape[0] - 2)
        fx, fy = np.clip(px - x0, 0, 1), np.clip(py - y0, 0, 1)
        a, b = self.h[y0, x0], self.h[y0, x0 + 1]
        c, d = self.h[y0 + 1, x0], self.h[y0 + 1, x0 + 1]
        return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy


def grid_axes():
    """地形グリッドの x・z の座標（地面の色分けのグリッドも同じものを使う）"""
    x0, z0, x1, z1 = bbox_local()
    sp = C.TERRAIN_SPACING
    xs = np.arange(math.ceil(x0 / sp) * sp, x1, sp)
    zs = np.arange(math.ceil(z0 / sp) * sp, z1, sp)
    return xs, zs


class Terrain:
    def __init__(self):
        self.samplers = [DemSampler(n, z) for n, z in C.DEM_SOURCES]

    def height_at(self, x, z):
        """メートル座標(配列OK) → 標高。5mメッシュを優先し、欠けていれば10mメッシュで埋める。"""
        lon, lat = to_lonlat(np.asarray(x, dtype=float), np.asarray(z, dtype=float))
        h = np.full(np.shape(lon), np.nan)
        for s in self.samplers:
            v = s.sample(lon, lat)
            h = np.where(np.isnan(h), v, h)
        return np.where(np.isnan(h), np.nanmean(h) if np.any(~np.isnan(h)) else 0.0, h)

    def grid(self):
        """取得範囲全体を TERRAIN_SPACING 間隔で区切った高さグリッドを作る。"""
        xs, zs = grid_axes()
        X, Z = np.meshgrid(xs, zs)
        H = self.height_at(X, Z)
        return xs, zs, H


def gauss1d(v: np.ndarray, sigma: float, closed=True) -> np.ndarray:
    """1次元のガウスぼかし（sigma は点の数）。closed=False なら端は端の値をくり返す。"""
    k = max(1, int(3 * sigma))
    x = np.arange(-k, k + 1)
    w = np.exp(-0.5 * (x / sigma) ** 2)
    w /= w.sum()
    pad = np.r_[v[-k:], v, v[:k]] if closed else np.r_[np.full(k, v[0]), v, np.full(k, v[-1])]
    return np.convolve(pad, w, "valid")


def fill_dips(v: np.ndarray, k: int, closed=True) -> np.ndarray:
    """幅が (2k+1) 点より狭いくぼみを埋める（最大値→最小値の順にかける「クロージング」）。
    山や広い谷はそのまま残る。"""
    def run(a, fn):
        pad = np.r_[a[-k:], a, a[:k]] if closed else np.r_[np.full(k, a[0]), a, np.full(k, a[-1])]
        win = np.lib.stride_tricks.sliding_window_view(pad, 2 * k + 1)
        return fn(win, axis=1)
    return run(run(v, np.max), np.min)


def smooth_closed(v: np.ndarray, k: int) -> np.ndarray:
    pad = np.r_[v[-k:], v, v[:k]]
    return np.convolve(pad, np.ones(2 * k + 1) / (2 * k + 1), "valid")


def nearest(points: np.ndarray, targets: np.ndarray, chunk=4000):
    """points の各点について、targets 中で最も近い点の番号と距離を返す（numpyで総当たり）。"""
    idx = np.empty(len(points), dtype=int)
    dist = np.empty(len(points))
    for s in range(0, len(points), chunk):
        p = points[s:s + chunk]
        d2 = ((p[:, None, :] - targets[None, :, :]) ** 2).sum(-1)
        j = d2.argmin(1)
        idx[s:s + chunk] = j
        dist[s:s + chunk] = np.sqrt(d2[np.arange(len(p)), j])
    return idx, dist


def carve_roads(xs, zs, H, roads):
    """コースやピットの周りの地形を路面の高さに合わせて削る/盛る（路面に地面が突き抜けないように）。

    roads: [(点列N×2, 路面高さN, 幅N, 対象にするかのマスクN), ...]
    """
    X, Z = np.meshgrid(xs, zs)
    P = np.c_[X.ravel(), Z.ravel()]
    H2 = H.ravel().copy()
    best = np.full(len(P), np.inf)
    target = H2.copy()
    for pts, ys, ws, mask in roads:
        sel = np.where(mask)[0]
        j, d = nearest(P, pts[sel])
        j = sel[j]
        edge = d - ws[j] / 2           # 路肩からの距離(m)。マイナスなら路面の上
        # 路肩から8mまでは路面と同じ高さ（格子が粗くても地面が路面を突き抜けないように）、
        # そこから30mかけて元の地形に戻す
        t = np.clip((edge - 8.0) / 30.0, 0, 1)
        t = t * t * (3 - 2 * t)
        cand = ys[j] - 0.35 + (H2 - (ys[j] - 0.35)) * t
        upd = edge < best
        target = np.where(upd & (edge < 38), cand, target)
        best = np.minimum(best, edge)
    return target.reshape(H.shape)
