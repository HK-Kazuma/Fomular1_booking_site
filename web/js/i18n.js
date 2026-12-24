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
  "event-aria": "April 2 to 4",
  "event-name": "F1 Japanese Grand Prix 2027",
  "event-place": "Suzuka Circuit (Mie, Japan)　Friday to Sunday",
  "find-seat": "<span>Find a seat</span>",
  // コース
  "course-h": "Built to scale from map data.",
  "course-p": "This line and the stand markers are drawn from the same data as the 3D circuit.",
  "stat-lap": "Lap length (official)",
  "stat-corners": "Corners (official)",
  "stat-stands": "Stands rebuilt in 3D",
  // 席からの眺め
  "views-h": '<span class="ph">Change your seat,</span> <span class="ph">change the view.</span>',
  "views-p": "Each one is the screen you get when you sit there in this site's 3D.",
  "v2-name": "<b>V2</b>Main straight",
  "b2-name": "<b>B2</b>Turn 2",
  "c-name": "<b>C</b>Turn 2",
  "view-go": "Go to this stand",
  // 選び方
  "flow-h": "How to choose",
  "flow1": "<b>Pick a stand</b>Start from the 3D map, seen from above.",
  "flow2": "<b>Pick a seat</b>Move in by area, then row, then seat.",
  "flow3": "<b>Sit and check</b>Look over the track from the eye height of that seat.",
  "flow4": "<b>See the way, then book</b>Check the route from the gate and where the restrooms are.",
  "end": '<span class="ph">Sit first.</span> <span class="ph">Then choose.</span>',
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
  ["nav-circuit", '.lp-nav a[href="#lp-course"]'],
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
  ["drive", '.hero-actions [data-action="drive"]'],
  ["try-v2", ".hero-actions .btn-glass"],
  ["event-aria", "#lp-event .event-date", "aria-label"],
  ["event-name", "#lp-event-title"],
  ["event-place", ".event-main p"],
  ["find-seat", ".event-row .btn"],
  ["course-h", "#lp-course-title"],
  ["course-p", "#lp-course .lp-lead"],
  ["stat-lap", ".lp-stats div:nth-child(1) dt"],
  ["stat-corners", ".lp-stats div:nth-child(2) dt"],
  ["stat-stands", ".lp-stats div:nth-child(3) dt"],
  ["views-h", "#lp-views-title"],
  ["views-p", "#lp-views-title + .lp-lead"],
  ["v2-name", '.lp-view[data-stand="V2"] .lp-view-name'],
  ["b2-name", '.lp-view[data-stand="B2"] .lp-view-name'],
  ["c-name", '.lp-view[data-stand="C"] .lp-view-name'],
  ["view-go", '.lp-view[data-stand="V2"] .lp-view-go'],
  ["view-go", '.lp-view[data-stand="B2"] .lp-view-go'],
  ["view-go", '.lp-view[data-stand="C"] .lp-view-go'],
  ["flow-h", "#lp-flow-title"],
  ["flow1", ".lp-flow li:nth-child(1)"], ["flow2", ".lp-flow li:nth-child(2)"],
  ["flow3", ".lp-flow li:nth-child(3)"], ["flow4", ".lp-flow li:nth-child(4)"],
  ["end", ".lp-end p"],
  ["buy", ".lp-end .btn"],
  ["note", ".lp-foot p:first-child"],
  ["loading", ".loading-text"],
  ["aria-cart", ".cart-btn", "aria-label"],
  ["aria-scroll", ".hero-scroll", "aria-label"],
  ["aria-nav", ".lp-nav", "aria-label"],
  ["aria-steps", ".steps", "aria-label"],
  ["aria-canvas", "#stage", "aria-label"],
];

const found = TARGETS.map(([key, sel, attr = null]) => ({ key, el: document.querySelector(sel), attr }))
  .filter((t) => t.el || console.warn(`i18n：${t.key} の差し替え先が見つかりません（index.html を変えたら TARGETS も直す）`));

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
