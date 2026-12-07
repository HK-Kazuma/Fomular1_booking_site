// コースを周回するマシン（席からの見え方を確かめるための簡単な形）
import * as THREE from "three";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";

function carShape() {
  const parts = [
    new THREE.BoxGeometry(0.9, 0.45, 4.2).translate(0, 0.45, 0.3),     // 胴体
    new THREE.BoxGeometry(1.6, 0.35, 1.8).translate(0, 0.38, 0.2),     // サイドポッド
    new THREE.BoxGeometry(1.9, 0.08, 0.5).translate(0, 0.25, 2.65),    // フロントウイング
    new THREE.BoxGeometry(1.0, 0.5, 0.15).translate(0, 0.95, -2.0),    // リアウイング
    new THREE.BoxGeometry(0.5, 0.45, 0.9).translate(0, 0.85, -0.6),    // エアボックス
  ];
  const wheel = new THREE.CylinderGeometry(0.34, 0.34, 0.38, 12).rotateZ(Math.PI / 2);
  for (const [x, z] of [[0.85, 1.75], [-0.85, 1.75], [0.85, -1.45], [-0.85, -1.45]]) {
    parts.push(wheel.clone().translate(x, 0.34, z));
  }
  return mergeGeometries(parts.map((g) => g.toNonIndexed()));
}

// 車の下の柔らかい影（毎コマ影を描き直さなくて済むよう、車の影は影マップに入れず板で描く）
function contactShadow() {
  const cv = document.createElement("canvas");
  cv.width = 32; cv.height = 64;
  const g = cv.getContext("2d");
  const grad = g.createRadialGradient(16, 32, 4, 16, 32, 30);
  grad.addColorStop(0, "rgba(0,0,0,0.55)");
  grad.addColorStop(0.55, "rgba(0,0,0,0.3)");
  grad.addColorStop(1, "rgba(0,0,0,0)");
  g.setTransform(1, 0, 0, 2, 0, -32);   // 縦長のだ円
  g.fillStyle = grad;
  g.fillRect(0, 0, 32, 64);
  const tex = new THREE.CanvasTexture(cv);
  tex.colorSpace = THREE.SRGBColorSpace;
  const mat = new THREE.MeshBasicMaterial({
    map: tex, transparent: true, depthWrite: false,
    polygonOffset: true, polygonOffsetFactor: -4, polygonOffsetUnits: -4,
  });
  return new THREE.Mesh(new THREE.PlaneGeometry(2.6, 5.6).rotateX(-Math.PI / 2), mat);
}

export function createCars(world, path, count = 6) {
  const shape = carShape();
  const blob = contactShadow();
  const shades = [0x3b4247, 0xf7f7f4, 0x7a2fd6, 0x5c6469, 0xe6e7e3, 0x2c3236];
  const cars = [];
  for (let i = 0; i < count; i++) {
    const mesh = new THREE.Mesh(shape, new THREE.MeshStandardMaterial({ color: shades[i % shades.length], roughness: 0.5 }));
    mesh.rotation.order = "YXZ";
    // 動く物は影マップ・AO に入れない（止まった景色の影と陰を使い回せるように）
    mesh.userData.noAO = true;
    const shadow = blob.clone();
    shadow.position.set(0, -0.06, 0.25);
    shadow.renderOrder = -1;
    mesh.add(shadow);
    world.scene.add(mesh);
    cars.push({ mesh, s: (path.length / count) * i * 0.37 + i * 40, pace: 1 });
  }
  world.onFrame((dt) => {
    for (const car of cars) {
      const here = path.at(car.s);
      car.s += here.speed * car.pace * dt;
      const p = path.at(car.s);
      const ahead = path.at(car.s + 2), behind = path.at(car.s - 2);
      car.mesh.position.set(p.x, p.y + 0.1, p.z);
      car.mesh.rotation.y = p.heading;
      car.mesh.rotation.x = -Math.atan2(ahead.y - behind.y, 4);   // 坂に合わせて前後に傾ける
    }
  });
  return cars;
}
