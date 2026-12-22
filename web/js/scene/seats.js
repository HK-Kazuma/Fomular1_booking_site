// 席を1つずつ置く（選んだスタンドの全エリア分）。数千席あるので InstancedMesh で1回に描く
import * as THREE from "three";
import { addDetail } from "./detail.js";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";
import { seatPosition, seatIndex, seatFromIndex, seatCount, getSeatSpec } from "../booking/seatGeometry.js";
import { isSold } from "../booking/availability.js";
import { seatColor, isBench, benchLegs } from "./standStyle.js";

function bend(geo, fn) {
  const p = geo.getAttribute("position");
  for (let i = 0; i < p.count; i++) p.setXYZ(i, ...fn(p.getX(i), p.getY(i), p.getZ(i)));
  const g = geo.toNonIndexed();
  g.computeVertexNormals();
  return g;
}

// 1席の形：座面・背もたれ・脚。前（コース側）が -z
function seatShape() {
  // 座面は前が少し高く、背もたれは上がすぼまって後ろへ倒れる（箱の頂点を動かすだけ。三角形の数は箱と同じ）
  const pan = bend(new THREE.BoxGeometry(0.44, 0.07, 0.4).translate(0, 0.42, -0.02), (x, y, z) => [x * (z < 0 ? 0.92 : 1), y - z * 0.1, z]);
  const back = bend(new THREE.BoxGeometry(0.44, 0.42, 0.06).translate(0, 0.66, 0.2), (x, y, z) => (y > 0.66 ? [x * 0.84, y, z + 0.07] : [x, y, z]));
  const leg = new THREE.BoxGeometry(0.1, 0.38, 0.1).translate(0, 0.19, 0.05);
  return mergeGeometries([pan, back, leg.toNonIndexed()]);
}

// ベンチ（背もたれ無し）の1席ぶん：席の間隔と同じ幅の板と、下の支え。となりの席とつながって1本のベンチに見える
function benchShape(pitch) {
  const plank = new THREE.BoxGeometry(pitch, 0.06, 0.32).translate(0, 0.4, -0.02);
  const foot = new THREE.BoxGeometry(0.12, 0.37, 0.22).translate(0, 0.185, 0);
  return mergeGeometries([plank, foot].map((g) => g.toNonIndexed()));
}

// 台に載せるベンチ（standStyle.js の legs）の1席ぶん：厚い板だけ（台は別に、legs m おきに置く）
function plankShape(pitch) {
  return new THREE.BoxGeometry(pitch, 0.08, 0.34).translate(0, 0.4, -0.02).toNonIndexed();
}
const LEG = new THREE.BoxGeometry(0.18, 0.36, 0.26).translate(0, 0.18, 0);   // 台（コンクリート）

const SHAPE = seatShape();
let benchCache = null, plankCache = null;   // { pitch, geo }
function benchFor(pitch) {
  if (benchCache?.pitch !== pitch) benchCache = { pitch, geo: benchShape(pitch) };
  return benchCache.geo;
}
function plankFor(pitch) {
  if (plankCache?.pitch !== pitch) plankCache = { pitch, geo: plankShape(pitch) };
  return plankCache.geo;
}
export const SEAT_COLORS = {
  free: new THREE.Color(0xffffff),
  sold: new THREE.Color(0x8a9094),
  dim: new THREE.Color(0xb7bbb9),
  pick: new THREE.Color(0xe2d3f8),
  hover: new THREE.Color(0xa77ce6),
  mine: new THREE.Color(0x7a2fd6),
  selected: new THREE.Color(0x7a2fd6),
};

const WEAR = 0.2, WEAR_BENCH = 0.05;   // ベンチは隣とつながった板なので、ごくわずかに
const tone = new THREE.Color();
const wear = (i) => { const x = Math.sin(i * 12.9898) * 43758.5453; return x - Math.floor(x); };

export function createSeats(world) {
  const group = new THREE.Group();
  world.scene.add(group);
  let blocks = []; // { section, mesh }
  let legMeshes = []; // ベンチの台（色は変えない・クリックの対象にしない）

  // "real"：その席の実際の座席の色（standStyle.js。エリアごとに違うことがある。無ければ空席の白）

  function show(stand) {
    clear();
    if (!stand) return;
    const pitch = getSeatSpec().seatPitch;
    const legMats = new Map();   // 台の色 → 材質
    for (const section of stand.sections) {
      const real = seatColor(stand.id, section.id) ?? SEAT_COLORS.free;
      const bench = isBench(stand.id, section.id);
      const legs = bench ? benchLegs(stand.id, section.id) : null;
      const shape = legs ? plankFor(pitch) : bench ? benchFor(pitch) : SHAPE;
      let legMat = null;
      if (legs) {
        const key = legs.color.getHex();
        if (!legMats.has(key)) legMats.set(key, new THREE.MeshStandardMaterial({ color: legs.color, roughness: 0.9 }));
        legMat = legMats.get(key);
      }
      const count = seatCount(section);
      const mesh = new THREE.InstancedMesh(shape, addDetail(new THREE.MeshStandardMaterial({ roughness: 0.65 }), "concrete"), count);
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
      blocks.push({ section, mesh, real, bench });
      group.add(mesh);
      if (legs) addLegs(section, rot, legs.every / pitch, legMat);
    }
    paint(() => null);
  }

  // ベンチの台：列ごとに、両端の少し内側と、そのあいだ every 席おき（ブロックの高さの違う所は席ごとの高さに合わせる）
  function addLegs(section, rot, every, mat) {
    const at = [];
    for (let r = 0; r < section.rows; r++) {
      const n = section.rowSeats[r];
      if (!n) continue;
      const k = Math.max(1, Math.round((n - 1) / every));
      for (let i = 0; i <= k; i++) at.push([r, Math.round(i * (n - 1) / k)]);
    }
    const mesh = new THREE.InstancedMesh(LEG, mat, at.length);
    const m = new THREE.Matrix4();
    at.forEach(([r, s], i) => {
      const p = seatPosition(section, r, s);
      m.copy(rot).setPosition(p.x, p.y, p.z);
      mesh.setMatrixAt(i, m);
    });
    mesh.castShadow = true;
    mesh.receiveShadow = true;
    legMeshes.push(mesh);
    group.add(mesh);
  }

  // fn(section, row, seat) が色名を返す（null なら空席/売り切れの通常色。"real" は実際の座席の色）
  function paint(fn) {
    for (const { section, mesh, real, bench } of blocks) {
      for (let r = 0; r < section.rows; r++) {
        for (let s = 0; s < section.rowSeats[r]; s++) {
          const name = fn(section, r, s) ?? (isSold(section, r, s) ? "sold" : "free");
          const i = seatIndex(section, r, s);
          // 実際の座席の色は、1席ずつわずかに濃さを変える（日焼け・汚れ。全部同じだと1枚の板に見える）
          mesh.setColorAt(i, name === "real" ? tone.copy(real).multiplyScalar(1 + (wear(i) - 0.5) * (bench ? WEAR_BENCH : WEAR)) : SEAT_COLORS[name]);
        }
      }
      mesh.instanceColor.needsUpdate = true;
    }
  }

  function clear() {
    for (const { mesh } of blocks) { group.remove(mesh); mesh.dispose(); mesh.material.dispose(); }
    blocks = [];
    const mats = new Set(legMeshes.map((m) => m.material));
    for (const mesh of legMeshes) { group.remove(mesh); mesh.dispose(); }
    for (const m of mats) m.dispose();
    legMeshes = [];
  }

  // レイキャストの結果（instanceId）を列・番号に直す
  function decode(hit) {
    const section = hit.object.userData.section;
    return { section, ...seatFromIndex(section, hit.instanceId) };
  }

  return { group, show, paint, clear, decode, meshes: () => blocks.map((b) => b.mesh) };
}
