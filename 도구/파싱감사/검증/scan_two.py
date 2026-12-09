# -*- coding: utf-8 -*-
"""II. 사업의 내용 only: old vs new fact_mat / fact_order / fact_capex / fact_prod / fact_rnd. usage: scan_two.py N SEED OUT"""
import io, json, os, random, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ab import M, O, ROOT, read  # noqa


def main():
    n, seed, outp = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
    rnd = random.Random(seed)
    cos = sorted(d for d in os.listdir(ROOT) if os.path.isdir(os.path.join(ROOT, d)) and re.search(r"_\d{6}$", d))
    seen, res, done = set(), [], 0
    while done < n:
        co = rnd.choice(cos)
        cdir = os.path.join(ROOT, co)
        reps = [d for d in os.listdir(cdir) if re.match(r"^20\d{2}-(03|06|09|12)_\S+?_\d{14}$", d) and "정정" not in d]
        if not reps:
            continue
        d = rnd.choice(sorted(reps))
        if (co, d) in seen:
            continue
        seen.add((co, d))
        done += 1
        fn = next((f for f in os.listdir(os.path.join(cdir, d)) if "사업의 내용" in f and f.endswith(".txt")), None)
        if not fn:
            continue
        t = read(os.path.join(cdir, d, fn))
        if M.is_stub(t):
            continue
        out = {}
        for name, fo, fn_ in (("mat", O.fact_mat, M.fact_mat), ("capex", O.fact_capex, M.fact_capex), ("prod", O.fact_prod, M.fact_prod),
                              ("rnd", O.fact_rnd, M.fact_rnd)):
            try:
                a = fo(t)
            except Exception as e:
                a = {"_err": repr(e)}
            try:
                b = fn_(t)
            except Exception as e:
                b = {"_err": repr(e)}
            a = json.loads(json.dumps(a, ensure_ascii=False, default=str))
            b = json.loads(json.dumps(b, ensure_ascii=False, default=str))
            if a != b:
                out[name] = {"old": a, "new": b}
        try:
            a = O.fact_order(t, "", stamp=d[:7])
        except Exception as e:
            a = {"_err": repr(e)}
        try:
            b = M.fact_order(t, "", stamp=d[:7])
        except Exception as e:
            b = {"_err": repr(e)}
        a = json.loads(json.dumps(a, ensure_ascii=False, default=str))
        b = json.loads(json.dumps(b, ensure_ascii=False, default=str))
        if a != b:
            out["order"] = {"old": a, "new": b}
        if out:
            res.append({"co": co, "rep": d, "diff": out})
        if done % 200 == 0:
            print(done, len(res), flush=True)
    io.open(outp, "w", encoding="utf-8").write(json.dumps(res, ensure_ascii=False, indent=1))
    print("done", done, "diffs", len(res))


if __name__ == "__main__":
    main()
