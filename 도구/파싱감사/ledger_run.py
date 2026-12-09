# -*- coding: utf-8 -*-
"""변화 원장 전후 비교용 — ledger_run.py <모듈 폴더> <출력.json> N SEED. 무작위 회사 N 곳의 정기보고서 전부를 그 폴더의 보고서사실.py 로 읽고
compare(크기 기준 없음) 한 변화 항목을 회사 · 시점별로 적는다. 읽기만."""
import io, json, os, random, re, sys, time

MODDIR, OUTP, N, SEED = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
BASE = r"G:\내 드라이브\Claude\주식\기업추적"
sys.path.insert(0, BASE)
sys.path.insert(0, MODDIR)
import 보고서사실 as M  # noqa
sys.path.insert(0, os.path.join(BASE, "도구", "파싱감사"))
import probe_facts as P  # noqa
ROOT = os.path.join(BASE, "기업추적_수집")
REP = re.compile(r"^(\d{4}-(?:03|06|09|12))_(사업보고서|반기보고서|분기보고서)_(\d{14})$")


def texts_of(rdir):
    out = {}
    for fn in sorted(os.listdir(rdir)):
        if fn.endswith(".txt") and fn != "_완료.txt":
            n = P.norm(fn)
            if n in M.SECS and n not in out:
                out[n] = P.read(os.path.join(rdir, fn))
    return out


def main():
    rnd = random.Random(SEED)
    cos = sorted(d for d in os.listdir(ROOT) if os.path.isdir(os.path.join(ROOT, d)) and re.search(r"_\d{6}$", d))
    pick = rnd.sample(cos, N)
    out = {}
    for co in pick:
        t0 = time.time()
        cdir = os.path.join(ROOT, co)
        by = {}
        for d in sorted(os.listdir(cdir)):
            m = REP.match(d)
            if m and os.path.exists(os.path.join(cdir, d, "_완료.txt")):
                by[m.group(1)] = (d, m.group(2), m.group(3))
        rows = []
        for st in sorted(by):
            d, label, rc = by[st]
            try:
                facts = M.extract(texts_of(os.path.join(cdir, d)), st, corp=co.rsplit("_", 1)[0])
            except Exception as e:
                facts = None
            rows.append({"rcept": rc, "stamp": st, "label": label, "facts": facts})
        ch = M.compare(rows, None)
        out[co] = {"n": len(rows), "has": {r["stamp"]: sorted((r["facts"] or {}).keys()) for r in rows},
                   "changes": [{"stamp": r["stamp"], "fact": it.get("fact"), "grade": it.get("grade"), "title": it.get("title"), "detail": (it.get("detail") or "")[:160]}
                               for r, c in zip(rows, ch) for it in c]}
        print(co, len(rows), len(out[co]["changes"]), "%.0fs" % (time.time() - t0), flush=True)
    io.open(OUTP, "w", encoding="utf-8").write(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
