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
};

// ベンチの台の間隔(m)と色。書いていないスタンドは席ごとに支え（null）
export const benchLegs = (standId) => {
  const s = STAND_STYLE[standId];
  return s?.legs ? { every: s.legs, color: new THREE.Color(s.legColor ?? 0xb3b1aa) } : null;
};

export function seatColor(standId) {
  const c = STAND_STYLE[standId]?.seat;
  return c == null ? null : new THREE.Color(c);
}

export function floorColor(standId) {
  const c = STAND_STYLE[standId]?.floor;
  return c == null ? null : new THREE.Color(c);
}

export const isBench = (standId) => STAND_STYLE[standId]?.bench === true;
