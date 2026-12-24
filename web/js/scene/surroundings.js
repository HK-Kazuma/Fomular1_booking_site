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
// 近くの木だけに使う、細かい形（高さ1）。離れると TREE_SHAPES に戻すので、全体の三角形の数はほとんど増えない
//   puffs … 葉のかたまり [x, y, z, 半径]。重ねて、輪郭がでこぼこした樹冠にする
function crown(puffs, { cy, r, squash = 0.86, seed = 0 }) {
  const parts = puffs.map(([x, y, z, k], i) => {
    const g = new THREE.IcosahedronGeometry(k, 1);
    g.deleteAttribute("uv");
    const p = g.getAttribute("position"), v = new THREE.Vector3();
    for (let j = 0; j < p.count; j++) {
      v.fromBufferAttribute(p, j);
      const h = Math.sin(Math.round(v.x * 300) * 1.7 + Math.round(v.y * 300) * 2.9 + Math.round(v.z * 300) * 4.1 + i * 5.3 + seed);
      const s = 1 + h * 0.13;
      p.setXYZ(j, x + v.x * s, y + v.y * s * squash, z + v.z * s);
    }
    return g;
  });
  const g = mergeGeometries(parts), p = g.getAttribute("position"), n = g.getAttribute("normal");
  const col = new Float32Array(p.count * 3), v = new THREE.Vector3(), own = new THREE.Vector3();
  const per = p.count / puffs.length;
  for (let i = 0; i < p.count; i++) {
    const [x, y, z, k] = puffs[Math.floor(i / per)];
    // 向き：かたまりごとの丸みと、樹冠全体の丸みを混ぜる
    v.fromBufferAttribute(p, i);
    own.set(v.x - x, v.y - y, v.z - z).divideScalar(k);
    const out = Math.hypot(v.x, v.y - cy, v.z) / r;
    const lift = own.y;                                   // かたまりの下側は、下の葉の陰
    own.multiplyScalar(0.75).add(new THREE.Vector3(v.x, v.y - cy, v.z).divideScalar(r).multiplyScalar(0.45)).normalize();
    n.setXYZ(i, own.x, own.y, own.z);
    const t = THREE.MathUtils.clamp((v.y - cy) / r * 0.5 + 0.5, 0, 1);
    const a = THREE.MathUtils.clamp(0.56 + 0.46 * t + 0.16 * lift + 0.3 * (out - 0.75), 0.3, 1.25);
    col.set([a, a * 1.01, a * 0.94], i * 3);              // 奥・下ほど暗い
  }
  g.setAttribute("color", new THREE.BufferAttribute(col, 3));
  return leafy(g, 1);
}

// 葉の面の印（1＝丸い樹冠。ふちを葉の形にかじる。0＝幹・針葉樹）
function leafy(g, v) {
  g.setAttribute("leaf", new THREE.BufferAttribute(new Float32Array(g.getAttribute("position").count).fill(v), 1));
  return g;
}

// 近くの木の材質：樹冠のふちを葉の大きさのむらで欠けさせ、葉のまとまりの明暗を足す（形も画像も増やさない）
function leafEdges(mat) {
  const before = mat.onBeforeCompile;
  mat.onBeforeCompile = (shader, renderer) => {
    before.call(mat, shader, renderer);
    shader.vertexShader = shader.vertexShader
      .replace("#include <common>", "#include <common>\nattribute float leaf;\nvarying float vLeaf;")
      .replace("#include <begin_vertex>", "#include <begin_vertex>\nvLeaf = leaf;");
    shader.fragmentShader = shader.fragmentShader
      .replace("#include <common>", "#include <common>\nvarying float vLeaf;")
      .replace("#include <alphatest_fragment>", `#include <alphatest_fragment>
      if ( vLeaf > 0.5 ) {
        vec2 lp = vDetailPos.xz * 0.17 + vDetailPos.y * vec2( 0.13, 0.11 );
        float clump = texture2D( detailMap, lp ).g;
        float facing = abs( dot( normalize( vNormal ), normalize( vViewPosition ) ) );
        if ( facing < 0.1 + ( clump - 0.3 ) * 1.25 ) discard;
        diffuseColor.rgb *= 0.62 + 0.76 * texture2D( detailMap, lp * 0.6 + 0.37 ).g;
      }`);
  };
  mat.customProgramCacheKey = () => "near-leaf";
  return mat;
}

// 針葉樹の枝の1段：ふちが垂れてぎざぎざの円すい
function tier(y, h, r, n, turn) {
  const pos = [], nrm = [], col = [];
  const P = (i) => {
    const a = (i / n) * Math.PI * 2 + turn, tip = i % 2 === 0;
    const k = r * (tip ? 1 : 0.68);
    return [Math.cos(a) * k, y - (tip ? 0.035 : 0), Math.sin(a) * k];
  };
  const put = (v, up, c) => {
    const L = Math.hypot(v[0], v[2]) || 1;
    pos.push(...v); nrm.push(v[0] / L * 0.8, up, v[2] / L * 0.8); col.push(c, c, c * 0.95);
  };
  for (let i = 0; i < n; i++) {
    const a = P(i), b = P(i + 1), top = [0, y + h, 0], under = [0, y + h * 0.3, 0];
    const mid = [(a[0] + b[0]) * 0.01, y + h, (a[2] + b[2]) * 0.01];
    put(top, 0.6, 0.42); nrm.splice(-3, 3, mid[0] / r * 40, 0.6, mid[2] / r * 40);
    put(b, 0.6, i % 2 ? 0.92 : 0.66); put(a, 0.6, i % 2 ? 0.66 : 0.92);
    for (const v of [under, a, b]) { pos.push(...v); nrm.push(0, -1, 0); col.push(0.3, 0.3, 0.3); }
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute("normal", new THREE.Float32BufferAttribute(nrm, 3));
  g.setAttribute("color", new THREE.Float32BufferAttribute(col, 3));
  g.normalizeNormals();
  return leafy(g, 0);
}

const NEAR_SHAPES = [
  () => mergeGeometries([
    leafy(tint(new THREE.CylinderGeometry(0.022, 0.042, 0.52, 7, 1, true).translate(0, 0.26, 0), TRUNK), 0),
    leafy(tint(new THREE.CylinderGeometry(0.01, 0.018, 0.26, 5, 1, true).translate(0, 0.13, 0).rotateZ(-0.75).translate(0.01, 0.36, 0), TRUNK), 0),
    leafy(tint(new THREE.CylinderGeometry(0.01, 0.018, 0.24, 5, 1, true).translate(0, 0.12, 0).rotateX(0.8).translate(0, 0.38, 0.01), TRUNK), 0),
    crown([[0, 0.66, 0, 0.21], [0.17, 0.57, 0.05, 0.155], [-0.15, 0.59, 0.1, 0.16], [0.03, 0.55, -0.18, 0.155], [-0.13, 0.7, -0.1, 0.15],
      [0.11, 0.76, -0.05, 0.15], [0.02, 0.73, 0.14, 0.15], [-0.03, 0.85, 0.0, 0.13]], { cy: 0.64, r: 0.33 }),
  ]),
  () => mergeGeometries([
    leafy(tint(new THREE.CylinderGeometry(0.012, 0.035, 0.6, 6, 1, true).translate(0, 0.3, 0), TRUNK), 0),
    tier(0.2, 0.3, 0.235, 14, 0), tier(0.34, 0.27, 0.205, 14, 0.5), tier(0.48, 0.24, 0.17, 12, 1.1), tier(0.62, 0.21, 0.13, 10, 1.9), tier(0.76, 0.23, 0.085, 8, 2.6),
  ]),
  () => crown([[0, 0.34, 0, 0.27], [0.25, 0.24, 0.06, 0.21], [-0.23, 0.25, 0.1, 0.22], [0.05, 0.23, -0.26, 0.21], [-0.06, 0.24, 0.27, 0.2], [0.12, 0.42, -0.04, 0.2]], { cy: 0.28, r: 0.45, seed: 2 }),
];
const NEAR_REACH = 90;              // カメラからこの距離(m)までの木を細かい形にする
const NEAR_MAX = [70, 120, 40];      // 種類ごとの本数の上限（近い順）。スマホは3分の1
const NEAR_STEP = 12;               // カメラがこの距離(m)動くごとに選び直す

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
function trees(list, ground, group, skip, small) {
  const tiles = new Map();   // "種類:x:z" → 木の番号
  list.forEach((t, i) => {
    if (skip(t[0], t[1])) return;
    const key = `${t[3]}:${Math.floor(t[0] / TILE)}:${Math.floor(t[1] / TILE)}`;
    if (!tiles.has(key)) tiles.set(key, []);
    tiles.get(key).push(i);
  });
  const shapes = TREE_SHAPES.map((make) => make());
  const place = [];          // 木の番号 → 置いた場所（近くの木を選ぶとき・元に戻すときに使う）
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
      place[i] = { mesh, k, kind, x: p.x, y: p.y, z: p.z, matrix: m.clone(), color: c.clone() };
    });
    mesh.computeBoundingSphere();   // かたまりの範囲（画面外判定に使う）
    mesh.castShadow = true;
    mesh.receiveShadow = true;
    group.add(mesh);
  }
  return detailOn() ? nearTrees(place.filter(Boolean), group, small ? 1 / 3 : 1) : () => false;   // 白い模型のときは簡単な形だけ
}

// カメラの近くの木だけを、細かい形の InstancedMesh（種類ごとに1つ）で描く。元の木は大きさ 0 にして隠す
function nearTrees(all, group, share) {
  const HIDE = new THREE.Matrix4().makeScale(0, 0, 0);
  const mat = leafEdges(addDetail(new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.9 }), "leaf"));
  const pools = NEAR_SHAPES.map((make, kind) => {
    const mesh = new THREE.InstancedMesh(make(), mat, Math.round(NEAR_MAX[kind] * share));
    mesh.setColorAt(0, new THREE.Color(1, 1, 1));   // 色の欄を先に作る（後から足すとシェーダーが組み直しになる）
    mesh.count = 0;
    mesh.castShadow = mesh.receiveShadow = true;
    mesh.frustumCulled = false;                     // カメラのまわりの木なので、ほぼいつも画面に入る
    group.add(mesh);
    return { mesh, max: mesh.instanceMatrix.count, shown: new Set() };
  });
  const last = new THREE.Vector3(Infinity, 0, 0);
  // 選び直して変わったら true
  return (cam) => {
    if (cam.distanceToSquared(last) < NEAR_STEP * NEAR_STEP) return false;
    last.copy(cam);
    const found = pools.map(() => []);
    for (const t of all) {
      const dx = t.x - cam.x, dz = t.z - cam.z;
      if (Math.abs(dx) > NEAR_REACH || Math.abs(dz) > NEAR_REACH) continue;
      const d = dx * dx + dz * dz + (t.y - cam.y) ** 2;
      if (d < NEAR_REACH * NEAR_REACH) found[t.kind].push([d, t]);
    }
    let changed = false;
    pools.forEach((pool, kind) => {
      const want = new Set(found[kind].sort((a, b) => a[0] - b[0]).slice(0, pool.max).map(([, t]) => t));
      if (want.size === pool.shown.size && [...want].every((t) => pool.shown.has(t))) return;
      changed = true;
      for (const t of pool.shown) if (!want.has(t)) { t.mesh.setMatrixAt(t.k, t.matrix); t.mesh.instanceMatrix.needsUpdate = true; }
      for (const t of want) if (!pool.shown.has(t)) { t.mesh.setMatrixAt(t.k, HIDE); t.mesh.instanceMatrix.needsUpdate = true; }
      let i = 0;
      for (const t of want) { pool.mesh.setMatrixAt(i, t.matrix); pool.mesh.setColorAt(i++, t.color); }
      pool.mesh.count = i;
      pool.mesh.instanceMatrix.needsUpdate = pool.mesh.instanceColor.needsUpdate = true;
      pool.shown = want;
    });
    return changed;
  };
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

// small … スマホ（細かい木の本数を減らす）
export function createSurroundings(data, { small = false } = {}) {
  const group = new THREE.Group();
  const s = data.surroundings;
  const updates = [];
  const proxies = new Map();
  let near = () => false;
  if (s) {
    const ground = data.groundHeight;
    roads(s.roads ?? [], ground, group, modelAreas(data, "replacesFence", "roads"), proxies);
    near = trees(s.trees ?? [], ground, group, (x, z) => !!s.wheel && underWheel(s.wheel, x, z), small);
    tanks(s.tanks ?? [], ground, group);
    if (s.wheel) {
      const wheel = createFerrisWheel(s.wheel, ground);
      group.add(wheel.group);
      updates.push(wheel.update);
    }
  }
  return { group, proxies, update: (dt) => updates.forEach((f) => f(dt)), near };
}
