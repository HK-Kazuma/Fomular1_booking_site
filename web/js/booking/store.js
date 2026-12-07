// 予約の状態をひとまとめに持つ場所。画面やカメラはここを見て動く。
// [M1で書き直す予定のコンポーネント]
//
// step: hero → map（場所）→ area（エリア）→ stand（列）→ row（席）→ seat（席からの眺め）→ checkout → done

export const DAYS = [
  { id: "weekend", label: "3日間通し", note: "金・土・日", rate: 1 },
  { id: "race", label: "決勝日", note: "4月4日（日）", rate: 0.78 },
  { id: "quali", label: "予選日", note: "4月3日（土）", rate: 0.5 },
];
export const MAX_SEATS = 4;

const state = {
  step: "hero",
  day: "weekend",
  standId: null,
  sectionId: null,
  row: null,     // 0 始まり
  seat: null,    // 0 始まり
  cart: [],      // { key, standId, sectionId, row, seat, day, price }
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

export const seatKey = (sectionId, row, seat) => `${sectionId}:${row}:${seat}`;

export function inCart(sectionId, row, seat) {
  return state.cart.some((c) => c.key === seatKey(sectionId, row, seat));
}

// カートに入れる。入れられなかったときは理由を返す
export function addToCart(stand, sectionId, row, seat) {
  const key = seatKey(sectionId, row, seat);
  if (state.cart.some((c) => c.key === key)) return "この席はすでにカートに入っています";
  if (state.cart.length >= MAX_SEATS) return `1回の予約は${MAX_SEATS}席までです`;
  const item = { key, standId: stand.id, sectionId, row, seat, day: state.day, price: priceFor(stand) };
  update({ cart: [...state.cart, item] });
  return null;
}

export function removeFromCart(key) {
  update({ cart: state.cart.filter((c) => c.key !== key) });
}

export function cartTotal() {
  return state.cart.reduce((sum, c) => sum + c.price, 0);
}
