# -*- coding: utf-8 -*-
"""급등 일지 복원(2026-12-10) — 놓친 날을 일별 시세로 다시 만들기 · 서버가 빠진 날을 찾아 저절로 띄우기. 합성 자료만(키움 · DART · 뉴스 호출 없음)."""
import datetime as dt
import json
import os
import sys
import importlib.util as ilu

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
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


def _rows_for(code, upto):
    out, prev = [], 1000
    for d in sorted(x for x in CAL if x <= upto):
        close, high, amt = SPEC.get(code, {}).get(d, (1000, None, 100))
        out.append(_row(d, close, prev, high, amt))
        prev = close
    return out[::-1]


class _KW:
    """복원용 가짜 키움 — 종목 목록(회사 1,100곳 + 특별한 여섯) · 일별주가 · 테마 · 기본정보 · 일봉 · 업종 일봉."""
    def __init__(self, n=1100, fail=()):
        self.delay, self.calls, self.fail = 0.25, 0, set(fail)
        self.master = [{"code": c, "name": "특%s" % c, "marketName": "거래소" if c in ("000010", "000020", "000030") else "코스닥",
                        "state": "관리종목" if c == "000040" else ("거래정지|증거금100%" if c == "000050" else ""), "auditInfo": "투자경고" if c == "000050" else ""}
                       for c in SPEC]
        self.master += [{"code": "1%05d" % i, "name": "보%d" % i, "marketName": "코스닥" if i % 2 else "거래소"} for i in range(n)]
        self.master += [{"code": "500001", "name": "KODEX 무엇", "marketName": "ETF"}]

    def page(self, api_id, path, body, ck=None, nk=None):
        self.calls += 1
        assert api_id == "ka10001"
        return type("R", (), {"body": {"cur_prc": "+2500", "mac": "1000", "per": "10.0", "pbr": "2.00", "roe": "5.0", "eps": "125"}})()

    def pages(self, api_id, path, body, key, max_pages=10, stop=None):
        self.calls += 1
        if api_id == "ka10099":
            return [m for m in self.master if (m["marketName"] == "거래소" or m["marketName"] == "ETF") == (body["mrkt_tp"] == "0")]
        if api_id == "ka10086":
            code = body["stk_cd"].split("_")[0]
            if code == "005930":
                return [{"date": d} for d in CAL if d <= body["qry_dt"]]
            if code in self.fail:
                raise RuntimeError("HTTP 500")
            return _rows_for(code, body["qry_dt"])
        if api_id == "ka90001":
            return [{"thema_grp_cd": "T1", "thema_nm": "테마하나", "flu_rt": "+1.00"}]
        if api_id == "ka90002":
            return [{"stk_cd": c + "_AL", "stk_nm": "특" + c} for c in ("000010", "000020", "000030", "999999")]
        if api_id == "ka10081":
            rows = [{"dt": "20261210", "cur_prc": "9000", "high_pric": "9999", "low_pric": "8000"}]       # 그날 뒤 — 세지 않는다
            rows += [{"dt": d, "cur_prc": "1000", "high_pric": "1300" if d == "20261209" else "1100", "low_pric": "700"}
                     for d in sorted(CAL, reverse=True) if d <= body["base_dt"]]
            return rows
        if api_id == "ka20006":
            return [{"dt": d, "cur_prc": "200000" if d != "20261209" else "202000"} for d in sorted(CAL, reverse=True)]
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
    assert sorted(built) == ["20261203", "20261204", "20261207", "20261209"] and kw.delay == 0.25          # 훑기 뒤 쉼 간격을 되돌린다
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
    assert r4["news_retry"] == 1 and not r4.get("restored")                                                  # 뉴스만 다시(시세는 그날 밤 것)
    idx = TOOL.stage_index(out)
    assert {d["date"]: d["restored"] for d in idx["days"]}["20261209"] is True and {d["date"]: d["restored"] for d in idx["days"]}["20261208"] is False
    assert TOOL.stage_restore(_KW(), out, no_news=True, no_dart=True, at=NOW) == []                         # 두 번째는 할 것 없다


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
