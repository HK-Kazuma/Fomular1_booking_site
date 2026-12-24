// ピットレーンの寸法：見た目（pit.js）と、走行モードの路面・壁（drive/ground.js）の両方がここを使う。
// レーンの座標：s … レーンの始まりからの道のり(m) / out … レーンの中心から、ピットビルの方へプラス(m)
export const PIT_LIMIT_KMH = 100;

// チーム（すべて架空）。並びはピット入口側から。[名前, 色, 差し色]
export const PIT_TEAMS = [
  ["ORVEX", "#c8352f", "#f4f4f0"], ["HAYANO", "#2459a8", "#f0c93c"], ["KAMORI", "#e98a1f", "#1c2024"], ["SEIKURA", "#22a39a", "#0f1417"],
  ["TOVANI", "#e8e8e4", "#c8352f"], ["GRIDVIEW", "#086b5d", "#c9e02a"], ["LUMATIQ", "#7a2fd6", "#f4f4f0"], ["ZENTARO", "#3b4247", "#e23a35"],
  ["MIRAKO", "#3f86e0", "#f4f4f0"], ["TAKAMIZU", "#8a2f3c", "#e6d9c8"], ["NEXARU", "#2f6f3a", "#f0d060"],
];

export const BOX = {
  fromWall: 3.7,      // ガレージの面から、止まったマシンの中心まで
  clear: 1.75,        // ガレージの面から、走れる所の端まで（ここより奥に、棒の台やタイヤを置く）
};
const SPLIT = 1.2;    // コースとのすき間がこれより広い所は、行き来できない(m)。ピットウォールが立つ条件（structures.js）と同じ
const LINE_IN = 22;     // 壁に分かれてから、制限速度の線まで
const SHOULDER = 0.6; // ガレージの無い所で、レーンの端からはみ出せる距離

export function pitLayout(data) {
  const pit = data.scene.pit;
  if (!pit?.points?.length) return null;
  const pts = pit.points, n = pts.length;
  const garages = (data.structures?.buildings ?? []).find((b) => b.kind === "pit")?.garages ?? [];
  const S = [0];
  for (let j = 1; j < n; j++) S.push(S[j - 1] + Math.hypot(pts[j][0] - pts[j - 1][0], pts[j][2] - pts[j - 1][2]));
  // コースとピットビルは、レーンをはさんで反対側にある。ビルの側を out のプラスにする
  const dirs = pts.map((_, j) => {
    const a = pts[Math.max(0, j - 1)], b = pts[Math.min(n - 1, j + 1)];
    const L = Math.hypot(b[0] - a[0], b[2] - a[2]) || 1;
    return [(b[0] - a[0]) / L, (b[2] - a[2]) / L];
  });
  const sg = garages.length ? Math.sign(garages.reduce((sum, g) => {
    const mx = (g.a[0] + g.b[0]) / 2, mz = (g.a[1] + g.b[1]) / 2;
    let j = 0, best = Infinity;
    pts.forEach((p, k) => { const d = (p[0] - mx) ** 2 + (p[2] - mz) ** 2; if (d < best) { best = d; j = k; } });
    return sum + (mx - pts[j][0]) * -dirs[j][1] + (mz - pts[j][2]) * dirs[j][0];
  }, 0)) || 1 : 1;
  const outDir = dirs.map(([tx, tz]) => [-tz * sg, tx * sg]);
  const half = pts.map((_, j) => (pit.widths?.[j] ?? pit.width) / 2);
  // 点ごとの、ガレージの面までの距離（無い所は null）
  const facade = pts.map((p, j) => {
    const [rx, rz] = outDir[j];
    let best = null;
    for (const g of garages) {
      const ex = g.b[0] - g.a[0], ez = g.b[1] - g.a[1], den = rx * ez - rz * ex;
      if (Math.abs(den) < 1e-6) continue;
      const qx = g.a[0] - p[0], qz = g.a[1] - p[2];
      const t = (qx * ez - qz * ex) / den, u = (qx * rz - qz * rx) / den;
      if (t > 0 && t < 25 && u >= 0 && u <= 1 && (best === null || t < best)) best = t;
    }
    return best;
  });
  const first = facade.findIndex((v) => v !== null), last = facade.findLastIndex((v) => v !== null);
  // 走れる所の、ビル側の端
  const outer = pts.map((_, j) => (facade[j] !== null ? facade[j] - BOX.clear : half[j] + SHOULDER));
  // 急に狭くなる所に正面からぶつからないよう、1点（4m）で 1.4m までの変化にする
  for (let j = n - 2; j >= 0; j--) outer[j] = Math.min(outer[j], outer[j + 1] + 1.4);
  for (let j = 1; j < n; j++) outer[j] = Math.min(outer[j], outer[j - 1] + 1.4);

  function at(s) {
    const d = Math.min(Math.max(s, 0), S[n - 1]);
    let j = 0;
    while (j < n - 2 && S[j + 1] < d) j++;
    const t = (d - S[j]) / (S[j + 1] - S[j] || 1), k = j + 1;
    const mix = (a, b) => a + (b - a) * t;
    const tx = mix(dirs[j][0], dirs[k][0]), tz = mix(dirs[j][1], dirs[k][1]), L = Math.hypot(tx, tz);
    return {
      j, x: mix(pts[j][0], pts[k][0]), y: mix(pts[j][1], pts[k][1]), z: mix(pts[j][2], pts[k][2]),
      tx: tx / L, tz: tz / L, ox: (-tz / L) * sg, oz: (tx / L) * sg,
      slope: (pts[k][1] - pts[j][1]) / (S[k] - S[j] || 1),
      half: mix(half[j], half[k]), outer: mix(outer[j], outer[k]),
      facade: facade[j] !== null && facade[k] !== null ? mix(facade[j], facade[k]) : facade[j] ?? facade[k],
    };
  }

  const boxes = [];
  if (first >= 0) {
    const a = S[first] + 8, b = S[last] - 8, step = (b - a) / PIT_TEAMS.length;
    PIT_TEAMS.forEach(([name, color, accent], k) => {
      const s = a + (k + 0.5) * step, f = at(s);
      boxes.push({ s, out: f.facade - BOX.fromWall, facade: f.facade, name, color, accent, step });
    });
  }
  // コースとのあいだ：壁か芝生で分かれている所（gap … レーンの端とコースの端のすき間）
  const { points: tp, widths: tw } = data.scene.track;
  const near = pts.map((p) => {
    let i = 0, best = Infinity;
    tp.forEach((q, k) => { const d = (q[0] - p[0]) ** 2 + (q[2] - p[2]) ** 2; if (d < best) { best = d; i = k; } });
    return i;
  });
  const gap = pts.map((p, j) => {
    const i = near[j], a = tp[(i - 1 + tp.length) % tp.length], b = tp[(i + 1) % tp.length], L = Math.hypot(b[0] - a[0], b[2] - a[2]);
    return Math.abs((p[0] - tp[i][0]) * (b[2] - a[2]) - (p[2] - tp[i][2]) * (b[0] - a[0])) / L - tw[i] / 2 - half[j];
  });
  const apart = gap.map((g) => g > SPLIT);
  // 制限速度の区間：入口で壁に分かれた少し先（減速する長さをとる）から、ガレージの先で壁が終わる所まで
  const from = apart.indexOf(true);
  let to = Math.max(last, from);
  while (to < n - 1 && apart[to + 1]) to++;
  const limits = { limitFrom: S[Math.max(from, 0)] + LINE_IN, limitTo: S[to] };
  return { apart, gap, near, limits, pts, n, S, sg, dirs, half, facade, outer, first, last, at, boxes, length: S[n - 1] };
}
