"""⑤ 席：スタンドの形（多角形）から、段・列・席番号と「目の位置」を計算する枠組みを作る。

考え方：
  1. スタンドの多角形を、いちばん小さい長方形で近似する
  2. その長方形の4辺のうち、コースに一番近い辺を「最前列」とする
  3. 最前列の辺に沿う向き = u（席番号が増える向き。コースを向いて左→右）
     コースから離れる向き   = v（列番号が増える向き。後ろの列ほど高い）
  4. 席(列 r, 番号 s)の目の位置
       = 原点 + u×(s+0.5)×席幅 + v×(r+0.5)×列の奥行き
         高さ = 地面 + (r+1)×1列の上昇 + 目の高さ
ブラウザ側（js/booking/seatGeometry.js）でも同じ式で計算する。
[M1で書き直す予定のコンポーネント]
"""
import numpy as np

import config as C


def convex_hull(pts: np.ndarray) -> np.ndarray:
    p = sorted(map(tuple, pts))
    if len(p) <= 2:
        return np.array(p)

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lower, upper = [], []
    for q in p:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], q) <= 0:
            lower.pop()
        lower.append(q)
    for q in reversed(p):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], q) <= 0:
            upper.pop()
        upper.append(q)
    return np.array(lower[:-1] + upper[:-1])


def min_area_rect(poly: np.ndarray) -> np.ndarray:
    """多角形を囲む最小面積の長方形の4頂点（凸包の各辺の向きを試す方法）。"""
    hull = convex_hull(poly)
    best = None
    for i in range(len(hull)):
        e = hull[(i + 1) % len(hull)] - hull[i]
        a = np.arctan2(e[1], e[0])
        R = np.array([[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]])
        r = hull @ R.T
        mn, mx = r.min(0), r.max(0)
        area = np.prod(mx - mn)
        if best is None or area < best[0]:
            corners = np.array([[mn[0], mn[1]], [mx[0], mn[1]], [mx[0], mx[1]], [mn[0], mx[1]]])
            best = (area, corners @ R)
    return best[1]


def polygon_area(p: np.ndarray) -> float:
    x, z = p[:, 0], p[:, 1]
    return abs(np.dot(x, np.roll(z, 1)) - np.dot(z, np.roll(x, 1))) / 2


def clip_half_plane(poly: np.ndarray, n: np.ndarray, c: float) -> np.ndarray:
    """多角形のうち dot(点, n) <= c の側だけを残す（Sutherland–Hodgman法の1辺分）。"""
    out = []
    for i in range(len(poly)):
        a, b = poly[i], poly[(i + 1) % len(poly)]
        da, db = np.dot(a, n) - c, np.dot(b, n) - c
        if da <= 0:
            out.append(a)
        if da * db < 0:
            out.append(a + (b - a) * (da / (da - db)))
    return np.array(out)


def split_polygon(poly: np.ndarray):
    """カーブに沿った細長いスタンドを、長い向きに SECTION_LEN m ごとに切り分ける。
    長方形1つで近似すると、実際には無い場所まで席ができてしまうため。"""
    rect = min_area_rect(poly)
    e1, e2 = rect[1] - rect[0], rect[2] - rect[1]
    axis, length = (e1, np.linalg.norm(e1)) if np.linalg.norm(e1) >= np.linalg.norm(e2) else (e2, np.linalg.norm(e2))
    if length <= C.SECTION_LEN * 1.3:
        return [poly]
    axis = axis / length
    k = int(round(length / C.SECTION_LEN))
    t0 = min(np.dot(p, axis) for p in rect)
    pieces = []
    for i in range(k):
        a, b = t0 + length * i / k, t0 + length * (i + 1) / k
        piece = clip_half_plane(poly, axis, b)
        if len(piece) >= 3:
            piece = clip_half_plane(piece, -axis, -a)
        if len(piece) >= 3 and polygon_area(piece) > 60:
            pieces.append(piece)
    return pieces


def section_frame(poly, track_pts, terrain):
    rect = min_area_rect(poly)
    # 4辺の中点のうち、コースに一番近い辺を最前列にする
    # スタンドはコースに沿って横長に建つので、長い2辺のうちコースに近い方を最前列にする
    lengths = [np.linalg.norm(rect[(i + 1) % 4] - rect[i]) for i in range(4)]
    long_edges = [i for i in range(4) if lengths[i] >= lengths[(i + 1) % 4]]
    best = None
    for i in long_edges:
        a, b = rect[i], rect[(i + 1) % 4]
        mid = (a + b) / 2
        d = np.linalg.norm(track_pts - mid, axis=1).min()
        if best is None or d < best[0]:
            best = (d, a, b, rect[(i + 2) % 4])
    _, a, b, opposite = best
    u = (b - a) / np.linalg.norm(b - a)
    # v はコースから離れる向き（長方形の反対側の辺へ向かう向き）
    v = np.array([-u[1], u[0]])
    if np.dot(opposite - a, v) < 0:
        v = -v
    # コースを向いたとき左→右に席番号が増えるよう u をそろえる
    facing = -v
    right = np.array([-facing[1], facing[0]])
    origin = a
    if np.dot(u, right) < 0:
        u = -u
        origin = b
    width = np.linalg.norm(b - a)
    depth = abs(np.dot(opposite - a, v))
    rows = int(np.clip(depth // C.ROW_DEPTH, 1, C.MAX_ROWS))
    seats = max(1, int(width // C.SEAT_PITCH))
    # 地面の高さ：最前列の辺に沿って地形を測った中の最低値
    edge = np.linspace(a, b, 8)
    base_y = float(np.min(terrain.height_at(edge[:, 0], edge[:, 1])))
    return {
        "origin": [round(float(origin[0]), 2), round(base_y, 2), round(float(origin[1]), 2)],
        "u": [round(float(u[0]), 5), round(float(u[1]), 5)],
        "v": [round(float(v[0]), 5), round(float(v[1]), 5)],
        "rows": rows,
        "seatsPerRow": seats,
    }


def eye_position(frame, row: int, seat: int):
    """席(列 row, 番号 seat ともに0始まり)の目の位置 (x, y, z)。"""
    ox, oy, oz = frame["origin"]
    ux, uz = frame["u"]
    vx, vz = frame["v"]
    a = (seat + 0.5) * C.SEAT_PITCH
    b = (row + 0.5) * C.ROW_DEPTH
    return (ox + ux * a + vx * b,
            oy + (row + 1) * C.ROW_RISE + C.EYE_HEIGHT,
            oz + uz * a + vz * b)


# 料金（3日通し券の架空の価格。円）
PRICE = {
    "V1": 98000, "V2": 98000,
    "Q1": 76000, "Q2": 76000, "R": 72000, "S": 72000,
    "A1": 68000, "B1": 66000, "B2": 66000, "C": 58000,
    "D1〜D4": 54000, "D5": 54000, "E": 46000,
}
DEFAULT_PRICE = 38000


def build_stands(stand_polys, track_pts, terrain):
    out = []
    for name in sorted(stand_polys, key=lambda n: (n[0], n)):
        polys = [piece for poly in stand_polys[name] for piece in split_polygon(poly)]
        sections = []
        for k, poly in enumerate(polys):
            f = section_frame(poly, track_pts, terrain)
            f.update({"id": f"{name}-{k + 1}", "label": f"エリア{k + 1}",
                      "footprint": [[round(float(x), 1), round(float(z), 1)] for x, z in poly]})
            sections.append(f)
        total = sum(s["rows"] * s["seatsPerRow"] for s in sections)
        center = np.mean(np.vstack(stand_polys[name]), axis=0)
        out.append({"id": name, "name": f"{name}席", "price": PRICE.get(name, DEFAULT_PRICE),
                    "capacity": total, "center": [round(float(center[0]), 1), round(float(center[1]), 1)],
                    "sections": sections})
    return out
