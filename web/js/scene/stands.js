// スタンド：エリアごとに、列ごとの段（長さ・高さは実際の形と地面に合わせてある）を積んだ塊を作る
import * as THREE from "three";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";
import { getSeatSpec } from "../booking/seatGeometry.js";
import { seatColor } from "./standStyle.js";

const COLORS = {
  normal: new THREE.Color(0xd5d8d5),
  dim: new THREE.Color(0xc9ccca),
  hover: new THREE.Color(0xc9b1f0),
  active: new THREE.Color(0xa47ae3),
};

function sectionGeometry(section) {
  const spec = getSeatSpec();
  const [ox, , oz] = section.origin;
  const [ux, uz] = section.u;
  const [vx, vz] = section.v;
  const rot = new THREE.Matrix4().makeRotationY(Math.atan2(-uz, ux)); // ローカルx軸を u に合わせる
  const bottom = section.base;                                         // 一番低い地面より少し下まで埋める
  const parts = [];
  // a: u方向の中心(m) / b: v方向の中心(m) / y: 高さの中心
  const place = (w, h, d, a, b, y) => {
    const g = new THREE.BoxGeometry(w, h, d);
    const m = rot.clone();
    m.setPosition(ox + ux * a + vx * b, y, oz + uz * a + vz * b);
    parts.push(g.applyMatrix4(m).toNonIndexed());
  };

  // 列ごとの範囲（席が0の列は前の列の範囲を使う）
  let lastA = 0, lastB = section.width;
  const ranges = section.rowSeats.map((n, r) => {
    if (n > 0) { lastA = section.rowStart[r] - 0.2; lastB = section.rowStart[r] + n * spec.seatPitch + 0.2; }
    return [lastA, lastB];
  });

  const blockW = spec.blockSeats * spec.seatPitch;
  for (let r = 0; r < section.rows; r++) {
    const [a0, a1] = ranges[r];
    const tops = section.rowTops[r];
    const b = (r + 0.5) * spec.rowDepth;
    // 段：ブロック（blockSeats 席ごと）に分けて、それぞれの高さで積む
    for (let k = 0; k < tops.length; k++) {
      const s0 = k === 0 ? a0 : section.rowStart[r] + k * blockW;
      const s1 = k === tops.length - 1 ? a1 : section.rowStart[r] + (k + 1) * blockW;
      if (s1 - s0 <= 0.01) continue;
      place(s1 - s0, tops[k] - bottom, spec.rowDepth, (s0 + s1) / 2, b, (tops[k] + bottom) / 2);
    }
    // 左右の手すり壁（厚み20cm、段の上35cm〜下50cm）。地面まで伸ばすと斜面で板が林立して見えるので短くする
    place(0.2, 0.85, spec.rowDepth, a0 - 0.1, b, tops[0] - 0.075);
    place(0.2, 0.85, spec.rowDepth, a1 + 0.1, b, tops[tops.length - 1] - 0.075);
  }
  // 最前列の前の腰壁（コースとの仕切り）
  {
    const [a0, a1] = ranges[0];
    const top = Math.min(...section.rowTops[0]) + 0.6;
    place(a1 - a0 + 0.4, top - bottom, 0.3, (a0 + a1) / 2, -0.15, (top + bottom) / 2);
  }
  // 最後列の後ろの壁
  {
    const r = section.rows - 1;
    const [a0, a1] = ranges[r];
    const top = Math.max(...section.rowTops[r]) + 1.2;
    place(a1 - a0 + 0.4, top - bottom, 0.3, (a0 + a1) / 2, section.rows * spec.rowDepth + 0.15, (top + bottom) / 2);
  }
  return mergeGeometries(parts);
}

// 座席の列：座面と背もたれの断面（前後 v・高さ y、段の上面から）を、列にそって伸ばした形。
// 1席ずつ描くと数が多すぎるので、全体を見るときはこの列で座席に見せる（standStyle.js に色があるスタンドだけ）
const SEAT_PROFILE = [[-0.22, 0.38], [-0.22, 0.455], [0.17, 0.455], [0.17, 0.87], [0.23, 0.87], [0.23, 0.05]];

function seatRowsGeometry(section) {
  const spec = getSeatSpec();
  const [ox, , oz] = section.origin;
  const [ux, uz] = section.u;
  const [vx, vz] = section.v;
  const at = (a, b, y) => [ox + ux * a + vx * b, y, oz + uz * a + vz * b];
  const pos = [];
  const tri = (p, q, r) => pos.push(...p, ...q, ...r);
  const blockW = spec.blockSeats * spec.seatPitch;
  for (let r = 0; r < section.rows; r++) {
    const n = section.rowSeats[r];
    if (!n) continue;
    const a0 = section.rowStart[r], a1 = a0 + n * spec.seatPitch;
    const b = (r + 0.5) * spec.rowDepth;
    const tops = section.rowTops[r];
    // 高さの同じブロックはつなげて1本にする
    const runs = [];
    for (let k = 0; k < tops.length; k++) {
      const s0 = Math.max(a0, a0 + k * blockW), s1 = Math.min(a1, a0 + (k + 1) * blockW);
      if (s1 - s0 <= 0.01) continue;
      const last = runs[runs.length - 1];
      if (last && Math.abs(last.y - tops[k]) < 0.005) last.s1 = s1;
      else runs.push({ s0, s1, y: tops[k] });
    }
    for (const { s0, s1, y } of runs) {
      const P = SEAT_PROFILE.map(([dv, dy]) => [at(s0, b + dv, y + dy), at(s1, b + dv, y + dy)]);
      // 側面：断面の辺ごとに1枚（u が左→右、断面は前→上→後ろ→下の順なので、この並びで外を向く）
      for (let i = 0; i < P.length; i++) {
        const [p0, p1] = P[i], [q0, q1] = P[(i + 1) % P.length];
        tri(p0, q0, q1); tri(p0, q1, p1);
      }
      // 両端のふた（断面の最後の点から扇形に）
      for (let i = 0; i < P.length - 2; i++) {
        tri(P[P.length - 1][0], P[i + 1][0], P[i][0]);
        tri(P[P.length - 1][1], P[i][1], P[i + 1][1]);
      }
    }
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  g.computeVertexNormals();
  return g;
}

export function createStands({ stands }) {
  const group = new THREE.Group();
  const meshes = [];
  const seatRows = new Map(); // スタンドのID → 座席の列の塊
  for (const stand of stands) {
    const color = seatColor(stand.id);
    if (color) {
      const geo = mergeGeometries(stand.sections.map(seatRowsGeometry));
      const mesh = new THREE.Mesh(geo, new THREE.MeshStandardMaterial({ color, roughness: 0.6 }));
      mesh.castShadow = true;
      mesh.receiveShadow = true;
      mesh.userData = { standId: stand.id, seat: color };
      seatRows.set(stand.id, mesh);
      group.add(mesh);
    }
    for (const section of stand.sections) {
      const mat = new THREE.MeshStandardMaterial({ color: COLORS.normal.clone(), roughness: 0.9 });
      const mesh = new THREE.Mesh(sectionGeometry(section), mat);
      mesh.castShadow = true;
      mesh.receiveShadow = true;
      mesh.userData = { standId: stand.id, sectionId: section.id };
      meshes.push(mesh);
      group.add(mesh);
    }
  }

  // 状態に合わせて色を変える。fn(mesh.userData) が normal / dim / hover / active を返す
  function paint(fn) {
    const state = new Map();
    for (const m of meshes) {
      const name = fn(m.userData);
      m.material.color.copy(COLORS[name] ?? COLORS.normal);
      // 座席の列は、スタンドの中で一番目立つ状態に合わせて少し色を寄せる
      const prev = state.get(m.userData.standId);
      const rank = { hover: 3, active: 2, normal: 1, dim: 0 };
      if (prev == null || (rank[name] ?? 1) > (rank[prev] ?? 1)) state.set(m.userData.standId, name);
    }
    for (const [id, mesh] of seatRows) {
      const name = state.get(id);
      const c = mesh.material.color.copy(mesh.userData.seat);
      if (name === "hover" || name === "active") c.lerp(COLORS[name], 0.45);
      else if (name === "dim") c.multiplyScalar(0.9);
    }
  }
  // 1席ずつの席を出しているスタンドでは、座席の列を隠す（重なるので）
  function hideSeatRows(standId) {
    for (const [id, mesh] of seatRows) mesh.visible = id !== standId;
  }
  function setVisible(fn) {
    for (const m of meshes) m.visible = fn(m.userData);
  }

  return { group, meshes, paint, setVisible, hideSeatRows };
}
