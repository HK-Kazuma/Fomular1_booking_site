"""公式の座席表（official/seat_charts.json）と、web/assets/stands.json（このリポジトリが作った席）を突き合わせて表にする。
  python check_official.py [stands.json のパス]

見るところ：
  ・公式にあるのに無いスタンド／公式に無いのにあるスタンド（名前の付け方の違い。D1〜D4・D5 は公式の D）
  ・列数：このリポジトリの最大列数（席のある列）が公式の最大列数を超えていないか（超えていれば、実際には無い奥の列がある）
  ・席数：このリポジトリの席数と、公式の座席表を足した席数
  ・ブロック：エリアが公式のブロック（数・名前）になっているか、ブロックごとの列数が公式の列数以内か
    （seats.py の official_blocks。B1・B2・V1・V2 はモデルに合わせて今までのエリアのまま）

注意：公式の座席表は「略図」で、アウトレットシート・カメラマンエリア・使用不可の列も数えてある（席数・列数は上限の目安）。
公式の座席表は2027年大会の販売用（仮設スタンドを含む）。実際の席数は大会ごとに変わる。
"""
import json
import sys
from pathlib import Path

import seats

HERE = Path(__file__).resolve().parent
OFFICIAL_NAME = {"D1〜D4": "D", "D5": "D"}          # このリポジトリのスタンド → 公式の席種


def seated(section):
    """席のある列の数（輪郭の角で前に席の無い列があるエリアは、その列を数えない）"""
    return sum(1 for n in section["rowSeats"] if n > 0)


def main(path=None):
    charts = json.loads((HERE / "official" / "seat_charts.json").read_text(encoding="utf-8"))
    stands = json.loads(Path(path or HERE.parent / "web" / "assets" / "stands.json").read_text(encoding="utf-8"))
    mine, grouped = {}, {}
    for s in stands:
        g = OFFICIAL_NAME.get(s["id"], s["id"])
        d = grouped.setdefault(g, {"ids": [], "rows": 0, "seats": 0})
        d["ids"].append(s["id"])
        d["rows"] = max(d["rows"], max((seated(x) for x in s["sections"]), default=0))
        d["seats"] += s["capacity"]
        mine[s["id"]] = s

    print("| 席種 | 公式 最大列 | こちら 最大列 | 列の判定 | 公式 席数 | こちら 席数 |")
    print("|---|---:|---:|---|---:|---:|")
    for g in sorted(set(charts) | set(grouped)):
        c, m = charts.get(g), grouped.get(g)
        if c and m:
            over = m["rows"] - c["maxRows"]
            verdict = "OK" if over <= 0 else f"+{over}列 多い"
            print(f"| {'/'.join(m['ids'])} | {c['maxRows']} | {m['rows']} | {verdict} | {c['seats']:,} | {m['seats']:,} |")
        elif c:
            print(f"| {g} | {c['maxRows']} | — | **こちらに無い** | {c['seats']:,} | — |")
        else:
            print(f"| {'/'.join(m['ids'])} | — | {m['rows']} | **公式の席に無い** | — | {m['seats']:,} |")

    print()
    print("| 席種 | 公式 ブロック | こちら ブロック | 無いブロック | 公式の列数を超えるブロック |")
    print("|---|---:|---:|---|---|")
    blocks = seats.official_blocks()
    for g in sorted(blocks):
        m = grouped.get(g)
        if not m:
            continue
        secs = [x for sid in m["ids"] for x in mine[sid]["sections"]]
        have = {x.get("block"): x for x in secs if x.get("block")}
        if not have:
            print(f"| {'/'.join(m['ids'])} | {len(blocks[g])} | — | （公式のブロックに合わせていない） | |")
            continue
        missing = [b for b, _, _ in blocks[g] if b not in have]
        over = [f"{b} {seated(have[b])}>{r}" for b, r, _ in blocks[g] if b in have and seated(have[b]) > r]
        print(f"| {'/'.join(m['ids'])} | {len(blocks[g])} | {len(have)} | {' '.join(missing) or '—'} | {' '.join(over) or '—'} |")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
