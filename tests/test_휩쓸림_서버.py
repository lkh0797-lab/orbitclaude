# -*- coding: utf-8 -*-
"""서버 휩쓸림 배선 — 파일 서빙 · 묵은 결과면 띄우기 · 자동 갱신 판정 · 자식 프로세스 인자. 도구의 순수 부분(한 날의 판)도 합성 자료로. 서버를 띄우지 않고 모듈만 읽는다."""
import os, sys, json, time, importlib.util as ilu
import numpy as np
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
_sp = ilu.spec_from_file_location("서버_휩쓸림_시험", os.path.join(BASE, "서버.py"))
SRV = ilu.module_from_spec(_sp); _sp.loader.exec_module(SRV)
_tp = ilu.spec_from_file_location("휩쓸림_백테스트_시험", os.path.join(BASE, "도구", "휩쓸림_백테스트.py"))
TOOL = ilu.module_from_spec(_tp); _tp.loader.exec_module(TOOL)


def _dir(mp, tmp_path):
    mp.setattr(SRV, "SWEPT_DIR", str(tmp_path))
    mp.setattr(SRV, "_INDF", {})
    mp.setattr(SRV, "SWEPT", {"running": None, "mode": None, "at": None, "rc": None, "py": None, "secs": None, "error": None})
    mp.setattr(SRV, "SWEPT_VIEW", {"at": 0.0})
    mp.setattr(SRV, "SWEPT_VIEW_EVERY", 0)


def test_view_kicks_when_missing_and_reads_files(monkeypatch, tmp_path):
    _dir(monkeypatch, tmp_path)
    kicks = []
    monkeypatch.setattr(SRV, "swept_kick", lambda mode="latest": kicks.append(mode) or True)
    v = SRV.swept_view()
    assert v["result"] is None and v["bt"] is None and kicks == ["full"]
    (tmp_path / "result.json").write_text(json.dumps({"v": 1, "counts": {"n_cand": 3}}), encoding="utf-8")
    (tmp_path / "bt.json").write_text(json.dumps({"v": 1}), encoding="utf-8")
    v = SRV.swept_view()
    assert v["result"]["counts"]["n_cand"] == 3 and v["bt"] == {"v": 1} and v["files"]["result"] and kicks == ["full"]
    old = time.time() - SRV.SWEPT_STALE - 10
    os.utime(tmp_path / "result.json", (old, old))
    SRV.swept_view()
    assert kicks == ["full", "latest"]


def test_view_kick_is_throttled(monkeypatch, tmp_path):
    _dir(monkeypatch, tmp_path)
    monkeypatch.setattr(SRV, "SWEPT_VIEW_EVERY", 1800)
    kicks = []
    monkeypatch.setattr(SRV, "swept_kick", lambda mode="latest": kicks.append(mode) or True)
    SRV.swept_view()
    SRV.swept_view()
    assert kicks == ["full"]


def test_auto_full_when_bt_missing_or_old(monkeypatch, tmp_path):
    _dir(monkeypatch, tmp_path)
    calls = []
    monkeypatch.setattr(SRV, "_swept_run", lambda mode="latest": calls.append(mode) or True)
    SRV._swept_auto()
    (tmp_path / "bt.json").write_text("{}", encoding="utf-8")
    SRV._swept_auto()
    old = time.time() - SRV.SWEPT_BT_MAX_AGE - 10
    os.utime(tmp_path / "bt.json", (old, old))
    SRV._swept_auto()
    assert calls == ["full", "latest", "full"]


def test_run_passes_full_flag(monkeypatch, tmp_path):
    _dir(monkeypatch, tmp_path)
    monkeypatch.setattr(SRV, "BT_PY", "py -3.13")
    seen = []

    class P:
        def __init__(self, rc):
            self.returncode = rc
    monkeypatch.setattr(SRV.subprocess, "run", lambda cmd, **kw: seen.append(cmd) or P(0))
    assert SRV._swept_run("full") is True and seen[-1][-1] == "--full" and seen[-1][-2].endswith("휩쓸림_백테스트.py")
    assert SRV._swept_run("latest") is True and seen[-1][-1].endswith("휩쓸림_백테스트.py")
    SRV.SWEPT["running"] = "full"
    assert SRV.swept_kick("latest") is False


# ---------------------------------------------------------------- 도구의 순수 부분 — 합성 달력 · 가격으로 한 날의 판
class _Ctx(TOOL.Ctx):
    """합성 맥락 — 파일을 읽지 않는다. 달력 1200 일, KOSPI 는 마지막 120 일에 −20%, 종목 셋."""
    def __init__(self, series, kospi, pts=None, ksic=None, names=None):
        import datetime as dt
        D = []
        d0 = dt.date(2010, 1, 4)
        while len(D) < len(kospi):
            if d0.weekday() < 5:
                D.append(d0.strftime("%Y%m%d"))
            d0 += dt.timedelta(days=1)
        self.D, self.K = D, np.array(kospi, dtype=float)
        self.pos = {d: i for i, d in enumerate(D)}
        self.Dn = np.array([TOOL._days(TOOL.PX_START, d) for d in D])
        self.names = names or {}
        self.px = {}
        for c, cl in series.items():
            kp = np.arange(len(cl))
            cl = np.array(cl, dtype=float)
            self.px[c] = {"kp": kp, "cl": cl, "rr": np.diff(np.log(cl)), "mm": np.diff(np.log(self.K[kp]))}
        self.pts = pts or {}
        self.basis = {}
        self.ksic = ksic or {}
        self.fin = {c: TOOL.SW.is_fin(self.ksic.get(c)) for c in self.px}
        self.hold = {c: TOOL.SW.is_hold(self.ksic.get(c), (self.names.get(c) or (c,))[0]) for c in self.px}
        self.sec = {c: TOOL.SW.ksic2(self.ksic.get(c)) for c in self.px}


def _series(n, beta, kospi, own_tail=0.0, seed=1):
    """KOSPI 로그 수익률 × beta + 소음, 마지막 120 일엔 own_tail(로그) 을 고르게 더한다."""
    import random
    rng = random.Random(seed)
    lk = np.diff(np.log(np.array(kospi)))
    out = [1000.0]
    for i, x in enumerate(lk):
        extra = own_tail / 120 if i >= len(lk) - 120 else 0.0
        out.append(out[-1] * float(np.exp(beta * x + rng.gauss(0, 0.004) + extra)))
    return out


def test_panel_day_decomposes_and_classifies(monkeypatch):
    monkeypatch.setattr(TOOL.SW, "EW_MIN_N", 2)                     # 종목 넷뿐 — 같은 무게 지수가 움직이게 하한을 낮춘다
    N = 1200
    import random
    rng = random.Random(7)
    k = [1000.0]
    for i in range(1, N):
        drift = -0.35 / 120 if i >= N - 120 else 0.0          # 마지막 120 일에 KOSPI −30%쯤(베타 1 종목이 −20% 를 확실히 넘게)
        k.append(k[-1] * float(np.exp(rng.gauss(0, 0.008) + drift)))
    series = {"A": _series(N, 1.0, k, own_tail=0.0, seed=1),        # 시장만큼 — 휩쓸림
              "B": _series(N, 1.0, k, own_tail=-0.9, seed=2),       # 자기 몫이 크다 — 회사 탓
              "C": _series(N, 1.0, k, own_tail=+0.3, seed=3),       # 올랐다 — 갈래 없음
              "F": _series(N, 1.0, k, own_tail=0.0, seed=4)}        # 금융 — 적격 아님
    C = _Ctx(series, k, ksic={"A": "2611", "B": "2612", "C": "2613", "F": "6412"})
    out, el, s = TOOL.panel_day(C, list(series), N - 1, forward=False)
    by = {r["code"]: r for r in out}
    assert "A" in by and by["A"]["cls"] == "swept" and by["A"]["elig"]
    assert abs(by["A"]["mkt"] + by["A"]["sec"] + by["A"]["own"] - by["A"]["r"]) < 1e-9          # 항등식
    assert by["B"]["cls"] in ("own", "mixed") and by["B"]["share"] > by["A"]["share"]
    assert "C" not in by                                                                           # 오른 회사는 갈래 없음
    assert by["F"]["fin"] and not by["F"]["elig"] and s["n_drop"] == sum(1 for r in out if r["elig"] and r["cls"])
    assert all(r["biz"] is None for r in out)                                                     # 분기 값이 없으면 사업 모름
    assert 0.25 <= by["A"]["b"] <= 2.5 and by["A"]["nb"] >= TOOL.SW.BETA_MIN_N
    # 동료가 5곳 미만이라 업종 몫은 0
    assert by["A"]["sec"] == 0.0 and not by["A"]["has_sec"]
    # 보통 종목 잣대(같은 무게 지수) — 같은 항등식, 갈래도 매겨진다(표시 · 민감도용)
    assert C.E is not None and len(C.E) == N and C.E[0] == 1.0
    for c in ("A", "B"):
        x = by[c]
        assert x["b_ew"] is not None and abs(x["mkt_ew"] + x["sec_ew"] + x["own_ew"] - x["r"]) < 1e-9 and x["cls_ew"] in ("swept", "mixed", "own")
    assert by["B"]["share_ew"] > by["A"]["share_ew"]
    # 흐름 — 고점 대비 ≤ 0 · 반등 ≥ 0, 저점 · 고점이 몇 자리 전인지
    f = TOOL.flow_of(C, "A", N - 1, by["A"]["px"])
    assert f["dd_hi"] <= 0 and f["reb"] >= 0 and 0 <= f["lo_ago"] <= TOOL.SW.W and 0 <= f["hi_ago"] <= 252
    assert TOOL.flow_of(C, "없음", N - 1, 1.0)["dd_hi"] is None
    # 떨어진 모양 — 갈래가 있는 행엔 날별 비교 값이 붙고, 동료 대비 누적은 로그 차의 합이라 유한하다
    for r in out:
        if r["cls"] is not None:
            assert r["jd_n"] is not None and r["jd_n"] >= 0 and r["rel_log"] is not None
    # 창 앞 자료가 모자라면 비어 있다
    out2, _, s2 = TOOL.panel_day(C, list(series), 300, forward=False)
    assert out2 == [] and s2.get("skip")
    # 산다 = 다음 달력 자리의 바(연휴는 달력에 없다) · 바가 멀리(거래정지) 있으면 None
    assert C.buy_pos("A", 500) == 501
    C.px["A"]["kp"] = np.concatenate([C.px["A"]["kp"][:501], C.px["A"]["kp"][501:] + 10])
    assert C.buy_pos("A", 500) is None


def test_month_ends_and_headline_counts():
    D = ["20130128", "20130129", "20130130", "20130131", "20130201", "20130228", "20130301"]
    assert TOOL.month_ends(D, "20130101", "20130228") == [3, 5]
    assert TOOL.month_ends(D, "20130201", "20130201") == []


def test_evidence_export_calendar_months_and_fresh_backlog(tmp_path, monkeypatch):
    """검토 12-19 — 수출: 빈 달은 두 해 모두 0(있는 달만 고르면 다른 달을 견준다) · 수주: 시작 보고서가 묵거나 값 없는 보고서 뒤면 안 쓴다."""
    monkeypatch.setattr(TOOL, "CACHE", str(tmp_path))
    (tmp_path / "수주").mkdir()
    sr = {"202507": 80.0, "202508": 80.0, "202509": 10.0, "202510": 90.0, "202511": 10.0, "202609": 30.0, "202611": 22.0}
    items = {"A": {"status": "ok", "series": sr}}
    ev = TOOL.evidence("A", "20260624", "20261217", items)
    assert ev["exp"]["m0"] == "202607" and ev["exp"]["m1"] == "202611"
    assert abs(ev["exp"]["win"] - (52.0 / 270.0 - 1)) < 1e-9                 # 7~11월 두 해 모두 — 예전 식은 +160%
    def bl(d):
        (tmp_path / "수주" / "A.json").write_text(json.dumps(d), encoding="utf-8")
        return TOOL.evidence("A", "20260624", "20261217", {}).get("bl")
    assert bl({"20220816000001": {"value": 100}, "20221114000001": {"none": True}, "20261112000001": {"value": 210}}) is None   # 시작이 값 없는 보고서
    assert bl({"20250814000001": {"value": 100}, "20261112000001": {"value": 210}}) is None                                   # 시작이 200일 넘게 묵음
    b = bl({"20260515000001": {"value": 100}, "20260814000001": {"value": 150}, "20261112000001": {"value": 210}})
    assert b["d0"] == "20260515" and b["d1"] == "20261112" and abs(b["chg"] - 1.1) < 1e-9
    assert bl({"20260515000001": {"value": 100}, "20261112000001": {"none": True}}) is None                                   # 끝이 값 없는 보고서
