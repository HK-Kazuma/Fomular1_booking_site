// ピットレーンの設置物と路面の塗り分け：チームごとの停止位置（黄色い線）、上の棒（ガントリー）、
// ガレージ前の作業場、レーンとの境の青と緑の帯、制限速度の線と標識。
// 寸法は pitLayout.js（走行モードの路面・壁と共通）。チーム名はすべて架空。形は参考写真からの目分量
import * as THREE from "three";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";
import { addDetail } from "./detail.js";
import { BOX, PIT_LIMIT_KMH, pitLayout } from "./pitLayout.js";

const NEAR = 700;          // 小さな物（棒・タイヤ・台）は、カメラがこの距離(m)より近いときだけ描く
const LIFT = 0.08;         // レーンの路面の高さ（track.js の pitLane と同じ）
const BAND = 1.0;          // 青と緑の帯の幅(m)

const std = (color, roughness, metalness = 0, more = {}) => new THREE.MeshStandardMaterial({ color, roughness, metalness, ...more });
const paint = (more) => std(0xffffff, 0.75, 0, { polygonOffset: true, polygonOffsetFactor: -3, polygonOffsetUnits: -3, ...more });

// ── 形の小道具 ──
const box = (w, h, d, x, y, z) => new THREE.BoxGeometry(w, h, d).translate(x, y, z);
const V = (p) => new THREE.Vector3(...p);
// a から b への丸い棒
function rod(a, b, r0, r1 = r0, sides = 10) {
  const p = V(a), q = V(b), d = q.clone().sub(p), L = d.length();
  return new THREE.CylinderGeometry(r1, r0, L, sides).applyQuaternion(new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), d.divideScalar(L)))
    .translate((p.x + q.x) / 2, (p.y + q.y) / 2, (p.z + q.z) / 2);
}
const ball = (r, p) => new THREE.SphereGeometry(r, 12, 9).translate(...p);
const cable = (pts, r) => new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts.map(V)), 18, r, 5);
// 角の丸い箱（立てた柱）
function roundedPost(w, d, h, y, r) {
  const s = new THREE.Shape(), x = w / 2, z = d / 2;
  s.moveTo(-x + r, -z).lineTo(x - r, -z).quadraticCurveTo(x, -z, x, -z + r).lineTo(x, z - r).quadraticCurveTo(x, z, x - r, z)
    .lineTo(-x + r, z).quadraticCurveTo(-x, z, -x, z - r).lineTo(-x, -z + r).quadraticCurveTo(-x, -z, -x + r, -z);
  return new THREE.ExtrudeGeometry(s, { depth: h, bevelEnabled: true, bevelSize: 0.03, bevelThickness: 0.03, bevelSegments: 2, curveSegments: 5 })
    .rotateX(-Math.PI / 2).translate(0, y, 0);
}
function merge(list) {
  return mergeGeometries(list.map((g) => {
    const o = g.index ? g.toNonIndexed() : g;
    for (const k of Object.keys(o.attributes)) if (k !== "position" && k !== "normal") o.deleteAttribute(k);
    o.clearGroups();
    return o;
  }));
}

// ── 1チーム分の設置物（原点＝棒の台の足元。x＝レーンの進む向き、y＝上、z＝ガレージの方。マシンの中心は z＝-CAR） ──
const STAND = 0.95;                       // ガレージの面から、棒の台の中心まで
const CAR = BOX.fromWall - STAND;
function teamKit() {
  const k = { carbon: [], metal: [], white: [], team: [], accent: [], rubber: [], green: [], glass: [] };
  // 台：白い角の丸い箱、黒い足元、足の車
  k.white.push(roundedPost(0.95, 0.72, 1.35, 0.38, 0.16));
  k.carbon.push(roundedPost(0.98, 0.75, 0.2, 0.15, 0.16));
  k.team.push(roundedPost(0.97, 0.74, 0.09, 0.4, 0.16));
  for (const sx of [-1, 1]) for (const sz of [-1, 1]) {
    k.metal.push(rod([sx * 0.42, 0.06, sz * 0.3], [sx * 0.62, 0.05, sz * 0.42], 0.025));
    k.carbon.push(new THREE.CylinderGeometry(0.07, 0.07, 0.05, 10).translate(sx * 0.62, 0.03, sz * 0.42));
  }
  // 柱と、棒の付け根
  const H = 2.72;
  k.metal.push(rod([0, 1.7, 0], [0, H, 0], 0.09), rod([0, H - 0.14, 0], [0, H + 0.1, 0], 0.15, 0.15, 14));
  k.carbon.push(rod([0.16, 1.75, 0], [0.06, H - 0.1, 0], 0.03), rod([-0.16, 1.75, 0], [-0.06, H - 0.1, 0], 0.03));
  // 長い棒2本：前輪・後輪の上を越えて、マシンの向こう側まで
  const REACH = -(CAR + 1.45);
  for (const sx of [1, -1]) {
    const a = [sx * 0.1, H, -0.05], b = [sx * 1.95, H + 0.16, REACH];
    const at = (t, dy = 0) => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t + dy, a[2] + (b[2] - a[2]) * t];
    k.carbon.push(rod(a, b, 0.085, 0.065, 14));
    k.team.push(rod(at(0.62), at(0.9), 0.082, 0.078, 14));
    for (const t of [0.04, 0.36, 0.6, 0.92]) k.metal.push(rod(at(t), at(t + 0.018), 0.105, 0.105, 14));
    // 先端：丸い金具・カメラ・手元を照らす灯
    k.metal.push(ball(0.12, at(1)), ball(0.07, [b[0] + sx * 0.12, b[1] - 0.13, b[2] + 0.1]));
    k.carbon.push(rod([b[0], b[1] - 0.05, b[2] + 0.12], [b[0], b[1] - 0.26, b[2] + 0.16], 0.05, 0.075));
    k.glass.push(new THREE.CylinderGeometry(0.066, 0.066, 0.012, 12).translate(b[0], b[1] - 0.27, b[2] + 0.16));
    // 棒を吊る細い支え
    k.carbon.push(rod([0, H + 0.62, 0], at(0.58, 0.07), 0.014, 0.014, 6));
    // 空気の管と、ぶら下がったホイールガン（手前・向こうの車輪の所）
    for (const t of [0.34, 0.95]) {
      const p = at(t);
      k.carbon.push(cable([[p[0], p[1] - 0.06, p[2]], [p[0] + sx * 0.16, p[1] - 0.3, p[2] + 0.04], [p[0] + sx * 0.05, p[1] - 0.5, p[2]], [p[0] + sx * 0.1, p[1] - 0.62, p[2]]], 0.014));
      k.accent.push(rod([p[0] + sx * 0.02, p[1] - 0.68, p[2]], [p[0] + sx * 0.24, p[1] - 0.68, p[2]], 0.055, 0.045));
      k.metal.push(rod([p[0] + sx * 0.12, p[1] - 0.7, p[2]], [p[0] + sx * 0.12, p[1] - 0.86, p[2]], 0.022));
    }
    k.carbon.push(cable([at(0.05, -0.09), at(0.2, -0.2), at(0.34, -0.09), at(0.5, -0.19), at(0.66, -0.09), at(0.8, -0.17), at(0.95, -0.08)], 0.012));
    // 横へ出る短い棒
    k.carbon.push(rod([sx * 0.1, H - 0.06, 0.05], [sx * 1.7, H - 0.1, 0.12], 0.06, 0.05, 12));
    k.metal.push(ball(0.08, [sx * 1.72, H - 0.1, 0.12]), rod([sx * 1.25, H - 0.09, 0.1], [sx * 1.3, H - 0.09, 0.1], 0.075));
  }
  k.metal.push(rod([0, H, 0], [0, H + 0.64, 0], 0.03));
  // 止まる所を示す長い竿（前輪側の棒の先から、進む向きへ）と、発進の信号
  k.carbon.push(rod([1.95, H + 0.24, REACH], [4.3, H + 0.3, REACH + 0.15], 0.02, 0.014, 6));
  k.metal.push(box(0.12, 0.18, 0.1, 4.2, H + 0.2, REACH + 0.15));
  k.carbon.push(rod([1.72, H + 0.1, -CAR], [3.3, H - 0.02, -CAR], 0.03), box(0.12, 0.42, 0.3, 3.3, H - 0.26, -CAR));
  k.green.push(new THREE.SphereGeometry(0.062, 10, 8).scale(0.4, 1, 1).translate(3.235, H - 0.36, -CAR));
  // 前の翼と鼻先を立てた台
  for (const x of [3.3, 4.15]) {
    k.carbon.push(box(0.72, 0.16, 0.6, x, 0.12, 0.3));
    k.team.push(new THREE.CylinderGeometry(0.05, 0.15, 1.15, 12).scale(1, 1, 0.75).translate(x, 0.78, 0.2));
    for (const sx of [1, -1]) {
      k.white.push(box(0.26, 0.85, 0.035, x + sx * 0.2, 0.66, 0.36));
      k.accent.push(box(0.03, 0.95, 0.2, x + sx * 0.345, 0.68, 0.3));
    }
  }
  // 積んだタイヤ（色の輪付き）と、保温の布をかけた物
  for (const [x, cover] of [[-2.7, false], [-3.5, true], [-4.3, false], [5.4, true]]) {
    for (let i = 0; i < 3; i++) {
      const y = 0.22 + i * 0.34;
      (cover ? k.team : k.rubber).push(new THREE.CylinderGeometry(0.355, 0.355, 0.31, 20, 1).translate(x, y, 0.3));
      k.accent.push(new THREE.CylinderGeometry(0.31, 0.31, 0.316, 20, 1, true).translate(x, y, 0.3));
    }
    k.carbon.push(new THREE.CylinderGeometry(0.23, 0.23, 1.02, 14).translate(x, 0.56, 0.3), box(0.8, 0.07, 0.8, x, 0.04, 0.3));
  }
  // 工具の箱・ジャッキ
  k.team.push(box(1.3, 0.8, 0.6, -6.1, 0.52, 0.42));
  k.carbon.push(box(1.36, 0.06, 0.66, -6.1, 0.95, 0.42), box(1.2, 0.1, 0.5, -6.1, 0.07, 0.42));
  for (const y of [0.35, 0.55, 0.75]) k.metal.push(box(1.1, 0.025, 0.03, -6.1, y, 0.11));
  for (const x of [7.0, 7.6]) {
    k.carbon.push(box(0.34, 0.1, 0.9, x, 0.12, 0.2), rod([x, 0.15, 0.5], [x + 0.05, 1.25, 0.75], 0.022));
    k.accent.push(rod([x - 0.16, 1.25, 0.75], [x + 0.26, 1.25, 0.75], 0.025));
  }
  // 区切りのポールと帯（となりのチームとのあいだ）
  for (const x of [-11, -9, 9.2, 11.2]) k.metal.push(new THREE.CylinderGeometry(0.025, 0.025, 0.95, 8).translate(x, 0.48, -0.35), new THREE.CylinderGeometry(0.16, 0.17, 0.03, 16).translate(x, 0.02, -0.35));
  for (const x of [-10, 10.2]) k.carbon.push(box(2, 0.055, 0.01, x, 0.9, -0.35));
  return Object.fromEntries(Object.entries(k).map(([n, list]) => [n, merge(list)]));
}

// ── 文字の画像 ──
function texture(w, h, draw) {
  const c = document.createElement("canvas");
  c.width = w; c.height = h;
  draw(c.getContext("2d"), w, h);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  t.anisotropy = 8;
  return t;
}
const FONT = "800 %px 'Arial Black', Arial, sans-serif";
function word(g, text, x, y, size, maxW, color) {
  g.font = FONT.replace("%", size);
  g.fillStyle = color;
  g.textAlign = "center"; g.textBaseline = "middle";
  g.fillText(text, x, y, maxW);
}

export function createPitLane(data, world) {
  const group = new THREE.Group();
  group.name = "ピットレーン";
  const lay = pitLayout(data);
  if (!lay?.boxes.length) return { group };
  const P = (s, out, h = 0) => { const f = lay.at(s); return [f.x + f.ox * out, f.y + LIFT + h, f.z + f.oz * out]; };

  // 路面にはりつく四角を集める。道のりの向きに 4m ごとに割って、坂に沿わせる。out は数か、道のりの関数
  const sheet = () => ({ pos: [], uv: [] });
  function strip(T, s0, s1, o0, o1, h, uv) {
    const n = Math.max(1, Math.ceil((s1 - s0) / 4)), val = (o, s) => (typeof o === "function" ? o(s) : o);
    for (let i = 0; i < n; i++) {
      const a = s0 + ((s1 - s0) * i) / n, b = s0 + ((s1 - s0) * (i + 1)) / n;
      const q = [P(a, val(o0, a), h), P(b, val(o0, b), h), P(b, val(o1, b), h), P(a, val(o1, a), h)];
      const w = uv ? [uv(a, 0), uv(b, 0), uv(b, 1), uv(a, 1)] : [[0, 0], [0, 0], [0, 0], [0, 0]];
      const [x, y, z] = [0, 1, 2].map((k) => [q[1][k] - q[0][k], q[2][k] - q[0][k]]);
      const up = z[0] * x[1] - x[0] * z[1] > 0;
      void y;
      for (const k of up ? [0, 1, 2, 0, 2, 3] : [0, 2, 1, 0, 3, 2]) { T.pos.push(...q[k]); T.uv.push(...w[k]); }
    }
  }
  function lay3d(T, mat, shadow = true) {
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(T.pos, 3));
    g.setAttribute("uv", new THREE.Float32BufferAttribute(T.uv, 2));
    const nrm = new Float32Array(T.pos.length);
    for (let i = 1; i < nrm.length; i += 3) nrm[i] = 1;
    g.setAttribute("normal", new THREE.BufferAttribute(nrm, 3));
    const m = new THREE.Mesh(g, mat);
    m.receiveShadow = shadow;
    group.add(m);
    return m;
  }

  // ── ガレージ前のコンクリート ──
  const S0 = lay.S[lay.first], S1 = lay.S[lay.last];
  const lane = (s) => lay.at(s).half;
  const wall = (s) => { const f = lay.at(s); return f.facade ?? f.half; };
  const apron = sheet(), joints = sheet(), white = sheet(), yellow = sheet(), ticks = sheet();
  strip(apron, S0, S1, (s) => lane(s) - 0.02, (s) => wall(s) + 0.5, -0.005);
  // 両端は斜めにレーンへ戻す
  for (const [a, b] of [[S0 - 9, S0], [S1, S1 + 9]]) {
    const end = a < S0 ? S0 : S1, w = wall(end);
    strip(apron, a, b, (s) => lane(s) - 0.02, (s) => lane(s) + (w - lane(end)) * (1 - Math.abs(s - end) / 9), -0.005);
  }
  lay3d(apron, addDetail(std(0x9b9a94, 0.95), "concrete"));
  for (let s = S0 + 5; s < S1; s += 5) strip(joints, s, s + 0.035, (v) => lane(v) + BAND + 0.1, wall, 0.002);
  strip(joints, S0, S1, (s) => lane(s) + BAND + 2.9, (s) => lane(s) + BAND + 2.935, 0.002);

  // ── レーンとの境の、青と緑の帯（架空の名前入り） ──
  const LOOP = 36;
  const bandTex = texture(2048, 58, (g, w, h) => {
    const cells = [["OKUSORA", "#1f9d55"], ["NEXARU", "#1d5fa8"], ["OKUSORA", "#27a7b8"], ["NEXARU", "#1d5fa8"]];
    cells.forEach(([t, c], i) => {
      g.fillStyle = c; g.fillRect((i * w) / 4, 0, w / 4 + 1, h);
      word(g, t, ((i + 0.5) * w) / 4, h * 0.54, h * 0.72, w / 5, "#ffffff");
    });
  });
  bandTex.wrapS = THREE.RepeatWrapping;
  const band = sheet();
  // コース側（観客席）から見て読める向き：進む向きが右、ガレージの方が上
  strip(band, S0 - 6, S1 + 6, lane, (s) => lane(s) + BAND, 0.006, (s, v) => [(-lay.sg * s) / LOOP, v]);
  lay3d(band, paint({ map: bandTex }));
  // 帯とガレージ前の境の白線、レーンの真ん中の細い線（コース側が走り抜ける車線）
  strip(white, S0 - 6, S1 + 6, (s) => lane(s) + BAND, (s) => lane(s) + BAND + 0.1, 0.008);

  // ── 停止位置：マシンの中心に対して、車輪の所の目盛り付きの T と、左右の案内線 ──
  for (const b of lay.boxes) {
    const Y = (a0, a1, o0, o1) => strip(yellow, b.s + a0, b.s + a1, b.out + o0, b.out + o1, 0.01);
    for (const side of [1, -1]) {
      const o = side * 1.55;
      Y(-0.95, 0.95, o - 0.06, o + 0.06);
      Y(-4.4, -3.1, o - 0.06, o + 0.06);
      Y(3.1, 4.1, o - 0.06, o + 0.06);
      for (const axle of [1.8, -1.8]) {
        Y(axle - 0.62, axle + 0.62, o - 0.12, o + 0.12);
        Y(axle - 0.09, axle + 0.09, side > 0 ? o + 0.12 : o - 0.6, side > 0 ? o + 0.6 : o - 0.12);
        for (let t = -5; t <= 5; t++) {
          const L = t % 5 === 0 ? 0.2 : 0.1;
          strip(ticks, b.s + axle + t * 0.11 - 0.009, b.s + axle + t * 0.11 + 0.009, b.out + o + side * 0.12 - side * L, b.out + o + side * 0.12, 0.013);
        }
      }
    }
    Y(3.0, 3.12, -0.8, 0.8);              // 鼻先の線
    Y(-7.2, -6.2, -1.6, -1.48); Y(-9.4, -8.4, -2.0, -1.88);   // 入ってくるときの案内
    // 白い区切り：入口側と出口側
    for (const [a, dir] of [[-b.step / 2 + 0.6, 1], [b.step / 2 - 0.6, -1]]) {
      const inner = lay.at(b.s + a).half + BAND + 0.5;
      strip(white, b.s + a - 0.06, b.s + a + 0.06, inner, b.facade - 1.9, 0.008);
      strip(white, Math.min(b.s + a, b.s + a + dir * 2.4), Math.max(b.s + a, b.s + a + dir * 2.4), inner, inner + 0.12, 0.008);
    }
  }

  // ── 制限速度の線（この線からこの線まで 100km/h）と標識 ──
  const limitTex = texture(256, 512, (g) => {
    const disc = (cy, end) => {
      g.fillStyle = "#ffffff"; g.beginPath(); g.arc(128, cy, 120, 0, 7); g.fill();
      g.lineWidth = 24; g.strokeStyle = end ? "#2a2e32" : "#d3252b"; g.beginPath(); g.arc(128, cy, 104, 0, 7); g.stroke();
      word(g, String(PIT_LIMIT_KMH), 128, cy + 6, 96, 160, "#15181b");
      if (end) { g.lineWidth = 16; g.beginPath(); g.moveTo(50, cy + 70); g.lineTo(206, cy - 70); g.stroke(); }
    };
    disc(128, false); disc(384, true);
  });
  const signs = [], poles = [];
  const { limitFrom, limitTo } = lay.limits;
  for (const [s, end] of [[limitFrom, false], [limitTo, true]]) {
    strip(white, s - 0.25, s + 0.25, (v) => -lane(v) + 0.3, (v) => lane(v) - 0.3, 0.008);
    const f = lay.at(s), out = f.half + 0.95;
    const c = P(s, out, 1.75);
    const face = new THREE.PlaneGeometry(0.95, 0.95).rotateY(Math.atan2(-f.tx, -f.tz)).translate(c[0] - f.tx * 0.05, c[1], c[2] - f.tz * 0.05);
    const uv = face.getAttribute("uv");
    for (let i = 0; i < 4; i++) uv.setY(i, uv.getY(i) * 0.5 + (end ? 0 : 0.5));
    signs.push(face);
    const foot = P(s, out, -0.4);
    poles.push(rod(foot, [c[0], c[1] + 0.5, c[2]], 0.04));
  }
  const signMat = std(0xffffff, 0.6, 0, { map: limitTex, alphaTest: 0.5, side: THREE.DoubleSide });
  limitTex.flipY = true;
  group.add(new THREE.Mesh(mergeGeometries(signs), signMat));
  // 路面の「100」：入口の線の先
  const roadTex = texture(256, 256, (g) => { g.clearRect(0, 0, 256, 256); word(g, String(PIT_LIMIT_KMH), 128, 134, 130, 250, "#ffffff"); });
  const mark = sheet();
  strip(mark, limitFrom + 3, limitFrom + 9, -1.6, 1.6, 0.01, (s, v) => [lay.sg > 0 ? v : 1 - v, (s - limitFrom - 3) / 6]);
  lay3d(mark, paint({ map: roadTex, transparent: true, depthWrite: false }));

  lay3d(joints, paint({ color: 0x5f605c }));
  lay3d(white, paint());
  lay3d(yellow, paint({ color: 0xf6b80c }));
  const tickMesh = lay3d(ticks, paint({ color: 0x1b1d1f, polygonOffsetFactor: -5, polygonOffsetUnits: -5 }));

  // ── チームの設置物 ──
  const near = new THREE.Group();
  group.add(near);
  const MAT = {
    carbon: std(0x1a1c1f, 0.42), metal: std(0xb4b9bd, 0.35, 0.55), white: std(0xf2f3f1, 0.35), team: std(0xffffff, 0.45), accent: std(0xffffff, 0.5),
    rubber: std(0x242528, 0.85), green: std(0x1b3a20, 0.4, 0, { emissive: 0x22ff55, emissiveIntensity: 1.2 }), glass: std(0xffffff, 0.3, 0, { emissive: 0xfff4dd, emissiveIntensity: 0.7 }),
  };
  const X = new THREE.Vector3(), Y = new THREE.Vector3(), Z = new THREE.Vector3();
  const frames = lay.boxes.map((b) => {
    const f = lay.at(b.s);
    X.set(f.tx, f.slope, f.tz).normalize().multiplyScalar(lay.sg);
    Z.set(f.ox, 0, f.oz);
    Y.crossVectors(Z, X);
    return new THREE.Matrix4().makeBasis(X, Y, Z).setPosition(...P(b.s, b.facade - STAND));
  });
  const color = new THREE.Color();
  for (const [name, geo] of Object.entries(teamKit())) {
    const m = new THREE.InstancedMesh(geo, MAT[name], lay.boxes.length);
    lay.boxes.forEach((b, i) => {
      m.setMatrixAt(i, frames[i]);
      if (name === "team" || name === "accent") m.setColorAt(i, color.set(name === "team" ? b.color : b.accent));
    });
    m.computeBoundingSphere();
    m.castShadow = name !== "glass" && name !== "green";
    m.receiveShadow = true;
    near.add(m);
  }

  // チームの名札：台の前の丸い印、ガレージの口の上の札、棒の横の名前。1枚の画像にまとめる
  const N = lay.boxes.length, ROW = 64;
  const names = texture(512, 1024, (g, w) => {
    lay.boxes.forEach((b, i) => {
      const y = i * ROW;
      g.fillStyle = "#1d2023"; g.fillRect(0, y, 256, ROW);
      word(g, b.name, 128, y + 34, 38, 236, "#ffffff");
      g.fillStyle = "#f2f3f1"; g.fillRect(256, y, 64, ROW);
      g.fillStyle = b.color; g.beginPath(); g.arc(288, y + 32, 29, 0, 7); g.fill();
      word(g, b.name[0], 288, y + 35, 40, 50, b.accent);
      g.fillStyle = "#15181b"; g.fillRect(320, y, 64, ROW);
      word(g, String(i + 1), 352, y + 35, 42, 54, "#ffffff");
    });
    void w;
  });
  const labels = [];
  const label = (i, u0, u1, w, h, m) => {
    const g = new THREE.PlaneGeometry(w, h), uv = g.getAttribute("uv");
    for (let k = 0; k < 4; k++) uv.setXY(k, (u0 + (u1 - u0) * uv.getX(k)) / 512, 1 - ((i + 1 - uv.getY(k)) * ROW) / 1024);
    labels.push(g.applyMatrix4(new THREE.Matrix4().multiplyMatrices(frames[i], m)));
  };
  const face = new THREE.Matrix4().makeRotationY(Math.PI);      // レーンの方を向く
  const put = (x, y, z) => new THREE.Matrix4().makeTranslation(x, y, z).multiply(face);
  for (let i = 0; i < N; i++) {
    label(i, 258, 318, 0.5, 0.5, put(0, 1.25, -0.4));
    label(i, 0, 256, 2.2, 0.55, put(0, 3.05, STAND - 0.32));
    label(i, 320, 384, 0.5, 0.5, put(-6.6, 3.05, STAND - 0.32));
  }
  const labelMesh = new THREE.Mesh(mergeGeometries(labels), std(0xffffff, 0.6, 0, { map: names }));
  near.add(labelMesh);
  near.add(new THREE.Mesh(merge(poles), MAT.metal));

  const center = new THREE.Vector3(...P((S0 + S1) / 2, 0)), span = (S1 - S0) / 2;
  let shown = true;
  world.onFrame(() => {
    // レーンの線までの、おおよその距離で出し入れする
    const c = world.camera.position, f = lay.at((S0 + S1) / 2);
    const along = THREE.MathUtils.clamp((c.x - center.x) * f.tx + (c.z - center.z) * f.tz, -span, span);
    const d = Math.hypot(c.x - center.x - f.tx * along, c.y - center.y, c.z - center.z - f.tz * along);
    const on = d < (shown ? NEAR * 1.05 : NEAR);
    if (on === shown) return;
    shown = near.visible = tickMesh.visible = on;
    world.invalidate();
  });
  return { group, layout: lay };
}
