"""⑤ 席：スタンドの形（OSMの多角形）から、エリア・列・席番号と「目の位置」を計算する枠組みを作る。

考え方（コースに沿って作る）：
  1. 長方形に近いスタンド（V2・Q2など）は、実際の建物の長い辺の向きのまま約24mごとに切る。
     カーブしたスタンド（D・Eなど）は、近くのコース中心線を約24mごとに区切り、
     その区切り線（コースに直角な線）で多角形を切り分ける → 1切れ = 1エリア
     コースから離れて建つスタンド（C。FOLLOW_EDGE）は、コースではなくスタンド自身の最前列の線で同じように切り、
     段の高さは地面に当てはめた平面に沿わせる（航空写真の段の向き・写真の一直線の列に合わせる）
     公式の座席表があるスタンドは、24m ごとではなく公式のブロックの数・幅の比で切り、列数を公式のブロックの列数で打ち切る
     （official_blocks・official_pieces。1切れ = 1ブロック）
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
from pathlib import Path

import numpy as np
import shapely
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


def front_edge(poly, track, step=1.0):
    """多角形の輪郭のうち、コースの方を向いている辺（スタンドの最前列の線）を、端から端への折れ線で返す。"""
    ring = poly.exterior
    if not ring.is_ccw:
        ring = type(ring)(list(ring.coords)[::-1])
    L = ring.length
    p = np.array([ring.interpolate(d).coords[0] for d in np.arange(0, L, step)])
    t = np.roll(p, -2, axis=0) - np.roll(p, 2, axis=0)
    t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-9)
    out = np.c_[t[:, 1], -t[:, 0]]                       # 反時計回りの輪郭の外向き（右手側）
    near = track[np.argmin(np.linalg.norm(track[None, :, :] - p[:, None, :], axis=2), axis=1)]
    w = near - p
    w /= np.linalg.norm(w, axis=1, keepdims=True)
    front = np.sum(out * w, axis=1) > 0.5
    # 輪郭は輪になっているので、コースを向いた点がいちばん長く続く所を取る
    n = len(p)
    best, run, start = (0, 0), 0, 0
    for i in range(2 * n):
        if front[i % n]:
            run += 1
            if run > best[0]:
                best = (run, i - run + 1)
        else:
            run = 0
        if run >= n:
            break
    length, s0 = best
    return p[[(s0 + k) % n for k in range(length)]]


def split_along_edge(poly_pts, track, smooth=8.0):
    """スタンド自身の最前列の線（コースを向いた輪郭）に沿って、約 SECTION_LEN m ごとに直角に切る。
    コースから離れて建ち、コースと曲がり方が違うスタンド（C 席など）用：列が実際の段のとおり、スタンドの長い辺に平行になる。"""
    from scipy.ndimage import gaussian_filter1d
    poly = Polygon(poly_pts).buffer(0)
    edge = front_edge(poly, track)
    # エリアの番号をコースの進む向きにそろえる（ほかのスタンドと同じ）
    j = int(np.argmin(np.linalg.norm(track - edge[len(edge) // 2], axis=1)))
    if np.dot(edge[-1] - edge[0], track[(j + 1) % len(track)] - track[j - 1]) < 0:
        edge = edge[::-1]
    edge = np.c_[gaussian_filter1d(edge[:, 0], smooth, mode="nearest"), gaussian_filter1d(edge[:, 1], smooth, mode="nearest")]
    seg = np.r_[0, np.cumsum(np.linalg.norm(np.diff(edge, axis=0), axis=1))]
    d = np.arange(0, seg[-1] + 1e-6, 4.0)                 # 4m 間隔に置き直す
    line = np.c_[np.interp(d, seg, edge[:, 0]), np.interp(d, seg, edge[:, 1])]
    n = len(line)
    t = np.gradient(line, axis=0)
    t /= np.linalg.norm(t, axis=1, keepdims=True)
    lefts = np.c_[t[:, 1], -t[:, 0]]
    c = np.array(poly.centroid.coords[0])
    k0 = int(np.argmin(np.linalg.norm(line - c, axis=1)))
    side = 1.0 if np.dot(c - line[k0], lefts[k0]) >= 0 else -1.0   # スタンドのある側（コースから離れる向き）
    far = max(np.linalg.norm(np.array(poly.exterior.coords) - line[k0], axis=1)) + 30

    # スタンドの長さを等分する（端に細い切れ端が残らないように）
    count = max(1, int(round(seg[-1] / C.SECTION_LEN)))
    idx = [int(round((n - 1) * i / count)) for i in range(count + 1)]
    cuts = [(line[i], lefts[i] * side) for i in idx]
    # 両端は、となりの切り目と平行に遠くまで伸ばす（輪郭の角で線が曲がっても帯がねじれないように）
    a, b = idx[1] if count > 1 else idx[0], idx[-2] if count > 1 else idx[-1]
    cuts[0] = (line[a] - t[a] * (far + 4.0 * a), lefts[a] * side)
    cuts[-1] = (line[b] + t[b] * (far + 4.0 * (n - 1 - b)), lefts[b] * side)
    pieces, taken = [], None
    for k, ((pa, na), (pb, nb)) in enumerate(zip(cuts[:-1], cuts[1:])):
        strip = Polygon([pa - na * 10, pa + na * far, pb + nb * far, pb - nb * 10]).buffer(0)
        part = poly.intersection(strip)
        if taken is not None:
            part = part.difference(taken)
        taken = strip if taken is None else taken.union(strip)
        mid = (idx[k] + idx[k + 1]) // 2                  # 帯の中央の最前列の線の向きで並べる
        for g in getattr(part, "geoms", [part]):
            if g.geom_type == "Polygon" and g.area > 40:
                pieces.append((g, line[mid], lefts[mid] * side))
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


def ground_plane(piece, P, u, v, terrain, step=2.0):
    """エリアの下の地面に当てはめた平面 [c0, cu, cv]（高さ = c0 + cu×(Pからのu) + cv×(Pからのv)）。
    c0 は、平面が地面のどこよりも下にならないように持ち上げてある（段が地面に埋まらない）。"""
    x0, z0, x1, z1 = piece.bounds
    gx, gz = np.meshgrid(np.arange(x0, x1, step), np.arange(z0, z1, step))
    pts = np.c_[gx.ravel(), gz.ravel()]
    pts = pts[shapely.contains_xy(piece, pts[:, 0], pts[:, 1])]
    if len(pts) < 6:
        pts = np.array(piece.exterior.coords)
    h = terrain.height_at(pts[:, 0], pts[:, 1])
    A = np.c_[np.ones(len(pts)), (pts - P) @ u, (pts - P) @ v]
    c, *_ = np.linalg.lstsq(A, h, rcond=None)
    c[0] += float(np.max(h - A @ c))
    return c


def section_frame(piece, P, away, terrain, min_rise=C.ROW_RISE, hillside=False, planar=False, aisle=(0.0, 0.0),
                  max_rows=None):
    """planar … 地面の細かい凹凸を拾わず、エリアの下の地面に当てはめた平面に沿って段を置く（列が一直線につながる）
    aisle  … 列の左の端・右の端（コースを向いて）に空ける階段の幅(m)。席はその内側に並べる
    max_rows … 列数の上限（公式の座席表のブロックの列数。None なら上限なし）。
               上限をかけるときは、輪郭の角で前に席の無い列を除き、席のある最初の列を1列目にする"""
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
    plane = None
    if planar:
        plane = ground_plane(piece, P, u, v, terrain)      # ブロックの位置（a0, a1, vc）と同じく P から測る
        prev_tops = [-np.inf]                              # 平面はもう地面より上にあるので、最前列の地面で持ち上げない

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
        s0, s1 = ts.min() + 0.15 + aisle[0], ts.max() - 0.15 - aisle[1]
        seats = max(0, int((s1 - s0) // spec_pitch))
        start = float(s0 - umin)
        # 列を BLOCK_SEATS 席ごとのブロックに分け、ブロックごとに地面を測る
        nb = max(1, int(np.ceil(seats / C.BLOCK_SEATS)))
        tops = []
        for k in range(nb):
            a0 = s0 + k * block_w
            a1 = min(s0 + (k + 1) * block_w, s0 + max(seats, 1) * spec_pitch)
            line = np.linspace(0, 1, 6)[:, None]
            if plane is not None:
                ground = float(plane[0] + plane[1] * (a0 + a1) / 2 + plane[2] * vc)
            else:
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

    # 公式のブロック：前の席の無い列（輪郭の角）は除いて、席のある最初の列を1列目にし（公式の列番号とそろえる）、
    # 公式の列数で打ち切る。原点はその列の前の線まで後ろへずらす（席の位置の式はそのまま）
    if max_rows:
        first = next((r for r, n in enumerate(row_seats) if n > 0), 0)
        origin2 = origin2 + v * first * depth_row
        rows = min(rows - first, max_rows)
        row_start, row_seats, row_tops = row_start[first:first + rows], row_seats[first:first + rows], row_tops[first:first + rows]
    # 空の列が後ろに続くなら切り落とす
    while rows > 1 and row_seats[-1] == 0:
        rows -= 1; row_start.pop(); row_seats.pop(); row_tops.pop()

    under = np.array(piece.exterior.coords)
    base = float(min(np.min(terrain.height_at(under[:, 0], under[:, 1])), np.min(front_ground))) - 1.5
    extra = {"aisles": [aisle[0], aisle[1]]} if any(aisle) else {}
    return {
        **extra,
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

# 列をスタンド自身の最前列の線に平行にするスタンド（航空写真で、段がコースの曲がりではなくスタンドの長い辺に沿っているもの）。
# C 席はコースから約60m離れて真っすぐ建つので、コースの法線で切ると両端（2コーナー側・S字側）の列が30°以上ねじれる。
# 段の高さも、エリアの下の地面に当てはめた平面に沿わせる（斜面を切って作った観客席で、列が一直線につながっている）
FOLLOW_EDGE = {"C"}

# 席の横に階段（通路）を空けるスタンド：幅(m)。D 席の写真では、ベンチの列のあいだにコンクリートの階段がある。
# エリアの左の端（コースを向いて。となりのエリアとの境）に1本、スタンドの右の端（最初のエリアの右）にも1本空ける。
# エリアはコースの進む向きに並び、エリアの左の端がつぎのエリアの右の端と接する（split_along_track）
AISLE = {"D1〜D4": 1.2, "D5": 1.2}

# 2階席：1階席（下の段のスタンド）の後ろの列の上へ張り出して建つスタンド。名前 → (1階席の名前, 張り出し m)。
# B 席の写真では、B2 の床が B1 の後ろの列の上に張り出し（B1 の後ろは屋根の下）、B2 は1階の上から段が始まる。
# OSM の輪郭は B1（前）と B2（後ろ）が並んでいるだけなので、B2 の段を B1 の後ろの列の上の高さまで上げる。
# 張り出し（床・前の看板・手すり）は pipeline/model_b_stand.py のモデル
UPPER_TIER = {"B2": ("B1", 4.8)}      # 張り出し 4.8m ＝ 6段 × 列の奥行き 0.8m
# 張り出しの形（model_b_stand.py もこの値で作る）：B2 の段の傾きのまま、前へ STEP_D ごとに UPPER_STEP_RISE 下がる段。
# 先の端に梁（看板）と手すり。前へ下げるほど、2階の最前列から手前（通路・金網）が手すりに隠れずに見える
UPPER_HEADROOM = 2.2    # 張り出しの下：1階席の段の上から、張り出しの先の梁の下まで
UPPER_SLAB = 0.5        # 張り出しの床の厚さ
UPPER_BEAM = 0.6        # 先の梁が床の裏から下へ出る深さ（梁の前の面に大きな看板。写真では1階席から見上げる白・赤の帯）
UPPER_STEPS, UPPER_STEP_RISE = 6, 0.2    # 張り出しの段の数（奥行きは列と同じ）と、1段の下がり
# 2階席は柱で持ち上げた斜めの床（下は1階席の後ろから続く通路。柱・階段・部屋は model_b_stand.py）。
# 段は列の上面からこの厚さだけ（stands.js が section.deckDepth を見て、地面まで埋めずに床の厚さで止める）。
# 張り出しの裏（最初の段の下）と同じ高さにそろえる
UPPER_DECK = UPPER_STEP_RISE + UPPER_SLAB

# 足場の仮設席：段を地面に沿わせず、1列ごとに一定の高さ（rise）ずつ上がる鉄の床を、足場で持ち上げる。名前 → (rise, clear, deck)。
#   rise  … 1列の上がり(m)。全部のブロックで同じ高さの段にする（写真：1枚の床が端から端までつながる）
#   clear … どの列も、その列の下の地面の一番高い所よりこれだけ上（最前列の高さは、これを満たす一番低い高さ）
#   deck  … 段は列の上面からこの厚さだけ（stands.js が section.deckDepth を見て、地面まで埋めずに床の厚さで止める）。
#           1列の上がりより厚くして、段と段のあいだの立ち上がりにすき間を作らない
# H 席（斜面に建つ足場の段。H 席の写真）：地面は国土地理院の標高（斜面がガードレールのすぐ裏から上がる。
# 整地したサイトの地形ではない。model_h_stand.py が同じ標高で斜面を作る）。最前列は斜面の上 約1〜2m、
# 最後列の後ろの通路は裏の平らな所より 約1.2m 上（後ろへ下りる階段）。
# 足場・手すり・横の階段・後ろの通路は pipeline/model_h_stand.py
SCAFFOLD = {"H": (0.40, 0.3, 0.5)}

# グループ席（ボックス）に作りかえた、後ろの列：スタンドの名前 → 列数。
# S 席は上の 10 列ぶん（奥行き 8m）を、3段のボックス席「S-BOX」にしてある（公式のページ・写真）。
# その列は席を作らず、段の高さだけを section.box に残す（pipeline/model_s_box.py がボックスの床の高さに使う）
BOX_ROWS = {"S": 10}


# 公式の座席表（pipeline/official/seat_charts.json。official_charts.py が公式PDFから作る）のブロック構成に、エリアと列を合わせる。
#   ・エリアの数と名前 ＝ 公式のブロック（「Aブロック」など）。幅は公式の1列の最大席数の比で、スタンドの長さを分ける
#   ・列数 ＝ OSM の輪郭に入る列数を、そのブロックの公式の列数で打ち切る（実際には無い奥の列を作らない）
# 公式のスタンドの名前 ← このリポジトリのスタンドの名前（OSM の名前の付け方が違う所）。公式の席に無いもの（L・N）は今までどおり
OFFICIAL_STAND = {"D1〜D4": "D", "D5": "D"}
# 公式のブロック構成に合わせないスタンド（OSM の輪郭を約24mごとに切った「エリア」と、輪郭に入るだけの列のまま）：
#   B1・B2 … model_b_stand.py（2階席の張り出し・柱・階段）が B1 の列の並びと B2 の段に合わせてある
#   V1・V2 … model_main_stand.py（V2 の屋根・V1 の上のガラスの建物）が V1・V2 の後ろの列の高さに合わせてある
# 先にモデルの方を直してから、ここから外す
OFFICIAL_SKIP = {"B1", "B2", "V1", "V2"}
CUT_STEP = 1.0          # ブロックの切り目を探す間隔(m)
# 輪郭ごとに公式のブロックを決めて割り当てるスタンド：名前 → 輪郭ごとの (部分の名前, ブロック)。
# 順は features.EXTRA_STANDS の部分の順（コースの進む向き）。ブロックは部分の中でコースの進む向きに並べる。
# I 席の公式の座席表（21 ブロック）は略図で、ブロックがどの仮設席かは書いていない。1列の席数・列数のまとまりから：
#   A〜J（12列。8席が9つと20席の I）… I 席の段（OSM の輪郭の長さ 約54m に 92 席/列 が入る）
#   AA〜AH（10〜11列）… 2つずつ I-1〜I-4（配置図の4つの仮設席。長さ 12〜16.5m）
#   AJ〜AL（12列）… I-5
PART_BLOCKS = {
    "I": [("I-1", "AA AB"), ("I-2", "AC AD"), ("I-3", "AE AF"), ("I-4", "AG AH"),
          ("I", "A B C D E F G H I J"), ("I-5", "AJ AK AL")],
}


def official_blocks():
    """公式の席種 → [(ブロック名, 列数, 1列の最大席数), …]。公式のデータが無ければ {}。
    並びは記号の順（A, B, …, Z, AA, AB, …, BA, …）。公式の図は略図で、ブロックのスタンド上の位置は分からないので、
    記号の順にコースの進む向きへ並べる。
    official_charts.py が名前を読めなかったブロック（""）は、1文字の記号の抜けが1つだけならその記号にする（E席の I）"""
    import json
    path = Path(__file__).resolve().parent / "official" / "seat_charts.json"
    if not path.exists():
        return {}
    out = {}
    for g, chart in json.loads(path.read_text(encoding="utf-8")).items():
        blocks = dict(chart["blocks"])
        if "" in blocks:
            single = sorted(b for b in blocks if len(b) == 1)
            missing = [chr(c) for c in range(ord("A"), ord(single[-1]) + 1) if chr(c) not in blocks] if single else []
            if len(missing) == 1:
                blocks[missing[0]] = blocks.pop("")
        names = sorted(blocks, key=lambda b: (len(b.rstrip("'")), b))
        out[g] = [(b, blocks[b]["rows"], blocks[b]["maxSeatsPerRow"]) for b in names]
    return out


def _densify(p, nrm, step=CUT_STEP):
    """折れ線の点 p と、点ごとの向き nrm を step m ごとに置き直す（向きは単位ベクトルに直す）"""
    seg = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
    if seg[-1] <= 0:
        return p, nrm
    d = np.linspace(0, seg[-1], max(2, int(np.ceil(seg[-1] / step)) + 1))
    q = np.c_[np.interp(d, seg, p[:, 0]), np.interp(d, seg, p[:, 1])]
    m = np.c_[np.interp(d, seg, nrm[:, 0]), np.interp(d, seg, nrm[:, 1])]
    return q, m / np.linalg.norm(m, axis=1, keepdims=True)


class CutLines:
    """スタンドの多角形を切る線（コース側から外へ向かう線）を、スタンドの端から端まで約 CUT_STEP m ごとに並べたもの。
    切り方の向きは、エリアの切り方（split_along_track・split_along_edge・split_rectangular）と同じ。
    線 j と線 j' のあいだの帯がエリアになる。ref_p・ref_a は、その帯の中央の線で並べるときの基準点と外向き"""

    def __init__(self, name, poly_pts, track, tangents, lefts):
        poly = self.poly = Polygon(poly_pts).buffer(0)
        _, fill, _ = _min_rect_axis(poly)
        if name in FOLLOW_EDGE:
            self._edge(poly, track)
        elif fill > 0.85:
            self._rect(poly, track, tangents)
        else:
            self._track(poly, track, lefts)

    def _track(self, poly, track, lefts):
        n = len(track)
        i0, i1, k0 = _index_range(track, poly)
        c = np.array(poly.centroid.coords[0])
        side = 1.0 if np.dot(c - track[k0], lefts[k0]) >= 0 else -1.0
        idx = np.arange(i0 - 2, i1 + 3) % n
        self.pts, self.nrm = _densify(track[idx], lefts[idx] * side)
        self.ref_p, self.ref_a = self.pts, self.nrm
        self.back, self.far = 5.0, max(np.linalg.norm(np.array(poly.exterior.coords) - track[k0], axis=1)) + 30

    def _edge(self, poly, track, smooth=8.0):
        from scipy.ndimage import gaussian_filter1d
        edge = front_edge(poly, track)
        j = int(np.argmin(np.linalg.norm(track - edge[len(edge) // 2], axis=1)))
        if np.dot(edge[-1] - edge[0], track[(j + 1) % len(track)] - track[j - 1]) < 0:
            edge = edge[::-1]
        edge = np.c_[gaussian_filter1d(edge[:, 0], smooth, mode="nearest"), gaussian_filter1d(edge[:, 1], smooth, mode="nearest")]
        seg = np.r_[0, np.cumsum(np.linalg.norm(np.diff(edge, axis=0), axis=1))]
        d = np.arange(0, seg[-1] + 1e-6, 4.0)
        line = np.c_[np.interp(d, seg, edge[:, 0]), np.interp(d, seg, edge[:, 1])]
        n = len(line)
        t = np.gradient(line, axis=0)
        t /= np.linalg.norm(t, axis=1, keepdims=True)
        lefts = np.c_[t[:, 1], -t[:, 0]]
        c = np.array(poly.centroid.coords[0])
        k0 = int(np.argmin(np.linalg.norm(line - c, axis=1)))
        side = 1.0 if np.dot(c - line[k0], lefts[k0]) >= 0 else -1.0
        far = max(np.linalg.norm(np.array(poly.exterior.coords) - line[k0], axis=1)) + 30
        # 両端の約24mは、輪郭の角で最前列の線が回り込み、切り目の線どうしが交わる。そこは内側の線と平行な線を、
        # 線の向きのまま外へ伸ばした位置に並べる（split_along_edge で両端の帯を平行に伸ばすのと同じ考え）
        e = int(round(C.SECTION_LEN / 4.0))
        a, b = (e, n - 1 - e) if n > 2 * e + 1 else (0, n - 1)
        pts, nrm = _densify(line[a:b + 1], lefts[a:b + 1] * side)
        ext = lambda k, sign, reach: [line[k] + sign * t[k] * d for d in [*np.arange(CUT_STEP, reach, CUT_STEP), far + reach]]
        pre, post = ext(a, -1, 4.0 * a + 10)[::-1], ext(b, 1, 4.0 * (n - 1 - b) + 10)
        na, nb = lefts[a] * side, lefts[b] * side
        self.pts = np.vstack([*pre, pts, *post])
        self.nrm = np.vstack([np.repeat(na[None], len(pre), 0), nrm, np.repeat(nb[None], len(post), 0)])
        self.ref_p = np.vstack([np.repeat(line[a][None], len(pre), 0), pts, np.repeat(line[b][None], len(post), 0)])
        self.ref_a = self.nrm
        self.back, self.far = 10.0, far

    def _rect(self, poly, track, tangents):
        axis, _, _ = _min_rect_axis(poly)
        c = np.array(poly.centroid.coords[0])
        k = int(np.argmin(np.linalg.norm(track - c, axis=1)))
        if np.dot(axis, tangents[k]) < 0:
            axis = -axis                                  # ブロックの並びをコースの進む向きにそろえる
        v = np.array([-axis[1], axis[0]])
        if np.dot(c - track[k], v) < 0:
            v = -v
        t = np.array(poly.exterior.coords) @ axis
        ts = np.linspace(t.min() - 0.5, t.max() + 0.5, max(2, int(np.ceil((np.ptp(t) + 1) / CUT_STEP)) + 1))
        self.pts = axis[None, :] * ts[:, None]
        self.nrm = np.repeat(v[None, :], len(ts), axis=0)
        self.ref_p = np.repeat(track[k][None, :], len(ts), axis=0)
        self.ref_a = self.nrm
        self.back = self.far = 5000.0

    def strip(self, j0, j1):
        pa, pb, na, nb = self.pts[j0], self.pts[j1], self.nrm[j0], self.nrm[j1]
        return Polygon([pa - na * self.back, pa + na * self.far, pb + nb * self.far, pb - nb * self.back]).buffer(0)

    def widths(self):
        """線と線のあいだの細い帯ごとの、スタンドの幅（帯の中の輪郭を、コースに沿う向きに測った長さ m）"""
        out, taken = [], None
        for j in range(len(self.pts) - 1):
            strip = self.strip(j, j + 1)
            part = self.poly.intersection(strip)
            if taken is not None:
                part = part.difference(taken)
            taken = strip if taken is None else taken.union(strip)
            if part.is_empty or part.area < 1e-3:
                out.append(0.0)
                continue
            a = (self.nrm[j] + self.nrm[j + 1]) / 2
            u = np.array([-a[1], a[0]]) / np.linalg.norm(a)
            pts = np.array([q for g in getattr(part, "geoms", [part]) if g.geom_type == "Polygon" for q in g.exterior.coords])
            out.append(float(np.ptp(pts @ u)) if len(pts) else 0.0)
        return np.array(out)

    def pieces(self, bounds):
        """切り目の線の番号 bounds（[0, …, 最後]）で切った切れ端：[(Polygon, P, away), …]（ブロックごとに1つ）"""
        out, taken = [], None
        for j0, j1 in zip(bounds[:-1], bounds[1:]):
            strip = self.strip(j0, j1)
            part = self.poly.intersection(strip)
            if taken is not None:
                part = part.difference(taken)
            taken = strip if taken is None else taken.union(strip)
            polys = [g for g in getattr(part, "geoms", [part]) if g.geom_type == "Polygon"]
            jm = (j0 + j1) // 2
            # 輪郭のくびれで2つに分かれたら大きい方（小さい方は今までのエリアでも捨てていた大きさ）
            out.append((max(polys, key=lambda g: g.area) if polys else None, self.ref_p[jm], self.ref_a[jm]))
        return out


def _progress(track, p, ref):
    """コース上の位置（中心線の点の番号。ref の点からの差。スタート地点をまたいでも連続）"""
    n = len(track)
    k = int(np.argmin(np.linalg.norm(track - p, axis=1)))
    return (k - ref + n // 2) % n - n // 2


def official_pieces(parts, blocks, track, tangents, lefts):
    """公式の1つの席種のブロックを、このリポジトリのスタンドの多角形（1つ以上。D は D1〜D4 と D5）に割り当てて切る。
    parts  … [(スタンドの名前, 多角形の点), …]
    blocks … official_blocks() の1席種ぶん（記号の順）
    戻り値：[(スタンドの名前, Polygon, P, away, ブロック名, 列数), …]
    ・多角形をコースの進む向きに並べ、つなげた長さを、ブロックの1列の最大席数の比で分ける（ブロックの中心がある多角形に入れる）
    ・どの多角形にも少なくとも1ブロック入れる（となりの多角形から端のブロックを1つ回す）"""
    ref = int(np.argmin(np.linalg.norm(track - np.mean([np.mean(p, axis=0) for _, p in parts], axis=0), axis=1)))
    cuts = [(name, CutLines(name, pts, track, tangents, lefts)) for name, pts in parts]
    cuts.sort(key=lambda nc: _progress(track, np.array(nc[1].poly.centroid.coords[0]), ref))
    widths = [c.widths() for _, c in cuts]
    total = np.array([w.sum() for w in widths])
    starts = np.r_[0, np.cumsum(total)]
    wb = np.array([b[2] for b in blocks], float)
    centers = (np.cumsum(wb) - wb / 2) / wb.sum() * starts[-1]
    owner = np.clip(np.searchsorted(starts, centers, side="right") - 1, 0, len(cuts) - 1)
    groups = [list(np.flatnonzero(owner == i)) for i in range(len(cuts))]
    for i, g in enumerate(groups):
        if g:
            continue
        if i > 0 and len(groups[i - 1]) > 1:
            g.append(groups[i - 1].pop())
        elif i + 1 < len(groups) and len(groups[i + 1]) > 1:
            g.append(groups[i + 1].pop(0))

    out = []
    for (name, cl), w, g in zip(cuts, widths, groups):
        if not g:
            continue
        # 幅の無い帯（輪郭の外・切り目の線が交わる所）は数えない：どのブロックにも幅のある帯が少なくとも1本入るように
        pos = np.flatnonzero(w > 0.05)
        cum = np.r_[0, np.cumsum(w[pos])]
        frac = np.cumsum(wb[g])[:-1] / wb[g].sum() * cum[-1]
        bounds, prev = [0], 0
        for k, target in enumerate(frac):
            i = int(np.clip(np.argmin(np.abs(cum - target)), prev + 1, len(pos) - (len(frac) - k)))
            bounds.append(int(pos[i]))                    # i 本目の幅のある帯から次のブロック
            prev = i
        bounds.append(len(w))
        for (piece, P, away), bi in zip(cl.pieces(bounds), g):
            if piece is not None and piece.area > 1.0:
                b, rows, _ = blocks[bi]
                out.append((name, piece, P, away, b, rows))
    return out


def raise_upper_tier(upper, lower, overhang):
    """2階席（upper）の段を、1階席（lower）の張り出しの下になる列より上へ持ち上げる。
    最前列の段 = 張り出しの下の1階席の段の一番高い所 + 天井までの高さ + 床の厚さ + 通路からの段差。
    そこから1列ごとに ROW_RISE ずつ上げる（建物のスタンドと同じ）。2階の床は全体で同じ高さ"""
    reach = shapely.union_all([Polygon(s["footprint"]) for s in upper["sections"]]).buffer(overhang + 0.5)
    under = []
    for sec in lower["sections"]:
        o, u, v = np.array(sec["origin"])[[0, 2]], np.array(sec["u"]), np.array(sec["v"])
        for r, (start, n, tops) in enumerate(zip(sec["rowStart"], sec["rowSeats"], sec["rowTops"])):
            for k, top in enumerate(tops):
                a = start + min((k + 0.5) * C.BLOCK_SEATS, max(n, 1) - 0.5) * C.SEAT_PITCH
                p = o + u * a + v * (r + 0.5) * C.ROW_DEPTH
                if shapely.contains_xy(reach, p[0], p[1]):
                    under.append(top)
    if not under:
        return None
    drop = UPPER_STEPS * UPPER_STEP_RISE
    deck = max(under) + UPPER_HEADROOM + UPPER_BEAM + UPPER_SLAB + drop
    for sec in upper["sections"]:
        sec["rowTops"] = [[round(deck + r * C.ROW_RISE, 2)] * len(tops) for r, tops in enumerate(sec["rowTops"])]
        sec["deckDepth"] = round(UPPER_DECK, 2)
    upper["upper"] = {"over": lower["id"], "overhang": overhang, "steps": UPPER_STEPS, "stepRise": UPPER_STEP_RISE,
                      "slab": UPPER_SLAB, "beam": UPPER_BEAM, "lowerTop": round(max(under), 2)}
    return deck


def scaffold_tiers(stand, terrain, rise, clear, deck):
    """足場の仮設席（SCAFFOLD）：全部のブロックの段を、同じ高さから1列ごとに rise ずつ上げる。
    最前列の高さは、どの列もその下の地面より clear 以上 上になる一番低い高さ。段の厚さは deck"""
    need = -np.inf
    for sec in stand["sections"]:
        o, u, v = np.array(sec["origin"])[[0, 2]], np.array(sec["u"]), np.array(sec["v"])
        a = np.linspace(0.0, sec["width"], 12)
        for r in range(sec["rows"]):
            b = np.array([r, r + 0.5, r + 1.0]) * C.ROW_DEPTH
            p = (o + a[:, None, None] * u + b[None, :, None] * v).reshape(-1, 2)
            need = max(need, float(np.max(terrain.height_at(p[:, 0], p[:, 1]))) + clear - r * rise)
    for sec in stand["sections"]:
        sec["rowTops"] = [[round(need + r * rise, 2)] * len(tops) for r, tops in enumerate(sec["rowTops"])]
        sec["deckDepth"] = round(deck, 2)
    stand["scaffold"] = {"rise": rise, "deck": deck}
    return need


def reserve_box_rows(stand, n):
    """スタンドの後ろの n 列を、ボックス席にする：席の列から外し、段の高さ（rowTops）を section.box に残す"""
    for sec in stand["sections"]:
        keep = max(1, sec["rows"] - n)
        sec["box"] = {"fromRow": keep, "rows": sec["rows"] - keep, "rowTops": sec["rowTops"][keep:]}
        sec["rows"] = keep
        for k in ("rowStart", "rowSeats", "rowTops"):
            sec[k] = sec[k][:keep]
        sec["seatsPerRow"] = max(sec["rowSeats"])
    stand["capacity"] = sum(sum(s["rowSeats"]) for s in stand["sections"])


def build_stands(stand_polys, track_pts, terrain, official=True):
    """official … 公式の座席表のブロック構成（official_blocks()）にエリアと列を合わせる（OFFICIAL_SKIP と公式に無いスタンドは除く）。
    False なら今までどおり（OSM の輪郭を約24mごとに切ったエリアと、輪郭に入るだけの列）"""
    tangents, lefts = _tangents(track_pts)
    planned = {}                                          # スタンドの名前 → [(切れ端, P, away, ブロック名, 列数, 部分の名前), …]
    if official:
        for g, blocks in official_blocks().items():
            names = [n for n in sorted(stand_polys) if OFFICIAL_STAND.get(n, n) == g and n not in OFFICIAL_SKIP]
            for n in [n for n in names if n in PART_BLOCKS]:
                # 輪郭ごとに決めたブロックだけで切る
                if len(PART_BLOCKS[n]) != len(stand_polys[n]):
                    print(f"  {n}: 輪郭 {len(stand_polys[n])} つと PART_BLOCKS の部分 {len(PART_BLOCKS[n])} つが合わない")
                for (part, want), pts in zip(PART_BLOCKS[n], stand_polys[n]):
                    sub = [b for b in blocks if b[0] in want.split()]
                    for name, piece, P, away, b, rows in official_pieces([(n, pts)], sub, track_pts, tangents, lefts):
                        planned.setdefault(name, []).append((piece, P, away, b, rows, part))
            parts = [(n, pts) for n in names if n not in PART_BLOCKS for pts in stand_polys[n]]
            if not parts:
                continue
            for name, piece, P, away, b, rows in official_pieces(parts, blocks, track_pts, tangents, lefts):
                planned.setdefault(name, []).append((piece, P, away, b, rows, None))
    out = []
    for name in sorted(stand_polys, key=lambda n: (n[0], n)):
        if name in planned:
            pieces = planned[name]
        else:
            pieces = []
            for poly in stand_polys[name]:
                _, fill, _ = _min_rect_axis(Polygon(poly).buffer(0))
                if name in FOLLOW_EDGE:
                    got = split_along_edge(poly, track_pts)             # コースと離れたスタンド：自分の最前列の線に沿って
                elif fill > 0.85:
                    got = split_rectangular(poly, track_pts)            # まっすぐなスタンド：建物の向きのまま
                else:
                    got = split_along_track(poly, track_pts, tangents, lefts)  # カーブしたスタンド：コースに沿って
                pieces += [(pc, P, away, None, None, None) for pc, P, away in got]
        # 地面が奥に向かって上がっているスタンド（斜面の観客席）は、段を地面に沿わせる。
        # 平らな所に建つスタンドは、1列ごとに ROW_RISE ずつ高くする（建物としてのスタンド）
        slopes = [ground_slope(pc, P, away, terrain) for pc, P, away, *_ in pieces]
        hillside = bool(slopes) and float(np.median(slopes)) * C.ROW_DEPTH >= C.HILLSIDE_SLOPE
        min_rise = C.HILLSIDE_RISE if hillside else C.ROW_RISE
        sections = []
        w = AISLE.get(name, 0.0)
        # 24m ごとのエリアは、小さすぎる切れ端を捨てる。公式のブロックは、席が1つでもあれば残す（ブロックの数を変えない）
        small = lambda f, block: sum(f["rowSeats"]) == 0 if block else (sum(f["rowSeats"]) < 20 or f["seatsPerRow"] < 10)
        for piece, P, away, block, block_rows, part in pieces:
            # 最初のエリアは右の端（スタンドの端）にも階段。階段を取ると小さすぎるエリアは、階段を減らして残す（形を変えない）
            tries = [(w, w), (w, 0.0), (0.0, 0.0)] if not sections else [(w, 0.0), (0.0, 0.0)]
            for aisle in dict.fromkeys(tries):
                f = section_frame(piece, P, away, terrain, min_rise, hillside, planar=name in FOLLOW_EDGE, aisle=aisle,
                                  max_rows=block_rows)
                if not small(f, block):
                    break
            if small(f, block):
                if block:
                    print(f"  {name}: {block}ブロックは輪郭に席が入らない（作らない）")
                continue
            k = len(sections) + 1
            ids = {"id": f"{name}-{block}", "label": f"{block}ブロック", "block": block} if block else \
                  {"id": f"{name}-{k}", "label": f"エリア{k}"}
            if part and part != name:                     # 仮設席などの部分（I-1 など）
                ids.update({"label": f"{ids['label']}（{part}）", "part": part})
            f.update({**ids, "footprint": [[round(float(x), 1), round(float(z), 1)] for x, z in piece.exterior.coords[:-1]]})
            sections.append(f)
        total = sum(sum(s["rowSeats"]) for s in sections)
        center = np.mean(np.vstack(stand_polys[name]), axis=0)
        extra = {"official": OFFICIAL_STAND.get(name, name)} if name in planned else {}
        out.append({"id": name, "name": f"{name}席", "price": PRICE.get(name, DEFAULT_PRICE), "hillside": hillside,
                    "capacity": total, "center": [round(float(center[0]), 1), round(float(center[1]), 1)],
                    **extra, "sections": sections})
    by_id = {s["id"]: s for s in out}
    for name, (below, overhang) in UPPER_TIER.items():
        if name in by_id and below in by_id:
            raise_upper_tier(by_id[name], by_id[below], overhang)
    for name, (rise, clear, deck) in SCAFFOLD.items():
        if name in by_id:
            scaffold_tiers(by_id[name], terrain, rise, clear, deck)
    for name, n in BOX_ROWS.items():
        if name in by_id:
            reserve_box_rows(by_id[name], n)
    return out


def main():
    """stands.json だけを作り直す（席の並べ方を変えたとき。build.py と同じ手順で、地形・コースなどは書き換えない）。
      python seats.py        エリア・列を公式の座席表のブロック構成に合わせる（OFFICIAL_SKIP 以外。build.py も同じ）
      python seats.py --osm  公式に合わせず、OSM の輪郭を約24mごとに切ったエリアと、輪郭に入るだけの列にする"""
    import json
    import sys

    import features
    import terrain as T
    osm = features.load_osm()
    line, _ = features.track_centerline(osm)
    stand_list = build_stands(features.stands(osm), line, T.Terrain(), official="--osm" not in sys.argv)
    corners = features.named_corners(osm)
    for st in stand_list:
        st["corner"] = features.nearest_corner(corners, *st["center"])
    (C.OUT / "stands.json").write_text(json.dumps(stand_list, ensure_ascii=False), encoding="utf-8")
    print("stands", len(stand_list), "seats total", sum(s["capacity"] for s in stand_list))
    for s in stand_list:
        if "upper" in s:
            u = s["upper"]
            print(f"  {s['id']}: 2階席（{u['over']} の上へ {u['overhang']}m 張り出し、最前列の段 {s['sections'][0]['rowTops'][0][0]}m、"
                  f"張り出しの下の {u['over']} の段の一番上 {u['lowerTop']}m）")
        if "scaffold" in s:
            tops = s["sections"][0]["rowTops"]
            print(f"  {s['id']}: 足場の段（最前列 {tops[0][0]}m・最後列 {tops[-1][0]}m・1列 {s['scaffold']['rise']}m）")
        if "official" in s:
            print(f"  {s['id']}: 公式 {s['official']} のブロック {len(s['sections'])}・最大 {max(x['rows'] for x in s['sections'])}列・"
                  f"{s['capacity']:,}席")
        elif s["id"] in AISLE:
            print(f"  {s['id']}: {s['capacity']}席・{len(s['sections'])}エリア（階段 {AISLE[s['id']]}m）")


if __name__ == "__main__":
    main()
