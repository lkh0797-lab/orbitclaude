# -*- coding: utf-8 -*-
"""파싱 감사 B — 갈래마다 원문에 그 표 머리가 있는 보고서 20건을 뽑고(파서 결과가 아니라 원문 머리로 골라 파서에 유리하지 않게),
파서 출력(보고서사실 · 밸류체인)을 따로 저장한다. 에이전트에게는 파일 경로만 준다(블라인드). 읽기만."""
import io, json, os, random, re, sys

BASE = r"G:\내 드라이브\Claude\주식\기업추적"
ROOT = os.path.join(BASE, "기업추적_수집")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
sys.path.insert(0, HERE)
import 보고서사실 as F  # noqa
import 밸류체인 as V  # noqa
from probe_facts import norm, read  # noqa

BIZ = "사업의 내용"
GROUPS = {
    "rnd":      {"secs": [BIZ], "head": r"연구\s*개발\s*비", "annual": False},
    "prod":     {"secs": [BIZ], "head": r"생산\s*능력|가\s*동\s*률", "annual": False},
    "capex":    {"secs": [BIZ], "head": r"설비의\s*신설|신설\s*[ㆍ·,]?\s*매입\s*계획|진행\s*중인\s*투자", "annual": False},
    "gov":      {"secs": ["회사의 개요", "계열회사 등에 관한 사항", "그 밖에 투자자 보호를 위하여 필요한 사항"], "head": r"사업\s*목적", "annual": True},
    "order":    {"secs": [BIZ, "상세표"], "head": r"수주\s*(?:상황|현황|잔고)", "annual": False},
    "mat":      {"secs": [BIZ], "head": r"주요\s*원\s*재\s*료", "annual": False},
    "contract": {"secs": [BIZ, "상세표"], "head": r"주요\s*계약", "annual": False},
    "vc":       {"secs": [BIZ], "head": r"주요\s*(?:매출처|고객|거래처)|수\s*출", "annual": True},
    "products": {"secs": [BIZ], "head": r"주요\s*제품", "annual": True},
}


def sec_files(rdir):
    out = {}
    for fn in sorted(os.listdir(rdir)):
        if fn.endswith(".txt") and fn != "_완료.txt":
            n = norm(fn)
            if n not in out:
                out[n] = os.path.join(rdir, fn)
    return out


def parser_out(group, texts, stamp, corp=None):
    f = F.extract(texts, stamp, corp=corp)
    two = texts.get(BIZ, "")
    if group == "rnd":
        r = f.get("rnd") or {}
        return {"rnd_won": r.get("v"), "ratio_pct": r.get("ratio")}
    if group == "prod":
        return {"capa": [{"label": x.get("name"), "value": x.get("v"), "raw": x.get("raw")} for x in (f.get("capa") or {}).values()],
                "util": [{"label": x.get("name"), "pct": x.get("v")} for x in (f.get("util") or {}).values()]}
    if group == "capex":
        return {"items": [{"name": x.get("key"), "total_won": x.get("won")} for x in ((f.get("capex") or {}).get("rows") or [])]}
    if group == "gov":
        ch = (f.get("charter") or {}).get("rows") or []
        return {"affil_total": (f.get("affil") or {}).get("v"), "purpose_n": (f.get("purpose") or {}).get("n"),
                "charter_last": max((x.get("date") or "" for x in ch), default=None) or None,
                "sanction_n": (f.get("sanction") or {}).get("n", 0) if f.get("sanction") else 0}
    if group == "order":
        o = f.get("order") or {}
        return {"backlog_won": (o.get("total") or {}).get("v"),
                "deals": [{"name": d.get("name"), "party": d.get("party"), "date": d.get("date"), "amount_won": d.get("amt") or d.get("bal")} for d in o.get("deals") or []]}
    if group == "mat":
        vm = V.extract(two).get("materials") or []
        return {"facts": [{"item": x.get("item"), "pct": x.get("pct"), "suppliers": x.get("sup")} for x in ((f.get("mat") or {}).get("rows") or [])],
                "vc": [{"item": x.get("item"), "pct": x.get("pct"), "suppliers": [s.get("name") for s in x.get("suppliers") or []]} for x in vm]}
    if group == "contract":
        c = f.get("contract")
        if not c:
            return {"none": None, "contracts": []}
        return {"none": c.get("none"), "contracts": [{"party": x.get("party"), "item": x.get("item"), "date": x.get("d0"),
                                                       "amount": (x.get("tot") or {}).get("v"), "currency": (x.get("tot") or {}).get("ccy")} for x in c.get("rows") or []]}
    if group == "vc":
        v = V.extract(two)
        ex = v.get("export") or {}
        return {"customers": [{"name": x.get("name"), "pct": x.get("pct")} for x in v.get("customers") or []],
                "export_pct": ex.get("export_pct"), "domestic_pct": (100 - ex["export_pct"]) if ex.get("export_pct") is not None else None}
    if group == "products":
        return {"products": [{"segment": x.get("segment"), "item": x.get("item"), "amount": x.get("amt"), "pct": x.get("pct")} for x in V.extract(two).get("products") or []]}
    raise ValueError(group)


def main():
    n_per = int(sys.argv[1]) if len(sys.argv) > 1 else 20
    rnd = random.Random(20261031)
    cos = sorted(d for d in os.listdir(ROOT) if os.path.isdir(os.path.join(ROOT, d)) and re.search(r"_\d{6}$", d))
    cases, parser = [], {}
    for g, spec in GROUPS.items():
        got, tries, used = 0, 0, set()
        while got < n_per and tries < 4000:
            tries += 1
            co = rnd.choice(cos)
            if co in used:
                continue
            cdir = os.path.join(ROOT, co)
            pat = r"^20(1[6-9]|2[0-6])-(12)_\S+?_\d{14}$" if spec["annual"] else r"^20(1[6-9]|2[0-6])-(03|06|09|12)_\S+?_\d{14}$"
            reps = [d for d in os.listdir(cdir) if re.match(pat, d) and "정정" not in d and os.path.exists(os.path.join(cdir, d, "_완료.txt"))]
            if not reps:
                continue
            d = rnd.choice(sorted(reps))
            rdir = os.path.join(cdir, d)
            files = sec_files(rdir)
            if not all(s in files for s in spec["secs"][:1]):
                continue
            head_txt = read(files[spec["secs"][0]])
            if not re.search(spec["head"], head_txt):
                continue
            texts = {s: read(p) for s, p in files.items() if s in F.SECS}
            try:
                po = parser_out(g, texts, d[:7], corp=co.rsplit("_", 1)[0])
            except Exception as e:
                po = {"_err": repr(e)[:200]}
            cid = "%s-%02d" % (g, got + 1)
            used.add(co)
            cases.append({"case_id": cid, "group": g, "co": co, "stamp": d[:7], "report": d,
                          "files": {s: files[s].replace("\\", "/") for s in spec["secs"] if s in files}})
            parser[cid] = po
            got += 1
        print(g, got, flush=True)
    io.open(os.path.join(HERE, "audit_b_cases.json"), "w", encoding="utf-8").write(json.dumps(cases, ensure_ascii=False, indent=1))
    io.open(os.path.join(HERE, "audit_b_parser.json"), "w", encoding="utf-8").write(json.dumps(parser, ensure_ascii=False, indent=1))
    print("cases", len(cases))


if __name__ == "__main__":
    main()
