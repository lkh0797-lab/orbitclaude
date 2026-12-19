# -*- coding: utf-8 -*-
"""산업 성장률 — 마지막 분기가 저절로 넘어가는지(2026-12-20, 산업_패널.py data_last · date_last · _set_period).
전에는 산업_패널.LAST=(2026, 2) 를 손으로 올려야 해서 3분기 원장이 다 받아져 있어도 산업 탭이 2분기에 멈췄다.
원장 캐시는 가짜 파일 목록({파일명: (크기, 수정시각)})만 쓴다 — 파일을 읽거나 바깥을 부르지 않는다."""
import os, sys, datetime as dt, importlib.util as ilu
import pytest

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)


def _load(name, fn):
    sp = ilu.spec_from_file_location(name, os.path.join(BASE, fn))
    m = ilu.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


P = _load("산업_패널_기간_시험", "산업_패널.py")
S = _load("산업_기간_시험", "산업.py")
T = _load("산업_통계_기간_시험", "산업_통계.py")


@pytest.fixture(autouse=True)
def _keep_period():
    keep = P.LAST
    yield
    P._set_period(keep)


# ---------------------------------------------------------------- 날짜로 본 마지막 분기
@pytest.mark.parametrize("day, want", [
    ("2026-05-21", (2025, 4)),          # 1분기 기한 전 — 2025 사업보고서까지
    ("2026-05-22", (2026, 1)),
    ("2026-08-20", (2026, 1)),
    ("2026-08-21", (2026, 2)),
    ("2026-11-20", (2026, 2)),
    ("2026-11-21", (2026, 3)),
    ("2026-12-20", (2026, 3)),
    ("2027-01-15", (2026, 3)),
    ("2027-04-06", (2026, 3)),
    ("2027-04-07", (2026, 4)),
    ("2027-05-22", (2027, 1)),
])
def test_date_last(day, want):
    assert P.date_last(dt.date.fromisoformat(day)) == want


# ---------------------------------------------------------------- 원장으로 본 마지막 분기
def _files(counts, corp0=10000000, big=40000, small=29):
    """{(해, reprt): 회사 수} → 가짜 원장 파일 목록. 회사 번호는 corp0 부터."""
    F = {}
    for (y, rp), n in counts.items():
        for i in range(n):
            F["%08d_%d_%s_CFS.json" % (corp0 + i, y, rp)] = (big, 0)
    return F


CORPS = {"%08d" % (10000000 + i) for i in range(1000)}


def test_data_last_follows_ledger():
    F = _files({(2025, "11011"): 980, (2026, "11013"): 970, (2026, "11012"): 975, (2026, "11014"): 960})
    assert P.data_last(F, CORPS, today=dt.date(2026, 12, 20)) == (2026, 3)


def test_data_last_waits_for_most_companies():
    # 3분기 보고서가 막 나오기 시작했다(앞 분기의 80% 미만) — 아직 2분기
    F = _files({(2025, "11011"): 980, (2026, "11013"): 970, (2026, "11012"): 975, (2026, "11014"): 700})
    assert P.data_last(F, CORPS, today=dt.date(2026, 11, 18)) == (2026, 2)


def test_data_last_ignores_empty_and_foreign_files():
    F = _files({(2025, "11011"): 980, (2026, "11013"): 970, (2026, "11012"): 975})
    # 빈 응답(DART 013, 29바이트)은 원장이 아니다
    F.update({"%08d_2026_11014_CFS.json" % (10000000 + i): (29, 0) for i in range(980)})
    # 12월 결산이 아닌 회사(corps 밖) · 이름이 다른 파일은 세지 않는다
    F.update({"%08d_2026_11014_CFS.json" % (20000000 + i): (40000, 0) for i in range(980)})
    F["_fin_sig.json"] = (99999, 0)
    assert P.data_last(F, CORPS, today=dt.date(2026, 12, 20)) == (2026, 2)


def test_data_last_counts_company_once_across_cfs_ofs():
    F = _files({(2025, "11011"): 400, (2026, "11013"): 400})
    for i in range(400):
        F["%08d_2026_11013_OFS.json" % (10000000 + i)] = (40000, 0)
    assert P.data_last(F, CORPS, today=dt.date(2026, 6, 1)) == (2026, 1)


def test_data_last_annual_report_rolls_year():
    F = _files({(2026, "11013"): 970, (2026, "11012"): 975, (2026, "11014"): 960, (2026, "11011"): 950})
    assert P.data_last(F, CORPS, today=dt.date(2027, 4, 10)) == (2026, 4)


def test_data_last_none_when_cache_empty():
    assert P.data_last({}, CORPS, today=dt.date(2026, 12, 20)) is None


# ---------------------------------------------------------------- 기간 전역
def test_set_period_q2_matches_old_constants():
    P._set_period((2026, 2))
    assert P.YEARS == list(range(2015, 2027))
    assert P.ENDS == ["%d-12" % y for y in range(2014, 2026)] + ["2026-06"]   # 고치기 전 손으로 적은 값
    assert (P.FULL_Y, P.PART_Y) == (2025, 2026)


def test_set_period_q3_keeps_half_year_list():
    P._set_period((2026, 3))
    assert (P.FULL_Y, P.PART_Y) == (2025, 2026)
    assert P.ENDS[-2:] == ["2025-12", "2026-06"]
    assert [P._year_end(y) for y in (2025, 2026)] == ["2025-12", "2026-06"]


def test_set_period_q4_closes_year():
    P._set_period((2026, 4))
    assert (P.FULL_Y, P.PART_Y) == (2026, None)
    assert P.YEARS[-1] == 2026
    assert P.ENDS[-2:] == ["2025-12", "2026-12"] and "2026-06" not in P.ENDS
    assert P._year_end(2026) == "2026-12"


def test_set_period_next_year_q1():
    P._set_period((2027, 1))
    assert (P.FULL_Y, P.PART_Y) == (2026, 2027)
    assert P.YEARS[-1] == 2027
    assert P.ENDS[-2:] == ["2026-12", "2027-06"]


# ---------------------------------------------------------------- 사업보고서 전인 해의 매출 · 출처
def _comp():
    q = {"2026Q%d" % k: {"rev": 100.0 * k, "src": "CFS"} for k in (1, 2, 3)}
    q["2025Q4"] = {"rev": 50.0, "src": "CFS"}
    return {"A": {"y": {"2025": {"rev": 999.0, "src": "CFS"}}, "q": q}}


def test_rev_partial_year_sums_through_last_quarter():
    P._set_period((2026, 3))
    assert P._rev(_comp(), "A", 2026) == 600.0          # 1 + 2 + 3분기
    assert P._rev(_comp(), "A", 2025) == 999.0          # 사업보고서 해는 연간
    assert P._src(_comp(), "A", 2026) == "CFS"
    P._set_period((2026, 2))
    assert P._rev(_comp(), "A", 2026) == 300.0          # 상반기 — 고치기 전과 같은 값


def test_rev_partial_year_missing_quarter_is_none():
    c = _comp()
    del c["A"]["q"]["2026Q2"]
    P._set_period((2026, 3))
    assert P._rev(c, "A", 2026) is None


# ---------------------------------------------------------------- 점검 기대 연도
def test_expect_open_ended_years():
    ints = [e for e in P.EXPECT if isinstance(e[2], int)]
    assert ints and all(2015 <= e[2] <= 2026 for e in ints)
    assert not any(isinstance(e[2], list) for e in P.EXPECT)      # 끝 해를 적어 두면 해가 바뀔 때 또 멈춘다


# ---------------------------------------------------------------- 산업.py 진행 중인 해
@pytest.mark.parametrize("lq, y", [("2026Q2", 2026), ("2026Q3", 2026), ("2026Q4", 2027), ("2027Q1", 2027)])
def test_cur_year(lq, y):
    assert S._cur_year(lq) == y


# ---------------------------------------------------------------- 산업_통계 갱신 구간
def test_refresh_windows_refetch_year_and_last_december(monkeypatch):
    inf = float("inf")
    monkeypatch.setattr(T, "_now_m", lambda: "202701")
    w = T._windows("갱신")
    assert w[0][1] == "202612" and w[0][2] == T.TTL_OLD        # 지난해 12월이 아직 최근 구간 — 한 달마다 다시
    assert w[1][:2] == ("202701", "202712") and w[1][2] == T.TTL_OLD
    assert w[2][2] == T.TTL_NEW
    monkeypatch.setattr(T, "_now_m", lambda: "202706")
    w = T._windows("갱신")
    assert w[0][2] == inf                                       # 지난해가 다 끝났다 — 캐시 그대로
    assert w[1][2] == T.TTL_OLD


def test_refresh_windows_quarterly(monkeypatch):
    monkeypatch.setattr(T, "_now_q", lambda: "2027Q1")
    w = T._windows("갱신", cyc="Q")
    assert w[0][1] == "2026Q4" and w[0][2] == T.TTL_OLD
    assert w[1][2] == T.TTL_OLD and w[2][2] == T.TTL_NEW


# ---------------------------------------------------------------- 사업보고서 철 — 연결 여부가 하루아침에 바뀌지 않게(FIN_V 11)
def _fake_company(monkeypatch, quarters2026, annual2026=None, solo=True):
    """2024 · 2025 연결(CFS) 회사. quarters2026 = {분기: 'CFS' | 'OFS'}, annual2026 = None(아직 없음) | 'CFS' | 'OFS'."""
    def ledger(corp, y, reprt, F, B):
        q = {v: k for k, v in P.REPRT.items()}[reprt]
        if y in (2024, 2025):
            return "CFS", {"y": y, "q": q}
        if y == 2026 and q == 4:
            return (annual2026, {"y": y, "q": q}) if annual2026 else (None, None)
        if y == 2026 and q in quarters2026:
            return quarters2026[q], {"y": y, "q": q}
        return None, None

    def pick(rows, fin=False):
        q, base = rows["q"], 100.0 * (rows["y"] - 2020)
        if q == 4:
            return {"rev": (base * 4, None), "op": (base * 0.4, None)}, None, "KRW", {}, None
        return {"rev": (base, base * q), "op": (base * 0.1, base * 0.1 * q)}, None, "KRW", {}, None

    monkeypatch.setattr(P, "_ledger", ledger)
    monkeypatch.setattr(P, "_pick", pick)
    monkeypatch.setattr(P, "solo_quarter", lambda d: solo)
    monkeypatch.setattr(P, "body_quarter", lambda *a, **k: None)
    monkeypatch.setattr(P, "_save", lambda *a, **k: None)
    dirs = {(y, P.REPRT[q]): ["x"] for y in (2024, 2025, 2026) for q in (1, 2, 3, 4)}
    return lambda: {k: v.get("src") for k, v in P.fin_company("00000001", set(), set(), 12, {}, dirs)["q"].items()
                    if k.startswith("2026")}


@pytest.mark.parametrize("last", [(2026, 3), (2026, 4)])
def test_all_solo_year_stays_separate(monkeypatch, last):
    # 종속회사가 한 해 내내 없다 — 사업보고서가 나오기 전에도 뒤에도 '별도'(사업보고서가 늦은 회사도 같다)
    P._set_period(last)
    run = _fake_company(monkeypatch, {1: "OFS", 2: "OFS", 3: "OFS"})
    assert run() == {"2026Q1": "OFS", "2026Q2": "OFS", "2026Q3": "OFS"}


@pytest.mark.parametrize("last", [(2026, 3), (2026, 4)])
def test_solo_quarter_in_consolidated_year_is_stable(monkeypatch, last):
    # 한 분기만 종속회사가 없었다 — 그 분기는 '단독'. 4분기 철에 이 회사 사업보고서 원장이 아직 없어도 그대로
    P._set_period(last)
    run = _fake_company(monkeypatch, {1: "CFS", 2: "OFS", 3: "CFS"})
    got = run()
    assert got["2026Q2"] == "단독" and got["2026Q1"] == "CFS" and got["2026Q3"] == "CFS"


def test_consolidated_ofs_quarter_dropped_until_annual(monkeypatch):
    # 연결 회사인데 별도 원장만 있고 그 분기 보고서는 연결을 냈다(solo 아님) — 사업보고서 늦은 회사도 그 분기를 내지 않는다
    P._set_period((2026, 4))
    run = _fake_company(monkeypatch, {1: "CFS", 2: "OFS", 3: "CFS"}, solo=False)
    assert "2026Q2" not in run()


# ---------------------------------------------------------------- 마지막 사업보고서 목록이 빠진 모회사의 간선
def _edges_case(lists):
    """모회사 900001 → 자회사 900002. lists = {기말: True(자식 있음) | False(목록에 없음)} — 적지 않은 기말은 목록 없음."""
    U = [{"code": "900001"}, {"code": "900002"}]
    S_ = {("900001", e): {"st": "ok", "kids": ({"900002": ("자회사", "상세표", "r")} if v else {})} for e, v in lists.items()}
    q = lambda r: {"rev": r, "src": "CFS"}
    comp = {"900001": {"y": {str(y): q(1000.0) for y in range(2015, 2028)},
                       "q": {"%dQ%d" % (y, k): q(250.0) for y in range(2015, 2028) for k in (1, 2, 3, 4)}},
            "900002": {"y": {str(y): q(100.0) for y in range(2015, 2028)},
                       "q": {"%dQ%d" % (y, k): q(25.0) for y in range(2015, 2028) for k in (1, 2, 3, 4)}}}
    edges, ev, notes = P.build_edges(U, S_, comp)
    return sorted(int(y) for y, es in edges.items() if ["900001", "900002"] in es)


@pytest.mark.parametrize("last, lists, want", [
    # 2026 사업보고서 목록을 못 읽었다 — 4분기 철에도 다음 해 1분기에도 2026 · 2027 간선이 이어진다
    ((2026, 4), {"2024-12": True, "2025-12": True}, [2025, 2026]),
    ((2027, 1), {"2024-12": True, "2025-12": True}, [2025, 2026, 2027]),
    # 반기 목록이 나오면 그대로(가운데 빈 목록은 앞뒤로 메운다)
    ((2027, 2), {"2024-12": True, "2025-12": True, "2027-06": True}, [2025, 2026, 2027]),
    # 목록은 읽었는데 자식이 빠졌다(연결 끝남) — 메우지 않는다
    ((2027, 1), {"2024-12": True, "2025-12": True, "2026-12": False}, [2025]),
])
def test_edges_when_latest_annual_list_missing(last, lists, want):
    P._set_period(last)
    assert _edges_case(lists) == want


@pytest.mark.parametrize("last, lists, want", [
    # 사업보고서 철에 그해 반기 목록이 '자식 빠짐'이라 했으면 전년 말 연결을 잇지 않는다(카카오 > 카카오게임즈 2026 상반기)
    ((2026, 4), {"2024-12": True, "2025-12": True, "2026-06": False}, [2025]),
    ((2027, 1), {"2024-12": True, "2025-12": True, "2026-06": False}, [2025]),
    # 마지막 사업보고서 목록만 못 읽었고 그해 반기 목록엔 자식이 있다 — 4분기 철에도 2025 · 2026 간선을 지킨다
    ((2026, 4), {"2024-12": True, "2026-06": True}, [2025, 2026]),
])
def test_edges_use_half_year_list_in_annual_season(last, lists, want):
    P._set_period(last)
    assert _edges_case(lists) == want


def test_reverted_separate_year_seeds_next_year_as_separate(monkeypatch):
    # 2026 사업보고서가 늦고 1~3분기 모두 종속회사 없음(별도로 되돌림) — 2027 1분기 별도 원장을 '연결 회사의 별도 분기'로 버리지 않는다
    P._set_period((2027, 1))
    quarters = {1: "OFS", 2: "OFS", 3: "OFS"}

    def ledger(corp, y, reprt, F, B):
        q = {v: k for k, v in P.REPRT.items()}[reprt]
        if y in (2024, 2025):
            return "CFS", {"y": y, "q": q}
        if y == 2026 and q in quarters:
            return quarters[q], {"y": y, "q": q}
        if y == 2027 and q == 1:
            return "OFS", {"y": y, "q": q}
        return None, None

    run = _fake_company(monkeypatch, {})
    monkeypatch.setattr(P, "_ledger", ledger)
    monkeypatch.setattr(P, "solo_quarter", lambda d: bool(d) and d[0] != "2027")
    dirs = {(y, P.REPRT[q]): [str(y)] for y in (2024, 2025, 2026, 2027) for q in (1, 2, 3, 4)}
    r = P.fin_company("00000001", set(), set(), 12, {}, dirs)
    assert (r["q"].get("2027Q1") or {}).get("src") == "OFS" and "2027Q1" not in (r.get("ofs_dropped") or [])
