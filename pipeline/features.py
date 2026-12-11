"""③ 抽出：コース中心線・ピットレーン・スタンドの形をメートル座標で取り出す。"""
import json
import math

import numpy as np

import config as C
from project import to_local

# OSMで観客スタンドを表すタグ
STAND_TAGS = {("leisure", "bleachers")}
# PoCでは扱わないもの（ホスピタリティ施設など）
SKIP_STANDS = {"VIP"}


def load_osm():
    return json.loads((C.CACHE / "osm.json").read_text(encoding="utf-8"))


def catmull_rom_closed(pts: np.ndarray, step: float) -> np.ndarray:
    """閉じた折れ線をなめらかな曲線にして、ほぼ等間隔(step m)の点列に置き直す。"""
    n = len(pts)
    dense = []
    for i in range(n):
        p0, p1, p2, p3 = pts[(i - 1) % n], pts[i], pts[(i + 1) % n], pts[(i + 2) % n]
        seg = np.linalg.norm(p2 - p1)
        k = max(2, int(seg / (step / 4)))
        for t in np.linspace(0, 1, k, endpoint=False):
            t2, t3 = t * t, t * t * t
            dense.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2
                                + (-p0 + 3 * p1 - 3 * p2 + p3) * t3))
    return resample(np.array(dense), step, closed=True)


def resample(pts: np.ndarray, step: float, closed=False) -> np.ndarray:
    if closed:
        pts = np.vstack([pts, pts[:1]])
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]
    s = np.arange(0, d[-1], step)
    out = np.c_[np.interp(s, d, pts[:, 0]), np.interp(s, d, pts[:, 1])]
    return out


def gauss_closed_2d(pts: np.ndarray, sigma_pts: float) -> np.ndarray:
    k = max(1, int(3 * sigma_pts))
    x = np.arange(-k, k + 1)
    w = np.exp(-0.5 * (x / sigma_pts) ** 2)
    w /= w.sum()
    pad = np.vstack([pts[-k:], pts, pts[:k]])
    return np.c_[np.convolve(pad[:, 0], w, "valid"), np.convolve(pad[:, 1], w, "valid")]


def load_guide():
    """コース中心線の目安（geojson。簡略化されていて数十mずれる所もある）"""
    g = json.loads((C.CACHE / "track.geojson").read_text(encoding="utf-8"))
    coords = g["features"][0]["geometry"]["coordinates"]
    pts = np.array([to_local(lon, lat) for lon, lat, *_ in coords])
    return pts[:-1] if np.allclose(pts[0], pts[-1]) else pts


def _dist_to_line(p, line):
    a, b = line[:-1], line[1:]
    ab = b - a
    t = np.clip(((p - a) * ab).sum(1) / np.maximum((ab ** 2).sum(1), 1e-9), 0, 1)
    return float(np.linalg.norm(a + ab * t[:, None] - p, axis=1).min())


def osm_course_loop(osm, guide):
    """OSMの本コース（幅タグつきの一方通行の区間）を、ノードをたどって1周の点列にする。

    OSMの区間は航空写真からなぞった実際の線で、向きは走る向き。分かれ道（東コース・西コースへの
    近道、シケインの別ルート）があるので、メインストレートから戻ってくる一周をすべて挙げ、
    長さと形が目安（geojson）に一番近いものを選ぶ。
    戻り値：(点列 N×2, 各点の幅 N) または None
    """
    nodes = osm["nodes"]
    out, width_at = {}, {}
    for w in osm["ways"].values():
        t = w["tags"]
        if t.get("highway") != "raceway" or "width" not in t:
            continue
        if any(k in (t.get("name") or "") for k in _CORNER_SKIP):
            continue
        ns = [r for r in w["nodes"] if r in nodes]
        for p, q in zip(ns[:-1], ns[1:]):
            out.setdefault(p, []).append(q)
        for r in ns:
            width_at[r] = float(t["width"])
    main = next((w for w in osm["ways"].values() if w["tags"].get("name") == "メインストレート"), None)
    if main is None:
        return None
    start = main["nodes"][0]
    pos = lambda r: np.array(to_local(*nodes[r]))

    cycles = []
    stack = [(start, [start], {start})]
    while stack:                       # 深さ優先で、start に戻ってくる道順をすべて挙げる
        node, path, seen = stack.pop()
        for nx in out.get(node, []):
            if nx == start:
                cycles.append(path)
            elif nx not in seen and len(cycles) < 50:
                stack.append((nx, path + [nx], seen | {nx}))
    if not cycles:
        return None
    glen = np.linalg.norm(np.diff(np.vstack([guide, guide[:1]]), axis=0), axis=1).sum()

    def score(cyc):
        q = np.array([pos(r) for r in cyc])
        length = np.linalg.norm(np.diff(np.vstack([q, q[:1]]), axis=0), axis=1).sum()
        return np.mean([_dist_to_line(x, guide) for x in q]) + abs(length - glen) / 50

    best = min(cycles, key=score)
    return np.array([pos(r) for r in best]), np.array([width_at[r] for r in best])


def track_centerline(osm):
    """コース中心線を4m間隔の点列で返す（0番がスタートライン）。幅は OSM のコース区間の width タグ。

    1. OSMの本コースを1周たどる（osm_course_loop）。無理なら目安の線をOSMに寄せる昔の方法
    2. 1m間隔に置き直してからガウスでならす（TRACK_SMOOTH）。折れ線の角だけが消え、コーナーの形は残る
    3. 目安の線の始点（スタートライン）が0番になるように回し、4m間隔に置き直す
    """
    guide = load_guide()
    loop = osm_course_loop(osm, guide)
    if loop is None:
        return _track_from_guide(osm, guide)
    pts, node_w = loop
    dense = resample(pts, 1.0, closed=True)
    dense = gauss_closed_2d(dense, C.TRACK_SMOOTH)
    s0 = int(np.argmin(np.linalg.norm(dense - guide[0], axis=1)))
    dense = np.roll(dense, -s0, axis=0)
    # 一周がちょうど割り切れる間隔（約4m）にして、スタート直前だけ短い区間ができないようにする
    length = np.linalg.norm(np.diff(np.vstack([dense, dense[:1]]), axis=0), axis=1).sum()
    step = length / round(length / 4.0)
    line = resample(dense, step, closed=True)
    if np.linalg.norm(line[-1] - line[0]) < step / 2:
        line = line[:-1]

    widths = np.empty(len(line))
    for i, p in enumerate(line):
        widths[i] = node_w[int(np.argmin(np.linalg.norm(pts - p, axis=1)))]
    k = 7
    widths = np.convolve(np.r_[widths[-k:], widths, widths[:k]], np.ones(2 * k + 1) / (2 * k + 1), "valid")
    return line, widths


def _track_from_guide(osm, guide):
    """（予備）簡略化された目安の線を、OSMのコース区間の上に寄せる昔の方法。"""
    pts = guide
    # 近すぎる点（8m未満）を間引く。曲線にしたとき小さなループができるのを防ぐ
    keep = [pts[0]]
    for p in pts[1:]:
        if np.linalg.norm(p - keep[-1]) >= 8.0:
            keep.append(p)
    pts = np.array(keep)
    line = catmull_rom_closed(pts, 4.0)

    segs, seg_w = osm_course_segments(osm)
    snapped, _ = snap_to_osm(line, segs, seg_w)
    k = 3
    pad = np.vstack([snapped[-k:], snapped, snapped[:k]])
    smooth = np.array([pad[i:i + 2 * k + 1].mean(0) for i in range(len(snapped))])
    line = resample(smooth, 4.0, closed=True)

    wpts, wvals = [], []
    for w in osm["ways"].values():
        t = w["tags"]
        if t.get("highway") == "raceway" and "width" in t:
            for ref in w["nodes"]:
                if ref in osm["nodes"]:
                    wpts.append(to_local(*osm["nodes"][ref]))
                    wvals.append(float(t["width"]))
    wpts, wvals = np.array(wpts), np.array(wvals)
    widths = np.full(len(line), C.TRACK_WIDTH)
    for i, p in enumerate(line):
        d = np.linalg.norm(wpts - p, axis=1)
        j = d.argmin()
        if d[j] < 40:
            widths[i] = wvals[j]
    k = 7
    widths = np.convolve(np.r_[widths[-k:], widths, widths[:k]], np.ones(2 * k + 1) / (2 * k + 1), "valid")
    return line, widths


def osm_course_segments(osm):
    """OSMの本コース区間（カート場・ピットなどを除く）を、線分の配列 (N×2×2) と幅で返す。"""
    segs, widths = [], []
    for w in osm["ways"].values():
        t = w["tags"]
        if t.get("highway") != "raceway" or any(k in (t.get("name") or "") for k in _CORNER_SKIP):
            continue
        ns = [r for r in w["nodes"] if r in osm["nodes"]]
        if len(ns) < 2 or ns[0] == ns[-1]:
            continue
        for a, b in zip(ns[:-1], ns[1:]):
            segs.append([to_local(*osm["nodes"][a]), to_local(*osm["nodes"][b])])
            widths.append(float(t["width"]) if "width" in t else np.nan)
    return np.array(segs), np.array(widths)


def snap_to_osm(line, segs, seg_widths, max_dist=60.0):
    """簡略化された中心線の各点を、向きのそろったOSMのコース区間の上に寄せる。
    戻り値：寄せた点列と、その場所の幅（OSMに幅が無ければ nan）"""
    a, b = segs[:, 0], segs[:, 1]
    ab = b - a
    seg_len2 = np.maximum((ab ** 2).sum(1), 1e-9)
    seg_dir = ab / np.sqrt(seg_len2)[:, None]
    n = len(line)
    tang = np.roll(line, -3, axis=0) - np.roll(line, 3, axis=0)
    tang /= np.linalg.norm(tang, axis=1, keepdims=True)
    out = line.copy()
    widths = np.full(n, np.nan)
    for i, p in enumerate(line):
        t = np.clip(((p - a) * ab).sum(1) / seg_len2, 0, 1)
        q = a + ab * t[:, None]
        d = np.linalg.norm(q - p, axis=1)
        ok = (np.abs(seg_dir @ tang[i]) > 0.8) & (d < max_dist)   # 向きが同じで近い区間だけ
        if ok.any():
            j = np.where(ok)[0][np.argmin(d[ok])]
            out[i] = q[j]
            widths[i] = seg_widths[j]
    return out, widths


def _pit_way(osm):
    for w in osm["ways"].values():
        if w["tags"].get("name") == "Pit Lane" and w["tags"].get("highway") == "raceway":
            return w
    return None


# ピット出口（航空写真・A 席からの写真から）。OSM の Pit Lane は出口の手前（コースの点 57 あたり）からコースに重なって
# 引かれているが、実際はコースの縁から約 8m の芝生をはさんで幅 6m のレーンが点 96 まで続き、芝生の先（点 96〜101）で合流する。
# (コースの点, レーンの中心の横の距離 m（track.js と同じ左右。ピットの側が −）, レーンの幅 m)。間は直線で補う。
# 最初の点は OSM の線からの続き（横の距離はそこでの OSM の線に合わせる）
PIT_EXIT = [(44, None, None), (56, -12.6, 9.0), (62, -17.8, 6.5), (66, -18.6, 6.0), (95, -18.6, 6.0), (97, -16.6, 6.0),
            (99, -13.0, 6.0), (101, -9.0, 6.0), (103, -6.4, 6.0)]


def _track_sides(line):
    n = len(line)
    t = line[(np.arange(n) + 1) % n] - line[(np.arange(n) - 1) % n]
    t /= np.linalg.norm(t, axis=1, keepdims=True)
    return np.c_[t[:, 1], -t[:, 0]]                  # track.js・model_stand_front.Strip と同じ左右の向き


def pit_exit(pit, width, line):
    """ピット出口を PIT_EXIT の形に置き直す。返り値：中心線（4m間隔）と点ごとの幅"""
    side = _track_sides(line)
    s0 = PIT_EXIT[0][0]
    j = int(np.argmin(np.linalg.norm(pit - line[s0], axis=1)))        # 出口の置き直しを始める OSM の点
    lat0 = float((pit[j] - line[s0]) @ side[s0])
    table = [(s, lat0 if lat is None else lat, width if w is None else w) for s, lat, w in PIT_EXIT]
    st, lat, wid = (np.array(c, dtype=np.float64) for c in zip(*table))
    idx = np.arange(st[0], st[-1] + 1)
    lat_i, wid_i = np.interp(idx, st, lat), np.interp(idx, st, wid)
    ii = idx.astype(int)
    tail = line[ii] + side[ii] * lat_i[:, None]
    pts = np.vstack([pit[:j], tail])
    widths = np.r_[np.full(j, width), wid_i]
    # 4m間隔に置き直す（幅も道のりで補う）
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]
    s = np.r_[np.arange(0, d[-1], 4.0), d[-1]]
    out = np.c_[np.interp(s, d, pts[:, 0]), np.interp(s, d, pts[:, 1])]
    return out, np.interp(s, d, widths)


def pit_lane(osm, line=None, width=None):
    """ピットレーンの中心線（4m間隔）と点ごとの幅。コースと同じように折れ線の角をならす（両端は動かさない）。
    line（コースの中心線）を渡すと、出口を航空写真の形（PIT_EXIT）に置き直す。渡さなければ幅は None"""
    w = _pit_way(osm)
    if w is None:
        return None, None
    pts = np.array([to_local(*osm["nodes"][r]) for r in w["nodes"] if r in osm["nodes"]])
    dense = resample(pts, 1.0)
    k = int(3 * C.TRACK_SMOOTH)
    # 端は点対称に折り返して延ばす（端の位置と向きが変わらないように）
    pad = np.vstack([2 * dense[0] - dense[k:0:-1], dense, 2 * dense[-1] - dense[-2:-k - 2:-1]])
    x = np.arange(-k, k + 1)
    wts = np.exp(-0.5 * (x / C.TRACK_SMOOTH) ** 2)
    wts /= wts.sum()
    sm = np.c_[np.convolve(pad[:, 0], wts, "valid"), np.convolve(pad[:, 1], wts, "valid")]
    pit = resample(np.vstack([sm, dense[-1:]]), 4.0)
    if line is None:
        return pit, None
    return pit_exit(pit, width if width is not None else pit_width(osm), line)


def pit_width(osm):
    w = _pit_way(osm)
    try:
        return float(w["tags"]["width"])
    except (TypeError, KeyError, ValueError):
        return C.PIT_WIDTH


# OSM の輪郭が実際とずれているスタンドの輪郭（ローカル座標 x, z）。航空写真のベンチの緑から測り、OSM の輪郭と合わせたもの。
#   C 席 … OSM は最前列の線は合っているが、奥行きが 4〜6m 足りない（写真では最後列が裏の道の際まである）
STAND_OUTLINE = {
    "C": [[713.0, 373.7], [684.5, 349.0], [674.5, 359.3], [686.0, 370.6], [683.9, 374.1], [701.8, 392.2],
          [709.8, 404.8], [725.2, 419.2], [724.2, 421.8], [738.8, 437.8], [738.8, 441.2], [742.2, 445.2],
          [785.8, 484.2], [795.2, 495.8], [802.2, 499.8], [817.2, 515.8], [846.2, 541.2], [870.2, 557.8],
          [875.2, 557.8], [879.2, 562.8], [893.0, 571.3], [914.8, 576.8], [917.6, 575.9], [918.5, 562.2],
          [903.2, 555.2], [891.9, 546.9], [751.0, 413.7]],
}


# OSM に名前の無い観客席と、仮設席から作るスタンド。名前 → [(部分の名前, OSM の way ID, 最前列の線, 範囲, 奥行き), …]
#   最前列の線 … 輪郭の点の番号 (i0, i1)。i0 から i1 へ輪郭をたどった線がコースを向いた辺。コースの進む向きにたどる
#   OSM の way ID が None … OSM に輪郭が無い仮設席。最前列の線は輪郭の点の番号ではなく座標 ((x0, z0), (x1, z1))。
#                コースの進む向きにたどり、地図で見てその右（x, z では (-tz, tx) の向き）へ奥行きぶんの長方形にする
#                （コースの右の外に建つ席だけ。左の外に建つ席は、線を逆の向きに書く）
#   範囲       … 最前列の線に沿った (s0, s1) m。None なら輪郭のまま
#   奥行き     … m。書けば、範囲の両端を結んだ線を最前列にした長方形（足場の仮設席。まっすぐな段）。
#                None なら、輪郭を範囲の両端で最前列の線に直角に切り出す
# 部分はコースの進む向きの順（seats.py の PART_BLOCKS が、この順に部分ごとの公式のブロックを割り当てる）。
# I 席（NISSIN ブレーキヘアピンの出口の外）：公式の観戦エリアマップ・I 席の配置図（I 席と仮設席 I-1〜I-5）・航空写真から。
#   配置図は北が下（ヘアピンが下）なので、左右・上下を入れかえて航空写真に合わせた
#   I       … 出口の西の段（航空写真の縞の段。OSM の名前の無い観客席 183999779）
#   I-1〜4  … ヘアピンの外を回る仮設席。OSM の名前の無い観客席 184105033（コース側の辺の長さ 約94m）に沿って、
#             ヘアピンの頂点の北（I-1）から南西の端（I-4）まで、配置図の長さ（公式のブロックの1列の席数）で4つ並べる。
#             奥行きは公式の列数（I-1・I-2 は11列、I-3・I-4 は10列）ぶん。OSM の輪郭（奥行き 約7m）より後ろへ 1〜2m 出る。
#             I-1 の東（頂点の北東の土の段）は配置図のカメラマンエリアなので席にしない。航空写真では I-2〜4 の所に青いベンチが写る
#   I-5     … I 席の南（間にサーキットビジョン）の斜面の仮設席。OSM の名前の無い観客席 183999763 のコース側の辺から 21m
EXTRA_STANDS = {
    "I": [
        ("I-1", "184105033", (14, 27), (26.8, 39.7), 9.0),
        ("I-2", "184105033", (14, 27), (41.2, 55.5), 9.0),
        ("I-3", "184105033", (14, 27), (57.0, 74.5), 8.2),
        ("I-4", "184105033", (14, 27), (76.0, 93.5), 8.2),
        ("I", "183999779", None, None, None),
        ("I-5", "183999763", (6, 12), (15.0, 36.0), None),
    ],
    # H 席（110R から NISSIN ブレーキヘアピンへ下る道の外＝東。仮設席）：公式の観戦エリアマップ・配置図（ヘアピンの手前、
    #   I 席の向かい。ヘアピンの側にサーキットビジョン）・航空写真から。OSM の名前の無い観客席 184004012（土の斜面）の
    #   東の平らな所に、航空写真で青い足場の段が写る（29.6m × 9.6m。公式の1列の席数 60 席 × 0.5m・12列 × 0.8m と同じ）。
    #   OSM に輪郭が無いので、航空写真の青い段の最前列の線（西の辺。南から北へ＝コースの進む向き）から長方形を作る
    "H": [
        ("H", None, ((-178.4, -276.5), (-172.4, -306.4)), None, 9.9),
    ],
}


def _cut_along_front(poly_pts, front, s0, s1, depth=None, reach=30.0):
    """多角形を、最前列の線 front に沿った s0〜s1 m の範囲で切り出す。
    depth を渡すと、範囲の両端を結んだ線を最前列にした、奥行き depth m の長方形にする"""
    import shapely
    from shapely.geometry import LineString, Polygon
    poly = Polygon(poly_pts).buffer(0)
    line = LineString(front)

    def inward(p, n):
        """最前列の線の点 p から多角形の内（コースから離れる向き）へ向けた n。
        重心では決めない（ヘアピンを回る三日月形の輪郭は、重心が最前列の線より前＝コースの側に出る）"""
        return n if shapely.contains_xy(poly, *(p + n * 1.0)) else -n

    def at(s):
        p = np.array(line.interpolate(s).coords[0])
        a, b = (np.array(line.interpolate(np.clip(s + d, 0, line.length)).coords[0]) for d in (-1.0, 1.0))
        t = (b - a) / np.linalg.norm(b - a)
        return p, inward(p, np.array([-t[1], t[0]]))

    (pa, na), (pb, nb) = at(s0), at(s1)
    if depth is not None:
        t = (pb - pa) / np.linalg.norm(pb - pa)
        n = inward(np.array(line.interpolate((s0 + s1) / 2).coords[0]), np.array([-t[1], t[0]]))
        return np.array([pa, pb, pb + n * depth, pa + n * depth])
    band = Polygon([pa - na * 2, pa + na * reach, pb + nb * reach, pb - nb * 2]).buffer(0)
    part = poly.intersection(band)
    part = max(getattr(part, "geoms", [part]), key=lambda g: g.area).simplify(0.05)
    return np.array(part.exterior.coords)[:-1]


def extra_stands(osm):
    """EXTRA_STANDS の多角形：{名前: [多角形(N×2), …]}（部分の順）"""
    out = {}
    for name, parts in EXTRA_STANDS.items():
        for _, wid, edge, span, depth in parts:
            if wid is None:                               # OSM に輪郭の無い仮設席：最前列の線（座標）から長方形
                pa, pb = (np.array(p, dtype=float) for p in edge)
                t = (pb - pa) / np.linalg.norm(pb - pa)
                n = np.array([-t[1], t[0]])
                out.setdefault(name, []).append(np.array([pa, pb, pb + n * depth, pa + n * depth]))
                continue
            w = osm["ways"].get(wid)
            if w is None:
                print(f"  {name}: OSM の観客席 {wid} が無い")
                continue
            ring = np.array([to_local(*osm["nodes"][r]) for r in w["nodes"] if r in osm["nodes"]])[:-1]
            if span is not None:
                i0, i1 = edge
                idx = [k % len(ring) for k in range(i0, i1 + 1 if i1 >= i0 else i1 + len(ring) + 1)]
                ring = _cut_along_front(ring, ring[idx], *span, depth=depth)
            out.setdefault(name, []).append(ring)
    return out


def stands(osm):
    """名前のついたスタンドを {名前: [多角形(N×2), ...]} で返す。同じ名前の区画が複数あることもある。
    STAND_OUTLINE にあるスタンドは、その輪郭に置き換える。EXTRA_STANDS（名前の無い観客席・仮設席）も足す。"""
    out = {}
    for w in osm["ways"].values():
        t = w["tags"]
        name = t.get("name")
        if not name or name in SKIP_STANDS:
            continue
        if not any(t.get(k) == v for k, v in STAND_TAGS):
            continue
        poly = np.array([to_local(*osm["nodes"][r]) for r in w["nodes"] if r in osm["nodes"]])
        if len(poly) >= 4:
            out.setdefault(name.replace("１～", "1〜"), []).append(poly[:-1])
    for name, poly in STAND_OUTLINE.items():
        if name in out:
            out[name] = [np.array(poly)]
    for name, polys in extra_stands(osm).items():
        out.setdefault(name, []).extend(polys)
    return out


def find_crossover(line: np.ndarray):
    """立体交差（コースが自分自身と交わる場所）の点番号ペアを探す。"""
    def cross(o, p, q):
        return (p[0] - o[0]) * (q[1] - o[1]) - (p[1] - o[1]) * (q[0] - o[0])
    n = len(line)
    for i in range(n):
        a, b = line[i], line[(i + 1) % n]
        for j in range(i + 50, n):
            if (j + 50) % n < i + 1 and j + 50 >= n:
                continue  # 近くの点どうし（道のり200m以内）は交差扱いしない
            c, d = line[j], line[(j + 1) % n]
            if cross(a, b, c) * cross(a, b, d) < 0 and cross(c, d, a) * cross(c, d, b) < 0:
                return i, j
    return None


# PoCで「コーナー名」として扱わないOSMのコース（カートコースなど）
_CORNER_SKIP = ("カート", "プッチ", "DREAM", "アクロ", "ene-1", "ツーリング", "チララ", "West Circuit", "Pit Lane", "国際南")


def named_corners(osm):
    """名前のついた本コースの区間（1コーナー、スプーンカーブ…）の点を集める。"""
    out = []
    for w in osm["ways"].values():
        t = w["tags"]
        name = t.get("name")
        if t.get("highway") != "raceway" or not name or "width" not in t:
            continue
        if any(k in name for k in _CORNER_SKIP):
            continue
        for ref in w["nodes"]:
            if ref in osm["nodes"]:
                out.append((name, to_local(*osm["nodes"][ref])))
    return out


def nearest_corner(corners, x, z):
    name, _ = min(corners, key=lambda c: (c[1][0] - x) ** 2 + (c[1][1] - z) ** 2)
    return {"日立オートモティブシステムズシケイン": "日立Astemoシケイン"}.get(name, name)
