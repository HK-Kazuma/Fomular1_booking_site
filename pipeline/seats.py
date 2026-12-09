"""⑤ 席：スタンドの形（OSMの多角形）から、エリア・列・席番号と「目の位置」を計算する枠組みを作る。

考え方（コースに沿って作る）：
  1. 長方形に近いスタンド（V2・Q2など）は、実際の建物の長い辺の向きのまま約24mごとに切る。
     カーブしたスタンド（D・Eなど）は、近くのコース中心線を約24mごとに区切り、
     その区切り線（コースに直角な線）で多角形を切り分ける → 1切れ = 1エリア
     コースから離れて建つスタンド（C。FOLLOW_EDGE）は、コースではなくスタンド自身の最前列の線で同じように切り、
     段の高さは地面に当てはめた平面に沿わせる（航空写真の段の向き・写真の一直線の列に合わせる）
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
    max_rows … 列数の上限（公式の座席表の最大列数。None なら MAX_ROWS）"""
    spec_pitch, depth_row = C.SEAT_PITCH, C.ROW_DEPTH
    v = away / np.linalg.norm(away)
    facing = -v
    u = np.array([-facing[1], facing[0]])               # コースを向いて右
    pts = np.array(piece.exterior.coords)
    uu, vv = (pts - P) @ u, (pts - P) @ v
    umin, umax, vmin, vmax = uu.min(), uu.max(), vv.min(), vv.max()
    origin2 = P + u * umin + v * vmin

    rows = int(np.clip((vmax - vmin) // depth_row, 1, min(C.MAX_ROWS, max_rows) if max_rows else C.MAX_ROWS))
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


# 公式の座席表（pipeline/official/seat_charts.json。official_charts.py が公式PDFから作る）の最大列数で、列数に上限をかける。
# 公式のスタンドの名前 ← このリポジトリのスタンドの名前（OSM の名前の付け方が違う所）。公式の席に無いもの（L・N）は上限なし
OFFICIAL_STAND = {"D1〜D4": "D", "D5": "D"}
# 上限をかけないスタンド：B1・B2 は model_b_stand.py の2階席の張り出し（B1 の後ろの列の上へ 4.8m）が B1 の列の並びに合わせてある。
# B1 の列数を公式の9列まで減らすと張り出しの位置がずれるので、先に model_b_stand.py の方を直す
OFFICIAL_ROWS_SKIP = {"B1", "B2"}


def official_max_rows(skip=OFFICIAL_ROWS_SKIP):
    """このリポジトリのスタンドの名前 → 公式の座席表の最大列数。公式のデータが無い・上限をかけないスタンドは入らない"""
    import json
    path = Path(__file__).resolve().parent / "official" / "seat_charts.json"
    if not path.exists():
        return {}
    charts = json.loads(path.read_text(encoding="utf-8"))
    return {name: charts[OFFICIAL_STAND.get(name, name)]["maxRows"] for name in
            [*charts, *OFFICIAL_STAND] if OFFICIAL_STAND.get(name, name) in charts and name not in skip}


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


def build_stands(stand_polys, track_pts, terrain, row_caps=None):
    """row_caps … スタンドの名前 → 列数の上限（official_max_rows()）。None なら上限なし（これまでと同じ）"""
    row_caps = row_caps or {}
    tangents, lefts = _tangents(track_pts)
    out = []
    for name in sorted(stand_polys, key=lambda n: (n[0], n)):
        pieces = []
        for poly in stand_polys[name]:
            _, fill, _ = _min_rect_axis(Polygon(poly).buffer(0))
            if name in FOLLOW_EDGE:
                pieces += split_along_edge(poly, track_pts)             # コースと離れたスタンド：自分の最前列の線に沿って
            elif fill > 0.85:
                pieces += split_rectangular(poly, track_pts)            # まっすぐなスタンド：建物の向きのまま
            else:
                pieces += split_along_track(poly, track_pts, tangents, lefts)  # カーブしたスタンド：コースに沿って
        # 地面が奥に向かって上がっているスタンド（斜面の観客席）は、段を地面に沿わせる。
        # 平らな所に建つスタンドは、1列ごとに ROW_RISE ずつ高くする（建物としてのスタンド）
        slopes = [ground_slope(pc, P, away, terrain) for pc, P, away in pieces]
        hillside = bool(slopes) and float(np.median(slopes)) * C.ROW_DEPTH >= C.HILLSIDE_SLOPE
        min_rise = C.HILLSIDE_RISE if hillside else C.ROW_RISE
        sections = []
        w = AISLE.get(name, 0.0)
        small = lambda f: sum(f["rowSeats"]) < 20 or f["seatsPerRow"] < 10
        for piece, P, away in pieces:
            # 最初のエリアは右の端（スタンドの端）にも階段。階段を取ると小さすぎるエリアは、階段を減らして残す（形を変えない）
            tries = [(w, w), (w, 0.0), (0.0, 0.0)] if not sections else [(w, 0.0), (0.0, 0.0)]
            for aisle in dict.fromkeys(tries):
                f = section_frame(piece, P, away, terrain, min_rise, hillside, planar=name in FOLLOW_EDGE, aisle=aisle,
                                  max_rows=row_caps.get(name))
                if not small(f):
                    break
            if small(f):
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
    by_id = {s["id"]: s for s in out}
    for name, (below, overhang) in UPPER_TIER.items():
        if name in by_id and below in by_id:
            raise_upper_tier(by_id[name], by_id[below], overhang)
    return out


def main():
    """stands.json だけを作り直す（席の並べ方を変えたとき。build.py と同じ手順で、地形・コースなどは書き換えない）。
      python seats.py                  これまで通り（OSM の輪郭に入るだけ列を並べる）
      python seats.py --official-rows  列数に公式の座席表の最大列数の上限をかける（B1・B2 以外）"""
    import json
    import sys

    import features
    import terrain as T
    osm = features.load_osm()
    line, _ = features.track_centerline(osm)
    caps = official_max_rows() if "--official-rows" in sys.argv else None
    stand_list = build_stands(features.stands(osm), line, T.Terrain(), caps)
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
        if s["id"] in AISLE:
            print(f"  {s['id']}: {s['capacity']}席・{len(s['sections'])}エリア（階段 {AISLE[s['id']]}m）")


if __name__ == "__main__":
    main()
