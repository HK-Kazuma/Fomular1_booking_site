// 観覧車（サーキットホイール）：写真3枚（遊園地の側・コースの側、かずま 2026-12-19）と航空写真に合わせた形
//
//   車輪 …… 白い2枚の輪。36か所の節から軸へ2本ずつの細い棒、途中に3重の細い輪。ゆっくり回る
//   ゴンドラ … 赤い丸いかご36台。輪の外側へ出た腕の先に吊られ、いつも水平
//   脚 ……… 赤い丸い柱が片側4本（両端の2本は車輪の面に沿って、まん中の2本は外へ開く）。3段の横つなぎ、かごつきのはしご
//   看板 …… 軸の両端の四角い板。コースの側は紺にコース風の線、遊園地の側は赤に筆記体。
//            どちらも実物に似せた別の絵で、名前は架空（本物のロゴは使わない）
// 寸法は写真の比から（輪の直径44mを基準に、1m＝約23画素）。
//
// 座標：原点＝軸の中心、x＝車輪の面に沿う向き、y＝上、z＝軸の向き（＋が遊園地の側、－がコースの側）
import * as THREE from "three";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";

const WHITE = new THREE.MeshStandardMaterial({ color: 0xf3f4f1, roughness: 0.55, metalness: 0.1 });
const RED = new THREE.MeshStandardMaterial({ color: 0xcf1f26, roughness: 0.5, metalness: 0.1 });
const DECK = new THREE.MeshStandardMaterial({ color: 0xb4b7b8, roughness: 0.9 });
const CABIN = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.35, metalness: 0.1 });

const N = 36;                        // ゴンドラ・節の数
const STEP = (Math.PI * 2) / N;
const RIM_Z = 1.9;                   // 2枚の輪の間隔の半分
const ARM = 2.1;                     // 輪から、ゴンドラを吊る所まで
const RINGS = [0.76, 0.52, 0.29];    // 途中の細い輪（輪の半径に対する割合）
const FLANGE = { r: 2.1, z: 2.5 };   // 軸の円盤
const TURN = 720;                    // 1周の秒数（約12分）

// 片側4本の脚：軸の近く → 足もと（x, z）。z は片側ぶん
const LEGS = [
  { top: [1.3, 4.3], foot: [12.5, 4.3] },
  { top: [0.5, 3.2], foot: [3.2, 9.5] },
  { top: [-0.5, 3.2], foot: [-3.2, 9.5] },
  { top: [-1.3, 4.3], foot: [-12.5, 4.3] },
];
const BASE_Y = -23.2;                // 足もとの枠の高さ
const TIES = [-8, -15.5, BASE_Y];    // 横つなぎの高さ
const BOARD = { w: 6, h: 6.8, y: -2.5, z: 6.8 };

const v = (x, y, z) => new THREE.Vector3(x, y, z);
const UP = v(0, 1, 0);

// a から b への丸い棒
function rod(a, b, r, seg = 4) {
  const d = v().subVectors(b, a);
  const g = new THREE.CylinderGeometry(r, r, d.length(), seg, 1, seg < 8);
  g.applyQuaternion(new THREE.Quaternion().setFromUnitVectors(UP, d.clone().normalize()));
  return g.translate((a.x + b.x) / 2, (a.y + b.y) / 2, (a.z + b.z) / 2);
}
const box = (w, h, d, x, y, z) => new THREE.BoxGeometry(w, h, d).translate(x, y, z);

function merged(parts, mat) {
  const mesh = new THREE.Mesh(mergeGeometries(parts.map((g) => (g.index ? g.toNonIndexed() : g))), mat);
  mesh.castShadow = mesh.receiveShadow = true;
  return mesh;
}

// ── 回る車輪 ──
function wheelParts(R) {
  const parts = [];
  const at = (r, a, z) => v(Math.cos(a) * r, Math.sin(a) * r, z);
  const depth = (f) => FLANGE.z + (RIM_Z - FLANGE.z) * f;   // 棒は軸から輪へ少しすぼまる
  for (const s of [-1, 1]) {
    parts.push(new THREE.TorusGeometry(R, 0.2, 6, N * 3).translate(0, 0, s * RIM_Z));
    parts.push(new THREE.CylinderGeometry(FLANGE.r, FLANGE.r, 0.25, 24).rotateX(Math.PI / 2).translate(0, 0, s * FLANGE.z));
    for (let i = 0; i < N; i++) {
      const a = i * STEP;
      const node = at(R, a, s * RIM_Z);
      for (const o of [-0.6, 0.6]) parts.push(rod(at(FLANGE.r, a + o, s * FLANGE.z), node, 0.075));
      for (const f of RINGS) parts.push(rod(at(R * f, a, s * depth(f)), at(R * f, a + STEP, s * depth(f)), 0.065));
      parts.push(rod(node, at(R + ARM, a, s * 1.3), 0.12));                                         // ゴンドラの腕
      parts.push(rod(at(R + ARM, a, s * 1.3), at(R + ARM, a + STEP, s * 1.3), 0.025, 3));           // 腕の先をつなぐ線
    }
  }
  for (let i = 0; i < N; i++) {
    const a = i * STEP;
    for (const f of [1, RINGS[0], RINGS[1]]) parts.push(rod(at(R * f, a, -depth(f)), at(R * f, a, depth(f)), f === 1 ? 0.1 : 0.05));
    parts.push(rod(at(R + ARM, a, -1.35), at(R + ARM, a, 1.35), 0.09));                              // 吊る軸
  }
  return parts;
}

// ── ゴンドラ（原点＝吊る軸） ──
function cabinGeometry() {
  const paint = (g, hex) => {
    const geo = g.index ? g.toNonIndexed() : g;
    const c = new THREE.Color(hex), col = new Float32Array(geo.getAttribute("position").count * 3);
    for (let i = 0; i < col.length; i += 3) c.toArray(col, i);
    return geo.setAttribute("color", new THREE.BufferAttribute(col, 3));
  };
  // 縦の断面（半径, 高さ）を回して丸いかごにする
  const turn = (pts, hex) => paint(new THREE.LatheGeometry(pts.map(([r, y]) => new THREE.Vector2(r, y)), 12), hex);
  const parts = [
    turn([[0, -2.0], [0.75, -1.98], [1.02, -1.75], [1.17, -1.35]], 0xb3161d),
    turn([[1.17, -1.35], [1.2, -0.95], [1.12, -0.4], [1.0, -0.1]], 0x56626b),     // 窓
    turn([[1.04, -0.1], [0.85, 0.2], [0.7, 0.32], [0, 0.34]], 0xcf1f26),
    turn([[1.2, -1.4], [1.22, -1.27]], 0xf6e9ec),                                  // 窓の下の白い線
    paint(box(0.85, 0.26, 0.6, 0, 0.45, 0), 0xe3e5e4),                             // 屋根の上の箱
  ];
  // 窓の柱（かごのふくらみに沿って2つに折る）
  for (let k = 0; k < 6; k++) {
    const a = (k + 0.5) * Math.PI / 3, p = (r, y) => v(Math.cos(a) * r, y, Math.sin(a) * r);
    parts.push(paint(rod(p(1.18, -1.35), p(1.19, -0.8), 0.05), 0xd8343c), paint(rod(p(1.19, -0.8), p(1.01, -0.08), 0.05), 0xd8343c));
  }
  return mergeGeometries(parts);
}

// ── 赤い脚と足もとの枠 ──
function frameParts(groundAt) {
  const parts = [];
  for (const s of [-1, 1]) {
    const leg = ({ top, foot }, y) => {
      const t = y / BASE_Y;
      return v(top[0] + (foot[0] - top[0]) * t, y, s * (top[1] + (foot[1] - top[1]) * t));
    };
    for (const L of LEGS) {
      parts.push(rod(leg(L, 0), leg(L, BASE_Y), 0.38, 10));
      for (const y of TIES.slice(0, 2)) {                                   // 継ぎ目の太い輪
        const d = v().subVectors(leg(L, y - 0.2), leg(L, y + 0.2));
        parts.push(rod(leg(L, y), leg(L, y).add(d), 0.48, 10));
      }
      const f = leg(L, BASE_Y);
      parts.push(rod(f, v(f.x, groundAt(f.x, f.z) - 0.5, f.z), 0.45, 8));   // 枠から地面まで
    }
    for (const y of TIES) {
      const p = LEGS.map((L) => leg(L, y));
      const r = y === BASE_Y ? 0.3 : 0.2;
      for (let k = 0; k < 3; k++) parts.push(rod(p[k], p[k + 1], r, 8));
      parts.push(rod(p[0], p[3], r, 8));
    }
    // 足もとの通路と手すり、車輪を回す機械
    const y = BASE_Y, z = s * 3.6;
    parts.push(box(27, 0.15, 1.4, 0, y + 0.35, z));
    for (let x = -13.4; x <= 13.5; x += 1.675) parts.push(box(0.06, 1.1, 0.06, x, y + 0.95, s * 4.25));
    for (const h of [0.95, 1.5]) parts.push(box(27, 0.06, 0.06, 0, y + h, s * 4.25));
    for (const x of [-9, 9]) {
      parts.push(new THREE.CylinderGeometry(0.75, 0.75, 1.9, 12).rotateZ(Math.PI / 2).translate(x, y + 1.35, s * 3.2));
      parts.push(box(2.6, 0.7, 1.1, x, y + 0.75, s * 3.3));
    }
    // ＋x の端の脚に沿う、かごつきのはしご
    const out = v(0.9, 0.48, 0).normalize();                                // 脚の外側の向き
    const A = leg(LEGS[0], -3.5), B = leg(LEGS[0], BASE_Y + 0.5), n = 26;
    for (const dz of [-0.28, 0.28]) parts.push(rod(A.clone().addScaledVector(out, 0.6).add(v(0, 0, dz)), B.clone().addScaledVector(out, 0.6).add(v(0, 0, dz)), 0.035));
    const along = v().subVectors(B, A).normalize();
    const face = new THREE.Quaternion().setFromUnitVectors(v(0, 0, 1), along);
    for (let k = 0; k <= n; k++) {
      const c = v().lerpVectors(A, B, k / n).addScaledVector(out, 0.95);
      parts.push(new THREE.TorusGeometry(0.42, 0.03, 3, 8).applyQuaternion(face).translate(c.x, c.y, c.z));
    }
    // 看板の枠：軸から看板を支える箱と、裏の格子
    parts.push(box(1.6, 5, BOARD.z - 3, 0, -2, s * (BOARD.z + 2.6) / 2));
    parts.push(box(BOARD.w, BOARD.h, 0.12, 0, BOARD.y, s * (BOARD.z - 0.1)));
    for (let k = 0; k <= 6; k++) {
      parts.push(box(0.14, BOARD.h, 0.5, -BOARD.w / 2 + 0.07 + (k * (BOARD.w - 0.14)) / 6, BOARD.y, s * (BOARD.z - 0.4)));
      parts.push(box(BOARD.w, 0.14, 0.5, 0, BOARD.y - BOARD.h / 2 + 0.07 + (k * (BOARD.h - 0.14)) / 6, s * (BOARD.z - 0.4)));
    }
    // 看板を照らす灯の腕
    const top = BOARD.y + BOARD.h / 2;
    for (const x of [-1.6, 1.6]) {
      parts.push(rod(v(x, top - 0.2, s * (BOARD.z - 0.2)), v(x, top + 0.8, s * (BOARD.z - 0.2)), 0.06));
      parts.push(rod(v(x, top + 0.75, s * (BOARD.z - 0.2)), v(x, top + 0.75, s * (BOARD.z + 1.3)), 0.06));
      parts.push(box(0.45, 0.14, 0.6, x, top + 0.7, s * (BOARD.z + 1.4)));
    }
  }
  return parts;
}

// ── 看板の絵 ──
// 角ばった線の文字（横0〜4・縦0〜5、下が5）
const STROKES = {
  G: [[4, 0, 0, 0, 0, 5, 4, 5, 4, 2.6, 2, 2.6]],
  R: [[0, 5, 0, 0, 4, 0, 4, 2.8, 0.2, 2.8], [2.2, 2.8, 4, 5]],
  I: [[0, 0, 0, 5]],
  D: [[0, 0, 3, 0, 4, 1, 4, 4, 3, 5, 0, 5, 0, 0]],
  V: [[0, 0, 2, 5, 4, 0]],
  E: [[4, 0, 0, 0, 0, 5, 4, 5], [0, 2.5, 3.5, 2.5]],
  W: [[0, 0, 0, 5, 4, 5, 4, 0], [2, 1.6, 2, 5]],
  C: [[4, 0, 0, 0, 0, 5, 4, 5]],
  U: [[0, 0, 0, 5, 4, 5, 4, 0]],
  T: [[0, 0, 4, 0], [2, 0, 2, 5]],
};
function strokeText(c, text, cx, y, width, h) {
  const adv = [...text].map((k) => (k === "I" ? 1.5 : 5.5));
  const total = adv.reduce((a, b) => a + b, 0) - 1.5;
  const sx = width / total, sy = h / 5;
  let x = cx - width / 2;
  [...text].forEach((k, i) => {
    for (const line of STROKES[k]) {
      c.beginPath();
      for (let j = 0; j < line.length; j += 2) c.lineTo(x + line[j] * sx, y + line[j + 1] * sy);
      c.stroke();
    }
    x += adv[i] * sx;
  });
}

function boardTexture(draw) {
  const el = document.createElement("canvas");
  el.width = 512;
  el.height = 580;
  const c = el.getContext("2d");
  draw(c, el.width, el.height);
  const t = new THREE.CanvasTexture(el);
  t.colorSpace = THREE.SRGBColorSpace;
  t.anisotropy = 8;
  return t;
}

// コースの側：紺の板に、コース風の線（実在のコースの形ではない）と架空の名前
function drawCircuit(c, w, h) {
  c.fillStyle = "#232b36";
  c.fillRect(0, 0, w, h);
  c.strokeStyle = "#f4f5f5";
  c.lineJoin = c.lineCap = "round";
  c.lineWidth = 13;
  const p = [[84, 196], [196, 262], [222, 226], [300, 272], [330, 236], [424, 290], [400, 330], [268, 254], [214, 326], [66, 238]];
  const mid = (a, b) => [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
  c.beginPath();
  c.moveTo(...mid(p[p.length - 1], p[0]));
  p.forEach((q, i) => c.arcTo(...q, ...mid(q, p[(i + 1) % p.length]), 14));
  c.closePath();
  c.stroke();
  c.lineWidth = 11;
  c.lineCap = "butt";
  c.lineJoin = "miter";
  strokeText(c, "GRIDVIEW", w / 2, 374, 350, 44);
  strokeText(c, "CIRCUIT", w / 2, 444, 290, 44);
}

// 遊園地の側：赤い板に、白い筆記体の架空の飲み物の名前と波の帯
function drawSoda(c, w, h) {
  c.fillStyle = "#d81f2c";
  c.fillRect(0, 0, w, h);
  c.fillStyle = "#ffffff";
  c.textAlign = "center";
  c.save();
  c.translate(w / 2, 250);
  c.rotate(-0.07);
  c.font = "italic 700 150px 'Brush Script MT','Segoe Script','Snell Roundhand',cursive";
  c.fillText("Zentaro", 0, 0, w * 0.86);
  c.restore();
  c.font = "700 34px Arial, sans-serif";
  c.fillText("SPARKLING SODA", w / 2, 322, w * 0.7);
  c.beginPath();
  c.moveTo(0, 350);
  c.bezierCurveTo(150, 450, 330, 400, w, 398);
  c.lineTo(w, 428);
  c.bezierCurveTo(330, 425, 160, 490, 0, 396);
  c.fill();
}

// 脚と乗り場のある範囲か（ここには木を置かない）
export function underWheel(w, x, z) {
  const [ex, ez] = w.dir, dx = x - w.x, dz = z - w.z;
  return Math.abs(dx * ex + dz * ez) < 15 && Math.abs(dz * ex - dx * ez) < 11;
}

export function createFerrisWheel(w, ground) {
  const R = w.diameter / 2;
  const y0 = ground(w.x, w.z) + w.hub;
  const root = new THREE.Group();
  root.name = "ferris-wheel";
  root.position.set(w.x, y0, w.z);
  root.rotation.y = Math.atan2(-w.dir[1], w.dir[0]);   // x を車輪の面の向きに
  // この座標の (x, z) の所の地面の高さ（軸の中心から）
  const [ex, ez] = w.dir;
  const groundAt = (x, z) => ground(w.x + ex * x - ez * z, w.z + ez * x + ex * z) - y0;

  const rotor = merged(wheelParts(R), WHITE);
  root.add(rotor);
  root.add(merged([new THREE.CylinderGeometry(1.1, 1.1, 9.4, 16).rotateX(Math.PI / 2), ...frameParts(groundAt)], RED));
  root.add(merged([box(12, 3, 15, 0, -w.hub - 0.95, 0)], DECK));   // 乗り場の床

  for (const [s, draw] of [[-1, drawCircuit], [1, drawSoda]]) {
    const face = new THREE.Mesh(new THREE.PlaneGeometry(BOARD.w, BOARD.h), new THREE.MeshStandardMaterial({ map: boardTexture(draw), roughness: 0.7 }));
    face.position.set(0, BOARD.y, s * (BOARD.z + 0.01));
    if (s < 0) face.rotation.y = Math.PI;
    face.receiveShadow = true;
    root.add(face);
  }

  const cabins = new THREE.InstancedMesh(cabinGeometry(), CABIN, N);
  cabins.castShadow = cabins.receiveShadow = true;
  root.add(cabins);

  const m = new THREE.Matrix4();
  let angle = 0;
  function place() {
    rotor.rotation.z = angle;
    for (let i = 0; i < N; i++) {
      const a = angle + i * STEP;
      cabins.setMatrixAt(i, m.makeTranslation(Math.cos(a) * (R + ARM), Math.sin(a) * (R + ARM), 0));
    }
    cabins.instanceMatrix.needsUpdate = true;
  }
  place();
  cabins.computeBoundingSphere();
  return {
    group: root,
    update(dt) { angle += (dt * Math.PI * 2) / TURN; place(); },
  };
}
