// 近くの点・線分だけを調べるための格子（起動を速くするため。全部の点と比べる二重ループの代わり）
// 座標は平面の (x, z)。マスの番号は ±32768 まで

const key = (cx, cz) => (cx + 32768) * 65536 + (cz + 32768);

// 点の格子。xz(p) で点の (x, z) を取り出す（既定は [x, y, z] の点）
export function pointGrid(points, cell, xz = (p) => [p[0], p[2]]) {
  const map = new Map();
  points.forEach((p, i) => {
    const [x, z] = xz(p);
    const k = key(Math.floor(x / cell), Math.floor(z / cell));
    const list = map.get(k);
    if (list) list.push(i); else map.set(k, [i]);
  });
  return {
    // (x, z) から r 以内のマスにある点の番号ごとに fn を呼ぶ（r より遠い点も混じる）
    near(x, z, r, fn) {
      const x0 = Math.floor((x - r) / cell), x1 = Math.floor((x + r) / cell);
      const z0 = Math.floor((z - r) / cell), z1 = Math.floor((z + r) / cell);
      for (let cx = x0; cx <= x1; cx++) {
        for (let cz = z0; cz <= z1; cz++) {
          const list = map.get(key(cx, cz));
          if (list) for (const i of list) fn(i);
        }
      }
    },
    // r 以内にある点のうち、条件 test を満たすものがあるか
    some(x, z, r, test) {
      const x0 = Math.floor((x - r) / cell), x1 = Math.floor((x + r) / cell);
      const z0 = Math.floor((z - r) / cell), z1 = Math.floor((z + r) / cell);
      for (let cx = x0; cx <= x1; cx++) {
        for (let cz = z0; cz <= z1; cz++) {
          const list = map.get(key(cx, cz));
          if (list) for (const i of list) if (test(i)) return true;
        }
      }
      return false;
    },
  };
}

// 折れ線（[x, y, z] の列）までの距離を、近いマスから順に調べて正確に求める。
// limit を渡すと、それより遠いときは調べるのをやめて Infinity（または limit より大きい値）を返す
export function lineDistance(pts, closed, cell = 16) {
  const m = closed ? pts.length : pts.length - 1;
  const map = new Map();
  let lo = [Infinity, Infinity], hi = [-Infinity, -Infinity];
  for (let i = 0; i < m; i++) {
    const a = pts[i], b = pts[(i + 1) % pts.length];
    const x0 = Math.floor(Math.min(a[0], b[0]) / cell), x1 = Math.floor(Math.max(a[0], b[0]) / cell);
    const z0 = Math.floor(Math.min(a[2], b[2]) / cell), z1 = Math.floor(Math.max(a[2], b[2]) / cell);
    for (let cx = x0; cx <= x1; cx++) {
      for (let cz = z0; cz <= z1; cz++) {
        const k = key(cx, cz);
        const list = map.get(k);
        if (list) list.push(i); else map.set(k, [i]);
      }
    }
    lo = [Math.min(lo[0], x0), Math.min(lo[1], z0)];
    hi = [Math.max(hi[0], x1), Math.max(hi[1], z1)];
  }
  const seg = (i, x, z) => {
    const a = pts[i], b = pts[(i + 1) % pts.length];
    const ex = b[0] - a[0], ez = b[2] - a[2];
    const t = Math.max(0, Math.min(1, ((x - a[0]) * ex + (z - a[2]) * ez) / (ex * ex + ez * ez || 1)));
    return Math.hypot(a[0] + ex * t - x, a[2] + ez * t - z);
  };
  return (x, z, limit = Infinity) => {
    if (m <= 0) return Infinity;
    const cx = Math.floor(x / cell), cz = Math.floor(z / cell);
    // 格子全体を囲むまで広げれば、全部の線分を調べたことになる
    const rMax = Math.max(Math.abs(cx - lo[0]), Math.abs(cx - hi[0]), Math.abs(cz - lo[1]), Math.abs(cz - hi[1]));
    let best = Infinity;
    const visit = (i, j) => {
      const list = map.get(key(cx + i, cz + j));
      if (list) for (const s of list) { const d = seg(s, x, z); if (d < best) best = d; }
    };
    for (let r = 0; r <= rMax; r++) {
      // 中心から r マス目の輪の上のマスだけ
      if (r === 0) visit(0, 0);
      else {
        for (let i = -r; i <= r; i++) { visit(i, -r); visit(i, r); }
        for (let j = -r + 1; j < r; j++) { visit(-r, j); visit(r, j); }
      }
      // まだ見ていないマスは r マス以上離れている
      if (best <= r * cell || r * cell > limit) break;
    }
    return best;
  };
}
