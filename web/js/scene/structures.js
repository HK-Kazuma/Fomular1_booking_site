// サーキット特有の建物・設置物
//   OSM から（structures.json）… 建物（ピットビル・VIP・チームオフィスなど）、壁、タイヤバリア、リーダータワー
//   コースの線から作るもの     … ピットウォール、観客席の前の金網（キャッチフェンス）、スタートの門、
//                                 グリッドの枠、ブレーキング目安の看板、屋根つきスタンドの屋根
// 色は模型らしく白と灰色だけ（金網・ガラス・タイヤだけ少し濃く）。
// ただし OSM の建物の屋根だけは、航空写真から取った色（structures.json の roofColor）で塗る
import * as THREE from "three";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";
import { getSeatSpec } from "../booking/seatGeometry.js";

const MAT = {
  building: new THREE.MeshStandardMaterial({ color: 0xf1f2ee, roughness: 0.85 }),
  roof: new THREE.MeshStandardMaterial({ color: 0xeceeea, roughness: 0.8, side: THREE.DoubleSide }),
  concrete: new THREE.MeshStandardMaterial({ color: 0xc9cdca, roughness: 0.95, side: THREE.DoubleSide }),
  tyre: new THREE.MeshStandardMaterial({ color: 0x5f6467, roughness: 0.9, side: THREE.DoubleSide }),
  dark: new THREE.MeshStandardMaterial({ color: 0x4d5357, roughness: 0.6 }),
  glass: new THREE.MeshStandardMaterial({ color: 0x84919a, roughness: 0.2, metalness: 0.35 }),
  steel: new THREE.MeshStandardMaterial({ color: 0x9da3a6, roughness: 0.5, metalness: 0.4 }),
  paint: new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.8 }),
  // 屋根の色つきの建物：色は頂点ごと（屋根の面＝写真の色、壁＝building と同じ白）
  tinted: new THREE.MeshStandardMaterial({ color: 0xffffff, vertexColors: true, roughness: 0.85 }),
};
const WALL_COLOR = new THREE.Color(0xf1f2ee);

// 金網：菱形の網目を透かしたテクスチャ（遠くから見ると薄い灰色の膜になる）
function chainLink() {
  const c = document.createElement("canvas");
  c.width = c.height = 64;
  const g = c.getContext("2d");
  g.strokeStyle = "rgba(72, 78, 82, 1)";
  g.lineWidth = 4;
  g.beginPath();
  g.moveTo(0, 0); g.lineTo(64, 64);
  g.moveTo(64, 0); g.lineTo(0, 64);
  g.stroke();
  const t = new THREE.CanvasTexture(c);
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  t.anisotropy = 8;
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}
const FENCE_MESH = new THREE.MeshStandardMaterial({
  map: chainLink(), transparent: true, depthWrite: false, side: THREE.DoubleSide, roughness: 0.6, metalness: 0.3,
});

// 数字の看板（ブレーキングの目安 3・2・1）
function numberMaterial(text) {
  const c = document.createElement("canvas");
  c.width = 128; c.height = 96;
  const g = c.getContext("2d");
  g.fillStyle = "#ffffff"; g.fillRect(0, 0, 128, 96);
  g.fillStyle = "#1e2a32";
  g.font = "bold 76px sans-serif";
  g.textAlign = "center"; g.textBaseline = "middle";
  g.fillText(text, 64, 52);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  return new THREE.MeshStandardMaterial({ map: t, roughness: 0.8 });
}

// ── 形を作る小道具 ──
// 材質ごとに形を集めておき、最後に1つの塊にまとめて描く（描画の回数を減らす）
function collector() {
  const parts = {};
  return {
    add(key, g) {
      const geo = g.index ? g.toNonIndexed() : g;
      if (!geo.getAttribute("uv")) geo.setAttribute("uv", new THREE.Float32BufferAttribute(new Float32Array(geo.getAttribute("position").count * 2), 2));
      if (!geo.getAttribute("normal")) geo.computeVertexNormals();
      geo.clearGroups();
      (parts[key] ??= []).push(geo);
    },
    build(group, { castShadow = true } = {}) {
      for (const [key, list] of Object.entries(parts)) {
        const mesh = new THREE.Mesh(mergeGeometries(list), MAT[key]);
        mesh.castShadow = castShadow;
        mesh.receiveShadow = true;
        group.add(mesh);
      }
    },
  };
}

// 箱。x 軸を (dx, dz) の向きにそろえて置く
function box(w, h, d, x, y, z, dx = 1, dz = 0) {
  const g = new THREE.BoxGeometry(w, h, d);
  g.applyMatrix4(new THREE.Matrix4().makeRotationY(Math.atan2(-dz, dx)).setPosition(x, y, z));
  return g;
}

// 三角形の配列（[x,y,z] ×3 ずつ）から形を作る
function triangles(pos, uv) {
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  if (uv) g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
  g.computeVertexNormals();
  return g;
}
function quad(pos, a, b, c, d) { pos.push(...a, ...b, ...c, ...a, ...c, ...d); }

// 平面の多角形を、地面に沿って高さ h だけ立ち上げる（壁・タイヤバリアのように細長くて斜面にまたがるもの）
function drape(ring, h, ground, sink = 0.6) {
  const n = ring.length;
  const g = ring.map(([x, z]) => ground(x, z));
  const pos = [];
  for (let i = 0; i < n; i++) {
    const j = (i + 1) % n;
    const [ax, az] = ring[i], [bx, bz] = ring[j];
    quad(pos, [ax, g[i] - sink, az], [bx, g[j] - sink, bz], [bx, g[j] + h, bz], [ax, g[i] + h, az]);
  }
  const tris = THREE.ShapeUtils.triangulateShape(ring.map(([x, z]) => new THREE.Vector2(x, z)), []);
  for (const [a, b, c] of tris) pos.push(ring[a][0], g[a] + h, ring[a][1], ring[b][0], g[b] + h, ring[b][1], ring[c][0], g[c] + h, ring[c][1]);
  return triangles(pos);
}

// 折れ線を幅 w の帯（多角形）にする
function thicken(line, w) {
  const left = [], right = [];
  for (let i = 0; i < line.length; i++) {
    const a = line[Math.max(i - 1, 0)], b = line[Math.min(i + 1, line.length - 1)];
    const tx = b[0] - a[0], tz = b[1] - a[1], L = Math.hypot(tx, tz) || 1;
    const sx = (tz / L) * w / 2, sz = (-tx / L) * w / 2;
    left.push([line[i][0] + sx, line[i][1] + sz]);
    right.push([line[i][0] - sx, line[i][1] - sz]);
  }
  return [...left, ...right.reverse()];
}

// 上面の4隅（[x,y,z]）から厚み t の板を作る（屋根）
function slab(c, t) {
  const down = (p) => [p[0], p[1] - t, p[2]];
  const pos = [];
  quad(pos, c[0], c[1], c[2], c[3]);
  quad(pos, down(c[3]), down(c[2]), down(c[1]), down(c[0]));
  for (let i = 0; i < 4; i++) {
    const a = c[i], b = c[(i + 1) % 4];
    quad(pos, a, down(a), down(b), b);
  }
  return triangles(pos);
}

// 平らな屋上の建物：多角形を、一番低い地面から高さぶん押し出す
function extrude(ring, base, top) {
  const shape = new THREE.Shape(ring.map(([x, z]) => new THREE.Vector2(x, z)));
  const g = new THREE.ExtrudeGeometry(shape, { depth: top - base, bevelEnabled: false });
  g.rotateX(Math.PI / 2);   // 押し出しの向きを下向きに（形の y がワールドの z になる）
  g.translate(0, top, 0);
  return g;
}

// 上を向いた面（屋根）を roof の色、ほかの面（壁）を wall の色にする
function tint(geo, roof, wall = WALL_COLOR) {
  const g = geo.index ? geo.toNonIndexed() : geo;
  if (!g.getAttribute("normal")) g.computeVertexNormals();
  const n = g.getAttribute("normal");
  const col = new Float32Array(n.count * 3);
  for (let i = 0; i < n.count; i++) (n.getY(i) > 0.7 ? roof : wall).toArray(col, i * 3);
  g.setAttribute("color", new THREE.BufferAttribute(col, 3));
  return g;
}

// ── OSM の建物 ──
// Blender のモデルに差し替える建物（models.json の replaces）は、まとめずに1棟ずつの塊にしておく。
// モデルを読み込むまでの代わり、遠くから見るときの軽い形として使い、models.js が出し入れする
function buildings(struct, ground, parts, replaced, proxies) {
  for (const b of struct.buildings) {
    const own = replaced.has(String(b.id));
    const target = own ? collector() : parts;
    buildingParts(b, ground, target);
    if (own) {
      const g = new THREE.Group();
      g.name = `proxy-${b.id}`;
      target.build(g);
      proxies.set(String(b.id), g);
    }
  }
}

function buildingParts(b, ground, parts) {
  const ring = b.footprint;
  const gs = ring.map(([x, z]) => ground(x, z));
  const minG = Math.min(...gs), maxG = Math.max(...gs);
  const top = Math.max(minG + b.height, maxG + Math.min(b.height, 2.5));
  const roofColor = b.roofColor ? new THREE.Color(b.roofColor) : null;   // 16進の色は sRGB → 描画用の色に直る
  try {
    if (b.kind === "canopy") {
      // 屋根だけの建物（駐輪場・売店の屋根など）：屋根板と柱
      const slabGeo = extrude(ring, top - 0.4, top);
      if (roofColor) parts.add("tinted", tint(slabGeo, roofColor, roofColor));
      else parts.add("roof", slabGeo);
      for (const [x, z] of ring.length <= 8 ? ring : ring.filter((_, i) => i % 2 === 0)) {
        const g = ground(x, z);
        parts.add("steel", box(0.3, top - g, 0.3, x, (top + g) / 2, z));
      }
      return;
    }
    const body = extrude(ring, minG - 1, top);
    if (roofColor) parts.add("tinted", tint(body, roofColor));
    else parts.add("building", body);
    if (b.kind === "pit") pitFacade(b, top, ground, parts);
  } catch {
    // 形が壊れている（自己交差など）ものは飛ばす
  }
}

// ピットビルのピットレーン側の面：ガレージの扉、2階のひさし、上の階のガラス帯
function pitFacade(b, top, ground, parts) {
  const STEP = 6.5;   // ガレージ1つの間口(m)
  for (const f of b.garages) {
    const [ax, az] = f.a, [bx, bz] = f.b;
    const [nx, nz] = f.normal;
    const L = Math.hypot(bx - ax, bz - az);
    const ex = (bx - ax) / L, ez = (bz - az) / L;
    const count = Math.max(1, Math.floor(L / STEP));
    const step = L / count;
    for (let k = 0; k < count; k++) {
      const t = (k + 0.5) * step;
      const x = ax + ex * t, z = az + ez * t;
      const g = ground(x + nx * 2, z + nz * 2);
      // 扉（少し濃い灰色の面）
      parts.add("dark", box(Math.min(5.2, step - 1.0), 4.2, 0.12, x + nx * 0.08, g + 2.1, z + nz * 0.08, ex, ez));
      // ひさし
      parts.add("roof", box(step + 0.02, 0.35, 2.8, x + nx * 1.4, g + 5.0, z + nz * 1.4, ex, ez));
      // 上の階のガラス帯
      const gh = Math.max(1.5, top - g - 7.6);
      parts.add("glass", box(step - 0.5, gh, 0.1, x + nx * 0.07, g + 6.1 + gh / 2, z + nz * 0.07, ex, ez));
    }
  }
}

// ── 壁・タイヤバリア（OSM） ──
function barriers(struct, ground, parts) {
  for (const w of struct.walls) {
    const ring = w.closed ? w.points : thicken(w.points, 0.3);
    try { parts.add("concrete", drape(ring, 1.1, ground)); } catch { /* 壊れた形は飛ばす */ }
  }
  for (const w of struct.tyres) {
    const ring = w.closed ? w.points : thicken(w.points, 1.2);
    try { parts.add("tyre", drape(ring, 1.0, ground)); } catch { /* 壊れた形は飛ばす */ }
  }
}

// ── リーダータワー（順位を表示する塔） ──
function towers(struct, ground, path, parts) {
  for (const t of struct.towers) {
    const g = ground(t.x, t.z);
    const near = path.nearest(t.x, t.z).point;
    let dx = near[0] - t.x, dz = near[2] - t.z;
    const L = Math.hypot(dx, dz) || 1; dx /= L; dz /= L;     // コースの方を向く
    const sx = dz, sz = -dx;                                // 表示板の横向き
    parts.add("steel", box(1.4, t.height - 9, 1.4, t.x, g + (t.height - 9) / 2, t.z));
    parts.add("building", box(3.4, 9.4, 0.8, t.x, g + t.height - 4.7, t.z, sx, sz));
    parts.add("dark", box(3.0, 9.0, 0.1, t.x + dx * 0.42, g + t.height - 4.7, t.z + dz * 0.42, sx, sz));
  }
}

// ── 金網（キャッチフェンス）とピットウォール ──
// コースの各点の左右で、金網を立てる位置（中心線からの距離）を決める：
//   ピットレーン側 … コースとピットレーンの間（ピットウォール）
//   スタンド側     … スタンドの前（あいだに OSM の壁があればその上）
// 金網を立てない所は NaN
function fenceOffsets(data, struct) {
  const { points: pts, widths: W, bridge } = data.scene.track;
  const n = pts.length;
  const fwd = [], side = [];
  for (let i = 0; i < n; i++) {
    const a = pts[(i - 1 + n) % n], b = pts[(i + 1) % n];
    const tx = b[0] - a[0], tz = b[2] - a[2], L = Math.hypot(tx, tz) || 1;
    fwd.push([tx / L, tz / L]);
    side.push([tz / L, -tx / L]); // track.js と同じ左右の向き
  }
  const pitPts = data.scene.pit?.points ?? [];
  const pitHalf = (data.scene.pit?.width ?? 0) / 2;

  const fronts = [];
  for (const stand of data.stands) {
    for (const s of stand.sections) {
      const ax = s.origin[0], az = s.origin[2];
      fronts.push({ ax, az, bx: ax + s.u[0] * s.width, bz: az + s.u[1] * s.width, fx: -s.v[0], fz: -s.v[1] });
    }
  }

  // OSM の壁を2mごとの点にして、12m 四方のマスに分けておく
  const CELL = 12, grid = new Map();
  const key = (cx, cz) => `${cx},${cz}`;
  for (const w of struct?.walls ?? []) {
    const r = w.points, m = w.closed ? r.length : r.length - 1;
    for (let k = 0; k < m; k++) {
      const a = r[k], b = r[(k + 1) % r.length];
      const steps = Math.max(1, Math.ceil(Math.hypot(b[0] - a[0], b[1] - a[1]) / 2));
      for (let s = 0; s <= steps; s++) {
        const x = a[0] + (b[0] - a[0]) * s / steps, z = a[1] + (b[1] - a[1]) * s / steps;
        const k2 = key(Math.floor(x / CELL), Math.floor(z / CELL));
        (grid.get(k2) ?? grid.set(k2, []).get(k2)).push([x, z]);
      }
    }
  }
  // 中心線から横に minLat〜maxLat の範囲で、一番内側にある OSM の壁
  function wallLateral(px, pz, fx, fz, sx, sz, minLat, maxLat) {
    let best = Infinity;
    const r = Math.ceil(maxLat / CELL);
    const cx = Math.floor(px / CELL), cz = Math.floor(pz / CELL);
    for (let i = -r; i <= r; i++) {
      for (let j = -r; j <= r; j++) {
        for (const [x, z] of grid.get(key(cx + i, cz + j)) ?? []) {
          const rx = x - px, rz = z - pz;
          if (Math.abs(rx * fx + rz * fz) > 3) continue;
          const lat = rx * sx + rz * sz;
          if (lat >= minLat && lat <= maxLat && lat < best) best = lat;
        }
      }
    }
    return Number.isFinite(best) ? best : null;
  }
  // 反対側を通るコースの別の区間（ヘアピンや並走区間）の縁までの距離
  function otherTrack(i, sx, sz, fx, fz) {
    const [px, , pz] = pts[i];
    let best = Infinity;
    for (let j = 0; j < n; j++) {
      const di = Math.abs(i - j);
      if (Math.min(di, n - di) < 30) continue;
      const rx = pts[j][0] - px, rz = pts[j][2] - pz;
      if (Math.abs(rx * fx + rz * fz) > 6) continue;
      const lat = rx * sx + rz * sz;
      if (lat > 0 && lat - W[j] / 2 < best) best = lat - W[j] / 2;
    }
    return best;
  }

  const off = { 1: new Float32Array(n).fill(NaN), [-1]: new Float32Array(n).fill(NaN) };
  for (let i = 0; i < n; i++) {
    if (bridge[i] > 0.5) continue;
    const [px, , pz] = pts[i];
    const [fx, fz] = fwd[i], [sx, sz] = side[i];
    const half = W[i] / 2;

    let pitLat = Infinity;
    for (const p of pitPts) {
      const rx = p[0] - px, rz = p[2] - pz;
      if (Math.abs(rx * fx + rz * fz) > 4) continue;
      const lat = rx * sx + rz * sz;
      if (Math.abs(lat) < Math.abs(pitLat)) pitLat = lat;
    }
    const pitSide = Math.abs(pitLat) < 40 ? Math.sign(pitLat) : 0;

    const standD = { 1: Infinity, [-1]: Infinity };
    for (const f of fronts) {
      const ex = f.bx - f.ax, ez = f.bz - f.az;
      const t = THREE.MathUtils.clamp(((px - f.ax) * ex + (pz - f.az) * ez) / (ex * ex + ez * ez || 1), 0, 1);
      const qx = f.ax + ex * t, qz = f.az + ez * t;
      const d = Math.hypot(qx - px, qz - pz);
      if (d > 100 || (px - qx) * f.fx + (pz - qz) * f.fz <= 0) continue; // スタンドがコースの方を向いていない
      const s = Math.sign((qx - px) * sx + (qz - pz) * sz) || 1;
      standD[s] = Math.min(standD[s], d);
    }

    for (const s of [1, -1]) {
      let o = NaN;
      if (pitSide === s) {
        const gap = Math.abs(pitLat) - half - pitHalf;
        if (gap >= 1.2) o = half + gap / 2;
      } else if (standD[s] < 100) {
        o = Math.max(half + 3, standD[s] - 4);
        const wl = wallLateral(px, pz, fx, fz, sx * s, sz * s, half + 0.8, Math.min(standD[s] - 2, 40));
        if (wl != null) o = wl;
        const edge = otherTrack(i, sx * s, sz * s, fx, fz);
        if (edge - 2 < o) o = (half + edge) / 2;
        if (o < half + 1) o = NaN;
      }
      off[s][i] = o;
    }
  }

  // ならす：短い切れ目を埋め、値のばらつきをならし、短すぎる区間は捨てる
  // そのあと、斜めに横切るコースやピットレーンの上にかかった所を外して、もう一度ならす
  const onRoad = (x, z) =>
    pts.some((p, j) => (p[0] - x) ** 2 + (p[2] - z) ** 2 < (W[j] / 2 + 0.3) ** 2) ||
    pitPts.some((p) => (p[0] - x) ** 2 + (p[2] - z) ** 2 < (pitHalf + 0.3) ** 2);
  for (const s of [1, -1]) {
    let o = smoothRuns(off[s]);
    // ならし直すと位置が少し動くので、道にかからなくなるまで（最大4回）くり返す
    for (let pass = 0; pass < 4; pass++) {
      const at = (i) => [pts[i][0] + side[i][0] * s * o[i], pts[i][2] + side[i][1] * s * o[i]];
      const drop = new Set();
      for (let i = 0; i < n; i++) {
        if (Number.isNaN(o[i])) continue;
        const [x, z] = at(i);
        if (onRoad(x, z)) drop.add(i);
        const j = (i + 1) % n;
        if (!Number.isNaN(o[j])) {
          const [x2, z2] = at(j);
          if (onRoad((x + x2) / 2, (z + z2) / 2)) { drop.add(i); drop.add(j); }
        }
      }
      if (!drop.size) break;
      for (const i of drop) o[i] = NaN;
      o = smoothRuns(o);
    }
    off[s] = o;
  }
  return { off, side };
}

function smoothRuns(a) {
  const n = a.length;
  const start = a.findIndex((v) => Number.isNaN(v));
  if (start < 0) return a;           // 一周ずっとある（PoC では起きない）
  const idx = (k) => (start + k) % n;
  // 3点以下の切れ目は前後から埋める
  for (let k = 0; k < n; k++) {
    if (!Number.isNaN(a[idx(k)]) || Number.isNaN(a[idx(k - 1 + n)])) continue;
    let e = k; while (e < n && Number.isNaN(a[idx(e)])) e++;
    if (e < n && e - k <= 3) {
      const v0 = a[idx(k - 1 + n)], v1 = a[idx(e)];
      for (let m = k; m < e; m++) a[idx(m)] = v0 + (v1 - v0) * (m - k + 1) / (e - k + 1);
    }
  }
  const out = new Float32Array(n).fill(NaN);
  let k = 0;
  while (k < n) {
    if (Number.isNaN(a[idx(k)])) { k++; continue; }
    let e = k; while (e < n && !Number.isNaN(a[idx(e)])) e++;
    if (e - k >= 6) {
      const run = []; for (let m = k; m < e; m++) run.push(a[idx(m)]);
      const med = run.map((_, i) => { const w = run.slice(Math.max(0, i - 3), i + 4).sort((x, y) => x - y); return w[w.length >> 1]; });
      med.forEach((_, i) => {
        const w = med.slice(Math.max(0, i - 2), i + 3);
        out[idx(k + i)] = w.reduce((x, y) => x + y, 0) / w.length;
      });
    }
    k = e;
  }
  return out;
}

const FENCE_TOP = 4.0;   // 金網の上端（地面から）
const WALL_TOP = 1.05;   // 下の壁の高さ

function fences(data, struct, ground, group, parts) {
  const pts = data.scene.track.points;
  const n = pts.length;
  const { off, side } = fenceOffsets(data, struct);
  const meshPos = [], meshUv = [];
  const posts = [];
  for (const s of [1, -1]) {
    const o = off[s];
    const start = o.findIndex((v) => Number.isNaN(v));
    let run = [];
    const flush = () => {
      if (run.length >= 2) fenceRun(run);
      run = [];
    };
    for (let k = 0; k <= n; k++) {
      const i = (start + k) % n;
      if (Number.isNaN(o[i])) { flush(); continue; }
      const x = pts[i][0] + side[i][0] * s * o[i], z = pts[i][2] + side[i][1] * s * o[i];
      run.push({ x, z, y: ground(x, z), sx: side[i][0] * s, sz: side[i][1] * s });
    }
    flush();
  }

  function fenceRun(run) {
    // 下のコンクリートの壁（厚さ30cm）
    const wallPos = [];
    let len = 0;
    for (let k = 0; k < run.length - 1; k++) {
      const a = run[k], b = run[k + 1];
      const t = 0.15;
      const ai = [a.x - a.sx * t, a.z - a.sz * t], ao = [a.x + a.sx * t, a.z + a.sz * t];
      const bi = [b.x - b.sx * t, b.z - b.sz * t], bo = [b.x + b.sx * t, b.z + b.sz * t];
      const ya = a.y + WALL_TOP, yb = b.y + WALL_TOP;
      quad(wallPos, [ai[0], a.y - 0.5, ai[1]], [bi[0], b.y - 0.5, bi[1]], [bi[0], yb, bi[1]], [ai[0], ya, ai[1]]);
      quad(wallPos, [ao[0], ya, ao[1]], [bo[0], yb, bo[1]], [bo[0], b.y - 0.5, bo[1]], [ao[0], a.y - 0.5, ao[1]]);
      quad(wallPos, [ai[0], ya, ai[1]], [bi[0], yb, bi[1]], [bo[0], yb, bo[1]], [ao[0], ya, ao[1]]);
      // 金網（網目 0.5m ごとに1枚の絵）
      const d = Math.hypot(b.x - a.x, b.z - a.z);
      const u0 = len / 0.5, u1 = (len + d) / 0.5, v = (FENCE_TOP - WALL_TOP) / 0.5;
      quad(meshPos, [a.x, ya, a.z], [b.x, yb, b.z], [b.x, b.y + FENCE_TOP, b.z], [a.x, a.y + FENCE_TOP, a.z]);
      meshUv.push(u0, 0, u1, 0, u1, v, u0, 0, u1, v, u0, v);
      len += d;
    }
    parts.add("concrete", triangles(wallPos));
    // 支柱（4mごと）と上の手すり
    for (const p of run) posts.push(p);
    const railPos = [];
    for (let k = 0; k < run.length - 1; k++) {
      const a = run[k], b = run[k + 1];
      quad(railPos, [a.x, a.y + FENCE_TOP - 0.06, a.z], [b.x, b.y + FENCE_TOP - 0.06, b.z], [b.x, b.y + FENCE_TOP + 0.06, b.z], [a.x, a.y + FENCE_TOP + 0.06, a.z]);
    }
    parts.add("steel", triangles(railPos));
  }

  if (meshPos.length) {
    const mesh = new THREE.Mesh(triangles(meshPos, meshUv), FENCE_MESH);
    mesh.userData.noAO = true;  // 透ける網は、陰（AO）の計算では無いものとして扱う
    mesh.renderOrder = 1;
    group.add(mesh);
  }
  const post = new THREE.InstancedMesh(new THREE.BoxGeometry(0.09, FENCE_TOP - WALL_TOP, 0.09), MAT.steel, posts.length);
  const m = new THREE.Matrix4();
  posts.forEach((p, k) => post.setMatrixAt(k, m.makeTranslation(p.x, p.y + (FENCE_TOP + WALL_TOP) / 2, p.z)));
  post.castShadow = true;
  group.add(post);
  return off;
}

// ── コース上の設置物：スタートの門（シグナル）とグリッドの枠 ──
function startArea(data, path, fenceOff, parts, group) {
  const { points, widths } = data.scene.track;
  const W = widths[0], half = W / 2;
  const p = path.at(0);
  const fx = Math.sin(p.heading), fz = Math.cos(p.heading);
  const sx = fz, sz = -fx; // 左右の向き（track.js と同じ）
  const y = points[0][1];

  // 門：両側の柱と、コースをまたぐ梁。ピット側の柱はピットウォールの上に立てる
  const latA = Number.isNaN(fenceOff[1][0]) ? half + 2.5 : fenceOff[1][0];
  const latB = -(Number.isNaN(fenceOff[-1][0]) ? half + 2.5 : fenceOff[-1][0]);
  const beamY = y + 6.4;
  for (const lat of [latA, latB]) {
    const x = p.x + sx * lat, z = p.z + sz * lat;
    parts.add("steel", box(0.5, beamY - y + 0.3, 0.5, x, (beamY + y) / 2, z));
  }
  const mid = (latA + latB) / 2;
  parts.add("steel", box(latA - latB + 0.5, 0.5, 0.6, p.x + sx * mid, beamY, p.z + sz * mid, sx, sz));
  // シグナル（5つ×2段の灯火。消灯している）
  parts.add("dark", box(4.4, 1.5, 0.4, p.x, beamY - 1.0, p.z, sx, sz));
  const lamp = new THREE.CircleGeometry(0.22, 16);
  const lampMat = new THREE.MeshStandardMaterial({ color: 0x2b2f32, emissive: 0x3a0b0b, roughness: 0.4 });
  const lamps = new THREE.InstancedMesh(lamp, lampMat, 10);
  const m = new THREE.Matrix4(), q = new THREE.Quaternion().setFromEuler(new THREE.Euler(0, p.heading + Math.PI, 0));
  let k = 0;
  for (let c = 0; c < 5; c++) {
    for (let r = 0; r < 2; r++) {
      const lat = (c - 2) * 0.8;
      m.compose(new THREE.Vector3(p.x + sx * lat - fx * 0.21, beamY - 0.7 - r * 0.6, p.z + sz * lat - fz * 0.21), q, new THREE.Vector3(1, 1, 1));
      lamps.setMatrixAt(k++, m);
    }
  }
  group.add(lamps);

  // グリッドの枠（22台分、8mずつ左右交互に下がる）
  const mark = mergeGeometries([
    new THREE.BoxGeometry(2.4, 0.02, 0.2),
    new THREE.BoxGeometry(0.2, 0.02, 1.2).translate(-1.1, 0, -0.6),
    new THREE.BoxGeometry(0.2, 0.02, 1.2).translate(1.1, 0, -0.6),
  ].map((g) => g.toNonIndexed()));
  const grid = new THREE.InstancedMesh(mark, MAT.paint, 22);
  for (let i = 0; i < 22; i++) {
    const g = path.at(-(6 + 8 * i));
    const gx = Math.sin(g.heading), gz = Math.cos(g.heading);
    const lat = (i % 2 === 0 ? 1 : -1) * W * 0.22;
    m.makeRotationY(g.heading).setPosition(g.x + gz * lat, g.y + 0.16, g.z - gx * lat);
    grid.setMatrixAt(i, m);
  }
  grid.receiveShadow = true;
  group.add(grid);
}

// ── ブレーキングの目安の看板（長い直線の先の、遅いコーナーの手前に 3・2・1） ──
function brakeBoards(data, path, group) {
  const { points, widths, bridge } = data.scene.track;
  const n = points.length;
  const sp = Array.from({ length: n }, (_, i) => path.at(i * (path.length / n)).speed);
  const mats = { 1: numberMaterial("1"), 2: numberMaterial("2"), 3: numberMaterial("3") };
  const white = MAT.paint;
  const panel = new THREE.BoxGeometry(1.2, 0.9, 0.06);
  const post = new THREE.BoxGeometry(0.1, 1.5, 0.1);
  const STEP = 25; // 100m（点は4mごと）
  const done = new Set();
  for (let c = 0; c < n; c++) {
    if (!(sp[(c - 1 + n) % n] > sp[c])) continue;   // 同じ速さが続く所は最初の点だけ
    // 前後160mで一番遅い所 = コーナー
    let isMin = true;
    for (let k = -40; k <= 40 && isMin; k++) if (k && sp[(c + k + n) % n] < sp[c]) isMin = false;
    if (!isMin) continue;
    // 手前へ戻って、速度が上がり続ける所まで = ブレーキを始める所
    let b = c;
    while (sp[(b - 1 + n) % n] >= sp[(b + n) % n] - 0.01 && c - b < 150) b--;
    if (sp[(b + n) % n] - sp[c] < 25 || done.has((b + n) % n)) continue;
    done.add((b + n) % n);
    // 曲がる向き → 外側に置く。heading が増える＝左右の軸の + 側へ曲がる（内側が +）
    const t1 = path.at((c - 10) * (path.length / n)), t2 = path.at((c + 10) * (path.length / n));
    const turn = Math.sin(t2.heading - t1.heading);
    const out = turn > 0 ? -1 : 1;
    for (const num of [1, 2, 3]) {
      const i = ((b - (num - 1) * STEP) % n + n) % n;
      if (bridge[i] > 0.5 || sp[i] < sp[(b + n) % n] - 6) continue; // 直線でない所には置かない
      const p = path.at(i * (path.length / n));
      const fx = Math.sin(p.heading), fz = Math.cos(p.heading);
      const lat = out * (widths[i] / 2 + 1.8);
      const x = p.x + fz * lat, z = p.z - fx * lat;
      const board = new THREE.Group();
      const face = new THREE.Mesh(panel, [white, white, white, white, mats[num], white]);
      face.position.y = 1.9;
      const leg = new THREE.Mesh(post, MAT.steel);
      leg.position.y = 0.75;
      board.add(face, leg);
      board.position.set(x, p.y - 0.1, z);
      board.rotation.y = p.heading + Math.PI; // 数字の面を、向かってくる車の方へ
      face.castShadow = leg.castShadow = true;
      group.add(board);
    }
  }
}

// ── 屋根つきスタンドの屋根（OSM で建物になっている観客席） ──
function standRoofs(data, struct, group) {
  const spec = getSeatSpec();
  const roofs = new Map();
  const roofed = new Set(struct?.roofedStands ?? []);
  for (const stand of data.stands) {
    if (!roofed.has(stand.id) && !roofed.has(stand.name)) continue;
    const parts = collector();
    for (const s of stand.sections) {
      const [ox, , oz] = s.origin, [ux, uz] = s.u, [vx, vz] = s.v;
      const P = (a, b, y) => [ox + ux * a + vx * b, y, oz + uz * a + vz * b];
      const depth = s.rows * spec.rowDepth;
      const backTop = Math.max(...s.rowTops[s.rows - 1]);
      const yBack = backTop + 5.0, yFront = backTop + 5.8;  // 前に向かって少し上がる片持ちの屋根
      const b0 = depth * 0.12, b1 = depth + 0.9;
      const a0 = -0.6, a1 = s.width + 0.6;
      parts.add("roof", slab([P(a0, b1, yBack), P(a1, b1, yBack), P(a1, b0, yFront), P(a0, b0, yFront)], 0.5));
      // 後ろの柱（8mごと）
      const cols = Math.max(2, Math.round(s.width / 8) + 1);
      for (let k = 0; k < cols; k++) {
        const a = (s.width * k) / (cols - 1);
        const [x, , z] = P(a, depth + 0.6, 0);
        parts.add("steel", box(0.5, yBack - s.base, 0.5, x, (yBack + s.base) / 2, z));
      }
    }
    const g = new THREE.Group();
    parts.build(g);
    group.add(g);
    roofs.set(stand.id, g);
  }
  return roofs;
}

export function createStructures(data, path) {
  const group = new THREE.Group();
  const ground = data.groundHeight;
  const struct = data.structures;
  const parts = collector();
  const replaced = new Set((data.models?.models ?? []).flatMap((m) => m.replaces ?? []).map(String));
  const proxies = new Map();

  if (struct) {
    buildings(struct, ground, parts, replaced, proxies);
    for (const g of proxies.values()) group.add(g);
    barriers(struct, ground, parts);
    towers(struct, ground, path, parts);
  }
  const fenceOff = fences(data, struct, ground, group, parts);
  startArea(data, path, fenceOff, parts, group);
  brakeBoards(data, path, group);
  parts.build(group);
  const roofs = standRoofs(data, struct, group);

  return {
    group,
    proxies,   // Blender のモデルに差し替える建物の、今の形（建物のID → 塊）
    // 上から席を選ぶあいだは、選んだスタンドの屋根を外して席が見えるようにする
    hideRoof(standId) { for (const [id, g] of roofs) g.visible = id !== standId; },
  };
}
