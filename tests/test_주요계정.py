# -*- coding: utf-8 -*-
"""DART 주요계정 분기 대조(주요계정.py) — 가짜 응답으로 받기 · 캐시 · 분기 단독 · 대조를 시험한다(DART 를 부르지 않는다)."""
import os, sys, json, datetime as dt, importlib.util as ilu
import pytest
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
_sp = ilu.spec_from_file_location("주요계정_시험", os.path.join(BASE, "주요계정.py"))
ACC = ilu.module_from_spec(_sp); _sp.loader.exec_module(ACC)

NOW = dt.datetime(2026, 12, 10, 2, 30)
JO = 10 ** 12          # 1조


def row(sc, fs, nm, amt, add=None, ordv=23, cur="KRW", corp=None, rc="20251114000001", sj="IS"):
    """첫 실호출(2026-12-10)과 같은 꼴의 응답 줄 — 금액은 쉼표 글자."""
    f = lambda v: None if v is None else "{:,}".format(v)          # noqa: E731
    return {"rcept_no": rc, "bsns_year": "2025", "corp_code": corp or ("C" + sc), "stock_code": sc, "reprt_code": "11014",
            "account_nm": nm, "fs_div": fs, "fs_nm": "연결재무제표" if fs == "CFS" else "재무제표", "sj_div": sj, "sj_nm": "손익계산서",
            "thstrm_nm": "제 57 기3분기", "thstrm_dt": "2025.01.01 ~ 2025.09.30", "thstrm_amount": f(amt), "thstrm_add_amount": f(add),
            "ord": str(ordv), "currency": cur}


class Resp:
    def __init__(self, js=None, exc=None):
        self.js, self.exc = js, exc

    def raise_for_status(self):
        if self.exc:
            raise self.exc

    def json(self):
        return self.js


@pytest.fixture
def http(monkeypatch):
    """가짜 HTTP — answer(params) 가 응답(dict) 또는 예외를 돌려준다. 부른 인자를 calls 에 쌓는다."""
    calls = []
    box = {"answer": lambda p: {"status": "013", "message": "조회된 데이타가 없습니다."}}

    def get(url, timeout=None, params=None):
        calls.append(dict(params))
        a = box["answer"](params)
        if isinstance(a, Exception):
            raise a
        return Resp(a)
    monkeypatch.setattr(ACC, "_get", get)
    monkeypatch.setattr(ACC, "PAUSE", 0)
    monkeypatch.setattr(ACC, "_FIRM", {})
    monkeypatch.delenv("GIUP_READONLY", raising=False)
    return calls, box


# ---------------------------------------------------------------- 응답 읽기
def test_parse_reads_three_names_first_ord_and_skips_other_lines():
    rows = [row("005930", "CFS", "매출액", 86 * JO, 240 * JO), row("005930", "CFS", "영업이익", 12 * JO, 24 * JO, 25),
            row("005930", "CFS", "당기순이익(손실)", 13 * JO, 26 * JO, 61), row("005930", "CFS", "당기순이익(손실)", 12 * JO, 25 * JO, 29),
            row("005930", "CFS", "총포괄손익", 20 * JO, 26 * JO, 63), row("005930", "CFS", "법인세차감전 순이익", 1, 2, 27),
            row("005930", "CFS", "매출액", 1, 1, 5, sj="BS"),
            row("105560", "OFS", "영업이익(손실)", 3 * JO, 9 * JO, 60, rc="20260324000827"), row("105560", "OFS", "이자수익", 1, 2, 54)]
    got = ACC.parse(rows)
    s = got["005930"]["CFS"]
    assert s["rev"] == [86 * JO, 240 * JO] and s["op"] == [12 * JO, 24 * JO] and s["cur"] == "KRW"
    assert s["ni"] == [12 * JO, 25 * JO]                                   # 같은 이름 두 줄 — ord 작은 줄(29)
    assert set(s) == {"rev", "op", "ni", "cur"}                              # 총포괄 · 법인세차감전 · 재무상태표 줄은 안 읽는다
    assert got["105560"]["OFS"] == {"op": [3 * JO, 9 * JO], "cur": "KRW"} and got["105560"]["rc"] == "20260324000827"   # 금융사 — 매출액 줄 없음


def test_parse_matches_company_by_corp_code_then_stock_code():
    rows = [row("999999", "CFS", "매출액", 5, 5, corp="00126380"),          # 응답 종목코드가 달라도 물은 고유번호로 맞춘다
            row("000660", "CFS", "매출액", 7, 7, corp="")]                  # 고유번호 칸이 비면 종목코드
    got = ACC.parse(rows, {"00126380": "005930"})
    assert set(got) == {"005930", "000660"} and got["005930"]["CFS"]["rev"] == [5, 5]


def test_num_handles_commas_negatives_and_blanks():
    assert ACC._num("333,605,938,000,000") == 333605938000000 and ACC._num("-1,234") == -1234 and ACC._num("(1,234)") == -1234
    assert ACC._num("") is None and ACC._num("-") is None and ACC._num(None) is None and ACC._num("1.5") == 1.5


# ---------------------------------------------------------------- 분기 단독
def E(rev=None, op=None, ni=None, cur="KRW"):
    out = {"cur": cur}
    for k, v in (("rev", rev), ("op", op), ("ni", ni)):
        if v is not None:
            out[k] = list(v)
    return out


def test_quarters_three_month_columns_and_q4_is_annual_minus_q3_cumulative():
    reps = {(2025, 1): {"rc": "a", "CFS": E((100, 100), (10, 10), (8, 8))},
            (2025, 2): {"rc": "b", "CFS": E((110, 210), (11, 21), (9, 17))},            # 반기 — 3개월 110 · 누적 210
            (2025, 3): {"rc": "c", "CFS": E((120, 330), (12, 33), (10, 27))},
            (2025, 4): {"rc": "d", "CFS": E((470, None), (50, None), (40, None))}}      # 사업보고서 연간
    q = ACC.quarters(reps)
    n = 2025 * 4
    assert q[n]["CFS"]["rev"] == 100 and q[n + 1]["CFS"]["rev"] == 110 and q[n + 2]["CFS"]["op"] == 12
    assert (q[n + 3]["CFS"]["rev"], q[n + 3]["CFS"]["op"], q[n + 3]["CFS"]["ni"]) == (140, 17, 13)
    assert q[n + 3]["CFS"]["rc"] == "d" and q[n + 3]["CFS"]["cur"] == "KRW"


def test_quarters_cumulative_written_in_three_month_column_subtracts_previous_cumulative():
    """DL 2024 — 반기 · 3분기 3개월 칸 = 누적. 같은 기준 앞 분기 누적을 뺀다(1분기는 3개월 = 누적)."""
    reps = {(2024, 1): {"CFS": E((100, None), (10, None), (8, None))},
            (2024, 2): {"CFS": E((290, 290), (25, 25), (20, 20))},
            (2024, 3): {"CFS": E((430, 430), (40, 40), (30, 30))}}
    q = ACC.quarters(reps)
    n = 2024 * 4
    assert (q[n + 1]["CFS"]["rev"], q[n + 1]["CFS"]["op"], q[n + 1]["CFS"]["ni"]) == (190, 15, 12)
    assert (q[n + 2]["CFS"]["rev"], q[n + 2]["CFS"]["op"]) == (140, 15)


def test_quarters_cumulative_quirk_with_other_basis_before_blanks_and_without_report_keeps():
    reps = {(2024, 1): {"OFS": E((100, 100))}, (2024, 2): {"CFS": E((290, 290), (25, 25))}}       # 앞 분기는 별도뿐 — 뗄 수 없다
    assert ACC.quarters(reps)[2024 * 4 + 1]["CFS"]["rev"] is None
    reps = {(2024, 2): {"CFS": E((290, 290))}}                                                    # 그해 첫 보고서 — 그대로(가속도도 그대로 둔다)
    assert ACC.quarters(reps)[2024 * 4 + 1]["CFS"]["rev"] == 290


def test_quarters_q4_needs_same_basis_and_currency_q3_cumulative():
    reps = {(2023, 3): {"CFS": E((10, 30), cur="KRW")}, (2023, 4): {"CFS": E((40, None), cur="USD"), "OFS": E((50, None))}}
    q = ACC.quarters(reps)
    assert "CFS" not in q.get(2023 * 4 + 3, {}) and "OFS" not in q.get(2023 * 4 + 3, {})        # 통화가 바뀜 · 별도 3분기 없음 — 가짜 분기 안 만듦


def test_quarters_cumulative_quirk_on_financials_judged_by_op():
    """흥국화재 2026 — 매출 줄이 없는 금융사도 반기 · 3분기 3개월 칸 = 누적이면 앞 분기 누적을 뗀다(영업이익으로 판정)."""
    reps = {(2026, 1): {"OFS": E(op=(-2140, -2140), ni=(-664, -664))},
            (2026, 2): {"OFS": E(op=(33365, 33365), ni=(26167, 26167))},
            (2026, 3): {"OFS": E(op=(-56536, -56536), ni=(-42654, -42654))}}
    q = ACC.quarters(reps)
    n = 2026 * 4
    assert (q[n + 1]["OFS"]["op"], q[n + 1]["OFS"]["ni"]) == (35505, 26831)
    assert (q[n + 2]["OFS"]["op"], q[n + 2]["OFS"]["ni"]) == (-89901, -68821)
    reps[(2026, 2)] = {"OFS": E(op=(35505, 33365), ni=(26831, 26167))}           # 실제 주요계정 — 3개월 ≠ 누적이면 3개월 칸 그대로
    assert ACC.quarters(reps)[n + 1]["OFS"]["op"] == 35505


# ---------------------------------------------------------------- 대조
def P(n, fs="CFS", rev=None, op=None, ni=None, tags=()):
    return {"n": n, "fs": fs, "매출액": rev, "영업이익": op, "당기순이익": ni, "품질": list(tags)}


def test_acc_check_flags_only_over_2pct_and_over_1eok():
    n = 2025 * 4
    pts = [P(n, rev=JO + 199 * 10 ** 8, op=JO + 201 * 10 ** 8, ni=10 ** 9 + 11 * 10 ** 7)]   # 매출 +1.99% · 영업이익 +2.01% · 순이익 +11%(1.1억)
    accq = {n: {"CFS": {"rev": JO, "op": JO, "ni": 10 ** 9, "cur": "KRW"}}}
    r = ACC.acc_check(pts, accq)
    assert set(r["chk"][str(n)]) == {"op", "ni"} and r["chk"][str(n)]["op"]["pct"] == 2.0 and r["chk"][str(n)]["ni"]["pct"] == 11.0
    assert r["chk"][str(n)]["op"]["acc"] == JO and r["chk"][str(n)]["op"]["ours"] == JO + 201 * 10 ** 8
    pts = [P(n, ni=10 ** 9 + 9 * 10 ** 7)]                                   # +9% 지만 0.9억 — 1억 원 안
    r = ACC.acc_check(pts, {n: {"CFS": {"ni": 10 ** 9, "cur": "KRW"}}})
    assert r["chk"] == {} and r["ncmp"] == 1 and r["nq"] == 1 and (r["from"], r["to"]) == (n, n)


def test_acc_check_same_basis_only_and_skips_non_krw_and_fixed_points():
    n = 2025 * 4
    accq = {n: {"OFS": {"rev": 100e9, "cur": "KRW"}},                       # 우리 점은 연결 — 별도만 있으면 맞대지 않음
            n + 1: {"CFS": {"rev": 100e9, "cur": "USD"}},                   # 원화 아님
            n + 2: {"CFS": {"rev": 100e9, "cur": "KRW"}},
            n + 3: {"CFS": {"rev": 100e9, "cur": "KRW"}}}
    pts = [P(n, rev=1), P(n + 1, rev=1), P(n + 2, rev=1, tags=["fx"]), P(n + 3, rev=1, tags=["unit"]), P(n + 4, rev=1),
           {"n": n + 5, "품질": ["gap"]}]                                     # 자료 없는 분기(fs 없음)
    r = ACC.acc_check(pts, accq)
    assert r["chk"] == {} and r["nq"] == 0 and r["skip"] == {"tag": 2, "cur": 1, "fs": 1, "none": 1, "label": 0}


def test_acc_check_dart_line_name_mixup_is_not_a_difference_but_our_mixup_is():
    """주요계정 '영업이익' 칸에 매출이 들고 매출 줄이 없음(롯데렌탈 2021~2023) — DART 쪽 일, 그 칸은 견주지 않는다(순이익은 견줌).
    거꾸로 우리 영업이익이 주요계정 매출과 같으면(우리가 줄을 잘못 고름) 다름으로 잡는다."""
    n = 2022 * 4 + 2
    pts = [P(n, rev=717.7 * JO / 10, op=93.97 * JO / 1000, ni=-6.79 * JO / 1000)]
    r = ACC.acc_check(pts, {n: {"CFS": {"op": 717.7 * JO / 10, "ni": -6.79 * JO / 1000, "cur": "KRW"}}})
    assert r["chk"] == {} and r["skip"]["label"] == 1 and r["ncmp"] == 1 and r["nq"] == 1
    pts = [P(n, rev=717.7 * JO / 10, op=717.7 * JO / 10)]
    r = ACC.acc_check(pts, {n: {"CFS": {"rev": 717.7 * JO / 10, "op": 93.97 * JO / 1000, "cur": "KRW"}}})
    assert list(r["chk"][str(n)]) == ["op"] and r["skip"]["label"] == 0


def test_acc_check_q4_after_misnamed_q3_is_not_compared_for_that_line():
    """롯데렌탈 2023 — 3분기 '영업이익' 칸 = 매출이라 4분기(연간 영업이익 − 3분기 누적 '영업이익') = −1.79조. 그 칸만 빼고 순이익은 견준다.
    줄 구성이 달라도 3분기가 어긋나지 않았으면 4분기는 그대로 견준다."""
    e8 = 10 ** 8
    n3, n4 = 2023 * 4 + 2, 2023 * 4 + 3
    pts = [P(n4, rev=6551 * e8, op=532 * e8, ni=23 * e8), P(n3, rev=6873 * e8, op=814 * e8, ni=397 * e8)]      # 순서가 섞여도
    accq = {n3: {"CFS": {"op": 6873 * e8, "ni": 397 * e8, "cur": "KRW"}}, n4: {"CFS": {"op": -17920 * e8, "ni": 23 * e8, "cur": "KRW"}}}
    r = ACC.acc_check(pts, accq)
    assert r["chk"] == {} and r["skip"]["label"] == 2 and r["ncmp"] == 2 and r["qs"] == [n3, n4]
    accq[n3]["CFS"]["op"] = 814 * e8                                         # 3분기가 바르면 4분기 다름은 그대로 잡는다
    r = ACC.acc_check(pts, accq)
    assert list(r["chk"]) == [str(n4)] and r["skip"]["label"] == 0


def test_acc_check_financials_without_revenue_compare_op_and_ni():
    n = 2025 * 4
    pts = [P(n, rev=None, op=2.3 * JO, ni=1.0 * JO)]
    r = ACC.acc_check(pts, {n: {"CFS": {"op": 2.3 * JO, "ni": 1.3 * JO, "cur": "KRW"}}})
    assert r["ncmp"] == 2 and list(r["chk"][str(n)]) == ["ni"] and r["chk"][str(n)]["ni"]["pct"] == -23.1


# ---------------------------------------------------------------- 받기 · 캐시
def answer_with(firms_ok, status="000"):
    """물은 고유번호 가운데 firms_ok 에 든 회사만 줄을 준다(나머지는 응답에서 빠짐 — 회사별 013)."""
    def a(p):
        rows = [row(c[1:], "CFS", "매출액", 100, 100, corp=c) for c in p["corp_code"].split(",") if c[1:] in firms_ok]
        return {"status": status, "message": "정상", "list": rows}
    return a


def test_fetch_chunks_by_100_and_records_missing_firms_as_none(http, tmp_path):
    calls, box = http
    want = {"%06d" % i: "C%06d" % i for i in range(250)}
    box["answer"] = answer_with({"%06d" % i for i in range(0, 250, 2)})
    r = ACC.fetch(2025, "11014", want, "KEY", NOW, str(tmp_path), full=True)
    assert len(calls) == 3 and [len(c["corp_code"].split(",")) for c in calls] == [100, 100, 50]
    assert all(c["bsns_year"] == "2025" and c["reprt_code"] == "11014" for c in calls)
    f = ACC.read(2025, "11014", str(tmp_path))
    assert len(f["firms"]) == 125 and len(f["none"]) == 125 and r["got"] == 125 and r["stop"] is None
    assert f["full_at"] == f["at"] == NOW.isoformat(timespec="seconds") and f["firms"]["000000"]["CFS"]["rev"] == [100, 100]


def test_fetch_whole_013_marks_every_asked_firm_none(http, tmp_path):
    calls, box = http
    ACC.fetch(2015, "11013", {"000001": "C000001", "000002": "C000002"}, "KEY", NOW, str(tmp_path))
    f = ACC.read(2015, "11013", str(tmp_path))
    assert f["firms"] == {} and set(f["none"]) == {"000001", "000002"}


@pytest.mark.parametrize("bad", [{"status": "020", "message": "요청 제한을 초과하였습니다."}, {"status": "800", "message": "점검"},
                                 ConnectionError("down crtfc_key=SECRET123&x=1")])
def test_fetch_limit_maintenance_and_network_errors_are_not_cached(http, tmp_path, bad):
    calls, box = http
    want = {"%06d" % i: "C%06d" % i for i in range(150)}
    seen = []

    def a(p):
        seen.append(1)
        return answer_with(set(want))(p) if len(seen) == 1 else bad         # 첫 덩이는 정상, 둘째 덩이에서 막힘
    box["answer"] = a
    r = ACC.fetch(2025, "11014", want, "KEY", NOW, str(tmp_path), full=True)
    f = ACC.read(2025, "11014", str(tmp_path))
    assert r["stop"] == (bad.get("status") if isinstance(bad, dict) else "net")
    assert len(f["firms"]) == 100 and f["none"] == {} and "full_at" not in f          # 막힌 덩이는 '없음'으로 남기지 않는다
    assert "SECRET123" not in r["msg"]
    box["answer"] = lambda p: bad
    r2 = ACC.fetch(2024, "11014", want, "KEY", NOW, str(tmp_path))
    assert ACC.read(2024, "11014", str(tmp_path)) is None and r2["calls"] == 1          # 첫 덩이부터 막히면 파일을 만들지 않는다


def test_fetch_keeps_earlier_values_when_a_firm_drops_out_of_a_later_answer(http, tmp_path):
    calls, box = http
    want = {"000001": "C000001"}
    box["answer"] = answer_with({"000001"})
    ACC.fetch(2025, "11014", want, "KEY", NOW, str(tmp_path))
    box["answer"] = answer_with(set())
    ACC.fetch(2025, "11014", want, "KEY", NOW + dt.timedelta(days=1), str(tmp_path))
    f = ACC.read(2025, "11014", str(tmp_path))
    assert "000001" in f["firms"] and f["none"] == {}


def test_reports_due_start_at_2015_annual_and_wait_14_days_after_period_end():
    assert ACC.reports_due(dt.datetime(2016, 1, 14)) == []                                   # 2015 사업보고서 — 기간 끝 + 14일까지는 묻지 않는다
    assert ACC.reports_due(dt.datetime(2016, 4, 14)) == [(2015, "11011")]
    assert ACC.reports_due(dt.datetime(2016, 4, 15, 1)) == [(2015, "11011"), (2016, "11013")]
    assert ACC.reports_due(NOW)[-1] == (2026, "11014") and len(ACC.reports_due(NOW)) == 44


def test_due_recent_report_asks_everyone_once_a_night_and_old_report_only_gaps_and_stale_none():
    want = {"A": "1", "B": "2", "C": "3", "D": "4"}
    f = {"v": 1, "full_at": (NOW - dt.timedelta(hours=3)).isoformat(), "firms": {"A": {}}, "none": {"B": "2026-11-20T02:00:00"}}
    assert ACC.due(2026, "11014", None, want, NOW, True) == ["A", "B", "C", "D"]             # 파일 없음
    assert ACC.due(2026, "11014", f, want, NOW, True) == ["B", "C", "D"]                      # 3시간 전에 모두 물음 — 빈 회사 · 다시 물을 '없음'만
    f2 = dict(f, full_at=(NOW - dt.timedelta(hours=21)).isoformat())
    assert ACC.due(2026, "11014", f2, want, NOW, True) == ["A", "B", "C", "D"]                # 최근 보고서 — 하룻밤에 한 번 모두
    # 옛 보고서 — 파일에 없는 회사(D)와 기간 끝 + 100일 전에 받고 하루가 지난 '없음'(B)만
    old = {"v": 1, "firms": {"A": {}}, "none": {"B": "2026-11-20T02:00:00", "C": "2026-12-09T12:00:00"}}
    assert ACC.due(2026, "11014", old, want, NOW, False) == ["B", "D"]                         # C 는 14시간 전에 물음(하루 안)
    late = {"v": 1, "firms": {"A": {}}, "none": {"B": "2025-03-01T02:00:00", "C": "2025-03-01T02:00:00"}}
    assert ACC.due(2024, "11014", late, want, NOW, False) == ["D"]                             # 기한 지나 받은 '없음'은 믿는다


def test_refresh_readonly_or_without_key_makes_no_call(http, tmp_path, monkeypatch):
    calls, box = http
    want = {"000001": "C000001"}
    assert ACC.refresh(want, "KEY", NOW, str(tmp_path), readonly=True)["stop"] == "readonly"
    monkeypatch.setenv("GIUP_READONLY", "1")
    assert ACC.refresh(want, "KEY", NOW, str(tmp_path))["stop"] == "readonly"
    monkeypatch.delenv("GIUP_READONLY")
    assert ACC.refresh(want, "", NOW, str(tmp_path))["stop"] == "nokey"
    assert calls == [] and not os.listdir(str(tmp_path))


def test_refresh_recent_reports_first_then_old_within_budget_and_stops_on_020(http, tmp_path):
    calls, box = http
    want = {"000001": "C000001"}
    box["answer"] = answer_with({"000001"})
    r = ACC.refresh(want, "KEY", NOW, str(tmp_path), budget=3, recent=2)
    asked = [(c["bsns_year"], c["reprt_code"]) for c in calls]
    assert asked == [("2026", "11014"), ("2026", "11012"), ("2026", "11013"), ("2025", "11011"), ("2025", "11014")]
    assert r["calls"] == 5 and r["stop"] is None
    calls.clear()
    r = ACC.refresh(want, "KEY", NOW + dt.timedelta(hours=1), str(tmp_path), budget=3, recent=2)
    assert [(c["bsns_year"], c["reprt_code"]) for c in calls][:1] == [("2025", "11012")]       # 최근 둘은 받은 지 1시간 — 건너뜀, 옛 보고서 이어 채움
    calls.clear()
    box["answer"] = lambda p: {"status": "020", "message": "요청 제한"}
    r = ACC.refresh(want, "KEY", NOW + dt.timedelta(days=1), str(tmp_path), budget=50, recent=2)
    assert len(calls) == 1 and r["stop"] == "020"


# ---------------------------------------------------------------- 화면 값(view)
def _store(tmp, year, reprt, firms, none=None, at="2026-12-10T02:30:00"):
    p = os.path.join(tmp, "%d_%s.json" % (year, reprt))
    with open(p, "w", encoding="utf-8") as fh:
        json.dump({"v": 1, "year": year, "reprt": reprt, "at": at, "firms": firms, "none": none or {}}, fh, ensure_ascii=False)


def test_view_reads_report_files_and_explains_when_nothing_to_compare(tmp_path, monkeypatch):
    monkeypatch.setattr(ACC, "_FIRM", {})
    d = str(tmp_path / "fin_key")
    n = 2025 * 4
    pts = [P(n, rev=100e9, op=30e9, ni=10e9)]
    v = ACC.view("000001", pts, d)
    assert v["nq"] == 0 and "아직 받지 않음" in v["why"] and v["nall"] == 1
    os.makedirs(d)
    _store(d, 2025, "11013", {"000001": {"rc": "r", "CFS": E((100e9, 100e9), (20e9, 20e9), (10e9, 10e9))}}, {"000002": "2025-06-01T02:00:00"})
    v = ACC.view("000001", pts, d)
    assert v["nq"] == 1 and v["chk"][str(n)]["op"]["acc"] == 20e9 and v["chk"][str(n)]["op"]["pct"] == 50.0 and v["at"] == "2026-12-10T02:30:00"
    assert "자료가 없음" in ACC.view("000002", pts, d)["why"]
    assert "아직 묻지 않음" in ACC.view("000003", pts, d)["why"]
    _store(d, 2025, "11013", {"000001": {"rc": "r", "CFS": E((100e9, 100e9), cur="USD")}})
    assert "원화가 아님" in ACC.view("000001", pts, d)["why"]                                  # 파일이 바뀌면 다시 읽는다
