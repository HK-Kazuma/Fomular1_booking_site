// 地面・路面・芝・木などの「細かなむら」。材質の色に、シェーダーで濃淡を掛けるだけ（形も画像ファイルも増やさない）
//
// 席に座ると手前の芝や路面が画面の大半を占めるのに、1色のままだと板に見える。実物にある濃淡を3段で足す：
//   ・遠くから見える大きなむら（刈り跡・日焼けくらいの、数十mの濃淡）
//   ・手前だけで見える粒（芝の葉・舗装の骨材・砂）。遠くでは画像の縮小（ミップマップ）で自然に消えるので、ちらつかない
//   ・コースの走行ライン（ゴムが乗って黒っぽくなる所）。pipeline/racing.py が計算した走行ラインを使う
// 航空写真は使わない（貼ると安っぽくなるため。2026-12-18 の決定）。むらは起動時に作る 256px の画像1枚だけ。
// 強さは look.json の detail.strength（0 で今までの単色）。?detail=0 で見比べられる。
import * as THREE from "three";
import { PLAIN } from "../plain.js";

// near … 粒の細かさ（1m あたりの繰り返し）と強さ / far … 大きなむらの細かさと強さ / tint … 大きなむらで色みをずらす量（RGB）
const KINDS = {
  grass:    { near: [0.42, 0.5], far: [0.021, 0.24], tint: [0.1, 0.02, -0.06] },
  asphalt:  { near: [0.62, 0.3], far: [0.032, 0.22], tint: [0.02, 0.0, -0.02] },
  sand:     { near: [0.5, 0.3], far: [0.045, 0.26], tint: [0.05, 0.0, -0.05] },
  concrete: { near: [0.45, 0.16], far: [0.07, 0.2], tint: [0.02, 0.0, -0.03] },
  leaf:     { near: [0.6, 0.7], far: [0.05, 0.3], tint: [0.1, 0.0, -0.06] },
};

// Blender のモデルの材質の名前（pipeline/model_*.py の COLORS）→ 種類。画像を貼った材質（看板・駐車場の線）は対象外
const BY_NAME = [
  [/^(grass|grass_bank|meadow|dry_grass|lawn|scrub|bank)$/, "grass"],
  [/^(asphalt2?|road|path|runoff|paving|paint|lot)$/, "asphalt"],
  [/^(dirt|gravel|mud|yard)$/, "sand"],
  [/^(concrete|concrete_dark|v2_concrete|walk|step|curb|floor)$/, "concrete"],
  [/^(bush\d?|hedge|reed\d?|reed_green)$/, "leaf"],
];

let strength = 1;
export function setDetail(look) {
  const q = new URLSearchParams(globalThis.location?.search ?? "").get("detail");
  strength = PLAIN ? 0 : THREE.MathUtils.clamp(Number(q ?? look.detail?.strength ?? 1) || 0, 0, 2);
}
export const detailOn = () => strength > 0;

// むらの画像：R＝大きなむら（なめらか）、G＝粒（細かい）。端がつながるように作る。どちらも平均が 0.5
let noise = null;
function noiseTexture() {
  if (noise) return noise;
  const N = 256;
  let seed = 7;
  const rnd = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
  // cells マスの格子に乱数を置き、あいだをなめらかにつなぐ
  const layer = (cells) => {
    const g = Float32Array.from({ length: cells * cells }, rnd);
    const at = (x, y) => g[(y % cells) * cells + (x % cells)];
    const s = (t) => t * t * (3 - 2 * t);
    return (x, y) => {
      const fx = (x / N) * cells, fy = (y / N) * cells, i = Math.floor(fx), j = Math.floor(fy);
      const a = s(fx - i), b = s(fy - j);
      return (at(i, j) * (1 - a) + at(i + 1, j) * a) * (1 - b) + (at(i, j + 1) * (1 - a) + at(i + 1, j + 1) * a) * b;
    };
  };
  const mix = (layers) => {   // [マスの数, 重み] を重ねて、平均 0.5・ばらつきをそろえる
    const fs = layers.map(([c, w]) => [layer(c), w]);
    const out = new Float32Array(N * N);
    let sum = 0, sq = 0;
    for (let y = 0; y < N; y++) for (let x = 0; x < N; x++) {
      let v = 0;
      for (const [f, w] of fs) v += f(x, y) * w;
      out[y * N + x] = v; sum += v; sq += v * v;
    }
    const mean = sum / out.length, dev = Math.sqrt(sq / out.length - mean * mean);
    return out.map((v) => Math.min(1, Math.max(0, 0.5 + ((v - mean) / dev) * 0.19)));
  };
  const big = mix([[4, 1], [9, 0.6], [21, 0.35], [47, 0.2]]);
  const fine = mix([[32, 0.5], [64, 0.8], [128, 1]]);
  const px = new Uint8Array(N * N * 4);
  for (let i = 0; i < N * N; i++) { px[i * 4] = big[i] * 255; px[i * 4 + 1] = fine[i] * 255; px[i * 4 + 3] = 255; }
  noise = new THREE.DataTexture(px, N, N);
  noise.wrapS = noise.wrapT = THREE.RepeatWrapping;
  noise.magFilter = THREE.LinearFilter;
  noise.minFilter = THREE.LinearMipmapLinearFilter;
  noise.generateMipmaps = true;
  noise.anisotropy = 4;
  noise.needsUpdate = true;
  return noise;
}

const VERT_HEAD = `#include <common>
varying vec3 vDetailPos;
#ifdef USE_RUBBER
attribute vec2 rubber;
varying vec2 vRubber;
#endif`;
const VERT_BODY = `#include <project_vertex>
vec4 detailPos = vec4( transformed, 1.0 );
#ifdef USE_INSTANCING
detailPos = instanceMatrix * detailPos;
#endif
vDetailPos = ( modelMatrix * detailPos ).xyz;
#ifdef USE_RUBBER
vRubber = rubber;
#endif`;
const FRAG_HEAD = `#include <common>
varying vec3 vDetailPos;
uniform sampler2D detailMap;
uniform vec4 detailScale;   // 粒の細かさ, 粒の強さ, むらの細かさ, むらの強さ
uniform vec3 detailTint;
#ifdef USE_RUBBER
varying vec2 vRubber;
#endif`;
// 上を向いた面は地図の座標、壁は「横の位置と高さ」でむらを読む（地図の座標だけだと、壁でむらが縦に伸びて縞になる）
const FRAG_BODY = `#include <color_fragment>
{
  vec3 dn = normalize( cross( dFdx( vDetailPos ), dFdy( vDetailPos ) ) );
  vec2 dp = abs( dn.y ) > 0.5 ? vDetailPos.xz
    : vec2( dot( vDetailPos.xz, vec2( -dn.z, dn.x ) / max( length( dn.xz ), 1e-4 ) ), vDetailPos.y );
  float big = texture2D( detailMap, dp * detailScale.z ).r - 0.5;
  // 2つの細かさを重ねて、画像の繰り返しを見えにくくする
  float fine = texture2D( detailMap, dp * detailScale.x ).g + texture2D( detailMap, dp.yx * detailScale.x * 0.37 ).g - 1.0;
  diffuseColor.rgb *= max( vec3( 0.0 ), 1.0 + fine * detailScale.y + big * ( detailScale.w + detailTint * 2.0 ) );
  #ifdef USE_RUBBER
  float fromLine = ( vRubber.x - vRubber.y ) / 1.9;
  diffuseColor.rgb *= 1.0 - 0.24 * exp( -fromLine * fromLine ) * ( 1.0 + big );
  #endif
}`;

function patch(shader, uniforms) {
  Object.assign(shader.uniforms, uniforms);
  shader.vertexShader = shader.vertexShader.replace("#include <common>", VERT_HEAD).replace("#include <project_vertex>", VERT_BODY);
  shader.fragmentShader = shader.fragmentShader.replace("#include <common>", FRAG_HEAD).replace("#include <color_fragment>", FRAG_BODY);
}

// 材質に細かなむらを足す。rubber … 形に走行ラインの属性（rubber：中心からの距離・走行ラインの位置）があるとき
export function addDetail(mat, kind, { rubber = false } = {}) {
  if (!strength || !KINDS[kind] || mat.userData.detail) return mat;
  const k = KINDS[kind];
  mat.userData.detail = kind;
  const uniforms = {
    detailMap: { value: noiseTexture() },
    detailScale: { value: new THREE.Vector4(k.near[0], k.near[1] * strength, k.far[0], k.far[1] * strength) },
    detailTint: { value: new THREE.Vector3(...k.tint).multiplyScalar(strength) },
  };
  if (rubber) mat.defines = { ...mat.defines, USE_RUBBER: "" };
  const before = mat.onBeforeCompile;
  const own = Object.hasOwn(mat, "onBeforeCompile") ? before.toString() : "";
  mat.onBeforeCompile = (shader, renderer) => { before.call(mat, shader, renderer); patch(shader, uniforms); };
  // 種類の違い（数値）は uniform だけなので、シェーダーは全部の材質で使い回せる
  mat.customProgramCacheKey = () => `detail:${own}`;
  return mat;
}

// 読み込んだモデルの材質に、名前から種類を決めて足す
export function addDetailByName(mat) {
  if (mat.map) return;
  const kind = BY_NAME.find(([re]) => re.test(mat.name))?.[1];
  if (kind) addDetail(mat, kind);
}
