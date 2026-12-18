// 開発用：ルートの点を手で置く道具。URL に ?pick を付けたときだけ動く（http://localhost:8000/?pick）
//
// Shift+クリック … クリックした地面に点を置く（[x, z]、0.1m 単位）。置くたびにコンソールに点の並びを出し、クリップボードにも写す
// Backspace     … 最後の点を消す
// Escape        … 点を全部消す（次の区間を始める）
// routes.json に入っている区間・ゲートは灰色で出す（どこまで引いたか見えるように）
//
// 出てきた並びを routes.json の legs.<区間>.points（ゲートなら gates.<id>.point に1点）に貼る。
// 点は「行き」の向き（ゲート側 → 席側）に置く
import * as THREE from "three";

export const PICK = new URLSearchParams(globalThis.location?.search ?? "").has("pick");

const LIFT = 1.5;   // 地面から少し浮かせて描く（地面に埋もれないように）

export function createPicker({ world, terrain, groundHeight, routes }) {
  const group = new THREE.Group();
  group.name = "ルートの点（開発用）";
  world.scene.add(group);

  const at = ([x, z]) => new THREE.Vector3(x, groundHeight(x, z) + LIFT, z);
  const dotGeo = new THREE.SphereGeometry(2.5, 12, 8);

  function polyline(points, color) {
    const g = new THREE.Group();
    const mat = new THREE.MeshBasicMaterial({ color, depthTest: false });
    for (const p of points) {
      const m = new THREE.Mesh(dotGeo, mat);
      m.position.copy(at(p));
      m.renderOrder = 10;
      g.add(m);
    }
    if (points.length > 1) {
      const line = new THREE.Line(
        new THREE.BufferGeometry().setFromPoints(points.map(at)),
        new THREE.LineBasicMaterial({ color, depthTest: false }),
      );
      line.renderOrder = 10;
      g.add(line);
    }
    return g;
  }

  // routes.json にもう入っている区間とゲート（灰色）
  if (routes) {
    for (const leg of Object.values(routes.legs ?? {})) {
      if (leg.points?.length) group.add(polyline(leg.points, 0x888888));
    }
    for (const gate of Object.values(routes.gates ?? {})) {
      if (gate.point) group.add(polyline([gate.point], 0x333333));
    }
  }

  // いま置いている点（赤）
  const picked = [];
  let current = null;
  function redraw() {
    if (current) group.remove(current);
    current = polyline(picked, 0xe0262b);
    group.add(current);
    world.invalidate();
    world.wake();
    const text = JSON.stringify(picked);
    console.log(`[pick] ${picked.length}点`, text);
    navigator.clipboard?.writeText(text).catch(() => {});
    hint.textContent = `ルートの点：${picked.length}点　Shift+クリックで置く／Backspaceで戻す／Escで全部消す`;
  }

  const hint = document.createElement("div");
  hint.className = "pick-hint";
  hint.style.cssText = "position:fixed;left:12px;bottom:40px;z-index:50;padding:6px 10px;background:#111c;color:#fff;font-size:12px;border-radius:4px;pointer-events:none";
  document.body.appendChild(hint);

  const ray = new THREE.Raycaster();
  const ndc = new THREE.Vector2();
  let down = null;

  // main.js のクリック（スタンドを選ぶ等）より先に受けて、Shift+クリックはそちらへ渡さない
  window.addEventListener("pointerdown", (e) => {
    down = e.shiftKey ? { x: e.clientX, y: e.clientY } : null;
  }, { capture: true });
  window.addEventListener("pointerup", (e) => {
    if (!down || !e.shiftKey || e.target !== world.renderer.domElement) return;
    e.stopPropagation();
    if (Math.hypot(e.clientX - down.x, e.clientY - down.y) > 6) return;   // ドラッグは数えない
    ndc.set((e.clientX / window.innerWidth) * 2 - 1, -(e.clientY / window.innerHeight) * 2 + 1);
    ray.setFromCamera(ndc, world.camera);
    const h = ray.intersectObject(terrain, true)[0];
    if (!h) return;
    picked.push([Math.round(h.point.x * 10) / 10, Math.round(h.point.z * 10) / 10]);
    redraw();
  }, { capture: true });

  window.addEventListener("keydown", (e) => {
    if (e.target.closest?.("input, textarea")) return;
    if (e.key === "Backspace" && picked.length) { picked.pop(); redraw(); e.preventDefault(); }
    else if (e.key === "Escape" && picked.length) { picked.length = 0; redraw(); }
  });

  redraw();
  return { picked };
}
