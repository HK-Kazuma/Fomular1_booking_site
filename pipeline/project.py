"""② 座標変換：緯度経度（度）→ サーキット中心からのメートル座標。

数km四方なら地球を平面とみなしても誤差は数cm程度なので、
「経度1度あたりの距離は緯度によって縮む（cos(緯度)倍）」だけを考えた簡単な変換で十分。

Three.js の座標系に合わせる：
  x … 東が +
  z … 南が +（北は -z。Three.js では画面奥が -z のため）
  y … 上（標高）
[M1で書き直す予定のコンポーネント]
"""
import math

import config as C

EARTH_R = 6378137.0  # 地球の半径(m)。WGS84の赤道半径
_M_PER_DEG_LAT = math.pi * EARTH_R / 180.0
_M_PER_DEG_LON = _M_PER_DEG_LAT * math.cos(math.radians(C.ORIGIN_LAT))


def to_local(lon: float, lat: float) -> tuple[float, float]:
    """(経度, 緯度) → (x, z) メートル"""
    x = (lon - C.ORIGIN_LON) * _M_PER_DEG_LON
    z = -(lat - C.ORIGIN_LAT) * _M_PER_DEG_LAT
    return x, z


def to_lonlat(x: float, z: float) -> tuple[float, float]:
    """to_local の逆変換：(x, z) メートル → (経度, 緯度)"""
    lon = C.ORIGIN_LON + x / _M_PER_DEG_LON
    lat = C.ORIGIN_LAT - z / _M_PER_DEG_LAT
    return lon, lat


def bbox_local():
    """取得範囲をメートルで表した (xmin, zmin, xmax, zmax)"""
    w, s, e, n = C.BBOX
    x0, z0 = to_local(w, n)
    x1, z1 = to_local(e, s)
    return x0, z0, x1, z1
