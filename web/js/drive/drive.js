// 走行モード：鈴鹿サーキットを、マシンの後ろから追いかける3人称視点で走る
//   ground.js … 路面・壁 / physics.js … 車の動き / carModel.js … マシンの形と影 / input.js … 操作
import * as THREE from "three";
import { createDriveGround } from "./ground.js";
import { createCarState, stepCar, gearOf } from "./physics.js";
import { loadCar } from "./carModel.js";
import { createInput } from "./input.js";
import { START_LINE } from "../scene/layout.js";
import { PIT_LIMIT_KMH } from "../scene/pitLayout.js";
import { getLang } from "../i18n.js";

const BEST_KEY = "gridview-drive-best";
const CAM = { back: 6.4, up: 2.15, ahead: 7, lookUp: 0.75, fov: 50, fovFast: 66 };   // マシンの後ろ・上(m)、見る点、縦の画角
const TEXT = {
  ja: { loading: "マシンとコースを準備しています…", failed: "マシンを読み込めませんでした。もう一度お試しください。", lap: "今の周", last: "前の周", best: "ベスト", off: "コース外", pit: "ピットレーン", pitLimit: `制限 ${PIT_LIMIT_KMH} km/h`, pitAhead: "ピット入口は右", wrong: "逆走しています", reset: "コースに戻す", exit: "走行を終える", keys: "↑ アクセル　↓ ブレーキ　← → ハンドル　R コースに戻す　Esc 終わる", newBest: "ベスト更新", left: "左へ", right: "右へ", throttle: "アクセル", brake: "ブレーキ" },
  en: { loading: "Getting the car and track ready…", failed: "The car could not be loaded. Please try again.", lap: "Lap", last: "Last", best: "Best", off: "Off track", pit: "Pit lane", pitLimit: `Limit ${PIT_LIMIT_KMH} km/h`, pitAhead: "Pit entry on the right", wrong: "Wrong way", reset: "Back to track", exit: "Stop driving", keys: "↑ Throttle　↓ Brake　← → Steer　R Back to track　Esc Exit", newBest: "New best", left: "Left", right: "Right", throttle: "Throttle", brake: "Brake" },
};
const clock = (t) => (t == null ? "–:––.–––" : `${Math.floor(t / 60)}:${(t % 60).toFixed(3).padStart(6, "0")}`);

function buildHud(points, pit) {
  const el = document.createElement("section");
  el.className = "drive-hud";
  el.innerHTML = `
    <div class="drive-top">
      <button class="btn btn-ghost" type="button" data-drive="exit"></button>
      <button class="btn btn-ghost" type="button" data-drive="reset"></button>
    </div>
    <dl class="drive-times"><div class="is-now"><dt data-t="lap"></dt><dd data-v="lap"></dd></div><div><dt data-t="last"></dt><dd data-v="last"></dd></div><div><dt data-t="best"></dt><dd data-v="best"></dd></div></dl>
    <p class="drive-note" role="status"></p>
    <p class="drive-pit" role="status" hidden><b data-t="pit"></b><span data-t="pitLimit"></span></p>
    <svg class="drive-map" aria-hidden="true"><path class="is-pit"/><path/><circle/></svg>
    <div class="drive-speed"><span class="drive-gear"></span><b></b><small>km/h</small><i class="drive-rev"><i></i></i></div>
    <p class="drive-keys for-mouse"></p>
    <div class="drive-pad for-touch"><button type="button" data-hold="left">◀</button><button type="button" data-hold="right">▶</button></div>
    <div class="drive-pad is-right for-touch"><button type="button" data-hold="brake" class="is-brake"></button><button type="button" data-hold="throttle" class="is-go"></button></div>
    <div class="drive-loading" role="status"></div>`;
  document.body.append(el);
  const xs = points.map((p) => p[0]), zs = points.map((p) => p[2]);
  const pad = 60, x0 = Math.min(...xs) - pad, z0 = Math.min(...zs) - pad;
  const map = el.querySelector(".drive-map");
  map.setAttribute("viewBox", [x0, z0, Math.max(...xs) + pad - x0, Math.max(...zs) + pad - z0].map(Math.round).join(" "));
  if (pit.length) map.querySelector("path").setAttribute("d", `M${pit.filter((_, i) => i % 3 === 0).map((p) => `${p[0].toFixed(0)} ${p[2].toFixed(0)}`).join("L")}`);
  map.querySelector("path:not(.is-pit)").setAttribute("d", `M${points.filter((_, i) => i % 3 === 0).map((p) => `${p[0].toFixed(0)} ${p[2].toFixed(0)}`).join("L")}Z`);
  map.querySelector("circle").setAttribute("r", 30);
  return el;
}

export function createDrive({ world, rig, data, fence, models, cars, onExit }) {
  const hud = buildHud(data.scene.track.points, data.scene.pit?.points ?? []);
  const $ = (q) => hud.querySelector(q);
  const ui = { lap: $('[data-v="lap"]'), last: $('[data-v="last"]'), best: $('[data-v="best"]'), note: $(".drive-note"), pit: $(".drive-pit"), pitLimit: $(".drive-pit span"), dot: $(".drive-map circle"), speed: $(".drive-speed b"), gear: $(".drive-gear"), rev: $(".drive-rev i"), loading: $(".drive-loading") };
  const input = createInput(hud, { onReset: () => reset(), onExit: () => onExit() });
  $('[data-drive="exit"]').addEventListener("click", () => onExit());
  $('[data-drive="reset"]').addEventListener("click", (e) => { e.currentTarget.blur(); reset(); });

  let active = false, ready = false, session = 0;
  let car = null, ground = null, loading = null;
  let text = TEXT.ja;
  let pilot = null;                 // 動作確認用：操作を差し替える関数（車の状態 → 操作）
  const state = createCarState();
  const lap = { time: null, dist: 0, last: null, best: null, note: "", noteUntil: 0, prevS: 0 };
  try { lap.best = Number(localStorage.getItem(BEST_KEY)) || null; } catch { /* 保存を読めなくても走れる */ }
  const cam = { yaw: 0, pos: new THREE.Vector3(), look: new THREE.Vector3(), y: 0, fov: CAM.fov, shake: 0 };
  let gear = 1, bodyPitch = 0, bodyRoll = 0;

  async function load() {
    const walls = await fetch("assets/drive.json").then((r) => (r.ok ? r.json() : null)).catch(() => null);
    ground = createDriveGround(data, walls, fence);
    car = await loadCar(world);
    car.group.visible = false;
    world.scene.add(car.group);
  }

  function labels() {
    text = TEXT[getLang()] ?? TEXT.ja;
    hud.querySelectorAll("[data-t]").forEach((el) => { el.textContent = text[el.dataset.t]; });
    $('[data-drive="exit"]').textContent = text.exit;
    $('[data-drive="reset"]').textContent = text.reset;
    $(".drive-keys").textContent = text.keys;
    for (const k of ["left", "right", "throttle", "brake"]) $(`[data-hold="${k}"]`).setAttribute("aria-label", text[k]);
    $('[data-hold="throttle"]').textContent = text.throttle;
    $('[data-hold="brake"]').textContent = text.brake;
  }

  // コースの道のり s の所に、進む向きで止めて置く
  function placeAt(s, lat = 0) {
    const pts = ground.points, n = pts.length, d = ((s % ground.length) + ground.length) % ground.length;
    let i = 0, sum = 0, L = 0;
    for (; i < n; i++) {
      const a = pts[i], b = pts[(i + 1) % n];
      L = Math.hypot(b[0] - a[0], b[2] - a[2]);
      if (sum + L > d) break;
      sum += L;
    }
    i %= n;
    const a = pts[i], b = pts[(i + 1) % n], t = (d - sum) / L, tx = (b[0] - a[0]) / L, tz = (b[2] - a[2]) / L;
    Object.assign(state, createCarState(), { x: a[0] + tx * L * t + tz * lat, z: a[2] + tz * L * t - tx * lat, heading: Math.atan2(tx, tz) });
    state.where = ground.locate(state.x, state.z, i);
    lap.prevS = state.where.s;
    gear = 1;
    cam.yaw = state.heading;
    cam.y = NaN;
  }

  // ピットレーンの道のり s の所に置く（out … レーンの中心から、ガレージの方へのずれ）
  function placeInPit(s, out = 0) {
    const f = ground.pit.at(s), index = ground.locate(f.x, f.z).index;
    Object.assign(state, createCarState(), { x: f.x + f.ox * out, z: f.z + f.oz * out, heading: Math.atan2(f.tx, f.tz) });
    state.where = ground.locate(state.x, state.z, index);
    state.where.inPit = true;
    lap.prevS = state.where.s;
    gear = 1;
    cam.yaw = state.heading;
    cam.y = NaN;
  }

  // ピット入口の手前（コース側にいるとき）か
  function pitAhead() {
    const p = ground.pit, w = state.where;
    if (!p || w.inPit) return false;
    const n = ground.points.length, d = (((p.near[p.apart.indexOf(true)] - w.index) % n) + n) % n;
    return d > 2 && d < 60;      // 点は 4m おき
  }

  function reset() {
    if (!active || !ready) return;
    const w = state.where;
    if (w.inPit) return placeInPit(w.pit.s);
    placeAt(w.s);   // 周の計測は続ける（戻した分のタイムは失う）
  }

  async function start() {
    if (active) return;
    active = true; ready = false;
    const mine = ++session;
    labels();
    ui.loading.hidden = false;
    ui.loading.textContent = text.loading;
    input.setActive(true);
    for (const c of cars) c.mesh.visible = false;   // 自動で走る車は、ぶつかる判定が無いので隠す
    try {
      loading ??= load();
      await loading;
    } catch (err) {
      console.warn("マシンを読み込めませんでした", err);
      loading = null;
      if (mine === session && active) ui.loading.textContent = text.failed;
      return;
    }
    if (mine !== session || !active) return;
    placeAt(START_LINE - 12);
    Object.assign(lap, { time: null, dist: 0, last: null, noteUntil: 0 });
    car.group.visible = true;
    rig.setPose({ pos: world.camera.position.clone(), target: new THREE.Vector3(state.x, state.where.roadY, state.z), fov: CAM.fov });
    update(0);
    // コースぞいのモデルを先に読む（走っている途中で読むと引っかかる）。遅い回線では待ちすぎない
    await Promise.race([models.preload(), new Promise((r) => setTimeout(r, 9000))]);
    if (mine !== session || !active) return;
    ready = true;
    ui.loading.hidden = true;
  }

  function stop() {
    if (!active) return;
    active = ready = false;
    session++;
    pilot = null;
    input.setActive(false);
    if (car) car.group.visible = false;
    for (const c of cars) c.mesh.visible = true;
    world.invalidate();
  }

  function timing(dt) {
    const s = state.where.s;
    let ds = s - lap.prevS;
    if (ds > ground.length / 2) ds -= ground.length;
    if (ds < -ground.length / 2) ds += ground.length;
    // スタートラインを前へ越えたか
    const rel = (v) => { const r = (((v - START_LINE) % ground.length) + ground.length) % ground.length; return r > ground.length / 2 ? r - ground.length : r; };
    const crossed = ds > 0 && rel(lap.prevS) < 0 && rel(s) >= 0 && rel(lap.prevS) > -50;
    if (lap.time != null) { lap.time += dt; lap.dist += ds; }
    if (crossed) {
      const spare = ds > 0 ? (rel(s) / ds) * dt : 0;               // ラインを越えてから、このコマの終わりまで
      if (lap.time == null) { lap.time = spare; lap.dist = rel(s); }
      else if (lap.dist > ground.length * 0.95) {                  // 後戻りして越え直しただけの周は数えない
        const t = lap.time - spare;
        lap.last = t;
        if (!lap.best || t < lap.best) {
          lap.best = t;
          lap.note = `${text.newBest} ${clock(t)}`; lap.noteUntil = performance.now() + 5000;
          try { if (!pilot) localStorage.setItem(BEST_KEY, String(t)); } catch { /* 残せなくても走れる */ }
        }
        lap.time = spare; lap.dist = rel(s);
      }
    }
    lap.prevS = s;
  }

  const wrap = (a) => Math.atan2(Math.sin(a), Math.cos(a));
  function update(dt) {
    const w = state.where, h = state.heading;
    const fx = Math.sin(h), fz = Math.cos(h);
    // 4つの車輪の高さから、車の高さと傾きを決める
    const at = (f, l) => ground.height(state.x + fx * f + fz * l, state.z + fz * f - fx * l, w);
    const fl = at(1.8, 0.8), fr = at(1.8, -0.8), rl = at(-1.8, 0.8), rr = at(-1.8, -0.8);
    const y = (fl + fr + rl + rr) / 4;
    const g = car.group;
    g.position.set(state.x, y, state.z);
    g.rotation.set(-Math.atan2((fl + fr - rl - rr) / 2, 3.6), h, Math.atan2((fl + rl - fr - rr) / 2, 1.6));
    const k = 1 - Math.exp(-dt * 9);
    bodyPitch += (THREE.MathUtils.clamp(-state.accel * 0.00022, -0.006, 0.011) - bodyPitch) * k;   // 加速で前が上がり、ブレーキで沈む
    bodyRoll += (THREE.MathUtils.clamp(state.side * 0.00028, -0.012, 0.012) - bodyRoll) * k;
    const v = Math.abs(state.speed);
    car.pose(dt, { speed: state.speed, steer: state.steer * THREE.MathUtils.clamp(5.5 / Math.max(v, 1) + 0.03, 0.04, 0.36), pitch: bodyPitch, roll: bodyRoll });
    car.updateShadow();

    // カメラ：マシンの後ろ上。向きは少し遅れて付いていく（曲がるときに車の横が見える）
    const tall = world.camera.aspect < 1 ? 1.35 : 1;       // 縦長の画面では引く
    cam.yaw += wrap(h - cam.yaw) * (1 - Math.exp(-dt * (3.2 + v * 0.05)));
    const fast = THREE.MathUtils.clamp(v / 90, 0, 1);
    cam.fov += (CAM.fov + (CAM.fovFast - CAM.fov) * fast - cam.fov) * (1 - Math.exp(-dt * 3));
    cam.y = Number.isNaN(cam.y) ? y : cam.y + (y - cam.y) * (1 - Math.exp(-dt * 12));
    const cx = Math.sin(cam.yaw), cz = Math.cos(cam.yaw), back = (CAM.back - 0.5 * fast) * tall;
    const pitch = Math.sin(-g.rotation.x);                 // 坂では、路面に沿って後ろに付く
    cam.pos.set(state.x - cx * back, cam.y + CAM.up * tall - pitch * back * 0.8, state.z - cz * back);
    cam.pos.y = Math.max(cam.pos.y, ground.height(cam.pos.x, cam.pos.z, w) + 1.0);
    cam.shake += ((state.surface === "road" ? 0 : Math.min(1, v / 30)) - cam.shake) * k;
    if (cam.shake > 0.01) { const t = performance.now() / 1000; cam.pos.y += Math.sin(t * 61) * 0.012 * cam.shake; }
    cam.look.set(state.x + cx * CAM.ahead, cam.y + CAM.lookUp + pitch * CAM.ahead * 0.8, state.z + cz * CAM.ahead);
    const c = world.camera;
    c.position.copy(cam.pos);
    c.lookAt(cam.look);
    if (Math.abs(c.fov - cam.fov) > 0.01) { c.fov = cam.fov; c.updateProjectionMatrix(); }
    rig.controls.target.copy(cam.look);                    // 終えたときのカメラの移動が、ここから始まる
  }

  const shown = {};
  const put = (el, key, v) => { if (shown[key] !== v) { shown[key] = v; el.textContent = v; } };
  function drawHud() {
    const g = gearOf(state.speed, gear);
    gear = Math.max(1, g.gear);
    put(ui.speed, "speed", String(Math.round(Math.abs(state.speed) * 3.6)));
    put(ui.gear, "gear", g.gear < 0 ? "R" : String(g.gear));
    ui.rev.style.transform = `scaleX(${g.rev.toFixed(3)})`;
    put(ui.lap, "lap", clock(lap.time));
    put(ui.last, "last", clock(lap.last));
    put(ui.best, "best", clock(lap.best));
    const along = state.vx * state.where.tx + state.vz * state.where.tz;
    const note = along < -4 ? text.wrong : performance.now() < lap.noteUntil ? lap.note : state.surface === "grass" ? text.off : pitAhead() ? text.pitAhead : "";
    ui.pit.hidden = !state.where.inPit;
    ui.pitLimit.hidden = !state.limited;      // 出口の線を越えたら制限は終わり
    put(ui.note, "note", note);
    ui.dot.setAttribute("cx", state.x.toFixed(0));
    ui.dot.setAttribute("cy", state.z.toFixed(0));
  }

  world.onFrame((dt) => {
    if (!active || !car?.group.visible) return;
    world.wake(300);
    if (ready) {
      stepCar(state, pilot ? pilot(state, ground) : input.read(), ground, dt);
      timing(Math.min(dt, 0.1));
    }
    update(dt);
    drawHud();
  });

  return {
    start, stop, reset, state, lap,
    get active() { return active && !!car?.group.visible; },
    get ready() { return ready; },
    get ground() { return ground; },
    get speed() { return Math.abs(state.speed); },
    // 影の範囲の中心：マシンの前方
    focus(out, ahead) { return out.set(state.x + Math.sin(cam.yaw) * ahead, cam.y, state.z + Math.cos(cam.yaw) * ahead); },
    setPilot(fn) { pilot = fn; },
    placeAt, placeInPit,
  };
}
