// 右パネルの中身（手順ごと）。HTML文字列を返すだけで、クリック処理は main.js が data-action で受ける
import { DAYS, getState, priceFor, inCart, TICKET_TYPES, ticketPrice } from "../booking/store.js";
import { isSold, availableInRow, availableInSection } from "../booking/availability.js";
import { areaCode } from "../booking/seatGeometry.js";

export const yen = (n) => n.toLocaleString("ja-JP");
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

const availCache = new Map();
function standAvailability(stand) {
  if (!availCache.has(stand.id)) {
    availCache.set(stand.id, stand.sections.reduce((n, s) => n + availableInSection(s), 0));
  }
  return availCache.get(stand.id);
}

function dayPicker() {
  const { day } = getState();
  return `<div class="day-picker" role="radiogroup" aria-label="観戦する日">
    ${DAYS.map((d) => `<label><input type="radio" name="day" value="${d.id}" data-action="day" ${d.id === day ? "checked" : ""}>
      ${d.label}<br><small>${d.note}</small></label>`).join("")}
  </div>`;
}

export function mapPanel(stands) {
  const sorted = [...stands].sort((a, b) => b.price - a.price);
  return `
    <h2>どのあたりで観ますか</h2>
    <p class="sub">地図のスタンドをクリックするか、一覧から選んでください。</p>
    ${dayPicker()}
    <ul class="stand-list">
      ${sorted.map((s) => `<li><button type="button" data-action="pick-stand" data-stand="${esc(s.id)}">
        <span class="stand-code">${esc(s.id)}</span>
        <span><strong>${esc(s.name)}</strong><br><span class="stand-desc">${esc(s.corner)}付近　空席 ${yen(standAvailability(s))}</span></span>
        <span class="price">¥${yen(priceFor(s))}</span>
      </button></li>`).join("")}
    </ul>`;
}

// 場所を選んだあとのパネル：チケット（年齢の区分）の一覧。選んだチケットのカードが開いて、その中でエリア → 列 → 席を順に選ぶ。
// 席を決めると、このカードが席からの眺めの画面へ飛んでいく（main.js の flyTicket）
export function ticketPanel(stand, section, st) {
  const day = DAYS.find((d) => d.id === st.day);
  const cards = TICKET_TYPES.map((t) => {
    const active = st.ticketType === t.id;
    return `<li class="ticket${active ? " is-active" : ""}">
      <button class="ticket-head" type="button" data-action="pick-ticket" data-ticket="${t.id}" aria-expanded="${active}">
        <span class="ticket-type"><strong>${t.label}</strong><small>${t.note}</small></span>
        <span class="price">¥${yen(ticketPrice(stand, t.id, st.day))}</span>
      </button>
      ${active ? `<div class="ticket-body">${ticketBody(stand, section, st)}</div>` : ""}
    </li>`;
  });
  return `
    <button class="btn-text back" type="button" data-action="back-to-map">場所を選び直す</button>
    <h2>${esc(stand.name)}</h2>
    <p class="sub">${esc(stand.corner)}付近　${esc(day.label)}（${esc(day.note)}）</p>
    <h3 class="sub" style="margin-bottom:8px">${st.ticketType ? "チケット" : "チケットを選ぶ"}</h3>
    <ul class="ticket-list">${cards.join("")}</ul>
    ${st.ticketType ? "" : `<p class="tip">チケットを選ぶと、そのチケットで座る席を選べます。</p>`}`;
}

// エリアの呼び方：公式の座席表のブロックに合わせたスタンドは「ブロック」（pipeline/seats.py の official_blocks）
const areaWord = (stand) => (stand.sections.some((s) => s.block) ? "ブロック" : "エリア");

// 開いたチケットのカードの中身（手順ごと）
function ticketBody(stand, section, st) {
  const word = areaWord(stand);
  if (st.step === "area") {
    const items = stand.sections.map((s) => {
      const n = availableInSection(s);
      return `<li><button type="button" data-action="pick-section" data-section="${esc(s.id)}" ${n === 0 ? "disabled" : ""}>
        <span class="stand-code">${esc(areaCode(s))}</span>
        <span><strong>${esc(s.label)}</strong><br><span class="stand-desc">${s.rows}列　${n === 0 ? "売り切れ" : `空席 ${yen(n)}`}</span></span>
      </button></li>`;
    });
    return `<h3 class="sub" style="margin-bottom:8px">${word}を選ぶ</h3>
      <ul class="area-list">${items.join("")}</ul>
      <p class="tip">上空から見ています。3Dの${word}か記号をクリックしても選べます。</p>`;
  }
  if (st.step === "stand") {
    const rows = [];
    for (let r = section.rows - 1; r >= 0; r--) {
      if (section.rowSeats[r] === 0) continue;
      const n = availableInRow(section, r);
      rows.push(`<button type="button" data-action="pick-row" data-row="${r}" ${n === 0 ? "disabled" : ""}>
        <strong>${r + 1}列</strong><span>${n === 0 ? "売り切れ" : `空席 ${n}`}</span></button>`);
    }
    return `<button class="btn-text back" type="button" data-action="back-to-area">${word}を選び直す</button>
      <h3 class="sub" style="margin-bottom:8px">${esc(section.label)}　列を選ぶ（上が後ろの列）</h3>
      <div class="row-list">${rows.join("")}</div>
      <p class="tip">後ろの列ほど高い位置から見下ろせます。3Dのスタンドの列をクリックしても選べます。</p>`;
  }
  const row = st.row;
  const seats = [];
  for (let s = 0; s < section.rowSeats[row]; s++) {
    const sold = isSold(section, row, s);
    const mine = inCart(section.id, row, s);
    seats.push(`<button type="button" data-action="pick-seat" data-seat="${s}" ${sold ? "disabled" : ""}
      class="${mine ? "in-cart" : ""}" aria-label="${row + 1}列 ${s + 1}番${sold ? " 売り切れ" : ""}">${s + 1}</button>`);
  }
  return `<button class="btn-text back" type="button" data-action="back-to-stand">列を選び直す</button>
    <h3 class="sub" style="margin-bottom:8px">${esc(section.label)}　${row + 1}列　席を選ぶ</h3>
    <div class="legend"><span><i></i>空席</span><span><i class="sold"></i>売り切れ</span><span><i class="mine"></i>カート内</span></div>
    <div class="track-side"><span>左</span><span>コースを向いて</span><span>右</span></div>
    <div class="seat-strip">${seats.join("")}</div>
    <p class="tip">席を選ぶと、チケットがその席からの眺めへ飛んでいきます。</p>`;
}
