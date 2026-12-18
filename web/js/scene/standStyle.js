// スタンドごとの実際の見た目（写真から）。書いていないスタンドは今までどおり白い模型のまま
//   seat  … 座席の色。全体を見ているときは段の上に座席の列として、席からの眺めでは1席ずつこの色で描く
//   bench … 背もたれの無い長いベンチ（席ごとに区切らない）
//   floor … 段（床）の色。書かなければ白い模型の色。選んでいる・指しているときの紫は今までどおり
import * as THREE from "three";
import { PLAIN } from "../plain.js";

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
  // M：芝生の斜面の観客席（M 席の写真から）。灰色の板のベンチを 2m おきの台に載せ、床は枯れた芝生の色。
  // 前の腰壁・後ろの壁は無し（前は金網の裏の通路まで芝生の斜面。model_m_stand_front.py）
  M: { seat: 0xb4b6b3, bench: true, floor: 0x9c916a, legs: 2.0, legColor: 0x8a8c88, rearWall: false, parapet: 0 },
  // S：白い長いベンチ（2m おきの台に載せる）と、コンクリートの段（S 席の写真から）。前は芝生の斜面と低い柵（model_s_stand_front.py）
  S: { seat: 0xe6e6e1, bench: true, floor: 0xa9a8a2, legs: 2.0, legColor: 0xb9b8b2, rearWall: false },   // 後ろは S-BOX（model_s_box.py）
  // L：土の斜面の観客席（M 席・N 席から L 席を向いた写真）。薄い灰色の板のベンチを 2m おきの台に載せ、床は土の色。
  // 前の腰壁・後ろの壁は無し（前は壁とタイヤの看板・灰色の金網、その裏から土の斜面。model_l_stand_front.py）
  L: { seat: 0xc4c0b6, bench: true, floor: 0x9f8b69, legs: 2.0, legColor: 0x8a8c88, rearWall: false, parapet: 0 },
  // I：NISSIN ブレーキヘアピンの出口の外の斜面（I 席の写真から）。青い長いベンチ（2m おきの台に載せる）と、コンクリートの段。
  // 仮設席 I-1〜I-5（AA〜AL ブロック。pipeline/seats.py の PART_BLOCKS）は足場の段：同じ青いベンチに、灰色の鉄の床
  I: {
    seat: 0x3a6fc8, bench: true, floor: 0xa3a19b, legs: 2.0, legColor: 0x8f9aa6,
    sections: [
      { ids: /^I-A[A-L]$/, floor: 0x9aa3a3, legColor: 0x7d8790 },
    ],
  },
  // H：110R からヘアピンへの道の東の斜面に建つ仮設席（足場の段。H 席の写真から）。青い長いベンチ（2m おきの灰色の台に載せる）と、
  // 緑に塗った鉄の床。段は足場で持ち上げた薄い床（pipeline/seats.py の SCAFFOLD）。前・横・後ろは透ける銀色の手すり
  // （pipeline/model_h_stand.py）なので、塗りつぶしの腰壁・後ろの壁・ブロックの境の仕切りは無し（`parapet: 0`・`rearWall: false`・`sideWalls: false`）
  H: { seat: 0x2a62cf, bench: true, floor: 0x5fa784, legs: 2.0, legColor: 0x9aa2a8, rearWall: false, parapet: 0, sideWalls: false },
  // 写真がまだ無いスタンド：場所を選ぶときに白いままにならないよう、おおまかな色（floor だけ）をつける。
  // 座席の列は描かず、スタンドの塊ぜんたいがこの色になる。写真から細かい色が分かったら seat などを足して置き換える
  N: { floor: 0xb59ac9 },
  O: { floor: 0xc9c07f },
  P: { floor: 0x7fc2c0 },
  Q1: { floor: 0xd49a6a },
  Q2: { floor: 0xd4b06a },
  R: { floor: 0x9aa3c9 },
};

// スタンドの見た目。sectionId を渡すと、sections の中で ids に合うエリアの指定を上書きした見た目
//   sections … [{ ids: エリアIDの正規表現, seat・floor・legs・legColor・bench・rearWall（最後列の後ろの壁。false で無し）・parapet（最前列の前の腰壁の高さ。既定 0.6m）・
//                sideWalls（列の左右の端の低い仕切りの壁。false で無し） }, …]
function styleOf(standId, sectionId) {
  if (PLAIN) return undefined;   // 白い模型モード（/web/）：色づけなし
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
export const hasSideWalls = (standId, sectionId) => styleOf(standId, sectionId)?.sideWalls !== false;
