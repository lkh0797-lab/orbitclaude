# -*- coding: utf-8 -*-
"""보고서사실.py(순수) — 표에서 사실 읽기 · 시점순 비교 · 등급 · 궤적. 원문 꼴은 수집기(strip_markup)가 푼 그대로(칸 = 한 줄, 빈 줄 = 행 경계)를 흉내 낸다."""
import os
import sys
import importlib.util as ilu

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
_sp = ilu.spec_from_file_location("보고서사실_시험", os.path.join(BASE, "보고서사실.py"))
M = ilu.module_from_spec(_sp)
_sp.loader.exec_module(M)


def viii(ceo="김대표", inside=("이사내",), emp=1000):
    rows = ["%s\n남\n1965.03\n사장\n사내이사\n상근\n대표이사\n前) 다른회사 대표이사\n1,000\n-\n본인\n5년\n2027.03.20" % ceo]
    for nm in inside:
        rows.append("%s\n남\n1970.05\n전무\n사내이사\n상근\n경영지원\n서울대 경영\n-\n-\n-\n3년\n2027.03.20" % nm)
    rows.append("박사외\n여\n1968.11\n이사\n사외이사\n비상근\n사외이사\n교수\n-\n-\n-\n2년\n2027.03.20")
    return ("VIII. 임원 및 직원 등에 관한 사항\n\n1. 임원 및 직원 등의 현황\n\n가. 등기임원\n\n(기준일 :\n2025년 12월 31일\n)\n(단위 : 주)\n\n"
            "성명\n성별\n출생년월\n직위\n등기임원여부\n상근여부\n담당업무\n주요경력\n소유주식수\n최대주주와의관계\n재직기간\n임기만료일\n\n의결권있는 주식\n의결권없는 주식\n\n"
            + "\n\n".join(rows) +
            "\n\n나. 미등기임원 현황\n\n성명\n성별\n출생년월\n직위\n상근여부\n담당업무\n\n최미등\n남\n1975.01\n상무\n상근\n영업\n\n"
            "바. 직원 등의 현황\n\n(단위 : 백만원)\n\n직원\n소속 외근로자\n비고\n\n사업부문\n성별\n직 원 수\n평 균근속연수\n연간급여총 액\n1인평균급여액\n\n"
            "기간의 정함이없는 근로자\n기간제근로자\n합 계\n\n전체\n(단시간근로자)\n전체\n(단시간근로자)\n\n"
            "제조\n남\n800\n-\n20\n-\n820\n8.5\n-\n-\n\n합 계\n%s\n3\n50\n-\n%s\n8.1\n60,000\n60\n-\n" % ("{:,}".format(emp - 50), "{:,}".format(emp)))


def vii(name="㈜대주주", self1=30.00, total1=35.00):
    return ("VII. 주주에 관한 사항\n\n1. 최대주주 및 특수관계인의 주식소유 현황\n\n(단위 : 주, %%)\n\n성 명\n관 계\n주식의종류\n소유주식수 및 지분율\n비고\n\n기 초\n기 말\n\n주식수\n지분율\n주식수\n지분율\n\n"
            "%s\n최대주주 본인\n보통주\n3,000,000\n30.00\n3,000,000\n%.2f\n-\n\n김친척\n최대주주의 특수관계인\n보통주\n500,000\n5.00\n500,000\n5.00\n-\n\n"
            "계\n보통주\n3,500,000\n35.00\n3,500,000\n%.2f\n-\n" % (name, self1, total1))


def one(shares=10000000, merger="해당사항 없습니다.", purpose2="미영위", extra_purpose="", charter_extra=""):
    return ("I. 회사의 개요\n\n2. 회사의 연혁\n\n마. 합병 등에 관한 사항\n%s\n\n바. 회사의 업종 또는 주된 사업의 변화공시대상기간 중 해당사항 없습니다.\n\n"
            "3. 자본금 변동사항\n\n(단위 : 원, 주)\n\n종류\n구분\n제10기말\n제9기말\n\n보통주\n발행주식총수\n%s\n10,000,000\n\n액면금액\n500\n500\n\n"
            "5. 정관에 관한 사항\n\n가. 정관 이력\n\n정관변경일\n해당주총명\n주요변경사항\n변경이유\n\n2024.03.20\n제 9기\n정기주주총회\n- 전자증권 조문 정비\n- 상법 개정 반영\n%s\n\n"
            "나. 사업 목적\n[사업목적 현황]\n\n구 분\n사업목적\n사업영위 여부\n\n1\n콘택트렌즈 제조 및 판매업\n영위\n\n2\n의료기기 제조업\n%s\n%s"
            % (merger, "{:,}".format(shares), charter_extra, purpose2, extra_purpose))


def two(rnd=3000, capa=100000, util="80.0%", capex_extra=""):
    return ("II. 사업의 내용\n\n3. 원재료 및 생산설비\n\n다. 생산능력, 생산실적, 가동률\n(생산능력)\n\n(단위 : 천개)\n\n부 문\n품 목\n제10기\n제9기\n\n렌즈\n콘택트렌즈\n%s\n90,000\n\n"
            "(가동률)\n\n(단위 : 천개)\n\n부 문\n품 목\n제10기\n\n생산능력 대수\n실제 생산 대수\n가동률\n\n렌즈\n콘택트렌즈\n100,000\n80,000\n%s\n\n"
            "아. 설비의 신설ㆍ매입 계획 등\n\n1) 진행중인 투자\n\n(단위 : 백만원)\n\n사 업부 문\n회사명\n투자 내용\n투 자기 간\n투자대상자 산\n투자효과\n총투자액\n기투자액(당기분)\n향 후투자액\n비고\n\n"
            "렌즈\n㈜시험회사\n평택 2공장 증설\n'25.01~'26.12\n건물 外\n생산능력확충\n20,000\n5,000(5,000)\n15,000\n-\n%s\n\n"
            "6. 주요계약 및 연구개발활동\n\n나. 연구개발활동의 개요 및 연구개발비용\n\n[연구개발비용]\n(단위 : 백만원, %%)\n\n과 목\n제10기\n제9기\n\n연구개발비용 계\n%s\n2,500\n\n"
            "연구개발비 / 매출액 비율\n[연구개발비용 총계÷당기매출액×100]\n\n%s\n2.5%%\n"
            % ("{:,}".format(capa), util, capex_extra, "{:,}".format(rnd), ("%.1f%%" % (rnd / 1000.0))))


def nine(unlisted=2):
    return "IX. 계열회사 등에 관한 사항\n\n1. 계열회사의 현황\n\n가. 기업집단에 소속된 회사(요약)\n\n(단위 : 사)\n\n기업집단의 명칭\n계열회사의 수\n\n상장\n비상장\n계\n\n시험\n1\n%d\n%d\n" % (unlisted, 1 + unlisted)


def xi(extra=""):
    return ("XI. 그 밖에 투자자 보호를 위하여 필요한 사항\n\n3. 제재 등과 관련된 사항\n\n가. 수사ㆍ사법기관의 제재현황\n\n[요약]\n\n일자\n제재기관\n대상자\n처벌 또는조치 내용\n금전적제재금액\n횡령ㆍ배임등 금액\n근거 법령\n\n"
            "2024.05.01\n공정거래위원회\n당사\n과징금\n500백만원\n-\n공정거래법\n%s\n\n4. 작성기준일 이후 발생한 주요사항\n해당사항 없습니다.\n" % extra)


def four(newbiz="해당사항 없습니다."):
    return "IV. 이사의 경영진단 및 분석의견\n\n3. 재무상태 및 영업실적\n\n다. 신규 사업 및 중단 사업\n\n%s\n\n라. 조직의 변경\n\n해당사항 없습니다.\n" % newbiz


def texts(**kw):
    return {"임원 및 직원 등에 관한 사항": kw.get("viii", viii()), "주주에 관한 사항": kw.get("vii", vii()), "회사의 개요": kw.get("one", one()),
            "사업의 내용": kw.get("two", two()), "계열회사 등에 관한 사항": kw.get("nine", nine()),
            "그 밖에 투자자 보호를 위하여 필요한 사항": kw.get("xi", xi()), "이사의 경영진단 및 분석의견": kw.get("four", four())}


# ── 칸 · 머리 ───────────────────────────────────────────────────────────────────────────────────
def test_numcell_rejects_dates_and_reads_signs_units():
    assert M.numcell("2025.07.26") is None and M.numcell("제57기") is None and M.numcell("2019년") is None and M.numcell("'25.02~'27.12") is None
    assert M.numcell("△14,423")["v"] == -14423 and M.numcell("(1,000)")["v"] == -1000
    assert M.numcell("78.8%") == {"v": 78.8, "pct": True, "suf": "%", "raw": "78.8%"}
    assert M.numcell("380대")["v"] == 380 and M.numcell("28,797(28,797)") is None and M.numcell("-") is None


def test_money_and_units():
    assert M.money_won("과태료 126,794천원") == 126794000 and M.money_won("0.8백만원") == 800000 and M.money_won("USD 11.8M") is None
    assert M.money_won("시정명령, 법인고발 및과징금 6,699,000,000원") == 6699000000
    assert M.unit_mul("(단위 : 백만원, %)") == 1e6 and M.unit_mul("(단위 : 백만 달러)") is None and M.unit_mul("(단위 : 천개)") is None


def test_lines_of_joins_split_headings_but_not_table_cells():
    L = M.lines_of("라.\n미등기임원 현황\n\n마\n. 합병 등에 관한 사항\n\n1\n콘택트렌즈 제조\n남\n1960.12")
    assert L[0] == "라. 미등기임원 현황" and "마. 합병 등에 관한 사항" in L
    assert "1" in L and "콘택트렌즈 제조" in L and "남" in L           # 표 칸 '1' · '남' 은 잇지 않는다
    assert M.head_level("가. 등기임원") == 2 and M.head_level("3. 자본금 변동사항") == 1 and M.head_level("(가동률)") == 3 and M.head_level("[연구개발비용]") == 3
    assert M.head_level("(단위 : 주)") is None and M.head_level("당사는 2021년 12월 중 기존의 CE부문과 IM부문을 DX부문으로 통합하였으며, 무선사업부의 명칭을 바꿨다 " * 2) is None


# ── 읽기 ───────────────────────────────────────────────────────────────────────────────────────
def test_extract_reads_all_fact_kinds():
    F = M.extract(texts())
    assert F["emp"]["v"] == 1000 and F["emp"]["raw"] == "1,000"
    ex = F["exec"]
    assert ex["n"] == 3 and ex["ceo"] == ["김대표"] and {r["name"]: r["reg"] for r in ex["rows"]} == {"김대표": "사내", "이사내": "사내", "박사외": "사외"}
    assert "최미등" not in {r["name"] for r in ex["rows"]}                                  # 미등기임원 표는 안 읽는다
    assert F["owner"] == {"name": "㈜대주주", "nkey": "대주주", "self": 30.0, "self0": 30.0, "total": 35.0, "total0": 35.0, "shares": 3000000.0, "line": F["owner"]["line"]}
    assert F["shares"]["v"] == 10000000
    assert F["rnd"]["v"] == 3000 * 1e6 and F["rnd"]["ratio"] == 3.0 and F["rnd"]["periods"] == ["제10기", "제9기"]
    c = F["capa"]["렌즈·콘택트렌즈"]                                      # 키 = 줄의 라벨들(병합으로 빠진 앞 칸은 앞 줄에서 이어받음), 띄어쓰기 없이
    assert list(F["capa"]) == ["렌즈·콘택트렌즈"] and (c["v"], c["raw"], c["name"], c["part"]) == (100000.0, "100,000", "렌즈 콘택트렌즈", False)
    assert F["util"]["렌즈·콘택트렌즈"]["v"] == 80.0 and F["rnd"]["part"] is False
    assert [r["key"] for r in F["capex"]["rows"]] == ["평택 2공장 증설"] and F["capex"]["rows"][0]["won"] == 20000 * 1e6
    assert F["affil"] == {"v": 3, "listed": 1, "unlisted": 2, "raw": "3", "line": F["affil"]["line"]}
    assert [(r["no"], r["status"]) for r in F["purpose"]["rows"]] == [(1, "영위"), (2, "미영위")]
    assert F["charter"]["rows"][0]["date"] == "2024.03.20" and "전자증권" in F["charter"]["rows"][0]["text"]
    s = F["sanction"]["rows"][0]
    assert s["date"] == "2024.05.01" and s["org"] == "공정거래위원회" and s["won"] == 500e6 and s["heavy"]
    assert F["txt"]["newbiz"]["none"] and F["txt"]["merger"]["none"] and F["txt"]["bizchange"]["none"]


def test_stub_and_missing_sections_give_no_facts():
    F = M.extract({"회사의 개요": "회사의 개요는 기업공시서식 작성기준에 따라 분기보고서에 기재하지 않습니다.(반기ㆍ사업보고서에 기재 예정)", "주주에 관한 사항": ""})
    assert F == {}
    assert M.extract({}) == {}


def test_old_format_exec_without_gender_column_and_mixed_registered():
    t = ("가. 임원의 현황\n\n성명\n출생년월\n직위\n등기임원\n여부\n상근\n여부\n담당\n업무\n주요경력\n\n노시철\n\n1954.04\n\n대표이사\n\n등기임원\n상근\n경영\n총괄\n\n- ㈜인터로조 대표이사\n\n"
         "권태종\n1952.03\n고문\n미등기임원\n상근\n자문\n- 전 OO\n\n이웅영\n남\n1969.03\n이사\n등기임원\n상근\n경영지원\n- 한화\n")
    ex = M.fact_exec(t)
    assert [r["name"] for r in ex["rows"]] == ["노시철", "이웅영"] and ex["ceo"] == ["노시철"]


def test_prose_numbers_are_not_capacity_rows():
    t = "다. 생산능력, 생산실적, 가동률\n(생산능력)\n부 문\n품 목\n제51기\n제50기\n\nCE\nTV\n41,425\n40,000\n\n019년 기준 16.1억대 수준이었으며, TFT-LCD는 11.\n2\n억대, OLED는 4.\n8\n"
    v = M.fact_prod(t)
    assert list(v["capa"]) == ["CE·TV"] and v["capa"]["CE·TV"]["v"] == 41425 and v["capa"]["CE·TV"]["name"] == "CE TV"


# ── 비교 ───────────────────────────────────────────────────────────────────────────────────────
def _reps():
    A = {"rcept": "20250320000001", "stamp": "2024-12", "label": "사업보고서",
         "facts": M.extract(texts(two=two(rnd=2000, capa=60000, util="95.0%")))}
    B = {"rcept": "20250814000001", "stamp": "2025-06", "label": "반기보고서",
         "facts": M.extract({"임원 및 직원 등에 관한 사항": viii(emp=1000), "주주에 관한 사항": vii(), "사업의 내용": two(rnd=1500, capa=50000, util="90.0%")})}
    C = {"rcept": "20260318000001", "stamp": "2025-12", "label": "사업보고서",
         "facts": M.extract(texts(viii=viii(ceo="김새대표", inside=(), emp=1150), vii=vii(self1=28.0, total1=33.0),
                                  one=one(shares=9000000, merger="2025년 중 당사는 ㈜안경나라 지분을 인수하였습니다.", purpose2="영위",
                                          extra_purpose="\n\n3\n안경 유통업\n영위", charter_extra="\n\n2025.03.25\n제 10기\n정기주주총회\n- 분기배당 도입"),
                                  two=two(rnd=3000, capa=100000, util="80.0%", capex_extra="\n\n미국 공장 신축\n'26.01~'27.12\n토지, 건물\n신규투자\n80,000\n-\n80,000\n-"),
                                  nine=nine(unlisted=5),
                                  xi=xi(extra="\n\n2025.10.01\n환경부\n당사\n과태료\n2백만원\n-\n환경법\n\n2025.11.15\n검찰청\n당사\n기소 및 과징금\n5,000백만원\n-\n형법"),
                                  four=four("2025년 하반기 스마트렌즈 사업을 시작하였습니다.")))}
    return [A, B, C]


def test_compare_pairs_stock_with_previous_and_flow_with_year_ago():
    reps = _reps()
    basis = lambda rcept: {"rev": 1e11, "op": 1e10}
    ch = M.compare(reps, basis)
    assert ch[0] == []                                                                  # 첫 보고서는 견줄 것이 없다
    assert [(x["title"], x["grade"]) for x in ch[1]] == []                             # 반기: 직전과 같은 값, 전년 동기 반기 없음 → 변화 없음
    C = {x["title"]: x for x in ch[2]}
    assert C["대표이사"]["grade"] == "중요" and C["대표이사"]["detail"] == "김대표 → 김새대표" and C["대표이사"]["vs"]["stamp"] == "2025-06"
    assert C["사내이사 퇴임"]["grade"] == "보통" and C["사내이사 퇴임"]["detail"] == "이사내(전무)"
    assert C["직원 수"]["detail"] == "1,000명 → 1,150명 (+15.0%)" and C["직원 수"]["grade"] == "보통" and C["직원 수"]["hi"] == "1,150"
    assert C["최대주주 본인 지분율"]["detail"] == "30% → 28% (-2.0%p)" and C["최대주주 본인 지분율"]["grade"] == "보통"
    assert C["최대주주 측(특수관계인 포함) 지분율"]["grade"] == "보통"
    assert C["발행주식총수(보통주)"]["detail"] == "10,000,000주 → 9,000,000주 (-10.0%)" and C["발행주식총수(보통주)"]["grade"] == "중요"
    # 흐름 꼴은 같은 종류 전년 동기(2024-12 사업보고서)와 — 반기(2025-06)와는 견주지 않는다
    assert C["연구개발비(전년 동기 대비)"]["vs"] == {"rcept": "20250320000001", "stamp": "2024-12", "label": "사업보고서", "how": "전년 동기"}
    assert C["연구개발비(전년 동기 대비)"]["detail"] == "20억원 → 30억원 (+50.0%)" and C["연구개발비(전년 동기 대비)"]["grade"] == "중요"
    assert C["연구개발비 ÷ 매출"]["detail"] == "2% → 3% (+1.0%p)"
    assert C["생산능력 · 렌즈 콘택트렌즈"]["detail"] == "60,000 → 100,000 (+66.7%)" and C["생산능력 · 렌즈 콘택트렌즈"]["grade"] == "중요"
    assert C["가동률 · 렌즈 콘택트렌즈"]["detail"] == "95% → 80% (-15.0%p)" and C["가동률 · 렌즈 콘택트렌즈"]["grade"] == "보통"
    assert C["투자 새로 적힘 · 미국 공장 신축"]["detail"] == "총투자액 800억원 (매출 80.0%)" and C["투자 새로 적힘 · 미국 공장 신축"]["grade"] == "중요"
    assert "투자 새로 적힘 · 평택 2공장 증설" not in C                                   # 앞 보고서에 있던 줄
    assert C["계열회사 수"]["detail"] == "3 → 6 (+3)" and C["계열회사 수"]["grade"] == "보통"
    assert C["사업목적 추가"]["detail"] == "안경 유통업" and C["사업목적 영위 시작"]["detail"] == "의료기기 제조업"
    assert C["정관 변경 2025.03.25"]["grade"] == "작음" and "분기배당" in C["정관 변경 2025.03.25"]["detail"]
    assert C["제재 2025.10.01 환경부"]["grade"] == "작음" and C["제재 2025.11.15 검찰청"]["grade"] == "중요"
    assert "제재 2024.05.01 공정거래위원회" not in C                                        # 앞 보고서에 있던 줄
    assert C["합병 · 분할 · 영업 양수도"]["grade"] == "보통" and "안경나라" in C["합병 · 분할 · 영업 양수도"]["detail"]
    assert C["신규 사업 · 중단 사업"]["grade"] == "보통" and C["신규 사업 · 중단 사업"]["sec"] == "이사의 경영진단 및 분석의견"
    assert [x["grade"] for x in ch[2]] == sorted([x["grade"] for x in ch[2]], key=lambda g: {"중요": 0, "보통": 1, "작음": 2}[g])
    assert all("id" in x and x["cat"] and x["kind"] in ("num", "row", "txt") for x in ch[2])


def test_no_change_when_fact_missing_on_either_side_or_ceo_unknown():
    reps = _reps()
    reps[2]["facts"].pop("owner")                                   # 이번 보고서에 최대주주 표가 없다 → 지분 변화 없음
    reps[1]["facts"]["exec"]["ceo"] = []                            # 반기 표가 대표이사 표시를 빼먹음 → 2024-12 의 대표이사와 견준다
    ch = M.compare(reps)
    C = {x["title"]: x for x in ch[2]}
    assert not any(t.startswith("최대주주") for t in C)
    assert C["대표이사"]["vs"]["stamp"] == "2024-12" and C["대표이사"]["detail"] == "김대표 → 김새대표"
    # 대표이사를 못 읽은 보고서 자체에는 '— → 누구' 같은 거짓 교체가 없다
    assert not any(x["title"] == "대표이사" for x in ch[1])
    # 크기 기준이 없으면 금액 있는 줄은 보통
    assert C["제재 2025.11.15 검찰청"]["grade"] == "보통" and C["투자 새로 적힘 · 미국 공장 신축"]["grade"] == "보통"


def test_below_threshold_is_not_a_change_and_company_name_forms_are_equal():
    reps = _reps()
    reps[2]["facts"]["emp"]["v"] = 1050                               # +5% < 10%
    reps[2]["facts"]["owner"]["name"] = "대주주(주)"                   # ㈜대주주 와 같은 회사
    ch = M.compare(reps)
    C = {x["title"]: x for x in ch[2]}
    assert "직원 수" not in C and "최대주주 변경" not in C
    assert M.corp_key("HD현대(주)") == M.corp_key("HD현대㈜") == M.corp_key("HD현대 주식회사")


def test_tracks_and_rules_hash_and_no_generated_verdict_words():
    reps = _reps()
    tr = M.tracks(reps, 8)
    names = [t["name"] for t in tr]
    assert names[:3] == ["직원 수", "등기임원 수", "대표이사"] and "가동률 · 렌즈 콘택트렌즈" in names and "계열회사 수" in names
    emp = next(t for t in tr if t["key"] == "emp")
    assert [c["v"] for c in emp["cells"]] == [1000, 1000, 1150] and [c["rcept"] for c in emp["cells"]] == [r["rcept"] for r in reps]
    assert len(M.rules_hash()) == 12 and M.rules_hash() == M.rules_hash() and M.FROZEN == "20261028" and M.RULES_LOG[0][0] == "20261028"
    banned = ("오른다", "내린다", "좋다", "나쁘다", "매수", "매도", "바닥", "기대", "호재", "악재", "추천")
    for items in M.compare(reps):
        for x in items:
            assert not any(b in (x["title"] + x["detail"]) for b in banned), x
    assert all(v["mode"] in ("stock", "flow") and v["cat"] for v in M.FACTS.values())


# ── 2026-10-28 리뷰 회귀 — 실제 보고서에서 잘못 읽던 꼴들 ────────────────────────────────────────────────
def test_owner_reads_first_table_only():
    nested = ("\n\n4) (주)부산롯데호텔의 최대주주 및 특수관계인의 주식소유 현황\n\n성 명\n관 계\n주식의종류\n소유주식수 및 지분율\n비고\n\n"
              "일본(주)롯데홀딩스\n최대주주\n보통주\n11,375,000\n46.62\n11,375,000\n46.62\n-\n")
    v = M.fact_owner(vii(name="(주)부산롯데호텔", self1=2.76, total1=11.14) + nested)          # BNK 2019-09 — 최대주주의 최대주주 표를 더하던 것
    assert v["name"] == "(주)부산롯데호텔" and v["self"] == 2.76 and v["total"] == 11.14
    later = ("\n\n(기준일 :\n2023년 03월 16일\n)\n\n성 명\n관 계\n주식의종류\n\n류진\n본인\n보통주\n100\n34.72\n100\n36.15\n-\n\n"
             "계\n보통주\n100\n44.98\n100\n46.41\n-\n")
    assert M.fact_owner(vii(name="류진", self1=34.72, total1=44.98) + later)["self"] == 34.72    # 풍산홀딩스 2022-12 — 보고기간 뒤 기준일 표


def test_emp_total_by_identity_and_tenure_forms():
    base = "바. 직원 등의 현황\n\n(단위 : 백만원)\n\n직원\n소속 외근로자\n비고\n\n"
    assert M.fact_emp(base + "합 계\n2,862\n-\n73\n-\n2,935\n18년 4개월\n200,000\n68\n-\n")["v"] == 2935     # 하이트진로 — 정규직 2,862 를 읽던 것
    assert M.fact_emp(base + "합 계\n2,931\n-\n106\n-\n3,037\n18년 2개월\n-\n")["v"] == 3037
    assert M.fact_emp(base + "합 계\n3,215\n161\n16\n3,392\n-\n")["v"] == 3392                              # 옛 꼴: 앞 칸들의 합 = 합계
    assert M.fact_emp(base + "합 계\n629\n-\n58\n30\n687\n4년 4개월\n")["v"] == 687                           # GST — 1000 미만이라 비던 것
    assert M.fact_emp(base + "합 계\n104,605\n422\n652\n2\n105,257\n12.1\n9,000,000\n87\n-\n")["v"] == 105257


def test_rnd_ignores_headcount_and_contract_totals_and_unit_mix():
    t = ("6. 주요계약 및 연구개발활동\n\n가. 경영상의 주요계약\n\n(단위 : 백만원)\n\n계약상대방\n금액\n\nStraumann\n1,000\n\n합계\n1,125\n\n"
         "나. 연구개발활동\n\n(2) 연구개발 담당조직\n\n(단위 : 명)\n\n구분\n박사\n석사\n\n연구소\n6\n10\n\n합계\n6\n10\n\n"
         "(3) 연구개발 비용\n\n(단위 : 백만원)\n\n과 목\n제10기\n제9기\n\n원재료비\n100\n90\n\n연구개발비용 합계\n14,591\n12,000\n\n"
         "연구개발비 / 매출액 비율\n434.1%\n300.0%\n\n7. 기타 참고사항\n")
    v = M.fact_rnd(t)                                                   # 압타바이오 · 나이벡 — 담당조직 인원 · 계약 합계를 연구개발비로 읽던 것
    assert v["v"] == 14591e6 and v["ratio"] == 434.1
    t2 = "6. 주요계약 및 연구개발활동\n\n연구개발 담당조직\n\n(단위 : 명)\n\n구분\n인원\n\n연구소\n3\n\n합계\n3\n\n7. 기타 참고사항\n"
    assert M.fact_rnd(t2) is None                                       # 단위가 '명' — 돈이 아니다
    t3 = "6. 주요계약 및 연구개발활동\n\n[연구개발비용]\n(단위 : 천원)\n\n과 목\n제20기 3분기\n제19기\n\n연구개발비용 계\n7,159,591,378\n9,091,400\n\n7. 기타\n"
    assert M.fact_rnd(t3) is None                                       # GST 2019-09 — 당기만 원으로 적어 7.2조원이 되던 것


def test_capex_row_without_a_name_is_dropped():
    t = ("아. 설비의 신설ㆍ매입 계획 등\n\n(단위 : 백만원)\n\n사 업부 문\n회사명\n투자 내용\n투 자기 간\n총투자액\n\n"
         "렌즈\n㈜시험회사\n철심 자동적층 투자 外\n'21'01~'23.12\n11,880\n\n'19.\n21\n\n7. 기타\n")
    assert [r["key"] for r in M.fact_capex(t)["rows"]] == ["철심 자동적층 투자 外"]       # HD 2021 — 기간 칸이 이름이 되어 매번 '새 줄'


def test_purpose_joins_cells_split_inside_a_row():
    a = ("나. 사업 목적\n[사업목적 현황]\n\n구 분\n사업목적\n사업영위 여부\n\n55\n신ㆍ재생에너지\n관련 사업(발전사업\n, 신ㆍ재생에너지 제품 제조)\n영위\n\n"
         "56\n전기 판매업\n미영위\n")
    b = ("나. 사업 목적\n[사업목적 현황]\n\n구 분\n사업목적\n사업영위 여부\n\n55\n신ㆍ재생에너지 관련 사업(발전사업, 신ㆍ재생에너지 제품 제조)\n영위\n\n"
         "56\n전기 판매업\n미영위\n")
    A, B = M.fact_purpose(a), M.fact_purpose(b)                         # HD 2024-06 · 2024-12 — 같은 줄이 추가 · 삭제로 뒤바뀌던 것
    assert [r["key"] for r in A["rows"]] == [r["key"] for r in B["rows"]] and [r["status"] for r in A["rows"]] == ["영위", "미영위"]


def test_sanction_block_survives_numbered_sub_heading_and_org_is_not_glued():
    t = ("3. 제재 등과 관련된 사항\n\n1. 제재현황\n\n가. 수사ㆍ사법기관의 제재현황\n\n일자\n제재기관\n대상자\n처벌 또는 조치내용\n\n"
         "2020.05.28\n대법원\n부산은행\n벌금\n\n2021.02.02\n금융위원회\n당사\n과태료\n12백만원\n\n4. 작성기준일 이후 발생한 주요사항\n해당사항 없습니다.\n")
    v = M.fact_sanction(t)                                              # BNK — 하위 '1. 제재현황' 에서 블록이 끊기던 것 · '대법원부산은행'
    assert [(r["date"], r["org"]) for r in v["rows"]] == [("2020.05.28", "대법원"), ("2021.02.02", "금융위원회")]


def test_exec_non_executive_director_and_spaced_auditor_are_not_inside_directors():
    t = ("가. 등기임원\n\n성명\n성별\n출생년월\n직위\n등기임원여부\n상근여부\n담당업무\n\n"
         "김회장\n남\n1950.01\n회장\n사내이사\n상근\n대표이사\n\n안비상\n남\n1960.01\n비상임이사\n기타비상무이사\n비상근\n이사회 구성원\n\n"
         "강감사\n남\n1962.03\n감 사\n감 사\n상근\n감사업무\n")
    ex = M.fact_exec(t)                                                 # BNK 2022-03 · GST — 기타비상무이사 · '감 사' 가 사내이사로
    assert {r["name"]: r["reg"] for r in ex["rows"]} == {"김회장": "사내", "안비상": "기타", "강감사": "감사"} and ex["ceo"] == ["김회장"]


def test_stock_partner_must_be_within_max_gap():
    reps = [{"rcept": "1", "stamp": "2012-12", "label": "사업보고서", "facts": {"emp": {"v": 267, "raw": "267"}}},
            {"rcept": "2", "stamp": "2021-12", "label": "사업보고서", "facts": {}},
            {"rcept": "3", "stamp": "2022-09", "label": "분기보고서", "facts": {"emp": {"v": 711, "raw": "711"}}}]
    assert M.compare(reps)[2] == [] and M.MAX_GAP == 15 and M.months_between("2021-09", "2022-12") == 15


def test_txt_skips_editor_residue_and_table_cells():
    t = ("3. 최대주주 변동현황\n\n◆click◆『최대주주 변동내역』 삽입\n11011#*_최대주주변동내역.dsl\n\n변동일\n최대주주명\n2016.01.23\n롯데제과\n36,943,812\n")
    v = M.fact_txt(t, r"최대주주\s*변동\s*현황")
    assert v["none"] and v["sents"] == []


def test_capacity_keys_carry_the_group_and_skip_basis_or_unit_changes():
    t = ("다. 생산능력\n\n(단위 : 대)\n\n사업부문\n주요 품목\n사업소\n제 5 기\n제 4 기\n\n전기전자\n부 문\n전력변압기\n현대일렉트릭앤\n에너지시스템(주)\n360대\n360대\n\n"
         "고압차단기\n800BAY\n800 BAY\n\n고압차단기\n현대중공(중국)\n전기유한공사\n3,620Bay\n3,400Bay\n\n라. 생산실적\n")
    v = M.fact_prod(t)                                                  # HD — 같은 제품명이 회사마다 있어도 키가 갈린다('(2)' 순번 대신 앞 칸 이어받기)
    assert set(v["capa"]) == {"전력변압기·현대일렉트릭앤·에너지시스템(주)", "전력변압기·현대일렉트릭앤·고압차단기", "고압차단기·현대중공(중국)·전기유한공사"}
    assert v["capa"]["전력변압기·현대일렉트릭앤·고압차단기"]["name"] == "고압차단기"
    t2 = ("(가) 생산능력\n\n(단위 : ㎘)\n\n사업부문\n품목\n사업소\n제73기\n제72기\n\n맥주제조\n맥주\n강원공장\n104,125\n416,500\n\n전주공장\n97,705\n390,820\n\n"
          "맥주부문 합계\n201,830\n807,320\n\n(나) 평균가동시간\n")
    v2 = M.fact_prod(t2)                                                # 하이트진로 — 사업소가 줄마다 바뀌고 품목이 병합, 합계 줄은 버린다
    assert {k: x["name"] for k, x in v2["capa"].items()} == {"맥주제조·맥주·강원공장": "맥주제조 맥주 강원공장", "맥주제조·맥주·전주공장": "맥주 전주공장"}
    assert M.clean_label("디 지 털 콕핏") == "디지털 콕핏" and M.clean_label("TV, 모니터 등") == "TV, 모니터 등" and M.clean_label("사 업부 문") == "사업부문"
    part = lambda v, p: {"capa": {"x": {"v": v, "raw": str(v), "name": "x", "part": p}}}
    reps = [{"rcept": "1", "stamp": "2020-06", "label": "반기보고서", "facts": part(3600, False)},
            {"rcept": "2", "stamp": "2021-06", "label": "반기보고서", "facts": part(1800, True)},     # 연간 → 반기 누적으로 기준이 바뀜
            {"rcept": "3", "stamp": "2022-06", "label": "반기보고서", "facts": part(462503956, True)}]  # 단위가 바뀜(삼성 2022-03)
    ch = M.compare(reps)
    assert ch[1] == [] and ch[2] == []


def test_split_numbers_owner_name_and_share_split_note():
    assert "370,362,093" in M.lines_of("메모리\n\n370,362,\n093\n\n1,230,287,\n321\n")                 # 쉼표에서 끊긴 숫자
    t = vii(name="SK스퀘어", self1=20.07, total1=20.08).replace("SK스퀘어\n최대주주 본인", "SK스퀘어\n㈜\n\n최대주주 본인")
    assert M.fact_owner(t)["name"] == "SK스퀘어㈜"                                                  # SK하이닉스 2024-09 — '㈜' 만 이름으로 읽던 것
    reps = [{"rcept": "1", "stamp": "2018-03", "label": "분기보고서", "facts": {"shares": {"v": 128386494, "raw": "128,386,494"}}},
            {"rcept": "2", "stamp": "2018-06", "label": "반기보고서", "facts": {"shares": {"v": 6419324700, "raw": "6,419,324,700"}}}]
    it = M.compare(reps)[1][0]
    assert it["grade"] == "중요" and it["detail"].endswith("정확히 50배 — 액면분할일 수 있다")


def test_affiliate_count_needs_both_count_and_percent():
    mk = lambda a, b: [{"rcept": "1", "stamp": "2024-12", "label": "사업보고서", "facts": {"affil": {"v": a, "raw": str(a)}}},
                       {"rcept": "2", "stamp": "2025-06", "label": "반기보고서", "facts": {"affil": {"v": b, "raw": str(b)}}}]
    assert M.compare(mk(850, 833))[1] == []                                    # SK 그룹 −17곳(−2%) — 그룹 전체 수의 흔한 움직임
    assert M.compare(mk(813, 751))[1][0]["grade"] == "보통"                    # −62곳(−7.6%)
    assert M.compare(mk(3, 6))[1][0]["grade"] == "보통"                        # +3곳(+100%) — 개수는 보통 문턱
    assert M.compare(mk(10, 16))[1][0]["grade"] == "중요"


# ── 수주 계약 목록 · 원재료 매입처(2026-10-28 사용자 "수주 계약 목록이랑 원재료 매입처 표도 읽게") ─────────────────────
MAT_HD = ("II. 사업의 내용\n\n3. 원재료 및 생산설비\n\n가. 주요 원재료 등의 현황\n\n(단위 : 백만원)\n\n"
          "사업부문\n회사명\n매입유형\n품 목\n구체적용도\n매 입 액(비 율)\n주 요 매 입 처\n\n"
          "전기전자부 문\n시험㈜,Test Co.,Ltd.\n원재료\n전 장\n변압기 제작 등\n846,480(32.6%)\nTest China Co., Ltd, MASCHINENFABRIK GMBH, 럭스코, (주)한빛 外\n\n"
          "철 의 장\n〃\n890,856(34.4%)\n(주)삼동, 티씨머티리얼즈(주) 外\n\n"
          "기 타\n〃\n569,670(22.0%)\n\n"
          "합 계\n2,593,717(100.0%)\n\n※ 지배기업 기준입니다.\n\n"
          "나. 주요 원재료 등의 가격변동추이\n\n(단위 : 원/TON)\n\n품 목\n2025년\n2024년\n\n강판\n1,000\n900\n")


def test_material_table_items_share_and_suppliers():
    m = M.fact_mat(MAT_HD)                                   # HD — 금액(비율) 한 칸 · '〃' 용도 · 매입처 없는 기타 · 합계 줄 · 가격 표(원/TON)는 안 읽는다
    got = {r["item"]: (r["seg"], r["pct"], r["amt"], r["sup"]) for r in m["rows"]}
    assert set(got) == {"전장", "철의장", "기타"} and m["has_sup"] and m["has_pct"]
    assert got["전장"] == ("전기전자부문", 32.6, 846480e6, ["Test China Co. Ltd", "MASCHINENFABRIK GMBH", "럭스코", "(주)한빛"])
    assert got["철의장"][1:] == (34.4, 890856e6, ["(주)삼동", "티씨머티리얼즈(주)"]) and got["기타"][3] == []
    am = ("가. 주요 원재료\n\n(단위 : 백만원 )\n\n사업 부문\n매입 유형\n품 목\n구체적용도\n매입액\n비율\n비 고\n\n"
          "화장품사업부문\n원재료\nGLYCERINE 등\n화장품 원료\n100,279\n16.0%\n\n(주)욱성물산, 한국알콜산업(주),\n\n(주)현대바이오랜드 등\n\n"
          "부재료\n용기,캡 등\n보조재\n205,523\n32.8%\n(주)오타종패키징, (주)장업시스템 등\n\n소 계\n378,506\n60.5%\n-\n")
    g = {r["item"]: r for r in M.fact_mat(am)["rows"]}       # 아모레퍼시픽 — 칸 안 줄바꿈(빈 줄)으로 끊긴 매입처는 앞 행의 것 · '부재료' 는 유형 칸
    assert g["GLYCERINE 등"]["sup"] == ["(주)욱성물산", "한국알콜산업(주)", "(주)현대바이오랜드"]
    assert g["용기,캡 등"]["seg"] == "화장품사업부문" and g["용기,캡 등"]["pct"] == 32.8 and set(g) == {"GLYCERINE 등", "용기,캡 등"}
    lo = ("(1) 주요 원재료 등의 현황\n\n(단위 : 백만원)\n\n사업구분\n매입유형\n품목\n대상 회사\n구체적 용도\n주요 매입처\n매입처와 회사와의 특수한 관계여부\n"
          "2025년(당기)\n2024년(전기)\n2023년(전전기)\n\n매입액\n비중(%)\n매입액\n비중(%)\n매입액\n비중(%)\n\n"
          "기초화학\n원재료\nNaphtha\n시험케미칼(주)\n에틸렌 등\nGS Caltex, HD현대오일뱅크 등\n해당 없음\n5,015,052\n50.8\n4,786,068\n46.2\n5,549,723\n55.3\n\n"
          "Mixed Xylene\n시험케미칼(주)\nBTX 등\nITOCHU 등\n해당 없음\n841,950\n8.5\n854,225\n8.2\n1,139,889\n11.4\n\n"
          "소 계\n9,875,364\n100.0\n10,362,098\n100.0\n10,035,545\n100.0\n")
    g = {r["item"]: r for r in M.fact_mat(lo)["rows"]}       # 롯데케미칼 — 기간 열 셋(당기 · 전기 · 전전기) 중 당기, 매입처는 숫자 앞 열
    assert (g["Naphtha"]["pct"], g["Naphtha"]["amt"], g["Naphtha"]["sup"], g["Naphtha"]["seg"]) == (50.8, 5015052e6, ["GS Caltex", "HD현대오일뱅크"], "기초화학")
    assert (g["Mixed Xylene"]["pct"], g["Mixed Xylene"]["sup"]) == (8.5, ["ITOCHU"])
    price = "가. 주요 원재료 현황\n\n(단위 : 원, Kg당, %)\n\n품 목\n제9기\n제8기\n\n유지류\n2,388\n2,163\n"
    assert M.fact_mat(price) is None                          # 단가 표는 매입 표가 아니다


ORD_LIST = ("4. 매출 및 수주상황\n\n가. 매출실적\n\n(단위 : 억원)\n\n사업구분\n제27기\n제26기\n\n철도\n100\n90\n\n"
            "나. 진행률적용 수주 상황\n\n(단위 :백만원)\n\n품목\n수주일자\n납기\n수주총액\n기납품액\n수주잔고\n\n수량\n금액\n수량\n금액\n수량\n금액\n\n"
            "철도A\n2016-01-21\n*2\n-\n426,648\n-\n283,892\n-\n142,756\n\n"
            "철도BG\n2025-02-26\n2031-12-31\n-\n1,269,914\n-\n28,811\n-\n1,241,103\n\n"
            "* 연결기준 수주상황입니다.\n\n5. 위험관리 및 파생거래\n")


def test_order_contract_list_and_not_lists():
    o = M.fact_order(ORD_LIST, "", stamp="2025-12")        # 현대로템 — 수량 · 금액 하위 칸, 납기 칸의 '*2', 매출 표는 수주 표가 아니다
    assert [(d["name"], d["date"], d["amt"], d["bal"]) for d in o["deals"]] == [("철도A", "2016-01-21", 426648e6, 142756e6),
                                                                               ("철도BG", "2025-02-26", 1269914e6, 1241103e6)]
    summ = ("4. 매출 및 수주상황\n\n다. 수주상황\n\n(단위 : 백만원)\n\n품목\n수주일자\n납기\n수주총액\n기납품액\n수주잔고\n\n"
            "철도사업\n2017.03.31\n-\n4,700,000\n1,000,000\n3,700,000\n\n방산사업\n2017.03.31\n-\n846,100\n100,000\n746,100\n\n"
            "합 계\n5,546,100\n1,100,000\n4,446,100\n")
    s = M.fact_order(summ, "", stamp="2017-03")           # 행마다 같은 보고서 말일 = 기준일 — 계약 목록이 아니다(현대로템 2017)
    assert s["deals"] == [] and s["total"]["v"] == 4446100e6 and s["total"]["verified"] and s["total"]["hi"] == "4,446,100"   # 합계는 수주.py 값(검산 일치)
    du = ("4. 매출 및 수주상황\n\n다. 수주상황\n\n(1) 당해년도 체결된 주요 수주 상황\n\n(단위 : 억원)\n\n프로젝트\n계약시기\n발주처\n계약금액\n\n"
          "Qatar Peaking Unit\n2월\nQEWC\n2,907\n\nRumah #1 IPP (주1)\n3월\nRemal Energy Company\n11,283\n\n※ 상기 내용은 계약 서명 기준입니다.\n")
    d = {x["name"]: x for x in M.fact_order(du, "", stamp="2025-03")["deals"]}    # 두산에너빌리티 — 해 없는 '2월' 은 보고서 해
    assert (d["Qatar Peaking Unit"]["date"], d["Qatar Peaking Unit"]["party"], d["Qatar Peaking Unit"]["amt"]) == ("2025-02", "QEWC", 2907e8)
    assert d["Rumah #1 IPP (주1)"]["amt"] == 11283e8
    one_row = ("4. 매출 및 수주상황\n\n(5) 수주상황\n\n(단위 : 백만원)\n\n품목\n수주일자\n납기\n수주총액\n기납품액\n수주잔고\n\n"
               "변압기 등\n2025년 1월 1일부터2025년 12월 31일까지\n주3)\n565,974\n501,946\n448,807\n\n(주1)\n수주총액은 2025년 중 신규수주한 금액의 합계입니다.\n")
    rows = M._ord_rows(*(lambda L: (lambda cs: (cs, M._tables(cs, 0, len(cs), M._ord_col, M.ORD_NUMT)[0], "2025"))(M.cells(L, 0, len(L))))(M.lines_of(one_row)))[0]
    assert len(rows) == 1 and rows[0]["bal"] == 448807 and not M.fact_order(one_row, "", "2025-12")["deals"]   # 납기 칸 '주3)' 는 표 끝이 아니다(산일전기)
    dt = ("4. 수주상황(상세)\n\n☞ 본문 위치로 이동\n\n(단위 : 백만원)\n\n공사명\n계약일(공사착공일)\n완공예정일\n기본도급액\n완성공사액\n계약잔액\n\n"
          "블랑써밋74사업\n2023년 12월\n2028년 11월\n1,686,757\n31,856\n1,654,901\n\n서면써밋사업\n2025년 12월\n2030년 12월\n1,516,216\n87,878\n1,428,338\n")
    x = M.fact_order("", dt, "2025-12")["deals"]           # 대우건설 — 상세표의 계약 목록
    assert [(d["name"], d["date"], d["sec"]) for d in x] == [("블랑써밋74사업", "2023-12", "상세표"), ("서면써밋사업", "2025-12", "상세표")]


def _o(stamp, deals=(), total=None):
    return {"rcept": stamp.replace("-", "") + "15000001", "stamp": stamp, "label": "사업보고서" if stamp.endswith("12") else "분기보고서",
            "facts": {"order": {"total": total, "deals": [dict({"key": "%s|%s" % (n, (dt_ or "")[:7]), "name": n, "party": "", "date": dt_, "amt": a,
                                                                   "bal": a, "sec": "사업의 내용", "won": True, "cur": None}) for n, dt_, a in deals]}}}


def test_new_contracts_backlog_and_size_grades():
    rev = {"rev": 5e12, "op": 4e11}
    reps = [_o("2024-12", [("철도A", "2016-01-21", 4.2e11), ("투르크메니스탄 비료", "2024-11", 9.5e11)],
               {"v": 1.0e13, "method": "표·합계", "verified": True, "hi": "10,000,000"}),
            _o("2025-03", [("철도A", "2016-01-21", 4.2e11), ("철도BG", "2025-02-26", 1.27e12), ("철도Z", "2019-01-10", 3e11),
                           ("철도AA", "2016-01-21", 4.2e11), ("철도BH", "2025-03-02", 1e11), ("TURKMENISTAN FERTILIZER", "2024-11", 1.0e12)],
               {"v": 1.5e13, "method": "표·합계", "verified": True, "hi": "15,000,000"})]
    reps[1]["facts"]["order"]["deals"] = [d for d in reps[1]["facts"]["order"]["deals"] if d["name"] != "철도A"]   # 철도A → 철도AA(같은 금액) = 이름만 바뀜
    ch = {x["title"]: x for x in M.compare(reps, lambda rc: rev)[1]}
    assert ch["새 수주 계약 · 철도BG"]["grade"] == "중요" and ch["새 수주 계약 · 철도BG"]["p_rev"] == 25.4    # TTM 매출의 25.4%
    assert "새 수주 계약 · 철도Z" not in ch and "새 수주 계약 · 철도AA" not in ch            # 옛 계약일(목록에 늦게 실림) · 이름만 바뀐 줄
    assert "새 수주 계약 · TURKMENISTAN FERTILIZER" not in ch                               # 같은 계약월 · 금액 10% 안 — 이름만 영문으로(대우건설)
    assert ch["새 수주 계약 1건(작은 것)"]["detail"].startswith("철도BH")                   # 매출 2% — 작은 것은 한 줄
    b = ch["수주잔고"]
    assert b["grade"] == "중요" and b["detail"].startswith("10.0조원 → 15.0조원 (+50.0%)") and b["hi"] == "15,000,000" and b["p_rev"] == 100.0
    reps[1]["facts"]["order"]["total"]["verified"] = False                                  # 검산 안 된 값과는 안 견준다
    assert "수주잔고" not in {x["title"] for x in M.compare(reps, lambda rc: rev)[1]}
    reps[1]["facts"]["order"]["total"].update(verified=True, method="문장")                 # 읽는 방식이 바뀌면 범위가 다르다
    assert "수주잔고" not in {x["title"] for x in M.compare(reps, lambda rc: rev)[1]}
    small = [_o("2024-12", [], {"v": 3e11, "method": "표·합계", "verified": True}), _o("2025-03", [], {"v": 4e11, "method": "표·합계", "verified": True})]
    assert M.compare(small, lambda rc: {"rev": 1e13})[1] == []                              # +33% 지만 변화폭이 매출의 1% — 출렁임
    assert M.compare(small)[1][0]["grade"] == "중요"                                         # 매출 기준이 없으면 % 만
    tr = [t for t in M.tracks(reps) if t["key"] == "order"][0]           # 궤적은 가장 최근 값과 같은 방식으로 읽은 값만(최근 = 문장 → 표 값은 빈 칸)
    assert tr["name"] == "수주잔고 · 문장" and [c["v"] for c in tr["cells"]] == [None, 1.5e13]


def _m(stamp, rows, has_pct=True):
    return {"rcept": stamp.replace("-", "") + "15000001", "stamp": stamp, "label": "사업보고서" if stamp.endswith("12") else "분기보고서",
            "facts": {"mat": {"rows": [{"key": "부문·" + i, "ikey": i, "item": i, "seg": "부문", "amt": None, "raw": str(p), "pct": p, "sup": list(s),
                                        "sup_raw": ", ".join(s)} for i, p, s in rows], "n": len(rows), "has_sup": True, "has_pct": has_pct, "won": True, "cur": None}}}


def test_material_new_suppliers_items_and_share_changes():
    reps = [_m("2024-03", [("전장", 33.0, ["(주)태양전기", "티씨머티리얼즈(주)"]), ("강판", 11.0, ["(주)포스코"])]),
            _m("2024-12", [("전장", 33.0, ["(주)태양전기", "티씨머티리얼즈(주)"]), ("강판", 11.0, ["(주)포스코"]), ("케이블", 2.0, ["가온전선"])]),
            _m("2025-03", [("전장", 45.6, ["LG에너지솔루션", "(주)태양전기", "㈜티씨머티얼즈"]), ("강판", 11.0, ["(주)포스코(특수관계인)", "삼양철강"]),
                           ("케이블", 2.0, ["가온전선"]), ("구리", 12.0, ["LS전선"])])]
    ch = {x["title"]: x for x in M.compare(reps)[2]}
    s = ch["새 매입처 · 전장"]
    assert s["grade"] == "보통" and s["detail"].startswith("LG에너지솔루션 · 품목 비율 45.6%")       # 맨 앞(주 매입처) · 품목 비율 20% 이상
    assert "티씨머티얼즈" not in s["detail"]                                                       # 한두 글자 오타는 새 이름이 아니다
    k = ch["새 매입처 · 강판"]
    assert k["grade"] == "작음" and k["after"] == "삼양철강"                                       # '(특수관계인)' 덧말은 떼고 견준다 · 비율 11% 는 작음
    assert ch["새 원재료 품목 · 구리"]["grade"] == "보통" and "LS전선" in ch["새 원재료 품목 · 구리"]["detail"]
    assert "새 매입처 · 구리" not in ch                                                            # 새 품목의 매입처는 따로 안 올린다
    assert ch["원재료 비율 · 전장"]["grade"] == "보통" and ch["원재료 비율 · 전장"]["vs"]["stamp"] == "2024-03"   # 비율은 같은 종류 전년 동기
    swap = [_m("2024-12", [("A", 30.0, ["갑"]), ("B", 30.0, ["을"]), ("C", 40.0, ["병"])]),
            _m("2025-12", [("가", 31.0, ["정"]), ("나", 25.0, ["무"]), ("다", 44.0, ["기"])])]
    assert not [x for x in M.compare(swap)[1] if x["title"].startswith("새 원재료 품목")]            # 품목이 거의 다 새것 — 표 꼴이 바뀐 해
    nopct = [_m("2024-12", [("A", None, ["갑"])], has_pct=False), _m("2025-12", [("A", None, ["갑"]), ("새것", None, ["을"])], has_pct=False)]
    assert M.compare(nopct)[1] == []                                                               # 비율 없는 표는 새 품목을 안 올린다


# ── 리뷰(2026-10-28, 988곳 × 최근 12 보고서 · 300곳 × 2015~19 훑기)가 실제 공시에서 재현한 꼴 ─────────────────────────
def test_review_order_list_traps():
    head = "4. 매출 및 수주상황\n\n다. 수주상황\n\n(단위 : 백만원)\n\n공사명\n발주처\n계약일\n완공예정일\n기본도급액\n완성공사액\n계약잔액\n\n"
    o = M.fact_order(head + "삼성서울병원 외 41개 현장\n삼성생명 외\n-\n-\n22,700,000\n1,000,000\n21,700,000\n\n"
                            "체코두코바니 원전\n한국수력원자력\n'25.06.17\n2036.12\n25,900,000\n100,000\n25,800,000\n\n"
                            "새만금 1공구\nLH\n24-12-18\n2027.06\n310,100\n10,000\n300,100\n", "", "2025-12")
    d = {x["name"]: x for x in o["deals"]}                 # 삼성물산 '외 41개 현장' 묶음 줄 · 한국전력 "'25.06.17" · HJ중공업 '24-12-18'
    assert set(d) == {"체코두코바니 원전", "새만금 1공구"} and d["체코두코바니 원전"]["date"] == "2025-06-17" and d["새만금 1공구"]["date"] == "2024-12-18"
    assert d["새만금 1공구"]["party"] == "LH"
    dt = ("4. 수주상황[상세]\n\n(단위 : 백만원)\n\n공사명\n계약일\n완공예정일\n기본도급액\n완성공사액\n계약잔액\n\n"
          "원당2차\n2026.02\n2029.12\n367,200\n-\n367,200\n\n신반포\n2025.11\n2029.10\n500,000\n1,000\n499,000\n")
    assert [x["name"] for x in M.fact_order("", dt, "2026-03")["deals"]] == ["원당2차", "신반포"]     # DL이앤씨 '수주상황[상세]' 머리
    swap = ("당사는 주문 생산이 아니어서 수주 상황은 따로 적지 않습니다.\n\n4. 파생상품\n\n가. 통화스왑\n\n(단위 : 백만원)\n\n계약상대방\n계약일\n만기일\n계약금액\n\n"
            "우리은행\n2019.03.02\n2020.03.02\n7,400\n\n하나은행\n2019.04.02\n2020.04.02\n5,000\n")
    assert M.fact_order(swap, "", "2019-06") is None        # '매출 및 수주상황' 머리가 없는 옛 보고서 — 수주 머리 아래 표가 아니면 안 읽는다(한솔아이원스)
    qty = ("4. 매출 및 수주상황\n\n다. 수주상황\n\n(단위 : 백만원)\n\n품목\n수주일자\n납기\n수주총액\n기납품액\n수주잔고\n\n수량\n금액\n수량\n금액\n수량\n금액\n\n"
           "양주시 공사\n2023-07-01\n2024-06-30\n55,700\n10,000\n45,700\n\n김포시 공사\n2023-08-01\n2024-07-31\n-\n30,000\n-\n5,000\n-\n25,000\n")
    q = {x["name"]: x for x in M.fact_order(qty, "", "2023-12")["deals"]}     # 수량 칸이 빈 행(금액만 셋) — 금액 자리에(농심홀딩스)
    assert q["양주시 공사"]["amt"] == 55700e6 and q["양주시 공사"]["bal"] == 45700e6 and q["김포시 공사"]["bal"] == 25000e6


def test_review_new_contract_matching():
    rev = {"rev": 2e12, "op": 2e11}
    a = _o("2024-06", [("Memory Tester", "2023-05-02", 5e11)])
    b = _o("2024-09", [("Memory Tester", "2023-05-02", 5e11), ("Memory Tester", "2024-08-20", 1.017e12)])
    ch = {x["title"]: x for x in M.compare([a, b], lambda rc: rev)[1]}
    assert ch["새 수주 계약 · Memory Tester"]["grade"] == "중요"          # 옛 같은 이름 줄이 아직 실려 있으면 새 줄을 가리지 않는다(와이씨 2024-09)
    a2 = _o("2024-06", [("Memory Tester", "2023-11-08", 7.6e10)])
    b2 = _o("2024-09", [("Memory Tester", "2024-07-28", 1.017e11)])         # 옛 줄은 끝나 빠졌지만 계약일이 여덟 달 떨어졌다 — 다른 계약
    assert [x["title"] for x in M.compare([a2, b2], lambda rc: rev)[1]] == ["새 수주 계약 · Memory Tester"]
    b3 = _o("2024-09", [("Memory Tester", "2023-12-20", 1.017e11)])         # 석 달 안 — 계약일 · 금액만 고쳐 적은 같은 계약
    assert M.compare([a2, b3], lambda rc: rev)[1] == []
    p = _o("2025-09", [("영동 1공구", "2025-03-02", 2e11)])
    p["facts"]["order"]["cellh"] = [M._cell_hash("체코두코바니 원전")]
    n = _o("2025-12", [("영동 1공구", "2025-03-02", 2e11), ("체코두코바니 원전", "2025-06-17", 2.59e13)])
    assert M.compare([p, n], lambda rc: rev)[1] == []                       # 짝 보고서 수주 블록에 이름 칸이 있었는데 못 읽은 줄 — 새 계약 아님(한국전력)
    assert M._dkey("신고리 #3,4 주설비") != M._dkey("신고리 #5,6 주설비")        # 숫자만 다른 계약은 다른 키


def test_review_purpose_key_missing_in_partner_and_long_supplier_lists():
    pr = lambda st, rows: {"rcept": st.replace("-", "") + "15000001", "stamp": st, "label": "사업보고서",
                           "facts": {"purpose": {"rows": [{"key": k, "text": k, "status": s, "no": n} for n, (k, s) in enumerate(rows, 1)], "n": len(rows)}}}
    reps = [pr("2023-12", [("가", "영위"), ("나", "미영위")]), pr("2024-12", [("가", "영위")]), pr("2025-12", [("가", "영위"), ("나", "영위")])]
    out = M.compare(reps)[2]                                 # '나' 는 앞선 보고서엔 있고 짝(직전)엔 없다 — KeyError 로 보고서 전체가 읽기 실패가 되던 것(필에너지 2024-03)
    assert all(x["kind"] != "err" for x in out)
    t = ("가. 주요 원재료 등의 현황\n\n(단위 : 백만원)\n\n사업부문\n품 목\n매입액\n비율\n주요 매입처\n\n"
         "식품\n원당\n100,000\n60.0%\n\n호주, 태국,\n\n브라질, 인도,\n\n우크라니아, 세르비아,\n\n불가리아 외\n\n"
         "밀\n50,000\n30.0%\n미국, 캐나다\n")
    g = {r["item"]: r for r in M.fact_mat(t)["rows"]}        # 쉼표로 이어지는 매입처 목록은 칸 수 제한 없이 앞 행의 것(삼양사 2019-06)
    assert set(g) == {"원당", "밀"} and g["원당"]["sup"][-1] == "불가리아" and len(g["원당"]["sup"]) == 7
