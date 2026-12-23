// 走行モードの路面：車の位置から「コースのどこを・どれだけ横にずれて走っているか」と、高さ・路面の種類・壁までの距離を求める
import * as THREE from "three";
import { lineDistance } from "../scene/spatial.js";
import { modelAreas } from "../scene/areas.js";

const ROAD_LIFT = 0.1;     // 路面の帯は中心線より 0.1m 上（track.js の ribbon）
const KERB = 1.6;          // 白線の外の縁石の幅
const BLEND = 4;           // 路面の縁から地面の高さへ、この距離でつなぐ
const DEFAULT_RUNOFF = 14; // 壁のデータが無い所で、コースの縁から出られる距離
const MAX_RUNOFF = 24;     // 壁が遠い所でも、これ以上は離れない（となりの区間へ抜けないように）
const SEARCH = 14;         // 前のコマの場所から前後この点数だけ探す（立体交差で上下の区間を取り違えないように）

export function createDriveGround(data, walls, fence) {
  const { points, widths, bridge } = data.scene.track;
  const n = points.length;
  const s = new Float64Array(n + 1);
  for (let i = 0; i < n; i++) {
    const a = points[i], b = points[(i + 1) % n];
    s[i + 1] = s[i] + Math.hypot(b[0] - a[0], b[2] - a[2]);
  }
  const pit = data.scene.pit;
  const pitDist = lineDistance(pit?.points ?? [], false);
  const pitHalf = (pit?.width ?? 0) / 2;
  const inModel = modelAreas(data, "replacesFence", "fence");

  // 点ごとの、左（+1）・右（-1）の壁までの距離。見えている物（モデル・OSM の壁・自動の金網）の一番近い所
  const limit = { 1: new Float32Array(n), [-1]: new Float32Array(n) };
  for (const sg of [1, -1]) {
    const measured = walls?.[sg === 1 ? "plus" : "minus"];
    const raw = points.map((p, i) => {
      const half = widths[i] / 2;
      let d = measured && measured[i] < walls.reach ? measured[i] : half + DEFAULT_RUNOFF;
      if (bridge[i] > 0.5) return Math.min(d, half - 0.2);    // 橋の上は路面の端まで
      const off = fence?.off[sg][i];
      if (off > 0) {
        const [sx, sz] = fence.side[i];
        // モデルの範囲では、自動の金網は隠れている
        if (!inModel(p[0] + sx * sg * off, p[2] + sz * sg * off)) d = Math.min(d, off);
      }
      return THREE.MathUtils.clamp(d, half - 2, half + MAX_RUNOFF);
    });
    // 急に狭くなる壁に正面からぶつからないよう、手前から少しずつ寄せる（1点＝4m で 1.6m まで）
    for (let pass = 0; pass < 2; pass++) {
      for (let k = 2 * n - 1; k >= 0; k--) { const i = k % n; raw[i] = Math.min(raw[i], raw[(i + 1) % n] + 1.6); }
      for (let k = 0; k < 2 * n; k++) { const i = k % n; raw[i] = Math.min(raw[i], raw[(i - 1 + n) % n] + 1.6); }
    }
    limit[sg].set(raw);
  }

  // hint … 前のコマの点の番号。無ければ全部から探す
  function locate(x, z, hint = -1, out = {}) {
    let best = Infinity;
    const from = hint < 0 ? 0 : hint - SEARCH, to = hint < 0 ? n - 1 : hint + SEARCH;
    for (let k = from; k <= to; k++) {
      const i = ((k % n) + n) % n;
      const a = points[i], b = points[(i + 1) % n];
      const ex = b[0] - a[0], ez = b[2] - a[2], L2 = ex * ex + ez * ez || 1;
      const t = THREE.MathUtils.clamp(((x - a[0]) * ex + (z - a[2]) * ez) / L2, 0, 1);
      const dx = x - (a[0] + ex * t), dz = z - (a[2] + ez * t), d = dx * dx + dz * dz;
      if (d >= best) continue;
      best = d;
      const L = Math.sqrt(L2);
      out.index = i; out.t = t;
      out.tx = ex / L; out.tz = ez / L;
      out.lat = dx * out.tz - dz * out.tx;       // 左がプラス
      out.cx = a[0] + ex * t; out.cz = a[2] + ez * t;
    }
    const i = out.index, j = (i + 1) % n, t = out.t;
    const mix = (arr) => arr[i] + (arr[j] - arr[i]) * t;
    out.s = s[i] + (s[i + 1] - s[i]) * t;
    out.half = mix(widths) / 2;
    out.roadY = points[i][1] + (points[j][1] - points[i][1]) * t + ROAD_LIFT;
    out.onBridge = Math.max(bridge[i], bridge[j]) > 0.5;
    out.wallLeft = mix(limit[1]);
    out.wallRight = mix(limit[-1]);
    return out;
  }

  // (x, z) の高さ。where は、その近くで locate した結果（コースのどの区間か）
  const probe = {};
  function height(x, z, where) {
    locate(x, z, where.index, probe);
    const over = Math.abs(probe.lat) - probe.half;
    if (over <= 0 || probe.onBridge) return probe.roadY;
    if (over < KERB) return probe.roadY + 0.05;
    const k = THREE.MathUtils.smoothstep(over, KERB, KERB + BLEND);
    return probe.roadY * (1 - k) + (data.groundHeight(x, z) + 0.06) * k;
  }

  // 路面の種類：road（舗装）/ kerb（縁石）/ grass（芝・砂）
  function surface(where, x, z) {
    const over = Math.abs(where.lat) - where.half;
    if (over < 0.2) return "road";
    if (over < KERB + 0.4) return "kerb";
    return pitHalf && pitDist(x, z, pitHalf) < pitHalf ? "road" : "grass";
  }

  return { points, length: s[n], locate, height, surface };
}
