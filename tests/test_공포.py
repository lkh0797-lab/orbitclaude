# -*- coding: utf-8 -*-
"""공포.py — 받은 자료 다듬기 · 미국→한국 시점 맞춤(미래 섞임 없음) · 백분위 · 사건 묶음 · 사건 뒤 결과 · 위기 묶음 · 보정 · 판정 · 지도.
합성 자료만(네트워크 없음)."""
import os
import importlib.util as ilu
import datetime as dt

import pytest

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_sp = ilu.spec_from_file_location("공포_시험", os.path.join(BASE, "공포.py"))
G = ilu.module_from_spec(_sp)
_sp.loader.exec_module(G)


def weekdays(start, n):
    d, out = dt.date(int(start[:4]), int(start[4:6]), int(start[6:])), []
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d.strftime("%Y%m%d"))
        d += dt.timedelta(days=1)
    return out


# ---------------------------------------------------------------- 받기 · 다듬기
def test_parse_cboe_csv_close_and_two_column():
    t = "DATE,OPEN,HIGH,LOW,CLOSE\n01/02/1990,17.24,17.24,17.24,17.24\n01/03/1990,18.19,18.19,18.19,0\nbad,row\n"
    assert G.parse_cboe_csv(t) == {"19900102": 17.24}
    assert G.parse_cboe_csv("DATE,VVIX\n03/06/2006,71.73\n") == {"20060306": 71.73}


def test_clean_drops_vix_holiday_rows_and_saturdays():
    data = {"vix": {"20090917": 20.0, "20220527": 25.7, "20220530": 26.5, "20220531": 26.0},
            "vix3m": {"20220527": 27.0, "20220531": 27.5},
            "kospi": {"19990102": 500.0, "19990104": 510.0}}               # 1999-01-02 은 토요일
    out, log = G.clean(data)
    assert "20220530" not in out["vix"] and "20090917" in out["vix"]          # VIX3M 시작 전 날은 그대로
    assert log["vix_holiday"] == ["20220530"]
    assert "19990102" not in out["kospi"] and log["saturday"] == 1
    assert "20220530" in data["vix"]                                            # 원본은 안 건드린다


def test_clean_keeps_vix_newer_than_vix3m():
    data = {"vix": {"20261021": 18.0, "20261022": 19.0, "20261023": 19.5, "20261020": 17.3},
            "vix3m": {"20090918": 26.0, "20261020": 20.0}}                       # VIX3M 이 아직 안 붙은 최근 3일
    out, log = G.clean(data)
    assert max(out["vix"]) == "20261023" and log["vix_holiday"] == [] and log["vix_after_v3"] == 3


def test_boot_groups_resamples_whole_groups():
    assert G.boot_groups([[1.0, 1.0]]) is None
    lo, hi = G.boot_groups([[1.0, 1.0, 1.0], [3.0]], nboot=500, seed=1, shift=1.0)
    assert 0.0 <= lo <= hi <= 2.0


def test_splice_recent_only_when_overlap_matches():
    base = {"20240102": 100.0, "20240103": 101.0, "20240104": 102.0}
    extra = {"20240102": 100.0, "20240103": 101.0, "20240104": 102.0, "20240105": 103.0, "20240106": 104.0}   # 1-06 토요일
    out, add = G.splice_recent(base, extra)
    assert add == ["20240105"] and out["20240105"] == 103.0
    bad = dict(extra, **{"20240104": 110.0})
    out2, add2 = G.splice_recent(base, bad)
    assert add2 == [] and out2 == base


# ---------------------------------------------------------------- 시점 · 백분위
def test_asof_strict_never_uses_same_or_later_us_date():
    v, d = G.asof(["20240102", "20240103"], [10.0, 20.0], ["20240102", "20240103", "20240104"], strict=True)
    assert v == [None, 10.0, 20.0] and d == [None, "20240102", "20240103"]
    v2, _ = G.asof(["20240102"], [10.0], ["20240102"], strict=False)
    assert v2 == [10.0]


def test_build_frame_alignment_and_freshness():
    D = weekdays("20240102", 30)
    data = {"kospi": {d: 100.0 + i for i, d in enumerate(D)},
            "vix": {D[0]: 10.0, D[1]: 20.0, D[3]: 40.0},                       # 미국 D[2] 휴일
            "vix3m": {D[0]: 11.0, D[1]: 21.0, D[3]: 30.0},
            "frgn": {D[5]: -5.0}, "mcap": {d: 1000.0 for d in D},
            "usdkrw": {D[0]: 1300.0, D[20]: 1310.0}}
    F = G.build_frame(data)
    i1 = D.index(D[1])
    assert F["vix"][0] is None and F["vix"][1] == 10.0 and F["vix_d"][1] == D[0]          # 한국 D[1] 엔 미국 D[0] 값
    assert F["vix"][3] == 20.0 and F["vix_fresh"][3] is False and F["vix_chg1"][3] is None  # 새 미국 값이 없던 날은 변화 없음
    assert F["vix"][4] == 40.0 and F["vix_chg1"][4] == pytest.approx(1.0)                  # 한국이 마지막으로 본 20 → 40
    assert F["vix_ratio"][4] == pytest.approx(40.0 / 30.0)
    assert F["frgn"][5] == -5.0 and F["frgn"][6] is None                                   # 외국인은 그날 값만
    assert F["usdkrw"][0] == 1300.0                                                         # 같은 날 값(0일)도 살아 있다
    assert F["usdkrw"][4] == 1300.0 and F["usdkrw"][6] is None                              # 일주일 넘게 묵으면 없음
    assert F["kospi_usd"][0] == pytest.approx(100.0 / 1300.0)
    assert i1 == 1


def test_trailing_pct_window_ties_and_min_n():
    out = G.trailing_pct([1, 2, 3, 2, 5], win=3, min_n=2)
    assert out[0] is None and out[1] is None
    assert out[2] == pytest.approx(100.0)                         # 3 은 [1, 2] 보다 크다
    assert out[3] == pytest.approx((1 + 0.5) / 3 * 100)           # 2 vs [1, 2, 3] — 작은 1개 + 같은 1개 × ½
    assert out[4] == pytest.approx(100.0)


def test_drawdown_and_roll_sum():
    dd = G.drawdown([10, 12, 9, 12, 6], n=3)
    assert dd[:2] == [None, None] and dd[2] == pytest.approx(9 / 12 - 1) and dd[4] == pytest.approx(0.5 - 1)
    assert G.roll_sum([1, 2, None, 4, 5, 6], 2) == [None, 3, None, None, 9, 11]


# ---------------------------------------------------------------- 사건
def test_fire_fresh_cross_and_cooldown():
    c = [False, True, True, False, True, False, False, True]
    assert G.fire(c, cool=2) == [1, 4, 7]
    assert G.fire(c, cool=3) == [1, 7]                            # 4 는 1 뒤 3일 안 — 같은 사건
    assert G.fire([True, True], cool=0) == [0]                    # 켜진 채 이어진 날은 새 사건이 아니다


def test_forward_ret_mae_trough_recovery():
    closes = [100, 90, 80, 95, 101, 110]
    f = G.forward(closes, 0, horizons=(2, 5))
    assert f[2]["ret"] == pytest.approx(-0.2) and f[2]["mae"] == pytest.approx(-0.2) and f[2]["trough"] == 2 and f[2]["rec"] is None
    assert f[5]["ret"] == pytest.approx(0.1) and f[5]["trough"] == 2 and f[5]["rec"] == 4
    assert G.forward([100, 101, 102], 0, horizons=(2,))[2]["rec"] == 0       # 한 번도 안 빠지면 0
    assert 5 not in G.forward(closes, 2, horizons=(5,))                       # 자료가 모자라면 그 기간은 없음


def test_clusters_by_gap():
    assert G.clusters([10, 50, 300, 320, 700], 120) == [[10, 50], [300, 320], [700]]


def test_bh_and_sign_and_wilson():
    q = G.bh([0.01, 0.04, 0.03, None])
    assert q[0] == pytest.approx(0.03) and q[1] == pytest.approx(0.04) and q[2] == pytest.approx(0.04) and q[3] is None
    assert G.sign_p(3, 3) == pytest.approx(0.125)
    lo, hi = G.wilson(7, 10)
    assert lo < 0.7 < hi


def test_verdict_rules():
    assert G.verdict([0.01, 0.1], [0.02, 0.09], 12) == "평소보다 나았다"
    assert G.verdict([0.01, 0.1], [-0.01, 0.09], 12) == "차이를 확신할 수 없다"      # 중앙 구간이 0 을 걸치면
    assert G.verdict([-0.1, -0.01], None, 12) == "평소보다 못했다"
    assert G.verdict([0.01, 0.1], [0.02, 0.09], 5) == "표본이 적어 판단하지 않음"


def _flat_frame(n=900, jump_at=(300, 600)):
    D = weekdays("20000103", n)
    K, k = [], 100.0
    for i in range(n):
        k *= 1.0005
        K.append(k)
    F = {"d": D, "kospi": K, "rv20_pct": [50.0] * n}
    return F


def test_study_excess_matches_manual_and_baseline_same_window():
    F = _flat_frame()
    C = F["kospi"]
    idx = [300, 600]
    s, rows = G.study(F, "vix30", idx, "kospi", 0, horizons=(20,), nboot=200, nplacebo=200, w0=100)
    x = s["h"]["20"]
    ev = [C[j + 20] / C[j] - 1 for j in idx]
    base = [C[j + 20] / C[j] - 1 for j in range(100, len(C) - 20)]
    assert x["ev"]["n"] == 2 and x["ex_mean"] == pytest.approx(sum(ev) / 2 - sum(base) / len(base))
    assert x["n_eff"] == 2 and s["from"] == F["d"][100]
    s2, _ = G.study(F, "vix30", idx, "kospi", 0, horizons=(20,), nboot=50, w0=100, light=True)
    assert "placebo" not in s2["h"]["20"] and s2["h"]["20"]["ex_mean"] == pytest.approx(x["ex_mean"])


def test_study_buy_lag_moves_entry():
    F = _flat_frame()
    s, rows = G.study(F, "vix30", [300], "kospi", 1, horizons=(20,), nboot=50, nplacebo=50, w0=100)
    assert rows[0]["buy"] == F["d"][301] and rows[0]["sig"] == F["d"][300]


def test_study_vm_drops_unmatched_and_drop_both_ends():
    F = _flat_frame()
    F["rv20"] = [None] * 400 + [20.0 + (i % 10) for i in range(500)]      # 앞 사건(300)은 변동성 자료가 없다
    s, _ = G.study(F, "vix30", [300, 600, 700], "kospi", 0, horizons=(20,), nboot=50, nplacebo=50, w0=100)
    x = s["h"]["20"]
    assert x["vm"]["n"] == 2                                                # 못 맞춘 사건은 평소로 대체하지 않고 뺀다
    assert set(x["drop"]) >= {"top1", "top2", "bot1", "bot2", "top", "bot"} and "max_drop" in x["loo"]


def test_fear_map_day_weighted_not_run_weighted():
    n = 900
    D = weekdays("20000103", n)
    C = [100.0] * n
    vix = [25.0] * n
    for j in range(100, 103):                                               # 짧은 국면(3일) 뒤 급락
        vix[j] = 15.0
    for j in range(103, 200):
        C[j] = 50.0
    for j in range(400, 600):                                               # 긴 국면(200일), 평평
        vix[j] = 15.0
    F = {"d": D, "kospi": C, "vix": vix, "dd252": [-0.05] * n, "frgn20": [0.0] * n}
    M = G.fear_map(F, h=20)
    c = [x for x in M["cells"] if x["vix"] == "VIX 20 밑" and x["dd"] == "고점 −10% 안"][0]
    assert c["n_runs"] == 2 and c["n_crises"] == 2
    # 날 가중: 3일만 −50%, 200일은 0 → 평균은 −50% × 3/203 근처(국면 가중이면 −25%)
    assert c["mean"] == pytest.approx(-0.5 * 3 / (3 + 200), abs=0.01)


def test_fear_map_excludes_current_run():
    n = 700
    D = weekdays("20000103", n)
    F = {"d": D, "kospi": [100.0 + i * 0.1 for i in range(n)], "vix": [15.0] * n, "dd252": [-0.35] * n,
         "frgn20": [0.0] * n}
    M = G.fear_map(F, h=20)
    here = [c for c in M["cells"] if c["here"]][0]
    assert here["vix"] == "VIX 20 밑" and here["dd"] == "−30% 밑"
    assert here["n_runs"] == 0 and here["cur_start"] == D[0]                 # 지금 국면 하나뿐 — 과거로 세지 않는다


def test_now_state_merges_realized_vol_into_vkospi_row():
    D = weekdays("20200102", 400)
    data = {"kospi": {d: 100.0 + (i % 7) for i, d in enumerate(D)}, "vix": {d: 20.0 for d in D}, "vix3m": {d: 21.0 for d in D},
            "vkospi": {d: 20.0 + (i % 30) for i, d in enumerate(D[:-1])}}         # 마지막 한국 날엔 아직 안 붙었다
    F = G.build_frame(data)
    n = G.now_state(F, {})
    keys = [x["key"] for x in n["ind"]]
    assert "vkospi" in keys and "rv20" not in keys                          # 한국 변동성은 한 줄
    vk = [x for x in n["ind"] if x["key"] == "vkospi"][0]
    assert vk["asof"] == D[-2] and vk["sub"]["name"] == "실제 출렁임(20일)" and vk["win_n"] == 399
    data.pop("vkospi")
    n2 = G.now_state(G.build_frame(data), {})
    assert "rv20" in [x["key"] for x in n2["ind"]] and "vkospi" not in [x["key"] for x in n2["ind"]]   # 못 받으면 실현변동성으로


def test_rules_hash_changes_with_primary(monkeypatch):
    h0 = G.rules_hash()
    assert len(h0) == 12 and G.rules_hash() == h0
    monkeypatch.setitem(G.PRIMARY, "h", 120)
    assert G.rules_hash() != h0


def test_event_conditions_keys_cover_events():
    D = weekdays("20000103", 40)
    data = {"kospi": {d: 100.0 for d in D}, "vix": {d: 35.0 for d in D}, "vix3m": {}, "frgn": {}, "mcap": {}}
    F = G.build_frame(data)
    conds = G.event_conditions(F)
    assert set(conds) == set(G.EVENT_KEYS) and set(G.NEED) == set(G.EVENT_KEYS)
    assert conds["vix30"][1] is True and conds["vix30"][0] is False         # 첫날엔 붙일 앞선 미국 값이 없다


def test_fear_hist_bands_episodes_and_kospi_before_fear():
    # 화면 '공포 국면 30년' — 띠는 같은 단계(30~40 · 40↑)가 이어진 날, 기간은 gap 거래일 안의 공포 날을 묶음, KOSPI 는 공포 첫날의 전날부터
    D = weekdays("20200101", 60)
    vix = [20.0] * 60
    for j, v in ((10, 31.0), (11, 42.0), (12, 44.0), (13, 33.0), (30, 35.0), (55, 30.0)):
        vix[j] = v
    K = [100.0] * 60
    K[9], K[10], K[12], K[13], K[30] = 95.0, 90.0, 80.0, 85.0, 99.0
    H = G.fear_hist({"d": D, "kospi": K, "vix": vix, "dd252": [-0.05] * 60}, gap=20)
    assert H["bands"] == [[D[10], D[10], 1], [D[11], D[12], 2], [D[13], D[13], 1], [D[30], D[30], 1], [D[55], D[55], 1]]
    e1, e2 = H["episodes"]                                                   # 10~13 과 30 은 16 거래일 사이 → 하나, 55 는 24 사이 → 따로
    assert (e1["s"], e1["e"], e1["n"], e1["days"], e1["ext"]) == (D[10], D[30], 21, 5, 2)
    assert e1["peak"] == 44.0 and e1["peak_d"] == D[12]
    assert e1["k0"] == 95.0 and e1["k0_d"] == D[9] and e1["lo"] == 80.0 and e1["lo_d"] == D[12]
    assert e1["lo_ret"] == pytest.approx(80 / 95 - 1, abs=1e-4) and e1["ret"] == pytest.approx(99 / 95 - 1, abs=1e-4) and e1["dd0"] == -0.05
    assert (e2["s"], e2["e"], e2["days"], e2["ext"]) == (D[55], D[55], 1, 0)
    assert e1["open"] is False and e2["open"] is True and e2["k1_d"] == D[59]  # 마지막 공포 날 뒤 20 거래일이 안 지났다 — 진행 중, KOSPI 는 오늘까지
    assert len(H["d"]) == len(H["k"]) == len(H["v"]) == len(H["lvl"]) == 60 and H["gap"] == 20 and H["lvl"][11] == 2
    assert len(G.fear_hist({"d": D, "kospi": K, "vix": vix}, gap=15)["episodes"]) == 3   # 묶는 빈틈을 줄이면 갈린다


def test_chart_series_carries_vkospi_with_its_own_date():
    # ① 차트 — VKOSPI 도 같은 5 거래일 간격 + 마지막 날. 자료 전은 None, 마지막 한국 날엔 하루 늦게 붙은 전날 값(날짜는 자료 날짜)
    D = weekdays("20191223", 12)                                               # 2019-12-23 ~ 2020-01-07
    data = {"kospi": {d: 100.0 + i for i, d in enumerate(D)}, "vix": {d: 20.0 for d in D}, "vix3m": {d: 21.0 for d in D},
            "vkospi": {d: 30.0 + i for i, d in enumerate(D) if 3 <= i <= 10}}  # D[3] 부터 · 마지막 날 VKOSPI 는 아직 없다
    C = G.chart_series(G.build_frame(data), step=5)
    assert C["d"] == [D[0], D[5], D[10], D[11]]
    assert len(C["vkospi"]) == len(C["vkospi_d"]) == len(C["d"]) == len(C["vix"]) == len(C["kospi"])
    assert C["vkospi"][0] is None and C["vkospi_d"][0] is None                 # 자료 전 — 없음
    assert C["vkospi"][1] == 35.0 and C["vkospi_d"][1] == D[5]                 # 그날 값
    assert C["vkospi"][-1] == 40.0 and C["vkospi_d"][-1] == D[10]              # 마지막 날 = 전날 값, 날짜는 전날


def test_fear_hist_peak_uses_every_new_york_close():
    # 한국 휴일 전날 뉴욕 종가(2010-05-20 45.79)는 한국 날에 안 붙는다 — 'VIX 최고'는 기간의 뉴욕 종가 전부에서, 날짜도 뉴욕 날(검토)
    F = {"d": ["20100519", "20100524", "20100525"], "kospi": [100.0, 95.0, 97.0], "vix": [35.0, 40.1, 32.0],
         "vix_d": ["20100518", "20100521", "20100524"]}
    us = (["20100518", "20100519", "20100520", "20100521", "20100524"], [35.0, 38.0, 45.79, 40.1, 32.0])
    e = G.fear_hist(F, us=us)["episodes"][0]
    assert (e["peak"], e["peak_d"], e["ext"]) == (45.79, "20100520", 1)
    assert G.fear_hist(F)["episodes"][0]["peak"] == 40.1                     # 뉴욕 자료 없이는 한국 날에 붙은 값만


def test_krx_pbr_empty_response_keeps_cache_stale(tmp_path, monkeypatch, capsys):
    """검토 12-19 — KRX 가 줄 0 으로 답하면(꼴이 바뀜 · 막힘) 캐시 시각을 새로 찍지 않는다(다음 실행이 다시 받는다)."""
    import sys, json, types
    monkeypatch.setattr(G, "CACHE", str(tmp_path))
    monkeypatch.setattr(G.time, "sleep", lambda s: None)
    old = {"2025%04d" % i: 1.0 for i in range(101, 301)}
    (tmp_path / "krx_pbr_kospi.json").write_text(json.dumps({"ts": 1.0, "v": old}), encoding="utf-8")
    class R:
        text = "otp"
        def __init__(self, out): self._o = out
        def json(self): return {"output": self._o}
    fake = types.SimpleNamespace(get=lambda *a, **k: R([]), post=lambda *a, **k: R([]))
    monkeypatch.setitem(sys.modules, "requests", fake)
    v, ts = G.fetch_krx_pbr("kospi", net=True, ttl=0)
    assert ts == 1.0 and json.loads((tmp_path / "krx_pbr_kospi.json").read_text(encoding="utf-8"))["ts"] == 1.0
    assert "빈 응답" in capsys.readouterr().out
    fake.post = lambda *a, **k: R([{"trd_dd": "2026/12/18", "wt_stkprc_netasst_rto": "1.05"}])
    v, ts = G.fetch_krx_pbr("kospi", net=True, ttl=0)
    assert ts > 1.0 and v["20261218"] == 1.05
