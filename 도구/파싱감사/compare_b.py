# -*- coding: utf-8 -*-
"""파싱 감사 B 비교 — 에이전트 블라인드 원문 추출(audit_b_truth.json) vs 파서 출력(audit_b_parser.json).
갈래마다 보고서 단위 찾음 일치 · 줄 단위 정밀도(파서 줄 중 원문과 맞는 몫) · 재현율(원문 줄 중 파서가 잡은 몫) · 값 정확도.
어긋난 사례는 audit_b_disagree.json 으로(판정 에이전트용)."""
import difflib, io, json, math, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
CORP = re.compile(r"㈜|\(주\)|주식회사|\(유\)|유한회사|\b(?:co|ltd|inc|corp|corporation|company|limited|llc|gmbh|plc|sa|ag|bv|nv)\b\.?", re.I)


def key(s):
    t = CORP.sub("", str(s or "")).lower()
    return re.sub(r"[\W_]+", "", t)


def sim(a, b):
    a, b = key(a), key(b)
    if not a or not b:
        return 0.0
    if a in b or b in a:
        return 1.0 if min(len(a), len(b)) >= 2 else 0.0
    return difflib.SequenceMatcher(None, a, b).ratio()


def f(x):
    if x is None:
        return None
    if isinstance(x, (int, float)):
        return float(x)
    s = re.sub(r"[^\d.\-]", "", str(x).replace(",", ""))
    try:
        return float(s) if s not in ("", "-", ".") else None
    except ValueError:
        return None


def close(a, b, rel=0.005, absol=0.0):
    a, b = f(a), f(b)
    if a is None or b is None:
        return False
    return abs(a - b) <= max(abs(b) * rel, absol)


def match_rows(P, T, same):
    """탐욕 짝짓기 — same(p, t) 가 참인 짝. → (짝 [(i, j)], 남은 P, 남은 T)."""
    used_p, pairs = set(), []
    for j, t in enumerate(T):
        for i, p in enumerate(P):
            if i not in used_p and same(p, t):
                used_p.add(i)
                pairs.append((i, j))
                break
    left_p = [i for i in range(len(P)) if i not in used_p]
    left_t = [j for j in range(len(T)) if j not in {b for _, b in pairs}]
    return pairs, left_p, left_t


def wilson(k, n):
    if not n:
        return [None, None]
    z = 1.96
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(100 * (c - h), 1), round(100 * (c + h), 1)]


class Tally:
    def __init__(self):
        self.d = {}

    def add(self, k, field, v=1):
        self.d.setdefault(k, {}).setdefault(field, 0)
        self.d[k][field] += v


def rows_cmp(T, gname, sub, prows, trows, same, dis, cid, extra=None):
    pairs, lp, lt = match_rows(prows, trows, same)
    T.add(gname + ":" + sub, "parser_rows", len(prows))
    T.add(gname + ":" + sub, "truth_rows", len(trows))
    T.add(gname + ":" + sub, "matched", len(pairs))
    if lp or lt:
        dis.append({"case_id": cid, "group": gname, "what": sub, "parser_only": [prows[i] for i in lp], "truth_only": [trows[j] for j in lt],
                    "matched": len(pairs), **(extra or {})})
    return pairs


def num_cmp(T, gname, field, p, t, dis, cid, rel=0.005, absol=0.0, near_rel=0.05):
    k = gname + ":" + field
    if p is None and t is None:
        T.add(k, "both_none")
        return
    if t is None:
        T.add(k, "parser_only")
        dis.append({"case_id": cid, "group": gname, "what": field, "parser": p, "truth": None})
        return
    T.add(k, "n")
    if p is None:
        T.add(k, "miss")
        dis.append({"case_id": cid, "group": gname, "what": field, "parser": None, "truth": t})
        return
    if close(p, t, rel, absol):
        T.add(k, "ok")
    elif close(p, t, near_rel, absol * 10):
        T.add(k, "near")
        dis.append({"case_id": cid, "group": gname, "what": field, "parser": p, "truth": t})
    else:
        T.add(k, "wrong")
        dis.append({"case_id": cid, "group": gname, "what": field, "parser": p, "truth": t})


def main():
    P = json.load(io.open(os.path.join(HERE, "audit_b_parser.json"), encoding="utf-8"))
    TR = {x["case_id"]: x for x in json.load(io.open(os.path.join(HERE, "audit_b_truth.json"), encoding="utf-8"))}
    T, dis = Tally(), []
    for cid, p in P.items():
        g = cid.split("-")[0]
        tr = TR.get(cid)
        if not tr:
            T.add(g, "no_truth")
            continue
        tv = tr.get("values") or {}
        found = bool(tr.get("found"))
        T.add(g, "cases")
        if p.get("_err"):
            T.add(g, "parser_error")
        if g == "rnd":
            num_cmp(T, g, "rnd_won", p.get("rnd_won"), tv.get("rnd_won") if found else None, dis, cid)
            num_cmp(T, g, "ratio_pct", p.get("ratio_pct"), tv.get("ratio_pct") if found else None, dis, cid, rel=0, absol=0.051, near_rel=0)
        elif g == "prod":
            tc = [x for x in (tv.get("capa") or []) if f(x.get("value")) is not None] if found else []
            tu = [x for x in (tv.get("util") or []) if f(x.get("pct")) is not None] if found else []
            pr = p.get("capa") or []
            pairs = rows_cmp(T, g, "capa", pr, tc, lambda a, b: close(a.get("value"), b.get("value"), 0.005) or sim(a.get("label"), b.get("label")) >= 0.9, dis, cid)
            for i, j in pairs:
                T.add(g + ":capa_value", "n")
                T.add(g + ":capa_value", "ok" if close(pr[i].get("value"), tc[j].get("value"), 0.005) else "wrong")
            pu = p.get("util") or []
            pairs = rows_cmp(T, g, "util", pu, tu, lambda a, b: close(a.get("pct"), b.get("pct"), 0, 0.51) or sim(a.get("label"), b.get("label")) >= 0.9, dis, cid)
            for i, j in pairs:
                T.add(g + ":util_value", "n")
                T.add(g + ":util_value", "ok" if close(pu[i].get("pct"), tu[j].get("pct"), 0, 0.51) else "wrong")
        elif g == "capex":
            ti = [x for x in (tv.get("items") or []) if f(x.get("total_won"))] if found else []
            ti = [x for x in (tv.get("items") or []) if x.get("name")] if found else []
            pi = p.get("items") or []
            pairs = rows_cmp(T, g, "items", pi, ti, lambda a, b: close(a.get("total_won"), b.get("total_won"), 0.01) or sim(a.get("name"), b.get("name")) >= 0.8, dis, cid)
            for i, j in pairs:
                if f(ti[j].get("total_won")):
                    T.add(g + ":items_value", "n")
                    T.add(g + ":items_value", "ok" if close(pi[i].get("total_won"), ti[j].get("total_won"), 0.01) else "wrong")
        elif g == "gov":
            for fld, rel, absol in (("affil_total", 0, 0.1), ("purpose_n", 0, 0.1), ("sanction_n", 0, 0.1)):
                pv = p.get(fld)
                if fld == "sanction_n" and pv is None:
                    pv = 0
                num_cmp(T, g, fld, pv, tv.get(fld), dis, cid, rel=rel, absol=absol, near_rel=0)
            pc, tc = p.get("charter_last"), tv.get("charter_last")
            k = g + ":charter_last"
            if pc or tc:
                T.add(k, "n")
                if pc and tc and re.sub(r"\D", "", pc)[:8] == re.sub(r"\D", "", tc)[:8]:
                    T.add(k, "ok")
                else:
                    T.add(k, "miss" if not pc else "wrong")
                    dis.append({"case_id": cid, "group": g, "what": "charter_last", "parser": pc, "truth": tc})
        elif g == "order":
            num_cmp(T, g, "backlog_won", p.get("backlog_won"), tv.get("backlog_won") if found else None, dis, cid)
            td = [x for x in (tv.get("deals") or [])] if found else []
            rows_cmp(T, g, "deals", p.get("deals") or [], td,
                     lambda a, b: close(a.get("amount_won"), b.get("amount_won"), 0.01) or (sim(a.get("name"), b.get("name")) >= 0.8 and (a.get("date") or "")[:7] == (b.get("date") or "")[:7]),
                     dis, cid)
        elif g == "mat":
            ti = [x for x in (tv.get("items") or [])] if found else []
            for which in ("facts", "vc"):
                prow = p.get(which) or []
                pairs = rows_cmp(T, g, which + "_items", prow, ti, lambda a, b: sim(a.get("item"), b.get("item")) >= 0.8, dis, cid)
                for i, j in pairs:
                    a, b = prow[i], ti[j]
                    if f(b.get("pct")) is not None:
                        T.add(g + ":" + which + "_pct", "n")
                        T.add(g + ":" + which + "_pct", "ok" if close(a.get("pct"), b.get("pct"), 0, 0.51) else "wrong")
                    ts = [s for s in (b.get("suppliers") or []) if s]
                    ps = [s for s in (a.get("suppliers") or []) if s]
                    if ts:
                        hit = sum(1 for s in ts if any(sim(s, q) >= 0.8 for q in ps))
                        T.add(g + ":" + which + "_sup", "truth", len(ts))
                        T.add(g + ":" + which + "_sup", "found", hit)
                        T.add(g + ":" + which + "_sup", "parser", len(ps))
                        T.add(g + ":" + which + "_sup", "parser_ok", sum(1 for q in ps if any(sim(s, q) >= 0.8 for s in ts)))
        elif g == "contract":
            tcn = [x for x in (tv.get("contracts") or [])] if found else []

            def same_c(a, b):
                da, db = (a.get("date") or ""), (b.get("date") or "")
                if not da or not db or da[:7] != db[:7]:
                    return False
                return sim(a.get("party"), b.get("party")) >= 0.6 or sim(a.get("item"), b.get("item")) >= 0.8 or close(a.get("amount"), b.get("amount"), 0.02)
            pairs = rows_cmp(T, g, "contracts", p.get("contracts") or [], tcn, same_c, dis, cid)
            prow = p.get("contracts") or []
            for i, j in pairs:
                a, b = prow[i], tcn[j]
                if f(b.get("amount")):
                    T.add(g + ":amount", "n")
                    ok = (a.get("currency") or "").upper()[:3] == (b.get("currency") or "").upper()[:3] and close(a.get("amount"), b.get("amount"), 0.01)
                    T.add(g + ":amount", "ok" if ok else "wrong")
                    if not ok:
                        dis.append({"case_id": cid, "group": g, "what": "amount", "parser": a, "truth": b})
        elif g == "vc":
            tcu = [x for x in (tv.get("customers") or []) if x.get("name")] if found else []
            pairs = rows_cmp(T, g, "customers", p.get("customers") or [], tcu, lambda a, b: sim(a.get("name"), b.get("name")) >= 0.8, dis, cid)
            num_cmp(T, g, "export_pct", p.get("export_pct"), tv.get("export_pct") if found else None, dis, cid, rel=0, absol=0.51, near_rel=0)
        elif g == "products":
            tp = [x for x in (tv.get("products") or [])] if found else []
            prow = p.get("products") or []
            rows_cmp(T, g, "products", prow, tp, lambda a, b: close(a.get("amount"), b.get("amount"), 0.005) or (sim(a.get("item"), b.get("item")) >= 0.9 and
                                                                                                                  close(a.get("pct"), b.get("pct"), 0, 0.51)), dis, cid)
    io.open(os.path.join(HERE, "audit_b_disagree.json"), "w", encoding="utf-8").write(json.dumps(dis, ensure_ascii=False, indent=1))
    io.open(os.path.join(HERE, "audit_b_tally.json"), "w", encoding="utf-8").write(json.dumps(T.d, ensure_ascii=False, indent=1))
    for k in sorted(T.d):
        d = T.d[k]
        line = " ".join("%s=%s" % (a, b) for a, b in sorted(d.items()))
        if "matched" in d:
            pr = 100 * d["matched"] / d["parser_rows"] if d.get("parser_rows") else None
            rc = 100 * d["matched"] / d["truth_rows"] if d.get("truth_rows") else None
            line += "  | 정밀도 %s · 재현율 %s" % (None if pr is None else round(pr, 1), None if rc is None else round(rc, 1))
        if "ok" in d and "n" in d:
            line += "  | 정확 %s%% %s" % (round(100 * d["ok"] / d["n"], 1), wilson(d["ok"], d["n"]))
        print("%-26s %s" % (k, line))
    print("disagreements", len(dis))


if __name__ == "__main__":
    main()
