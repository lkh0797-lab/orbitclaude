# -*- coding: utf-8 -*-
"""실적발표추적 — 규칙 모듈(실적발표.py: 원문 읽기 · 판정 · 반응 · 예상치 고르기) · 수집기의 네트워크 없는 부분 · 서버 배선.
합성 자료만(DART · 네이버 호출 없음)."""
import datetime as dt
import json
import os
import sys
import importlib.util as ilu

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
_sp = ilu.spec_from_file_location("실적발표_시험", os.path.join(BASE, "실적발표.py"))
AN = ilu.module_from_spec(_sp)
_sp.loader.exec_module(AN)

_tp = ilu.spec_from_file_location("실적발표_수집_시험", os.path.join(BASE, "도구", "실적발표_수집.py"))
TOOL = ilu.module_from_spec(_tp)
_tp.loader.exec_module(TOOL)

_vp = ilu.spec_from_file_location("서버_실적발표_시험", os.path.join(BASE, "서버.py"))
SRV = ilu.module_from_spec(_vp)
_vp.loader.exec_module(SRV)


def _tr(*cells, span=None):
    tds = "".join('<td%s><span>%s</span></td>' % (' rowspan="2"' if (span and i == 0) else "", c) for i, c in enumerate(cells))
    return "<tr>%s</tr>" % tds


def _prelim_doc(unit="백만원", pre="", rev=("37,822", "30,068", "25.8", "-", "33,641", "12.4", "-"),
                op=("2,335", "3,483", "-33.0", "-", "4,808", "-51.4", "-"), ni=("2,742", "2,847", "-3.7", "-", "3,984", "-31.2", "-")):
    rows = [pre,
            _tr("실적기간"), _tr("당기실적", "2026-07-01", "~", "2026-09-30"), _tr("전기실적", "2026-04-01", "~", "2026-06-30"),
            _tr("전년동기실적", "2025-07-01", "~", "2025-09-30"), _tr("당기누계실적", "2026-01-01", "~", "2026-09-30"),
            _tr("※ 동 정보는 잠정치로서 향후 확정치와는 다를 수 있음."), _tr("1. 연결실적내용", "단위 : %s, %%" % unit),
            _tr("구분", "당기실적", "전기실적", "전기대비", "전년동기실적", "전년동기대비"),
            _tr("(26.3Q)", "(26.2Q)", "증감율(%)", "흑자적자전환여부", "(25.3Q)", "증감율(%)", "흑자적자전환여부"),
            _tr("매출액", "당해실적", *rev, span=True), _tr("누계실적", "114,230", "-", "-", "-", "106,207", "7.6", "-"),
            _tr("영업이익", "당해실적", *op, span=True), _tr("누계실적", "13,172", "-", "-", "-", "19,940", "-33.9", "-"),
            _tr("당기순이익", "당해실적", *ni, span=True), _tr("누계실적", "11,478", "-", "-", "-", "20,097", "-42.9", "-"),
            _tr("지배기업 소유주지분 순이익", "당해실적", *ni, span=True), _tr("누계실적", "-", "-", "-", "-", "-", "-", "-"),
            _tr("-", "-", "-", "-", "-", "-", "-", "-"), _tr("2. 정보제공내역", "정보제공자", "IR팀"), _tr("정보제공(예정)일자", "2026-11-03")]
    return "<html><head><style>.x td{color:red}</style><title>t</title></head><body><table><tbody>%s</tbody></table></body></html>" % "".join(rows)


# ---------------------------------------------------------------- 원문 읽기
def test_parse_prelim_reads_quarter_table_in_won():
    p = AN.parse_prelim(_prelim_doc())
    assert p["key"] == "202609" and p["months"] == 3 and p["unit"] == "백만원" and p["check"] == "ok" and not p["why"]
    v = p["vals"]
    assert v["매출액"]["cur"] == 37822e6 and v["매출액"]["base"] == 33641e6 and v["매출액"]["prev"] == 30068e6
    assert v["영업이익"]["cur"] == 2335e6 and v["영업이익"]["yoy"] == -51.4 and v["영업이익"]["cum"] == 13172e6
    assert v["지배순이익"]["cur"] == 2742e6 and v["당기순이익"]["cur"] == 2742e6


def test_parse_prelim_units_and_decimals():
    p = AN.parse_prelim(_prelim_doc(unit="조원", rev=("195.25", "171.50", "13.85", "-", "86.06", "126.88", "-"),
                                    op=("107.44", "89.49", "20.06", "-", "12.17", "783.11", "-"), ni=("-",) * 7))
    assert abs(p["vals"]["매출액"]["cur"] - 195.25e12) < 1 and abs(p["vals"]["영업이익"]["base"] - 12.17e12) < 1
    assert p["vals"]["당기순이익"]["cur"] is None and p["check"] == "ok"
    assert AN.parse_prelim(_prelim_doc(unit="억원"))["vals"]["영업이익"]["cur"] == 2335e8


def test_parse_prelim_skips_correction_table_before_form():
    pre = (_tr("정정일자", "2026-11-03") + _tr("정정항목", "정정전", "정정후") +
           _tr("영업이익", "당해실적", "9", "9", "9", "-", "9", "9", "-") + _tr("단위 : 원"))       # 정정 표 안 지표 줄 · 다른 단위 — 읽으면 안 된다
    p = AN.parse_prelim(_prelim_doc(pre=pre))
    assert p["vals"]["영업이익"]["cur"] == 2335e6 and p["unit"] == "백만원"


def test_parse_prelim_negative_and_check():
    p = AN.parse_prelim(_prelim_doc(op=("△1,200", "300", "-", "적자전환", "(500)", "-", "적자지속")))
    assert p["vals"]["영업이익"]["cur"] == -1200e6 and p["vals"]["영업이익"]["base"] == -500e6
    bad = AN.parse_prelim(_prelim_doc(rev=("37,822", "30,068", "25.8", "-", "33,641", "40.0", "-")))   # 원문 증감율이 숫자와 어긋남
    assert bad["check"].startswith("검산 어긋남")
    nou = AN.parse_prelim(_prelim_doc().replace("단위 : 백만원, %", "구분"))
    assert nou["why"] == "단위를 못 읽음" and nou["vals"] == {}


def test_metric_labels():
    assert AN.metric_of("매출액") == "매출액" and AN.metric_of("영업수익") == "매출액" and AN.metric_of("매출총이익") is None
    assert AN.metric_of("영업이익") == "영업이익" and AN.metric_of("법인세비용차감전계속사업이익") == "세전이익"
    assert AN.metric_of("지배기업 소유주지분 순이익") == "지배순이익" and AN.metric_of("- 당기순이익(당해실적)") is None


def test_parse_notice_and_ir():
    doc = "<table>%s</table>" % "".join([_tr("1. 회사명", "동원산업"), _tr("2. 결산대상기간", "시작일", "2026-07-01"), _tr("종료일", "2026-09-30"),
                                         _tr("3. 결산실적 공시예정일", "2026-11-10")])
    n = AN.parse_notice(doc)
    assert n["date"] == "2026-11-10" and n["key"] == "202609" and n["months"] == 3
    ir = "<table>%s</table>" % "".join([_tr("1. 일시 및 장소", "일시", "2026-11-11", "10:30"), _tr("장소", "서울"), _tr("3. 개최목적", "2026년 3분기 경영실적 발표"),
                                        _tr("4. 개최방법", "컨퍼런스 콜"), _tr("6. 주요 설명회내용(요약)", "2026년 3분기 경영실적 및 Q&amp;A"), _tr("7. 결정일자", "2026-11-03")])
    i = AN.parse_ir(ir)
    assert i["date"] == "2026-11-11" and i["time"] == "10:30" and i["earn"] and i["key"] == "202609"
    ndr = AN.parse_ir(ir.replace("컨퍼런스 콜", "국내 NDR"))
    assert ndr["earn"] is False


def test_parse_ir_kosdaq_layout():
    kq = "<table>%s</table>" % "".join([_tr("1. 일시", "행사일", "시간(현지시간)"), _tr("시작일", "종료일", "시작시간", "종료시간"),
                                        _tr("2026-11-12", "2026-11-12", "16:00", "17:00"), _tr("2. 장소", "서울"), _tr("3. 대상자", "기관투자자"),
                                        _tr("4. 실시목적", "2026년 3분기 실적 발표"), _tr("5. 실시방법", "컨퍼런스콜"), _tr("6. 주요내용", "- 2026년 3분기 경영실적 설명 - 질의응답")])
    i = AN.parse_ir(kq)
    assert i["date"] == "2026-11-12" and i["time"] == "16:00" and i["earn"] and i["key"] == "202609" and i["method"] == "컨퍼런스콜" and not i.get("why")
    nd = AN.parse_ir(kq.replace("컨퍼런스콜", "대면 설명회").replace("2026년 3분기 실적 발표", "회사 소개 및 사업 현황")
                     .replace("- 2026년 3분기 경영실적 설명 - 질의응답", "- 연구개발 현황 - 질의응답"))
    assert nd["date"] == "2026-11-12" and nd["earn"] is False


def test_title_kinds():
    assert AN.is_prelim("연결재무제표기준영업(잠정)실적(공정공시)") and AN.is_prelim("[기재정정]영업(잠정)실적(공정공시)")
    assert not AN.is_prelim("영업(잠정)실적(공정공시)(자회사의 주요경영사항)") and not AN.is_prelim("연결재무제표기준영업실적등에대한전망(공정공시)")
    assert AN.is_amend("[기재정정]연결재무제표기준영업(잠정)실적(공정공시)") and not AN.is_amend("영업(잠정)실적(공정공시)")
    assert AN.is_notice("결산실적공시예고(안내공시)") and AN.is_ir("기업설명회(IR)개최(안내공시)") and not AN.is_ir("기업설명회(IR)개최결과")


def test_merge_versions_date_from_first_numbers_from_last():
    a = ("20261008", "20261008000001", "연결재무제표기준영업(잠정)실적(공정공시)", {"vals": {"영업이익": {"cur": 100.0}, "매출액": {"cur": 1000.0}}, "key": "202609"})
    b = ("20261029", "20261029000002", "[기재정정]연결재무제표기준영업(잠정)실적(공정공시)",
         {"vals": {"영업이익": {"cur": 101.0}, "당기순이익": {"cur": 80.0}, "매출액": {"cur": None}}, "key": "202609"})
    m = AN.merge_versions([b, a])
    assert m["d"] == "20261008" and m["rcept"] == "20261008000001" and m["amends"] == ["20261029000002"]
    assert m["vals"]["영업이익"]["cur"] == 101.0 and m["vals"]["당기순이익"]["cur"] == 80.0 and m["vals"]["매출액"]["cur"] == 1000.0


# ---------------------------------------------------------------- 예상치 · 판정
def test_pick_consensus_only_before_announcement():
    h = {"_이력": [{"분기": "202609", "영업이익": 90.0, "기록일": "2026-10-20", "기록시각": "06:12"},
                  {"분기": "202606", "영업이익": 1.0, "기록일": "2026-11-01"},
                  {"분기": "202609", "영업이익": 95.0, "기록일": "2026-11-03", "기록시각": "06:11"},
                  {"분기": "202609", "영업이익": 97.0, "기록일": "2026-11-04", "기록시각": "06:15"},
                  {"분기": "202609", "영업이익": 120.0, "기록일": "2026-11-04", "기록시각": "20:30"}]}
    c = AN.pick_consensus(h, "202609", "20261104")
    assert c["영업이익"] == 97.0 and c["at"] == "2026-11-04" and c["age"] == 0      # 당일 07:00 전 기록은 발표 전
    assert AN.pick_consensus(h, "202609", "20261103")["영업이익"] == 95.0               # 11-03 06:11 기록 — 발표 당일이지만 07:00 전이라 발표 전
    assert AN.pick_consensus(h, "202609", "20261020")["영업이익"] == 90.0 and AN.pick_consensus(h, "202609", "20261019") is None
    old = AN.pick_consensus({"_이력": [{"분기": "202609", "영업이익": 9.0, "기록일": "2026-08-01"}]}, "202609", "20261104")
    assert old["stale"] and old["age"] == 95 and old["seen"] == "2026-08-01"


def test_pick_consensus_counts_age_from_last_confirmation():
    h = {"_이력": [{"분기": "202612", "영업이익": 50.0, "기록일": "2026-11-04", "기록시각": "20:22", "확인일": "2027-02-04", "확인시각": "06:10"}]}
    c = AN.pick_consensus(h, "202612", "20270205")                    # 석 달 전에 그 값이 됐지만 전날 아침까지 매일 같은 값을 봤다
    assert c["at"] == "2026-11-04" and c["seen"] == "2027-02-04" and c["age"] == 1 and not c["stale"]
    late = AN.pick_consensus({"_이력": [dict(h["_이력"][0], 확인일="2027-03-01")]}, "202612", "20270205")
    assert late["seen"] == "2027-02-05" and late["age"] == 0          # 발표 뒤 확인 — 그 사이 바뀐 줄이 없으니 발표 때 걸려 있던 값
    gap = AN.pick_consensus({"_이력": [dict(h["_이력"][0], 확인일="2027-01-20")]}, "202612", "20270205")
    assert gap["age"] == 16 and gap["stale"]                          # 보름 넘게 못 봤다(뷰어 꺼짐) — 오래된 예상치


def test_pick_consensus_same_day_rule():
    h = {"_이력": [{"분기": "202609", "영업이익": 95.0, "기록일": "2026-11-03", "기록시각": "06:11"}]}
    assert AN.pick_consensus(h, "202609", "20261103")["영업이익"] == 95.0
    h2 = {"_이력": [{"분기": "202609", "영업이익": 95.0, "기록일": "2026-11-03", "기록시각": "09:30"}]}
    assert AN.pick_consensus(h2, "202609", "20261103") is None
    h3 = {"_이력": [{"분기": "202609", "영업이익": 95.0, "기록일": "2026-11-03"}]}          # 시각 없는 옛 기록 — 당일 것은 쓰지 않는다
    assert AN.pick_consensus(h3, "202609", "20261103") is None


def test_judge_thresholds_and_edges():
    assert AN.judge(110, 100)[0] == "서프라이즈" and AN.judge(109.9, 100)[0] == "보통"
    assert AN.judge(95.1, 100)[0] == "보통" and AN.judge(95, 100)[0] == "미스" and AN.judge(90.1, 100)[0] == "미스" and AN.judge(90, 100)[0] == "쇼크"
    assert AN.judge(-5, 100)[0] == "쇼크" and AN.judge(5, -10)[0] == "서프라이즈"
    assert AN.judge(-5, -10)[0] == "서프라이즈" and AN.judge(-15, -10)[0] == "쇼크"
    j0, g0, w0 = AN.judge(3e8, 1e8, 1000e8, 1000e8)                  # 예상 이익 = 예상 매출의 0.1%, 차이 2억 = 0.2% — % 가 부푼 것
    assert j0 == "보통" and g0 == 200.0 and "서프라이즈" in w0
    assert AN.judge(-40e8, 40e8, 2e12, 2e12)[0] == "쇼크"             # 예상 흑자 → 실제 적자는 작은 예상 이익이어도 쇼크
    assert AN.judge(920e8, 1000e8, 2e12, 2e12)[0] == "미스"           # 이익률 5% 회사도 −8% 면 미스(전엔 0.5% 규칙이 보통으로 덮었다)
    assert AN.judge(690e8, 600e8, 2e12, 2e12)[0] == "서프라이즈"      # 이익률 3% · +15%
    assert AN.judge(1381.8e8, 1356e8, 16300e8, 16300e8) == ("보통", 1.9, None)   # 바꾸지 않은 판정엔 까닭을 달지 않는다
    assert AN.judge(109.96, 100)[0] == "서프라이즈" and AN.judge(109.94, 100)[0] == "보통"   # 화면의 반올림 값(+10.0% · +9.9%)으로 가른다
    j, g, why = AN.judge(200, 100, 3000, 1000)                         # 매출이 예상의 3배 — 기준이 다를 수 있다
    assert j is None and "기준" in why and g == 100.0
    assert AN.judge(None, 100)[0] is None and AN.judge(5, 0)[0] == "서프라이즈"


def test_yoy_class_and_flags():
    assert AN.yoy_class(120, 100)[0] == "증익" and abs(AN.yoy_class(120, 100)[1] - 20.0) < 1e-9 and AN.yoy_class(105, 100)[0] == "비슷" and AN.yoy_class(80, 100)[0] == "감익"
    assert AN.yoy_class(10, -5)[0] == "흑자전환" and AN.yoy_class(-10, 5)[0] == "적자전환" and AN.yoy_class(-10, -5)[0] == "적자지속"
    assert AN.tone("서프라이즈", None) == ("good", "예상") and AN.tone(None, "감익") == ("bad", "전년") and AN.tone("보통", "증익") == (None, "예상")
    assert AN.flag("good", -3.0) == "좋은데 빠짐" and AN.flag("good", -2.9) is None and AN.flag("bad", 3.5) == "나쁜데 오름" and AN.flag(None, 9) is None


# ---------------------------------------------------------------- 주가 반응
def test_reaction_trading_day_and_weekend():
    px = {"20261102": 100.0, "20261103": 110.0, "20261104": 99.0, "20261105": 104.5}
    mk = {"20261102": 1000.0, "20261103": 1010.0, "20261104": 1020.0, "20261105": 1030.0}
    r = AN.reaction(px, mk, "20261103")                # 장중 발표 — 전날(11-02) → 다음 거래일(11-04)
    assert r["b"] == "20261102" and r["a"] == "20261104" and r["r0"] == 10.0 and r["r"] == -1.0 and r["m"] == 2.0 and r["x"] == -3.0
    assert r["r1"] == -10.0
    w = AN.reaction({"20261030": 100.0, "20261102": 103.0}, {"20261030": 1.0, "20261102": 1.0}, "20261031")   # 토요일 발표
    assert w["b"] == "20261030" and w["a"] == "20261102" and "r0" not in w and w["r"] == 3.0 and w["r1"] == 3.0
    p = AN.reaction(px, mk, "20261104", final_ok=lambda d: d < "20261105")
    assert p["a"] == "20261105" and p.get("prov")
    assert AN.reaction(px, mk, "20261102") is None and AN.reaction({}, mk, "20261103") is None
    pend = AN.reaction(px, mk, "20261105")
    assert pend["b"] == "20261104" and "a" not in pend


def test_reaction_needs_index_on_the_same_days():
    px = {"20261102": 100.0, "20261103": 110.0, "20261104": 99.0}
    r = AN.reaction(px, {"20261102": 1000.0, "20261103": 1010.0}, "20261103")   # 지수 캐시에 11-04 가 없다(받기 실패)
    assert r["r"] == -1.0 and "m" not in r and "x" not in r                      # 짧은 창으로 바꿔 쓰지 않고 비운다
    many = {"202611%02d" % k: 100.0 + k for k in range(2, 30)}
    q = AN.reaction(many, many, "20261103", final_ok=lambda d: d <= "20261106")
    assert "r5" not in q and q["a"] == "20261104"                              # 5거래일 끝 날 종가가 아직이면 내지 않는다


def test_season_keys():
    assert AN.season_key(dt.date(2026, 11, 4)) == "202609" and AN.season_key(dt.date(2027, 1, 5)) == "202612" and AN.season_key(dt.date(2026, 4, 1)) == "202603"
    assert AN.prev_key("202603") == "202512" and AN.prev_key("202609", 2) == "202603"
    assert AN.key_end("202609") == dt.date(2026, 9, 30) and AN.key_end("202402") == dt.date(2024, 2, 29)
    assert AN.qlabel("202609") == "2026.3Q" and AN.qlabel("202612") == "2026.4Q"
    assert AN.same_weekday_next_year(dt.date(2025, 11, 5)).weekday() == dt.date(2025, 11, 5).weekday()


def _ytd_rows():
    # 실제 모양(억 단위로 줄임) — 새로 상장한 회사의 2025 반기 보고서가 1~2분기 합만 실었다: 2025Q2 = 369.5 + 404.0
    return [{"key": "202506", "src": "DART", "rev": 773.5, "op": 263.1, "ni": -458.3, "oni": -457.9, "rev_p": 400.8, "op_p": 50.9, "ni_p": 29.1, "oni_p": 29.1},
            {"key": "202509", "src": "DART", "rev": 410.3, "op": 154.6, "ni": 155.5, "rev_p": 329.7, "op_p": 91.4, "ni_p": 78.4},
            {"key": "202512", "src": "DART", "rev": 421.8, "op": 100.0, "ni": 87.7, "rev_p": 356.2, "op_p": 94.1, "ni_p": 27.6},
            {"key": "202603", "src": "DART", "rev": 441.2, "op": 135.1, "ni": 141.0, "rev_p": 369.5, "op_p": 126.2, "ni_p": 111.3, "oni_p": 112.1},
            {"key": "202606", "src": "DART", "rev": 479.0, "op": 155.8, "ni": 100.9, "rev_p": 404.0, "op_p": 136.9, "ni_p": -569.6, "oni_p": -569.9},
            {"key": "202609", "src": "잠정", "rev": 484.4, "op": 104.8, "ni": 59.2}]


def test_fix_ytd_quarters_first_report_cumulative():
    out = {x["key"]: x for x in AN.fix_ytd_quarters(_ytd_rows())}
    a = out["202506"]
    assert a["fix"] == "누적" and (a["rev"], a["op"], a["ni"], a["oni"]) == (404.0, 136.9, -569.6, -569.9)   # 다음 해 2분기 보고서의 전년 값
    assert a["rev_p"] is None and a["ni_p"] is None                    # 누적끼리 맞댄 전년 값은 3개월 비교에 못 쓴다
    assert all("fix" not in out[k] for k in ("202509", "202512", "202603", "202606", "202609"))
    assert "fix" not in AN.fix_ytd_quarters([_ytd_rows()[0]])[0]       # 다음 해 보고서가 아직 없으면 손대지 않는다
    q3 = [{"key": "202509", "src": "DART", "rev": 900.0}, {"key": "202603", "src": "DART", "rev": 330.0, "rev_p": 280.0},
          {"key": "202606", "src": "DART", "rev": 340.0, "rev_p": 300.0}, {"key": "202609", "src": "DART", "rev": 350.0, "rev_p": 320.0}]
    assert AN.fix_ytd_quarters(q3)[0]["rev"] == 320.0                  # 3분기 보고서가 1~3분기 합(280 + 300 + 320)만 실었다
    ok = [{"key": "202506", "src": "DART", "rev": 400.0, "rev_p": 380.0}, {"key": "202603", "src": "DART", "rev": 420.0, "rev_p": 350.0},
          {"key": "202606", "src": "DART", "rev": 430.0, "rev_p": 398.0}]
    assert "fix" not in AN.fix_ytd_quarters(ok)[0] and ok[0]["rev"] == 400.0   # 3개월 값(조금 고쳐 실렸을 뿐)은 그대로
    prev = [{"key": "202503", "src": "DART", "rev": 369.5, "op": 126.2}] + _ytd_rows()
    assert "fix" not in {x["key"]: x for x in AN.fix_ytd_quarters(prev)}["202506"]   # 같은 해 1분기 보고서가 있으면 첫 보고서가 아니다
    mis = _ytd_rows()
    mis[0]["op"] = 140.0                                                # 매출은 누적 합과 맞아도 영업이익이 3개월 값 쯤이면 고치지 않는다
    assert "fix" not in AN.fix_ytd_quarters(mis)[0] and mis[0]["rev"] == 773.5


def _stub_rows():
    # 한화비전 모양(억) — 2024-09-01 분할 신설, 2024Q3 보고서는 9월 한 달. 다음 해 3분기 보고서도 그 한 달과 맞댔다
    return [{"key": "202409", "src": "DART", "rev": 1395.3, "op": 54.2},
            {"key": "202412", "src": "DART", "rev": 3538.0, "op": -55.4},
            {"key": "202503", "src": "DART", "rev": 4518.1, "op": 443.0},
            {"key": "202506", "src": "DART", "rev": 4571.6, "op": 562.7},
            {"key": "202509", "src": "DART", "rev": 4227.4, "op": 311.6, "rev_p": 1395.3, "op_p": 84.6},
            {"key": "202512", "src": "DART", "rev": 4592.1, "op": 305.5, "rev_p": 3538.0, "op_p": -29.9}]


def test_mark_stub_quarters_spinoff_first_period():
    out = AN.mark_stub_quarters(_stub_rows())
    assert out[0].get("part") is True and all("part" not in x for x in out[1:])
    ipo = _stub_rows()
    ipo[2]["rev_p"] = 3000.0                                           # 다음 분기(4분기면 그 다음) 보고서에 전년 값이 있으면 그 전에도 있던 회사 — 3개월로 본다
    assert "part" not in AN.mark_stub_quarters(ipo)[0]                 # (이노션 2015Q3 — 4분기 줄은 사업보고서 − 누적이라 전년 값이 원래 없다)
    q3 = [dict(x, key=AN.prev_key(x["key"], 1)) for x in _stub_rows()]  # 첫 분기가 2분기면 바로 다음 분기(3분기)를 본다
    assert AN.mark_stub_quarters(q3)[0].get("part") is True
    q3 = [dict(x, key=AN.prev_key(x["key"], 1)) for x in _stub_rows()]
    q3[1]["rev_p"] = 3000.0
    assert "part" not in AN.mark_stub_quarters(q3)[0]
    big = _stub_rows()
    big[0]["rev"] = big[4]["rev_p"] = 3400.0                           # 첫 분기가 다음 분기의 80% 넘으면 3개월로 본다
    assert "part" not in AN.mark_stub_quarters(big)[0]
    nv = [dict(x, src="네이버") for x in _stub_rows()]                 # 정기 보고서 줄에만
    assert not any(x.get("part") for x in AN.mark_stub_quarters(nv))
    assert AN.mark_stub_quarters([]) == []


def test_drop_unit_breaks_usd_reported_quarters():
    # 두산밥캣 모양 — 2023 은 원화, 2024Q1~ 정기 보고서 값이 달러. 잠정 공시는 원화(직전 분기 2.4479조 · 전년 동기 2.1152조)
    q = [{"key": "202309", "src": "DART", "rev": 2.366e12, "op": 2.976e11},
         {"key": "202312", "src": "DART", "rev": None, "op": None, "ni": 1.0e11},
         {"key": "202412", "src": "DART", "rev": None, "op": None, "ni": 5.0e7},
         {"key": "202509", "src": "DART", "rev": 1.529e9, "op": 9.76e7, "rev_p": 1.306e9},
         {"key": "202606", "src": "DART", "rev": 1.630e9, "op": 1.948e8, "ni": 1.2e8, "rev_p": 1.567e9},
         {"key": "202609", "src": "잠정", "rev": 2.4635e12, "op": 1.674e11}]
    row = {"key": "202609", "p": {"rev": 2.4479e12}, "b": {"rev": 2.1152e12}}
    out = {x["key"]: x for x in AN.drop_unit_breaks(q, row)}
    assert all(out[k].get("unit_bad") and out[k]["rev"] is None and out[k]["op"] is None and out[k].get("rev_p") is None for k in ("202509", "202606"))
    assert out["202412"].get("unit_bad") and out["202412"]["ni"] is None       # 매출이 빈 분기는 순이익 자릿수로
    assert out["202309"]["rev"] == 2.366e12 and not out["202309"].get("unit_bad")   # 원화로 실린 분기는 그대로
    assert out["202312"]["ni"] == 1.0e11 and not out["202312"].get("unit_bad")
    assert out["202609"]["rev"] == 2.4635e12 and not out["202609"].get("unit_bad")  # 잠정 줄은 손대지 않는다
    ok = [{"key": "202606", "src": "DART", "rev": 2.40e12}, {"key": "202509", "src": "DART", "rev": 2.10e12}]
    assert not any(x.get("unit_bad") for x in AN.drop_unit_breaks(ok, row))     # 자릿수가 맞으면(보통 회사) 그대로
    half = [{"key": "202606", "src": "DART", "rev": 1.63e9}, {"key": "202509", "src": "DART", "rev": 2.10e12}]
    hv = {x["key"]: x for x in AN.drop_unit_breaks(half, row)}        # 닻마다 따로 — 달러로 바꾼 첫 시즌(전년 닻은 아직 원화)도 달러 분기만 뺀다
    assert hv["202606"].get("unit_bad") and not hv["202509"].get("unit_bad") and hv["202509"]["rev"] == 2.10e12
    assert AN.drop_unit_breaks(q, None) is q and AN.drop_unit_breaks(q, {"key": "202609"}) is q


def test_drop_unit_breaks_guards():
    row = {"key": "202609", "basis": "연결", "p": {"rev": 2.4479e12}, "b": {"rev": 2.1152e12}}
    # 직전 분기 닻이 비어 전년 닻(달러 첫 분기)만 있을 때 — 그 닻 분기를 지운 뒤에도 뒤 분기들을 끝까지 견준다(지우기 전 값으로)
    s = [{"key": "202309", "src": "DART", "rev": 2.37e12}, {"key": "202509", "src": "DART", "rev": 1.80e9},
         {"key": "202512", "src": "DART", "rev": 1.85e9}, {"key": "202603", "src": "DART", "rev": 1.70e9}]
    out = {x["key"]: x for x in AN.drop_unit_breaks(s, row)}
    assert all(out[k].get("unit_bad") for k in ("202509", "202512", "202603")) and not out["202309"].get("unit_bad")
    # 기준이 다른 닻은 쓰지 않는다 — 지주사 별도 공시(연결 매출의 1% 밑)가 연결 이력을 '단위'로 지우지 않게(한화 · JW홀딩스 모양)
    hold = [{"key": "202606", "src": "DART", "fs": "CFS", "rev": 3.0e14}, {"key": "202509", "src": "DART", "fs": "CFS", "rev": 2.8e14}]
    sep = dict(row, basis="별도", p={"rev": 2.0e12}, b={"rev": 1.9e12})
    assert not any(x.get("unit_bad") for x in AN.drop_unit_breaks(hold, sep))
    # 이력 전체가 한 단위이고 비가 10의 거듭제곱이면 공시 쪽 단위 오독(천 원 ↔ 백만 원) — 이력을 지우지 않는다(고려아연 ×1000 모양)
    krw = [{"key": "202606", "src": "DART", "fs": "CFS", "rev": 2.4479e12}, {"key": "202509", "src": "DART", "fs": "CFS", "rev": 2.1152e12}]
    x1000 = dict(row, p={"rev": 2.4479e15}, b={"rev": 2.1152e15})
    assert not any(x.get("unit_bad") for x in AN.drop_unit_breaks(krw, x1000))
    # 이력 전체가 달러이고(계단 없음) 비가 환율 같은 수면 통화가 다른 이력 — 지운다
    usd = [{"key": "202606", "src": "DART", "rev": 1.84e9}, {"key": "202509", "src": "DART", "rev": 1.59e9}]
    assert all(x.get("unit_bad") for x in AN.drop_unit_breaks(usd, row))


def test_refill_bad_quarters():
    # 삼성카드 모양 — 2023Q2 보고서 손익 표를 못 읽음(neg: 매출 ≤ 0, 영업이익 7.7억). 2024Q2 보고서의 전년 값으로 채운다
    q = [{"key": "202306", "src": "DART", "rev": None, "op": None, "ni": None, "bad": "neg"},
         {"key": "202309", "src": "DART", "rev": 1.0e12, "op": 1.868e11},
         {"key": "202406", "src": "DART", "rev": 1.1e12, "op": 1.95e11, "rev_p": 1.02e12, "op_p": 1.9258e11, "ni_p": 1.4e11}]
    out = {x["key"]: x for x in AN.refill_bad_quarters(q)}
    assert out["202306"]["op"] == 1.9258e11 and out["202306"]["rev"] == 1.02e12 and out["202306"]["ni"] == 1.4e11 and out["202306"]["refill"]
    lone = [{"key": "202306", "src": "DART", "rev": None, "op": None, "bad": "neg"}]
    assert "refill" not in AN.refill_bad_quarters(lone)[0] and lone[0]["op"] is None   # 다음 해 보고서가 없으면 빈 칸 그대로


def _gap_rows(fs_old, fs_new, n_old, n_new):
    # 분기 보고서 줄(앞 n_old 분기 fs_old, 뒤 n_new 분기 fs_new) + 이번 잠정(202609). 값은 분기 키로 만든다(억)
    ks = [AN.prev_key("202609", i) for i in range(n_old + n_new, 0, -1)]
    q = [{"key": k, "src": "DART", "fs": fs_old if i < n_old else fs_new, "rev": 1000e8 + i * 10e8, "op": 100e8 + i * 1e8, "ni": 80e8 + i * 1e8}
         for i, k in enumerate(ks)]
    return q, {x["key"]: x for x in q}


def test_mark_basis_gaps_uses_nearest_report_not_majority():
    # 세아제강 · 케이씨텍 · LS마린솔루션 모양 — 별도 11분기 뒤 연결 6분기, 이번 공시 연결. 다수결(별도)이면 막대를 빼던 것을 가까운 분기(연결)로
    q, by = _gap_rows("OFS", "CFS", 11, 6)
    p, b = by["202606"], by["202509"]
    fil = {"202609": {"basis": "연결", "p": {"rev": p["rev"], "op": p["op"]}, "b": {"rev": b["rev"], "op": b["op"]}}}
    q.append({"key": "202609", "src": "잠정", "basis": "연결", "rev": 1200e8})
    x = AN.mark_basis_gaps(q, fil)[-1]
    assert not x.get("gap") and x["hfs"] == "CFS"
    # 한화 모양 — 연결 이력에 별도 공시(직전 분기 매출이 연결의 3.5%) → 기준 다름
    q, by = _gap_rows("CFS", "CFS", 0, 17)
    fil = {"202609": {"basis": "별도", "p": {"rev": by["202606"]["rev"] * 0.035}, "b": {"rev": by["202509"]["rev"] * 0.06}}}
    q.append({"key": "202609", "src": "잠정", "basis": "별도", "rev": 50e8})
    x = AN.mark_basis_gaps(q, fil)[-1]
    assert x["gap"] and x["gap_how"] == "fs" and x["hfs"] == "CFS"
    # 명인제약 모양 — 라벨이 다르고 매출은 0.04% 안이지만 영업이익이 2.4% 다르다 → 기준 다름 그대로
    q, by = _gap_rows("CFS", "CFS", 0, 8)
    pr = by["202606"]
    fil = {"202609": {"basis": "별도", "p": {"rev": pr["rev"] * 1.0004, "op": pr["op"] * 0.976}}}
    q.append({"key": "202609", "src": "잠정", "basis": "별도", "rev": 1100e8})
    assert AN.mark_basis_gaps(q, fil)[-1]["gap"]
    # 라벨은 달라도 직전 · 전년 값이 다 0.5% 안(자회사 없는 회사) → 같은 기준
    fil = {"202609": {"basis": "별도", "p": {"rev": pr["rev"], "op": pr["op"]}, "b": {"rev": by["202509"]["rev"], "op": by["202509"]["op"]}}}
    assert not AN.mark_basis_gaps(q, fil)[-1].get("gap")
    assert AN.mark_basis_gaps([], {}) == []


def test_mark_basis_gaps_naver_history_by_values():
    # SK리츠 모양 — 이력이 네이버(fs 없음), 공시는 별도. 직전 분기 490억 ↔ 막대 802억, 전년 346억 ↔ 567억(같은 쪽 0.61배) → 기준 다름
    q = [{"key": "202509", "src": "네이버", "rev": 567e8}, {"key": "202606", "src": "네이버", "rev": 802e8},
         {"key": "202609", "src": "잠정", "basis": "별도", "rev": 439e8}]
    fil = {"202609": {"basis": "별도", "p": {"rev": 490.33e8}, "b": {"rev": 345.81e8}}}
    x = AN.mark_basis_gaps(q, fil)[-1]
    assert x["gap"] and x["gap_how"] == "anchor" and x["gap_ab"] == [490.33e8, 802e8, "202606"] and "hfs" not in x
    near = {"202609": {"basis": "별도", "p": {"rev": 790e8}, "b": {"rev": 560e8}}}   # 1~2% 차이(고쳐 실린 값 정도) → 같은 기준
    assert not AN.mark_basis_gaps(q, near)[-1].get("gap")
    one = {"202609": {"basis": "별도", "p": {"rev": 740e8}}}                         # 닻 하나뿐이면 10% 넘어야
    assert not AN.mark_basis_gaps(q, one)[-1].get("gap")
    split = {"202609": {"basis": "별도", "p": {"rev": 700e8}, "b": {"rev": 640e8}}}   # 두 닻이 반대쪽이면 기준 차이로 보지 않는다
    assert not AN.mark_basis_gaps(q, split)[-1].get("gap")


def test_summarize_groups():
    rows = [{"j": "서프라이즈", "cons": {"op": 1}, "re": {"x": 2.0}, "fl": None},
            {"j": None, "yc": "감익", "cons": None, "re": {"x": -1.0}, "fl": None},
            {"j": None, "yc": "증익", "cons": None, "re": {"x": 9.0, "prov": True}},           # 임시 종가 — 세지 않는다
            {"j": None, "yc": "증익", "cons": {"op": 1}, "re": None}]                          # 예상치는 있는데 대조 못 함 — 전년 갈래에 안 넣는다
    s = AN.summarize(rows)
    assert s["n"] == 4 and s["judged"] == 1 and s["by_judge"] == {"서프라이즈": 1} and s["by_yoy"] == {"감익": 1, "증익": 1}
    assert s["pending"] == 2 and s["react"]["전체"]["n"] == 2 and s["react"]["예상 · 서프라이즈"]["mean"] == 2.0 and s["react"]["전년 · 감익"]["few"]


def test_watch_codes(tmp_path):
    (tmp_path / "개인" / "실적발표").mkdir(parents=True)
    (tmp_path / "개인" / "관심장부.json").write_text(json.dumps({"entries": [{"code": "298040", "closed": None}, {"code": "bad"}, {"code": "0126Z0"},
                                                                      {"code": "000270", "closed": {"date": "2026-11-01", "why": ""}},
                                                                      {"code": "００５９３０"}]}), encoding="utf-8")
    (tmp_path / "개인" / "매매일지.json").write_text(json.dumps({"trades": [{"code": "003490", "side": "buy", "qty": 10}, {"code": "003490", "side": "sell", "qty": 10},
                                                                       {"code": "005930", "side": "buy", "qty": 1}]}), encoding="utf-8")
    (tmp_path / "개인" / "실적발표" / "관심.json").write_text(json.dumps({"codes": ["298040", "000660"]}), encoding="utf-8")
    w = AN.watch_codes(str(tmp_path))
    assert w == {"298040": ["관심 장부", "별표"], "0126Z0": ["관심 장부"], "005930": ["보유"], "000660": ["별표"]}     # 닫힌 000270 · 전각 숫자 뺌
    assert AN.watch_codes(str(tmp_path / "없음")) == {}


# ---------------------------------------------------------------- 수집기 — 네트워크 없는 build
def test_build_rows_judges_with_recorded_consensus(monkeypatch, tmp_path):
    doc = {"v": AN.PARSE_V, "kind": "prelim", "rcept_no": "20261104000001", "rcept_dt": "20261104", "code": "123456", "corp_code": "1", "name": "가나",
           "cls": "Y", "report_nm": "연결재무제표기준영업(잠정)실적(공정공시)",
           "p": {"key": "202609", "months": 3, "unit": "억원", "check": "ok",
                 "vals": {"매출액": {"cur": 1000e8, "base": 900e8}, "영업이익": {"cur": 120e8, "base": 100e8}, "당기순이익": {"cur": 90e8, "base": 80e8}}}}
    hist = {"_이력": [{"분기": "202609", "영업이익": 100e8, "매출액": 980e8, "당기순이익": 85e8, "기록일": "2026-11-03", "기록시각": "06:10"}]}
    monkeypatch.setattr(TOOL.F, "consensus_history", lambda code, period="quarter": hist)
    monkeypatch.setattr(TOOL.F, "fetch_prices", lambda code: {"20261103": 100.0, "20261104": 105.0, "20261105": 95.0})
    monkeypatch.setattr(TOOL, "idx_prices", lambda sym: {"20261103": 100.0, "20261104": 100.0, "20261105": 100.0})
    monkeypatch.setattr(TOOL, "universe", lambda: {"123456": 7})
    rows = TOOL.build_rows([doc], [], dt.date(2026, 11, 6), "202609")
    assert len(rows) == 1
    r = rows[0]
    assert r["j"] == "서프라이즈" and r["g"]["op"] == 20.0 and r["cons"]["at"] == "2026-11-03" and r["rank"] == 7 and r["mkt"] == "코스피"
    assert r["re"]["x"] == -5.0 and r["fl"] == "좋은데 빠짐" and r["yc"] == "증익" and r["yy"]["op"] == 20.0


def test_build_rows_event_date_is_first_operating_profit(monkeypatch):
    """매출만 먼저 낸 회사(서울반도체 꼴) — 반응 · 예상치는 영업이익이 처음 나온 정정 날 기준, 첫 공시 날은 d0 로만. 같은 날은 시총 큰 곳 먼저."""
    base = {"v": AN.PARSE_V, "kind": "prelim", "corp_code": "1", "cls": "K"}
    docs = [dict(base, rcept_no="20261014000001", rcept_dt="20261014", code="046890", name="서울반도체", report_nm="연결재무제표기준영업(잠정)실적(공정공시)",
                 p={"key": "202609", "months": 3, "unit": "백만원", "check": "ok", "vals": {"매출액": {"cur": 3000e8, "base": 2500e8}}}),
            dict(base, rcept_no="20261111000002", rcept_dt="20261111", code="046890", name="서울반도체", report_nm="[기재정정]연결재무제표기준영업(잠정)실적(공정공시)",
                 p={"key": "202609", "months": 3, "unit": "백만원", "check": "ok",
                    "vals": {"매출액": {"cur": 3000e8, "base": 2500e8}, "영업이익": {"cur": 150e8, "base": 100e8}}}),
            dict(base, rcept_no="20261111000003", rcept_dt="20261111", code="111111", name="작은곳", report_nm="영업(잠정)실적(공정공시)",
                 p={"key": "202609", "months": 3, "vals": {"영업이익": {"cur": 1e8, "base": 2e8}}}),
            dict(base, rcept_no="20261111000004", rcept_dt="20261111", code="222222", name="큰곳", report_nm="영업(잠정)실적(공정공시)",
                 p={"key": "202609", "months": 3, "vals": {"영업이익": {"cur": 9e8, "base": 2e8}}})]
    seen = {}
    monkeypatch.setattr(TOOL.F, "consensus_history", lambda code, period="quarter": {})
    monkeypatch.setattr(TOOL.F, "fetch_prices", lambda code: seen.setdefault(code, {"20261110": 100.0, "20261111": 101.0, "20261112": 102.0}))
    monkeypatch.setattr(TOOL, "idx_prices", lambda sym: {"20261110": 1.0, "20261111": 1.0, "20261112": 1.0})
    monkeypatch.setattr(TOOL, "universe", lambda: {"046890": 300, "111111": 900, "222222": 50})
    rows = TOOL.build_rows(docs, [], dt.date(2026, 11, 13), "202609")
    assert [r["code"] for r in rows] == ["222222", "046890", "111111"]
    s = rows[1]
    assert s["d"] == "20261111" and s["d0"] == "20261014" and s["rc"] == "20261111000002" and not s.get("rev_only")
    assert s["re"]["b"] == "20261110" and s["re"]["a"] == "20261112" and s["yc"] == "증익"
    assert [x[2] for x in s["docs"]] == ["원 공시 · 연결", "정정 · 연결"]


def test_record_consensus_keeps_history(monkeypatch, tmp_path):
    F = TOOL.F
    monkeypatch.setattr(F, "CONSENSUS_DIR", str(tmp_path))
    data = {"cols": [{"key": "202612", "consensus": True}], "rows": {"영업이익": {"202612": 50e8}, "매출액": {"202612": 900e8}}}
    F.record_consensus("123456", "quarter", data)
    h = F.record_consensus("123456", "quarter", data)               # 같은 값을 다시 봤다 — 새 줄 없이 확인일만
    assert len(h["_이력"]) == 1 and h["_이력"][0]["확인일"] == dt.date.today().isoformat()
    p = tmp_path / "123456_quarter_기록.json"
    assert json.loads(p.read_text(encoding="utf-8"))["_이력"][0]["확인일"]
    p.write_text('{"_이력": [', encoding="utf-8")                      # 깨진 파일 — 덮어써서 이력을 지우지 않고 .bad 로 남긴다
    F.record_consensus("123456", "quarter", data)
    assert list(tmp_path.glob("123456_quarter_기록.json.bad-*")) and len(json.loads(p.read_text(encoding="utf-8"))["_이력"]) == 1
    assert not list(tmp_path.glob("*.tmp"))


def test_build_upcoming_priority(monkeypatch):
    monkeypatch.setattr(TOOL, "universe", lambda: {})
    monkeypatch.setattr(TOOL, "cons_now", lambda c, k: (None, {}, {}))
    docs = [{"kind": "notice", "code": "111111", "name": "예고사", "cls": "Y", "rcept_no": "2", "p": {"date": "2026-11-10", "key": "202609"}},
            {"kind": "notice", "code": "111111", "name": "예고사", "cls": "Y", "rcept_no": "1", "p": {"date": "2026-11-09", "key": "202609"}},
            {"kind": "ir", "code": "111111", "name": "예고사", "cls": "Y", "rcept_no": "3", "p": {"date": "2026-11-10", "earn": True, "key": "202609", "time": "14:00"}},
            {"kind": "ir", "code": "222222", "name": "아이알", "cls": "K", "rcept_no": "4", "p": {"date": "2026-11-12", "earn": True, "key": "202609"}},
            {"kind": "ir", "code": "333333", "name": "엔디알", "cls": "K", "rcept_no": "5", "p": {"date": "2026-11-12", "earn": False, "key": "202609"}}]
    lst = [{"rcept_dt": "20251106", "rcept_no": "x", "corp_name": "작년사", "corp_cls": "Y", "stock_code": "444444", "report_nm": "영업(잠정)실적(공정공시)"},
           {"rcept_dt": "20251104", "rcept_no": "y", "corp_name": "예고사", "corp_cls": "Y", "stock_code": "111111", "report_nm": "영업(잠정)실적(공정공시)"},
           {"rcept_dt": "20251103", "rcept_no": "z", "corp_name": "끝난사", "corp_cls": "Y", "stock_code": "555555", "report_nm": "영업(잠정)실적(공정공시)"}]
    rows = [{"code": "555555", "key": "202609"}]
    up = {u["code"]: u for u in TOOL.build_upcoming(docs, lst, rows, dt.date(2026, 11, 4), "202609")}
    assert up["111111"]["src"] == "예고" and up["111111"]["d"] == "20261110" and up["111111"]["ir_d"] == "20261110" and up["111111"]["ly"] == "20251104"
    assert up["222222"]["src"] == "IR" and "333333" not in up and "555555" not in up
    assert up["444444"]["src"] == "추정" and up["444444"]["d"] == "20261105" and not up["444444"]["late"]


# ---------------------------------------------------------------- 서버 배선
def _srv(mp, tmp_path):
    mp.setattr(SRV, "ANN_DIR", str(tmp_path))
    mp.setattr(SRV, "ANN_STAR", str(tmp_path / "개인" / "관심.json"))
    mp.setattr(SRV, "_INDF", {})
    mp.setattr(SRV, "ANN", {"running": None, "mode": None, "at": None, "rc": None, "py": None, "secs": None, "error": None, "pending": None})
    mp.setattr(SRV, "ANN_VIEW", {"at": 9e18})                                 # 묵은 결과로 도구를 띄우지 않게
    mp.setattr(SRV, "_kis_snapshot", lambda: {"status": {"123456": {"cap": 5e11}}})
    mp.setattr(SRV.AN, "watch_codes", lambda base: {"123456": ["별표"]})


def test_view_season_filter_and_decoration(monkeypatch, tmp_path):
    _srv(monkeypatch, tmp_path)
    assert SRV.ann_view()["result"] is None
    res = {"season": "202609", "seasons": [{"key": "202609"}, {"key": "202606"}], "stats": {"n": 1},
           "rows": [{"code": "123456", "key": "202609", "j": "보통"}, {"code": "654321", "key": "202606", "j": None, "yoy_cls": "감익"}],
           "upcoming": [{"code": "123456", "d": "20261105", "src": "예고"}]}
    (tmp_path / "result.json").write_text(json.dumps(res), encoding="utf-8")
    v = SRV.ann_view()["result"]
    assert [r["code"] for r in v["rows"]] == ["123456"] and v["rows"][0]["w"] == ["별표"] and v["rows"][0]["cap"] == 5e11 and v["key"] == "202609"
    assert v["upcoming"][0]["w"] == ["별표"]
    old = SRV.ann_view("202606")["result"]
    assert [r["code"] for r in old["rows"]] == ["654321"] and old["upcoming"] == [] and old["stats"]["n"] == 1
    assert SRV.ann_view("../x")["result"]["key"] == "202609"
    assert "rows" not in json.dumps(SRV.ann_view(lite=True))


def test_star_change_and_alert_due(monkeypatch, tmp_path):
    _srv(monkeypatch, tmp_path)
    assert SRV.ann_change({"code": "123456", "on": True})["codes"] == ["123456"]
    assert SRV.ann_change({"code": "000660", "on": True})["codes"] == ["123456", "000660"]
    assert SRV.ann_change({"code": "123456", "on": False})["codes"] == ["000660"]
    try:
        SRV.ann_change({"code": "12ab", "on": True})
    except ValueError:
        pass
    else:
        raise AssertionError("잘못된 코드를 받았다")
    res = {"upcoming": [{"code": "123456", "name": "가나", "d": "20261105", "src": "예고"}, {"code": "123456", "d": "20261106", "src": "IR"},
                        {"code": "777777", "d": "20261105", "src": "예고"}, {"code": "123456", "d": "20261105", "src": "추정"}]}
    due = SRV._ann_alert_due(res, {"123456": ["별표"]}, dt.date(2026, 11, 4))
    assert due == [("123456", "가나", "20261105", "예고")]


def test_alert_once_per_company_day(monkeypatch, tmp_path):
    _srv(monkeypatch, tmp_path)
    (tmp_path / "result.json").write_text(json.dumps({"upcoming": [{"code": "123456", "name": "가나", "d": "20261105", "src": "예고"}]}), encoding="utf-8")
    sent = []
    monkeypatch.setattr(SRV, "_ann_toast", lambda title, body: sent.append((title, body)) or True)
    SRV._ann_alert(dt.datetime(2026, 11, 4, 18, 0))
    SRV._ann_alert(dt.datetime(2026, 11, 4, 18, 1))
    assert len(sent) == 1 and "11/5" in sent[0][0] and "가나(예고)" in sent[0][1]
    assert "123456|20261105" in json.loads((tmp_path / "alerts.json").read_text(encoding="utf-8"))


def test_tick_schedule(monkeypatch, tmp_path):
    _srv(monkeypatch, tmp_path)
    ran = []
    monkeypatch.setattr(SRV, "_ann_run", lambda mode="all": ran.append(mode) or True)
    monkeypatch.setattr(SRV, "_ann_alert", lambda n: ran.append("alert"))
    monkeypatch.setattr(SRV, "ANN_AUTO", {"cons": None, "final": None, "last": 0.0})
    SRV._ann_tick(dt.datetime(2026, 11, 4, 6, 15))                  # 수요일 아침 — 예상치 기록
    assert ran == ["cons"]
    SRV._ann_tick(dt.datetime(2026, 11, 4, 6, 16))                  # 기록이 끝나지 않았다(받은 곳 0) — 같은 날 한 번만 더
    assert ran == ["cons", "cons"]
    SRV._ann_tick(dt.datetime(2026, 11, 4, 6, 17))
    assert ran == ["cons", "cons"]
    SRV._ann_tick(dt.datetime(2026, 11, 4, 9, 0))
    assert ran == ["cons", "cons", "all"]
    SRV._ann_tick(dt.datetime(2026, 11, 4, 9, 10))                  # 30분 안 — 다시 안 함
    assert ran == ["cons", "cons", "all"]
    SRV._ann_tick(dt.datetime(2026, 11, 4, 18, 0))
    SRV._ann_tick(dt.datetime(2026, 11, 4, 18, 1))                  # 18:00 뒤엔 매 분 알림을 다시 본다(새 예고 · 띄우지 못한 것)
    assert ran.count("alert") == 2
    SRV._ann_tick(dt.datetime(2026, 11, 4, 20, 30))
    assert ran[-1] == "all"
    n0 = len(ran)
    SRV._ann_tick(dt.datetime(2026, 11, 7, 9, 0))                   # 토요일 아침 — 할 일 없음
    assert ran[n0:] == []


def test_cons_done_needs_successful_run(monkeypatch, tmp_path):
    _srv(monkeypatch, tmp_path)
    assert not SRV._ann_cons_done("20261104")
    (tmp_path / "cons_state.json").write_text(json.dumps({"_run": {"at": "2026-11-04T06:15:00", "ok": 0}}), encoding="utf-8")
    assert not SRV._ann_cons_done("20261104")                      # 오늘 돌았지만 다 실패 — 끝난 날이 아니다
    (tmp_path / "cons_state.json").write_text(json.dumps({"_run": {"at": "2026-11-04T06:15:00", "ok": 900}}), encoding="utf-8")
    assert SRV._ann_cons_done("20261104") and not SRV._ann_cons_done("20261105")


def test_alert_retries_failed_toast(monkeypatch, tmp_path):
    _srv(monkeypatch, tmp_path)
    (tmp_path / "result.json").write_text(json.dumps({"upcoming": [{"code": "123456", "name": "가나", "d": "20261105", "src": "예고"}]}), encoding="utf-8")
    calls = []
    monkeypatch.setattr(SRV, "_ann_toast", lambda title, body: (calls.append(1), False)[1])
    for m in range(5):
        SRV._ann_alert(dt.datetime(2026, 11, 4, 18, m))
    assert len(calls) == SRV.ANN_ALERT_TRIES                       # 띄우지 못하면 몇 번까지만 다시
    sent = json.loads((tmp_path / "alerts.json").read_text(encoding="utf-8"))
    assert sent["123456|20261105"]["toast"] is False and sent["123456|20261105"]["tries"] == SRV.ANN_ALERT_TRIES


def test_detail_uses_clicked_row_and_letter_codes(monkeypatch, tmp_path):
    _srv(monkeypatch, tmp_path)
    res = {"season": "202609", "rows": [{"code": "0126Z0", "key": "202606", "d": "20260728", "months": 3, "v": {"op": 1}},
                                        {"code": "0126Z0", "key": "202609", "d": "20261028", "months": 3, "v": {"op": 2}}]}
    (tmp_path / "result.json").write_text(json.dumps(res), encoding="utf-8")
    monkeypatch.setattr(SRV, "_px_file", lambda code: {})
    monkeypatch.setattr(SRV, "READONLY", True)
    assert SRV.ann_detail("0126Z0", "202606")["row"]["d"] == "20260728"
    assert SRV.ann_detail("0126z0")["row"]["d"] == "20261028"       # 분기를 안 주면 마지막 줄 · 소문자도 받는다
    assert SRV.ann_detail("００５９３０").get("error") and SRV.ann_detail("../x").get("error")
    assert SRV.ann_change({"code": "0126z0", "on": True})["codes"] == ["0126Z0"]
