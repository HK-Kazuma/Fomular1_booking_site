// 起動と画面の切り替え（手順の状態 → カメラ・3D・パネルに反映）
import * as THREE from "three";
import { loadAssets } from "./data.js";
import { createWorld } from "./scene/world.js";
import { createTerrain } from "./scene/terrain.js";
import { createTrack } from "./scene/track.js";
import { createStands } from "./scene/stands.js";
import { createSeats } from "./scene/seats.js";
import { createCars } from "./scene/cars.js";
import { createRig } from "./camera/rig.js";
import { createLabels } from "./ui/labels.js";
import { mapPanel, standPanel, rowPanel, yen } from "./ui/panel.js";
import { openModal, closeModal, cartHtml, doneHtml } from "./ui/modal.js";
import { setSeatSpec, seatPosition, eyePosition, sectionSize, seatLabel } from "./booking/seatGeometry.js";
import { isSold } from "./booking/availability.js";
import * as store from "./booking/store.js";

const canvas = document.getElementById("stage");
const panel = document.getElementById("panel");
const tooltip = document.createElement("div");
tooltip.className = "tooltip";
tooltip.hidden = true;
document.body.appendChild(tooltip);

const data = await loadAssets();
setSeatSpec(data.scene.seatSpec);

// ── 3Dシーンを組み立てる ──
const world = createWorld(canvas);
world.scene.add(createTerrain(data));
const track = createTrack(data);
world.scene.add(track.group);
const stands = createStands(data);
world.scene.add(stands.group);
const seats = createSeats(world);
createCars(world, track.path);
const rig = createRig(world, canvas);

// 影とAOを「いま見ている場所・距離」に合わせる
const fwd = new THREE.Vector3();
world.onFrame(() => {
  const cam = world.camera;
  let focus, dist, nearDist;
  if (rig.mode === "orbit" || rig.mode === "drift" || (rig.mode === "flying" && !rig.toEye)) {
    focus = rig.controls.target;
    dist = cam.position.distanceTo(focus);
    nearDist = dist;
  } else {
    nearDist = 4;
    cam.getWorldDirection(fwd);
    dist = 70;
    focus = cam.position.clone().addScaledVector(fwd, dist);
  }
  world.setShadowFocus(focus, dist * 0.9);
  world.setAoScale(dist);
  // 手前の描画範囲（near）を距離に合わせる。遠くから見るときに路面と地面がちらつかないように
  const near = THREE.MathUtils.clamp(nearDist * 0.04, 0.15, 80);
  if (Math.abs(cam.near - near) > near * 0.05) { cam.near = near; cam.updateProjectionMatrix(); }
});

// 地図の中心（コース全体の真ん中）
const box = new THREE.Box3();
for (const p of data.scene.track.points) box.expandByPoint(new THREE.Vector3(p[0], p[1], p[2]));
const CENTER = box.getCenter(new THREE.Vector3());
const TOP_RADIUS = window.innerWidth < 760 ? 4200 : 2900;

const standById = new Map(data.stands.map((s) => [s.id, s]));
const hover = { standId: null, row: null, seat: null };

const labels = createLabels(world, data.stands, data.groundHeight, (id) => pickStand(id), (id) => setStandHover(id));

// ── エリア・列・席の位置からカメラの置き場所を決める ──
function trackSideAzimuth(section) {
  return Math.atan2(-section.v[0], -section.v[1]); // コース側（-v）から見る
}
function sectionCenter(section) {
  const p = seatPosition(section, Math.floor(section.rows / 2), Math.floor(section.seatsPerRow / 2));
  return new THREE.Vector3(p.x, p.y, p.z);
}

// ── 手順ごとの表示 ──
const STEP_ORDER = ["map", "stand", "row", "checkout"];
function renderSteps(step) {
  document.body.dataset.step = step;
  const panelOpen = ["map", "stand", "row"].includes(step);
  const mobile = window.innerWidth <= 760;
  world.setViewShift(panelOpen && !mobile ? 200 : 0, panelOpen && mobile ? window.innerHeight * 0.22 : 0);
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
  if (st.step === "map" || st.step === "hero") {
    stands.paint((u) => (u.standId === hover.standId ? "hover" : "normal"));
    return;
  }
  stands.paint((u) => (u.standId === st.standId ? "normal" : "dim"));
  if (!stand) return;
  seats.paint((sec, r, s) => {
    if (store.inCart(sec.id, r, s)) return "mine";
    if (sec.id !== section.id) return "dim";
    const sold = isSold(sec, r, s);
    if (st.step === "stand") return r === hover.row && !sold ? "hover" : null;
    // 席からの眺めでは空席・売り切れの区別はせず、景色として見せる
    if (st.step === "seat") return s === st.seat && r === st.row ? "selected" : "free";
    if (r !== st.row) return "dim";
    if (sold) return null;
    return s === hover.seat ? "hover" : "pick";
  });
}

function renderPanel() {
  const { st, stand, section } = current();
  if (st.step === "map") panel.innerHTML = mapPanel(data.stands);
  else if (st.step === "stand") panel.innerHTML = standPanel(stand, section);
  else if (st.step === "row") panel.innerHTML = rowPanel(stand, section, st.row);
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
    `¥${yen(store.priceFor(stand))}（${day.label}）${added ? "　カートに入っています" : ""}`;
  document.querySelector(".hud-actions").innerHTML = added
    ? `<button class="btn" type="button" data-action="back-to-row">ほかの席も見る</button>
       <button class="btn btn-primary" type="button" data-action="open-cart">予約に進む</button>`
    : `<button class="btn btn-primary" type="button" data-action="add-to-cart">この席をカートに入れる</button>`;
}

store.subscribe((st, prev) => {
  if (st.step !== prev.step) renderSteps(st.step);
  if (st.cart !== prev.cart) renderCartCount();
  renderPanel();
  renderHud();
  paintScene();
});

// ── 手順の移動 ──
function goHero() {
  closeModal();
  store.update({ step: "hero", standId: null, sectionId: null, row: null, seat: null });
  seats.clear();
  rig.flyToOrbit({ target: CENTER, radius: TOP_RADIUS, polar: 0.0001, azimuth: 0.35, duration: 1.6 })
    .then(() => rig.setDrift(CENTER, TOP_RADIUS));
}

function goMap({ fromHero = false } = {}) {
  closeModal();
  store.update({ step: "map", row: null, seat: null });
  seats.clear();
  // トップの真上視点から、一度大きく傾けて立体感を見せ、少し傾いた地図の視点に落ち着く
  const sph = rig.spherical;
  rig.flyToOrbit({
    target: CENTER,
    radius: TOP_RADIUS * (window.innerWidth <= 760 ? 1.55 : 1.12),
    polar: 0.28,
    azimuth: fromHero ? sph.azimuth - 0.55 : sph.azimuth,
    bump: fromHero ? 0.75 : 0,
    duration: fromHero ? 3.0 : 1.6,
    limits: { maxPolar: 0.8, minDistance: 350, maxDistance: 7000 },
  });
}

function pickStand(standId, sectionId) {
  const stand = standById.get(standId);
  if (!stand) return;
  const section = stand.sections.find((s) => s.id === sectionId) ?? stand.sections[Math.floor(stand.sections.length / 2)];
  hover.standId = null; hover.row = null;
  labels.setHover(null);
  seats.show(stand);
  store.update({ step: "stand", standId: stand.id, sectionId: section.id, row: null, seat: null });
  const { width } = sectionSize(section);
  rig.flyToOrbit({
    target: sectionCenter(section),
    radius: THREE.MathUtils.clamp(width * 1.6, 55, 160),
    polar: 1.08,
    azimuth: trackSideAzimuth(section),
    duration: 2.0,
    limits: { maxPolar: 1.5, minDistance: 12, maxDistance: 900 },
  });
}

function pickRow(row) {
  const { section } = current();
  hover.row = null; hover.seat = null;
  store.update({ step: "row", row, seat: null });
  const p = seatPosition(section, row, Math.floor(section.seatsPerRow / 2));
  const { width } = sectionSize(section);
  rig.flyToOrbit({
    target: new THREE.Vector3(p.x, p.y + 0.6, p.z),
    radius: THREE.MathUtils.clamp(width * 1.8, 38, 85),
    polar: 1.05,
    azimuth: trackSideAzimuth(section),
    duration: 1.4,
    limits: { maxPolar: 1.5, minDistance: 6, maxDistance: 600 },
  });
}

function pickSeat(seat) {
  const { section } = current();
  const st = store.getState();
  if (isSold(section, st.row, seat)) return;
  hover.seat = null;
  tooltip.hidden = true;
  store.update({ step: "seat", seat });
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

function hit(e, objects) {
  ndc.set((e.clientX / window.innerWidth) * 2 - 1, -(e.clientY / window.innerHeight) * 2 + 1);
  ray.setFromCamera(ndc, world.camera);
  return ray.intersectObjects(objects, false)[0];
}

function showTip(e, text) {
  if (!text) { tooltip.hidden = true; return; }
  tooltip.hidden = false;
  tooltip.textContent = text;
  tooltip.style.left = `${e.clientX}px`;
  tooltip.style.top = `${e.clientY}px`;
}

canvas.addEventListener("pointerdown", (e) => { down = { x: e.clientX, y: e.clientY }; });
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
  if (!down || Math.hypot(e.clientX - down.x, e.clientY - down.y) > 6 || rig.mode === "flying") return;
  const { st, section } = current();
  if (st.step === "map") {
    const h = hit(e, stands.meshes);
    if (h) pickStand(h.object.userData.standId, h.object.userData.sectionId);
  } else if (st.step === "stand" || st.step === "row") {
    const h = hit(e, seats.meshes());
    if (!h) return;
    const d = seats.decode(h);
    if (d.section.id !== section.id) {
      store.update({ sectionId: d.section.id });
      pickRow(d.row);
    } else if (st.step === "stand" || d.row !== st.row) {
      pickRow(d.row);
    } else {
      pickSeat(d.seat);
    }
  }
});

// ── ボタン（data-action） ──
document.addEventListener("click", (e) => {
  const el = e.target.closest("[data-action]");
  if (!el || el.dataset.action === "day") return;
  const a = el.dataset.action;
  if (a === "home") { e.preventDefault(); goHero(); }
  else if (a === "start") goMap({ fromHero: true });
  else if (a === "pick-stand") pickStand(el.dataset.stand);
  else if (a === "pick-section") { const { stand } = current(); pickStand(stand.id, el.dataset.section); }
  else if (a === "pick-row") pickRow(Number(el.dataset.row));
  else if (a === "pick-seat") pickSeat(Number(el.dataset.seat));
  else if (a === "back-to-map") goMap();
  else if (a === "back-to-stand") { const { stand, section } = current(); pickStand(stand.id, section.id); }
  else if (a === "back-to-row") backToRow();
  else if (a === "add-to-cart") {
    const { st, stand, section } = current();
    const err = store.addToCart(stand, section.id, st.row, st.seat);
    if (err) document.getElementById("hud-meta").textContent = err;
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
  const r = e.target.closest?.(".row-list button");
  if (r && store.getState().step === "stand") { hover.row = Number(r.dataset.row); paintScene(); }
  const s = e.target.closest?.(".seat-strip button");
  if (s && store.getState().step === "row") { hover.seat = Number(s.dataset.seat); paintScene(); }
});

// ── 開始 ──
rig.setDrift(CENTER, TOP_RADIUS);
renderSteps("hero");
paintScene();
requestAnimationFrame(() => document.getElementById("loading").classList.add("is-done"));

// 動作確認用（ブラウザのコンソールから触れるように）
window.gridview = { store, rig, data, pickStand, pickRow, pickSeat, goMap };
