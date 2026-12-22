// カメラの動き
//   orbit … 地図・スタンドを見る（ドラッグで回転、右ドラッグ/2本指で移動、ホイールでズーム）
//   look  … 席に座った視点（ドラッグで見回す、ホイール・2本指でズーム）
//   drift … トップ画面。真上からゆっくり回る
//   shot  … look.json のカメラワーク（キーフレーム）を再生する（camera/shot.js）
//   still … 確認用。決めた位置から動かない（?shots・?sheet）
//
// 手順のあいだの移動は「ドローン」：目的地へほぼまっすぐ、約1秒でぐっと近づいて減速しながら止まる。
// 向きは左右（yaw）と上下（pitch）を別々になめらかに変えるので、カメラが傾いたり裏返ったりしない。
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { orient, orientState } from "./shot.js";

const ease = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);
const lerp = (a, b, t) => a + (b - a) * t;
// OS の「アニメーションを減らす」設定は、トップ画面のゆっくりした回転だけに効かせる。
// 視点の移動は空間を移動して見せること自体が目的なので、常にアニメーションする。
const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const smooth = (a, b, t) => { const x = THREE.MathUtils.clamp((t - a) / (b - a), 0, 1); return x * x * (3 - 2 * x); };
const UP = new THREE.Vector3(0, 1, 0);
const _m = new THREE.Matrix4();
const _q = new THREE.Quaternion();
const _e = new THREE.Euler(0, 0, 0, "YXZ");

// カメラの向き（左右・上下の角度）
function anglesOf(quaternion) {
  _e.setFromQuaternion(quaternion, "YXZ");
  return { yaw: _e.y, pitch: _e.x };
}
function anglesLooking(from, to) {
  _m.lookAt(from, to, UP); // カメラは -z を向くので（eye, target）の順
  return anglesOf(_q.setFromRotationMatrix(_m));
}
// 3次ベジェ曲線
function bezier(p0, c0, c1, p1, t, out) {
  const u = 1 - t;
  return out.set(0, 0, 0)
    .addScaledVector(p0, u * u * u).addScaledVector(c0, 3 * u * u * t)
    .addScaledVector(c1, 3 * u * t * t).addScaledVector(p1, t * t * t);
}
// ドローンの経路：ほぼ直線。前の列の頭上をかすめないよう、わずかに上へふくらませるだけ
function dronePath(p0, p1) {
  const horiz = Math.hypot(p1.x - p0.x, p1.z - p0.z);
  const lift = Math.min(3, horiz * 0.05);
  const c0 = p0.clone().lerp(p1, 1 / 3);
  const c1 = p0.clone().lerp(p1, 2 / 3);
  c0.y += lift; c1.y += lift;
  return { c0, c1 };
}
const FLIGHT_TIME = 1.0;  // 移動にかける時間(秒)
const SPIN_TIME = 0.9;    // 席に着いてからコースへ振り向く時間(秒)
const easeOut = (t) => 1 - Math.pow(1 - t, 3); // 速く動き出して、着く前にゆっくり止まる

export function createRig(world, canvas) {
  const { camera } = world;
  const controls = new OrbitControls(camera, canvas);
  controls.enableDamping = true;
  controls.dampingFactor = 0.08;
  controls.screenSpacePanning = false;
  controls.enabled = false;
  // 回転・ズームの慣性で動いているあいだも60コマ/秒で描く
  controls.addEventListener("change", () => { if (mode === "orbit") world.wake(200); });

  let mode = "drift";
  let flight = null;
  let toEye = false; // 席への移動中か
  // yaw・pitch・fov … いまの向きと画角 / to … 操作で決まる行き先。毎コマ to へなめらかに近づける（LOOK_FOLLOW 秒でおよそ2/3）。
  // マウスの知らせが届く間隔はまちまちなので、そのまま向きにすると動きがガタつく
  const LOOK_FOLLOW = 0.05;
  const look = { yaw: 0, pitch: 0, fov: 55, to: { yaw: 0, pitch: 0, fov: 55 }, dragging: false, lx: 0, ly: 0 };
  function setLook(yaw, pitch, fov) {
    Object.assign(look, { yaw, pitch, fov });
    Object.assign(look.to, { yaw, pitch, fov });
    applyLook();
  }
  function followLook(dt) {
    const d = { yaw: look.to.yaw - look.yaw, pitch: look.to.pitch - look.pitch, fov: look.to.fov - look.fov };
    if (!d.yaw && !d.pitch && !d.fov) return;
    const near = Math.abs(d.yaw) < 1e-4 && Math.abs(d.pitch) < 1e-4 && Math.abs(d.fov) < 0.01;
    const k = near ? 1 : 1 - Math.exp(-dt / LOOK_FOLLOW);
    for (const key of ["yaw", "pitch", "fov"]) look[key] = near ? look.to[key] : look[key] + d[key] * k;
    applyLook();
    world.wake(200);
  }

  // ── 球面座標（target からの距離・真上からの角度・方位）でカメラを置く ──
  function placeSpherical(target, radius, polar, azimuth) {
    camera.position.set(
      target.x + radius * Math.sin(polar) * Math.sin(azimuth),
      target.y + radius * Math.cos(polar),
      target.z + radius * Math.sin(polar) * Math.cos(azimuth)
    );
    camera.lookAt(target);
  }
  function currentSpherical() {
    const t = controls.target;
    const d = camera.position.clone().sub(t);
    const radius = d.length();
    return { target: t.clone(), radius, polar: Math.acos(THREE.MathUtils.clamp(d.y / radius, -1, 1)), azimuth: Math.atan2(d.x, d.z) };
  }

  function setOrbitLimits(lim) {
    controls.minPolarAngle = lim.minPolar ?? 0;
    controls.maxPolarAngle = lim.maxPolar ?? 1.3;
    controls.minDistance = lim.minDistance ?? 20;
    controls.maxDistance = lim.maxDistance ?? 4000;
  }

  // ドローンのように空間を移動する共通の処理
  //   to … 着く位置 / angles … 着いたときの向き / fov … 着いたときの画角
  //   turn … [始め, 終わり]（0〜1）向きを変える区間。席へ降りるときは近づいてから振り向く
  //   target … 着いたときに見ている点（影・AOの範囲を飛行中も追わせる）
  function droneFly({ to, angles, fov, duration, turn = [0, 0.85], target = null, eye = false, done }) {
    const p0 = camera.position.clone();
    const a0 = anglesOf(camera.quaternion);
    let yaw1 = angles.yaw;
    while (yaw1 - a0.yaw > Math.PI) yaw1 -= 2 * Math.PI;
    while (yaw1 - a0.yaw < -Math.PI) yaw1 += 2 * Math.PI;
    const { c0, c1 } = dronePath(p0, to);
    const t0 = controls.target.clone();
    const fov0 = camera.fov;
    const pos = new THREE.Vector3();
    mode = "flying";
    toEye = eye;
    controls.enabled = false;
    flight = {
      t: 0, duration: duration ?? FLIGHT_TIME,
      step(_, t) {
        const e = easeOut(t);
        camera.position.copy(bezier(p0, c0, c1, to, e, pos));
        const w = smooth(turn[0], turn[1], t);
        _e.set(lerp(a0.pitch, angles.pitch, w), lerp(a0.yaw, yaw1, w), 0, "YXZ");
        camera.quaternion.setFromEuler(_e);
        camera.fov = lerp(fov0, fov, e); camera.updateProjectionMatrix();
        if (target) controls.target.lerpVectors(t0, target, w);
      },
      done,
    };
  }

  // orbit の視点へ飛ぶ
  //   drone: true … 空間を移動する（スタンド・エリアへ）
  //   drone: false … 同じ所を中心に回り込む。bump を入れると途中で一度大きく傾く（トップ⇔地図の演出）
  function flyToOrbit({ target, radius, polar, azimuth, duration, bump = 0, limits = {}, fov = 35, drone = false }) {
    const finish = (resolve) => () => {
      mode = "orbit";
      controls.target.copy(target);
      setOrbitLimits(limits);
      controls.enabled = true;
      controls.update();
      resolve();
    };

    if (drone) {
      const az = azimuth ?? currentSpherical().azimuth;
      const to = new THREE.Vector3(
        target.x + radius * Math.sin(polar) * Math.sin(az),
        target.y + radius * Math.cos(polar),
        target.z + radius * Math.sin(polar) * Math.cos(az)
      );
      return new Promise((resolve) => {
        droneFly({ to, angles: anglesLooking(to, target), fov, duration, target, done: finish(resolve) });
      });
    }

    const from = mode === "look"
      ? { target: lookTarget(), radius: 30, polar: Math.PI / 2 + look.pitch, azimuth: look.yaw + Math.PI }
      : currentSpherical();
    if (mode === "look") from.radius = camera.position.distanceTo(from.target);
    // 方位は近い回り方で
    let az1 = azimuth ?? from.azimuth;
    while (az1 - from.azimuth > Math.PI) az1 -= 2 * Math.PI;
    while (az1 - from.azimuth < -Math.PI) az1 += 2 * Math.PI;
    const fov0 = camera.fov;
    mode = "flying";
    toEye = false;
    controls.enabled = false;
    return new Promise((resolve) => {
      flight = {
        t: 0, duration: duration ?? 1.6,
        step(e) {
          const tg = from.target.clone().lerp(target, e);
          const r = Math.exp(lerp(Math.log(from.radius), Math.log(radius), e));
          const p = lerp(from.polar, polar, e) + bump * Math.sin(Math.PI * e);
          placeSpherical(tg, r, p, lerp(from.azimuth, az1, e));
          camera.fov = lerp(fov0, fov, e); camera.updateProjectionMatrix();
          controls.target.copy(tg);
        },
        done: finish(resolve),
      };
    });
  }

  // 席の目の位置へ飛ぶ。
  //   ① スタンドの方を向いたまま、席までぐっと近づく
  //   ② 座ったところで、くるりと180°振り向いてコースを見渡す
  // 着いたら look モード
  function flyToEye({ eye, lookAt }) {
    const dir = new THREE.Vector3().subVectors(lookAt, eye).normalize();
    const final = anglesLooking(eye, lookAt);
    const facingStand = { yaw: final.yaw + Math.PI, pitch: 0.05 };
    return new Promise((resolve) => {
      droneFly({
        to: eye, angles: facingStand, fov: 55, eye: true, turn: [0, 0.9],
        done() {
          // ② その場で180°回る（yaw を連続した値のまま +π して、回る向きを一定にする）
          const yaw0 = anglesOf(camera.quaternion).yaw;
          const pitch0 = anglesOf(camera.quaternion).pitch;
          let yaw1 = final.yaw;
          while (yaw1 < yaw0) yaw1 += 2 * Math.PI;
          while (yaw1 - yaw0 > 2 * Math.PI) yaw1 -= 2 * Math.PI;
          flight = {
            t: 0, duration: SPIN_TIME,
            step(e) {
              _e.set(lerp(pitch0, final.pitch, e), lerp(yaw0, yaw1, e), 0, "YXZ");
              camera.quaternion.setFromEuler(_e);
            },
            done() {
              camera.position.copy(eye);
              mode = "look";
              setLook(Math.atan2(dir.x, dir.z), Math.asin(dir.y), 55);
              resolve();
            },
          };
        },
      });
    });
  }

  // カメラワーク（camera/shot.js の createShotPath）を duration 秒で再生する。
  // end を渡すと、終わったらその席の目線（look モード）になる
  function playShot(path, { duration, end } = {}) {
    const pose = { pos: new THREE.Vector3(), target: new THREE.Vector3(), fov: 35 };
    const up = orientState(camera);
    mode = "flying";
    toEye = false;   // 影・AOの範囲は注視点に合わせる（main.js）
    controls.enabled = false;
    return new Promise((resolve) => {
      flight = {
        t: 0, duration, linear: true,
        step(_, t) {
          path.sample(t, pose);
          camera.position.copy(pose.pos);
          orient(camera, pose.pos, pose.target, up);
          camera.fov = pose.fov; camera.updateProjectionMatrix();
          controls.target.copy(pose.target);
        },
        done() {
          if (end) {
            const dir = new THREE.Vector3().subVectors(end.lookAt, end.eye).normalize();
            camera.position.copy(end.eye);
            mode = "look";
            setLook(Math.atan2(dir.x, dir.z), Math.asin(dir.y), end.fov ?? 55);
          } else mode = "still";
          resolve();
        },
      };
    });
  }

  // 確認用：決めた位置・注視点・画角でカメラを止める
  function setPose({ pos, target, fov, quaternion }) {
    flight = null;
    mode = "still";
    toEye = false;
    controls.enabled = false;
    camera.position.copy(pos);
    if (quaternion) camera.quaternion.copy(quaternion);
    else camera.lookAt(target);
    controls.target.copy(target);
    if (fov) { camera.fov = fov; camera.updateProjectionMatrix(); }
  }

  function lookTarget() {
    const d = new THREE.Vector3(Math.sin(look.yaw) * Math.cos(look.pitch), Math.sin(look.pitch), Math.cos(look.yaw) * Math.cos(look.pitch));
    return camera.position.clone().add(d.multiplyScalar(30));
  }
  function applyLook() {
    camera.lookAt(lookTarget());
    camera.fov = look.fov;
    camera.updateProjectionMatrix();
  }

  // トップ画面：真上から
  function setDrift(target, radius) {
    mode = "drift";
    controls.enabled = false;
    controls.target.copy(target);
    driftState.az = 0.35;
    driftState.target = target;
    driftState.radius = radius;
    driftState.tilt = driftState.tiltTo;
    placeDrift();
  }
  // tilt … トップを下へスクロールした分（0〜1）。真上 → 斜め上空へ傾け、少し寄る（ui/motion.js の setDriftTilt）
  const driftState = { az: 0, target: new THREE.Vector3(), radius: 2400, tilt: 0, tiltTo: 0, maxPolar: 0.8, zoom: 0.32 };
  function placeDrift() {
    const k = driftState.tilt * driftState.tilt * (3 - 2 * driftState.tilt);   // スムーズステップ
    placeSpherical(driftState.target, driftState.radius * (1 - driftState.zoom * k), 0.0001 + driftState.maxPolar * k, driftState.az);
  }
  function setDriftTilt(v, { maxPolar, zoom } = {}) {
    driftState.tiltTo = THREE.MathUtils.clamp(v, 0, 1);
    if (maxPolar != null) driftState.maxPolar = maxPolar;
    if (zoom != null) driftState.zoom = zoom;
  }

  // ── 席視点の操作 ──
  const fingers = new Map();   // 触っている指（pointerId → 位置）。2本のあいだは、間隔でズームする
  const spread = () => { const [a, b] = [...fingers.values()]; return Math.hypot(a.x - b.x, a.y - b.y); };
  let pinch = null;            // { d：つまみ始めの間隔, fov：そのときの画角 }
  canvas.addEventListener("pointerdown", (e) => {
    if (mode !== "look") return;
    fingers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (fingers.size === 2) pinch = { d: Math.max(20, spread()), fov: look.to.fov };
    look.dragging = true; look.lx = e.clientX; look.ly = e.clientY;
    canvas.setPointerCapture(e.pointerId);
  });
  canvas.addEventListener("pointermove", (e) => {
    if (mode !== "look" || !look.dragging) return;
    if (fingers.has(e.pointerId)) fingers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (pinch) {
      if (fingers.size === 2) look.to.fov = THREE.MathUtils.clamp(pinch.fov * (pinch.d / Math.max(20, spread())), 12, 75);
      return;
    }
    const k = 0.0035 * (look.fov / 55);
    look.to.yaw += (e.clientX - look.lx) * k;
    look.to.pitch = THREE.MathUtils.clamp(look.to.pitch + (e.clientY - look.ly) * k, -1.2, 1.2);
    look.lx = e.clientX; look.ly = e.clientY;
  });
  const lift = (e) => {
    fingers.delete(e.pointerId);
    if (fingers.size < 2) pinch = null;
    look.dragging = fingers.size > 0;
    const [rest] = fingers.values();        // 残った指から見回しを続ける（位置が飛ばないように合わせ直す）
    if (rest) { look.lx = rest.x; look.ly = rest.y; }
  };
  canvas.addEventListener("pointerup", lift);
  canvas.addEventListener("pointercancel", lift);   // 通知・画面端の操作などで指の追跡が切れたとき
  canvas.addEventListener("wheel", (e) => {
    if (mode !== "look") return;
    e.preventDefault();
    look.to.fov = THREE.MathUtils.clamp(look.to.fov + e.deltaY * 0.03, 12, 75);
  }, { passive: false });

  let last = performance.now();
  world.onFrame((dt) => {
    const now = performance.now();
    const real = Math.min((now - last) / 1000, 0.25); // 描画が重くても演出の長さは実時間で守る
    last = now;
    if (flight) {
      world.wake(200);   // 飛んでいるあいだは60コマ/秒
      flight.t += real / flight.duration;
      const t = Math.min(1, flight.t);
      flight.step(flight.linear ? t : ease(t), t);
      if (flight.t >= 1) { const f = flight; flight = null; f.done(); }
      return;
    }
    if (mode === "drift") {
      // スクロールの傾きは、なめらかに追いかける（0.12秒でおよそ2/3）。動きを減らす設定ならすぐ合わせる
      const d = driftState.tiltTo - driftState.tilt;
      if (Math.abs(d) > 1e-4) {
        driftState.tilt = reduceMotion ? driftState.tiltTo : driftState.tilt + d * (1 - Math.exp(-real / 0.12));
        world.wake(200);
      } else driftState.tilt = driftState.tiltTo;
      if (!reduceMotion) driftState.az += dt * 0.012;
      placeDrift();
    }
    if (mode === "orbit") controls.update();
    if (mode === "look") followLook(real);
  });

  return {
    camera, controls, flyToOrbit, flyToEye, setDrift, setDriftTilt, playShot, setPose,
    get lookFov() { return look.fov; },
    get mode() { return mode; },
    get toEye() { return toEye; },
    get spherical() { return currentSpherical(); },
  };
}
