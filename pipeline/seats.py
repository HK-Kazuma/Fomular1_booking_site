"""⑤ 席：スタンドの形（OSMの多角形）から、エリア・列・席番号と「目の位置」を計算する枠組みを作る。

考え方（コースに沿って作る）：
  1. 長方形に近いスタンド（V2・Q2など）は、実際の建物の長い辺の向きのまま約24mごとに切る。
     カーブしたスタンド（C・D・Eなど）は、近くのコース中心線を約24mごとに区切り、
     その区切り線（コースに直角な線）で多角形を切り分ける → 1切れ = 1エリア
  2. エリアの向き：長い辺（またはその場所のコースの進行方向）を u（席番号が増える向き。コースを向いて左→右）、
     コースから離れる向きを v（列番号が増える向き）にする → 必ずコースの方を向く
  3. 列ごとに、OSMの輪郭の中に収まる範囲だけ席を並べる（rowStart, rowSeats）
  4. 列ごとに地面の高さを測り、「前の列より1段高い」か「その列の地面より少し上」の高い方に段を置く
     （rowTops）→ 斜面に建つスタンドでも段が地面に埋まらない。
     地面が奥へ上がっている斜面のスタンドは1段を低く（HILLSIDE_RISE）して地面に沿わせ、宙に浮かないようにする。
     斜面のスタンドは、列の中も12席ごとのブロックで高さを変える（横方向の傾きにも沿う、棚田のような形）
  5. 席(列 r, 番号 s)の目の位置
       x, z = 原点 + u×(rowStart[r] + (s+0.5)×席幅) + v×(r+0.5)×列の奥行き
       y    = rowTops[r][s ÷ BLOCK_SEATS] + 目の高さ（列は12席ごとのブロックに分かれ、ブロックごとに高さを持つ）
ブラウザ側（js/booking/seatGeometry.js）でも同じ式で計算する。
[M1で書き直す予定のコンポーネント]
"""
import numpy as np
from shapely.geometry import LineString, Polygon

import config as C


def _tangents(track, k=12):
    """コース中心線の各点の進行方向（単位ベクトル）と左向きの法線。
    前後 k 点（約48m）先を結んだ向きにして、シケインのような細かい曲がりでは向きがぶれないようにする。"""
    t = np.roll(track, -k, axis=0) - np.roll(track, k, axis=0)
    t /= np.linalg.norm(t, axis=1, keepdims=True)
    left = np.c_[t[:, 1], -t[:, 0]]   # 進行方向を右に90°回した向き（Three.jsの座標で左側）
    return t, left


def _index_range(track, poly):
    """多角形に近いコース区間の点番号の範囲（スタート地点をまたぐ場合も連続した番号で返す）。"""
    n = len(track)
    c = np.array(poly.centroid.coords[0])
    k0 = int(np.argmin(np.linalg.norm(track - c, axis=1)))
    pts = np.array(poly.exterior.coords)
    near = np.array([int(np.argmin(np.linalg.norm(track - p, axis=1))) for p in pts])
    rel = (near - k0 + n // 2) % n - n // 2
    return k0 + rel.min(), k0 + rel.max(), k0


def split_along_track(poly_pts, track, tangents, lefts):
    """スタンドの多角形を、コースに直角な線で約 SECTION_LEN m ごとに切り分ける。
    戻り値：[(切れ端のPolygon, 中央のコース点番号, 外向き法線), ...]"""
    n = len(track)
    poly = Polygon(poly_pts).buffer(0)
    i0, i1, k0 = _index_range(track, poly)
    c = np.array(poly.centroid.coords[0])
    side = 1.0 if np.dot(c - track[k0], lefts[k0]) >= 0 else -1.0
    far = max(np.linalg.norm(np.array(poly.exterior.coords) - track[k0], axis=1)) + 30

    step = max(1, int(round(C.SECTION_LEN / 4.0)))       # 中心線の点は4m間隔
    cuts = list(range(i0 - 2, i1 + 3, step))
    if cuts[-1] < i1 + 2:
        cuts.append(cuts[-1] + step)
    pieces = []
    taken = None   # すでにエリアにした部分（切れ端どうしが重ならないように差し引く）
    for a, b in zip(cuts[:-1], cuts[1:]):
        pa, pb = track[a % n], track[b % n]
        na, nb = lefts[a % n] * side, lefts[b % n] * side
        # コース側から外へ向かう細長い帯（コースより内側には少しだけはみ出す）
        strip = Polygon([pa - na * 5, pa + na * far, pb + nb * far, pb - nb * 5]).buffer(0)
        part = poly.intersection(strip)
        if taken is not None:
            part = part.difference(taken)
        taken = strip if taken is None else taken.union(strip)
        geoms = getattr(part, "geoms", [part])
        for g in geoms:
            if g.geom_type == "Polygon" and g.area > 40:
                mid = ((a + b) // 2) % n
                pieces.append((g, track[mid], lefts[mid] * side))
    return pieces


def _min_rect_axis(poly):
    """多角形を囲む最小面積の長方形の、長い辺の向き（単位ベクトル）と面積の比（どれだけ長方形に近いか）。"""
    rect = poly.minimum_rotated_rectangle
    c = np.array(rect.exterior.coords)[:4]
    e1, e2 = c[1] - c[0], c[2] - c[1]
    axis = e1 if np.linalg.norm(e1) >= np.linalg.norm(e2) else e2
    return axis / np.linalg.norm(axis), poly.area / max(rect.area, 1e-9), max(np.linalg.norm(e1), np.linalg.norm(e2))


def split_rectangular(poly_pts, track):
    """長方形に近いスタンド（V2・Q2など）は、実際の建物の向き（長い辺）のまま SECTION_LEN m ごとに切る。"""
    poly = Polygon(poly_pts).buffer(0)
    axis, _, length = _min_rect_axis(poly)
    c = np.array(poly.centroid.coords[0])
    k = int(np.argmin(np.linalg.norm(track - c, axis=1)))
    v = np.array([-axis[1], axis[0]])
    if np.dot(c - track[k], v) < 0:
        v = -v                                            # コースから離れる向き
    pts = np.array(poly.exterior.coords)
    t = pts @ axis
    n = max(1, int(round(length / C.SECTION_LEN)))
    pieces = []
    for i in range(n):
        a = t.min() + (t.max() - t.min()) * i / n
        b = t.min() + (t.max() - t.min()) * (i + 1) / n
        far = 5000  # 帯は十分に長く（座標の原点からの距離より長く）
        band = Polygon([axis * a - v * far, axis * b - v * far, axis * b + v * far, axis * a + v * far])
        part = poly.intersection(band)
        for g in getattr(part, "geoms", [part]):
            if g.geom_type == "Polygon" and g.area > 40:
                pieces.append((g, track[k], v))
    return pieces


def ground_slope(piece, P, away, terrain):
    """エリアの地面が、コースから離れるにつれてどれだけ上がるか（m/m）。"""
    v = away / np.linalg.norm(away)
    pts = np.array(piece.exterior.coords)
    vv = (pts - P) @ v
    c = np.array(piece.centroid.coords[0])
    cv = (c - P) @ v
    front = c + v * (vv.min() - cv + 1.0)
    back = c + v * (vv.max() - cv - 1.0)
    depth = max(vv.max() - vv.min() - 2.0, 1.0)
    h = terrain.height_at(np.array([front[0], back[0]]), np.array([front[1], back[1]]))
    return float((h[1] - h[0]) / depth)


def section_frame(piece, P, away, terrain, min_rise=C.ROW_RISE, hillside=False):
    spec_pitch, depth_row = C.SEAT_PITCH, C.ROW_DEPTH
    v = away / np.linalg.norm(away)
    facing = -v
    u = np.array([-facing[1], facing[0]])               # コースを向いて右
    pts = np.array(piece.exterior.coords)
    uu, vv = (pts - P) @ u, (pts - P) @ v
    umin, umax, vmin, vmax = uu.min(), uu.max(), vv.min(), vv.max()
    origin2 = P + u * umin + v * vmin

    rows = int(np.clip((vmax - vmin) // depth_row, 1, C.MAX_ROWS))
    block_w = C.BLOCK_SEATS * spec_pitch
    row_start, row_seats, row_tops = [], [], []
    front = np.linspace(origin2, origin2 + u * (umax - umin), 10)
    front_ground = terrain.height_at(front[:, 0], front[:, 1])
    prev_tops, prev_start = [float(np.max(front_ground))], 0.0   # 1つ前の列のブロックごとの高さ

    def prev_top_at(a):
        """1つ前の列の、u位置 a（原点からm）にあるブロックの高さ"""
        k = int(np.clip((a - prev_start) // block_w, 0, len(prev_tops) - 1))
        return prev_tops[k]

    for r in range(rows):
        vc = vmin + (r + 0.5) * depth_row
        seg = piece.intersection(LineString([P + u * (umin - 1) + v * vc, P + u * (umax + 1) + v * vc]))
        if seg.is_empty:
            tops = [round(max(prev_tops) + min_rise, 2)]
            row_start.append(0.0); row_seats.append(0); row_tops.append(tops)
            prev_tops, prev_start = tops, 0.0
            continue
        coords = np.array([c for g in getattr(seg, "geoms", [seg]) for c in g.coords])
        ts = (coords - P) @ u
        s0, s1 = ts.min() + 0.15, ts.max() - 0.15
        seats = max(0, int((s1 - s0) // spec_pitch))
        start = float(s0 - umin)
        # 列を BLOCK_SEATS 席ごとのブロックに分け、ブロックごとに地面を測る
        nb = max(1, int(np.ceil(seats / C.BLOCK_SEATS)))
        tops = []
        for k in range(nb):
            a0 = s0 + k * block_w
            a1 = min(s0 + (k + 1) * block_w, s0 + max(seats, 1) * spec_pitch)
            line = np.linspace(0, 1, 6)[:, None]
            g_pts = np.vstack([(P + u * a0 + v * (vc + dv)) * (1 - line) + (P + u * a1 + v * (vc + dv)) * line
                               for dv in (-0.4, 0.4)])
            ground = float(np.max(terrain.height_at(g_pts[:, 0], g_pts[:, 1])))
            mid = start + (k + 0.5) * block_w
            tops.append(max(prev_top_at(mid) + min_rise, ground + 0.3))
        if not hillside:
            tops = [max(tops)] * nb            # 建物のスタンドは1列を水平にそろえる
        tops = [round(t, 2) for t in tops]
        row_start.append(round(start, 2))
        row_seats.append(seats)
        row_tops.append(tops)
        prev_tops, prev_start = tops, start

    # 空の列が後ろに続くなら切り落とす
    while rows > 1 and row_seats[-1] == 0:
        rows -= 1; row_start.pop(); row_seats.pop(); row_tops.pop()

    under = np.array(piece.exterior.coords)
    base = float(min(np.min(terrain.height_at(under[:, 0], under[:, 1])), np.min(front_ground))) - 1.5
    return {
        "origin": [round(float(origin2[0]), 2), round(float(np.min(front_ground)), 2), round(float(origin2[1]), 2)],
        "u": [round(float(u[0]), 5), round(float(u[1]), 5)],
        "v": [round(float(v[0]), 5), round(float(v[1]), 5)],
        "rows": rows,
        "rowStart": row_start,
        "rowSeats": row_seats,
        "rowTops": row_tops,
        "seatsPerRow": max(row_seats),
        "width": round(float(umax - umin), 2),
        "base": round(base, 2),
    }


def eye_position(frame, row: int, seat: int):
    """席(列 row, 番号 seat ともに0始まり)の目の位置 (x, y, z)。"""
    ox, _, oz = frame["origin"]
    ux, uz = frame["u"]
    vx, vz = frame["v"]
    a = frame["rowStart"][row] + (seat + 0.5) * C.SEAT_PITCH
    b = (row + 0.5) * C.ROW_DEPTH
    top = frame["rowTops"][row][seat // C.BLOCK_SEATS]
    return (ox + ux * a + vx * b, top + C.EYE_HEIGHT, oz + uz * a + vz * b)


# 料金（3日通し券の架空の価格。円）
PRICE = {
    "V1": 98000, "V2": 98000,
    "Q1": 76000, "Q2": 76000, "R": 72000, "S": 72000,
    "A1": 68000, "B1": 66000, "B2": 66000, "C": 58000,
    "D1〜D4": 54000, "D5": 54000, "E": 46000,
}
DEFAULT_PRICE = 38000


def build_stands(stand_polys, track_pts, terrain):
    tangents, lefts = _tangents(track_pts)
    out = []
    for name in sorted(stand_polys, key=lambda n: (n[0], n)):
        pieces = []
        for poly in stand_polys[name]:
            _, fill, _ = _min_rect_axis(Polygon(poly).buffer(0))
            if fill > 0.85:
                pieces += split_rectangular(poly, track_pts)            # まっすぐなスタンド：建物の向きのまま
            else:
                pieces += split_along_track(poly, track_pts, tangents, lefts)  # カーブしたスタンド：コースに沿って
        # 地面が奥に向かって上がっているスタンド（斜面の観客席）は、段を地面に沿わせる。
        # 平らな所に建つスタンドは、1列ごとに ROW_RISE ずつ高くする（建物としてのスタンド）
        slopes = [ground_slope(pc, P, away, terrain) for pc, P, away in pieces]
        hillside = bool(slopes) and float(np.median(slopes)) * C.ROW_DEPTH >= C.HILLSIDE_SLOPE
        min_rise = C.HILLSIDE_RISE if hillside else C.ROW_RISE
        sections = []
        for piece, P, away in pieces:
            f = section_frame(piece, P, away, terrain, min_rise, hillside)
            if sum(f["rowSeats"]) < 20 or f["seatsPerRow"] < 10:
                continue
            k = len(sections) + 1
            f.update({"id": f"{name}-{k}", "label": f"エリア{k}",
                      "footprint": [[round(float(x), 1), round(float(z), 1)] for x, z in piece.exterior.coords[:-1]]})
            sections.append(f)
        total = sum(sum(s["rowSeats"]) for s in sections)
        center = np.mean(np.vstack(stand_polys[name]), axis=0)
        out.append({"id": name, "name": f"{name}席", "price": PRICE.get(name, DEFAULT_PRICE), "hillside": hillside,
                    "capacity": total, "center": [round(float(center[0]), 1), round(float(center[1]), 1)],
                    "sections": sections})
    return out
