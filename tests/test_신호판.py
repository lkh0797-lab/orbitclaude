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
    assert KM.BASE_KEYS == ["su", "gap", "dip", "chain"] and KM.REF_KEYS == ["exp", "earn", "text", "val", "chart", "rep"]     # VERSION 2 — 값은 참고(G-5)
    assert KM.VERSION == 3      # 2026-12-17 V3 — 엇갈림 파랑 = 분기 말 다리 · 자홍 = 판정일 다리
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
    assert s["k"] == 2 and s["k_ref"] == 2 and s["n_known"] == 3 and not s["gated"] and s["rank_key"][:4] == (3, False, -2, -2)   # 값은 참고 · 세 겹 재료 없음 = 묶음 D
    g = KM.string(_inp(syn={"reliable": True, "p_su": 80, "stage": "둔화"}, gap={"dm": -1.0, "dp": 12.0},
                       risk={"level": "작전주 꼴", "flags": ["희석 — CB 발행 (12개월, 마지막 2026-08-12)"], "kis": ["관리종목"]}))
    assert [x["key"] for x in g["gates"]] == ["risk", "slow", "magenta"] and g["gated"] and g["k"] == 0
    assert "공시 위험 작전주 꼴" in g["gates"][0]["why"] and "희석: CB 발행" in g["gates"][0]["why"] and "증권사 상태 관리종목" in g["gates"][0]["why"]
    assert g["rank_key"][1] is True            # 같은 묶음 안에서 빨간불은 맨 뒤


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
    assert e["요약"].startswith("근거 신호 4개 켜짐(관측 가능 4/4) · 참고 3개 · 빨간불 없음")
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
    assert c["beads"]["val"] == {"on": 1, "known": 1} and c["beads"]["dip"]["known"] == 2 and c["gates"]["risk"] == 1 and c["k"] == {"0": 2}
    assert c["tier"] == {"A": 0, "B": 0, "C": 0, "D": 2} and c["fit"]["body"] == {"unk": 1, "no": 1}


# ---------------------------------------------------------------- 재료 고침(2026-12-16) — 단면 · 값 · 못 읽은 것 가르기 · 재료 날짜
def test_xs_date_picks_day_most_have_not_newest():
    """파일이 반쯤만 새로 받아진 때 — 12-16 봉 493곳 · 12-15 607곳이면 12-15(거의 모두가 가진 날). 오래 끊긴 회사는 고르기에서 뺀다."""
    assert KM.xs_date(["20261216"] * 493 + ["20261215"] * 607 + ["20260901"] * 50) == "20261215"
    assert KM.xs_date(["20261216"] * 950 + ["20261215"] * 50) == "20261216"
    assert KM.xs_date([]) is None and KM.xs_date([None, ""]) is None
    # 15일 넘게 꺼졌다 켜 몇 곳만 새로 받은 순간 — 새 날 창 안이 과반이 안 되면 다음 늦은 날로(2026-12-17 검토)
    assert KM.xs_date(["20261216"] * 493 + ["20261130"] * 607) == "20261130"
    assert KM.xs_date(["20261216"] + ["20261130"] * 1099) == "20261130"
    assert KM.xs_date(["20261216"] * 999 + ["20240101"] * 101) == "20261216"       # 오래전 끊긴 파일은 모수에서 뺀다


def test_xs_stats_anchors_on_the_day_not_last_bar():
    """닻 = 기준일 D — 52주 · 1 · 3 · 6개월을 D 에서 센다(밸류체인 px_stats 와 같은 칸 · 반올림). D 뒤 봉은 안 본다."""
    s = [("20251201", 100.0), ("20260915", 120.0), ("20261210", 90.0), ("20261215", 80.0), ("20261216", 70.0)]
    st = KM.xs_stats(s, "20261215")
    assert st["d"] == "20261215" and st["px"] == 80.0 and st["hi"] == 120.0 and st["hd"] == "20260915" and st["dd"] == -33.3
    assert st["r3"] == -33.3 and st["r6"] == -20.0 and st["r1"] == -33.3          # 91일 앞 = 09-15 종가 · 182일 앞 = 25-12-01 종가
    assert KM.xs_stats(s, "20251130") is None                                       # D 앞 봉 없음
    assert KM.xs_stats([("20240102", 50.0)], "20261215")["dd"] == 0.0               # 1년 넘게 끊김 — 그 봉 하나
    # 마지막 봉이 기준일보다 앞(늦은 파일) — 수익률 닻은 그 봉이 아니라 D(검토 2026-12-17: 닻을 마지막 봉으로 되돌리면 깨져야 한다)
    late = [("20251201", 100.0), ("20260912", 120.0), ("20260915", 110.0), ("20261111", 95.0), ("20261112", 90.0)]
    st = KM.xs_stats(late, "20261215")
    assert st["d"] == "20261112" and st["px"] == 90.0
    assert st["r3"] == -18.2 and st["r1"] == 0.0     # D−91 = 09-15 종가 110 · D−30(11-15) 앞 마지막 = 11-12 (마지막 봉 닻이면 r3 −10.0 · r1 −18.2)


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
    assert KM.val_input([{"n": 1, "PER_TTM": None}], None)["why"].startswith("원장에 자료 분기 없음")   # 원장은 있는데 자료 분기 0(결산월 다름 · 리츠)
    assert KM.val_input([{"fs": True}], None)["why"].startswith("가속도 원장으로 지금 PER 을 못 셈")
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
    c = KM.bead_exp({"cut": "큰 통로의 통관 자료가 끊김"})                  # 읽었는데 끊김 — '못 읽음' 머리말이 아니다(2026-12-17)
    assert not c["known"] and "err" not in c and KM._line("exp", c, {})[1].startswith("통관 자료 끊김 — 큰 통로")
    t = KM.bead_text({"why": "그 뒤 보고서 2건이 궤도 요약에 없음 — 궤도 탭에서 이 회사를 열면 다시 만든다"})
    assert not t["known"] and KM._line("text", t, {})[1].startswith("그 뒤 보고서 2건이 궤도 요약에 없음")
    assert KM._line("text", KM.bead_text(None), {})[1].startswith("견줄 직전 보고서가 없다")
    assert "why" not in KM.bead_text(None)                     # 빈 칸으로 결과 파일을 불리지 않는다


def test_material_staleness():
    import datetime as dt
    today = dt.date(2026, 12, 16)
    assert KM.quarter_due(today) == "2026Q3" and KM.quarter_due(dt.date(2026, 11, 13)) == "2026Q2"
    # 기한 다음 날(밤 원장 반영 뒤)부터 · 주말 기한은 다음 평일로(2026-12-17 검토)
    assert KM.quarter_due(dt.date(2026, 3, 31)) == "2025Q3" and KM.quarter_due(dt.date(2026, 4, 1)) == "2025Q4"
    assert KM.quarter_due(dt.date(2026, 5, 15)) == "2025Q4" and KM.quarter_due(dt.date(2026, 5, 16)) == "2026Q1"
    assert KM.quarter_due(dt.date(2026, 8, 14)) == "2026Q1" and KM.quarter_due(dt.date(2026, 8, 15)) == "2026Q2"
    for d_ in (dt.date(2026, 11, 14), dt.date(2026, 11, 15), dt.date(2026, 11, 16)):          # 11-14 토 → 기한 11-16 월
        assert KM.quarter_due(d_) == "2026Q2" and not KM.material("val", "값", "2026Q2", "q", d_)["stale"]
    assert KM.quarter_due(dt.date(2026, 11, 17)) == "2026Q3"
    assert not KM.material("xs", "주가 단면", "20261212", "day", today)["stale"]          # 평일 2일
    # 평일로 센다 — 연말 휴장 · 신정 뒤, 설 연휴 뒤는 가장 새 재료가 안 묵음
    assert not KM.material("xs", "주가 단면", "20261230", "day", dt.date(2027, 1, 4))["stale"]
    assert not KM.material("xs", "주가 단면", "20260213", "day", dt.date(2026, 2, 19))["stale"]
    assert KM.material("xs", "주가 단면", "20261208", "day", today)["stale"]
    # 통관 달 — 20일부터 지난달 치, 그 전엔 지지난달 치
    assert KM.month_due(today) == "202610" and KM.month_due(dt.date(2026, 12, 20)) == "202611" and KM.month_due(dt.date(2027, 1, 5)) == "202611"
    assert not KM.material("exlead", "수출 통관", "202610", "m", today)["stale"] and KM.material("exlead", "수출 통관", "202610", "m", dt.date(2026, 12, 21))["stale"]
    # 저장된 칸을 오늘 기준으로 다시 판정
    m = KM.material("xs", "주가 단면", "20261215", "day", today)
    assert not m["stale"] and KM.rejudge([m], dt.date(2026, 12, 28))[0]["stale"] and not m["stale"]
    # 날짜와 무관한 빨강(bad) — 다시 판정해도 남는다(덩달아 하락 표 기준일 ≠ 판정일 등)
    b = KM.material("swept", "덩달아 하락", "20261216", "day", today, "노트", "표 기준일 12-16 ≠ 판정일 12-15")
    assert b["stale"] and b["bad"].startswith("표 기준일") and KM.rejudge([b], today)[0]["stale"] and "bad" not in KM.material("xs", "x", "20261216", "day", today)
    assert KM.material("syn", "수주", "20261123", "day", today)["stale"]
    assert KM.material("val", "값", "2026Q2", "q", today)["stale"] and not KM.material("val", "값", "2026Q3", "q", today)["stale"]
    assert KM.material("x", "없음", None, "day", today)["stale"] and not KM.material("rep", "리포트", "데워짐", "info", today)["stale"]


# ---------------------------------------------------------------- 세 겹(VERSION 2, 2026-12-16) — 본질 · 근거 · 시장 탓 낙폭
SW = _load("휩쓸림")


def _kn(n, days=45):
    """분기 n 의 기준일 — 분기 말 + 45일."""
    import datetime as dt
    return (KM._d8(KM._qend_n(n)) + dt.timedelta(days=days)).strftime("%Y%m%d")


def _ledger(n0, k, ni=10.0, rev=100.0, op=8.0, eq=400.0, stub=(), op_none=()):
    """분기 점 k 개 — 분기마다 지배순이익 ni(함수면 i 를 받는다) · 매출액 rev/4 · 영업이익 op/4(4분기 합 = rev · op) · 자본총계 eq.
    원장의 매출_TTM · 영업이익_TTM 도 같이 둔다(fin_summary 는 2026-12-17 부터 그날 아는 분기를 직접 더한다)."""
    out = []
    for i in range(k):
        n = n0 + i
        out.append({"n": n, "label": "%dQ%d" % (n // 4, n % 4 + 1), "기준일": _kn(n), "지배순이익": ni(i) if callable(ni) else ni, "fs": "CFS",
                    "매출액": rev / 4, "영업이익": None if i in op_none else op / 4, "매출_TTM": rev, "영업이익_TTM": op, "자본총계": eq,
                    "품질": ["stub"] if i in stub else []})
    return out


def test_fit_constants_are_the_swept_tab_rules():
    """세 겹이 빌려 쓰는 문턱 · 분류 = 덩달아 하락(휩쓸림.py) 그대로 — 200일 · 동료 5곳 · −20% · 금융 · 지주 · 분기 말."""
    assert (KM.FIT_STALE, KM.FIT_PEERS, KM.FIT_DROP) == (SW.FIN_STALE, SW.PEERS_MIN, SW.DROP) == (200, 5, -20.0)
    assert KM.FIN_KSIC == SW.FIN_KSIC and KM.HOLD_KSIC == SW.HOLD_KSIC and SW.SHARE == (0.25, 0.75)
    for k, b, nm in (("64191", None, "가"), ("26110", "영업이익", "나"), ("26110", "매출", "다"), ("71500", None, "라홀딩스"), ("64992", None, "마"), ("20", None, "SK지주")):
        assert KM.is_fin(k, b) == SW.is_fin(k, b) and KM.is_hold(k, nm) == SW.is_hold(k, nm)
    assert all(KM._qend_n(n) == SW.qend(n) for n in (8100, 8101, 8102, 8103))
    # ③ 이 읽는 표의 규칙판 — 휩쓸림.py 상수와 같다 · 표가 다르면 다른 칸을 적는다(2026-12-17)
    R = KM.SWEPT_RULES
    assert (R["v"], R["w"], R["drop"], tuple(R["share"]), R["peers_min"], R["fin_stale"]) == (SW.VERSION, SW.W, SW.DROP, SW.SHARE, SW.PEERS_MIN, SW.FIN_STALE)
    th = {"w": 120, "drop": -20.0, "share": [0.25, 0.75], "peers_min": 5, "fin_stale": 200, "val": [30.0, 75.0, 8]}
    assert KM.swept_rules_diff({"v": 1, "th": th}) == []
    assert KM.swept_rules_diff({"v": 2, "th": dict(th, w=60)}) == ["v 2 ≠ 1", "w 60 ≠ 120"]
    assert KM.swept_rules_diff({}) and KM.swept_rules_diff(None)
    assert KM.FIT_TOP == 90.0 and KM.FIT_BTB == 1.0 and KM.BODY_GATES == ("risk", "slow")


def test_fin_summary_point_in_time_ttm_and_stale():
    pts = _ledger(8096, 10, ni=lambda i: 10.0 + i)                     # 2024Q1 ~ 2026Q2
    t = _kn(8105)
    fs = KM.fin_summary(pts, t)
    assert fs["lab"] == "2026Q2" and fs["ni"] == 16 + 17 + 18 + 19 and fs["ni4"] == 12 + 13 + 14 + 15 and not fs["stale"]
    assert abs(fs["opm"] - 8.0) < 1e-9 and abs(fs["roe"] - fs["ni"] / 400 * 100) < 1e-9 and fs["revs"] == [100.0] * 7 + [None]   # L−7 창은 L−10(원장 밖)부터
    earlier = KM.fin_summary(pts, KM._shift8(t, 1))                    # 하루 앞 — 마지막 분기를 아직 몰랐다
    assert earlier["lab"] == "2026Q1" and earlier["ni"] == 15 + 16 + 17 + 18
    sb = KM.fin_summary(_ledger(8096, 10, stub=(8,)), t)
    assert sb["ni"] is None and sb["rev"] is None and sb["op"] is None    # 분할 신설 첫 기간이 끼면 4분기 합 없음(매출 · 영업이익도)
    assert sb["revs"][:2] == [None, None] and sb["revs"][2] == 100.0      # stub 분기(L−1)가 든 창만 모름
    assert KM.fin_summary(pts, "20271231")["stale"] and KM.fin_summary(pts, "20230101") is None
    big = KM.fin_summary(_ledger(8096, 10, op=-613.6), t)
    assert abs(big["opm"] + 613.6) < 1e-9                               # ±100% 상한 없음 — 등록 글(G-3)에 없던 규칙(2026-12-17 뺌)
    # 매출 · 영업이익 4분기 합도 그날 알던 분기만 — 앞 분기(2025Q4)가 뒤에 정정돼 기준일이 t 뒤면 원장 TTM 이 있어도 모른다
    am = _ledger(8096, 10)
    am[7]["기준일"] = "20270115"                                        # 정정 접수일 — t 뒤
    fa = KM.fin_summary(am, t)
    assert fa["lab"] == "2026Q2" and fa["rev"] is None and fa["op"] is None and fa["opm"] is None and fa["ni"] is None
    assert fa["revs"][0] is None and fa["revs"][4] == 100.0           # L−4 창(2024Q4~2025Q3)은 다 안다
    zero = _ledger(8096, 10)
    zero[9]["매출액"] = 0.0
    fz = KM.fin_summary(zero, t)
    assert fz["rev"] is None and fz["op"] == 8.0                         # 원장 매출_TTM 과 같은 규칙 — 매출 0 분기가 끼면 없음(영업이익 합은 그대로)
    assert fz["revs"][0] is None and fz["revs"][1] == 100.0              # 업황 8분기도 매출 0 분기가 든 창만 모름
    assert KM.fin_summary(_ledger(8096, 10, eq=-5.0), t)["roe"] is None


def test_body_rules_and_magenta_is_not_body():
    fs = KM.fin_summary(_ledger(8096, 10), _kn(8105))
    assert KM.body_of(fs, [])["v"] == "yes"
    assert KM.body_of(fs, [{"key": "magenta", "name": "자홍"}])["v"] == "yes"           # G-1 — 자홍은 주가 조건
    assert KM.body_of(fs, [{"key": "risk", "name": "위험"}]) == {"v": "no", "why": "빨간불 위험"}
    assert KM.body_of(fs, [{"key": "slow", "name": "둔화"}])["v"] == "no"
    cut = KM.fin_summary(_ledger(8096, 10, ni=lambda i: 10.0 if i < 6 else 9.4), _kn(8105))    # 4분기 합 40 → 37.6 = −6%
    assert KM.body_of(cut, [])["v"] == "no" and "−5% 밑" in KM.body_of(cut, [])["why"]
    ok = KM.fin_summary(_ledger(8096, 10, ni=lambda i: 10.0 if i < 6 else 9.6), _kn(8105))     # −4%
    assert KM.body_of(ok, [])["v"] == "yes"
    loss = KM.fin_summary(_ledger(8096, 10, ni=-1.0), _kn(8105))
    assert KM.body_of(loss, [])["v"] == "no"
    opl = KM.fin_summary(_ledger(8096, 10, op=-3.0), _kn(8105))
    assert KM.body_of(opl, [])["why"].startswith("영업이익 4분기 합 적자")
    turn = KM.fin_summary(_ledger(8096, 10, ni=lambda i: -5.0 if i < 6 else 10.0), _kn(8105))
    assert KM.body_of(turn, [])["v"] == "yes" and "흑자 전환" in KM.body_of(turn, [])["why"]
    short = KM.fin_summary(_ledger(8100, 5), _kn(8104))                 # 1년 전 4분기 합 모름
    assert KM.body_of(short, [])["v"] == "unk"
    assert KM.body_of(KM.fin_summary(_ledger(8096, 10), "20271231"), [])["v"] == "unk"     # 200일 넘게 묵음
    assert KM.body_of(None, [])["v"] == "unk"
    # 2026-12-17 — 등록 글대로: 매출 줄이 있는데 영업이익 4분기 합을 모르면 모름 · 정확히 −5% 는 맞다
    opu = KM.fin_summary(_ledger(8096, 10, op_none=(8,)), _kn(8105))
    assert opu["op"] is None and opu["rev"] is not None
    assert KM.body_of(opu, []) == {"v": "unk", "why": "흑자 · 영업이익 4분기 합을 모름(2026Q2)"}
    m5 = KM.fin_summary(_ledger(8096, 10, ni=lambda i: 25.0 if i < 6 else 23.75), _kn(8105))   # 100 → 95
    assert (m5["ni"] / m5["ni4"] - 1) * 100 < -5.0 and KM.body_of(m5, [])["v"] == "yes"
    assert KM.body_of(None, [], "원장에 자료 분기 없음(결산월이 달라 못 쌓음 · 리츠 등)")["why"].startswith("원장에 자료 분기 없음")
    # 매출 줄이 있는 회사 = 금융 아님 — 매출 합이 None(매출 0 · 빠진 분기)이어도 영업이익 조건을 본다(오름테라퓨틱 꼴, 2026-12-17)
    nr = dict(fs, rev=None, op=-678.0)
    assert KM.body_of(nr, [])["why"].startswith("영업이익 4분기 합 적자")
    assert KM.body_of(dict(fs, rev=None, op=None), [])["v"] == "unk"
    # 금융 분류라도 매출 4분기 합을 알면(지주 · 증권 · 창투) 매출 줄이 있는 회사 — 영업이익 조건을 본다(한진칼 2022-11 꼴)
    assert KM.body_of(dict(fs, op=-676.0, fin=True), [])["why"].startswith("영업이익 4분기 합 적자")
    assert KM.body_of(dict(fs, op=None, fin=True), [])["v"] == "unk"
    # 금융이면서 매출 합도 모르면(은행 · 보험 — 매출 줄 없음) 영업이익 조건을 안 본다
    assert KM.body_of(dict(fs, rev=None, op=-5.0, fin=True), [])["v"] == "yes" and KM.body_of(dict(fs, rev=None, op=None, fin=True), [])["v"] == "yes"
    # 판정 순서: 영업이익 합 모름이 −5% 넘게 준 '아니다' 보다 먼저 끝난다(설계 문서 §1 덧글 — 묶음 영향 없음)
    assert KM.body_of(dict(fs, op=None, ni=90.0, ni4=100.0), [])["v"] == "unk"


def test_fs_none_why_splits_no_ledger_and_no_data_quarters():
    """fs 가 None 인 까닭 — 원장 없음 · 원장은 있는데 자료 분기 0(val_input 과 같은 가름) · 그날 아는 분기 없음."""
    assert KM.fs_none_why(None, "20261215") == "가속도 원장 없음" and KM.fs_none_why([], "20261215") == "가속도 원장 없음"
    assert KM.fs_none_why([{"n": 8100}], "20261215").startswith("원장에 자료 분기 없음")
    assert KM.fs_none_why([{"n": 8100, "fs": "CFS", "기준일": "20270101"}], "20261215").startswith("그날(20261215) 알던 원장 분기 없음")
    f = KM.fit_inputs("A", None, "26", {}, {}, None, None, "원장에 자료 분기 없음(결산월이 달라 못 쌓음 · 리츠 등)")
    assert f["top"]["why"].startswith("원장에 자료 분기 없음") and f["fs_why"].startswith("원장에 자료 분기 없음")
    fit = KM.fit_of(dict(f, syn=None))
    assert fit["body"]["why"].startswith("원장에 자료 분기 없음")


def _fs(revs, opm=10.0, roe=10.0, fin=False, hold=False, stale=False):
    return {"lab": "2026Q3", "stale": stale, "fin": fin, "hold": hold, "revs": revs, "opm": opm, "roe": roe}


def test_industry_peers_and_self_four_quarters():
    grow, flat = [180.0, 170, 160, 150, 140, 130, 120, 110], [100.0] * 8
    peers = {"P%d" % i: _fs(grow) for i in range(5)}
    sec = {c: "26" for c in peers}
    for me, revs, want in (("A", grow, "yes"), ("B", flat, "no"), ("C", [None] + grow[1:], "unk")):
        fsums = dict(peers, **{me: _fs(revs)})
        tots = KM.industry_totals(fsums, dict(sec, **{me: "26"}))
        r = KM.ind_of(me, fsums[me], "26", tots)
        assert r["v"] == want and r["peers"] == 5, (me, r)
    fsums = dict(peers, A=_fs(grow))
    tots = KM.industry_totals(fsums, dict(sec, A="26"))
    assert tots["26"]["n"] == 6 and KM.ind_of("A", fsums["A"], "26", tots)["peer_up"] == 4          # 자기는 빼고 센다
    few = {"P%d" % i: _fs(grow) for i in range(4)}
    assert KM.ind_of("A", _fs(grow), "26", KM.industry_totals(dict(few, A=_fs(grow)), {c: "26" for c in list(few) + ["A"]}))["v"] == "unk"
    down = {"P%d" % i: _fs(list(reversed(grow))) for i in range(5)}
    assert KM.ind_of("A", _fs(grow), "26", KM.industry_totals(dict(down, A=_fs(grow)), {c: "26" for c in list(down) + ["A"]}))["v"] == "no"
    half = [180.0, 170, 120, 110, 140, 130, 160, 150]                   # 동료 합 — 4분기 중 2분기만 ↑
    mix = {"P%d" % i: _fs(half) for i in range(5)}
    r = KM.ind_of("A", _fs(grow), "26", KM.industry_totals(dict(mix, A=_fs(grow)), {c: "26" for c in list(mix) + ["A"]}))
    assert r["v"] == "no" and r["peer_up"] == 2
    assert KM.ind_of("F", _fs(grow, fin=True), "64", {})["v"] == "unk"
    assert "F" not in KM.industry_totals({"F": _fs(grow, fin=True)}, {"F": "64"}).get("64", {"who": set()})["who"]


def test_top_is_both_opm_and_roe_top_ten_percent():
    fsums = {"C%d" % i: _fs([1.0] * 8, opm=float(i), roe=float(i)) for i in range(1, 11)}
    sec = {c: "26" for c in fsums}
    ranks = KM.industry_ranks(fsums, sec)
    assert KM.top_of(fsums["C10"], "26", ranks)["v"] == "yes"                     # 가운데 자리 95
    assert KM.top_of(_fs([1.0] * 8, opm=10.0, roe=9.0), "26", ranks)["v"] == "no"  # ROE 85 — 둘 다여야
    five = {"C%d" % i: _fs([1.0] * 8, opm=float(i), roe=float(i)) for i in range(1, 6)}
    r5 = KM.industry_ranks(five, {c: "26" for c in five})
    assert KM.top_of(five["C5"], "26", r5)["v"] == "yes" and KM.top_of(five["C4"], "26", r5)["v"] == "no"   # 5곳이면 맨 위 하나(90)
    four = {"C%d" % i: _fs([1.0] * 8, opm=float(i), roe=float(i)) for i in range(1, 5)}
    assert KM.top_of(four["C4"], "26", KM.industry_ranks(four, {c: "26" for c in four}))["v"] == "unk"
    fin = {"F%d" % i: _fs([None] * 8, opm=None, roe=float(i), fin=True) for i in range(1, 11)}
    assert KM.top_of(fin["F10"], "64", KM.industry_ranks(fin, {c: "64" for c in fin}))["v"] == "yes"       # 금융 — ROE 하나
    # 지주 규칙 없음(2026-12-17 — 등록 글에 없었다): 지주도 같은 잣대로 재고, 지주의 이익률도 순위 표본에 든다
    assert KM.top_of(_fs([1.0] * 8, opm=50.0, roe=50.0, hold=True), "26", ranks)["v"] == "yes"
    hr = KM.industry_ranks(dict(fsums, H=_fs([1.0] * 8, opm=3.0, roe=3.0, hold=True)), dict(sec, H="26"))
    assert len(hr["26"]["opm"]) == 11 and len(hr["26"]["roe"]) == 11
    assert KM.top_of(_fs([1.0] * 8, stale=True), "26", ranks)["v"] == "unk" and KM.top_of(None, "26", ranks)["v"] == "unk"
    # 까닭 글 — '상위 N%' 는 올림(문턱 못 넘은 89.9 가 '상위 10%' 로 안 보이게) · N곳은 지표마다 순위 표본 수
    opm20 = {"C%d" % i: _fs([1.0] * 8, opm=float(i), roe=float(i)) for i in range(1, 21)}
    roe_only = {"R%d" % i: _fs([1.0] * 8, opm=None, roe=100.0 + i, fin=True) for i in range(1, 3)}
    r = KM.industry_ranks(dict(opm20, **roe_only), {c: "26" for c in list(opm20) + list(roe_only)})
    t = KM.top_of(opm20["C19"], "26", r)                                   # 이익률 20곳 중 19등 = 92.5 · ROE 22곳 중 = 84.1
    assert t["v"] == "no" and t["n_opm"] == 20 and t["n"] == 22
    assert t["why"] == "업종 안 영업이익률 19.0%(20곳 가운데 상위 8%) · ROE 19.0%(22곳 가운데 상위 16%) — 상위 10% 안 아님"
    vals = [float(i) for i in range(1, 75)]                                # 74곳 안 67 = 가운데 자리 89.86(동진쎄미켐 꼴) — 반올림이면 '상위 10%'
    near = KM.top_of(_fs([1.0] * 8, opm=67.0, roe=74.0), "26", {"26": {"opm": vals, "roe": vals}})
    assert near["v"] == "no" and 89.8 < near["opm_p"] < 89.9 and "영업이익률 67.0%(74곳 가운데 상위 11%)" in near["why"]
    # 올림의 −1e-9 — 백분위 58(25곳 가운데 가운데 자리 14.5)이 부동소수로 57.99999999999999 → 100 − pc = 42.00000000000001 이 '43%' 로 안 찍히게
    eq25 = list(range(25))
    tp = KM.top_of({"stale": False, "fin": False, "opm": 14.0, "roe": 14.0}, "26", {"26": {"opm": eq25, "roe": eq25}})
    assert "(25곳 가운데 상위 42%)" in tp["why"] and "상위 43%" not in tp["why"]


def test_drop_reads_swept_row_and_does_not_assume_up():
    row = {"cls": "swept", "r": -30.5, "mkt_p": -26.6, "sec_p": -2.0, "own_p": -1.9, "share": 0.062}
    d = KM.drop_of(row)
    assert d["v"] == "yes" and d["share"] == 0.062 and "회사 몫 6.2%" in d["why"]
    # 반반인데 '회사 몫 75%' 로 찍히지 않게(ISC 0.747 · 진성티이씨 표에 0.75) — 소수 한 자리 · 25.1~74.9% 로 자른다(실제 값과 어긋나지 않게)
    dm = lambda c, s: KM.drop_of(dict(row, cls=c, share=s))["why"]
    assert "회사 몫 74.7%" in dm("mixed", 0.747) and "회사 몫 74.9%" in dm("mixed", 0.75) and "회사 몫 25.1%" in dm("mixed", 0.25)
    assert "회사 몫 25.2%" in dm("mixed", 0.252) and "회사 몫 75.0%" in dm("own", 0.75) and "회사 몫 75.0%" in dm("own", 0.749)
    assert "회사 몫 25.0%" in dm("swept", 0.251) and "회사 몫 12.0%" in dm("swept", 0.12) and "회사 몫 90.0%" in dm("own", 0.9)   # 시장 탓 25 쪽 · 회사 탓 75 쪽 자르기
    assert KM.drop_of(dict(row, cls="mixed"))["v"] == "half" and KM.drop_of(dict(row, cls="own"))["v"] == "no"
    assert KM.drop_of(None, -8.0)["v"] == "up" and KM.drop_of(None, -20.0)["v"] == "unk"           # 표에 없는데 −20% 넘게 빠짐 — 모름
    assert KM.drop_of(None, None)["v"] == "unk" and KM.drop_of({"cls": None, "r": -5.0})["v"] == "up"


def test_su_ground_combine_and_tier():
    assert KM.su_of(None)["v"] == "unk" and KM.su_of({"reliable": False, "btb": 3})["v"] == "unk"
    assert KM.su_of({"reliable": True, "btb": 1.0, "stage": "점화"})["v"] == "yes" and KM.su_of({"reliable": True, "btb": 0.99, "stage": "잠복"})["v"] == "no"
    assert KM.su_of({"reliable": True, "btb": 2.0, "stage": "둔화"})["v"] == "no"
    assert [KM.tier_of("yes", "yes", d) for d in ("yes", "half", "no", "up", "unk")] == ["A", "B", "C", "C", "C"]
    assert KM.tier_of("unk", "yes", "yes") == "D" and KM.tier_of("yes", "no", "yes") == "D" and KM.tier_of("yes", "unk", "yes") == "D"
    unk = {"v": "unk", "why": "x"}
    f = KM.fit_of({"syn": None, "ind": {"v": "no", "why": "x"}, "top": unk}, [])
    assert f["ground"]["v"] == "no"
    assert KM.fit_of({"syn": None, "ind": unk, "top": unk}, [])["ground"]["v"] == "unk"
    assert KM.fit_of({"syn": None, "ind": {"v": "yes", "why": "x"}, "top": {"v": "no", "why": "x"}}, [])["ground"]["v"] == "yes"


def test_string_ranks_tier_first_and_explains_three_layers():
    fs = KM.fin_summary(_ledger(8096, 10), _kn(8105))
    swept = {"cls": "swept", "r": -31.0, "mkt_p": -28.0, "sec_p": -1.0, "own_p": -2.0, "share": 0.06}
    a = _inp(code="A", fs=fs, ind={"v": "yes", "why": "업종 동료 7곳 매출 합 4분기 연속 ↑"}, top={"v": "no", "why": "x"}, drop=KM.drop_of(swept))
    d = _inp(code="D", cap_rank=1, gap={"dm": 2.0, "dp": -12.0}, dip={"tier": "저평가", "score": 60}, syn={"reliable": True, "p_su": 90, "stage": "점화", "btb": 2.0})
    sa, sd = KM.string(a), KM.string(d)
    assert sa["tier"] == "A" and sd["tier"] == "D" and sd["k"] == 3 and sa["k"] == 0
    assert sorted([sd, sa], key=lambda s: s["rank_key"]) == [sa, sd]                  # 묶음이 K 보다 먼저
    e = dict(KM.explain(a))
    assert e["묶음 A"].startswith("세 겹 모두") and e["① 본질 맞다"].startswith("흑자 · 지배순이익 4분기 합 1년 +0%")
    assert e["② 업황 맞다"].endswith("[가속도]") and e["② 수주 모름"].startswith("믿을 수 있는 수주 잔고 없음")
    assert e["③ 왜 빠졌나 — 시장 · 업종 탓"].startswith("120거래일 -31% = 시장 -28%")
    words = " ".join(v for _, v in KM.explain(a)) + " ".join(KM.TIER_TXT.values())
    assert not any(w in words for w in ("매수 기회", "바닥 신호", "기대 수익"))
    g = KM.string(_inp(code="G", fs=fs, gap={"dm": -1.0, "dp": 20.0}, ind={"v": "yes", "why": "x"}, drop=KM.drop_of(swept)))
    assert g["gated"] and g["tier"] == "A" and g["fit"]["body"]["v"] == "yes"         # 자홍 — 빨간불이지만 본질 판정엔 안 씀
    # 2026-12-17 검토 ui-02 · ui-07 — 묶음 글은 검증 판정 말('근거 있음')과 겹치지 않고, ① 의 출처 꼬리표는 그 까닭의 탭
    assert e["① 본질 맞다"].endswith("[가속도]") and not any("근거 있음" in t for t in KM.TIER_TXT.values())
    r = KM.string(_inp(code="R", fs=fs, ind={"v": "yes", "why": "x"}, drop=KM.drop_of(swept), syn={"reliable": True, "p_su": 10, "stage": "둔화"},
                       risk={"level": None, "flags": ["희석 — CB 발행 (12개월, 마지막 2026-08-12)"], "kis": []}))
    er = dict(KM.explain({"string": r}))
    assert r["fit"]["body"]["v"] == "no" and er["① 본질 아니다"] == "빨간불 위험 · 둔화 [저평가 · 호재기업]"
    assert KM._line("gap", KM.bead_gap({"dm": 1.0, "dp": -9.0, "label": "2026Q3"}), {"gap": {"pd": "20261215"}})[1].startswith("이익률 1년 +1.0%p · 주가 1년 -9% (2026Q3 · 분기 말 12-15 종가)")


def test_v3_blue_quarter_end_leg_magenta_judge_day_leg():
    """VERSION 3 — 파랑(근거 K)은 분기 말 다리(dp), 자홍 빨간불은 판정일 다리(dp_day). dp_day 없는 옛 입력은 dp 하나로 둘 다."""
    g = {"dm": 1.0, "dp": -12.0, "dp_day": 3.0, "label": "2026Q3", "pd": "20260930", "pd_day": "20261216"}
    b = KM.bead_gap(g)
    assert b["on"] and b["color"] == "blue" and b["dp_day"] == 3.0          # 판정일엔 올랐어도 분기 말 다리로 파랑
    b2 = KM.bead_gap(dict(g, dp=2.0, dp_day=-12.0))
    assert b2["known"] and not b2["on"] and b2["color"] is None             # 분기 말 뒤에 빠졌어도 파랑 아님(③ · 주가 칸이 보여 준다)
    m = dict(g, dm=-1.0, dp=-2.0, dp_day=9.0)                               # 분기 말엔 안 올랐는데 판정일엔 +9% — 자홍
    assert [x["key"] for x in KM.gates_of({"gap": m, "risk": {}, "syn": None})] == ["magenta"]
    assert KM.bead_gap(m)["color"] == "magenta"
    assert KM.gates_of({"gap": m, "risk": {}, "syn": None})[0]["why"] == "이익률 1년 -1.0%p 인데 주가 1년 +9%(판정일 12-16 종가)"
    assert not KM.gates_of({"gap": dict(m, dp=9.0, dp_day=-2.0), "risk": {}, "syn": None})   # 분기 말 다리는 자홍을 켜지 않는다
    assert KM.gates_of({"gap": {"dm": -1.0, "dp": 9.0}, "risk": {}, "syn": None})[0]["key"] == "magenta"   # 옛 입력(dp_day 없음)
    s = KM.string(_inp(gap=g))
    assert s["beads"]["gap"]["on"] and not s["gated"]
    t = KM._line("gap", s["beads"]["gap"], {"gap": g})[1]
    assert "분기 말 09-30 종가" in t and "판정일 12-16 종가 1년 +3%" in t, t
