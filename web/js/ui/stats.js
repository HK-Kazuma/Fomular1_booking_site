// 描画の負荷の計測（画面の右下に表示）。URL に ?stats を付けるか、Shift+D で出し入れする
//
//   描く回数・三角形 … 1コマぶん。影の地図・AO（陰の計算）・仕上げの描き直しも含む
//                       「止まっている」＝前の影・AOを使い回したコマ、「動いている」＝全部描き直したコマ
//   CPU               … 1コマを描く命令を出すのにかかった時間（GPU の時間は測れないので目安）
//   GPUメモリ（推定） … シーンの形と画像の大きさの合計。影の地図・AOの作業領域は含まない
//   部品ごと          … 部品（地形・建物・モデルなど）ごとの三角形の数と画像の大きさ
import * as THREE from "three";

const MB = (b) => (b / 1048576).toFixed(1) + "MB";
const K = (n) => (n >= 1e6 ? (n / 1e6).toFixed(2) + "M" : n >= 1e4 ? Math.round(n / 1e3) + "k" : String(n));

// 画像の GPU 上の大きさ（圧縮画像はそのまま、普通の画像は RGBA 展開＋縮小版ぶん 1/3）
function textureBytes(tex) {
  if (tex.isCompressedTexture) {
    return (tex.mipmaps ?? []).reduce((s, m) => s + (m.data?.byteLength ?? 0), 0);
  }
  const img = tex.image;
  const w = img?.width ?? img?.videoWidth ?? 0, h = img?.height ?? img?.videoHeight ?? 0;
  const bytes = w * h * 4;
  return tex.generateMipmaps !== false ? bytes * 4 / 3 : bytes;
}

function geometryBytes(geo) {
  let b = geo.index ? geo.index.array.byteLength : 0;
  for (const a of Object.values(geo.attributes)) b += a.array.byteLength;
  return b;
}

// シーンを部品（scene の直下の物）ごとに数える。見えている物だけ
function measureScene(scene) {
  const parts = new Map();
  const seenGeo = new Set(), seenTex = new Set();
  let geoBytes = 0, texBytes = 0;
  for (const top of scene.children) {
    if (!top.visible || top.isLight) continue;
    const label = top.name || "その他";
    const part = parts.get(label) ?? { tris: 0, tex: 0 };
    top.traverseVisible((o) => {
      if (!o.isMesh || !o.geometry) return;
      const g = o.geometry;
      const count = g.index ? g.index.count : g.attributes.position?.count ?? 0;
      part.tris += Math.floor(count / 3) * (o.isInstancedMesh ? o.count : 1);
      if (!seenGeo.has(g)) { seenGeo.add(g); geoBytes += geometryBytes(g); }
      for (const m of Array.isArray(o.material) ? o.material : [o.material]) {
        for (const v of Object.values(m ?? {})) {
          if (v?.isTexture && !v.isRenderTargetTexture && !seenTex.has(v)) {
            seenTex.add(v);
            const b = textureBytes(v);
            texBytes += b;
            part.tex += b;
          }
        }
      }
    });
    parts.set(label, part);
  }
  return { parts, geoBytes, texBytes };
}

export function createStats(world) {
  const el = document.createElement("div");
  el.className = "stats";
  el.hidden = true;
  document.body.appendChild(el);

  const last = { still: null, moving: null };
  let frames = 0, fpsFrom = performance.now(), fps = 0, measured = null, measuredAt = 0, drawnAt = 0, off = null;

  function onFrame(f) {
    frames++;
    if (f.t - fpsFrom >= 1000) { fps = (frames * 1000) / (f.t - fpsFrom); frames = 0; fpsFrom = f.t; }
    if (f.aoFull || f.shadow) last.moving = f; else last.still = f;
    if (!measured || f.t - measuredAt > 2000) { measured = measureScene(world.scene); measuredAt = f.t; }
    if (f.t - drawnAt > 250) { drawnAt = f.t; render(); }   // 表示の書き換えは 4回/秒 まで
  }

  function row(name, f) {
    return f ? `<tr><th>${name}</th><td>${K(f.calls)}</td><td>${K(f.triangles)}</td><td>${f.cpuMs.toFixed(1)}ms</td></tr>`
      : `<tr><th>${name}</th><td colspan="3">—</td></tr>`;
  }

  function render() {
    const info = world.renderer.info;
    const m = measured;
    const parts = [...m.parts].filter(([, p]) => p.tris || p.tex).sort((a, b) => b[1].tris - a[1].tris)
      .map(([name, p]) => `<tr><th>${name}</th><td>${K(p.tris)}</td><td>${p.tex ? MB(p.tex) : ""}</td></tr>`).join("");
    el.innerHTML = `
      <div class="stats-head">描画の負荷　${fps.toFixed(0)}コマ/秒</div>
      <table>
        <tr><th></th><td>描く回数</td><td>三角形</td><td>CPU</td></tr>
        ${row("止まっている", last.still)}
        ${row("動いている", last.moving)}
      </table>
      <div class="stats-sub">GPUメモリ（推定）形 ${MB(m.geoBytes)}・画像 ${MB(m.texBytes)}　/　形 ${info.memory.geometries}・画像 ${info.memory.textures}</div>
      <table class="stats-parts"><tr><th>部品</th><td>三角形</td><td>画像</td></tr>${parts}</table>`;
  }

  function setVisible(on) {
    el.hidden = !on;
    if (on && !off) { off = world.onRendered(onFrame); world.wake(); }
    if (!on && off) { off(); off = null; }
  }

  window.addEventListener("keydown", (e) => {
    if (e.shiftKey && e.code === "KeyD" && !/input|textarea/i.test(e.target.tagName)) setVisible(el.hidden);
  });
  if (new URLSearchParams(location.search).has("stats")) setVisible(true);

  return { setVisible, toggle: () => setVisible(el.hidden), measure: () => measureScene(world.scene) };
}
