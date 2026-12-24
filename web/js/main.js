// 起動と画面の切り替え（手順の状態 → カメラ・3D・パネルに反映）
import * as THREE from "three";
import "./i18n.js";
import { loadAssets } from "./data.js";
import { createWorld } from "./scene/world.js";
import { loadLook } from "./scene/look.js";
import { setDetail } from "./scene/detail.js";
import { createTerrain } from "./scene/terrain.js";
import { createTrack } from "./scene/track.js";
import { createStands } from "./scene/stands.js";
import { createSeats } from "./scene/seats.js";
import { createCars } from "./scene/cars.js";
import { createPitLane } from "./scene/pit.js";
import { createDrive } from "./drive/drive.js";
import { createStructures } from "./scene/structures.js";
import { createSurroundings } from "./scene/surroundings.js";
import { createOrthoOverlay } from "./scene/ortho.js";
import { createModels } from "./scene/models.js";
import { createStats } from "./ui/stats.js";
import { PICK, createPicker } from "./ui/pick.js";
import { createRig } from "./camera/rig.js";
import { createShotPath, lensToFov } from "./camera/shot.js";
import { REVIEWING, runReview } from "./ui/review.js";
import { createLabels } from "./ui/labels.js";
import { mapPanel, ticketPanel, guideCard, yen } from "./ui/panel.js";
import { toGuide, guideSummary, defaultGate, facilityPins, nursingNotice, FACILITY_TYPES } from "./booking/guide.js";
import { createFacilityPins } from "./ui/facilityPins.js";
import { createRouteLine, routeFrame } from "./scene/routes.js";
import { openModal, closeModal, cartHtml, doneHtml } from "./ui/modal.js";
import { setSeatSpec, getSeatSpec, seatPosition, eyePosition, sectionSize, seatLabel } from "./booking/seatGeometry.js";
import { isSold, availableInSection } from "./booking/availability.js";
import * as store from "./booking/store.js";
import { drawCourse } from "./ui/course.js";
import { createSmoothScroll, observeReveals, observeCounters, pauseOffscreen, magnetize, staggerIn, mountMood } from "./ui/motion.js";

const canvas = document.getElementById("stage");
const panel = document.getElementById("panel");
const tooltip = document.createElement("div");
tooltip.className = "tooltip";
tooltip.hidden = true;
document.body.appendChild(tooltip);

const [data, look] = await Promise.all([loadAssets(), loadLook()]);
setSeatSpec(data.scene.seatSpec);
setDetail(look);

// ── 3Dシーンを組み立てる ──
const world = createWorld(canvas, look);
const terrain = createTerrain(data);
world.scene.add(terrain);

// 地形の外側（真上から引くと白く見える所）を、単色の板1枚で埋める。地形の一番低い所より下に敷くので、地形とは重ならない
{
  let low = Infinity;
  for (const h of data.heights) if (h < low) low = h;
  // 色は地形の縁の頂点色の平均（地形と同じ光で照らして、境目をなじませる）
  const colAttr = terrain.children[0]?.geometry?.getAttribute("color");
  const edge = new THREE.Color(0xa3b283);
  if (colAttr) {
    const { nx, nz } = data.scene.terrain;
    const sum = new THREE.Color(0, 0, 0);
    let n = 0;
    const add = (k) => { sum.r += colAttr.getX(k); sum.g += colAttr.getY(k); sum.b += colAttr.getZ(k); n++; };
    for (let i = 0; i < nx; i++) { add(i); add((nz - 1) * nx + i); }
    for (let j = 0; j < nz; j++) { add(j * nx); add(j * nx + nx - 1); }
    edge.copy(sum).multiplyScalar(1 / n);
  }
  const ground = new THREE.Mesh(
    new THREE.PlaneGeometry(40000, 40000).rotateX(-Math.PI / 2),
    new THREE.MeshStandardMaterial({ color: edge, roughness: 1, metalness: 0 }),
  );
  const t = data.scene.terrain;
  ground.position.set(t.x0 + ((t.nx - 1) * t.spacing) / 2, low - 1, t.z0 + ((t.nz - 1) * t.spacing) / 2);
  ground.name = "地形の外側";
  world.scene.add(ground);
}
const track = createTrack(data);
world.scene.add(track.group);
const stands = createStands(data);
world.scene.add(stands.group);
const seats = createSeats(world);
const structures = createStructures(data, track.path);
world.scene.add(structures.group);
const surroundings = createSurroundings(data, { small: look.qualityName === "mobile" });
world.scene.add(surroundings.group);
world.onFrame((dt) => surroundings.update(dt));
world.onFrame(() => { if (surroundings.near(world.camera.position) && !drive.active) world.invalidate(); });   // 走行中は、影も陰もどのみち描き直している
const photo = createOrthoOverlay(data, world);
world.scene.add(photo.group);
// モデルに差し替える縁石（replacesKerbs）と道路（replacesFence の内側）も、建物・金網と同じように出し入れする
for (const [id, g] of [...track.proxies, ...surroundings.proxies]) structures.proxies.set(id, g);
const models = createModels(data, world, structures);
world.scene.add(models.group);
const pitLane = createPitLane(data, world);
world.scene.add(pitLane.group);
const cars = createCars(world, track.path);
const rig = createRig(world, canvas);
// 走行モード（マシンを3人称視点で走らせる）。カメラを動かすので、下の「影とAO」より先に登録する
const drive = createDrive({ world, rig, data, fence: structures.fence, models, cars, onExit: () => goHero() });
// 開発用：?pick のとき、ルートの点を地面に置ける（ui/pick.js）
// 席までのルート線（席からの眺めの画面で「ルートを3Dで見る」を押したときだけ出す）
const routeLine = createRouteLine(world, data.groundHeight);
// ルートの近くの施設の札（トイレ・自販機・売店・授乳室・ゲート・席の入口）。ルート線と一緒に出す
const facilityLayer = createFacilityPins(world, data.groundHeight, {
  onOpen: (pin, pos) => flyToPin(pos),
  onClose: () => { if (store.getState().routeView) flyToRoute(); },
});
const picker = PICK ? createPicker({ world, terrain, groundHeight: data.groundHeight, routes: data.routes }) : null;
// 部品の名前（描画の負荷の計測で、部品ごとに数えるため）。名前の無い物（車・席など）は「その他」
terrain.name = "地形";
track.group.name = "コース";
stands.group.name = "スタンド";
structures.group.name = "建物・設置物";
surroundings.group.name = "周辺";
photo.group.name = "航空写真";
models.group.name = "モデル";
const stats = createStats(world);

// 影とAOを「いま見ている場所・距離」に合わせる
const fwd = new THREE.Vector3();
const driveFocus = new THREE.Vector3();
world.onFrame(() => {
  const cam = world.camera;
  if (drive.active) {
    // 走っているあいだは、影の範囲をマシンの前方に置き、速いほど描き直す間隔を空ける
    world.setLookAround(true, 6 + drive.speed * 0.25);
    world.setHaze(1);
    world.setShadowFocus(drive.focus(driveFocus, 75), 115);
    world.setAoScale(60);
    if (Math.abs(cam.near - 0.3) > 0.01) { cam.near = 0.3; cam.updateProjectionMatrix(); }
    return;
  }
  let focus, dist, nearDist, reach;
  const atSeat = !(rig.mode === "orbit" || rig.mode === "drift" || rig.mode === "still" || (rig.mode === "flying" && !rig.toEye));
  world.setLookAround(atSeat);
  if (!atSeat) {
    // 飛行中は controls.target が行き先へ向かって動いている
    focus = rig.controls.target;
    dist = cam.position.distanceTo(focus);
    nearDist = dist;
    reach = dist;
  } else {
    nearDist = 4;
    cam.getWorldDirection(fwd);
    dist = 70;
    // 影は席の前のコースの向こう側まで（近くだけだと、遠くのスタンドや木に影が無く、のっぺりして見える）
    reach = look.seatView.shadowReach;
    focus = cam.position.clone().addScaledVector(fwd, reach);
  }
  world.setHaze(atSeat ? 1 : 0);
  world.setShadowFocus(focus, reach * 0.9);
  world.setAoScale(dist);
  // 手前の描画範囲（near）を距離に合わせる。遠くから見るときに路面と地面がちらつかないように
  const near = THREE.MathUtils.clamp(nearDist * 0.04, 0.15, 80);
  if (Math.abs(cam.near - near) > near * 0.05) { cam.near = near; cam.updateProjectionMatrix(); }
});

// 地図の中心（コース全体の真ん中）
const box = new THREE.Box3();
for (const p of data.scene.track.points) box.expandByPoint(new THREE.Vector3(p[0], p[1], p[2]));
const CENTER = box.getCenter(new THREE.Vector3());
const topRadius = () => (MOBILE() ? 4200 : 2900);

const standById = new Map(data.stands.map((s) => [s.id, s]));
const hover = { standId: null, sectionId: null, row: null, seat: null };
const landscapePhone = window.matchMedia("(orientation: landscape) and (max-height: 500px)");   // style.css の「スマホの横画面」と同じ条件
const LANDSCAPE = () => landscapePhone.matches;                         // スマホの横画面：パネルは右
const MOBILE = () => window.innerWidth <= 760 && !LANDSCAPE();          // スマホの縦画面：パネルは下からのシート

const labels = createLabels(world, data.stands, data.groundHeight, {
  onPick: (id) => pickStand(id),
  onHover: (id) => setStandHover(id),
  onPickSection: (id) => pickArea(id),
  onHoverSection: (id) => setSectionHover(id),
});

// パネルに隠れない所へ、描画の中心をずらす量（右・下が正）
function panelShift() {
  const w = window.innerWidth, h = window.innerHeight;
  if (MOBILE()) return { x: 0, y: h * 0.22 };
  if (LANDSCAPE()) return { x: (w - document.querySelector(".panel").offsetLeft) / 2 + 6, y: -28 };   // パネルの幅と、切り欠きの余白の分
  return { x: 200, y: 0 };
}

// スマホの地図：上のバーと下のシートのあいだに、スタンドの札が全部入る向き・中心・高さ（真上から見る）
function mobileMapFrame() {
  const w = window.innerWidth, h = window.innerHeight;
  // 縦画面：中心は 22% 上へずらしてある。横画面：右のパネルと上のバーを除いた所（ずらす量は panelShift）
  const halfW = LANDSCAPE() ? w / 2 - panelShift().x - 36 : w / 2 - 34;
  const halfH = LANDSCAPE() ? h / 2 + panelShift().y - 26 : h * 0.16;
  const perPx = (2 * Math.tan(THREE.MathUtils.degToRad(35 / 2))) / h;   // 高さ1mあたり、1pxが何mか
  let best = null;
  for (let deg = -80; deg <= 80; deg += 5) {
    const a = THREE.MathUtils.degToRad(deg), c = Math.cos(a), s = Math.sin(a);
    let u0 = Infinity, u1 = -Infinity, v0 = Infinity, v1 = -Infinity;
    for (const { center: [x, z] } of data.stands) {
      const u = x * c - z * s, v = x * s + z * c;   // 画面の右・下の向き
      u0 = Math.min(u0, u); u1 = Math.max(u1, u); v0 = Math.min(v0, v); v1 = Math.max(v1, v);
    }
    const radius = Math.max((u1 - u0) / 2 / halfW, (v1 - v0) / 2 / halfH) / perPx;
    if (best && radius >= best.radius) continue;
    const u = (u0 + u1) / 2, v = (v0 + v1) / 2;
    best = { radius, azimuth: a, target: new THREE.Vector3(u * c + v * s, CENTER.y, -u * s + v * c) };
  }
  return best;
}

// ── エリア・列・席の位置からカメラの置き場所を決める ──
function trackSideAzimuth(section) {
  return Math.atan2(-section.v[0], -section.v[1]); // コース側（-v）から見る
}
function sectionCenter(section) {
  const r = Math.floor(section.rows / 2);
  const p = seatPosition(section, r, Math.floor(section.rowSeats[r] / 2));
  return new THREE.Vector3(p.x, p.y, p.z);
}
// スタンド全体を上空から収める視点（中心・距離・コース側の方位）
function standFrame(stand) {
  const b = new THREE.Box3();
  const v = new THREE.Vector3();
  let ax = 0, az = 0, top = 0;
  for (const s of stand.sections) {
    for (const [x, z] of s.footprint) b.expandByPoint(v.set(x, 0, z));
    ax -= s.v[0]; az -= s.v[1];
    top += Math.max(...s.rowTops.flat());
  }
  const target = b.getCenter(new THREE.Vector3());
  target.y = top / stand.sections.length;
  const size = b.getSize(new THREE.Vector3());
  const diag = Math.hypot(size.x, size.z);
  // エリアの向きがそろっていれば、コース側が画面の下に来るように回す
  const aligned = Math.hypot(ax, az) / stand.sections.length > 0.3;
  return {
    target,
    radius: THREE.MathUtils.clamp(diag * 1.9 * (MOBILE() ? 1.4 : 1), 110, 1800),
    azimuth: aligned ? Math.atan2(ax, az) : undefined,
  };
}

// ── 手順ごとの表示 ──
const STEP_ORDER = ["map", "area", "stand", "row", "checkout"];
function renderSteps(step) {
  document.body.dataset.step = step;
  const panelOpen = ["map", "area", "stand", "row"].includes(step);
  const shift = panelOpen ? panelShift() : { x: 0, y: 0 };
  world.setViewShift(shift.x, shift.y);
  const current = step === "seat" ? "row" : step === "done" ? "checkout" : step;
  const ci = STEP_ORDER.indexOf(current);
  document.querySelectorAll(".steps li").forEach((li, i) => {
    li.classList.toggle("is-current", i === ci);
    li.classList.toggle("is-done", ci > i);
    if (i === ci) li.setAttribute("aria-current", "step"); else li.removeAttribute("aria-current");
  });
}

function renderCartCount() {
  const n = store.getState().cart.length;
  const btn = document.querySelector(".cart-btn");
  btn.querySelector(".cart-count").textContent = n;
  btn.classList.toggle("has-items", n > 0);
}

function current() {
  const st = store.getState();
  const stand = standById.get(st.standId);
  const section = stand?.sections.find((s) => s.id === st.sectionId);
  return { st, stand, section };
}

function paintScene() {
  const { st, stand, section } = current();
  if (st.step === "map" || st.step === "hero" || st.step === "drive") {
    stands.paint((u) => (u.standId === hover.standId ? "hover" : "normal"));
    return;
  }
  if (st.step === "area") {
    stands.paint((u) => {
      if (u.standId !== st.standId) return u.standId === hover.standId ? "hover" : "dim";
      return u.sectionId === hover.sectionId ? "active" : "normal";
    });
    seats.paint((sec, r, s) => (store.inCart(sec.id, r, s) ? "mine" : sec.id === hover.sectionId ? "pick" : null));
    return;
  }
  stands.paint((u) => (u.standId === st.standId ? "normal" : "dim"));
  if (!stand) return;
  seats.paint((sec, r, s) => {
    if (store.inCart(sec.id, r, s)) return "mine";
    // 席からの眺めでは空席・売り切れの区別はせず、景色として（実際の座席の色で）見せる。ほかのエリアも同じ
    if (st.step === "seat") return sec.id === section.id && s === st.seat && r === st.row ? "selected" : "real";
    if (sec.id !== section.id) return "dim";
    const sold = isSold(sec, r, s);
    if (st.step === "stand") return r === hover.row && !sold ? "hover" : null;
    if (r !== st.row) return "dim";
    if (sold) return null;
    return s === hover.seat ? "hover" : "pick";
  });
}

const MOTION_REDUCED = () => window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

function renderPanel() {
  const { st, stand, section } = current();
  if (st.step === "map") panel.innerHTML = mapPanel(data.stands, routeSummary);
  else if (["area", "stand", "row"].includes(st.step)) {
    const keep = panel.querySelector(".ticket-body")?.scrollTop ?? 0;
    panel.innerHTML = ticketPanel(stand, section, st);
    const body = panel.querySelector(".ticket-body");
    if (body) body.scrollTop = keep;
  }
  // 場所の一覧に来たとき・スタンドを選んだときだけ、中身を上から順にふわっと出す（同じ画面の描き直しでは動かさない）
  if (st.step === "map" || stand) staggerIn(panel, st.step === "map" ? "map" : `ticket:${stand.id}`);
  else staggerIn(panel, null);
}

// ── 席までの行き方 ──
// スタンド一覧の1行（データの無いスタンドは null）。中身は変わらないので1回だけ作る
const summaryCache = new Map();
function routeSummary(standId) {
  if (!data.seatGuides) return null;
  if (!summaryCache.has(standId)) summaryCache.set(standId, guideSummary(data.seatGuides, standId));
  return summaryCache.get(standId);
}

// いまの席・ゲートの行き方（guide.js の toGuide）と、線に描くルート（ゲート → 席）
function currentGuide() {
  const { st, stand } = current();
  const guide = data.seatGuides && stand
    ? toGuide(data.seatGuides, data.routes, stand.id, st.gate ?? undefined, { groundHeight: data.groundHeight }) : null;
  return { guide, route: guide?.route ?? null };
}

function renderGuide() {
  const el = document.getElementById("hud-guide");
  const st = store.getState();
  el.hidden = st.step !== "seat" || !data.seatGuides;
  if (el.hidden) return;
  const { guide, route } = currentGuide();
  const keep = el.scrollTop;
  el.classList.toggle("is-collapsed", !!st.guideHidden);
  el.innerHTML = guideCard(guide, st, !!routeFrame(route, data.groundHeight));
  el.scrollTop = keep;
}

// ルート線の出し入れ（状態 → 3D）。席からの眺めの画面で routeView のときだけ
// 上空から見ているあいだは、右の行き方のカードと下の席のカードに線が隠れないように、画面の中心をずらす
function syncRouteLine(st, prev) {
  const on = st.step === "seat" && st.routeView;
  const wasOn = prev.step === "seat" && prev.routeView;
  // 線と札は、出し始め・ゲートや席・表示する施設が変わったときだけ作り直す（ほかの状態の変化では触らない）
  const changed = on !== wasOn || st.gate !== prev.gate || st.standId !== prev.standId || st.facilityOff !== prev.facilityOff;
  if (on && changed) {
    const { guide, route } = currentGuide();
    routeLine.show(route);
    const types = FACILITY_TYPES.filter((t) => !(st.facilityOff ?? []).includes(t));
    const pins = guide ? facilityPins(data.facilities, data.seatGuides, route, guide.seatId, types) : [];
    facilityLayer.show(pins, types.includes("nursing") && guide ? nursingNotice(data.facilities, guide.seatId) : null);
  } else if (!on && wasOn) {
    routeLine.hide();
    facilityLayer.hide();
  }
  if (st.step === "seat" && (st.routeView !== prev.routeView || st.step !== prev.step)) {
    shiftForRoute(st.routeView);
  }
}
function shiftForRoute(on) {
  if (!on) world.setViewShift(0, 0);
  else if (MOBILE()) world.setViewShift(0, -window.innerHeight * 0.2);   // スマホは上半分が行き方のカードなので、下へずらす
  else if (LANDSCAPE()) world.setViewShift(panelShift().x, -20);
  else world.setViewShift(190, 110);
}

// スマホを縦横に回したとき：パネルの場所が変わるので、画面の中心と、上からの地図・トップの高さを合わせ直す
function relayout() {
  const st = store.getState();
  if (playingShot) return;
  if (st.step === "seat") shiftForRoute(st.routeView);
  else renderSteps(st.step);
  if (st.step === "map") goMap({ fromHero: true });
  else if (st.step === "hero" && rig.mode === "drift") rig.setDrift(CENTER, topRadius());
}
landscapePhone.addEventListener("change", relayout);

// 押した札（ゲート・席の入口・施設）の場所へ寄る。ルートの線が見える斜め上から
function flyToPin(pos) {
  if (!store.getState().routeView) return;
  const target = new THREE.Vector3(pos.x, data.groundHeight(pos.x, pos.z), pos.z);
  rig.flyToOrbit({ target, radius: 90, polar: 0.95, drone: true, limits: { maxPolar: 1.3, minDistance: 25, maxDistance: 3500 } });
}

// ルート全体が見える上空へ
function flyToRoute() {
  const f = routeFrame(currentGuide().route, data.groundHeight);
  if (!f) return false;
  rig.flyToOrbit({ target: f.target, radius: f.radius * (MOBILE() ? 1.9 : 1), polar: 0.45, drone: true, limits: { maxPolar: 1.1, minDistance: 60, maxDistance: 3500 } });
  return true;
}

function renderHud() {
  const { st, stand, section } = current();
  if (st.step !== "seat") return;
  const label = seatLabel(stand, section, st.row, st.seat);
  const day = store.DAYS.find((d) => d.id === st.day);
  document.getElementById("hud-place").textContent = `${label.stand}　${label.area}　${stand.corner}付近`;
  document.getElementById("hud-seat").innerHTML =
    `${stand.id}<span></span>${label.row}<span>列</span>${label.seat}<span>番</span>`;
  const added = store.inCart(section.id, st.row, st.seat);
  document.getElementById("hud-meta").textContent =
    `${store.ticketLabel(st.ticketType)}チケット　¥${yen(store.ticketPrice(stand))}（${day.label}）${added ? "　カートに入っています" : ""}`;
  document.querySelector(".hud-actions").innerHTML = added
    ? `<button class="btn" type="button" data-action="back-to-row">ほかの席も見る</button>
       <button class="btn btn-primary" type="button" data-action="open-cart">予約に進む</button>`
    : `<button class="btn btn-primary" type="button" data-action="add-to-cart">この席をカートに入れる</button>`;
}

store.subscribe((st, prev) => {
  if (st.step !== prev.step) renderSteps(st.step);
  // 上から席を選ぶあいだは、選んだスタンドの屋根を外す（席に座ったら戻す）
  structures.hideRoof(["area", "stand", "row"].includes(st.step) ? st.standId : null);
  models.hideRoof(["area", "stand", "row"].includes(st.step) ? st.standId : null);
  world.invalidate();   // 屋根の有無などで影・陰が変わるので描き直す
  if (st.cart !== prev.cart) renderCartCount();
  renderPanel();
  renderHud();
  renderGuide();
  syncRouteLine(st, prev);
  document.body.classList.toggle("route-view", st.step === "seat" && !!st.routeView);   // ルート案内のあいだはチケットのカードを消す
  paintScene();
});

// ── カメラワーク（look.json の shots） ──
// 席の目の位置と、そこから見るコースの点（席を選んだときと同じ決め方）
function seatEye(section, row, seat) {
  const e = eyePosition(section, row, seat);
  const near = track.path.nearest(e.x, e.z);
  return { eye: new THREE.Vector3(e.x, e.y, e.z), lookAt: new THREE.Vector3(near.point[0], near.point[1] + 1, near.point[2]) };
}
// shots の席（売り切れなら同じ列の近い空席）
function shotSeat(shot) {
  const sd = shot?.seat;
  const hitSec = sd && data.sectionIndex.get(sd.section);
  if (!hitSec) return null;
  const { stand, section } = hitSec;
  const row = Math.min(sd.row, section.rows - 1);
  const n = section.rowSeats[row];
  for (let d = 0; d < n; d++) {
    for (const s of [sd.seat + d, sd.seat - d]) {
      if (s >= 0 && s < n && !isSold(section, row, s)) return { stand, section, row, seat: s, ticket: sd.ticket ?? "adult" };
    }
  }
  return null;
}
// キーの "current"・"seat" を実際の値にして、曲線を作る
function shotPath(name) {
  const shot = look.shots[name];
  if (!shot?.keys?.length) return null;
  const cam = world.camera;
  const seat = shotSeat(shot);
  const end = seat && seatEye(seat.section, seat.row, seat.seat);
  const v = (x, which) => {
    if (x === "current") return which === "pos" ? cam.position.clone() : rig.controls.target.clone();
    if (x === "seat") return which === "pos" ? end.eye.clone() : end.lookAt.clone();
    return new THREE.Vector3(...x);
  };
  const fov = (lens) => (lens === "current" ? cam.fov : lens === "seat" ? 55 : lensToFov(lens, cam.aspect));
  const keys = shot.keys.map((k) => ({ t: k.t, pos: v(k.pos, "pos"), target: v(k.target, "target"), fov: fov(k.lens) }));
  return Object.assign(createShotPath(keys), { seat, end, duration: shot.duration ?? 6 });
}

// オープニング：真上から、決めた席の目線まで一続きのカメラワークで降りる。着いたら「席からの眺め」の画面
let playingShot = false;
async function playOpening(name = "opening") {
  if (playingShot || rig.mode === "flying") return;
  const path = shotPath(name);
  if (!path?.seat) return;
  const { stand, section, row, seat, ticket } = path.seat;
  playingShot = true;
  closeModal();
  viewed = null;
  hover.standId = null; hover.sectionId = null; hover.row = null; hover.seat = null;
  document.body.classList.add("is-shot");   // 飛んでいるあいだは文字を消して、景色だけ見せる
  seats.show(stand);
  stands.hideSeatRows(stand.id);
  labels.showSections(stand);
  paintScene();
  await rig.playShot(path, { duration: path.duration, end: { ...path.end, fov: 55 } });
  const gate = data.seatGuides ? defaultGate(data.seatGuides, stand.id) : null;
  store.update({ step: "seat", ticketType: ticket, standId: stand.id, sectionId: section.id, row, seat, gate, guideTab: "go", routeView: false, guideHidden: MOBILE() || LANDSCAPE() || store.getState().guideHidden });
  document.body.classList.remove("is-shot");
  playingShot = false;
}

// ── 手順の移動 ──
// いまカメラが寄っている場所（エリア全体なら row: null）。同じ場所をもう一度選んだときはカメラを動かさない
let viewed = null;

function goHero() {
  closeModal();
  drive.stop();
  viewed = null;
  store.update({ step: "hero", ticketType: null, standId: null, sectionId: null, row: null, seat: null });
  seats.clear();
  stands.hideSeatRows(null);
  labels.showSections(null);
  rig.flyToOrbit({ target: CENTER, radius: topRadius(), polar: 0.0001, azimuth: 0.35, duration: 1.0 })
    .then(() => rig.setDrift(CENTER, topRadius()));
}

// 走行モードへ
function goDrive() {
  closeModal();
  viewed = null;
  hover.standId = null; hover.sectionId = null; hover.row = null; hover.seat = null;
  tooltip.hidden = true;
  store.update({ step: "drive", ticketType: null, standId: null, sectionId: null, row: null, seat: null });
  seats.clear();
  stands.hideSeatRows(null);
  labels.showSections(null);
  drive.start();
}

function goMap({ fromHero = false } = {}) {
  closeModal();
  viewed = null;
  hover.sectionId = null;
  store.update({ step: "map", ticketType: null, standId: null, sectionId: null, row: null, seat: null });
  seats.clear();
  stands.hideSeatRows(null);
  labels.showSections(null);
  // 地図もトップと同じ真上からの視点。トップからはカメラを動かさず（右パネルが出る分だけ中心がすっとずれる）、
  // スタンドから戻るときはドローンで真上の高さへ戻る
  const frame = MOBILE() || LANDSCAPE() ? mobileMapFrame() : { target: CENTER, radius: topRadius(), azimuth: rig.spherical.azimuth };
  rig.flyToOrbit({
    ...frame,
    polar: 0.0001,
    duration: fromHero ? 0.6 : undefined,
    drone: !fromHero,
    limits: { maxPolar: 0.8, minDistance: 350, maxDistance: 7000 },
  });
}

// 場所（スタンド）を選ぶ → そのスタンドの上空からエリアを選ぶ
function pickStand(standId) {
  const stand = standById.get(standId);
  if (!stand) return;
  viewed = null;
  hover.standId = null; hover.sectionId = null; hover.row = null; hover.seat = null;
  labels.setHover(null);
  seats.show(stand);
  stands.hideSeatRows(stand.id);
  labels.showSections(stand);
  const same = store.getState().standId === stand.id;   // 同じ場所の選び直しなら、選んだチケットは残す
  store.update({ step: "area", standId: stand.id, ticketType: same ? store.getState().ticketType : null, sectionId: null, row: null, seat: null });
  const f = standFrame(stand);
  rig.flyToOrbit({
    target: f.target,
    radius: f.radius,
    polar: 0.3,
    azimuth: f.azimuth,
    drone: true,
    limits: { maxPolar: 1.0, minDistance: 30, maxDistance: 3000 },
  });
}

// エリアを選ぶ → そのエリアにズームインして列を選ぶ
function pickArea(sectionId) {
  const { stand } = current();
  const section = stand?.sections.find((s) => s.id === sectionId);
  if (!section || availableInSection(section) === 0) return false;
  hover.sectionId = null; hover.row = null; hover.seat = null;
  labels.setSectionHover(null);
  store.update({ step: "stand", sectionId: section.id, row: null, seat: null });
  showArea(section);
  return true;
}

// エリア全体を収める距離
function areaRadius(section) {
  const { width, depth } = sectionSize(section);
  return THREE.MathUtils.clamp(Math.max(width, depth * 1.3) * 1.5, 40, 120) * (MOBILE() ? 1.35 : 1);
}

// 列を収める視点：列の中心を、エリアと同じコース側の斜め上から、列の幅が画面に入る距離で見る
function rowFrame(section, row) {
  const n = section.rowSeats[row];
  const first = seatPosition(section, row, 0);
  const last = seatPosition(section, row, Math.max(0, n - 1));
  const target = new THREE.Vector3(
    (first.x + last.x) / 2,
    (first.y + last.y) / 2,
    (first.z + last.z) / 2,
  );
  const width = n * getSeatSpec().seatPitch;
  // 右のパネルで画面の一部が隠れる分も見込んで、幅の1.3倍の距離。エリア全体より寄った位置に収める
  const radius = Math.min(
    THREE.MathUtils.clamp(width * 1.3, 12, 90) * (MOBILE() ? 1.6 : 1),
    areaRadius(section) * 0.75,
  );
  return { target, radius, polar: 0.9, azimuth: trackSideAzimuth(section) };
}

// エリアを斜め上（コース側）から見る視点。すでに寄っていれば動かさない
function showArea(section) {
  if (viewed?.sectionId === section.id && viewed.row == null) return;
  viewed = { sectionId: section.id, row: null };
  rig.flyToOrbit({
    target: sectionCenter(section),
    radius: areaRadius(section),
    polar: 0.8,
    azimuth: trackSideAzimuth(section),
    drone: true,
    limits: { maxPolar: 1.5, minDistance: 6, maxDistance: 900 },
  });
}

// 選んだ列にズームインする。すでにその列に寄っていれば動かさない
function showRow(section, row) {
  if (viewed?.sectionId === section.id && viewed.row === row) return;
  viewed = { sectionId: section.id, row };
  const f = rowFrame(section, row);
  rig.flyToOrbit({
    ...f,
    drone: true,
    limits: { maxPolar: 1.5, minDistance: 4, maxDistance: 900 },
  });
}

// 列を選ぶ → その列にズームインして席を選ぶ（席を選んだら席へ移動する）
function pickRow(row) {
  const { section } = current();
  hover.row = null; hover.seat = null;
  store.update({ step: "row", row, seat: null });
  showRow(section, row);
}

// チケットを選ぶ（カードが開き、その中でエリア → 列 → 席を選ぶ）
function pickTicket(id) {
  store.update({ ticketType: id });
}

// 席が決まったとき、パネルのチケットが席からの眺めの画面（HUD）の位置へ浮かんで飛ぶ
function flyTicket(fromRect) {
  const hud = document.querySelector(".hud-card");
  if (!fromRect || !hud || MOTION_REDUCED()) return;
  const to = hud.getBoundingClientRect();
  if (!to.width) return;
  const ghost = hud.cloneNode(true);
  ghost.removeAttribute("id");
  ghost.classList.add("ticket-fly");
  Object.assign(ghost.style, { left: `${to.left}px`, top: `${to.top}px`, width: `${to.width}px`, height: `${to.height}px`, transformOrigin: "0 0" });
  document.body.appendChild(ghost);
  hud.classList.add("is-landing");
  const k = fromRect.width / to.width;
  const dx = fromRect.left - to.left, dy = fromRect.top - to.top;
  const from = `translate(${dx}px, ${dy}px) scale(${k})`;
  const lift = `translate(${dx * 0.7}px, ${dy * 0.7 - 70}px) scale(${(k + 1) / 2 * 1.04}) rotate(-3deg)`;
  const anim = ghost.animate(
    [
      { transform: from, opacity: 0.95, offset: 0 },
      { transform: lift, opacity: 1, offset: 0.35 },
      { transform: "translate(0,0) scale(1)", opacity: 1, offset: 1 },
    ],
    { duration: 1000, easing: "cubic-bezier(.2,.8,.2,1)", fill: "both" },
  );
  const done = () => { hud.classList.remove("is-landing"); ghost.remove(); };
  anim.finished.then(done, done);
}

function pickSeat(seat) {
  const { section } = current();
  const st = store.getState();
  if (isSold(section, st.row, seat)) return;
  const fromRect = document.querySelector(".ticket.is-active")?.getBoundingClientRect();
  hover.seat = null;
  tooltip.hidden = true;
  viewed = null;
  const gate = data.seatGuides ? defaultGate(data.seatGuides, st.standId) : null;
  // スマホでは行き方のカードを畳んで始める（開いたままだと、席からの眺めの上半分が隠れる）
  store.update({ step: "seat", seat, gate, guideTab: "go", routeView: false, guideHidden: MOBILE() || LANDSCAPE() || st.guideHidden });
  flyTicket(fromRect);
  flyToSeat();
}

// 選んだ席の目の位置へ（席を選んだとき・ルートの上空から戻るとき）
function flyToSeat() {
  const { st, section } = current();
  const seat = st.seat;
  const e = eyePosition(section, st.row, seat);
  const eye = new THREE.Vector3(e.x, e.y, e.z);
  // 一番近いコースの地点を見る
  const near = track.path.nearest(e.x, e.z);
  const lookAt = new THREE.Vector3(near.point[0], near.point[1] + 1, near.point[2]);
  rig.flyToEye({ eye, lookAt });
}

function backToRow() {
  const st = store.getState();
  if (st.row == null) return;
  pickRow(st.row);
}

function setSectionHover(id) {
  if (hover.sectionId === id) return;
  hover.sectionId = id;
  labels.setSectionHover(id);
  document.querySelectorAll(".area-list button").forEach((b) => b.classList.toggle("is-hover", b.dataset.section === id));
  paintScene();
}

function setStandHover(id) {
  if (hover.standId === id) return;
  hover.standId = id;
  labels.setHover(id);
  document.querySelectorAll(".stand-list button").forEach((b) => b.classList.toggle("is-hover", b.dataset.stand === id));
  paintScene();
}

// ── クリック・ホバー（3D） ──
const ray = new THREE.Raycaster();
const ndc = new THREE.Vector2();
let down = null;
let touches = 0;   // 触っている指の数

function hit(e, objects) {
  ndc.set((e.clientX / window.innerWidth) * 2 - 1, -(e.clientY / window.innerHeight) * 2 + 1);
  ray.setFromCamera(ndc, world.camera);
  return ray.intersectObjects(objects, false)[0];
}

// エリアを選ぶ手順で、マウスの下にあるエリア（または別のスタンド）
function areaHit(e, st) {
  const h = hit(e, [...stands.meshes, ...seats.meshes()]);
  if (!h) return {};
  const u = h.object.userData;
  if (u.section) return { section: u.section };
  if (u.standId === st.standId) return { section: standById.get(u.standId).sections.find((s) => s.id === u.sectionId) };
  return { otherStand: u.standId };
}

function showTip(e, text) {
  if (!text) { tooltip.hidden = true; return; }
  tooltip.hidden = false;
  tooltip.textContent = text;
  tooltip.style.left = `${e.clientX}px`;
  tooltip.style.top = `${e.clientY}px`;
}

canvas.addEventListener("pointerdown", (e) => {
  touches++;
  down = touches === 1 ? { x: e.clientX, y: e.clientY } : null;   // 2本指（ズーム・移動）は、席やスタンドを選んだことにしない
});
for (const ev of ["pointerup", "pointercancel"]) window.addEventListener(ev, () => { touches = Math.max(0, touches - 1); }, true);
canvas.addEventListener("pointerleave", () => { tooltip.hidden = true; });

canvas.addEventListener("pointermove", (e) => {
  if (rig.mode === "flying" || e.buttons) return;
  const { st, stand, section } = current();
  if (st.step === "map") {
    const h = hit(e, stands.meshes);
    const id = h?.object.userData.standId ?? null;
    setStandHover(id);
    const s = standById.get(id);
    showTip(e, s && `${s.name}　${s.corner}付近　¥${yen(store.priceFor(s))}`);
  } else if (st.step === "area") {
    const a = areaHit(e, st);
    setSectionHover(a.section?.id ?? null);
    setStandHover(a.otherStand ?? null);
    if (a.section) {
      const n = availableInSection(a.section);
      showTip(e, `${a.section.label}　${a.section.rows}列　${n === 0 ? "売り切れ" : `空席 ${yen(n)}`}`);
    } else if (a.otherStand) {
      showTip(e, `${standById.get(a.otherStand).name}に切り替える`);
    } else showTip(e, null);
  } else if (st.step === "stand" || st.step === "row") {
    const h = hit(e, seats.meshes());
    if (!h) { showTip(e, null); if (hover.row !== null || hover.seat !== null) { hover.row = null; hover.seat = null; paintScene(); } return; }
    const d = seats.decode(h);
    if (d.section.id !== section.id) { showTip(e, `${d.section.label}に切り替える`); return; }
    if (st.step === "stand") {
      if (hover.row !== d.row) { hover.row = d.row; paintScene(); }
      showTip(e, `${d.row + 1}列`);
    } else {
      if (hover.seat !== d.seat || d.row !== st.row) { hover.seat = d.row === st.row ? d.seat : null; paintScene(); }
      const sold = isSold(section, d.row, d.seat);
      showTip(e, d.row === st.row ? `${d.row + 1}列 ${d.seat + 1}番${sold ? "　売り切れ" : ""}` : `${d.row + 1}列に移る`);
    }
  }
});

canvas.addEventListener("pointerup", (e) => {
  if (!down || Math.hypot(e.clientX - down.x, e.clientY - down.y) > (e.pointerType === "touch" ? 12 : 6) || rig.mode === "flying") return;
  const { st, section } = current();
  if (st.step === "map") {
    const h = hit(e, stands.meshes);
    if (h) pickStand(h.object.userData.standId);
  } else if (st.step === "area") {
    const a = areaHit(e, st);
    tooltip.hidden = true;
    if (a.section && availableInSection(a.section) > 0) pickArea(a.section.id);
    else if (a.otherStand) pickStand(a.otherStand);
  } else if (st.step === "stand" || st.step === "row") {
    const h = hit(e, seats.meshes());
    if (!h) return;
    const d = seats.decode(h);
    if (d.section.id !== section.id) {
      if (pickArea(d.section.id)) pickRow(d.row);
    } else if (st.step === "stand" || d.row !== st.row) {
      pickRow(d.row);
    } else {
      pickSeat(d.seat);
    }
  }
});

// ── トップの案内 ──
// 下へ送るほど：上のバーが夜の色に、トップの文字は上へ抜け、背景の3Dは真上から斜め上空へ傾く（rig.setDriftTilt）
// 白い模型のページ（web/web/index.html）にはトップの案内が無いので、そのときは何もしない
const landing = document.getElementById("landing");
let smooth = { to(el) { el?.scrollIntoView({ behavior: "smooth" }); }, reset() {} };
if (landing) {
  const heroEl = landing.querySelector(".hero");
  const tiltLook = () => (MOBILE() ? look.motion.mobile : look.motion.tilt);
  let heroP = -1;
  drawCourse(document.getElementById("lp-course-map"), data);
  // 下の案内（透けない板）が画面いっぱいになったら、後ろの3Dは描かない
  const bodyEl = landing.querySelector(".lp-body");
  const cover = (y) => world.setCovered(store.getState().step === "hero" && y >= bodyEl.offsetTop);
  store.subscribe(() => cover(landing.scrollTop));
  smooth = createSmoothScroll(landing, {
    follow: look.motion.scrollFollow,
    onScroll(y) {
      document.body.classList.toggle("landing-scrolled", y > 40);
      cover(y);
      const p = Math.min(1, y / Math.max(1, heroEl.offsetHeight));
      if (Math.abs(p - heroP) < 0.002) return;
      heroP = p;
      heroEl.style.setProperty("--hp", p.toFixed(3));
      if (store.getState().step === "hero") rig.setDriftTilt(p, tiltLook());
    },
  });
  const stat = document.getElementById("stat-stands");
  if (stat) { stat.dataset.count = data.stands.length; stat.textContent = data.stands.length; }
  observeReveals(landing);
  observeCounters(landing);
  pauseOffscreen(landing.querySelectorAll(".lp-marquee"), landing);
  mountMood(landing.querySelector(".lp-mood"), look.mood);
}
magnetize(".magnetic");

// ── ボタン（data-action） ──
document.addEventListener("click", (e) => {
  const el = e.target.closest("[data-action]");
  if (!el || el.dataset.action === "day") return;
  const a = el.dataset.action;
  if (playingShot) return;
  if (a === "home") { e.preventDefault(); goHero(); }
  else if (a === "opening") playOpening();
  else if (a === "drive") { smooth.reset(); goDrive(); }
  else if (a === "scroll-down") { e.preventDefault(); smooth.to(document.querySelector(el.getAttribute("href"))); }
  else if (a === "start") { smooth.reset(); goMap({ fromHero: true }); }
  else if (a === "pick-stand") { if (store.getState().step === "hero") smooth.reset(); pickStand(el.dataset.stand); }
  else if (a === "pick-ticket") pickTicket(el.dataset.ticket);
  else if (a === "pick-section") pickArea(el.dataset.section);
  else if (a === "pick-row") pickRow(Number(el.dataset.row));
  else if (a === "pick-seat") pickSeat(Number(el.dataset.seat));
  else if (a === "back-to-map") goMap();
  else if (a === "back-to-area") { const { stand } = current(); pickStand(stand.id); }
  else if (a === "back-to-stand") { const { section } = current(); pickArea(section.id); }
  else if (a === "back-to-row") backToRow();
  else if (a === "add-to-cart") {
    const { st, stand, section } = current();
    const err = store.addToCart(stand, section.id, st.row, st.seat);
    if (err) document.getElementById("hud-meta").textContent = err;
  }
  else if (a === "toggle-guide") store.update({ guideHidden: !store.getState().guideHidden });
  else if (a === "guide-tab") store.update({ guideTab: el.dataset.tab });
  else if (a === "pick-gate") {
    store.update({ gate: el.dataset.gate });
    if (store.getState().routeView && !flyToRoute()) store.update({ routeView: false });
  }
  else if (a === "toggle-facility") {
    const off = new Set(store.getState().facilityOff ?? []);
    if (off.has(el.dataset.type)) off.delete(el.dataset.type); else off.add(el.dataset.type);
    store.update({ facilityOff: [...off] });
  }
  else if (a === "toggle-route") {
    if (store.getState().routeView) { store.update({ routeView: false }); flyToSeat(); }
    else if (flyToRoute()) store.update({ routeView: true });
  }
  else if (a === "open-cart") openModal(cartHtml(data.sectionIndex));
  else if (a === "close") closeModal();
  else if (a === "close-and-map") goMap();
  else if (a === "remove") { store.removeFromCart(el.dataset.key); openModal(cartHtml(data.sectionIndex)); }
  else if (a === "confirm") {
    const name = document.getElementById("buyer")?.value.trim().replace(/[<>&"]/g, "") ?? "";
    openModal(doneHtml(data.sectionIndex, name));
  }
  else if (a === "finish") { store.update({ cart: [] }); goHero(); }
});

document.addEventListener("change", (e) => {
  if (e.target.dataset.action === "day") store.update({ day: e.target.value });
});

document.addEventListener("pointerover", (e) => {
  const b = e.target.closest?.(".stand-list button");
  if (b) setStandHover(b.dataset.stand);
  const ar = e.target.closest?.(".area-list button");
  if (ar && store.getState().step === "area") setSectionHover(ar.dataset.section);
  const r = e.target.closest?.(".row-list button");
  if (r && store.getState().step === "stand") { hover.row = Number(r.dataset.row); paintScene(); }
  const s = e.target.closest?.(".seat-strip button");
  if (s && store.getState().step === "row") { hover.seat = Number(s.dataset.seat); paintScene(); }
});

// ── 航空写真の下敷き ──
{
  const ctl = document.getElementById("photo-toggle");
  const on = document.getElementById("photo-on");
  const opacity = document.getElementById("photo-opacity");
  ctl.hidden = !photo.available;   // 写真を作っていなければ切り替えも出さない
  on.addEventListener("change", async () => {
    opacity.hidden = !on.checked;
    on.disabled = true;            // 初回は写真の読み込みを待つ
    await photo.setVisible(on.checked).catch(() => { on.checked = false; opacity.hidden = true; });
    on.disabled = false;
  });
  opacity.addEventListener("input", () => photo.setOpacity(Number(opacity.value)));
}

// ── 開始 ──
rig.setDrift(CENTER, topRadius());
renderSteps("hero");
paintScene();
// シェーダーを裏で組み立ててから最初のコマを描き、それが出てから「組み立てています」を消す
world.prepare().then(() => {
  const off = world.onRendered(() => {
    off();
    requestAnimationFrame(() => {
      document.getElementById("loading").classList.add("is-done");
      document.body.classList.add("is-ready");   // 幕が開くのに合わせて、トップの文字を順に出す（style.css の .intro）
    });
    // ?shots・?sheet・?check：見え方の確認（ui/review.js）
    if (REVIEWING) {
      runReview({
        world, rig, data, look, standById, shots: look.shots, shotPath,
        groups: [models.group, structures.group],
      });
    }
    // ?shot=opening：開いたらすぐカメラワークを再生する（発表の録画用）
    const autoShot = new URLSearchParams(location.search).get("shot");
    // ?drive：開いたらすぐ走行モードにする
    if (new URLSearchParams(location.search).has("drive") && !REVIEWING) goDrive();
    else if (autoShot && !REVIEWING) setTimeout(() => playOpening(autoShot), 800);
  });
});

// 動作確認用（ブラウザのコンソールから触れるように）
window.gridview = { surroundings, drive, store, rig, data, world, look, photo, models, stats, picker, routeLine, facilityLayer, pickStand, pickArea, pickRow, pickSeat, goMap, playOpening, shotPath };
