// 「白い模型」モード：/web/ で開いたとき（または ?plain を付けたとき）だけ、
// Blender のモデル（models.json）と座席・床の色づけ（standStyle.js）を使わず、レンダリング前の白い状態で出す。
// 普通のURL（/）は、今のレンダリング済みのまま。
export const PLAIN =
  globalThis.GRIDVIEW_PLAIN === true ||
  new URLSearchParams(globalThis.location?.search ?? "").has("plain");
