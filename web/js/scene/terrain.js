// 地形：高さの格子から面を作り、白い模型のような質感に等高線を引く
import * as THREE from "three";

export function createTerrain({ scene: data, heights }) {
  const t = data.terrain;
  const { nx, nz, x0, z0, spacing } = t;

  const pos = new Float32Array(nx * nz * 3);
  for (let j = 0; j < nz; j++) {
    for (let i = 0; i < nx; i++) {
      const k = (j * nx + i) * 3;
      pos[k] = x0 + i * spacing;
      pos[k + 1] = heights[j * nx + i];
      pos[k + 2] = z0 + j * spacing;
    }
  }
  const index = [];
  for (let j = 0; j < nz - 1; j++) {
    for (let i = 0; i < nx - 1; i++) {
      const a = j * nx + i, b = a + 1, c = a + nx, d = c + 1;
      index.push(a, c, b, b, c, d);
    }
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.BufferAttribute(pos, 3));
  geo.setIndex(index);
  geo.computeVertexNormals();

  const mat = new THREE.MeshStandardMaterial({ color: 0xdfe1dc, roughness: 1, metalness: 0 });
  // 等高線（2.5mごと、10mごとに少し濃く）。上から見たとき地形の起伏が読めるように
  mat.onBeforeCompile = (shader) => {
    shader.vertexShader = shader.vertexShader
      .replace("#include <common>", "#include <common>\nvarying float vWorldY;")
      .replace("#include <worldpos_vertex>", "#include <worldpos_vertex>\nvWorldY = (modelMatrix * vec4(transformed, 1.0)).y;");
    shader.fragmentShader = shader.fragmentShader
      .replace("#include <common>", "#include <common>\nvarying float vWorldY;\nfloat contour(float y, float step){ float f = abs(fract(y/step - 0.5) - 0.5) * step; return 1.0 - smoothstep(0.0, fwidth(y) * 1.2, f); }")
      .replace("#include <color_fragment>", "#include <color_fragment>\nfloat c = max(contour(vWorldY, 2.5) * 0.06, contour(vWorldY, 10.0) * 0.13);\ndiffuseColor.rgb *= 1.0 - c;");
  };

  const mesh = new THREE.Mesh(geo, mat);
  mesh.receiveShadow = true;
  mesh.name = "terrain";

  // 範囲の外は平らな台座にして、霧で溶かす
  let minH = Infinity;
  for (const h of heights) minH = Math.min(minH, h);
  const base = new THREE.Mesh(
    new THREE.PlaneGeometry(30000, 30000).rotateX(-Math.PI / 2),
    new THREE.MeshStandardMaterial({ color: 0xd6d9d5, roughness: 1 })
  );
  base.position.y = minH - 2;
  base.receiveShadow = true;

  // 地形の四辺に側面をつけて、模型の台のような塊に見せる
  const sidePos = [];
  const edges = [
    [...Array(nx).keys()].map((i) => i),                          // 北辺
    [...Array(nz).keys()].map((j) => j * nx + nx - 1),            // 東辺
    [...Array(nx).keys()].map((i) => (nz - 1) * nx + nx - 1 - i), // 南辺
    [...Array(nz).keys()].map((j) => (nz - 1 - j) * nx),          // 西辺
  ];
  for (const edge of edges) {
    for (let k = 0; k < edge.length - 1; k++) {
      const p = edge[k] * 3, q = edge[k + 1] * 3;
      const [ax, ay, az] = [pos[p], pos[p + 1], pos[p + 2]];
      const [bx, by, bz] = [pos[q], pos[q + 1], pos[q + 2]];
      const y0 = minH - 2;
      sidePos.push(ax, ay, az, ax, y0, az, bx, by, bz, bx, by, bz, ax, y0, az, bx, y0, bz);
    }
  }
  const sideGeo = new THREE.BufferGeometry();
  sideGeo.setAttribute("position", new THREE.Float32BufferAttribute(sidePos, 3));
  sideGeo.computeVertexNormals();
  const sides = new THREE.Mesh(sideGeo, new THREE.MeshStandardMaterial({ color: 0xc3c7c3, roughness: 1, side: THREE.DoubleSide }));

  const group = new THREE.Group();
  group.add(mesh, base, sides);
  return group;
}
