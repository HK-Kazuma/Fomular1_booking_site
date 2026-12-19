// ゲートから席までのルート線（地形に沿わせた帯）と、進む向きに流れる矢印、ゲートと席の入口の柱。
// 中身は booking/guide.js の buildRoute が作る（区間ごとの点の並びと坂の分類）。ここは描くだけ
// 施設のアイコン（トイレ・自販機など）は 3D ではなく画面の上の札（ui/facilityPins.js）
import * as THREE from "three";

// 坂の色（カードの凡例と同じ。style.css の --slope-*）
export const SLOPE_COLORS = { up: 0xd9480f, down: 0x1971c2, flat: 0x2f9e44, unknown: 0x56606a };
const WIDTH = 5;     // 帯の幅 m（上空から見えるように実際の道より太く）
const LIFT = 1.2;    // 地面から浮かせる高さ m
const STEP = 4;      // 点と点の間をこの間隔で区切り、地面の高さを拾い直す（点の間の起伏に沿わせる）
const ARROW_GAP = 22;    // 矢印の間隔 m
const ARROW_SPEED = 14;  // 矢印が流れる速さ m/秒（実際の歩く速さではなく、向きが分かるための演出）
const ARROW_SIZE = 4.2;  // 矢印の大きさ m（帯の幅より少し小さく）
const MOTION_REDUCED = () => globalThis.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

// 矢印の形（帯の上に寝かせた「く」の字。+z が進む向き）
function arrowGeometry() {
  const s = ARROW_SIZE, t = s * 0.32;
  const shape = new THREE.Shape();
  shape.moveTo(0, s * 0.5);
  shape.lineTo(s * 0.5, -s * 0.1);
  shape.lineTo(s * 0.5 - t * 0.9, -s * 0.1 - t * 0.6);
  shape.lineTo(0, s * 0.5 - t * 1.1);
  shape.lineTo(-s * 0.5 + t * 0.9, -s * 0.1 - t * 0.6);
  shape.lineTo(-s * 0.5, -s * 0.1);
  shape.closePath();
  const g = new THREE.ShapeGeometry(shape);
  g.rotateX(Math.PI / 2);   // 形の +y（先端）を +z に、面を上向きに
  return g;
}

export function createRouteLine(world, groundHeight) {
  const group = new THREE.Group();
  group.name = "ルート線";
  group.visible = false;
  world.scene.add(group);
  const materials = Object.fromEntries(Object.entries(SLOPE_COLORS).map(([k, c]) => [k,
    new THREE.MeshBasicMaterial({ color: c, transparent: true, opacity: 0.92, depthTest: false, depthWrite: false, side: THREE.DoubleSide })]));
  const gateMat = new THREE.MeshBasicMaterial({ color: 0x1e2a32, depthTest: false, depthWrite: false });
  const entranceMat = new THREE.MeshBasicMaterial({ color: 0x6741d9, depthTest: false, depthWrite: false });
  const arrowMat = new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.95, depthTest: false, depthWrite: false, side: THREE.DoubleSide });
  const arrowGeo = arrowGeometry();

  // 流れる矢印：ルート全体（ゲート → 席の入口）を1本につないだ線の上を、一定の間隔で進む
  let arrows = null;     // { mesh, pts: [Vector3], dist: [累積の長さ], total, offset }
  const tmpM = new THREE.Matrix4(), tmpQ = new THREE.Quaternion(), tmpP = new THREE.Vector3(), tmpD = new THREE.Vector3();
  const FWD = new THREE.Vector3(0, 0, 1), ONE = new THREE.Vector3(1, 1, 1);
  function sampleAt(d, out, dir) {
    const { pts, dist } = arrows;
    let lo = 0, hi = dist.length - 1;
    while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (dist[mid] <= d) lo = mid; else hi = mid; }
    const span = dist[hi] - dist[lo] || 1;
    out.lerpVectors(pts[lo], pts[hi], (d - dist[lo]) / span);
    dir.subVectors(pts[hi], pts[lo]).setY(0).normalize();
  }
  function placeArrows() {
    if (!arrows) return;
    const { mesh, total } = arrows;
    for (let i = 0; i < mesh.count; i++) {
      const d = (arrows.offset + i * ARROW_GAP) % total;
      sampleAt(d, tmpP, tmpD);
      tmpP.y += 0.15;
      tmpQ.setFromUnitVectors(FWD, tmpD);
      mesh.setMatrixAt(i, tmpM.compose(tmpP, tmpQ, ONE));
    }
    mesh.instanceMatrix.needsUpdate = true;
  }
  function buildArrows(chain) {
    if (chain.length < 2) return;
    const dist = [0];
    for (let i = 1; i < chain.length; i++) dist.push(dist[i - 1] + Math.hypot(chain[i].x - chain[i - 1].x, chain[i].z - chain[i - 1].z));
    const total = dist[dist.length - 1];
    const count = Math.max(1, Math.floor(total / ARROW_GAP));
    const mesh = new THREE.InstancedMesh(arrowGeo, arrowMat, count);
    mesh.renderOrder = 22;
    mesh.frustumCulled = false;
    mesh.name = "ルートの矢印";
    arrows = { mesh, pts: chain, dist, total, offset: 0 };
    placeArrows();
    group.add(mesh);
  }
  world.onFrame((dt) => {
    if (!arrows || !group.visible || MOTION_REDUCED()) return;
    arrows.offset = (arrows.offset + dt * ARROW_SPEED) % arrows.total;
    placeArrows();
  });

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

  function gatePin([x, z], mat = gateMat, height = 30) {
    const pin = new THREE.Group();
    const y = groundHeight(x, z);
    const pole = new THREE.Mesh(new THREE.CylinderGeometry(1, 1, height, 8), mat);
    pole.position.set(x, y + height / 2, z);
    const head = new THREE.Mesh(new THREE.SphereGeometry(5, 16, 10), mat);
    head.position.set(x, y + height + 2, z);
    for (const m of [pole, head]) { m.renderOrder = 21; pin.add(m); }
    return pin;
  }

  function clear() {
    for (const c of [...group.children]) {
      c.traverse((o) => { if (o.geometry !== arrowGeo) o.geometry?.dispose(); });
      if (c.isInstancedMesh) c.dispose();
      group.remove(c);
    }
    arrows = null;
  }

  return {
    group,
    // route … buildRoute の結果。点が2つ以上ある区間だけ描く
    show(route) {
      clear();
      if (!route) { group.visible = false; return; }
      const chain = [];   // 矢印を流す1本の線（区間の点をつなぐ。点が無い区間はとばす）
      for (const seg of route.segments) {
        if (seg.points.length < 2) continue;
        const pts = densify(seg.points);
        const m = new THREE.Mesh(ribbon(pts), materials[seg.kind] ?? materials.unknown);
        m.renderOrder = 20;   // 建物や木に隠れないように、いちばん後に重ねて描く
        group.add(m);
        chain.push(...(chain.length ? pts.slice(1) : pts));
      }
      buildArrows(chain);
      if (route.gate?.point) group.add(gatePin(route.gate.point));
      if (route.via?.point) group.add(gatePin(route.via.point, entranceMat, 22));   // 通るゲート（1コーナー）
      if (route.entrance?.point) group.add(gatePin(route.entrance.point, entranceMat, 22));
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
  if (box.isEmpty()) return null;   // 線が無ければ、ゲートや入口の点だけでは上空へ行かない
  for (const p of [route?.gate?.point, route?.entrance?.point]) {
    if (!p) continue;
    const [x, z] = p;
    box.expandByPoint(new THREE.Vector3(x, groundHeight(x, z), z));
  }
  const size = box.getSize(new THREE.Vector3());
  return { target: box.getCenter(new THREE.Vector3()), radius: Math.max(size.x, size.z) * 2 + 280 };
}
