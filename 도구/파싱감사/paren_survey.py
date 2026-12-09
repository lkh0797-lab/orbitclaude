# -*- coding: utf-8 -*-
"""괄호만 있는 줄('(가동률)' · '(단시간근로자)') 조사 — 무작위 보고서 N 건에서 옛 head_level 괄호 규칙에 걸리는 줄과 앞뒤 칸.
paren_survey.py N SEED → paren_survey.json + 빈도 출력. 읽기만."""
import collections, io, json, os, random, re, sys

BASE = r"G:\내 드라이브\Claude\주식\기업추적"
ROOT = os.path.join(BASE, "기업추적_수집")
sys.path.insert(0, os.path.join(BASE, "도구", "파싱감사"))
from probe_facts import texts_of, M  # noqa

OLD = re.compile(r"^\([가-힣A-Za-z\s·ㆍ,/]{2,24}\)$")
HERE = os.path.dirname(os.path.abspath(__file__))


def sample(n, seed):
    rnd = random.Random(seed)
    cos = sorted(d for d in os.listdir(ROOT) if os.path.isdir(os.path.join(ROOT, d)) and re.search(r"_\d{6}$", d))
    out, tries = [], 0
    while len(out) < n and tries < n * 20:
        tries += 1
        co = rnd.choice(cos)
        cdir = os.path.join(ROOT, co)
        reps = [d for d in os.listdir(cdir) if re.match(r"^20(1[6-9]|2[0-6])-(03|06|09|12)_\S+?_\d{14}$", d) and "정정" not in d
                and os.path.exists(os.path.join(cdir, d, "_완료.txt"))]
        if not reps:
            continue
        d = rnd.choice(sorted(reps))
        if (co, d) not in out:
            out.append((co, d))
    return out


def main():
    n = int(sys.argv[1])
    seed = int(sys.argv[2])
    rows = []
    for co, d in sample(n, seed):
        T = texts_of(os.path.join(ROOT, co, d))
        for sec, text in T.items():
            L = M.lines_of(text)
            ne = [i for i, ln in enumerate(L) if ln]
            pos = {i: k for k, i in enumerate(ne)}
            for i, ln in enumerate(L):
                s = ln.strip()
                if not s or len(s) > 70 or not OLD.match(s) or re.match(r"^\((?:단위|기준일)", s):
                    continue
                k = pos[i]
                prev = [L[ne[j]] for j in range(max(0, k - 3), k)]
                nxt = [L[ne[j]] for j in range(k + 1, min(len(ne), k + 4))]
                rows.append({"co": co, "rep": d[:7], "sec": sec, "line": i, "s": s, "prev": prev, "next": nxt})
        print(co, d[:7], len(rows), flush=True)
    io.open(os.path.join(HERE, "paren_survey.json"), "w", encoding="utf-8").write(json.dumps(rows, ensure_ascii=False, indent=1))
    c = collections.Counter(re.sub(r"\s+", "", r["s"]) for r in rows)
    print("lines", len(rows), "distinct", len(c))
    for t, k in c.most_common(120):
        print(k, t)


if __name__ == "__main__":
    main()
