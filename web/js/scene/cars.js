// コースを周回するマシン。走行モードのマシンを軽くした形（assets/models/f1-car-low.glb。pipeline/model_f1_car.py が書く）。
// 読み込むまで・読めないときは、部品を組み合わせた簡単な形を見せる
import * as THREE from "three";
import { gltfLoader } from "./models.js";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";

// 箱の前（+z）の端をすぼめる。sx・sy … 前の端の幅・高さの倍率 / drop … 前の端を下げる量(m)
function wedge(w, h, l, x, y, z, { sx = 1, sy = 1, drop = 0 } = {}) {
  const g = new THREE.BoxGeometry(w, h, l);
  const p = g.getAttribute("position");
  for (let i = 0; i < p.count; i++) {
    if (p.getZ(i) > 0) p.setXYZ(i, p.getX(i) * sx, p.getY(i) * sy - drop, p.getZ(i));
  }
  const out = g.toNonIndexed().translate(x, y, z);
  out.computeVertexNormals();
  return out;
}

// 1台の形（全長 約5.3m・幅 約1.9m。進む向きが +z）。チーム名・ロゴの無い架空の車。
// 車体の2色（main・accent）と、黒（タイヤ・床・翼の一部）を頂点の色で塗り分けて、1回で描く
function carShape(main, accent) {
  const BLACK = 0x15181b, TYRE = 0x1d2023, HELMET = 0xf2c12e;
  const parts = [
    [wedge(1.5, 0.06, 3.3, 0, 0.1, -0.35, { sx: 0.55 }), BLACK],                              // 床
    [wedge(0.72, 0.5, 1.5, 0, 0.45, 0.55, { sx: 0.8, sy: 0.8 }), main],                       // 運転席のまわり
    [wedge(0.56, 0.38, 1.75, 0, 0.44, 2.1, { sx: 0.45, sy: 0.45, drop: 0.16 }), main],        // 鼻先
    [wedge(0.3, 0.05, 1.5, 0, 0.62, 1.95, { sx: 0.5, drop: 0.2 }), accent],                    // 鼻先の線
    ...[1, -1].map((s) => [wedge(0.48, 0.42, 1.75, s * 0.56, 0.4, -0.25, { sx: 0.8, sy: 0.85 }), main]),   // 横の張り出し
    ...[1, -1].map((s) => [wedge(0.03, 0.16, 1.5, s * 0.8, 0.44, -0.3), accent]),
    [wedge(0.42, 0.5, 1.9, 0, 0.66, -1.05, { sx: 0.8, sy: 1.25 }), main],                     // エンジンの覆い
    [wedge(0.05, 0.3, 1.1, 0, 0.95, -1.15, { sy: 0.6 }), accent],                              // 背びれ
    [new THREE.IcosahedronGeometry(0.15, 1).translate(0, 0.82, 0.42), HELMET],                 // ヘルメット
    [new THREE.TorusGeometry(0.34, 0.035, 4, 10, Math.PI).rotateX(-Math.PI / 2).translate(0, 0.92, 0.5), BLACK],   // 頭を守る輪
    [wedge(0.05, 0.3, 0.05, 0, 0.8, 0.84), BLACK],
    [wedge(1.85, 0.04, 0.42, 0, 0.16, 2.78), accent], [wedge(1.75, 0.03, 0.2, 0, 0.24, 2.62), main],               // 前の翼
    ...[1, -1].map((s) => [wedge(0.03, 0.22, 0.5, s * 0.93, 0.22, 2.75), main]),
    [wedge(1.0, 0.05, 0.34, 0, 0.94, -2.2), main], [wedge(1.0, 0.12, 0.05, 0, 0.86, -2.32), accent],               // 後ろの翼
    ...[1, -1].map((s) => [wedge(0.03, 0.55, 0.5, s * 0.51, 0.74, -2.2), BLACK]),
  ];
  for (const s of [1, -1]) {
    for (const [x, z, w] of [[0.78, 1.72, 0.3], [0.74, -1.68, 0.38]]) {
      parts.push([new THREE.CylinderGeometry(0.36, 0.36, w, 16).rotateZ(Math.PI / 2).translate(s * x, 0.36, z), TYRE]);
      parts.push([new THREE.CylinderGeometry(0.2, 0.2, 0.02, 10).rotateZ(Math.PI / 2).translate(s * (x + w / 2 + 0.005), 0.36, z), 0x6d747a]);   // 車輪
      parts.push([wedge(0.6, 0.03, 0.05, s * 0.45, 0.42, z), BLACK]);   // 車体と車輪をつなぐ腕
    }
  }
  const c = new THREE.Color();
  return mergeGeometries(parts.map(([g, hex]) => {
    const geo = g.index ? g.toNonIndexed() : g;
    c.setHex(hex);
    const col = new Float32Array(geo.getAttribute("position").count * 3);
    for (let i = 0; i < col.length; i += 3) c.toArray(col, i);
    geo.setAttribute("color", new THREE.BufferAttribute(col, 3));
    return geo;
  }));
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

// 軽いモデルの材質：塗り分けの画像（R＝車体の色、G＝差し色、B＝そのほかの明るさ）に、車ごとの色を掛ける
function teamPaint(base, main, accent) {
  const mat = base.clone();
  const uniforms = { teamMain: { value: new THREE.Color(main) }, teamAccent: { value: new THREE.Color(accent) } };
  mat.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, uniforms);
    shader.fragmentShader = shader.fragmentShader
      .replace("#include <common>", "#include <common>\nuniform vec3 teamMain;\nuniform vec3 teamAccent;")
      .replace("#include <map_fragment>", `vec3 part = texture2D( map, vMapUv ).rgb;
        diffuseColor.rgb = teamMain * part.r + teamAccent * part.g + vec3( part.b * part.b );`);
  };
  mat.customProgramCacheKey = () => "team";
  return mat;
}

async function useModel(world, cars, colors) {
  const gltf = await (await gltfLoader(world.renderer)).loadAsync("assets/models/f1-car-low.glb");
  let src = null;
  gltf.scene.updateMatrixWorld(true);
  gltf.scene.traverse((o) => { if (o.isMesh) src = o; });
  // 塗り分けの画像は色ではなく割合なので、色の変換をしない
  src.material.map.colorSpace = THREE.NoColorSpace;
  src.material.map.anisotropy = Math.min(8, world.renderer.capabilities.getMaxAnisotropy());
  const mats = cars.map((_, i) => teamPaint(src.material, ...colors[i % colors.length]));
  const made = mats.map((mat) => {
    const m = new THREE.Mesh(src.geometry, mat);
    m.applyMatrix4(src.matrixWorld);       // 頂点を小さな整数で持つので、元の大きさに戻す行列が付いている
    m.position.y -= 0.1;                   // 車は路面より少し上に置かれる（下の onFrame）
    m.userData.noAO = true;
    return m;
  });
  const holder = new THREE.Group();
  holder.add(...made);
  try { await world.compile(holder); } catch { /* 描くときに組み立てる */ }
  cars.forEach((car, i) => {
    const old = car.mesh.geometry;
    car.mesh.geometry = EMPTY;             // 影の板と動きは今までの物をそのまま使う
    old.dispose();
    car.mesh.add(made[i]);
  });
  world.wake(100);
}
const EMPTY = new THREE.BufferGeometry().setAttribute("position", new THREE.BufferAttribute(new Float32Array(0), 3));

export function createCars(world, path, count = 6) {
  const blob = contactShadow();
  // [車体, 差し色]。実在のチームの色の組み合わせは使わない
  const colors = [[0x3b4247, 0xe8e9e6], [0xf1f1ee, 0x7a2fd6], [0x7a2fd6, 0xf4f4f0], [0x2f6f6a, 0xf0d060], [0xd9dad6, 0x2c3236], [0x8a2f3c, 0xe6d9c8]];
  const paint = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.35, metalness: 0.1 });
  const cars = [];
  for (let i = 0; i < count; i++) {
    const mesh = new THREE.Mesh(carShape(...colors[i % colors.length]), paint);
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
  // 最初の画面が出てから読む（起動を遅くしない）
  setTimeout(() => useModel(world, cars, colors).catch((err) => console.warn("マシンのモデルを読めなかったので、簡単な形で表示します", err)), 0);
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
