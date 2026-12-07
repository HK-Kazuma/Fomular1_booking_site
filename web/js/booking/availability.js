// 架空の空席情報。席ごとに決まった乱数で「売り切れ」を決める（毎回同じ結果になる）。
// 本番ではここをサーバーの在庫APIに差し替える。

function hash(str) {
  let h = 2166136261;
  for (let i = 0; i < str.length; i++) {
    h ^= str.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  h ^= h >>> 13; h = Math.imul(h, 0x5bd1e995); h ^= h >>> 15;
  return (h >>> 0) / 4294967296;
}

// 前の列ほど・エリアの中央ほど売れている、という傾向をつける
export function isSold(section, row, seat) {
  const front = 1 - row / Math.max(1, section.rows - 1);
  const center = 1 - Math.abs(seat / Math.max(1, section.rowSeats[row] - 1) - 0.5) * 2;
  const p = 0.18 + 0.32 * front + 0.12 * center;
  return hash(`${section.id}:${row}:${seat}`) < p;
}

export function availableInRow(section, row) {
  let n = 0;
  for (let s = 0; s < section.rowSeats[row]; s++) if (!isSold(section, row, s)) n++;
  return n;
}

export function availableInSection(section) {
  let n = 0;
  for (let r = 0; r < section.rows; r++) n += availableInRow(section, r);
  return n;
}
