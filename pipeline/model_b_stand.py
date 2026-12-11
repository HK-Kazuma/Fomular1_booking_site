"""⑲ B 席の建物：2階席（B2）の張り出しと前の看板・手すり、後ろの上の広告塔、横の送電鉄塔を .glb に書き出す。

  python model_b_stand.py   # → web/assets/models/b-stand.glb、models.json に登録

B 席は2階建て（写真から）：
  1階席（B1）… コースの側。斜面に沿った段。後ろの列は2階席の張り出しの下（屋根の下の暗い所）
  2階席（B2）… B1 の後ろの上から段が始まる（seats.py の UPPER_TIER が段の高さを上げる）。
               前の端は B1 の後ろの列の上へ張り出し、張り出しの先の梁に看板、その上に青緑の手すり。
               張り出しは B2 の段の傾きのまま前へ下がる段（席は置かない）。B1 の無い北の端は、コース側に看板の帯と手すり。
               両端の輪郭には、段に沿って上へ反る白い帯。
               B2 は柱で持ち上げた斜めの床（stands.js が deckDepth の厚さで描く）。下は B1 の一番後ろの段から続く通路：
               太いコンクリートの柱、前の端の緑の鉄の柱と梁、上へ上がる階段、奥の部屋（扉）。B1 の後ろの壁の上に緑のベンチ
               後ろの輪郭に沿って広告塔（地面から立つ青緑の鉄骨の脚の上に、白地の看板を並べる。航空写真の後ろの端の明るい帯）
  送電鉄塔 … B2 の北の端の東（航空写真の鉄塔の影から）
席そのもの（予約で選ぶ段）は stands.js が作る。このモデルは段の無い所だけ。
看板の名前はすべて架空（signs.py）。
"""
import json

import numpy as np
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

import config as C
import features
import signs
from blender_ref import Ground
from glb import Builder, Glb, srgb_to_linear
from model_a_stand_front import bar

MODEL_ID = "b-stand"
NAME = "B席（2階席の張り出し・下の通路と柱・広告塔・送電鉄塔）"
LOWER, UPPER = "B1", "B2"
STEP_D = 0.8                # 張り出しの段の奥行き（席の列と同じ）
GAP = 3.0                   # B2 の輪郭がこの距離より B1 に近い所が B1 との境（あいだに 1〜2m の通路のすき間）
# 張り出しの長さ・段の下がり・床の厚さ・先の梁の深さは、seats.py（UPPER_*）が段の高さを決めるのに使った値を
# stands.json の B2 の upper から読む（天井が1階席の頭に当たらない高さになっている）
OVERHANG = STEP_RISE = SLAB = BEAM = None
UPSTAND, RAIL_H = 0.3, 0.6  # 張り出しの先の立ち上がり（看板の上）と、その上の手すり
SIGN_H, SIGN_LEN = 1.1, 17.6   # 前の看板の高さ・長さ（看板の画像は 16:1）。1階席から見上げる大きな帯
FRONT_WALL = 0.3            # B1 の無い所の、2階席の前の看板の帯の厚さ
BAND_H = 2.0                # B1 の無い所・両端の、看板の帯の高さ（段の上 0.6m から下へ）
# 2階席の下（1階席の後ろから続く通路。写真：太いコンクリートの柱、前の方に緑の鉄の柱、上へ上がる階段、部屋）
CONC_UP = 0.45              # 通路の床：すぐ前の1階席の一番後ろの段より上
COL = 0.9                   # コンクリートの柱の太さ
COL_EVERY = (7.0, 6.4)      # 柱の間隔（横・奥）
GREEN_EVERY = 4.0           # 前の端の緑の鉄の柱の間隔
STAIRS_AT = (0.18, 0.5, 0.82)   # 階段の位置（B1 との境の長さの割合）
STAIR_W, STAIR_RISE, STAIR_RUN, STAIR_DEPTH = 1.8, 0.18, 0.27, 4.2   # 階段の幅・1段・境からの奥
ROOMS = 2                   # 通路の奥の部屋（トイレ・売店）の数。通路の奥行きが深い所に、階段から離して置く
ROOM = (7.0, 3.6, 3.0)      # 部屋の幅・奥行き・高さ
BB_LEG, BB_H = 1.0, 2.6    # 広告塔：すぐ前の段（後ろの壁）の上から看板の下まで・看板の高さ
BB_PANEL = 7.0              # 広告塔の看板1枚の幅（目安）。看板のあいだに脚
PYLON_AT = (1050.0, 482.5)  # 送電鉄塔（航空写真の鉄塔の影の根もと）
PYLON_ARMS = (0.75, 0.66)   # 腕の向き（航空写真の影の向き）
PYLON_H, PYLON_BASE = 44.0, 4.2

COLORS = {
    "concrete": ("#bfc2bd", 0.0, 0.95),
    "under": ("#7d807c", 0.0, 1.0),          # 張り出しの裏（いつも陰）
    "teal": ("#2c9c88", 0.1, 0.5),           # 手すり（turn1 の B 席の前の手すりと同じ色）
    "frame": ("#3b9488", 0.3, 0.5),          # 広告塔の鉄骨
    "panel_back": ("#596066", 0.2, 0.6),
    "pylon": ("#a9b0b3", 0.6, 0.45),         # 送電鉄塔（亜鉛めっき）
    "insulator": ("#5b6167", 0.1, 0.4),
    "fascia": ("#eef0ee", 0.0, 0.7),         # 看板の帯の地（白）
    "column": ("#a9aca7", 0.0, 0.95),        # 2階席の下の柱
    "floor": ("#9a9d98", 0.0, 0.95),         # 2階席の下の通路
    "green": ("#3d9a6b", 0.2, 0.5),          # 前の端の緑の鉄の柱・梁
    "bench": ("#3a9e80", 0.0, 0.6),          # 1階席の後ろの壁の上のベンチ（standStyle.js の B1 と同じ色）
    "room": ("#dfe1dc", 0.0, 0.9),
    "door": ("#4b5560", 0.2, 0.5),
    "door_red": ("#b33a35", 0.1, 0.6),
}


def load():
    osm = features.load_osm()
    st = features.stands(osm)
    lower = unary_union([Polygon(p).buffer(0) for p in st[LOWER]])
    upper = unary_union([Polygon(p).buffer(0) for p in st[UPPER]])
    stands = {s["id"]: s for s in json.loads((C.OUT / "stands.json").read_text(encoding="utf-8"))}
    scene = json.loads((C.OUT / "scene.json").read_text(encoding="utf-8"))
    track = np.array([[p[0], p[2]] for p in scene["track"]["points"]])
    return lower, upper, stands, scene["seatSpec"], track


def edge_runs(poly, keep, step=0.5):
    """多角形の輪郭を step m ごとの点にして、keep(点) が真の点がつづく所を折れ線の列で返す（輪の継ぎ目もつなぐ）"""
    ring = poly.exterior
    pts = np.array([ring.interpolate(d).coords[0] for d in np.arange(0, ring.length, step)])
    ok = np.array([keep(p) for p in pts])
    if ok.all():
        return [pts]
    k = int(np.argmin(ok))                       # 外れの点から始めて、輪の継ぎ目で切れないように
    pts, ok = np.roll(pts, -k, axis=0), np.roll(ok, -k)
    out, run = [], []
    for p, o in zip(pts, ok):
        if o:
            run.append(p)
        elif run:
            out.append(np.array(run))
            run = []
    if run:
        out.append(np.array(run))
    return [r for r in out if len(r) >= 4]


def resample(run, every):
    """折れ線を every m ごとの点に置き直す（両端は残す）"""
    line = LineString(run)
    k = max(2, int(round(line.length / every)) + 1)
    return np.array([line.interpolate(line.length * c / (k - 1)).coords[0] for c in range(k)])


def normals_away(line, poly):
    """折れ線の点ごとの横の向き（多角形 poly の外へ向く側）。向きは前後の点からならす"""
    t = np.gradient(line, axis=0)
    t /= np.linalg.norm(t, axis=1, keepdims=True)
    n = np.c_[t[:, 1], -t[:, 0]]
    mid = len(line) // 2
    if poly.contains(Point(*(line[mid] + n[mid] * 0.8))):
        n = -n
    return n


# ── 2階席の張り出し ──
def overhang(B, edge, n, floor_top):
    """B1 の後ろの列の上の張り出し。edge＝B2 と B1 の境の折れ線、n＝B1 の側（前）への向き、floor_top＝2階の最前列の段の高さ。
    段は前へ STEP_D ごとに STEP_RISE 下がる。裏は最初の段の下から先の梁まで、まっすぐな斜面"""
    steps = int(round(OVERHANG / STEP_D))
    at = lambda d: edge + n * d
    top = lambda j: floor_top - STEP_RISE * (j + 1)
    lip = steps * STEP_D
    lip_top = top(steps - 1)
    under0, under1 = floor_top - STEP_RISE - SLAB, lip_top - SLAB
    beam_bottom = lip_top - SLAB - BEAM

    def strip(mat, d0, y0, d1, y1, want):
        """d0〜d1 の帯（高さ y0〜y1、どちらも数か点ごとの配列）を折れ線に沿って貼る"""
        a, b = at(d0), at(d1)
        y0, y1 = np.broadcast_to(y0, len(edge)), np.broadcast_to(y1, len(edge))
        for k in range(len(edge) - 1):
            q = [[a[k][0], y0[k], a[k][1]], [a[k + 1][0], y0[k + 1], a[k + 1][1]],
                 [b[k + 1][0], y1[k + 1], b[k + 1][1]], [b[k][0], y1[k], b[k][1]]]
            w = want(k) if callable(want) else want
            B.quad(mat, *q, w)

    side = lambda sgn: (lambda k: [n[k][0] * sgn, 0, n[k][1] * sgn])
    # 段の上面と、段の前の面（蹴上げ）。最初の段は B2 の内側へ少しのばして、B2 の段とのすき間をうめる
    for j in range(steps):
        d0 = -1.6 if j == 0 else j * STEP_D
        strip("concrete", d0, top(j), (j + 1) * STEP_D, top(j), [0, 1, 0])
        if j > 0:
            strip("concrete", j * STEP_D, top(j - 1), j * STEP_D, top(j), side(1))
    # 裏（斜めの天井）と、先の梁
    beam_in = lip - 0.35
    for k in range(len(edge) - 1):
        a0, a1, b0, b1 = at(0)[k], at(0)[k + 1], at(beam_in)[k], at(beam_in)[k + 1]
        B.quad("under", [a0[0], under0, a0[1]], [a1[0], under0, a1[1]], [b1[0], under1, b1[1]], [b0[0], under1, b0[1]], [0, -1, 0])
    strip("under", beam_in, beam_bottom, lip, beam_bottom, [0, -1, 0])
    strip("under", beam_in, under1, beam_in, beam_bottom, side(-1))
    strip("concrete", lip, beam_bottom, lip, lip_top + UPSTAND, side(1))       # 先の面（看板の下地）
    strip("concrete", lip - 0.25, lip_top + UPSTAND, lip, lip_top + UPSTAND, [0, 1, 0])
    strip("concrete", lip - 0.25, lip_top, lip - 0.25, lip_top + UPSTAND, side(-1))
    # 両端のふた（段の形と裏の斜面のあいだ）
    for k, sgn in ((0, -1), (len(edge) - 1, 1)):
        t = edge[min(k + 1, len(edge) - 1)] - edge[max(k - 1, 0)]
        t = t / np.linalg.norm(t) * sgn
        want = [t[0], 0, t[1]]
        for j in range(steps):
            d0, d1 = j * STEP_D, (j + 1) * STEP_D
            p0, p1 = edge[k] + n[k] * d0, edge[k] + n[k] * d1
            u0 = under0 + (under1 - under0) * min(d0 / beam_in, 1)
            u1 = under0 + (under1 - under0) * min(d1 / beam_in, 1) if d1 <= beam_in else beam_bottom
            B.quad("concrete", [p0[0], u0, p0[1]], [p1[0], u1, p1[1]], [p1[0], top(j), p1[1]], [p0[0], top(j), p0[1]], want)
    # 先の看板・手すり
    front = LineString(at(lip + 0.02))
    sign_band(B, front, n, lip_top + UPSTAND - 0.1 - SIGN_H, step=5, first=0)
    railing(B, LineString(at(lip - 0.12)), lip_top + UPSTAND)
    return {"lip_top": lip_top, "under_lip": beam_bottom, "under0": under0, "under1": under1, "lip": lip}


def sign_band(B, line, n, y0, step, first):
    """折れ線に沿って、前の看板を SIGN_LEN m ごとに貼る（n の向きに向ける）。y0＝看板の下の端"""
    L = line.length
    count = max(1, int(L // SIGN_LEN))
    pad = (L - count * SIGN_LEN) / 2
    cells = signs.BANNER_CELLS + signs.GARAGE_CELLS[:4]
    pts = np.array(line.coords)
    for c in range(count):
        d0, d1 = pad + c * SIGN_LEN + 0.1, pad + (c + 1) * SIGN_LEN - 0.1
        a, b = np.array(line.interpolate(d0).coords[0]), np.array(line.interpolate(d1).coords[0])
        k = int(np.argmin(np.linalg.norm(pts - (a + b) / 2, axis=1)))
        nk = n[min(k, len(n) - 1)]
        cell = cells[(first + c * step) % len(cells)]
        B.textured_quad("signs", [a[0], y0, a[1]], [b[0], y0, b[1]], [b[0], y0 + SIGN_H, b[1]], [a[0], y0 + SIGN_H, a[1]],
                        signs.cell_uv(cell), [nk[0], 0, nk[1]])


def railing(B, line, y, every=1.5):
    """青緑の手すり：柱と、上・中の横の管（高さ y から RAIL_H）"""
    L = line.length
    k = max(1, int(round(L / every)))
    pts = [np.array(line.interpolate(L * c / k).coords[0]) for c in range(k + 1)]
    for a, b in zip(pts, pts[1:]):
        d = b - a
        B.box("teal", [a[0], y + RAIL_H / 2, a[1]], (0.06, RAIL_H, 0.06), d / np.linalg.norm(d), "nobottom")
        for h in (RAIL_H * 0.5, RAIL_H):
            bar(B, "teal", a, b, y, y, h - 0.03, h + 0.03, 0.06, closed=False)
    B.box("teal", [pts[-1][0], y + RAIL_H / 2, pts[-1][1]], (0.06, RAIL_H, 0.06), (1, 0), "nobottom")


# ── B1 の無い所（北の端）・両端：看板の帯 ──
def band(B, line, n, top_at, deck, with_signs, first=0):
    """2階席の縁に沿った帯（白い地・下と上の面）。top_at＝点ごとの帯の上の高さ（段の上 0.6m）。
    帯は上から BAND_H 下まで（2階席の床の下へ垂れる。下は柱の通路）。上に青緑の手すり"""
    pts = np.array(line.coords)
    out = pts + n * FRONT_WALL
    top = np.array([top_at(p) for p in pts])
    bot = top - BAND_H
    for k in range(len(pts) - 1):
        a, b, oa, ob = pts[k], pts[k + 1], out[k], out[k + 1]
        nk = [n[k][0], 0, n[k][1]]
        B.quad("fascia", [oa[0], bot[k], oa[1]], [ob[0], bot[k + 1], ob[1]], [ob[0], top[k + 1], ob[1]], [oa[0], top[k], oa[1]], nk)
        B.quad("fascia", [a[0], bot[k], a[1]], [b[0], bot[k + 1], b[1]], [b[0], top[k + 1], b[1]], [a[0], top[k], a[1]], [-v for v in nk])
        B.quad("concrete", [a[0], top[k], a[1]], [b[0], top[k + 1], b[1]], [ob[0], top[k + 1], ob[1]], [oa[0], top[k], oa[1]], [0, 1, 0])
        B.quad("under", [a[0], bot[k], a[1]], [b[0], bot[k + 1], b[1]], [ob[0], bot[k + 1], ob[1]], [oa[0], bot[k], oa[1]], [0, -1, 0])
    if with_signs:
        sign_band(B, LineString(out + n * 0.02), n, float(np.min(top)) - 0.3 - SIGN_H, step=3, first=first)
    # 手すり：帯の上の高さに合わせて、柱の間ごとに傾けて
    L = LineString(pts + n * FRONT_WALL * 0.5)
    ks = max(1, int(round(L.length / 1.5)))
    q = [np.array(L.interpolate(L.length * c / ks).coords[0]) for c in range(ks + 1)]
    for qa, qb in zip(q, q[1:]):
        ya, yb = top_at(qa), top_at(qb)
        B.box("teal", [qa[0], ya + RAIL_H / 2, qa[1]], (0.06, RAIL_H, 0.06), (qb - qa) / np.linalg.norm(qb - qa), "nobottom")
        for h in (RAIL_H * 0.5, RAIL_H):
            bar(B, "teal", qa, qb, ya, yb, h - 0.03, h + 0.03, 0.06, closed=False)


# ── 2階席の下：通路・柱・階段・部屋 ──
class Upper:
    """2階席（B2）のエリアの枠組みから、平面の点の上の段の高さを引く"""

    def __init__(self, sections, spec):
        self.secs = [(np.array(s["origin"])[[0, 2]], np.array(s["u"]), np.array(s["v"]), s, Polygon(s["footprint"]))
                     for s in sections]
        self.depth = spec["rowDepth"]
        self.pitch = spec["seatPitch"]

    def top(self, p, strict=False):
        """点 p の上の段の上面の高さ。strict なら段（席の並ぶ範囲）の真上だけ、そうでなければ一番近いエリアの列の高さ"""
        best = None
        for o, u, v, s, fp in self.secs:
            d = fp.distance(Point(*p))
            a, b = (p - o) @ u, (p - o) @ v
            r = int(np.clip(b // self.depth, 0, s["rows"] - 1))
            if strict:
                n_ = s["rowSeats"][r]
                if d > 0 or not n_ or not (s["rowStart"][r] - 0.2 <= a <= s["rowStart"][r] + n_ * self.pitch + 0.2) or b < 0:
                    continue
            if best is None or d < best[0]:
                best = (d, max(s["rowTops"][r]))
        return None if best is None else best[1]


def concourse(B, edge, n, upper, lower, lower_sec, ground):
    """1階席の後ろから2階席の下へ続く通路の床。高さは境の点ごとに、すぐ前の1階席の一番後ろの段 + CONC_UP。
    範囲＝境の線から後ろ（2階席の輪郭まで）と、1階席とのあいだのすき間。外の端は地面まで壁（後ろは腰の高さの壁）"""
    h = []
    for p in edge:
        near = [t for q, t in lower_sec if np.hypot(*(q - p)) < 5.0]
        h.append(max(near) + CONC_UP if near else float(ground.surface(*p)) + 0.15)
    h = np.array(h)
    h = np.array([h[max(0, k - 3):k + 4].max() for k in range(len(h))])
    h = np.convolve(np.pad(h, 3, mode="edge"), np.ones(7) / 7, mode="valid")
    line = LineString(edge)
    cum = np.r_[0, np.cumsum(np.linalg.norm(np.diff(edge, axis=0), axis=1))]
    zone = Polygon([*(edge + n * (GAP + 0.3)), *(edge - n * 60)[::-1]]).buffer(0)
    gap = Polygon([*(edge + n * (GAP + 0.3)), *edge[::-1]]).buffer(0)
    zone = zone.intersection(unary_union([upper, gap])).difference(lower.buffer(0.05))
    zone = max(getattr(zone, "geoms", [zone]), key=lambda g: g.area)
    floor = lambda p: max(float(np.interp(line.project(Point(*p)), cum, h)), float(ground.surface(*p)) + 0.05)
    import shapely
    for t in shapely.constrained_delaunay_triangles(zone.segmentize(3.0)).geoms:
        c = np.array(t.exterior.coords)[:3]
        B.add("floor", [[[x, floor((x, z)), z] for x, z in c]], [0, 1, 0])
    # 外の端：地面まで下ろす壁。境から離れた所（後ろ・横）は床の上 1.0m まで立ち上げる（腰壁）
    ring = np.array(zone.exterior.coords)
    ring = np.array([zone.exterior.interpolate(d).coords[0] for d in np.arange(0, zone.exterior.length, 1.5)] + [ring[0]])
    cen = np.array(zone.centroid.coords[0])
    for a, b in zip(ring, ring[1:]):
        m = (a + b) / 2
        if lower.distance(Point(*m)) < 0.6:
            continue                                          # 1階席の後ろの壁（stands.js）と接する所
        fa, fb = floor(a), floor(b)
        ga, gb = float(ground.surface(*a)) - 0.3, float(ground.surface(*b)) - 0.3
        up = 1.0 if line.distance(Point(*m)) > 4.0 else 0.0
        out = np.array([b[1] - a[1], -(b[0] - a[0])])
        if out @ (m - cen) < 0:
            out = -out
        B.quad("concrete", [a[0], min(ga, fa), a[1]], [b[0], min(gb, fb), b[1]], [b[0], fb + up, b[1]], [a[0], fa + up, a[1]], [out[0], 0, out[1]])
        if up:
            ia, ib = a - out / np.linalg.norm(out) * 0.2, b - out / np.linalg.norm(out) * 0.2
            B.quad("concrete", [ia[0], fa, ia[1]], [ib[0], fb, ib[1]], [ib[0], fb + up, ib[1]], [ia[0], fa + up, ia[1]], [-out[0], 0, -out[1]])
            B.quad("concrete", [a[0], fa + up, a[1]], [b[0], fb + up, b[1]], [ib[0], fb + up, ib[1]], [ia[0], fa + up, ia[1]], [0, 1, 0])
    return zone, floor, h


def columns(B, up, deck, zone, floor, edge, n, ground):
    """2階席の下の柱：エリアごとに COL_EVERY の格子（段の真上だけ）。通路の上は通路の床から、ほかは地面から。
    前の端（境の 0.8m 後ろ）には緑の鉄の柱と梁（写真の張り出しの根もと）"""
    count = 0
    zp = zone.buffer(-0.3)
    for o, u, v, s, fp in up.secs:
        inner = fp.buffer(-0.6)
        for a in np.arange(COL_EVERY[0] / 2, s["width"], COL_EVERY[0]):
            for b in np.arange(2.4, s["rows"] * up.depth, COL_EVERY[1]):
                p = o + u * a + v * b
                if not inner.contains(Point(*p)):
                    continue
                t = up.top(p, strict=True)
                if t is None:
                    continue
                y0 = floor(p) if zp.contains(Point(*p)) else float(ground.surface(*p)) - 0.3
                y1 = t - deck
                if y1 - y0 < 1.0:
                    continue
                B.box("column", [p[0], (y0 + y1) / 2, p[1]], (COL, y1 - y0, COL), u, "nobottom")
                count += 1
    # 緑の鉄の柱（境の線の少し後ろ）と、上の梁
    line = LineString(edge - n * 0.8)
    L = line.length
    k = max(1, int(round(L / GREEN_EVERY)))
    tops = []
    for c in range(k + 1):
        p = np.array(line.interpolate(L * c / k).coords[0])
        t = up.top(p)
        if t is None:
            tops.append(None)
            continue
        y0, y1 = floor(p), t - deck - 0.05
        B.box("green", [p[0], (y0 + y1) / 2, p[1]], (0.26, y1 - y0, 0.26), (1, 0), "nobottom")
        tops.append((p, y1))
    for ta, tb in zip(tops, tops[1:]):
        if ta and tb:
            bar(B, "green", ta[0], tb[0], ta[1], tb[1], -0.35, 0.0, 0.25)
    return count


def stairs(B, up, deck, edge, n, floor):
    """通路から2階席へ上がる階段（境に沿った向き。写真の柱のあいだの階段）。段は下から詰めた塊、横に青緑の手すり。
    上の端は2階席の床の裏（そこから上の出入り口へ続く）"""
    line = LineString(edge)
    cum = np.r_[0, np.cumsum(np.linalg.norm(np.diff(edge, axis=0), axis=1))]
    made = 0
    for f in STAIRS_AT:
        s0 = line.length * f
        k = int(np.searchsorted(cum, s0))
        k = int(np.clip(k, 1, len(edge) - 2))
        t = edge[k + 1] - edge[k - 1]
        t /= np.linalg.norm(t)
        nk = n[k]
        start = np.array(line.interpolate(s0).coords[0]) - nk * STAIR_DEPTH
        top = up.top(start + t * 4)
        if top is None:
            continue
        y0 = floor(start)
        H = top - deck - 0.1 - y0
        steps = int(H // STAIR_RISE)
        if steps < 4:
            continue
        for j in range(steps):
            c = start + t * (j + 0.5) * STAIR_RUN
            yt = y0 + (j + 1) * STAIR_RISE
            B.box("concrete", [c[0], (y0 + yt) / 2, c[1]], (STAIR_RUN, yt - y0, STAIR_W), t, "nobottom")
        end = start + t * steps * STAIR_RUN
        for sgn in (-1, 1):
            a, b = start + nk * sgn * (STAIR_W / 2 - 0.05), end + nk * sgn * (STAIR_W / 2 - 0.05)
            bar(B, "teal", a, b, y0 + STAIR_RISE, y0 + steps * STAIR_RISE, 0.85, 0.92, 0.05, closed=False)
            for q, y in ((a, y0 + STAIR_RISE), (b, y0 + steps * STAIR_RISE), ((a + b) / 2, y0 + steps * STAIR_RISE / 2)):
                B.box("teal", [q[0], y + 0.45, q[1]], (0.05, 0.9, 0.05), t, "nobottom")
        made += 1
    return made


def rooms(B, up, zone, edge, n, floor):
    """通路の奥の部屋（トイレ・売店など）：白い箱に、扉（灰色・ひとつは赤）と上の小窓"""
    line = LineString(edge)
    cum = np.r_[0, np.cumsum(np.linalg.norm(np.diff(edge, axis=0), axis=1))]
    w, d, h = ROOM

    def depth_at(f):
        s0 = line.length * f
        k = int(np.clip(np.searchsorted(cum, s0), 1, len(edge) - 2))
        p0 = np.array(line.interpolate(s0).coords[0])
        depth = 0.0
        while zone.contains(Point(*(p0 - n[k] * (depth + 0.5)))) and depth < 60:
            depth += 0.5
        return depth, p0, k
    # 奥行きの深い所から順に、階段・ほかの部屋から離れた所を選ぶ
    cand = sorted(((depth_at(f), f) for f in np.arange(0.08, 0.93, 0.03)), key=lambda c: -c[0][0])
    picked = []
    for (depth, p0, k), f in cand:
        if depth < d + 5.0 or len(picked) >= ROOMS:
            continue
        if any(abs(f - g) < 0.07 for g in STAIRS_AT) or any(abs(f - g) < 0.12 for g, _ in picked):
            continue
        picked.append((f, (depth, p0, k)))
    made = 0
    for i, (f, (depth, p0, k)) in enumerate(picked):
        t = edge[k + 1] - edge[k - 1]
        t /= np.linalg.norm(t)
        nk = n[k]
        c = p0 - nk * (depth - d / 2 - 0.4)          # 奥（後ろの腰壁）に寄せる
        y0 = floor(c)
        B.box("room", [c[0], y0 + h / 2, c[1]], (w, h, d), t, "nobottom")
        front = c + nk * (d / 2 + 0.02)
        for j, off in enumerate((-2.2, 0.0, 2.2)):
            q = front + t * off
            mat = "door_red" if (i + j) == 1 else "door"
            B.box(mat, [q[0], y0 + 1.05, q[1]], (1.0, 2.1, 0.04), t)
            B.box("door", [q[0], y0 + 2.55, q[1]], (1.0, 0.35, 0.04), t)
        made += 1
    return made


def back_bench(B, lower_secs, spec):
    """1階席の一番後ろの壁（stands.js）の上の緑のベンチ（写真：通路の側から腰かける板）"""
    for sec in lower_secs:
        o, u, v = np.array(sec["origin"])[[0, 2]], np.array(sec["u"]), np.array(sec["v"])
        r = sec["rows"] - 1
        n_ = sec["rowSeats"][r] or max(sec["rowSeats"])
        a0, a1 = sec["rowStart"][r] - 0.2, sec["rowStart"][r] + n_ * spec["seatPitch"] + 0.2
        y = max(sec["rowTops"][r]) + 1.2
        b = sec["rows"] * spec["rowDepth"] + 0.15
        pa, pb = o + u * a0 + v * b, o + u * a1 + v * b
        m = (pa + pb) / 2
        B.box("bench", [m[0], y + 0.03, m[1]], (float(np.linalg.norm(pb - pa)), 0.06, 0.42), u)


# ── 後ろの上の広告塔 ──
def back_tops(sections, spec):
    """2階席の段の上面（列・ブロックごと）を、平面の線分と高さの列にする。広告塔の高さを決めるのに使う"""
    out = []
    for sec in sections:
        o, u, v = np.array(sec["origin"])[[0, 2]], np.array(sec["u"]), np.array(sec["v"])
        last = sec["rows"] - 1
        for r, (start, n_, tops) in enumerate(zip(sec["rowStart"], sec["rowSeats"], sec["rowTops"])):
            if not n_:
                continue
            b = (r + 1) * spec["rowDepth"]
            seg = LineString([o + u * (start - 0.2) + v * b, o + u * (start + n_ * spec["seatPitch"] + 0.2) + v * b])
            out.append((seg, max(tops) + (1.2 if r == last else 0.0)))   # 一番後ろの列は後ろの壁の上（stands.js）
    return out


def billboard(B, line, n, tops, ground):
    """2階席の後ろの輪郭に沿って、青緑の鉄骨の脚で持ち上げた白地の看板（コースを向く）。
    看板の下の端は、すぐ前の段（後ろの壁）より BB_LEG 上。高さはなだらかに変える。脚は地面から"""
    pts = np.array(line.coords)
    base = []
    for p in pts:
        near = [h for seg, h in tops if seg.distance(Point(*p)) < 7.0]
        base.append(max(near) if near else np.nan)
    base = np.array(base)
    ok = ~np.isnan(base)
    base = np.interp(np.arange(len(base)), np.nonzero(ok)[0], base[ok])
    w = 6                                                   # 前後 9m の一番高い所に合わせてから、ならす
    base = np.array([base[max(0, k - w):k + w + 1].max() for k in range(len(base))])
    base = np.convolve(np.pad(base, 3, mode="edge"), np.ones(7) / 7, mode="valid")
    lo, hi = base + BB_LEG, base + BB_LEG + BB_H
    inward = -n                                             # 看板の表＝コースの側（スタンドの内側）
    face = pts + n * 0.3
    back = pts + n * 1.5
    # 看板：BB_PANEL m ごと（となりと少しすき間）。裏は灰色の板
    L = line.length
    k = max(1, int(round(L / BB_PANEL)))
    cum = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]
    at = lambda d, arr: np.array([np.interp(d, cum, arr[:, 0]), np.interp(d, cum, arr[:, 1])])
    h_at = lambda d, arr: float(np.interp(d, cum, arr))
    for c in range(k):
        d0, d1 = L * c / k + 0.1, L * (c + 1) / k - 0.1
        f0, f1 = at(d0, face), at(d1, face)
        y0 = max(h_at(d0, lo), h_at(d1, lo))
        y1 = y0 + BB_H
        mid = at((d0 + d1) / 2, inward)
        cell = (c * 3) % len(signs.BILLBOARD_SIGNS)
        B.textured_quad("billboard", [f0[0], y0, f0[1]], [f1[0], y0, f1[1]], [f1[0], y1, f1[1]], [f0[0], y1, f0[1]],
                        signs.billboard_uv(cell), [mid[0], 0, mid[1]])
        g0, g1 = at(d0, face + n * 0.08), at(d1, face + n * 0.08)
        B.quad("panel_back", [g0[0], y0, g0[1]], [g1[0], y0, g1[1]], [g1[0], y1, g1[1]], [g0[0], y1, g0[1]], [-mid[0], 0, -mid[1]])
        B.quad("panel_back", [f0[0], y1, f0[1]], [f1[0], y1, f1[1]], [g1[0], y1, g1[1]], [g0[0], y1, g0[1]], [0, 1, 0])
        # 看板の上下の枠（青緑の梁）
        for y in (y0 - 0.1, y1 + 0.1):
            bar(B, "frame", at(d0 - 0.1, face + n * 0.15), at(d1 + 0.1, face + n * 0.15), y, y, -0.1, 0.1, 0.16)
        # 脚（前後2本ずつ。地面から看板の上まで）と、そのあいだの横の材・筋かい
        for d in (d0 - 0.1,) + ((d1 + 0.1,) if c == k - 1 else ()):     # 看板の左の端（最後の看板は右の端にも）
            legs(B, at(d, face + n * 0.15), at(d, back), ground, y1 + 0.1)
    return k


def legs(B, p, q, ground, top):
    """広告塔の脚：前 p・後ろ q の2本（地面から top まで）と、4m ごとの横の材・X の筋かい"""
    gp, gq = float(ground.surface(*p)) - 0.3, float(ground.surface(*q)) - 0.3
    tq = top - 0.4
    sq = lambda c, y, t: [[c[0] + dx, y, c[1] + dz] for dx, dz in ((-t, -t), (t, -t), (t, t), (-t, t))]
    B.hexa("frame", sq(p, gp, 0.14), sq(p, top, 0.12))
    B.hexa("frame", sq(q, gq, 0.14), sq(q, tq, 0.12))
    ys = np.arange(max(gp, gq) + 3.0, tq, 4.0)
    prev = max(gp, gq) + 0.5
    for y in list(ys) + [tq]:
        B.hexa("frame", sq(p, y, 0.06), sq(q, y, 0.06))
        B.hexa("frame", sq(p, prev, 0.04), sq(q, y, 0.04))
        prev = y


# ── 送電鉄塔 ──
def pylon(B, c, ground, arms=PYLON_ARMS):
    """四角い鉄塔：4本の脚が上へ細くなり、段ごとに横の材と X の筋かい。上の方に3段の腕（両側）と碍子、てっぺんに架空地線の腕。
    arms＝腕の向き（電線に直角。平面のベクトル）"""
    c = np.asarray(c, dtype=np.float64)
    g = float(ground.surface(*c)) - 0.3
    e = np.asarray(arms, dtype=np.float64)
    e /= np.linalg.norm(e)
    f = np.array([-e[1], e[0]])
    levels = [0, 7, 13, 18, 22.5, 26.5, 30, 33.5, 37, 40.5, PYLON_H]
    def half(y):
        return float(np.interp(y, [0, 30, PYLON_H], [PYLON_BASE, 1.3, 0.9]))
    corners = lambda y: [c + (e * sx + f * sz) * half(y) for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    def member(p, yp, q, yq, t=0.09):
        sq = lambda m, y: [[m[0] + dx, y, m[1] + dz] for dx, dz in ((-t, -t), (t, -t), (t, t), (-t, t))]
        B.hexa("pylon", sq(p, g + yp), sq(q, g + yq))
    for ya, yb in zip(levels, levels[1:]):
        ca, cb = corners(ya), corners(yb)
        for i in range(4):
            j = (i + 1) % 4
            member(ca[i], ya, cb[i], yb, 0.14 if ya < 20 else 0.1)   # 脚
            member(cb[i], yb, cb[j], yb, 0.06)                        # 横の材
            member(ca[i], ya, cb[j], yb, 0.05)                        # 筋かい（X）
            member(ca[j], ya, cb[i], yb, 0.05)
    # 腕（電線の向きに直角＝e の向きに両側へ）と碍子
    for y, reach in ((30.0, 6.5), (35.0, 6.0), (40.0, 5.5)):
        for sgn in (-1, 1):
            root = [c + f * fz * half(y) + e * sgn * half(y) for fz in (-1, 1)]
            tip = c + e * sgn * (half(y) + reach)
            for r in root:
                member(r, y, tip, y, 0.07)
                member(r, y - 1.2, tip, y, 0.05)
            B.box("insulator", [tip[0], g + y - 1.0, tip[1]], (0.25, 2.0, 0.25), e, "all")
    for sgn in (-1, 1):
        member(c + e * sgn * half(PYLON_H), PYLON_H, c + e * sgn * (half(PYLON_H) + 2.5), PYLON_H + 1.5, 0.06)


def build():
    lower, upper, stands, spec, track = load()
    ground = Ground()
    info_up = stands[UPPER].get("upper")
    if not info_up:
        raise SystemExit("stands.json の B2 に upper（2階席）がありません。先に python seats.py を実行してください")
    global OVERHANG, STEP_RISE, SLAB, BEAM
    OVERHANG, STEP_RISE, SLAB, BEAM = info_up["overhang"], info_up["stepRise"], info_up["slab"], info_up["beam"]
    floor_top = min(min(t) for s in stands[UPPER]["sections"] for t in s["rowTops"][:1])

    deck = stands[UPPER]["sections"][0].get("deckDepth", STEP_RISE + SLAB)
    up = Upper(stands[UPPER]["sections"], spec)
    lower_sec = []                     # 1階席の段（平面の点, 上面の高さ）
    for sec in stands[LOWER]["sections"]:
        o, u, v = np.array(sec["origin"])[[0, 2]], np.array(sec["u"]), np.array(sec["v"])
        for r, (start, n_, tops_) in enumerate(zip(sec["rowStart"], sec["rowSeats"], sec["rowTops"])):
            for k, tp in enumerate(tops_):
                a = start + min((k + 0.5) * C.BLOCK_SEATS, max(n_, 1) - 0.5) * C.SEAT_PITCH
                lower_sec.append((o + u * a + v * (r + 0.5) * C.ROW_DEPTH, tp))
    B, Bo = Builder(), Builder()       # Bo＝張り出し（上から B1 の席を選ぶときは隠す）
    # B2 と B1 の境（張り出しを付ける所）と、B1 の無いコース側の前（壁）
    shared = edge_runs(upper, lambda p: lower.distance(Point(*p)) < GAP)
    edges = []
    under_info = {}
    for run in shared:
        run = resample(run, 1.5)
        n = normals_away(run, upper)
        edges.append(overhang(Bo, run, n, floor_top))
        zone, floor, conc_h = concourse(B, run, n, upper, lower, lower_sec, ground)
        under_info = {"columns": columns(B, up, deck, zone, floor, run, n, ground), "stairs": stairs(B, up, deck, run, n, floor),
                      "rooms": rooms(B, up, zone, run, n, floor), "concourse": (float(conc_h.min()), float(conc_h.max()))}
    back_bench(B, stands[LOWER]["sections"], spec)
    # B1 の無い所：B2 の輪郭のうち、外向きがコースの方を向いた辺
    free = []
    ring = upper.exterior
    pts = np.array([ring.interpolate(d).coords[0] for d in np.arange(0, ring.length, 0.5)])
    t = np.gradient(pts, axis=0)
    t /= np.linalg.norm(t, axis=1, keepdims=True)
    out = np.c_[t[:, 1], -t[:, 0]]
    if upper.contains(Point(*(pts[len(pts) // 2] + out[len(pts) // 2] * 0.5))):
        out = -out
    to_track = np.array([track[np.argmin(np.linalg.norm(track - p, axis=1))] - p for p in pts])
    to_track /= np.linalg.norm(to_track, axis=1, keepdims=True)
    facing = (np.sum(out * to_track, axis=1) > 0.6) & np.array([lower.distance(Point(*p)) > GAP for p in pts])
    for run in edge_runs(upper, lambda p: bool(facing[int(np.argmin(np.linalg.norm(pts - p, axis=1)))])):
        run = resample(run, 1.5)
        band(B, LineString(run), normals_away(run, upper), lambda p: floor_top + 0.6, deck, True, first=2)
        free.append(run)
    # 両端（前でも後ろでもない輪郭）：段の高さに沿って上がる帯（写真の、端で上へ反る看板の帯）
    ends = (np.abs(np.sum(out * to_track, axis=1)) <= 0.5) & np.array([lower.distance(Point(*p)) > GAP for p in pts])
    for run in edge_runs(upper, lambda p: bool(ends[int(np.argmin(np.linalg.norm(pts - p, axis=1)))])):
        run = resample(run, 1.0)
        band(B, LineString(run), normals_away(run, upper), lambda p: up.top(p) + 0.6, deck, False)
    # 広告塔：B2 の輪郭のうち、外向きがコースと反対を向いた所（後ろ）
    tops = back_tops(stands[UPPER]["sections"], spec)
    behind = (np.sum(out * to_track, axis=1) < -0.5)
    panels = 0
    for run in edge_runs(upper, lambda p: bool(behind[int(np.argmin(np.linalg.norm(pts - p, axis=1)))])):
        run = resample(run, 1.5)
        panels += billboard(B, LineString(run), normals_away(run, upper), tops, ground)
    pylon(B, PYLON_AT, ground)

    # 張り出しの下の1階席の段との間（天井の高さ）を確かめる
    clear = []
    for sec in stands[LOWER]["sections"]:
        o, u, v = np.array(sec["origin"])[[0, 2]], np.array(sec["u"]), np.array(sec["v"])
        for r, (start, n_, tops) in enumerate(zip(sec["rowStart"], sec["rowSeats"], sec["rowTops"])):
            for k, top in enumerate(tops):
                a = start + min((k + 0.5) * C.BLOCK_SEATS, max(n_, 1) - 0.5) * C.SEAT_PITCH
                p = o + u * a + v * (r + 0.5) * C.ROW_DEPTH
                d = upper.distance(Point(*p))
                if d < OVERHANG:
                    e = edges[0]
                    ceil = e["under0"] + (e["under1"] - e["under0"]) * min(d / (e["lip"] - 0.35), 1) if d < e["lip"] - 0.35 else e["under_lip"]
                    clear.append(ceil - top)

    glb = Glb()
    mats = {k: glb.material(k, srgb_to_linear(c), metallic=m, roughness=r) for k, (c, m, r) in COLORS.items()}
    atlas, _ = signs.atlas_jpeg()
    mats["signs"] = glb.material("signs", image=atlas, roughness=0.6, unlit=False)
    bb_atlas, _ = signs.billboard_atlas_jpeg()
    mats["billboard"] = glb.material("billboard", image=bb_atlas, roughness=0.6, unlit=False)
    counts = {}
    for name, b_ in ((MODEL_ID, B), ("b-overhang", Bo)):
        for k, v in b_.triangle_count().items():
            counts[k] = counts.get(k, 0) + v
        b_.rename(mats)
        b_.to_glb(glb, name)
    info = {"floor_top": floor_top, "overhang": [len(e) for e in shared], "free": [len(f) for f in free], "panels": panels,
            "clear_min": min(clear) if clear else None, "lip_top": edges[0]["lip_top"] if edges else None, **under_info}
    return glb, counts, info


def register():
    path = C.OUT / "models" / "models.json"
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"models": []}
    entry = {"id": MODEL_ID, "name": NAME, "file": f"{MODEL_ID}.glb", "hideWith": {"b-overhang": [LOWER]}}
    old = next((m for m in data["models"] if m["id"] == MODEL_ID), None)
    if old:
        entry = {**old, **entry}
    data["models"] = [m for m in data["models"] if m["id"] != MODEL_ID] + [entry]
    text = json.dumps(data, ensure_ascii=False, indent=2)
    for m in data["models"]:
        for key in ("replacesFence", "replacesKerbs"):
            if key in m:
                r = m[key]
                text = text.replace(json.dumps(r, ensure_ascii=False, indent=2).replace("\n", "\n      "), json.dumps(r, ensure_ascii=False))
    path.write_text(text + "\n", encoding="utf-8")


def main():
    glb, counts, info = build()
    out = C.OUT / "models" / f"{MODEL_ID}.glb"
    out.parent.mkdir(parents=True, exist_ok=True)
    glb.write(out)
    register()
    print(f"{NAME}: 三角形 {sum(counts.values())}（{', '.join(f'{k} {v}' for k, v in counts.items())}）")
    print(f"2階の最前列の段 {info['floor_top']:.2f}m  張り出しの先の床 {info['lip_top']:.2f}m  "
          f"張り出しの下の天井まで（1階席の段の上から）最小 {info['clear_min']:.2f}m  広告塔の看板 {info['panels']}枚  "
          f"2階席の下：通路の床 {info['concourse'][0]:.2f}〜{info['concourse'][1]:.2f}m・柱 {info['columns']}本・階段 {info['stairs']}・部屋 {info['rooms']}  "
          f"{out}  {out.stat().st_size // 1024}KB")


if __name__ == "__main__":
    main()
