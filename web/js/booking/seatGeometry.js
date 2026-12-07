// 席の番号 ⇔ 3D上の位置。pipeline/seats.py の eye_position と同じ式。
// [M1で書き直す予定のコンポーネント]
//
// エリア（section）は次の情報を持つ：
//   origin [x, y, z] … 最前列・左端の角（y はその場所の地面の高さ）
//   u [x, z]          … 席番号が増える向き（コースを向いて左→右）
//   v [x, z]          … 列番号が増える向き（コースから離れる＝後ろの列ほど高い）
//   rows, seatsPerRow

let spec = { seatPitch: 0.5, rowDepth: 0.8, rowRise: 0.4, eyeHeight: 1.2 };
export function setSeatSpec(s) { spec = { ...spec, ...s }; }
export function getSeatSpec() { return spec; }

// 席（row, seat は 0 始まり）が置かれる段の上面の中心
export function seatPosition(section, row, seat) {
  const [ox, oy, oz] = section.origin;
  const [ux, uz] = section.u;
  const [vx, vz] = section.v;
  const a = (seat + 0.5) * spec.seatPitch;
  const b = (row + 0.5) * spec.rowDepth;
  return {
    x: ox + ux * a + vx * b,
    y: oy + (row + 1) * spec.rowRise,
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
  return { width: section.seatsPerRow * spec.seatPitch, depth: section.rows * spec.rowDepth };
}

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
