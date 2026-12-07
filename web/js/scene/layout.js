// ホームストレートの設置物の位置（コースの中心線の0番の点からの道のり m。マイナスは0番より手前）。
// 中心線の0番は「目安の線」の始点で、実際のスタートラインとは少しずれている。位置は航空写真から：
//   グリッドの白い枠 … 0番の約170m手前〜約55m先に、8mおきに左右交互
//   スタートライン   … その先、約61mでコースを横切る白線
//   横断幕の橋       … 約78mでコースをまたぐ（スタートの灯火を吊るす。ピット側の柱は黒い塔）
//   ピットウォールの終わり … 約148m（ピットレーンがコースに寄って、すき間が無くなる所。黄と黒の縞）
export const START_LINE = 61;
export const START_GANTRY = 78;
export const GRID_SLOTS = 22;

// ピットウォールのチームのブース（ピットビルの前、ピットレーン側）
export const PIT_BOOTHS = { from: -220, to: 80, count: 11 };

// 架空の看板（実在の会社名・ロゴは使わない。pipeline/signs.py と同じ名前）
export const BANNER = {
  main: { text: "OKUSORA", bg: "#1f9d55", fg: "#ffffff" },     // 橋の横断幕（緑の地）
  side: { text: "NEXARU", bg: "#1d5fa8", fg: "#ffffff" },      // 右の青い部分
};
// ピットウォールの看板（緑と青を交互に）
export const WALL_BOARDS = [
  { text: "OKUSORA", bg: "#1f9d55", fg: "#ffffff" },
  { text: "NEXARU", bg: "#1d5fa8", fg: "#ffffff" },
];
