"""glTF（.glb）を書く小道具と、形を組み立てる小道具。blender_ref.py・model_*.py で使う。

座標はサイトと同じ（x＝東、y＝上・標高、z＝南、メートル）。glTF も「+Y が上」なので、そのまま書けば
ブラウザではサイトの位置に、Blender では X＝東・Y＝北・Z＝上 で出る。
"""
import json
import struct
from collections import defaultdict

import numpy as np
import shapely
from shapely.geometry import Polygon


def srgb_to_linear(hex_color):
    """"#rrggbb"（画面の色）→ glTF の色（光の量に比例する値）"""
    c = np.array([int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5)])
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4).round(4).tolist()


def face_normals(tri):
    """三角形 (N,3,3) の面の向き（単位ベクトル）"""
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)


def flip_to(tri, want):
    """面の向きが want（(N,3)）と逆の三角形は、頂点の順番を入れ替える（glTF は反時計回りが表）"""
    bad = (face_normals(tri) * want).sum(1) < 0
    tri[bad] = tri[bad][:, [0, 2, 1]]
    return tri


class Glb:
    def __init__(self):
        self.bin = bytearray()
        self.views, self.accessors, self.meshes, self.nodes = [], [], [], []
        self.materials, self.images, self.textures = [], [], []
        self.extensions = set()

    def _view(self, data, target=None):
        while len(self.bin) % 4:
            self.bin += b"\0"
        view = {"buffer": 0, "byteOffset": len(self.bin), "byteLength": len(data)}
        if target:
            view["target"] = target
        self.bin += data
        self.views.append(view)
        return len(self.views) - 1

    def _accessor(self, arr, kind, target=34962):
        arr = np.ascontiguousarray(arr)
        comp = {np.dtype(np.float32): 5126, np.dtype(np.uint32): 5125, np.dtype(np.uint16): 5123}[arr.dtype]
        acc = {"bufferView": self._view(arr.tobytes(), target), "componentType": comp,
               "count": len(arr), "type": kind}
        if kind == "VEC3":
            acc["min"], acc["max"] = arr.min(0).tolist(), arr.max(0).tolist()
        self.accessors.append(acc)
        return len(self.accessors) - 1

    def material(self, name, color=None, image=None, metallic=0.0, roughness=1.0, unlit=True,
                 mime="image/jpeg", alpha=None, double=False):
        """color は glTF の色（光の量に比例する値。画面の色 "#rrggbb" なら srgb_to_linear で直す）。
        image（JPEG のバイト列。mime="image/png" なら PNG）を渡すと貼る。unlit＝光を当てずに画像の色のまま見せる（航空写真用）。
        alpha="BLEND" で画像の透明な所を透かす（金網など）。double＝裏からも見える面"""
        m = {"name": name, "pbrMetallicRoughness": {"metallicFactor": metallic, "roughnessFactor": roughness}}
        if alpha:
            m["alphaMode"] = alpha
        if double:
            m["doubleSided"] = True
        if color is not None:
            m["pbrMetallicRoughness"]["baseColorFactor"] = list(color) + [1]
        if image is not None:
            self.images.append({"bufferView": self._view(image), "mimeType": mime})
            self.textures.append({"source": len(self.images) - 1})
            m["pbrMetallicRoughness"]["baseColorTexture"] = {"index": len(self.textures) - 1}
            if unlit:
                m["extensions"] = {"KHR_materials_unlit": {}}
                self.extensions.add("KHR_materials_unlit")
        self.materials.append(m)
        return len(self.materials) - 1

    def primitive(self, pos, normal, material, uv=None, index=None):
        attrs = {"POSITION": self._accessor(pos.astype(np.float32), "VEC3"),
                 "NORMAL": self._accessor(normal.astype(np.float32), "VEC3")}
        if uv is not None:
            attrs["TEXCOORD_0"] = self._accessor(uv.astype(np.float32), "VEC2")
        prim = {"attributes": attrs, "material": material}
        if index is not None:
            small = len(pos) < 65536       # 頂点が少なければ番号を2バイトで（ファイルが小さくなる）
            prim["indices"] = self._accessor(index.astype(np.uint16 if small else np.uint32), "SCALAR", 34963)
        return prim

    def mesh(self, name, pos=None, normal=None, material=None, uv=None, index=None, extras=None, primitives=None):
        """1つの物（ノード）。primitives を渡すと、材質ごとの部分をまとめた1つの物になる"""
        prims = primitives or [self.primitive(pos, normal, material, uv, index)]
        self.meshes.append({"name": name, "primitives": prims})
        node = {"name": name, "mesh": len(self.meshes) - 1}
        if extras:
            node["extras"] = extras
        self.nodes.append(node)

    def write(self, path):
        while len(self.bin) % 4:
            self.bin += b"\0"
        doc = {"asset": {"version": "2.0", "generator": "GRIDVIEW pipeline"},
               "scene": 0, "scenes": [{"nodes": list(range(len(self.nodes)))}],
               "nodes": self.nodes, "meshes": self.meshes, "materials": self.materials,
               "accessors": self.accessors, "bufferViews": self.views,
               "buffers": [{"byteLength": len(self.bin)}]}
        if self.images:
            doc.update(images=self.images, textures=self.textures)
        if self.extensions:
            doc["extensionsUsed"] = sorted(self.extensions)
        js = json.dumps(doc, ensure_ascii=False).encode("utf-8")
        js += b" " * (-len(js) % 4)
        total = 12 + 8 + len(js) + 8 + len(self.bin)
        with open(path, "wb") as f:
            f.write(struct.pack("<III", 0x46546C67, 2, total))
            f.write(struct.pack("<II", len(js), 0x4E4F534A) + js)
            f.write(struct.pack("<II", len(self.bin), 0x004E4942) + bytes(self.bin))


class Builder:
    """材質ごとに三角形を集めて、最後に1つの物として glb に書く（材質の数＝ブラウザで描く回数）"""

    def __init__(self, up=()):
        """up：真上向きの光の当たり方にする材質（地面に貼る板。面ごとの向きで陰がまだらにならないように）"""
        self.up = set(up)
        self.tris = defaultdict(list)
        self.uv_tris = defaultdict(list)   # 画像を貼る面：材質 → [(三角形 (N,3,3), UV (N,3,2))]

    def add(self, mat, tri, want):
        """三角形 (N,3,3) を、面の向きが want（(N,3) か (3,)）になるようにそろえて足す"""
        tri = np.asarray(tri, dtype=np.float64).reshape(-1, 3, 3)
        want = np.broadcast_to(np.asarray(want, dtype=np.float64), (len(tri), 3))
        self.tris[mat].append(flip_to(tri.copy(), want))

    def quad(self, mat, a, b, c, d, want):
        self.add(mat, [[a, b, c], [a, c, d]], want)

    def textured_quad(self, mat, a, b, c, d, uv, want):
        """画像を貼る四角（a 左下・b 右下・c 右上・d 左上、正面から見て）。uv＝画像の (左, 上, 右, 下)、0〜1・上が0"""
        u0, v0, u1, v1 = uv
        want = np.asarray(want, dtype=np.float64)
        right = np.cross(-want, [0.0, 1.0, 0.0])   # 正面から見た右（字が左右反転しないように、左右を確かめる）
        if (np.asarray(b, dtype=np.float64) - np.asarray(a, dtype=np.float64)) @ right < 0:
            a, b, c, d = b, a, d, c
        tri = np.array([[a, b, c], [a, c, d]], dtype=np.float64)
        tuv = np.array([[[u0, v1], [u1, v1], [u1, v0]], [[u0, v1], [u1, v0], [u0, v0]]], dtype=np.float64)
        if (face_normals(tri)[0] @ want) < 0:
            tri, tuv = tri[:, [0, 2, 1]], tuv[:, [0, 2, 1]]
        self.uv_tris[mat].append((tri, tuv))

    def box(self, mat, center, size, u, sides="all"):
        """向きのある箱。u＝横の向き（x-z の単位ベクトル）、size＝(u方向の幅, 高さ, u に直角な奥行き)。
        sides に "nobottom" を渡すと底の面を作らない（地面に埋まる物）"""
        u = np.array([u[0], 0.0, u[1]])
        v = np.array([0.0, 1.0, 0.0])
        w = np.cross(u, v)
        c = np.asarray(center, dtype=np.float64)
        hu, hv, hw = size[0] / 2, size[1] / 2, size[2] / 2
        for axis, half, others in ((u, hu, (v * hv, w * hw)), (v, hv, (u * hu, w * hw)), (w, hw, (u * hu, v * hv))):
            for sgn in (1, -1):
                if sides == "nobottom" and axis is v and sgn < 0:
                    continue
                f = c + axis * half * sgn
                p, q = others
                self.quad(mat, f - p - q, f + p - q, f + p + q, f - p + q, axis * sgn)

    def hexa(self, mat, bottom, top, top_mat=None):
        """凸な六面体：bottom・top はそれぞれ4つの角（同じ順番で回る）。面は外向きにそろえる"""
        bottom, top = np.asarray(bottom, dtype=np.float64), np.asarray(top, dtype=np.float64)
        c = np.vstack([bottom, top]).mean(0)
        faces = [(bottom[[0, 1, 2, 3]], mat), (top[[0, 1, 2, 3]], top_mat or mat)]
        for k in range(4):
            j = (k + 1) % 4
            faces.append((np.array([bottom[k], bottom[j], top[j], top[k]]), mat))
        for f, m in faces:
            self.quad(m, *f, f.mean(0) - c)

    def prism(self, wall_mat, roof_mat, poly, base, top):
        """平面の多角形（shapely）を base から top まで立ち上げる（壁と屋上。底は作らない）"""
        polys = getattr(poly, "geoms", [poly])
        for pg in polys:
            if pg.is_empty or pg.area < 0.5:
                continue
            pg = shapely.orient_polygons(pg)
            for ring in [pg.exterior, *pg.interiors]:
                pts = np.array(ring.coords)[:-1]
                for k in range(len(pts)):
                    (ax, az), (bx, bz) = pts[k], pts[(k + 1) % len(pts)]
                    if abs(ax - bx) + abs(az - bz) < 1e-6:
                        continue
                    out = np.array([bz - az, 0, -(bx - ax)])     # 反時計回りの外周の外向き（穴は時計回りなので内向き＝穴の外向き）
                    self.quad(wall_mat, [ax, base, az], [bx, base, bz], [bx, top, bz], [ax, top, az], out)
            for t in shapely.constrained_delaunay_triangles(pg).geoms:
                c = np.array(t.exterior.coords)[:3]
                self.add(roof_mat, [[[x, top, z] for x, z in c]], [0, 1, 0])

    def railing(self, mat, a, b, ya, yb, height=1.1, every=1.5, rails=(0.55, 1.1), post=0.05, tube=0.05):
        """手すり：平面の点 a→b（x-z）、足もとの高さ ya→yb。柱（every m ごと）と横の棒（rails の高さ）"""
        a, b = np.asarray(a, dtype=np.float64), np.asarray(b, dtype=np.float64)
        L = float(np.linalg.norm(b - a))
        if L < 0.1:
            return
        u = (b - a) / L
        n = max(1, int(round(L / every)))
        for k in range(n + 1):
            f = k / n
            p = a + (b - a) * f
            y = ya + (yb - ya) * f
            self.box(mat, [p[0], y + height / 2, p[1]], (post, height, post), u, "nobottom")
        for h in rails:
            # 足もとの高さが変わるときは、棒も同じだけ傾ける（箱を両端の高さに合わせて作る）
            w = np.array([-u[1], u[0]]) * tube / 2
            lo = lambda p, y: [[p[0] - w[0], y + h - tube / 2, p[1] - w[1]], [p[0] + w[0], y + h - tube / 2, p[1] + w[1]]]
            hi = lambda p, y: [[p[0] - w[0], y + h + tube / 2, p[1] - w[1]], [p[0] + w[0], y + h + tube / 2, p[1] + w[1]]]
            bottom = lo(a, ya) + lo(b, yb)[::-1]
            top = hi(a, ya) + hi(b, yb)[::-1]
            self.hexa(mat, bottom, top)

    def triangle_count(self):
        out = {m: sum(len(t) for t in lst) for m, lst in self.tris.items()}
        for m, lst in self.uv_tris.items():
            out[m] = out.get(m, 0) + sum(len(t) for t, _ in lst)
        return out

    def rename(self, names):
        """材質の名前 → glb の材質の番号 に付け替える"""
        self.up = {names[k] for k in self.up if k in names}
        self.tris = {names[k]: v for k, v in self.tris.items()}
        self.uv_tris = {names[k]: v for k, v in self.uv_tris.items()}

    def to_glb(self, glb, name, extras=None):
        prims = []
        for mat, lst in self.uv_tris.items():
            tri = np.concatenate([t for t, _ in lst])
            uv = np.concatenate([u for _, u in lst]).reshape(-1, 2)
            pos = tri.reshape(-1, 3)
            nrm = np.repeat(face_normals(tri), 3, axis=0)
            key = np.hstack([np.round(pos, 4), np.round(nrm, 2), np.round(uv, 4)])
            uniq, inverse = np.unique(key, axis=0, return_inverse=True)
            prims.append(glb.primitive(uniq[:, :3], uniq[:, 3:6], mat, uv=uniq[:, 6:], index=inverse.ravel()))
        for mat, lst in self.tris.items():
            tri = np.concatenate(lst)
            pos = tri.reshape(-1, 3)
            nrm = np.repeat(face_normals(tri), 3, axis=0)
            if mat in self.up:
                nrm[:] = [0.0, 1.0, 0.0]
            # 同じ頂点（位置・向きが同じ）をまとめて番号で指す（ファイルが小さくなる）。
            # 向きは1°未満の違いなら同じとみなす（地面に沿わせた板の頂点をまとめられる）
            key = np.hstack([np.round(pos, 4), np.round(nrm, 2)])
            uniq, inverse = np.unique(key, axis=0, return_inverse=True)
            prims.append(glb.primitive(uniq[:, :3], uniq[:, 3:], mat, index=inverse.ravel()))
        glb.mesh(name, primitives=prims, extras=extras)


def polygon(ring):
    p = Polygon(ring)
    return p if p.is_valid else p.buffer(0)
