"""⑫ ピットビルのモデル：OSM の輪郭・航空写真・標高と、ホームストレートの写真から、形を作って .glb に書き出す。

  python model_pit.py   # → web/assets/models/pit-building.glb、models.json に登録（今の箱と差し替わる）

写真から読み取った作り（ピットレーン側、下から）：
  1階 … ガレージの口（中は暗い）と白い柱。口の上に看板の帯（2〜3ガレージごとに色の違う看板）
  2階 … 奥に下がったガラスの部屋。手前にバルコニーと、横断幕の付いた手すり
  3階 … 屋根の下の観客席（奥に向かって段々に上がる、暗い色の座席）。細い柱で支えた薄い白い屋根
  屋上 … ところどころに白い箱、大きな映像の画面（柱の上）
  南東の端（1コーナー側）… 2・3階が全部ガラスの棟（端は丸い）、屋上に大きな看板の付いた白い箱
寸法（階の高さ・座席の段など）は写真からの目分量。看板の名前はすべて架空（signs.py）。

地面がコースに沿って約10m下っているので、長さ方向に SECTIONS 個の区画に分け、区画ごとに段をつける
（航空写真でも屋根が区画に分かれて見える）。
"""
import json

import numpy as np
import shapely
from shapely.geometry import LineString, Polygon

import config as C
import ortho
import signs
from blender_ref import Ground
from glb import Builder, Glb, polygon, srgb_to_linear

BUILDING_NAME = "ピットビル"
MODEL_ID = "pit-building"
SECTIONS = 8           # 長さ方向の区画の数（屋根の段）
GLASS_SECTION = SECTIONS - 1   # 南東の端（1コーナー側）の、2・3階が全部ガラスの区画
MAIN_DEPTH = 24.0      # ピットレーン側から何mまでが3階建てか（その奥は2階建ての低い棟）
GARAGE = 6.6           # ガレージ1つの間口のめやす(m)
SIGN_GROUP = 3         # 看板1枚あたりのガレージの数

# 区画の地面（ピットレーンの路面）からの高さ(m)
OPENING = 4.2          # ガレージの口の上端
FASCIA = (4.2, 5.6)    # 看板の帯
SLAB2 = (5.6, 6.0)     # 2階の床（バルコニー）
F2 = (6.0, 9.0)        # 2階
SLAB3 = (9.0, 9.6)     # 3階の床
TERRACE = 9.6          # 3階（観客席）の床
BODY_TOP = 14.6        # 本体の屋上
CANOPY = (14.6, 15.0)  # 観客席の屋根
ANNEX_TOP = 9.6        # パドック側の低い棟の屋上

# ピットレーン側の面からの奥行き(m)。この線より奥が、その階の本体の壁
INSET_GF = 0.6         # 1階（ガレージの奥の壁）
INSET_F2 = 1.4         # 2階（ガラスの部屋）
INSET_F3 = 6.9         # 3階（観客席の奥の部屋）
SEAT_ROWS, SEAT_DEPTH, SEAT_RISE = 6, 0.9, 0.35

# 画面の色・金属らしさ・ざらつき（屋根は航空写真から）。
# サイトには映り込み（環境マップ）が無いので、金属らしさを上げると黒くつぶれる。ガラスも低めにしておく
COLORS = {
    "wall": ("#e9d9bd", 0.0, 0.85),       # 壁・柱・ひさし（白からあたたかいクリーム色へ）
    "concrete": ("#d4d7d6", 0.0, 0.9),
    "seat": ("#3d434a", 0.0, 0.6),
    "glass": ("#6c8593", 0.15, 0.2),
    "frame": ("#cfd3d5", 0.1, 0.5),
    "dark": ("#2a2e32", 0.0, 0.6),
    "equip": ("#a3a9ac", 0.0, 0.7),
}


class Frame:
    """ピットレーン側の線に沿った座標：s＝長さ方向（北西→南東）、d＝ピットレーン側の面から奥へ"""

    def __init__(self, facade, n_in):
        self.o = facade[0]
        self.t = (facade[-1] - facade[0]) / np.linalg.norm(facade[-1] - facade[0])
        self.n = np.asarray(n_in) / np.linalg.norm(n_in)

    def s(self, p):
        return (np.asarray(p) - self.o) @ self.t

    def band(self, s0, s1, d0=-60, d1=120):
        o, t, n = self.o, self.t, self.n
        return Polygon([o + t * s0 + n * d0, o + t * s1 + n * d0, o + t * s1 + n * d1, o + t * s0 + n * d1])


def edges(poly):
    for pg in getattr(poly, "geoms", [poly]):
        if pg.is_empty:
            continue
        pg = shapely.orient_polygons(pg)
        pts = np.array(pg.exterior.coords)[:-1]
        for k in range(len(pts)):
            a, b = pts[k], pts[(k + 1) % len(pts)]
            if np.linalg.norm(b - a) > 1e-6:
                yield a, b


def window_bands(B, poly, base, levels):
    """多角形の外周の辺に、横長の窓の帯。levels＝[(下, 上, この辺に付けるか(中点)), …]"""
    for a, b in edges(poly):
        L = np.linalg.norm(b - a)
        if L < 1.6:
            continue
        u = (b - a) / L
        out = np.array([u[1], -u[0]])            # 反時計回りの外周の外向き
        m = (a + b) / 2
        mid = m + out * 0.04
        for lo, hi, ok in levels:
            if ok(m):
                B.box("glass", [mid[0], base + (lo + hi) / 2, mid[1]], (L - 0.6, hi - lo, 0.08), u)


class PitSide:
    """ピットレーン側の面。区画ごと・輪郭の辺ごとに呼ぶ（北西から順に呼ぶと、看板の並びが続く）"""

    def __init__(self, B, frame, ground):
        self.B, self.frame, self.ground = B, frame, ground
        self.garage = 0          # ここまでに並べたガレージの数（看板の割り当てに使う）
        self.posts = set()       # 同じ位置に柱を2本作らない

    def piece(self, seg, s0, s1, base, glass_section):
        B, frame = self.B, self.frame
        a, b = np.array(seg["a"]), np.array(seg["b"])
        out = np.array(seg["normal"])            # ピットレーンの方
        L = np.linalg.norm(b - a)
        u = (b - a) / L
        k = u @ frame.t
        u0 = np.clip((s0 - frame.s(a)) / k, 0, L)
        u1 = np.clip((s1 - frame.s(a)) / k, 0, L)
        if u1 - u0 < 1.0:
            return
        l = u1 - u0
        n = max(1, int(round(l / GARAGE)))
        step = l / n
        at = lambda uu, d: a + u * uu - out * d      # d＞0 で建物の中へ
        mid = (u0 + u1) / 2
        nrm3 = np.array([out[0], 0, out[1]])

        def strip(mat, y0, y1, d0, d1, c0=u0, c1=u1):
            p = at((c0 + c1) / 2, (d0 + d1) / 2)
            B.box(mat, [p[0], base + (y0 + y1) / 2, p[1]], (c1 - c0, y1 - y0, d1 - d0), u)

        def sign(cell, c0, c1, y0, y1, d):
            """前の面に看板の画像を貼る（d＝貼る面の奥行き。少しだけ手前に浮かせる）"""
            pa, pb = at(c0, d - 0.01), at(c1, d - 0.01)
            B.textured_quad("signs", [pa[0], base + y0, pa[1]], [pb[0], base + y0, pb[1]],
                            [pb[0], base + y1, pb[1]], [pa[0], base + y1, pa[1]], signs.cell_uv(cell), nrm3)

        def post(uu, d, y0, y1, w, mat="wall"):
            p = at(uu, d)
            key = (round(p[0], 1), round(p[1], 1), round(y1, 1))
            if key in self.posts:
                return
            self.posts.add(key)
            B.box(mat, [p[0], (y0 + y1) / 2, p[1]], (w, y1 - y0, w), u, "nobottom")

        # ── 1階：ガレージの口と柱（その場所の地面から）──
        for i in range(n + 1):
            g = float(self.ground.at(*at(u0 + i * step, -2.0)))
            post(u0 + i * step, 0.4, g - 0.5, base + FASCIA[0], 0.8)
        for i in range(n):
            uu = u0 + (i + 0.5) * step
            g = float(self.ground.at(*at(uu, -2.0)))
            top = max(base + OPENING, g + 2.6)
            p = at(uu, 0.55)
            B.box("dark", [p[0], (g - 0.3 + top) / 2, p[1]], (step - 0.8, top - g + 0.3, 0.1), u, "nobottom")

        # ── 看板の帯：ガレージ SIGN_GROUP 個ごとに1枚 ──
        strip("wall", FASCIA[0], FASCIA[1], -0.15, INSET_GF)
        groups = {}
        for i in range(n):
            groups.setdefault((self.garage + i) // SIGN_GROUP, []).append(i)
        for gid, idx in groups.items():
            c0, c1 = u0 + idx[0] * step + 0.2, u0 + (idx[-1] + 1) * step - 0.2
            cell = signs.GARAGE_CELLS[(gid * 5) % len(signs.GARAGE_CELLS)]   # となりと同じ色が続かないように飛ばす
            sign(cell, c0, c1, FASCIA[0] + 0.15, FASCIA[1] - 0.15, -0.15)
        self.garage += n

        # ── 2階：バルコニー・横断幕の手すり・ガラスの部屋 ──
        strip("wall", SLAB2[0], SLAB2[1], -0.8, INSET_F2)
        strip("wall", SLAB2[1], SLAB2[1] + 1.0, -0.8, -0.6)
        for j in range(0, n, 2):                 # 横断幕：ガレージ2つごと
            c0, c1 = u0 + j * step + 0.3, u0 + min(j + 2, n) * step - 0.3
            cell = signs.BANNER_CELLS[((self.garage - n + j) // 2) % len(signs.BANNER_CELLS)]
            sign(cell, c0, c1, SLAB2[1] + 0.15, SLAB2[1] + 0.85, -0.8)
        self.glass_wall(strip, at, u0, n, step, F2, INSET_F2, base)
        strip("wall", SLAB3[0], SLAB3[1], -0.3, INSET_F2)

        if glass_section:
            # ── 南東の端：3階も全部ガラス、屋根は短いひさし ──
            self.glass_wall(strip, at, u0, n, step, (TERRACE + 0.2, BODY_TOP - 0.3), INSET_F2, base)
            strip("wall", CANOPY[0], CANOPY[1], -1.5, INSET_F2 + 0.3)
            return

        # ── 3階：観客席（奥に向かって段々に上がる）・手すり・奥のガラス・柱・屋根 ──
        strip("wall", TERRACE, TERRACE + 1.1, -0.3, -0.1)
        for r in range(SEAT_ROWS):
            d0 = 0.6 + r * SEAT_DEPTH
            top = TERRACE + SEAT_RISE * (r + 1)
            strip("concrete", TERRACE, top, d0, d0 + SEAT_DEPTH)
            strip("seat", top, top + 0.45, d0 + SEAT_DEPTH - 0.35, d0 + SEAT_DEPTH - 0.1)   # 座席の背もたれの列
        strip("glass", TERRACE + 0.3 + SEAT_RISE * SEAT_ROWS, BODY_TOP - 0.3, INSET_F3 - 0.1, INSET_F3)
        for i in range(0, n + 1, 2):             # 屋根の柱：ガレージ2つごと
            post(u0 + i * step, -1.0, base + TERRACE, base + CANOPY[0], 0.35)
        strip("wall", CANOPY[0], CANOPY[1], -1.5, INSET_F3 + 0.3)

    def glass_wall(self, strip, at, u0, n, step, level, inset, base):
        lo, hi = level
        strip("glass", lo, hi, inset - 0.1, inset)
        for i in range(2 * n + 1):               # 縦の桟
            p = at(u0 + i * step / 2, inset - 0.15)
            self.B.box("frame", [p[0], base + (lo + hi) / 2, p[1]], (0.18, hi - lo, 0.25), self.frame_u(at))

    def frame_u(self, at):
        d = at(1.0, 0) - at(0.0, 0)
        return d / np.linalg.norm(d)


def roof_items(B, main_piece, frame, s0, s1, base, k):
    """屋上：白い箱・空調などの設備・映像の画面・南東の端の看板の付いた箱"""
    u, nn = frame.t, frame.n
    nrm3 = np.array([-nn[0], 0, -nn[1]])         # ピットレーンの方を向く
    top = base + BODY_TOP

    def at(f, d):
        return frame.o + u * (s0 + (s1 - s0) * f) + nn * d

    def fits(p, w, dep):
        foot = Polygon([p + u * w / 2 * sx + nn * dep / 2 * sy for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
        return main_piece.contains(foot)

    def block(mat, f, d, size, y0=top):
        p = at(f, d)
        if fits(p, size[0], size[2]):
            B.box(mat, [p[0], y0 + size[1] / 2, p[1]], size, u, "nobottom")
            return p
        return None

    if k == GLASS_SECTION:
        p = block("wall", 0.5, 10.0, (min(24.0, (s1 - s0) * 0.6), 5.0, 14.0))
        if p is not None:   # 白い箱の正面の大きな看板（架空の名前）
            c = p - nn * 7.02
            w = min(20.0, (s1 - s0) * 0.5)
            a, b = c - u * w / 2, c + u * w / 2
            y0 = top + 2.6
            B.textured_quad("signs", [a[0], y0, a[1]], [b[0], y0, b[1]], [b[0], y0 + 1.6, b[1]], [a[0], y0 + 1.6, a[1]],
                            signs.cell_uv(signs.GARAGE_CELLS[0]), nrm3)
        return
    for f in (0.3, 0.7):                         # 空調などの設備（パドック寄り）
        block("equip", f, 18.5, (6.0, 2.2, 3.5))
    if k % 2 == 0:
        block("wall", 0.5, 12.0, (10.0, 3.5, 6.0))   # 白い箱（屋上の部屋）
    if k in (2, 5):                              # 映像の画面：柱2本の上に、ピットレーンの方を向けて
        c = at(0.5, 11.0)
        y0 = top + 7.0
        for sx in (-1, 1):
            q = c + u * 4.0 * sx
            B.box("dark", [q[0], (top + y0) / 2, q[1]], (0.9, y0 - top, 0.9), u, "nobottom")
        B.box("dark", [c[0], y0 + 3.75, c[1]], (13.0, 7.5, 0.8), u)
        f = c - nn * 0.41
        a, b = f - u * 6.0, f + u * 6.0
        B.quad("screen", [a[0], y0 + 0.5, a[1]], [b[0], y0 + 0.5, b[1]], [b[0], y0 + 7.0, b[1]], [a[0], y0 + 7.0, a[1]], nrm3)
        a, b = f - u * 4.0, f + u * 4.0
        B.textured_quad("signs", [a[0], y0 + 7.6, a[1]], [b[0], y0 + 7.6, b[1]], [b[0], y0 + 8.4, b[1]], [a[0], y0 + 8.4, a[1]],
                        signs.cell_uv(signs.GARAGE_CELLS[3 if k == 2 else 9]), nrm3)
        B.box("dark", [c[0], y0 + 8.0, c[1]], (8.4, 1.0, 0.6), u)


def build():
    st = json.loads((C.OUT / "structures.json").read_text(encoding="utf-8"))
    pit = next(b for b in st["buildings"] if b["name"] == BUILDING_NAME and b["kind"] == "pit")
    footprint = polygon(pit["footprint"])
    segs = pit["garages"]
    facade = np.array([segs[0]["a"]] + [s["b"] for s in segs])
    frame = Frame(facade, -np.mean([s["normal"] for s in segs], axis=0))
    ground, photo = Ground(), ortho.load()
    t = frame.t

    line = LineString([facade[0] - t * 15, *facade, facade[-1] + t * 15])   # 両端の丸い所まで届くように延ばす
    strip = lambda d: line.buffer(d, cap_style="flat")
    deep = strip(MAIN_DEPTH)
    main = footprint.intersection(deep)
    annex = footprint.difference(deep)
    depth_of = lambda p: line.distance(shapely.Point(p))
    on_footprint = lambda p: footprint.exterior.distance(shapely.Point(p)) < 0.05

    ss = [frame.s(p) for p in np.array(footprint.exterior.coords)]
    cuts = np.linspace(min(ss), max(ss), SECTIONS + 1)

    B = Builder()
    side = PitSide(B, frame, ground)
    for k in range(SECTIONS):
        s0, s1 = cuts[k], cuts[k + 1]
        band = frame.band(s0, s1)
        mid = frame.o + t * (s0 + s1) / 2
        base = float(ground.at(*(mid - frame.n * 2.0)))        # 区画の真ん中の、ピットレーンの路面の高さ
        glass = k == GLASS_SECTION
        m = main.intersection(band)
        an = annex.intersection(band)
        if not m.is_empty:
            pts = np.vstack([np.array(pg.exterior.coords) for pg in getattr(m, "geoms", [m]) if not pg.is_empty])
            floor = float(ground.at(pts[:, 0], pts[:, 1]).min()) - 1.0
            inset3 = INSET_F2 if glass else INSET_F3
            # 階ごとに、ピットレーン側の壁の位置が違う本体
            B.prism("wall", "wall", m.difference(strip(INSET_GF)), floor, base + SLAB2[0])
            B.prism("wall", "wall", m.difference(strip(INSET_F2)), base + SLAB2[0], base + TERRACE)
            B.prism("wall", "roof", m.difference(strip(inset3)), base + TERRACE, base + BODY_TOP)
            f3 = (TERRACE + 0.2, BODY_TOP - 0.3) if glass else (10.4, 13.8)
            window_bands(B, m, base, [
                (1.4, 3.8, lambda p: on_footprint(p) and depth_of(p) > INSET_GF + 0.5),
                ((F2[0], F2[1]) if glass else (6.4, 8.6)) + (lambda p: on_footprint(p) and depth_of(p) > INSET_F2 + 0.5,),
                f3 + (lambda p: on_footprint(p) and depth_of(p) > inset3 + 0.5,),
            ])
            if not an.is_empty:   # 低い棟の屋上より上に出ている境目の壁にも3階の窓
                window_bands(B, m, base, [(10.4, 13.8, lambda p: abs(depth_of(p) - MAIN_DEPTH) < 0.05)])
            roof_items(B, m, frame, s0, s1, base, k)
        if not an.is_empty:
            pts = np.vstack([np.array(pg.exterior.coords) for pg in getattr(an, "geoms", [an]) if not pg.is_empty])
            floor = float(ground.at(pts[:, 0], pts[:, 1]).min()) - 1.0
            B.prism("wall", "roof_annex", an, floor, base + ANNEX_TOP)
            window_bands(B, an, base, [(1.4, 3.8, on_footprint), (6.4, 8.6, on_footprint)])
        for seg in segs:
            side.piece(seg, s0, s1, base, glass)

    def roof_hex(poly, fallback):
        if photo is None:
            return fallback
        cols = [photo.roof_color(np.array(pg.exterior.coords)[:-1]) for pg in getattr(poly, "geoms", [poly]) if pg.area > 50]
        cols = [c for c in cols if c]
        if not cols:
            return fallback
        rgb = np.median([[int(c[i:i + 2], 16) for i in (1, 3, 5)] for c in cols], axis=0)
        return "#" + "".join(f"{int(v):02x}" for v in rgb)

    glb = Glb()
    mats = {name: glb.material(name, srgb_to_linear(c), metallic=m, roughness=r) for name, (c, m, r) in COLORS.items()}
    roofs = ("#3f8f7a", "#4f7fb0")   # 屋根は色つき（本館：緑、別棟：青。写真の色は使わない）
    mats["roof"] = glb.material("roof", srgb_to_linear(roofs[0]), roughness=0.8)
    mats["roof_annex"] = glb.material("roof_annex", srgb_to_linear(roofs[1]), roughness=0.8)
    mats["screen"] = glb.material("screen", srgb_to_linear("#1f2a35"), roughness=0.3)
    atlas, _ = signs.atlas_jpeg()
    mats["signs"] = glb.material("signs", image=atlas, roughness=0.6, unlit=False)
    used = set(B.tris) | set(B.uv_tris)
    counts = {name: B.triangle_count().get(name, 0) for name in mats if name in used}
    B.rename(mats)
    B.to_glb(glb, BUILDING_NAME, extras={"replaces": [str(pit["id"])]})
    return glb, pit, counts, roofs


def register(pit_id):
    """models.json にこのモデルを載せる（同じ id があれば置き換え）"""
    path = C.OUT / "models" / "models.json"
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"models": []}
    entry = {"id": MODEL_ID, "name": BUILDING_NAME, "file": f"{MODEL_ID}.glb", "replaces": [str(pit_id)]}
    old = next((m for m in data["models"] if m["id"] == MODEL_ID), None)
    if old:   # 手で足した設定（near など）は残す
        entry = {**old, **entry}
    data["models"] = [m for m in data["models"] if m["id"] != MODEL_ID] + [entry]
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main():
    glb, pit, counts, roofs = build()
    out = C.OUT / "models" / f"{MODEL_ID}.glb"
    out.parent.mkdir(parents=True, exist_ok=True)
    glb.write(out)
    register(pit["id"])
    print(f"{BUILDING_NAME}: 三角形 {sum(counts.values())}（{', '.join(f'{k} {v}' for k, v in counts.items())}）")
    print(f"材質 {len(counts)}  屋根の色 {roofs[0]}（低い棟 {roofs[1]}）  {out}  {out.stat().st_size // 1024}KB")


if __name__ == "__main__":
    main()
