// 席の番号 ⇔ 3D上の位置。pipeline/seats.py の eye_position と同じ式。
// [M1で書き直す予定のコンポーネント]
//
// エリア（section）は次の情報を持つ：
//   origin [x, y, z] … 最前列・左端の角（y は最前列の前の地面の高さ）
//   u [x, z]          … 席番号が増える向き（コースを向いて左→右）
//   v [x, z]          … 列番号が増える向き（コースから離れる＝後ろの列ほど高い）
//   rows              … 列の数
//   rowStart[r]       … その列の1番席が始まる位置（原点から u 方向に何mか）
//   rowSeats[r]       … その列の席数（実際のスタンドの形に合わせて列ごとに違う）
//   block             … 公式の座席表のブロック名（"A"・"AA" など。公式に合わせたスタンドだけ。label は「Aブロック」）
//   rowTops[r][k]     … その列の k 番目のブロック（blockSeats 席ごと）の段の上面の高さ
//                       斜面に合わせて、列ごと・ブロックごとに決めてある

let spec = { seatPitch: 0.5, rowDepth: 0.8, rowRise: 0.4, eyeHeight: 1.2, blockSeats: 12 };
export function setSeatSpec(s) { spec = { ...spec, ...s }; }
export function getSeatSpec() { return spec; }

// 席（row, seat は 0 始まり）が置かれる段の上面の中心
export function seatPosition(section, row, seat) {
  const [ox, , oz] = section.origin;
  const [ux, uz] = section.u;
  const [vx, vz] = section.v;
  const a = section.rowStart[row] + (seat + 0.5) * spec.seatPitch;
  const b = (row + 0.5) * spec.rowDepth;
  return {
    x: ox + ux * a + vx * b,
    y: blockTop(section, row, seat),
    z: oz + uz * a + vz * b,
  };
}

// その席に座ったときの目の位置
export function eyePosition(section, row, seat) {
  const p = seatPosition(section, row, seat);
  return { x: p.x, y: p.y + spec.eyeHeight, z: p.z };
}

// 席が向いている方向（コース側 = -v）
export function facing(section) {
  return { x: -section.v[0], z: -section.v[1] };
}

// エリアの幅・奥行き(m)
export function sectionSize(section) {
  return { width: section.width, depth: section.rows * spec.rowDepth };
}

// 席が載っているブロックの段の高さ
export function blockTop(section, row, seat) {
  const tops = section.rowTops[row];
  return tops[Math.min(tops.length - 1, Math.floor(seat / spec.blockSeats))];
}

// その列の席数
export const seatsInRow = (section, row) => section.rowSeats[row] ?? 0;

// 席の通し番号（InstancedMesh の番号）⇔ 列・番号
export function seatIndex(section, row, seat) {
  if (!section._offsets) {
    let n = 0;
    section._offsets = section.rowSeats.map((c) => { const o = n; n += c; return o; });
    section._total = n;
  }
  return section._offsets[row] + seat;
}
export function seatFromIndex(section, index) {
  seatIndex(section, 0, 0);
  let lo = 0, hi = section.rows - 1;
  while (lo < hi) { const mid = (lo + hi + 1) >> 1; if (section._offsets[mid] <= index) lo = mid; else hi = mid - 1; }
  // 席数0の列を飛ばす
  while (lo < section.rows - 1 && section.rowSeats[lo] === 0) lo++;
  return { row: lo, seat: index - section._offsets[lo] };
}
export function seatCount(section) { seatIndex(section, 0, 0); return section._total; }

// 画面に出す席の名前（列・番号は 1 始まり）
export function seatLabel(stand, section, row, seat) {
  return {
    stand: stand.name,
    area: section.label,
    row: row + 1,
    seat: seat + 1,
    text: `${stand.id} ${section.label} ${row + 1}列 ${seat + 1}番`,
  };
}

// 一覧・3Dのラベルに出すエリアの短い記号（公式のブロックは「Aブロック」→ A、それ以外は「エリア3」→ 3）
export const areaCode = (section) => section.block ?? section.label.replace(/^エリア/, "");
