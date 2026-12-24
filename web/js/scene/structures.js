// サーキット特有の建物・設置物
//   OSM から（structures.json）… 建物（ピットビル・VIP・チームオフィスなど）、壁、タイヤバリア、リーダータワー
//   コースの線から作るもの     … ピットウォール（看板・チームのブース）、観客席の前の金網（キャッチフェンス）、
//                                 横断幕の橋とスタートの灯火、グリッドの枠、ピット出口の信号（位置は layout.js）、
//                                 ブレーキング目安の看板、屋根つきスタンドの屋根
// 色は模型らしく白と灰色だけ（金網・ガラス・タイヤだけ少し濃く）。
// ただし OSM の建物の屋根だけは、航空写真から取った色（structures.json の roofColor）で塗る
import * as THREE from "three";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";
import { getSeatSpec } from "../booking/seatGeometry.js";
import { START_LINE, START_GANTRY, GRID_SLOTS, PIT_BOOTHS, BANNER, WALL_BOARDS } from "./layout.js";
import { modelAreas } from "./areas.js";
import { pointGrid } from "./spatial.js";
import { detailOn } from "./detail.js";
import { PIT_TEAMS } from "./pitLayout.js";

const MAT = {
  roof: new THREE.MeshStandardMaterial({ color: 0xa9aeb3, roughness: 0.8, side: THREE.DoubleSide }),
  concrete: new THREE.MeshStandardMaterial({ color: 0xb4b8b4, roughness: 0.95, side: THREE.DoubleSide }),
  tyre: new THREE.MeshStandardMaterial({ color: 0x5f6467, roughness: 0.9, side: THREE.DoubleSide }),
  dark: new THREE.MeshStandardMaterial({ color: 0x4d5357, roughness: 0.6 }),
  glass: new THREE.MeshStandardMaterial({ color: 0x84919a, roughness: 0.2, metalness: 0.35 }),
  steel: new THREE.MeshStandardMaterial({ color: 0x9da3a6, roughness: 0.5, metalness: 0.4 }),
  paint: new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.8 }),
  yellow: new THREE.MeshStandardMaterial({ color: 0xf2c300, roughness: 0.8 }),
  // 屋根の色つきの建物：色は頂点ごと（屋根の面＝写真の色、壁＝building と同じ白）
  house: houseMaterial(),
  building: new THREE.MeshStandardMaterial({ color: 0xd8d2c4, roughness: 0.85 }),
  tinted: new THREE.MeshStandardMaterial({ color: 0xffffff, vertexColors: true, roughness: 0.85 }),
};

// 建物の壁：窓・階の境目・足元の汚れを、画像を使わずに壁の座標（uv）から描く。uv.x … 窓の番号、uv.y … 階（壁の下が 0）。
// 窓を付けない面（屋根・短い壁・低い小屋）は uv.x がマイナス。窓の並びは実物の写しではなく、大きさが分かるようにするための模様
function houseMaterial() {
  const m = new THREE.MeshStandardMaterial({ color: 0xffffff, vertexColors: true, roughness: 0.85 });
  m.defines = { ...m.defines, USE_UV: "" };
  m.onBeforeCompile = (shader) => {
    if (!detailOn()) return;       // 白い模型のとき・?detail=0 は、窓なし
    shader.fragmentShader = shader.fragmentShader
      .replace("#include <common>", "#include <common>\nfloat houseGlass = 0.0;")
      .replace("#include <color_fragment>", `#include <color_fragment>
      if ( vUv.x >= 0.0 ) {
        vec2 cell = fract( vUv ), w = max( fwidth( vUv ), vec2( 1e-4 ) );
        vec2 lo = smoothstep( vec2( 0.2, 0.34 ) - w, vec2( 0.2, 0.34 ) + w, cell );
        vec2 hi = smoothstep( vec2( 0.2, 0.2 ) - w, vec2( 0.2, 0.2 ) + w, 1.0 - cell );
        float far = 1.0 - smoothstep( 0.35, 0.9, max( w.x, w.y ) );      // 遠くて窓が潰れるときは、平均の明るさにする
        houseGlass = mix( 0.28, lo.x * lo.y * hi.x * hi.y, far );
        float bar = far * smoothstep( w.x, 0.0, abs( cell.x - 0.5 ) - 0.012 );
        float sill = far * ( 1.0 - smoothstep( 0.03, 0.03 + w.y, cell.y ) );
        float id = fract( sin( dot( floor( vUv ), vec2( 12.9898, 78.233 ) ) ) * 43758.5453 );
        diffuseColor.rgb *= ( 0.86 + 0.14 * smoothstep( 0.0, 0.5, vUv.y ) ) * ( 1.0 - 0.16 * sill );
        diffuseColor.rgb = mix( diffuseColor.rgb, vec3( 0.10, 0.13, 0.16 ) * ( 0.7 + 0.6 * id ), houseGlass * ( 1.0 - bar * 0.7 ) );
      }`)
      .replace("#include <roughnessmap_fragment>", "#include <roughnessmap_fragment>\nroughnessFactor = mix( roughnessFactor, 0.12, houseGlass );")
      .replace("#include <metalnessmap_fragment>", "#include <metalnessmap_fragment>\nmetalnessFactor = mix( metalnessFactor, 0.5, houseGlass );");
  };
  m.customProgramCacheKey = () => "house";
  return m;
}
const WALL_COLOR = new THREE.Color(0xd8d2c4);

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

// 鉄骨の格子（X の筋交い）。透かして、塔の4面に貼る
function latticeTexture() {
  const c = document.createElement("canvas");
  c.width = 64; c.height = 64;
  const g = c.getContext("2d");
  g.strokeStyle = "#16191b";
  g.lineWidth = 7;
  g.strokeRect(3.5, 3.5, 57, 57);
  g.lineWidth = 4;
  g.beginPath(); g.moveTo(4, 4); g.lineTo(60, 60); g.moveTo(60, 4); g.lineTo(4, 60); g.stroke();
  const t = new THREE.CanvasTexture(c);
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  t.repeat.set(1, 7);
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}
const LATTICE = new THREE.MeshStandardMaterial({ map: latticeTexture(), alphaTest: 0.5, side: THREE.DoubleSide, roughness: 0.6 });
const LAMP_OFF = new THREE.MeshStandardMaterial({ color: 0x2b2f32, emissive: 0x3a0b0b, roughness: 0.4 });
const LAMP_GREEN = new THREE.MeshStandardMaterial({ color: 0x1b3a20, emissive: 0x22ff55, emissiveIntensity: 1.2, roughness: 0.4 });

// 文字の板の絵（地の色・文字）を canvas に描く
function signCanvas(w, h, items) {
  const c = document.createElement("canvas");
  c.width = w; c.height = h;
  const g = c.getContext("2d");
  for (const it of items) {
    g.fillStyle = it.bg; g.fillRect(it.x, 0, it.w, h);
    g.fillStyle = it.fg;
    g.font = `900 ${Math.round(h * 0.62)}px "Arial Black", Arial, sans-serif`;
    g.textAlign = "center"; g.textBaseline = "middle";
    g.fillText(it.text, it.x + it.w / 2, h * 0.54, it.w * 0.86);
  }
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  t.anisotropy = 8;
  return t;
}

// 橋の横断幕（緑の地に名前、右の 1/4 は青）。aspect = 横 ÷ 縦（m）
function bannerMaterial(aspect) {
  const h = 128, w = Math.min(4096, Math.round(h * aspect));
  const split = Math.round(w * 0.74);
  const t = signCanvas(w, h, [{ ...BANNER.main, x: 0, w: split }, { ...BANNER.side, x: split, w: w - split }]);
  return new THREE.MeshStandardMaterial({ map: t, roughness: 0.7 });
}

// ピットウォールの看板（緑・青を交互に。2枚で 12.8m、くり返して貼る）
const BOARD_LEN = 6.4;
function wallBoardMaterial() {
  const t = signCanvas(1024, 64, WALL_BOARDS.map((b, k) => ({ ...b, x: k * 512, w: 512 })));
  t.wrapS = THREE.RepeatWrapping;
  return new THREE.MeshStandardMaterial({ map: t, roughness: 0.75, side: THREE.DoubleSide });
}

// 塔の時計（架空。ブランド名なし）
function clockMaterial() {
  const c = document.createElement("canvas");
  c.width = 256; c.height = 152;
  const g = c.getContext("2d");
  g.fillStyle = "#0d1418"; g.fillRect(0, 0, 256, 152);
  g.fillStyle = "#ffffff";
  g.textAlign = "center"; g.textBaseline = "middle";
  g.font = "bold 84px Arial, sans-serif";
  g.fillText("14:10", 128, 66);
  g.font = "bold 22px Arial, sans-serif";
  g.fillStyle = "#9fb3bd";
  g.fillText("LOCAL TIME", 128, 128);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  return new THREE.MeshStandardMaterial({ map: t, roughness: 0.5, emissive: 0xffffff, emissiveMap: t, emissiveIntensity: 0.35 });
}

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

// 窓のある建物：壁ごとに窓の数と階の数を決めて、uv に入れる（houseMaterial が窓を描く）
const FLOOR = 3.1, BAY = 2.7, SINK = 1;    // 階の高さ・窓の間隔(m)、壁を地面に埋める深さ(m)
const FLAT_ROOF = new THREE.Color(0xc4c3bb);
function house(ring, ground0, top, roof) {
  const pos = [], uv = [], col = [];
  const tops = [], area = THREE.ShapeUtils.area(ring.map(([x, z]) => new THREE.Vector2(x, z)));
  const loop = area > 0 ? [...ring].reverse() : ring;      // 壁が外を向く順にそろえる
  const floors = Math.round((top - ground0) / FLOOR);
  const put = (v, u, w, c) => { pos.push(...v); uv.push(u, w); col.push(c.r, c.g, c.b); };
  loop.forEach((a, i) => {
    const b = loop[(i + 1) % loop.length], L = Math.hypot(b[0] - a[0], b[1] - a[1]);
    const n = Math.floor(L / BAY), show = floors >= 1 && n >= 2 && top - ground0 >= 3.5;
    const y0 = ground0 - SINK, v0 = (-SINK / (top - ground0)) * floors;
    const corner = (p, u, up) => put([p[0], up ? top : y0, p[1]], show ? u * n : -1, up ? floors - 1e-3 : v0, WALL_COLOR);
    corner(a, 0, false); corner(b, 1, false); corner(b, 1, true);
    corner(a, 0, false); corner(b, 1, true); corner(a, 0, true);
  });
  const flat = loop.map(([x, z]) => new THREE.Vector2(x, z));
  for (const t of THREE.ShapeUtils.triangulateShape(flat, [])) tops.push(t);
  for (const [i, j, k] of tops) {
    const [p, q, r] = [loop[i], loop[j], loop[k]];
    const up = (q[1] - p[1]) * (r[0] - p[0]) - (q[0] - p[0]) * (r[1] - p[1]) > 0;
    for (const v of up ? [p, q, r] : [p, r, q]) put([v[0], top, v[1]], -1, 0, roof);
  }
  const g = triangles(pos, uv);
  g.setAttribute("color", new THREE.Float32BufferAttribute(col, 3));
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
    parts.add("house", house(ring, minG, top, roofColor ?? FLAT_ROOF));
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
// models.json の replacesFence の内側にある物は、そのモデルの金網と同じ塊に入れる（モデルが壁も持つとき、一緒に隠れる）。
// 戻り値：範囲のID → [{ key, geo }]
function barriers(struct, ground, parts, areaOf) {
  const inArea = new Map();
  const put = (key, ring, geo) => {
    const cx = ring.reduce((a, p) => a + p[0], 0) / ring.length, cz = ring.reduce((a, p) => a + p[1], 0) / ring.length;
    const id = areaOf(cx, cz);
    if (id) (inArea.get(id) ?? inArea.set(id, []).get(id)).push({ key, geo });
    else parts.add(key, geo);
  };
  for (const w of struct.walls) {
    const ring = w.closed ? w.points : thicken(w.points, 0.3);
    try { put("concrete", ring, drape(ring, 1.1, ground)); } catch { /* 壊れた形は飛ばす */ }
  }
  for (const w of struct.tyres) {
    const ring = w.closed ? w.points : thicken(w.points, 1.2);
    try { put("tyre", ring, drape(ring, 1.0, ground)); } catch { /* 壊れた形は飛ばす */ }
  }
  return inArea;
}

// ── リーダータワー（順位を表示する塔。ピット出口の「モニター」） ──
// 黒い格子の脚の上に、縦長の順位表（両面）と、上の箱（架空のロゴ）。
// ピットウォールの近くにあれば、ピットウォールの上に立てる
const TOWER_CODES = ["KAI", "ROS", "VAN", "MIR", "TAK", "LEV", "ORI", "SAN", "BEL", "DUR",
  "HAN", "JOR", "NAK", "PEL", "QUI", "RIV", "SOL", "TOM", "UMA", "YEN"];   // 架空の3文字

function canvasMaterial(w, h, draw, glow = 0.6) {
  const c = document.createElement("canvas");
  c.width = w; c.height = h;
  draw(c.getContext("2d"), w, h);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  t.anisotropy = 8;
  return new THREE.MeshStandardMaterial({ map: t, emissive: 0xffffff, emissiveMap: t, emissiveIntensity: glow, roughness: 0.5 });
}

function towerMaterials() {
  const board = canvasMaterial(128, 600, (g, w, h) => {
    g.fillStyle = "#07090a"; g.fillRect(0, 0, w, h);
    g.font = "bold 20px monospace"; g.textBaseline = "middle";
    g.fillStyle = "#ffb000"; g.textAlign = "center";
    g.fillText("LAP 31/53", w / 2, 18);
    const row = (h - 40) / TOWER_CODES.length;
    g.font = "bold 22px monospace";
    TOWER_CODES.forEach((code, k) => {
      const y = 40 + row * (k + 0.5);
      g.fillStyle = "#f4f4f0"; g.textAlign = "right"; g.fillText(String(k + 1), 40, y);
      g.fillStyle = "#ffb000"; g.textAlign = "left"; g.fillText(code, 54, y);
    });
  });
  const head = canvasMaterial(256, 256, (g, w, h) => {
    g.fillStyle = "#07090a"; g.fillRect(0, 0, w, h);
    g.fillStyle = "#d81f2a";
    g.beginPath(); g.roundRect(48, 30, 160, 130, 18); g.fill();
    g.fillStyle = "#ffffff"; g.textAlign = "center"; g.textBaseline = "middle";
    g.font = "900 92px Arial, sans-serif"; g.fillText("GV", 128, 98);
    g.font = "bold 34px Arial, sans-serif"; g.fillText("GRIDVIEW", 128, 210);
  }, 0.45);
  return { board, head };
}

function towers(struct, ground, path, parts, group, fence) {
  if (!struct.towers.length) return;
  const mats = towerMaterials();
  const n = path.points.length;
  for (const t of struct.towers) {
    const i = path.nearest(t.x, t.z).index;
    const p = path.points[i], q = path.points[(i + 1) % n];
    const h = Math.atan2(q[0] - p[0], q[2] - p[2]);
    const fx = Math.sin(h), fz = Math.cos(h), sx = fz, sz = -fx;
    let lat = (t.x - p[0]) * sx + (t.z - p[2]) * sz;
    // 近くのピットウォールの上に寄せる
    for (let k = -3; k <= 3; k++) {
      const j = (i + k + n) % n;
      const s = Math.sign(lat) || 1;
      if (fence.pit[s][j] && !Number.isNaN(fence.off[s][j]) && Math.abs(Math.abs(lat) - fence.off[s][j]) < 6) { lat = s * fence.off[s][j]; break; }
    }
    const along = (t.x - p[0]) * fx + (t.z - p[2]) * fz;
    const x = p[0] + sx * lat + fx * along, z = p[2] + sz * lat + fz * along;
    const g = ground(x, z);
    const H = t.height, LEGS = 7.0, HEAD = 3.0;
    // 脚：格子の柱2本（コースに沿って並ぶ）と横の梁
    for (const a of [-0.95, 0.95]) {
      const leg = new THREE.Mesh(new THREE.BoxGeometry(0.7, LEGS + 0.3, 0.7), [LATTICE, LATTICE, MAT.dark, MAT.dark, LATTICE, LATTICE]);
      leg.position.set(x + fx * a, g + (LEGS - 0.3) / 2, z + fz * a);
      leg.rotation.y = h;
      leg.castShadow = true;
      group.add(leg);
    }
    for (const y of [2.4, 4.8]) parts.add("dark", box(2.6, 0.18, 0.18, x, g + y, z, fx, fz));
    // 順位表（両面）と上の箱
    const rot = Math.atan2(-fz, fx);   // 箱の x をコースに沿う向きに
    const body = new THREE.Mesh(new THREE.BoxGeometry(2.6, H - LEGS - HEAD, 0.9), [MAT.dark, MAT.dark, MAT.dark, MAT.dark, mats.board, mats.board]);
    body.position.set(x, g + (LEGS + H - HEAD) / 2, z);
    body.rotation.y = rot;
    const top = new THREE.Mesh(new THREE.BoxGeometry(3.0, HEAD, 1.2), [MAT.dark, MAT.dark, MAT.dark, MAT.dark, mats.head, mats.head]);
    top.position.set(x, g + H - HEAD / 2, z);
    top.rotation.y = rot;
    body.castShadow = top.castShadow = true;
    group.add(body, top);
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
  const pitHalf = (data.scene.pit?.width ?? 0) / 2;                                    // 一番広い所（道にかかるかの目安）
  const pitHalfAt = (k) => (data.scene.pit?.widths?.[k] ?? data.scene.pit?.width ?? 0) / 2;   // 点ごと（出口は狭い）
  // 近くの点だけを調べるための格子
  const trackGrid = pointGrid(pts, 16), pitGrid = pointGrid(pitPts, 16);
  const maxHalf = Math.max(...W) / 2;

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
    // 金網の位置は中心線から 100m 足らずまでなので、それより先の縁は見なくてよい
    trackGrid.near(px, pz, 130, (j) => {
      const di = Math.abs(i - j);
      if (Math.min(di, n - di) < 30) return;
      const rx = pts[j][0] - px, rz = pts[j][2] - pz;
      if (Math.abs(rx * fx + rz * fz) > 6) return;
      const lat = rx * sx + rz * sz;
      if (lat > 0 && lat - W[j] / 2 < best) best = lat - W[j] / 2;
    });
    return best;
  }

  const off = { 1: new Float32Array(n).fill(NaN), [-1]: new Float32Array(n).fill(NaN) };
  const pit = { 1: new Uint8Array(n), [-1]: new Uint8Array(n) };   // その点の金網がピットウォールか
  for (let i = 0; i < n; i++) {
    if (bridge[i] > 0.5) continue;
    const [px, , pz] = pts[i];
    const [fx, fz] = fwd[i], [sx, sz] = side[i];
    const half = W[i] / 2;

    let pitLat = Infinity, pitAt = -1;
    pitGrid.near(px, pz, 41, (k) => {   // 前後4m・横40m より遠い点は関係ない
      const p = pitPts[k];
      const rx = p[0] - px, rz = p[2] - pz;
      if (Math.abs(rx * fx + rz * fz) > 4) return;
      const lat = rx * sx + rz * sz;
      if (Math.abs(lat) < Math.abs(pitLat) || (Math.abs(lat) === Math.abs(pitLat) && k < pitAt)) { pitLat = lat; pitAt = k; }
    });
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
        pit[s][i] = 1;
        // ピットウォールはコースとピットレーンのすき間（1.2〜4.5m）に。出口のレーンのように芝生を広くはさむ所には無い
        const gap = Math.abs(pitLat) - half - pitHalfAt(pitAt);
        if (gap >= 1.2 && gap < 4.5) o = half + gap / 2;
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
    trackGrid.some(x, z, maxHalf + 0.3, (j) => (pts[j][0] - x) ** 2 + (pts[j][2] - z) ** 2 < (W[j] / 2 + 0.3) ** 2) ||
    pitGrid.some(x, z, pitHalf + 0.3, (k) => (pitPts[k][0] - x) ** 2 + (pitPts[k][2] - z) ** 2 < (pitHalf + 0.3) ** 2);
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
  return { off, side, pit };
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

const BOARDS = wallBoardMaterial();
const FENCE_TOP = 4.0;   // 金網の上端（地面から）
const WALL_TOP = 1.05;   // 下の壁の高さ

// models.json の replacesFence（多角形）の内側の金網は、別の塊（proxies の "fence-<モデルID>"）にして、
// モデルが金網を持つときに隠せるようにする
const fenceAreas = (data) => modelAreas(data, "replacesFence", "fence");

function fences(data, struct, ground, group, parts, proxies, areaWalls = new Map()) {
  const pts = data.scene.track.points;
  const n = pts.length;
  const fence = fenceOffsets(data, struct);
  const { off, side, pit } = fence;
  const target = () => ({ wallPos: [], railPos: [], meshPos: [], meshUv: [], posts: [], boardPos: [], boardUv: [], extra: [] });
  const targets = new Map([[null, target()]]);
  const areaOf = fenceAreas(data);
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
      run.push({ x, z, y: ground(x, z), sx: side[i][0] * s, sz: side[i][1] * s, pit: pit[s][i] === 1 });
    }
    flush();
  }

  function fenceRun(run) {
    let len = 0, boardLen = 0;
    for (let k = 0; k < run.length - 1; k++) {
      const a = run[k], b = run[k + 1];
      // 区間の真ん中がどのモデルの範囲か（範囲の外なら null）
      const id = areaOf((a.x + b.x) / 2, (a.z + b.z) / 2);
      const T = targets.get(id) ?? targets.set(id, target()).get(id);
      // 下のコンクリートの壁（厚さ30cm）
      const t = 0.15;
      const ai = [a.x - a.sx * t, a.z - a.sz * t], ao = [a.x + a.sx * t, a.z + a.sz * t];
      const bi = [b.x - b.sx * t, b.z - b.sz * t], bo = [b.x + b.sx * t, b.z + b.sz * t];
      const ya = a.y + WALL_TOP, yb = b.y + WALL_TOP;
      quad(T.wallPos, [ai[0], a.y - 0.5, ai[1]], [bi[0], b.y - 0.5, bi[1]], [bi[0], yb, bi[1]], [ai[0], ya, ai[1]]);
      quad(T.wallPos, [ao[0], ya, ao[1]], [bo[0], yb, bo[1]], [bo[0], b.y - 0.5, bo[1]], [ao[0], a.y - 0.5, ao[1]]);
      quad(T.wallPos, [ai[0], ya, ai[1]], [bi[0], yb, bi[1]], [bo[0], yb, bo[1]], [ao[0], ya, ao[1]]);
      // ピットウォールのコース側の面の看板
      if (a.pit && b.pit) {
        const e = t + 0.012;
        const d0 = Math.hypot(b.x - a.x, b.z - a.z);
        // 進む向きの右側の壁は、コースから見ると左右が逆になるので、絵を反対向きに貼る（文字が裏返らないように）
        const dir = a.sx * (b.z - a.z) - a.sz * (b.x - a.x) > 0 ? 1 : -1;
        const u0 = (dir * boardLen) / (2 * BOARD_LEN), u1 = (dir * (boardLen + d0)) / (2 * BOARD_LEN);
        quad(T.boardPos, [a.x - a.sx * e, a.y + 0.12, a.z - a.sz * e], [b.x - b.sx * e, b.y + 0.12, b.z - b.sz * e],
          [b.x - b.sx * e, yb - 0.1, b.z - b.sz * e], [a.x - a.sx * e, ya - 0.1, a.z - a.sz * e]);
        T.boardUv.push(u0, 0, u1, 0, u1, 1, u0, 0, u1, 1, u0, 1);
        boardLen += d0;
      }
      // 金網（網目 0.5m ごとに1枚の絵）
      const d = Math.hypot(b.x - a.x, b.z - a.z);
      const u0 = len / 0.5, u1 = (len + d) / 0.5, v = (FENCE_TOP - WALL_TOP) / 0.5;
      quad(T.meshPos, [a.x, ya, a.z], [b.x, yb, b.z], [b.x, b.y + FENCE_TOP, b.z], [a.x, a.y + FENCE_TOP, a.z]);
      T.meshUv.push(u0, 0, u1, 0, u1, v, u0, 0, u1, v, u0, v);
      len += d;
      // 上の手すり
      quad(T.railPos, [a.x, a.y + FENCE_TOP - 0.06, a.z], [b.x, b.y + FENCE_TOP - 0.06, b.z], [b.x, b.y + FENCE_TOP + 0.06, b.z], [a.x, a.y + FENCE_TOP + 0.06, a.z]);
    }
    // 支柱（点ごと）
    for (const p of run) {
      const id = areaOf(p.x, p.z);
      (targets.get(id) ?? targets.set(id, target()).get(id)).posts.push(p);
    }
  }

  // 範囲の内側の OSM の壁（barriers が分けておいた物）
  for (const [id, list] of areaWalls) (targets.get(id) ?? targets.set(id, target()).get(id)).extra.push(...list);

  for (const [id, T] of targets) {
    // 範囲の外はほかの設置物とまとめて描く。範囲の内側は別の塊にする
    const into = id ? new THREE.Group() : group;
    const own = id ? collector() : parts;
    for (const e of T.extra) own.add(e.key, e.geo);
    if (T.wallPos.length) own.add("concrete", triangles(T.wallPos));
    if (T.railPos.length) own.add("steel", triangles(T.railPos));
    if (id) own.build(into);
    if (T.meshPos.length) {
      const mesh = new THREE.Mesh(triangles(T.meshPos, T.meshUv), FENCE_MESH);
      mesh.userData.noAO = true;  // 透ける網は、陰（AO）の計算では無いものとして扱う
      mesh.renderOrder = 1;
      into.add(mesh);
    }
    if (T.boardPos.length) {
      const boards = new THREE.Mesh(triangles(T.boardPos, T.boardUv), BOARDS);
      boards.receiveShadow = true;
      into.add(boards);
    }
    if (T.posts.length) {
      const post = new THREE.InstancedMesh(new THREE.BoxGeometry(0.09, FENCE_TOP - WALL_TOP, 0.09), MAT.steel, T.posts.length);
      const m = new THREE.Matrix4();
      T.posts.forEach((p, k) => post.setMatrixAt(k, m.makeTranslation(p.x, p.y + (FENCE_TOP + WALL_TOP) / 2, p.z)));
      post.castShadow = true;
      into.add(post);
    }
    if (id) {
      into.name = id;
      proxies.set(id, into);
      group.add(into);
    }
  }
  return fence;
}

// ── コース上の設置物（layout.js の位置）：グリッドの枠、横断幕の橋とスタートの灯火、ピット出口の信号 ──
function startArea(data, path, fence, ground, parts, group) {
  const { points, widths } = data.scene.track;
  const n = points.length;
  const { off, pit } = fence;
  const m = new THREE.Matrix4();
  const station = (d) => {
    const p = path.at(d);
    const i = path.nearest(p.x, p.z).index;
    const fx = Math.sin(p.heading), fz = Math.cos(p.heading);
    return { p, i, fx, fz, sx: fz, sz: -fx, half: widths[i] / 2 };   // 左右の向きは track.js と同じ（+ が進む向きの左）
  };
  // ピットレーンのある側（+1 / -1）。その点で決まらなければ前後を探す
  const pitSideAt = (i) => {
    for (let k = 0; k < 12; k++) for (const j of [i + k, i - k]) {
      const q = ((j % n) + n) % n;
      for (const s of [1, -1]) if (pit[s][q] && !Number.isNaN(off[s][q])) return s;
    }
    return -1;
  };

  // グリッドの枠（白い「コ」の字＋黄色の線）。スタートラインの 6m 手前から 8m おきに左右交互
  const white = mergeGeometries([
    new THREE.BoxGeometry(2.4, 0.02, 0.2),
    new THREE.BoxGeometry(0.2, 0.02, 1.4).translate(-1.1, 0, -0.7),
    new THREE.BoxGeometry(0.2, 0.02, 1.4).translate(1.1, 0, -0.7),
  ].map((g) => g.toNonIndexed()));
  const yellow = new THREE.BoxGeometry(2.0, 0.02, 0.12).translate(0, 0, -0.45);
  const gridW = new THREE.InstancedMesh(white, MAT.paint, GRID_SLOTS);
  const gridY = new THREE.InstancedMesh(yellow, MAT.yellow, GRID_SLOTS);
  for (let k = 0; k < GRID_SLOTS; k++) {
    const g = path.at(START_LINE - (6 + 8 * k));
    const gx = Math.sin(g.heading), gz = Math.cos(g.heading);
    const W = widths[path.nearest(g.x, g.z).index];
    const lat = (k % 2 === 0 ? 1 : -1) * W * 0.22;
    m.makeRotationY(g.heading).setPosition(g.x + gz * lat, g.y + 0.16, g.z - gx * lat);
    gridW.setMatrixAt(k, m);
    gridY.setMatrixAt(k, m);
  }
  gridW.receiveShadow = gridY.receiveShadow = true;
  group.add(gridW, gridY);

  // 横断幕の橋：ピット側は黒い格子の塔（ピットウォールの上）、スタンド側は鉄の柱。梁の両面に横断幕
  const b = station(START_GANTRY);
  const ps = pitSideAt(b.i);
  const latPit = ps * (Number.isNaN(off[ps][b.i]) ? b.half + 1.5 : off[ps][b.i]);
  const offStand = off[-ps][b.i];
  const latStand = -ps * (Number.isNaN(offStand) ? b.half + 3 : offStand + 0.8);   // 金網のすぐ後ろ
  const y0 = b.p.y;
  const at = (lat, along = 0) => [b.p.x + b.sx * lat + b.fx * along, b.p.z + b.sz * lat + b.fz * along];
  const BEAM = [7.0, 9.6], TOWER = 11.8;
  {
    const [x, z] = at(latPit + ps * 0.3);
    const g = ground(x, z);
    const tower = new THREE.Mesh(new THREE.BoxGeometry(1.6, TOWER + y0 - g, 1.6), [LATTICE, LATTICE, MAT.dark, MAT.dark, LATTICE, LATTICE]);
    tower.position.set(x, (TOWER + y0 + g) / 2, z);
    tower.rotation.y = b.p.heading;
    tower.castShadow = true;
    group.add(tower);
    // 時計（架空。ブランド名なし）：グリッドの方を向く
    const clock = new THREE.Mesh(new THREE.PlaneGeometry(2.2, 1.3), clockMaterial());
    clock.position.set(x - b.fx * 0.88, y0 + TOWER - 0.9, z - b.fz * 0.88);
    clock.rotation.y = b.p.heading + Math.PI;
    group.add(clock);
    parts.add("dark", box(2.4, 1.5, 0.12, x - b.fx * 0.86 + b.fx * 0.07, y0 + TOWER - 0.9, z - b.fz * 0.86 + b.fz * 0.07, b.sx, b.sz));
  }
  {
    const [x, z] = at(latStand);
    const g = ground(x, z);
    parts.add("steel", box(0.7, y0 + BEAM[1] - g, 0.7, x, (y0 + BEAM[1] + g) / 2, z));
    parts.add("concrete", box(1.4, 0.6, 1.4, x, g + 0.2, z));
  }
  {
    const len = Math.abs(latPit - latStand) + 0.6;
    const [x, z] = at((latPit + latStand) / 2);
    const banner = bannerMaterial(len / (BEAM[1] - BEAM[0]));
    const geo = new THREE.BoxGeometry(len, BEAM[1] - BEAM[0], 0.9);
    // BoxGeometry の面の順：+x, -x, +y, -y, +z（進む向きの前）, -z（グリッドの方）
    const beam = new THREE.Mesh(geo, [MAT.dark, MAT.dark, MAT.steel, MAT.dark, banner, banner]);
    beam.position.set(x, y0 + (BEAM[0] + BEAM[1]) / 2, z);
    // 箱の x を左右の向きに（グリッドから見て、横断幕の右の端が青）
    beam.rotation.y = Math.atan2(-b.sz, b.sx);
    beam.castShadow = true;
    group.add(beam);
  }
  // スタートの灯火：梁の下、中央より少し左。5列×2段（消灯）。グリッドの方を向く
  {
    const latL = 1.5, yL = y0 + BEAM[0] - 1.1;
    const [x, z] = at(latL);
    parts.add("dark", box(4.6, 1.6, 0.45, x, yL, z, b.sx, b.sz));
    parts.add("steel", box(0.2, 0.5, 0.2, x + b.sx * 1.5, y0 + BEAM[0] - 0.15, z + b.sz * 1.5));
    parts.add("steel", box(0.2, 0.5, 0.2, x - b.sx * 1.5, y0 + BEAM[0] - 0.15, z - b.sz * 1.5));
    const lamps = new THREE.InstancedMesh(new THREE.CircleGeometry(0.22, 16), LAMP_OFF, 10);
    const q = new THREE.Quaternion().setFromEuler(new THREE.Euler(0, b.p.heading + Math.PI, 0));
    let k = 0;
    for (let c = 0; c < 5; c++) {
      for (let r = 0; r < 2; r++) {
        const lat = latL + (c - 2) * 0.85;
        const [lx, lz] = at(lat, -0.24);
        m.compose(new THREE.Vector3(lx, yL + 0.35 - r * 0.7, lz), q, new THREE.Vector3(1, 1, 1));
        lamps.setMatrixAt(k++, m);
      }
    }
    group.add(lamps);
  }

  // ピット出口の信号：ピットウォールが終わる所のピットレーン側。緑が点いている
  {
    let last = -1;
    for (let k = 0; k < 40; k++) {
      const j = (b.i + k) % n;
      if (pit[ps][j] && !Number.isNaN(off[ps][j])) last = j;
    }
    if (last >= 0) {
      const p = points[last];
      const a = points[(last - 1 + n) % n];
      const h = Math.atan2(p[0] - a[0], p[2] - a[2]);
      const fx = Math.sin(h), fz = Math.cos(h);
      const lat = ps * (off[ps][last] + 0.6);
      const x = p[0] + fz * lat - fx * 3, z = p[2] - fx * lat - fz * 3;
      const g = ground(x, z);
      parts.add("steel", box(0.14, 3.0, 0.14, x, g + 1.5, z));
      parts.add("dark", box(0.5, 1.1, 0.35, x, g + 3.2, z, -fz, fx));
      const lamp = new THREE.CircleGeometry(0.15, 16);
      for (const [dy, mat] of [[0.25, LAMP_OFF], [-0.22, LAMP_GREEN]]) {
        const mesh = new THREE.Mesh(lamp, mat);
        mesh.position.set(x - fx * 0.18, g + 3.2 + dy, z - fz * 0.18);
        mesh.rotation.y = h + Math.PI;
        group.add(mesh);
      }
    }
  }
}

// ピットウォールのチームのブース（ピットレーン側）：台、モニター、ひさし
function pitBooths(data, path, fence, ground, parts) {
  const { from, to, count } = PIT_BOOTHS;
  const { off, pit } = fence;
  for (let k = 0; k < count; k++) {
    const d = from + ((to - from) * k) / Math.max(1, count - 1);
    const p = path.at(d);
    const i = path.nearest(p.x, p.z).index;
    const s = [1, -1].find((v) => pit[v][i] && !Number.isNaN(off[v][i]));
    if (!s) continue;
    const fx = Math.sin(p.heading), fz = Math.cos(p.heading);
    const sx = fz * s, sz = -fx * s;   // コースからピットレーンへの向き
    const lat = off[s][i] + 0.15;      // 壁のピットレーン側の面
    const P = (l, along = 0) => [p.x + sx * (lat + l) + fx * along, p.z + sz * (lat + l) + fz * along];
    const [cx, cz] = P(0.6);
    const g = ground(cx, cz);
    const L = 4.2;
    const team = new THREE.Color(PIT_TEAMS[k % PIT_TEAMS.length][1]);
    const colored = (geo) => parts.add("tinted", tint(geo, team, team));
    parts.add("dark", box(L, 1.0, 1.2, cx, g + 0.5, cz, fx, fz));                          // 台
    const [bx, bz] = P(1.215);
    colored(box(L - 0.1, 0.55, 0.03, bx, g + 0.62, bz, fx, fz));                            // 台の横の、チームの色の板
    for (const al of [-1.35, -0.45, 0.45, 1.35]) {                                          // 画面と椅子
      const [ux, uz] = P(0.2, al), [wx, wz] = P(0.95, al);
      parts.add("glass", box(0.78, 0.46, 0.02, ux, g + 1.46, uz, fx, fz));
      parts.add("dark", box(0.42, 0.08, 0.4, wx, g + 1.28, wz, fx, fz));
      parts.add("dark", box(0.42, 0.5, 0.06, ...(([a, b]) => [a, g + 1.55, b])(P(1.13, al)), fx, fz));
    }
    for (const al of [-L / 2, L / 2]) {                                                     // 両わきの板
      const [qx, qz] = P(0.62, al);
      colored(box(0.06, 1.75, 1.15, qx, g + 1.9, qz, fx, fz));
    }
    parts.add("building", box(L, 0.08, 1.3, cx, g + 1.04, cz, fx, fz));                     // 机の天板
    const [mx, mz] = P(0.15);
    parts.add("dark", box(L - 0.6, 0.55, 0.08, mx, g + 1.45, mz, fx, fz));                  // モニター
    const [rx, rz] = P(0.72);
    colored(box(L + 0.3, 0.2, 1.5, rx, g + 2.78, rz, fx, fz));                              // 屋根
    parts.add("dark", box(L + 0.1, 0.06, 1.3, rx, g + 2.92, rz, fx, fz));
    for (const al of [-L / 2 + 0.1, L / 2 - 0.1]) {
      const [qx, qz] = P(1.1, al);
      parts.add("steel", box(0.08, 1.7, 0.08, qx, g + 1.9, qz));
    }
  }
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

  let areaWalls;
  if (struct) {
    buildings(struct, ground, parts, replaced, proxies);
    for (const g of proxies.values()) group.add(g);
    areaWalls = barriers(struct, ground, parts, fenceAreas(data));
  }
  const fence = fences(data, struct, ground, group, parts, proxies, areaWalls);
  if (struct) towers(struct, ground, path, parts, group, fence);
  startArea(data, path, fence, ground, parts, group);
  pitBooths(data, path, fence, ground, parts);
  brakeBoards(data, path, group);
  parts.build(group);
  const roofs = standRoofs(data, struct, group);

  return {
    group,
    proxies,   // Blender のモデルに差し替える建物の、今の形（建物のID → 塊）
    fence,     // 自動の金網の位置（点ごとの、中心線からの距離）。走行モードの壁に使う
    roofs,     // 屋根つきスタンドの屋根（スタンドのID → 塊）。モデルが屋根を持つときは userData.replaced で隠す
    // 上から席を選ぶあいだは、選んだスタンドの屋根を外して席が見えるようにする
    hideRoof(standId) { for (const [id, g] of roofs) g.visible = id !== standId && !g.userData.replaced; },
  };
}
