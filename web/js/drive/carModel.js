// 走行モードのマシン（assets/models/f1-car.glb。pipeline/model_f1_car.py が書く。実寸：全長5.48m・幅2.00m・軸距3.60m）
// 原点は前後の車軸の真ん中の路面、進む向きが +z
import * as THREE from "three";
import { gltfLoader } from "../scene/models.js";

const WHEEL_R = 0.36;

// 車の影。全体の影の地図は動く車のために毎コマ描き直すと重いので、太陽から見た車の形だけを小さな絵に描き、
// 路面に置いた板へ太陽の向きで写す
function createShadow(world, model) {
  const R = 3.6, SIZE = 512;
  const rt = new THREE.WebGLRenderTarget(SIZE, SIZE, { depthBuffer: false });
  const scene = new THREE.Scene();
  const black = new THREE.MeshBasicMaterial({ color: 0xffffff, side: THREE.DoubleSide });
  const copy = model.clone(true);
  copy.traverse((o) => { if (o.isMesh) o.material = black; });
  scene.add(copy);
  const sun = new THREE.Vector3(...world.look.light.sun.dir).normalize();
  const cam = new THREE.OrthographicCamera(-R, R, R, -R, 0.1, 40);
  cam.position.copy(sun).multiplyScalar(20);
  cam.lookAt(0, 0, 0);
  cam.updateMatrixWorld();
  const toLight = new THREE.Matrix4().multiplyMatrices(cam.projectionMatrix, cam.matrixWorldInverse);
  const mat = new THREE.ShaderMaterial({
    uniforms: { map: { value: rt.texture }, toLight: { value: toLight }, origin: { value: new THREE.Vector3() }, dark: { value: 0.62 } },
    vertexShader: `uniform mat4 toLight; uniform vec3 origin; varying vec2 vUv;
      void main() {
        vec4 w = modelMatrix * vec4( position, 1.0 );
        vUv = ( toLight * vec4( w.xyz - origin, 1.0 ) ).xy * 0.5 + 0.5;
        gl_Position = projectionMatrix * viewMatrix * w;
      }`,
    fragmentShader: `uniform sampler2D map; uniform float dark; varying vec2 vUv;
      void main() {
        float a = 0.0;
        for ( int i = -2; i <= 2; i ++ ) for ( int j = -2; j <= 2; j ++ ) a += texture2D( map, vUv + vec2( float( i ), float( j ) ) * 0.0022 ).r;
        vec2 e = step( abs( vUv - 0.5 ), vec2( 0.49 ) );
        gl_FragColor = vec4( 0.0, 0.0, 0.0, a / 25.0 * dark * e.x * e.y );
      }`,
    transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -4, polygonOffsetUnits: -8,
  });
  const quad = new THREE.Mesh(new THREE.PlaneGeometry(10, 10).rotateX(-Math.PI / 2), mat);
  quad.position.y = 0.02;
  quad.userData.noAO = true;
  quad.renderOrder = -1;
  const last = new THREE.Quaternion(0, 0, 0, 0);   // まだ描いていない
  const keepColor = new THREE.Color();
  return {
    quad,
    update(group) {
      mat.uniforms.origin.value.copy(group.position);
      if (Math.abs(last.dot(group.quaternion)) > 0.9999999) return;   // 向きが変わったときだけ描く
      last.copy(group.quaternion);
      copy.quaternion.copy(group.quaternion);
      const r = world.renderer, alpha = r.getClearAlpha(), target = r.getRenderTarget();
      r.getClearColor(keepColor);
      r.setClearColor(0x000000, 0);
      r.setRenderTarget(rt);
      r.clear();
      r.render(scene, cam);
      r.setRenderTarget(target);
      r.setClearColor(keepColor, alpha);
    },
  };
}

// 塗装の上の透明な層（空と太陽がくっきり映る）。塗装の面だけに使う。スマホでは画素の計算を増やさないように付けない
const coats = new Map();
function coat(mat) {
  if (!coats.has(mat)) {
    const m = new THREE.MeshPhysicalMaterial({ clearcoat: 1, clearcoatRoughness: 0.06 });
    THREE.MeshStandardMaterial.prototype.copy.call(m, mat);
    m.defines = { STANDARD: "", PHYSICAL: "" };   // copy が STANDARD だけに戻すので、付け直す
    coats.set(mat, m);
  }
  return coats.get(mat);
}

export async function loadCar(world) {
  const gltf = await (await gltfLoader(world.renderer)).loadAsync("assets/models/f1-car.glb");
  const model = gltf.scene;
  const aniso = Math.min(8, world.renderer.capabilities.getMaxAnisotropy());
  const coated = world.look.qualityName !== "mobile" && world.look.qualityName !== "draft";
  model.traverse((o) => {
    if (!o.isMesh) return;
    if (coated && o.material.name === "livery") o.material = coat(o.material);
    o.castShadow = false;       // 影は createShadow
    o.receiveShadow = true;     // スタンドや橋の影には入る
    if (o.material.map) o.material.map.anisotropy = aniso;
  });
  const shadow = createShadow(world, model);
  const group = new THREE.Group();
  group.name = "マシン";
  group.rotation.order = "YXZ";
  group.add(model, shadow.quad);
  const part = (name) => model.getObjectByName(name);
  const wheels = ["FL", "FR", "RL", "RR"].map((k) => part(`wheel_${k}`));
  const hubs = ["FL", "FR"].map((k) => part(`hub_${k}`));
  const body = part("body");
  try { await world.compile(group); } catch { /* 描くときに組み立てる */ }

  let spin = 0;
  return {
    group,
    // steer … 前輪の角度(rad) / pitch・roll … 車体だけの沈み込み(rad)
    pose(dt, { speed, steer, pitch, roll }) {
      spin = (spin + (speed / WHEEL_R) * dt) % (Math.PI * 2);
      for (const w of wheels) w.rotation.x = spin;
      for (const h of hubs) h.rotation.y = steer;
      body.rotation.x = pitch;
      body.rotation.z = roll;
    },
    updateShadow() { group.updateMatrixWorld(); shadow.update(group); },
  };
}
