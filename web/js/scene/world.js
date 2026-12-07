// レンダラー・シーン・光・毎フレームの更新ループ
//
// 白い模型を「立体の塊」として見せるための3つの工夫：
//   1. GTAO（アンビエントオクルージョン）… 物が接する所・へこんだ所に柔らかい陰を入れる
//   2. 影の範囲を見ている場所に合わせて動かす … 近づくほど影がくっきりする
//   3. 空の光＋太陽の2灯 … 面の向きごとに明るさが変わり、形が読める
import * as THREE from "three";
import { EffectComposer } from "three/addons/postprocessing/EffectComposer.js";
import { RenderPass } from "three/addons/postprocessing/RenderPass.js";
import { GTAOPass } from "three/addons/postprocessing/GTAOPass.js";
import { OutputPass } from "three/addons/postprocessing/OutputPass.js";

export const PAPER = 0xe4e6e3;
const SUN_DIR = new THREE.Vector3(-0.55, 0.78, 0.3).normalize();

export function createWorld(canvas) {
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: "high-performance" });
  const dpr = Math.min(window.devicePixelRatio, 1.75);
  renderer.setPixelRatio(dpr);
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.0;

  const scene = new THREE.Scene();
  scene.background = new THREE.Color(PAPER);
  scene.fog = new THREE.Fog(PAPER, 6000, 15000);

  const camera = new THREE.PerspectiveCamera(35, 1, 0.3, 20000);

  scene.add(new THREE.HemisphereLight(0xffffff, 0xc2c6c1, 1.6));
  const sun = new THREE.DirectionalLight(0xfffcf5, 2.6);
  sun.castShadow = true;
  sun.shadow.mapSize.set(4096, 4096);
  sun.shadow.camera.near = 1;
  sun.shadow.camera.far = 6000;
  scene.add(sun, sun.target);

  // 影を落とす範囲：focus を中心に size m 四方
  function setShadowFocus(focus, size) {
    const s = THREE.MathUtils.clamp(size, 40, 1600);
    // 影の格子と1テクセル単位でそろえて、カメラが動いても影がちらつかないようにする
    const texel = (2 * s) / sun.shadow.mapSize.x;
    const fx = Math.round(focus.x / texel) * texel;
    const fz = Math.round(focus.z / texel) * texel;
    sun.target.position.set(fx, focus.y, fz);
    sun.position.copy(sun.target.position).addScaledVector(SUN_DIR, 3000);
    const c = sun.shadow.camera;
    c.left = -s; c.right = s; c.top = s; c.bottom = -s;
    c.updateProjectionMatrix();
    sun.shadow.bias = -0.00002 * s;
    sun.shadow.normalBias = Math.max(0.02, s * 0.0006);
  }
  setShadowFocus(new THREE.Vector3(), 1500);

  // ── 後処理（AO） ──
  const composer = new EffectComposer(renderer);
  composer.setPixelRatio(dpr);
  composer.addPass(new RenderPass(scene, camera));
  const ao = new GTAOPass(scene, camera, 1, 1);
  ao.output = GTAOPass.OUTPUT.Default;
  ao.blendIntensity = 0.9;
  // 透ける物（金網など userData.noAO）は、陰の計算では無いものとして扱う。
  // そうしないと網が板として扱われ、向こう側の陰が消えて縁に黒いにじみが出る
  const hideForAo = ao.overrideVisibility.bind(ao);
  ao.overrideVisibility = () => {
    hideForAo();
    scene.traverse((o) => { if (o.userData.noAO) o.visible = false; });
  };
  composer.addPass(ao);
  composer.addPass(new OutputPass());

  // AOの半径は「見ている距離」に合わせる（地図なら数十m、席なら数十cm）
  let aoRadius = -1;
  function setAoScale(distance) {
    const r = THREE.MathUtils.clamp(distance * 0.012, 0.35, 30);
    if (Math.abs(r - aoRadius) / Math.max(aoRadius, 0.01) < 0.08) return;
    aoRadius = r;
    ao.updateGtaoMaterial({ radius: r, distanceExponent: 1.6, thickness: r * 1.2, scale: 1.0, samples: 16, screenSpaceRadius: false });
    ao.updatePdMaterial({ lumaPhi: 10, depthPhi: 2, normalPhi: 3, radius: 6, rings: 2, samples: 16 });
  }
  setAoScale(2000);

  const frameFns = new Set();
  const clock = new THREE.Clock();

  // 右パネルが出ているときは、描画の中心を左にずらしてパネルに隠れないようにする
  // （スマホでは下からのシートに隠れないよう、上にずらす）
  const shift = { now: 0, target: 0, nowY: 0, targetY: 0 };
  function applyShift() {
    const w = window.innerWidth, h = window.innerHeight;
    if (Math.abs(shift.now) < 0.5 && Math.abs(shift.nowY) < 0.5) camera.clearViewOffset();
    else camera.setViewOffset(w, h, shift.now, shift.nowY, w, h);
  }

  function resize() {
    const w = window.innerWidth, h = window.innerHeight;
    renderer.setSize(w, h, false);
    composer.setSize(w, h);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    applyShift();
  }
  window.addEventListener("resize", resize);
  resize();

  renderer.setAnimationLoop(() => {
    const dt = Math.min(clock.getDelta(), 0.1);
    if (Math.abs(shift.target - shift.now) > 0.5 || Math.abs(shift.targetY - shift.nowY) > 0.5) {
      const k = Math.min(1, dt * 4);
      shift.now += (shift.target - shift.now) * k;
      shift.nowY += (shift.targetY - shift.nowY) * k;
      if (Math.abs(shift.target - shift.now) <= 0.5) shift.now = shift.target;
      if (Math.abs(shift.targetY - shift.nowY) <= 0.5) shift.nowY = shift.targetY;
      applyShift();
    }
    for (const fn of frameFns) fn(dt);
    composer.render(dt);
  });

  return {
    renderer, scene, camera, sun,
    onFrame: (fn) => frameFns.add(fn),
    setViewShift: (x, y = 0) => { shift.target = x; shift.targetY = y; },
    setShadowFocus, setAoScale,
  };
}
