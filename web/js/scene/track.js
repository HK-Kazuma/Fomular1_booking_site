// コース：中心線の点列から路面の帯・白線・路肩の壁を作る
import * as THREE from "three";
import { START_LINE } from "./layout.js";
import { modelAreas } from "./areas.js";
import { pointGrid, lineDistance } from "./spatial.js";
import { addDetail } from "./detail.js";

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

// mask が true の点だけの、ひと続きの区間（添字の列）に分ける。closed なら周回の切れ目をまたいでつなぐ
function runsOf(mask, closed) {
  const n = mask.length, runs = [];
  let cur = [];
  for (let i = 0; i < n; i++) {
    if (mask[i]) cur.push(i);
    else if (cur.length) { runs.push(cur); cur = []; }
  }
  if (cur.length) runs.push(cur);
  if (closed && runs.length > 1 && mask[0] && mask[n - 1]) runs[0] = [...runs.pop(), ...runs[0]];
  if (closed && runs.length === 1 && runs[0].length === n) runs[0].push(0);   // 一周ぜんぶ
  return runs.filter((r) => r.length >= 2);
}

// 区間ごとの帯（fnLeft・fnRight は元の点の添字で受け取る）。
// ribbon は左 > 右のときに表が上を向くので、大きい方を左にする（右側の線が裏返って見えなくならないように）
function ribbonRuns(pts, sides, runs, fnLeft, fnRight, lift, mat) {
  const g = new THREE.Group();
  const L = (i) => Math.max(fnLeft(i), fnRight(i)), R = (i) => Math.min(fnLeft(i), fnRight(i));
  for (const idx of runs) {
    const geo = ribbon(idx.map((i) => pts[i]), idx.map((i) => sides[i]), false, (k) => L(idx[k]), (k) => R(idx[k]), lift);
    g.add(new THREE.Mesh(geo, mat));
  }
  return g;
}

const ASPHALT = new THREE.MeshStandardMaterial({ color: 0x6b7074, roughness: 0.95 });
const PAINT = new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.8 });
const CONCRETE = new THREE.MeshStandardMaterial({ color: 0xb4b9b6, roughness: 1, side: THREE.DoubleSide });

export function createTrack(all) {
  const { scene: data } = all;
  const group = new THREE.Group();
  const { points, widths, bridge } = data.track;
  const sides = sideVectors(points, true);

  // 路面：舗装の細かなむらと、走行ライン（pipeline/racing.py の計算値）に沿ってゴムが乗った黒っぽい帯（detail.js）
  const roadGeo = ribbon(points, sides, true, (i) => widths[i] / 2, (i) => -widths[i] / 2, 0.1);
  const line = data.track.racingLine;
  const rubber = line?.length === points.length;
  if (rubber) {
    // 帯の頂点は、点ごとに左・右の順（ribbon）
    const at = new Float32Array(points.length * 4);
    points.forEach((_, i) => at.set([widths[i] / 2, line[i], -widths[i] / 2, line[i]], i * 4));
    roadGeo.setAttribute("rubber", new THREE.BufferAttribute(at, 2));
  }
  const road = new THREE.Mesh(roadGeo, addDetail(ASPHALT.clone(), "asphalt", { rubber }));
  addDetail(ASPHALT, "asphalt");
  addDetail(CONCRETE, "concrete");
  road.receiveShadow = true;
  group.add(road);

  // 両端の白線（幅0.35m）。ピットレーンが重なる所（入口・出口でコースに寄る所）は引かない
  const pitPts = data.pit?.points ?? [];
  const pitHalf = (data.pit?.width ?? 0) / 2;
  const pitDist = lineDistance(pitPts, false);
  for (const sign of [1, -1]) {
    const edge = (i) => sign * (widths[i] / 2 - 0.4);
    const free = points.map((p, i) => {
      if (!pitPts.length) return true;
      const lat = edge(i) - sign * 0.175;
      return pitDist(p[0] + sides[i][0] * lat, p[2] + sides[i][1] * lat, pitHalf + 0.2) > pitHalf + 0.2;
    });
    group.add(ribbonRuns(points, sides, runsOf(free, true), edge, (i) => edge(i) - sign * 0.35, 0.14, PAINT));
  }

  // スタートライン（layout.js。航空写真のグリッドの先の白線）
  const path = createPath(points);
  {
    const p = path.at(START_LINE);
    const fx = Math.sin(p.heading), fz = Math.cos(p.heading);
    const k = path.nearest(p.x, p.z).index;
    const two = [[p.x - fx * 0.5, p.y, p.z - fz * 0.5], [p.x + fx * 0.5, p.y, p.z + fz * 0.5]];
    const sd = [[fz, -fx], [fz, -fx]];
    group.add(new THREE.Mesh(ribbon(two, sd, false, () => widths[k] / 2, () => -widths[k] / 2, 0.15), PAINT));
  }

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
  // models.json の replacesKerbs（多角形）の内側の縁石は、別の塊（proxies の "kerbs-<モデルID>"）にして、
  // モデルが縁石を持つときに隠せるようにする
  const areaOf = modelAreas(all, "replacesKerbs", "kerbs");
  const byArea = new Map([[null, []]]);
  for (const st of stripes) {
    const id = areaOf(st.x, st.z);
    (byArea.get(id) ?? byArea.set(id, []).get(id)).push(st);
  }
  const kerbMat = new THREE.MeshStandardMaterial({ roughness: 0.6 });
  const km = new THREE.Matrix4(), kq = new THREE.Quaternion(), ks = new THREE.Vector3(), kp = new THREE.Vector3();
  const light = new THREE.Color(0xfafaf8), dark = new THREE.Color(0x8d9396);
  const proxies = new Map();
  for (const [id, list] of byArea) {
    if (!list.length) continue;
    const kerb = new THREE.InstancedMesh(new THREE.BoxGeometry(KERB_W, 0.12, 1), kerbMat, list.length);
    list.forEach((st, k) => {
      kq.setFromAxisAngle(new THREE.Vector3(0, 1, 0), st.heading);
      km.compose(kp.set(st.x, st.y + 0.1, st.z), kq, ks.set(1, 1, st.len * 1.02));
      kerb.setMatrixAt(k, km);
      kerb.setColorAt(k, st.light ? light : dark);
    });
    kerb.receiveShadow = true;
    if (id) {
      const g = new THREE.Group();
      g.name = id;
      g.add(kerb);
      proxies.set(id, g);
      group.add(g);
    } else group.add(kerb);
  }

  // 壁：橋の区間は厚み1.2m、それ以外は地面まで
  const depths = bridge.map((b) => (b > 3 ? 1.2 : 1.0 + b));
  const wall = new THREE.Mesh(walls(points, sides, widths, depths, true), CONCRETE);
  wall.castShadow = true;
  group.add(wall);

  // 橋脚（立体交差の上側）。下をくぐるコースの路面（と縁の 2m）に立つ物は置かない
  const pierGeo = new THREE.BoxGeometry(1.2, 1, 1.2);
  const onLowerTrack = (x, z) => points.some((q, k) => bridge[k] < 1 && Math.hypot(q[0] - x, q[2] - z) < widths[k] / 2 + 2);
  points.forEach((p, i) => {
    if (bridge[i] > 3 && i % 6 === 0) {
      const h = bridge[i] + 0.5;
      for (const sign of [1, -1]) {
        const w = (widths[i] / 2 - 1) * sign;
        const x = p[0] + sides[i][0] * w, z = p[2] + sides[i][1] * w;
        if (onLowerTrack(x, z)) continue;
        const pier = new THREE.Mesh(pierGeo, CONCRETE);
        pier.scale.y = h;
        pier.position.set(x, p[1] - 1.2 - h / 2 + 0.6, z);
        pier.castShadow = true;
        group.add(pier);
      }
    }
  });

  // ピットレーン
  if (data.pit) group.add(pitLane(data.pit, points, sides, widths));

  return { group, path, proxies };
}

const HATCH = [new THREE.MeshStandardMaterial({ color: 0xf2c300, roughness: 0.8 }), new THREE.MeshStandardMaterial({ color: 0x1c1f22, roughness: 0.8 })];

// ピットレーン：路面・両端の白線・出口の合流の破線・ピットウォールの先の黄と黒の縞
function pitLane(pit, points, sides, widths) {
  const group = new THREE.Group();
  const pp = pit.points;
  const ps = sideVectors(pp, false);
  // 幅は点ごと（出口は狭い）。古いデータ（widths が無い）は全部 width
  const halfOf = (j) => (pit.widths?.[j] ?? pit.width) / 2;
  const road = new THREE.Mesh(ribbon(pp, ps, false, halfOf, (j) => -halfOf(j), 0.08), ASPHALT);
  road.receiveShadow = true;
  group.add(road);

  // 両端の白線。コース側の線（入口・出口でコースとの境になる）は全部、反対側の線はコースの外だけ
  // 一番近いコースの点の幅の半分（近くのマスから探し、無ければ全部から）
  const trackGrid = pointGrid(points, 20);
  const trackHalf = (x, z) => {
    let bi = -1, bd = Infinity;
    const closer = (i) => {
      const d = (points[i][0] - x) ** 2 + (points[i][2] - z) ** 2;
      if (d < bd || (d === bd && i < bi)) { bd = d; bi = i; }
    };
    trackGrid.near(x, z, 40, closer);
    if (bd > 40 * 40) for (let i = 0; i < points.length; i++) closer(i);
    return widths[bi] / 2;
  };
  const trackDist = lineDistance(points, true);
  const lineAt = (j, sign) => {
    const lat = sign * (halfOf(j) - 0.35);
    return [pp[j][0] + ps[j][0] * lat, pp[j][2] + ps[j][1] * lat];
  };
  const dist = pp.map((_, j) => ({ 1: trackDist(...lineAt(j, 1)), [-1]: trackDist(...lineAt(j, -1)) }));
  const inner = dist.map((d) => (d[1] < d[-1] ? 1 : -1));
  const halfAt = pp.map((p) => trackHalf(p[0], p[2]));
  for (const sign of [1, -1]) {
    const edge = (j) => sign * (halfOf(j) - 0.25);
    const draw = pp.map((_, j) => inner[j] === sign || dist[j][sign] > halfAt[j] - 0.3);
    group.add(ribbonRuns(pp, ps, runsOf(draw, false), edge, (j) => edge(j) - sign * 0.2, 0.12, PAINT));
  }

  // 出口の合流の破線：コースに接する所（後ろ半分）で、コース側の線の 0.7m 内側に 3m おき
  const dashes = [];
  let walked = 0;
  for (let j = Math.floor(pp.length / 2); j < pp.length - 1; j++) {
    const a = pp[j], b = pp[j + 1];
    const L = Math.hypot(b[0] - a[0], b[2] - a[2]);
    const touching = dist[j][inner[j]] < halfAt[j] + 2;
    for (let t = 0; t < L; t += 1) {
      const on = Math.floor((walked + t) / 3) % 2 === 0;
      if (!touching || !on) continue;
      const f0 = t / L, f1 = Math.min(1, (t + 1) / L);
      const sgn = inner[j];
      const lat0 = sgn * (halfOf(j) - 1.05), lat1 = lat0 - sgn * 0.15;
      const P = (f, lat) => [a[0] + (b[0] - a[0]) * f + ps[j][0] * lat, a[1] + (b[1] - a[1]) * f + 0.12, a[2] + (b[2] - a[2]) * f + ps[j][1] * lat];
      dashes.push(...P(f0, lat0), ...P(f0, lat1), ...P(f1, lat1), ...P(f0, lat0), ...P(f1, lat1), ...P(f1, lat0));
    }
    walked += L;
  }
  if (dashes.length) group.add(new THREE.Mesh(flat(dashes), PAINT));

  // 黄と黒の縞：ピットウォールが終わって、ピットレーンとコースのすき間が無くなるまで（1.25m 未満のすき間）。1m ごとに色を変える
  const stripes = [[], []];
  const n = points.length;
  const pitGrid = pointGrid(pp, 20);   // 前後4m・横40m より遠いピットの点は関係ない
  const gapAt = (i) => {
    const [px, , pz] = points[i];
    const fx = points[(i + 1) % n][0] - points[(i - 1 + n) % n][0], fz = points[(i + 1) % n][2] - points[(i - 1 + n) % n][2];
    const fl = Math.hypot(fx, fz);
    let lat = Infinity, at = -1;
    pitGrid.near(px, pz, 41, (k) => {
      const q = pp[k];
      const rx = q[0] - px, rz = q[2] - pz;
      if (Math.abs((rx * fx + rz * fz) / fl) > 4) return;
      const l = rx * sides[i][0] + rz * sides[i][1];
      if (Math.abs(l) < Math.abs(lat) || (Math.abs(l) === Math.abs(lat) && k < at)) { lat = l; at = k; }
    });
    if (!Number.isFinite(lat) || Math.abs(lat) > 40) return null;
    return { sign: Math.sign(lat), gap: Math.abs(lat) - widths[i] / 2 - halfOf(at), lat };
  };
  const gaps = points.map((_, i) => gapAt(i));
  for (let i = 0; i < n; i++) {
    const g0 = gaps[i], g1 = gaps[(i + 1) % n];
    if (!g0 || !g1 || g0.sign !== g1.sign) continue;
    if (!((g0.gap > 0 && g0.gap < 1.25) || (g1.gap > 0 && g1.gap < 1.25))) continue;
    if (g0.gap >= 1.25 && g1.gap >= 1.25) continue;
    const a = points[i], b = points[(i + 1) % n];
    const L = Math.hypot(b[0] - a[0], b[2] - a[2]);
    const steps = Math.max(1, Math.round(L));
    for (let k = 0; k < steps; k++) {
      const f0 = k / steps, f1 = (k + 1) / steps;
      const g = (f) => g0.gap + (g1.gap - g0.gap) * f;
      if (g(f0) <= 0 && g(f1) <= 0) continue;
      if (g(f0) >= 1.25 && g(f1) >= 1.25) continue;
      const sg = g0.sign;
      const P = (f, lat) => {
        const sx = sides[i][0] + (sides[(i + 1) % n][0] - sides[i][0]) * f, sz = sides[i][1] + (sides[(i + 1) % n][1] - sides[i][1]) * f;
        const w = widths[i] + (widths[(i + 1) % n] - widths[i]) * f;
        const l = sg * (w / 2 + lat);
        return [a[0] + (b[0] - a[0]) * f + sx * l, a[1] + (b[1] - a[1]) * f + 0.13, a[2] + (b[2] - a[2]) * f + sz * l];
      };
      const w0 = Math.max(0, g(f0)), w1 = Math.max(0, g(f1));
      stripes[(i * steps + k) % 2].push(...P(f0, 0), ...P(f1, 0), ...P(f1, w1), ...P(f0, 0), ...P(f1, w1), ...P(f0, w0));
    }
  }
  stripes.forEach((pos, k) => { if (pos.length) group.add(new THREE.Mesh(flat(pos), HATCH[k])); });
  return group;
}

// 三角形の配列から、上向きの平らな形を作る（上から見て表になるよう、三角形の向きをそろえる）
function flat(pos) {
  for (let i = 0; i < pos.length; i += 9) {
    const ux = pos[i + 3] - pos[i], uz = pos[i + 5] - pos[i + 2];
    const vx = pos[i + 6] - pos[i], vz = pos[i + 8] - pos[i + 2];
    if (uz * vx - ux * vz < 0) for (let k = 0; k < 3; k++) [pos[i + 3 + k], pos[i + 6 + k]] = [pos[i + 6 + k], pos[i + 3 + k]];
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  const nrm = new Float32Array(pos.length);
  for (let i = 1; i < nrm.length; i += 3) nrm[i] = 1;
  g.setAttribute("normal", new THREE.BufferAttribute(nrm, 3));
  return g;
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
