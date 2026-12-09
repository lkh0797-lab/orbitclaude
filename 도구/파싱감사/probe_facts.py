# -*- coding: utf-8 -*-
"""보고서사실.extract 를 실제 보고서에 돌려 본다 — probe_facts.py <회사 글자> [보고서 글자 ...]. 읽기만."""
import importlib.util as ilu, io, json, os, re, sys, time

BASE = r"G:\내 드라이브\Claude\주식\기업추적"
ROOT = os.path.join(BASE, "기업추적_수집")
sp = ilu.spec_from_file_location("보고서사실", os.path.join(BASE, "보고서사실.py"))
M = ilu.module_from_spec(sp)
sp.loader.exec_module(M)

# 서버 norm_section 과 같은 규칙(짧게)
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


def main():
    co = sys.argv[1]
    keys = sys.argv[2:]
    cdir = next(os.path.join(ROOT, d) for d in sorted(os.listdir(ROOT)) if co in d)
    reps = sorted(d for d in os.listdir(cdir) if os.path.isdir(os.path.join(cdir, d)) and "정정" not in d and re.search(r"(사업|반기|분기)보고서", d))
    if keys:
        reps = [r for r in reps if any(k in r for k in keys)]
    for r in reps:
        t0 = time.time()
        F = M.extract(texts_of(os.path.join(cdir, r)), r[:7], corp=os.path.basename(cdir).rsplit("_", 1)[0])
        print("==", r, "(%.2f초)" % (time.time() - t0))
        for k, v in F.items():
            if k == "exec":
                print("  exec n=%d ceo=%s" % (v["n"], v["ceo"]), [(x["name"], x["pos"], x["reg"]) for x in v["rows"]][:12])
            elif k in ("capa", "util"):
                print("  %s %s" % (k, {kk: vv["v"] for kk, vv in v.items()}))
            elif k == "txt":
                print("  txt", {kk: (vv["none"], vv["first"][:50]) for kk, vv in v.items()})
            elif k in ("purpose", "charter", "sanction", "capex"):
                print("  %s n=%d %s" % (k, v["n"], [(x.get("key") or x.get("date") or x.get("text", "")[:30], x.get("won") or x.get("status") or "") for x in v["rows"]][:6]))
            else:
                print("  %s %s" % (k, {kk: vv for kk, vv in v.items() if kk != "rows"}))


if __name__ == "__main__":
    main()
