// 見た目の設定（assets/look.json）を読む。光・色・トーン・画質・カメラのキーをコードから分けておき、
// 見た目の調整は JSON の1行を変えるだけで済むようにする（「The 3D Setup」の scene.json の考え方）。
// JSON が読めないときや項目が無いときは、ここの DEFAULTS（今までの見た目）で動く。
import * as THREE from "three";

const DEFAULTS = {
  render: { toneMapping: "neutral", exposure: 1.0, background: "#e4e6e3", fog: { color: "#e4e6e3", near: 6000, far: 15000 } },
  light: {
    sun: { dir: [-0.55, 0.78, 0.3], color: "#fffcf5", intensity: 2.6 },
    hemi: { sky: "#ffffff", ground: "#c2c6c1", intensity: 1.6, withEnv: 0.45 },
    env: { url: "assets/env/sky_1k.hdr", intensity: 0.7, backgroundIntensity: 1.0 },
    ao: { intensity: 0.9 },
  },
  quality: {
    draft: { pixelRatio: 0.5, msaa: 0, shadowMap: 2048, aoSamples: 8, lookAoScale: 0.5 },
    normal: { pixelRatio: 1.75, msaa: 4, shadowMap: 4096, aoSamples: 16, lookAoScale: 0.5 },
    mobile: { pixelRatio: 1.5, msaa: 2, shadowMap: 2048, aoSamples: 8, lookAoScale: 0.5 },
    final: { pixelRatio: 2.0, msaa: 8, shadowMap: 8192, aoSamples: 24, lookAoScale: 1 },
  },
  detail: { strength: 1 },
  seatView: { fog: null, shadowReach: 70, skyIntensity: null },
  shots: {},
  motion: { scrollFollow: 0.11, tilt: { maxPolar: 0.82, zoom: 0.34 }, mobile: { maxPolar: 0.6, zoom: 0.2 } },
  mood: null,
  review: { eyeHeight: 1.6, personHeight: 1.8, sheetFrames: 12 },
};

const TONE = {
  neutral: THREE.NeutralToneMapping,
  aces: THREE.ACESFilmicToneMapping,
  agx: THREE.AgXToneMapping,
  none: THREE.NoToneMapping,
};

// 1段目のキーごとに既定値と重ねる（中の項目も既定値で埋める）
function merge(base, over) {
  if (!over || typeof over !== "object" || Array.isArray(over)) return over ?? base;
  const out = { ...base };
  for (const [k, v] of Object.entries(over)) {
    if (k.startsWith("_")) continue;   // "_about" などは説明書き
    out[k] = base && typeof base[k] === "object" && !Array.isArray(base[k]) ? merge(base[k], v) : v;
  }
  return out;
}

export async function loadLook(url = "assets/look.json") {
  let json = null;
  try {
    const r = await fetch(url);
    if (r.ok) json = await r.json();
  } catch { /* 無くても動く */ }
  return resolveLook(json);
}

export function resolveLook(json) {
  const look = merge(DEFAULTS, json ?? {});
  const params = new URLSearchParams(globalThis.location?.search ?? "");
  // ?quality=draft|normal|mobile|final。指定が無ければ、指で触る小さめの画面は mobile
  const q = params.get("quality");
  const touch = globalThis.matchMedia?.("(pointer: coarse)").matches && Math.min(screen.width, screen.height) <= 900;
  look.qualityName = look.quality[q] ? q : touch ? "mobile" : "normal";
  look.autoQuality = !look.quality[q];   // 指定が無いときだけ、端末の速さに合わせて解像度を下げてよい（world.js）
  look.q = look.quality[look.qualityName];
  // ?tone=aces などで、トーンマップだけ切り替えて見比べられる
  const tone = params.get("tone") ?? look.render.toneMapping;
  look.toneMapping = TONE[tone] ?? THREE.NeutralToneMapping;
  look.toneName = TONE[tone] ? tone : "neutral";
  return look;
}

// "#rrggbb"（画面の色）→ THREE.Color（中ではリニアに直して持つ）
export const color = (hex) => new THREE.Color(hex);
