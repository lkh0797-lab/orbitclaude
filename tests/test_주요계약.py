# -*- coding: utf-8 -*-
"""주요계약.py — 경영상의 주요계약 표 · 상세 블록 읽기와 앞선 보고서와의 견주기. 원문 꼴은 수집기가 푼 그대로(칸 = 한 줄)를 흉내 낸다."""
import os
import sys
import importlib.util as ilu

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
import 주요계약 as C  # noqa: E402

_sp = ilu.spec_from_file_location("보고서사실_계약시험", os.path.join(BASE, "보고서사실.py"))
M = ilu.module_from_spec(_sp)
_sp.loader.exec_module(M)

# 유한양행 꼴 — 요약 표(각주 · 표 아래 '- 상기 …' 주석) 뒤에 계약마다 이름표 · 값 상세 블록
YUHAN = ("II. 사업의 내용\n\n6. 주요계약 및 연구개발활동\n\n6-1. 경영상의 주요계약 등\n\n가. 라이센스아웃(License-out)계약\n\n"
         "1) 공시서류 작성기준일 현재 당사가 체결 중인 주요 라이센스아웃(License-out)계약\n\n"
         "품목\n계약상대방\n대상지역\n계약체결일\n계약종료일\n총계약금액\n수취금액\n작성기준일 현재 진행단계\n\n"
         "YH14618\n스파인바이오파마(Spine Biopharma, LLC)\n전 세계(대한민국 제외)\n2018.07.26\n-\nUS$218,150,000\nUS$2,650,000\n미국 임상 3상 진행중\n\n"
         "렉라자(lazertinib,YH25448)\n얀센 바이오테크(Janssen Biotech, Inc.)\n전 세계(대한민국 제외)\n2018.11.03\n-\nUS$950,000,000\nUS$270,000,000\n"
         "임상 3상(글로벌), 미국 출시\n\n"
         "- 진행단계는 대외비로 관련 내용을 공시할 경우 영업에 손실을 초래할 가능성이 있음\n"
         "- 상기 길리어드와의 라이센스아웃 계약은 2024.10.11 계약 해지되었음\n\n"
         "2) 주요 라이센스아웃(License-out) 계약 상세내용\n\n가) 품목 : YH14618\n계약상대방\n스파인바이오파마(Spine Biopharma, LLC, 미국)\n"
         "대상지역\n전 세계(대한민국 제외)\n계약기간\n계약체결일: 2018.07.26\n총계약금액\nUS$218,150,000, 로열티는 별도\n개발진행경과\n미국 임상 3상 진행중\n\n"
         "다. 기타 계약\n\n가) 품목 : 마스크\n계약상대방\n유한킴벌리\n대상지역\n국내\n계약기간\n2017.04.07 ~ 2027.04.06\n\n"
         "6-2. 연구개발 활동\n\n가. 연구개발활동의 개요\n당사는 신약을 개발합니다.\n")

# 알테오젠 꼴 — 머리 칸 뒤 각주 칸 '(주1)', 금액 열마다 해외(US$ mil.) · 국내(백만원) 하위 칸, 상대방 칸 이어짐 '(주3)(스위스)'
ALTEO = ("II. 사업의 내용\n\n7. 경영상의 주요계약 등\n\n가. 주요계약\n\n(1) 라이선스아웃 계약\n\n"
         "품목\n계약상대방\n대상지역\n계약체결일\n계약종료일\n총 계약금액\n(주1)\n총수취금액\n(주2)\n진행단계\n"
         "해외(US$ mil.)\n국내(백만원)\n해외(US$ mil.)\n국내(백만원)\n\n"
         "허셉틴 바이오시밀러\nQiLu 제약 (중국)\n중국\n2017.03.29\n제품출시후10년\n5.0\n(로열티별도)\n-\n5.0\n-\n중국 시판\n\n"
         "재조합 히알루로니다제\nMSD\n(주3)(스위스)\n전세계\n2020.06.24\n계약금액 수취 완료\n4,317.0\n(주1)\n-\n111.3\n-\n임상3상 완료(글로벌)\n\n"
         "(주1) 총 계약금액은 계약 상대방이 개발한 품목의 수에 따라 달라질 수 있습니다.\n\n8. 연구개발활동\n\n가. 연구개발활동의 개요\n")


def test_table_footnotes_and_detail_blocks():
    f = C.fact_contract(YUHAN, "", "2025-12")
    rows = {(r["party"].split("(")[0], r["d0"]): r for r in f["rows"]}
    assert set(rows) == {("스파인바이오파마", "2018-07-26"), ("얀센 바이오테크", "2018-11-03"), ("유한킴벌리", "2017-04-07")}   # 상세 블록의 같은 계약은 한 번
    j = rows[("얀센 바이오테크", "2018-11-03")]
    assert j["kind"] == "out" and j["item"].startswith("렉라자") and j["tot"]["v"] == 950e6 and j["recv"]["ccy"] == "USD" and j["recv"]["v"] == 270e6
    assert j["rank"] == 8 and not j["term"]               # 표 아래 '- 상기 길리어드 … 해지' 주석은 마지막 줄 진행단계가 아니다
    k = rows[("유한킴벌리", "2017-04-07")]
    assert k["item"] == "마스크" and k["kind"] == "other"   # 상세 블록의 '대상지역' · '국내' 가 품목 · 상대방이 되지 않는다
    assert not any(r["party"] in ("국내", "전 세계(대한민국 제외)") for r in f["rows"])


def test_header_marks_and_foreign_sub_columns():
    f = C.fact_contract(ALTEO, "", "2024-12")
    q, m = f["rows"]
    assert (q["party"], q["tot"]["ccy"], q["tot"]["v"], q["recv"]["v"], q["rank"]) == ("QiLu 제약 (중국)", "USD", 5e6, 5e6, 8)
    assert m["party"] == "MSD (주3)(스위스)" and m["item"] == "재조합 히알루로니다제"      # 괄호 토막은 상대방 칸의 이어짐
    assert (m["tot"]["v"], m["recv"]["v"], m["end"]) == (4317e6, 111.3e6, "계약금액 수취 완료")


def test_money_parts_totals_and_units():
    kai = ("1) 선급금 : $8,000,000 (약 114억 원)2) 개발 마일스톤 : 최대 $111,000,000 (약 1,584억원) - 임상 1상 개시 시점까지 최대 $11,000,000 "
           "(약 157억원)3) 판매 마일스톤 : 최대 $625,000,000 (약 8,921억원) - 판매 마일스톤 단계별 지급(순매출 $40억 달성 시 최대 $625,000,000 지급)"
           "4) 로열티 : 순매출액의 5~10%")
    assert C.money(kai)["v"] == 744e6                     # 부분마다 첫 금액만(아래 세부 금액 · 괄호 속 '$40억' 은 안 더한다)
    assert C.money("전체 계약 규모는 최대 $87,750,000 (약 1,259억원)이며, 지급금액은 변동될 수 있음")["v"] == 87.75e6
    mix = C.money("① 플랫폼 기술 접근료 : 10억원 ② 개발 마일스톤 : 최대 $230,000,000 ③ 판매 마일스톤 : 최대 $100,000,000 ④ 로열티 : 2~3%")
    assert mix["ccy"] == "USD" and abs(mix["won"] - (1e9 + 330e6 * 1400)) < 1   # 통화가 섞이면 원화로 더한다
    assert C.money("총 계약금액 : US$ 1,040,000,000 (반환의무 없는 계약금 US$ 40,000,000 포함)")["v"] == 1.04e9
    assert C.money("\\8,000,000,000") == {"ccy": "KRW", "v": 8e9, "won": 8e9, "und": False}
    assert C.money("비공개")["und"] and C.money("-") is None and C.money("4,750") is None   # 단위를 모르는 맨 숫자는 금액이 아니다
    assert C.money("4,750", {"KRW": 1e8})["v"] == 4.75e11
    assert C.money("USD 2,000,000", {"USD": 1e6})["v"] == 2e6   # 이미 큰 외화 숫자에는 단위 줄 배수를 또 곱하지 않는다
    assert C.money("243,504 (USD180,000,000)")["ccy"] == "USD"  # 원화 환산이 아니라 외화가 정체


def test_signing_dates():
    assert C.d0_of("계약체결일 : 2022.03.07계약종료일 : 영구") == ("2022-03-07", "d")
    assert C.d0_of("2017년 5월 17일부터 10년간") == ("2017-05-17", "d")
    assert C.d0_of("2023년 10월 WHO 허가 승인") == (None, None)       # 날짜로 시작하는 글은 체결일 칸이 아니다
    assert C.d0_of("2019.11.29 (변경계약 체결일 2021.3.23)") == ("2019-11-29", "d")
    assert C.d0_of("'23.03") == ("2023-03", "m")


def test_blocks_none_and_end():
    none = "II. 사업의 내용\n\n6. 주요계약 및 연구개발활동\n\n가. 경영상의 주요계약\n해당사항 없습니다.\n\n나. 연구개발활동\n1. 계약상대방 없는 글\n"
    f = C.fact_contract(none, "", "2025-12")
    assert f == {"rows": [], "none": True, "n": 0}
    assert C.fact_contract("II. 사업의 내용\n\n1. 사업의 개요\n본문\n", "", "2025-12") is None   # 블록이 없으면 그 해는 견주지 않는다
    split = "6. 주요계약 및 연구개발활동\n\n가. 경\n영\n상\n의 주요계약\n해당사항 없습니다.\n\n나. 연구개발활동\n"
    assert C.con_blocks(C.lines_of(split))                  # 칸 안에서 끊긴 머리('가. 경' / '영' / '상' / '의 주요계약')


# ── 견주기 ─────────────────────────────────────────────────────────────────────────────────────────
def usd(v):
    return {"ccy": "USD", "v": v, "won": v * C.FX_GRADE["USD"], "und": False}


def krw(v):
    return {"ccy": "KRW", "v": v, "won": v, "und": False}


UND = {"ccy": None, "v": None, "won": None, "und": True}


def _row(party, d0, tot=None, recv=None, kind="out", item="", end="", stage="", sec="사업의 내용"):
    return {"kind": kind, "ent": "", "party": party, "item": item, "d0": d0, "prec": "d" if len(d0) == 10 else "m", "end": end, "tot": tot,
            "recv": recv, "stage": stage, "rank": C.stage_rank(stage), "term": bool(C.TERM_RE.search(stage)), "content": "", "sec": sec, "hi": party}


def _rep(stamp, rows, none=False):
    cnt = {}
    for r in rows:
        if r["prec"] == "d":
            cnt[r["d0"]] = cnt.get(r["d0"], 0) + 1
    for r in rows:
        al = C._aliases(r)
        if r["prec"] == "d" and cnt[r["d0"]] == 1:
            al.add("d|%s" % r["d0"])
        r["k"] = sorted(al)
    return {"rcept": stamp.replace("-", "") + "15000001", "stamp": stamp, "label": "사업보고서" if stamp.endswith("12") else "분기보고서",
            "facts": {"contract": {"rows": rows, "none": none and not rows, "n": len(rows)}}}


def _titles(reps, i, basis=None):
    return {it["title"]: it for it, j, how in C.changes(reps, i, basis)}


def test_new_contracts_floor_flicker_and_grades():
    basis = {"rev": 1e12, "op": 1e11}
    old = _row("Sanofi", "2022-12-29", usd(1.0e8))
    flick = _row("카카오엔터", "2025-07-10", krw(4.3e11), kind="other")
    reps = [_rep("2025-06", [old, flick]),
            _rep("2025-09", [old]),                                        # 깜빡 빠짐
            _rep("2025-12", [old, flick,
                             _row("MedImmune Ltd. (영국)", "2025-10-15", usd(3.0e8)),               # 4,200억 ÷ 1조 = 42% 중요
                             _row("MedImmune, LLC (미국)", "2025-10-15", usd(2.0e8)),               # 같은 날 다른 금액 = 다른 계약
                             _row("HEM파마", "2023-11-22", krw(1e9), kind="other"),                 # 늦게 실린 옛 계약
                             _row("Sandoz", "2025-11-03", UND),                                     # 비공개 기술 수출 = 보통
                             _row("바이오미", "2025-11-20", krw(3e9), kind="other"),               # 0.3% = 작음 묶음
                             _row("에피바이오텍", "2025-11-21", None, kind="in")])]                # 금액 없는 기술 도입 = 작음 묶음
    ch = _titles(reps, 2, basis)
    assert ch["새 주요계약 · MedImmune Ltd. (영국)"]["grade"] == "중요" and round(ch["새 주요계약 · MedImmune Ltd. (영국)"]["p_rev"], 1) == 42.0
    assert ch["새 주요계약 · MedImmune, LLC (미국)"]["grade"] == "중요"
    assert ch["새 주요계약 · Sandoz"]["grade"] == "보통"
    small = ch["새 주요계약 2건(작은 것)"]
    assert small["grade"] == "작음" and "바이오미" in small["detail"] and "에피바이오텍" in small["detail"]
    assert not any("HEM파마" in t or "카카오엔터" in t or "Sanofi" in t for t in ch)
    assert all(it["fact"] == "contract" and it["cat"] == "계약" for it in ch.values())


def test_partner_none_layout_guard_and_fuzzy_dates():
    reps = [_rep("2025-06", [], none=True),
            _rep("2025-09", [_row("A사", "2025-05-02", krw(5e10), kind="other"), _row("B사", "2025-08-11", krw(5e10), kind="other")])]
    assert list(_titles(reps, 1)) == ["새 주요계약 · B사"]     # 짝이 '없음' 이면 짝 시점 뒤에 맺은 것만
    many = [_row("C%02d" % n, "2025-11-%02d" % (n + 1), krw(1e10), kind="other") for n in range(10)]
    reps = [_rep("2025-09", [_row("Z", "2020-01-01", krw(1e10))] * 1), _rep("2025-12", [_row("Z", "2020-01-01", krw(1e10))] + many)]
    assert _titles(reps, 1) == {}                              # 새 줄이 max(8, 절반) 넘게 — 표 꼴이 바뀐 것
    reps = [_rep("2024-06", [_row("Sandoz (주4)(스위스)", "2024-07-30", UND)]), _rep("2024-09", [_row("Sandoz(스위스)", "2024-07-29", UND)])]
    assert _titles(reps, 1) == {}                              # 보고서마다 하루 다르게 적은 같은 계약


def test_termination_receipt_and_stage():
    basis = {"rev": 2.1e12, "op": 6e10}
    a = [_row("베링거", "2019-07-01", usd(8.7e8), end="-"), _row("얀센", "2018-11-03", usd(9.5e8), recv=usd(2.1e8), stage="임상 3상"),
         _row("지아이", "2020-07-01", krw(1.4e12), recv=krw(2e10), kind="in", stage="임상 1상 진행중"),
         _row("제이인츠", "2023-05-30", krw(4.3e11), kind="in", stage="비임상"),
         _row("길리어드", "2019-01-06", usd(7.85e8), stage="임상 2상"), _row("워랜텍", "2017-12-28", None, kind="other", end="-"),
         _row("삼성바이오", "2020-01-02", krw(1e11), kind="sales", end="-")]
    b = [_row("베링거", "2019-07-01", usd(8.7e8), end="2025.06.11"), _row("얀센", "2018-11-03", usd(9.5e8), recv=usd(2.7e8), stage="NDA 제출"),
         _row("지아이", "2020-07-01", krw(1.4e12), recv=usd(2e7), kind="in", stage="임상 2상 진행중"),
         _row("제이인츠", "2023-05-30", krw(4.3e11), kind="in", stage="비임상 - 미기재 내용(계약종료일, 계약금액 등)은 대외비"),
         _row("길리어드", "2019-01-06", usd(7.85e8), stage="계약 종료(2024.10) 과제 내부 개발"), _row("워랜텍", "2017-12-28", None, kind="other", end="2025.05.28"),
         _row("삼성바이오", "2020-01-02", krw(1e11), kind="sales", end="2030.12.31")]
    reps = [_rep("2025-06", a), _rep("2025-12", b)]
    ch = _titles(reps, 1, basis)
    assert ch["계약 해지 · 종료 · 베링거"]["grade"] == "중요"           # 기술 수출 해지 — 금액 ÷ 매출 58%
    assert ch["계약 해지 · 종료 · 길리어드"]["grade"] == "중요"
    assert ch["계약 해지 · 종료 · 워랜텍"]["grade"] == "작음"           # 그 밖의 계약
    assert "계약 해지 · 종료 · 삼성바이오" not in ch and "계약 해지 · 종료 · 제이인츠" not in ch   # 앞날 종료일 · '계약종료일' 글
    assert ch["받은 · 낸 계약금 늘어남 · 얀센"]["grade"] == "중요"       # $60M ≈ 840억 — 영업이익의 140%
    assert "받은 · 낸 계약금 늘어남 · 지아이" not in ch                  # 통화가 바뀐 줄은 견주지 않는다
    assert ch["개발 단계 · 얀센"]["grade"] == "보통" and ch["개발 단계 · 지아이"]["grade"] == "작음"
    reps.append(_rep("2026-03", [dict(r) for r in b]))
    assert not any(t.startswith("계약 해지") for t in _titles(reps, 2, basis))   # 이미 올린 해지는 다음 보고서에 다시 안 올린다


def test_ambiguous_pairs_give_no_items():
    a = [_row("MSD", "2020-06-24", usd(4.317e9), recv=usd(6e7)), _row("MSD", "2020-06-24", usd(4.317e9), recv=usd(8e6), kind="sales")]
    b = [_row("MSD", "2020-06-24", usd(4.317e9), recv=usd(1.2e8))]
    assert _titles([_rep("2024-12", a), _rep("2025-12", b)], 1) == {}   # 짝이 둘(같은 날 · 같은 금액, 두 표) — 줄 순서로 짝짓지 않는다
    assert list(_titles([_rep("2024-12", a[:1]), _rep("2025-12", b)], 1)) == ["받은 · 낸 계약금 늘어남 · MSD"]


def test_verification_regressions_parse():
    # 원문 대조 검증(80건)이 짚은 꼴 — 금액 · 단위 · 머리 칸 · 블록
    assert C.money("계약금: 280억원 (가치평가금액(132,405백만원)의 30%(39,721백만원)를 초과할 수 없음)")["v"] == 280e8   # 가장 큰 것 아닌 첫 금액(현대바이오)
    assert C.money("전체 계약 규모는 최대 7,125억이며 1) 선급금: 30억원 2) 개발 마일스톤: 최대 395억원")["v"] == 7125e8     # '원' 없는 억(셀트리온 머스트바이오)
    assert C.money("\\150,000", {"KRW": 1e6})["v"] == 1.5e11                 # '\' 원 기호 + 백만원 단위(SK)
    assert C.unit_ctx("(단위 : 1,000 USD)") == {"USD": 1000.0}                # 유바이오로직스
    assert C.unit_ctx("(원화단위 : 백만원, USD : 백만불)") == {"KRW": 1e6, "USD": 1e6}   # 이수화학
    assert C.money("USD 1.0", C.unit_ctx("(원화단위 : 백만원, USD : 백만불)"))["v"] == 1e6
    assert C._con_col("총계약금") == "total" and C._con_col("총수취금액") == "recv"         # 끊긴 머리 '총' / '계약금'(올릭스)
    assert C.money("영업기밀에 해당되므로 기재하지 않습니다")["und"]                      # 오스코텍
    assert C._won_s(1.44e8) == "1.44억원" and C._won_s(1.5e8) == "1.5억원"              # 1억원 · 2억원으로 반올림하지 않는다
    assert C.d0_of("2024.01 ~ 2026.12(최초계약: 2012.02)") == ("2012-02", "m")       # 갱신 계약의 체결일은 최초계약(SP삼화)
    assert C._bad_name("-7.72%") and C._bad_name("경영상의 주요계약 등■ 철강 부문") and not C._bad_name("Southern XP")
    ref = ("5. 위험관리 및 파생거래\n\n자세한 내용은 II. 사업의 내용 - 6. 주요계약 및 연구개발활동- 6-1 주요 계약을 참고하시기 바랍니다.\n\n"
           "거래상대방\n계약금액\n계약일\n만기일\n\nMUFG\n\\150,000\n2022.11.23\n2025.11.24\n")
    assert C.con_blocks(C.lines_of(ref)) == []                                # 참조 문장은 블록 머리가 아니다(SK 파생거래 절)
    kakao = ("II. 사업의 내용\n\n7. 경영상의 주요계약 등\n\n(단위 : 백만원)\n\n해당법인\n계약상대방\n구분\n계약의 목적 및 내용\n계약일자\n계약금액\n\n"
             "(주)카카오게임즈\n(주)크래프톤\n주식 매매\n타법인 주식매매 계약 체결(\n(주)넵튠 보통주)\n2025-04-29\n164,969\n\n8. 연구개발활동\n")
    r = C.fact_contract(kakao, "", "2025-06")["rows"][0]
    assert (r["party"], r["d0"], r["tot"]["v"]) == ("(주)크래프톤", "2025-04-29", 164969e6)   # 안 닫힌 괄호 칸은 칸 안 줄바꿈(카카오)


def test_verification_regressions_changes():
    # 갱신(옛 줄이 빠지고 같은 상대방 · 같은 내용이 새 날짜로) · 짝이 이미 적은 해지 · 환산 출렁임 · 반 단계 · 스무 배 뜀
    a = [_row("고려아연㈜", "2024-01-01", None, kind="other", item="원재료 매입"), _row("Michelin", "2025-01", None, kind="sales", item="공급계약(S/C)"),
         _row("베링거", "2019-07-01", usd(8.7e8), end="-", stage="임상 1상 - 해지 관련 후속 논의중"), _row("TOPMUNNITY", "2018-10-01", None, recv=krw(1.347e9)),
         _row("HELM AG", "2020-01-01", None, recv=usd(1)), _row("강스템", "2021-01-01", None, stage="임상1/2a상 IND승인")]
    b = [_row("고려아연㈜", "2024-07-01", None, kind="other", item="원재료 매입"), _row("Michelin", "2026-01", None, kind="sales", item="공급계약(S/C)"),
         _row("베링거", "2019-07-01", usd(8.7e8), end="2025.06.11", stage="-"), _row("TOPMUNNITY", "2018-10-01", None, recv=krw(1.389e9)),
         _row("HELM AG", "2020-01-01", None, recv=usd(1e6)), _row("강스템", "2021-01-01", None, stage="국내 임상1/2a상 진행 중"),
         _row("Hyosung USA Inc.", "2025-12", None, kind="other", item="무역 사업 일체 양도")]
    ch = _titles([_rep("2025-09", a), _rep("2025-12", b)], 1, {"rev": 1e12, "op": 1e11})
    assert list(ch) == ["새 주요계약 1건(작은 것)"] and ch["새 주요계약 1건(작은 것)"]["detail"] == "Hyosung USA Inc."


def test_wired_into_report_facts():
    F = M.extract({"사업의 내용": YUHAN}, "2025-12")
    assert len(F["contract"]["rows"]) == 3
    jun = YUHAN.replace("US$270,000,000", "US$210,000,000")
    reps = [{"rcept": "20250814000001", "stamp": "2025-06", "label": "반기보고서", "facts": M.extract({"사업의 내용": jun}, "2025-06")},
            {"rcept": "20260312000001", "stamp": "2025-12", "label": "사업보고서", "facts": F}]
    ch = M.compare(reps, lambda rc: {"rev": 2.1e12, "op": 6e10})[1]
    got = [x for x in ch if x["fact"] == "contract"]
    assert [x["title"] for x in got] == ["받은 · 낸 계약금 늘어남 · 얀센 바이오테크(Janssen Biotech, Inc.)"] and got[0]["vs"]["stamp"] == "2025-06"
    assert M.FACTS["contract"]["cat"] == "계약" and any("주요계약" in x[1] for x in M.RULES_LOG) and M.READ_V >= 4
