// 席までの行き方（観戦カード「行く／観る」とルート線）の中身を組み立てる。
// DOM も 3D も触らない。入力は2つのJSON（data.seatGuides と data.routes）、出力は画面がそのまま並べられる形。
//
//   seats_V_B_C_final.json … 何が書いてあるか（文言・確認度・出典・坂）
//   routes.json           … どこを通るか（ゲートの位置・区間の点・席の入口）。坂は持たない（terrain の leg で結ぶ）
//   facilities.json       … ルートの上に出すトイレ・自販機・売店・授乳室（位置は推定。あるかの確認度つき）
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

// 始まりのゲートとは別に、線が通るゲート（starts があり、その点を線が通るときだけ。V席は通らないので null）
function passesGate(routes, gateId, segments) {
  const gate = routes.starts?.[gateId] ? routes.gates?.[gateId] : null;
  if (!gate?.point) return null;
  return segments.some((s) => s.points.some(([x, z]) => x === gate.point[0] && z === gate.point[1])) ? gate : null;
}

/**
 * ゲートから席までのルート（線を引くための形）。点は routes.json のとおり、ゲート側 → 席側の向き
 * @param routes  routes.json
 * @param seatId  "V" | "B" | "C"
 * @param gateId  "main" | "turn1"
 * @param terrain 区間ID → terrain の項目（無ければ坂は「不明」）
 * @param standId スタンドID（V1・V2・B2・C）。routes.json の entrances にあれば、最後の点から席の入口までをつなぐ
 * @returns { gateId, gate, entrance, segments: [{ legId, name, slope, kind, confidence, points }], missing: [legId] } | null
 */
export function buildRoute(routes, seatId, gateId, terrain = new Map(), standId = null) {
  const legIds = routes?.routes?.[seatId]?.[gateId];
  if (!legIds) return null;
  const segments = legIds.map((legId) => {
    const leg = routes.legs[legId] ?? { name: legId, points: [] };
    const t = terrain.get(legId);
    const slope = t?.slope ?? "不明";
    return { legId, name: leg.name, slope, kind: slopeKind(slope), confidence: badgesOf(t?.confidence), points: leg.points ?? [] };
  });
  // 席の入口（V1 と V2 は入口が別なので、スタンドごと）。最後の区間の終わりから入口までの短い線を足す
  const entrance = standId ? routes.entrances?.[standId] ?? null : null;
  const last = [...segments].reverse().find((s) => s.points.length >= 2);
  if (entrance?.point && last) {
    const end = last.points[last.points.length - 1];
    if (Math.hypot(end[0] - entrance.point[0], end[1] - entrance.point[1]) > 1) {
      segments.push({ legId: "entrance", name: entrance.name, slope: last.slope, kind: last.kind, confidence: last.confidence, points: [end, entrance.point], connector: true });
    }
  }
  return {
    gateId,
    // 始まりのゲート（starts にあればそれ。1コーナーのルートは GPスクエアの出入り口ゲートから）と、途中で通るゲート
    gate: routes.gates?.[routes.starts?.[gateId] ?? gateId] ?? null,
    via: passesGate(routes, gateId, segments),
    entrance,
    segments,
    missing: segments.filter((s) => s.points.length < 2).map((s) => s.legId),
  };
}

const WALK_M_PER_MIN = 67;   // 歩く速さ（分速67m = 時速4km。混雑・手荷物検査の待ちは含まない）
const SAMPLE = 10;           // 標高を拾う間隔 m（細かすぎると地形データの凹凸を坂として数えてしまう）

// 点の並び1本の長さと上り下り（地形データから）
function legStats(points, groundHeight) {
  let length = 0, up = 0, down = 0, first = null, lastH = null;
  for (let i = 0; i < points.length - 1; i++) {
    const [x0, z0] = points[i], [x1, z1] = points[i + 1];
    const d = Math.hypot(x1 - x0, z1 - z0);
    const n = Math.max(1, Math.round(d / SAMPLE));
    for (let k = i === 0 ? 0 : 1; k <= n; k++) {
      const h = groundHeight ? groundHeight(x0 + ((x1 - x0) * k) / n, z0 + ((z1 - z0) * k) / n) : 0;
      if (first === null) first = h;
      if (lastH !== null) { if (h > lastH) up += h - lastH; else down += lastH - h; }
      lastH = h;
    }
    length += d;
  }
  return { length, up, down, rise: (lastH ?? 0) - (first ?? 0) };
}

/**
 * 線の長さ・歩く時間・上り下りの合計（地形データから。目安）
 * @param route        buildRoute の結果
 * @param groundHeight (x, z) → 地面の高さ m
 * @returns { length, minutes, up, down, rise, legs: Map(legId → { length, up, down, rise }) } | null（線が無いとき）
 */
export function routeStats(route, groundHeight) {
  const legs = new Map();
  let length = 0, up = 0, down = 0, rise = 0;
  for (const seg of route?.segments ?? []) {
    if (seg.points.length < 2) continue;
    const st = legStats(seg.points, groundHeight);
    legs.set(seg.legId, st);
    length += st.length; up += st.up; down += st.down; rise += st.rise;
  }
  if (!legs.size) return null;
  return { length, minutes: Math.max(1, Math.ceil(length / WALK_M_PER_MIN)), up, down, rise, legs };
}

// 地形データから見た坂のことば（調べた記録が無い区間に、推定として出す）
function terrainWords(st) {
  const kind = Math.abs(st.rise) < 3 ? "flat" : st.rise > 0 ? "up" : "down";
  const word = { flat: "ほぼ平坦", up: "上り", down: "下り" }[kind];
  return { kind, text: `地形データでは${word}（上り計 約${Math.round(st.up)}m・下り計 約${Math.round(st.down)}m、約${Math.round(st.length / 10) * 10}m）` };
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
function slopeRows(guides, seat, route, stats) {
  const rows = [];
  const terrain = terrainByLeg(guides);
  for (const seg of route?.segments ?? []) {
    if (seg.connector) continue;   // 席の入口までの短い線は坂の行にしない
    const t = terrain.get(seg.legId);
    if (!t) {
      // 現地で調べた記録は無い。地形データ（国土地理院の標高）から計算した目安だけを「推定」で出す。線の色は「不明」のまま
      const st = stats?.legs.get(seg.legId);
      if (st) {
        const w = terrainWords(st);
        rows.push({ label: `坂（${seg.name}）`, text: w.text, note: "現地で確かめた記録はありません。国土地理院の標高から計算した目安です", badges: badgesOf("推定"), sources: [], kind: "unknown" });
      } else {
        rows.push({ label: `坂（${seg.name}）`, text: "調べられていません", note: null, badges: badgesOf("不明"), sources: [], kind: "unknown" });
      }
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
 * @param opts    { groundHeight }（あれば線の長さ・歩く時間・上り下りを足す）
 * @returns { seatId, name, gateId, gates, tabs: { go, see }, route, stats, checkedAt } | null
 */
export function toGuide(guides, routes, standId, gateId, { groundHeight = null } = {}) {
  const seat = seatFor(guides, standId);
  if (!seat) return null;
  const gate = gateId ?? defaultGate(guides, standId);
  const route = buildRoute(routes, seat.seatId, gate, terrainByLeg(guides), standId);
  const stats = route ? routeStats(route, groundHeight) : null;
  const walk = seat.go.walkFromGate;

  const go = [
    row(guides, "おすすめの入口", seat.go.gateRecommended),
    row(guides, `${guides.gates[gate]}から`, walk, walk.values[gate] ?? "—"),
    row(guides, "GPスクエアから", seat.go.walkFromGPSquare),
    ...slopeRows(guides, seat, route, stats),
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
    stats,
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

// ── ルートの上に出す施設のピン（facilities.json と routes.json のゲート・入口） ──
// 種類の並び（表示の切り替えボタンの順）
export const FACILITY_TYPES = ["toilet", "vending", "shop", "nursing", "gate"];

/**
 * 3Dの上に置くピンの一覧。位置はすべて推定なので、どのピンにも「位置：推定」を付ける
 * @param facilities facilities.json（無ければ施設は無し。ゲートと入口だけ）
 * @param guides     seats_V_B_C_final.json（出典の名前・URL を引く）
 * @param route      buildRoute の結果（ゲートと席の入口のピンを足す）
 * @param seatId     "V" | "B" | "C"（この席の近くの施設だけにする）
 * @param types      出す種類（FACILITY_TYPES の部分集合）
 * @returns [{ id, type, short, typeLabel, name, point, badges, position, sources, note, kind }]
 */
export function facilityPins(facilities, guides, route, seatId, types = FACILITY_TYPES) {
  const on = new Set(types);
  const typeInfo = facilities?.types ?? {};
  const srcOf = (keys = []) => keys.map((k) => facilities?.sources?.[k] ?? guides?.sources?.[k]).filter(Boolean);
  const position = badgesOf("推定");
  const pins = (facilities?.items ?? [])
    .filter((f) => on.has(f.type) && (!seatId || !f.seats || f.seats.includes(seatId)))
    .map((f) => ({
      id: f.id, type: f.type, short: typeInfo[f.type]?.short ?? "", typeLabel: typeInfo[f.type]?.label ?? f.type,
      name: f.name, point: f.point, badges: badgesOf(f.exists?.confidence), position,
      sources: srcOf(f.exists?.sources), note: f.note ?? null, kind: "facility",
    }));
  if (on.has("gate") && route) {
    if (route.gate?.point) {
      pins.push({ id: `gate-${route.gateId}`, type: "gate", short: "G", typeLabel: "ゲート", name: route.gate.name, point: route.gate.point,
        badges: badgesOf("確認済み(公式)"), position, sources: srcOf(["gate"]), note: route.gate.note ?? null, kind: "gate" });
    }
    if (route.via?.point) {
      pins.push({ id: `via-${route.gateId}`, type: "gate", short: "G", typeLabel: "通るゲート", name: route.via.name, point: route.via.point,
        badges: badgesOf("確認済み(公式)"), position, sources: srcOf(["gate"]), note: route.via.note ?? null, kind: "gate" });
    }
    if (route.entrance?.point) {
      pins.push({ id: "entrance", type: "gate", short: "席", typeLabel: "席の入口", name: route.entrance.name, point: route.entrance.point,
        badges: [], position, sources: [], note: route.entrance.note ?? null, kind: "entrance" });
    }
  }
  return pins;
}

// 授乳室が近くに無い席（B・C）の注意書き。授乳室を出しているときに、席の入口のそばに出す。近くにあれば null
export function nursingNotice(facilities, seatId) {
  return facilities?._meta?.nearestNursing?.[seatId] ?? null;
}
