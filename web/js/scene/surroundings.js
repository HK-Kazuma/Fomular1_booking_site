// サーキットの周り：木（広葉樹・針葉樹・低木）、道路、観覧車（形は ferrisWheel.js）、タンク・煙突
// 木は数が多い（1万6千本ほど）ので、種類と場所のかたまりごとに InstancedMesh でまとめて描く
import * as THREE from "three";
import { addDetail, detailOn } from "./detail.js";
import { modelAreas } from "./areas.js";
import { createFerrisWheel, underWheel } from "./ferrisWheel.js";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";

const WHITE = new THREE.MeshStandardMaterial({ color: 0xf3f4f1, roughness: 0.6, metalness: 0.1 });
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
    foliage(new THREE.IcosahedronGeometry(0.33, 0).scale(1, 0.95, 1).translate(0, 0.64, 0), { cy: 0.64 }),
  ]),
  // 1 針葉樹：幹＋円すい
  () => mergeGeometries([
    tint(new THREE.CylinderGeometry(0.03, 0.045, 0.35, 5, 1, true).translate(0, 0.175, 0), TRUNK),
    foliage(new THREE.ConeGeometry(0.24, 0.78, 7, 1).translate(0, 0.6, 0), { cy: 0.45, bump: 0.08 }),
  ]),
  // 2 低木：低い丸い茂み
  () => foliage(new THREE.IcosahedronGeometry(0.5, 0).scale(1, 0.7, 1).translate(0, 0.32, 0), { cy: 0.32 }),
];
const LEAF_PLAIN = [0xa9bb98, 0x92a68c, 0xb3c1a1];   // 淡い緑（白い模型のとき・?detail=0）
const LEAF = [0x8aa866, 0x64845a, 0x93ab6a];         // 地形の森・低木の色（terrain.js の COVER_COLORS）になじむ緑

// 葉のかたまりを、角ばった石ではなく茂みに見せる。三角形の数は変えない：
//   ・頂点を少しでこぼこに動かす ・面ごとの折れ目を消して丸く照らす ・下ほど暗く（枝の陰）、上ほど明るく塗る
function foliage(geo, { cy, bump = 0.16 }) {
  if (!detailOn()) return tint(geo, 0xffffff);
  const g = tint(geo, 0xffffff);
  const p = g.getAttribute("position"), n = g.getAttribute("normal"), c = g.getAttribute("color");
  g.computeBoundingBox();
  const { min, max } = g.boundingBox;
  const v = new THREE.Vector3();
  for (let i = 0; i < p.count; i++) {
    v.fromBufferAttribute(p, i);
    // 同じ場所の頂点は同じだけ動かす（すき間が開かないように、座標から量を決める）
    const h = Math.sin(Math.round(v.x * 100) * 1.7 + Math.round(v.y * 100) * 2.9 + Math.round(v.z * 100) * 4.1);
    const k = 1 + h * bump;
    p.setXYZ(i, v.x * k, cy + (v.y - cy) * k, v.z * k);
    v.set(v.x, (v.y - cy) * 1.1 + 0.05, v.z).normalize();
    n.setXYZ(i, v.x, v.y, v.z);
    const t = THREE.MathUtils.clamp((p.getY(i) - min.y) / (max.y - min.y), 0, 1);
    c.setXYZ(i, 0.5 + 0.62 * t, 0.52 + 0.6 * t, 0.5 + 0.5 * t);
  }
  return g;
}

// 木は 400m 四方のかたまりに分けて描く。1つの InstancedMesh だと
// 画面の外（席の後ろ側など）の木まで毎回描くことになるので、かたまりごとに画面外なら飛ばす
const TILE = 400;
function trees(list, ground, group, skip) {
  const tiles = new Map();   // "種類:x:z" → 木の番号
  list.forEach((t, i) => {
    if (skip(t[0], t[1])) return;
    const key = `${t[3]}:${Math.floor(t[0] / TILE)}:${Math.floor(t[1] / TILE)}`;
    if (!tiles.has(key)) tiles.set(key, []);
    tiles.get(key).push(i);
  });
  const shapes = TREE_SHAPES.map((make) => make());
  const leaf = detailOn() ? LEAF : LEAF_PLAIN;
  addDetail(TREE, "leaf");
  addDetail(ROAD, "asphalt");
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
      c.setHex(leaf[kind]).offsetHSL((rand(i, 3) - 0.5) * 0.04, 0, (rand(i, 4) - 0.5) * 0.14);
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
    trees(s.trees ?? [], ground, group, (x, z) => !!s.wheel && underWheel(s.wheel, x, z));
    tanks(s.tanks ?? [], ground, group);
    if (s.wheel) {
      const wheel = createFerrisWheel(s.wheel, ground);
      group.add(wheel.group);
      updates.push(wheel.update);
    }
  }
  return { group, proxies, update: (dt) => updates.forEach((f) => f(dt)) };
}
