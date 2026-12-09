# -*- coding: utf-8 -*-
"""변화 원장 옛/새 비교 — ledger_diff.py [옛.json 새.json] [사실 거르개] [--json 출력.json].
회사 · 시점마다 새로 생긴 / 사라진 변화 항목과 사실 갈래별 수. 기본 = 같은 폴더의 ledger_old.json · ledger_new.json."""
import collections, io, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
args = [a for a in sys.argv[1:]]
out_json = None
if "--json" in args:
    k = args.index("--json")
    out_json = args[k + 1]
    del args[k:k + 2]
files = [a for a in args if a.endswith(".json")]
rest = [a for a in args if not a.endswith(".json")]
po, pn = (files + [None, None])[:2]
O = json.load(io.open(po or os.path.join(HERE, "ledger_old.json"), encoding="utf-8"))
N = json.load(io.open(pn or os.path.join(HERE, "ledger_new.json"), encoding="utf-8"))
want = rest[0] if rest else ""


def key(it):
    return (it["stamp"], it["fact"], it["grade"], it["title"], it["detail"][:100])


add, rem = collections.Counter(), collections.Counter()
have_add, have_lost = collections.Counter(), collections.Counter()
rows_add, rows_rem = [], []
for co in N:
    if co not in O:
        continue
    a = collections.Counter(key(x) for x in O[co]["changes"])
    b = collections.Counter(key(x) for x in N[co]["changes"])
    for k in b - a:
        add[(k[1], k[2])] += 1
        rows_add.append((co,) + k)
    for k in a - b:
        rem[(k[1], k[2])] += 1
        rows_rem.append((co,) + k)
    for st, fs in N[co]["has"].items():
        for f in set(fs) - set(O[co]["has"].get(st, [])):
            have_add[f] += 1
        for f in set(O[co]["has"].get(st, [])) - set(fs):
            have_lost[f] += 1
print("회사", len(N), "· 옛 변화", sum(len(O[c]["changes"]) for c in N if c in O), "· 새 변화", sum(len(N[c]["changes"]) for c in N))
print("새로 읽힌 사실(보고서 수):", dict(have_add))
print("못 읽게 된 사실(보고서 수):", dict(have_lost))
print("새로 생긴 변화:", sorted(add.items(), key=lambda x: -x[1]))
print("사라진 변화:", sorted(rem.items(), key=lambda x: -x[1]))
for tag, rows in (("+", rows_add), ("-", rows_rem)):
    for r in sorted(rows):
        if not want or want in r[2]:
            print(tag, r[0], r[1], r[2], r[3], "|", r[4][:70], "|", r[5][:110])
if out_json:
    io.open(out_json, "w", encoding="utf-8").write(json.dumps(
        {"added": [dict(zip(("co", "stamp", "fact", "grade", "title", "detail"), r)) for r in sorted(rows_add)],
         "removed": [dict(zip(("co", "stamp", "fact", "grade", "title", "detail"), r)) for r in sorted(rows_rem)]}, ensure_ascii=False, indent=1))
