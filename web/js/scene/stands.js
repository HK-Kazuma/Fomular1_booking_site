// スタンド：エリアごとに、列ごとの段（長さ・高さは実際の形と地面に合わせてある）を積んだ塊を作る
import * as THREE from "three";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";
import { getSeatSpec } from "../booking/seatGeometry.js";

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

export function createStands({ stands }) {
  const group = new THREE.Group();
  const meshes = [];
  for (const stand of stands) {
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
    for (const m of meshes) m.material.color.copy(COLORS[fn(m.userData)] ?? COLORS.normal);
  }
  function setVisible(fn) {
    for (const m of meshes) m.visible = fn(m.userData);
  }

  return { group, meshes, paint, setVisible };
}
