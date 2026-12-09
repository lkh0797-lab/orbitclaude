# -*- coding: utf-8 -*-
"""감사 A 어긋남(파서 vs DART API) → 판정용 목록 audit_a_disagree.json(보고서 파일 경로 포함)."""
import io, json, os, re, sys

BASE = r"G:\내 드라이브\Claude\주식\기업추적"
ROOT = os.path.join(BASE, "기업추적_수집")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from prep_b import sec_files  # noqa

SEC = {"emp": "임원 및 직원 등에 관한 사항", "exec_reg": "임원 및 직원 등에 관한 사항", "exec_ceo": "임원 및 직원 등에 관한 사항",
       "owner_self": "주주에 관한 사항", "owner_total": "주주에 관한 사항", "shares": "회사의 개요"}


def main():
    R = {("%s %s" % (x["co"], x["stamp"])): x for x in json.load(io.open(os.path.join(HERE, "audit_api_result.json"), encoding="utf-8"))}
    C = json.load(io.open(os.path.join(HERE, "audit_api_compare.json"), encoding="utf-8"))
    out = []
    for fact, rows in C["bad"].items():
        for tag, pv, tv in rows:
            x = R[tag]
            files = sec_files(os.path.join(ROOT, x["co"], x["rep"]))
            p = files.get(SEC[fact])
            out.append({"case_id": "A-%03d" % (len(out) + 1), "fact": fact, "co": x["co"], "stamp": x["stamp"], "file": p.replace("\\", "/") if p else None,
                        "parser": pv if fact not in ("exec_reg", "exec_ceo") else {"parser_full": (x["parser"].get("exec") or {}).get(fact[5:]), "parser_only": pv},
                        "api": tv if fact not in ("exec_reg", "exec_ceo") else {"api_full": (x["truth"].get("exec") or {}).get(fact[5:]), "api_only": tv}})
    io.open(os.path.join(HERE, "audit_a_disagree.json"), "w", encoding="utf-8").write(json.dumps(out, ensure_ascii=False, indent=1))
    print(len(out), sum(1 for o in out if not o["file"]))


if __name__ == "__main__":
    main()
