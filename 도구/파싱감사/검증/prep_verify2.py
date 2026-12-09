# -*- coding: utf-8 -*-
"""2차 검증 입력 — prep_verify2.py AB.json TWO.json LEDGERDIFF.json PREFIX SEED K. 갈래별 조각 PREFIX_<갈래>.json(회사당 2개까지)."""
import collections, io, json, os, random, sys

HERE = os.path.dirname(os.path.abspath(__file__))
OM = os.path.join(HERE, "oldmod")
ROOT = r"G:\내 드라이브\Claude\주식\기업추적\기업추적_수집"
AB, TWO, LED, PREFIX, SEED, K = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], int(sys.argv[5]), int(sys.argv[6])
CAP = 2


def cut(v, n=1400):
    s = json.dumps(v, ensure_ascii=False)
    return s if len(s) <= n else s[:n] + " …(잘림)"


def load(p):
    return json.load(io.open(p if os.path.isabs(p) else os.path.join(HERE, p), encoding="utf-8"))


GROUP = {"emp": "people", "owner": "people", "shares": "people", "affil": "people", "exec": "exec",
         "txt": "txt_gov", "charter": "txt_gov", "purpose": "txt_gov", "sanction": "txt_gov", "capex": "capex", "mat": "mat",
         "capa": "prod", "util": "prod", "order": "order", "rnd": "prod", "contract": "order"}
items = {}
for r in load(os.path.join(OM, AB)):
    for fact, d in r["diff"].items():
        items.setdefault(GROUP.get(fact, "prod"), []).append(
            {"src": "extract(3000건 표본)", "co": r["co"], "rep": r["rep"], "dir": os.path.join(ROOT, r["co"], r["rep"]), "fact": fact,
             "old": cut(d["old"]), "new": cut(d["new"])})
for r in load(os.path.join(OM, TWO)):
    for fact, d in r["diff"].items():
        items.setdefault(GROUP.get(fact, "prod"), []).append(
            {"src": "사업의 내용 파서(5000건 표본)", "co": r["co"], "rep": r["rep"], "dir": os.path.join(ROOT, r["co"], r["rep"]), "fact": fact,
             "old": cut(d["old"]), "new": cut(d["new"])})
led = load(LED)
for tag in ("added", "removed"):
    for x in led[tag]:
        g = {"exec": "ledger_exec", "mat": "ledger_mat", "capex": "ledger_capex"}.get(x["fact"], "ledger_misc")
        items.setdefault(g, []).append({"src": "변화 원장(60곳)", "change": "새로 생김" if tag == "added" else "사라짐", **x,
                                        "dir": os.path.join(ROOT, x["co"])})
rnd = random.Random(SEED)
summary = {}
for g, xs in sorted(items.items()):
    pool = xs[:]
    rnd.shuffle(pool)
    per, pick = collections.Counter(), []
    for x in pool:
        if per[x["co"]] < CAP:
            per[x["co"]] += 1
            pick.append(x)
        if len(pick) >= K:
            break
    for n, x in enumerate(pick, 1):
        x["id"] = "%s-%02d" % (g, n)
    by_co = collections.Counter(x["co"] for x in xs)
    io.open(os.path.join(HERE, "%s_%s.json" % (PREFIX, g)), "w", encoding="utf-8").write(json.dumps(
        {"group": g, "total": len(xs), "companies": len(by_co), "top_companies": by_co.most_common(8), "sampled": len(pick), "items": pick},
        ensure_ascii=False, indent=1))
    summary[g] = (len(xs), len(by_co), len(pick))
print(summary)
