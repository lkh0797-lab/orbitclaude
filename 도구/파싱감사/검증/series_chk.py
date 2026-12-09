# -*- coding: utf-8 -*-
import sys, os, re, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ab import M, O, ROOT, texts_of
co, fact, y0, y1 = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
cdir = next(os.path.join(ROOT, d) for d in sorted(os.listdir(ROOT)) if d.startswith(co))
reps = sorted(d for d in os.listdir(cdir) if os.path.isdir(os.path.join(cdir, d)) and "정정" not in d and re.search(r"(사업|반기|분기)보고서", d) and y0 <= d[:4] <= y1)
RO, RN = [], []
for d in reps:
    T = texts_of(os.path.join(cdir, d)); st = d[:7]; lab = re.search(r"_(\S+?보고서)", d).group(1)
    RO.append({"rcept": d[-14:], "stamp": st, "label": lab, "facts": O.extract(T, stamp=st)})
    RN.append({"rcept": d[-14:], "stamp": st, "label": lab, "facts": M.extract(T, stamp=st, corp=os.path.basename(cdir).rsplit("_", 1)[0])})
for i in range(len(RN)):
    so = [(x["grade"], x["title"], x["detail"][:70]) for x in O.changes_of(RO, i) if x["fact"] == fact]
    sn = [(x["grade"], x["title"], x["detail"][:70]) for x in M.changes_of(RN, i) if x["fact"] == fact]
    if so or sn:
        print(RN[i]["stamp"], "old", so)
        if so != sn:
            print("        new", sn)
