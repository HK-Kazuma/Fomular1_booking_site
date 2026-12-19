// Python（pipeline/build.py）が出力したデータを読み込む。
// scene.json … 地形の範囲、コース中心線、ピットレーン、席の寸法
// stands.json … スタンドとエリア（席の枠組み）
// terrain.bin … 地形の高さ（Float32 の格子）
// structures.json … 建物・壁・タイヤバリア・タワー（無くても動く）
// surroundings.json … 木・道路・観覧車・タンク / landcover.bin … 地面の種類（無くても動く）
// ortho.json … 航空写真の切り分け方（写真そのものは表示を切り替えたときに読む。無くても動く）
// models/models.json … Blender で作ったモデルの一覧（モデルそのものは models.js が読む。無くても動く）
// seats_V_B_C_final.json … 席までの行き方・トイレ・帰り（調査データ。確認度・出典つき。無くても動く）
// routes.json … ゲートの位置と、ゲートから席までの区間の点・席の入口（?pick で手で置く。無くても動く）
// facilities.json … ルートの上に出すトイレ・自販機・売店・授乳室（位置は推定、あるかの確認度つき。無くても動く）

import { PLAIN } from "./plain.js";

export async function loadAssets(base = "assets/") {
  const optional = (p) => p.then((r) => (r.ok ? r : null)).catch(() => null);
  const [scene, stands, terrainBuf, structures, surroundings, landcoverBuf, ortho, models, seatGuides, routes, facilities] = await Promise.all([
    fetch(base + "scene.json").then((r) => r.json()),
    fetch(base + "stands.json").then((r) => r.json()),
    fetch(base + "terrain.bin").then((r) => r.arrayBuffer()),
    optional(fetch(base + "structures.json")).then((r) => r?.json() ?? null),
    optional(fetch(base + "surroundings.json")).then((r) => r?.json() ?? null),
    optional(fetch(base + "landcover.bin")).then((r) => r?.arrayBuffer() ?? null),
    optional(fetch(base + "ortho.json")).then((r) => r?.json() ?? null),
    // ?nomodels を付けると Blender 等のモデルを使わない（差し替える前と負荷を比べるため）
    PLAIN || new URLSearchParams(globalThis.location?.search ?? "").has("nomodels") ? null
      : optional(fetch(base + "models/models.json")).then((r) => r?.json() ?? null),
    optional(fetch(base + "seats_V_B_C_final.json")).then((r) => r?.json() ?? null),
    optional(fetch(base + "routes.json")).then((r) => r?.json() ?? null),
    optional(fetch(base + "facilities.json")).then((r) => r?.json() ?? null),
  ]);
  const landcover = landcoverBuf ? new Uint8Array(landcoverBuf) : null;
  const heights = new Float32Array(terrainBuf);
  const t = scene.terrain;

  // 任意の (x, z) の地面の高さ（格子の4点から双一次補間）
  function groundHeight(x, z) {
    const fx = Math.min(Math.max((x - t.x0) / t.spacing, 0), t.nx - 1.001);
    const fz = Math.min(Math.max((z - t.z0) / t.spacing, 0), t.nz - 1.001);
    const i = Math.floor(fx), j = Math.floor(fz);
    const a = fx - i, b = fz - j;
    const h = (ii, jj) => heights[jj * t.nx + ii];
    return (h(i, j) * (1 - a) + h(i + 1, j) * a) * (1 - b) + (h(i, j + 1) * (1 - a) + h(i + 1, j + 1) * a) * b;
  }

  // エリアIDからスタンドとエリアを引けるようにしておく
  const sectionIndex = new Map();
  for (const stand of stands) {
    for (const section of stand.sections) sectionIndex.set(section.id, { stand, section });
  }

  return { scene, stands, heights, groundHeight, sectionIndex, structures, surroundings, landcover, ortho, models, seatGuides, routes, facilities };
}
