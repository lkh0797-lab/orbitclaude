# -*- coding: utf-8 -*-
"""ledger_old.json vs ledger_new.json — 회사 · 시점마다 새로 생긴 / 사라진 변화 항목과 사실 갈래별 수."""
import collections, io, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
O = json.load(io.open(os.path.join(HERE, "ledger_old.json"), encoding="utf-8"))
N = json.load(io.open(os.path.join(HERE, "ledger_new.json"), encoding="utf-8"))


def key(it):
    return (it["stamp"], it["fact"], it["grade"], it["title"], it["detail"][:100])


add, rem = collections.Counter(), collections.Counter()
have_add = collections.Counter()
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
print("회사", len(N), "· 옛 변화", sum(len(O[c]["changes"]) for c in N if c in O), "· 새 변화", sum(len(N[c]["changes"]) for c in N))
print("새로 읽힌 사실(보고서 수):", dict(have_add))
print("새로 생긴 변화:", sorted(add.items(), key=lambda x: -x[1]))
print("사라진 변화:", sorted(rem.items(), key=lambda x: -x[1]))
want = sys.argv[1] if len(sys.argv) > 1 else ""
for tag, rows in (("+", rows_add), ("-", rows_rem)):
    for r in sorted(rows):
        if not want or want in r[2]:
            print(tag, r[0], r[1], r[2], r[3], "|", r[4][:70], "|", r[5][:110])
