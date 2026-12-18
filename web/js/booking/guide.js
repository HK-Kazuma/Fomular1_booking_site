// 席までの行き方（観戦カード「行く／観る」とルート線）の中身を組み立てる。
// DOM も 3D も触らない。入力は2つのJSON（data.seatGuides と data.routes）、出力は画面がそのまま並べられる形。
//
//   seats_V_B_C_final.json … 何が書いてあるか（文言・確認度・出典・坂）
//   routes.json           … どこを通るか（ゲートの位置・区間の点）。坂は持たない（terrain の leg で結ぶ）
//
// 帰り（席 → ゲート）は今回は作らない方針。JSON の back は調査の記録として残しているが、画面では使わない

// 確認度の4段階。key は CSS のクラス名に使う
const CONFIDENCE = {
  "確認済み(公式)": { key: "official", label: "確認済み（公式）" },
  "動画で目視": { key: "video", label: "動画で目視" },
  "推定": { key: "guess", label: "推定" },
  "不明": { key: "unknown", label: "不明" },
};
const badgesOf = (c) => [c ?? "不明"].flat().map((v) => CONFIDENCE[v] ?? CONFIDENCE["不明"]);

// 画面で切り替えるゲート（距離のデータはプールサイドもあるが、ルート線はこの2つだけ引く）
export const SWITCH_GATES = ["main", "turn1"];

// 坂の向きの大まかな分類（線の色に使う）
export function slopeKind(slope = "") {
  if (slope.includes("上り")) return "up";
  if (slope.includes("下り")) return "down";
  if (slope.includes("平坦")) return "flat";
  return "unknown";
}

// スタンドID（V1・V2・B2・C）からその席のデータ。無ければ null（B1 など、まだ調べていないスタンド）
export function seatFor(guides, standId) {
  return guides?.seats.find((s) => s.stands.includes(standId)) ?? null;
}

// どの席の terrain に書いてあっても、区間（leg）の坂は同じ道の性質なので、全部の席から集めておく
// 例：C席をメインゲートから行くと「GPスクエア〜A席裏」を通る。その坂は B席のデータに書いてある
function terrainByLeg(guides) {
  const map = new Map();
  for (const seat of guides.seats) {
    for (const t of seat.go.terrain ?? []) if (t.leg) map.set(t.leg, t);
  }
  return map;
}

/**
 * ゲートから席までのルート（線を引くための形）。点は routes.json のとおり、ゲート側 → 席側の向き
 * @param routes  routes.json
 * @param seatId  "V" | "B" | "C"
 * @param gateId  "main" | "turn1"
 * @param terrain 区間ID → terrain の項目（無ければ坂は「不明」）
 * @returns { gateId, gate, segments: [{ legId, name, slope, kind, confidence, points }], missing: [legId] } | null
 */
export function buildRoute(routes, seatId, gateId, terrain = new Map()) {
  const legIds = routes?.routes?.[seatId]?.[gateId];
  if (!legIds) return null;
  const segments = legIds.map((legId) => {
    const leg = routes.legs[legId] ?? { name: legId, points: [] };
    const t = terrain.get(legId);
    const slope = t?.slope ?? "不明";
    return { legId, name: leg.name, slope, kind: slopeKind(slope), confidence: badgesOf(t?.confidence), points: leg.points ?? [] };
  });
  return {
    gateId,
    gate: routes.gates?.[gateId] ?? null,
    segments,
    missing: segments.filter((s) => s.points.length < 2).map((s) => s.legId),
  };
}

// 出典のキーの配列 → 画面に出す形（名前・URL・年度）
function sourcesOf(guides, keys = []) {
  return keys.map((k) => guides.sources[k]).filter(Boolean);
}

// JSONの項目 → カードの1行
function row(guides, label, item, text = item?.text) {
  if (!item) return null;
  return { label, text, note: item.note ?? null, badges: badgesOf(item.confidence), sources: sourcesOf(guides, item.sources) };
}

// 坂の行。ルートの区間ごとに、調べた記述があればそれを、無ければ「不明」を出す。席のまわり一帯（leg: null）は最後に
function slopeRows(guides, seat, route) {
  const rows = [];
  const terrain = terrainByLeg(guides);
  for (const seg of route?.segments ?? []) {
    const t = terrain.get(seg.legId);
    if (!t) {
      rows.push({ label: `坂（${seg.name}）`, text: "調べられていません", note: null, badges: badgesOf("不明"), sources: [], kind: "unknown" });
      continue;
    }
    rows.push({ ...row(guides, `坂（${t.section}）`, t, t.slope), kind: seg.kind });
  }
  for (const t of (seat.go.terrain ?? []).filter((t) => !t.leg)) {
    rows.push({ ...row(guides, `坂（${t.section}）`, t, t.slope), kind: slopeKind(t.slope) });
  }
  return rows;
}

/**
 * 観戦カードの中身
 * @param guides  seats_V_B_C_final.json
 * @param routes  routes.json（無くてもよい。そのときは線なし・坂は席のまわりの記述だけ）
 * @param standId スタンドID（V1・V2・B2・C）
 * @param gateId  "main" | "turn1"。省略するとおすすめのゲート
 * @returns { seatId, name, gateId, gates, tabs: { go, see }, route, checkedAt } | null
 */
export function toGuide(guides, routes, standId, gateId) {
  const seat = seatFor(guides, standId);
  if (!seat) return null;
  const gate = gateId ?? defaultGate(guides, standId);
  const route = buildRoute(routes, seat.seatId, gate, terrainByLeg(guides));
  const walk = seat.go.walkFromGate;

  const go = [
    row(guides, "おすすめの入口", seat.go.gateRecommended),
    row(guides, `${guides.gates[gate]}から`, walk, walk.values[gate] ?? "—"),
    row(guides, "GPスクエアから", seat.go.walkFromGPSquare),
    ...slopeRows(guides, seat, route),
    row(guides, "階段", seat.go.steps),
  ].filter(Boolean);

  const see = [
    row(guides, "トイレ", seat.see.toilet),
    row(guides, "売店・自販機", seat.see.shops),
    row(guides, "授乳室", seat.see.nursingRoom),
    row(guides, "車いす観戦エリア", seat.see.wheelchair),
    ...(seat.see.notes ?? []).map((n) => row(guides, "注意", n)),
  ].filter(Boolean);

  return {
    seatId: seat.seatId,
    name: seat.name,
    gateId: gate,
    gates: SWITCH_GATES.map((id) => ({ id, name: guides.gates[id], distance: walk.values[id] ?? "—" })),
    tabs: { go, see },
    route,
    checkedAt: guides._meta.checkedAt,
  };
}

// 席を選んだときに最初に出すゲート（おすすめの入口）
export function defaultGate(guides, standId) {
  const g = seatFor(guides, standId)?.go.gateRecommended.gate;
  return SWITCH_GATES.includes(g) ? g : "main";
}

// スタンド一覧に出す1行（例「メインゲート 1.0km・1コーナーゲート 470m」）。データが無ければ null
export function guideSummary(guides, standId) {
  const seat = seatFor(guides, standId);
  if (!seat) return null;
  return SWITCH_GATES.map((id) => `${guides.gates[id]} ${seat.go.walkFromGate.values[id]}`).join("・");
}
