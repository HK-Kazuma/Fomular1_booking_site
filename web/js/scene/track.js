// コース：中心線の点列から路面の帯・白線・路肩の壁を作る
import * as THREE from "three";

// 点列の各点で「左向きの水平ベクトル」を求める
function sideVectors(pts, closed) {
  const n = pts.length;
  return pts.map((_, i) => {
    const a = pts[closed ? (i - 1 + n) % n : Math.max(i - 1, 0)];
    const b = pts[closed ? (i + 1) % n : Math.min(i + 1, n - 1)];
    const tx = b[0] - a[0], tz = b[2] - a[2];
    const len = Math.hypot(tx, tz) || 1;
    return [tz / len, -tx / len]; // 進行方向を右に90°回した向き＝左右の軸
  });
}

// 中心線から left〜right の範囲の帯（left/right は中心からの距離m、左がプラス）
function ribbon(pts, sides, closed, fnLeft, fnRight, lift) {
  const n = pts.length;
  const pos = [];
  const idx = [];
  for (let i = 0; i < n; i++) {
    const [x, y, z] = pts[i];
    const [sx, sz] = sides[i];
    const l = fnLeft(i), r = fnRight(i);
    pos.push(x + sx * l, y + lift, z + sz * l, x + sx * r, y + lift, z + sz * r);
  }
  const m = closed ? n : n - 1;
  for (let i = 0; i < m; i++) {
    const a = i * 2, b = ((i + 1) % n) * 2;
    idx.push(a, a + 1, b, a + 1, b + 1, b); // 上から見て反時計回り＝表面が上を向く
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  g.setIndex(idx);
  g.computeVertexNormals();
  // 向きがそろわない場合に備えて上向きの法線に直す
  const nrm = g.getAttribute("normal");
  for (let i = 0; i < nrm.count; i++) nrm.setXYZ(i, 0, 1, 0);
  return g;
}

// 路面の縁から下へ伸びる壁（地面との隙間や、立体交差の橋の厚みを見せる）
function walls(pts, sides, widths, depths, closed) {
  const n = pts.length;
  const pos = [];
  const m = closed ? n : n - 1;
  for (const sign of [1, -1]) {
    for (let i = 0; i < m; i++) {
      const j = (i + 1) % n;
      const p = (k) => {
        const w = (widths[k] / 2) * sign;
        return [pts[k][0] + sides[k][0] * w, pts[k][1] + 0.08, pts[k][2] + sides[k][1] * w];
      };
      const a = p(i), b = p(j);
      const a2 = [a[0], a[1] - depths[i], a[2]], b2 = [b[0], b[1] - depths[j], b[2]];
      pos.push(...a, ...a2, ...b, ...b, ...a2, ...b2);
    }
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  g.computeVertexNormals();
  return g;
}

const ASPHALT = new THREE.MeshStandardMaterial({ color: 0x6b7074, roughness: 0.95 });
const PAINT = new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.8 });
const CONCRETE = new THREE.MeshStandardMaterial({ color: 0xb4b9b6, roughness: 1, side: THREE.DoubleSide });

export function createTrack({ scene: data }) {
  const group = new THREE.Group();
  const { points, widths, bridge } = data.track;
  const sides = sideVectors(points, true);

  const road = new THREE.Mesh(ribbon(points, sides, true, (i) => widths[i] / 2, (i) => -widths[i] / 2, 0.1), ASPHALT);
  road.receiveShadow = true;
  group.add(road);

  // 両端の白線（幅0.35m）
  for (const sign of [1, -1]) {
    const edge = (i) => sign * (widths[i] / 2 - 0.4);
    const line = ribbon(points, sides, true, edge, (i) => edge(i) - sign * 0.35, 0.14);
    group.add(new THREE.Mesh(line, PAINT));
  }

  // スタート／フィニッシュライン（中心線の最初の点）
  const sf = ribbon(points.slice(0, 2), sides.slice(0, 2), false, () => widths[0] / 2, () => -widths[0] / 2, 0.15);
  group.add(new THREE.Mesh(sf, PAINT));

  // 縁石：パイプラインが走行ラインから求めた区間（コーナーの頂点のイン側と、入口・出口のアウト側）だけに置く。
  // 1mごとに濃淡を交互にした、幅1.5mの帯（白線のすぐ外）
  const n = points.length;
  const runs = data.track.kerbs ?? fallbackKerbs(points, bridge);
  const STRIPE = 1.0, KERB_W = 1.5;
  const stripes = [];
  for (const [side, i0, len] of runs) {
    for (let k = 0; k < len; k++) {
      const i = (i0 + k) % n, j = (i + 1) % n;
      const p = points[i], q = points[j];
      const segLen = Math.hypot(q[0] - p[0], q[2] - p[2]);
      const heading = Math.atan2(q[0] - p[0], q[2] - p[2]);
      const pieces = Math.max(1, Math.round(segLen / STRIPE));
      for (let m = 0; m < pieces; m++) {
        const t = (m + 0.5) / pieces;
        const w = widths[i] + (widths[j] - widths[i]) * t;
        const sx = sides[i][0] + (sides[j][0] - sides[i][0]) * t, sz = sides[i][1] + (sides[j][1] - sides[i][1]) * t;
        const off = side * (w / 2 - 0.05 + KERB_W / 2);
        stripes.push({
          x: p[0] + (q[0] - p[0]) * t + sx * off, z: p[2] + (q[2] - p[2]) * t + sz * off,
          y: p[1] + (q[1] - p[1]) * t, heading, len: segLen / pieces, light: (k * pieces + m) % 2 === 0,
        });
      }
    }
  }
  const kerb = new THREE.InstancedMesh(new THREE.BoxGeometry(KERB_W, 0.12, 1), new THREE.MeshStandardMaterial({ roughness: 0.6 }), Math.max(1, stripes.length));
  kerb.count = stripes.length;
  const km = new THREE.Matrix4(), kq = new THREE.Quaternion(), ks = new THREE.Vector3(), kp = new THREE.Vector3();
  const light = new THREE.Color(0xfafaf8), dark = new THREE.Color(0x8d9396);
  stripes.forEach((st, k) => {
    kq.setFromAxisAngle(new THREE.Vector3(0, 1, 0), st.heading);
    km.compose(kp.set(st.x, st.y + 0.1, st.z), kq, ks.set(1, 1, st.len * 1.02));
    kerb.setMatrixAt(k, km);
    kerb.setColorAt(k, st.light ? light : dark);
  });
  kerb.receiveShadow = true;
  group.add(kerb);

  // 壁：橋の区間は厚み1.2m、それ以外は地面まで
  const depths = bridge.map((b) => (b > 3 ? 1.2 : 1.0 + b));
  const wall = new THREE.Mesh(walls(points, sides, widths, depths, true), CONCRETE);
  wall.castShadow = true;
  group.add(wall);

  // 橋脚（立体交差の上側）
  const pierGeo = new THREE.BoxGeometry(1.2, 1, 1.2);
  points.forEach((p, i) => {
    if (bridge[i] > 3 && i % 6 === 0) {
      const h = bridge[i] + 0.5;
      for (const sign of [1, -1]) {
        const w = (widths[i] / 2 - 1) * sign;
        const pier = new THREE.Mesh(pierGeo, CONCRETE);
        pier.scale.y = h;
        pier.position.set(p[0] + sides[i][0] * w, p[1] - 1.2 - h / 2 + 0.6, p[2] + sides[i][1] * w);
        pier.castShadow = true;
        group.add(pier);
      }
    }
  });

  // ピットレーン
  if (data.pit) {
    const pp = data.pit.points;
    const ps = sideVectors(pp, false);
    const half = data.pit.width / 2;
    const pit = new THREE.Mesh(ribbon(pp, ps, false, () => half, () => -half, 0.08), ASPHALT);
    pit.receiveShadow = true;
    group.add(pit);
    // ピットレーンの両端の白線
    for (const sign of [1, -1]) {
      const edge = () => sign * (half - 0.25);
      group.add(new THREE.Mesh(ribbon(pp, ps, false, edge, () => edge() - sign * 0.2, 0.12), PAINT));
    }
  }

  return { group, path: createPath(points) };
}

// （予備）縁石の区間がデータに無いとき：曲がっている区間（半径250m未満）の両側
function fallbackKerbs(points, bridge) {
  const n = points.length;
  const curved = points.map((_, i) => {
    const a = points[(i - 3 + n) % n], p = points[i], b = points[(i + 3) % n];
    let d = Math.abs(Math.atan2(b[2] - p[2], b[0] - p[0]) - Math.atan2(p[2] - a[2], p[0] - a[0]));
    if (d > Math.PI) d = 2 * Math.PI - d;
    return d > 1e-4 && 24 / d < 250 && bridge[i] < 1;
  });
  const runs = [];
  for (let i = 0; i < n; i++) {
    if (!curved[i]) continue;
    let len = 1; while (i + len < n && curved[i + len]) len++;
    runs.push([1, i, len], [-1, i, len]);
    i += len;
  }
  return runs;
}

// 車を走らせるための「道のり → 位置・向き」の早見表
function createPath(points) {
  const n = points.length;
  const s = new Float32Array(n + 1);
  for (let i = 0; i < n; i++) {
    const a = points[i], b = points[(i + 1) % n];
    s[i + 1] = s[i] + Math.hypot(b[0] - a[0], b[1] - a[1], b[2] - a[2]);
  }
  const length = s[n];

  // 曲がり具合から、その場所で出せる速度(m/s)を決める（横G 3.5G 程度）
  const speed = new Float32Array(n);
  for (let i = 0; i < n; i++) {
    const a = points[(i - 4 + n) % n], b = points[i], c = points[(i + 4) % n];
    const h1 = Math.atan2(b[2] - a[2], b[0] - a[0]), h2 = Math.atan2(c[2] - b[2], c[0] - b[0]);
    let d = Math.abs(h2 - h1); if (d > Math.PI) d = 2 * Math.PI - d;
    const dist = Math.hypot(c[0] - a[0], c[2] - a[2]);
    const radius = d > 1e-4 ? dist / d : 1e9;
    speed[i] = Math.min(88, Math.max(20, Math.sqrt(34 * radius)));
  }
  // 速度変化をなめらかに（ブレーキ・加速）
  const smooth = new Float32Array(n);
  for (let i = 0; i < n; i++) {
    let m = 1e9;
    for (let k = -45; k <= 30; k++) {
      const j = (i + k + n) % n;
      m = Math.min(m, speed[j] + Math.abs(k) * (k < 0 ? 1.6 : 2.6));
    }
    smooth[i] = m;
  }

  function at(dist) {
    let d = ((dist % length) + length) % length;
    let lo = 0, hi = n;
    while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (s[mid] <= d) lo = mid; else hi = mid; }
    const a = points[lo], b = points[(lo + 1) % n];
    const t = (d - s[lo]) / (s[lo + 1] - s[lo]);
    return {
      x: a[0] + (b[0] - a[0]) * t, y: a[1] + (b[1] - a[1]) * t, z: a[2] + (b[2] - a[2]) * t,
      heading: Math.atan2(b[0] - a[0], b[2] - a[2]),
      speed: smooth[lo] + (smooth[(lo + 1) % n] - smooth[lo]) * t,
    };
  }

  // 指定した点に一番近いコース上の点
  function nearest(x, z) {
    let best = 0, bd = Infinity;
    for (let i = 0; i < n; i++) {
      const d = (points[i][0] - x) ** 2 + (points[i][2] - z) ** 2;
      if (d < bd) { bd = d; best = i; }
    }
    return { index: best, point: points[best], distance: Math.sqrt(bd) };
  }

  return { length, at, nearest, points };
}
