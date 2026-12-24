// Blender で作ったモデル（glTF）を、今の自動生成の建物と差し替える
//
// assets/models/models.json に並べたモデルを読む（無ければ何もしない）：
//   {
//     "models": [{
//       "id": "pit-building",
//       "file": "pit-building.glb",
//       "replaces": ["123456"],   // 隠す建物のID（structures.json の buildings[].id ＝ OSM の way の番号）
//       "position": [0, 0, 0],    // 省略可。Blender で「原点＝サーキット中心、高さ＝標高」で作ったなら不要
//       "rotation": 0,            // 省略可。上から見て反時計回りの角度（度）
//       "scale": 1,               // 省略可
//       "near": 1200,             // 省略可。カメラがこの距離(m)より近いときだけモデル、遠いときは今の箱
//       "castShadow": true,       // 省略可。false なら影を落とさない（影の描き直しが軽くなる）
//       "replacesRoofs": ["V2"],  // 省略可。モデルが屋根を持つスタンド（structures.js の自動の屋根を隠す）
//       "hideWith": { "roof-V2": ["V1", "V2"] },  // 省略可。上から席を選ぶとき、そのスタンドを選んでいたら隠す部分（glTF のノード名）
//       "replacesFence": [[x, z], …]  // 省略可。この多角形の内側の自動の金網・OSM の壁（structures.js）・道路（surroundings.js）を隠す
//       "replacesKerbs": [[x, z], …]  // 省略可。この多角形の内側の自動の縁石（track.js）を隠す（モデルが縁石を持つとき）
//     }]
//   }
//
// 座標：Blender の X＝東、Y＝北、Z＝上（メートル）。glTF に「+Y が上」で書き出すと、そのままサイトの座標になる。
// 読み込み：near があるモデルは、近づいたとき（near の1.5倍）に初めて読む。無いモデルは起動のあとすぐ読む。
// 読み込むまで・遠くにいるあいだは、structures.js が残しておいた今の形（proxy）を見せる。
import * as THREE from "three";
import { addDetailByName, detailOn } from "./detail.js";

const GLASS = new THREE.Color(0.2, 0.26, 0.31);
const BASE = "assets/models/";
const PREFETCH = 1.5;     // near のこの倍の距離まで近づいたら読み始める
const HYSTERESIS = 1.05;  // 境目でモデルと箱が行ったり来たりしないように

// glTF の読み込み部品（約200KB）は、モデルを初めて読むときに読む（モデルが無ければ読まない）
let loader = null;
export function gltfLoader(renderer) {
  loader ??= (async () => {
    const [{ GLTFLoader }, { KTX2Loader }, { MeshoptDecoder }] = await Promise.all([
      import("three/addons/loaders/GLTFLoader.js"),
      import("three/addons/loaders/KTX2Loader.js"),
      import("three/addons/libs/meshopt_decoder.module.js"),
    ]);
    const ktx2 = new KTX2Loader().setTranscoderPath("vendor/addons/libs/basis/").detectSupport(renderer);
    return new GLTFLoader().setKTX2Loader(ktx2).setMeshoptDecoder(MeshoptDecoder);
  })();
  return loader;
}

export function createModels(data, world, structures) {
  const proxies = structures.proxies;
  const autoRoofs = structures.roofs ?? new Map();
  let hiddenFor = null;   // いま上から席を選んでいるスタンド（そのスタンドにかぶる部分を隠す）
  const group = new THREE.Group();
  group.name = "models";
  const list = data.models?.models ?? [];
  const aniso = Math.min(8, world.renderer.capabilities.getMaxAnisotropy());
  const camPos = new THREE.Vector3();

  const entries = list.map((m) => {
    const ids = [...(m.replaces ?? []), ...(m.replacesFence ? [`fence-${m.id}`, `roads-${m.id}`] : []), ...(m.replacesKerbs ? [`kerbs-${m.id}`] : [])];
    const proxyList = ids.map((id) => proxies.get(String(id))).filter(Boolean);
    // 距離を測る中心：差し替える建物の中心（無ければ position）
    const box = new THREE.Box3();
    for (const p of proxyList) box.expandByObject(p);
    const center = box.isEmpty() ? new THREE.Vector3(...(m.position ?? [0, 0, 0])) : box.getCenter(new THREE.Vector3());
    return { m, proxyList, center, object: null, state: "idle", showing: false };
  });

  function place(obj, m) {
    const [x = 0, y = 0, z = 0] = m.position ?? [];
    obj.position.set(x, y, z);
    obj.rotation.y = THREE.MathUtils.degToRad(m.rotation ?? 0);
    obj.scale.setScalar(m.scale ?? 1);
    obj.traverse((o) => {
      if (!o.isMesh) return;
      o.castShadow = m.castShadow !== false;
      o.receiveShadow = true;
      for (const mat of Array.isArray(o.material) ? o.material : [o.material]) {
        addDetailByName(mat);   // 芝・舗装・砂などの細かなむら
        if (/^(glass|win)$/.test(mat.name) && detailOn()) {   // 窓に空が映るように（濃い色のままだと、青い板に見える）
          mat.metalness = 0.75; mat.roughness = 0.08;
          if (!mat.map) mat.color.lerp(GLASS, 0.6);
        }
        if (mat.name === "water" && detailOn()) mat.roughness = 0.16;   // 池に空が映るように
        for (const v of Object.values(mat)) if (v?.isTexture) v.anisotropy = aniso;
      }
    });
  }

  async function load(e) {
    e.state = "loading";
    try {
      const gltf = await (await gltfLoader(world.renderer)).loadAsync(BASE + e.m.file);
      e.object = gltf.scene;
      e.object.name = e.m.id;
      place(e.object, e.m);
      // 見せる前にシェーダーを裏で組み立てておく（見せたコマで画面が固まらないように）。
      // うまくいかなくても、描くときに組み立てられるのでそのまま進む
      try { await world.compile(e.object); } catch { /* そのまま */ }
      e.object.visible = false;
      group.add(e.object);
      e.state = "ready";
      if (!e.m.near) show(e, true);   // 距離で切り替えないモデルは、読めたらすぐ見せる
      else update();
    } catch (err) {
      e.state = "failed";   // 今の形のまま
      console.warn(`モデル ${e.m.file} を読み込めませんでした`, err);
    }
  }

  function show(e, on) {
    if (e.showing === on || !e.object) return;
    e.showing = on;
    e.object.visible = on;
    for (const p of e.proxyList) p.visible = !on;
    for (const id of e.m.replacesRoofs ?? []) {
      const roof = autoRoofs.get(id);
      if (!roof) continue;
      roof.userData.replaced = on;
      roof.visible = !on && hiddenFor !== id;
    }
    applyHide(e);
    world.invalidate();   // 形が変わったので影とAOを描き直す
    world.wake();
  }

  function update() {
    camPos.setFromMatrixPosition(world.camera.matrixWorld);
    for (const e of entries) {
      if (!e.m.near) continue;
      const d = camPos.distanceTo(e.center);
      if (e.state === "idle" && d < e.m.near * PREFETCH) load(e);
      if (e.state !== "ready") continue;
      if (!e.showing && d < e.m.near) show(e, true);
      else if (e.showing && d > e.m.near * HYSTERESIS) show(e, false);
    }
  }

  if (entries.length) {
    world.onFrame(() => update());
    // 距離で切り替えないモデルは、最初の画面が出てから読む（起動を遅くしない）
    setTimeout(() => { for (const e of entries) if (!e.m.near) load(e); }, 0);
  }

  // 上から席を選ぶあいだ、選んだスタンドにかぶる部分（屋根・上の建物）を隠す
  function applyHide(e) {
    if (!e.object) return;
    for (const [node, standIds] of Object.entries(e.m.hideWith ?? {})) {
      const o = e.object.getObjectByName(node);
      if (o) o.visible = !standIds.includes(hiddenFor);
    }
  }

  return {
    group,
    // 全部のモデルを先に読む（走行モード用。走っている途中で読むと引っかかるため）。1つずつ順に
    async preload() {
      for (const e of entries) {
        if (e.state === "idle") await load(e);
      }
    },
    hideRoof(standId) {
      hiddenFor = standId;
      for (const e of entries) applyHide(e);
    },
    // 動作確認用：各モデルの状態（idle / loading / ready / failed）と、いまモデルを見せているか
    status: () => entries.map((e) => ({ id: e.m.id, state: e.state, showing: e.showing })),
  };
}
