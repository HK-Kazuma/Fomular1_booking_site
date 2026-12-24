// レンダラー・シーン・光・毎フレームの更新ループ
//
// 白い模型を「立体の塊」として見せるための3つの工夫：
//   1. GTAO（アンビエントオクルージョン）… 物が接する所・へこんだ所に柔らかい陰を入れる
//   2. 影の範囲を見ている場所に合わせて動かす … 近づくほど影がくっきりする
//   3. 空の光＋太陽の2灯 … 面の向きごとに明るさが変わり、形が読める
//
// 電池を減らす工夫（見た目は変えない）：
//   ・描くのは最大60コマ/秒。操作していないときは30、しばらく触らない・別の窓を見ているときは15〜10
//   ・影は「影の範囲が変わったとき」だけ描き直す（＋観覧車のために2秒ごと）。カメラが動いているあいだは少し広めに描いておき、
//     見ている範囲がそこからはみ出すまで使い回す。止まったらぴったりの範囲で描き直す
//   ・AO はカメラが止まっているあいだは前の結果を使い回す（重ねる処理だけ毎回）
//   ・手前の物から順に描く（後ろに隠れる画素の色を計算しない）
//   ・カメラが動いているあいだは AO を粗く計算する。止まったら元の細かさで描き直す
//
// 光・色・トーン・画質の数値は assets/look.json（js/scene/look.js）に置く。ここには数値を書かない
import * as THREE from "three";
import { EffectComposer } from "three/addons/postprocessing/EffectComposer.js";
import { RenderPass } from "three/addons/postprocessing/RenderPass.js";
import { GTAOPass } from "three/addons/postprocessing/GTAOPass.js";
import { OutputPass } from "three/addons/postprocessing/OutputPass.js";
import { Pass } from "three/addons/postprocessing/Pass.js";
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

  // 手前の物から順に描く。Three.js の標準は物の原点までの距離で並べるが、ここの形は結合してあって原点がほぼ全部 (0,0,0) なので、
  // 標準のままだと順番がでたらめになり、後ろに隠れる画素まで色を計算してしまう。形を囲む球の中心までの距離で並べる
  const sortKey = new Map(), sortSphere = new THREE.Sphere();
  let sortFrame = -1;
  function distanceKey(o) {
    if (sortFrame !== renderer.info.render.frame) { sortFrame = renderer.info.render.frame; sortKey.clear(); }
    let k = sortKey.get(o);
    if (k === undefined) {
      const owner = o.isInstancedMesh ? o : o.geometry;
      if (!owner.boundingSphere) owner.computeBoundingSphere();
      sortSphere.copy(owner.boundingSphere).applyMatrix4(o.matrixWorld);
      k = sortSphere.center.distanceToSquared(camera.position);
      sortKey.set(o, k);
    }
    return k;
  }
  const nearFirst = (a, b) => a.groupOrder - b.groupOrder || a.renderOrder - b.renderOrder
    || distanceKey(a.object) - distanceKey(b.object) || a.id - b.id;
  renderer.setOpaqueSort(nearFirst);
  // AO の法線は全部の物を1つの材質で描く。同じ材質で種類の違う物（複数まとめて描く物・普通の物）を行き来すると、
  // そのたびに材質の設定を調べ直して CPU を使うので、種類ごとにまとめてから手前の順にする
  const kind = (o) => (o.isInstancedMesh ? (o.instanceColor ? 2 : 1) : 0);
  const byKind = (a, b) => kind(a.object) - kind(b.object) || nearFirst(a, b);

  const scene = new THREE.Scene();
  scene.background = color(R.background);
  scene.fog = new THREE.Fog(color(R.fog.color), R.fog.near, R.fog.far);

  // 席に座ったときだけ、遠くを空の色にかすませる（look.json の seatView.fog）。切り替わりが見えないよう、少しずつ変える
  const farFog = { color: scene.fog.color.clone(), near: scene.fog.near, far: scene.fog.far };
  const seatFog = look.seatView.fog && { ...look.seatView.fog, color: color(look.seatView.fog.color) };
  const haze = { now: 0, to: 0 };
  // 地平線のあたりの空に、かすみと同じ色の帯を重ねる（空の画像の地平線は灰色の雲で、かすんだ地面とのあいだに線が見えるため）
  const band = new THREE.Mesh(
    new THREE.CylinderGeometry(1, 1, 1, 48, 1, true).translate(0, 0.5, 0),
    new THREE.ShaderMaterial({
      uniforms: { tint: { value: seatFog ? seatFog.color : farFog.color }, amount: { value: 0 } },
      vertexShader: "varying float h; void main() { h = position.y; gl_Position = projectionMatrix * modelViewMatrix * vec4( position, 1.0 ); }",
      fragmentShader: "uniform vec3 tint; uniform float amount; varying float h; void main() { float a = 1.0 - h; gl_FragColor = vec4( tint, amount * a * a * a ); }",
      transparent: true, depthWrite: false, side: THREE.BackSide,
    }),
  );
  band.scale.set(15000, 7500, 15000);
  band.frustumCulled = false;
  band.renderOrder = -1;     // 透ける物（金網など）より先に描く
  band.visible = false;
  band.userData.noAO = true;
  band.name = "地平線のかすみ";
  scene.add(band);
  const sky = { far: L.env.backgroundIntensity, seat: look.seatView.skyIntensity ?? L.env.backgroundIntensity };
  function updateHaze(dt) {
    if (haze.now > 0) band.position.set(camera.position.x, camera.position.y - 60, camera.position.z);
    if (!seatFog || haze.now === haze.to) return;
    const d = haze.to - haze.now;
    haze.now = Math.abs(d) < 0.004 ? haze.to : haze.now + d * (1 - Math.exp(-dt / 0.35));
    band.visible = haze.now > 0;
    band.material.uniforms.amount.value = haze.now;
    if (scene.environment) scene.backgroundIntensity = THREE.MathUtils.lerp(sky.far, sky.seat, haze.now);
    scene.fog.color.lerpColors(farFog.color, seatFog.color, haze.now);
    // 距離は対数でつなぐ（5000m → 180m を、見た目に一定の速さで）
    scene.fog.near = Math.exp(THREE.MathUtils.lerp(Math.log(farFog.near), Math.log(seatFog.near), haze.now));
    scene.fog.far = Math.exp(THREE.MathUtils.lerp(Math.log(farFog.far), Math.log(seatFog.far), haze.now));
    wake(100);
  }

  const camera = new THREE.PerspectiveCamera(35, 1, 0.3, 20000);
  let forceShadow = true, forceAo = true;   // 次のコマで影・AOを必ず描き直す

  const hemi = new THREE.HemisphereLight(color(L.hemi.sky), color(L.hemi.ground), L.hemi.intensity);
  scene.add(hemi);
  const sun = new THREE.DirectionalLight(color(L.sun.color), L.sun.intensity);
  sun.castShadow = true;
  sun.shadow.mapSize.set(Q.shadowMap, Q.shadowMap);
  sun.shadow.camera.near = 1;
  sun.shadow.camera.far = 6000;
  scene.add(sun, sun.target);

  // 影を落とす範囲：focus を中心に size m 四方
  // 影の地図の横・縦の向き（太陽から見た画面の右と上。lookAt と同じ決め方）
  const SUN_RIGHT = new THREE.Vector3(0, 1, 0).cross(SUN_DIR).normalize();
  const SUN_UP = new THREE.Vector3().crossVectors(SUN_DIR, SUN_RIGHT);
  const LOOK_SHADOW_STEP = 6;   // 席で見回しているあいだは、範囲の中心がこの距離(m)動くまで影を描き直さない
  const MOVE_MARGIN = 1.3;      // カメラが動いているあいだは、影の範囲をこの倍に広げて描いておく
  const MOVE_COARSEST = 2;      // 広げた範囲が、いま要る範囲のこの倍を超えたら（近づいて影が粗くなったら）描き直す
  const lastShadow = { u: NaN, v: NaN, s: NaN };
  function setShadowFocus(focus, size) {
    const need = THREE.MathUtils.clamp(size, 40, 1600);
    const fu = focus.dot(SUN_RIGHT), fv = focus.dot(SUN_UP);
    const off = Math.hypot(fu - lastShadow.u, fv - lastShadow.v);
    let s = need;
    if (camMoving()) {
      if (lookAround) {
        if (s === lastShadow.s && off < lookStep) return;
      } else {
        // 飛行中・ズーム中は毎コマ範囲が変わる。前に描いた範囲に収まっていれば、そのまま使う
        if (off + need <= lastShadow.s && lastShadow.s <= need * MOVE_COARSEST) return;
        s = need * MOVE_MARGIN;
      }
    }
    // 影の地図の格子と1テクセル単位でそろえて、カメラが動いても影がちらつかないようにする
    const texel = (2 * s) / sun.shadow.mapSize.x;
    const u = Math.round(fu / texel) * texel, v = Math.round(fv / texel) * texel;
    // 範囲が前と同じなら描き直さない（止まっているあいだ影の計算はゼロ）
    if (u === lastShadow.u && v === lastShadow.v && s === lastShadow.s) return;
    lastShadow.u = u; lastShadow.v = v; lastShadow.s = s;
    renderer.shadowMap.needsUpdate = true;
    sun.target.position.copy(focus).addScaledVector(SUN_RIGHT, u - fu).addScaledVector(SUN_UP, v - fv);
    sun.position.copy(sun.target.position).addScaledVector(SUN_DIR, 3000);
    const c = sun.shadow.camera;
    c.left = -s; c.right = s; c.top = s; c.bottom = -s;
    c.updateProjectionMatrix();
    sun.shadow.bias = -0.00002 * s;
    sun.shadow.normalBias = Math.max(0.02, s * 0.0006);
  }

  // カメラが動いているあいだ（止まって MOVE_SETTLE ms たつまで）だけ、影と AO の手間を減らす。lookAround … 席で見回しているか
  const MOVE_SETTLE = 160;
  let lookAround = false, lookStep = LOOK_SHADOW_STEP, movedAt = -Infinity, frameTime = 0;
  const camMoving = () => frameTime - movedAt < MOVE_SETTLE;
  setShadowFocus(new THREE.Vector3(), 1500);

  // ── 後処理（AO） ──
  // 途中の絵は HalfFloat（明るい所を飛ばさずにトーンマップへ渡す）＋ MSAA。
  // 深さは AO 用に別の絵へ描くので、MSAA の深さを1画素ぶんにまとめる処理（resolve）は要らない
  const rt = new THREE.WebGLRenderTarget(1, 1, { type: THREE.HalfFloatType, samples: Q.msaa, resolveDepthBuffer: false });
  const composer = new EffectComposer(renderer, rt);
  composer.setPixelRatio(dpr);
  composer.addPass(new RenderPass(scene, camera));
  const ao = new GTAOPass(scene, camera, 1, 1);
  // カメラが動いているあいだ用の、解像度を下げた AO。作業用の絵を別に持ち、切り替えるときに作り直さない（作り直すと一瞬止まる）。
  // 下げるのは AO の計算とぼかしだけ。深さと法線は ao の全解像度の絵を読む（深さまで粗くすると、斜めに見える面が暗くなる）
  const lookAo = Q.lookAoScale < 1 ? new GTAOPass(scene, camera, 1, 1) : ao;
  if (lookAo !== ao) {
    lookAo.setGBuffer(ao.depthTexture, ao.normalTexture);
    // 粗い画素の中心は、細かい画素の境目に当たる。そのまま深さを読むと位置が半画素ずれて、遠くの斜めの面が暗くなるので、
    // 細かい画素の中心にそろえて読む。ao は解像度が同じなので、そろえても結果は変わらない。
    // 2つを同じシェーダーにしておくと組み立てが1回で済み、初めて切り替わるコマで画面が止まらない
    for (const m of [ao, lookAo].flatMap((p) => [p.gtaoMaterial, p.pdMaterial])) {
      const [head, body] = m.fragmentShader.split("void main() {");
      m.fragmentShader = `${head}void main() {
        vec2 fullSize = vec2( textureSize( tDepth, 0 ) );
        vec2 snapUv = ( floor( vUv * fullSize ) + 0.5 ) / fullSize;
        ${body.replaceAll("vUv", "snapUv")}`;
    }
  }
  const aoPasses = new Set([ao, lookAo]);
  // 透ける物（金網など userData.noAO）は、陰の計算では無いものとして扱う。
  // そうしないと網が板として扱われ、向こう側の陰が消えて縁に黒いにじみが出る
  const hideForAo = ao.overrideVisibility.bind(ao);
  ao.overrideVisibility = () => {
    hideForAo();
    scene.traverse((o) => { if (o.userData.noAO) o.visible = false; });
  };
  for (const p of aoPasses) p.output = GTAOPass.OUTPUT.Off;   // 計算だけ。絵に重ねるのは仕上げ（下の output）
  // カメラが動いていないときは、陰の計算（法線を描く・AO・ぼかし）を飛ばして前の結果を重ねるだけにする。
  // 動く車は noAO なので、前の結果に車の陰が残ることはない
  let aoReuse = false, aoNow = ao;
  const aoPass = new Pass();
  aoPass.needsSwap = false;   // 途中の絵は描き換えない
  aoPass.setSize = (w, h) => {
    ao.setSize(w, h);
    if (lookAo !== ao) lookAo.setSize(Math.ceil(w * Q.lookAoScale), Math.ceil(h * Q.lookAoScale));
  };
  aoPass.render = (r, writeBuffer, readBuffer) => {
    if (aoReuse) return;
    scene.matrixWorldAutoUpdate = false;   // 物の位置は、直前に場面を描いたときに計算済み
    r.setOpaqueSort(byKind);
    if (aoNow !== ao) {   // 深さと法線（ao.render の前半と同じ）
      ao.overrideVisibility();
      ao.renderOverride(r, ao.normalMaterial, ao.normalRenderTarget, 0x7777ff, 1.0);
      ao.restoreVisibility();
    }
    aoNow.render(r, writeBuffer, readBuffer);
    r.setOpaqueSort(nearFirst);
    scene.matrixWorldAutoUpdate = true;
  };
  composer.addPass(aoPass);
  // 仕上げ：AO を掛ける → トーンマップ → 画面の色。AO だけを別に重ねると、MSAA の大きな絵をもう2回描くことになって重い
  const output = new OutputPass();
  output.uniforms.tAo = { value: null };
  output.uniforms.aoIntensity = { value: L.ao.intensity };
  const READ = "gl_FragColor = texture2D( tDiffuse, vUv );";
  output.material.fragmentShader = output.material.fragmentShader
    .replace("uniform sampler2D tDiffuse;", "uniform sampler2D tDiffuse;\n\t\tuniform sampler2D tAo;\n\t\tuniform float aoIntensity;")
    .replace(READ, `${READ}\n\t\t\tgl_FragColor.rgb *= mix( vec3( 1.0 ), texture2D( tAo, vUv ).rgb, aoIntensity );`);
  const drawOutput = output.render.bind(output);
  output.render = (...args) => { output.uniforms.tAo.value = aoNow.gtaoMap; drawOutput(...args); };
  composer.addPass(output);

  // AOの半径は「見ている距離」に合わせる（地図なら数十m、席なら数十cm）
  let aoRadius = -1;
  function setAoScale(distance) {
    const r = THREE.MathUtils.clamp(distance * 0.012, 0.35, 30);
    if (Math.abs(r - aoRadius) / Math.max(aoRadius, 0.01) < 0.08) return;
    aoRadius = r;
    forceAo = true;
    for (const p of aoPasses) {
      p.updateGtaoMaterial({ radius: r, distanceExponent: 1.6, thickness: r * 1.2, scale: 1.0, samples: Q.aoSamples, screenSpaceRadius: false });
      p.updatePdMaterial({ lumaPhi: 10, depthPhi: 2, normalPhi: 3, radius: 6, rings: 2, samples: Q.aoSamples });
    }
  }
  setAoScale(2000);

  const frameFns = new Set();
  const renderedFns = new Set();   // 描いた直後に呼ぶ（計測用）
  const clock = new THREE.Clock();

  // 右パネルが出ているときは、描画の中心を左にずらしてパネルに隠れないようにする
  // （スマホでは下からのシートに隠れないよう、上にずらす）
  const shift = { now: 0, target: 0, nowY: 0, targetY: 0 };
  // 絵の大きさは、画面に出ている canvas の大きさに合わせる（スマホを回した直後の window.innerWidth/Height は、
  // 回す前の値のことがあり、そのまま使うと絵が潰れて見える）
  const viewW = () => canvas.clientWidth || window.innerWidth, viewH = () => canvas.clientHeight || window.innerHeight;
  function applyShift() {
    const w = viewW(), h = viewH();
    if (Math.abs(shift.now) < 0.5 && Math.abs(shift.nowY) < 0.5) camera.clearViewOffset();
    else camera.setViewOffset(w, h, shift.now, shift.nowY, w, h);
  }

  function resize() {
    const w = viewW(), h = viewH();
    renderer.setSize(w, h, false);
    composer.setSize(w, h);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    applyShift();
    forceAo = true;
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
  // window の resize が先に来て、canvas の大きさが後から変わる端末があるので、canvas 自体の変化も見る
  if (window.ResizeObserver) {
    let seenW = viewW(), seenH = viewH();
    new ResizeObserver(() => {
      if (viewW() === seenW && viewH() === seenH) return;
      seenW = viewW(); seenH = viewH();
      resize();
    }).observe(canvas);
  }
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
  // AO の計算とぼかし（画面いっぱいの四角に描く。光の無い場面として描かれる）
  function compilePasses() {
    const quads = new THREE.Scene(), geo = new THREE.PlaneGeometry(2, 2);
    for (const m of [...aoPasses].flatMap((p) => [p.gtaoMaterial, p.pdMaterial])) quads.add(new THREE.Mesh(geo, m));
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

  // ── 端末の速さに合わせる ──
  // 動かしているあいだのコマの間隔を測り、遅れていたら解像度を一段下げる（元には戻さない。行き来すると見た目がちらつくため）。
  // 描き先の作り直しで一瞬止まるので、下げるのは操作が終わってから
  const SLOW_MS = 26, SAMPLES = 45, STEPS = [1, 0.8, 0.65];
  const pace = { last: 0, sum: 0, n: 0, step: 0, lower: false };
  function watchPace(t) {
    if (!look.autoQuality) return;
    const hot = t < hotUntil, gap = t - pace.last;
    pace.last = hot ? t : 0;
    if (!hot) {
      if (pace.lower && pace.step < STEPS.length - 1) {
        const ratio = dpr * STEPS[++pace.step];
        renderer.setPixelRatio(ratio);
        composer.setPixelRatio(ratio);
        forceAo = true;
      }
      pace.lower = false; pace.sum = pace.n = 0;
      return;
    }
    if (gap > 250) return;   // 動かし始め・タブの切り替え・読み込みの引っかかりは数えない
    pace.sum += gap;
    if (++pace.n < SAMPLES) return;
    pace.lower = pace.sum / pace.n > SLOW_MS;
    pace.sum = pace.n = 0;
  }

  let covered = false;   // 画面が案内の板で全部隠れているか（隠れているあいだは描かない）
  let lastRefresh = 0, refreshShadow = true;
  renderer.setAnimationLoop((time) => {
    if (held || covered) return;
    const t = time ?? now();
    if (t < nextFrame - 2) return;                        // まだ描く時刻でない（2ms の余裕）
    const interval = frameInterval(t);
    nextFrame = Math.max(nextFrame + interval, t);
    const dt = Math.min(clock.getDelta(), 0.1);
    frameTime = t;
    watchPace(t);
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
    updateHaze(dt);
    // 影とAOを2秒ごとに描き直す（観覧車がゆっくり回るぶん・見落とした変化の取りこぼし防止）。
    // 同じコマで両方やると一瞬引っかかるので、1秒ずらして交互に
    if (t - lastRefresh > 1000) {
      if (refreshShadow) forceShadow = true; else forceAo = true;
      refreshShadow = !refreshShadow;
      lastRefresh = t;
    }
    const moved = viewChanged();
    if (forceShadow) renderer.shadowMap.needsUpdate = true;
    if (moved) movedAt = t;
    const useAo = camMoving() ? lookAo : ao;
    aoReuse = !moved && !forceAo && useAo === aoNow;
    aoNow = useAo;
    forceShadow = forceAo = false;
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
    invalidate: () => { forceShadow = forceAo = true; },   // 形が変わった（屋根を外した等）：影とAOを描き直す
    setViewShift: (x, y = 0) => { shift.target = x; shift.targetY = y; },
    // 席で見回しているか（影を描き直す条件が変わる）。step … 範囲の中心がこの距離(m)動くまで影を描き直さない
    setLookAround: (on, step = LOOK_SHADOW_STEP) => { lookAround = on; lookStep = step; },
    // 3Dが案内の板で全部隠れたら描くのを止める（トップを下へ送って読んでいるあいだの電池と熱）
    setCovered: (on) => { if (covered === on) return; covered = on; if (!on) wake(); },
    get pixelRatio() { return renderer.getPixelRatio(); },
    setHaze: (v) => { haze.to = v; },             // 遠くのかすみ（0＝上空から、1＝席から）
    setShadowFocus, setAoScale,
  };
}
