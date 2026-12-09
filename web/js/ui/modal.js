// カート・予約確認・予約完了のダイアログ
import { getState, cartTotal, DAYS, ticketLabel } from "../booking/store.js";
import { yen } from "./panel.js";

const modal = document.getElementById("modal");
const card = document.getElementById("modal-card");
let lastFocus = null;

export function openModal(html) {
  lastFocus = document.activeElement;
  card.innerHTML = html;
  modal.hidden = false;
  (card.querySelector("[autofocus]") || card.querySelector("button, input"))?.focus();
}
export function closeModal() {
  modal.hidden = true;
  lastFocus?.focus?.();
}
modal.addEventListener("click", (e) => { if (e.target === modal) closeModal(); });
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !modal.hidden) closeModal(); });

function lines(sectionIndex, removable) {
  return getState().cart.map((c) => {
    const { stand, section } = sectionIndex.get(c.sectionId);
    const day = DAYS.find((d) => d.id === c.day);
    return `<li>
      <span class="seat-name">${stand.id} ${c.row + 1}列 ${c.seat + 1}番<small>${stand.name} ${section.label}　${ticketLabel(c.ticketType)}　${day.label}</small></span>
      <span class="price">¥${yen(c.price)}</span>
      ${removable ? `<button class="btn-text" type="button" data-action="remove" data-key="${c.key}">外す</button>` : "<span></span>"}
    </li>`;
  }).join("");
}

export function cartHtml(sectionIndex) {
  const { cart } = getState();
  if (cart.length === 0) {
    return `<h2 id="modal-title">カートは空です</h2>
      <p>地図からスタンドを選び、気に入った席でカートに入れてください。</p>
      <div class="modal-actions"><button class="btn btn-primary" type="button" data-action="close-and-map" autofocus>席を探す</button></div>`;
  }
  return `<h2 id="modal-title">予約内容の確認</h2>
    <p class="demo-note">1回の予約は4席まで。料金は架空のものです。</p>
    <ul class="cart-lines">${lines(sectionIndex, true)}</ul>
    <div class="total"><span>合計（${cart.length}席）</span><span class="price">¥${yen(cartTotal())}</span></div>
    <label class="field">代表者のお名前<input type="text" id="buyer" autocomplete="name" placeholder="鈴鹿 太郎"></label>
    <div class="modal-actions">
      <button class="btn" type="button" data-action="close">席を追加する</button>
      <button class="btn btn-primary" type="button" data-action="confirm">予約を確定する</button>
    </div>`;
}

export function doneHtml(sectionIndex, name) {
  const no = "GV-" + Math.random().toString(36).slice(2, 8).toUpperCase();
  return `<h2 id="modal-title">予約を確定しました</h2>
    <p class="booking-no">${no}</p>
    <p>${name ? `${name} 様、` : ""}当日はこの予約番号をゲートで提示してください。</p>
    <ul class="cart-lines">${lines(sectionIndex, false)}</ul>
    <p class="demo-note">デモのため、実際のチケットは発行されず、料金も発生しません。</p>
    <div class="modal-actions"><button class="btn btn-primary" type="button" data-action="finish" autofocus>トップに戻る</button></div>`;
}
