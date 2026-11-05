# -*- coding: utf-8 -*-
"""가속도 원장 v6 의 분할 · 신설 첫 기간(품질 stub)을 원장 소비자 둘이 따른다 — 탑픽(전년 대비 · 흑자 전환) · 궤도 v2(전환 사건) (2026-11-06).
규칙은 드러켄밀러.series 의 YoY 고리와 같다: 4분기 앞이 stub 이면 그 값은 기저가 아니고, 비교 칸(_전)은 그 짧은 기간을 다시 적었을 때(_same_period)만 버린다 —
온전한 3개월로 다시 적었으면 쓴다. stub 표시는 druck 재빌드(2026-11-07 02:00) 뒤에야 캐시에 생겨 합성 점으로만 잰다."""
import os
import sys
import importlib.util as ilu

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)


def _load(name, file):
    sp = ilu.spec_from_file_location(name, os.path.join(BASE, file))
    m = ilu.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


T = _load("탑픽_stub시험", "탑픽.py")
O2 = _load("궤도v2_stub시험", "궤도v2.py")
DRK = _load("드러켄밀러", "드러켄밀러.py")

# 한화비전 꼴 — 2024Q3 = 9월 한 달(분할 기일 2024-09-01, 분할 비용으로 적자) · 2025Q3 보고서 비교 칸 = 그 한 달을 다시 적은 값
FILED = {(2024, 3): "20241114", (2024, 4): "20250331", (2025, 1): "20250515", (2025, 2): "20250814", (2025, 3): "20251114", (2025, 4): "20260331"}


def pt(y, q, rev, op, rev_p=None, op_p=None, quality=()):
    return {"year": y, "q": q, "label": "%dQ%d" % (y, q), "n": y * 4 + q - 1, "fs": "CFS", "기준일": FILED[(y, q)],
            "매출액": rev, "영업이익": op, "매출액_전": rev_p, "영업이익_전": op_p, "지배순이익": op * 0.8, "주식수": 1000.0,
            "EPS": 10.0, "EPS_adj": 10.0, "품질": list(quality), "변곡": None}


def spinoff(stub=True, q3_prev=(1395.0, -20.0)):
    """2024Q3(첫 기간) ~ 2025Q4. q3_prev = 2025Q3 보고서의 비교 칸(매출액_전, 영업이익_전)."""
    return [pt(2024, 3, 1395.0, -20.0, quality=("stub",) if stub else ()),
            pt(2024, 4, 4933.0, 300.0), pt(2025, 1, 3300.0, 100.0), pt(2025, 2, 3600.0, 150.0),
            pt(2025, 3, 4227.0, 200.0, *q3_prev),
            pt(2025, 4, 5200.0, 400.0, 4933.0, 300.0)]


def top(points, d):
    s = T.series_of({"v": 6, "points": points}, {p["n"]: p["기준일"] for p in points})
    return s, T.metrics(s, d, lambda x: 100.0, tv=5e9)


CASES = [({"매출액_전": 1395.0}, {"매출액": 1395.0}), ({"매출액_전": 1400.0}, {"매출액": 1395.0}), ({"매출액_전": 1410.0}, {"매출액": 1395.0}),
         ({"영업이익_전": -20.0}, {"매출액": 1395.0, "영업이익": -20.0}), ({"영업이익_전": -30.0}, {"매출액": 1395.0, "영업이익": -20.0}),
         ({}, {"매출액": 1395.0}), ({"매출액_전": 1395.0}, {}), ({"매출액_전": 0.0}, {"매출액": 0.4}), ({"매출액_전": 0.0}, {"매출액": 0.004})]


def test_same_period_copies_match_druck():
    """두 모듈의 _same_period 는 드러켄밀러의 것을 옮겨 둔 것 — 같은 판정 · 같은 허용 폭(±0.5%)."""
    assert T.YTD_TOL == O2.YTD_TOL == DRK.YTD_TOL
    for p, b in CASES:
        assert T._same_period(p, b) == O2._same_period(p, b) == DRK._same_period(p, b), (p, b)
    assert [DRK._same_period(p, b) for p, b in CASES] == [True, True, False, True, False, True, True, False, True]


def test_toppick_no_yoy_when_comparative_restates_stub():
    """2025Q3 비교 칸이 2024Q3 한 달을 다시 적었다 — 예전엔 매출 +203% · 영업이익 흑자 전환(A2)이 찍혔다. 이제 전년 대비 · 전환 없음."""
    s, m = top(spinoff(), "20251120")
    by = {x["label"]: x for x in s}
    assert by["2025Q3"]["stub_b"] and by["2025Q3"]["rev_p"] is None and by["2025Q3"]["op_p"] is None
    assert not by["2025Q4"]["stub_b"] and by["2025Q4"]["op_p"] == 300.0                       # 4분기 앞(2024Q4)은 온전한 분기
    assert m["label"] == "2025Q3" and m["op_p"] is None and m["rev_p"] is None
    assert m["op_yoy"] is None and m["rev_yoy"] is None and not m["turn"]
    assert "stub_base" in m["flags"] and "yoy_series" not in m["flags"]
    j = T.judge(m)
    assert not j["A1"] and not j["A2"] and not j["A"]


def test_toppick_without_stub_tag_keeps_old_rule():
    """같은 숫자인데 stub 표시가 없으면(옛 캐시 · 보통 회사) 예전 그대로 — 비교 칸 우선, 흑자 전환."""
    _, m = top(spinoff(stub=False), "20251120")
    assert m["op_p"] == -20.0 and m["turn"] and abs(m["rev_yoy"] - (4227 / 1395 - 1) * 100) < 1e-9
    assert "stub_base" not in m["flags"] and T.judge(m)["A2"]


def test_toppick_uses_comparative_restated_as_full_quarter():
    """비교 칸이 온전한 3개월로 다시 적혔으면(stub 값과 다르다) 그 값으로 전년 대비를 낸다."""
    _, m = top(spinoff(q3_prev=(4000.0, 150.0)), "20251120")
    assert m["op_p"] == 150.0 and m["rev_p"] == 4000.0 and m["yoy_src"] == "_전"
    assert abs(m["op_yoy"] - (200 / 150 - 1) * 100) < 1e-9 and abs(m["rev_yoy"] - (4227 / 4000 - 1) * 100) < 1e-9
    assert "stub_base" not in m["flags"] and T.judge(m)["A1"]


def test_toppick_does_not_fall_back_to_stub_quarter():
    """비교 칸이 없으면 보통은 4분기 앞 값으로 대신하지만(yoy_series), 그 분기가 stub 이면 대신하지 않는다."""
    _, m = top(spinoff(q3_prev=(None, None)), "20251120")
    assert m["op_yoy"] is None and m["rev_yoy"] is None and not m["turn"]
    assert "stub_base" in m["flags"] and "yoy_series" not in m["flags"]
    _, m0 = top(spinoff(stub=False, q3_prev=(None, None)), "20251120")
    assert "yoy_series" in m0["flags"] and m0["turn"] and abs(m0["rev_yoy"] - (4227 / 1395 - 1) * 100) < 1e-9


def test_toppick_quarter_after_is_unaffected():
    """2025Q4 의 4분기 앞(2024Q4)은 온전한 분기 — 전년 대비 그대로."""
    _, m = top(spinoff(), "20260401")
    assert m["label"] == "2025Q4" and abs(m["op_yoy"] - (400 / 300 - 1) * 100) < 1e-9 and "stub_base" not in m["flags"]


def test_orbit2_flag_events_skip_turn_against_stub_period():
    """궤도 v2 사건 띠의 흑자 · 적자 전환 — 비교 칸이 짧은 첫 기간을 다시 적었으면 내지 않고, 온전한 3개월로 다시 적었으면 낸다."""
    turns = lambda pts: [(e["d"], e["title"]) for e in O2.flag_events(pts) if e["kind"] == "전환"]      # noqa: E731
    assert turns(spinoff()) == []
    assert turns(spinoff(stub=False)) == [("20251114", "흑자 전환 (2025Q3 분기 영업이익)")]
    assert turns(spinoff(q3_prev=(4000.0, -50.0))) == [("20251114", "흑자 전환 (2025Q3 분기 영업이익)")]
    assert turns(spinoff(q3_prev=(4000.0, 150.0))) == []                                       # 다시 적은 온전한 분기도 흑자 — 전환 아님
