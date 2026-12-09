// サーキットの周り：木（広葉樹・針葉樹・低木）、道路、観覧車（サーキットホイール）、タンク・煙突
// 木は数が多い（1万6千本ほど）ので、種類と場所のかたまりごとに InstancedMesh でまとめて描く
import * as THREE from "three";
import { modelAreas } from "./areas.js";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";

const WHITE = new THREE.MeshStandardMaterial({ color: 0xf3f4f1, roughness: 0.6, metalness: 0.1 });
const STEEL = new THREE.MeshStandardMaterial({ color: 0xd9dcdb, roughness: 0.5, metalness: 0.3 });
const CABIN = new THREE.MeshStandardMaterial({ color: 0xe4e7e6, roughness: 0.5 });
const GLASS = new THREE.MeshStandardMaterial({ color: 0x8b979e, roughness: 0.2, metalness: 0.3 });
const ROAD = new THREE.MeshStandardMaterial({
  color: 0x80848a, roughness: 0.95, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2,
});
const TREE = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.9 });

// 決まった乱数（同じ木はいつも同じ形・色）
function rand(i, k) {
  const x = Math.sin(i * 12.9898 + k * 78.233) * 43758.5453;
  return x - Math.floor(x);
}

// 形に1色の頂点色をつける（木の幹と葉で色を分けるため）
function tint(g, hex) {
  const geo = g.index ? g.toNonIndexed() : g;
  const c = new THREE.Color(hex);
  const col = new Float32Array(geo.getAttribute("position").count * 3);
  for (let i = 0; i < col.length; i += 3) c.toArray(col, i);
  geo.setAttribute("color", new THREE.BufferAttribute(col, 3));
  geo.deleteAttribute("uv");
  return geo;
}

// 高さ1の木の形（インスタンスごとに高さぶん拡大する）
const TRUNK = 0xb3a998;
const TREE_SHAPES = [
  // 0 広葉樹：幹＋丸い葉
  () => mergeGeometries([
    tint(new THREE.CylinderGeometry(0.035, 0.05, 0.5, 5, 1, true).translate(0, 0.25, 0), TRUNK),
    tint(new THREE.IcosahedronGeometry(0.33, 0).scale(1, 0.85, 1).translate(0, 0.66, 0), 0xffffff),
  ]),
  // 1 針葉樹：幹＋円すい
  () => mergeGeometries([
    tint(new THREE.CylinderGeometry(0.03, 0.045, 0.35, 5, 1, true).translate(0, 0.175, 0), TRUNK),
    tint(new THREE.ConeGeometry(0.24, 0.78, 7, 1).translate(0, 0.6, 0), 0xffffff),
  ]),
  // 2 低木：低い丸い茂み
  () => tint(new THREE.IcosahedronGeometry(0.5, 0).scale(1, 0.7, 1).translate(0, 0.32, 0), 0xffffff),
];
const LEAF = [0xa9bb98, 0x92a68c, 0xb3c1a1];   // 淡い緑（模型の木の色）

// 木は 400m 四方のかたまりに分けて描く。1つの InstancedMesh だと
// 画面の外（席の後ろ側など）の木まで毎回描くことになるので、かたまりごとに画面外なら飛ばす
const TILE = 400;
function trees(list, ground, group) {
  const tiles = new Map();   // "種類:x:z" → 木の番号
  list.forEach((t, i) => {
    const key = `${t[3]}:${Math.floor(t[0] / TILE)}:${Math.floor(t[1] / TILE)}`;
    if (!tiles.has(key)) tiles.set(key, []);
    tiles.get(key).push(i);
  });
  const shapes = TREE_SHAPES.map((make) => make());
  const m = new THREE.Matrix4(), q = new THREE.Quaternion(), s = new THREE.Vector3(), p = new THREE.Vector3();
  const up = new THREE.Vector3(0, 1, 0);
  const c = new THREE.Color();
  for (const [key, ids] of tiles) {
    const kind = Number(key.split(":")[0]);
    const mesh = new THREE.InstancedMesh(shapes[kind], TREE, ids.length);
    ids.forEach((i, k) => {
      const [x, z, h] = list[i];
      const w = 0.85 + rand(i, 1) * 0.3;
      q.setFromAxisAngle(up, rand(i, 2) * Math.PI * 2);
      m.compose(p.set(x, ground(x, z) - 0.2, z), q, s.set(h * w, h, h * w));
      mesh.setMatrixAt(k, m);
      // 色を少しずつ変える（明るさ ±7%、色み少し）
      c.setHex(LEAF[kind]).offsetHSL((rand(i, 3) - 0.5) * 0.04, 0, (rand(i, 4) - 0.5) * 0.14);
      mesh.setColorAt(k, c);
    });
    mesh.computeBoundingSphere();   // かたまりの範囲（画面外判定に使う）
    mesh.castShadow = true;
    mesh.receiveShadow = true;
    group.add(mesh);
  }
}

// 道路：折れ線を地面に沿った帯にする（地面より少し上に浮かせ、重なりのちらつきを防ぐ）
// 道路（OSM）。models.json の replacesFence の内側の部分は別の塊（proxies の "roads-<モデルID>"）にする
// （モデルが自分の道や舗装を持つとき、重ならないように隠す）
function roads(list, ground, group, areaOf, proxies) {
  const targets = new Map();
  const target = (id) => targets.get(id) ?? targets.set(id, { pos: [], idx: [] }).get(id);
  const addRun = (pts, half, T) => {
    const n = pts.length, base = T.pos.length / 3;
    for (let i = 0; i < n; i++) {
      const a = pts[Math.max(i - 1, 0)], b = pts[Math.min(i + 1, n - 1)];
      const tx = b[0] - a[0], tz = b[1] - a[1], L = Math.hypot(tx, tz) || 1;
      const sx = (tz / L) * half, sz = (-tx / L) * half;
      for (const sign of [1, -1]) {
        const x = pts[i][0] + sx * sign, z = pts[i][1] + sz * sign;
        T.pos.push(x, ground(x, z) + 0.2, z);
      }
    }
    for (let i = 0; i < n - 1; i++) {
      const a = base + i * 2, b = base + (i + 1) * 2;
      T.idx.push(a, a + 1, b, a + 1, b + 1, b);
    }
  };
  for (const r of list) {
    // 点ごとに範囲を見て、ひと続きの部分に分ける（境目の区間は両方に入れて、すき間を作らない）
    let run = [], runId = null;
    for (const p of r.points) {
      const id = areaOf(p[0], p[1]);
      if (run.length && id !== runId) {
        const last = run[run.length - 1];
        if (run.length >= 2) addRun(run, r.width / 2, target(runId));
        run = [last];
      }
      runId = id;
      run.push(p);
    }
    if (run.length >= 2) addRun(run, r.width / 2, target(runId));
  }
  for (const [id, T] of targets) {
    if (!T.pos.length) continue;
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(T.pos, 3));
    g.setIndex(T.idx);
    const nrm = new Float32Array(T.pos.length);
    for (let i = 1; i < nrm.length; i += 3) nrm[i] = 1;   // 上向き
    g.setAttribute("normal", new THREE.BufferAttribute(nrm, 3));
    const mesh = new THREE.Mesh(g, ROAD);
    mesh.receiveShadow = true;
    if (id) {
      const holder = new THREE.Group();
      holder.name = id;
      holder.add(mesh);
      proxies.set(id, holder);
      group.add(holder);
    } else group.add(mesh);
  }
}

// 2点を結ぶ丸い棒
function beam(a, b, r, mat) {
  const d = new THREE.Vector3().subVectors(b, a);
  const g = new THREE.CylinderGeometry(r, r, d.length(), 8, 1);
  const mesh = new THREE.Mesh(g, mat);
  mesh.position.copy(a).addScaledVector(d, 0.5);
  mesh.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), d.normalize());
  mesh.castShadow = true;
  return mesh;
}

// 観覧車：輪（2重のリム・スポーク・横つなぎ）がゆっくり回り、ゴンドラは水平のまま回る
function ferrisWheel(w, ground) {
  const R = w.diameter / 2;
  const g0 = ground(w.x, w.z);
  const root = new THREE.Group();
  root.position.set(w.x, g0 + w.hub, w.z);
  root.rotation.y = Math.atan2(-w.dir[1], w.dir[0]); // ローカルの x を車輪の面の向きに（z が軸）
  const rotor = new THREE.Group();
  root.add(rotor);

  const HALF = 1.5; // 2枚のリムの間隔の半分
  const rimParts = [];
  for (const z of [-HALF, HALF]) {
    rimParts.push(new THREE.TorusGeometry(R, 0.3, 6, 120).translate(0, 0, z));
    rimParts.push(new THREE.TorusGeometry(R * 0.9, 0.16, 5, 100).translate(0, 0, z));
  }
  const SPOKES = 32;
  for (let i = 0; i < SPOKES; i++) {
    const a = (i / SPOKES) * Math.PI * 2;
    for (const z of [-HALF, HALF]) {
      // 軸からリムへ
      const g = new THREE.CylinderGeometry(0.07, 0.07, R, 4, 1).translate(0, R / 2, 0).rotateZ(a - Math.PI / 2).translate(0, 0, z);
      rimParts.push(g);
    }
    // 2枚のリムをつなぐ横棒
    rimParts.push(new THREE.CylinderGeometry(0.12, 0.12, HALF * 2, 5, 1).rotateX(Math.PI / 2).translate(Math.cos(a) * R, Math.sin(a) * R, 0));
  }
  const rim = new THREE.Mesh(mergeGeometries(rimParts.map((g) => g.toNonIndexed())), WHITE);
  rim.castShadow = true;
  rotor.add(rim);
  const hub = new THREE.Mesh(new THREE.CylinderGeometry(1.3, 1.3, 5.2, 16).rotateX(Math.PI / 2), STEEL);
  hub.castShadow = true;
  root.add(hub);

  // 脚：軸の両端から、前後に開いて地面へ（A字）
  const H = w.hub;
  for (const zs of [-1, 1]) {
    const top = new THREE.Vector3(0, 0, zs * 2.6);
    for (const xs of [-1, 1]) {
      root.add(beam(top, new THREE.Vector3(xs * R * 0.42, -H, zs * 6.5), 0.55, STEEL));
    }
    root.add(beam(new THREE.Vector3(-R * 0.3, -H * 0.72, zs * 5.6), new THREE.Vector3(R * 0.3, -H * 0.72, zs * 5.6), 0.3, STEEL));
  }
  // 乗り場
  const deck = new THREE.Mesh(new THREE.BoxGeometry(R * 1.1, 3.2, 12), WHITE);
  deck.position.set(0, -H + 1.6, 0);
  deck.castShadow = deck.receiveShadow = true;
  root.add(deck);

  // ゴンドラ（屋根つきの箱＋窓の帯）
  const N = 36;
  const cabinGeo = mergeGeometries([
    new THREE.BoxGeometry(2.2, 2.3, 2.0).toNonIndexed(),
    new THREE.BoxGeometry(2.4, 0.25, 2.2).translate(0, 1.25, 0).toNonIndexed(),
  ]);
  const cabins = new THREE.InstancedMesh(cabinGeo, CABIN, N);
  const windows = new THREE.InstancedMesh(new THREE.BoxGeometry(2.24, 0.8, 2.04), GLASS, N);
  cabins.castShadow = true;
  root.add(cabins, windows);

  const m = new THREE.Matrix4();
  let angle = 0;
  function place() {
    rotor.rotation.z = angle;
    for (let i = 0; i < N; i++) {
      const a = angle + (i / N) * Math.PI * 2;
      const x = Math.cos(a) * R, y = Math.sin(a) * R - 2.0; // リムから吊り下げる
      cabins.setMatrixAt(i, m.makeTranslation(x, y, 0));
      windows.setMatrixAt(i, m.makeTranslation(x, y + 0.35, 0));
    }
    cabins.instanceMatrix.needsUpdate = true;
    windows.instanceMatrix.needsUpdate = true;
  }
  place();
  return {
    group: root,
    // 約12分で1周（実際の観覧車と同じくらいのゆっくりさ）
    update(dt) { angle += dt * (Math.PI * 2) / 720; place(); },
  };
}

// タンク（円柱）と煙突
function tanks(list, ground, group) {
  for (const t of list) {
    const g = ground(t.x, t.z);
    const chimney = t.kind === "chimney";
    const r = chimney ? Math.min(t.r, 2.0) : t.r;
    const mesh = new THREE.Mesh(new THREE.CylinderGeometry(chimney ? r * 0.7 : r, r, t.height, chimney ? 12 : 24), WHITE);
    mesh.position.set(t.x, g + t.height / 2 - 0.3, t.z);
    mesh.castShadow = mesh.receiveShadow = true;
    group.add(mesh);
  }
}

export function createSurroundings(data) {
  const group = new THREE.Group();
  const s = data.surroundings;
  const updates = [];
  const proxies = new Map();
  if (s) {
    const ground = data.groundHeight;
    roads(s.roads ?? [], ground, group, modelAreas(data, "replacesFence", "roads"), proxies);
    trees(s.trees ?? [], ground, group);
    tanks(s.tanks ?? [], ground, group);
    if (s.wheel) {
      const wheel = ferrisWheel(s.wheel, ground);
      group.add(wheel.group);
      updates.push(wheel.update);
    }
  }
  return { group, proxies, update: (dt) => updates.forEach((f) => f(dt)) };
}
