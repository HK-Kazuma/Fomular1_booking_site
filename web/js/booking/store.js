// 予約の状態をひとまとめに持つ場所。画面やカメラはここを見て動く。
// [M1で書き直す予定のコンポーネント]
//
// step: hero → map（場所）→ area（チケットを選び、エリアを選ぶ）→ stand（列）→ row（席）→ seat（席からの眺め）→ checkout → done
// チケットは場所（スタンド）ごとに、年齢の区分（大人・U23・子ども・未就学児）で買う。席は、そのチケットを置く席を選ぶ

export const DAYS = [
  { id: "weekend", label: "3日間通し", note: "金・土・日", rate: 1 },
  { id: "race", label: "決勝日", note: "4月4日（日）", rate: 0.78 },
  { id: "quali", label: "予選日", note: "4月3日（土）", rate: 0.5 },
];
export const MAX_SEATS = 4;

// チケットの区分（公式サイトの区分）。U23 は大人の半額、子ども・未就学児は定額（公式のV1席のページの料金。実際は席種で少し違う）。
// 料金はすべて架空のデモ用
export const TICKET_TYPES = [
  { id: "adult", label: "大人", note: "24歳以上" },
  { id: "u23", label: "U23", note: "高校生〜23歳" },
  { id: "child", label: "子ども", note: "小・中学生" },
  { id: "infant", label: "未就学児", note: "3歳〜未就学児" },
];
export const ticketLabel = (id) => TICKET_TYPES.find((t) => t.id === id)?.label ?? "大人";

const state = {
  step: "hero",
  day: "weekend",
  ticketType: null,   // 選んだチケットの区分（TICKET_TYPES の id）
  standId: null,
  sectionId: null,
  row: null,     // 0 始まり
  seat: null,    // 0 始まり
  gate: null,         // 席までの行き方で見ているゲート（"main" | "turn1"）。席を選ぶとおすすめのゲートになる
  guideTab: "go",     // 行き方のカードのタブ（"go" 行く | "see" 観る）。帰りは作らない方針
  guideHidden: false, // 席までの行き方のカードを畳んでボタンだけにしているか
  routeView: false,   // ルート線を上空から見ているか（席からの眺めの画面の中で切り替える）
  facilityOff: [],    // ルートを3Dで見ているときに隠す施設の種類（guide.js の FACILITY_TYPES。空なら全部出す）
  cart: [],      // { key, standId, sectionId, row, seat, day, ticketType, price }
};

const listeners = new Set();

export function getState() { return state; }

export function subscribe(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

export function update(patch) {
  const prev = { ...state };
  Object.assign(state, patch);
  for (const fn of listeners) fn(state, prev);
}

export function priceFor(stand, dayId = state.day) {
  const day = DAYS.find((d) => d.id === dayId);
  return Math.round((stand.price * day.rate) / 100) * 100;
}

// チケット1枚の料金（大人の料金 = スタンドの料金 × 日の割合）
export function ticketPrice(stand, typeId = state.ticketType ?? "adult", dayId = state.day) {
  const adult = priceFor(stand, dayId);
  if (typeId === "u23") return Math.round(adult / 2 / 100) * 100;
  if (typeId === "child") return 6000;
  if (typeId === "infant") return 4200;
  return adult;
}

export const seatKey = (sectionId, row, seat) => `${sectionId}:${row}:${seat}`;

export function inCart(sectionId, row, seat) {
  return state.cart.some((c) => c.key === seatKey(sectionId, row, seat));
}

// カートに入れる。入れられなかったときは理由を返す
export function addToCart(stand, sectionId, row, seat) {
  const key = seatKey(sectionId, row, seat);
  if (state.cart.some((c) => c.key === key)) return "この席はすでにカートに入っています";
  if (state.cart.length >= MAX_SEATS) return `1回の予約は${MAX_SEATS}席までです`;
  const ticketType = state.ticketType ?? "adult";
  const item = { key, standId: stand.id, sectionId, row, seat, day: state.day, ticketType, price: ticketPrice(stand, ticketType) };
  update({ cart: [...state.cart, item] });
  return null;
}

export function removeFromCart(key) {
  update({ cart: state.cart.filter((c) => c.key !== key) });
}

export function cartTotal() {
  return state.cart.reduce((sum, c) => sum + c.price, 0);
}
