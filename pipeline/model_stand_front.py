"""⑭ メインスタンド（V1）とホームストレートの間：航空写真と写真から作って .glb に書き出す。

  python model_stand_front.py   # → web/assets/models/main-stand-front.glb、models.json に登録

コースの縁からスタンドへ向かって（航空写真の明るさの縞から。幅は場所ごとに測る）：
  舗装の帯   … コースの縁から約2.5m。コースより明るい灰色
  芝生       … その先、壁まで（写真のホームストレートの緑の帯）
  壁と金網   … 高さ約1mのコンクリートの壁（OSM の壁の位置）。両面に看板。上に高い金網（上の端はコース側へ折れる）
  管理用の道 … 壁の後ろ。コースと同じ色のアスファルト、縁に白線
  歩道       … スタンドの前の約2.5m。明るいコンクリート
  スタンドの腰壁 … V1 の最前列の前の壁に看板の帯と手すり
看板の名前はすべて架空（signs.py）。この範囲の自動の金網（structures.js）は models.json の replacesFence で隠す。
"""
import json

import numpy as np
from shapely.geometry import LineString, Point

import config as C
import signs
from blender_ref import Ground
from glb import Builder, Glb, srgb_to_linear

MODEL_ID = "main-stand-front"
NAME = "メインスタンド前（コースまで）"
STAND = "V1"

LIFT = 0.15            # 地面に貼る板を地面からどれだけ浮かせるか
WALL_T = 0.4           # 壁の厚さ
WALL_TOP = 1.05        # 壁の高さ（structures.js の自動の金網と同じ）
FENCE_TOP = 4.6        # 金網のまっすぐな部分の上端（地面から）
FENCE_LEAN = (1.0, 0.7)  # 上の折れた部分：コース側へ 1.0m、上へ 0.7m
POST_EVERY = 5.0       # 金網の支柱の間隔
PAVED = 2.5            # コースの縁の舗装の幅（その先は芝生）
PANEL_LEN = 12.8       # 壁の看板1枚の長さ（看板の画像は 16:1。高さ 0.8m）
ROAD_GAP = 0.6         # 壁の後ろから道の端まで
WALK = 2.5             # スタンドの前の歩道の幅
RAIL_H = 1.1           # 腰壁の上の手すりの高さ
RAIL_EVERY = 1.5

COLORS = {             # 画面の色・金属らしさ・ざらつき
    "runoff": ("#8e9290", 0.0, 0.95),
    "grass": ("#7d9850", 0.0, 1.0),
    "road": ("#6b7074", 0.0, 0.95),     # コースと同じアスファルト（track.js の ASPHALT）
    "line": ("#f2f2ef", 0.0, 0.8),
    "walk": ("#c6c5be", 0.0, 0.95),
    "wall": ("#d9dbd7", 0.0, 0.9),
    "post": ("#e6e8e7", 0.1, 0.5),
    "steel": ("#c3c8cb", 0.3, 0.4),
}


def chain_link_png():
    """金網の網目（菱形）。透ける PNG。structures.js の chainLink と同じ絵"""
    import io
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for a, b in (((0, 0), (64, 64)), ((64, 0), (0, 64))):
        d.line([a, b], fill=(72, 78, 82, 255), width=4)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


class Strip:
    """ホームストレートの中心線に沿った座標。点ごとに、横（スタンドの側が＋）の距離で位置を表す"""

    def __init__(self, pts, idx):
        n = len(pts)
        self.p = np.array([[pts[i][0], pts[i][2]] for i in idx])
        self.y = np.array([pts[i][1] for i in idx])
        side = []
        for i in idx:
            a, b = pts[(i - 1) % n], pts[(i + 1) % n]
            t = np.array([b[0] - a[0], b[2] - a[2]])
            t /= np.linalg.norm(t)
            side.append([t[1], -t[0]])          # track.js・structures.js と同じ左右の向き
        self.side = np.array(side)

    def at(self, lat):
        """点ごとの横の距離（配列か数）→ 位置 (N,2)"""
        return self.p + self.side * np.asarray(lat, dtype=np.float64).reshape(-1, 1)


def ray_hit(p, d, lines, far=60):
    ray = LineString([p, p + d * far])
    hits = [Point(p).distance(ray.intersection(l)) for l in lines if not ray.intersection(l).is_empty]
    return min(hits) if hits else None


def fill(a):
    """None を前後の値でうめる（端は一番近い値）"""
    a = np.array([np.nan if v is None else v for v in a], dtype=np.float64)
    k = np.arange(len(a))
    ok = ~np.isnan(a)
    return np.interp(k, k[ok], a[ok])


def smooth(a, r=2):
    out = a.copy()
    for k in range(len(a)):
        out[k] = a[max(0, k - r):k + r + 1].mean()
    return out


def measure():
    """スタンドの前の範囲（中心線の点）と、点ごとの壁・スタンドの最前列までの横の距離"""
    scene = json.loads((C.OUT / "scene.json").read_text(encoding="utf-8"))
    stands = {s["id"]: s for s in json.loads((C.OUT / "stands.json").read_text(encoding="utf-8"))}
    st = json.loads((C.OUT / "structures.json").read_text(encoding="utf-8"))
    pts, widths = scene["track"]["points"], scene["track"]["widths"]
    n = len(pts)
    stand = stands[STAND]
    fronts = []
    for sec in stand["sections"]:
        o = np.array(sec["origin"])[[0, 2]]
        fronts.append(LineString([o, o + np.array(sec["u"]) * sec["width"]]))
    walls = [LineString(w["points"]) for w in st["walls"]]

    # スタンドの最前列の線に、横向きの線が当たる点（スタンドの側が＋になる向きだけ）
    hit = {}
    for i in range(n):
        a, b = pts[(i - 1) % n], pts[(i + 1) % n]
        t = np.array([b[0] - a[0], b[2] - a[2]])
        t /= np.linalg.norm(t)
        d = ray_hit(np.array([pts[i][0], pts[i][2]]), np.array([t[1], -t[0]]), fronts)
        if d is not None:
            hit[i] = d
    # ひと続きの範囲（周回の切れ目 0 をまたぐ。エリアのつなぎ目で当たらない3点までの切れ目はつなぐ）。両端に1点ずつ足す
    near = lambda k: any((k + d) % n in hit for d in range(-3, 4))
    start = next(k for k in sorted(hit) if not any((k - d) % n in hit for d in range(1, 4)))
    idx = [(start - 1) % n]
    k = start
    while near(k) and (k in hit or any((k + d) % n in hit for d in range(1, 4))):
        idx.append(k)
        k = (k + 1) % n
    idx.append(k)

    strip = Strip(pts, idx)
    stand_lat = fill([hit.get(i) for i in idx])
    wall_lat = smooth(fill([ray_hit(strip.p[j], strip.side[j], walls, 30) for j in range(len(idx))]))
    half = np.array([widths[i] / 2 for i in idx])
    return strip, idx, half, wall_lat, stand_lat, stand


def band(B, mat, strip, ground, l0, l1, lift=LIFT, along=4, step=2.0):
    """横 l0〜l1（点ごとの配列）の帯を、地形の面に沿わせて貼る（細かく分けて浮き・埋まりを防ぐ）。
    横の分け方は帯全体で同じにする。となりの帯と縦の分け方（along）をそろえると、境目の頂点がそろってすき間ができない"""
    m = len(strip.p)
    k = max(1, int(np.ceil(float(np.max(l1 - l0)) / step)))
    for j in range(m - 1):
        for a in range(along):
            t0, t1 = a / along, (a + 1) / along
            P = lambda t, lat: strip.p[j] * (1 - t) + strip.p[j + 1] * t + (strip.side[j] * (1 - t) + strip.side[j + 1] * t) * lat
            L = lambda t, l: l[j] * (1 - t) + l[j + 1] * t
            for c in range(k):
                f0, f1 = c / k, (c + 1) / k
                q = [P(t0, L(t0, l0) + (L(t0, l1) - L(t0, l0)) * f0), P(t0, L(t0, l0) + (L(t0, l1) - L(t0, l0)) * f1),
                     P(t1, L(t1, l0) + (L(t1, l1) - L(t1, l0)) * f1), P(t1, L(t1, l0) + (L(t1, l1) - L(t1, l0)) * f0)]
                q3 = [[x, float(ground.surface(x, z)) + lift, z] for x, z in q]
                B.quad(mat, *q3, [0, 1, 0])


def wall_and_fence(B, Bmesh, pts, ground, cells_track=signs.GARAGE_CELLS, cells_back=signs.GARAGE_CELLS, post_every=POST_EVERY):
    """壁（両面に看板）と、上の金網（支柱・折れた上の端・手すり）。pts＝壁の線（平面の点の列）。
    コースは線の進む向きの右（横の向きの −）にある前提（金網の上の端はそちらへ折れる）。
    cells_track・cells_back＝コース側・裏側の看板（signs のアトラスの番号の列。None なら看板なし）"""
    line = LineString(pts)
    L = line.length

    def frame(dist):
        """壁の線の上の dist(m) の位置・横の向き（スタンドの側）・地面の高さ"""
        x, z = line.interpolate(dist).coords[0]
        a = np.array(line.interpolate(max(0, dist - 1)).coords[0])
        b = np.array(line.interpolate(min(L, dist + 1)).coords[0])
        t = (b - a) / np.linalg.norm(b - a)
        side = np.array([t[1], -t[0]])
        return np.array([x, z]), side, float(ground.surface(x, z))

    # 壁：2m ごとに区切って（地面の上下に合わせる）
    k = max(1, int(np.ceil(L / 2)))
    for c in range(k):
        (pa, sa, ga), (pb, sb, gb) = frame(L * c / k), frame(L * (c + 1) / k)
        h = WALL_T / 2
        for sgn in (-1, 1):
            a, b = pa + sa * h * sgn, pb + sb * h * sgn
            B.quad("wall", [a[0], ga - 0.5, a[1]], [b[0], gb - 0.5, b[1]], [b[0], gb + WALL_TOP, b[1]], [a[0], ga + WALL_TOP, a[1]],
                   [sa[0] * sgn, 0, sa[1] * sgn])
        a0, a1, b0, b1 = pa - sa * h, pa + sa * h, pb - sb * h, pb + sb * h
        B.quad("wall", [a0[0], ga + WALL_TOP, a0[1]], [b0[0], gb + WALL_TOP, b0[1]], [b1[0], gb + WALL_TOP, b1[1]],
               [a1[0], ga + WALL_TOP, a1[1]], [0, 1, 0])
    # 端のふた
    for dist, sgn in ((0, -1), (L, 1)):
        p, s, g = frame(dist)
        t = np.array([-s[1], s[0]])
        a, b = p - s * WALL_T / 2, p + s * WALL_T / 2
        B.quad("wall", [a[0], g - 0.5, a[1]], [b[0], g - 0.5, b[1]], [b[0], g + WALL_TOP, b[1]], [a[0], g + WALL_TOP, a[1]],
               [t[0] * sgn, 0, t[1] * sgn])

    # 看板（コース側とスタンド側。となり合う看板の色が続かないように飛ばす）
    np_ = int(L // PANEL_LEN)
    pad = (L - np_ * PANEL_LEN) / 2
    for face, sgn, step, cells in (("track", -1, 5, cells_track), ("stand", 1, 7, cells_back)):
        if not cells:
            continue
        for c in range(np_):
            (pa, sa, ga), (pb, sb, gb) = frame(pad + c * PANEL_LEN + 0.1), frame(pad + (c + 1) * PANEL_LEN - 0.1)
            off = WALL_T / 2 + 0.02
            a, b = pa + sa * off * sgn, pb + sb * off * sgn
            nrm = np.array([sa[0] * sgn, 0, sa[1] * sgn])
            cell = cells[(c * step + (3 if face == "stand" else 0)) % len(cells)]
            B.textured_quad("signs", [a[0], ga + 0.15, a[1]], [b[0], gb + 0.15, b[1]], [b[0], gb + 0.95, b[1]],
                            [a[0], ga + 0.95, a[1]], signs.cell_uv(cell), nrm)

    # 支柱と金網
    k = max(1, int(round(L / post_every)))
    posts = [frame(L * c / k) for c in range(k + 1)]
    lean, rise = FENCE_LEAN
    for p, s, g in posts:
        B.box("post", [p[0], g + (WALL_TOP + FENCE_TOP) / 2, p[1]], (0.16, FENCE_TOP - WALL_TOP, 0.16), (s[1], -s[0]))
        # 上の折れた部分（コース側＝横の向きの逆へ）
        t = np.array([-s[1], s[0]])
        sq = lambda c: [c + t * dt + s * ds for dt, ds in ((-0.07, -0.07), (0.07, -0.07), (0.07, 0.07), (-0.07, 0.07))]
        lo = [[q[0], g + FENCE_TOP - 0.05, q[1]] for q in sq(p)]
        hi = [[q[0], g + FENCE_TOP + rise, q[1]] for q in sq(p - s * lean)]
        B.hexa("post", lo, hi)
    walked = 0.0
    for (pa, sa, ga), (pb, sb, gb) in zip(posts, posts[1:]):
        d = float(np.linalg.norm(pb - pa))
        u0, u1 = walked / 0.5, (walked + d) / 0.5
        walked += d
        # まっすぐな部分（壁の上から）と、折れた部分
        rows = (((pa, ga + WALL_TOP), (pb, gb + WALL_TOP), (pb, gb + FENCE_TOP), (pa, ga + FENCE_TOP)),
                ((pa, ga + FENCE_TOP), (pb, gb + FENCE_TOP), (pb - sb * lean, gb + FENCE_TOP + rise), (pa - sa * lean, ga + FENCE_TOP + rise)))
        v0 = 0.0
        for q in rows:
            h = float(np.hypot(np.linalg.norm(q[3][0] - q[0][0]), q[3][1] - q[0][1]))
            v1 = v0 + h / 0.5
            pts3 = [[c[0], y, c[1]] for c, y in q]
            Bmesh.textured_quad("mesh", *pts3, (u0, v0, u1, v1), [-sa[0], 0, -sa[1]])
            v0 = v1
        # 手すり（まっすぐな部分の上と、折れた先）
        for (ca, ya), (cb, yb) in (((pa, ga + FENCE_TOP), (pb, gb + FENCE_TOP)),
                                   ((pa - sa * lean, ga + FENCE_TOP + rise), (pb - sb * lean, gb + FENCE_TOP + rise))):
            m = (ca + cb) / 2
            dirv = (cb - ca) / d
            B.box("steel", [m[0], (ya + yb) / 2, m[1]], (d, 0.08, 0.08), dirv)
    return line


def stand_parapet(B, stand, ground):
    """V1 の最前列の前の腰壁（stands.js と同じ位置）に看板の帯と、上に手すり"""
    pitch, depth = 0.5, 0.8
    k = 0
    for sec in stand["sections"]:
        o = np.array(sec["origin"])[[0, 2]]
        u, v = np.array(sec["u"]), np.array(sec["v"])
        n = sec["rowSeats"][0]
        a0 = sec["rowStart"][0] - 0.2
        a1 = sec["rowStart"][0] + n * pitch + 0.2
        top = min(sec["rowTops"][0]) + 0.6
        # 腰壁の前の面（stands.js：奥行き 0.3、v＝-0.3〜0、左右に 0.2 ずつはみ出す）
        e0, e1 = a0 - 0.2, a1 + 0.2
        face = lambda a: o + u * a - v * 0.32
        L = e1 - e0
        m = max(1, int(round(L / PANEL_LEN)))
        nrm = [-v[0], 0, -v[1]]
        for c in range(m):
            pa, pb = face(e0 + L * c / m + 0.05), face(e0 + L * (c + 1) / m - 0.05)
            cell = signs.BANNER_CELLS[k % len(signs.BANNER_CELLS)] if k % 2 else signs.GARAGE_CELLS[(k * 3 + 1) % len(signs.GARAGE_CELLS)]
            k += 1
            B.textured_quad("signs", [pa[0], top - 1.0, pa[1]], [pb[0], top - 1.0, pb[1]], [pb[0], top - 0.15, pb[1]],
                            [pa[0], top - 0.15, pa[1]], signs.cell_uv(cell), nrm)
        # 手すり（写真：銀色の管。柱と、上と真ん中の横の棒）
        r = o - v * 0.15
        B.railing("steel", r + u * e0, r + u * e1, top, top, height=RAIL_H, every=RAIL_EVERY, rails=(RAIL_H / 2, RAIL_H))


def build():
    strip, idx, half, wall_lat, stand_lat, stand = measure()
    ground = Ground()
    B, Bmesh = Builder(up=("runoff", "grass", "walk", "road", "line")), Builder()
    # 地面：舗装の帯・芝生・壁の後ろの道（白線）・歩道
    paved = half + np.minimum(PAVED, (wall_lat - WALL_T / 2 - half) * 0.45)
    band(B, "runoff", strip, ground, half, paved, along=2)
    band(B, "grass", strip, ground, paved, wall_lat - WALL_T / 2, along=2)
    road0, road1 = wall_lat + WALL_T / 2 + ROAD_GAP, stand_lat - WALK
    band(B, "walk", strip, ground, wall_lat + WALL_T / 2, road0)
    band(B, "road", strip, ground, road0, road1)
    band(B, "walk", strip, ground, road1, stand_lat + 0.4, step=0.8)   # スタンドの前は地面が上がるので細かく。腰壁の下まで
    for l0, l1 in ((road0 + 0.15, road0 + 0.3), (road1 - 0.3, road1 - 0.15)):   # 道の両端の白線（幅15cm）
        band(B, "line", strip, ground, l0, l1, lift=LIFT + 0.02)
    line = wall_and_fence(B, Bmesh, strip.at(wall_lat), ground)
    stand_parapet(B, stand, ground)

    # 自動の金網を隠す範囲：最初と最後の点の少し内側から（その外の区間は自動の金網のまま）
    p0 = strip.p[0] * 0.75 + strip.p[1] * 0.25
    p1 = strip.p[-1] * 0.75 + strip.p[-2] * 0.25
    s0, s1 = strip.side[0], strip.side[-1]
    inner = [strip.p[j] + strip.side[j] * (half[j] + 1.0) for j in range(1, len(idx) - 1)]
    outer = [strip.p[j] + strip.side[j] * (stand_lat[j] - 0.5) for j in range(1, len(idx) - 1)]
    ring = [p0 + s0 * (half[0] + 1.0), *inner, p1 + s1 * (half[-1] + 1.0), p1 + s1 * (stand_lat[-1] - 0.5), *outer[::-1],
            p0 + s0 * (stand_lat[0] - 0.5)]

    glb = Glb()
    mats = {k: glb.material(k, srgb_to_linear(c), metallic=m, roughness=r) for k, (c, m, r) in COLORS.items()}
    atlas, _ = signs.atlas_jpeg()
    mats["signs"] = glb.material("signs", image=atlas, roughness=0.6, unlit=False)
    mats["mesh"] = glb.material("mesh", image=chain_link_png(), mime="image/png", alpha="BLEND", double=True,
                                metallic=0.3, roughness=0.6, unlit=False)
    counts = {}
    for name, b, extras in (("front", B, None), ("fence-mesh", Bmesh, {"noAO": True})):
        for k, v in b.triangle_count().items():
            counts[k] = counts.get(k, 0) + v
        b.rename(mats)
        b.to_glb(glb, name, extras)
    info = {"length": line.length, "wall": (wall_lat.min(), wall_lat.max()), "stand": (stand_lat.min(), stand_lat.max()),
            "points": (idx[0], idx[-1])}
    return glb, counts, [[round(float(x), 2), round(float(z), 2)] for x, z in ring], info


def register(ring):
    path = C.OUT / "models" / "models.json"
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"models": []}
    entry = {"id": MODEL_ID, "name": NAME, "file": f"{MODEL_ID}.glb", "replacesFence": ring}
    old = next((m for m in data["models"] if m["id"] == MODEL_ID), None)
    if old:
        entry = {**old, **entry}
    data["models"] = [m for m in data["models"] if m["id"] != MODEL_ID] + [entry]
    # replacesFence の点は1行に（ファイルが縦に長くならないように）
    text = json.dumps(data, ensure_ascii=False, indent=2)
    text = text.replace(json.dumps(ring, ensure_ascii=False, indent=2).replace("\n", "\n      "),
                        json.dumps(ring, ensure_ascii=False))
    path.write_text(text + "\n", encoding="utf-8")


def main():
    glb, counts, ring, info = build()
    out = C.OUT / "models" / f"{MODEL_ID}.glb"
    out.parent.mkdir(parents=True, exist_ok=True)
    glb.write(out)
    register(ring)
    print(f"{NAME}: 三角形 {sum(counts.values())}（{', '.join(f'{k} {v}' for k, v in counts.items())}）")
    print(f"長さ {info['length']:.0f}m  壁 {info['wall'][0]:.1f}〜{info['wall'][1]:.1f}m  スタンド {info['stand'][0]:.1f}〜{info['stand'][1]:.1f}m"
          f"（中心線から）  点 {info['points']}  {out}  {out.stat().st_size // 1024}KB")


if __name__ == "__main__":
    main()
