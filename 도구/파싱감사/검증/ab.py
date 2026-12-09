# -*- coding: utf-8 -*-
"""old(v4) vs new(v5) extract diff on random reports. read-only. usage: ab.py N SEED OUTJSON"""
import importlib.util as ilu, io, json, os, random, re, sys, time

BASE = r"G:\내 드라이브\Claude\주식\기업추적"
ROOT = os.path.join(BASE, "기업추적_수집")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)


def load(name, path):
    sp = ilu.spec_from_file_location(name, path)
    m = ilu.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


M = load("bs_new", os.path.join(BASE, "보고서사실.py"))
O = load("bs_old", os.path.join(HERE, "old_mod.py"))

ALIASES = [(r"경영진단 및 분석의견", "이사의 경영진단 및 분석의견"), (r"대주주 등과의 거래|이해관계자와의 거래", "대주주 등과의 거래내용"),
           (r"그 밖에 투자자 보호", "그 밖에 투자자 보호를 위하여 필요한 사항"), (r"임원 및 직원", "임원 및 직원 등에 관한 사항"),
           (r"계열회사", "계열회사 등에 관한 사항"), (r"주주에 관한", "주주에 관한 사항"), (r"회사의 개요", "회사의 개요"), (r"사업의 내용", "사업의 내용")]


def norm(fn):
    t = re.sub(r"^\d+_", "", fn[:-4])
    t = re.sub(r"^[IVXLCivxlc]+\s*\.\s*", "", t).strip()
    for rx, canon in ALIASES:
        if re.search(rx, t):
            return canon
    return t


def read(path):
    with io.open(path, encoding="utf-8", errors="replace") as fh:
        lines = fh.read().split("\n")
    while lines and lines[0].startswith("#"):
        lines.pop(0)
    return "\n".join(lines).strip()


def texts_of(rdir):
    out = {}
    for fn in sorted(os.listdir(rdir)):
        if fn.endswith(".txt") and fn != "_완료.txt":
            n = norm(fn)
            if n in M.SECS and n not in out:
                out[n] = read(os.path.join(rdir, fn))
    return out


def sample(n, seed, years=r"1[3-9]|2[0-6]"):
    rnd = random.Random(seed)
    cos = sorted(d for d in os.listdir(ROOT) if os.path.isdir(os.path.join(ROOT, d)) and re.search(r"_\d{6}$", d))
    out, tries = [], 0
    while len(out) < n and tries < n * 20:
        tries += 1
        co = rnd.choice(cos)
        cdir = os.path.join(ROOT, co)
        try:
            reps = [d for d in os.listdir(cdir) if re.match(r"^20(%s)-(03|06|09|12)_\S+?_\d{14}$" % years, d) and "정정" not in d
                    and os.path.exists(os.path.join(cdir, d, "_완료.txt"))]
        except OSError:
            continue
        if not reps:
            continue
        d = rnd.choice(sorted(reps))
        if (co, d) not in out:
            out.append((co, d))
    return out


def strip(v):
    return json.loads(json.dumps(v, ensure_ascii=False, default=str))


def main():
    n, seed, outp = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
    res = []
    t0 = time.time()
    for co, d in sample(n, seed):
        T = texts_of(os.path.join(ROOT, co, d))
        st = d[:7]
        try:
            a = strip(O.extract(T, stamp=st))
        except Exception as e:
            a = {"_err": repr(e)}
        try:
            b = strip(M.extract(T, stamp=st, corp=co.rsplit("_", 1)[0]))
        except Exception as e:
            b = {"_err": repr(e)}
        stub = {k: (O.is_stub(v), M.is_stub(v)) for k, v in T.items()}
        diff = {}
        for k in sorted(set(a) | set(b)):
            if a.get(k) != b.get(k):
                diff[k] = {"old": a.get(k), "new": b.get(k)}
        sd = {k: v for k, v in stub.items() if v[0] != v[1]}
        if diff or sd:
            res.append({"co": co, "rep": d, "diff": diff, "stub": sd})
        print(co, d[:7], "diff" if diff else "", list(diff), sd if sd else "", "%.0fs" % (time.time() - t0), flush=True)
    io.open(outp, "w", encoding="utf-8").write(json.dumps(res, ensure_ascii=False, indent=1))
    print("reports with diffs", len(res))


if __name__ == "__main__":
    main()
