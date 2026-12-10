# -*- coding: utf-8 -*-
"""급등 일지 복원(2026-12-10) — 놓친 날을 일별 시세로 다시 만들기 · 서버가 빠진 날을 찾아 저절로 띄우기. 합성 자료만(키움 · DART · 뉴스 호출 없음)."""
import datetime as dt
import json
import os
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


def test_restore_tick_runs_only_when_needed(monkeypatch, tmp_path):
    out = str(tmp_path)
    monkeypatch.setattr(SRV, "SURGE_DIR", out)
    monkeypatch.setattr(SRV, "SURGE", {"running": None, "mode": None, "at": None, "rc": None, "py": None, "secs": None, "error": None, "pending": None})
    ran = []

    def fake_run(mode, rc=0):
        ran.append(mode)
        SRV.SURGE.update(rc=rc, error=None)
        return True
    monkeypatch.setattr(SRV, "_surge_run", fake_run)
    n = NOW.replace(tzinfo=None)
    assert SRV._surge_restore_tick(n) == SRV.SURGE_REST_EVERY and ran == []                           # 일지 없음 — 할 것 없다
    _rec_file(out, "20261208", "2026-12-08T20:20:00+09:00")
    assert SRV._surge_restore_tick(n) == SRV.SURGE_REST_EVERY and ran == ["restore"]                  # 12-09 빠짐
    monkeypatch.setattr(SRV, "_surge_run", lambda mode: fake_run(mode, rc=1))
    assert SRV._surge_restore_tick(n) == SRV.SURGE_REST_WAIT                                          # 실패 — 세 시간 뒤
    SRV.SURGE["running"] = "all"
    assert SRV._surge_restore_tick(n) == SRV.SURGE_REST_EVERY and ran == ["restore", "restore"]       # 실행기가 바쁘면 다음에
    SRV.SURGE["running"] = None
    assert SRV._surge_restore_tick(dt.datetime(2026, 12, 10, 19, 30)) == SRV.SURGE_REST_EVERY and len(ran) == 2   # 그날 기록 때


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
             "000100": ({"20261209": (600, 1000, 100)}, {"state": "정리매매"})}                          # −40% 정리매매
    TOOL.stage_restore(_KW(extra=extra), out, no_news=True, no_dart=True, at=NOW)
    m = TOOL.read_json(TOOL.raw_path("20261209", out))["market"]["코스닥"]
    assert m["upl"] == 1 and m["lst"] == 0 and m["rising"] == 4                                        # 오름(000060 · 70 · 80 · 90)은 그대로 센다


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
    it2 = TOOL.stage_build("20261209", out, no_news=True, no_dart=True)["items"][0]                    # 다시 build 해도 확정 수급을 지킨다
    assert it2["credit"] == 1.45 and it2["fin"] == "20261210" and it2["flows"]["외국계"] == 20322e6
    assert not TOOL.fin_ready("20261209", "20261210", NOW) and TOOL.fin_ready("20261208", "20261210", NOW)
    assert not TOOL.fin_ready("20261210", "20261210", NOW.replace(hour=23))
    TOOL.write_json(TOOL.raw_path("20261209", out), _flow_raw(at="2026-12-10T07:30:00+09:00"))   # 나중에 받은 raw — 비우지 않는다
    it3 = TOOL.stage_build("20261209", out, no_news=True, no_dart=True)["items"][0]
    assert it3["credit"] == 0.0 and it3["flows"]["외국계"] == -3305e6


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
