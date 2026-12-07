// 席を1つずつ置く（選んだスタンドの全エリア分）。数千席あるので InstancedMesh で1回に描く
import * as THREE from "three";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";
import { seatPosition, seatIndex, seatFromIndex, seatCount } from "../booking/seatGeometry.js";
import { isSold } from "../booking/availability.js";
import { seatColor } from "./standStyle.js";

// 1席の形：座面・背もたれ・脚。前（コース側）が -z
function seatShape() {
  const pan = new THREE.BoxGeometry(0.44, 0.07, 0.4).translate(0, 0.42, -0.02);
  const back = new THREE.BoxGeometry(0.44, 0.42, 0.06).translate(0, 0.66, 0.2);
  const leg = new THREE.BoxGeometry(0.1, 0.38, 0.1).translate(0, 0.19, 0.05);
  return mergeGeometries([pan, back, leg].map((g) => g.toNonIndexed()));
}

const SHAPE = seatShape();
export const SEAT_COLORS = {
  free: new THREE.Color(0xffffff),
  sold: new THREE.Color(0x8a9094),
  dim: new THREE.Color(0xb7bbb9),
  pick: new THREE.Color(0xe2d3f8),
  hover: new THREE.Color(0xa77ce6),
  mine: new THREE.Color(0x7a2fd6),
  selected: new THREE.Color(0x7a2fd6),
};

export function createSeats(world) {
  const group = new THREE.Group();
  world.scene.add(group);
  let blocks = []; // { section, mesh }

  let real = SEAT_COLORS.free; // "real"：そのスタンドの実際の座席の色（standStyle.js。無ければ空席の白）

  function show(stand) {
    clear();
    if (!stand) return;
    real = seatColor(stand.id) ?? SEAT_COLORS.free;
    for (const section of stand.sections) {
      const count = seatCount(section);
      const mesh = new THREE.InstancedMesh(SHAPE, new THREE.MeshStandardMaterial({ roughness: 0.7 }), count);
      const [vx, vz] = section.v;
      const rot = new THREE.Matrix4().makeRotationY(Math.atan2(vx, vz));
      const m = new THREE.Matrix4();
      for (let r = 0; r < section.rows; r++) {
        for (let s = 0; s < section.rowSeats[r]; s++) {
          const p = seatPosition(section, r, s);
          m.copy(rot).setPosition(p.x, p.y, p.z);
          mesh.setMatrixAt(seatIndex(section, r, s), m);
        }
      }
      mesh.castShadow = true;
      mesh.receiveShadow = true;
      mesh.userData.section = section;
      blocks.push({ section, mesh });
      group.add(mesh);
    }
    paint(() => null);
  }

  // fn(section, row, seat) が色名を返す（null なら空席/売り切れの通常色。"real" は実際の座席の色）
  function paint(fn) {
    for (const { section, mesh } of blocks) {
      for (let r = 0; r < section.rows; r++) {
        for (let s = 0; s < section.rowSeats[r]; s++) {
          const name = fn(section, r, s) ?? (isSold(section, r, s) ? "sold" : "free");
          mesh.setColorAt(seatIndex(section, r, s), name === "real" ? real : SEAT_COLORS[name]);
        }
      }
      mesh.instanceColor.needsUpdate = true;
    }
  }

  function clear() {
    for (const { mesh } of blocks) { group.remove(mesh); mesh.dispose(); mesh.material.dispose(); }
    blocks = [];
  }

  // レイキャストの結果（instanceId）を列・番号に直す
  function decode(hit) {
    const section = hit.object.userData.section;
    return { section, ...seatFromIndex(section, hit.instanceId) };
  }

  return { group, show, paint, clear, decode, meshes: () => blocks.map((b) => b.mesh) };
}
