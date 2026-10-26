# -*- coding: utf-8 -*-
"""서버 공포 국면 배선 — 파일 서빙 · 묵은 결과면 띄우기 · 자동 갱신 판정 · 자식 프로세스 인자. 도구의 순수 부분(관문 · 날 평균)도. 서버를 띄우지 않고 모듈만 읽는다."""
import os, sys, json, time, importlib.util as ilu
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
_sp = ilu.spec_from_file_location("서버_공포_시험", os.path.join(BASE, "서버.py"))
SRV = ilu.module_from_spec(_sp); _sp.loader.exec_module(SRV)
_tp = ilu.spec_from_file_location("공포_백테스트_시험", os.path.join(BASE, "도구", "공포_백테스트.py"))
TOOL = ilu.module_from_spec(_tp); _tp.loader.exec_module(TOOL)


def _dir(mp, tmp_path):
    mp.setattr(SRV, "FEAR_DIR", str(tmp_path))
    mp.setattr(SRV, "_INDF", {})
    mp.setattr(SRV, "FEAR", {"running": None, "mode": None, "at": None, "rc": None, "py": None, "secs": None, "error": None})
    mp.setattr(SRV, "FEAR_VIEW", {"at": 0.0})
    mp.setattr(SRV, "FEAR_VIEW_EVERY", 0)


def test_view_kicks_when_missing_and_reads_files(monkeypatch, tmp_path):
    _dir(monkeypatch, tmp_path)
    kicks = []
    monkeypatch.setattr(SRV, "fear_kick", lambda mode="latest": kicks.append(mode) or True)
    v = SRV.fear_view()
    assert v["result"] is None and v["bt"] is None and kicks == ["full"]            # 아무것도 없으면 검증까지
    (tmp_path / "result.json").write_text(json.dumps({"v": 2, "now": {"vix": 19.4}}), encoding="utf-8")
    (tmp_path / "bt.json").write_text(json.dumps({"v": 2}), encoding="utf-8")
    v = SRV.fear_view()
    assert v["result"]["now"]["vix"] == 19.4 and v["bt"] == {"v": 2} and v["files"]["result"] and kicks == ["full"]
    old = time.time() - SRV.FEAR_STALE - 10
    os.utime(tmp_path / "result.json", (old, old))
    SRV.fear_view()
    assert kicks == ["full", "latest"]                                             # 결과만 묵었으면 최신만


def test_view_kick_is_throttled(monkeypatch, tmp_path):
    _dir(monkeypatch, tmp_path)
    monkeypatch.setattr(SRV, "FEAR_VIEW_EVERY", 1800)
    kicks = []
    monkeypatch.setattr(SRV, "fear_kick", lambda mode="latest": kicks.append(mode) or True)
    SRV.fear_view()
    SRV.fear_view()                                                                # 실패해 결과가 없어도 30분 안엔 다시 안 띄운다
    assert kicks == ["full"]


def test_auto_full_when_bt_missing_or_old(monkeypatch, tmp_path):
    _dir(monkeypatch, tmp_path)
    calls = []
    monkeypatch.setattr(SRV, "_fear_run", lambda mode="latest": calls.append(mode) or True)
    SRV._fear_auto()
    (tmp_path / "bt.json").write_text("{}", encoding="utf-8")
    SRV._fear_auto()
    old = time.time() - SRV.FEAR_BT_MAX_AGE - 10
    os.utime(tmp_path / "bt.json", (old, old))
    SRV._fear_auto()
    assert calls == ["full", "latest", "full"]


def test_run_passes_full_flag(monkeypatch, tmp_path):
    _dir(monkeypatch, tmp_path)
    monkeypatch.setattr(SRV, "BT_PY", "py -3.13")
    seen = []

    class P:
        def __init__(self, rc):
            self.returncode = rc
    monkeypatch.setattr(SRV.subprocess, "run", lambda cmd, **kw: seen.append(cmd) or P(0))
    assert SRV._fear_run("full") is True and seen[-1][-1] == "--full" and seen[-1][-2].endswith("공포_백테스트.py")
    assert SRV._fear_run("latest") is True and seen[-1][-1].endswith("공포_백테스트.py")
    SRV.FEAR["running"] = "full"
    assert SRV.fear_kick("latest") is False


def _row(code, pbr, dd, ttm, elig=True):
    return {"code": code, "pbr": pbr, "dd": dd, "ttm": ttm, "elig": elig}


def test_judge_day_gates():
    rows = [_row("A", 0.3, -40, 10), _row("B", 0.5, -35, -5), _row("C", 1.0, -10, 10), _row("D", 2.0, -50, 10),
            _row("E", 3.0, -60, 10), _row("F", 0.1, -70, 10, elig=False)]
    cut = TOOL.judge_day(rows, {"dd": -30.0, "pbr_pct": 30.0, "tv": 1e9})
    assert cut == TOOL.G._q([0.3, 0.5, 1.0, 2.0, 3.0], 0.30)                  # 적격 종목끼리만 하위 30%
    by = {r["code"]: r for r in rows}
    assert by["A"]["cand"] and not by["B"]["cand"] and not by["C"]["cand"] and not by["D"]["cand"]
    assert by["B"]["g_dd"] and by["B"]["g_pbr"] and not by["B"]["g_profit"]
    assert not by["F"]["cand"] and by["F"]["g_pbr"]                            # 적격이 아니면 관문을 넘어도 후보 아님


def test_pooled_skips_thin_days():
    days = [{"g": {"all": {"60": 1.0, "n60": 100}, "cand": {"60": 4.0, "n60": 5}}},
            {"g": {"all": {"60": 2.0, "n60": 100}, "cand": {"60": 1.0, "n60": 2}}},     # 후보 2곳 — 뺀다
            {"g": {"all": {"60": 0.0, "n60": 100}, "cand": {"60": 2.0, "n60": 3}}}]
    p = TOOL.pooled(days, 60, "cand", nboot=100)
    assert p["n"] == 2 and p["mean"] == 2.5 and p["hit"] == 1.0
    assert TOOL.pooled([], 60, "cand")["n"] == 0
