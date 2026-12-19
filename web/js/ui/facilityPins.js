// ルートの上に出す施設の札（トイレ・自販機・売店・授乳室・ゲート・席の入口）。
// 3D の位置を毎コマ画面の座標に直して、HTML の札を置く（ui/labels.js と同じやり方）。文字がにじまず、押せる
//
//   札の枠：実線 = 公式で「ある」と確認できた／点線 = 動画で見た・推定。位置はどれも推定（札を押すと出る説明に書く）
//   札が重なるときは、後から置く札を上へずらす（地図の上で数十mしか離れていない施設が多いため）
//   B・C席で授乳室を出しているときは、席の入口のそばに「近くの授乳室は公式に記載なし」の札を出す
import * as THREE from "three";

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const safeUrl = (u) => (/^https:\/\//.test(u ?? "") ? u : null);
const PIN = 30;          // 札の大きさ px（重なりの判定に使う）
const LIFT = 6;          // 地面から浮かせる高さ m

// 種類ごとのアイコン（SVG。色は CSS の --fac-*）
const ICONS = {
  toilet: `<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="7.5" cy="4.5" r="2.2"/><path d="M5 8h5l.8 7H9.5v6h-3v-6H4.2z"/><circle cx="16.5" cy="4.5" r="2.2"/><path d="M14.2 8h4.6l2.4 8h-2.6v5h-4.2v-5h-2.6z"/></svg>`,
  vending: `<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="5" y="2.5" width="14" height="19" rx="1.5"/><rect x="7.2" y="5" width="6.5" height="9" rx=".6" fill="#fff"/><rect x="15" y="5.2" width="2.2" height="3.2" rx=".4" fill="#fff"/><rect x="7.2" y="16.2" width="9.6" height="2.6" rx=".6" fill="#fff"/></svg>`,
  shop: `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 9l2-5h14l2 5c0 1.7-1.3 2.8-3 2.8S15 10.7 15 9c0 1.7-1.3 2.8-3 2.8S9 10.7 9 9c0 1.7-1.3 2.8-3 2.8S3 10.7 3 9z"/><path d="M5 13h14v8H5z"/><rect x="10" y="15.5" width="4" height="5.5" fill="#fff"/></svg>`,
  nursing: `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M10.5 2h3v2.2h-3z"/><path d="M9 5h6l1 3H8z"/><path d="M8 9h8v11a2 2 0 0 1-2 2h-4a2 2 0 0 1-2-2z"/><path d="M10 12h4M10 15h4M10 18h4" stroke="#fff" stroke-width="1.2"/></svg>`,
};

export function createFacilityPins(world, groundHeight, { onOpen, onClose } = {}) {
  const root = document.createElement("div");
  root.id = "facility-pins";
  root.setAttribute("role", "group");
  root.setAttribute("aria-label", "ルートの近くの施設");
  root.hidden = true;
  document.body.appendChild(root);
  const pop = document.createElement("div");
  pop.className = "fac-pop";
  pop.hidden = true;
  document.body.appendChild(pop);

  let items = [];          // { el, pos: Vector3, pin }
  let openId = null;

  function pinHtml(pin) {
    const dashed = !pin.badges.some((b) => b.key === "official") ? " is-unsure" : "";
    const icon = pin.kind === "facility" ? ICONS[pin.type] ?? "" : `<b>${esc(pin.short)}</b>`;
    return { cls: `fac-pin fac-${pin.kind === "facility" ? pin.type : pin.kind}${dashed}`, html: `${icon}<span class="fac-name">${esc(pin.name)}</span>` };
  }

  function popHtml(pin) {
    const src = pin.sources.map((s) => {
      const url = safeUrl(s.url);
      return url ? `<a href="${esc(url)}" target="_blank" rel="noopener">${esc(s.label)}</a>` : esc(s.label);
    }).join("・");
    const exists = pin.badges.length
      ? `<div class="fac-row"><span>あるか</span>${pin.badges.map((b) => `<span class="badge badge-${b.key}">${esc(b.label)}</span>`).join("")}</div>` : "";
    return `<button type="button" class="fac-pop-close" data-fac-close aria-label="閉じる">×</button>
      <div class="fac-pop-type">${esc(pin.typeLabel)}</div>
      <div class="fac-pop-name">${esc(pin.name)}</div>
      ${exists}
      <div class="fac-row"><span>位置</span>${pin.position.map((b) => `<span class="badge badge-${b.key}">${esc(b.label)}</span>`).join("")}<small>航空写真と公式マップ・動画から置いた目安</small></div>
      ${pin.note ? `<p class="fac-note">${esc(pin.note)}</p>` : ""}
      ${src ? `<p class="fac-src">出典：${src}</p>` : ""}`;
  }

  function closePop() {
    openId = null;
    pop.hidden = true;
    for (const it of items) it.el.classList.remove("is-open");
  }
  function openPop(it, fly = true) {
    openId = it.pin.id;
    pop.innerHTML = popHtml(it.pin);
    pop.hidden = false;
    for (const o of items) o.el.classList.toggle("is-open", o === it);
    if (fly) onOpen?.(it.pin, it.pos);   // 押した札の場所へカメラを寄せる（main.js）
    place(true);
  }
  // 自分で閉じたとき（×・Esc・同じ札をもう一度）は、ルート全体の眺めへ戻る
  function dismiss() { closePop(); onClose?.(); }
  pop.addEventListener("click", (e) => { if (e.target.closest("[data-fac-close]")) dismiss(); });
  window.addEventListener("keydown", (e) => { if (e.key === "Escape" && openId) dismiss(); });

  /**
   * 札を出し直す
   * @param pins   guide.js の facilityPins の結果（[] なら全部消す）
   * @param notice B・C席の授乳室の注意書き（null なら出さない）。席の入口の札のそばに出す
   */
  function show(pins, notice = null) {
    for (const it of items) it.el.remove();
    items = [];
    const keepOpen = openId;
    closePop();
    const all = [...pins];
    const entrance = pins.find((p) => p.kind === "entrance");
    if (notice && entrance) {
      all.push({ id: "nursing-notice", type: "nursing", kind: "notice", short: "!", typeLabel: "授乳室", name: `授乳室：${notice}`,
        point: entrance.point, badges: [{ key: "unknown", label: "不明" }], position: [], sources: [], note: "公式の授乳室・おむつ交換台のページと場内マップに、B・C席の一帯は載っていません（2026-12-18 に確認）。「ない」とは言い切れないので、「公式に記載なし」と出しています", notice: true });
    }
    for (const pin of all) {
      const el = document.createElement("button");
      el.type = "button";
      if (pin.notice) {
        el.className = "fac-notice";
        el.innerHTML = `<b>授乳室</b>${esc(notice)}`;
      } else {
        const { cls, html } = pinHtml(pin);
        el.className = cls;
        el.innerHTML = html;
      }
      el.setAttribute("aria-label", `${pin.typeLabel}：${pin.name}`);
      const [x, z] = pin.point;
      const it = { el, pin, pos: new THREE.Vector3(x, groundHeight(x, z) + LIFT, z) };
      el.addEventListener("click", (e) => { e.stopPropagation(); if (openId === pin.id) dismiss(); else openPop(it); });
      root.appendChild(el);
      items.push(it);
    }
    root.hidden = items.length === 0;
    const again = items.find((it) => it.pin.id === keepOpen);
    if (again) openPop(again, false);
    lastKey = "";
    place(true);
  }

  // 画面に置く。重なる札は上へずらす（席の入口・ゲート・公式で確認できた物を先に置き、動かさない）
  const ORDER = { entrance: 0, gate: 1, notice: 2, facility: 3 };
  const v = new THREE.Vector3();
  let lastKey = "";
  function place(force = false) {
    if (!items.length) return;
    const cam = world.camera;
    cam.updateMatrixWorld();
    const key = cam.matrixWorld.elements.join(",") + cam.projectionMatrix.elements.join(",") + innerWidth + "x" + innerHeight;
    if (!force && key === lastKey) return;
    lastKey = key;
    const w = innerWidth, h = innerHeight;
    const placed = [];
    const sorted = [...items].sort((a, b) => (ORDER[a.pin.kind] - ORDER[b.pin.kind]) ||
      (b.pin.badges.some((x) => x.key === "official") - a.pin.badges.some((x) => x.key === "official")));
    for (const it of sorted) {
      v.copy(it.pos).project(cam);
      const visible = v.z < 1 && Math.abs(v.x) < 1.05 && Math.abs(v.y) < 1.05;
      it.el.style.visibility = visible ? "visible" : "hidden";
      if (it.pin.id === openId) pop.style.visibility = visible ? "visible" : "hidden";   // 札が画面の外に出たら説明も隠す
      if (!visible) continue;
      const sx = ((v.x + 1) / 2) * w;
      let sy = ((1 - v.y) / 2) * h;
      const wide = it.pin.notice ? 200 : PIN;
      if (it.pin.notice) sy += PIN + 6;   // 注意書きは入口の札の下に
      let lift = 0;
      for (let tries = 0; tries < 8; tries++) {
        const hit = placed.find((p) => Math.abs(p.x - sx) < (p.w + wide) / 2 && Math.abs(p.y - (sy - lift)) < PIN);
        if (!hit) break;
        lift += PIN + 2;
      }
      placed.push({ x: sx, y: sy - lift, w: wide });
      it.el.style.left = `${sx}px`;
      it.el.style.top = `${sy - lift}px`;
      it.el.style.setProperty("--lift", `${lift}px`);
      it.el.classList.toggle("is-lifted", lift > 0);
      if (it.pin.id === openId) {
        // 札の上に出す。上に入りきらなければ札の下に出す
        const top = sy - lift - PIN;
        const below = top - pop.offsetHeight - 12 < 0;
        pop.classList.toggle("is-below", below);
        pop.style.left = `${Math.min(Math.max(sx, 150), w - 150)}px`;
        pop.style.top = `${below ? sy - lift + 8 : top}px`;
      }
    }
  }
  world.onFrame(() => { if (!root.hidden) place(); });

  return {
    show,
    hide() { show([]); },
  };
}
