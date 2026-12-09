# -*- coding: utf-8 -*-
"""파싱 감사 최종 집계 — 감사 A(API) · B(블라인드 추출) 비교 + 원문 판정을 합쳐 사실마다 파서 정밀도 · 재현율 · 값 정확도.
판정이 '파서가 맞다' 고 한 어긋남은 파서 맞음으로, '정의 차이' 는 따로 센다. 기준(API · 추출 에이전트)이 틀린 몫도 센다."""
import collections, io, json, math, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from compare_api import nk  # noqa


def wilson(k, n):
    if not n:
        return [None, None]
    z = 1.96
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(100 * (c - h), 1), round(100 * (c + h), 1)]


def load(p):
    return json.load(io.open(os.path.join(HERE, p), encoding="utf-8"))


def main():
    V = {v["adj_id"]: v for v in load("audit_adj_verdicts.json")}
    ADJ = {a["adj_id"]: a for a in load("audit_adj.json")}
    out, causes, ref_err = {}, collections.defaultdict(collections.Counter), collections.Counter()

    # ── A: 스칼라 사실(직원 · 지분 · 주식) ─────────────────────────────────────────
    CA = load("audit_api_compare.json")["stat"]
    a_by_fact = collections.defaultdict(list)
    for a in ADJ.values():
        if a["src"] == "A":
            a_by_fact[a["fact"]].append(a)
    for fact in ("emp", "owner_self", "owner_total", "shares"):
        s = CA[fact]
        ok, wrong, defn, amb, ref = s["ok"], 0, 0, 0, 0
        for a in a_by_fact[fact]:
            v = V.get(a["adj_id"], {})
            vd = (v.get("verdict") or "").lower()
            if vd == "parser":
                ok += 1
                ref += 1
            elif vd == "definition":
                defn += 1
            elif vd == "ambiguous" or not vd:
                amb += 1
            else:
                wrong += 1
                if v.get("cause"):
                    causes[fact][v["cause"][:90]] += 1
        n = s["n"]
        out[fact] = {"kind": "scalar", "src": "DART API", "n": n, "parser_ok": ok, "parser_wrong": wrong, "definition": defn, "ambiguous": amb,
                     "acc": round(100 * ok / n, 1) if n else None, "ci": wilson(ok, n), "ref_wrong": ref}
        ref_err["API"] += ref
    # A: 등기임원 · 대표이사 — 이름 단위
    R = {("%s %s" % (x["co"], x["stamp"])): x for x in load("audit_api_result.json")}
    for fact, fld in (("exec_reg", "reg"), ("exec_ceo", "ceo")):
        tp = fp = fn = ref = 0
        adj = {(a["co"], a["stamp"]): a for a in a_by_fact[fact]}
        for tag, x in R.items():
            te, pe = (x["truth"].get("exec") or {}), (x["parser"].get("exec") or {})
            T = {nk(v) for v in te.get(fld) or []}
            P = {nk(v) for v in pe.get(fld) or []}
            if not T and not P:
                continue
            a = adj.get((x["co"], x["stamp"]))
            if not a:
                tp += len(P & T)
                fp += len(P - T)
                fn += len(T - P)
                continue
            v = V.get(a["adj_id"], {})
            po, oo = (a["parser"] or {}).get("parser_only") or [], (a["other"] or {}).get("api_only") or []
            pr, os_ = v.get("parser_only_real") or [], v.get("other_only_status") or []
            tp += len(P & T)
            for k_, nm_ in enumerate(po):
                if k_ < len(pr) and pr[k_]:
                    tp += 1
                    ref += 1
                else:
                    fp += 1
            for k_, nm_ in enumerate(oo):
                st = os_[k_] if k_ < len(os_) else "missed_by_parser"
                if st == "missed_by_parser":
                    fn += 1
                else:
                    ref += 1
            if v.get("cause"):
                causes[fact][v["cause"][:90]] += 1
        out[fact] = {"kind": "rows", "src": "DART API", "tp": tp, "fp": fp, "fn": fn,
                     "precision": round(100 * tp / (tp + fp), 1) if tp + fp else None, "recall": round(100 * tp / (tp + fn), 1) if tp + fn else None,
                     "ci_recall": wilson(tp, tp + fn), "ref_wrong": ref}
        ref_err["API"] += ref

    # ── B: 블라인드 추출 ─────────────────────────────────────────────────────────
    TB = load("audit_b_tally.json")
    b_by = collections.defaultdict(list)
    for a in ADJ.values():
        if a["src"] == "B":
            b_by[a["fact"]].append(a)
    for k, d in TB.items():
        if ":" not in k:
            continue
        if "matched" in d:                                  # 줄 단위
            tp, fp, fn, ref, oos = d["matched"], 0, 0, 0, 0
            for a in b_by.get(k, []):
                v = V.get(a["adj_id"], {})
                pr, os_ = v.get("parser_only_real") or [], v.get("other_only_status") or []
                for i, _ in enumerate(a.get("parser_only") or []):
                    if i < len(pr) and pr[i]:
                        tp += 1
                        ref += 1
                    else:
                        fp += 1
                for i, _ in enumerate(a.get("other_only") or []):
                    st = os_[i] if i < len(os_) else "missed_by_parser"
                    if st == "missed_by_parser":
                        fn += 1
                    else:
                        ref += 1
                        if st == "out_of_scope":
                            oos += 1
                if v.get("cause"):
                    causes[k][v["cause"][:90]] += 1
            out[k] = {"kind": "rows", "src": "블라인드 추출", "tp": tp, "fp": fp, "fn": fn,
                      "precision": round(100 * tp / (tp + fp), 1) if tp + fp else None, "recall": round(100 * tp / (tp + fn), 1) if tp + fn else None,
                      "ci_recall": wilson(tp, tp + fn), "ref_wrong": ref, "ref_out_of_scope": oos}
            ref_err["agent"] += ref
        elif "n" in d and "ok" in d or "miss" in d or "wrong" in d:   # 스칼라 · 값 정확도
            n = d.get("n", 0)
            ok, wrong, defn, amb, ref = d.get("ok", 0), 0, 0, 0, 0
            for a in b_by.get(k, []):
                if "parser" not in a:
                    continue
                v = V.get(a["adj_id"], {})
                vd = (v.get("verdict") or "").lower()
                if a.get("other") is None and a.get("parser") is not None:
                    # 기준이 못 찾은 값(파서만) — 파서가 맞으면 n 에 더한다
                    if vd == "parser":
                        n += 1
                        ok += 1
                        ref += 1
                    elif vd in ("other", "both_wrong"):
                        n += 1
                        wrong += 1
                    continue
                if vd == "parser":
                    ok += 1
                    ref += 1
                elif vd == "definition":
                    defn += 1
                elif vd == "ambiguous" or not vd:
                    amb += 1
                else:
                    wrong += 1
                    if v.get("cause"):
                        causes[k][v["cause"][:90]] += 1
            # n 에 들어간 near/wrong/miss 는 판정으로 다시 나뉘었다
            out[k] = {"kind": "scalar", "src": "블라인드 추출", "n": n, "parser_ok": ok, "parser_wrong": wrong, "definition": defn, "ambiguous": amb,
                      "acc": round(100 * ok / n, 1) if n else None, "ci": wilson(ok, n), "ref_wrong": ref}
            ref_err["agent"] += ref
    io.open(os.path.join(HERE, "audit_final.json"), "w", encoding="utf-8").write(
        json.dumps({"facts": out, "causes": {k: c.most_common(8) for k, c in causes.items()}, "ref_err": ref_err}, ensure_ascii=False, indent=1))
    for k in sorted(out):
        o = out[k]
        if o["kind"] == "rows":
            print("%-24s 줄  정밀도 %5s · 재현율 %5s %s  (tp %d fp %d fn %d · 기준 틀림 %d)" % (k, o["precision"], o["recall"], o["ci_recall"], o["tp"], o["fp"], o["fn"], o["ref_wrong"]))
        else:
            print("%-24s 값  정확 %5s %s  (n %d · 맞음 %d · 틀림 %d · 정의차 %d · 모호 %d · 기준 틀림 %d)" % (k, o["acc"], o["ci"], o["n"], o["parser_ok"], o["parser_wrong"],
                                                                                     o["definition"], o["ambiguous"], o["ref_wrong"]))
    print("기준 쪽 오류:", dict(ref_err))
    for k, c in causes.items():
        print("\n원인", k)
        for t, n in c.most_common(5):
            print("   %2d %s" % (n, t))


if __name__ == "__main__":
    main()
