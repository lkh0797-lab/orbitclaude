# -*- coding: utf-8 -*-
"""급등 일지 복원(2026-12-10) — 놓친 날을 일별 시세로 다시 만들기 · 서버가 빠진 날을 찾아 저절로 띄우기. 합성 자료만(키움 · DART · 뉴스 호출 없음)."""
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import importlib.util as ilu

import pytest

BASE =os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
_sp = ilu.spec_from_file_location("급등일지_복원_시험", os.path.join(BASE, "급등일지.py"))
G = ilu.module_from_spec(_sp)
_sp.loader.exec_module(G)

_user = os.environ.get("USERNAME")                  # 수집기는 불러올 때 USERNAME 을 바꾼다(kwcli 버그 피함) — 시험 뒤 되돌린다
_tp = ilu.spec_from_file_location("급등일지_수집_복원_시험", os.path.join(BASE, "도구", "급등일지_수집.py"))
TOOL = ilu.module_from_spec(_tp)
_tp.loader.exec_module(TOOL)
if _user is not None:
    os.environ["USERNAME"] = _user

_vp = ilu.spec_from_file_location("서버_급등일지_복원_시험", os.path.join(BASE, "서버.py"))
SRV = ilu.module_from_spec(_vp)
_vp.loader.exec_module(SRV)

KST = TOOL.KST
NOW = dt.datetime(2026, 12, 10, 7, 0, tzinfo=KST)                       # 목요일 아침 — 12-03 · 12-07 · 12-09 가 빠진 날


@pytest.fixture(autouse=True)
def _own_lock_dir(monkeypatch, tmp_path):
    """수집기 잠금(RunLock · 서버 _surge_busy)을 시험 폴더로 — 이 PC 의 %LOCALAPPDATA%\\기업추적 을 건드리지 않게."""
    lk = str(tmp_path / "_local")
    monkeypatch.setenv("LOCALAPPDATA", lk)
    monkeypatch.setattr(TOOL, "LOCK_DIR", os.path.join(lk, "기업추적"))
    monkeypatch.setattr(SRV, "_INDF", {})
    monkeypatch.setattr(SRV, "SURGE_REST", {"next": None, "fail_at": None, "fin_day": None})     # 실패 쉼 · 아침 채움 표시가 시험끼리 새지 않게
CAL = ["20261209", "20261208", "20261207", "20261204", "20261203", "20261202", "20261130", "20261127"]   # 12-01(화) = 휴장으로 둔다


# ---------------------------------------------------------------- 규칙
def test_restore_info_keeps_slow_status_only():
    info = {"code": "000050", "name": "가", "marketName": "코스닥", "state": "거래정지|증거금100%|관리종목",
            "auditInfo": "투자경고|투자주의환기종목", "orderWarning": "5"}
    r = G.restore_info(info)
    assert r["state"] == "관리종목" and r["auditInfo"] == "투자주의환기종목" and r["orderWarning"] == ""
    assert G.bad_reason(r) == "관리종목" and "투자경고" not in G.tags_of(r)
    assert G.bad_reason(G.restore_info({"state": "거래정지", "marketName": "코스닥", "name": "나"})) == ""     # 그날 거래가 있었다
    assert G.restore_info({"orderWarning": "2"})["orderWarning"] == "2" and G.restore_info(None)["state"] == ""


def _rec_file(out, date, raw_at, **kw):
    p = os.path.join(out, date[:4], date + ".json")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(dict({"date": date, "raw_at": raw_at, "items": [], "made": "keep"}, **kw), fh, ensure_ascii=False)


NIGHT = [("20261209", "2026-12-09T20:20:00+09:00", True), ("20261209", "2026-12-10T07:59:59+09:00", True),
         ("20261209", "2026-12-10T08:00:00+09:00", False), ("20261209", "2026-12-11T00:10:00+09:00", False),
         ("20261231", "2027-01-01T07:00:00+09:00", True), ("20261130", "2026-12-01T07:59:00", True),
         ("20261209", None, False), ("", "2026-12-09T20:20:00+09:00", False), ("20261209", "어제 밤", False)]


def test_night_rule_same_in_tool_server_and_screen():
    """'그날 밤 값'(외국계 창구 · 신용 · 외인비가 임시) = 다음 날 08:00 전에 받은 시세 — 수집기 · 서버 · 화면이 같은 규칙."""
    for date, at, want in NIGHT:
        assert TOOL.night_at(date, at) is want and SRV._surge_night(date, at) is want, (date, at)
    node = shutil.which("node")
    if not node:
        pytest.skip("node 없음 — 화면 sgNight 는 건너뜀")
    s = open(os.path.join(BASE, "웹", "index.html"), encoding="utf-8").read()
    i = s.index("function sgNight(")
    j, depth = s.index("{", i), 0
    for k in range(j, len(s)):
        depth += {"{": 1, "}": -1}.get(s[k], 0)
        if depth == 0:
            break
    js = s[i:k + 1] + "\nconsole.log(JSON.stringify(%s.map(c=>sgNight({date:c[0], raw_at:c[1]}))));" % json.dumps([list(c[:2]) for c in NIGHT])
    r = subprocess.run([node, "-e", js], capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == [c[2] for c in NIGHT]


def test_final_rule_same_in_tool_and_server(monkeypatch, tmp_path):
    out = str(tmp_path)
    monkeypatch.setattr(SRV, "SURGE_DIR", out)
    cases = (("20261203", "2026-12-03T19:59:00+09:00", False), ("20261204", "2026-12-04T20:10:00+09:00", True),
             ("20261207", "2026-12-10T07:20:00+09:00", True), ("20261208", "", False), ("20261209", "어제", False))
    for d, at, want in cases:
        _rec_file(out, d, at)
        assert TOOL.rec_final(d, out) is want and SRV._surge_final(d) is want, d


def test_span_and_missing(monkeypatch, tmp_path):
    out = str(tmp_path)
    monkeypatch.setattr(SRV, "SURGE_DIR", out)
    assert TOOL.restore_span(NOW, out) is None and SRV._surge_span(NOW.replace(tzinfo=None)) is None and SRV._surge_missing() == []
    _rec_file(out, "20261130", "2026-11-30T20:20:00+09:00")
    _rec_file(out, "20261202", "2026-12-02T20:21:00+09:00")
    _rec_file(out, "20261203", "2026-12-03T19:00:00+09:00")           # 임시(20:10 전) — 다시 만든다
    _rec_file(out, "20261204", "2026-12-04T21:16:00+09:00")
    _rec_file(out, "20261208", "2026-12-08T20:20:00+09:00")
    os.makedirs(os.path.join(out, "closed"))
    open(os.path.join(out, "closed", "20261201.json"), "w").write("{}")
    n = NOW.replace(tzinfo=None)
    assert TOOL.restore_span(NOW, out) == ("20261130", "20261209") == SRV._surge_span(n)
    assert SRV._surge_missing(n) == ["20261203", "20261207", "20261209"]
    late = dt.datetime(2026, 12, 10, 23, 40)
    assert SRV._surge_span(late)[1] == "20261210" and SRV._surge_missing(late)[-1] == "20261210"      # 23:30 뒤엔 오늘도
    far = dt.datetime(2027, 1, 20, 7, 0)
    assert SRV._surge_span(far)[0] == "20261211"                                                      # 40일 앞까지만
    assert SRV._surge_span(dt.datetime(2026, 11, 30, 9, 0)) is None                                   # 첫날 당일 아침 — 아직 없음


def test_news_retry_needs_raw_and_only_once(monkeypatch, tmp_path):
    out = str(tmp_path)
    monkeypatch.setattr(SRV, "SURGE_DIR", out)
    _rec_file(out, "20261130", "2026-11-30T20:20:00+09:00")
    _rec_file(out, "20261204", "2026-12-04T21:16:00+09:00", errors=["뉴스: Tech news 시간 초과(330초)"])
    _rec_file(out, "20261208", "2026-12-08T20:20:00+09:00", errors=["뉴스: 000010 이번에 못 받음"], news_retry=1)
    _rec_file(out, "20261209", "2026-12-09T20:20:00+09:00", errors=["DART 1: 020"])
    n = NOW.replace(tzinfo=None)
    assert SRV._surge_news_retry(n) == [] and TOOL.news_retry_days("20261130", "20261209", out) == ["20261204"]   # raw 없으면 서버는 안 띄운다
    TOOL.write_json(TOOL.raw_path("20261204", out), {"date": "20261204"})
    assert SRV._surge_news_retry(n) == ["20261204"]


def test_hold_during_tonight_record(monkeypatch, tmp_path):
    monkeypatch.setattr(SRV, "SURGE_DIR", str(tmp_path))
    thu = dt.datetime(2026, 12, 10, 19, 30)
    assert SRV._surge_restore_hold(thu) and not SRV._surge_restore_hold(thu.replace(hour=18, minute=59))
    assert not SRV._surge_restore_hold(thu.replace(hour=23, minute=31)) and not SRV._surge_restore_hold(dt.datetime(2026, 12, 12, 20, 0))
    _rec_file(str(tmp_path), "20261210", "2026-12-10T20:20:00+09:00")
    assert not SRV._surge_restore_hold(thu.replace(hour=21))                                         # 오늘 것이 됐으면 미룰 것 없다


def _fake_tool(monkeypatch, tmp_path, clock, res):
    """서버 _surge_run 은 그대로 두고 자식 실행(_tool_run)만 — 끝난 때 = clock[0] · 코드 = res['rc']. 띄운 단계 목록을 돌려준다."""
    py = tmp_path / "py.exe"
    py.write_text("", encoding="utf-8")
    monkeypatch.setattr(SRV, "_surge_py", lambda: str(py))
    ran = []

    def fake(state, lock, script, log, args, pys=None, timeout=None):
        ran.append(args[1])
        state.update(running=None, at=clock[0].isoformat(timespec="seconds"), rc=res["rc"], error=None)
        return True
    monkeypatch.setattr(SRV, "_tool_run", fake)
    return ran


def test_restore_tick_runs_only_when_needed(monkeypatch, tmp_path):
    out = str(tmp_path / "j")
    monkeypatch.setattr(SRV, "SURGE_DIR", out)
    monkeypatch.setattr(SRV, "SURGE", {"running": None, "mode": None, "at": None, "rc": None, "py": None, "secs": None, "error": None, "pending": None})
    n = NOW.replace(tzinfo=None)
    clock, res = [n], {"rc": 0}
    ran = _fake_tool(monkeypatch, tmp_path, clock, res)
    assert SRV._surge_restore_tick(n) == SRV.SURGE_REST_EVERY and ran == []                           # 일지 없음 — 할 것 없다
    _rec_file(out, "20261208", "2026-12-08T20:20:00+09:00")
    assert SRV._surge_restore_tick(n) == SRV.SURGE_REST_EVERY and ran == ["restore"]                  # 12-09 빠짐
    assert SRV.SURGE_REST["fail_at"] is None and SRV._surge_rest_retry(n) is None
    res["rc"] = 1
    assert SRV._surge_restore_tick(n) == SRV.SURGE_REST_EVERY and ran == ["restore"] * 2              # 실패 — 끝난 때를 적는다
    assert SRV.SURGE_REST["fail_at"] == n.isoformat(timespec="seconds")
    assert SRV._surge_restore_tick(n + dt.timedelta(hours=1)) == SRV.SURGE_REST_EVERY and len(ran) == 2   # 세 시간 동안은 다시 훑지 않는다
    assert SRV._surge_restore_tick(n + dt.timedelta(hours=2, minutes=30)) == 30 * 60 + 60 and len(ran) == 2   # 쉼이 끝나는 때에 맞춰 깬다
    SRV.SURGE["running"] = "all"
    assert SRV._surge_restore_tick(n + dt.timedelta(hours=3)) == SRV.SURGE_REST_EVERY and len(ran) == 2   # 실행기가 바쁘면 다음에
    SRV.SURGE["running"] = None
    assert SRV._surge_restore_tick(dt.datetime(2026, 12, 10, 19, 30)) == SRV.SURGE_REST_EVERY and len(ran) == 2   # 그날 기록 때
    clock[0] = n + dt.timedelta(hours=3)
    assert SRV._surge_restore_tick(n + dt.timedelta(hours=3)) == SRV.SURGE_REST_EVERY and ran == ["restore"] * 3   # 세 시간 뒤 다시


def test_button_restore_failure_also_backs_off(monkeypatch, tmp_path):
    out = str(tmp_path / "j")
    monkeypatch.setattr(SRV, "SURGE_DIR", out)
    monkeypatch.setattr(SRV, "SURGE", {"running": None, "mode": None, "at": None, "rc": None, "py": None, "secs": None, "error": None, "pending": None})
    n = NOW.replace(tzinfo=None)
    clock, res = [n], {"rc": 1}
    ran = _fake_tool(monkeypatch, tmp_path, clock, res)
    _rec_file(out, "20261208", "2026-12-08T20:20:00+09:00")
    assert SRV._surge_run("restore") and SRV.SURGE["started"] and SRV.SURGE_REST["fail_at"]          # 단추로 띄운 복원이 실패했다
    assert SRV._surge_restore_tick(n + dt.timedelta(minutes=5)) == SRV.SURGE_REST_EVERY and ran == ["restore"]   # 고리가 곧바로 다시 훑지 않는다
    res["rc"] = 0
    assert SRV._surge_run("after") and SRV.SURGE_REST["fail_at"]                                       # 다른 단계는 쉼을 건드리지 않는다
    res["rc"] = SRV.SURGE_LOCKED
    assert SRV._surge_run("restore") and SRV.SURGE_REST["fail_at"]                                     # 잠금에 막힌 것은 실패도 성공도 아니다
    res["rc"] = 0
    assert SRV._surge_run("restore") and SRV.SURGE_REST["fail_at"] is None                             # 성공하면 쉼이 풀린다
    SRV.SURGE_REST["fail_at"] = dt.datetime.now().isoformat(timespec="seconds")
    v = SRV.surge_view()
    assert v["rest_retry"] and v["rest_wait"] == 3                                                       # 화면 = 실패한 때 + 세 시간
    SRV.SURGE_REST["fail_at"] = (dt.datetime.now() - dt.timedelta(hours=4)).isoformat(timespec="seconds")
    assert SRV.surge_view()["rest_retry"] is None
    SRV.SURGE_REST["fail_at"] = "2026-12-10T07:00:00+09:00"                                              # 시간대가 붙어 와도 견딘다
    assert SRV._surge_rest_retry(dt.datetime(2026, 12, 10, 8, 0)) == dt.datetime(2026, 12, 10, 10, 0)


def test_morning_after_fills_night_flows_once_a_day(monkeypatch, tmp_path):
    out = str(tmp_path / "j")
    monkeypatch.setattr(SRV, "SURGE_DIR", out)
    monkeypatch.setattr(SRV, "SURGE", {"running": None, "mode": None, "at": None, "rc": None, "py": None, "secs": None, "error": None, "pending": None})
    clock, res = [NOW.replace(tzinfo=None)], {"rc": 0}
    ran = _fake_tool(monkeypatch, tmp_path, clock, res)
    _rec_file(out, "20261207", "2026-12-08T09:00:00+09:00", items=[{"code": "000030"}])                # 다음 날 08:00 뒤 받은 복원 — 확정
    _rec_file(out, "20261208", "2026-12-08T20:20:00+09:00", items=[{"code": "000020", "fin": "20261209"}])   # 이미 채움
    _rec_file(out, "20261209", "2026-12-09T20:20:00+09:00", items=[{"code": "000010"}, {"code": "000011", "fin": "20261210"}])
    assert SRV._surge_missing(dt.datetime(2026, 12, 10, 8, 0)) == [] and not SRV._surge_news_retry(dt.datetime(2026, 12, 10, 8, 0))
    assert SRV._surge_fin_due(dt.datetime(2026, 12, 10, 7, 59)) == []                                   # 08:00 전엔 신용잔고율이 아직일 수 있다
    assert SRV._surge_fin_due(dt.datetime(2026, 12, 10, 8, 0)) == ["20261209"]
    assert SRV._surge_restore_tick(dt.datetime(2026, 12, 10, 7, 59)) == SRV.SURGE_REST_EVERY and ran == []
    assert SRV._surge_restore_tick(dt.datetime(2026, 12, 10, 8, 5)) == SRV.SURGE_REST_EVERY and ran == ["after"]
    assert SRV.SURGE_REST["fin_day"] == "20261210"
    assert SRV._surge_restore_tick(dt.datetime(2026, 12, 10, 9, 5)) == SRV.SURGE_REST_EVERY and ran == ["after"]   # 하루 한 번
    _rec_file(out, "20261210", "2026-12-10T20:20:00+09:00", items=[{"code": "000012"}])
    res["rc"] = 1
    assert SRV._surge_restore_tick(dt.datetime(2026, 12, 11, 8, 5)) and ran == ["after"] * 2              # 다음 날 아침(못 채운 종목이 남았다)
    assert SRV._surge_fin_due(dt.datetime(2026, 12, 11, 8, 5)) == ["20261209", "20261210"]
    assert SRV.SURGE_REST["fin_day"] == "20261210"                                                        # 실패 — 오늘 다시 해 본다
    res["rc"] = 0
    assert SRV._surge_restore_tick(dt.datetime(2026, 12, 11, 9, 5)) and ran == ["after"] * 3 and SRV.SURGE_REST["fin_day"] == "20261211"
    _rec_file(out, "20261211", "2026-12-11T20:20:00+09:00", items=[{"code": "000013"}])                 # 금요일 밤
    assert SRV._surge_restore_tick(dt.datetime(2026, 12, 12, 8, 5)) and ran == ["after"] * 4              # 토요일 아침에도(월요일 20:20 까지 미루지 않는다)
    assert SRV._surge_fin_due(dt.datetime(2027, 1, 30, 8, 5)) == []                                       # SURGE_FIN_DAYS 지난 기록은 안 본다
    os.remove(SRV._surge_rec("20261210"))                                                                 # 빠진 날이 있으면 복원이 먼저(그 안에서 after 도 돈다)
    SRV.SURGE_REST["fin_day"] = None
    assert SRV._surge_restore_tick(dt.datetime(2026, 12, 13, 8, 5)) and ran[-1] == "restore"
    res["rc"], clock[0] = 1, dt.datetime(2026, 12, 13, 8, 10)
    assert SRV._surge_restore_tick(dt.datetime(2026, 12, 13, 8, 10)) and ran[-1] == "restore"           # 복원 실패
    assert SRV._surge_restore_tick(dt.datetime(2026, 12, 13, 9, 10)) and ran[-1] == "after"             # 쉬는 동안에도 아침 확정 수급은 한다
    assert SRV._surge_restore_tick(dt.datetime(2026, 12, 13, 10, 10)) and ran[-2:] == ["after", "after"]    # after 도 실패라 오늘 다시 · 복원은 아직 쉼
    assert SRV._surge_restore_tick(dt.datetime(2026, 12, 13, 11, 10)) and ran[-1] == "restore" and len(ran) == 9   # 세 시간 뒤 복원


def test_morning_check_rests_for_the_day_when_nothing_is_due(monkeypatch, tmp_path):
    out = str(tmp_path / "j")
    monkeypatch.setattr(SRV, "SURGE_DIR", out)
    monkeypatch.setattr(SRV, "SURGE", {"running": None, "mode": None, "at": None, "rc": None, "py": None, "secs": None, "error": None, "pending": None})
    ran = _fake_tool(monkeypatch, tmp_path, [NOW.replace(tzinfo=None)], {"rc": 0})
    _rec_file(out, "20261209", "2026-12-09T20:20:00+09:00", items=[{"code": "000010", "fin": "20261210"}])
    seen, real = [], SRV._surge_fin_due
    monkeypatch.setattr(SRV, "_surge_fin_due", lambda n=None: seen.append(n) or real(n))
    assert SRV._surge_restore_tick(dt.datetime(2026, 12, 10, 7, 30)) and seen == []                      # 08:00 전엔 읽지도 않는다
    assert SRV._surge_restore_tick(dt.datetime(2026, 12, 10, 8, 5)) and ran == [] and SRV.SURGE_REST["fin_day"] == "20261210"
    assert SRV._surge_restore_tick(dt.datetime(2026, 12, 10, 9, 5)) and len(seen) == 1                  # 오늘은 다시 읽지 않는다
    _rec_file(out, "20261210", "2026-12-10T20:20:00+09:00", items=[{"code": "000011", "fin": "20261211"}])
    assert SRV._surge_restore_tick(dt.datetime(2026, 12, 11, 8, 5)) and len(seen) == 2 and ran == []      # 다음 날 아침에 다시
    assert SRV.SURGE_REST["fin_day"] == "20261211"


def test_view_lists_missing_and_kick_restore(monkeypatch, tmp_path):
    out = str(tmp_path)
    monkeypatch.setattr(SRV, "SURGE_DIR", out)
    monkeypatch.setattr(SRV, "_INDF", {})
    monkeypatch.setattr(SRV, "SURGE", {"running": None, "mode": None, "at": None, "rc": None, "py": None, "secs": None, "error": None, "pending": None})
    _rec_file(out, "20261208", "2026-12-08T20:20:00+09:00")
    v = SRV.surge_view()
    assert isinstance(v["missing"], list) and v["back"] == SRV.SURGE_BACK and v["rest_every"] == 60
    started = []

    class _T:
        def __init__(self, target=None, args=(), daemon=None):
            self.a = args

        def start(self):
            started.append(self.a[0])
    monkeypatch.setattr(SRV.threading, "Thread", _T)
    assert SRV.surge_kick("restore") and started == ["restore"] and SRV.surge_view(lite=True)["run"]["running"] == "restore"


# ---------------------------------------------------------------- 수집기 — 가짜 키움으로 복원 한 바퀴
def _row(d, close, prev, high=None, amt=100):
    chg = round((close / prev - 1) * 100, 2)
    sg = lambda v: ("+" if v > 0 else "-" if v < 0 else "") + str(abs(v))                     # noqa: E731
    return {"date": d, "open_pric": sg(prev), "high_pric": "+%d" % (high or max(close, prev)), "low_pric": "+%d" % min(close, prev),
            "close_pric": "+%d" % close, "flu_rt": "%+.2f" % chg, "pred_rt": sg(close - prev), "amt_mn": str(amt),
            "ind": "-%d" % (amt // 5), "orgn": "+10", "frgn": "+5", "prm": "0", "crd_remn_rt": "1.0", "for_rt": "2.0"}


SPEC = {   # code: {날짜: (종가, 고가, 거래대금 백만원)} — 그 밖의 날은 1,000원 보합 · 1억
    "000010": {"20261209": (1250, 1300, 50000)},          # 12-09 장중 +30% · 500억 — 고름(테마 동반)
    "000020": {"20261209": (1120, 1120, 1000)},           # 같은 테마 +12%
    "000030": {"20261209": (1150, 1150, 1000)},           # 같은 테마 +15%
    "000040": {"20261203": (1200, 1250, 40000)},          # 12-03 — 관리종목이라 뺌
    "000050": {"20261207": (1300, 1300, 60000)},          # 12-07 — 지금은 거래정지지만 그날은 거래했다 — 고름
    "000060": {"20261209": (1220, 1220, 20000)},          # 장중 +22% 이나 200억 — 못 고름
}


def _rows_for(code, upto, spec=None, cal=None):
    spec, cal = SPEC if spec is None else spec, CAL if cal is None else cal
    out, prev, sp = [], 1000, spec.get(code, {})
    for d in sorted(x for x in cal if x <= upto and x >= sp.get("from", "")):     # from = 그날부터 거래(앞선 시세 없음)
        close, high, amt = sp.get(d, (1000, None, 100))
        out.append(_row(d, close, prev, high, amt))
        prev = close
    return out[::-1]


class _KW:
    """복원용 가짜 키움 — 종목 목록(회사 1,100곳 + 특별한 여섯) · 일별주가(한 쪽 20거래일 — 쪽 수 한도를 지킨다) · 테마 · 기본정보 ·
    일봉(base_dt 가 권리락 뒤면 그 앞 가격을 수정) · 업종 일봉. extra = {code: (시세 SPEC, 목록 칸)} · split = {code: (권리락일, 배수)} ·
    cur = {code: 지금 가격} · fail_once = {(api, 열쇠)} 처음 한 번 실패."""
    PAGE = 20

    def __init__(self, n=1100, fail=(), cal=None, extra=None, split=None, cur=None, fail_once=()):
        self.delay, self.calls, self.fail = 0.25, 0, set(fail)
        self.cal = sorted(CAL if cal is None else cal, reverse=True)
        self.spec = dict(SPEC, **{c: s for c, (s, _) in (extra or {}).items()})
        self.split, self.cur, self.fail_once, self.seen = dict(split or {}), dict(cur or {}), set(fail_once), []
        self.master = [{"code": c, "name": "특%s" % c, "marketName": "거래소" if c in ("000010", "000020", "000030") else "코스닥",
                        "state": "관리종목" if c == "000040" else ("거래정지|증거금100%" if c == "000050" else ""), "auditInfo": "투자경고" if c == "000050" else ""}
                       for c in SPEC]
        self.master += [dict({"code": c, "name": "특%s" % c, "marketName": "코스닥"}, **m) for c, (_, m) in (extra or {}).items()]
        self.master += [{"code": "1%05d" % i, "name": "보%d" % i, "marketName": "코스닥" if i % 2 else "거래소"} for i in range(n)]
        self.master += [{"code": "500001", "name": "KODEX 무엇", "marketName": "ETF"}]

    def _once(self, api_id, key):
        self.seen.append((api_id, key))
        if (api_id, key) in self.fail_once:
            self.fail_once.discard((api_id, key))
            raise RuntimeError("HTTP 500 %s %s" % (api_id, key))

    def page(self, api_id, path, body, ck=None, nk=None):
        self.calls += 1
        assert api_id == "ka10001"
        return type("R", (), {"body": {"cur_prc": self.cur.get(body["stk_cd"], "+2500"), "mac": "1000", "per": "10.0", "pbr": "2.00",
                                       "roe": "5.0", "eps": "125"}})()

    def pages(self, api_id, path, body, key, max_pages=10, stop=None):
        self.calls += 1
        if api_id == "ka10099":
            return [m for m in self.master if (m["marketName"] == "거래소" or m["marketName"] == "ETF") == (body["mrkt_tp"] == "0")]
        if api_id == "ka10086":
            code = body["stk_cd"].split("_")[0]
            if code == "005930":
                return [{"date": d} for d in self.cal if d <= body["qry_dt"]][:self.PAGE * max_pages]
            if code in self.fail:
                raise RuntimeError("HTTP 500")
            return _rows_for(code, body["qry_dt"], self.spec, self.cal)[:self.PAGE * max_pages]
        if api_id == "ka90001":
            self._once(api_id, body["stk_cd"])
            return [{"thema_grp_cd": "T1", "thema_nm": "테마하나", "flu_rt": "+1.00"}]
        if api_id == "ka90002":
            return [{"stk_cd": c + "_AL", "stk_nm": "특" + c} for c in ("000010", "000020", "000030", "999999")]
        if api_id == "ka10081":
            code, base = body["stk_cd"], body["base_dt"]
            eff, k = self.split.get(code, ("99999999", 1))
            rows = [{"dt": "20261210", "cur_prc": "9000", "high_pric": "9999", "low_pric": "8000"}]       # 그날 뒤 — 세지 않는다
            for d in self.cal:
                if d <= base:
                    close = self.spec.get(code, {}).get(d, (1000, None, 100))[0]
                    px = close / k if base >= eff > d else close                                         # 권리락 뒤 날짜로 물으면 그 앞을 수정
                    rows.append({"dt": d, "cur_prc": "%d" % px, "high_pric": "1300" if d == "20261209" else "1100", "low_pric": "700"})
            return rows
        if api_id == "ka20006":
            self._once(api_id, body["inds_cd"])
            return [{"dt": d, "cur_prc": "200000" if d != "20261209" else "202000"} for d in self.cal]
        raise AssertionError(api_id)


def _setup_out(tmp_path):
    out = str(tmp_path)
    TOOL.write_json(TOOL.rec_path("20261127", out), {"date": "20261127", "raw_at": "2026-11-27T20:20:00+09:00", "items": [], "made": "keep"})
    TOOL.write_json(TOOL.rec_path("20261208", out), {"date": "20261208", "raw_at": "2026-12-08T20:20:00+09:00", "items": [], "made": "keep"})
    for d in ("20261130", "20261202"):
        TOOL.write_json(TOOL.rec_path(d, out), {"date": d, "raw_at": "%s-%s-%sT20:20:00+09:00" % (d[:4], d[4:6], d[6:]), "items": [], "made": "keep"})
    TOOL.write_json(TOOL.rec_path("20261204", out), {"date": "20261204", "raw_at": "2026-12-04T21:16:00+09:00", "items": [], "made": "keep",
                                                     "errors": ["뉴스: Tech news 시간 초과(330초)"]})
    TOOL.write_json(TOOL.raw_path("20261204", out), {"v": G.VERSION, "date": "20261204", "prev_date": "20261203", "at": "2026-12-04T21:16:00+09:00",
                                                     "cands": [], "daily": {}, "hits": [], "excluded": [], "info": {}, "names": [], "themes": {},
                                                     "members": {}, "basic": {}, "market": {}, "errors": []})
    return out


def test_restore_rebuilds_missed_days(monkeypatch, tmp_path):
    out = _setup_out(tmp_path)
    monkeypatch.setattr(TOOL, "now", lambda: NOW)
    kw = _KW()
    built = TOOL.stage_restore(kw, out, no_news=True, no_dart=True, at=NOW)
    assert sorted(built) == ["20261203", "20261207", "20261209"] and kw.delay == 0.25          # 훑기 뒤 쉼 간격을 되돌린다 · 뉴스 끄면 12-04 뉴스 다시는 안 함
    assert os.path.exists(TOOL.closed_path("20261201", out)) and not os.path.exists(TOOL.closed_path("20261205", out))   # 평일 휴장만
    r9 = TOOL.read_json(TOOL.rec_path("20261209", out))
    assert r9["restored"]["scanned"] == 1106 and r9["source"] == "kiwoom" and TOOL.rec_final("20261209", out)
    assert [it["code"] for it in r9["items"]] == ["000010"] and r9["counts"]["cands"] == 1                  # 200억 · ETF 는 후보 아님
    it = r9["items"][0]
    assert it["chg"] == 25.0 and it["hi_chg"] == 30.0 and it["tv"] == 500e8 and it["market"] == "코스피"
    assert it["theme"]["strong"] and it["theme"]["others"] == 13.5 and it["why"]["main"] == "테마 동반"     # 999999(목록에 없음)는 빼고 센다
    assert it["mcap"] == 500e8 and it["fund"]["per"] == 5.0 and it["fund"]["pbr"] == 1.0                    # 지금 값 × 그날 종가 ÷ 지금 가격
    assert it["fund"]["hi250"] == 1300 and it["fund"]["lo250"] == 700                                        # 그날 뒤 봉은 안 센다
    k = r9["market"]["코스피"]
    assert k["flu_rt"] == 1.0 and k["rising"] == 3 and k["upl"] == 0 and r9["market"]["코스닥"]["rising"] == 1     # 000060 +22%
    r3 = TOOL.read_json(TOOL.rec_path("20261203", out))
    assert r3["items"] == [] and [(x["code"], x["why"]) for x in r3["excluded"]] == [("000040", "관리종목")]
    r7 = TOOL.read_json(TOOL.rec_path("20261207", out))
    assert [i["code"] for i in r7["items"]] == ["000050"] and not set(r7["items"][0]["tags"]) & {"거래정지", "투자경고"}
    assert r7["items"][0]["market"] == "코스닥" and r7["prev_date"] == "20261204"
    assert TOOL.read_json(TOOL.rec_path("20261208", out))["made"] == "keep"                                 # 확정 기록은 그대로
    r4 = TOOL.read_json(TOOL.rec_path("20261204", out))
    assert not r4.get("news_retry") and not r4.get("restored")              # --no-news 로는 뉴스 다시 받기를 하지 않는다(받은 척 · 한 번 써 버림 막기)
    idx = TOOL.stage_index(out)
    assert {d["date"]: d["restored"] for d in idx["days"]}["20261209"] is True and {d["date"]: d["restored"] for d in idx["days"]}["20261208"] is False
    assert TOOL.stage_restore(_KW(), out, no_news=True, no_dart=True, at=NOW) == []                         # 두 번째는 할 것 없다


def test_restore_with_news_reaches_back_to_that_day(monkeypatch, tmp_path):
    out = _setup_out(tmp_path)
    monkeypatch.setattr(TOOL, "now", lambda: NOW)
    calls = []

    def fake_tech(codes, tech_py, errs, days=5, pages=3, budget=240, win=None):
        calls.append(("kis", list(codes), days, pages, budget, win))
        return {c: [] for c in codes}, {c: c != "000050" for c in codes}                                    # 000050 은 그날까지 못 닿음

    def fake_nv(codes, prev, errs, nv=None, pages=3):
        calls.append(("nv", list(codes), prev, pages))
        return {c: [] for c in codes}, {c: False for c in codes}                                             # 네이버는 얕다
    monkeypatch.setattr(TOOL, "tech_news", fake_tech)
    monkeypatch.setattr(TOOL, "naver_news", fake_nv)
    import types
    monkeypatch.setitem(sys.modules, "설정", types.SimpleNamespace(dart_api_key=lambda: ""))                 # DART 는 부르지 않는다(키 없음 — 오류 칸에만)
    built = TOOL.stage_restore(_KW(), out, tech_py="x", no_news=False, no_dart=False, at=NOW)
    assert sorted(built) == ["20261203", "20261204", "20261207", "20261209"]                                 # 뉴스 · 공시를 켜면 12-04 뉴스도 다시
    k9 = next(c for c in calls if c[0] == "kis" and c[5] == ("20261208", "20261209"))
    assert k9[1] == ["000010"] and k9[2] >= (10 - 8) + 3 and k9[3] == TOOL.NEWS_BACK_PAGES and k9[4] == min(600, 60 + 20 * 1)
    assert ("nv", ["000010"], "20261208", TOOL.NV_BACK_PAGES) in calls                                       # 지난날은 네이버도 깊이
    assert TOOL.read_json(TOOL.rec_path("20261204", out))["news_retry"] == 1
    assert TOOL.read_json(TOOL.rec_path("20261209", out))["items"][0]["news_got"] is True
    it7 = TOOL.read_json(TOOL.rec_path("20261207", out))["items"][0]
    assert it7["news_got"] is False and it7["why"]["main"] == "수급"              # 한투 · 네이버 모두 그날까지 못 닿음 — '없음'이 아니라 '못 봄'


def test_kis_reach_needs_the_whole_window():
    lo, hi = "20261208153000", "20261209235959"
    base = {"at": "2026-12-10T07:00:00+09:00", "oldest": "2026120809000000001", "rows": []}
    assert TOOL._kis_reach(base, lo, hi)
    assert not TOOL._kis_reach(dict(base, at="2026-12-09T20:00:00+09:00"), lo, hi)                          # 그 시간이 끝나기 전에 받았다
    assert not TOOL._kis_reach(dict(base, oldest="2026120816000000001"), lo, hi)                             # 꼬리가 전날 15:30 앞까지 못 닿음
    assert TOOL._kis_reach(dict(base, oldest="2026120816000000001", complete=True), lo, hi)                  # 끝까지 받았다(그 앞 기사 없음)
    assert not TOOL._kis_reach(dict(base, oldest="2026120816000000001", complete=True, floor="20261209"), lo, hi)   # 하한이 그 뒤
    assert TOOL._kis_reach(dict(base, oldest=None, rows=[{"id": "2026120801000000009"}]), lo, hi)            # oldest 없으면 행 id
    assert not TOOL._kis_reach(dict(base, gaps=[["2026120912000000001", "2026120910000000001"]]), lo, hi)    # 그 사이가 비었다
    assert TOOL._kis_reach(dict(base, gaps=[["2026121009000000001", "2026121008000000001"]]), lo, hi)        # 빈 구간이 그 뒤
    assert not TOOL._kis_reach(None, lo, hi) and not TOOL._kis_reach({"at": "x"}, lo, hi)


def test_naver_reach_only_past_prev_or_list_end():
    import re as _re

    class _NV:
        def __init__(self, n, last="20261209", body=None):
            self.n, self.last, self.body = n, last, body

        def json(self, url):
            if self.body is not None:
                return self.body
            pg = int(_re.findall(r"\d+", url)[-1])
            if pg > self.n:
                return []
            d = self.last if pg == self.n else "20261209"
            return [{"items": [{"datetime": d + "1000", "title": "가", "officeName": "나"} for _ in range(TOOL.NV_NEWS_PAGE)]}]
    errs = []
    assert TOOL.naver_news(["000010"], "20261208", errs, nv=_NV(5), pages=3)[1] == {"000010": False}           # 쪽 한도 — 전날 앞을 못 봄
    assert TOOL.naver_news(["000010"], "20261208", errs, nv=_NV(2, last="20261205"), pages=3)[1] == {"000010": True}   # 전날보다 오래된 기사
    assert TOOL.naver_news(["000010"], "20261208", errs, nv=_NV(1), pages=3)[1] == {"000010": True}           # 목록 끝(빈 쪽)
    assert TOOL.naver_news(["000010"], "20261208", errs, nv=_NV(1, body={"error": "x"}), pages=3)[1] == {"000010": False} and errs


def test_today_and_future_never_marked_closed(monkeypatch, tmp_path):
    out = _setup_out(tmp_path)
    monkeypatch.setattr(TOOL, "now", lambda: NOW)
    assert TOOL.stage_restore(_KW(), out, dates=["20261210"], no_news=True, no_dart=True, at=NOW) == []
    assert not os.path.exists(TOOL.closed_path("20261210", out))                         # 아침 — 오늘 일별 행이 아직 없을 뿐(20:20 기록을 막지 않게)
    assert TOOL.stage_restore(_KW(), out, dates=["20261211"], no_news=True, no_dart=True, at=NOW) == []
    assert not os.path.exists(TOOL.closed_path("20261211", out))
    TOOL.stage_restore(_KW(), out, dates=["20261210"], no_news=True, no_dart=True, at=NOW.replace(hour=17))
    assert os.path.exists(TOOL.closed_path("20261210", out))                             # 장 마감 뒤에도 그날 행이 없으면 휴장


def _night_raw(date="20261209", **kw):
    return dict({"v": 4, "date": date, "prev_date": "20261208", "at": "2026-12-09T20:20:30+09:00", "cands": [], "hits": ["000010"],
                 "daily": {"000010": _rows_for("000010", date)[:3]}, "excluded": [],
                 "info": {"000010": {"name": "특000010", "marketName": "거래소", "state": "", "auditInfo": "투자경고"}},
                 "names": [], "themes": {}, "members": {}, "basic": {}, "market": {"코스피": {"flu_rt": "+1.00", "upl": "3"}}, "errors": []}, **kw)


def test_restore_keeps_the_nights_kiwoom_raw(monkeypatch, tmp_path):
    out = _setup_out(tmp_path)
    monkeypatch.setattr(TOOL, "now", lambda: NOW)
    TOOL.write_json(TOOL.raw_path("20261209", out), _night_raw())                       # 그날 밤 raw 는 받았고 기록만 못 썼다(build 중 전원 끔)
    tops = []

    class _Count(_KW):
        def pages(self, api_id, path, body, key, max_pages=10, stop=None):
            if api_id == "ka10086" and body["stk_cd"] != "005930_AL":
                tops.append(body["qry_dt"])
            return super().pages(api_id, path, body, key, max_pages, stop)
    assert sorted(TOOL.stage_restore(_Count(), out, no_news=True, no_dart=True, at=NOW)) == ["20261203", "20261207", "20261209"]
    assert set(tops) == {"20261207"}                                                     # 훑기는 12-07 까지만
    raw, rec = TOOL.read_json(TOOL.raw_path("20261209", out)), TOOL.read_json(TOOL.rec_path("20261209", out))
    assert raw["at"] == "2026-12-09T20:20:30+09:00" and not raw.get("restored") and raw["market"]["코스피"]["upl"] == "3"
    assert rec["raw_at"] == raw["at"] and not rec.get("restored") and TOOL.rec_final("20261209", out)
    # 손으로 그날을 골라도 키움 그날 밤 단면은 다시 훑지 않는다 — 네이버 raw 는 다시 훑는다(KRX 몫 거래대금이라 종목을 놓친다)
    tops.clear()
    assert TOOL.stage_restore(_Count(), out, dates=["20261209"], no_news=True, no_dart=True, at=NOW) == ["20261209"] and tops == []
    assert not TOOL.read_json(TOOL.raw_path("20261209", out)).get("restored")
    TOOL.write_json(TOOL.raw_path("20261209", out), _night_raw(source="naver"))
    assert TOOL.stage_restore(_Count(), out, dates=["20261209"], no_news=True, no_dart=True, at=NOW) == ["20261209"]
    assert TOOL.read_json(TOOL.raw_path("20261209", out))["restored"]
    try:                                                                                 # 마지막 방어 — 복원 raw 쓰기도 키움 단면을 덮지 않는다
        TOOL.write_json(TOOL.raw_path("20261209", out), _night_raw())
        TOOL._restore_raw(_KW(), "20261209", "20261208", {}, [], {}, [], {}, NOW, out)
    except SystemExit as e:
        assert "덮지 않는다" in str(e)
    else:
        raise AssertionError("그날 밤 키움 단면을 덮었다")


def test_failed_lookup_is_asked_again_next_day(monkeypatch, tmp_path):
    out = _setup_out(tmp_path)
    monkeypatch.setattr(TOOL, "now", lambda: NOW)
    kw = _KW(fail_once={("ka20006", "001"), ("ka90001", "000010")})
    TOOL.stage_restore(kw, out, no_news=True, no_dart=True, at=NOW)
    r9, r7 = TOOL.read_json(TOOL.raw_path("20261209", out)), TOOL.read_json(TOOL.raw_path("20261207", out))
    assert any(e.startswith("업종 일봉 001") for e in r9["errors"]) and r9["market"]["코스피"]["cur_prc"] is None
    assert any(e.startswith("테마 000010") for e in r9["errors"]) and r9["themes"]["000010"] == []
    assert r7["market"]["코스피"]["cur_prc"] == 200000 and not any(e.startswith("업종 일봉") for e in r7["errors"])   # 다음 날은 다시 묻는다
    assert kw.seen.count(("ka20006", "001")) == 2 and kw.seen.count(("ka20006", "101")) == 1                    # 받은 것은 한 번만


def test_restored_mcap_uses_adjusted_price_after_a_split(monkeypatch, tmp_path):
    out = _setup_out(tmp_path)
    monkeypatch.setattr(TOOL, "now", lambda: NOW)
    # 12-10 2:1 분할 — 주식 수 두 배, 지금 1,250원 · 시총 1,000억 → 12-09(종가 1,250 · 주식 수 절반) 시총 500억
    TOOL.stage_restore(_KW(split={"000010": ("20261210", 2)}, cur={"000010": "+1250"}), out, no_news=True, no_dart=True, at=NOW)
    it = TOOL.read_json(TOOL.rec_path("20261209", out))["items"][0]
    assert it["mcap"] == 500e8 and it["fund"]["per"] == 5.0 and it["close"] == 1250 and it["fund"]["hi250"] == 1300   # 실제 종가로 나누면 1,000억


def test_restored_limit_counts_skip_ipo_and_no_limit_days(monkeypatch, tmp_path):
    out = _setup_out(tmp_path)
    monkeypatch.setattr(TOOL, "now", lambda: NOW)
    extra = {"000070": ({"20261209": (1300, 1300, 100)}, {}),                                          # +30% — 상한으로 센다
             "000080": ({"20261209": (1300, 1300, 100)}, {"regDay": "20261209"}),                       # 상장 첫날(가격제한 없음)
             "000090": ({"from": "20261209", "20261209": (1300, 1300, 100)}, {}),                       # 앞선 시세 없음(재상장 · 긴 정지 뒤)
             "000100": ({"20261209": (600, 1000, 100)}, {"state": "정리매매"}),                         # −40% 정리매매
             "000110": ({"20261209": (1296, 1296, 100)}, {}),                                           # +29.6% 지만 상한가(1,300) 아래
             "000120": ({"20261208": (173, None, 100), "20261209": (224, 224, 100)}, {}),               # 173 → 224 = 상한가(+29.48%)
             "000130": ({"20261208": (163, None, 100), "20261209": (211, 211, 100)}, {}),               # 163 → 211 = 상한가(+29.45%)
             "000140": ({"20261208": (173, None, 100), "20261209": (122, None, 100)}, {})}              # 173 → 122 = 하한가(−29.48%)
    TOOL.stage_restore(_KW(extra=extra), out, no_news=True, no_dart=True, at=NOW)
    raw = TOOL.read_json(TOOL.raw_path("20261209", out))
    m = raw["market"]["코스닥"]
    # 가격제한 끝 = 000070 · 120 · 130 상한, 000140 하한. 등락률 ±29.5% 로 세면 상한 2(70 · 110) · 하한 0 — 두 규칙이 갈리게 골랐다(검토 2026-12-10)
    assert m["upl"] == 3 and m["lst"] == 1 and m["rising"] == 7 and raw["restored"]["rule"] == 2      # 오름(000060 · 70 · 80 · 90 · 110 · 120 · 130)은 그대로 센다


def test_long_gap_reads_two_pages_and_crosses_the_year(monkeypatch, tmp_path):
    out = str(tmp_path)
    days, d = [], dt.date(2026, 11, 2)
    while d <= dt.date(2027, 1, 4):
        s = d.strftime("%Y%m%d")
        if d.weekday() < 5 and s not in ("20261231", "20270101"):
            days.append(s)
        d += dt.timedelta(days=1)
    now = dt.datetime(2027, 1, 5, 7, 0, tzinfo=KST)
    monkeypatch.setattr(TOOL, "now", lambda: now)
    for s in days:                                                                       # 11-27 · 12-30 · 01-04 만 빠졌다
        if s >= "20261126" and s not in ("20261127", "20261230", "20270104"):
            _rec_file(out, s, "%s-%s-%sT20:20:00+09:00" % (s[:4], s[4:6], s[6:]))
    pages = []

    class _Count(_KW):
        def pages(self, api_id, path, body, key, max_pages=10, stop=None):
            if api_id == "ka10086" and body["stk_cd"] != "005930_AL":
                pages.append(max_pages)
            return super().pages(api_id, path, body, key, max_pages, stop)
    built = TOOL.stage_restore(_Count(cal=days), out, no_news=True, no_dart=True, at=now)
    assert sorted(built) == ["20261127", "20261230", "20270104"] and set(pages) == {2}            # 11-26 ~ 01-04 = 26거래일 → 두 쪽
    assert os.path.exists(TOOL.closed_path("20261231", out)) and os.path.exists(TOOL.closed_path("20270101", out))
    assert os.path.exists(os.path.join(out, "2027", "20270104.json")) and TOOL.read_json(TOOL.rec_path("20261230", out))["prev_date"] == "20261229"
    assert TOOL.read_json(TOOL.rec_path("20270104", out))["prev_date"] == "20261230"
    assert {"20261127", "20270104"} <= {x["date"] for x in TOOL.stage_index(out)["days"]}


def test_conflict_copies_are_not_days(monkeypatch, tmp_path):
    out = str(tmp_path)
    monkeypatch.setattr(SRV, "SURGE_DIR", out)
    _rec_file(out, "20261130", "2026-11-30T20:20:00+09:00")
    _rec_file(out, "20261208", "2026-12-08T20:20:00+09:00", news_retry=1, errors=["뉴스: x"])
    with open(os.path.join(out, "2026", "20261208 (1).json"), "w", encoding="utf-8") as fh:              # 드라이브 충돌 사본
        json.dump({"date": "20261208", "raw_at": "2026-12-08T20:20:00+09:00", "items": [], "errors": ["뉴스: x"]}, fh)
    assert TOOL.news_retry_days("20261130", "20261209", out) == [] and TOOL.first_day(out) == "20261130"
    assert [x["date"] for x in TOOL.stage_index(out)["days"]] == ["20261208", "20261130"]
    TOOL.write_json(TOOL.raw_path("20261207", out), {"date": "20261207", "info": {"000010": {"state": "관리종목"}}})
    TOOL.write_json(TOOL.raw_path("20261208", out), {"date": "20261208", "restored": {"at": "x"}, "info": {"000010": {}}})
    with open(os.path.join(out, "raw", "20261209 (1).json"), "w", encoding="utf-8") as fh:
        json.dump({"date": "20261209", "info": {"000010": {}}}, fh)
    assert TOOL.last_kiwoom_info(out)[0] == "20261207"                                    # 복원 raw · 충돌 사본은 상태를 빌리지 않는다


def _flow_raw(date="20261209", at="2026-12-09T20:20:00+09:00"):
    rows = _rows_for("000010", date)[:3]
    rows[0] = dict(rows[0], frgn="--3305", crd_remn_rt="0.00", for_rt="2.0")             # 그날 밤 값 — 외국계 장중 추정 · 신용 자리값 · 외인비 = 전날
    return dict(_night_raw(date, at=at), daily={"000010": rows}, info={"000010": {"name": "특000010", "marketName": "거래소", "state": "", "auditInfo": ""}})


def test_night_flows_wait_for_the_final_values(monkeypatch, tmp_path):
    out = str(tmp_path)
    monkeypatch.setattr(TOOL, "now", lambda: NOW)
    TOOL.write_json(TOOL.raw_path("20261209", out), _flow_raw())
    it = TOOL.stage_build("20261209", out, no_news=True, no_dart=True)["items"][0]
    assert it["credit"] is None and it["for_hold"] is None and it["flows"]["외국계"] is None and it["flows"]["개인"] == -10000e6

    class _Fin(_KW):
        def pages(self, api_id, path, body, key, max_pages=10, stop=None):
            if api_id == "ka10086" and body["stk_cd"] == "000010_AL":
                rows = _rows_for("000010", body["qry_dt"])
                rows[0] = dict(rows[0], frgn="+20322", crd_remn_rt="1.45", for_rt="+6.59")
                return rows[:self.PAGE * max_pages]
            return super().pages(api_id, path, body, key, max_pages, stop)
    TOOL.stage_after(_Fin(), "20261210", out, no_dart=True, at=NOW)                      # 다음 날 07:00 — 신용잔고율이 아직일 수 있다
    assert not TOOL.read_json(TOOL.rec_path("20261209", out))["items"][0].get("fin")
    TOOL.stage_after(_Fin(), "20261210", out, no_dart=True, at=NOW.replace(hour=8, minute=5))
    it = TOOL.read_json(TOOL.rec_path("20261209", out))["items"][0]
    assert it["fin"] == "20261210" and it["credit"] == 1.45 and it["for_hold"] == 6.59 and it["flows"]["외국계"] == 20322e6
    assert it["flows"]["개인"] == -10000e6 and it["why"]["main"]                                        # 확정과 같던 칸은 그대로
    rec = TOOL.read_json(TOOL.rec_path("20261209", out))
    rec["items"][0]["flow_tv"] = 123e8                                                                  # 네이버 길이었다면 붙는 통합 거래대금
    TOOL.write_json(TOOL.rec_path("20261209", out), rec)
    it2 = TOOL.stage_build("20261209", out, no_news=True, no_dart=True)["items"][0]                    # 다시 build 해도 확정 수급을 지킨다
    assert it2["credit"] == 1.45 and it2["fin"] == "20261210" and it2["flows"]["외국계"] == 20322e6 and it2["flow_tv"] == 123e8
    assert not TOOL.fin_ready("20261209", "20261210", NOW) and TOOL.fin_ready("20261208", "20261210", NOW)
    assert not TOOL.fin_ready("20261210", "20261210", NOW.replace(hour=23))
    TOOL.write_json(TOOL.raw_path("20261209", out), _flow_raw(at="2026-12-10T07:30:00+09:00"))   # 다음 날 08:00 전에 받은 raw — 아직 임시
    it3 = TOOL.stage_build("20261209", out, no_news=True, no_dart=True)["items"][0]
    assert it3["credit"] == 1.45 and it3["flows"]["외국계"] == 20322e6 and it3["fin"] == "20261210"   # 비우고, 채운 확정값을 지킨다
    TOOL.write_json(TOOL.raw_path("20261209", out), _flow_raw(at="2026-12-10T08:30:00+09:00"))   # 08:00 뒤 받은 raw — 그 값이 확정
    it4 = TOOL.stage_build("20261209", out, no_news=True, no_dart=True)["items"][0]
    assert it4["credit"] == 0.0 and it4["flows"]["외국계"] == -3305e6 and not it4.get("fin")


def test_restore_stamps_scan_start_so_a_scan_past_0800_still_waits(monkeypatch, tmp_path):
    """07:50 에 시작해 08:10 에 끝난 훑기 — 받은 때는 07:50(그날 밤 값이 섞였을 수 있다). 끝난 때로 적으면 임시 수급이 확정으로 굳었다."""
    out = _setup_out(tmp_path)
    clock = [NOW.replace(hour=7, minute=50)]
    monkeypatch.setattr(TOOL, "now", lambda: clock[0])
    real = TOOL._scan

    def scan(*a, **k):
        r = real(*a, **k)
        clock[0] = NOW.replace(hour=8, minute=10)
        return r
    monkeypatch.setattr(TOOL, "_scan", scan)
    TOOL.stage_restore(_KW(), out, no_news=True, no_dart=True, at=clock[0])
    raw = TOOL.read_json(TOOL.raw_path("20261209", out))
    assert raw["at"].startswith("2026-12-10T07:50") and raw["restored"]["rule"] == TOOL.RESTORE_RULE == 2
    rec = TOOL.read_json(TOOL.rec_path("20261209", out))
    assert TOOL.night_raw(rec) and rec["items"]
    assert all(it["credit"] is None and it["flows"]["외국계"] is None and not it.get("fin") for it in rec["items"])
    assert not TOOL.night_raw(TOOL.read_json(TOOL.rec_path("20261207", out)))                         # 12-07 은 사흘 뒤 받았다 — 확정
    TOOL.stage_after(_KW(), "20261210", out, no_dart=True, at=clock[0])                                 # 08:10 — 확정값으로 채운다
    rec = TOOL.read_json(TOOL.rec_path("20261209", out))
    assert all(it.get("fin") == "20261210" and it["credit"] == 1.0 and it["flows"]["외국계"] == 5e6 for it in rec["items"])


def test_scan_failure_still_builds_kept_days(monkeypatch, tmp_path):
    out = _setup_out(tmp_path)
    monkeypatch.setattr(TOOL, "now", lambda: NOW)
    TOOL.write_json(TOOL.raw_path("20261209", out), _night_raw())                       # 12-09 는 그날 밤 raw 가 있다(build 만 하면 된다)
    for err in (SystemExit("일별주가가 연달아 실패"), RuntimeError("HTTP 500")):
        def boom(*a, **k):
            raise err
        monkeypatch.setattr(TOOL, "_scan", boom)
        try:
            TOOL.stage_restore(_KW(), out, no_news=True, no_dart=True, at=NOW)
        except SystemExit as e:
            assert "훑기(20261203, 20261207)" in str(e) and str(err) in str(e)
            assert str(e).startswith("복원 2일 실패")                                       # 실패 글 수(1)가 아니라 못 만든 날 수
        else:
            raise AssertionError("훑기가 실패했는데 성공으로 끝났다")
        assert TOOL.rec_final("20261209", out) and not os.path.exists(TOOL.rec_path("20261207", out))   # 남은 raw 로 만든 날은 굳힌다


def test_why_tells_skipped_from_missing():
    """--no-news · --no-dart 로 만든 기록(None)은 '근거 없음'도 '못 받음'도 아니다 — 보지 않은 것."""
    assert "뉴스 를 받지 않고 만든 기록" in G.why({"news_got": None, "dart_got": True})["line"]
    assert "공시 · 뉴스 를 받지 않고" in G.why({"news_got": None, "dart_got": None})["line"]
    assert "받지 못했다" in G.why({"news_got": False, "dart_got": None})["line"]                       # 못 받은 것이 먼저
    assert "받지" not in G.why({"news_got": True, "dart_got": True})["line"] and "받지" not in G.why({})["line"]   # 옛 기록(칸 없음)


def test_limit_prices_follow_krx_ticks():
    assert TOOL.limit_prices(173) == (224, 122)                    # 200원 밑 — 상한가가 +29.48%
    assert TOOL.limit_prices(10000) == (13000, 7000)
    assert TOOL.limit_prices(1601) == (2080, 1121)                 # 상한가가 윗 가격대(호가 5원)로 넘어가면 그 단위로 내린다
    assert TOOL.limit_prices(2105) == (2735, 1475)
    assert TOOL.limit_prices(20003) == (26000, 14010)              # 기준가가 격자 밖 — 하한가는 올린다
    assert TOOL.limit_prices(None) == (None, None) == TOOL.limit_prices(0) == TOOL.limit_prices("x")
    assert TOOL.at_limit({"base": 173, "close": 224, "chg": 29.48}) == 1              # 등락률 ±29.5% 로는 놓쳤다
    assert TOOL.at_limit({"base": 10000, "close": 12960, "chg": 29.6}) == 0           # 등락률로는 상한으로 셌다
    assert TOOL.at_limit({"base": 2105, "close": 1475, "chg": -29.93}) == -1
    assert TOOL.at_limit({"base": None, "close": 1300, "chg": 30.0}) == 1 and TOOL.at_limit({"close": None, "chg": None}) == 0


def test_naver_record_flows_measured_against_kiwoom_trading_value():
    rows = [_row("20261209", 1300, 1000, amt=20000), _row("20261208", 1000, 1000)]                    # 통합 거래대금 200억
    rows[0]["ind"] = "-1500"                                                                            # 개인 순매도 15억
    blank = {"code": "000010", "chg": 30.0, "tv": 100e8, "flows": {"개인": None, "기관": None, "외국계": None, "프로그램": None}}
    a, b = json.loads(json.dumps(blank)), json.loads(json.dumps(blank))
    assert TOOL.fin_fill(a, rows, "20261209", "20261210") and TOOL.fin_fill(b, rows, "20261209", "20261210", "naver")
    assert "flow_tv" not in a and b["flow_tv"] == 200e8 and b["flows"]["개인"] == -15e8 and b["tv"] == 100e8
    assert "수급" in a["why"]["tags"] and "수급" not in b["why"]["tags"]           # KRX 몫 100억에 통합 수급 15억을 대면 15% 로 부푼다(실제 7.5%)


def test_after_fills_naver_record_against_kiwoom_trading_value(monkeypatch, tmp_path):
    """네이버 길(그날 밤 키움 실패) 기록은 거래대금이 KRX 몫뿐이고 수급이 비었다 — 다음 날 after 가 키움 통합 수급과 그 밑(flow_tv)을 같이 채운다.
    stage_after 가 기록의 source 를 fin_fill 에 넘기지 않으면 flow_tv 가 안 붙어 KRX 몫에 통합 수급을 대게 된다(검토 2026-12-10)."""
    out = str(tmp_path)
    monkeypatch.setattr(TOOL, "now", lambda: NOW)
    raw = dict(_flow_raw(at="2026-12-09T21:38:00+09:00"), source="naver")
    raw["daily"]["000010"][0].update(amt_mn="35000", ind=None, orgn=None, frgn=None, prm=None, crd_remn_rt=None, for_rt=None)   # KRX 몫 350억 · 수급 없음
    TOOL.write_json(TOOL.raw_path("20261209", out), raw)
    it = TOOL.stage_build("20261209", out, no_news=True, no_dart=True)["items"][0]
    assert it["tv"] == 350e8 and it["flows"]["개인"] is None and "flow_tv" not in it

    class _Fin(_KW):
        def pages(self, api_id, path, body, key, max_pages=10, stop=None):
            if api_id == "ka10086" and body["stk_cd"] == "000010_AL":
                rows = _rows_for("000010", body["qry_dt"])
                rows[0] = dict(rows[0], ind="-4000")                                         # 통합 거래대금 500억 · 개인 순매도 40억
                return rows[:self.PAGE * max_pages]
            return super().pages(api_id, path, body, key, max_pages, stop)
    TOOL.stage_after(_Fin(), "20261210", out, no_dart=True, at=NOW.replace(hour=8, minute=5))
    rec = TOOL.read_json(TOOL.rec_path("20261209", out))
    it = rec["items"][0]
    assert rec["source"] == "naver" and it["fin"] == "20261210" and it["flows"]["개인"] == -40e8
    assert it["flow_tv"] == 500e8 and it["tv"] == 350e8                                     # 기록의 거래대금(KRX 몫)은 그대로
    assert "수급" not in it["why"]["tags"]                         # 40억 ÷ 500억 = 8% — KRX 몫 350억에 대면 11% 로 부풀어 '수급'이 붙는다


# ---------------------------------------------------------------- 화면(node) — 띠 문구 · 상태 보기
_SG_JS = r"""
const fs = require('fs');
const [, , htmlPath, mode, viewPath] = process.argv;
const src = fs.readFileSync(htmlPath, 'utf8');
function grab(name, kw) {
  const i = src.indexOf((kw || 'function ') + name + '(');
  if (i < 0) throw new Error('no ' + name);
  let depth = 0;
  for (let k = src.indexOf('{', i); k < src.length; k++) {
    if (src[k] === '{') depth++;
    else if (src[k] === '}' && --depth === 0) return src.slice(i, k + 1);
  }
  throw new Error('unbalanced ' + name);
}
class N {
  constructor(tag) { this.tag = tag; this.children = []; this.className = ''; this._t = ''; this.title = ''; this.parent = null; this.root = false; this.classList = { toggle() {}, add() {} }; }
  get isConnected() { let n = this; while (n) { if (n.root) return true; n = n.parent; } return false; }
  set textContent(v) { this._t = String(v); this.children.forEach(c => c.parent = null); this.children = []; }
  get textContent() { return this._t + this.children.map(c => c.textContent).join(''); }
  appendChild(c) { c.parent = this; this.children.push(c); return c; }
  append(...cs) { cs.forEach(c => this.appendChild(c)); }
  set innerHTML(v) { this._t = ''; this.children.forEach(c => c.parent = null); this.children = []; }
  querySelector(s) { const f = n => { for (const c of n.children) { if (c.tag === s) return c; const r = f(c); if (r) return r; } return null; }; return f(this) || this.appendChild(new N(s)); }
}
global.document = { createElement: t => new N(t), fullscreenElement: null };
const el = (t, c, x) => { const n = document.createElement(t); if (c) n.className = c; if (x !== undefined) n.textContent = x; return n; };
const dDate = s => s ? String(s).slice(0, 4) + '-' + String(s).slice(4, 6) + '-' + String(s).slice(6, 8) : '';
function frDot(t) { return t ? dDate(t).slice(2).replace(/-/g, '.') : '—'; }
const S = { tab: 'surge', sgDate: '' };
const stub = () => el('div', 'stub');
const sgSub = () => '', sgDays = stub, sgErrors = stub, sgDay = stub, sgSources = stub;
const walk = (n, f) => { f(n); n.children.forEach(c => walk(c, f)); };
const flush = async k => { for (let i = 0; i < k; i++) await new Promise(r => setImmediate(r)); };
if (mode === 'plate') {
  const sgPoll = () => {};
  eval(['sgRunName', 'sgNight', 'sgRestWhen', 'sgPlate'].map(n => grab(n)).join('\n') + '\nglobal.__sgPlate=sgPlate;');
  const plate = el('section', 'plate'); plate.root = true;
  __sgPlate(plate, JSON.parse(fs.readFileSync(viewPath, 'utf8')), el('div'));
  const banners = [], b3 = [];
  walk(plate, n => { if (/\bfrRun\b/.test(n.className)) banners.push(n.textContent); if (n.tag === 'button' && n._t.startsWith('빠진 날 채우기')) b3.push(n.title); });
  console.log(JSON.stringify({ banners, b3: b3[0] || null }));
} else {
  const timers = []; global.setTimeout = fn => { timers.push(fn); return timers.length; };
  let server = 'up-running';
  const started = new Date(Date.now() - 12 * 60000).toISOString();
  const full = () => ({ index: { days: [{ date: '20261208' }] }, day: null, run: { running: server === 'up-running' ? 'restore' : null, started, mode: 'restore' },
    missing: ['20261209'], due: false, readonly: false, busy: server === 'up-busy' ? { stage: 'restore', at: started } : null,
    at: ['20:20', '21:40'], ready: '20:10', last: '23:30', today: '20261210', py_ok: true, rest_next: '2026-12-10T12:00' });
  global.fetch = async url => {
    if (server === 'down') throw new TypeError('Failed to fetch');
    const body = /lite=1/.test(url) ? { lite: true, run: full().run, busy: full().busy } : full();
    return { ok: true, status: 200, json: async () => body };
  };
  eval(['sgRunName', 'sgNight', 'sgRestWhen', 'sgPlate', 'sgPoll'].map(n => grab(n)).join('\n') + '\n' + grab('viewSurge', 'async function ') + '\nglobal.__viewSurge=viewSurge;');
  const root = new N('panes'); root.root = true;
  const steps = [], snap = () => steps.push({ text: root.textContent.replace(/\s+/g, ' '), timers: timers.length });
  (async () => {
    await __viewSurge(root, false); await flush(10); snap();                     // 복원 도는 중
    for (const st of ['up-running', 'down', 'up-busy', 'up-idle']) {           // 한 번 더 봄 → 뷰어 재시작(끊김) → 손으로 띄운 수집이 잠금을 쥠 → 끝
      server = st; const t = timers.shift(); if (t) t(); await flush(12); snap();
    }
    console.log(JSON.stringify(steps));
  })();
}
"""


def _sg_node(tmp_path, mode, view=None):
    node = shutil.which("node")
    if not node:
        pytest.skip("node 없음 — 화면 시험은 건너뜀")
    js = tmp_path / "sg_screen.js"
    js.write_text(_SG_JS, encoding="utf-8")
    args = [node, str(js), os.path.join(BASE, "웹", "index.html"), mode]
    if view is not None:
        vp = tmp_path / "sg_view.json"
        vp.write_text(json.dumps(view, ensure_ascii=False), encoding="utf-8")
        args.append(str(vp))
    r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_screen_banners_tell_one_restore_time(tmp_path):
    """23:30 뒤 오늘 기록이 없고 마지막 복원이 실패해 쉬는 중 — 실패 띠 · 오늘 줄 · 빠진 날 줄이 같은 때를 말한다(오늘 줄만 '한 시간 안'이라 했다)."""
    base = {"index": {"days": [{"date": "20261208"}]}, "day": None, "missing": ["20261209", "20261210"], "due": True, "today_rec": False,
            "auto_left": False, "readonly": False, "busy": None, "at": ["20:20", "21:40"], "ready": "20:10", "last": "23:30", "today": "20261210",
            "py_ok": True, "rest_next": "2026-12-11T00:35", "rest_wait": 3, "back": 40, "rest_every": 60, "log": [],
            "run": {"mode": "restore", "at": "2026-12-10T22:40:00", "rc": 1, "failed": True}}
    r = _sg_node(tmp_path, "plate", dict(base, rest_retry="2026-12-11T01:40"))
    due = [b for b in r["banners"] if "자동 기록 시간이 지났다" in b]
    assert due and "12-11 01:40 뒤 다시" in due[0] and not any("한 시간 안" in b for b in r["banners"])
    assert sum("01:40" in b for b in r["banners"]) == 3
    assert "그날 확정값" not in r["b3"] and "08:00 전" in r["b3"]                       # 08:00 전 훑기는 외국계 · 신용 · 외인비가 아직 임시
    r = _sg_node(tmp_path, "plate", dict(base, rest_retry=None, run={}))
    assert sum("다음에 볼 때 12-11 00:35" in b for b in r["banners"]) == 2 and not any("복원이 실패" in b or "실행이 실패" in b for b in r["banners"])


def test_screen_keeps_watching_through_a_viewer_restart(tmp_path):
    """복원(17~35분)이 도는 사이 뷰어를 다시 켜면 상태 보기 한 번이 실패한다 — 끝난 줄 알고 다시 그리면 '불러오지 못했다'로 멈췄다(검토 2026-12-10)."""
    steps = _sg_node(tmp_path, "poll")
    assert [s["timers"] for s in steps] == [1, 1, 1, 1, 0]
    assert "빠진 날 채우는 중" in steps[0]["text"] and "12분째" in steps[1]["text"]
    assert "연결이 끊겼다" in steps[2]["text"] and "불러오지 못했다" not in steps[2]["text"]
    assert "다른 수집(빠진 날 채우는) 중" in steps[3]["text"]
    assert "채우는 중" not in steps[4]["text"] and "다른 수집" not in steps[4]["text"] and "빠진 날 1일" in steps[4]["text"]


def test_one_collector_at_a_time(monkeypatch, tmp_path):
    out = str(tmp_path / "j")
    monkeypatch.setattr(TOOL, "LOCK_WAIT", 0.3)
    monkeypatch.setattr(SRV, "SURGE_DIR", out)
    monkeypatch.setattr(SRV, "SURGE", {"running": None, "mode": None, "at": None, "rc": None, "py": None, "secs": None, "error": None, "pending": None})
    assert TOOL.lock_paths(out) == SRV._surge_lock_paths() and SRV._surge_busy() is None          # 서버와 같은 길
    a = TOOL.RunLock(out)
    assert a.acquire(wait=0, stage="restore")
    assert not TOOL.RunLock(out).acquire(wait=0.3)
    h = SRV._surge_busy()
    assert h["stage"] == "restore" and h["pid"] == os.getpid()
    assert TOOL.main(["--stage", "index", "--out", out]) == TOOL.LOCKED
    _rec_file(out, "20261208", "2026-12-08T20:20:00+09:00")                               # 12-09 빠짐
    ran = []
    monkeypatch.setattr(SRV, "_surge_run", lambda mode: ran.append(mode) or True)
    n = NOW.replace(tzinfo=None)
    assert SRV._surge_restore_tick(n) == SRV.SURGE_REST_EVERY and ran == []               # 다른 수집기가 쥐었으면 띄우지 않는다
    assert SRV.surge_kick("restore") is False and SRV.surge_view()["busy"]["stage"] == "restore"
    a.release()
    assert SRV._surge_busy() is None and TOOL.main(["--stage", "index", "--out", out]) == 0
    monkeypatch.setattr(SRV, "_surge_run", lambda mode: ran.append(mode) or SRV.SURGE.update(rc=SRV.SURGE_LOCKED, at="x", error=None) or True)
    assert SRV._surge_restore_tick(n) == SRV.SURGE_REST_EVERY and ran == ["restore"]      # 겨우 겹쳐 코드 3 이어도 실패가 아니다
    v = SRV.surge_view()
    assert v["run"]["failed"] is False and v["busy"] is None and v["rest_wait"] == 3


def test_restore_runs_with_longer_timeout(monkeypatch, tmp_path):
    py = tmp_path / "py.exe"
    py.write_text("", encoding="utf-8")
    monkeypatch.setattr(SRV, "_surge_py", lambda: str(py))
    monkeypatch.setattr(SRV, "_surge_busy", lambda: None)
    monkeypatch.setattr(SRV, "SURGE_DIR", str(tmp_path))
    monkeypatch.setattr(SRV, "SURGE", {"running": None, "mode": None, "at": None, "rc": None, "py": None, "secs": None, "error": None, "pending": None})
    seen = []
    monkeypatch.setattr(SRV.subprocess, "run", lambda cmd, **kw: seen.append(kw.get("timeout")) or type("P", (), {"returncode": 0})())
    assert SRV._surge_run("restore") and SRV._surge_run("after")
    assert seen == [SRV.SURGE_REST_TIMEOUT, 2 * 3600]


def test_restore_soft_deadline_leaves_days_for_next_turn(monkeypatch, tmp_path):
    out = _setup_out(tmp_path)
    monkeypatch.setattr(TOOL, "now", lambda: NOW)
    assert TOOL.stage_restore(_KW(), out, no_news=True, no_dart=True, at=NOW, soft=-1) == []        # 훑고 raw 는 남겼으나 build 는 다음에
    assert all(os.path.exists(TOOL.raw_path(d, out)) for d in ("20261203", "20261207", "20261209"))
    assert not TOOL.rec_final("20261209", out)
    tops = []

    class _Count(_KW):
        def pages(self, api_id, path, body, key, max_pages=10, stop=None):
            if api_id == "ka10086" and body["stk_cd"] != "005930_AL":
                tops.append(body["qry_dt"])
            return super().pages(api_id, path, body, key, max_pages, stop)
    assert sorted(TOOL.stage_restore(_Count(), out, no_news=True, no_dart=True, at=NOW)) == ["20261203", "20261207", "20261209"]
    assert tops == [] and TOOL.read_json(TOOL.rec_path("20261209", out))["restored"]          # 다음 차례는 훑지 않고 build 만


def test_restore_one_page_when_only_yesterday(monkeypatch, tmp_path):
    out = _setup_out(tmp_path)
    for d in ("20261203", "20261207"):
        TOOL.write_json(TOOL.rec_path(d, out), {"date": d, "raw_at": "%s-%s-%sT20:20:00+09:00" % (d[:4], d[4:6], d[6:]), "items": []})
    rec = TOOL.read_json(TOOL.rec_path("20261204", out))
    rec["news_retry"] = 1
    TOOL.write_json(TOOL.rec_path("20261204", out), rec)
    monkeypatch.setattr(TOOL, "now", lambda: NOW)
    pages = []

    class _Count(_KW):
        def pages(self, api_id, path, body, key, max_pages=10, stop=None):
            if api_id == "ka10086" and body["stk_cd"] != "005930_AL":
                pages.append(max_pages)
            return super().pages(api_id, path, body, key, max_pages, stop)
    assert TOOL.stage_restore(_Count(), out, no_news=True, no_dart=True, at=NOW) == ["20261209"]
    assert set(pages) == {1}                                                                                 # 어제 하루 + 전날 = 한 쪽


def test_restore_refuses_when_scan_fails_too_much(monkeypatch, tmp_path):
    out = _setup_out(tmp_path)
    monkeypatch.setattr(TOOL, "now", lambda: NOW)
    bad = {"1%05d" % i for i in range(0, 1100, 50)}                                                          # 22곳(띄엄띄엄) > 1% · 5곳
    try:
        TOOL.stage_restore(_KW(fail=bad), out, no_news=True, no_dart=True, at=NOW)
    except SystemExit as e:
        assert "일별주가 22종목 실패" in str(e)
    else:
        raise AssertionError("훑기가 많이 실패했는데 그날들을 굳혔다")
    assert not os.path.exists(TOOL.rec_path("20261209", out)) and not os.path.exists(TOOL.raw_path("20261209", out))
    few = {"100050", "100700"}                                                                               # 2곳 — 적으면 쓰고 오류 칸에 남긴다
    TOOL.stage_restore(_KW(fail=few), out, no_news=True, no_dart=True, at=NOW)
    r = TOOL.read_json(TOOL.rec_path("20261209", out))
    assert r["errors"][0].startswith("복원 훑기 — 일별주가 2종목 실패") and r["restored"]["failed"] == 2


def test_manual_date_and_main_wiring(monkeypatch, tmp_path):
    out = _setup_out(tmp_path)
    monkeypatch.setattr(TOOL, "now", lambda: NOW)
    assert TOOL.stage_restore(_KW(), out, dates=["20261205"], no_news=True, no_dart=True, at=NOW) == []     # 토요일 — 거래일 아님
    assert TOOL.stage_restore(_KW(), out, dates=["20261208"], no_news=True, no_dart=True, at=NOW) == ["20261208"]   # 수동이면 확정이어도 다시
    assert TOOL.read_json(TOOL.rec_path("20261208", out))["restored"]
    monkeypatch.setattr(TOOL, "KW", lambda: _KW())
    monkeypatch.setattr(TOOL, "stage_after", lambda kw, today, out_, no_dart=False, at=None: (0, []))
    rc = TOOL.main(["surge", "restore", "--stage", "restore", "--source", "auto", "--out", out, "--no-news", "--no-dart"])
    idx = TOOL.read_json(os.path.join(out, "index.json"))
    assert rc == 0 and {"20261203", "20261207", "20261209"} <= {d["date"] for d in idx["days"]}
