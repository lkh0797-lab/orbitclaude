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
    assert F["capa"] == {"렌즈 콘택트렌즈": {"v": 100000.0, "raw": "100,000", "line": F["capa"]["렌즈 콘택트렌즈"]["line"]}}
    assert F["util"]["렌즈 콘택트렌즈"]["v"] == 80.0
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
    assert list(v["capa"]) == ["CE TV"] and v["capa"]["CE TV"]["v"] == 41425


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
