# -*- coding: utf-8 -*-
"""서버 신호판 배선 — 파일 서빙(beads_view) · 시너지 재료 되돌림(forward) · 엇갈림 재료 · 스캔 일지 거르기 · 라우트 · 조회 전용. 서버를 띄우지 않고 모듈만 읽는다."""
import os
import sys
import json
import time
import importlib.util as ilu

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
_sp = ilu.spec_from_file_location("서버_신호판_시험", os.path.join(BASE, "서버.py"))
SRV = ilu.module_from_spec(_sp)
_sp.loader.exec_module(SRV)


def _dir(monkeypatch, tmp_path):
    monkeypatch.setattr(SRV, "BEADS_DIR", str(tmp_path))
    monkeypatch.setattr(SRV, "_INDF", {})
    monkeypatch.setattr(SRV, "BEADS", {"running": False, "at": 0, "secs": None, "error": None})


def test_view_without_files_kicks_once_and_has_definitions(monkeypatch, tmp_path):
    _dir(monkeypatch, tmp_path)
    kicks = []
    monkeypatch.setattr(SRV, "beads_kick", lambda: kicks.append(1) or True)
    v = SRV.beads_view()
    assert v["result"] is None and v["bt"] is None and kicks == [1]
    assert [b["key"] for b in v["beads_def"]] == ["exp", "su", "earn", "text", "gap", "val", "dip", "chain", "chart", "rep"]
    assert v["base_keys"] == ["su", "gap", "dip", "chain"] and v["th"]["val_pct"] == 30 and len(v["gates_def"]) == 3     # VERSION 2 — 값은 참고
    assert v["version"] == 2 and v["bt2"] is None and set(v["tier_txt"]) == {"A", "B", "C", "D"} and v["drop_word"]["yes"] == "시장 · 업종 탓"


def test_view_reads_result_and_does_not_kick_when_fresh(monkeypatch, tmp_path):
    _dir(monkeypatch, tmp_path)
    kicks = []
    monkeypatch.setattr(SRV, "beads_kick", lambda: kicks.append(1) or True)
    (tmp_path / "_result.json").write_text(json.dumps({"at": time.time(), "rows": [{"code": "000001", "k": 2}], "n": 1}), encoding="utf-8")
    (tmp_path / "bt.json").write_text(json.dumps({"primary": {"label": "근거 약함"}}), encoding="utf-8")
    v = SRV.beads_view()
    assert v["result"]["rows"][0]["k"] == 2 and v["bt"]["primary"]["label"] == "근거 약함" and kicks == []
    SRV.beads_view(True)
    assert kicks == [1]                                   # force 는 다시 계산한다
    (tmp_path / "_result.json").write_text(json.dumps({"at": time.time() - 7 * 3600, "rows": []}), encoding="utf-8")
    os.utime(tmp_path / "_result.json", (time.time() + 5, time.time() + 5))
    SRV.beads_view()
    assert kicks == [1, 1]                                # 6시간 넘게 묵으면 다시


def test_readonly_never_kicks(monkeypatch, tmp_path):
    _dir(monkeypatch, tmp_path)
    monkeypatch.setattr(SRV, "READONLY", True)
    assert SRV.beads_kick() is False
    kicks = []
    monkeypatch.setattr(SRV, "beads_kick", lambda: kicks.append(1) or True)
    assert SRV.beads_view()["readonly"] is True and kicks == []


def test_syn_rows_fall_back_to_forward_snapshot(monkeypatch, tmp_path):
    monkeypatch.setattr(SRV, "SYNERGY", {"running": False, "rows": [], "at": 0})
    monkeypatch.setattr(SRV, "CACHE_DIR", str(tmp_path))
    fw = tmp_path / "시너지" / "forward"
    fw.mkdir(parents=True)
    (fw / "20261019.json").write_text(json.dumps({"at": 1.0, "rows": [{"code": "000001", "reliable": True, "stage": "점화", "p_su": 71.2, "cover_chg": 0.4, "btb": 1.8, "score": 60}]}), encoding="utf-8")
    (fw / "20261018.json").write_text(json.dumps({"at": 0.5, "rows": [{"code": "000001", "reliable": True, "stage": "둔화"}]}), encoding="utf-8")
    rows, src, at = SRV._beads_syn_rows()
    assert src == "forward 20261019" and rows["000001"]["p_su"] == 71.2 and rows["000001"]["stage"] == "점화" and at == 1.0
    monkeypatch.setattr(SRV, "SYNERGY", {"running": False, "rows": [{"code": "000002", "reliable": True, "stage": "잠복", "parts": {"수주": 80.0}, "btb": 2.0}], "at": 9.0})
    rows, src, at = SRV._beads_syn_rows()
    assert src == "메모리" and rows["000002"]["p_su"] == 80.0 and at == 9.0


def test_syn_forward_rows_carry_p_su(monkeypatch, tmp_path):
    monkeypatch.setattr(SRV, "CACHE_DIR", str(tmp_path))
    p = SRV._syn_forward([{"code": "000001", "name": "가", "reliable": True, "stage": "점화", "parts": {"수주": 66.7, "값": 50, "여지": 40}, "cover_chg": 0.3, "flags": []}], day="20261020")
    j = json.load(open(p, encoding="utf-8"))
    assert j["rows"][0]["p_su"] == 66.7 and j["rows"][0]["cover_chg"] == 0.3 and j["rows"][0]["n_flags"] == 0


def test_gap_material_from_druck_points(monkeypatch):
    """VERSION 2(G-5) — 주가 다리 = 판단일(단면 기준일) 종가의 1년 변화. 분기 말(옛 정의) 종가는 쓰지 않는다."""
    pts = [{"n": 8100 + i, "label": "%dQ%d" % ((8100 + i) // 4, (8100 + i) % 4 + 1), "영업이익_TTM": 100 + i * 5, "매출_TTM": 1000, "기준일": "20260814"} for i in range(6)]
    monkeypatch.setattr(SRV, "_druck_read", lambda code: {"points": pts})
    lab = pts[-1]["label"]
    y, q = int(lab[:4]), int(lab[5:])
    qe = "%04d%02d%02d" % (y, 3 * q, (31, 30, 30, 31)[q - 1])
    D = "20261215"
    yago = (SRV.dt.datetime.strptime(D, "%Y%m%d") - SRV.dt.timedelta(days=365)).strftime("%Y%m%d")
    px = {yago: 100.0, qe: 150.0, D: 80.0}                              # 분기 말엔 +50%, 판단일엔 −20%
    g = SRV._beads_gap("000001", px, None, D)
    assert g["label"] == lab and abs(g["dm"] - 2.0) < 1e-9 and abs(g["dp"] + 20.0) < 1e-9 and g["d"] == "20260814" and g["pd"] == D
    assert SRV.KM.gap_of(g["dm"], g["dp"]) == "blue"
    assert SRV._beads_gap("000001", px)["pd"] == D                       # 판단일을 안 주면 가격 파일 마지막 날
    assert abs(SRV._beads_gap("000001", px, None, D, r12=-31.5)["dp"] + 31.5) < 1e-9     # 단면의 1년 수익률이 있으면 그대로
    assert SRV._beads_gap("000001", {})["dp"] is None                   # 주가 없으면 dp 없음 → 자료 없는 신호


def test_chart_journal_latest_day_only_and_stage_filter(monkeypatch, tmp_path):
    p = tmp_path / "journal.csv"
    today = SRV.dt.date.today().strftime("%Y%m%d")
    p.write_text("﻿asof,code,name,market,pattern,stage,pivot,stop,composite,rs,close,value,leader,rule\n"
                 "20260101,000001,가,KOSPI,cup_with_handle,base,,,,,,,,rule1\n"
                 "%s,000001,가,KOSPI,ma60_supply,,,,,,,,,ma60s_v1\n%s,000002,나,KOSDAQ,trendline_break,failed,,,,,,,,tlbrk_v1\n%s,000003,다,KOSDAQ,old,,,,,,,,,\n" % (today, today, today), encoding="utf-8")
    monkeypatch.setattr(SRV, "_score_journal_path", lambda: str(p))
    by, last, fresh = SRV._beads_chart()
    assert last == today and fresh and list(by) == ["000001"] and by["000001"][0]["pattern"] == "ma60_supply"


def test_route_and_nightly_hook_present():
    src = open(os.path.join(BASE, "서버.py"), encoding="utf-8").read()
    assert 'if path == "/api/beads":' in src and "_beads_after_value()" in src.split("def _val_auto_loop")[1].split("def ")[0]
    assert "beads_kick()" in src.split("def _beads_after_value")[1].split("def ")[0]


# ---------------------------------------------------------------- 재료 고침(2026-12-16)
def test_after_value_waits_for_value_then_synergy_then_beads(monkeypatch):
    """06:30 사슬 — 저평가가 끝나길 기다린 뒤 시너지(수주 재료) → 신호판. 전엔 저평가를 띄우자마자 신호판을 띄워 앞 판 저평가를 읽었다."""
    calls, n = [], {"v": 0}
    monkeypatch.setattr(SRV, "READONLY", False)
    monkeypatch.setattr(SRV, "VAL", dict(SRV.VAL, running=True))
    monkeypatch.setattr(SRV, "SYNERGY", dict(SRV.SYNERGY, running=False))

    def fake_sleep(s):
        n["v"] += 1
        if n["v"] >= 2:
            SRV.VAL["running"] = False
    monkeypatch.setattr(SRV.time, "sleep", fake_sleep)
    monkeypatch.setattr(SRV, "synergy_view", lambda force=False: calls.append(("syn", force, SRV.VAL["running"])))
    monkeypatch.setattr(SRV, "beads_kick", lambda: calls.append(("beads",)) or True)
    SRV._beads_after_value()
    assert calls == [("syn", True, False), ("beads",)] and n["v"] == 2
    monkeypatch.setattr(SRV, "READONLY", True)
    calls.clear()
    SRV._beads_after_value()
    assert calls == []                                       # 조회 전용은 아무것도 안 한다


def test_view_recounts_when_sources_newer_but_not_back_to_back(monkeypatch, tmp_path):
    _dir(monkeypatch, tmp_path)
    kicks = []
    monkeypatch.setattr(SRV, "beads_kick", lambda: kicks.append(1) or True)
    now = time.time()
    (tmp_path / "_result.json").write_text(json.dumps({"at": now - 3600, "rows": []}), encoding="utf-8")
    monkeypatch.setattr(SRV, "_beads_src_newer", lambda res: ["저평가"])
    v = SRV.beads_view()
    assert kicks == [1] and v["src_newer"] == ["저평가"]          # 결과 1시간 전 · 저평가가 그 뒤 — 다시
    monkeypatch.setattr(SRV, "BEADS", {"running": False, "at": 0, "secs": None, "error": None, "tried": now - 60})
    SRV.beads_view()
    assert kicks == [1]                                          # 1분 전에 시작한 계산이 있으면 30분까지 기다린다
    monkeypatch.setattr(SRV, "_beads_src_newer", lambda res: [])
    monkeypatch.setattr(SRV, "BEADS", {"running": False, "at": 0, "secs": None, "error": None})
    SRV.beads_view()
    assert kicks == [1]                                          # 새 재료 없고 6시간 안 — 그대로


def test_src_newer_lists_material_files_written_after_result(monkeypatch, tmp_path):
    monkeypatch.setattr(SRV, "VAL_DIR", str(tmp_path / "value"))
    monkeypatch.setattr(SRV, "CACHE_DIR", str(tmp_path))
    monkeypatch.setattr(SRV, "SWEPT_DIR", str(tmp_path / "휩쓸림"))
    monkeypatch.setattr(SRV, "_toppick_path", lambda name: str(tmp_path / "탑픽" / name))
    for sub, f in (("value", "_result.json"), ("수출추적", "result.json"), ("휩쓸림", "result.json")):
        (tmp_path / sub).mkdir(parents=True, exist_ok=True)
        (tmp_path / sub / f).write_text("{}", encoding="utf-8")
    os.utime(tmp_path / "value" / "_result.json", (100, 100))
    assert SRV._beads_src_newer({"at": 1000}) == ["수출", "덩달아 하락"]


def test_val_out_of_names_why_not_candidate():
    """저평가 후보 밖 까닭 — 신호판 눌림 줄이 '−25% 안 빠짐'과 '빠졌지만 후보 밖'을 가르게."""
    f = SRV._val_out_of
    assert f(None) == {"out": "nodata"} and f({"fell": False, "dd": -12.3}) == {"out": "up", "dd": -12.3}
    assert f({"fell": True, "dd": -40.0}) == {"out": "fin", "dd": -40.0}
    assert f({"fell": True, "stale": "2025Q4", "dd": -30.0}) == {"out": "stale", "lab": "2025Q4", "dd": -30.0}
    row = {"fell": True, "code": "000001", "dd": -59.04, "lab": "2026Q3"}
    assert f(dict(row, per=None, ni_yoy=-50.0))["out"] == "loss"
    assert f(dict(row, per=8.0, ni_yoy=-40.04)) == {"out": "ni", "dd": -59.0, "lab": "2026Q3", "ni_yoy": -40.0, "per": 8.0}
    assert f(dict(row, per=8.0, ni_yoy=None))["out"] == "ni?"
    assert f(dict(row, per=250.0, ni_yoy=3.0))["out"] == "per"
    assert set(SRV.KM.DIP_OUT_KNOWN) >= {"up", "ni", "ni?", "loss", "per"} and set(SRV.KM.DIP_OUT_UNKNOWN) >= {"fin", "stale", "nodata"}


def test_text_why_separates_stale_summary_from_none(monkeypatch, tmp_path):
    monkeypatch.setattr(SRV, "_orbit_sum_path", lambda code: str(tmp_path / (code + ".json")))
    c = {"code": "000001", "reports": [{"rcept": "1"}, {"rcept": "2"}, {"rcept": "3"}]}
    assert SRV._beads_text(c)["why"].startswith("궤도 요약 없음")
    (tmp_path / "000001.json").write_text(json.dumps({"v": SRV.ORBIT_SUM_V, "sig": "%d|%d|2|x" % (SRV.ORBIT_SUM_V, SRV.GIST_V), "rows": [{}, {}]}), encoding="utf-8")
    assert SRV._beads_text(c)["why"].startswith("그 뒤 보고서 1건이 궤도 요약에 없음")
    (tmp_path / "000001.json").write_text(json.dumps({"v": SRV.ORBIT_SUM_V, "sig": "%d|%d|3|x" % (SRV.ORBIT_SUM_V, SRV.GIST_V - 1), "rows": [{}, {}, {}]}), encoding="utf-8")
    assert SRV._beads_text(c)["why"].startswith("궤도 요약이 옛 판")
    assert SRV.KM.bead_text(SRV._beads_text(c))["known"] is False


def test_beads_xs_aligns_one_day_from_price_files(monkeypatch):
    """단면 — 가격 파일(_px_file)을 한 날에 맞춘다: 거의 모두가 가진 날을 고르고, 그날 봉이 없는 회사도 마지막 종가로 자리를 받는다."""
    today = SRV.dt.date.today()
    d = lambda k: (today - SRV.dt.timedelta(days=k)).strftime("%Y%m%d")
    files = {"A": {d(200): 10.0, d(1): 12.0, d(0): 13.0}, "B": {d(200): 10.0, d(1): 11.0}, "C": {d(200): 10.0, d(3): 9.0}}
    for i in range(20):
        files["Z%02d" % i] = {d(200): 10.0, d(1): 10.0 + i * 0.1}
    monkeypatch.setattr(SRV, "_px_file", lambda cd: dict(files.get(cd) or {}))
    monkeypatch.setattr(SRV, "_score_universe", lambda: sorted(files))
    monkeypatch.setattr(SRV, "INDEX", {"companies": [{"code": "A"}]})
    xs = SRV._beads_xs()
    assert xs["date"] == d(1) and xs["rows"]["A"]["px"] == 12.0                  # 오늘 봉은 한 곳뿐 — 어제가 기준일
    assert xs["rows"]["C"]["late"] and not xs["rows"]["C"]["stale"] and xs["rows"]["C"]["p3"] is not None
