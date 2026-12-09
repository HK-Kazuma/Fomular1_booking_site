// 3D上のラベル（3D座標を毎フレーム画面座標に直して置く）
//   場所を選ぶ手順（map）… スタンド名
//   エリアを選ぶ手順（area）… 選んだスタンドのエリア番号（公式のブロックに合わせたスタンドはブロックの記号）
import * as THREE from "three";
import { areaCode } from "../booking/seatGeometry.js";

function makeLabel(root, text, className, onPick, onHover) {
  const el = document.createElement("button");
  el.type = "button";
  el.className = className;
  el.textContent = text;
  el.tabIndex = -1;
  el.addEventListener("click", onPick);
  el.addEventListener("pointerenter", () => onHover(true));
  el.addEventListener("pointerleave", () => onHover(false));
  root.appendChild(el);
  return el;
}

export function createLabels(world, stands, groundHeight, { onPick, onHover, onPickSection, onHoverSection }) {
  const root = document.getElementById("labels");
  const items = stands.map((stand) => {
    const el = makeLabel(root, stand.id, "stand-label", () => onPick(stand.id), (on) => onHover(on ? stand.id : null));
    const [x, z] = stand.center;
    const top = Math.max(...stand.sections.map((s) => Math.max(...s.rowTops.flat())));
    return { el, id: stand.id, pos: new THREE.Vector3(x, Math.max(top, groundHeight(x, z)) + 4, z) };
  });

  // エリアのラベル（スタンドを選んだときに作り直す）
  let sectionItems = [];
  function showSections(stand) {
    lastView.fill(NaN);   // 新しいラベルは次のコマで必ず置く
    for (const it of sectionItems) it.el.remove();
    sectionItems = [];
    if (!stand) return;
    sectionItems = stand.sections.map((section) => {
      const fp = section.footprint;
      const x = fp.reduce((a, p) => a + p[0], 0) / fp.length;
      const z = fp.reduce((a, p) => a + p[1], 0) / fp.length;
      const top = Math.max(...section.rowTops.flat());
      const el = makeLabel(root, areaCode(section), "stand-label area-label",
        () => onPickSection(section.id), (on) => onHoverSection(on ? section.id : null));
      return { el, id: section.id, pos: new THREE.Vector3(x, top + 2, z) };
    });
  }

  const v = new THREE.Vector3();
  function place(list) {
    const w = window.innerWidth, h = window.innerHeight;
    for (const it of list) {
      v.copy(it.pos).project(world.camera);
      const visible = v.z < 1 && Math.abs(v.x) < 1.1 && Math.abs(v.y) < 1.1;
      it.el.style.visibility = visible ? "visible" : "hidden";
      it.el.style.left = `${((v.x + 1) / 2) * w}px`;
      it.el.style.top = `${((1 - v.y) / 2) * h}px`;
    }
  }
  // カメラ・画面の大きさ・手順が前のコマと同じなら置き直さない（無駄なページの再計算を省く）
  const lastView = new Float64Array(35).fill(NaN);
  let lastStep = "";
  function viewSame(step) {
    const a = world.camera.matrixWorld.elements, b = world.camera.projectionMatrix.elements;
    let same = step === lastStep && lastView[32] === window.innerWidth && lastView[33] === window.innerHeight;
    for (let i = 0; i < 16; i++) {
      if (lastView[i] !== a[i] || lastView[16 + i] !== b[i]) same = false;
      lastView[i] = a[i]; lastView[16 + i] = b[i];
    }
    lastView[32] = window.innerWidth; lastView[33] = window.innerHeight; lastStep = step;
    return same;
  }
  world.onFrame(() => {
    const step = document.body.dataset.step;
    if (step !== "map" && step !== "area") { lastStep = step; return; }
    if (viewSame(step)) return;
    if (step === "map") place(items);
    else place(sectionItems);
  });

  return {
    setHover(id) { for (const it of items) it.el.classList.toggle("is-hover", it.id === id); },
    setSectionHover(id) { for (const it of sectionItems) it.el.classList.toggle("is-hover", it.id === id); },
    showSections,
  };
}
