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
    assert v["version"] == 3 and v["bt2"] is None and v["bt3"] is None and set(v["tier_txt"]) == {"A", "B", "C", "D"} and v["drop_word"]["yes"] == "시장 · 업종 탓"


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
    # 다리 = 가격 파일 원 종가(과거 검증 W.ret 과 같은 식) — 상한가 하루(통합 종가 1.318배)를 분할로 읽지 않는다(2026-12-17: DSC인베스트먼트 −2.6 → −26.1)
    up = {yago: 7260.0, "20261112": 6160.0, "20261113": 8120.0, D: 7070.0}
    g2 = SRV._beads_gap("000001", up, None, D)
    assert abs(g2["dp"] - (7070.0 / 7260.0 - 1) * 100) < 1e-9 and SRV.KM.gap_of(g2["dm"], g2["dp"]) is None   # −2.6% — 문턱 −5% 안, 파랑 아님
    assert SRV._beads_r12(up, D) == g2["dp"] and SRV._beads_r12(up, None) is None
    # qend=True — 이익률을 잰 그 마지막 점의 분기 말(궤도 v2). 분기 말을 못 만들면 dp 없음(가격 파일 마지막 날로 떨어지지 않는다)
    px = {k: v for k, v in px.items() if k != "_ks"}                    # _beads_px_at 이 남긴 정렬 캐시를 버리고 분기 말 1년 전 봉을 더한다
    px[(SRV.dt.datetime.strptime(qe, "%Y%m%d") - SRV.dt.timedelta(days=365)).strftime("%Y%m%d")] = 100.0
    gq = SRV._beads_gap("000001", px, None, qend=True)
    assert gq["pd"] == qe and abs(gq["dp"] - 50.0) < 1e-9 and gq["label"] == lab
    bad = pts[:-1] + [dict(pts[-1], label="모름")]
    gb = SRV._beads_gap("000001", px, {"points": bad}, qend=True)
    assert gb["label"] == "모름" and gb["pd"] is None and gb["dp"] is None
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
    monkeypatch.setattr(SRV, "INDEX", {"companies": [{"code": "000001"}]})     # 색인이 비면 시너지를 건너뛴다(2026-12-17)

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
    (tmp_path / "_result.json").write_text(json.dumps({"at": now - 3600, "v": SRV.KM.VERSION, "rows": [], "materials": [{"key": "rep", "name": "리포트", "val": "데워짐", "kind": "info"}]}), encoding="utf-8")   # 새 판(옛 판은 따로 다시 센다)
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


# ---------------------------------------------------------------- 1단계 검토 고침(2026-12-17) — 배선을 되돌리면 깨지는 시험
class _Stop(Exception):
    pass


class _SyncThread:
    """threading.Thread 대신 — start() 에서 target 을 바로 돌린다(시험이 끝을 기다리지 않게)."""
    def __init__(self, target=None, daemon=None, args=(), kwargs=None):
        self.t, self.a, self.k = target, args, kwargs or {}

    def start(self):
        self.t(*self.a, **self.k)


def _bead_env(monkeypatch, tmp_path, ex, sw=None, before=None, ok=True, after=None):
    """_run_beads 를 회사 셋으로 한 번 — 가격 파일 · 원장 · 저평가 · 수출 · 덩달아 하락은 가짜, 결과는 _atomic_json 에서 가로챈다."""
    today = SRV.dt.date.today()
    d = lambda k: (today - SRV.dt.timedelta(days=k)).strftime("%Y%m%d")
    px = {}
    for cd, base in (("A00001", 100.0), ("B00002", 50.0), ("C00003", 20.0)):
        px[cd] = {d(k): base * (1 + 0.001 * (400 - k)) for k in range(1, 400, 3)}
        px[cd][d(1)] = base
    px["A00001"][d(0)] = 999.0                                    # 기준일 뒤 봉 — 값 · 단면이 쓰면 안 된다
    D = d(1)
    seen = {}

    class FakeDRK:
        @staticmethod
        def now_per(points, prices, splits=None, fin=False):
            seen.setdefault("max", []).append(max(prices))
            return {"per": 10.0, "pct": None, "date": max(prices), "eps_label": "2026Q3"}

    monkeypatch.setattr(SRV, "BEADS_DIR", str(tmp_path / "beads"))
    monkeypatch.setattr(SRV, "CACHE_DIR", str(tmp_path))
    monkeypatch.setattr(SRV, "SWEPT_DIR", str(tmp_path / "휩쓸림"))
    monkeypatch.setattr(SRV, "_toppick_path", lambda name: str(tmp_path / "탑픽" / name))
    monkeypatch.setattr(SRV, "_INDF", {})
    monkeypatch.setattr(SRV, "BEADS", {"running": True, "at": 0, "secs": None, "error": None, "tried": 0})
    monkeypatch.setattr(SRV, "INDEX", {"companies": [{"code": c, "name": "회사" + c[0], "reports": []} for c in ("A00001", "B00002", "C00003")]})
    monkeypatch.setattr(SRV, "_score_universe", lambda: sorted(px))
    monkeypatch.setattr(SRV, "_px_file", lambda cd: dict(px.get(cd) or {}))
    monkeypatch.setattr(SRV, "_druck_read", lambda cd: {"points": [], "basis": "매출"})
    monkeypatch.setattr(SRV, "DRK", FakeDRK)
    monkeypatch.setattr(SRV, "_druck_fin", lambda cd: False)
    monkeypatch.setattr(SRV, "value_view", lambda force=False, keep_out=False: {
        "at": 1.0, "rows": [{"code": "A00001", "tier": "관찰", "dd": -30.0, "fell": True}],
        "out": {"B00002": {"out": "up", "dd": -5.0}} if keep_out else None})
    monkeypatch.setattr(SRV, "_beads_syn_rows", lambda: ({}, None, None))
    monkeypatch.setattr(SRV, "exlead_view", lambda: ex)
    (tmp_path / "수출추적").mkdir()
    (tmp_path / "수출추적" / "result.json").write_text(json.dumps({"month": "202611", "items": [
        {"code": "A00001", "status": "ok", "signals": {"state": "자료 끊김"}}, {"code": "B00002", "status": "ok", "grade": "B"}]}), encoding="utf-8")
    (tmp_path / "휩쓸림").mkdir()
    swj = {"asof": D, "win_from": d(170), "v": 1, "rules": {"hash": "h"}, "th": {"w": 120, "drop": -20.0, "share": [0.25, 0.75], "peers_min": 5, "fin_stale": 200},
           "rows": [{"code": "A00001", "cls": "swept", "r": -30.0, "mkt_p": -20.0, "sec_p": -5.0, "own_p": -5.0, "share": 0.17}]}
    if sw is not None:
        swj = sw(swj, d)
    (tmp_path / "휩쓸림" / "result.json").write_text(swj if isinstance(swj, str) else json.dumps(swj), encoding="utf-8")
    seen["px"], seen["D"] = px, D
    if before is not None:
        before()
    for nm, f in (("_disc_risk", lambda: {}), ("_kis_snapshot", lambda: {}), ("_kis_meta", lambda: {"date": D}), ("_beads_chart", lambda: ({}, None, False)),
                  ("_listed_names", lambda: {}), ("_universe_info", lambda: ({}, None)), ("sector_map", lambda: {}), ("_beads_mine", lambda: {}),
                  ("_beads_chain", lambda code, names, xs: None), ("_beads_rep", lambda code, price, since: None), ("_ksic_of", lambda corp: "29"),
                  ("corp_code_of", lambda code: "x" + code), ("_orbit_sum_path", lambda code: str(tmp_path / "none" / (code + ".json")))):
        monkeypatch.setattr(SRV, nm, f)
    for nm in ("REP", "SYN", "TOP"):
        monkeypatch.setattr(SRV, nm, None)
    if after is not None:                                         # 위 가짜를 덮어쓸 때(예: 한 회사만 _beads_chain 이 실패)
        after()
    got = {}
    monkeypatch.setattr(SRV, "_atomic_json", lambda p, obj: got.update(p=p, obj=obj))
    SRV._run_beads()
    if not ok:
        return got.get("obj"), D, seen
    assert SRV.BEADS["error"] is None and SRV.BEADS["running"] is False
    return got["obj"], D, seen


def test_run_beads_wiring_day_value_dip_export_materials(monkeypatch, tmp_path):
    res, D, seen = _bead_env(monkeypatch, tmp_path, {"rows": [], "at": 5.0, "basis": "202611"})
    rows = {r["code"]: r for r in res["rows"]}
    assert res["v"] == SRV.KM.VERSION and res["asof"] == D == res["src"]["xs"]          # 단면 기준일 = 가격 파일로 고른 날(옛 지도 단면 아님)
    assert all(r["px"]["d"] == D for r in rows.values()) and rows["A00001"]["px"]["px"] == 100.0   # 기준일 뒤 봉(999) 안 씀
    assert seen["max"] and all(m <= D for m in seen["max"])                              # 값 = 원장 now_per, 가격은 기준일까지 자름
    assert rows["A00001"]["per"] == 10.0
    mats = {m["key"]: m for m in res["materials"]}
    assert list(mats) == ["xs", "val", "gap", "value", "syn", "exlead", "swept", "ksic", "toppick", "risk", "kis", "chart", "rep", "text", "err"]
    assert mats["err"]["val"] == "0곳" and not mats["err"]["stale"]
    assert mats["val"]["val"] == "2026Q3" and mats["xs"]["val"] == D and mats["swept"]["val"] == D
    assert not mats["swept"]["stale"] and "bad" not in mats["swept"]                       # 표 기준일 = 판정일 · 규칙판 같음
    assert mats["ksic"]["val"] == "3곳" and mats["ksic"]["stale"] and "원장" in mats["ksic"]["bad"]   # 업종 코드는 있는데 원장 0곳 — 업황 · 경쟁력 모두 모름
    fm = res["fit_meta"]
    assert fm["judge_day"] == D == fm["swept_asof"] and fm["swept_rules"]["diff"] == [] and fm["n_skipped"] == 0 == fm["n_fit_err"]
    assert all(r["fit"]["body"]["why"] == "가속도 원장 없음" for r in rows.values())
    assert all(r["px"]["r12"] == SRV._beads_r12(seen["px"][c], D) for c, r in rows.items())   # 화면 '주가 1년' = 엇갈림 다리(원 종가)
    assert mats["exlead"]["val"] == "202611" and mats["exlead"]["kind"] == "m"            # 수출 칸 = 통관 달(메모 조립 시각 아님)
    assert mats["text"]["val"].endswith("낡음 3곳")
    dip = {c: r["beads"]["dip"] for c, r in rows.items()}
    assert dip["A00001"]["known"] and dip["B00002"]["known"] and not dip["C00003"]["known"]   # 후보 · 후보 밖 까닭(안 빠짐) · 저평가에 없음
    exp = {c: r["beads"]["exp"] for c, r in rows.items()}
    assert exp["A00001"].get("cut") and not exp["A00001"].get("err") and exp["B00002"]["known"]   # 자료 끊김은 '못 읽음'이 아니다
    assert all(r["tier"] in ("A", "B", "C", "D") and set(r["fit"]) >= {"body", "ground", "drop"} for r in rows.values())
    assert rows["A00001"]["fit"]["drop"]["v"] == "yes"                                    # ③ = 덩달아 하락 표


def test_run_beads_marks_swept_day_and_rules_mismatch(monkeypatch, tmp_path):
    """③ 표 기준일 ≠ 판정일 · 표 규칙판 다름 — 판정은 그대로 표를 읽되 재료 칸을 빨강으로, 두 날짜를 결과에 남긴다(2026-12-17)."""
    def sw(j, d):
        j["asof"], j["th"] = d(0), dict(j["th"], w=60)
        return j
    res, D, _ = _bead_env(monkeypatch, tmp_path, {"rows": [], "at": 5.0, "basis": "202611"}, sw=sw)
    m = {x["key"]: x for x in res["materials"]}["swept"]
    assert m["stale"] and "≠ 판정일" in m["bad"] and "w 60 ≠ 120" in m["bad"] and "≠ 판정일" in m["note"]
    assert res["fit_meta"]["judge_day"] == D != res["fit_meta"]["swept_asof"] and res["fit_meta"]["swept_rules"]["diff"] == ["w 60 ≠ 120"]
    assert {r["code"]: r for r in res["rows"]}["A00001"]["fit"]["drop"]["v"] == "yes"     # 판정 규칙은 안 바뀐다


def test_run_beads_unreadable_swept_keeps_previous_result(monkeypatch, tmp_path):
    """덩달아 하락 표가 있는데 못 읽으면 — ③ 이 모두 모름인 결과(A 0 · B 0)를 저장하지 않고 오류로 끝나 앞 결과를 둔다."""
    monkeypatch.setattr(SRV.time, "sleep", lambda s: None)
    res, D, _ = _bead_env(monkeypatch, tmp_path, {"rows": [], "at": 5.0, "basis": "202611"}, sw=lambda j, d: "{깨진", ok=False)
    assert res is None and "덩달아 하락 표를 못 읽음" in SRV.BEADS["error"] and SRV.BEADS["running"] is False


def test_run_beads_one_company_error_does_not_drop_all(monkeypatch, tmp_path):
    """한 회사의 예외가 전 종목 계산을 버리지 않는다 — 세 겹 재료 오류는 그 회사만 모름, 줄 만들기 오류는 그 회사만 빠짐(2026-12-17)."""
    KMm = SRV.KM
    fin0, exp0 = KMm.fin_summary, KMm.explain
    calls = []

    def fin(points, t, fin=False, hold=False, stale=200):
        calls.append(1)
        if len(calls) == 2:
            raise TypeError("n 이 정수가 아님")
        return fin0(points, t, fin, hold, stale)

    def explain(inp):
        if inp["code"] == "C00003":
            raise ValueError("글 조립 실패")
        return exp0(inp)

    def before():
        monkeypatch.setattr(KMm, "fin_summary", fin)
        monkeypatch.setattr(KMm, "explain", explain)
        monkeypatch.setattr(SRV, "BEADS_ERR_MAX", 0.7)                 # 셋 중 둘 — 동작 문턱을 넓혀 가름만 본다
    res, D, _ = _bead_env(monkeypatch, tmp_path, {"rows": [], "at": 5.0, "basis": "202611"}, before=before)
    rows = {r["code"]: r for r in res["rows"]}
    assert set(rows) == {"A00001", "B00002"} and list(res["skipped"]) == ["C00003"] and list(res["fit_err"]) == ["B00002"]
    assert rows["B00002"]["fit"]["body"]["why"].startswith("세 겹 재료 계산 오류 — TypeError") and rows["B00002"]["tier"] == "D"
    assert res["fit_meta"]["n_skipped"] == 1 and res["fit_meta"]["n_fit_err"] == 1
    e = {m["key"]: m for m in res["materials"]}["err"]
    assert e["val"] == "2곳" and e["stale"] and "줄 빠짐 1 · 세 겹만 모름 1" in e["note"] and "회사B(B00002)" in e["note"]


def test_run_beads_many_errors_keep_previous_result(monkeypatch, tmp_path):
    """같은 까닭으로 다수가 실패하면(모듈 오타 · 재료 꼴 바뀜) 전부 모름인 결과로 앞 결과를 덮지 않는다 — 저장 없이 오류(2026-12-17)."""
    KMm = SRV.KM

    def before():
        monkeypatch.setattr(KMm, "fin_summary", lambda *a, **k: (_ for _ in ()).throw(KeyError("꼴 바뀜")))
    res, D, _ = _bead_env(monkeypatch, tmp_path, {"rows": [], "at": 5.0, "basis": "202611"}, before=before, ok=False)
    assert res is None and "계산 오류 3곳 / 3" in SRV.BEADS["error"] and "첫 오류 회사A(A00001)" in SRV.BEADS["error"] and SRV.BEADS["running"] is False


def test_run_beads_one_error_under_threshold_saves_and_marks(monkeypatch, tmp_path):
    """문턱 아래 오류 한 곳 — 저장하고 재료 줄 '계산 오류' 칸이 빨강."""
    KMm = SRV.KM
    exp0 = KMm.explain

    def before():
        monkeypatch.setattr(KMm, "explain", lambda inp: (_ for _ in ()).throw(ValueError("x")) if inp["code"] == "C00003" else exp0(inp))
        monkeypatch.setattr(SRV, "BEADS_ERR_MAX", 0.4)
    res, D, _ = _bead_env(monkeypatch, tmp_path, {"rows": [], "at": 5.0, "basis": "202611"}, before=before)
    e = {m["key"]: m for m in res["materials"]}["err"]
    assert res["n"] == 2 and e["stale"] and e["bad"] == "계산 오류 1곳" and "줄 빠짐 1 · 세 겹만 모름 0" in e["note"]


def _sub(p, nm):
    q = p / nm
    q.mkdir()
    return q


def _md(d8):
    return "%s-%s" % (d8[4:6], d8[6:8])


def test_run_beads_gap_legs_v3_blue_quarter_end_magenta_judge_day(monkeypatch, tmp_path):
    """부르는 곳 고정(VERSION 3, 2026-12-17) — 파랑(근거 K) 다리 = 이익률 마지막 분기의 분기 말 원 종가 1년, 자홍 빨간불 다리 = 판정일 D 원 종가 1년.
    가격: 2025-07-01 전 100 · 그 뒤 2026-06-30 까지 80 · 그 뒤 110 → 분기 말(06-30) 다리 −20% · 판정일 다리 +37.5%.
    A = 이익률↑(파랑은 분기 말로만 켜진다) · B = 이익률↓(자홍은 판정일로만 켜진다). 두 다리를 바꿔 넘기면 둘 다 깨진다."""
    labs = ["2025Q1", "2025Q2", "2025Q3", "2025Q4", "2026Q1", "2026Q2"]
    up = [{"n": 8100 + i, "label": l, "영업이익_TTM": 100.0 + i * 5, "매출_TTM": 1000.0, "기준일": "20260814"} for i, l in enumerate(labs)]
    down = [dict(p, 영업이익_TTM=200.0 - p["n"] % 100 * 5) for p in up]
    today = SRV.dt.date.today()
    ser = {}
    for k in range(1, 800):
        dd = (today - SRV.dt.timedelta(days=k)).strftime("%Y%m%d")
        ser[dd] = 100.0 if dd < "20250701" else (80.0 if dd <= "20260630" else 110.0)

    def before():
        orig = SRV._px_file
        monkeypatch.setattr(SRV, "_druck_read", lambda cd: {"points": up if cd == "A00001" else down if cd == "B00002" else [], "basis": "매출"})
        monkeypatch.setattr(SRV, "_px_file", lambda cd: dict(ser) if cd in ("A00001", "B00002") else orig(cd))
    res, D, seen = _bead_env(monkeypatch, tmp_path, {"rows": [], "at": 5.0, "basis": "202611"}, before=before)
    rows = {r["code"]: r for r in res["rows"]}
    a, b = rows["A00001"], rows["B00002"]
    q, j = SRV._beads_r12(ser, "20260630"), SRV._beads_r12(ser, D)
    assert abs(q + 20.0) < 1e-9 and abs(j - 37.5) < 1e-9
    ga = a["beads"]["gap"]
    assert ga["on"] and ga["color"] == "blue" and abs(ga["dp"] - q) < 1e-9 and abs(ga["dp_day"] - j) < 1e-9     # 파랑 = 분기 말 다리
    assert a["px"]["r12"] == j and not any(g["key"] == "magenta" for g in a["gates"])                            # 주가 칸 = 판정일
    gb = b["beads"]["gap"]
    assert gb["known"] and not gb["on"] and gb["color"] == "magenta"                                            # 분기 말 −20% 로는 자홍 아님
    mg = [g for g in b["gates"] if g["key"] == "magenta"]
    assert mg and mg[0]["why"].endswith("(판정일 %s 종가)" % _md(D))                                             # 자홍 = 판정일 다리
    ta = dict(a["why"])
    assert any(("분기 말 06-30 종가" in t and ("판정일 %s 종가 1년 +38%%" % _md(D)) in t) for _, t in a["why"]), a["why"]
    m = {x["key"]: x for x in res["materials"]}["gap"]
    assert m["val"] == "2026Q2" and "파랑 주가 = 그 분기 말 종가" in m["note"] and _md(D) in m["note"]


def test_run_beads_isolates_first_loop_outer_and_fit_inputs(monkeypatch, tmp_path):
    """회사별 가름의 바깥 둘 — 첫 돌기 바깥(세 겹 재료 밖 호출: 사슬 등)은 그 회사만 줄에서 빠지고, 둘째 돌기 fit_inputs 는 그 회사만 세 겹 모름."""
    KMm = SRV.KM
    fi0 = KMm.fit_inputs

    def before():
        monkeypatch.setattr(SRV, "BEADS_ERR_MAX", 0.7)
        monkeypatch.setattr(KMm, "fit_inputs", lambda code, *a, **k: (_ for _ in ()).throw(KeyError("꼴")) if code == "C00003" else fi0(code, *a, **k))

    def after():
        monkeypatch.setattr(SRV, "_beads_chain", lambda code, names, xs: (_ for _ in ()).throw(ValueError("사슬")) if code == "B00002" else None)
    res, D, _ = _bead_env(monkeypatch, tmp_path, {"rows": [], "at": 5.0, "basis": "202611"}, before=before, after=after)
    rows = {r["code"]: r for r in res["rows"]}
    assert set(rows) == {"A00001", "C00003"} and res["skipped"] == {"B00002": "ValueError: 사슬"}
    assert list(res["fit_err"]) == ["C00003"] and rows["C00003"]["fit"]["body"]["why"].startswith("세 겹 계산 오류 — KeyError") and rows["C00003"]["tier"] == "D"


def test_run_beads_empty_index_or_no_rows_keeps_previous_result(monkeypatch, tmp_path):
    """색인이 빈 채(켜진 직후) · 줄이 0곳이면 — 저장하지 않고 앞 결과를 둔다(색인 수와 관계없이, 2026-12-17)."""
    res, D, _ = _bead_env(monkeypatch, tmp_path, {"rows": [], "at": 5.0, "basis": "202611"}, ok=False,
                          before=lambda: monkeypatch.setattr(SRV, "INDEX", {"companies": []}))
    assert res is None and "색인이 비어" in SRV.BEADS["error"]
    KMm = SRV.KM

    def before():
        monkeypatch.setattr(SRV, "BEADS_ERR_MAX", 1.0)
        monkeypatch.setattr(KMm, "explain", lambda inp: (_ for _ in ()).throw(ValueError("x")))
    res, D, _ = _bead_env(monkeypatch, _sub(tmp_path, "b"), {"rows": [], "at": 5.0, "basis": "202611"}, ok=False, before=before)
    assert res is None and "계산 오류 3곳 / 3" in SRV.BEADS["error"]


def test_run_beads_swept_shape_zero_and_reason_on_note(monkeypatch, tmp_path):
    """덩달아 하락 표 — rows 가 목록이 아니면 '표 꼴이 어긋남', 표 0곳이면 빨강, 까닭은 bad 와 note(풍선말) 둘 다에(2026-12-17)."""
    res, D, _ = _bead_env(monkeypatch, tmp_path, {"rows": [], "at": 5.0, "basis": "202611"}, sw=lambda j, d: dict(j, rows={"A00001": {}}))
    m = {x["key"]: x for x in res["materials"]}["swept"]
    assert m["stale"] and m["bad"] == "표 꼴이 어긋남 — ③ 을 표 없이 셌다" and "표 꼴이 어긋남" in m["note"]
    res, D, _ = _bead_env(monkeypatch, _sub(tmp_path, "b"), {"rows": [], "at": 5.0, "basis": "202611"}, sw=lambda j, d: dict(j, rows=[{"cls": "swept"}]))
    m = {x["key"]: x for x in res["materials"]}["swept"]
    assert m["stale"] and m["bad"] == "표 0곳 — ③ 을 표 없이 셌다" and "표 0곳 — ③" in m["note"]
    res, D, _ = _bead_env(monkeypatch, _sub(tmp_path, "c"), {"rows": [], "at": 5.0, "basis": "202611"}, sw=lambda j, d: dict(j, th=dict(j["th"], w=60)))
    m = {x["key"]: x for x in res["materials"]}["swept"]
    assert "w 60 ≠ 120" in m["bad"] and "w 60 ≠ 120" in m["note"]


def test_run_beads_swept_rows_without_that_day_bar(monkeypatch, tmp_path):
    """표 이름표 날짜만 보면 06:30 뒤 판정일이 따라와 풀린다 — 표 행 가운데 그날 봉 없이 계산된 행(가격 파일에 그날 봉이 없거나 표 종가 ≠ 그날 종가)을 센다."""
    def sw(j, d):
        j["rows"] = [dict(j["rows"][0], px=123.0)]                   # A 의 D 종가는 100 — 표는 앞날 종가로 셌다
        return j
    res, D, _ = _bead_env(monkeypatch, tmp_path, {"rows": [], "at": 5.0, "basis": "202611"}, sw=sw)
    m = {x["key"]: x for x in res["materials"]}["swept"]
    assert m["stale"] and m["bad"] == "표 1행은 %s 봉 없이 계산" % _md(D) and res["fit_meta"]["swept_nobar"] == 1
    res, D, _ = _bead_env(monkeypatch, _sub(tmp_path, "b"), {"rows": [], "at": 5.0, "basis": "202611"}, sw=lambda j, d: dict(j, rows=[dict(j["rows"][0], px=100.0)]))
    m = {x["key"]: x for x in res["materials"]}["swept"]
    assert not m["stale"] and res["fit_meta"]["swept_nobar"] == 0           # 표 종가 = 그날 종가


def test_run_beads_rereads_locked_swept_table(monkeypatch, tmp_path):
    """덩달아 하락 표 — Drive 잠금 등으로 두 번 못 읽어도 세 번째에 읽으면 그대로 센다."""
    import builtins
    monkeypatch.setattr(SRV.time, "sleep", lambda s: None)
    real, n = builtins.open, []

    def flaky(p, *a, **k):
        if str(p).endswith(os.path.join("휩쓸림", "result.json")) and len(n) < 2:
            n.append(1)
            raise PermissionError("잠김")
        return real(p, *a, **k)
    res, D, _ = _bead_env(monkeypatch, tmp_path, {"rows": [], "at": 5.0, "basis": "202611"},
                          after=lambda: monkeypatch.setattr(SRV, "open", flaky, raising=False))
    assert len(n) == 2 and {r["code"]: r for r in res["rows"]}["A00001"]["fit"]["drop"]["v"] == "yes"


def test_run_beads_fs_none_why_wired(monkeypatch, tmp_path):
    """fs 가 None 인 까닭이 줄까지 — 원장 없음 · 원장에 자료 분기 없음 · 그날 알던 분기 없음."""
    pts = {"A00001": [], "B00002": [{"label": "2026Q2", "기준일": None}],                    # 결산월이 달라 분기 번호 · 기준일이 없는 점
           "C00003": [{"n": 8105, "label": "2026Q2", "기준일": "29991231", "fs": "CFS"}]}
    res, D, _ = _bead_env(monkeypatch, tmp_path, {"rows": [], "at": 5.0, "basis": "202611"},
                          before=lambda: monkeypatch.setattr(SRV, "_druck_read", lambda cd: {"points": pts[cd], "basis": "매출"}))
    why = {r["code"]: r["fit"]["body"]["why"] for r in res["rows"]}
    assert why["A00001"] == "가속도 원장 없음" and why["B00002"].startswith("원장에 자료 분기 없음") and why["C00003"].startswith("그날(%s) 알던 원장 분기 없음" % D)


def test_stale_result_failed_run_waits_and_shows_error(monkeypatch, tmp_path):
    """결과가 6시간 넘게 묵은 채 계산이 실패하면 — 폴링마다 다시 띄우지 않고(30분 바닥) 응답에 오류가 실린다(2026-12-17)."""
    _dir(monkeypatch, tmp_path)
    monkeypatch.setattr(SRV, "BEADS", {"running": False, "at": 0, "secs": None, "error": None, "tried": 0})
    monkeypatch.setattr(SRV, "READONLY", False)
    runs = []

    def failing():
        runs.append(1)
        with SRV.BEADS_LOCK:
            SRV.BEADS.update(error="덩달아 하락 표를 못 읽음 — 앞 결과를 둔다", running=False)
    monkeypatch.setattr(SRV, "_run_beads", failing)
    monkeypatch.setattr(SRV.threading, "Thread", _SyncThread)
    monkeypatch.setattr(SRV, "_beads_src_newer", lambda res: [])
    (tmp_path / "_result.json").write_text(json.dumps({"at": time.time() - 7 * 3600, "v": SRV.KM.VERSION, "rows": [],
                                                       "materials": [{"key": "rep", "name": "리포트", "val": "데워짐", "kind": "info"}]}), encoding="utf-8")
    for _ in range(6):
        v = SRV.beads_view()
    assert runs == [1] and v["run"]["running"] is False and v["run"]["error"].startswith("덩달아 하락 표를 못 읽음")
    with SRV.BEADS_LOCK:
        SRV.BEADS["tried"] = time.time() - SRV.BEADS_SRC_GAP - 1
    SRV.beads_view()
    assert runs == [1, 1]                                                   # 30분 지나면 다시


def test_run_beads_export_error_marks_rows_and_material(monkeypatch, tmp_path):
    res, D, _ = _bead_env(monkeypatch, tmp_path, {"error": "통관 캐시 없음", "rows": [], "at": 5.0, "basis": "202611"})
    rows = {r["code"]: r for r in res["rows"]}
    assert rows["B00002"]["beads"]["exp"].get("err", "").startswith("수출 선행 계산 실패")      # 통로 있는 회사 — 꺼짐이 아니라 못 읽음
    m = [m for m in res["materials"] if m["key"] == "exlead"][0]
    assert m["val"] is None and m["stale"] and "통관 캐시 없음" in m["note"]


def test_view_kicks_old_version_result_once_and_rejudges_staleness(monkeypatch, tmp_path):
    _dir(monkeypatch, tmp_path)
    kicks = []
    monkeypatch.setattr(SRV, "beads_kick", lambda: kicks.append(1) or True)
    monkeypatch.setattr(SRV, "_beads_src_newer", lambda res: [])
    now = time.time()
    (tmp_path / "_result.json").write_text(json.dumps({"at": now - 3600, "v": 1, "rows": []}), encoding="utf-8")
    SRV.beads_view()
    assert kicks == [1]                                          # 옛 판(materials 없음 · v1) — 6시간 안이어도 다시
    monkeypatch.setattr(SRV, "BEADS", {"running": False, "at": 0, "secs": None, "error": None, "tried": now - 60})
    SRV.beads_view()
    assert kicks == [1]                                          # 방금 시도했으면 30분 바닥
    old_day = (SRV.dt.date.today() - SRV.dt.timedelta(days=14)).strftime("%Y%m%d")
    mat = SRV.KM.material("xs", "주가 단면", old_day, "day", SRV.dt.date.today() - SRV.dt.timedelta(days=14))
    assert mat["stale"] is False
    monkeypatch.setattr(SRV, "_INDF", {})
    (tmp_path / "_result.json").write_text(json.dumps({"at": now - 3600, "v": SRV.KM.VERSION, "rows": [], "materials": [mat]}), encoding="utf-8")
    v = SRV.beads_view()
    assert v["result"]["materials"][0]["stale"] is True and kicks == [1]                       # 계산한 날엔 안 묵었어도 오늘 기준 빨강
    assert json.loads((tmp_path / "_result.json").read_text(encoding="utf-8"))["materials"][0]["stale"] is False   # 파일은 안 건드림


def test_val_auto_loop_runs_value_then_chain(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(SRV, "VAL_DIR", str(tmp_path))
    monkeypatch.setattr(SRV.time, "sleep", lambda s: None)
    monkeypatch.setattr(SRV, "_disc_refresh", lambda: calls.append("disc"))
    monkeypatch.setattr(SRV, "_watch_kick", lambda why: calls.append("watch"))
    monkeypatch.setattr(SRV, "value_view", lambda force=False, keep_out=False: calls.append(("value", force)))
    monkeypatch.setattr(SRV, "_beads_after_value", lambda limit=0: calls.append("chain"))
    monkeypatch.setattr(SRV, "beads_kick", lambda: calls.append("kick-direct"))

    def stop(t):
        raise _Stop()
    monkeypatch.setattr(SRV, "_sleep_until", stop)
    try:
        SRV._val_auto_loop()
    except _Stop:
        pass
    assert calls == ["disc", "watch", ("value", True), "chain"]


def test_after_value_waits_for_running_synergy_and_skips_without_index(monkeypatch):
    calls, n = [], {"v": 0}
    monkeypatch.setattr(SRV, "READONLY", False)
    monkeypatch.setattr(SRV, "VAL", dict(SRV.VAL, running=False))
    monkeypatch.setattr(SRV, "SYNERGY", dict(SRV.SYNERGY, running=True))
    monkeypatch.setattr(SRV, "INDEX", {"companies": [{"code": "000001"}]})

    def fake_sleep(s):
        n["v"] += 1
        if n["v"] >= 3:
            SRV.SYNERGY["running"] = False
    monkeypatch.setattr(SRV.time, "sleep", fake_sleep)
    monkeypatch.setattr(SRV, "synergy_view", lambda force=False: calls.append("syn"))
    monkeypatch.setattr(SRV, "beads_kick", lambda: calls.append(("beads", SRV.SYNERGY["running"])) or True)
    SRV._beads_after_value()
    assert calls == ["syn", ("beads", False)] and n["v"] == 3           # 시너지가 끝난 뒤에야 신호판
    calls.clear()
    monkeypatch.setattr(SRV, "INDEX", {"companies": []})
    SRV._beads_after_value()
    assert calls == [("beads", False)]                                  # 색인이 비면 시너지는 건너뛰고 신호판만


def test_synergy_ends_when_backlog_has_no_rows(monkeypatch):
    """수주잔고가 0줄로 끝나면 시너지가 영영 기다리던 고리 — 이제 지난 결과를 두고 끝내 running 을 푼다."""
    monkeypatch.setattr(SRV, "backlog_view", lambda *a, **k: {})
    monkeypatch.setattr(SRV, "BACKLOG", dict(SRV.BACKLOG, running=False, rows=[]))
    monkeypatch.setattr(SRV, "SYNERGY", dict(SRV.SYNERGY, running=True, rows=[{"code": "old"}], at=5.0))
    monkeypatch.setattr(SRV.time, "sleep", lambda s: (_ for _ in ()).throw(AssertionError("기다리면 안 된다")))
    SRV._run_synergy()
    assert SRV.SYNERGY["running"] is False and SRV.SYNERGY["rows"] == [{"code": "old"}] and SRV.SYNERGY["at"] == 5.0
    assert "0줄" in SRV.SYNERGY["phase"]


def test_kick_floor_holds_when_run_fails(monkeypatch, tmp_path):
    """새 재료가 있는데 계산이 실패해도(at 안 바뀜) 화면 폴링마다 다시 띄우지 않는다 — tried 바닥."""
    _dir(monkeypatch, tmp_path)
    monkeypatch.setattr(SRV, "BEADS", {"running": False, "at": 0, "secs": None, "error": None, "tried": 0})
    monkeypatch.setattr(SRV, "READONLY", False)
    runs = []

    def failing():
        runs.append(1)
        with SRV.BEADS_LOCK:
            SRV.BEADS.update(error="실패", running=False)
    monkeypatch.setattr(SRV, "_run_beads", failing)
    monkeypatch.setattr(SRV.threading, "Thread", _SyncThread)
    monkeypatch.setattr(SRV, "_beads_src_newer", lambda res: ["저평가"])
    (tmp_path / "_result.json").write_text(json.dumps({"at": time.time() - 3600, "v": SRV.KM.VERSION, "rows": [], "materials": []}), encoding="utf-8")
    for _ in range(6):
        SRV.beads_view()
    assert runs == [1]


def test_run_value_saves_out_and_load_reads_it(monkeypatch, tmp_path):
    monkeypatch.setattr(SRV, "VAL_DIR", str(tmp_path))
    monkeypatch.setattr(SRV, "VAL", {"running": True, "done": 0, "total": 0, "phase": "", "at": 0, "rows": [], "n_fell": 0, "n_univ": 0, "out": None})
    monkeypatch.setattr(SRV, "INDEX", {"companies": [{"code": "000001"}, {"code": "000002"}]})
    monkeypatch.setattr(SRV, "_val_one", lambda c: {"code": c["code"], "fell": True, "cand": True, "tier": "관찰", "score": 1} if c["code"] == "000001"
                        else {"code": c["code"], "fell": False, "dd": -10.0})
    for nm, f in (("_val_score_spec", lambda: None), ("_universe_info", lambda: ({}, None)), ("sector_map", lambda: {}), ("_val_rank", lambda r, spec: None),
                  ("_val_apply_risk", lambda rows: rows), ("_val_forward_write", lambda *a: True), ("_val_export_tech", lambda rows: None)):
        monkeypatch.setattr(SRV, nm, f, raising=False)          # _val_forward_write 는 다른 세션 덩어리 — 없는 판(커밋만 꺼낸 자리)에서도 시험이 서게
    SRV._run_value()
    assert SRV.VAL["out"] == {"000002": {"out": "up", "dd": -10.0}}
    saved = json.loads((tmp_path / "_result.json").read_text(encoding="utf-8"))
    assert saved["out"] == {"000002": {"out": "up", "dd": -10.0}}
    monkeypatch.setattr(SRV, "VAL", {"running": False, "done": 0, "total": 0, "phase": "", "at": 0, "rows": [], "n_fell": 0, "n_univ": 0, "out": None})
    with SRV.VAL_LOCK:
        SRV._val_load_saved()
    assert SRV.VAL["out"] == {"000002": {"out": "up", "dd": -10.0}} and SRV.VAL["rows"][0]["code"] == "000001"
