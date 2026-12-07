// スタンド：エリアごとに、列の数だけ段を積んだ階段状の塊を作る
import * as THREE from "three";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";
import { getSeatSpec, sectionSize } from "../booking/seatGeometry.js";

const COLORS = {
  normal: new THREE.Color(0xd5d8d5),
  dim: new THREE.Color(0xc9ccca),
  hover: new THREE.Color(0xc9b1f0),
  active: new THREE.Color(0xa47ae3),
};

function sectionGeometry(section) {
  const spec = getSeatSpec();
  const { width } = sectionSize(section);
  const [ox, oy, oz] = section.origin;
  const [ux, uz] = section.u;
  const [vx, vz] = section.v;
  const angle = Math.atan2(-uz, ux); // ローカルx軸を u に合わせる回転
  const bottom = oy - 4;             // 斜面でも浮かないよう少し地面に埋める
  const parts = [];
  for (let r = 0; r < section.rows; r++) {
    const top = oy + (r + 1) * spec.rowRise;
    const h = top - bottom;
    const box = new THREE.BoxGeometry(width, h, spec.rowDepth);
    const m = new THREE.Matrix4().makeRotationY(angle);
    const a = width / 2, b = (r + 0.5) * spec.rowDepth;
    m.setPosition(ox + ux * a + vx * b, bottom + h / 2, oz + uz * a + vz * b);
    box.applyMatrix4(m);
    parts.push(box);
  }
  const rot = new THREE.Matrix4().makeRotationY(angle);
  const place = (geo, a, b, y) => {
    const m = rot.clone();
    m.setPosition(ox + ux * a + vx * b, y, oz + uz * a + vz * b);
    parts.push(geo.applyMatrix4(m));
  };
  const depth = section.rows * spec.rowDepth;
  const topY = oy + section.rows * spec.rowRise;
  // 最後列の後ろの壁（厚み30cm）
  place(new THREE.BoxGeometry(width + 0.6, topY + 1.2 - bottom, 0.3), width / 2, depth + 0.15, (topY + 1.2 + bottom) / 2);
  // 最前列の前の腰壁（コースとの仕切り）
  place(new THREE.BoxGeometry(width + 0.6, oy + 1.0 - bottom, 0.3), width / 2, -0.15, (oy + 1.0 + bottom) / 2);
  // 左右の側壁：段の形に沿った階段状の壁（厚み20cm、段より35cm高い）
  for (const a of [-0.1, width + 0.1]) {
    for (let r = 0; r < section.rows; r++) {
      const top = oy + (r + 1) * spec.rowRise + 0.35;
      place(new THREE.BoxGeometry(0.2, top - bottom, spec.rowDepth), a, (r + 0.5) * spec.rowDepth, (top + bottom) / 2);
    }
  }
  return mergeGeometries(parts.map((p) => p.toNonIndexed()));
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
