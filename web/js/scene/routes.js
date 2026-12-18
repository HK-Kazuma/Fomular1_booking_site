// ゲートから席までのルート線（地形に沿わせた帯）と、ゲートの柱。
// 中身は booking/guide.js の buildRoute が作る（区間ごとの点の並びと坂の分類）。ここは描くだけ
import * as THREE from "three";

// 坂の色（カードの凡例と同じ。style.css の --slope-*）
export const SLOPE_COLORS = { up: 0xd9480f, down: 0x1971c2, flat: 0x2f9e44, unknown: 0x56606a };
const WIDTH = 5;     // 帯の幅 m（上空から見えるように実際の道より太く）
const LIFT = 1.2;    // 地面から浮かせる高さ m
const STEP = 4;      // 点と点の間をこの間隔で区切り、地面の高さを拾い直す（点の間の起伏に沿わせる）

export function createRouteLine(world, groundHeight) {
  const group = new THREE.Group();
  group.name = "ルート線";
  group.visible = false;
  world.scene.add(group);
  const materials = Object.fromEntries(Object.entries(SLOPE_COLORS).map(([k, c]) => [k,
    new THREE.MeshBasicMaterial({ color: c, transparent: true, opacity: 0.92, depthTest: false, depthWrite: false, side: THREE.DoubleSide })]));
  const gateMat = new THREE.MeshBasicMaterial({ color: 0x1e2a32, depthTest: false, depthWrite: false });

  // [x, z] の並び → STEP ごとに区切った点（高さは地面から）
  function densify(points) {
    const out = [];
    for (let i = 0; i < points.length - 1; i++) {
      const [x0, z0] = points[i], [x1, z1] = points[i + 1];
      const n = Math.max(1, Math.ceil(Math.hypot(x1 - x0, z1 - z0) / STEP));
      for (let k = 0; k < n; k++) out.push([x0 + ((x1 - x0) * k) / n, z0 + ((z1 - z0) * k) / n]);
    }
    out.push(points[points.length - 1]);
    return out.map(([x, z]) => new THREE.Vector3(x, groundHeight(x, z) + LIFT, z));
  }

  // 点の並び → 幅 WIDTH の帯（進む向きに直角な方向へ左右に広げる）
  function ribbon(pts) {
    const pos = [];
    const index = [];
    const side = new THREE.Vector3();
    for (let i = 0; i < pts.length; i++) {
      const a = pts[Math.max(0, i - 1)], b = pts[Math.min(pts.length - 1, i + 1)];
      side.set(-(b.z - a.z), 0, b.x - a.x).normalize().multiplyScalar(WIDTH / 2);
      pos.push(pts[i].x + side.x, pts[i].y, pts[i].z + side.z, pts[i].x - side.x, pts[i].y, pts[i].z - side.z);
      if (i > 0) { const k = i * 2; index.push(k - 2, k - 1, k, k - 1, k + 1, k); }
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
    g.setIndex(index);
    return g;
  }

  function gatePin([x, z]) {
    const pin = new THREE.Group();
    const y = groundHeight(x, z);
    const pole = new THREE.Mesh(new THREE.CylinderGeometry(1, 1, 30, 8), gateMat);
    pole.position.set(x, y + 15, z);
    const head = new THREE.Mesh(new THREE.SphereGeometry(5, 16, 10), gateMat);
    head.position.set(x, y + 32, z);
    for (const m of [pole, head]) { m.renderOrder = 21; pin.add(m); }
    return pin;
  }

  function clear() {
    for (const c of [...group.children]) {
      c.traverse((o) => o.geometry?.dispose());
      group.remove(c);
    }
  }

  return {
    group,
    // route … buildRoute の結果。点が2つ以上ある区間だけ描く
    show(route) {
      clear();
      if (!route) { group.visible = false; return; }
      for (const seg of route.segments) {
        if (seg.points.length < 2) continue;
        const m = new THREE.Mesh(ribbon(densify(seg.points)), materials[seg.kind] ?? materials.unknown);
        m.renderOrder = 20;   // 建物や木に隠れないように、いちばん後に重ねて描く
        group.add(m);
      }
      if (route.gate?.point) group.add(gatePin(route.gate.point));
      group.visible = group.children.length > 0;
      world.wake();
    },
    hide() {
      if (!group.visible) return;
      clear();
      group.visible = false;
      world.wake();
    },
  };
}

// ルート全体が入るカメラの位置（中心と半径）。描ける点が無ければ null
export function routeFrame(route, groundHeight) {
  const box = new THREE.Box3();
  for (const seg of route?.segments ?? []) {
    if (seg.points.length < 2) continue;
    for (const [x, z] of seg.points) box.expandByPoint(new THREE.Vector3(x, groundHeight(x, z), z));
  }
  if (route?.gate?.point) {
    const [x, z] = route.gate.point;
    box.expandByPoint(new THREE.Vector3(x, groundHeight(x, z), z));
  }
  if (box.isEmpty()) return null;
  const size = box.getSize(new THREE.Vector3());
  return { target: box.getCenter(new THREE.Vector3()), radius: Math.max(size.x, size.z) * 1.4 + 160 };
}
