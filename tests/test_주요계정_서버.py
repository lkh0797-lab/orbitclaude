# -*- coding: utf-8 -*-
"""서버의 DART 주요계정 대조 배선 — /api/druck/aux 의 acc · 밤 미리 계산 끝 받기(_acc_nightly). 서버를 띄우지 않고 DART 도 부르지 않는다."""
import os, sys, json, datetime as dt, importlib.util as ilu
import pytest
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
_sp = ilu.spec_from_file_location("서버_주요계정_시험", os.path.join(BASE, "서버.py"))
SRV = ilu.module_from_spec(_sp); _sp.loader.exec_module(SRV)
ACC = SRV.ACC
N = 2025 * 4
PTS = [{"year": 2025, "q": 1, "label": "2025Q1", "n": N, "fs": "CFS", "품질": [], "매출액": 100e9, "영업이익": 30e9, "당기순이익": 10e9}]


def _store(d, firms):
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "2025_11013.json"), "w", encoding="utf-8") as fh:
        json.dump({"v": 1, "year": 2025, "reprt": "11013", "at": "2026-12-10T02:40:00", "firms": firms, "none": {}}, fh, ensure_ascii=False)


@pytest.fixture
def aux(monkeypatch, tmp_path):
    monkeypatch.setattr(SRV, "CACHE_DIR", str(tmp_path))
    monkeypatch.setattr(SRV, "druck", lambda code, force=False, offline=False, wait=True: {"points": PTS})
    monkeypatch.setattr(SRV, "NAR", None)
    monkeypatch.setattr(SRV, "_corp_cls_map", lambda: {})
    monkeypatch.setattr(SRV, "_idx_prices", lambda mk: {})
    monkeypatch.setattr(SRV, "_px_file", lambda code: {})
    monkeypatch.setattr(SRV, "_peer_kick", lambda: None)
    monkeypatch.setattr(SRV, "peer_view", lambda code: {"sector": None, "med": {}})
    monkeypatch.setattr(SRV, "_gap_bt", lambda: None)
    monkeypatch.setattr(SRV, "PEER", {"building": False, "sig": None, "checked": 0.0, "data": None})
    monkeypatch.setattr(ACC, "_FIRM", {})
    return os.path.join(str(tmp_path), "fin_key")


def test_druck_aux_carries_acc_check_from_report_files(aux):
    _store(aux, {"000001": {"rc": "20250515000001", "CFS": {"rev": [100e9, 100e9], "op": [20e9, 20e9], "ni": [10e9, 10e9], "cur": "KRW"}}})
    acc = SRV.druck_aux("000001")["acc"]
    assert acc["nq"] == 1 and acc["ncmp"] == 3 and list(acc["chk"][str(N)]) == ["op"] and acc["chk"][str(N)]["op"]["pct"] == 50.0
    assert acc["from"] == acc["to"] == N and acc["nall"] == 1 and acc["why"] == "" and acc["at"] == "2026-12-10T02:40:00"


def test_druck_aux_acc_says_why_before_first_fetch_and_is_none_while_building(aux, monkeypatch):
    assert "아직 받지 않음" in SRV.druck_aux("000001")["acc"]["why"]
    monkeypatch.setattr(SRV, "druck", lambda code, force=False, offline=False, wait=True: {"building": True})
    assert SRV.druck_aux("000001")["acc"] is None                    # 가속도 점이 아직 없다 — 틀린 사유를 내지 않는다


def test_acc_view_failure_becomes_reason_without_secret(aux, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("bad url ?crtfc_key=SECRETKEY1&x")
    monkeypatch.setattr(ACC, "view", boom)
    v = SRV.acc_view("000001", PTS)
    assert v["nq"] == 0 and "대조 실패" in v["why"] and "SECRETKEY1" not in v["why"]


def test_acc_nightly_passes_index_targets_key_and_cache_dir(monkeypatch, tmp_path):
    got = {}
    monkeypatch.setattr(SRV, "READONLY", False)
    monkeypatch.setattr(SRV, "CACHE_DIR", str(tmp_path))
    monkeypatch.setattr(SRV, "INDEX", {"companies": [{"code": "005930"}, {"code": "999999"}, {"code": ""}]})
    monkeypatch.setattr(SRV, "corp_code_of", lambda code: {"005930": "00126380"}.get(code))
    monkeypatch.setattr(SRV.FIN, "API_KEY", "K")

    def fake(want, key, now=None, d=None, budget=None, **kw):
        got.update(want=want, key=key, now=now, d=d, budget=budget)
        return {"calls": 3, "stop": None}
    monkeypatch.setattr(ACC, "refresh", fake)
    t = dt.datetime(2026, 12, 11, 4, 0)
    assert SRV._acc_nightly(lambda: t) == {"calls": 3, "stop": None}
    assert got == {"want": {"005930": "00126380"}, "key": "K", "now": t, "d": os.path.join(str(tmp_path), "fin_key"), "budget": SRV.ACC_BUDGET}


def test_acc_nightly_readonly_makes_no_call_and_errors_are_masked(monkeypatch):
    calls = []
    monkeypatch.setattr(ACC, "refresh", lambda *a, **k: calls.append(1))
    monkeypatch.setattr(SRV, "READONLY", True)
    assert SRV._acc_nightly() == {"stop": "readonly"} and calls == []
    monkeypatch.setattr(SRV, "READONLY", False)

    def boom(*a, **k):
        raise ConnectionError("x?crtfc_key=SECRETKEY2")
    monkeypatch.setattr(ACC, "refresh", boom)
    monkeypatch.setattr(SRV, "INDEX", {"companies": []})
    res = SRV._acc_nightly()
    assert "SECRETKEY2" not in res["error"] and "ConnectionError" in res["error"]


@pytest.fixture
def pre(monkeypatch, tmp_path):
    monkeypatch.setattr(SRV, "INDEX", {"companies": []})
    monkeypatch.setattr(SRV, "CACHE_DIR", str(tmp_path))
    monkeypatch.setattr(SRV, "DRUCK_PRE", {"at": None, "done": 0, "total": 0, "net": 0, "running": False})
    calls = []
    monkeypatch.setattr(SRV, "_acc_nightly", lambda now: calls.append(now) or {"calls": 7, "stop": None})
    monkeypatch.setattr(SRV, "_druck_run_bt", lambda: {"rc": 0})
    return calls


def test_prebuild_fetches_key_accounts_after_the_loop_unless_turned_off(pre):
    clock = lambda: dt.datetime(2026, 12, 11, 2, 0)                        # noqa: E731
    assert SRV._druck_prebuild(now=clock, run_bt=False) is True
    assert pre == [] and SRV.DRUCK_PRE["acc"] is None                       # 시험 · 손 실행(run_bt=False) — DART 를 부르지 않는다
    assert SRV._druck_prebuild(now=clock, run_bt=False, run_acc=True) is True
    assert pre == [clock] and SRV.DRUCK_PRE["acc"] == {"calls": 7, "stop": None}
    assert SRV._druck_prebuild(now=clock) is True                            # 밤 기본 — 받고 백테스트
    assert len(pre) == 2 and SRV.DRUCK_PRE["bt"] == {"rc": 0} and SRV.DRUCK_PRE["running"] is False
