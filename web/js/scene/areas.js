// models.json の多角形（replacesFence・replacesKerbs）：その内側の自動の物は、モデルが読めたら隠す。
// 内側の物は別の塊（proxies の "<prefix>-<モデルID>"）にしておき、models.js が出し入れする

// 点 (x, z) が多角形（[[x, z], …]）の内側か
export function inRing(x, z, ring) {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [xi, zi] = ring[i], [xj, zj] = ring[j];
    if ((zi > z) !== (zj > z) && x < ((xj - xi) * (z - zi)) / (zj - zi) + xi) inside = !inside;
  }
  return inside;
}

// (x, z) → その点を含む範囲の ID（"<prefix>-<モデルID>"）。どの範囲にも入らなければ null
export function modelAreas(data, key, prefix) {
  // 外接する四角で先にふるい落とす（ほとんどの点は範囲から遠い）
  const areas = (data.models?.models ?? []).filter((m) => m[key]).map((m) => {
    const xs = m[key].map((p) => p[0]), zs = m[key].map((p) => p[1]);
    return { id: `${prefix}-${m.id}`, ring: m[key], x0: Math.min(...xs), x1: Math.max(...xs), z0: Math.min(...zs), z1: Math.max(...zs) };
  });
  return (x, z) => {
    for (const a of areas) if (x >= a.x0 && x <= a.x1 && z >= a.z0 && z <= a.z1 && inRing(x, z, a.ring)) return a.id;
    return null;
  };
}
