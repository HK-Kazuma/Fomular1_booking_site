// スタンドごとの実際の見た目（写真から）。書いていないスタンドは今までどおり白い模型のまま
//   seat  … 座席の色。全体を見ているときは段の上に座席の列として、席からの眺めでは1席ずつこの色で描く
//   bench … 背もたれの無い長いベンチ（席ごとに区切らない）
//   floor … 段（床）の色。書かなければ白い模型の色。選んでいる・指しているときの紫は今までどおり
import * as THREE from "three";

export const STAND_STYLE = {
  // メインスタンド（V1・V2）：濃いグレーの座席（ホームストレートの写真から）
  V1: { seat: 0x3a3f46 },
  V2: { seat: 0x3a3f46 },
  // A1：緑のベンチと、緑に塗った床（A席の写真から）
  A1: { seat: 0x4fbf7c, bench: true, floor: 0x2f7d57 },
  // B1・B2・C：緑のベンチと、コンクリートの床（B 席・C 席の写真から）
  B1: { seat: 0x3a9e80, bench: true, floor: 0xa09c94 },
  B2: { seat: 0x3a9e80, bench: true, floor: 0xa09c94 },
  C: { seat: 0x3a9e80, bench: true, floor: 0xa09c94 },
  // D1〜D4・D5：薄いピンクがかったベージュの板のベンチと、コンクリートの床（D 席の写真から）。
  // 席の横の階段は pipeline/seats.py の AISLE（stands.js が段を作る）。
  // ベンチは厚い板を、2m おきのコンクリートの台に載せる（写真：脚は席ごとではない）
  "D1〜D4": { seat: 0xdfbea6, bench: true, floor: 0x9d9b95, legs: 2.0, legColor: 0xb3b1aa },
  D5: { seat: 0xdfbea6, bench: true, floor: 0x9d9b95, legs: 2.0, legColor: 0xb3b1aa },
  // E：白いベンチ（厚い板を 2m おきの台に載せる）と、コンクリートの床（E 席の写真から）
  E: { seat: 0xe7e6e1, bench: true, floor: 0xa3a19b, legs: 2.0, legColor: 0xbab8b1 },
  // G：青い長いベンチ（厚い板を 2m おきの台に載せる）と、コンクリートの床（G 席の写真から）。
  // 南の翼（U〜Y・AA〜AW）はブロックごとに（sections）：
  //   上の段（U〜Y・AA〜AI）… 青いベンチ（青い脚）と、緑に塗った床。後ろは壁でなく通路（model_g_stand_front.py）
  //   下の段（AJ〜AW）… 白い板のベンチを台に載せ、コンクリートの床。後ろは上の段の前までの通路
  G: {
    seat: 0x2f6fd0, bench: true, floor: 0xa19f99, legs: 2.0, legColor: 0x8f9aa6,
    sections: [
      { ids: /^G-(?:[U-Y]|A[A-I])$/, seat: 0x2f6fd0, floor: 0x3f9c7e, legColor: 0x24539f, rearWall: false },
      { ids: /^G-A[J-W]$/, seat: 0xe8e3da, floor: 0x9d9b95, legs: 1.8, legColor: 0x8f877b, rearWall: false, parapet: 0 },
    ],
  },
  // 写真がまだ無いスタンド：場所を選ぶときに白いままにならないよう、おおまかな色（floor だけ）をつける。
  // 座席の列は描かず、スタンドの塊ぜんたいがこの色になる。写真から細かい色が分かったら seat などを足して置き換える
  L: { floor: 0x8bb58a },
  M: { floor: 0xc98f8f },
  N: { floor: 0xb59ac9 },
  O: { floor: 0xc9c07f },
  P: { floor: 0x7fc2c0 },
  Q1: { floor: 0xd49a6a },
  Q2: { floor: 0xd4b06a },
  R: { floor: 0x9aa3c9 },
  S: { floor: 0xc98fb5 },
};

// スタンドの見た目。sectionId を渡すと、sections の中で ids に合うエリアの指定を上書きした見た目
//   sections … [{ ids: エリアIDの正規表現, seat・floor・legs・legColor・bench・rearWall（最後列の後ろの壁。false で無し）・parapet（最前列の前の腰壁の高さ。既定 0.6m） }, …]
function styleOf(standId, sectionId) {
  const s = STAND_STYLE[standId];
  if (!s || sectionId == null || !s.sections) return s;
  const o = s.sections.find((x) => x.ids.test(sectionId));
  return o ? { ...s, ...o } : s;
}

// ベンチの台の間隔(m)と色。書いていないスタンドは席ごとに支え（null）
export const benchLegs = (standId, sectionId) => {
  const s = styleOf(standId, sectionId);
  return s?.legs ? { every: s.legs, color: new THREE.Color(s.legColor ?? 0xb3b1aa) } : null;
};

export function seatColor(standId, sectionId) {
  const c = styleOf(standId, sectionId)?.seat;
  return c == null ? null : new THREE.Color(c);
}

export function floorColor(standId, sectionId) {
  const c = styleOf(standId, sectionId)?.floor;
  return c == null ? null : new THREE.Color(c);
}

export const isBench = (standId, sectionId) => styleOf(standId, sectionId)?.bench === true;

export const hasRearWall = (standId, sectionId) => styleOf(standId, sectionId)?.rearWall !== false;
export const parapetHeight = (standId, sectionId) => styleOf(standId, sectionId)?.parapet ?? 0.6;
