// 航空写真の下敷き（国土地理院 シームレス空中写真。pipeline/ortho.py が地形の格子に合わせて切り分けたもの）
//
// 地形と同じ格子の点に写真を貼り、地面から LIFT だけ浮かせて重ねる。
// 路面・芝・縁石など地面に貼りついた物は写真で隠れ、建物・スタンド・木は写真の上に突き出すので、
// 「3Dの形が写真のどこからずれているか」を見比べられる。
// 写真（合計数MB）は、切り替えを初めて押したときに読み込む。ふだんは読み込まない。
import * as THREE from "three";

const LIFT = 0.6;   // 地面から浮かせる高さ(m)。路面（地面＋0.1m前後）と縁石が隠れる高さ

export function createOrthoOverlay(data, world) {
  const meta = data.ortho;
  const group = new THREE.Group();
  group.name = "ortho";
  group.visible = false;
  group.userData.noAO = true;   // 陰の計算では無いものとして扱う（下の地形・建物から陰を作る）

  const materials = [];
  let opacity = 0.85;
  let loading = null;

  // 写真1枚ぶん：地形の格子 (i0..i1, j0..j1) の点をそのまま使う（地形の面とぴったり重なる）
  function chunkGeometry(c) {
    const { nx, x0, z0, spacing } = data.scene.terrain;
    const w = c.i1 - c.i0 + 1, h = c.j1 - c.j0 + 1;
    const pos = new Float32Array(w * h * 3);
    const uv = new Float32Array(w * h * 2);
    for (let j = 0; j < h; j++) {
      for (let i = 0; i < w; i++) {
        const gi = c.i0 + i, gj = c.j0 + j, k = j * w + i;
        pos[k * 3] = x0 + gi * spacing;
        pos[k * 3 + 1] = data.heights[gj * nx + gi] + LIFT;
        pos[k * 3 + 2] = z0 + gj * spacing;
        uv[k * 2] = i / (w - 1);
        uv[k * 2 + 1] = 1 - j / (h - 1);   // 写真は北（-z）が上の行
      }
    }
    const index = [];
    for (let j = 0; j < h - 1; j++) {
      for (let i = 0; i < w - 1; i++) {
        const a = j * w + i, b = a + 1, cc = a + w, d = cc + 1;
        index.push(a, cc, b, b, cc, d);   // 地形（terrain.js）と同じ向きの三角形
      }
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.BufferAttribute(pos, 3));
    geo.setAttribute("uv", new THREE.BufferAttribute(uv, 2));
    geo.setIndex(index);
    return geo;
  }

  function load() {
    loading ??= (async () => {
      const loader = new THREE.TextureLoader();
      const aniso = world.renderer.capabilities.getMaxAnisotropy();
      await Promise.all(meta.chunks.map(async (c) => {
        const tex = await loader.loadAsync("assets/" + c.file);
        tex.colorSpace = THREE.SRGBColorSpace;
        tex.wrapS = tex.wrapT = THREE.ClampToEdgeWrapping;
        tex.anisotropy = Math.min(8, aniso);
        const mat = new THREE.MeshBasicMaterial({ map: tex, transparent: true, opacity, depthWrite: false });
        materials.push(mat);
        const mesh = new THREE.Mesh(chunkGeometry(c), mat);
        mesh.renderOrder = 1;   // 地形・路面より後に描く
        mesh.userData.noAO = true;
        group.add(mesh);
      }));
    })();
    return loading;
  }

  return {
    group,
    available: Boolean(meta?.chunks?.length),
    attribution: meta?.attribution ?? "",
    get visible() { return group.visible; },
    async setVisible(on) {
      if (on && this.available) await load();
      group.visible = on && this.available;
      world.invalidate();
      world.wake();
    },
    setOpacity(v) {
      opacity = v;
      for (const m of materials) m.opacity = v;
      world.wake();
    },
  };
}
