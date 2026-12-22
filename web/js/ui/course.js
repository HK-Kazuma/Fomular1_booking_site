// トップの案内の「コースの線」。3Dと同じ中心線（scene.json）とスタンドの位置（stands.json）から SVG を描く
// 上が北。1単位＝1m。色・太さ・線が引かれる動きは style.css の .lp-course-map
const NS = "http://www.w3.org/2000/svg";
const KEY = { V1: "V", V2: "V", B1: "B", B2: "B", C: "C" };   // 行き方まで調べてある席（seats_V_B_C_final.json）

export function drawCourse(svg, { scene, stands }) {
  if (!svg) return;
  const pts = scene.track.points;
  const xs = pts.map((p) => p[0]), zs = pts.map((p) => p[2]);
  const pad = 70;
  const x0 = Math.min(...xs) - pad, z0 = Math.min(...zs) - pad;
  const w = Math.max(...xs) + pad - x0, h = Math.max(...zs) + pad - z0;
  svg.setAttribute("viewBox", [x0, z0, w, h].map(Math.round).join(" "));
  const add = (tag, attrs, text) => {
    const el = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
    if (text) el.textContent = text;
    svg.append(el);
  };
  const d = `M${pts.filter((_, i) => i % 3 === 0).map((p) => `${p[0].toFixed(0)} ${p[2].toFixed(0)}`).join("L")}Z`;
  add("path", { class: "edge", d });
  add("path", { class: "line", d, pathLength: 1 });
  const groups = {};
  for (const { id, center: [x, z] } of stands) {
    add("circle", { class: KEY[id] ? "stand is-key" : "stand", cx: x, cy: z, r: KEY[id] ? 20 : 11 });
    if (KEY[id]) (groups[KEY[id]] ??= []).push([x, z]);
  }
  // V・B は2つのスタンドの右、C は左に名前を置く（コースの線と重ならない側）
  for (const [name, list] of Object.entries(groups)) {
    const left = name === "C";
    const x = left ? Math.min(...list.map((p) => p[0])) - 34 : Math.max(...list.map((p) => p[0])) + 34;
    const y = list.reduce((a, p) => a + p[1], 0) / list.length;
    add("text", { x, y, "text-anchor": left ? "end" : "start", "dominant-baseline": "central" }, name);
  }
}
