# -*- coding: utf-8 -*-
"""파서를 고친 뒤 같은 표본 · 같은 기준으로 다시 잰다 — '고친 기준'(판정이 틀렸다고 본 API · 추출 값은 원문 값으로, 정의 차이 · 모호는 뺌)에
옛 파서(before 폴더)와 새 파서(지금 audit_api_result.json · audit_b_parser.json)를 함께 댄다.
remeasure.py [before 폴더] → 사실마다 옛/새, 고쳐진 · 깨진 사례, 판정을 안 거친 새 줄(remeasure.json — 원문으로 따로 가린다)."""
import collections, io, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from compare_api import nk  # noqa
from compare_b import sim, f, close, match_rows, wilson  # noqa

BEFORE = os.path.join(HERE, sys.argv[1] if len(sys.argv) > 1 else "before_v4")


def load(p):
    return json.load(io.open(p, encoding="utf-8"))


V = {v["adj_id"]: v for v in load(os.path.join(HERE, "audit_adj_verdicts.json"))}
ADJ = load(os.path.join(HERE, "audit_adj.json"))
A_ADJ = {(a["fact"], a["co"], a["stamp"]): a for a in ADJ if a["src"] == "A"}
B_ADJ = collections.defaultdict(list)
for a in ADJ:
    if a["src"] == "B":
        B_ADJ[(a["case_id"], a["fact"])].append(a)


def vd(a):
    return ((V.get(a["adj_id"]) or {}).get("verdict") or "").lower() if a else ""


def js(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True)


OUT = {"facts": {}, "fixed": [], "broken": [], "unverified": [], "excluded": collections.Counter()}


# ── A: DART API ──────────────────────────────────────────────────────────────────────────────────────
def a_part():
    old = {(x["co"], x["stamp"]): x for x in load(os.path.join(BEFORE, "audit_api_result.json"))}
    new = {(x["co"], x["stamp"]): x for x in load(os.path.join(HERE, "audit_api_result.json"))}
    tol = {"emp": 0.0, "owner_self": 0.011, "owner_total": 0.011, "shares": 0.0}

    def get(x, fact):
        p = x["parser"]
        if fact in ("owner_self", "owner_total"):
            return (p.get("owner") or {}).get(fact.split("_")[1])
        return p.get(fact)

    def tget(x, fact):
        t = x["truth"]
        if fact in ("owner_self", "owner_total"):
            return (t.get("owner") or {}).get(fact.split("_")[1])
        return t.get(fact)

    for fact in ("emp", "owner_self", "owner_total", "shares"):
        st = {"n": 0, "old_ok": 0, "new_ok": 0}
        for key, xo in old.items():
            xn = new.get(key)
            if not xn:
                continue
            a = A_ADJ.get((fact, key[0], key[1]))
            t = tget(xo, fact)
            v = vd(a)
            if a and v == "parser":
                t = get(xo, fact)                      # 판정: 파서가 맞고 API 가 틀림 → 원문 값 = 옛 파서 값
            elif a and v in ("definition", "ambiguous", "both_wrong", ""):
                OUT["excluded"]["A:" + fact] += 1
                continue
            if t is None:
                continue
            po, pn = get(xo, fact), get(xn, fact)
            ok_o = po is not None and abs(po - t) <= tol[fact]
            ok_n = pn is not None and abs(pn - t) <= tol[fact]
            st["n"] += 1
            st["old_ok"] += ok_o
            st["new_ok"] += ok_n
            if ok_o != ok_n:
                (OUT["fixed"] if ok_n else OUT["broken"]).append({"src": "A", "fact": fact, "co": key[0], "stamp": key[1], "truth": t, "old": po, "new": pn})
        st["old_ci"], st["new_ci"] = wilson(st["old_ok"], st["n"]), wilson(st["new_ok"], st["n"])
        OUT["facts"]["A:" + fact] = st
    for fact, fld in (("exec_reg", "reg"), ("exec_ceo", "ceo")):
        st = {"old": [0, 0, 0], "new": [0, 0, 0]}     # tp fp fn
        for key, xo in old.items():
            xn = new.get(key)
            if not xn:
                continue
            te = xo["truth"].get("exec") or {}
            T = {nk(v) for v in te.get(fld) or []}
            a = A_ADJ.get((fact, key[0], key[1]))
            if a:
                v = V.get(a["adj_id"]) or {}
                po, oo = (a["parser"] or {}).get("parser_only") or [], (a["other"] or {}).get("api_only") or []
                pr, os_ = v.get("parser_only_real") or [], v.get("other_only_status") or []
                for i, nm in enumerate(po):
                    if i < len(pr) and pr[i]:
                        T.add(nk(nm))
                for i, nm in enumerate(oo):
                    if (os_[i] if i < len(os_) else "missed_by_parser") != "missed_by_parser":
                        T.discard(nk(nm))
            Po = {nk(v) for v in ((xo["parser"].get("exec") or {}).get(fld) or [])}
            Pn = {nk(v) for v in ((xn["parser"].get("exec") or {}).get(fld) or [])}
            if not T and not Po and not Pn:
                continue
            for tag, P in (("old", Po), ("new", Pn)):
                st[tag][0] += len(P & T)
                st[tag][1] += len(P - T)
                st[tag][2] += len(T - P)
            if Po != Pn:
                gained, lost = sorted((Pn - Po) & T), sorted((Po - Pn) & T)
                extra = sorted(Pn - Po - T)
                if gained:
                    OUT["fixed"].append({"src": "A", "fact": fact, "co": key[0], "stamp": key[1], "gained": gained})
                if lost:
                    OUT["broken"].append({"src": "A", "fact": fact, "co": key[0], "stamp": key[1], "lost": lost})
                if extra:
                    OUT["unverified"].append({"src": "A", "fact": fact, "co": key[0], "stamp": key[1], "new_rows": extra, "truth": sorted(T)})
        for tag in ("old", "new"):
            tp, fp, fn = st[tag]
            st[tag + "_precision"] = round(100 * tp / (tp + fp), 1) if tp + fp else None
            st[tag + "_recall"] = round(100 * tp / (tp + fn), 1) if tp + fn else None
            st[tag + "_recall_ci"] = wilson(tp, tp + fn)
        OUT["facts"]["A:" + fact] = st


# ── B: 블라인드 추출 ──────────────────────────────────────────────────────────────────────────────────
def same_c(a, b):
    da, db = (a.get("date") or ""), (b.get("date") or "")
    if not da or not db or da[:7] != db[:7]:
        return False
    return sim(a.get("party"), b.get("party")) >= 0.6 or sim(a.get("item"), b.get("item")) >= 0.8 or close(a.get("amount"), b.get("amount"), 0.02)


ROWS = {   # 사실 → (원문 줄 뽑기, 파서 줄 뽑기, 같은 줄)
    "prod:capa": (lambda tv: [x for x in (tv.get("capa") or []) if f(x.get("value")) is not None], lambda p: p.get("capa") or [],
                  lambda a, b: close(a.get("value"), b.get("value"), 0.005) or sim(a.get("label"), b.get("label")) >= 0.9),
    "prod:util": (lambda tv: [x for x in (tv.get("util") or []) if f(x.get("pct")) is not None], lambda p: p.get("util") or [],
                  lambda a, b: close(a.get("pct"), b.get("pct"), 0, 0.51) or sim(a.get("label"), b.get("label")) >= 0.9),
    "capex:items": (lambda tv: [x for x in (tv.get("items") or []) if x.get("name")], lambda p: p.get("items") or [],
                    lambda a, b: close(a.get("total_won"), b.get("total_won"), 0.01) or sim(a.get("name"), b.get("name")) >= 0.8),
    "order:deals": (lambda tv: list(tv.get("deals") or []), lambda p: p.get("deals") or [],
                    lambda a, b: close(a.get("amount_won"), b.get("amount_won"), 0.01) or (sim(a.get("name"), b.get("name")) >= 0.8 and (a.get("date") or "")[:7] == (b.get("date") or "")[:7])),
    "mat:facts_items": (lambda tv: list(tv.get("items") or []), lambda p: p.get("facts") or [], lambda a, b: sim(a.get("item"), b.get("item")) >= 0.8),
    "mat:vc_items": (lambda tv: list(tv.get("items") or []), lambda p: p.get("vc") or [], lambda a, b: sim(a.get("item"), b.get("item")) >= 0.8),
    "contract:contracts": (lambda tv: list(tv.get("contracts") or []), lambda p: p.get("contracts") or [], same_c),
    "vc:customers": (lambda tv: [x for x in (tv.get("customers") or []) if x.get("name")], lambda p: p.get("customers") or [],
                     lambda a, b: sim(a.get("name"), b.get("name")) >= 0.8),
    "products:products": (lambda tv: list(tv.get("products") or []), lambda p: p.get("products") or [],
                          lambda a, b: close(a.get("amount"), b.get("amount"), 0.005) or (sim(a.get("item"), b.get("item")) >= 0.9 and close(a.get("pct"), b.get("pct"), 0, 0.51))),
}
SCALARS = {   # 사실 → (파서 값, 원문 값, 맞음)
    "rnd:rnd_won": (lambda p: p.get("rnd_won"), lambda tv: tv.get("rnd_won"), lambda a, b: close(a, b, 0.005)),
    "rnd:ratio_pct": (lambda p: p.get("ratio_pct"), lambda tv: tv.get("ratio_pct"), lambda a, b: close(a, b, 0, 0.051)),
    "gov:affil_total": (lambda p: p.get("affil_total"), lambda tv: tv.get("affil_total"), lambda a, b: close(a, b, 0, 0.1)),
    "gov:purpose_n": (lambda p: p.get("purpose_n"), lambda tv: tv.get("purpose_n"), lambda a, b: close(a, b, 0, 0.1)),
    "gov:sanction_n": (lambda p: 0 if p.get("sanction_n") is None else p.get("sanction_n"), lambda tv: tv.get("sanction_n"), lambda a, b: close(a, b, 0, 0.1)),
    "gov:charter_last": (lambda p: p.get("charter_last"), lambda tv: tv.get("charter_last"),
                         lambda a, b: bool(a and b) and "".join(c for c in str(a) if c.isdigit())[:8] == "".join(c for c in str(b) if c.isdigit())[:8]),
    "order:backlog_won": (lambda p: p.get("backlog_won"), lambda tv: tv.get("backlog_won"), lambda a, b: close(a, b, 0.005)),
    "vc:export_pct": (lambda p: p.get("export_pct"), lambda tv: tv.get("export_pct"), lambda a, b: close(a, b, 0, 0.51)),
}
NEEDS_FOUND = {"rnd:rnd_won", "rnd:ratio_pct", "order:backlog_won", "vc:export_pct"}


def b_part():
    PO = load(os.path.join(BEFORE, "audit_b_parser.json"))
    PN = load(os.path.join(HERE, "audit_b_parser.json"))
    TR = {x["case_id"]: x for x in load(os.path.join(HERE, "audit_b_truth.json"))}
    for fact, (trows, prows, same) in ROWS.items():
        g = fact.split(":")[0]
        st = {"old": [0, 0, 0], "new": [0, 0, 0]}
        for cid, po in PO.items():
            if cid.split("-")[0] != g or cid not in PN or cid not in TR:
                continue
            tr = TR[cid]
            T = trows(tr.get("values") or {}) if tr.get("found") else []
            T = list(T)
            for a in B_ADJ.get((cid, fact), []):
                v = V.get(a["adj_id"]) or {}
                pr, os_ = v.get("parser_only_real") or [], v.get("other_only_status") or []
                for i, row in enumerate(a.get("other_only") or []):
                    if (os_[i] if i < len(os_) else "missed_by_parser") != "missed_by_parser":
                        T = [x for x in T if js(x) != js(row)]
                for i, row in enumerate(a.get("parser_only") or []):
                    if i < len(pr) and pr[i]:
                        T.append(row)
            old_rows, new_rows = prows(po), prows(PN[cid])
            res = {}
            for tag, P in (("old", old_rows), ("new", new_rows)):
                pairs, lp, lt = match_rows(P, T, same)
                st[tag][0] += len(pairs)
                st[tag][1] += len(lp)
                st[tag][2] += len(lt)
                res[tag] = (pairs, lp, lt)
            if res["new"][0].__len__() > res["old"][0].__len__():
                OUT["fixed"].append({"src": "B", "fact": fact, "case": cid, "tp_old": len(res["old"][0]), "tp_new": len(res["new"][0]), "truth": len(T)})
            elif len(res["new"][0]) < len(res["old"][0]):
                OUT["broken"].append({"src": "B", "fact": fact, "case": cid, "tp_old": len(res["old"][0]), "tp_new": len(res["new"][0]), "truth": len(T)})
            olds = {js(x) for x in old_rows}
            fresh_fp = [new_rows[i] for i in res["new"][1] if js(new_rows[i]) not in olds]
            if fresh_fp:
                OUT["unverified"].append({"src": "B", "fact": fact, "case": cid, "new_rows": fresh_fp, "truth_n": len(T)})
        for tag in ("old", "new"):
            tp, fp, fn = st[tag]
            st[tag + "_precision"] = round(100 * tp / (tp + fp), 1) if tp + fp else None
            st[tag + "_recall"] = round(100 * tp / (tp + fn), 1) if tp + fn else None
            st[tag + "_recall_ci"] = wilson(tp, tp + fn)
        OUT["facts"]["B:" + fact] = st
    for fact, (pget, tget, ok) in SCALARS.items():
        g = fact.split(":")[0]
        st = {"n_old": 0, "n_new": 0, "old_ok": 0, "new_ok": 0}
        for cid, po in PO.items():
            if cid.split("-")[0] != g or cid not in PN or cid not in TR:
                continue
            tr = TR[cid]
            t = tget(tr.get("values") or {}) if (tr.get("found") or fact not in NEEDS_FOUND) else None
            ads = B_ADJ.get((cid, fact), [])
            v = vd(ads[0]) if ads else ""
            if ads and v == "parser":
                t = pget(po)
            elif ads and v in ("definition", "ambiguous", "both_wrong", ""):
                OUT["excluded"]["B:" + fact] += 1
                continue
            for tag, p in (("old", pget(po)), ("new", pget(PN[cid]))):
                if t is None and p is None:
                    continue
                st["n_" + tag] += 1
                st[tag + "_ok"] += bool(t is not None and p is not None and ok(p, t))
            o_ok = t is not None and pget(po) is not None and ok(pget(po), t)
            n_ok = t is not None and pget(PN[cid]) is not None and ok(pget(PN[cid]), t)
            if o_ok != n_ok:
                (OUT["fixed"] if n_ok else OUT["broken"]).append({"src": "B", "fact": fact, "case": cid, "truth": t, "old": pget(po), "new": pget(PN[cid])})
            elif not n_ok and pget(PN[cid]) != pget(po) and pget(PN[cid]) is not None:
                OUT["unverified"].append({"src": "B", "fact": fact, "case": cid, "truth": t, "old": pget(po), "new": pget(PN[cid])})
        st["old_ci"], st["new_ci"] = wilson(st["old_ok"], st["n_old"]), wilson(st["new_ok"], st["n_new"])
        OUT["facts"]["B:" + fact] = st


def main():
    a_part()
    b_part()
    OUT["excluded"] = dict(OUT["excluded"])
    io.open(os.path.join(HERE, "remeasure.json"), "w", encoding="utf-8").write(json.dumps(OUT, ensure_ascii=False, indent=1, default=str))
    for k, st in OUT["facts"].items():
        if "old" in st:
            print("%-22s 정밀도 %5s → %5s · 재현율 %5s → %5s %s  (tp/fp/fn %s → %s)" % (k, st["old_precision"], st["new_precision"], st["old_recall"], st["new_recall"],
                                                                                 st["new_recall_ci"], st["old"], st["new"]))
        elif "n" in st:
            print("%-22s 정확 %d/%d → %d/%d  %s → %s" % (k, st["old_ok"], st["n"], st["new_ok"], st["n"], st["old_ci"], st["new_ci"]))
        else:
            print("%-22s 정확 %d/%d → %d/%d" % (k, st["old_ok"], st["n_old"], st["new_ok"], st["n_new"]))
    print("고쳐짐 %d · 깨짐 %d · 판정 안 된 새 줄 %d · 뺀 것 %s" % (len(OUT["fixed"]), len(OUT["broken"]), len(OUT["unverified"]), OUT["excluded"]))
    for x in OUT["broken"]:
        print("  깨짐", json.dumps(x, ensure_ascii=False)[:300])


if __name__ == "__main__":
    main()
