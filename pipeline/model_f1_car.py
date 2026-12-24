"""コースを走らせるF1マシンのモデル（web/assets/models/f1-car.glb）を作る。

  python model_f1_car.py            # 塗装の画像を描いて、Blender（画面なし）で形を作り、glb に書き出す
  python model_f1_car.py --render   # 参照画像と同じ向き（横・上・前・斜め）の確認用の絵も cache/f1_car/ に出す

形は参照画像（横・上・前・斜めの図と、その線画）から読んだ。寸法は実車の大きさ（1単位＝1m）：
  軸距 3.60m・全幅 2.00m・全長 約5.5m・タイヤの直径 0.72m（幅 前0.305m・後ろ0.405m）
横の図は、手前と奥のタイヤの大きさの差からカメラの位置を逆算し、奥行きごとの縮尺を直して読んでいる。

車の座標：s … 前の車軸から後ろへ(m) / y … 左がプラス / z … 路面から上。
書き出した glb は、原点＝前後の車軸の真ん中の路面、進む向き＝+z、上＝+y（web/js/scene/cars.js の車と同じ）。
部品（ノード）：body（車体）、hub_XX（前輪の向きを変える所。XX＝FL・FR・RL・RR）の下に wheel_XX（回る車輪）。
"""
import glob
import importlib.util
import math
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = HERE / "cache" / "f1_car"
OUT = HERE.parent / "web" / "assets" / "models" / "f1-car.glb"
LOW = OUT.with_name("f1-car-low.glb")
LIVERY, WEAVE, MASK = WORK / "livery.png", WORK / "weave.png", WORK / "mask.png"

INSIDE = "F1_CAR_BPY" in os.environ or "--background" in sys.argv
try:
    import bpy
except ImportError:
    bpy = None
if not INSIDE:
    bpy = None


def launch():
    """ふつうの Python から呼ばれたとき：画像を描いて、Blender で自分をもう一度動かす"""
    import car_livery
    WORK.mkdir(parents=True, exist_ok=True)
    car_livery.paint(LIVERY)
    car_livery.weave(WEAVE)
    car_livery.mask(car_livery.BASE, MASK)
    if importlib.util.find_spec("bpy"):         # Blender の代わりに pip install bpy でもよい
        sys.exit(subprocess.run([sys.executable, str(Path(__file__).resolve()), "--", *sys.argv[1:]], env={**os.environ, "F1_CAR_BPY": "1"}).returncode)
    exe = shutil.which("blender") or next(iter(sorted(glob.glob("C:/Program Files/Blender Foundation/*/blender.exe"), reverse=True)), None)
    if not exe:
        sys.exit("Blender が見つかりません。blender にパスを通してください")
    r = subprocess.run([exe, "--background", "--factory-startup", "--python-exit-code", "1", "--python", str(Path(__file__).resolve()), "--", *sys.argv[1:]])
    sys.exit(r.returncode)


if bpy is None:
    launch()

import numpy as np  # noqa: E402
from mathutils import Vector  # noqa: E402

sys.path.insert(0, str(HERE))
sys.dont_write_bytecode = True


def _uv_table():
    """car_livery の REGIONS だけを使う（Blender の Python には Pillow が無いので、そこだけ空にして読む）"""
    import types
    for name in ("PIL", "PIL.Image", "PIL.ImageDraw", "PIL.ImageFont"):
        sys.modules.setdefault(name, types.ModuleType(name))
    pil = sys.modules["PIL"]
    for n in ("Image", "ImageDraw", "ImageFont"):
        if not hasattr(pil, n):
            setattr(pil, n, sys.modules[f"PIL.{n}"])
    import car_livery
    return car_livery.uv, car_livery.swatch_uv


uv_of, swatch_uv = _uv_table()
WB = 3.60
MID = WB / 2


def P(s, y, z):
    """車の座標 → Blender（X＝左、Y＝後ろ、Z＝上）。glTF に書くと +z が前になる"""
    return (y, s - MID, z)


# ── 材質 ──
def srgb(hex_color):
    c = [int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c] + [1]


MATS = {}


def material(name, color=None, rough=0.4, metal=0.0, image=None, coat=0.0, emit=None):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    if color:
        b.inputs["Base Color"].default_value = srgb(color)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if emit:
        b.inputs["Emission Color"].default_value = srgb(emit)
        b.inputs["Emission Strength"].default_value = 1.0
    if image:
        t = m.node_tree.nodes.new("ShaderNodeTexImage")
        t.image = image
        m.node_tree.links.new(t.outputs["Color"], b.inputs["Base Color"])
    m.use_backface_culling = True
    MATS[name] = m


# ── 補間（行き過ぎない3次。形のキーのあいだをなめらかにつなぐ） ──
def pchip(xs, ys):
    xs, ys = np.asarray(xs, float), np.asarray(ys, float)
    h = np.diff(xs)
    d = np.diff(ys) / h
    m = np.zeros(len(xs))
    m[0], m[-1] = d[0], d[-1]
    for i in range(1, len(xs) - 1):
        if d[i - 1] * d[i] > 0:
            w1, w2 = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]
            m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i])

    def f(x):
        i = int(np.clip(np.searchsorted(xs, x) - 1, 0, len(h) - 1))
        t = (np.clip(x, xs[0], xs[-1]) - xs[i]) / h[i]
        return (ys[i] * (1 + 2 * t) * (1 - t) ** 2 + h[i] * m[i] * t * (1 - t) ** 2
                + ys[i + 1] * t * t * (3 - 2 * t) + h[i] * m[i + 1] * t * t * (t - 1))
    return f


def smooth_line(pts, n):
    """点の列を、点を通るなめらかな線（n 点）にする"""
    p = np.asarray(pts, float)
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
    fs = [pchip(d, p[:, k]) for k in range(p.shape[1])]
    return np.array([[f(t) for f in fs] for t in np.linspace(0, d[-1], n)])


# ── 面を作る ──
def mesh_obj(name, verts, faces, mat, angle=35):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(map(float, v)) for v in verts], [], [tuple(map(int, f)) for f in faces])
    me.materials.append(MATS[mat])
    me.validate()
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    shade(o, angle)
    return o


def shade(o, angle=35):
    o.data.shade_smooth()
    o.data.set_sharp_from_angle(angle=math.radians(angle))


def loft(name, rings, mat, caps=True, angle=35, closed_ends=False):
    """輪（同じ点の数）を順につないだ筒。rings は [(N,3), …]（車の座標 s, y, z）"""
    n = len(rings[0])
    verts = [P(*p) for r in rings for p in r]
    faces = []
    m = len(rings)
    for i in range(m if closed_ends else m - 1):
        a, b = i * n, ((i + 1) % m) * n
        for k in range(n):
            k2 = (k + 1) % n
            faces.append((a + k, a + k2, b + k2, b + k))
    if caps and not closed_ends:
        faces.append(tuple(range(n - 1, -1, -1)))
        faces.append(tuple(range((m - 1) * n, m * n)))
    return mesh_obj(name, verts, faces, mat, angle)


def superellipse(s, zt, zb, wt, wb, n, count=44, top_n=None):
    """角の丸い断面。wt・wb … 上・下の半幅、n … 角ばり具合（2＝だ円）"""
    ring = []
    zc, hz = (zt + zb) / 2, (zt - zb) / 2
    for k in range(count):
        a = 2 * math.pi * (k + 0.5) / count
        c, sn = math.cos(a), math.sin(a)
        e = 2 / (top_n if top_n and sn > 0 else n)
        z = zc + hz * math.copysign(abs(sn) ** e, sn)
        t = (z - zb) / (zt - zb)
        ring.append((s, (wb + (wt - wb) * t) * math.copysign(abs(c) ** e, c), z))
    return ring


def body_loft(name, keys, mat, steps, **kw):
    """keys：[(s, zt, zb, wt, wb, n)]。あいだをなめらかにつないで steps 枚の断面にする"""
    k = np.array(keys, float)
    fs = [pchip(k[:, 0], k[:, j]) for j in range(1, 6)]
    # 端（鼻先など）は細かく
    t = np.linspace(0, 1, steps)
    ss = k[0, 0] + (k[-1, 0] - k[0, 0]) * t
    ss = np.unique(np.r_[ss, k[:, 0]])
    return loft(name, [superellipse(s, *[f(s) for f in fs]) for s in ss], mat, **kw)


def ring_smooth(ctrl, count):
    """輪の制御点（閉じた線）を、丸くつないだ count 点にする（Catmull-Rom）"""
    c = np.asarray(ctrl, float)
    m = len(c)
    out = []
    for k in range(count):
        t = k / count * m
        i = int(t)
        f = t - i
        p0, p1, p2, p3 = c[(i - 1) % m], c[i % m], c[(i + 1) % m], c[(i + 2) % m]
        out.append(0.5 * (2 * p1 + (p2 - p0) * f + (2 * p0 - 5 * p1 + 4 * p2 - p3) * f * f + (3 * p1 - p0 - 3 * p2 + p3) * f ** 3))
    return out


def tube(name, pts, rad, mat, n=40, sides=12, flat=1.0, flat_dir=(0, 0, 1), closed=False):
    """線に沿った管。rad … 半径（数か、始め→終わりの列）。flat … flat_dir の向きの太さの倍率"""
    line = smooth_line(pts, n) if len(pts) > 2 else np.linspace(pts[0], pts[1], max(2, n if n < 8 else 2))
    rs = pchip(np.linspace(0, 1, len(rad)), rad) if hasattr(rad, "__len__") else (lambda t: rad)
    fd = np.asarray(flat_dir, float)
    rings = []
    for i, p in enumerate(line):
        d = line[min(i + 1, len(line) - 1)] - line[max(i - 1, 0)]
        d /= np.linalg.norm(d)
        u = np.cross(d, fd)
        u = np.array([0, 1.0, 0]) if np.linalg.norm(u) < 1e-6 else u / np.linalg.norm(u)
        v = np.cross(u, d)
        r = rs(i / (len(line) - 1))
        rings.append([p + u * math.cos(a) * r + v * math.sin(a) * r * flat for a in np.linspace(0, 2 * math.pi, sides, endpoint=False)])
    return loft(name, rings, mat, angle=50)


def strut(name, a, b, chord, thick, mat="carbon", sides=10):
    """つり下げの腕：前後に長い、平たい断面の棒（a → b）"""
    a, b = np.asarray(a, float), np.asarray(b, float)
    d = (b - a) / np.linalg.norm(b - a)
    fwd = np.array([1.0, 0, 0]) - d * d[0]
    fwd /= np.linalg.norm(fwd)
    up = np.cross(d, fwd)
    rings = [[p + fwd * math.cos(t) * chord / 2 + up * math.sin(t) * thick / 2 for t in np.linspace(0, 2 * math.pi, sides, endpoint=False)] for p in (a, b)]
    return loft(name, rings, mat, angle=60)


def box(name, s, y, z, ls, ly, lz, mat, bevel=0.0, seg=2):
    c = [(s + i * ls / 2, y + j * ly / 2, z + k * lz / 2) for i in (-1, 1) for j in (-1, 1) for k in (-1, 1)]
    f = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    o = mesh_obj(name, [P(*v) for v in c], f, mat)
    if bevel:
        m = o.modifiers.new("b", "BEVEL")
        m.width, m.segments = bevel, seg
        apply(o)
        shade(o, 40)
    return o


def apply(o):
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
    o.modifiers.clear()
    o.data = me


def airfoil(count=9, thick=0.09, camber=0.06):
    """翼の断面（弦の長さ1。前の縁が0。camber は下へふくらむ量＝路面へ押しつける向き）。上の面 → 下の面"""
    xs = (1 - np.cos(np.linspace(0, math.pi, count))) / 2
    t = 5 * thick * (0.2969 * np.sqrt(xs) - 0.126 * xs - 0.3516 * xs ** 2 + 0.2843 * xs ** 3 - 0.1015 * xs ** 4) + 0.0012
    c = -camber * 4 * xs * (1 - xs)
    up = list(zip(xs, c + t))
    dn = list(zip(xs, c - t))[::-1]
    return up + dn[:-1]


def wing(name, stations, mat, n=26, thick=0.08, camber=0.06):
    """横に並べた断面の翼。stations：[(y, 前の縁 s, 前の縁 z, 後ろの縁 s, 後ろの縁 z)]"""
    k = np.array(stations, float)
    fs = [pchip(k[:, 0], k[:, j]) for j in range(1, 5)]
    prof = airfoil(thick=thick, camber=camber)
    rings = []
    for y in np.linspace(k[0, 0], k[-1, 0], n):
        sl, zl, st, zt = [f(y) for f in fs]
        ds, dz = st - sl, zt - zl
        rings.append([(sl + ds * x - dz * h, y, zl + dz * x + ds * h) for x, h in prof])
    return loft(name, rings, mat, angle=50)


def plate(name, outline, y_of, thick, mat, inner=5):
    """横から見た輪郭（s, z）の薄い板。y_of(s, z) が板の横の位置（曲げられる）。面の中も細かく割る"""
    o = np.asarray(outline, float)
    c = o.mean(0)
    n = len(o)
    rings = [c + (o - c) * k / inner for k in range(1, inner + 1)]
    verts, faces = [], []
    for sg in (1, -1):
        base = len(verts)
        verts.append(P(c[0], y_of(*c) + sg * thick / 2, c[1]))
        for r in rings:
            verts += [P(s, y_of(s, z) + sg * thick / 2, z) for s, z in r]
        faces += [(base, base + 1 + k, base + 1 + (k + 1) % n) for k in range(n)]
        for i in range(inner - 1):
            a, b = base + 1 + i * n, base + 1 + (i + 1) * n
            faces += [(a + k, b + k, b + (k + 1) % n, a + (k + 1) % n) for k in range(n)]
    a, b = 1 + (inner - 1) * n, 1 + (inner - 1) * n + 1 + inner * n
    faces += [(a + k, a + (k + 1) % n, b + (k + 1) % n, b + k) for k in range(n)]
    return mesh_obj(name, verts, faces, mat, angle=40)


def mirrored(o):
    """左の部品 → 右の部品"""
    me = o.data.copy()
    for v in me.vertices:
        v.co.x *= -1
    me.flip_normals()
    m = bpy.data.objects.new(o.name + "_r", me)
    bpy.context.scene.collection.objects.link(m)
    return m


def boolean(o, cutter, op="DIFFERENCE"):
    m = o.modifiers.new("bool", "BOOLEAN")
    m.object, m.operation, m.solver = cutter, op, "EXACT"
    apply(o)
    shade(o, 38)


# ── 塗装の UV ──
def map_livery(o):
    """車体：上を向いた面は上の図、ほかは左右の横の図から色を取る"""
    me = o.data
    layer = me.uv_layers.active or me.uv_layers.new(name="UVMap")
    for f in me.polygons:
        n, c = f.normal, f.center
        cs = c.y + MID
        # 参照画像で黒い所：運転席の内側、取り入れ口の前の面
        dark = ((0.92 < cs < 1.64 and abs(c.x) < 0.215 and c.z < 0.80 and n.z < 0.5 and n.x * c.x <= 0.002 and abs(c.x) + abs(n.y) > 0.05 and o.name in ("tub", "shoulder"))
                or (o.name == "spine" and n.y < -0.6))
        for li in f.loop_indices:
            v = me.vertices[me.loops[li].vertex_index].co
            s, y, z = v.y + MID, v.x, v.z
            if dark:
                layer.data[li].uv = uv_of("left", 2.0, 0.05)
            elif n.z > 0.80:
                layer.data[li].uv = uv_of("top", s, y)
            else:
                cx = f.center.x if abs(n.x) < 0.05 else n.x
                layer.data[li].uv = uv_of("left" if cx > 0 else "right", s, z)


def map_plane(o, pick):
    """面ごとに pick(法線, 位置) → (面の名前, 横の値, 縦の値)。None なら黒"""
    me = o.data
    layer = me.uv_layers.active or me.uv_layers.new(name="UVMap")
    for f in me.polygons:
        for li in f.loop_indices:
            v = me.vertices[me.loops[li].vertex_index].co
            r = pick(f.normal, v.y + MID, v.x, v.z)
            layer.data[li].uv = uv_of(*r) if r else uv_of("carbon", 0.5, 0.5)


# 炭素繊維の織り目：面の向きに合わせて、車の大きさのまま貼る（1枚＝6cm四方）
def map_weave(o, size=0.06):
    me = o.data
    layer = me.uv_layers.active or me.uv_layers.new(name="UVMap")
    for f in me.polygons:
        n = f.normal
        ax = max(range(3), key=lambda k: abs(n[k]))
        i, j = [(1, 2), (0, 2), (0, 1)][ax]
        for li in f.loop_indices:
            v = me.vertices[me.loops[li].vertex_index].co
            layer.data[li].uv = (v[i] / size, v[j] / size)


def make_driver(add):
    """運転手：ヘルメット（白・黄緑の帯・黒いバイザー）、肩、腕、手袋。頭はハロの輪より少し下に入る"""
    c, r = np.array([1.375, 0.0, 0.790]), np.array([0.142, 0.118, 0.132])
    nu, nv = 40, 24
    verts, groups = [], {"helmet": [], "helmet_band": [], "visor": []}
    for j in range(nv + 1):
        el = math.pi * (j / nv - 0.5)
        for i in range(nu):
            az = 2 * math.pi * i / nu                      # 0 が前
            d = np.array([-math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)])
            if el < -0.5:                                  # あごは丸めずに、首へすぼめる
                d[2] = math.sin(-0.5) + (d[2] - math.sin(-0.5)) * 0.7
            if abs(math.remainder(az, 2 * math.pi)) < 0.9 and el < -0.1:
                d[0] *= 1.08                               # あごの張り出し
            verts.append(P(*(c + d * r)))
    for j in range(nv):
        el = math.degrees(math.pi * ((j + 0.5) / nv - 0.5))
        for i in range(nu):
            az = abs(math.degrees(math.remainder(2 * math.pi * (i + 0.5) / nu, 2 * math.pi)))
            f = (j * nu + i, j * nu + (i + 1) % nu, (j + 1) * nu + (i + 1) % nu, (j + 1) * nu + i)
            kind = "visor" if az < 72 and -14 < el < 24 else "helmet_band" if 32 < el < 48 or (az > 72 and -8 < el < 6) else "helmet"
            groups[kind].append(f)
    me = bpy.data.meshes.new("helmet")
    faces = [f for g in groups.values() for f in g]
    me.from_pydata([tuple(map(float, v)) for v in verts], [], faces)
    for k in groups:
        me.materials.append(MATS[k])
    me.polygons.foreach_set("material_index", [i for i, g in enumerate(groups.values()) for _ in g])
    o = bpy.data.objects.new("helmet", me)
    bpy.context.scene.collection.objects.link(o)
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    me.shade_smooth()
    add(o)
    add(loft("hans", [superellipse(1.40, 0.690, 0.60, 0.10, 0.13, 2.6), superellipse(1.47, 0.715, 0.60, 0.115, 0.145, 2.6), superellipse(1.54, 0.70, 0.60, 0.10, 0.13, 2.6)], "carbon"))
    add(body_loft("chest", [(1.17, 0.50, 0.36, 0.10, 0.13, 2.4), (1.27, 0.595, 0.36, 0.13, 0.16, 2.5), (1.40, 0.660, 0.36, 0.145, 0.178, 2.6), (1.52, 0.655, 0.36, 0.14, 0.178, 2.6)], "suit", 8))
    for sg in (1, -1):
        add(tube("arm_drv", [(1.38, sg * 0.150, 0.600), (1.25, sg * 0.165, 0.535), (1.12, sg * 0.140, 0.560), (1.055, sg * 0.118, 0.600)], [0.046, 0.042, 0.034, 0.030], "suit", n=12, sides=12))
        add(tube("glove", [(1.075, sg * 0.120, 0.585), (1.045, sg * 0.118, 0.605), (1.022, sg * 0.112, 0.625)], [0.031, 0.034, 0.024], "dark", n=6, sides=10))


# ── 陰の焼き込み ──
def bake_ao(objs, blockers, ground=None, rays=56, reach=0.9, floor=0.22):
    """すき間・へこみの陰を、頂点の色として書き込む（画像も光の計算も増えない）。
    面の向きが同じ角だけで値を分けるので、折れ目の両側で陰がにじまない。ground … 路面の高さ（陰に数える）"""
    from mathutils.bvhtree import BVHTree
    vs, fs = [], []
    for o in blockers:
        base = len(vs)
        vs += [o.matrix_world @ v.co for v in o.data.vertices]
        fs += [[base + i for i in p.vertices] for p in o.data.polygons]
    tree = BVHTree.FromPolygons(vs, fs)
    k = np.arange(rays) + 0.5                              # 半球に均等（真上ほど多い）
    rad, phi = np.sqrt(k / rays), k * math.pi * (3 - math.sqrt(5))
    hemi = np.stack([rad * np.cos(phi), rad * np.sin(phi), np.sqrt(1 - k / rays)], 1)
    for o in objs:
        me = o.data
        mw, rot = o.matrix_world, o.matrix_world.to_3x3()
        col = me.color_attributes.new("ao", "BYTE_COLOR", "CORNER")
        seen, out = {}, np.ones((len(me.loops), 4), np.float32)
        for li, lp in enumerate(me.loops):
            n = me.corner_normals[li].vector
            key = (lp.vertex_index, round(n.x, 1), round(n.y, 1), round(n.z, 1))
            v = seen.get(key)
            if v is None:
                n = (rot @ n).normalized()
                p = mw @ me.vertices[lp.vertex_index].co + n * 0.004
                a = np.array(n)
                t = np.cross(a, (1, 0, 0) if abs(a[0]) < 0.8 else (0, 1, 0))
                t /= np.linalg.norm(t)
                dirs = hemi @ np.stack([t, np.cross(a, t), a])
                hit = 0.0
                for d in dirs.tolist():
                    dist = tree.ray_cast(p, d, reach)[3]
                    if ground is not None and d[2] < 0:
                        g = (p.z - ground) / -d[2]
                        dist = min(dist, g) if dist is not None else g if g < reach else None
                    if dist is not None:
                        hit += 1 - (max(dist, 0) / reach) ** 1.5
                v = seen[key] = floor + (1 - floor) * (1 - hit / rays) ** 1.15
            out[li, :3] = v
        col.data.foreach_set("color", out.ravel())
        me.color_attributes.active_color = col


# ── 車体 ──
def make_body():
    parts = []
    add = parts.append

    # 鼻先〜運転席の外側（s, 上, 下, 上の半幅, 下の半幅, 角ばり）
    tub = body_loft("tub", [
        (-1.285, 0.235, 0.185, 0.030, 0.030, 2.0),
        (-1.265, 0.262, 0.168, 0.052, 0.048, 2.1),
        (-1.20, 0.305, 0.158, 0.076, 0.066, 2.3),
        (-0.976, 0.408, 0.165, 0.096, 0.084, 2.6),
        (-0.673, 0.500, 0.190, 0.120, 0.108, 2.8),
        (-0.08, 0.600, 0.225, 0.146, 0.150, 3.0),
        (0.32, 0.650, 0.225, 0.172, 0.185, 3.2),
        (0.57, 0.668, 0.200, 0.215, 0.220, 3.2),
        (0.80, 0.676, 0.150, 0.270, 0.270, 3.2),
        (1.10, 0.682, 0.100, 0.310, 0.310, 3.4),
        (1.70, 0.700, 0.090, 0.330, 0.330, 3.6),
        (2.10, 0.640, 0.090, 0.280, 0.300, 3.0),
    ], "livery", 46)
    # エンジンの覆いの肩（運転席の両わきの盛り上がりから、後ろへ細くなる）
    shoulder = body_loft("shoulder", [
        (1.18, 0.665, 0.300, 0.270, 0.300, 3.2),
        (1.34, 0.735, 0.300, 0.300, 0.335, 3.2),
        (1.50, 0.812, 0.300, 0.325, 0.365, 3.2),
        (1.68, 0.840, 0.300, 0.330, 0.385, 3.0),
        (2.00, 0.800, 0.300, 0.315, 0.392, 2.7),
        (2.35, 0.785, 0.300, 0.290, 0.385, 2.6),
        (2.70, 0.760, 0.290, 0.250, 0.350, 2.5),
        (3.00, 0.705, 0.280, 0.205, 0.295, 2.4),
        (3.30, 0.620, 0.270, 0.155, 0.220, 2.4),
        (3.52, 0.555, 0.290, 0.115, 0.165, 2.4),
        (3.62, 0.530, 0.330, 0.095, 0.135, 2.4),
    ], "livery", 44)
    cutter = loft("cut", [[(s, y, z) for s, y in ring_smooth(
        [(0.93, 0.0), (0.95, 0.13), (1.15, 0.185), (1.40, 0.195), (1.58, 0.165), (1.63, 0.0),
         (1.58, -0.165), (1.40, -0.195), (1.15, -0.185), (0.95, -0.13)], 48)] for z in (0.30, 1.2)], "dark")
    for o in (tub, shoulder):
        boolean(o, cutter)
    bpy.data.objects.remove(cutter)

    # 空気取り入れ口〜背びれ
    spine = body_loft("spine", [
        (1.655, 1.005, 0.800, 0.100, 0.125, 2.7),
        (1.69, 1.020, 0.740, 0.108, 0.135, 2.7),
        (1.90, 1.026, 0.700, 0.104, 0.155, 2.5),
        (2.10, 1.020, 0.660, 0.084, 0.180, 2.3),
        (2.35, 0.990, 0.620, 0.050, 0.200, 2.1),
        (2.60, 0.938, 0.600, 0.022, 0.190, 1.9),
        (2.93, 0.850, 0.580, 0.009, 0.150, 1.8),
        (3.02, 0.690, 0.560, 0.009, 0.130, 1.8),
    ], "livery", 34)
    mouth = loft("mouth", [superellipse(1.60, 0.992, 0.815, 0.082, 0.106, 2.9), superellipse(1.95, 0.96, 0.85, 0.05, 0.06, 2.9)], "dark")
    boolean(spine, mouth)
    bpy.data.objects.remove(mouth)
    add(tub); add(shoulder); add(spine)
    add(box("mouth_back", 1.80, 0, 0.90, 0.02, 0.18, 0.17, "dark"))
    for sg in (1, -1):   # 取り入れ口の中の柱
        add(strut("mouth_post", (1.70, sg * 0.028, 0.80), (1.73, sg * 0.022, 1.0), 0.05, 0.012))
    add(strut("roll", (1.66, 0, 0.70), (1.72, 0, 0.83), 0.09, 0.07))

    # 横の張り出し（左を作って、右へ写す）
    # s, 上, 一番広い所の半幅, その高さ, すそ：下のふくらみの高さ, えぐれの半幅, えぐれの高さ, 床の所の半幅
    pod_keys = np.array([
        (0.76, 0.612, 0.600, 0.570, 0.520, 0.400, 0.400, 0.40),
        (0.80, 0.622, 0.640, 0.565, 0.490, 0.400, 0.370, 0.40),
        (0.95, 0.628, 0.685, 0.550, 0.455, 0.405, 0.330, 0.41),
        (1.20, 0.625, 0.722, 0.530, 0.410, 0.415, 0.290, 0.43),
        (1.45, 0.615, 0.735, 0.500, 0.360, 0.440, 0.240, 0.46),
        (1.90, 0.590, 0.712, 0.445, 0.290, 0.500, 0.185, 0.52),
        (2.40, 0.550, 0.615, 0.385, 0.235, 0.495, 0.160, 0.51),
        (2.80, 0.505, 0.490, 0.345, 0.205, 0.420, 0.150, 0.43),
        (3.10, 0.465, 0.375, 0.320, 0.195, 0.330, 0.150, 0.34),
        (3.40, 0.425, 0.270, 0.300, 0.190, 0.240, 0.150, 0.25),
        (3.60, 0.395, 0.205, 0.290, 0.200, 0.185, 0.160, 0.19),
    ])
    fs = [pchip(pod_keys[:, 0], pod_keys[:, j]) for j in range(1, 8)]
    rings = []
    for s in np.unique(np.r_[np.linspace(0.76, 3.60, 46), 0.775, 0.79, 0.81]):
        zt, w, zm, zl, wu, zu, wf = [float(f(s)) for f in fs]
        xi = min(0.12, wf * 0.5) + 0.12 * min(1, max(0, (1.95 - s) / 0.28))   # 内側の端。運転席の横では、中に突き出さないよう外へ寄せる
        ctrl = [(xi, zt), (w * 0.55, zt - 0.002), (w * 0.86, zt - 0.018), (w, (zt + zm) / 2 - 0.004), (w * 0.995, zm - 0.02), (w * 0.93, zl),
                (wu * 1.02, zu), (wf, 0.115), (wf * 0.8, 0.085), (xi, 0.085)]
        rings.append([(s, y, z) for y, z in ring_smooth(ctrl, 48)])
    pod = loft("pod", rings, "livery", angle=42)
    # 前の口：横に長い、黒い開口（上のふちが前へ張り出す）
    hole = loft("hole", [[(s, y, z) for y, z in ring_smooth([(0.30, 0.590), (0.46, 0.598), (0.60, 0.588), (0.625, 0.560), (0.58, 0.515), (0.44, 0.488), (0.31, 0.485), (0.285, 0.54)], 40)] for s in (0.6, 1.05)], "dark")
    boolean(pod, hole)
    bpy.data.objects.remove(hole)
    lip = wing("pod_lip", [(0.27, 0.70, 0.606, 0.92, 0.628), (0.45, 0.70, 0.606, 0.92, 0.628), (0.60, 0.735, 0.600, 0.92, 0.620), (0.655, 0.80, 0.585, 0.93, 0.605)], "livery", n=14, thick=0.07, camber=-0.03)
    back = box("pod_back", 1.04, 0.455, 0.54, 0.02, 0.36, 0.12, "dark")
    for o in (pod, lip, back):
        add(o); add(mirrored(o))

    # 冷却の切れ込み（エンジンの覆いの肩の、黒いひれ）
    for i in range(4):
        o = box("louver", 2.10 + i * 0.055, 0.352 - i * 0.004, 0.722 - i * 0.003, 0.035, 0.014, 0.05, "dark", 0.004, 1)
        add(o); add(mirrored(o))
    for i in range(3):
        o = box("vent", 2.42 + i * 0.075, 0.345 - i * 0.008, 0.700 - i * 0.004, 0.05, 0.035, 0.075, "livery", 0.012, 2)
        add(o); add(mirrored(o))

    # 運転席の中：座席・頭の当て物・ハンドル・ベルト
    add(box("seat_floor", 1.27, 0, 0.33, 0.66, 0.36, 0.03, "dark"))
    seat = loft("seat", [superellipse(1.40, 0.50, 0.32, 0.15, 0.15, 3), superellipse(1.52, 0.62, 0.32, 0.165, 0.15, 3), superellipse(1.62, 0.70, 0.32, 0.15, 0.14, 3)], "carbon")
    add(seat)
    for sg in (1, -1):
        add(strut("belt", (1.40, sg * 0.06, 0.512), (1.56, sg * 0.055, 0.672), 0.02, 0.045, "lime"))
        add(box("rest", 1.42, sg * 0.178, 0.735, 0.34, 0.035, 0.07, "dark", 0.014))
    make_driver(add)
    add(box("wheel_rim", 1.02, 0, 0.60, 0.03, 0.25, 0.10, "carbon", 0.02))
    add(box("wheel_face", 1.037, 0, 0.60, 0.006, 0.10, 0.05, "grey", 0.002, 1))

    # 頭を守る輪（ハロ）：前の柱と、後ろへ回る輪
    hoop = [(1.66, 0.345, 0.835), (1.52, 0.352, 0.858), (1.34, 0.335, 0.880), (1.16, 0.270, 0.900), (1.03, 0.165, 0.912), (0.965, 0.06, 0.915), (0.955, 0.0, 0.915),
            (0.965, -0.06, 0.915), (1.03, -0.165, 0.912), (1.16, -0.270, 0.900), (1.34, -0.335, 0.880), (1.52, -0.352, 0.858), (1.66, -0.345, 0.835)]
    add(tube("halo", hoop, 0.034, "livery", n=64, sides=14, flat=0.78))
    add(tube("halo_post", [(0.72, 0, 0.665), (0.80, 0, 0.76), (0.88, 0, 0.855), (0.975, 0, 0.905)], [0.050, 0.030, 0.027, 0.036], "livery", n=18, sides=12, flat=1.0))
    add(wing("halo_vane", [(-0.012, 0.66, 0.668, 0.80, 0.668), (0.012, 0.66, 0.668, 0.80, 0.668)], "dark", n=2, thick=0.05))
    for sg in (1, -1):
        add(tube("halo_foot", [(1.56, sg * 0.350, 0.850), (1.66, sg * 0.350, 0.815), (1.76, sg * 0.345, 0.770)], [0.037, 0.043, 0.040], "dark", n=10, sides=12))

    # 鏡
    mirror = box("mirror", 0.985, 0.605, 0.722, 0.075, 0.190, 0.062, "livery", 0.016, 3)
    glass = box("mirror_glass", 1.024, 0.605, 0.722, 0.004, 0.160, 0.044, "chrome")
    m1 = strut("mirror_arm", (0.98, 0.29, 0.695), (0.98, 0.52, 0.708), 0.045, 0.010)
    m2 = strut("mirror_leg", (0.99, 0.565, 0.625), (0.99, 0.560, 0.700), 0.035, 0.010)
    for o in (mirror, glass, m1, m2):
        add(o); add(mirrored(o))

    # カメラ：取り入れ口の上のT字と、横の1つ。鼻先の左右の小さな箱、前のアンテナ・細い管
    add(strut("tcam_post", (1.76, 0, 1.01), (1.75, 0, 1.075), 0.13, 0.030))
    add(wing("tcam", [(-0.125, 1.665, 1.087, 1.865, 1.094), (0.125, 1.665, 1.087, 1.865, 1.094)], "carbon", n=6, thick=0.20, camber=0))
    add(wing("sidecam", [(-0.215, 1.80, 0.955, 1.985, 0.955), (-0.09, 1.80, 0.955, 1.985, 0.955)], "carbon", n=4, thick=0.22, camber=0))
    podcam = wing("nosecam", [(0.105, -0.55, 0.385, -0.39, 0.392), (0.225, -0.55, 0.385, -0.39, 0.392)], "carbon", n=4, thick=0.24, camber=0)
    add(podcam); add(mirrored(podcam))
    add(strut("antenna", (0.36, 0, 0.64), (0.36, 0, 0.90), 0.006, 0.006, "grey", 6))
    add(tube("pitot", [(-0.42, 0, 0.53), (-0.42, 0, 0.72), (-0.43, 0, 0.745), (-0.50, 0, 0.750)], 0.005, "chrome", n=10, sides=6))
    add(tube("pitot2", [(-0.42, 0, 0.67), (-0.45, 0, 0.68), (-0.49, 0, 0.682)], 0.004, "chrome", n=6, sides=6))

    # 床：平らな板・上へ反る縁・前の縦の板・後ろのせり上がり
    outline = np.array([(0.52, 0.42), (0.62, 0.62), (0.80, 0.725), (1.2, 0.755), (2.0, 0.760), (2.55, 0.745), (2.85, 0.660), (3.05, 0.560), (3.30, 0.500), (3.60, 0.490)])
    fw = pchip(outline[:, 0], outline[:, 1])
    rings = []
    for s in np.linspace(0.52, 3.60, 48):
        w = float(fw(s))
        lift = 0.055 * math.exp(-((s - 2.15) / 0.55) ** 2) + 0.03 * math.exp(-((s - 0.7) / 0.25) ** 2)
        prof = [(0.0, 0.092), (w * 0.85, 0.092), (w * 0.95, 0.096 + lift * 0.45), (w, 0.104 + lift), (w, 0.092 + lift), (w * 0.95, 0.080 + lift * 0.4), (w * 0.85, 0.070), (0.0, 0.070)]
        rings.append([(s, y, z) for y, z in prof])
    floor = loft("floor", rings, "carbon", angle=60)
    add(floor); add(mirrored(floor))
    rings = []
    for s in np.linspace(3.60, 4.02, 14):
        t = (s - 3.60) / 0.42
        z = 0.072 + 0.235 * t ** 1.35
        w = 0.49 - 0.02 * t
        rings.append([(s, y, z + dz) for y, dz in [(-w, 0.012), (-w * 0.5, 0.014), (0, 0.016), (w * 0.5, 0.014), (w, 0.012), (w, 0), (w * 0.5, 0), (0, 0), (-w * 0.5, 0), (-w, 0)]])
    add(loft("diffuser", rings, "carbon", angle=60))
    for y in (0.16, 0.32, 0.482):
        o = plate("diff_fin", [(3.45, 0.055), (4.02, 0.16), (4.02, 0.312), (3.60, 0.09)], lambda s, z, y=y: y, 0.007, "carbon", 2)
        add(o); add(mirrored(o))
    # 前の縦の板（外の大きな1枚と、内の3枚）
    fence = plate("fence0", [(0.30, 0.405), (0.36, 0.408), (0.56, 0.350), (0.78, 0.275), (1.02, 0.19), (1.10, 0.12), (1.06, 0.075), (0.46, 0.085), (0.40, 0.17), (0.34, 0.29)],
                  lambda s, z: 0.575 + 0.165 * min(1, max(0, (s - 0.30) / 0.55)) ** 0.8 - 0.05 * (0.4 - z), 0.008, "carbon", 5)
    add(fence); add(mirrored(fence))
    for k, y in enumerate((0.31, 0.40, 0.49)):
        o = plate("fence", [(0.34 + k * 0.01, 0.33), (0.45, 0.345), (0.82, 0.30), (0.82, 0.08), (0.55, 0.075), (0.42, 0.15)],
                  lambda s, z, y=y: y - 0.05 + 0.12 * ((s - 0.34) / 0.5) ** 1.5 + 0.10 * (z - 0.1), 0.007, "carbon", 4)
        add(o); add(mirrored(o))

    # 前の翼：4段。まん中（鼻先）から外へ後退し、外の端で板へ反り上がる
    def fw_el(name, inner, k0, k1, z0, z1, y0):
        """k0・k1 … 前後の幅のどこからどこまでか（0〜1）。z0・z1 … 前・後ろの縁の高さの足し分"""
        st = []
        for y in np.linspace(y0, 0.975, 18):
            t = y / 0.95
            le = -1.300 + 0.300 * t ** 1.12 if t > 0 else -1.300
            te = -0.965 + 0.365 * min(1, t) ** 0.9
            bump = 0.055 * math.exp(-((y - 0.52) / 0.26) ** 2) - 0.02 * math.exp(-((y - 0.12) / 0.1) ** 2)
            curl = 0.075 * max(0, (y - 0.86) / 0.115) ** 2.2
            base = 0.118 - 0.028 * min(1, y / 0.35)
            ds = te - le
            st.append((y, le + ds * k0, base + z0 + bump * (z0 / 0.13) + curl, le + ds * k1, base + z1 + bump * (z1 / 0.13) + curl))
        return wing(name, st, "livery", n=30, thick=0.07, camber=0.05)
    els = [fw_el("fw1", 0, 0.0, 0.36, 0.000, 0.026, 0.0), fw_el("fw2", 0, 0.32, 0.60, 0.040, 0.082, 0.06),
           fw_el("fw3", 0, 0.565, 0.81, 0.095, 0.140, 0.08), fw_el("fw4", 0, 0.775, 1.0, 0.150, 0.190, 0.10)]
    for o in els:
        for x in (o, mirrored(o)):
            map_plane(x, lambda n, s, y, z: ("fwing", y, s) if n.z > 0.3 else None)
            x["mapped"] = 1
            add(x)
    # 段をつなぐ小さな金具
    for y, s0, s1, z0 in ((0.30, -0.98, -0.93, 0.165), (0.55, -0.90, -0.85, 0.175), (0.78, -0.82, -0.77, 0.165), (0.42, -0.78, -0.73, 0.260), (0.68, -0.70, -0.65, 0.255)):
        o = strut("bracket", (s0, y, z0 - 0.015), (s1, y, z0 + 0.03), 0.03, 0.006, "chrome", 6)
        add(o); add(mirrored(o))
    # 外の端の板：上ほど内へ倒れ、下は翼へ丸くつながる
    fend = plate("fend", [(-1.115, 0.150), (-1.105, 0.225), (-1.065, 0.300), (-0.985, 0.385), (-0.89, 0.460), (-0.79, 0.515), (-0.70, 0.533), (-0.605, 0.533), (-0.600, 0.35),
                          (-0.600, 0.150), (-0.72, 0.125), (-0.90, 0.118), (-1.05, 0.120)],
                 lambda s, z: 0.988 - 0.115 * max(0, (z - 0.17) / 0.36) ** 1.25 - 0.10 * max(0, (0.165 - z) / 0.05) ** 2 * 0.25, 0.009, "livery", 6)
    dive = wing("dive", [(0.945, -0.98, 0.265, -0.66, 0.335), (1.0, -0.96, 0.262, -0.66, 0.330)], "carbon", n=3, thick=0.03)
    for o in (fend, mirrored(fend)):
        map_plane(o, lambda n, s, y, z: (("fendL" if y > 0 else "fendR"), s, z) if n.x * y > 0.3 else (("fendR" if y > 0 else "fendL"), s, z) if abs(n.x) > 0.3 else None)
        o["mapped"] = 1
        add(o)
    add(dive); add(mirrored(dive))

    # 後ろの翼：下の段（まん中が下がり、端が丸く板へ落ちる）・上の段（緑と青）・左右の板・白鳥の首の支え
    def spoon(y):
        t = abs(y) / 0.56
        return 0.842 + 0.040 * t ** 2.2 - 0.10 * max(0, (t - 0.90) / 0.10) ** 2
    ys = np.r_[np.linspace(-0.56, -0.49, 6), np.linspace(-0.44, 0.44, 13), np.linspace(0.49, 0.56, 6)]
    add(wing("rw_main", [(y, 3.63 + 0.02 * (1 - abs(y) / 0.56), spoon(y) - 0.005, 3.965, spoon(y) + 0.055) for y in ys], "gloss", n=44, thick=0.10, camber=0.10))
    flap = wing("rw_flap", [(-0.545, 3.940, 0.900, 4.095, 1.005), (0.545, 3.940, 0.900, 4.095, 1.005)], "livery", n=16, thick=0.07, camber=0.05)

    def flap_uv(n, s, y, z):
        c = (s - 3.940) / 0.155
        return ("flap" if n.y < 0 else "flapb", y, min(1, max(0, c)))
    map_plane(flap, flap_uv)
    flap["mapped"] = 1
    add(flap)
    rend = plate("rend", [(3.640, 0.800), (3.655, 0.862), (3.80, 0.872), (3.96, 0.880), (4.175, 0.868), (4.165, 0.800), (4.110, 0.640), (4.045, 0.455), (3.83, 0.455), (3.74, 0.60)],
                 lambda s, z: 0.558 - 0.11 * max(0, (0.80 - z) / 0.35) ** 1.4, 0.009, "livery", 5)
    tab = plate("rend_tab", [(3.90, 0.860), (3.945, 0.915), (4.035, 1.010), (4.09, 1.014), (4.03, 0.915), (4.02, 0.860)], lambda s, z: 0.552, 0.009, "carbon", 2)
    add(tab); add(mirrored(tab))
    for o in (rend, mirrored(rend)):
        map_plane(o, lambda n, s, y, z: ("rendL" if n.x > 0 else "rendR", s, z) if abs(n.x) > 0.3 else None)
        o["mapped"] = 1
        add(o)
    add(tube("swan", [(3.56, 0, 0.42), (3.56, 0, 0.70), (3.60, 0, 0.87), (3.69, 0, 0.955), (3.80, 0, 0.970), (3.92, 0, 0.955)], [0.040, 0.034, 0.030, 0.036, 0.034, 0.018], "gloss", n=30, sides=12))
    add(strut("actuator", (3.88, 0, 0.955), (4.05, 0, 0.990), 0.02, 0.025, "carbon"))
    for k, (s, z) in enumerate(((3.74, 0.455), (3.86, 0.515))):
        add(wing("beam", [(-0.455, s, z + 0.02, s + 0.17, z + 0.085), (0, s, z - 0.01, s + 0.17, z + 0.06), (0.455, s, z + 0.02, s + 0.17, z + 0.085)], "carbon", n=14, thick=0.07, camber=0.06))

    # 変速機と、後ろの衝撃を受ける所・排気の管・赤い灯
    add(body_loft("gearbox", [(3.20, 0.47, 0.13, 0.13, 0.15, 3), (3.65, 0.44, 0.16, 0.095, 0.11, 3), (3.95, 0.39, 0.23, 0.07, 0.07, 3), (4.16, 0.36, 0.26, 0.045, 0.045, 3)], "carbon", 10))
    add(box("rain_light", 4.165, 0, 0.312, 0.012, 0.055, 0.075, "light", 0.004, 1))
    add(tube("exhaust", [(3.50, 0, 0.505), (3.72, 0, 0.530), (3.86, 0, 0.548)], 0.058, "steel", n=6, sides=18))
    add(tube("exhaust_in", [(3.80, 0, 0.540), (3.863, 0, 0.549)], 0.050, "dark", n=2, sides=18))

    for sg in (1, -1):                              # 後ろの翼の左右の板の縁の灯
        add(strut("rend_light", (4.170, sg * 0.557, 0.815), (4.118, sg * 0.522, 0.655), 0.012, 0.013, "light", 6))
        for k in range(4):                          # 後輪の内側の、短い羽根の列
            add(wing("rear_vane", [(sg * 0.50, 3.66, 0.20 + k * 0.075, 3.83, 0.225 + k * 0.080), (sg * 0.572, 3.66, 0.20 + k * 0.075, 3.83, 0.225 + k * 0.080)], "carbon", n=3, thick=0.05))
    # つり下げの腕（前・後ろ）
    for a, b, c, t in (
        # 前：上の腕2本・下の腕2本・押す棒・かじを切る棒
        ((-0.02, 0.665, 0.500), (-0.20, 0.135, 0.540), 0.085, 0.016), ((0.04, 0.665, 0.495), (0.42, 0.175, 0.520), 0.075, 0.016),
        ((-0.04, 0.690, 0.225), (-0.16, 0.115, 0.300), 0.085, 0.018), ((0.05, 0.690, 0.225), (0.46, 0.180, 0.300), 0.075, 0.018),
        ((0.00, 0.670, 0.255), (0.02, 0.150, 0.560), 0.045, 0.020), ((-0.10, 0.665, 0.355), (-0.14, 0.135, 0.420), 0.045, 0.016),
        # 後ろ
        ((3.56, 0.600, 0.500), (3.20, 0.215, 0.520), 0.080, 0.018), ((3.62, 0.600, 0.500), (3.70, 0.085, 0.420), 0.080, 0.018),
        ((3.56, 0.600, 0.240), (3.14, 0.270, 0.250), 0.080, 0.018), ((3.64, 0.600, 0.240), (3.76, 0.085, 0.260), 0.080, 0.018),
        ((3.60, 0.590, 0.470), (3.40, 0.160, 0.260), 0.045, 0.022), ((3.60, 0.600, 0.360), (3.60, 0.090, 0.330), 0.090, 0.040),
    ):
        o = strut("arm", a, b, c, t)
        add(o); add(mirrored(o))
    return parts


# ── 車輪 ──
def lathe(name, prof, mat, face, n=56, angle=30):
    """横の軸のまわりに回した形。prof：[(横の位置, 半径)]。位置は車輪の中心から外へプラス（左の車輪）"""
    rings = [[(r * math.sin(a), y, r * math.cos(a)) for a in np.linspace(0, 2 * math.pi, n, endpoint=False)] for y, r in prof]
    me_v = [(y, s, z) for ring in rings for s, y, z in ring]
    faces = []
    for i in range(len(prof) - 1):
        for k in range(n):
            k2 = (k + 1) % n
            faces.append((i * n + k, i * n + k2, (i + 1) * n + k2, (i + 1) * n + k))
    o = mesh_obj(name, me_v, faces, mat, angle)
    # 閉じていない形なので、面の表を自分で決める（face … "r" は半径の外向き、+1・-1 は軸の外・内向き）
    score = sum(f.area * ((f.normal.y * f.center.y + f.normal.z * f.center.z) if face == "r" else f.normal.x * face) for f in o.data.polygons)
    if score < 0:
        o.data.flip_normals()
    return o


def make_wheel(width):
    h = width / 2
    # タイヤ：接地面はわずかに丸く、肩から横へなめらかに。外の面は塗装の画像（黄色の弧と名前）
    tread = lathe("tread", [(-h + 0.022, 0.333), (-h + 0.036, 0.348), (-h + 0.060, 0.3565), (-h * 0.4, 0.3595), (0, 0.360), (h * 0.4, 0.3595), (h - 0.060, 0.3565), (h - 0.036, 0.348), (h - 0.022, 0.333)], "tyre", "r")
    wall_out = lathe("wall_out", [(h - 0.022, 0.333), (h - 0.008, 0.318), (h, 0.296), (h - 0.002, 0.268), (h - 0.012, 0.246), (h - 0.018, 0.240)], "wheel", 1, angle=60)
    wall_in = lathe("wall_in", [(-h + 0.022, 0.333), (-h, 0.300), (-h + 0.012, 0.246), (-h + 0.03, 0.236), (-h + 0.05, 0.10), (-h + 0.05, 0.002)], "tyre", -1, angle=60)
    cover = lathe("cover", [(h - 0.018, 0.240), (h - 0.026, 0.232), (h - 0.016, 0.214), (h - 0.012, 0.180), (h - 0.020, 0.140), (h - 0.040, 0.105), (h - 0.070, 0.070), (h - 0.078, 0.050), (h - 0.040, 0.034), (h - 0.036, 0.022), (h - 0.036, 0.001)], "wheel", 1, angle=50)
    for o in (wall_out, cover):
        map_plane(o, lambda n, s, y, z: ("wheel", s - MID, z))
    return [tread, wall_out, wall_in, cover]


def make_front_hub():
    """前輪と一緒に向きが変わるが回らない物：ブレーキの空気の取り入れ口と、タイヤの上の小さな翼"""
    off = 0.8475
    parts = []
    # タイヤの内側に沿って立ち上がり、上でタイヤの上へ折れる板
    rings = []
    for t in np.linspace(0, 1, 16):
        a = math.radians(150 - 135 * t)            # 前下 → 上
        r = 0.372 + 0.012 * t
        w = 0.05 + 0.10 * t ** 2
        s = -math.sin(a) * r * 0.55
        z = 0.36 + math.cos(a) * r * 1.0 + 0.022 * t
        y0 = 0.678 - off + 0.17 * max(0, (t - 0.5) / 0.5) ** 1.7
        rings.append([(s - w, y0, z), (s - w * 0.4, y0 + 0.010, z + 0.004), (s + w, y0 + 0.004, z), (s + w * 0.9, y0 - 0.006, z - 0.004), (s - w * 0.4, y0 - 0.002, z - 0.005)])
    fin = loft("tyre_fin", rings, "gloss", angle=60)
    duct = loft("duct", [[(s, -0.185 + dy, z) for s, z in ring_smooth([(-0.17, 0.30), (-0.10, 0.52), (0.08, 0.52), (0.17, 0.36), (0.10, 0.18), (-0.10, 0.16)], 24)] for dy in (-0.012, 0.05)], "carbon")
    scoop = box("scoop", -0.17, -0.215, 0.36, 0.06, 0.05, 0.16, "carbon", 0.015)
    low = wing("winglet", [(-0.29, -0.10, 0.145, 0.10, 0.180), (-0.19, -0.14, 0.135, 0.12, 0.170)], "carbon", n=5, thick=0.05)
    parts += [fin, duct, scoop, low]
    for o in (duct, scoop, low):
        map_weave(o)
    for o in parts:                                # P() は s を軸距の半分だけずらすので、車輪の中心を原点に戻す
        for v in o.data.vertices:
            v.co.y += MID
    return parts


# ── 組み立て ──
def join(name, parts):
    for o in parts:
        if not o.data.uv_layers:
            o.data.uv_layers.new(name="UVMap")
    bpy.ops.object.select_all(action="DESELECT")
    for o in parts:
        o.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.join()
    o = bpy.context.view_layer.objects.active
    o.name = o.data.name = name
    return o


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    img = bpy.data.images.load(str(LIVERY))
    weave_img = bpy.data.images.load(str(WEAVE))
    material("livery", rough=0.38, metal=0.0, image=img)
    material("wheel", rough=0.55, image=img)
    material("tyre", "#26272a", rough=0.82)
    material("carbon", rough=0.36, metal=0.0, image=weave_img)
    material("gloss", "#101216", rough=0.16, metal=0.0)
    material("dark", "#08090b", rough=0.85)
    material("grey", "#8b9095", rough=0.5, metal=0.4)
    material("chrome", "#c4c9cd", rough=0.22, metal=0.9)
    material("steel", "#6d6963", rough=0.38, metal=0.9)
    material("lime", "#c9e02a", rough=0.7)
    material("helmet", "#eef0ee", rough=0.18)
    material("helmet_band", "#c9e02a", rough=0.18)
    material("visor", "#0b0d12", rough=0.05, metal=0.6)
    material("suit", "#0a5a4f", rough=0.85)
    material("light", "#5a0a0c", rough=0.4, emit="#c0161c")

    parts = make_body()
    for o in parts:
        if o.data.materials[0].name == "livery" and "mapped" not in o:
            map_livery(o)
        elif o.data.materials[0].name == "carbon":
            map_weave(o)
    body = join("body", parts)

    hub_src = make_front_hub()
    for tag, s, y, width in (("FL", 0.0, 0.8475, 0.305), ("FR", 0.0, -0.8475, 0.305), ("RL", WB, 0.7975, 0.405), ("RR", WB, -0.7975, 0.405)):
        hub = bpy.data.objects.new(f"hub_{tag}", None)
        bpy.context.scene.collection.objects.link(hub)
        hub.location = (y, s - MID, 0.36)
        w = join(f"wheel_{tag}", make_wheel(width))
        if y < 0:
            w.rotation_euler = (0, 0, math.pi)     # 右の車輪は半回転（名前が裏返らない）
            bpy.context.view_layer.update()
            w.data.transform(w.matrix_world)
            w.rotation_euler = (0, 0, 0)
        w.parent = hub
        if tag[0] == "F":
            ps = []
            for o in hub_src:
                c = o.copy()
                c.data = o.data.copy()
                bpy.context.scene.collection.objects.link(c)
                if y < 0:
                    m = mirrored(c)
                    bpy.data.objects.remove(c)
                    c = m
                for v in c.data.vertices:
                    v.co.z -= 0.36
                ps.append(c)
            d = join(f"duct_{tag}", ps)
            d.parent = hub
    for o in hub_src:
        bpy.data.objects.remove(o)
    return body


def bake():
    """車体は車輪も含めた全部の陰、車輪は回るので自分の形だけの陰（路面や車体の陰は入れない）"""
    bpy.context.view_layer.update()
    objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    still = [o for o in objs if not o.name.startswith("wheel_")]
    bake_ao(still, objs, ground=0.0)
    for w in objs:
        if w.name.startswith("wheel_"):
            bake_ao([w], [w], rays=32, reach=0.25, floor=0.35)


GLTF = dict(export_format="GLB", export_yup=True, export_animations=False, export_cameras=False, export_lights=False, export_tangents=False, export_vertex_color="ACTIVE", export_all_vertex_colors=False)


def pack(path, *steps):
    """gltf-transform（npm）で軽くする。形は meshopt（読み込み側は対応済み）"""
    npx = shutil.which("npx")
    if not npx:
        sys.exit("npx（Node.js）が見つかりません。glb を軽くするのに使います")
    for step in steps:
        subprocess.run([npx, "--yes", "@gltf-transform/cli@4", step[0], str(path), str(path), *step[1:]], check=True, stdout=subprocess.DEVNULL)


def export():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=str(OUT), export_image_format="JPEG", export_image_quality=88, **GLTF)
    tris = sum(len(p.vertices) - 2 for o in bpy.context.scene.objects if o.type == "MESH" for p in o.data.polygons)
    pts = [o.matrix_world @ Vector(c) for o in bpy.context.scene.objects if o.type == "MESH" for c in o.bound_box]
    size = [max(p[k] for p in pts) - min(p[k] for p in pts) for k in range(3)]
    low = min(p.z for p in pts)
    pack(OUT, ("meshopt", "--level", "medium"))
    print(f"f1-car.glb：三角形 {tris:,}・{OUT.stat().st_size / 1e6:.2f}MB・幅 {size[0]:.2f}m・全長 {size[1]:.2f}m・高さ {size[2]:.2f}m・一番低い所 {low:.3f}m")


def export_low():
    """席から見える、コースを周回する車（web/js/scene/cars.js）。同じ形を1つの物・1つの材質にまとめて、三角形を減らす。
    色は塗り分けの画像（car_livery.mask）で持ち、車ごとの色はサイトで掛ける"""
    copies = []
    for o in [o for o in bpy.context.scene.objects if o.type == "MESH"]:
        c = o.copy()
        c.data = o.data.copy()
        c.data.transform(o.matrix_world)
        c.parent = None
        c.matrix_world.identity()
        bpy.context.scene.collection.objects.link(c)
        layer = c.data.uv_layers.active.data
        for f in c.data.polygons:
            name = c.data.materials[f.material_index].name
            if name not in ("livery", "wheel"):
                for li in f.loop_indices:
                    layer[li].uv = swatch_uv(name)
        copies.append(c)
    car = join("car", copies)
    material("car", rough=0.35, image=bpy.data.images.load(str(MASK)))
    car.data.materials.clear()
    car.data.materials.append(MATS["car"])
    car.data.polygons.foreach_set("material_index", [0] * len(car.data.polygons))
    bpy.ops.object.select_all(action="DESELECT")
    car.select_set(True)
    bpy.ops.export_scene.gltf(filepath=str(LOW), use_selection=True, export_image_format="AUTO", **GLTF)
    pack(LOW, ("weld",), ("simplify", "--ratio", "0.13", "--error", "0.004"), ("meshopt", "--level", "medium"))
    print(f"f1-car-low.glb：{LOW.stat().st_size / 1e6:.2f}MB")
    bpy.data.objects.remove(car)


def render():
    """参照画像と同じ向きの絵（WORK/view_*.png）"""
    sc = bpy.context.scene
    names = {e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items}
    sc.render.engine = next((e for e in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT", "CYCLES") if e in names), "BLENDER_WORKBENCH")
    sc.render.resolution_x, sc.render.resolution_y = 1440, 810
    sc.view_settings.view_transform = "Standard"
    world = bpy.data.worlds.new("w")
    sc.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.85, 0.88, 0.9, 1)
    world.node_tree.nodes["Background"].inputs[1].default_value = 0.8
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
    sun.data.energy, sun.data.angle = 3.0, 0.1
    sun.rotation_euler = (math.radians(35), math.radians(25), 0)
    sc.collection.objects.link(sun)
    bpy.ops.mesh.primitive_plane_add(size=60)
    material("ground", "#c9cdcf", rough=0.7)
    bpy.context.object.data.materials.append(MATS["ground"])
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    views = {   # 位置（車の座標）, 見る点, 画角
        "side": ((1.444, 7.8, 0.45), (1.444, 0, 0.45), 44), "top": ((1.45, 0.001, 8.6), (1.45, 0, 0), 40),
        "front": ((-3.6, 0, 1.45), (0.6, 0, 0.42), 42), "quarter": ((-3.6, 2.9, 1.55), (0.95, 0, 0.42), 42),
        "rear": ((6.6, 3.6, 1.9), (1.7, 0, 0.45), 40), "chase": ((7.6, 0, 2.1), (0.5, 0, 0.6), 45),
    }
    for name, (pos, at, fov) in views.items():
        a, b = Vector(P(*pos)), Vector(P(*at))
        cam.location = a
        d = b - a
        cam.rotation_euler = d.to_track_quat("-Z", "X" if name == "top" else "Y").to_euler()
        if name == "top":                                 # 鼻先を左に
            cam.rotation_euler = (0, 0, -math.pi / 2)
        cam.data.angle = math.radians(fov)
        sc.render.filepath = str(WORK / f"view_{name}.png")
        bpy.ops.render.render(write_still=True)


build()
bake()
export()
export_low()
if "--render" in sys.argv:
    render()
