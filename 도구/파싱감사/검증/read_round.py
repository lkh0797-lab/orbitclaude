# -*- coding: utf-8 -*-
import collections, io, json, sys
J = sys.argv[1]
out = []
for ln in io.open(J, encoding="utf-8"):
    d = json.loads(ln)
    if d.get("type") != "result":
        continue
    v = d.get("result")
    if isinstance(v, str):
        try:
            v = json.loads(v)
        except Exception:
            v = None
    out.append(v or {})
tot = collections.Counter()
for r in out:
    if "items" in r:
        items = r["items"]
        sl = items[0]["id"].rsplit("-", 1)[0] if items else "?"
        c = collections.Counter(i["verdict"] for i in items)
        tot.update(c)
        print("%-13s %s" % (sl, dict(c)))
    elif "findings" in r:
        print("REVIEW findings", len(r["findings"]), "regressions", sum(1 for f in r["findings"] if f.get("regression_vs_v4")))
print("TOTAL", dict(tot))
io.open(sys.argv[2], "w", encoding="utf-8").write(json.dumps(out, ensure_ascii=False, indent=1))
