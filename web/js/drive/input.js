// 走行モードの操作：キーボード（矢印・WASD）、画面のボタン（スマホ）、ゲームパッド
const KEYS = {
  ArrowUp: "throttle", KeyW: "throttle", ArrowDown: "brake", KeyS: "brake", Space: "brake",
  ArrowLeft: "left", KeyA: "left", ArrowRight: "right", KeyD: "right",
};

export function createInput(root, { onReset, onExit }) {
  const held = new Map();    // 操作 → 押している物（キー・指）の集まり
  let active = false;
  const press = (name, by) => (held.get(name) ?? held.set(name, new Set()).get(name)).add(by);
  const release = (name, by) => held.get(name)?.delete(by);
  const on = (name) => (held.get(name)?.size ? 1 : 0);

  window.addEventListener("keydown", (e) => {
    if (!active || e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.code === "KeyR") { if (!e.repeat) onReset(); return; }
    if (e.code === "Escape") { onExit(); return; }
    if (!KEYS[e.code]) return;
    e.preventDefault();
    press(KEYS[e.code], e.code);
  });
  window.addEventListener("keyup", (e) => { if (KEYS[e.code]) release(KEYS[e.code], e.code); });
  window.addEventListener("blur", () => held.clear());   // ほかの窓に移ったら、押しっぱなしにしない

  for (const b of root.querySelectorAll("[data-hold]")) {
    const name = b.dataset.hold;
    b.addEventListener("pointerdown", (e) => { e.preventDefault(); b.setPointerCapture(e.pointerId); press(name, e.pointerId); b.classList.add("is-held"); });
    for (const ev of ["pointerup", "pointercancel", "lostpointercapture"]) {
      b.addEventListener(ev, (e) => { release(name, e.pointerId); b.classList.toggle("is-held", !!on(name)); });
    }
    b.addEventListener("contextmenu", (e) => e.preventDefault());
  }

  return {
    setActive(v) { active = v; held.clear(); },
    read() {
      const r = { throttle: on("throttle"), brake: on("brake"), steer: on("left") - on("right") };
      const pad = [...(navigator.getGamepads?.() ?? [])].find((p) => p?.connected && p.mapping === "standard");
      if (pad) {
        const x = pad.axes[0];
        if (Math.abs(x) > 0.08) r.steer = -Math.sign(x) * ((Math.abs(x) - 0.08) / 0.92) ** 1.4;
        r.throttle = Math.max(r.throttle, pad.buttons[7]?.value ?? 0);
        r.brake = Math.max(r.brake, pad.buttons[6]?.value ?? 0);
      }
      return r;
    },
  };
}
