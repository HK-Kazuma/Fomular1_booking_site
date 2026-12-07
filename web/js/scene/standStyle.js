// スタンドごとの実際の見た目（写真から）。書いていないスタンドは今までどおり白い模型のまま
//   seat … 座席の色。全体を見ているときは段の上に座席の列として、席からの眺めでは1席ずつこの色で描く
import * as THREE from "three";

export const STAND_STYLE = {
  // メインスタンド（V1・V2）：濃いグレーの座席（ホームストレートの写真から）
  V1: { seat: 0x3a3f46 },
  V2: { seat: 0x3a3f46 },
};

export function seatColor(standId) {
  const c = STAND_STYLE[standId]?.seat;
  return c == null ? null : new THREE.Color(c);
}
