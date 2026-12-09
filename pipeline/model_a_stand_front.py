"""⑰ A席の前（コースとスタンドの間）：ガードレール・金網・通路・スタンドの前の柵。.glb に書き出す。

  python model_a_stand_front.py   # → web/assets/models/a-stand-front.glb、models.json に登録

写真・航空写真から（中心線の点 16〜90 のスタンドの側。横の距離はコースの中心線から）：
  コースの縁（7.5m）〜 芝生（model_pit_exit.py の芝生のまま）
  約14.5m … 2段のガードレール（コース側）
  約15m   … 金網（濃い緑の支柱。ときどき通路の側へ斜めの支え）。OSM の壁の位置
  約15.6〜20.3m … アスファルトの通路
  A1 の前 … スタンドの最前列の前の腰壁の上に、緑の柱の柵（網を張った板）
  A1 の無い所 … 通路の外の端に低い柵、その先に少し芝生
この範囲の自動の金網・OSM の壁・道路（structures.js・surroundings.js）は models.json の replacesFence で隠す。
カメラが近いときだけ読む・見せる（near）。遠くでは今までの自動の金網のまま。
"""
import json

import numpy as np
from shapely.geometry import LineString, Polygon

import config as C
from blender_ref import Ground
from glb import Builder, Glb, srgb_to_linear
from model_pit_exit import measure
from model_stand_front import LIFT, WALL_T, band, chain_link_png, fill, ray_hit

MODEL_ID = "a-stand-front"
NAME = "A席の前（ガードレール・金網・通路・柵）"
STAND = "A1"
NEAR = 700                  # カメラがこの距離(m)より近いときだけ見せる
GUARD_OFF = 0.55            # ガードレールの位置：金網からコース側へ
GUARD_RAILS = ((0.40, 0.70), (0.75, 1.05))   # ガードレールの2段（地面からの下端・上端）
GUARD_POST_EVERY = 2.0
FENCE_H = 3.4               # 金網の高さ
POST_EVERY = 4.0            # 金網の支柱の間隔
BRACE_EVERY = 5             # 斜めの支えを付ける支柱（何本ごと）
PATH_GAP = 0.6              # 金網から通路の端まで（土台のコンクリート）
PATH_W = 4.8                # 通路の幅（スタンドの前ではスタンドまで）
LOW_H = 1.2                 # 通路の外の低い柵の高さ
RAIL_H = 1.0                # スタンドの腰壁の上の柵の高さ

COLORS = {
    "concrete": ("#b9bcb7", 0.0, 0.95),
    "path": ("#5d6266", 0.0, 0.95),
    "grass": ("#7d9850", 0.0, 1.0),
    "guard": ("#c9cdcf", 0.5, 0.35),
    "post": ("#2d4a3c", 0.2, 0.6),          # 金網の支柱・手すり（濃い緑）
    "galv": ("#aeb4b7", 0.5, 0.45),         # 低い柵（亜鉛めっき）
    "rail": ("#3f9470", 0.1, 0.55),         # スタンドの前の柵の柱（緑）
}


def frames(line, every, ground):
    """線の上に every(m) おきの点：位置・横の向き（線の進む向きの左）・地面の高さ"""
    L = line.length
    k = max(1, int(round(L / every)))
    out = []
    for c in range(k + 1):
        d = L * c / k
        p = np.array(line.interpolate(d).coords[0])
        a = np.array(line.interpolate(max(0, d - 1)).coords[0])
        b = np.array(line.interpolate(min(L, d + 1)).coords[0])
        t = (b - a) / np.linalg.norm(b - a)
        out.append((p, np.array([t[1], -t[0]]), float(ground.surface(*p))))
    return out


def bar(B, mat, a, b, ya, yb, y0, y1, t, closed=True):
    """平面の a→b に立つ板（厚さ t）。足もとの高さ ya→yb、下端 y0・上端 y1（足もとから）。
    closed=False なら表・裏・上の面だけ（つながった棒の、見えない端と下の面を省く）"""
    d = b - a
    w = np.array([-d[1], d[0]]) / np.linalg.norm(d) * t / 2
    q = lambda p, y: [[p[0] - w[0], y, p[1] - w[1]], [p[0] + w[0], y, p[1] + w[1]]]
    if closed:
        B.hexa(mat, q(a, ya + y0) + q(b, yb + y0)[::-1], q(a, ya + y1) + q(b, yb + y1)[::-1])
        return
    (a0, a1), (b0, b1) = q(a, 0), q(b, 0)
    up = lambda p, y: [p[0], y, p[2]]
    n = [w[0], 0, w[1]]
    B.quad(mat, up(a1, ya + y0), up(b1, yb + y0), up(b1, yb + y1), up(a1, ya + y1), n)
    B.quad(mat, up(a0, ya + y0), up(b0, yb + y0), up(b0, yb + y1), up(a0, ya + y1), [-v for v in n])
    B.quad(mat, up(a0, ya + y1), up(b0, yb + y1), up(b1, yb + y1), up(a1, ya + y1), [0, 1, 0])


def mesh_panel(Bmesh, pa, pb, ga, gb, y0, y1, walked, out):
    """金網の面（0.5m の網目）。walked＝線の始めからの長さ（網目をつなげる）"""
    d = float(np.linalg.norm(pb - pa))
    u0, u1 = walked / 0.5, (walked + d) / 0.5
    Bmesh.textured_quad("mesh", [pa[0], ga + y0, pa[1]], [pb[0], gb + y0, pb[1]], [pb[0], gb + y1, pb[1]], [pa[0], ga + y1, pa[1]],
                        (u0, 0.0, u1, (y1 - y0) / 0.5), [out[0], 0, out[1]])
    return walked + d


def guardrail(B, line, ground):
    fr = frames(line, GUARD_POST_EVERY, ground)
    for p, s, g in fr:
        B.box("guard", [p[0] + s[0] * 0.12, g + 0.5, p[1] + s[1] * 0.12], (0.1, 1.0, 0.1), (s[1], -s[0]), "nobottom")
    for (pa, sa, ga), (pb, sb, gb) in zip(fr, fr[1:]):
        for y0, y1 in GUARD_RAILS:
            bar(B, "guard", pa, pb, ga, gb, y0, y1, 0.08, closed=False)


def catch_fence(B, Bmesh, line, ground):
    """金網：濃い緑の支柱・上の手すり・網。BRACE_EVERY 本ごとに通路の側へ斜めの支え"""
    fr = frames(line, POST_EVERY, ground)
    for k, (p, s, g) in enumerate(fr):
        B.box("post", [p[0], g + FENCE_H / 2, p[1]], (0.1, FENCE_H, 0.1), (s[1], -s[0]), "nobottom")
        if k % BRACE_EVERY == 2:
            top, foot = p, p + s * 1.6
            sq = lambda c, y: [[c[0] + dx, y, c[1] + dz] for dx, dz in ((-0.04, -0.04), (0.04, -0.04), (0.04, 0.04), (-0.04, 0.04))]
            B.hexa("post", sq(foot, float(ground.surface(*foot)) - 0.1), sq(top, g + FENCE_H * 0.72))
    walked = 0.0
    for (pa, sa, ga), (pb, sb, gb) in zip(fr, fr[1:]):
        walked = mesh_panel(Bmesh, pa, pb, ga, gb, 0.05, FENCE_H - 0.05, walked, -sa)
        bar(B, "post", pa, pb, ga, gb, FENCE_H - 0.06, FENCE_H, 0.06, closed=False)


def low_fence(B, Bmesh, line, ground, height, post_mat, every=2.5):
    """低い柵：柱・上と下の横の棒・網"""
    fr = frames(line, every, ground)
    for p, s, g in fr:
        B.box(post_mat, [p[0], g + height / 2, p[1]], (0.06, height, 0.06), (s[1], -s[0]), "nobottom")
    walked = 0.0
    for (pa, sa, ga), (pb, sb, gb) in zip(fr, fr[1:]):
        walked = mesh_panel(Bmesh, pa, pb, ga, gb, 0.08, height - 0.04, walked, -sa)
        for y in (0.05, height - 0.03):
            bar(B, "galv", pa, pb, ga, gb, y - 0.025, y + 0.025, 0.05, closed=False)


def stand_rail(B, Bmesh, stand, spec):
    """スタンドの最前列の前の腰壁（stands.js と同じ位置・高さ）の上の柵"""
    for sec in stand["sections"]:
        o = np.array(sec["origin"])[[0, 2]]
        u, v = np.array(sec["u"]), np.array(sec["v"])
        n = sec["rowSeats"][0]
        a0 = sec["rowStart"][0] - 0.2
        a1 = sec["rowStart"][0] + n * spec["seatPitch"] + 0.2
        top = min(sec["rowTops"][0]) + 0.6
        pa, pb = o + u * (a0 - 0.2) - v * 0.15, o + u * (a1 + 0.2) - v * 0.15
        L = float(np.linalg.norm(pb - pa))
        k = max(1, int(round(L / 2.0)))
        walked = 0.0
        for c in range(k + 1):
            p = pa + (pb - pa) * c / k
            B.box("rail", [p[0], top + RAIL_H / 2, p[1]], (0.07, RAIL_H, 0.07), u, "nobottom")
            if c < k:
                q = pa + (pb - pa) * (c + 1) / k
                walked = mesh_panel(Bmesh, p, q, top, top, 0.1, RAIL_H - 0.05, walked, -v)
        for y in (0.08, RAIL_H):
            bar(B, "rail", pa, pb, top, top, y - 0.03, y + 0.03, 0.06)


def build():
    strip, idx, half, wall, _, _ = measure()
    ground = Ground()
    stands = {s["id"]: s for s in json.loads((C.OUT / "stands.json").read_text(encoding="utf-8"))}
    spec = json.loads((C.OUT / "scene.json").read_text(encoding="utf-8"))["seatSpec"]
    stand = stands[STAND]
    F = wall                                    # 金網の位置（OSM の壁）

    # スタンドの腰壁の外の面（コースの側）までの横の距離。スタンドの無い所は None
    fronts = []
    for sec in stand["sections"]:
        o = np.array(sec["origin"])[[0, 2]]
        u, v = np.array(sec["u"]), np.array(sec["v"])
        fronts.append(LineString([o - v * 0.3 - u * 0.4, o - v * 0.3 + u * (sec["width"] + 0.4)]))
    hits = [ray_hit(strip.p[j], strip.side[j], fronts, 40) for j in range(len(idx))]
    has_stand = np.array([h is not None for h in hits])
    path_out = F + PATH_GAP + PATH_W
    if has_stand.any():
        st_lat = fill(hits)
        path_out = np.where(has_stand, np.minimum(path_out, st_lat - 0.05), path_out)

    B = Builder(up=("concrete", "path", "grass"))
    Bmesh = Builder()
    # 地面：金網の土台（コンクリート）→ 通路 → （スタンドの無い所）芝生
    band(B, "concrete", strip, ground, F - WALL_T / 2, F + PATH_GAP, along=2)
    band(B, "path", strip, ground, F + PATH_GAP, path_out, along=2)
    grass_to = np.where(has_stand, path_out, path_out + 1.6)
    band(B, "grass", strip, ground, path_out, grass_to, along=2)

    guardrail(B, LineString(strip.at(F - GUARD_OFF)), ground)
    catch_fence(B, Bmesh, LineString(strip.at(F)), ground)
    # 通路の外の低い柵（スタンドの無い所だけ。区間ごと）
    j = 0
    while j < len(idx):
        if has_stand[j]:
            j += 1
            continue
        k = j
        while k + 1 < len(idx) and not has_stand[k + 1]:
            k += 1
        if k - j >= 2:
            low_fence(B, Bmesh, LineString(strip.at(path_out + 0.1)[j:k + 1]), ground, LOW_H, "galv")
        j = k + 1
    stand_rail(B, Bmesh, stand, spec)

    # 自動の金網・OSM の壁・道路を隠す範囲（コースの縁の少し外から、通路の外の柵の先まで。
    # 自動の金網は OSM の壁の位置とは限らず、コースの寄りに立つ所もある）
    a, b = 1, len(idx) - 1
    ring_poly = Polygon([*strip.at(half + 1.5)[a:b], *strip.at(grass_to + 0.8)[a:b][::-1]]).buffer(0)
    ring = list(ring_poly.simplify(0.3).exterior.coords)[:-1]

    glb = Glb()
    mats = {k: glb.material(k, srgb_to_linear(c), metallic=m, roughness=r) for k, (c, m, r) in COLORS.items()}
    mats["mesh"] = glb.material("mesh", image=chain_link_png(), mime="image/png", alpha="BLEND", double=True,
                                metallic=0.3, roughness=0.6, unlit=False)
    counts = {}
    for name, b_, extras in ((MODEL_ID, B, None), ("a-fence-mesh", Bmesh, {"noAO": True})):
        for k, v in b_.triangle_count().items():
            counts[k] = counts.get(k, 0) + v
        b_.rename(mats)
        b_.to_glb(glb, name, extras)
    info = {"stand": (int(idx[np.argmax(has_stand)]), int(idx[len(idx) - 1 - np.argmax(has_stand[::-1])])),
            "fence": (float(F.min()), float(F.max())), "path_out": (float(np.min(path_out)), float(np.max(path_out)))}
    return glb, counts, [[round(float(x), 1), round(float(z), 1)] for x, z in ring], info


def register(ring):
    path = C.OUT / "models" / "models.json"
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"models": []}
    entry = {"id": MODEL_ID, "name": NAME, "file": f"{MODEL_ID}.glb", "near": NEAR, "replacesFence": ring}
    old = next((m for m in data["models"] if m["id"] == MODEL_ID), None)
    if old:
        entry = {**old, **entry}
    data["models"] = [m for m in data["models"] if m["id"] != MODEL_ID] + [entry]
    text = json.dumps(data, ensure_ascii=False, indent=2)
    # 多角形の点は1行に（ファイルが縦に長くならないように）
    for m in data["models"]:
        for key in ("replacesFence", "replacesKerbs"):
            if key in m:
                r = m[key]
                text = text.replace(json.dumps(r, ensure_ascii=False, indent=2).replace("\n", "\n      "), json.dumps(r, ensure_ascii=False))
    path.write_text(text + "\n", encoding="utf-8")


def main():
    glb, counts, ring, info = build()
    out = C.OUT / "models" / f"{MODEL_ID}.glb"
    out.parent.mkdir(parents=True, exist_ok=True)
    glb.write(out)
    register(ring)
    print(f"{NAME}: 三角形 {sum(counts.values())}（{', '.join(f'{k} {v}' for k, v in counts.items())}）")
    print(f"スタンドの前 {info['stand']}  金網 {info['fence'][0]:.1f}〜{info['fence'][1]:.1f}m  "
          f"通路の外の端 {info['path_out'][0]:.1f}〜{info['path_out'][1]:.1f}m  {out}  {out.stat().st_size // 1024}KB")


if __name__ == "__main__":
    main()
