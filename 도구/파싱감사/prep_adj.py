# -*- coding: utf-8 -*-
"""판정용 묶음 — 감사 A(파서 vs API) · B(파서 vs 블라인드 추출) 어긋남을 보고서(같은 파일)별로 묶어 audit_adj.json."""
import io, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))

DEF = {
    "emp": "total employee count (합계 row of 직원 등의 현황), current period",
    "exec_reg": "set of registered executives (등기임원: 사내이사/사외이사/기타비상무이사/감사(위원)) in the 임원 현황 table as of the report — exclude 미등기임원",
    "exec_ceo": "registered executive(s) currently serving as 대표이사 (CEO)",
    "owner_self": "largest shareholder's own common-share stake % at period end (기말)",
    "owner_total": "largest shareholder + specially related parties total common-share stake % at period end (the '계' row)",
    "shares": "issued common shares (발행주식의 총수, 보통주) at period end",
    "rnd:rnd_won": "total of the FIRST R&D expenditure table in 사업의 내용 for the current period, in KRW (the table's designated total line)",
    "rnd:ratio_pct": "R&D-to-revenue ratio % as written in that first table, current period",
    "prod:capa": "every data row of the 생산능력 table(s) in 사업의 내용 (all entities/plants), current-period number as written",
    "prod:util": "every data row of the 가동률 table(s), current-period %",
    "capex:items": "every investment row of the 설비의 신설·매입 계획 / 진행 중인 투자 table(s) in 사업의 내용 (subsidiaries' tables in a holding-company report count), with total planned amount in KRW. Amounts that exist only in prose (no table) are out of scope",
    "gov:affil_total": "total number of affiliated companies of the business group (상장+비상장) stated in 계열회사 등에 관한 사항",
    "gov:purpose_n": "number of rows in the 사업목적 table/list (if one row packs several purposes, counting rows is the parser's definition; counting purposes is a definition difference)",
    "gov:charter_last": "most recent date in the 정관 변경 이력 table (an amendment scheduled for an AGM after the filing date is a definition difference)",
    "gov:sanction_n": "number of sanction cases/rows listed in 제재 현황 (0 if 해당사항 없음)",
    "order:backlog_won": "total order backlog (수주잔고 합계) at period end in KRW",
    "order:deals": "individual NAMED contracts/projects listed in order-status tables (e.g. 진행률적용 수주계약현황, project lists); rows that are only product categories are out of scope",
    "mat:facts_items": "every data row of the 주요 원재료 table(s) (all segments/subsidiaries): item, share %, suppliers",
    "mat:vc_items": "every data row of the 주요 원재료 table(s) (all segments/subsidiaries): item, share %, suppliers",
    "contract:contracts": "every contract listed in the 경영상의 주요계약 block (and the 상세표 detail it points to); derivative/hedging tables are out of scope",
    "contract:amount": "total contract amount and currency of that contract",
    "vc:customers": "named major customers (주요 매출처/고객) given in sentences or tables, with share % if stated",
    "vc:export_pct": "export share % of revenue for the current period",
    "products:products": "every product row of the 주요 제품 등의 현황 table(s), current period",
}


def main():
    A = json.load(io.open(os.path.join(HERE, "audit_a_disagree.json"), encoding="utf-8"))
    B = json.load(io.open(os.path.join(HERE, "audit_b_disagree.json"), encoding="utf-8"))
    CB = {c["case_id"]: c for c in json.load(io.open(os.path.join(HERE, "audit_b_cases.json"), encoding="utf-8"))}
    TB = {t["case_id"]: t for t in json.load(io.open(os.path.join(HERE, "audit_b_truth.json"), encoding="utf-8"))}
    items = []
    for a in A:
        items.append({"adj_id": a["case_id"], "src": "A", "fact": a["fact"], "definition": DEF[a["fact"]], "co": a["co"], "stamp": a["stamp"],
                      "files": [a["file"]], "parser": a["parser"], "other_label": "DART OpenAPI structured value", "other": a["api"]})
    for n, b in enumerate(B, 1):
        c = CB[b["case_id"]]
        k = b["group"] + ":" + b["what"]
        e = {"adj_id": "B-%03d" % n, "src": "B", "case_id": b["case_id"], "fact": k, "definition": DEF.get(k, k), "co": c["co"], "stamp": c["stamp"],
             "files": list(c["files"].values()), "other_label": "blind extraction by another agent (may be wrong)",
             "other_notes": (TB.get(b["case_id"]) or {}).get("notes", "")[:1200]}
        if "parser_only" in b:
            e["parser_only"] = b["parser_only"]
            e["other_only"] = b["truth_only"]
            e["matched_rows"] = b.get("matched")
        else:
            e["parser"] = b.get("parser")
            e["other"] = b.get("truth")
        items.append(e)
    # 같은 보고서끼리 묶기
    by = {}
    for it in items:
        by.setdefault((it["co"], it["stamp"]), []).append(it)
    batches, cur = [], []
    for key in sorted(by):
        if cur and len(cur) + len(by[key]) > 8:
            batches.append(cur)
            cur = []
        cur.extend(by[key])
    if cur:
        batches.append(cur)
    io.open(os.path.join(HERE, "audit_adj.json"), "w", encoding="utf-8").write(json.dumps(items, ensure_ascii=False, indent=1))
    io.open(os.path.join(HERE, "audit_adj_batches.json"), "w", encoding="utf-8").write(json.dumps([[x["adj_id"] for x in b] for b in batches], ensure_ascii=False))
    print("items", len(items), "batches", len(batches))


if __name__ == "__main__":
    main()
