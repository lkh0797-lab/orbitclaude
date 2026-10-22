# -*- coding: utf-8 -*-
"""일감 고갈 경보 — 줄 규칙(산업.blog_row · lag_cause), 기록(lag_log_append), 백테스트 도우미, 서버 일감 하위탭 배선.
네트워크 · 실제 캐시 없이 가짜 패널 · 가짜 시세로 시험한다."""
import os, sys, json, importlib.util as ilu
import pytest

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
import 산업 as IND          # noqa: E402
import 산업_섹터 as SEC     # noqa: E402

_bs = ilu.spec_from_file_location("일감고갈_백테스트", os.path.join(BASE, "도구", "일감고갈_백테스트.py"))
BT = ilu.module_from_spec(_bs); _bs.loader.exec_module(BT)


# ---------------------------------------------------------------- 가짜 패널 — blog_row · _growth 가 부르는 것만
class FakePanel:
    """rev[(code, 'YYYYQn')] = 분기 매출. kids = {(부모, 해): [자회사]}. 모든 기간이 같은 구조 · 연결."""

    def __init__(self, rev, kids=None):
        self.rev, self._k = rev, kids or {}

    def kids(self, code, y):
        return self._k.get((code, y), [])

    def per(self, code, p):
        v = self.rev.get((code, p))
        return {"rev": v} if v is not None else None

    def contrib(self, code, p, sy):
        v = self.rev.get((code, p))
        return ({"건설": [v, 0.0, 0.0]} if v is not None else None), ("res",)

    def comparable(self, code, p, b, sec):
        return True

    def partial(self, code, p):
        return False

    @staticmethod
    def skip_growth(code, p, b, sec):
        return False

    def src(self, code, p):
        return "연결"


def _rev(code, per_q, q0="2024Q3", q1="2026Q2"):
    return {(code, q): per_q(q) for q in IND._qs(q0, q1)}


def test_blog_row_gap_years_and_kid_subtraction():
    # 매출은 2025 → 2026 분기마다 100 → 120(+20%), 잔고는 1년 전 800 → 지금 600(−25%) — 두 해 모두 연결인 자회사 잔고 100 · 50 을 뺀 뒤
    rev = _rev("000001", lambda q: 120.0 if q.startswith("2026") or q in ("2025Q3", "2025Q4") else 100.0)
    P = FakePanel(rev, kids={("000001", 2026): ["000002"], ("000001", 2025): ["000002"]})
    blog = {"000001": {"2026-06": 700.0, "2025-06": 850.0}, "000002": {"2026-06": 100.0, "2025-06": 50.0}}
    r = IND.blog_row(P, blog, "000001", "건설", "2026-06")
    assert r["value"] == 600.0 and r["value_b"] == 800.0 and r["q"] == "2026Q2" and r["kids"] == ["000002"]
    assert r["yoy"] == -25.0 and r["rev4"] == 480.0 and r["years"] == round(600 / 480, 1)
    assert r["rev_g"] == 20.0 and r["gap"] == -45.0
    assert IND.lag_cause(r) == "잔고 감소"


def test_blog_row_kid_netting_is_symmetric():
    rev = _rev("000001", lambda q: 100.0, q0="2023Q3")
    # 12월 말 잔고 — edges[Y] = Y−1 말 · Y 말 모두 연결이라, 2025 말에 처음 연결된 자회사는 edges[2026]에만 있다. 2025-12 에서는 빼고(Y ∪ Y+1),
    # 2024-12(그때는 연결 전)에서는 빼지 않는다
    blog = {"000001": {"2025-12": 700.0, "2024-12": 600.0}, "000002": {"2025-12": 100.0, "2024-12": 50.0}}
    r = IND.blog_row(FakePanel(rev, kids={("000001", 2026): ["000002"]}), blog, "000001", "건설", "2025-12")
    assert r["value"] == 600.0 and r["value_b"] == 600.0 and r["yoy"] == 0.0 and r["kids"] == ["000002"]
    # 1~3분기 — 그해(2025) 중간에 들어온 자회사는 2025-06 에 연결이었는지 모른다. 잔고가 크면 1년 변화를 내지 않는다
    blog1 = {"000001": {"2026-06": 700.0, "2025-06": 600.0}, "000002": {"2026-06": 100.0, "2025-06": 50.0}}
    r = IND.blog_row(FakePanel(rev, kids={("000001", 2026): ["000002"]}), blog1, "000001", "건설", "2026-06")
    assert r["value"] == 600.0 and r["yoy"] is None
    # 두 해 모두 연결인데 1년 전 잔고가 없다(상장 전) — 뺄 수 없어 범위가 달라지므로 1년 변화를 내지 않는다
    blog2 = {"000001": {"2026-06": 700.0, "2025-06": 600.0}, "000002": {"2026-06": 100.0}}
    P2 = FakePanel(rev, kids={("000001", 2026): ["000002"], ("000001", 2025): ["000002"]})
    r = IND.blog_row(P2, blog2, "000001", "건설", "2026-06")
    assert r["value"] == 600.0 and r["yoy"] is None and r["gap"] is None
    # 작은 자회사(2% 미만)는 한쪽에만 있어도 견준다
    blog3 = {"000001": {"2026-06": 7000.0, "2025-06": 6000.0}, "000002": {"2026-06": 100.0}}
    assert IND.blog_row(P2, blog3, "000001", "건설", "2026-06")["yoy"] is not None


def test_blog_row_needs_same_read_method():
    P = FakePanel(_rev("000001", lambda q: 100.0))
    blog = {"000001": {"2026-06": 300.0, "2025-06": 200.0}}
    same = {"000001": {"2026-06": ("표·합계", True, "20260814000001"), "2025-06": ("표·합계", True, "20250814000001")}}
    diff = {"000001": {"2026-06": ("표·행합산", False, "20260814000001"), "2025-06": ("표·합계", True, "20250814000001")}}
    r = IND.blog_row(P, blog, "000001", "건설", "2026-06", same)
    assert r["yoy"] == 50.0 and r["method"] == "표·합계" and r["verified"] is True
    r = IND.blog_row(P, blog, "000001", "건설", "2026-06", diff)
    assert r["yoy"] is None and r["verified"] is False         # 다른 방식으로 읽은 잔고끼리는 견주지 않는다


def test_blog_pick_drops_unverified_outliers_and_keeps_first_filing():
    h = lambda v, ver, m="표·합계": {"value": v, "verified": ver, "method": m}
    items = [("2025-03", "20250515000001", h(100.0, True)), ("2025-06", "20250814000001", h(110.0, True)),
             ("2025-09", "20251114000001", h(120.0, True)), ("2025-12", "20260331000001", h(1000.0, False)),
             ("2026-03", "20260515000001", h(1000.0, False, "문장")), ("2026-06", "20260814000009", h(130.0, False)),
             ("2026-06", "20260814000002", h(125.0, True))]
    pts = IND._blog_pick(items)
    assert "2025-12" not in pts                                  # 검산 안 됨 · 그때까지 검산된 값 중앙값의 5배↑
    assert pts["2026-03"][0] == 1000.0                           # '문장'은 남긴다(수주._drop_outliers 와 같다)
    assert pts["2026-06"] == (125.0, "표·합계", True, "20260814000002")      # 같은 시점은 먼저 낸 보고서
    # 그 점까지의 값만 본다 — 뒤에 나온 검산 값으로 앞 점을 지우지 않는다(백테스트에 미래가 안 섞이게)
    early = [("2024-03", "20240515000001", h(1000.0, False))] + items
    assert IND._blog_pick(early)["2024-03"][0] == 1000.0
    # 창은 최근 BLOG_WIN 개 — 오래전 단위 오류 검산 값 셋이 지금 값을 지우지 않는다
    old = [("%d-03" % y, "%d0515000001" % y, h(300e12, True)) for y in (2010, 2011, 2012)]
    recent = [("%d-%02d" % (2013 + i // 4, (i % 4 + 1) * 3), "%d%02d14%06d" % (2013 + i // 4, (i % 4 + 1) * 3, i), h(2e12, False)) for i in range(20)]
    kept = IND._blog_pick(old + recent)
    # 옛 검산 값 셋이 창(16개) 안에 있는 동안은 지우고, 창에서 빠진 뒤(14번째 점부터)는 검산 값이 3개 안 돼 거르지 않는다
    assert sum(1 for k in kept if k >= "2013") == 7 and max(kept) == recent[-1][0]


def test_kids_at_falls_back_to_latest_edge_year():
    class P:
        edges = {"2024": [], "2025": []}

        def kids(self, code, y):
            return ["K%d" % y]
    assert IND._kids_at(P(), "A", 2027) == ["K2025"] and IND._kids_at(P(), "A", 2024) == ["K2024"]


def test_blog_row_none_and_missing_prior():
    P = FakePanel(_rev("000001", lambda q: 100.0))
    assert IND.blog_row(P, {}, "000001", "건설", "2026-06") is None                       # 잔고 없음
    assert IND.blog_row(P, {"000001": {"2026-05": 1.0}}, "000001", "건설", "2026-05") is None   # 분기 말이 아님
    P2 = FakePanel(_rev("000001", lambda q: 100.0), kids={("000001", 2026): ["000002"]})
    blog = {"000001": {"2026-06": 100.0}, "000002": {"2026-06": 100.0}}
    assert IND.blog_row(P2, blog, "000001", "건설", "2026-06") is None                      # 자회사 몫을 빼면 0
    r = IND.blog_row(P, {"000001": {"2026-06": 300.0}}, "000001", "건설", "2026-06")
    assert r["yoy"] is None and r["gap"] is None and r["value_b"] is None and IND.lag_cause(r) is None


def test_blog_row_whole_company_uses_company_revenue(monkeypatch):
    monkeypatch.setattr(SEC, "SEGMENTS", dict(SEC.SEGMENTS, **{"000009": []}))
    monkeypatch.setattr(SEC, "BACKLOG_WHOLE", {"000009"})
    P = FakePanel(_rev("000009", lambda q: 200.0 if q >= "2025Q3" else 100.0))
    r = IND.blog_row(P, {"000009": {"2026-06": 800.0, "2025-06": 800.0}}, "000009", "건설", "2026-06")
    assert r["whole"] is True and r["rev4"] == 800.0 and r["rev_g"] == 100.0 and r["gap"] == -100.0
    assert IND.lag_cause(r) == "매출이 앞섬"            # 잔고는 그대로(0%) — 줄지 않았다


def test_lag_cause_threshold():
    assert IND.lag_cause({"gap": -15.0, "yoy": 3.0}) == "매출이 앞섬"     # 문턱 포함
    assert IND.lag_cause({"gap": -14.9, "yoy": -30.0}) is None
    assert IND.lag_cause({"gap": -40.0, "yoy": -0.1}) == "잔고 감소"
    assert IND.lag_cause({"gap": None}) is None and IND.lag_cause(None) is None


def test_lag_log_append_once_per_company_and_stamp(tmp_path):
    p = str(tmp_path / "lag_log.jsonl")
    secs = [{"key": "건설", "blog_rows": [{"code": "000001", "name": "가", "at": "2026-06", "gap": -30.0, "yoy": -5.0},
                                          {"code": "000002", "name": "나", "at": "2026-06", "gap": -5.0, "yoy": 10.0}]}]
    assert IND.lag_log_append(secs, p, today="20261023") == 1
    assert IND.lag_log_append(secs, p, today="20261024") == 0          # 같은 (회사, 시점)은 다시 안 적는다
    secs[0]["blog_rows"][0]["at"] = "2026-09"
    assert IND.lag_log_append(secs, p, today="20261120") == 1          # 새 잔고 시점은 새 줄
    lines = [json.loads(x) for x in open(p, encoding="utf-8")]
    assert [(j["code"], j["at"], j["seen"], j["cause"]) for j in lines] == [("000001", "2026-06", "20261023", "잔고 감소"),
                                                                          ("000001", "2026-09", "20261120", "잔고 감소")]


def test_lag_log_survives_broken_lines_bom_and_missing_newline(tmp_path):
    p = str(tmp_path / "lag_log.jsonl")
    with open(p, "w", encoding="utf-8-sig") as fh:              # BOM(메모장 저장) + 객체가 아닌 줄 + 줄바꿈 없는 끊긴 마지막 줄
        fh.write('{"seen": "20261001", "code": "000001", "at": "2026-06"}\n[1, 2]\nnull\n{"seen": "2026')
    secs = [{"key": "건설", "blog_rows": [{"code": "000001", "at": "2026-06", "gap": -30.0, "yoy": -5.0},
                                          {"code": "000003", "at": "2026-06", "gap": -40.0, "yoy": 5.0}]}]
    assert IND.lag_log_append(secs, p, today="20261023") == 1           # 000001 은 BOM 줄에 이미 있다
    rows = []
    for ln in open(p, encoding="utf-8-sig"):
        try:
            rows.append(json.loads(ln))
        except ValueError:
            pass
    assert [r["code"] for r in rows if isinstance(r, dict) and r.get("seen") == "20261023"] == ["000003"]


# ---------------------------------------------------------------- 백테스트 도우미
def test_band_fq_and_nw():
    assert [BT.band(g) for g in (-15.0, -14.9, 14.9, 15.0, None)] == ["dn", "mid", "mid", "on", None]
    assert BT.fq("20260514") == "2026Q2" and BT.fq("20251231") == "2025Q4"
    m, se = BT.nw([1.0, 1.0, 1.0, 1.0])
    assert m == 1.0 and se == 0.0
    m, se = BT.nw([1.0, -1.0, 1.0, -1.0, 1.0, -1.0], lag=0)
    assert m == 0.0 and se == pytest.approx(1 / 6 ** 0.5)


def _rows(n_q=16, mid=5.0, dn=-5.0, per=6):        # 2017Q1 ~ 2020Q4 — 판정이 보는 2016~19 · 2020~ 두 반쪽이 다 있게
    out = []
    for i in range(n_q):
        y, q = 2017 + i // 4, i % 4 + 1
        d = "%d%02d15" % (y, q * 3)
        for k in range(per):
            out.append({"code": "M%02d" % k, "fq": "%dQ%d" % (y, q), "band": "mid", "sn": mid + k * 0.1, "date": d, "sec": "건설", "yoy": 5.0, "years": 0.5, "mk": mid})
            out.append({"code": "D%02d" % k, "fq": "%dQ%d" % (y, q), "band": "dn", "sn": dn - k * 0.1, "date": d, "sec": "반도체", "yoy": -10.0, "years": 0.3, "mk": dn})
    return out


def test_quarter_spreads_need_min_rows_and_summary():
    rows = _rows()
    sp = BT.quarter_spreads(rows, "sn", lambda r: r["band"] == "mid", lambda r: r["band"] == "dn")
    assert len(sp) == 16 and all(x == pytest.approx(10.5) for _, x in sp)
    assert BT.quarter_spreads(rows, "sn", lambda r: r["band"] == "mid", lambda r: r["band"] == "dn", mn=7) == []
    s = BT.summarize(sp)
    assert s["n_q"] == 16 and s["mean"] == 10.5 and s["pos"] == 16 and s["early"] == 10.5 and s["late"] == 10.5
    assert s["lo"] is None and s["t"] is None                       # 분기 차이가 모두 같으면 구간을 내지 않는다
    assert BT.summarize(sp[:5]) is None
    assert BT.summarize(sp[:8])["late"] is None                     # 2020 이후 분기가 없으면 뒤 반쪽은 비운다


def _ev(rows):
    return BT.evaluate(rows, B=400, seeds=(1, 2), b_seed=300)


def test_evaluate_verdict_and_breakdowns():
    ev = _ev(_rows())
    assert ev["head"]["mean"] == 10.5 and ev["verdict"] == "검증 통과" and ev["head_boot"][0] > 0
    assert ev["boot_b"] == 400 and len(ev["boot_lo_range"]) == 2 and ev["borderline"] is False
    assert ev["cause"]["잔고 감소"]["mean"] == 10.5 and ev["cause"]["매출이 앞섬"] is None
    assert ev["group"]["나머지 15섹터"] is None            # 한 섹터에 mid · dn 이 같이 있어야 비교가 선다
    flat = _ev(_rows(mid=0.0, dn=0.5))                              # 두 무리 중앙값이 같다(0.25)
    assert flat["head"]["mean"] == 0.0 and flat["verdict"] == "약한 근거"
    early_only = _ev(_rows(n_q=8))
    assert early_only["verdict"] == "약한 근거"                      # 2020~ 반쪽이 없으면 통과 못 한다
    few = _ev(_rows(n_q=4))
    assert few["head"] is None and few["verdict"] == "약한 근거"      # 분기가 6개 안 되면 미리 정한 대로 약한 근거


def test_prices_entry_exit_and_neutral():
    days = {"20240102": 100.0, "20240103": 110.0, "20250103": 132.0}
    data = {"A": days, "B": {"20240103": 50.0, "20250103": 50.0}, "C": {"20240103": 10.0, "20250103": 11.0},
            "D": {"20240103": 20.0, "20250103": 24.0}, "E": {"20240103": 5.0, "20250103": 5.0}}
    px = BT.Prices(data=data)
    assert px.next_day("A", "20240102") == "20240103" and px.next_day("A", "20250103") is None
    assert px.at("A", "20250110") == 132.0 and px.at("A", "20250120") is None          # 10일 넘게 묵은 종가는 안 쓴다
    assert px.ret("A", "20240103", "20250103") == pytest.approx(20.0)
    a, sn, mk = BT.neutral(px, "A", "건설", {"건설": ["A", "B", "C", "D"]}, "20240103", "20250103")
    assert a == pytest.approx(20.0) and sn == pytest.approx(20.0 - 10.0)               # 다른 셋 0 · 10 · 20 의 중앙값 10
    assert BT.neutral(px, "A", "건설", {"건설": ["A", "B", "C"]}, "20240103", "20250103")[1] is None   # 다른 회사 3곳 미만


# ---------------------------------------------------------------- 서버 일감 하위탭
_sp = ilu.spec_from_file_location("서버_일감시험", os.path.join(BASE, "서버.py"))
SRV = ilu.module_from_spec(_sp); _sp.loader.exec_module(SRV)


def _ind_data():
    row = lambda code, gap, yoy, cause: {"code": code, "name": code, "at": "2026-06", "gap": gap, "yoy": yoy, "rev_g": 10.0, "years": 0.4,
                                         "value": 1e11, "cause": cause, "ret1y": 1.0, "adj": 1e11}
    return {"latest_q": "2026Q2", "sectors": [
        {"key": "건설", "members_all": [], "backlog": {"value": 2e11, "n": 2, "rows": [row("000001", -40.0, -20.0, "잔고 감소"), row("000002", 5.0, 15.0, None)]},
         "blog_rows": [row("000001", -40.0, -20.0, "잔고 감소"), row("000002", 5.0, 15.0, None)]},
        {"key": "반도체", "members_all": [], "backlog": None,
         "blog_rows": [row("000003", -20.0, 30.0, "매출이 앞섬"), row("000004", None, None, None)]},
        {"key": "철강", "members_all": [], "backlog": None}]}


def test_orders_all_mode_lists_alerts_across_sectors_sorted(monkeypatch, tmp_path):
    monkeypatch.setattr(SRV, "CACHE_DIR", str(tmp_path))
    monkeypatch.setattr(SRV, "IND_DIR", str(tmp_path / "산업"))
    monkeypatch.setattr(SRV, "_INDF", {})
    monkeypatch.setattr(SRV, "IND", dict(SRV.IND, data=_ind_data()))
    os.makedirs(str(tmp_path / "산업"))
    with open(str(tmp_path / "산업" / "lag_bt.json"), "w", encoding="utf-8") as fh:
        json.dump({"at": "2026-10-23 10:00", "main": {"head": {"mean": 4.5}, "verdict": "검증 통과", "n": 10, "borderline": True,
                                                       "boot_lo_range": [-0.1, 0.2], "boot_b": 10000}, "panel_def": {"head": {"mean": 6.3}},
                   "notes": ["a"]}, fh)
    out = SRV.industry_sub("orders", "")
    assert [(a["code"], a["sector"], a["cause"], a["order"]) for a in out["alerts"]] == [("000001", "건설", "잔고 감소", True),
                                                                                       ("000003", "반도체", "매출이 앞섬", False)]
    assert out["n_rows"] == 3 and out["n_blog"] == 4 and [s["key"] for s in out["sectors"]] == ["건설"]
    lag = out["bt"]["lag"]
    assert lag["head"] == {"mean": 4.5} and lag["panel_head"] == {"mean": 6.3} and lag["verdict"] == "검증 통과"
    assert lag["borderline"] is True and lag["boot_lo_range"] == [-0.1, 0.2] and lag["boot_b"] == 10000


def test_orders_sector_mode_rows_for_any_sector_and_v2_fallback(monkeypatch, tmp_path):
    monkeypatch.setattr(SRV, "CACHE_DIR", str(tmp_path))
    monkeypatch.setattr(SRV, "IND_DIR", str(tmp_path / "산업"))
    monkeypatch.setattr(SRV, "_INDF", {})
    d = _ind_data()
    monkeypatch.setattr(SRV, "IND", dict(SRV.IND, data=d))
    semi = SRV.industry_sub("orders", "반도체")
    assert semi["order_driven"] is False and [r["code"] for r in semi["backlog"]["rows"]] == ["000003", "000004"]
    assert semi["bt"]["lag"] is None                                   # 성적 파일이 없으면 None
    assert SRV.industry_sub("orders", "철강")["backlog"]["rows"] == []
    del d["sectors"][0]["blog_rows"]                                   # v2 결과 — backlog.rows 로 물러선다
    con = SRV.industry_sub("orders", "건설")
    assert con["order_driven"] is True and [r["code"] for r in con["backlog"]["rows"]] == ["000001", "000002"]
    del d["sectors"][1]["blog_rows"]                                   # 어느 섹터에도 줄이 없으면 경보 목록을 보내지 않는다('0곳'이 아니라)
    allm = SRV.industry_sub("orders", "")
    assert allm["alerts"] is None and allm["n_rows"] is None and allm["n_blog"] is None


def test_industry_view_drops_blog_rows_from_summary(monkeypatch, tmp_path):
    monkeypatch.setattr(SRV, "IND_DIR", str(tmp_path))
    monkeypatch.setattr(SRV, "IND", dict(SRV.IND, data=_ind_data(), at=9e12, running=False))
    out = SRV.industry_view()
    assert all("blog_rows" not in s for s in out["sectors"])
    assert [s["n_blog"] for s in out["sectors"]] == [2, 2, 0]          # 요약 화면 '일감 →' 단추가 쓴다
