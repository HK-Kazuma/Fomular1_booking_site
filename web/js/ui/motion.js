// トップ（ランディング）と画面の切り替えの「動き」。ライブラリは使わず、ここだけで完結させる（GSAP・Lenis は入れない）。
//
//   ・慣性スクロール … マウスのホイールの1段ごとのカクつきを、なめらかに追いかける動きに変える（マウスのときだけ。
//                     タッチ・トラックパッドの指の動きはブラウザの慣性のほうが自然なので、そのまま）
//   ・スクロール連動 … トップを下へ送るほど、背景の3Dが真上から斜め上空へ傾く（rig.setDriftTilt）。文字は少し遅れて上へ
//   ・出てくる動き   … 画面に入った見出し・カードを下からふわっと出す（IntersectionObserver。1回だけ）
//   ・ボタン         … マウスに少し吸い寄せられる（マウスのときだけ）
//   ・パネル         … 手順が変わって中身が入れ替わったとき、上から順にふわっと出す
//   ・雰囲気の映像   … look.json の mood に生成素材（Higgsfield など）を置いたときだけ、画面に近づいてから読む
//
// 動かすのは transform と opacity だけ（レイアウトの計算と描き直しが起きない）。
// 「視差効果を減らす」の設定のときは、どれも動かさずにすぐ最後の状態にする。

const reduced = () => window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
const finePointer = () => window.matchMedia?.("(hover: hover) and (pointer: fine)").matches;

// ── 慣性スクロール ──
// 目標の位置（ホイールで動かす）に、今の位置を指数的に近づける。止まったら rAF も止める（何もしていないときの負荷は 0）
export function createSmoothScroll(el, { follow = 0.1, onScroll } = {}) {
  let target = el.scrollTop, pos = el.scrollTop, lastSet = -1, raf = 0, last = 0;
  const enabled = () => !reduced() && finePointer();
  const max = () => el.scrollHeight - el.clientHeight;

  function tick(now) {
    const dt = Math.min((now - last) / 1000, 0.05);
    last = now;
    const d = target - pos;
    if (Math.abs(d) < 0.5) { pos = target; raf = 0; }
    else pos += d * (1 - Math.exp(-dt / follow));
    lastSet = Math.round(pos);
    el.scrollTop = lastSet;
    if (raf) raf = requestAnimationFrame(tick);
  }
  function run() {
    if (raf) return;
    last = performance.now();
    raf = requestAnimationFrame(tick);
  }

  el.addEventListener("wheel", (e) => {
    if (!enabled() || e.ctrlKey) return;               // ピンチ（ctrl+ホイール）はブラウザに任せる
    // トラックパッドは小さな値が細かく来て、すでに滑らか。マウスのホイール（1段 ≒ 100px）だけ引き受ける
    const px = e.deltaMode === 1 ? e.deltaY * 32 : e.deltaMode === 2 ? e.deltaY * el.clientHeight : e.deltaY;
    if (Math.abs(px) < 40 && !raf) return;
    e.preventDefault();
    if (!raf) target = pos = el.scrollTop;
    target = Math.max(0, Math.min(max(), target + px));
    run();
  }, { passive: false });

  // キーボード・スクロールバー・タッチで動いたら、目標をそこに合わせる（引き戻さない）
  el.addEventListener("scroll", () => {
    if (Math.abs(el.scrollTop - lastSet) > 1) { cancelAnimationFrame(raf); raf = 0; target = pos = el.scrollTop; }
    onScroll?.(el.scrollTop);
  }, { passive: true });

  return {
    // 要素まで（または位置まで）なめらかに送る。動きを減らす設定ならすぐ
    to(dest) {
      const y = typeof dest === "number" ? dest : dest.getBoundingClientRect().top - el.getBoundingClientRect().top + el.scrollTop;
      if (reduced()) { el.scrollTop = y; return; }
      target = Math.max(0, Math.min(max(), y));
      if (!raf) pos = el.scrollTop;
      run();
    },
    reset() { cancelAnimationFrame(raf); raf = 0; target = pos = lastSet = 0; el.scrollTop = 0; onScroll?.(0); },
  };
}

// ── 画面に入ったら出す ──
// [data-reveal] に is-in を付ける（CSS で下からふわっと）。親に data-reveal-group があれば、子を順に少しずつ遅らせる
export function observeReveals(root) {
  const items = root.querySelectorAll("[data-reveal]");
  if (reduced() || !("IntersectionObserver" in window)) { items.forEach((n) => n.classList.add("is-in")); return; }
  root.querySelectorAll("[data-reveal-group]").forEach((g) => {
    [...g.querySelectorAll("[data-reveal]")].forEach((n, i) => n.style.setProperty("--d", `${i * 70}ms`));
  });
  const io = new IntersectionObserver((entries) => {
    for (const e of entries) if (e.isIntersecting) { e.target.classList.add("is-in"); io.unobserve(e.target); }
  }, { root: root.matches?.(".landing") ? root : null, rootMargin: "0px 0px -12% 0px" });
  items.forEach((n) => io.observe(n));
}

// ── 数字を数え上げる（画面に入ったときに1回） ──
export function observeCounters(root) {
  const items = root.querySelectorAll("[data-count]");
  const show = (n, v) => { n.textContent = v.toFixed(Number(n.dataset.decimals ?? 0)); };
  if (reduced() || !("IntersectionObserver" in window)) { items.forEach((n) => show(n, Number(n.dataset.count))); return; }
  const io = new IntersectionObserver((entries) => {
    for (const e of entries) {
      if (!e.isIntersecting) continue;
      io.unobserve(e.target);
      const n = e.target, to = Number(n.dataset.count), t0 = performance.now(), dur = 1400;
      const step = (now) => {
        const t = Math.min(1, (now - t0) / dur);
        show(n, to * (1 - Math.pow(1 - t, 4)));   // 速く数えて、最後にゆっくり止まる
        if (t < 1) requestAnimationFrame(step);
      };
      requestAnimationFrame(step);
    }
  }, { root: root.matches?.(".landing") ? root : null, threshold: 0.6 });
  items.forEach((n) => io.observe(n));
}

// ── 流れる帯：画面の外では止める（見えていないアニメーションの合成をしない） ──
export function pauseOffscreen(nodes, root = null) {
  if (!("IntersectionObserver" in window)) return;
  const io = new IntersectionObserver((entries) => {
    for (const e of entries) e.target.classList.toggle("is-paused", !e.isIntersecting);
  }, { root });
  nodes.forEach((n) => io.observe(n));
}

// ── ボタンがマウスに少し吸い寄せられる（マウスのときだけ。動きは最大 6px） ──
export function magnetize(selector, strength = 0.18) {
  if (reduced() || !finePointer()) return;
  document.addEventListener("pointermove", (e) => {
    const b = e.target.closest?.(selector);
    if (!b) return;
    const r = b.getBoundingClientRect();
    const x = (e.clientX - (r.left + r.width / 2)) * strength;
    const y = (e.clientY - (r.top + r.height / 2)) * strength;
    b.style.setProperty("--mx", `${Math.max(-6, Math.min(6, x))}px`);
    b.style.setProperty("--my", `${Math.max(-6, Math.min(6, y))}px`);
  }, { passive: true });
  document.addEventListener("pointerout", (e) => {
    const b = e.target.closest?.(selector);
    if (b && !b.contains(e.relatedTarget)) { b.style.removeProperty("--mx"); b.style.removeProperty("--my"); }
  }, { passive: true });
}

// ── パネルの中身が入れ替わったとき、上から順にふわっと出す ──
// 同じ手順の中での描き直し（ホバー・日付の切り替えなど）では動かさない。key が変わったときだけ
let lastKey = null;
export function staggerIn(container, key) {
  if (key === lastKey) return;
  lastKey = key;
  if (reduced() || !container.animate) return;
  [...container.children].slice(0, 8).forEach((n, i) => {
    n.animate(
      [{ opacity: 0, transform: "translateY(10px)" }, { opacity: 1, transform: "none" }],
      { duration: 420, delay: 40 + i * 45, easing: "cubic-bezier(.2,.8,.2,1)", fill: "backwards" },
    );
  });
}

// ── 雰囲気の映像・画像（生成素材）──
// look.json の mood に置いたときだけ出す。席からの眺め・施設・ルートとは混ぜず、トップの雰囲気づくりにだけ使う。
//   ・画面に近づくまで読まない（最初の表示を重くしない）
//   ・データ節約モード・動きを減らす設定・スマホ（mobileVideo が false のとき）は、映像を読まずに静止画だけ
//   ・画面の外に出たら映像を止める
export function mountMood(section, mood) {
  if (!section || !mood || (!mood.video && !mood.poster)) return;
  section.hidden = false;
  const frame = section.querySelector(".lp-mood-frame");
  const cap = section.querySelector(".lp-mood-cap");
  if (cap && mood.label) cap.textContent = mood.label;
  const saveData = navigator.connection?.saveData || /2g/.test(navigator.connection?.effectiveType ?? "");
  const small = window.matchMedia?.("(max-width: 760px)").matches;
  const useVideo = mood.video && !saveData && !reduced() && (!small || mood.mobileVideo);
  let media = null;
  const load = () => {
    if (useVideo) {
      media = Object.assign(document.createElement("video"), {
        muted: true, loop: true, playsInline: true, preload: "metadata", src: mood.video,
      });
      media.setAttribute("muted", "");
      media.setAttribute("aria-hidden", "true");
      if (mood.poster) media.poster = mood.poster;
    } else if (mood.poster) {
      media = Object.assign(document.createElement("img"), { src: mood.poster, alt: "", decoding: "async" });
    }
    if (media) frame.append(media);
  };
  if (!("IntersectionObserver" in window)) { load(); media?.play?.().catch(() => {}); return; }
  const io = new IntersectionObserver((entries) => {
    const vis = entries.some((e) => e.isIntersecting);
    if (vis && !media) load();
    if (media?.play) { if (vis) media.play().catch(() => {}); else media.pause(); }
  }, { root: section.closest(".landing"), rootMargin: "300px 0px" });
  io.observe(section);
}
