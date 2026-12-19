// 見え方の確認（開発・発表準備用）。「The 3D Setup」の確認のやり方をブラウザでやる：
//
//   ?shots=V2        … そのスタンドを 正面・斜め45°・人の目線（1.6m）の3つのカメラで撮って並べる。
//                       スタンドの前に 1.8m の人形を立てる（おもちゃっぽく見えたら、まず寸法を疑う）
//   ?sheet=opening   … look.json のカメラワークを、動きの中の12コマで撮って並べる（コンタクトシート）
//   ?check           … 地面から浮いている物・地面に埋まっている物を一覧にする（読み込み済みのモデルと建物）
//
// どれも画面の上に並べて出すだけで、予約の手順には触らない。Esc で閉じる。
import * as THREE from "three";
import { orient, orientState } from "../camera/shot.js";

const params = new URLSearchParams(location.search);
export const REVIEW = {
  shots: params.get("shots"),
  sheet: params.get("sheet"),
  check: params.has("check"),
};
export const REVIEWING = !!(REVIEW.shots || REVIEW.sheet || REVIEW.check);

// ── 並べて見せる板 ──
function overlay(title, side = false) {
  const el = document.createElement("div");
  el.className = side ? "review review-side" : "review";
  el.innerHTML = `<div class="review-head"><strong></strong><span>Esc で閉じる</span></div><div class="review-grid"></div><pre class="review-log" hidden></pre>`;
  el.querySelector("strong").textContent = title;
  document.body.appendChild(el);
  const close = (e) => { if (e.key === "Escape") { el.remove(); window.removeEventListener("keydown", close); } };
  window.addEventListener("keydown", close);
  return {
    el,
    grid: el.querySelector(".review-grid"),
    log(text) { const p = el.querySelector(".review-log"); p.hidden = false; p.textContent += text + "\n"; },
  };
}
function tile(board, img, caption) {
  const fig = document.createElement("figure");
  fig.appendChild(img);
  const cap = document.createElement("figcaption");
  cap.textContent = caption;
  fig.appendChild(cap);
  board.grid.appendChild(fig);
}

// 次に描いたコマを画像にする（描いた直後に写す。WebGL の絵は次のコマで消えるため）
function grab(world, width = 720) {
  return new Promise((resolve) => {
    world.wake(300);
    const off = world.onRendered(() => {
      off();
      const src = world.renderer.domElement;
      const c = document.createElement("canvas");
      c.width = width;
      c.height = Math.round(width * src.height / src.width);
      c.getContext("2d").drawImage(src, 0, 0, c.width, c.height);
      resolve(c);
    });
  });
}
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// カメラを置き、モデルの読み込み・影・AO が追いつくのを待ってから撮る
async function shoot(world, rig, pose, settle = 1500) {
  rig.setPose(pose);
  world.invalidate();
  world.wake(settle + 500);
  await sleep(settle);
  return grab(world);
}

// ── 1.8m の人形（頭・胴・脚。寸法の目安なので形は簡単に） ──
export function scaleFigure(height = 1.8) {
  const k = height / 1.8;
  const mat = new THREE.MeshStandardMaterial({ color: 0xe0452b, roughness: 0.6 });
  const g = new THREE.Group();
  const legs = new THREE.Mesh(new THREE.BoxGeometry(0.34, 0.85, 0.2), mat); legs.position.y = 0.425;
  const body = new THREE.Mesh(new THREE.BoxGeometry(0.44, 0.65, 0.24), mat); body.position.y = 0.85 + 0.325;
  const head = new THREE.Mesh(new THREE.SphereGeometry(0.11, 16, 10), mat); head.position.y = 1.8 - 0.13;
  for (const m of [legs, body, head]) { m.castShadow = true; g.add(m); }
  g.scale.setScalar(k);
  g.name = "人形 1.8m";
  return g;
}

// スタンドの大きさと向き（エリアの足元の形・段の高さから）
function standBox(stand) {
  const b = new THREE.Box3(), v = new THREE.Vector3();
  let fx = 0, fz = 0, top = -Infinity, low = Infinity;
  for (const s of stand.sections) {
    for (const [x, z] of s.footprint) b.expandByPoint(v.set(x, 0, z));
    fx -= s.v[0]; fz -= s.v[1];
    top = Math.max(top, ...s.rowTops.flat());
    low = Math.min(low, s.origin[1]);
  }
  const center = b.getCenter(new THREE.Vector3());
  const size = b.getSize(new THREE.Vector3());
  const facing = new THREE.Vector3(fx, 0, fz).normalize();   // コースの方
  // 最前列の前の縁（足元の形のうち一番コース側の点）
  let front = -Infinity;
  for (const s of stand.sections) for (const [x, z] of s.footprint) front = Math.max(front, (x - center.x) * facing.x + (z - center.z) * facing.z);
  return { center, size, facing, top, low, front, span: Math.hypot(size.x, size.z) };
}

// 正面・斜め45°・人の目線（1.6m）の3つの視点。
// 正面と斜めは、スタンドの長さと高さが画面の 8 割に収まる距離（周りに余白を残す）
export function threeViews(stand, groundHeight, { eyeHeight = 1.6, aspect = 16 / 10, trackPoints = null } = {}) {
  const s = standBox(stand);
  const side = new THREE.Vector3(-s.facing.z, 0, s.facing.x);
  // コースに沿った長さ・奥行き
  let a0 = Infinity, a1 = -Infinity;
  for (const sec of stand.sections) for (const [x, z] of sec.footprint) {
    const a = (x - s.center.x) * side.x + (z - s.center.z) * side.z;
    a0 = Math.min(a0, a); a1 = Math.max(a1, a);
  }
  const length = a1 - a0, height = s.top - s.low + 15;   // 屋根の分を 15m 見込む
  const mid = s.center.clone().addScaledVector(side, (a0 + a1) / 2); mid.y = (s.top + s.low) / 2;
  const fov = 35, v = THREE.MathUtils.degToRad(fov) / 2, h = Math.atan(Math.tan(v) * aspect);
  const fit = Math.max((length / 2) / Math.tan(h), (height / 2) / Math.tan(v)) / 0.8;
  const from = (dir, elev) => {   // dir の水平の向きから、elev 度だけ見下ろす
    const e = THREE.MathUtils.degToRad(elev);
    return mid.clone().addScaledVector(dir, fit * Math.cos(e)).setY(mid.y + fit * Math.sin(e));
  };
  const three = s.facing.clone().multiplyScalar(Math.SQRT1_2).addScaledVector(side, Math.SQRT1_2);
  // 人の目線：スタンドの正面にいちばん近いコースの上に立って（間に建物や金網が入りにくい）、スタンドを見る。
  // 人形はそこから 6m スタンド寄り・少し横
  let foot = mid.clone().addScaledVector(s.facing, s.front + 25), best = Infinity;
  for (const [x, , z] of trackPoints ?? []) {
    const d = Math.hypot(x - mid.x, z - mid.z);
    const ahead = (x - mid.x) * s.facing.x + (z - mid.z) * s.facing.z;   // スタンドの前（コース側）だけ
    if (ahead > s.front && d < best) { best = d; foot = new THREE.Vector3(x, 0, z); }
  }
  foot.y = groundHeight(foot.x, foot.z);
  const toStand = mid.clone().sub(foot).setY(0).normalize();
  const figure = foot.clone().addScaledVector(toStand, 6).addScaledVector(side, 1.5);
  figure.y = groundHeight(figure.x, figure.z);
  return {
    box: s, facing: s.facing, figure,
    views: [
      { name: "正面", pose: { pos: from(s.facing, 20), target: mid, fov } },
      { name: "斜め45°", pose: { pos: from(three, 30), target: mid, fov } },
      { name: `人の目線 ${eyeHeight}m`, pose: { pos: foot.clone().setY(foot.y + eyeHeight), target: mid, fov: 60 } },
    ],
  };
}

// 地面から浮いている・埋まっている物を探す。
// 1つの物（屋根と柱、塔の上の箱と脚など）が別々のメッシュになっていることが多いので、
// 箱（バウンディングボックス）が触れ合うメッシュをひとかたまりにしてから、かたまりの一番下と足元の地面（四隅と中心）を比べる。
// 長い物（幅 60m 超。金網・壁など）は地面の起伏に沿っているので、「一部埋まっている」は見ない。幅 250m 超は比べない
export function findFloating(roots, groundHeight, { float = 0.5, sink = 2.0, touch = 0.3 } = {}) {
  const items = [];
  for (const root of roots) {
    root.updateMatrixWorld(true);
    root.traverse((o) => {
      if (!o.isMesh || !o.visible || o.isInstancedMesh) return;
      const box = new THREE.Box3().setFromObject(o);
      if (box.isEmpty()) return;
      // 全体をひとまとめにした形（幅 250m 超）は何にでも触れてしまうので、かたまり作りにも入れない
      if (Math.max(box.max.x - box.min.x, box.max.z - box.min.z) > 250) return;
      items.push({ o, box, grow: box.clone().expandByScalar(touch) });
    });
  }
  // 触れ合う箱をまとめる（union-find）
  const parent = items.map((_, i) => i);
  const find = (i) => (parent[i] === i ? i : (parent[i] = find(parent[i])));
  for (let i = 0; i < items.length; i++) {
    for (let j = i + 1; j < items.length; j++) {
      if (items[i].grow.intersectsBox(items[j].box)) parent[find(i)] = find(j);
    }
  }
  const groups = new Map();
  for (let i = 0; i < items.length; i++) {
    const r = find(i);
    if (!groups.has(r)) groups.set(r, { box: new THREE.Box3(), objects: [] });
    const g = groups.get(r);
    g.box.union(items[i].box);
    g.objects.push(items[i].o);
  }
  const named = (o) => { for (let x = o; x; x = x.parent) if (x.name) return x.name; return "(名前なし)"; };
  const out = [];
  for (const { box, objects } of groups.values()) {
    const w = Math.max(box.max.x - box.min.x, box.max.z - box.min.z);
    if (w > 250) continue;
    const pts = [[box.min.x, box.min.z], [box.max.x, box.min.z], [box.min.x, box.max.z], [box.max.x, box.max.z], [(box.min.x + box.max.x) / 2, (box.min.z + box.max.z) / 2]];
    const gs = pts.map(([x, z]) => groundHeight(x, z));
    const gMin = Math.min(...gs), gMax = Math.max(...gs);
    const c = box.getCenter(new THREE.Vector3());
    const f = { name: named(objects[0]), at: `x ${c.x.toFixed(0)} / z ${c.z.toFixed(0)}`, box, objects };
    if (box.min.y - gMax > float) out.push({ ...f, kind: "浮いている", gap: box.min.y - gMax });
    else if (box.max.y < gMin - 0.05) out.push({ ...f, kind: "埋まっている（全部）", gap: gMin - box.max.y });
    else if (w <= 60 && gMin - box.min.y > sink) out.push({ ...f, kind: "埋まっている（一部）", gap: gMin - box.min.y });
  }
  return out.sort((a, b) => b.gap - a.gap);
}

export async function runReview({ world, rig, data, look, groups, standById, shots, shotPath }) {
  const R = look.review;
  if (REVIEW.shots) {
    const stand = standById.get(REVIEW.shots);
    const board = overlay(`3つのカメラで確認：${stand?.name ?? REVIEW.shots}（人形は ${R.personHeight}m）`);
    if (!stand) { board.log(`スタンド ${REVIEW.shots} がありません。例：?shots=V2`); return; }
    const { views, figure, facing } = threeViews(stand, data.groundHeight, { eyeHeight: R.eyeHeight, aspect: world.camera.aspect, trackPoints: data.scene.track.points });
    const fig = scaleFigure(R.personHeight);
    fig.position.copy(figure);
    fig.lookAt(fig.position.clone().add(facing));
    world.scene.add(fig);
    await world.compile(fig);
    for (const v of views) tile(board, await shoot(world, rig, v.pose, 2500), v.name);
  }
  if (REVIEW.sheet) {
    const name = REVIEW.sheet;
    const board = overlay(`コンタクトシート：${shots[name]?.label ?? name}`);
    const path = shotPath(name);
    if (!path) { board.log(`カメラワーク ${name} がありません。look.json の shots を見てください`); return; }
    // 向きは再生と同じく前のコマから引き継ぐので、間のコマも細かくたどって決める
    const n = R.sheetFrames, sub = 20;
    const cam = new THREE.PerspectiveCamera();
    cam.quaternion.copy(world.camera.quaternion);
    const up = orientState(cam);
    for (let i = 0; i < n; i++) {
      const t = i / (n - 1);
      let pose;
      for (let k = 1; k <= sub; k++) {
        const tt = i === 0 ? 0 : (i - 1 + k / sub) / (n - 1);
        pose = path.sample(tt);
        orient(cam, pose.pos, pose.target, up);
        if (i === 0) break;
      }
      pose.quaternion = cam.quaternion.clone();
      tile(board, await shoot(world, rig, pose, 1200), `${String(i + 1).padStart(2, "0")}　t=${t.toFixed(2)}　${pose.fov.toFixed(0)}°`);
    }
  }
  if (REVIEW.check) {
    const board = overlay("浮いている物・埋まっている物", true);
    const list = findFloating(groups, data.groundHeight);
    const helpers = new THREE.Group();
    for (const f of list) {
      const h = new THREE.Box3Helper(f.box.clone().expandByScalar(0.5), f.kind === "浮いている" ? 0xff3b30 : 0x0a84ff);
      helpers.add(h);
    }
    world.scene.add(helpers);
    world.invalidate();
    board.log(list.length === 0 ? "見つかりませんでした（読み込み済みのモデル・建物）" : `${list.length} 件（赤＝浮いている、青＝埋まっている）`);
    board.log("読み込み済みの物だけを調べます。近づかないと読まないモデルは、近くで ?check を開き直してください");
    for (const f of list.slice(0, 40)) board.log(`${f.kind}　${f.gap.toFixed(2)}m　${f.name}　（${f.at}）`);
    console.table(list.map(({ kind, name, gap, at }) => ({ kind, name, at, gap: +gap.toFixed(2) })));
  }
}
