# -*- coding: utf-8 -*-
"""지금 is_stub 이 버리는 섹션 — stub 말 · 머리 · 기준일/단위 줄을 뺀 '내용 칸' 수 분포와 경계 근처 예. stub_survey2.py N SEED."""
import collections, io, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from paren_survey import sample, ROOT  # noqa
from probe_facts import texts_of, M  # noqa


def content(text):
    out = []
    for ln in M.lines_of(text):
        s = ln.strip()
        if not s or M.STUB_RE.search(s) or M.head_level(s) is not None:
            continue
        if s.startswith(("(기준일", "(단위", "※", "☞", "*", "주)")) or s in (")", "-", "−"):
            continue
        out.append(s)
    return out


def main():
    N, seed = int(sys.argv[1]), int(sys.argv[2])
    rows = []
    for co, d in sample(N, seed):
        for sec, t in texts_of(os.path.join(ROOT, co, d)).items():
            if t and M.is_stub(t):
                c = content(t)
                rows.append({"co": co, "rep": d[:7], "sec": sec, "len": len(t), "c": len(c), "ex": " | ".join(c[:12])[:300]})
    io.open(os.path.join(HERE, "stub_survey2.json"), "w", encoding="utf-8").write(json.dumps(rows, ensure_ascii=False, indent=1))
    h = collections.Counter(min(r["c"] // 5 * 5, 100) for r in rows)
    print("stub sections", len(rows))
    for k in sorted(h):
        print("c>=%3d %d" % (k, h[k]))
    print("--- c 3..40")
    for r in sorted(rows, key=lambda r: r["c"]):
        if 3 <= r["c"] <= 40:
            print(r["c"], r["co"], r["rep"], r["sec"], r["len"], "::", r["ex"])


if __name__ == "__main__":
    main()
