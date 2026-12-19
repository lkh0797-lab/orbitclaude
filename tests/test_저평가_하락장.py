# -*- coding: utf-8 -*-
"""저평가 — 하락장 매수 백테스트(도구/저평가_하락장_백테스트.py · 서버 /api/value_crash · 화면 valCrash, 2026-12-19).
국면 규칙 · 앞을 안 보는지(신호일 뒤 분기 · 주가를 잘라도 같은 판정) · 수익률 셈 · 요약 · 서버 파일 서빙 · 화면 금지어.
서버를 띄우지 않고 모듈만 읽는다. 쓰는 곳은 tmp_path 뿐."""
import os, sys, json, random, datetime as dt, importlib.util as ilu
import pytest

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
_sp = ilu.spec_from_file_location("저평가_하락장_시험", os.path.join(BASE, "도구", "저평가_하락장_백테스트.py"))
M = ilu.module_from_spec(_sp); _sp.loader.exec_module(M)
_ss = ilu.spec_from_file_location("서버_저평가하락장_시험", os.path.join(BASE, "서버.py"))
SRV = ilu.module_from_spec(_ss); _ss.loader.exec_module(SRV)

BANNED = ("매수 기회", "바닥 신호", "기대 수익")


def _days(a, b):
    d0, d1 = dt.date(*a), dt.date(*b)
    out = []
    while d0 <= d1:
        if d0.weekday() < 5:
            out.append(d0.strftime("%Y%m%d"))
        d0 += dt.timedelta(days=1)
    return out


# ---------------------------------------------------------------- 국면
def _path(levels, seg=5):
    """[(값, 이어지는 날 수)...] → 종가 목록(구간 사이는 곧게)."""
    out = [levels[0][0]]
    for (a, _), (b, n) in zip(levels, levels[1:]):
        for k in range(1, n + 1):
            out.append(a + (b - a) * k / n)
    return out


def test_episode_entries_and_kinds():
    # 300일 오르다 100 → 89(−11%) → 78(−22%) → 86(저점 +10%) → 97(−3%, 끝) → 다시 89 → 92 → 98(조정)
    closes = _path([(60, 0), (100, 300), (89, 10), (78, 10), (86, 5), (97, 10), (89, 10), (98, 10)])
    dates = ["2014%04d" % i for i in range(len(closes))]       # 순서만 쓰는 가짜 날짜(from 2013 이후)
    eps = M.episodes(dates, closes)
    assert len(eps) == 2
    a, b = eps
    assert a["kind"] == "하락장" and b["kind"] == "조정"
    dd = M.dd_series(closes)
    assert dd[a["E1"]] <= -0.10 and dd[a["E1"] - 1] > -0.10                    # −10% 첫날
    assert dd[a["E2"]] <= -0.20 and all(x > -0.20 for x in dd[a["E1"]:a["E2"]])  # −20% 첫날
    low = min(closes[a["start"]:a["E3"]])
    assert closes[a["E3"]] >= low * 1.10 and all(c < min(closes[a["start"]:k + 1]) * 1.10 for k, c in enumerate(closes) if a["start"] <= k < a["E3"])
    assert dd[a["end"]] > -0.05 and b["start"] > a["end"]
    assert b["E2"] is None and b["E3"] is None                                  # 조정 · 반등 전에 끝남


def test_episode_entries_use_only_past_closes():
    """진입일(E1 · E2 · E3)은 그날까지 종가로 정해진다 — 그 뒤를 잘라도 같은 날."""
    rnd = random.Random(7)
    closes, x = [], 100.0
    for _ in range(2500):
        x *= 1 + rnd.gauss(0.0003, 0.018)
        closes.append(x)
    dates = ["2014%04d" % i for i in range(len(closes))]
    full = M.episodes(dates, closes)
    assert full, "가짜 경로에 국면이 하나는 있어야 시험이 뜻이 있다"
    for ep in full:
        for k in ("E1", "E2", "E3"):
            i = ep[k]
            if i is None:
                continue
            cut = M.episodes(dates[:i + 1], closes[:i + 1])
            same = [e for e in cut if e["start"] == ep["start"]]
            assert same and same[0][k] == i


def test_real_kospi_has_the_known_crashes():
    p = os.path.join(BASE, ".cache", "price_idx", "KOSPI.json")
    if not os.path.exists(p):
        pytest.skip("KOSPI 캐시 없음")
    k = M.read_idx("KOSPI")
    eps = M.episodes(k["d"], k["p"])
    starts = [k["d"][e["start"]] for e in eps]
    span = lambda e: (k["d"][e["start"]], k["d"][e["end"]] if e["end"] is not None else "99999999")
    for day in ("20200319", "20220930", "20240805"):          # 코로나 · 2022 하락장 · 2024-08 급락이 국면 안
        assert any(a <= day < b for a, b in map(span, eps)), day
    assert all(s >= "20130101" for s in starts)
    bear = [e for e in eps if e["kind"] == "하락장"]
    assert any(k["d"][e["E2"]][:6] == "202003" for e in bear)


# ---------------------------------------------------------------- 그날의 저평가 — 앞을 안 본다
LABS = ["%dQ%d" % (y, q) for y in (2018, 2019, 2020, 2021) for q in (1, 2, 3, 4)]


def _filed(lab):
    e = M.qend(lab)
    return M.shift(e, 90 if lab.endswith("Q4") else 45)


def _comp(bad_future=True):
    R = {}
    for i, lab in enumerate(LABS):
        R[lab] = {"ni_ttm": 100.0 + i, "eps_ttm": 10.0, "ni_yoy": 4.0, "rev_yoy": 6.0, "per": 8.0 + (i % 5),
                  "debt": 50.0, "eq_total": 100.0, "mp_yoy": 2.0}
    if bad_future:      # 2021Q2(접수 2021-08-14) 뒤는 이익이 반 토막 — 신호일 2021-06-10 판정에 섞이면 후보에서 빠진다
        for lab in ("2021Q2", "2021Q3", "2021Q4"):
            R[lab].update(ni_yoy=-50.0, eps_ttm=1.0)
    return {"code": "999999", "name": "가짜", "labs": LABS, "filed": {l: _filed(l) for l in LABS}, "R": R}


def _px():
    d = _days((2018, 1, 2), (2022, 12, 30))
    p = []
    for x in d:
        if x < "20210301":
            p.append(100.0)
        elif x < "20210601":
            p.append(100.0 - 40.0 * (int(x[4:6]) - 3) / 3)
        elif x < "20211001":
            p.append(60.0)
        else:
            p.append(150.0)          # 신호일 뒤 크게 오름 — 판정에 섞이면 안 된다
    return {"d": d, "p": p}


SPEC = {"weights": [{"key": "px_yoy", "name": "주가 1년", "w": 1.0, "dir": -1}, {"key": "debt_eq", "name": "부채비율", "w": 1.0, "dir": -1}],
        "dist": {"px_yoy": [-60.0, -50.0, -40.0, -30.0, -20.0, 0.0, 20.0], "debt_eq": [20.0, 50.0, 80.0, 120.0, 200.0, 300.0]}}


def _trunc(comp, px, s):
    labs = [l for l in comp["labs"] if comp["filed"][l] <= s]
    c2 = {"code": comp["code"], "name": comp["name"], "labs": labs, "filed": {l: comp["filed"][l] for l in labs},
          "R": {l: comp["R"][l] for l in labs}}
    k = sum(1 for x in px["d"] if x <= s)
    return c2, {"d": px["d"][:k], "p": px["p"][:k]}


def test_state_uses_only_reports_filed_by_signal_day():
    comp, px = _comp(), _px()
    s = "20210610"
    st = M.state_at(comp, px, s, SRV._val_rank, SPEC)
    assert st["lab"] == "2021Q1"                         # 2021Q2 는 08-14 접수 — 아직 모른다
    assert st["fell"] and st["cand"] and st["ni_yoy"] == 4.0
    assert st["price_d"] <= s and st["price"] == 60.0
    assert st["tier"] in ("저평가", "관찰") and st["score"] is not None
    c2, p2 = _trunc(comp, px, s)
    st2 = M.state_at(c2, p2, s, SRV._val_rank, SPEC)
    keys = ("lab", "dd", "per", "per_pct", "px_yoy", "ret1m", "ret3m", "ni_yoy", "debt_eq", "cand", "tier", "score")
    assert {k: st[k] for k in keys} == {k: st2[k] for k in keys}             # 신호일 뒤를 잘라도 한 글자도 같다


def test_later_report_changes_the_state_only_after_it_is_filed():
    comp, px = _comp(), _px()
    before = M.state_at(comp, px, "20210813", SRV._val_rank, SPEC)
    after = M.state_at(comp, px, "20210815", SRV._val_rank, SPEC)
    assert before["lab"] == "2021Q1" and before["cand"]
    assert after["lab"] == "2021Q2" and not after["cand"]                    # 접수 다음 날부터 반 토막 이익이 보인다


def test_unknown_filing_date_is_not_known():
    comp, px = _comp(), _px()
    del comp["filed"]["2021Q1"]
    st = M.state_at(comp, px, "20210610", SRV._val_rank, SPEC)
    assert st["lab"] == "2020Q4"


def test_bad_unit_and_stale_are_not_judged():
    comp, px = _comp(), _px()
    comp["R"]["2021Q1"]["eps_ttm"] = 7e9             # LG 2016~18 꼴 — EPS 70억 원
    st = M.state_at(comp, px, "20210610", SRV._val_rank, SPEC)
    assert st["bad_unit"] and not st["judge"] and not st["cand"]
    comp = _comp()
    comp["filed"] = {l: f for l, f in comp["filed"].items() if l < "2020Q2"}       # 마지막 아는 분기 = 2020Q1(말 03-31)
    st = M.state_at(comp, px, "20210610", SRV._val_rank, SPEC)
    assert st["lab"] is None and not st["judge"]                                    # 240일 넘게 묵음


def test_real_materials_do_not_look_ahead():
    """만들어 둔 재료(있으면)로 — 회사 몇 곳 × 신호일 몇 날, 신호일 뒤 분기 · 주가를 잘라도 같은 판정."""
    if not os.path.exists(M.COMP):
        pytest.skip("재료 파일 없음(도구를 아직 안 돌림)")
    with open(M.COMP, encoding="utf-8") as fh:
        comps = json.load(fh)["comps"]
    codes = [c for c in ("005930", "000660", "035420", "051910", "064760", "005380") if c in comps][:4]
    assert codes
    for code in codes:
        with open(os.path.join(BASE, ".cache", "price", code + ".json"), encoding="utf-8") as fh:
            pr = json.load(fh)
        ks = sorted(pr)
        px = {"d": ks, "p": [float(pr[k]) for k in ks]}
        for s in ("20181025", "20200313", "20220127", "20240805"):
            a = M.state_at(comps[code], px, s, SRV._val_rank, SPEC)
            c2, p2 = _trunc_real(comps[code], px, s)
            b = M.state_at(c2, p2, s, SRV._val_rank, SPEC)
            if a is None:
                assert b is None
                continue
            assert {k: a.get(k) for k in a if k != "score_parts"} == {k: b.get(k) for k in b if k != "score_parts"}, (code, s)


def _trunc_real(comp, px, s):
    labs = [l for l in comp["labs"] if comp["filed"].get(l) and comp["filed"][l] <= s]
    c2 = dict(comp, labs=labs, filed={l: comp["filed"][l] for l in labs}, R={l: comp["R"][l] for l in labs})
    k = sum(1 for x in px["d"] if x <= s)
    return c2, {"d": px["d"][:k], "p": px["p"][:k]}


# ---------------------------------------------------------------- 수익률 · 요약
def test_hold_return_rules():
    px = {"d": ["20200102", "20200103", "20200106", "20200401", "20200415"], "p": [100.0, 110.0, 120.0, 132.0, 150.0]}
    assert M.hold_ret(px, "20200104", 91, "20201231") is None                 # 그날 안 거래 — 사지 않는다
    r, cut = M.hold_ret(px, "20200103", 91, "20201231")                         # 04-03 이하 마지막 = 04-01
    assert abs(r - 20.0) < 1e-9 and not cut
    r, cut = M.hold_ret(px, "20200103", 182, "20201231")                        # 07-03 이하 마지막 = 04-15, 끊김
    assert abs(r - (150 / 110 - 1) * 100) < 1e-9 and cut
    assert M.hold_ret(px, "20200103", 365, "20201231") == "wait"


def test_basket_is_equal_weight_mean():
    pxs = {"A": {"d": ["20200102", "20200402"], "p": [100.0, 150.0]}, "B": {"d": ["20200102", "20200402"], "p": [100.0, 90.0]}}
    ret, cut, n = M.basket(pxs, ["A", "B"], "20200102", "20201231")
    assert abs(ret["3m"] - 20.0) < 1e-9 and n["3m"] == 2 and ret["12m"] is None


def _entry(e, val, kospi, all_, obs, thin=False, n_val=3):
    R = lambda v: {"3m": v, "6m": v, "12m": None}
    return {"e": e, "thin": thin, "n_val": n_val, "ret": {"val": R(val), "obs": R(obs), "cand": R(val), "all": R(all_), "kospi": R(kospi), "kosdaq": R(kospi)}}


def test_summary_skips_thin_and_counts_wins():
    evs = [{"entries": [_entry("E1", 10, 5, 8, 2), _entry("E2", -5, 0, -2, -6)]},
           {"entries": [_entry("E1", 0, 4, 3, 1)]},
           {"entries": [_entry("E1", 99, 0, 0, 0, thin=True)]}]
    sm = M.summarize(evs)
    e1 = sm["E1"]
    assert e1["n"]["3m"] == 2 and e1["n"]["12m"] == 0
    assert e1["mean"]["3m"]["val"] == 5.0 and e1["diff"]["3m"]["kospi"] == 0.5
    assert e1["wins"]["3m"]["kospi"] == [1, 2] and e1["wins"]["3m"]["obs"] == [1, 2]
    assert sm["E2"]["n"]["3m"] == 1 and sm["E3"]["n_events"] == 0


def test_run_end_to_end_small(tmp_path):
    """가짜 시장 하나 — 국면 → 진입 → 평가가 한 덩이로 나오고, 금지어가 없다."""
    days = _days((2019, 1, 2), (2022, 12, 30))
    kp = []
    for x in days:
        kp.append(100.0 if x < "20210301" else 70.0 if x < "20211001" else 105.0)
    kospi = {"d": days, "p": kp}
    comp, px = _comp(bad_future=False), _px()
    px = {"d": [d for d in px["d"] if d in set(days)], "p": [p for d, p in zip(px["d"], px["p"]) if d in set(days)]}
    res = M.run({"999999": comp}, {"999999": px}, {}, kospi, kospi, SRV._val_rank, SPEC)
    assert res["events"] and res["events"][0]["kind"] == "하락장"
    x = res["events"][0]["entries"][0]
    assert x["e"] == "E1" and x["b"] > x["s"] and x["n_univ"] == 1
    blob = json.dumps(res, ensure_ascii=False)
    assert not any(w in blob for w in BANNED)


# ---------------------------------------------------------------- 서버 · 화면
def test_server_view_missing_then_file(monkeypatch, tmp_path):
    p = tmp_path / "crash_bt.json"
    monkeypatch.setattr(SRV, "VAL_CRASH", str(p))
    monkeypatch.setattr(SRV, "_INDF", {})
    v = SRV.value_crash_view()
    assert v["missing"] and "저평가_하락장_백테스트.py" in v["cmd"]
    p.write_text(json.dumps({"v": 1, "events": [{"start": "20200228"}]}), encoding="utf-8")
    assert SRV.value_crash_view()["events"][0]["start"] == "20200228"


def test_screen_and_texts_have_no_banned_words():
    with open(os.path.join(BASE, "웹", "index.html"), encoding="utf-8") as fh:
        html = fh.read()
    a = html.index("function valCrash(")
    b = html.index("function vcrPicks(")
    seg = html[a:html.index("\n}", b)]
    assert "/api/value_crash" in seg and "body.appendChild(valCrash())" in html
    assert not any(w in seg for w in BANNED)
    assert not any(w in t for t in M.RULES_TEXT + M.CAVEATS for w in BANNED)
    if os.path.exists(M.OUT):
        with open(M.OUT, encoding="utf-8") as fh:
            assert not any(w in fh.read() for w in BANNED)


def test_caveats_name_the_known_biases():
    blob = " ".join(M.CAVEATS)
    for w in ("사건이 몇 개뿐", "상장폐지", "새 근거가 아니다", "슬리피지"):
        assert w in blob
