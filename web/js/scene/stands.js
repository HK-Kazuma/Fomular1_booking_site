// スタンド：エリアごとに、列ごとの段（長さ・高さは実際の形と地面に合わせてある）を積んだ塊を作る
import * as THREE from "three";
import { addDetail } from "./detail.js";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";
import { getSeatSpec } from "../booking/seatGeometry.js";
import { seatColor, floorColor, isBench, hasRearWall, parapetHeight, hasSideWalls } from "./standStyle.js";

const COLORS = {
  normal: new THREE.Color(0xd5d8d5),
  dim: new THREE.Color(0xc9ccca),
  hover: new THREE.Color(0xc9b1f0),
  active: new THREE.Color(0xa47ae3),
};

// 1m の箱（三角形ごとに頂点を分けた形）。段や壁はこれを伸ばして置く
const UNIT_BOX = new THREE.BoxGeometry(1, 1, 1).toNonIndexed();

function sectionGeometry(section, rearWall = true, parapet = 0.6, sideWalls = true) {
  const spec = getSeatSpec();
  const [ox, , oz] = section.origin;
  const [ux, uz] = section.u;
  const [vx, vz] = section.v;
  const rot = new THREE.Matrix4().makeRotationY(Math.atan2(-uz, ux)); // ローカルx軸を u に合わせる
  const bottom = section.base;                                         // 一番低い地面より少し下まで埋める
  // 柱で持ち上げた2階席（B2。pipeline/seats.py の UPPER_TIER）は、段を地面まで埋めずに床の厚さ（deckDepth）で止める。
  // 下は1階席の後ろから続く通路（柱・階段は models の b-stand.glb）
  const deck = section.deckDepth;
  const under = (top) => (deck ? top - deck : bottom);
  // 箱は1つずつ形を作って合わせると遅いので、頂点を直接ならべる（向きはどの箱も同じ）
  const pos = [], nor = [], uv = [];
  const P = UNIT_BOX.attributes.position, N = UNIT_BOX.attributes.normal, UV = UNIT_BOX.attributes.uv;
  const nm = new THREE.Matrix3().getNormalMatrix(rot);
  const normals = [];
  for (let i = 0; i < N.count; i++) normals.push(new THREE.Vector3().fromBufferAttribute(N, i).applyMatrix3(nm).normalize());
  const m = rot.clone(), v = new THREE.Vector3();
  // a: u方向の中心(m) / b: v方向の中心(m) / y: 高さの中心
  const place = (w, h, d, a, b, y) => {
    m.setPosition(ox + ux * a + vx * b, y, oz + uz * a + vz * b);
    for (let i = 0; i < P.count; i++) {
      v.set(P.getX(i) * w, P.getY(i) * h, P.getZ(i) * d).applyMatrix4(m);
      pos.push(v.x, v.y, v.z);
      nor.push(normals[i].x, normals[i].y, normals[i].z);
      uv.push(UV.getX(i), UV.getY(i));
    }
  };

  // 列ごとの範囲（席が0の列は前の列の範囲を使う）
  let lastA = 0, lastB = section.width;
  const ranges = section.rowSeats.map((n, r) => {
    if (n > 0) { lastA = section.rowStart[r] - 0.2; lastB = section.rowStart[r] + n * spec.seatPitch + 0.2; }
    return [lastA, lastB];
  });

  // 席の横の階段（pipeline/seats.py の AISLE。列の左右の端に空けた幅）：1列ごとに段を作る。
  // 列の上がりが大きい所は、列の前半に半分の高さの段をはさむ（1列2段）
  const [w0, w1] = section.aisles ?? [0, 0];
  const stairs = (s0, s1, r, top, prev) => {
    const half = spec.rowDepth / 2, b0 = r * spec.rowDepth, w = s1 - s0, a = (s0 + s1) / 2;
    if (top - prev > 0.25) {
      const mid = (prev + top) / 2;
      place(w, mid - under(mid), half, a, b0 + half / 2, (mid + under(mid)) / 2);
      place(w, top - under(top), half, a, b0 + half * 1.5, (top + under(top)) / 2);
    } else {
      place(w, top - under(top), spec.rowDepth, a, b0 + half, (top + under(top)) / 2);
    }
  };

  const blockW = spec.blockSeats * spec.seatPitch;
  for (let r = 0; r < section.rows; r++) {
    const [a0, a1] = ranges[r];
    const tops = section.rowTops[r];
    const b = (r + 0.5) * spec.rowDepth;
    if (section.rowSeats[r] > 0 && (w0 > 0 || w1 > 0)) {
      const before = section.rowTops[r - 1];
      const last = tops.length - 1;
      if (w0 > 0) stairs(a0 - w0, a0, r, tops[0], before ? before[0] : tops[0] - spec.rowRise);
      if (w1 > 0) stairs(a1, a1 + w1, r, tops[last], before ? before[before.length - 1] : tops[last] - spec.rowRise);
    }
    // 段：ブロック（blockSeats 席ごと）に分けて、それぞれの高さで積む
    for (let k = 0; k < tops.length; k++) {
      const s0 = k === 0 ? a0 : section.rowStart[r] + k * blockW;
      const s1 = k === tops.length - 1 ? a1 : section.rowStart[r] + (k + 1) * blockW;
      if (s1 - s0 <= 0.01) continue;
      place(s1 - s0, tops[k] - under(tops[k]), spec.rowDepth, (s0 + s1) / 2, b, (tops[k] + under(tops[k])) / 2);
    }
    // 左右の手すり壁（厚み20cm、段の上35cm〜下50cm）。地面まで伸ばすと斜面で板が林立して見えるので短くする。
    // 階段があれば、その外側（となりのエリアとの境）に。standStyle.js の sideWalls: false なら無し（床が端から端までつながる足場の段）
    if (sideWalls) {
      place(0.2, 0.85, spec.rowDepth, a0 - w0 - 0.1, b, tops[0] - 0.075);
      place(0.2, 0.85, spec.rowDepth, a1 + w1 + 0.1, b, tops[tops.length - 1] - 0.075);
    }
  }
  // 最前列の前の腰壁（コースとの仕切り。階段の前も）。parapet＝最前列の段の上の高さ（standStyle.js。0 なら段と同じ高さの前の面だけ）
  {
    const [a0, a1] = ranges[0];
    const top = Math.min(...section.rowTops[0]) + parapet;
    const s0 = a0 - w0, s1 = a1 + w1;
    const lo = under(top - parapet);
    place(s1 - s0 + 0.4, top - lo, 0.3, (s0 + s1) / 2, -0.15, (top + lo) / 2);
  }
  // 最後列の後ろの壁（standStyle.js の rearWall: false なら無し。後ろが通路の所）
  if (rearWall) {
    const r = section.rows - 1;
    const [a0, a1] = ranges[r];
    const top = Math.max(...section.rowTops[r]) + 1.2;
    const s0 = a0 - w0, s1 = a1 + w1;
    const lo = under(top - 1.2);
    place(s1 - s0 + 0.4, top - lo, 0.3, (s0 + s1) / 2, section.rows * spec.rowDepth + 0.15, (top + lo) / 2);
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute("normal", new THREE.Float32BufferAttribute(nor, 3));
  g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
  return g;
}

// 座席の列：座面と背もたれの断面（前後 v・高さ y、段の上面から）を、列にそって伸ばした形。
// 1席ずつ描くと数が多すぎるので、全体を見るときはこの列で座席に見せる（standStyle.js に色があるスタンドだけ）
const SEAT_PROFILE = [[-0.22, 0.38], [-0.22, 0.455], [0.17, 0.455], [0.17, 0.87], [0.23, 0.87], [0.23, 0.05]];
// ベンチ（背もたれ無し）：板の前の端から、後ろの下へ（下の支えを1つの面に見せる）
const BENCH_PROFILE = [[-0.17, 0.37], [-0.17, 0.43], [0.15, 0.43], [0.15, 0.05]];

function seatRowsGeometry(section, profile = SEAT_PROFILE) {
  const spec = getSeatSpec();
  const [ox, , oz] = section.origin;
  const [ux, uz] = section.u;
  const [vx, vz] = section.v;
  const at = (a, b, y) => [ox + ux * a + vx * b, y, oz + uz * a + vz * b];
  const pos = [];
  const tri = (p, q, r) => pos.push(...p, ...q, ...r);
  const blockW = spec.blockSeats * spec.seatPitch;
  for (let r = 0; r < section.rows; r++) {
    const n = section.rowSeats[r];
    if (!n) continue;
    const a0 = section.rowStart[r], a1 = a0 + n * spec.seatPitch;
    const b = (r + 0.5) * spec.rowDepth;
    const tops = section.rowTops[r];
    // 高さの同じブロックはつなげて1本にする
    const runs = [];
    for (let k = 0; k < tops.length; k++) {
      const s0 = Math.max(a0, a0 + k * blockW), s1 = Math.min(a1, a0 + (k + 1) * blockW);
      if (s1 - s0 <= 0.01) continue;
      const last = runs[runs.length - 1];
      if (last && Math.abs(last.y - tops[k]) < 0.005) last.s1 = s1;
      else runs.push({ s0, s1, y: tops[k] });
    }
    for (const { s0, s1, y } of runs) {
      const P = profile.map(([dv, dy]) => [at(s0, b + dv, y + dy), at(s1, b + dv, y + dy)]);
      // 側面：断面の辺ごとに1枚（u が左→右、断面は前→上→後ろ→下の順なので、この並びで外を向く）
      for (let i = 0; i < P.length; i++) {
        const [p0, p1] = P[i], [q0, q1] = P[(i + 1) % P.length];
        tri(p0, q0, q1); tri(p0, q1, p1);
      }
      // 両端のふた（断面の最後の点から扇形に）
      for (let i = 0; i < P.length - 2; i++) {
        tri(P[P.length - 1][0], P[i + 1][0], P[i][0]);
        tri(P[P.length - 1][1], P[i][1], P[i + 1][1]);
      }
    }
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  g.computeVertexNormals();
  return g;
}

export function createStands({ stands }) {
  const group = new THREE.Group();
  // 描くのはスタンドごとに1つにまとめた塊（エリアは330ほどあり、1つずつ描くと描く回数が増えて CPU が詰まる）。エリアの色は頂点の色で塗り分ける。
  // meshes はエリアごとの形で、クリックの判定だけに使う（scene に入れない。頂点は塊と同じ配列を分けて使う）
  const FLOOR = addDetail(new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.9 }), "concrete");
  const meshes = [];
  const painted = new Map();   // meshes の形 → 塊の中の頂点の範囲と、いまの色
  const seatRows = new Map(); // スタンドのID → 座席の列の塊の配列（エリアごとに色・形が違えば、色・形ごとに1つ）
  for (const stand of stands) {
    const byLook = new Map();   // "色/ベンチか" → エリアの列
    for (const section of stand.sections) {
      const color = seatColor(stand.id, section.id);
      if (!color) continue;
      const key = `${color.getHex()}/${isBench(stand.id, section.id)}`;
      if (!byLook.has(key)) byLook.set(key, { color, bench: isBench(stand.id, section.id), sections: [] });
      byLook.get(key).sections.push(section);
    }
    for (const { color, bench, sections } of byLook.values()) {
      const profile = bench ? BENCH_PROFILE : SEAT_PROFILE;
      const geo = mergeGeometries(sections.map((s) => seatRowsGeometry(s, profile)));
      const mesh = new THREE.Mesh(geo, new THREE.MeshStandardMaterial({ color, roughness: 0.6 }));
      mesh.castShadow = true;
      mesh.receiveShadow = true;
      mesh.userData = { standId: stand.id, seat: color };
      if (!seatRows.has(stand.id)) seatRows.set(stand.id, []);
      seatRows.get(stand.id).push(mesh);
      group.add(mesh);
    }
    const parts = stand.sections.map((section) => sectionGeometry(section, hasRearWall(stand.id, section.id),
      parapetHeight(stand.id, section.id), hasSideWalls(stand.id, section.id)));
    const whole = mergeGeometries(parts);
    const pos = whole.attributes.position.array;
    const color = new THREE.BufferAttribute(new Float32Array(pos.length), 3);
    whole.setAttribute("color", color);
    const body = new THREE.Mesh(whole, FLOOR);
    body.castShadow = true;
    body.receiveShadow = true;
    group.add(body);
    let start = 0;
    stand.sections.forEach((section, i) => {
      const count = parts[i].attributes.position.count;
      const geo = new THREE.BufferGeometry();
      geo.setAttribute("position", new THREE.BufferAttribute(pos.subarray(start * 3, (start + count) * 3), 3));
      const mesh = new THREE.Mesh(geo, FLOOR);
      mesh.userData = { standId: stand.id, sectionId: section.id };
      const floor = floorColor(stand.id, section.id);
      if (floor) mesh.userData.floor = floor;   // 床の色（ふだんの色。薄くするときはこれを暗くする）
      meshes.push(mesh);
      painted.set(mesh, { attr: color, start, count, color: new THREE.Color(-1, -1, -1) });
      start += count;
    });
  }

  // エリア1つぶんの頂点の色を塗る（前と同じ色なら何もしない）
  const tmp = new THREE.Color();
  function fill(mesh, c) {
    const p = painted.get(mesh);
    if (p.color.equals(c)) return;
    p.color.copy(c);
    const a = p.attr.array;
    for (let i = p.start * 3, end = (p.start + p.count) * 3; i < end; i += 3) { a[i] = c.r; a[i + 1] = c.g; a[i + 2] = c.b; }
    p.attr.addUpdateRange(p.start * 3, p.count * 3);
    p.attr.needsUpdate = true;
  }

  // 状態に合わせて色を変える。fn(mesh.userData) が normal / dim / hover / active を返す
  function paint(fn) {
    const state = new Map();
    for (const m of meshes) {
      const name = fn(m.userData);
      const floor = m.userData.floor;
      if (floor && (name === "normal" || name === "dim" || !COLORS[name])) fill(m, tmp.copy(floor).multiplyScalar(name === "dim" ? 0.9 : 1));
      else fill(m, COLORS[name] ?? COLORS.normal);
      // 座席の列は、スタンドの中で一番目立つ状態に合わせて少し色を寄せる
      const prev = state.get(m.userData.standId);
      const rank = { hover: 3, active: 2, normal: 1, dim: 0 };
      if (prev == null || (rank[name] ?? 1) > (rank[prev] ?? 1)) state.set(m.userData.standId, name);
    }
    for (const [id, list] of seatRows) {
      const name = state.get(id);
      for (const mesh of list) {
        const c = mesh.material.color.copy(mesh.userData.seat);
        if (name === "hover" || name === "active") c.lerp(COLORS[name], 0.45);
        else if (name === "dim") c.multiplyScalar(0.9);
      }
    }
  }
  // 1席ずつの席を出しているスタンドでは、座席の列を隠す（重なるので）
  function hideSeatRows(standId) {
    for (const [id, list] of seatRows) for (const mesh of list) mesh.visible = id !== standId;
  }

  return { group, meshes, paint, hideSeatRows };
}
