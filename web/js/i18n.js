// 日本語 / English の切り替え（トップの案内と上部バー）
// HTML に書いてある日本語を元の文言として覚えておき、英語のときだけ下の辞書で差し替える。
// 辞書にない画面（席選び・カートなど）は、いまのところ日本語のまま。
const KEY = "gridview-lang";

const EN = {
  // 上部バー
  "nav-event": "Event",
  "nav-circuit": "Circuit",
  "step-map": "Place",
  "step-area": "Area",
  "step-stand": "Row",
  "step-row": "Seat",
  "step-checkout": "Confirm",
  "cart": "Cart",
  // ヒーロー
  "hero-event": "Japanese Grand Prix 2027　Suzuka Circuit　Apr 2 (Fri) – 4 (Sun)",
  "hero-title": "Sit first.<br>Then choose your seat.",
  "hero-lead": "Terrain and grandstands are rebuilt at true scale from map data. Click any seat to look out over the track from where you would sit.",
  "buy": "Buy tickets",
  "try-v2": "Try sitting in V2",
  "drive": "Drive the circuit",
  // イベント
  "lp-event-h": "<span>EVENT</span>Current event",
  "event-date": "Fri – 4/4 Sun",
  "event-name": "F1 Japanese Grand Prix 2027",
  "event-place": "Suzuka Circuit (Mie, Japan)",
  "find-seat": "Find a seat",
  // 特長
  "lp-feat-h": "<span>FEATURES</span>Why GRIDVIEW",
  "f1-t": "A true-scale 3D circuit",
  "f1-p": "Terrain, track and grandstands rebuilt at real size from GSI elevation data and map data.",
  "f2-t": "See it from the seat",
  "f2-p": "Pick a seat and experience exactly how the track looks from there.",
  "f3-t": "The way to your seat, too",
  "f3-p": "A 3D guide from the gate to your seat, with restrooms, shops and more along the way.",
  // 流れ
  "lp-how-h": "<span>HOW TO</span>How it works",
  "flow1": "<b>Buy tickets</b>Start choosing a grandstand with “Buy tickets”",
  "flow2": "<b>Choose a grandstand</b>Pick a stand you like on the 3D circuit",
  "flow3": "<b>Choose a seat</b>Narrow down by area, row, then seat",
  "flow4": "<b>Check the view and book</b>See the view from your seat, then add it to your cart",
  "note": "This is a demo site. Dates, prices and availability are all fictional, and no real purchase can be made.",
  // そのほか
  "loading": "Building Suzuka Circuit…",
  "title": "GRIDVIEW — Choose your seat by sitting in it, Suzuka Circuit",
  "aria-cart": "View cart",
  "aria-scroll": "Scroll down",
  "aria-nav": "On this page",
  "aria-steps": "Booking steps",
  "aria-canvas": "3D model of Suzuka Circuit",
};

// [キー, 選び方, 属性] 属性が無ければ中身（innerHTML）を差し替える
const TARGETS = [
  ["nav-event", '.lp-nav a[href="#lp-event"][data-action="scroll-down"]'],
  ["nav-circuit", '.lp-nav a[data-action="start"]'],
  ["step-map", '.steps li[data-for="map"]'],
  ["step-area", '.steps li[data-for="area"]'],
  ["step-stand", '.steps li[data-for="stand"]'],
  ["step-row", '.steps li[data-for="row"]'],
  ["step-checkout", '.steps li[data-for="checkout"]'],
  ["cart", ".cart-label"],
  ["hero-event", ".hero-event"],
  ["hero-title", "#hero-title"],
  ["hero-lead", ".hero-lead"],
  ["buy", ".hero-actions .btn-primary"],
  ["try-v2", ".hero-actions .btn-glass"],
  ["drive", '.hero-actions [data-action="drive"]'],
  ["lp-event-h", "#lp-event .lp-title"],
  ["event-date", ".event-date span"],
  ["event-name", ".event-main h3"],
  ["event-place", ".event-main p"],
  ["find-seat", ".event-card .btn"],
  ["lp-feat-h", ".lp-cards", "prev"],
  ["f1-t", ".lp-card:nth-child(1) h3"], ["f1-p", ".lp-card:nth-child(1) p"],
  ["f2-t", ".lp-card:nth-child(2) h3"], ["f2-p", ".lp-card:nth-child(2) p"],
  ["f3-t", ".lp-card:nth-child(3) h3"], ["f3-p", ".lp-card:nth-child(3) p"],
  ["lp-how-h", ".lp-flow", "prev"],
  ["flow1", ".lp-flow li:nth-child(1)"], ["flow2", ".lp-flow li:nth-child(2)"],
  ["flow3", ".lp-flow li:nth-child(3)"], ["flow4", ".lp-flow li:nth-child(4)"],
  ["note", ".hero-note"],
  ["loading", "#loading"],
  ["aria-cart", ".cart-btn", "aria-label"],
  ["aria-scroll", ".hero-scroll", "aria-label"],
  ["aria-nav", ".lp-nav", "aria-label"],
  ["aria-steps", ".steps", "aria-label"],
  ["aria-canvas", "#stage", "aria-label"],
];

const found = TARGETS.map(([key, sel, mode]) => {
  let el = document.querySelector(sel);
  if (mode === "prev") el = el?.previousElementSibling;   // 見出しは対象の一つ前にある
  return { key, el, attr: mode && mode !== "prev" ? mode : null };
}).filter((t) => t.el);

// 元の（日本語の）文言を覚えておく
for (const t of found) t.ja = t.attr ? t.el.getAttribute(t.attr) : t.el.innerHTML;
const jaTitle = document.title;

let lang = "ja";

export function getLang() { return lang; }

export function setLang(next) {
  lang = next === "en" ? "en" : "ja";
  try { localStorage.setItem(KEY, lang); } catch { /* 保存できなくても切り替えはできる */ }
  document.documentElement.lang = lang;
  document.title = lang === "en" ? EN.title : jaTitle;
  for (const t of found) {
    const text = lang === "en" ? EN[t.key] : t.ja;
    if (t.attr) t.el.setAttribute(t.attr, text); else t.el.innerHTML = text;
  }
  document.querySelectorAll(".lang-btn").forEach((b) => {
    const on = b.dataset.lang === lang;
    b.classList.toggle("is-on", on);
    b.setAttribute("aria-pressed", String(on));
  });
}

document.addEventListener("click", (e) => {
  const b = e.target.closest(".lang-btn");
  if (b) setLang(b.dataset.lang);
});

let saved = null;
try { saved = localStorage.getItem(KEY); } catch { /* 読めなければ日本語 */ }
if (saved === "en") setLang("en");
