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

// routeSummary(standId) … 席までの行き方の1行（guide.js の guideSummary）。データの無いスタンドは null
export function mapPanel(stands, routeSummary = () => null) {
  const sorted = [...stands].sort((a, b) => b.price - a.price);
  return `
    <h2>どのあたりで観ますか</h2>
    <p class="sub">地図のスタンドをクリックするか、一覧から選んでください。</p>
    ${dayPicker()}
    <ul class="stand-list">
      ${sorted.map((s) => `<li><button type="button" data-action="pick-stand" data-stand="${esc(s.id)}">
        <span class="stand-code">${esc(s.id)}</span>
        <span><strong>${esc(s.name)}</strong><br><span class="stand-desc">${esc(s.corner)}付近　空席 ${yen(standAvailability(s))}</span>${
          routeSummary(s.id) ? `<br><span class="stand-route">行き方：${esc(routeSummary(s.id))}</span>` : ""}</span>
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

// ── 席までの行き方（席からの眺めの画面の右のカード。行く／観る。帰りは作らない方針）──
// guide … guide.js の toGuide の結果（null ならこのスタンドはまだ調べていない）
// st … 状態（guideTab・routeView・facilityOff）／ canDraw … ルート線を引ける点が routes.json にあるか
const TABS = [["go", "行く"], ["see", "観る"]];
// ルートを3Dで見ているときの、施設の表示の切り替え（guide.js の FACILITY_TYPES と同じ並び）
const FACILITY_CHIPS = [["toilet", "トイレ"], ["vending", "自販機"], ["shop", "売店"], ["nursing", "授乳室"], ["gate", "ゲート・入口"]];

// 線の長さ・歩く時間・上り下り（guide.js の routeStats）。公式の距離と並べて、線は推定であることを書く
function statsHtml(guide) {
  const s = guide.stats;
  if (!s) return "";
  const official = guide.gates.find((g) => g.id === guide.gateId)?.distance;
  const len = s.length >= 1000 ? `${(Math.round(s.length / 100) / 10).toFixed(1)}km` : `${Math.round(s.length / 10) * 10}m`;
  return `<div class="route-stats">
      <div><b>約${s.minutes}分</b><span>歩いて（分速67m）</span></div>
      <div><b>${len}</b><span>線の長さ</span></div>
      <div><b>↑${Math.round(s.up)}m ↓${Math.round(s.down)}m</b><span>上り・下りの合計</span></div>
    </div>
    <p class="guide-note">線・時間・上り下りは推定（手で置いた中継点と国土地理院の標高から）。公式の徒歩距離は ${esc(official ?? "—")}。混雑や手荷物検査の待ちは含みません。</p>`;
}

// 施設の表示の切り替えと、札の見方
function facilityHtml(st) {
  const off = new Set(st.facilityOff ?? []);
  return `<div class="fac-chips" role="group" aria-label="地図に出す施設">
      ${FACILITY_CHIPS.map(([id, label]) => `<button type="button" class="fac-chip fac-chip-${id}" data-action="toggle-facility" data-type="${id}" aria-pressed="${!off.has(id)}">${label}</button>`).join("")}
    </div>
    <p class="guide-note fac-legend"><span class="fac-key"></span>公式で確認　<span class="fac-key is-unsure"></span>動画で見た・推定　位置はどれも推定。札を押すと出典が出ます。</p>`;
}

function guideRow(r) {
  const src = r.sources.map((s) => `<a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.label)}</a>${
    s.updatedFor ? `（${esc(s.updatedFor)}）` : ""}`).join("・");
  return `<li${r.kind ? ` class="slope-${r.kind}"` : ""}>
    <div class="guide-label">${esc(r.label)}${r.badges.map((b) => `<span class="badge badge-${b.key}">${esc(b.label)}</span>`).join("")}</div>
    <div class="guide-text">${esc(r.text)}</div>
    ${r.note ? `<div class="guide-note">${esc(r.note)}</div>` : ""}
    ${src ? `<div class="guide-src">出典：${src}</div>` : ""}
  </li>`;
}

// タイトルと、右の「非表示」ボタン（押すとボタンだけの表示になる）
const guideHead = (sub = "") => `<div class="guide-head">
      <h3 class="guide-title">席までの行き方${sub}</h3>
      <button type="button" class="guide-toggle" data-action="toggle-guide" aria-expanded="true">非表示</button>
    </div>`;

export function guideCard(guide, st, canDraw) {
  // 非表示のあいだは、開くボタンだけ
  if (st.guideHidden) {
    return `<button type="button" class="guide-toggle guide-show" data-action="toggle-guide" aria-expanded="false">席までの行き方を表示</button>`;
  }
  if (!guide) {
    return `${guideHead()}
      <p class="guide-empty">このスタンドの行き方は準備中です（いまはV1・V2・B2・C席に対応）。</p>`;
  }
  const tab = st.guideTab ?? "go";
  const route = guide.route;
  // 「観る」タブでは線のボタンを出さない（ただし上空にいるときは戻るボタンだけ出す）
  const showRoute = tab !== "see" || st.routeView;
  const routeBtn = st.routeView
    ? `<button class="btn" type="button" data-action="toggle-route">席からの眺めに戻る</button>`
    : `<button class="btn btn-primary" type="button" data-action="toggle-route" ${canDraw ? "" : "disabled"}>ルートを3Dで見る</button>`;
  const missing = route?.missing.length && canDraw
    ? `<p class="guide-note">線を引けていない区間：${route.segments.filter((s) => route.missing.includes(s.legId)).map((s) => esc(s.name)).join("、")}</p>` : "";
  return `
    ${guideHead(`<small>${esc(guide.name)}</small>`)}
    <div class="guide-gates" role="group" aria-label="入るゲート">
      ${guide.gates.map((g) => `<button type="button" data-action="pick-gate" data-gate="${g.id}" aria-pressed="${g.id === guide.gateId}">
        ${esc(g.name)}<small>${esc(g.distance)}</small></button>`).join("")}
    </div>
    <div class="guide-tabs" role="tablist">
      ${TABS.map(([id, label]) => `<button type="button" role="tab" data-action="guide-tab" data-tab="${id}" aria-selected="${id === tab}">${label}</button>`).join("")}
    </div>
    <ul class="guide-rows">${guide.tabs[tab].map(guideRow).join("")}</ul>
    ${!showRoute ? "" : `<div class="guide-route">
      ${canDraw ? statsHtml(guide) : ""}
      ${routeBtn}
      ${canDraw ? "" : `<p class="guide-note">ルートの線は準備中です。</p>`}
      ${missing}
      <div class="slope-legend"><span class="slope-up">上り</span><span class="slope-down">下り</span><span class="slope-flat">平坦</span><span class="slope-unknown">不明</span></div>
      ${st.routeView ? facilityHtml(st) : ""}
    </div>`}
    <p class="guide-foot">確認日 ${esc(guide.checkedAt)}。車いす・ベビーカーで通れるかは断定していません。お出かけ前に公式ページで確かめてください。</p>`;
}
