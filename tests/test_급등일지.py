# -*- coding: utf-8 -*-
"""급등 일지 — 규칙 모듈(급등일지.py) · 수집기의 네트워크 없는 부분(build · index) · 서버 배선. 합성 자료만(키움 · DART · 뉴스 호출 없음)."""
import datetime as dt
import json
import os
import sys
import importlib.util as ilu

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
_sp = ilu.spec_from_file_location("급등일지_시험", os.path.join(BASE, "급등일지.py"))
G = ilu.module_from_spec(_sp)
_sp.loader.exec_module(G)

_user = os.environ.get("USERNAME")                  # 수집기는 불러올 때 USERNAME 을 '도메인\사용자'로 바꾼다(kwcli 버그 피함) — 시험 뒤 되돌린다
_tp = ilu.spec_from_file_location("급등일지_수집_시험", os.path.join(BASE, "도구", "급등일지_수집.py"))
TOOL = ilu.module_from_spec(_tp)
_tp.loader.exec_module(TOOL)
if _user is not None:
    os.environ["USERNAME"] = _user

_vp = ilu.spec_from_file_location("서버_급등일지_시험", os.path.join(BASE, "서버.py"))
SRV = ilu.module_from_spec(_vp)
_vp.loader.exec_module(SRV)


# ---------------------------------------------------------------- 숫자 · 하루 행
def test_num_signs_and_blanks():
    assert G.num("+74100") == 74100 and G.num("-1,234") == -1234 and G.num("--402313") == -402313
    assert G.num("") is None and G.num("-") is None and G.num(None) is None and G.num("abc") is None
    assert G.price("-38998") == 38998


def _daily(date="20261104", prev="20261103", **kw):
    r = {"date": date, "open_pric": "+10500", "high_pric": "+13000", "low_pric": "-9900", "close_pric": "+12000", "flu_rt": "+20.00",
         "amt_mn": "45000", "ind": "-1200", "orgn": "+3000", "frgn": "+2500", "prm": "+100", "crd_remn_rt": "1.5", "for_rt": "3.2"}
    r.update(kw)
    return [r, {"date": prev, "close_pric": "10000"}]


def test_day_row_base_high_fade_and_won():
    d = G.day_row(_daily(), "20261104")
    assert d["base"] == 10000 and d["prev"] == 10000
    assert d["hi_chg"] == 30.0 and d["chg"] == 20.0 and d["fade"] == round((12000 / 13000 - 1) * 100, 2)
    assert d["tv"] == 450e8 and d["flows"]["기관"] == 30e8 and d["flows"]["개인"] == -12e8
    assert G.day_row(_daily(), "20261105") is None


def test_picked_thresholds_and_bad():
    d = G.day_row(_daily(), "20261104")
    assert G.picked(d, {"state": "", "auditInfo": "정상"}) == (True, "")
    assert G.picked(d, {"state": "관리종목|증거금100%"}) == (False, "관리종목")
    assert G.picked(d, {"auditInfo": "투자주의환기종목"}) == (False, "투자주의환기종목")
    assert G.picked(d, {"orderWarning": "2"}) == (False, "정리매매")
    assert G.picked(d, {"auditInfo": "투자경고"}) == (True, "")           # 시장경보는 빼지 않는다
    assert G.picked(d, {"name": "아이엠스팩1호"}) == (False, "스팩")          # 스팩은 뺀다(2026-11-04 사용자)
    assert G.picked(d, {"name": "하나금융29호스팩"}) == (False, "스팩") and G.picked(d, {"companyClassName": "스팩"}) == (False, "스팩")
    lo = G.day_row(_daily(amt_mn="29000"), "20261104")
    assert G.picked(lo, {}) == (False, "")                                # 거래대금 300억 미만
    small = G.day_row(_daily(high_pric="+11900"), "20261104")
    assert G.picked(small, {}) == (False, "")                             # 장중 +19%


def test_company_tags_and_market():
    assert G.is_company({"marketName": "거래소"}) and G.is_company({"marketName": "코스닥"})
    assert not G.is_company({"marketName": "ETF"}) and not G.is_company({"marketName": "ETN"}) and not G.is_company(None)
    assert G.tags_of({"code": "18064K", "auditInfo": "투자주의", "orderWarning": "3"}) == ["투자주의", "단기과열", "우선주"]
    assert "스팩" in G.tags_of({"code": "0222E0", "name": "아이엠스팩1호"})


# ---------------------------------------------------------------- 공시 · 뉴스 · 테마 · 근거
def test_dart_kind():
    assert G.dart_kind("단일판매ㆍ공급계약체결") == "계약"
    assert G.dart_kind("연결재무제표기준영업(잠정)실적(공정공시)") == "실적"
    assert G.dart_kind("주식등의대량보유상황보고서(일반)") == "noise"
    assert G.dart_kind("기업설명회(IR)개최(안내공시)") == "noise"
    assert G.dart_kind("유상증자결정") == "자금 조달"
    assert G.dart_kind("무슨무슨 안내") == "기타"


def test_news_ok_and_tags():
    assert G.news_ok("[특징주] 대명에너지, 신재생 호재에 상한가", "대명에너지")
    assert not G.news_ok("코스닥 거래량 증가 종목(코스닥)", "대명에너지")
    assert not G.news_ok("다른 회사 이야기", "대명에너지")
    assert G.news_ok("한진칼 경영권 분쟁", "한진칼우", pref=True)          # 우선주는 이름 끝 '우'를 떼고 찾는다
    assert not G.news_ok("한진칼 경영권 분쟁", "한진칼우")                 # 보통주면 떼지 않는다
    assert G.news_tags("대동금속 상한가, 대동기어 +24.86%, 포메탈 +17.23%")[-1] == "동반"
    assert G.news_tags("이에스티, 상장 첫날 공모가 대비 따블") == ["상장"]
    assert G.news_tags("대동, 새만금에 로봇 팜 팩토리 구상") == ["사업·투자"]


def test_theme_strength_excludes_self():
    mem = [{"code": "A", "flu_rt": 25.0}, {"code": "B", "flu_rt": 12.0}, {"code": "C", "flu_rt": 2.0}, {"code": "D", "flu_rt": 1.0}]
    t = G.theme_strength([{"nm": "태양광", "cd": "1", "flu_rt": 10.0, "members": mem}], "A")
    assert t["others"] == 5.0 and t["n_others"] == 3 and t["strong"] and [m["code"] for m in t["comove"]] == ["B"]
    weak = G.theme_strength([{"nm": "x", "flu_rt": 8.0, "members": [{"code": "A", "flu_rt": 29.0}, {"code": "B", "flu_rt": 1.0}, {"code": "C", "flu_rt": 0.5}]}], "A")
    assert weak["strong"] is False                                        # 그 종목 혼자 끌어올린 테마
    nomem = G.theme_strength([{"nm": "y", "flu_rt": 9.0, "members": []}], "A")
    assert nomem["strong"] is False and nomem["others"] is None
    two = G.theme_strength([{"nm": "z", "flu_rt": 4.0, "members": [{"code": "B", "flu_rt": 11.0}, {"code": "C", "flu_rt": 10.5}, {"code": "D", "flu_rt": -9.0}]}], "A")
    assert two["strong"]                                                  # +10%↑ 둘이면 평균이 낮아도 동반
    assert G.theme_strength([], "A") is None


def _news(title, tags, ok=True):
    return {"d": "20261104", "t": "100000", "title": title, "tags": tags, "ok": ok}


def test_why_priority_order():
    base = {"tv": 500e8, "flows": {"기관": 1e8, "외국계": 1e8}}
    assert G.why(dict(base, new_listing=True, base=12400, dart=[{"kind": "계약", "title": "공급계약", "date": "20261104"}]))["main"] == "신규 상장"
    w = G.why(dict(base, dart=[{"kind": "noise", "title": "대량보유"}, {"kind": "계약", "title": "단일판매ㆍ공급계약체결", "date": "20261104"}],
                   news=[_news("A 수주", ["수주·계약"])]))
    assert w["main"] == "공시 · 계약" and w["line"].startswith("11-04") and w["tags"] == ["공시", "뉴스"]
    w = G.why(dict(base, news=[_news("A +3%, B +5%", ["동반"]), _news("A 급등", ["특징주"]), _news("A 실적 개선", ["특징주", "실적"])]))
    assert w["main"] == "뉴스 · 실적"
    assert G.why(dict(base, news=[_news("A 급등", ["특징주"]), _news("A +3%, B +5%", ["동반"])]))["main"] == "뉴스 · 동반 상승"
    assert G.why(dict(base, news=[_news("A 급등", ["특징주"])]))["main"] == "뉴스 · 특징주"
    assert G.why(dict(base, news=[_news("A 이야기", [])]))["main"] == "뉴스"
    th = {"nm": "태양광", "strong": True, "others": 5.6, "n_others": 3, "comove": [{"code": "B"}]}
    w = G.why(dict(base, news=[_news("목록", [], ok=False)], theme=th))
    assert w["main"] == "테마 동반" and "다른 3종목 평균 +5.6%" in w["line"]
    w = G.why({"tv": 500e8, "flows": {"기관": 30e8, "외국계": 25e8, "개인": -50e8}})
    assert w["main"] == "수급" and w["tags"] == ["수급"]
    w = G.why({"tv": 500e8, "flows": {}, "dart": [{"kind": "자금 조달", "title": "전환사채권발행결정"}]})
    assert w["main"] == "근거 미상" and "전환사채" in w["line"]


def test_group_and_after():
    assert G.group_of({"chg": 20.0}) == "지킴" and G.group_of({"chg": 19.99}) == "밀림"
    bars = [("2026110%d" % i, 100.0 + i, 101.0 + i, 99.0 + i) for i in range(3, 10)]          # 03..09
    idx = {b[0]: 1000.0 + 10 * i for i, b in enumerate(bars)}
    a = G.after(bars, "20261104", idx)                                                       # 11-04 종가 104, 그 뒤 05..09
    assert a["c0"] == 104.0 and a["n"] == 5 and a["r1"] == round((105 / 104 - 1) * 100, 2) and a["r5"] == round((109 / 104 - 1) * 100, 2)
    assert "r20" not in a and a["x1"] == round(a["r1"] - (1020 / 1010 - 1) * 100, 2)
    assert a["max5"] == round((110 / 104 - 1) * 100, 2) and a["min5"] == 0.0
    assert not G.done({"after": a}) and G.after(bars, "20261001") is None


def test_stats_blocks_and_few():
    items = [{"code": "A", "name": "가", "market": "코스닥", "chg": 25, "why": {"main": "뉴스 · 실적"}, "after": {"r1": 2.0, "r5": -1.0, "x1": 1.0}},
             {"code": "B", "name": "나", "market": "코스피", "chg": 5, "why": {"main": "테마 동반"}, "after": {"r1": -4.0},
              "theme": {"nm": "태양광", "strong": True}},
             {"code": "A", "name": "가", "market": "코스닥", "chg": 30, "why": {"main": "신규 상장"}}]
    s = G.stats(items)
    assert s["all"]["n"] == 3 and s["all"]["r1"] == {"n": 2, "mean": -1.0, "med": -1.0, "up": 50.0} and s["all"]["few"]
    assert set(s["main"]) == {"뉴스", "테마 동반", "신규 상장"} and s["group"]["지킴"]["n"] == 2
    assert s["themes"] == [["태양광", 1]] and s["repeat"] == [["A", "가", 2]]
    assert G.headline("20261104", items, [{"code": "X"}]).startswith("11-04 장중 +20% 넘게 오른 거래대금 300억 원 이상 3곳")


# ---------------------------------------------------------------- 수집기 build · index (네트워크 없음)
def _raw(date="20261104"):
    info = {"009830": {"code": "009830", "name": "한화솔루션", "marketName": "거래소", "upName": "화학", "regDay": "19740619", "auditInfo": "정상"},
            "495910": {"code": "495910", "name": "이에스티", "marketName": "코스닥", "upName": "기계", "regDay": date, "auditInfo": "정상"}}
    return {"v": G.VERSION, "date": date, "prev_date": "20261103", "at": "2026-11-04T20:20:05+09:00",
            "cands": [{"code": c, "name": i["name"], "tv": 600e8, "flu_rt": 21.0, "stock": True} for c, i in info.items()],
            "daily": {"009830": _daily(high_pric="+12400", close_pric="+12100", flu_rt="+21.00", amt_mn="650000"),
                      "495910": _daily(high_pric="+20700", close_pric="+9490", flu_rt="-23.47", amt_mn="632200", prev="x")},
            "hits": ["009830", "495910"], "excluded": [{"code": "140410", "name": "메지온", "why": "투자주의환기종목", "hi_chg": 26.3, "chg": 13.0, "tv": 304e8}],
            "info": info,
            "themes": {"009830": [{"thema_grp_cd": "100", "thema_nm": "태양광_폴리실리콘", "flu_rt": "+10.34", "rising_stk_num": "4", "fall_stk_num": "0", "stk_num": "4"}]},
            "members": {"100": [{"stk_cd": "009830_AL", "stk_nm": "한화솔루션", "flu_rt": "+21.00"}, {"stk_cd": "010060_AL", "stk_nm": "OCI홀딩스", "flu_rt": "+12.10"},
                                {"stk_cd": "000001_AL", "stk_nm": "가", "flu_rt": "+3.00"}, {"stk_cd": "000002_AL", "stk_nm": "나", "flu_rt": "+1.50"}]},
            "basic": {"009830": {"mac": "64000", "per": "-12.3", "sale_amt": "130000", "bus_pro": "-3000", "cup_nga": "-5000", "250hgst": "+30000", "250lwst": "-9000"}},
            "market": {"코스피": {"flu_rt": "+0.62", "rising": "568", "fall": "303", "upl": "1", "lst": "0"}}, "errors": []}


def test_build_and_index_offline(tmp_path):
    out = str(tmp_path)
    TOOL.write_json(TOOL.raw_path("20261104", out), _raw())
    rec = TOOL.stage_build("20261104", out, None, no_news=True, no_dart=True)
    by = {it["code"]: it for it in rec["items"]}
    assert rec["counts"] == {"cands": 2, "stocks": 2, "hits": 2, "excluded": 1} and rec["raw_at"].startswith("2026-11-04T20:20")
    h = by["009830"]
    assert h["market"] == "코스피" and h["group"] == "지킴" and h["why"]["main"] == "테마 동반" and h["theme"]["others"] == 5.53
    assert h["mcap"] == 64000e8 and h["fund"]["op"] == -3000e8 and h["new_listing"] is False
    e = by["495910"]
    assert e["new_listing"] and e["why"]["main"] == "신규 상장" and e["group"] == "밀림" and e["base"] == round(9490 / (1 - 0.2347), 2)
    assert [it["code"] for it in rec["items"]] == ["495910", "009830"]                 # 장중 최고 큰 순
    # 그 뒤 값은 다시 build 해도 지킨다
    rec["items"][0]["after"] = {"r1": 3.0}
    TOOL.write_json(TOOL.rec_path("20261104", out), rec)
    rec2 = TOOL.stage_build("20261104", out, None, no_news=True, no_dart=True)
    assert {it["code"]: it.get("after") for it in rec2["items"]}["495910"] == {"r1": 3.0}
    idx = TOOL.stage_index(out)
    assert [d["date"] for d in idx["days"]] == ["20261104"] and idx["days"][0]["keep"] == 1 and len(idx["items"]) == 2
    assert idx["stats"]["all"]["n"] == 2 and idx["items"][0]["theme"].keys() == {"nm", "flu_rt", "others", "strong"}


def test_raw_refuses_other_days():
    try:
        TOOL.stage_raw(None, "20200101")
    except SystemExit as e:
        assert "오늘 단면만" in str(e)
    else:
        raise AssertionError("지난날 raw 를 만들려 했다")


# ---------------------------------------------------------------- 서버 배선
def _srv(mp, tmp_path):
    mp.setattr(SRV, "SURGE_DIR", str(tmp_path))
    mp.setattr(SRV, "_INDF", {})
    mp.setattr(SRV, "SURGE", {"running": None, "mode": None, "at": None, "rc": None, "py": None, "secs": None, "error": None})


def _rec(tmp_path, date, raw_at):
    p = tmp_path / date[:4] / (date + ".json")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"date": date, "raw_at": raw_at, "items": []}), encoding="utf-8")


def test_due_and_final(monkeypatch, tmp_path):
    _srv(monkeypatch, tmp_path)
    wed = dt.datetime(2026, 11, 4, 20, 20)
    assert SRV._surge_due(wed) and not SRV._surge_due(dt.datetime(2026, 11, 4, 19, 59)) and not SRV._surge_due(dt.datetime(2026, 11, 7, 21, 0))
    _rec(tmp_path, "20261104", "2026-11-04T17:42:20+09:00")            # 임시 기록(20:10 전 시세) — 다시 만든다
    assert SRV._surge_due(wed)
    _rec(tmp_path, "20261104", "2026-11-04T20:20:31+09:00")
    assert SRV._surge_final("20261104") and not SRV._surge_due(wed)


def test_view_picks_latest_and_named_day(monkeypatch, tmp_path):
    _srv(monkeypatch, tmp_path)
    v = SRV.surge_view()
    assert v["index"] is None and v["day"] is None and v["date"] == "" and v["at"] == ["20:20", "21:40"]
    (tmp_path / "index.json").write_text(json.dumps({"days": [{"date": "20261104"}, {"date": "20261103"}], "items": [], "stats": {}}), encoding="utf-8")
    _rec(tmp_path, "20261104", "2026-11-04T20:20:31+09:00")
    _rec(tmp_path, "20261103", "2026-11-03T20:20:31+09:00")
    assert SRV.surge_view()["date"] == "20261104" and SRV.surge_view()["day"]["date"] == "20261104"
    assert SRV.surge_view("20261103")["day"]["date"] == "20261103"
    assert SRV.surge_view("../../x")["date"] == "20261104" and SRV.surge_view("20991231")["date"] == "20261104"


def test_run_uses_kiwoom_python(monkeypatch, tmp_path):
    _srv(monkeypatch, tmp_path)
    py = tmp_path / "python.exe"
    py.write_text("", encoding="utf-8")
    monkeypatch.setenv("KIWOOM_PY", str(py))
    got = {}
    monkeypatch.setattr(SRV, "_tool_run", lambda state, lock, script, log, args, pys=None, timeout=None: got.update(script=script, args=args, pys=pys, timeout=timeout) or True)
    assert SRV._surge_run("all")
    assert got["script"].endswith(os.path.join("도구", "급등일지_수집.py")) and got["pys"] == [[str(py)]] and got["timeout"] == 2 * 3600
    assert got["args"][:8] == ["surge", "all", "--stage", "all", "--source", "auto", "--out", str(tmp_path)] and got["args"][8] == "--tech-py"
    monkeypatch.setenv("KIWOOM_PY", str(tmp_path / "없음.exe"))
    assert SRV._surge_run("all") is False and "키움 파이썬 없음" in SRV.SURGE["error"]


def test_kick_before_ready_only_fills_after(monkeypatch, tmp_path):
    _srv(monkeypatch, tmp_path)
    modes = []

    class _T:
        def __init__(self, target=None, args=(), daemon=None):
            self.a = args

        def start(self):
            modes.append(self.a[0])

    class _Clock(dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 11, 4, 18, 0)

    monkeypatch.setattr(SRV.threading, "Thread", _T)
    monkeypatch.setattr(SRV.dt, "datetime", _Clock)
    assert SRV.surge_kick("all") and modes == ["after"]
    monkeypatch.setattr(SRV, "READONLY", True)
    assert SRV.surge_kick("all") is False


# ---------------------------------------------------------------- 검토 뒤 고친 것(2026-11-04)
def test_news_window_weekend_and_exchange_disclosures():
    rows = [{"d": "20261108", "t": "101500", "title": "대동, 1000억 공급 계약 수주", "pc": "2"},          # 일요일
            {"d": "20261106", "t": "100000", "title": "대동 장중 이야기", "pc": "2"},                    # 금요일 장중 — 뺀다
            {"d": "20261106", "t": "160500", "title": "대동, 장 마감 뒤 실적 발표", "pc": "2"},
            {"d": "20261109", "t": "091000", "title": "대동 주식선물 가격제한폭 확대요건 도달(상승)", "pc": "I"},
            {"d": "20261109", "t": "093000", "title": "다른회사 이야기", "pc": "2"}]
    out = TOOL.news_rows(rows, "20261109", "20261106", "대동")
    assert [r["d"] + r["t"] for r in out] == ["20261109093000", "20261109091000", "20261108101500", "20261106160500"]
    disc = next(r for r in out if r["pc"] == "I")
    assert disc["disc"] and not disc["ok"] and disc["tags"] == []
    assert next(r for r in out if r["d"] == "20261108")["ok"]
    assert next(r for r in out if r["t"] == "160500")["ok"]                 # 장 마감 뒤 회사 기사는 시황이 아니다
    assert G.why({"tv": 1, "news": out})["main"] == "뉴스 · 수주·계약"


def _one_hit_raw(date="20261104"):
    raw = _raw(date)
    raw["hits"], raw["info"] = ["009830"], {"009830": raw["info"]["009830"]}
    return raw


def test_build_picks_from_all_titles_and_keeps_the_pick(monkeypatch, tmp_path):
    out = str(tmp_path)
    TOOL.write_json(TOOL.raw_path("20261104", out), _one_hit_raw())
    rows = [{"d": "20261104", "t": "%06d" % (150000 - i * 100), "title": "한화솔루션 급등 %d" % i, "pc": "2"} for i in range(14)]
    rows.append({"d": "20261103", "t": "170000", "title": "한화솔루션, 1조 공급 계약 수주", "pc": "2"})
    monkeypatch.setattr(TOOL, "tech_news", lambda codes, tech_py, errs, days=5, **kw: ({"009830": rows}, {"009830": True}))
    monkeypatch.setattr(TOOL, "naver_news", lambda codes, prev, errs, nv=None, pages=3: ({}, {}))
    rec = TOOL.stage_build("20261104", out, "x", no_news=False, no_dart=True)
    it = rec["items"][0]
    assert it["why"]["main"] == "뉴스 · 수주·계약" and it["news_n"] == 15 and len(it["news"]) == TOOL.NEWS_KEEP + 1
    assert it["news"][-1]["title"] == "한화솔루션, 1조 공급 계약 수주" and it["news_got"] is True and it["dart_got"] is None


def test_build_marks_sources_it_could_not_get(monkeypatch, tmp_path):
    import types
    out = str(tmp_path)
    TOOL.write_json(TOOL.raw_path("20261104", out), _one_hit_raw())
    monkeypatch.setitem(sys.modules, "설정", types.SimpleNamespace(dart_api_key=lambda: "k"))
    monkeypatch.setattr(TOOL, "corp_map", lambda: {})                       # CORPCODE.xml 이 빈 날(2026-11-02 실제로 있었다)
    monkeypatch.setattr(TOOL, "tech_news", lambda codes, tech_py, errs, days=5, **kw: (errs.append("뉴스: Tech news 코드 1") or {"009830": None}, {"009830": False}))
    monkeypatch.setattr(TOOL, "naver_news", lambda codes, prev, errs, nv=None, pages=3: ({}, {"009830": False}))
    rec = TOOL.stage_build("20261104", out, "x")
    it = rec["items"][0]
    assert it["dart_got"] is False and it["news_got"] is False and it["news"] == []
    assert any("CORPCODE" in e for e in rec["errors"]) and any("Tech news 코드 1" in e for e in rec["errors"])


def test_dart_list_none_when_not_received(monkeypatch):
    import requests

    class _R:
        def __init__(self, js):
            self.js = js

        def json(self):
            return self.js

    errs = []
    monkeypatch.setattr(requests, "get", lambda *a, **k: _R({"status": "013"}))
    assert TOOL.dart_list("1", "a", "b", "k", errs) == []
    monkeypatch.setattr(requests, "get", lambda *a, **k: _R({"status": "020"}))
    assert TOOL.dart_list("1", "a", "b", "k", errs) is None and errs == ["DART 1: 020"]

    def boom(*a, **k):
        raise requests.ConnectionError("https://opendart.fss.or.kr/api/list.json?crtfc_key=SECRET")
    monkeypatch.setattr(requests, "get", boom)
    assert TOOL.dart_list("1", "a", "b", "k", errs) is None and errs[-1] == "DART 1: ConnectionError"   # 키 든 주소는 남기지 않는다


class _FakeKW:
    """키움 대신 — ka20006 지수 · ka10081 일봉. bad 코드는 상장폐지처럼 예외."""
    def __init__(self, bars, idx, bad=()):
        self.bars, self.idx, self.bad, self.calls = bars, idx, set(bad), 0

    def pages(self, api_id, path, body, key, max_pages=10, stop=None):
        self.calls += 1
        if api_id == "ka20006":
            return [{"dt": d, "cur_prc": str(v)} for d, v in self.idx.items()]
        if body["stk_cd"] in self.bad:
            raise RuntimeError("SymbolNotFound %s" % body["stk_cd"])
        return [{"dt": d, "cur_prc": str(c), "high_pric": str(c + 1), "low_pric": str(c - 1)} for d, c in self.bars]


def _after_rec(tmp_path, date="20261102"):
    rec = {"date": date, "items": [{"code": "A", "market": "코스닥", "chg": 25}, {"code": "B", "market": "코스닥", "chg": 21}]}
    TOOL.write_json(TOOL.rec_path(date, str(tmp_path)), rec)


def test_after_skips_failed_code_and_live_bar(tmp_path):
    _after_rec(tmp_path)
    bars = [("20261102", 100), ("20261103", 110), ("20261104", 90)]
    idx = {"20261102": 1000, "20261103": 1010, "20261104": 990}
    kw = _FakeKW(bars, idx, bad=("B",))
    n, errs = TOOL.stage_after(kw, "20261104", str(tmp_path), no_dart=True, at=dt.datetime(2026, 11, 4, 14, 0))
    r = TOOL.read_json(TOOL.rec_path("20261102", str(tmp_path)))
    a = {it["code"]: it.get("after") for it in r["items"]}
    assert n == 1 and a["B"] is None and any("일봉 B" in e for e in errs)
    assert a["A"]["n"] == 1 and a["A"]["r1"] == 10.0                      # 14:00 — 오늘(11-04) 장중 봉은 뺐다
    n, errs = TOOL.stage_after(_FakeKW(bars, idx), "20261104", str(tmp_path), no_dart=True, at=dt.datetime(2026, 11, 4, 20, 30))
    r = TOOL.read_json(TOOL.rec_path("20261102", str(tmp_path)))
    a = {it["code"]: it.get("after") for it in r["items"]}
    assert a["A"]["n"] == 2 and a["B"]["r1"] == 10.0 and errs == []      # 20:30 — 오늘 봉도 센다


def test_main_runs_index_even_when_kiwoom_fails(monkeypatch, tmp_path):
    def no_kw():
        raise RuntimeError("인증 실패")
    monkeypatch.setattr(TOOL, "KW", no_kw)
    _after_rec(tmp_path)
    rc = TOOL.main(["--stage", "after", "--out", str(tmp_path), "--no-dart"])
    idx = TOOL.read_json(os.path.join(str(tmp_path), "index.json"))
    assert rc == 1 and [d["date"] for d in idx["days"]] == ["20261102"] and idx["after"]["errors"] == ["키움 연결 실패 — 그 뒤 수익률을 세지 못했다"]


def test_top_themes_keeps_zero():
    th = [{"thema_nm": "a", "flu_rt": "0.00"}, {"thema_nm": "b", "flu_rt": "-1.00"}, {"thema_nm": "c", "flu_rt": "-2.00"}, {"thema_nm": "d"}]
    assert [t["thema_nm"] for t in TOOL.top_themes(th, 2)] == ["a", "b"] and len(TOOL.top_themes(th)) == 3


def test_stats_few_per_horizon():
    items = [{"code": str(i), "chg": 25, "why": {"main": "뉴스"}, "after": {"r1": 1.0, **({"r20": 2.0} if i < 3 else {})}} for i in range(25)]
    b = G.stats(items)["all"]
    assert b["few1"] is False and b["few20"] is True and b["few"] is False


def test_closed_day_is_not_due_and_view_is_trimmed(monkeypatch, tmp_path):
    _srv(monkeypatch, tmp_path)
    (tmp_path / "closed").mkdir()
    (tmp_path / "closed" / "20261104.json").write_text("{}", encoding="utf-8")
    assert not SRV._surge_due(dt.datetime(2026, 11, 4, 20, 20)) and SRV._surge_due(dt.datetime(2026, 11, 5, 20, 20))
    (tmp_path / "index.json").write_text(json.dumps({"days": [{"date": "20261104"}], "stats": {}, "items": [
        {"code": "A", "date": "20261104"}, {"code": "A", "date": "20261030"}, {"code": "Z", "date": "20261030"}]}), encoding="utf-8")
    p = tmp_path / "2026" / "20261104.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"date": "20261104", "items": [{"code": "A"}]}), encoding="utf-8")
    v = SRV.surge_view()
    assert "items" not in v["index"] and v["past"] == {"A": [{"code": "A", "date": "20261030"}]}
    assert set(SRV.surge_view(lite=True)) == {"lite", "run", "busy"}                       # busy = 다른 수집기가 일지 잠금을 쥐었나(2026-12-10)


# ---------------------------------------------------------------- 검증 워크플로 뒤 고친 것(2026-11-04 저녁)
def test_name_boundaries_and_longer_names():
    assert G.name_in("대동이 새만금에 로봇 팜", "대동") and G.name_in("대동(000490) +12.39%", "대동")
    assert not G.name_in("대동금속 상한가, 대동기어 +24.86%", "대동")                    # 그룹 이름이 같은 다른 회사
    assert not G.name_in("SK하이닉스 신고가", "SK", ("SK하이닉스",)) and G.name_in("SK, 리밸런싱 발표", "SK", ("SK하이닉스",))
    assert not G.name_in("SK이노베이션 급등", "SK", ("SK이노베이션",))                   # 조사처럼 보이는 '이'도 더 긴 이름이면 뺀다
    assert G.base_name("현대차2우B", True) == "현대차" and G.base_name("한진칼우", True) == "한진칼" and G.base_name("대우", False) == "대우"


def test_dart_kind_negatives():
    for t in ("단일판매ㆍ공급계약해지", "[기재정정]단일판매ㆍ공급계약체결", "주식분할결정", "자기주식취득결과보고서",
              "자기주식취득신탁계약해지결정", "최대주주변경을수반하는주식담보제공계약체결"):
        assert G.dart_kind(t) == "기타", t
    assert G.dart_kind("단일판매ㆍ공급계약체결") == "계약" and G.dart_kind("[기재정정]주식등의대량보유상황보고서(일반)") == "noise"


def test_news_noise_and_tags_traps():
    assert G.NEWS_NOISE.search("XX, 코스피200 편입 기대") is None and G.NEWS_NOISE.search("코스피 2,600선 회복") is not None
    assert G.NEWS_NOISE.search("XX 오후 장중 급등") is None
    assert "동반" not in G.news_tags("XX, 매출 +30% 영업이익 +50%")                       # 한 회사 숫자 둘은 묶음 기사가 아니다
    assert G.news_tags("XX, 신주인수권부사채 300억 발행") == ["자금 조달"]
    assert "수주·계약" not in G.news_tags("XX 공급계약 해지") and "수주·계약" not in G.news_tags("XX 공급망 다변화")
    assert G.why({"tv": 1, "news": [{"ok": True, "title": "XX, 신주인수권부사채 발행", "tags": ["자금 조달"]}]})["main"] == "뉴스"


def test_base_from_previous_change_in_won():
    r = [{"date": "20261104", "close_pric": "+12000", "high_pric": "+12000", "low_pric": "9900", "open_pric": "10500", "flu_rt": "+20.00",
          "pred_rt": "+2000", "amt_mn": "45000"}]
    assert G.day_row(r, "20261104")["base"] == 10000 and G.day_row(r, "20261104")["hi_chg"] == 20.0
    bad = [dict(r[0], pred_rt="+5000")]                                                    # 전일비가 등락률과 안 맞으면 등락률로
    assert G.day_row(bad, "20261104")["base"] == 10000


def test_why_says_not_received_instead_of_none():
    w = G.why({"tv": 1, "dart_got": False, "news_got": True})
    assert w["main"] == "근거 미상" and "공시 를 받지 못했다" in w["line"]


def test_corp_of_preferred_maps_to_common():
    cm = {"180640": "C1", "005930": "C2"}
    assert TOOL.corp_of(cm, "18064K") == "C1" and TOOL.corp_of(cm, "005935") == "C2" and TOOL.corp_of(cm, "005930") == "C2"
    assert TOOL.corp_of(cm, "999990") is None and TOOL.corp_of({}, "") is None


class _RawKW:
    """stage_raw 용 — 삼성전자 탐침은 오늘 행, 종목 목록 · 순위는 비게 줄 수 있다."""
    def __init__(self, master=(), ranks=()):
        self.master, self.ranks, self.calls = list(master), list(ranks), 0

    def page(self, api_id, path, body, ck=None, nk=None):
        self.calls += 1
        today = TOOL.now().strftime("%Y%m%d")
        return type("R", (), {"body": {"daly_stkpc": [{"date": today}, {"date": "20200101"}]}})()

    def pages(self, api_id, path, body, key, max_pages=10, stop=None):
        self.calls += 1
        return self.master if api_id == "ka10099" else self.ranks


def test_raw_refuses_empty_master_or_ranking(tmp_path):
    today = TOOL.now().strftime("%Y%m%d")
    for kw, word in ((_RawKW(), "종목 목록"), (_RawKW(master=[{"code": "005930", "name": "삼성전자", "marketName": "거래소"}]), "순위")):
        try:
            TOOL.stage_raw(kw, today, str(tmp_path))
        except SystemExit as e:
            assert word in str(e)
        else:
            raise AssertionError("빈 응답을 0곳 날로 굳혔다")
    assert not os.path.exists(TOOL.raw_path(today, str(tmp_path)))


def test_after_waits_when_market_index_missing(tmp_path):
    _after_rec(tmp_path)
    bars = [("20261102", 100), ("20261103", 110)]

    class _NoIdx(_FakeKW):
        def pages(self, api_id, path, body, key, max_pages=10, stop=None):
            if api_id == "ka20006":
                raise RuntimeError("HTTP 502")
            return super().pages(api_id, path, body, key, max_pages, stop)

    n, errs = TOOL.stage_after(_NoIdx(bars, {}), "20261104", str(tmp_path), no_dart=True, at=dt.datetime(2026, 11, 4, 20, 30))
    r = TOOL.read_json(TOOL.rec_path("20261102", str(tmp_path)))
    assert n == 0 and all(it.get("after") is None for it in r["items"]) and any("업종 일봉" in e for e in errs)


def test_tech_news_marks_stale_cache_per_code(monkeypatch, tmp_path):
    cache = tmp_path / "cache" / "kis" / "news"
    cache.mkdir(parents=True)
    monkeypatch.setattr(TOOL, "TECH_DIR", str(tmp_path))
    py = tmp_path / "py.exe"
    py.write_text("", encoding="utf-8")
    (cache / "222220.json").write_text(json.dumps({"at": "2026-10-29T09:00:00+09:00", "rows": [{"d": "20261029", "title": "옛 기사"}]}), encoding="utf-8")

    def fake_run(cmd, **kw):
        (cache / "111110.json").write_text(json.dumps({"at": TOOL.now().isoformat(timespec="seconds"), "rows": []}), encoding="utf-8")
        return type("P", (), {"returncode": 0, "stdout": b"", "stderr": b""})()

    monkeypatch.setattr(TOOL.subprocess, "run", fake_run)
    errs = []
    out, got = TOOL.tech_news(["111110", "222220", "333330"], str(py), errs)
    assert got == {"111110": True, "222220": False, "333330": False} and out["333330"] is None and out["222220"]
    assert any("222220 이번에 못 받음(받아 둔 제목만)" in e for e in errs)


def test_tool_run_never_sticks_when_log_dir_fails(monkeypatch, tmp_path):
    st = {"running": None, "mode": None, "at": None, "rc": None, "py": None, "secs": None, "error": None}

    def boom(*a, **k):
        raise OSError("드라이브 없음")
    monkeypatch.setattr(SRV.os, "makedirs", boom)
    assert SRV._tool_run(st, SRV.threading.Lock(), "x.py", str(tmp_path / "a" / "run.log"), ["surge", "all"], pys=[["py"]])
    assert st["running"] is None and "드라이브 없음" in st["error"]


def test_auto_loop_retries_until_cutoff():
    n = dt.datetime(2026, 11, 4, 20, 25)
    assert SRV._surge_next(n, True) == n + dt.timedelta(minutes=15)                        # 아직이면 15분 뒤
    assert SRV._surge_next(n, False) == dt.datetime(2026, 11, 4, 21, 40)                   # 됐으면 다음 칸
    late = dt.datetime(2026, 11, 4, 23, 40)
    assert SRV._surge_next(late, True) == dt.datetime(2026, 11, 5, 20, 20)                 # 23:30 지나면 내일
    assert SRV._surge_auto_left(dt.datetime(2026, 11, 4, 22, 0)) and not SRV._surge_auto_left(late)


def test_kick_shows_running_before_thread_claims(monkeypatch, tmp_path):
    _srv(monkeypatch, tmp_path)

    class _T:
        def __init__(self, target=None, args=(), daemon=None):
            pass

        def start(self):
            pass

    monkeypatch.setattr(SRV.threading, "Thread", _T)
    assert SRV.surge_kick("after") and SRV.surge_view(lite=True)["run"]["running"] == "after"
    assert SRV.surge_kick("after") is False                                                # 이미 걸린 것이 있으면 또 띄우지 않는다


class _ProbeKW:
    calls = 0

    def page(self, api_id, path, body, ck=None, nk=None):
        return type("R", (), {"body": {"daly_stkpc": [{"date": "20261103"}]}})()


def test_closed_marker_only_after_close(monkeypatch, tmp_path):
    for hm, want in (((9, 0), False), ((17, 0), True)):
        monkeypatch.setattr(TOOL, "now", lambda hm=hm: dt.datetime(2026, 11, 4, *hm, tzinfo=TOOL.KST))
        assert TOOL.stage_raw(_ProbeKW(), "20261104", str(tmp_path)) is None
        assert os.path.exists(TOOL.closed_path("20261104", str(tmp_path))) is want


def test_merge_news_attaches_article_links_and_adds_naver_only():
    kis = [{"d": "20261104", "t": "161900", "title": "美 '블루웨이브' 친환경주 급등…한화솔루션 18%↑[핫종목](종합)", "pc": "2"},
           {"d": "20261104", "t": "100000", "title": "한화솔루션 장중 이야기", "pc": "2"}]
    nvr = [{"d": "20261104", "t": "161900", "title": "美 &#39;블루웨이브&#39; 친환경주 급등…한화솔루션 18%↑[핫종목]...".replace("&#39;", "'"),
            "url": "https://n.news.naver.com/mnews/article/421/0009270270", "pc": "NV", "src": "뉴스1"},
           {"d": "20261104", "t": "150000", "title": "한화솔루션, 태양광 수주 기대", "url": "https://n.news.naver.com/mnews/article/1/2", "pc": "NV", "src": "x"}]
    m = TOOL.merge_news(kis, nvr)
    assert m[0]["url"].endswith("/421/0009270270") and "url" not in m[1] and m[2]["title"] == "한화솔루션, 태양광 수주 기대" and len(m) == 3
    assert TOOL._norm_title("A &quot;B&quot; 급등...") == TOOL._norm_title('A "B" 급등')


def test_build_refilters_spac_from_saved_raw(tmp_path):
    out = str(tmp_path)
    raw = _raw()
    raw["hits"].append("0222E0")
    raw["info"]["0222E0"] = {"code": "0222E0", "name": "아이엠스팩1호", "marketName": "코스닥", "regDay": "20261104", "auditInfo": "정상"}
    raw["daily"]["0222E0"] = _daily(high_pric="+3685", close_pric="+1861", flu_rt="-6.95", amt_mn="184377", prev="x")
    TOOL.write_json(TOOL.raw_path("20261104", out), raw)
    rec = TOOL.stage_build("20261104", out, None, no_news=True, no_dart=True)
    assert "0222E0" not in [it["code"] for it in rec["items"]]
    ex = {x["code"]: x for x in rec["excluded"]}
    assert ex["0222E0"]["why"] == "스팩" and ex["140410"]["why"] == "투자주의환기종목" and rec["counts"]["excluded"] == 2
    assert "뺀 곳 2(부실 · 스팩)" in rec["headline"]

