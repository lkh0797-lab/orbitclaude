# -*- coding: utf-8 -*-
"""
DART 주요계정 전 종목 대조 — 가속도 캐시(.cache/druck/<code>.json) 분기 점 vs 주요계정(.cache/fin_key) 분기 단독 (2026-12-10).

화면(가속도 탭 □ · 메모 줄)과 같은 함수(주요계정.acc_check)로 전 종목을 한 번에 견준다. 우리 줄 고르기(재무.py PICK · 드러켄밀러.py)를
고친 뒤 돌려 보면 회귀가 여기서 보인다. DART 를 부르지 않는다(받기는 서버 밤 작업 — 주요계정.refresh).

실행: python -X utf8 도구/주요계정_대조.py [--codes 005930,034730] [--top 40]
결과: 표준출력 요약 + .cache/druck_bt/acc_scan.json {at, firms, nq, ncmp, bad_cells, bad_q, by_item, rows: [{code, name, nq, chk}]}
"""
import os
import sys
import json
import time
import argparse
import importlib.util as ilu
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.dirname(HERE)
OUT = os.path.join(BASE, ".cache", "druck_bt", "acc_scan.json")
_sp = ilu.spec_from_file_location("주요계정", os.path.join(BASE, "주요계정.py"))
ACC = ilu.module_from_spec(_sp)
_sp.loader.exec_module(ACC)


def load_all(d=None):
    """보고서 파일을 한 번씩만 읽어 회사별 보고서 칸으로 — {종목코드: {(연도, 분기): 칸}}."""
    by = {}
    for name, _, _ in ACC._sig(d):
        y, rp = int(name[:4]), name[5:10]
        f = ACC.read(y, rp, d)
        if not f:
            continue
        for sc, e in (f.get("firms") or {}).items():
            by.setdefault(sc, {})[(y, ACC.Q_OF[rp])] = e
    return by


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--codes", default="")
    ap.add_argument("--top", type=int, default=40)
    a = ap.parse_args()
    t0 = time.time()
    reps = load_all()
    ddir = os.path.join(BASE, ".cache", "druck")
    codes = [c for c in a.codes.split(",") if c] or sorted(reps)
    rows, tot = [], Counter()
    by_item, nfirm = Counter(), 0
    for code in codes:
        try:
            with open(os.path.join(ddir, code + ".json"), "r", encoding="utf-8") as fh:
                dk = json.load(fh)
        except (OSError, ValueError):
            continue
        pts = dk.get("points") or []
        r = ACC.acc_check(pts, ACC.quarters(reps.get(code) or {}))
        nfirm += 1
        tot["nq"] += r["nq"]
        tot["ncmp"] += r["ncmp"]
        for k, v in r["skip"].items():
            tot["skip_" + k] += v
        for n, row in r["chk"].items():
            tot["bad_q"] += 1
            for k in row:
                by_item[k] += 1
                tot["bad_cells"] += 1
        rows.append({"code": code, "name": dk.get("name"), "basis": dk.get("basis"), "nq": r["nq"], "ncmp": r["ncmp"],
                     "from": r["from"], "to": r["to"], "skip": r["skip"],
                     "chk": {ACC.label(int(n)): row for n, row in sorted(r["chk"].items(), key=lambda x: int(x[0]))}})
    out = {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "firms": nfirm, "firms_bad": sum(1 for r in rows if r["chk"]),
           "by_item": dict(by_item), **dict(tot), "rows": rows}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    if not a.codes:
        with open(OUT, "w", encoding="utf-8") as fh:
            json.dump(out, fh, ensure_ascii=False)
    print("회사 %d · 견준 분기 %d · 칸 %d · 다른 분기 %d · 다른 칸 %d %s · 다른 회사 %d (%.0f초)"
          % (nfirm, tot["nq"], tot["ncmp"], tot["bad_q"], tot["bad_cells"], dict(by_item), out["firms_bad"], time.time() - t0))
    print("맞대지 않은 점:", {k[5:]: v for k, v in tot.items() if k.startswith("skip_")})
    bad = sorted((r for r in rows if r["chk"]), key=lambda r: -len(r["chk"]))
    for r in bad[:a.top]:
        cells = []
        for lab, row in r["chk"].items():
            for k, v in row.items():
                cells.append("%s %s %s%%" % (lab, k, v["pct"]))
        print("%s %s(%s) 다른 분기 %d/%d: %s" % (r["code"], r["name"], r["basis"], len(r["chk"]), r["nq"], " · ".join(cells[:6]) + (" …" if len(cells) > 6 else "")))


if __name__ == "__main__":
    main()
