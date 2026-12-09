# -*- coding: utf-8 -*-
"""서버 기본적분석 배선 — fundamental_view(원문 두 절 + 캐시만 · 네트워크 없음 · 결과 캐시 sig) · 라우트 · 모듈 없을 때 500."""
import os
import sys
import json
import importlib.util as ilu

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
_sp = ilu.spec_from_file_location("서버_기본분석_시험", os.path.join(BASE, "서버.py"))
SRV = ilu.module_from_spec(_sp)
_sp.loader.exec_module(SRV)

BIZ = """1. 사업의 개요
당사는 아웃도어 의류를 해외 바이어에게 주문 생산으로 공급하는 회사입니다.
사업부문
주요사업영역
매출비중
제조 사업부문
의류 생산 수출
90%
유통 사업부문
브랜드 유통
10%
3. 원재료 및 생산설비
나. 주요 해외 생산설비 현황
소 재 지
베트남
4. 매출 및 수주상황
수 출
9,000
내 수
1,000
5. 위험관리 및 파생거래
환율이 오르면 수익성에 긍정적인 영향이 있습니다.
"""
FIN = "(단위 : 천원)\n환율이 10% 상승할 경우\n1,000\n2,000\n"
# 최신 반기보고서 — 사업의 내용은 그대로 적되 생산설비 절이 없고, 재무에 관한 사항에 민감도 주석이 없다(흔한 꼴)
BIZ_H = BIZ.replace("나. 주요 해외 생산설비 현황\n소 재 지\n베트남\n", "").replace("90%", "92%").replace("10%", "8%")


def _src():
    with open(os.path.join(BASE, "서버.py"), "r", encoding="utf-8") as fh:
        return fh.read()


def _company(tmp_path, monkeypatch, with_cache=True):
    monkeypatch.setattr(SRV, "CACHE_DIR", str(tmp_path))
    monkeypatch.setattr(SRV, "FUND_DIR", str(tmp_path / "기본분석"))
    monkeypatch.setattr(SRV, "IND_DIR", str(tmp_path / "산업"))
    c = {"code": "000001", "name": "시험회사", "count": 2, "reports": [
        {"stamp": "2025-12", "label": "사업보고서", "tag": "", "rcept": "20260319000001", "sections": []},
        {"stamp": "2026-06", "label": "반기보고서", "tag": "", "rcept": "20260814000001", "sections": []}]}
    monkeypatch.setattr(SRV, "INDEX", {"companies": [c], "built": 0})
    monkeypatch.setattr(SRV, "_sec_text", lambda c_, r, norm: (BIZ if norm == "사업의 내용" else FIN) if r["label"] == "사업보고서" else (BIZ_H if norm == "사업의 내용" else ""))
    monkeypatch.setattr(SRV, "_fund_vc", lambda code: ({}, {}, None))
    monkeypatch.setattr(SRV, "_watch_export", lambda code: {})
    pts = [{"n": 8090 + i, "label": "%dQ%d" % (2022 + i // 4, i % 4 + 1), "기준일": "2026%02d14" % (i % 12 + 1), "매출_TTM": 1e12 * (1 + 0.05 * i),
            "영업이익_TTM": 1e11 * (1 + 0.04 * i), "EPS_TTM": 1000 + 50 * i, "국면": "확장 유지", "속도": 10.0, "가속B": 1.0, "매출YoY": 12.0} for i in range(14)]
    monkeypatch.setattr(SRV, "_fund_druck", lambda code: ({"points": pts, "basis": "매출"}, False) if with_cache else (None, False))
    monkeypatch.setattr(SRV, "_land_read", lambda code: {"rows": [{"year": 2025, "rev": 1e12, "debt": 1e11, "cash": 5e11, "roe": 10.0}], "decide": {"per": 8.0, "pct": 20.0, "zone": "싸다", "date": "20261021"}} if with_cache else None)
    monkeypatch.setattr(SRV, "_orb2_backlog", lambda c_: ({}, []))
    monkeypatch.setattr(SRV, "MACRO", None)
    monkeypatch.setattr(SRV, "_fund_fx", lambda: {})
    px = {}
    for i in range(14):
        px["%d%02d28" % (2022 + i // 4, (i % 4) * 3 + 3)] = 10000 * (1 + 0.05 * i)
    monkeypatch.setattr(SRV, "_px_file", lambda code: px if with_cache else {})
    monkeypatch.setattr(SRV, "_fund_reports", lambda code, name, px_, **k: None)
    monkeypatch.setattr(SRV, "_disc_risk", lambda: {})
    monkeypatch.setattr(SRV, "_fund_sector", lambda code: None)
    def _no_net(*a, **k):
        raise AssertionError("요청 경로에서 네트워크 함수가 불렸다")
    monkeypatch.setattr(SRV, "invest_view", _no_net)
    monkeypatch.setattr(SRV, "reports_view", _no_net)
    return c


def test_view_assembles_from_text_and_caches(monkeypatch, tmp_path):
    _company(tmp_path, monkeypatch)
    v = SRV.fundamental_view("000001")
    # 기준은 최신 반기보고서(부문 92/8), 반기에 없는 공장 · 주석 민감도는 사업보고서에서 채우고 fills 에 적는다
    assert v["code"] == "000001" and v["report"]["rcept"] == "20260814000001" and v["report"]["label"] == "반기보고서" and not v.get("error")
    assert v["report_ann"]["rcept"] == "20260319000001"
    assert [(s["name"], s["pct"]) for s in v["segs"]] == [("제조 사업부문", 92.0), ("유통 사업부문", 8.0)]
    assert v["export"]["export_pct"] == 90.0 and v["plants"] == ["베트남"]
    assert v["fills"] == {"plants": "2025-12", "fx_sens": "2025-12"}
    assert v["line"].startswith("시험회사는 제조 사업부문 92% · 유통 사업부문 8%로 매출을 올린다. 수출 90%. 공장 베트남.")
    fx = next(r for r in v["drivers"] if r["factor"].startswith("원/달러"))
    assert fx["up"] == 1 and fx["basis"] == "공시 숫자" and "90%" in fx["why"]
    rate = next(r for r in v["drivers"] if r["factor"] == "금리 ↑")
    assert rate["up"] == 1                                                    # 현금 > 빚(−40%)
    assert v["profit"]["rev_ttm"] == pts_last(v) and v["profit"]["margin"] is not None and v["balance"]["nd_ratio"] < 0
    assert v["fx_sens"] and v["fx_sens"][0]["nums"] == [1000.0, 2000.0] and v["fx_sens"][0]["unit"] == "천원"
    names = [f["name"] for f in v["followers"]]
    assert "매출(최근 4분기 합)" in names and all(f["n"] >= 8 for f in v["followers"] if f["r"] is not None)
    # 캐시 파일이 생기고, 같은 sig 면 다시 조립하지 않는다
    p = os.path.join(str(tmp_path / "기본분석"), "000001.json")
    assert os.path.exists(p) and json.load(open(p, encoding="utf-8"))["sig"] == v["sig"]
    monkeypatch.setattr(SRV, "_fund_build", lambda *a: (_ for _ in ()).throw(AssertionError("다시 조립하면 안 된다")))
    assert SRV.fundamental_view("000001")["line"] == v["line"]
    assert SRV.fundamental_view("없는코드") is None


def pts_last(v):
    return v["profit"]["rev_ttm"]


def test_view_without_caches_still_answers(monkeypatch, tmp_path):
    _company(tmp_path, monkeypatch, with_cache=False)
    v = SRV.fundamental_view("000001")
    assert not v.get("error") and v["segs"] and v["profit"]["rev_ttm"] is None and v["followers"] == [] and v["px"] is None
    assert v["balance"]["nd_ratio"] is None and v["value"]["zone"] is None


def _news_page(items):
    return [{"total": n, "items": [{"id": iid, "officeName": "언론", "datetime": dtm, "title": t, "body": b,
                                     "mobileNewsUrl": "https://n.news.naver.com/mnews/article/1/%s" % iid}]} for iid, dtm, t, b, n in items]


def _D(k):
    """오늘에서 k 일 전 YYYYMMDD — 뉴스는 45일 · 90일 창이 오늘 기준이라 시험 날짜도 오늘에 묶는다(고정 날짜면 몇 달 뒤 시험이 깨진다)."""
    import datetime as _dt
    return (_dt.date.today() - _dt.timedelta(days=k)).strftime("%Y%m%d")


def _news_company(tmp_path, monkeypatch, px, med=None, reps=None, name="엘에스시험"):
    monkeypatch.setattr(SRV, "CACHE_DIR", str(tmp_path))
    monkeypatch.setattr(SRV, "FNEWS_DIR", str(tmp_path / "기본분석" / "news"))
    c = {"code": "000001", "name": name, "count": 1, "reports": []}
    monkeypatch.setattr(SRV, "INDEX", {"companies": [c], "built": 0})
    monkeypatch.setattr(SRV, "_px_file", lambda code: px)
    monkeypatch.setattr(SRV, "_fnews_med", lambda: dict(med or {}))
    monkeypatch.setattr(SRV, "_rep_rows", lambda: {"by_code": {"000001": list(reps or [])}})
    monkeypatch.setattr(SRV, "_fnews_sector_words", lambda code: [])
    monkeypatch.setattr(SRV, "READONLY", False)
    return c


def test_fund_news_merges_sources_reaction_and_big_days(monkeypatch, tmp_path):
    d0, d1, d2 = _D(5), _D(2), _D(1)                                           # 거래일 셋(종가 캐시가 정한다) — d1 −12%(시장 −2% → 대비 −10%p)
    px = {d0: 10000.0, d1: 8800.0, d2: 9000.0}
    iso1 = "%s-%s-%s" % (d1[:4], d1[4:6], d1[6:])
    _news_company(tmp_path, monkeypatch, px, med={d1: -2.0, d2: 1.0},
                  reps=[{"date": iso1 + " 08:10", "broker": "시험증권", "title": "목표가 내림", "tp": 9000, "tp_prev": 12000, "msg_url": "https://t.me/x/1"}])
    pages = {1: _news_page([("a1", d2 + "1000", "LS시험 신공장 준공", "본문", 3), ("a2", d1 + "1600", "지주사 이야기", "LS그룹 다른 계열사 소식", 1),
                            ("a3", d1 + "1000", "코스피 2,600 마감 시황", "", 1), ("a4", d1 + "0900", "기업 공시 [11월 4일]", "LS시험 외", 1)])}
    calls = []
    get = lambda url: (calls.append(url), pages.get(int(url.rsplit("page=", 1)[1]), []))[1]
    dart = lambda code: ([{"d": d1, "rcept": d1 + "000123", "title": "단일판매ㆍ공급계약체결", "flr": "엘에스시험"}], "DART", None)
    v = SRV.fund_news_view("000001", get=get, dart=dart)
    assert calls and all("000001" in u for u in calls)
    news = [x for x in v["items"] if x["k"] == "news"]
    assert [x["title"] for x in news] == ["LS시험 신공장 준공", "지주사 이야기"]           # 시황 자동 기사 · 그날 공시 목록 기사는 뺀다
    assert news[0]["rel"] and news[0]["n"] == 3 and news[0]["rd"] == d2 and news[0]["chg"] == round((9000 / 8800 - 1) * 100, 2)
    assert news[1]["rel"] is False and news[1]["rd"] == d1 and news[1]["rd2"] == d2  # 이 회사 이름 없음 · 16:00 기사는 그날(통합 시세 20:00 마감) + 이튿날
    assert news[0]["rd2"] is None                                                   # 장중 기사는 그날만
    disc = next(x for x in v["items"] if x["k"] == "disc")
    assert disc["kind"] == "계약" and disc["url"].endswith(d1 + "000123") and disc["rd"] == d1 and disc["ex"] == -10.0
    rep = next(x for x in v["items"] if x["k"] == "rep")
    assert rep["move"] == "down" and rep["src"] == "시험증권" and rep["rd"] == d1
    # 큰 날 — d1(시장 대비 −10%p)에 그날 닿은 소식(공시 · 리포트 · 16:00 기사는 다음 날), 주요 공시가 리포트보다 앞
    b = v["big"][0]
    assert b["d"] == d1 and b["ex"] == -10.0 and [v["items"][i]["k"] for i in b["items"]] == ["disc", "rep"]
    assert v["days"][d1]["ex"] == -10.0 and d2 in v["days"] and d0 not in v["days"]     # 시간표 날 머리 등락 — 가장 옛 소식 날부터
    # 10분 안에는 다시 받지 않는다 · refresh 는 받되 받은 기사를 만나면 멈춘다
    calls.clear()
    SRV.fund_news_view("000001", get=get, dart=dart)
    assert not calls
    SRV.fund_news_view("000001", refresh=True, get=get, dart=dart)
    assert len(calls) == 1
    # 이 화면 밖에서 온 요청 · 조회 전용은 받지 않는다
    calls.clear()
    SRV.fund_news_view("000001", refresh=True, net=False, get=get, dart=dart)
    monkeypatch.setattr(SRV, "READONLY", True)
    r = SRV.fund_news_view("000001", refresh=True, get=get, dart=dart)
    assert not calls and any("조회 전용" in e for e in r["errs"])
    assert SRV.fund_news_view("없는코드") is None


def test_fund_news_names_rank_and_keep(monkeypatch, tmp_path):
    d0, d1 = _D(3), _D(1)
    px = {d0: 10000.0, d1: 8500.0}
    _news_company(tmp_path, monkeypatch, px, med={d1: -1.0}, name="네이버시험")
    monkeypatch.setattr(SRV, "_corp_en", lambda code: None)                    # 실 CORPCODE.xml 을 읽지 않게
    monkeypatch.setattr(SRV, "_listed_names", lambda: {})
    # 영문 DART 이름 → 기사 꼴 한글(NAVER → 네이버 · POSCO홀딩스 → 포스코홀딩스)
    assert "네이버" in SRV._fund_names("035420", "NAVER") and "포스코홀딩스" in SRV._fund_names("005490", "POSCO홀딩스")
    assert SRV._fnews_noise("기업 공시 [11월 4일]") and SRV._fnews_noise("[오늘의 공시] 셀트리온 외") and not SRV._fnews_noise("기업 공시 담당자 교육 늘린다")
    # 큰 날 순서 — 이 회사 + 주가 기사 > 주요 공시 > 업종 + 주가 > 이 회사(묶음 커도) > 주가 기사뿐 > 업종
    news = [{"id": "n%d" % i, "dt": d1 + "09%02d" % i, "title": t, "body": bd, "n": n, "src": "언론", "url": None} for i, (t, bd, n) in enumerate([
        ("네이버시험, 새 서비스 출시", "", 12), ("네이버시험 주가 급락", "", 1), ("인터넷株 우수수", "", 1), ("코스닥 급락에 개미 투매", "", 1), ("인터넷 업계 소식", "", 1),
        ("코스피 급락에 고수들 담은 종목", "네이버시험 외 셋", 2), ("美 규제 변수…인터넷 업계 먹구름", "네이버시험 등", 3)])]
    cache = {"news": news, "disc": [{"d": d1, "rcept": "1", "title": "단일판매ㆍ공급계약체결", "flr": "x"}]}
    v = SRV._fnews_assemble({"code": "000001", "name": "네이버시험"}, cache, px, {d1: -1.0}, ["네이버시험"], ["인터넷"])
    b = v["big"][0]
    # 이름이 첫 문단에만 있는 '급락' 기사는 제목에 이름이 든 기사보다 뒤(그 '급락'은 다른 회사 · 시장 이야기일 때가 많다) —
    # 다만 제목에 업종 낱말 + 까닭 낱말('먹구름')이 있으면 업종 기사와 같은 자리
    assert [v["items"][i]["title"] for i in b["items"]] == ["네이버시험 주가 급락", "단일판매ㆍ공급계약체결", "美 규제 변수…인터넷 업계 먹구름", "인터넷株 우수수",
                                                         "네이버시험, 새 서비스 출시", "코스피 급락에 고수들 담은 종목", "코스닥 급락에 개미 투매", "인터넷 업계 소식"]
    # 캐시 — 이 회사 · 주가 기사는 90일 두고, 그 밖 기사는 새것 FNEWS_CAP_OTHER 건만
    monkeypatch.setattr(SRV, "FNEWS_CAP_OTHER", 2)
    pages = {1: _news_page([("o%d" % i, _D(1) + "1%03d" % (100 - i), "다른 회사 소식 %d" % i, "", 1) for i in range(5)] +
                           [("r1", _D(20) + "1000", "네이버시험 공장 준공", "", 2), ("m1", _D(30) + "1000", "증시 폭락 마감", "", 1)])}
    SRV.fund_news_view("000001", refresh=True, get=lambda url: pages.get(int(url.rsplit("page=", 1)[1]), []), dart=lambda code: ([], None, None))
    kept = json.load(open(os.path.join(str(tmp_path / "기본분석" / "news"), "000001.json"), encoding="utf-8"))["news"]
    assert [n["id"] for n in kept] == ["o0", "o1", "r1", "m1"]


def _listed(pairs):
    return {SRV._norm_corp(n): c for n, c in pairs}


def test_fund_news_names_word_bounds_and_collisions(monkeypatch):
    # 영문 꼬리는 경계에서만 — 첫 판은 'KOREA ZINC INC' → 'KOREA Z', 'KISCO Corp.' → 'KIS'(→ 'KIS자산평가' 기사가 한국철강 것으로)
    monkeypatch.setattr(SRV, "_listed_names", lambda: {})
    for raw, want in [("KOREA ZINC INC", "KOREA ZINC"), ("KISCO Corp.", "KISCO"), ("AVACO CO., LTD.", "AVACO"), ("KoMiCo Ltd.", "KoMiCo"),
                      ("GnBS eco Co., Ltd.", "GnBS eco"), ("Genome&Company", "Genome&Company"), ("Woori Technology Inc.", "Woori Technology"),
                      ("TES Co., Ltd", "TES"), ("SIMPACInc", "SIMPAC"), ("KoreaGasCorporation", "KoreaGas"), ("LS ELECTRIC CO.,LTD.", "LS ELECTRIC")]:
        monkeypatch.setattr(SRV, "_corp_en", lambda code, raw=raw: raw)
        assert SRV._fund_names("000009", "시험")[-1] == want, raw
    # 짧은 꼴은 다른 상장사 이름의 앞머리가 아닐 때만 · 지주사는 줄기(POSCO · 포스코)도
    monkeypatch.setattr(SRV, "_corp_en", lambda code: None)
    monkeypatch.setattr(SRV, "_listed_names", lambda: _listed([("SK바이오팜", "326030"), ("SK바이오사이언스", "302440"), ("LS일렉트릭", "010120"),
                                                               ("POSCO홀딩스", "005490"), ("포스코인터내셔널", "047050"), ("포스코퓨처엠", "003670")]))
    assert "SK바이" not in SRV._fund_names("326030", "SK바이오팜") and "LS일렉" in SRV._fund_names("010120", "LS일렉트릭")
    ns = SRV._fund_names("005490", "POSCO홀딩스")
    assert "POSCO" in ns and "포스코" in ns and "포스코홀딩스" in ns
    # 짧은 이름 · 영문만 · 다른 상장사 이름에 든 이름은 낱말 경계일 때만(뒤에 조사 · 그룹 · 회장은 된다)
    hit = SRV._fnews_matcher("005490", ns)
    assert hit("포스코, 리튬 공장 준공") and hit("포스코그룹 회장 인사") and hit("포스코가 산다") and hit("POSCO홀딩스 3분기 실적") and hit("포스코 홀딩스 배당")
    assert not hit("포스코퓨처엠 급등") and not hit("포스코인터내셔널, 가스전") and not hit("포스코이앤씨 사고")
    monkeypatch.setattr(SRV, "_listed_names", lambda: _listed([("KISCO홀딩스", "001940"), ("한국철강", "104700"), ("테스", "095610")]))
    k = SRV._fnews_matcher("104700", ["한국철강", "KISCO"])
    assert k("KISCO 철근 값 올린다") and k("한국 철강 소식") and not k("KISCO홀딩스 배당") and not k("KIS자산평가 보고서")
    t = SRV._fnews_matcher("095610", ["테스", "TES"])
    assert t("TES, 장비 수주") and t("테스는 올랐다") and not t("Tesla 주가") and not t("latest TESTS") and not t("테스트 결과")


def test_fund_news_cap_keeps_big_day_items_and_next_day(monkeypatch, tmp_path):
    d0, d1, d2, d3 = _D(10), _D(9), _D(8), _D(1)                                # d2 −10% · 시장 0 — 큰 날
    px = {d0: 10000.0, d1: 10000.0, d2: 9000.0, d3: 9100.0}
    _news_company(tmp_path, monkeypatch, px, med={d1: 0.0, d2: 0.0, d3: 0.0}, name="시험사")
    monkeypatch.setattr(SRV, "_corp_en", lambda code: None)
    monkeypatch.setattr(SRV, "_listed_names", lambda: {})
    monkeypatch.setattr(SRV, "FNEWS_SHOW_REL", 2)
    monkeypatch.setattr(SRV, "FNEWS_SHOW_OTHER", 1)
    mk = lambda i, d, t: {"id": "n%d" % i, "dt": d, "title": t, "body": "", "n": 1, "src": "언론", "url": None}
    news = [mk(i, d3 + "09%02d" % i, "시험사 소식 %d" % i) for i in range(4)] + [mk(10 + i, d3 + "08%02d" % i, "다른 이야기 %d" % i) for i in range(2)] + [
        mk(20, d2 + "1000", "시험사 주가 급락"), mk(21, d2 + "1100", "먼 이야기"), mk(22, d1 + "1700", "시험사 실적 발표"), mk(23, d1 + "1600", "시험사 급락 마감")]
    cache = {"news": news, "disc": [{"d": d1, "rcept": "9", "title": "단일판매ㆍ공급계약체결", "flr": "x"}], "news_from": d0, "disc_src": "DART", "disc_at": None}
    v = SRV._fnews_assemble({"code": "000001", "name": "시험사"}, cache, px, {d1: 0.0, d2: 0.0, d3: 0.0}, ["시험사"], [])
    # 수 · 큰 날은 받아 둔 것 전부로 — 목록은 줄여도 큰 날 카드의 소식은 남는다(첫 판은 목록을 먼저 잘라 옛 큰 날이 비었다)
    assert v["counts"]["news"] == 10 and v["news_cut"] > 0
    b = next(x for x in v["big"] if x["d"] == d2)
    got = [v["items"][i]["title"] for i in b["items"]]
    assert got[0] == "시험사 주가 급락" and "시험사 실적 발표" in got and "단일판매ㆍ공급계약체결" in got     # 전날 17:00 기사 · 전날 공시(시각 모름)도 이튿날 카드에
    assert "시험사 급락 마감" not in got and "먼 이야기" not in got                                          # 장 마감 시황은 그날 이야기 · 이름 없는 기사는 카드 밖
    assert sum(1 for x in v["items"] if x["k"] == "news" and x["lv"] == "co" and x["dt"][:8] == d3) == 2         # 최근 이 회사 기사는 FNEWS_SHOW_REL 만큼
    late = next(x for x in v["items"] if x["title"] == "시험사 실적 발표")
    assert late["rd"] == d1 and late["rd2"] == d2 and late["chg2"] == -10.0
    assert v["cover"]["news"] == max(d0, _D(SRV.FNEWS_KEEP)) and v["cover"]["disc"] == _D(SRV.FNEWS_DISC_DAYS) and v["gaps"] == []


def test_fund_news_gaps_recorded_and_filled(monkeypatch, tmp_path):
    px = {_D(5): 100.0, _D(1): 101.0}
    _news_company(tmp_path, monkeypatch, px, name="시험사")
    monkeypatch.setattr(SRV, "_corp_en", lambda code: None)
    monkeypatch.setattr(SRV, "_listed_names", lambda: {})
    A, B, C, D, E = (_D(2) + "1000", "a"), (_D(3) + "1000", "b"), (_D(0) + "0900", "c"), (_D(1) + "0900", "d"), (_D(1) + "0800", "e")
    pg = lambda *its: _news_page([(i, dtm, "시험사 소식 " + i, "", 1) for dtm, i in its])
    run = lambda pages: SRV.fund_news_view("000001", refresh=True, get=lambda url: pages.get(int(url.rsplit("page=", 1)[1]), []), dart=lambda code: ([], None, None))
    p = os.path.join(str(tmp_path / "기본분석" / "news"), "000001.json")
    # 처음 — 쪽 한도에 걸리면 받은 기간은 본 가장 옛 기사부터
    monkeypatch.setattr(SRV, "FNEWS_PAGES", 1)
    v = run({1: pg(A, B), 2: pg((_D(4) + "1000", "z"))})
    assert v["cover"]["news"] == _D(3) and v["gaps"] == []
    # 다음 — 새 기사로 쪽 한도를 다 쓰고 받아 둔 기사에 못 닿으면 그 사이가 빠진 구간
    v = run({1: pg(C, D), 2: pg(E, A)})
    assert v["gaps"] == [[A[0], D[0]]]
    # 닿을 만하면 받아 둔 기사를 지나쳐 메운다 — 구간 안 기사 E 를 받고 구간은 지운다
    monkeypatch.setattr(SRV, "FNEWS_PAGES", 3)
    v = run({1: pg(C, D), 2: pg(E, A), 3: pg(B)})
    cache = json.load(open(p, encoding="utf-8"))
    assert v["gaps"] == [] and cache.get("gaps") == [] and "e" in {n["id"] for n in cache["news"]}


def test_fund_reports_drop_foreign_price_rows_and_reposts(monkeypatch):
    import re as _re
    d1, d2 = _D(5), _D(3)
    iso = lambda d: "%s-%s-%s 08:00" % (d[:4], d[4:6], d[6:])
    px = {d1: 268500.0, d2: 270000.0}
    rows = [{"date": iso(d2), "broker": "가증권", "title": "LS시험, HBM이 끌고 간다", "price_at": 270000, "channel": "가 채널"},
            {"date": iso(d2), "broker": "가증권", "title": "LS시험, HBM이 끌고 간다", "price_at": 270000, "channel": "나 채널"},   # 같은 글을 채널 둘이 옮겼다
            {"date": iso(d1), "broker": "나증권", "title": "LS시험 HBM 수요", "price_at": 268000},
            {"date": iso(d1), "broker": None, "title": "미 증시, 반도체주 강세", "price_at": 441000}]                               # 그날 종가와 64% 다르다 — 남의 글
    monkeypatch.setattr(SRV, "_rep_rows", lambda: {"by_code": {"000001": rows}})

    class _Nar:
        @staticmethod
        def hot_words(items, since, name, _o, top=24, code=None):
            n = {}
            for it in items:
                for w in _re.findall(r"[0-9A-Za-z가-힣]+", it["title"]):
                    n[w] = n.get(w, 0) + 1
            return [{"w": w, "n": k} for w, k in sorted(n.items(), key=lambda kv: -kv[1])]
    monkeypatch.setattr(SRV, "NAR", _Nar)
    R = SRV._fund_reports("000001", "LS시험", px, aliases=["LS시험"])
    assert R["px_bad"] == 1 and len(R["latest"]) == 3 and all("미 증시" not in (x["title"] or "") for x in R["latest"])
    assert R["hot"] == [{"w": "HBM", "n": 2}]                     # 옮긴 글은 한 번 · 'HBM이' 는 'HBM' · 이름 · '끌고' · '간다' 는 낱말이 아니다


def test_route_and_module_guard(monkeypatch, tmp_path):
    s = _src()
    assert 'if path == "/api/fundamental":' in s and "fundamental_view(q.get(\"code\", \"\"), refresh=refresh)" in s
    assert "refresh and not self._same_origin_get()" in s                   # 다시 조립은 이 PC 화면에서만
    _company(tmp_path, monkeypatch)
    monkeypatch.setattr(SRV, "FUND", None)
    v = SRV.fundamental_view("000001")
    assert v.get("module") and "기본분석.py" in v["error"]
