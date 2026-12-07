// カメラの動き
//   orbit … 地図・スタンドを見る（ドラッグで回転、右ドラッグ/2本指で移動、ホイールでズーム）
//   look  … 席に座った視点（ドラッグで見回す、ホイールでズーム）
//   drift … トップ画面。真上からゆっくり回る
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";

const ease = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);
const lerp = (a, b, t) => a + (b - a) * t;
const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

export function createRig(world, canvas) {
  const { camera } = world;
  const controls = new OrbitControls(camera, canvas);
  controls.enableDamping = true;
  controls.dampingFactor = 0.08;
  controls.screenSpacePanning = false;
  controls.enabled = false;

  let mode = "drift";
  let flight = null;
  let toEye = false; // 席への移動中か
  const look = { yaw: 0, pitch: 0, fov: 55, dragging: false, lx: 0, ly: 0 };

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

  // orbit の視点へ飛ぶ。bump を入れると途中で一度大きく傾く（立体的に見せる演出）
  function flyToOrbit({ target, radius, polar, azimuth, duration = 1.6, bump = 0, limits = {}, fov = 35 }) {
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
        t: 0, duration: reduceMotion ? 0.01 : duration,
        step(e) {
          const tg = from.target.clone().lerp(target, e);
          const r = Math.exp(lerp(Math.log(from.radius), Math.log(radius), e));
          const p = lerp(from.polar, polar, e) + bump * Math.sin(Math.PI * e);
          placeSpherical(tg, r, p, lerp(from.azimuth, az1, e));
          camera.fov = lerp(fov0, fov, e); camera.updateProjectionMatrix();
          controls.target.copy(tg);
        },
        done() {
          mode = "orbit";
          setOrbitLimits(limits);
          controls.enabled = true;
          controls.update();
          resolve();
        },
      };
    });
  }

  // 席の目の位置へ飛ぶ。着いたら look モード
  function flyToEye({ eye, lookAt, duration = 1.8 }) {
    const p0 = camera.position.clone();
    const t0 = controls.target.clone();
    const dir = new THREE.Vector3().subVectors(lookAt, eye).normalize();
    const fov0 = camera.fov;
    mode = "flying";
    toEye = true;
    controls.enabled = false;
    return new Promise((resolve) => {
      flight = {
        t: 0, duration: reduceMotion ? 0.01 : duration,
        step(e) {
          // 途中は少し高い位置を通る（スタンドにめり込まないように）
          const pos = p0.clone().lerp(eye, e);
          pos.y += Math.sin(Math.PI * e) * Math.min(40, p0.distanceTo(eye) * 0.15);
          camera.position.copy(pos);
          camera.lookAt(t0.clone().lerp(lookAt, Math.min(1, e * 1.3)));
          camera.fov = lerp(fov0, 55, e); camera.updateProjectionMatrix();
        },
        done() {
          camera.position.copy(eye);
          look.yaw = Math.atan2(dir.x, dir.z);
          look.pitch = Math.asin(dir.y);
          look.fov = 55;
          mode = "look";
          applyLook();
          resolve();
        },
      };
    });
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
    placeSpherical(target, radius, 0.0001, driftState.az);
  }
  const driftState = { az: 0, target: new THREE.Vector3(), radius: 2400 };

  // ── 席視点の操作 ──
  canvas.addEventListener("pointerdown", (e) => {
    if (mode !== "look") return;
    look.dragging = true; look.lx = e.clientX; look.ly = e.clientY;
    canvas.setPointerCapture(e.pointerId);
  });
  canvas.addEventListener("pointermove", (e) => {
    if (mode !== "look" || !look.dragging) return;
    const k = 0.0035 * (look.fov / 55);
    look.yaw += (e.clientX - look.lx) * k;
    look.pitch = THREE.MathUtils.clamp(look.pitch + (e.clientY - look.ly) * k, -1.2, 1.2);
    look.lx = e.clientX; look.ly = e.clientY;
    applyLook();
  });
  canvas.addEventListener("pointerup", () => { look.dragging = false; });
  canvas.addEventListener("wheel", (e) => {
    if (mode !== "look") return;
    e.preventDefault();
    look.fov = THREE.MathUtils.clamp(look.fov + e.deltaY * 0.03, 12, 75);
    applyLook();
  }, { passive: false });

  let last = performance.now();
  world.onFrame((dt) => {
    const now = performance.now();
    const real = Math.min((now - last) / 1000, 0.25); // 描画が重くても演出の長さは実時間で守る
    last = now;
    if (flight) {
      flight.t += real / flight.duration;
      const e = ease(Math.min(1, flight.t));
      flight.step(e);
      if (flight.t >= 1) { const f = flight; flight = null; f.done(); }
      return;
    }
    if (mode === "drift" && !reduceMotion) {
      driftState.az += dt * 0.012;
      placeSpherical(driftState.target, driftState.radius, 0.0001, driftState.az);
    }
    if (mode === "orbit") controls.update();
  });

  return {
    camera, controls, flyToOrbit, flyToEye, setDrift,
    get mode() { return mode; },
    get toEye() { return toEye; },
    get spherical() { return currentSpherical(); },
  };
}
