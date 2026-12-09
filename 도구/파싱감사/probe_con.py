# -*- coding: utf-8 -*-
"""contracts.fact_contract 를 실제 보고서에 — probe_con.py <회사> <stamp,...>. 읽기만."""
import io, os, re, sys

BASE = r"G:\내 드라이브\Claude\주식\기업추적"
ROOT = os.path.join(BASE, "기업추적_수집")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
import 주요계약 as C  # noqa


def sec_text(rdir, want):
    for fn in sorted(os.listdir(rdir)):
        if fn.endswith(".txt") and want in fn:
            with io.open(os.path.join(rdir, fn), encoding="utf-8", errors="replace") as fh:
                L = fh.read().split("\n")
            while L and L[0].startswith("#"):
                L.pop(0)
            return "\n".join(L)
    return ""


def load(co, st):
    names = sorted(os.listdir(ROOT))
    d = next((x for x in names if x.split("_")[0] == co), None) or next(x for x in names if co in x)
    r = next(x for x in sorted(os.listdir(os.path.join(ROOT, d))) if x.startswith(st + "_") and "정정" not in x and "보고서" in x)
    rdir = os.path.join(ROOT, d, r)
    return sec_text(rdir, "사업의 내용"), sec_text(rdir, "상세표"), r


def money_s(m):
    if not m:
        return "—"
    if m.get("und"):
        return "비공개"
    return "%s %s" % (m["ccy"], "{:,.0f}".format(m["v"]))


def main():
    co = sys.argv[1]
    for st in sys.argv[2].split(","):
        two, dt, r = load(co, st)
        f = C.fact_contract(two, dt, st)
        print("==", co, r, "none" if f and f["none"] else "", "n", f["n"] if f else None)
        if not f:
            continue
        for x in f["rows"][:int(os.environ.get("NR", "40"))]:
            print("   %-8s %-10s %-26s %-26s %s | %s | 단계%s %s%s" % (x["kind"], x["d0"], x["party"][:26], x["item"][:26], money_s(x["tot"]), money_s(x["recv"]),
                                                              x["rank"], (x["stage"] or "")[:30], " 해지" if x["term"] else ""))


if __name__ == "__main__":
    main()
