// レンダラー・シーン・光・毎フレームの更新ループ
//
// 白い模型を「立体の塊」として見せるための3つの工夫：
//   1. GTAO（アンビエントオクルージョン）… 物が接する所・へこんだ所に柔らかい陰を入れる
//   2. 影の範囲を見ている場所に合わせて動かす … 近づくほど影がくっきりする
//   3. 空の光＋太陽の2灯 … 面の向きごとに明るさが変わり、形が読める
//
// 電池を減らす工夫（見た目は変えない）：
//   ・描くのは最大60コマ/秒。操作していないときは30、しばらく触らない・別の窓を見ているときは15〜10
//   ・影は「影の範囲が変わったとき」だけ描き直す（＋観覧車のために2秒ごと）
//   ・AO はカメラが止まっているあいだは前の結果を使い回す（重ねる処理だけ毎回）
//
// 光・色・トーン・画質の数値は assets/look.json（js/scene/look.js）に置く。ここには数値を書かない
import * as THREE from "three";
import { EffectComposer } from "three/addons/postprocessing/EffectComposer.js";
import { RenderPass } from "three/addons/postprocessing/RenderPass.js";
import { GTAOPass } from "three/addons/postprocessing/GTAOPass.js";
import { OutputPass } from "three/addons/postprocessing/OutputPass.js";
import { RGBELoader } from "three/addons/loaders/RGBELoader.js";
import { resolveLook, color } from "./look.js";

// 空の画像（HDRI）：look.json の light.env。読めなかったとき・?env=0 のときは、空色ライト（HemisphereLight）と紙色の背景のまま
const ENV_ON = new URLSearchParams(location.search).get("env") !== "0";

export function createWorld(canvas, look = resolveLook(null)) {
  const L = look.light, R = look.render, Q = look.q;
  const SUN_DIR = new THREE.Vector3(...L.sun.dir).normalize();
  // 画面の縁のギザギザは、仕上げ（composer）の途中の絵で MSAA をかけて消す。
  // composer を通すと renderer の antialias は効かないので、画面に直接描くときの分だけにする
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: Q.msaa === 0, powerPreference: "default" });
  // 画質（look.json の quality）：draft は半分の大きさ、final は発表・録画用
  const dpr = Q.pixelRatio >= 1 ? Math.min(window.devicePixelRatio, Q.pixelRatio) : window.devicePixelRatio * Q.pixelRatio;
  renderer.setPixelRatio(dpr);
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.shadowMap.autoUpdate = false;   // 必要なときだけ needsUpdate で描き直す
  // トーンマップ：既定は Neutral（色相と彩度を変えずに明るい所だけ丸める。Blender の「Standard」に近い）。
  // ACES は全体がくすんで黄ばむので、HEX で決めた色がそのまま出ない
  renderer.toneMapping = look.toneMapping;
  renderer.toneMappingExposure = R.exposure;
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.info.autoReset = false;          // 1コマぶん（影・AO・仕上げを含む）をまとめて数える（計測用）

  const scene = new THREE.Scene();
  scene.background = color(R.background);
  scene.fog = new THREE.Fog(color(R.fog.color), R.fog.near, R.fog.far);

  const camera = new THREE.PerspectiveCamera(35, 1, 0.3, 20000);
  let forceRedraw = true;   // 次のコマで影とAOを必ず描き直す

  const hemi = new THREE.HemisphereLight(color(L.hemi.sky), color(L.hemi.ground), L.hemi.intensity);
  scene.add(hemi);
  const sun = new THREE.DirectionalLight(color(L.sun.color), L.sun.intensity);
  sun.castShadow = true;
  sun.shadow.mapSize.set(Q.shadowMap, Q.shadowMap);
  sun.shadow.camera.near = 1;
  sun.shadow.camera.far = 6000;
  scene.add(sun, sun.target);

  // 影を落とす範囲：focus を中心に size m 四方
  const lastShadow = { x: NaN, y: NaN, z: NaN, s: NaN };
  function setShadowFocus(focus, size) {
    const s = THREE.MathUtils.clamp(size, 40, 1600);
    // 影の格子と1テクセル単位でそろえて、カメラが動いても影がちらつかないようにする
    const texel = (2 * s) / sun.shadow.mapSize.x;
    const fx = Math.round(focus.x / texel) * texel;
    const fz = Math.round(focus.z / texel) * texel;
    // 範囲が前と同じなら描き直さない（止まっているあいだ影の計算はゼロ）
    if (fx === lastShadow.x && fz === lastShadow.z && s === lastShadow.s && Math.abs(focus.y - lastShadow.y) < texel) return;
    lastShadow.x = fx; lastShadow.y = focus.y; lastShadow.z = fz; lastShadow.s = s;
    renderer.shadowMap.needsUpdate = true;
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
  // 途中の絵は HalfFloat（明るい所を飛ばさずにトーンマップへ渡す）＋ MSAA
  const rt = new THREE.WebGLRenderTarget(1, 1, { type: THREE.HalfFloatType, samples: Q.msaa });
  const composer = new EffectComposer(renderer, rt);
  composer.setPixelRatio(dpr);
  composer.addPass(new RenderPass(scene, camera));
  const ao = new GTAOPass(scene, camera, 1, 1);
  ao.output = GTAOPass.OUTPUT.Default;
  ao.blendIntensity = L.ao.intensity;
  // 透ける物（金網など userData.noAO）は、陰の計算では無いものとして扱う。
  // そうしないと網が板として扱われ、向こう側の陰が消えて縁に黒いにじみが出る
  const hideForAo = ao.overrideVisibility.bind(ao);
  ao.overrideVisibility = () => {
    hideForAo();
    scene.traverse((o) => { if (o.userData.noAO) o.visible = false; });
  };
  // カメラが動いていないときは、陰の計算（法線を描く・AO・ぼかし）を飛ばして前の結果を重ねるだけにする。
  // 動く車は noAO なので、前の結果に車の陰が残ることはない
  let aoReuse = false;
  const fullAo = ao.render.bind(ao);
  ao.render = (r, writeBuffer, readBuffer, dt, mask) => {
    if (!aoReuse) return fullAo(r, writeBuffer, readBuffer, dt, mask);
    const out = ao.renderToScreen ? null : writeBuffer;
    ao.copyMaterial.uniforms.tDiffuse.value = readBuffer.texture;
    ao.copyMaterial.blending = THREE.NoBlending;
    ao.renderPass(r, ao.copyMaterial, out);
    ao.blendMaterial.uniforms.intensity.value = ao.blendIntensity;
    ao.blendMaterial.uniforms.tDiffuse.value = ao.pdRenderTarget.texture;
    ao.renderPass(r, ao.blendMaterial, out);
  };
  composer.addPass(ao);
  composer.addPass(new OutputPass());

  // AOの半径は「見ている距離」に合わせる（地図なら数十m、席なら数十cm）
  let aoRadius = -1;
  function setAoScale(distance) {
    const r = THREE.MathUtils.clamp(distance * 0.012, 0.35, 30);
    if (Math.abs(r - aoRadius) / Math.max(aoRadius, 0.01) < 0.08) return;
    aoRadius = r;
    forceRedraw = true;
    ao.updateGtaoMaterial({ radius: r, distanceExponent: 1.6, thickness: r * 1.2, scale: 1.0, samples: Q.aoSamples, screenSpaceRadius: false });
    ao.updatePdMaterial({ lumaPhi: 10, depthPhi: 2, normalPhi: 3, radius: 6, rings: 2, samples: Q.aoSamples });
  }
  setAoScale(2000);

  const frameFns = new Set();
  const renderedFns = new Set();   // 描いた直後に呼ぶ（計測用）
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
    forceRedraw = true;
    wake();
  }

  // ── 描く間隔 ──
  //   操作中・カメラ移動中 … 60コマ/秒（120Hz などの画面でもこれ以上は描かない）
  //   見ているだけ        … 30コマ/秒（走る車・観覧車がなめらかに見える下限）
  //   20秒触っていない    … 15コマ/秒
  //   ほかの窓を見ている  … 10コマ/秒（タブが隠れたらブラウザが止める）
  const now = () => performance.now();
  let hotUntil = 0, lastInput = now(), nextFrame = 0;
  function wake(ms = 700) {
    const t = now();
    hotUntil = Math.max(hotUntil, t + ms);
    lastInput = t;
    nextFrame = Math.min(nextFrame, t);   // 間引き中でも、次のコマからすぐ反応する
  }
  for (const ev of ["pointerdown", "pointermove", "wheel", "keydown", "touchstart"]) {
    window.addEventListener(ev, () => wake(), { passive: true });
  }
  window.addEventListener("focus", () => wake());
  function frameInterval(t) {
    if (t < hotUntil) return 1000 / 60;
    if (!document.hasFocus()) return 1000 / 10;
    return t - lastInput > 20000 ? 1000 / 15 : 1000 / 30;
  }

  window.addEventListener("resize", resize);
  resize();

  // カメラが前のコマから動いたか（AOを描き直すかどうか）
  const lastView = new Float64Array(32);
  function viewChanged() {
    camera.updateMatrixWorld();
    const a = camera.matrixWorld.elements, b = camera.projectionMatrix.elements;
    let moved = false;
    for (let i = 0; i < 16; i++) {
      if (lastView[i] !== a[i] || lastView[16 + i] !== b[i]) moved = true;
      lastView[i] = a[i]; lastView[16 + i] = b[i];
    }
    return moved;
  }

  // シェーダーを裏で（画面を止めずに）組み立てる。object はまだ scene に入っていなくてよい。
  // 画面は仕上げ（composer）を通すので、描き先は画面でなく途中の絵（トーンマップなし）。同じ条件で組み立てる。
  // 影（深さ）と AO（法線）を描くときは物ごとに別のシェーダーを使うので、材質を一時的に差し替えてそれも組み立てる
  const SHADOW_SIDE = { [THREE.FrontSide]: THREE.BackSide, [THREE.BackSide]: THREE.FrontSide, [THREE.DoubleSide]: THREE.DoubleSide };
  const depthOf = new WeakMap();
  function shadowDepth(mat) {   // 影の描き方（WebGLShadowMap）と同じ設定の深さの材質
    let d = depthOf.get(mat);
    if (!d) {
      d = new THREE.MeshDepthMaterial({ depthPacking: THREE.RGBADepthPacking });
      d.side = mat.shadowSide ?? SHADOW_SIDE[mat.side];
      d.map = mat.map ?? null;
      d.alphaMap = mat.alphaMap ?? null;
      d.alphaTest = mat.alphaTest ?? 0;
      d.displacementMap = mat.displacementMap ?? null;
      d.displacementScale = mat.displacementScale ?? 1;
      depthOf.set(mat, d);
    }
    return d;
  }
  // target：光（と霧）をとる場面。noFog：影は霧なしで描くので、霧を外して組み立てる
  function compileAs(object, pick, target = scene, noFog = false) {
    const saved = [];
    object.traverse((o) => {
      if (!o.material) return;
      const m = Array.isArray(o.material) ? o.material.map((x) => pick(o, x) ?? x) : pick(o, o.material);
      if (!m) return;
      saved.push([o, o.material]);
      o.material = m;
    });
    const fog = target.fog;
    if (noFog) target.fog = null;
    renderer.setRenderTarget(composer.readBuffer);
    try {
      return renderer.compileAsync(object, camera, target);
    } finally {
      renderer.setRenderTarget(null);
      target.fog = fog;
      for (const [o, m] of saved) o.material = m;
    }
  }
  function compile(object) {
    return Promise.all([
      compileAs(object, () => null),
      compileAs(object, (o, m) => (o.castShadow ? shadowDepth(m) : null), scene, true),
      compileAs(object, (o) => (o.userData.noAO ? null : ao.normalMaterial)),
    ]);
  }
  // AO の計算とぼかし・重ねる処理（画面いっぱいの四角に描く。光の無い場面として描かれる）
  function compilePasses() {
    const quads = new THREE.Scene(), geo = new THREE.PlaneGeometry(2, 2);
    for (const m of [ao.gtaoMaterial, ao.pdMaterial, ao.copyMaterial, ao.blendMaterial]) quads.add(new THREE.Mesh(geo, m));
    return compileAs(quads, () => null, quads).finally(() => geo.dispose());
  }
  // 空の画像を読み、反射・環境光（scene.environment）と空の背景にする。失敗したら何も変えない（従来のライトのまま）。
  // シェーダーの組み立て（prepare）より前に済ませる：後から環境を足すと、全部の材質が組み直しになって固まるため
  async function loadEnvironment() {
    if (!ENV_ON) return;
    const pmrem = new THREE.PMREMGenerator(renderer);
    try {
      const timeout = new Promise((_, rej) => setTimeout(() => rej(new Error("timeout")), 10000));
      const hdr = await Promise.race([new RGBELoader().loadAsync(L.env.url), timeout]);
      hdr.mapping = THREE.EquirectangularReflectionMapping;
      scene.environment = pmrem.fromEquirectangular(hdr).texture;
      scene.environmentIntensity = L.env.intensity;
      scene.background = scene.environment;
      scene.backgroundIntensity = L.env.backgroundIntensity;
      hemi.intensity = L.hemi.withEnv;   // 空の画像があるときは、全体を均一に照らす空色ライトを弱める
      hdr.dispose();
    } catch (err) {
      console.warn("空の画像（HDRI）を読めなかったので、従来のライトで表示します", err);
    } finally {
      pmrem.dispose();
    }
  }

  // 起動時は、組み立て終わるまで描かない（最初のコマで全部を一度に組み立てると、画面が長く固まる）
  let held = false;
  async function prepare() {
    held = true;
    await loadEnvironment();
    try {
      await Promise.all([compile(scene), compilePasses()]);
    } catch (err) {
      console.warn("シェーダーを先に組み立てられませんでした", err);
    }
    held = false;
    wake();
  }

  let lastRefresh = 0;
  renderer.setAnimationLoop((time) => {
    if (held) return;
    const t = time ?? now();
    if (t < nextFrame - 2) return;                        // まだ描く時刻でない（2ms の余裕）
    const interval = frameInterval(t);
    nextFrame = Math.max(nextFrame + interval, t);
    const dt = Math.min(clock.getDelta(), 0.1);
    if (Math.abs(shift.target - shift.now) > 0.5 || Math.abs(shift.targetY - shift.nowY) > 0.5) {
      const k = Math.min(1, dt * 4);
      shift.now += (shift.target - shift.now) * k;
      shift.nowY += (shift.targetY - shift.nowY) * k;
      if (Math.abs(shift.target - shift.now) <= 0.5) shift.now = shift.target;
      if (Math.abs(shift.targetY - shift.nowY) <= 0.5) shift.nowY = shift.targetY;
      applyShift();
      wake(200);
    }
    for (const fn of frameFns) fn(dt);
    // 2秒ごとに影とAOを描き直す（観覧車がゆっくり回るぶん・見落とした変化の取りこぼし防止）
    if (t - lastRefresh > 2000) { forceRedraw = true; lastRefresh = t; }
    const moved = viewChanged();
    if (forceRedraw) renderer.shadowMap.needsUpdate = true;
    aoReuse = !moved && !forceRedraw;
    forceRedraw = false;
    const shadow = renderer.shadowMap.needsUpdate;
    renderer.info.reset();
    const t0 = now();
    composer.render(dt);
    if (renderedFns.size) {
      const frame = { t, cpuMs: now() - t0, calls: renderer.info.render.calls, triangles: renderer.info.render.triangles, shadow, aoFull: !aoReuse };
      for (const fn of renderedFns) fn(frame);
    }
  });

  return {
    renderer, scene, camera, sun, composer, look,
    onFrame: (fn) => frameFns.add(fn),
    onRendered: (fn) => { renderedFns.add(fn); return () => renderedFns.delete(fn); },
    wake,                                        // しばらく60コマ/秒で描く（演出・操作中）
    prepare,                                     // 起動時：シェーダーを裏で組み立ててから描き始める（Promise）
    compile,                                     // 後から足す物のシェーダーを裏で組み立てる（Promise）
    invalidate: () => { forceRedraw = true; },   // 形が変わった（屋根を外した等）：影とAOを描き直す
    setViewShift: (x, y = 0) => { shift.target = x; shift.targetY = y; },
    setShadowFocus, setAoScale,
  };
}
