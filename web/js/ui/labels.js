// 地図上のスタンド名ラベル（3D座標を毎フレーム画面座標に直して置く）
import * as THREE from "three";

export function createLabels(world, stands, groundHeight, onPick, onHover) {
  const root = document.getElementById("labels");
  const items = stands.map((stand) => {
    const el = document.createElement("button");
    el.type = "button";
    el.className = "stand-label";
    el.textContent = stand.id;
    el.tabIndex = -1;
    el.addEventListener("click", () => onPick(stand.id));
    el.addEventListener("pointerenter", () => onHover(stand.id));
    el.addEventListener("pointerleave", () => onHover(null));
    root.appendChild(el);
    const [x, z] = stand.center;
    const top = Math.max(...stand.sections.map((s) => s.origin[1] + s.rows * 0.4));
    return { el, stand, pos: new THREE.Vector3(x, Math.max(top, groundHeight(x, z)) + 4, z) };
  });

  const v = new THREE.Vector3();
  world.onFrame(() => {
    if (document.body.dataset.step !== "map") return;
    const w = window.innerWidth, h = window.innerHeight;
    for (const it of items) {
      v.copy(it.pos).project(world.camera);
      const visible = v.z < 1 && Math.abs(v.x) < 1.1 && Math.abs(v.y) < 1.1;
      it.el.style.visibility = visible ? "visible" : "hidden";
      it.el.style.left = `${((v.x + 1) / 2) * w}px`;
      it.el.style.top = `${((1 - v.y) / 2) * h}px`;
    }
  });

  return {
    setHover(id) { for (const it of items) it.el.classList.toggle("is-hover", it.stand.id === id); },
  };
}
