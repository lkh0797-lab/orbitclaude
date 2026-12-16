# -*- coding: utf-8 -*-
"""신호판.py — 신호 함수 · 문턱이 그 탭과 같음 · K 와 순위 · 해석 줄 (2026-10-20)."""
import os
import re
import sys
import importlib.util as ilu

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)


def _load(name):
    sp = ilu.spec_from_file_location(name, os.path.join(BASE, name + ".py"))
    m = ilu.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


KM = _load("신호판")
TOP = _load("탑픽")


def _src(rel):
    with open(os.path.join(BASE, rel), "r", encoding="utf-8") as fh:
        return fh.read()


def test_thresholds_match_their_tabs():
    """문턱은 그 탭 것 그대로 — 탑픽 TH · 서버 VAL_* · 엇갈림 백테스트 M_TH/P_TH · 궤도 ORBIT_TIERS · 저평가 DRISK_RED."""
    assert KM.TH["op_yoy"] == TOP.TH["op_yoy"] and KM.TH["rev_yoy"] == TOP.TH["rev_yoy"]
    srv = _src("서버.py")
    assert re.search(r"^VAL_DD = -25\b", srv, re.M) and KM.TH["dd"] == -25
    assert re.search(r"^VAL_NI = -5\b", srv, re.M) and KM.TH["ni"] == -5
    assert re.search(r"^VAL_MIN = 50\b", srv, re.M) and KM.TH["score"] == 50
    assert re.search(r'ORBIT_TIERS = \[\(2\.0, "격변"\), \(1\.5, "큼"\)', srv) and KM.TH["text_x"] == 1.5
    assert re.search(r'DRISK_RED = \{?[^\n]*"상폐 절차"', srv) and set(KM.RISK_RED) == {"상폐 절차", "보고서 없음", "작전주 꼴"}
    gap = _src(os.path.join("도구", "엇갈림_백테스트.py"))
    assert re.search(r"^M_TH, P_TH = 0\.5, 5\.0", gap, re.M) and (KM.TH["gap_m"], KM.TH["gap_p"]) == (0.5, 5.0)
    assert abs(KM.TH["su"] - 200 / 3) < 1e-9


def test_bead_kinds_and_order():
    assert [b["key"] for b in KM.BEADS] == ["exp", "su", "earn", "text", "gap", "val", "dip", "chain", "chart", "rep"]
    assert KM.BASE_KEYS == ["su", "gap", "val", "dip", "chain"] and KM.REF_KEYS == ["exp", "earn", "text", "chart", "rep"]
    assert all(b["rule"] and b["ev"] and b["tab"] and b["plain"] for b in KM.BEADS)
    assert all(g["rule"] and g["ev"] and g["plain"] for g in KM.GATES)           # 화면 상자 첫 줄(뜻) — 숫자는 '자세히 보기'로


def test_unknown_is_never_on():
    assert KM.bead_su(None) == {"on": False, "known": False, "stage": None}
    assert KM.bead_su({"reliable": False, "p_su": 90, "stage": "점화"})["known"] is False
    assert not KM.bead_val({"per": -3.0, "pct": 10.0})["known"]            # 적자
    assert not KM.bead_val({"per": 9.0, "pct": 10.0, "n": 5})["known"]     # 표본 8분기 미만
    assert not KM.bead_gap({"dm": None, "dp": -10})["known"]
    assert not KM.bead_chain({"custs": [{"code": "005930", "pct": 4.0, "p3": 99}]})["known"]     # 비중 10% 미만
    assert not KM.bead_rep({"up": 50, "n": 3})["known"]                    # 안 데워짐
    assert not KM.bead_earn({"A": True, "fin": True})["known"]             # 금융은 탑픽 적격 밖


def test_each_bead_threshold_edge():
    assert KM.bead_su({"reliable": True, "p_su": 66.7, "stage": "잠복"})["on"] and not KM.bead_su({"reliable": True, "p_su": 66.6, "stage": "잠복"})["on"]
    assert not KM.bead_su({"reliable": True, "p_su": 90, "stage": "둔화"})["on"]
    assert KM.bead_val({"per": 9.0, "pct": 30.0, "n": 12})["on"] and not KM.bead_val({"per": 9.0, "pct": 30.1, "n": 12})["on"]
    assert KM.gap_of(0.5, -5) == "blue" and KM.gap_of(0.4, -5) is None and KM.gap_of(-0.5, 5) == "magenta" and KM.gap_of(0.5, 5) is None
    assert KM.bead_gap({"dm": 1.2, "dp": -20})["on"] and not KM.bead_gap({"dm": -1.2, "dp": 20})["on"]
    assert KM.bead_dip({"tier": "저평가", "score": 61})["on"] and not KM.bead_dip({"tier": "관찰", "score": 61})["on"]
    d = KM.bead_dip(None)
    assert d["known"] and not d["on"] and d["fell"] is False
    assert KM.bead_chain({"custs": [{"code": "005930", "name": "삼성전자", "pct": 26.0, "p3": 90}]})["on"]
    assert not KM.bead_chain({"custs": [{"code": "005930", "name": "삼성전자", "pct": 26.0, "p3": 89.9}]})["on"]
    assert KM.bead_earn({"A": False, "B": True, "ttm_g": 12.0})["on"] and not KM.bead_earn({"A": False, "B": False})["on"]
    assert KM.bead_text({"x": 1.5, "tier": "큼"})["on"] and not KM.bead_text({"x": 1.49, "tier": "평소"})["on"]
    assert KM.bead_exp({"clue": True, "grade": "A", "cur": 31.0})["on"] and not KM.bead_exp({"clue": False})["on"]
    assert KM.bead_rep({"warm": True, "up": 20.0, "n": 2})["on"] and not KM.bead_rep({"warm": True, "up": 19.9, "n": 2})["on"] and not KM.bead_rep({"warm": True, "up": 40, "n": 1})["on"]
    assert KM.bead_chart({"has_journal": True, "rows": [{"pattern": "cup_with_handle", "asof": "20261020"}]})["on"] and not KM.bead_chart({"has_journal": True, "rows": []})["on"]


def _inp(**kw):
    base = {"code": "000001", "name": "가", "cap_rank": 100}
    base.update(kw)
    return base


def test_string_counts_base_and_ref_and_gates():
    s = KM.string(_inp(syn={"reliable": True, "p_su": 80, "stage": "점화", "btb": 1.9, "cover_chg": 0.4},
                       val={"per": 8.0, "pct": 12.0, "n": 20}, gap={"dm": 2.0, "dp": -15.0}, dip={"tier": "관찰", "score": 40, "dd": -30},
                       earn={"A": True, "op_yoy": 35, "rev_yoy": 8}, risk={"level": None, "flags": [], "kis": []}))
    assert s["k"] == 3 and s["k_ref"] == 1 and s["n_known"] == 4 and not s["gated"] and s["rank_key"][:3] == (False, -3, -1)
    g = KM.string(_inp(syn={"reliable": True, "p_su": 80, "stage": "둔화"}, gap={"dm": -1.0, "dp": 12.0},
                       risk={"level": "작전주 꼴", "flags": ["희석 — CB 발행 (12개월, 마지막 2026-08-12)"], "kis": ["관리종목"]}))
    assert [x["key"] for x in g["gates"]] == ["risk", "slow", "magenta"] and g["gated"] and g["k"] == 0
    assert "공시 위험 작전주 꼴" in g["gates"][0]["why"] and "희석: CB 발행" in g["gates"][0]["why"] and "증권사 상태 관리종목" in g["gates"][0]["why"]
    assert g["rank_key"][0] is True            # 빨간불은 맨 뒤


def test_rank_key_orders_k_then_ref_then_cap():
    a = KM.string(_inp(code="A", cap_rank=300, val={"per": 8, "pct": 10, "n": 20}, gap={"dm": 1, "dp": -10}))
    b = KM.string(_inp(code="B", cap_rank=5, val={"per": 8, "pct": 10, "n": 20}))
    c = KM.string(_inp(code="C", cap_rank=5, val={"per": 8, "pct": 10, "n": 20}, earn={"B": True}))
    d = KM.string(_inp(code="D", cap_rank=None, val={"per": 8, "pct": 10, "n": 20}, earn={"B": True}))
    assert sorted([b, a, d, c], key=lambda s: s["rank_key"]) == [a, c, d, b]


def test_explain_lines_carry_numbers_and_tab_names():
    row = _inp(syn={"reliable": True, "p_su": 72.4, "stage": "점화", "btb": 1.9, "cover_chg": 0.6}, val={"per": 9.6, "pct": 23.0, "n": 20},
               gap={"dm": 1.8, "dp": -22.0, "label": "2026Q2"}, dip={"tier": "저평가", "score": 58.2, "dd": -31.0, "ni_yoy": 12.0},
               chain={"custs": [{"code": "005930", "name": "삼성전자", "pct": 26.0, "p3": 96.0}], "year": "2026-06"},
               earn={"A": False, "B": False, "op_yoy": 4.0, "rev_yoy": 2.0, "label": "2026Q2"}, text={"x": 2.3, "tier": "격변", "label": "반기보고서", "stamp": "2026-06", "gist": "신규 수주 공시함"},
               exp=None, chart={"has_journal": True, "rows": []}, rep={"warm": True, "up": 27.0, "n": 3}, risk={}, mine={"watch": True, "pick": {
               "v": {"first": "20261002", "entry_d": "20261005", "now": [5.31, 2.1, 12], "to": "20261021", "n": 10, "last": "20261021", "stalled": False, "noprice": False},
               "t": {"first": "20261021", "entry_d": None, "now": None, "due": "20261023", "n": 1, "last": "20261021", "stalled": False, "noprice": False,
                     "pats": ["60일선 수급 돌파"]}}})
    e = dict(KM.explain(row))
    assert e["요약"].startswith("근거 신호 5개 켜짐(관측 가능 5/5) · 참고 2개 · 빨간불 없음")
    assert e["● 수주"].startswith("수주 부분 72점(상⅓ = 67↑) — 북투빌 1.9배 · 잔고/연매출 1년 +0.6년 · 단계 점화 [호재기업]")
    assert e["● 값"] == "PER 9.6배 — 자기 과거 PER 가운데 23% 자리(30 이하 = 싸다) [가속도]"
    assert e["● 엇갈림"] == "이익률 1년 +1.8%p · 주가 1년 −22% (2026Q2) — 파랑(이익률↑ · 주가↓) [가속도]".replace("−", "-")
    assert e["● 눌림"].startswith("저평가 저평가 점수 58 · 52주 고점 대비 -31% · 순이익 1년 +12%")
    assert e["● 사슬"].startswith("고객 삼성전자(매출의 26%, 3개월 상위 4%) 가 올랐다 (2026-06 매출처 표)")
    assert e["○ 실적"].startswith("영업이익 YoY +4% · 매출 +2% — A(+20 · +5) 도 B(신고점) 도 아님 (2026Q2)")
    assert e["● 글"].startswith("2026-06 반기보고서 평소 대비 2.3× (격변) — 신규 수주 공시함")
    assert e["◌ 수출"].startswith("통관 통로 없음") and e["○ 차트"].startswith("최근 7일 스캔에 없음") and e["● 리포트"].startswith("증권사 3곳 목표가 평균 상승여력 +27%")
    assert e["내 기록"] == ("관심 장부에 있다 · 저평가로 처음 뽑힌 10-02 → 10-05 종가부터 10-21까지 +5.3%(전 종목 중앙 대비 +2.1%p, 12거래일, 기록 10일) [기록 채점]"
                          " · 차트 발굴에 처음 잡힌 10-21(60일선 수급 돌파) — 아직 진입 전, 첫 숫자 10-23(기록 1일) [기록 채점]")
    assert "판정" not in e["내 기록"]


def test_explain_gated_row_lists_gates():
    row = _inp(syn={"reliable": True, "p_su": 10, "stage": "둔화"}, gap={"dm": -2.0, "dp": 30.0}, risk={"level": "작전주 꼴"})
    e = KM.explain(row)
    keys = [k for k, _ in e]
    assert keys[0] == "요약" and "빨간불 위험" in keys and "빨간불 둔화" in keys and "빨간불 자홍" in keys
    assert dict(e)["빨간불 자홍"] == "이익률 1년 -2.0%p 인데 주가 1년 +30%"


def test_counts():
    rows = [{"string": KM.string(_inp(code="A", val={"per": 8, "pct": 10, "n": 20}))}, {"string": KM.string(_inp(code="B", risk={"level": "상폐 절차"}))}]
    c = KM.counts(rows)
    assert c["beads"]["val"] == {"on": 1, "known": 1} and c["beads"]["dip"]["known"] == 2 and c["gates"]["risk"] == 1 and c["k"] == {"0": 1, "1": 1}


# ---------------------------------------------------------------- 재료 고침(2026-12-16) — 단면 · 값 · 못 읽은 것 가르기 · 재료 날짜
def test_xs_date_picks_day_most_have_not_newest():
    """파일이 반쯤만 새로 받아진 때 — 12-16 봉 493곳 · 12-15 607곳이면 12-15(거의 모두가 가진 날). 오래 끊긴 회사는 고르기에서 뺀다."""
    assert KM.xs_date(["20261216"] * 493 + ["20261215"] * 607 + ["20260901"] * 50) == "20261215"
    assert KM.xs_date(["20261216"] * 950 + ["20261215"] * 50) == "20261216"
    assert KM.xs_date([]) is None and KM.xs_date([None, ""]) is None


def test_xs_stats_anchors_on_the_day_not_last_bar():
    """닻 = 기준일 D — 52주 · 1 · 3 · 6개월을 D 에서 센다(밸류체인 px_stats 와 같은 칸 · 반올림). D 뒤 봉은 안 본다."""
    s = [("20251201", 100.0), ("20260915", 120.0), ("20261210", 90.0), ("20261215", 80.0), ("20261216", 70.0)]
    st = KM.xs_stats(s, "20261215")
    assert st["d"] == "20261215" and st["px"] == 80.0 and st["hi"] == 120.0 and st["hd"] == "20260915" and st["dd"] == -33.3
    assert st["r3"] == -33.3 and st["r6"] == -20.0 and st["r1"] == -33.3          # 91일 앞 = 09-15 종가 · 182일 앞 = 25-12-01 종가
    assert KM.xs_stats(s, "20251130") is None                                       # D 앞 봉 없음
    assert KM.xs_stats([("20240102", 50.0)], "20261215")["dd"] == 0.0               # 1년 넘게 끊김 — 그 봉 하나


def test_xs_build_ranks_late_but_not_halted():
    """하루 늦은 파일(마지막 봉 D 앞, 7일 안)은 마지막 종가로 자리를 받고, 7일 넘게 끊긴 회사(거래 정지)만 자리가 빈다."""
    base = [("20260601", 10.0), ("20260916", 10.0)]
    ser = {"A": base + [("20261215", 12.0)], "B": base + [("20261212", 11.0)], "C": base + [("20261120", 15.0)], "D": base + [("20261215", 9.0), ("20261216", 9.5)]}
    b = KM.xs_build(ser, "20261215")
    R = b["rows"]
    assert b["date"] == "20261215" and b["n"] == 4 and b["n_late"] == 2 and b["n_stale"] == 1
    assert R["B"]["late"] and not R["B"]["stale"] and R["B"]["p3"] is not None
    assert R["C"]["stale"] and R["C"]["p3"] is None and R["C"]["r3"] == 50.0
    assert R["D"]["px"] == 9.0 and (R["A"]["p3"], R["B"]["p3"], R["D"]["p3"]) == (100, 67, 33)   # 그 값 이하 비율(xs_ranks 와 같은 식)


def test_val_input_carries_reason_and_uses_validated_window():
    """값 재료 — DRK.now_per 결과 + 원장 PER 이력(검증과 같은 최근 40분기 · 8분기↑). 못 재면 까닭(why)을 줄에 그대로."""
    DRK = _load("드러켄밀러")
    SYN = _load("시너지")
    assert KM.VAL_WIN == DRK.NOW_PCT_WIN == SYN.VALUE_WIN == 40 and KM.TH["val_n"] == DRK.NOW_PCT_MIN == SYN.VALUE_MIN
    pts = [{"PER_TTM": 10.0 + i} for i in range(12)] + [{"PER_TTM": 5.0, "품질": ["cut"]}, {"PER_TTM": -3.0}]
    v = KM.val_input(pts, {"per": 10.5, "pct": 8.3, "eps_label": "2026Q3", "date": "20261215"})
    assert v == {"per": 10.5, "pct": 8.3, "n": 12, "date": "20261215", "q": "2026Q3", "why": None}
    b = KM.bead_val(v)
    assert b["on"] and b["q"] == "2026Q3"
    assert dict([KM._line("val", b, {})])["● 값"] == "PER 10.5배 — 자기 과거 PER 가운데 8% 자리(30 이하 = 싸다) · EPS 2026Q3 · 12-15 종가 [가속도]"
    loss = KM.val_input(pts, {"per": None, "reason": "적자(최근 4분기 EPS 합 ≤ 0)", "eps_label": "2026Q3"})
    assert loss["why"].startswith("적자") and not KM.bead_val(loss)["known"]
    assert KM._line("val", KM.bead_val(loss), {})[1].startswith("적자(최근 4분기 EPS 합 ≤ 0)")
    assert KM.val_input(pts, {"per": 9.0, "pct": 1.0, "stale": True})["why"].startswith("원장을 쌓은 뒤 주가 자료가 다시 보정됨")
    assert KM.val_input([], None)["why"].startswith("가속도 원장 없음")
    few = KM.val_input(pts[:5], {"per": 9.0, "pct": None, "eps_label": "2026Q3"})
    assert few["pct"] is None and few["per"] == 9.0 and "8분기 미만" in few["why"] and not KM.bead_val(few)["known"]


def test_dip_out_reasons_split_known_and_unknown():
    """저평가 후보 밖 — 끝까지 잰 판정(안 빠짐 · 이익 못 지킴 · …)은 꺼짐(관측 가능), 재지 못한 것(재무 표 · 최근 분기 · 주가 없음)은 자료 없음.
    예전엔 후보 밖이 모두 '−25% 안 빠짐'이었다(빠진 458곳까지)."""
    for o in KM.DIP_OUT_KNOWN:
        b = KM.bead_dip({"out": o, "dd": -40.0})
        assert b["known"] and not b["on"] and b["out"] == o
    for o in KM.DIP_OUT_UNKNOWN:
        assert not KM.bead_dip({"out": o})["known"]
    up = KM.bead_dip({"out": "up", "dd": -12.0})
    assert up["fell"] is False and KM._line("dip", up, {})[1] == "52주 고점 대비 -12% — −25% 안 빠짐(저평가 후보 밖) [저평가]"
    ni = KM.bead_dip({"out": "ni", "dd": -59.0, "ni_yoy": -40.0})
    assert ni["fell"] is True and KM._line("dip", ni, {})[1] == "52주 고점 대비 -59% 빠졌지만 저평가 후보 밖 — 순이익 1년 -40%(−5% 밑, 이익 못 지킴) [저평가]"
    st = KM.bead_dip({"out": "stale", "dd": -30.0, "lab": "2025Q4"})
    assert KM._line("dip", st, {})[0] == "◌ 눌림" and "재지 못함 (마지막 2025Q4)" in KM._line("dip", st, {})[1]
    assert KM.bead_dip({"out": "nodata"})["fell"] is None
    old = KM.bead_dip(None)                                   # 옛 뜻 — 그대로(꺼짐 · 안 빠짐)
    assert old["known"] and old["fell"] is False and KM._line("dip", old, {})[1].startswith("52주 고점 −25% 안 빠짐")


def test_unreadable_material_is_not_absent():
    """수출 결과를 못 읽은 것 · 낡은 궤도 요약은 '통로 없음' · '직전 보고서 없음'과 다른 글 — 둘 다 자료 없음(◌)."""
    e = KM.bead_exp({"err": "수출 선행 계산 실패 — x"})
    assert not e["known"] and KM._line("exp", e, {})[1].startswith("수출 추적 결과를 못 읽음 — 수출 선행 계산 실패")
    assert KM._line("exp", KM.bead_exp(None), {})[1].startswith("통관 통로 없음")
    t = KM.bead_text({"why": "그 뒤 보고서 2건이 궤도 요약에 없음 — 궤도 탭에서 이 회사를 열면 다시 만든다"})
    assert not t["known"] and KM._line("text", t, {})[1].startswith("그 뒤 보고서 2건이 궤도 요약에 없음")
    assert KM._line("text", KM.bead_text(None), {})[1].startswith("견줄 직전 보고서가 없다")
    assert "why" not in KM.bead_text(None)                     # 빈 칸으로 결과 파일을 불리지 않는다


def test_material_staleness():
    import datetime as dt
    today = dt.date(2026, 12, 16)
    assert KM.quarter_due(today) == "2026Q3" and KM.quarter_due(dt.date(2026, 11, 13)) == "2026Q2"
    assert KM.quarter_due(dt.date(2026, 3, 30)) == "2025Q3" and KM.quarter_due(dt.date(2026, 3, 31)) == "2025Q4" and KM.quarter_due(dt.date(2026, 5, 15)) == "2026Q1"
    assert not KM.material("xs", "주가 단면", "20261212", "day", today)["stale"]          # 4일 — 주말 + 하루
    assert KM.material("syn", "수주", "20261123", "day", today)["stale"]
    assert KM.material("val", "값", "2026Q2", "q", today)["stale"] and not KM.material("val", "값", "2026Q3", "q", today)["stale"]
    assert KM.material("x", "없음", None, "day", today)["stale"] and not KM.material("rep", "리포트", "데워짐", "info", today)["stale"]
