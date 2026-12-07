"""⑪ Blender 用の下敷き：1棟の建物のまわりを、サイトと同じ座標の glTF（.glb）に書き出す。

  python blender_ref.py ピットビル            # 建物の名前（structures.json の name）
  python blender_ref.py 184422099 --radius 200  # 建物のID（OSM の way の番号）、まわり何mまで入れるか

  → cache/blender_ref/ref_<ID>.glb

中身（どれもサイトと同じメートル座標。Blender に読み込むと X＝東、Y＝北、Z＝上・標高）：
  ・地面 … サイトの地形（整地したあと）に航空写真を貼ったもの
  ・建物 … 今サイトに出している箱（差し替える建物はオレンジ、まわりは灰色）

Blender では、この下敷きの上でモデルを作る。書き出すときは下敷きを消して（または選んだ物だけにして）、
glTF（+Y が上）で web/assets/models/ に置き、models.json に replaces（隠す建物のID）を書く。
position は書かなくてよい（下敷きと同じ座標で作っているので、そのままの位置に出る）。
"""
import argparse
import io
import json

import numpy as np
import shapely
from PIL import Image
from shapely.geometry import Polygon

import config as C
import ortho
from glb import Glb, face_normals, flip_to

OUT_DIR = C.CACHE / "blender_ref"


# ── サイトと同じ地形を読む（terrain.bin は build.py が整地したあとの高さ） ──
class Ground:
    def __init__(self):
        scene = json.loads((C.OUT / "scene.json").read_text(encoding="utf-8"))
        t = scene["terrain"]
        self.x0, self.z0, self.sp, self.nx, self.nz = t["x0"], t["z0"], t["spacing"], t["nx"], t["nz"]
        self.h = np.fromfile(C.OUT / t["file"], dtype="<f4").reshape(self.nz, self.nx)

    def at(self, x, z):
        """ブラウザの groundHeight（data.js）と同じ双一次補間"""
        fx = np.clip((np.asarray(x) - self.x0) / self.sp, 0, self.nx - 1.001)
        fz = np.clip((np.asarray(z) - self.z0) / self.sp, 0, self.nz - 1.001)
        i, j = np.floor(fx).astype(int), np.floor(fz).astype(int)
        a, b = fx - i, fz - j
        h = self.h
        return (h[j, i] * (1 - a) + h[j, i + 1] * a) * (1 - b) + (h[j + 1, i] * (1 - a) + h[j + 1, i + 1] * a) * b

    def surface(self, x, z):
        """ブラウザの地形の面（terrain.js の三角形。マスを右上→左下の対角線で割る）の高さ。
        地面に貼る板は、at（双一次）ではなくこちらに合わせると地面から浮かない・埋まらない"""
        fx = np.clip((np.asarray(x) - self.x0) / self.sp, 0, self.nx - 1.001)
        fz = np.clip((np.asarray(z) - self.z0) / self.sp, 0, self.nz - 1.001)
        i, j = np.floor(fx).astype(int), np.floor(fz).astype(int)
        a, b = fx - i, fz - j
        h = self.h
        h00, h10, h01, h11 = h[j, i], h[j, i + 1], h[j + 1, i], h[j + 1, i + 1]
        lower = h00 + (h10 - h00) * a + (h01 - h00) * b
        upper = h11 + (h01 - h11) * (1 - a) + (h10 - h11) * (1 - b)
        return np.where(a + b <= 1, lower, upper)


def prism(ring, height, ground):
    """今サイトに出している建物の箱（structures.js の buildingParts と同じ高さの決め方）。三角形 (N,3,3) を返す"""
    poly = Polygon(ring)
    if not poly.is_valid:
        poly = poly.buffer(0)
    poly = shapely.orient_polygons(poly)          # 外周を反時計回り（x-z 平面で）にそろえる
    pts = np.array(poly.exterior.coords)[:-1]
    g = ground.at(pts[:, 0], pts[:, 1])
    base = g.min() - 1
    top = max(g.min() + height, g.max() + min(height, 2.5))
    tris = []
    n = len(pts)
    for k in range(n):
        (ax, az), (bx, bz) = pts[k], pts[(k + 1) % n]
        a0, b0, b1, a1 = [ax, base, az], [bx, base, bz], [bx, top, bz], [ax, top, az]
        quad = np.array([[a0, b0, b1], [a0, b1, a1]], dtype=np.float64)
        out = np.array([bz - az, 0, -(bx - ax)])          # 反時計回りの多角形の外向き（x-z 平面）
        tris.append(flip_to(quad, np.tile(out, (2, 1))))
    for t in shapely.constrained_delaunay_triangles(poly).geoms:
        c = np.array(t.exterior.coords)[:3]
        tri = np.array([[[x, top, z] for x, z in c]])
        tris.append(flip_to(tri, np.array([[0, 1, 0]])))
    return np.concatenate(tris)


def terrain_patch(glb, ground, photo, cx, cz, radius):
    """建物のまわりの地形（サイトの地形の格子の点そのまま）に、航空写真を貼る"""
    i0 = int(max(0, np.floor((cx - radius - ground.x0) / ground.sp)))
    i1 = int(min(ground.nx - 1, np.ceil((cx + radius - ground.x0) / ground.sp)))
    j0 = int(max(0, np.floor((cz - radius - ground.z0) / ground.sp)))
    j1 = int(min(ground.nz - 1, np.ceil((cz + radius - ground.z0) / ground.sp)))
    xs = ground.x0 + np.arange(i0, i1 + 1) * ground.sp
    zs = ground.z0 + np.arange(j0, j1 + 1) * ground.sp
    w, h = len(xs), len(zs)
    gx, gz = np.meshgrid(xs, zs)
    pos = np.stack([gx, ground.h[j0:j1 + 1, i0:i1 + 1], gz], -1).reshape(-1, 3)
    uv = np.stack(np.meshgrid(np.arange(w) / (w - 1), np.arange(h) / (h - 1)), -1).reshape(-1, 2)  # glTF の v は下向き
    a = (np.arange(h - 1)[:, None] * w + np.arange(w - 1)[None, :]).ravel()
    index = np.stack([a, a + w, a + 1, a + 1, a + w, a + w + 1], 1).reshape(-1, 3)
    if face_normals(pos[index[:1]])[0, 1] < 0:
        index = index[:, [0, 2, 1]]
    # 頂点の向き：まわりの面の向きの平均
    fn = np.cross(pos[index[:, 1]] - pos[index[:, 0]], pos[index[:, 2]] - pos[index[:, 0]])
    normal = np.zeros_like(pos)
    for k in range(3):
        np.add.at(normal, index[:, k], fn)
    normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-9)

    image = None
    if photo is not None:
        px_w = int(round((xs[-1] - xs[0]) / C.ORTHO_RES))
        px_h = int(round((zs[-1] - zs[0]) / C.ORTHO_RES))
        buf = io.BytesIO()
        Image.fromarray(ortho.render_chunk(photo, xs[0], zs[0], px_w, px_h)).save(buf, "JPEG", quality=88)
        image = buf.getvalue()
    mat = glb.material("地面（航空写真）", color=None if image else (0.8, 0.8, 0.78), image=image)
    glb.mesh("地面", pos, normal, mat, uv=uv, index=index.ravel())
    return xs[0], xs[-1], zs[0], zs[-1]


def main():
    ap = argparse.ArgumentParser(description="Blender 用の下敷き（建物のまわりの地形＋航空写真＋今の箱）を書き出す")
    ap.add_argument("building", help="建物の名前か ID（structures.json）")
    ap.add_argument("--radius", type=float, default=150.0, help="建物の中心からまわり何mまで入れるか")
    args = ap.parse_args()

    st = json.loads((C.OUT / "structures.json").read_text(encoding="utf-8"))
    hits = [b for b in st["buildings"] if args.building in (str(b["id"]), b["name"])]
    if not hits:
        raise SystemExit(f"建物が見つかりません：{args.building}（structures.json の name か id）")
    if len(hits) > 1:
        print("同じ名前の建物が複数あります。ID で指定してください：", ", ".join(str(b["id"]) for b in hits))
        raise SystemExit(1)
    target = hits[0]

    ground, photo = Ground(), ortho.load()
    if photo is None:
        print("航空写真がまだ無いので、地面は無地になります（python fetch.py で取得）")
    c = np.array(target["footprint"]).mean(0)
    glb = Glb()
    x0, x1, z0, z1 = terrain_patch(glb, ground, photo, c[0], c[1], args.radius)
    orange = glb.material("差し替える建物", color=(0.95, 0.55, 0.2))
    gray = glb.material("まわりの建物", color=(0.75, 0.76, 0.74))

    count = 0
    for b in st["buildings"]:
        fp = np.array(b["footprint"])
        m = fp.mean(0)
        if not (x0 <= m[0] <= x1 and z0 <= m[1] <= z1):
            continue
        try:
            tri = prism(b["footprint"], b["height"], ground)
        except Exception:
            continue    # 形が壊れている建物（サイトでも飛ばしている）
        nrm = np.repeat(face_normals(tri), 3, axis=0)
        is_target = b["id"] == target["id"]
        glb.mesh(f"建物 {b['id']} {b['name']}".strip(), tri.reshape(-1, 3), nrm, orange if is_target else gray,
                 extras={"buildingId": str(b["id"]), "replace": is_target})
        count += 1

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUT_DIR / f"ref_{target['id']}.glb"
    glb.write(path)
    print(f"{target['name'] or target['id']}（ID {target['id']}）のまわり {args.radius:.0f}m："
          f"建物 {count} 棟 → {path}")
    print(f'models.json には "replaces": ["{target["id"]}"] と書く')


if __name__ == "__main__":
    main()
