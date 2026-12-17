# -*- coding: utf-8 -*-
"""수출 추적 '이 회사' 칸(2026-12-10) — 생산자(수출추적.py screen · grade_why · probe · build_all dropped) · 관세청.캐시만 ·
서버 export_co_view(깔때기 자리 reach · 빠진 이유 · 월별 12개월 · 이번 분기 · 신호 묶음).
가짜 결과 · 가짜 보고서 프로필 · 임시 관세청 캐시만 쓴다. 바깥 호출(requests · urlopen)은 부르면 시험이 깨진다."""
import os, sys, json, copy, types, shutil, socket, subprocess, datetime as dt, importlib.util as ilu
import urllib.request
import pytest
import requests

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
_sp = ilu.spec_from_file_location("수출추적_회사_시험", os.path.join(BASE, "수출추적.py"))
X = ilu.module_from_spec(_sp); _sp.loader.exec_module(X)
_sv = ilu.spec_from_file_location("서버_수출회사_시험", os.path.join(BASE, "서버.py"))
SRV = ilu.module_from_spec(_sv); _sv.loader.exec_module(SRV)
K = X.K                                     # 관세청 모듈(sys.modules 하나 — 서버의 EXPM.K 와 같다)


def _boom(*a, **k):
    raise AssertionError("바깥 호출 — %r" % (a[:1],))


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    monkeypatch.setattr(requests, "get", _boom)
    monkeypatch.setattr(requests, "post", _boom)
    monkeypatch.setattr(urllib.request, "urlopen", _boom)


def _prof(hq=True, plants=(), products=()):
    return {"code": "000001", "name": "가짜", "report": "2025-12 사업보고서", "rcept": "20260317000001",
            "hq": {"sido": "11", "sgg": "서울특별시 종로구", "text": "서울특별시 종로구"} if hq else None,
            "plants": [{"sido": sd, "sgg": sg, "how": "주소"} for sd, sg in plants],
            "products": [dict(p) for p in products], "export_share": None, "countries": []}


def _pr(name, hits, hs=("845710",)):
    return {"name": name, "hs": list(hs), "hits": hits}


def _screen(monkeypatch, prof, industry):
    monkeypatch.setattr(X, "profile", lambda S, c: copy.deepcopy(prof))
    return X.screen(None, {"code": "000001", "name": "가짜"}, industry)


# ---------------------------------------------------------------- 1단계 거르기(screen)
def test_industry_fixture_assumptions():
    # 아래 시험이 기대는 업종표 — 공작기계는 기계 업종 품목, 강관은 아니다, '가짜업종'은 어느 품목에도 없다
    assert X.industry_ok("공작기계", "기계") and not X.industry_ok("강관", "기계")
    assert not X.industry_ok("공작기계", "가짜업종") and not X._industry_has_items("가짜업종")
    assert X._industry_has_items("기계") and X._industry_has_items("")


def test_screen_passes_and_filters_unfit_products(monkeypatch):
    p, why = _screen(monkeypatch, _prof(products=[_pr("공작기계", 3), _pr("강관", 4)]), "기계")
    assert why is None and p["industry"] == "기계"
    assert [x["name"] for x in p["products"]] == ["공작기계"]          # 업종에 안 맞는 강관은 통로 찾기 전에 뺀다


def test_screen_all_products_unfit_industry(monkeypatch):
    prof = _prof(plants=[("41", "경기도 화성시"), ("11", "서울특별시 종로구")], products=[_pr("공작기계", 3), _pr("강관", 1)])
    p, why = _screen(monkeypatch, prof, "가짜업종")
    assert p is not None and why["stage"] == 1 and why["kind"] == "no_product"
    assert why["lines"] == ["주력 제품을 못 잡음 — 사전에 걸린 낱말 공작기계 3번 · 강관 1번: 모두 업종(가짜업종) 품목이 아니라 뺐다",
                            "업종(가짜업종) 제품은 HS 사전(%d개 품목)에 없다 · 거점은 잡힘: 본사 서울특별시 종로구 · 공장 후보 1곳" % len(X.HS_DICT)]
    assert why["hq"] == "서울특별시 종로구" and why["plants"] == ["경기도 화성시"] and why["n_plants"] == 1   # 본사와 같은 시군구는 공장 후보에서 뺀다
    assert why["found"] == [{"name": "공작기계", "hits": 3, "fit": False}, {"name": "강관", "hits": 1, "fit": False}]
    assert why["report"] == "2025-12 사업보고서" and why["industry"] == "가짜업종"


def test_screen_some_unfit_rest_only_once(monkeypatch):
    _, why = _screen(monkeypatch, _prof(products=[_pr("강관", 3), _pr("공작기계", 1)]), "기계")
    assert why["kind"] == "no_product"
    assert why["lines"][0].endswith(": 업종(기계)에 안 맞는 품목을 빼면 2번↑ 나온 것이 없다")
    assert why["lines"][1] == "거점은 잡힘: 본사 서울특별시 종로구"                 # 기계는 사전에 품목이 있다 — 그 말은 안 붙인다
    assert [f["fit"] for f in why["found"]] == [False, True]


def test_screen_products_only_once_and_none(monkeypatch):
    _, why = _screen(monkeypatch, _prof(products=[_pr("공작기계", 1), _pr("강관", 1)]), "")
    assert why["lines"][0] == "주력 제품을 못 잡음 — 사전에 걸린 낱말 공작기계 1번 · 강관 1번: 모두 한 번씩만 나와 주력 제품으로 안 본다(2번↑)"
    _, why = _screen(monkeypatch, _prof(products=[_pr("강관", 1), _pr("공작기계", 1)]), "기계")      # 업종에 안 맞는 게 섞여도 모두 1번이면
    assert why["lines"][0].endswith(": 모두 한 번씩만 나와 주력 제품으로 안 본다(2번↑)")          # 업종 탓이 아니다
    _, why = _screen(monkeypatch, _prof(), "기계")
    assert why["lines"][0] == "주력 제품을 못 잡음 — 보고서 '사업의 내용'에 HS 사전(%d개 품목) 제품 낱말이 하나도 없다" % len(X.HS_DICT)
    assert why["found"] == []


def test_screen_site_missing(monkeypatch):
    _, why = _screen(monkeypatch, _prof(hq=False, products=[_pr("공작기계", 4)]), "기계")
    assert why["kind"] == "no_site"
    assert why["lines"] == ["거점을 못 잡음 — 보고서에서 본사·공장 주소를 관세청 시군구 이름에 맞추지 못했다", "주력 제품은 잡힘: 공작기계 4번"]
    _, why = _screen(monkeypatch, _prof(hq=False), "")
    assert why["kind"] == "no_both" and why["lines"][1] == "거점도 못 잡음 — 본사·공장 주소를 관세청 시군구에 못 맞췄다"
    assert why["hq"] is None and why["plants"] == []


def test_screen_caps_lists_and_no_report(monkeypatch):
    prof = _prof(plants=[("41", "경기도 시%d" % i) for i in range(8)], products=[_pr("강관", 9 - i) for i in range(8)])
    _, why = _screen(monkeypatch, prof, "기계")
    assert len(why["plants"]) == 6 and why["n_plants"] == 8 and len(why["found"]) == 6
    assert why["lines"][0].count("번") == 4                         # 낱말은 넷까지만 글로
    monkeypatch.setattr(X, "profile", lambda S, c: None)
    p, why = X.screen(None, {"code": "000001", "name": "가짜"}, "기계")
    assert p is None and why["kind"] == "no_report" and why["lines"][0].startswith("보고서가 없음 — ")


# ---------------------------------------------------------------- HS 사전 넓힘(2026-12-10): 정유 · 석유화학 · 철강 판재 · 완성차 · 패널사 · 가전
def _hits_of(text):
    return {nm: len(__import__("re").findall(rx, text)) for rx, nm, _ in X.HS_DICT if __import__("re").search(rx, text)}


def _fake_report(biz, over="본점 소재지 : 울산광역시 남구 고사동 110"):
    sec = [{"norm": "회사의 개요", "file": "o.txt"}, {"norm": "사업의 내용", "file": "b.txt"}]
    c = {"code": "096770", "name": "가짜정유", "reports": [{"label": "사업보고서", "tag": "", "stamp": "2025-12", "rcept": "1",
                                                          "sections": sec}]}
    S = types.SimpleNamespace(read_section=lambda c, r, fn: over if fn == "o.txt" else biz)
    return S, c


def test_dict_every_item_paired_and_six_digit():
    names = [nm for _, nm, _ in X.HS_DICT]
    assert len(names) == len(set(names))
    for rx, nm, hs in X.HS_DICT:
        assert nm in X.INDUSTRY_OK, nm                          # 품목마다 업종 짝이 있다(없으면 아무 업종에나 붙는다)
        assert hs and all(len(h) == 6 and h.isdigit() for h in hs) and len(hs) == len(set(hs)), nm


def test_new_items_words():
    h = _hits_of("휘발유 · 경유 · 등유 · 항공유 · 윤활기유를 만들고 석유제품을 수출한다. 홍콩을 경유하여 판다.")
    assert h["석유제품"] == 6                                     # '경유하여'(거쳐)는 안 센다
    h = _hits_of("에틸렌 · 프로필렌 · 부타디엔, 폴리에틸렌 · 폴리프로필렌, 에틸렌 글리콜, 알킬벤젠 · 벤젠 · 파라자일렌 · PX")
    assert h["기초유분"] == 3                                     # 폴리- · 글리콜은 기초유분이 아니다
    assert h["폴리에틸렌·폴리프로필렌"] == 2 and h["방향족"] == 3       # 알킬벤젠(LAB)은 방향족으로 안 센다
    assert _hits_of("HDPE · LLDPE · PP 와 PE, PER · OPEX · PET")["폴리에틸렌·폴리프로필렌"] == 4
    assert _hits_of("SBR · BR · EPDM · NB라텍스 · 합성고무 · ABS")["합성고무"] == 5
    h = _hits_of("열연 · 후판 · 냉연 · 아연도금 · 컬러강판 · 석도강판")
    assert (h["열연강판"], h["후판"], h["냉연·도금 강판"]) == (1, 1, 4)
    assert _hits_of("승용차 · SUV · RV 와 전기차 · 친환경차, 완성차 업체")["완성차"] == 6
    assert _hits_of("OLED · LCD · OLED패널")["OLED·LCD 패널"] == 3
    assert _hits_of("냉장고 · 세탁기 · 에어컨 · 건조기 · 식기 세척기")["냉장고·세탁기·에어컨"] == 5


@pytest.mark.parametrize("item,ok,no", [
    ("석유제품", ["석유와가스"], ["화학", "가스유틸리티", "항공사"]),
    ("기초유분", ["화학", "석유와가스"], ["철강"]),
    ("합성고무", ["화학"], ["자동차부품", "석유와가스"]),
    ("ABS 수지", ["화학"], ["자동차부품"]),                         # 부품사 ABS(제동장치)는 수지가 아니다
    ("냉연·도금 강판", ["철강", "비철금속"], ["자동차부품"]),
    ("열연강판", ["철강"], ["비철금속"]),
    ("완성차", ["자동차"], ["자동차부품", "운송"]),                   # 부품사의 '완성차 업체' 문장은 안 붙는다
    ("OLED·LCD 패널", ["디스플레이패널"], ["디스플레이장비및부품", "반도체와반도체장비"]),
    ("디스플레이 패널", ["디스플레이장비및부품"], ["디스플레이패널"]),  # 옛 품목 짝은 그대로
    ("냉장고·세탁기·에어컨", ["전자제품"], ["가정용기기와용품"]),
    ("탄약", ["비철금속", "우주항공과국방"], ["철강"]),                 # 풍산(비철금속)
])
def test_new_industry_pairs(item, ok, no):
    assert all(X.industry_ok(item, i) for i in ok) and not any(X.industry_ok(item, i) for i in no)


@pytest.mark.parametrize("ind", ["석유와가스", "자동차", "디스플레이패널", "전자제품"])
def test_industry_now_has_items(ind):
    assert X._industry_has_items(ind)                           # '업종(X) 제품은 HS 사전에 없다' 줄이 안 붙는다


def test_refinery_report_passes_screen():
    biz = ("당사는 원유를 정제하여 휘발유, 경유, 등유, 항공유를 생산한다. 윤활기유는 별도 공장에서 만든다. 석유제품 수출 비중은 60%다. "
           "방향족 공장에서 파라자일렌(PX)과 벤젠을 생산한다. 2차전지 사업도 한다.")
    S, c = _fake_report(biz)
    p, why = X.screen(S, c, "석유와가스")
    assert why is None and p["hq"]["sgg"] == "울산광역시 남구"
    assert [(x["name"], x["hits"]) for x in p["products"]] == [("석유제품", 6), ("방향족", 3)]   # 2차전지(업종 불일치)는 뺀다
    _, prods, hs_all = X._plan(p)
    assert [x["name"] for x in prods] == ["석유제품"] and [h for h, _ in hs_all] == ["271012", "271019"]   # 방향족 3번은 5번 미만
    p, why = X.screen(S, c, "화학")                              # 화학사면 석유제품은 업종 불일치, 방향족만 남는다
    assert why is None and [x["name"] for x in p["products"]] == ["방향족", "2차전지"]
    p, why = X.screen(S, c, "가스유틸리티")                        # LPG 수입·유통사 — 정유 낱말이 있어도 안 붙는다
    assert why["kind"] == "no_product" and not any(f["fit"] for f in why["found"])
    assert why["lines"][1].startswith("업종(가스유틸리티) 제품은 HS 사전(%d개 품목)에 없다" % len(X.HS_DICT))


def test_parts_maker_does_not_get_cars():
    S, c = _fake_report("완성차 업체에 납품한다. 완성차 생산 회복과 전기차 · 친환경차 비중 확대. 자동차 부품 · 변속기 · 제동장치를 만든다.")
    p, why = X.screen(S, c, "자동차부품")
    assert why is None and [x["name"] for x in p["products"]] == ["자동차부품"]
    p, why = X.screen(S, c, "자동차")
    assert why is None and p["products"][0]["name"] == "완성차"


# ---------------------------------------------------------------- 신뢰도 한 줄
@pytest.mark.parametrize("v,g,part", [
    ({"corr": 0.9, "n": 5, "coverage": 30}, "C", "짝 5개(6개↑ 필요)"),
    ({"corr": None, "n": 0, "coverage": None}, "C", "짝 0개"),
    ({"corr": 0.9, "n": 10, "coverage": None}, "C", "연결 매출을 못 읽어"),
    ({"corr": 0.9, "n": 10, "coverage": 3.2}, "C", "매출의 3.2%뿐 — 5% 미만"),
    ({"corr": 0.9, "n": 10, "coverage": 923}, "C", "매출의 923% — 150%를 넘으면"),
    ({"corr": 0.1, "n": 10, "coverage": 30}, "C", "매출과 같이 안 움직임 — 통관 ↔ 매출 증가율 상관 0.10(10분기), 0.3 미만"),
    ({"corr": 0.48, "n": 10, "coverage": 19}, "B", "상관 0.48(10분기) · 수출/매출 19% — B(상관 0.3↑). A 는 상관 0.6↑ · 8분기↑"),
    ({"corr": 0.7, "n": 7, "coverage": 40}, "B", "— B(상관 0.3↑)"),
    ({"corr": 0.7, "n": 9, "coverage": 40}, "A", "상관 0.70(9분기) · 수출/매출 40% — A(상관 0.6↑ · 8분기↑)"),
])
def test_grade_why_follows_grade(v, g, part):
    gg, line = X.grade_why(v)
    assert gg == g == X._grade(v) and part in line


def test_kusd_words():
    assert [X._kusd(v) for v in (None, 0, 5, 10, 270, 300, 123456)] == \
        ["0", "0", "0.5만 달러", "1만 달러", "27만 달러", "30만 달러", "1.2억 달러"]


# ---------------------------------------------------------------- 2단계(그 주소에서 수출) 이유
PROF = {"hq": {"sido": "30", "sgg": "대전광역시 유성구"},
        "plants": [{"sido": "41", "sgg": "경기도 화성시"}, {"sido": "30", "sgg": "대전광역시 유성구"}],
        "products": [_pr("디스플레이 패널", 12, ("852491",)), _pr("반도체", 4, ("854231", "852491"))],
        "report": "2025-12 사업보고서"}
LOG = [{"sgg": "대전광역시 유성구", "hs": "852491", "item": "디스플레이 패널", "kusd": 270.0},
       {"sgg": "경기도 화성시", "hs": "852491", "item": "디스플레이 패널", "kusd": 0}]
HEAD = "그 주소에서 수출이 안 찍힘 — 2025년 한 해 거점 2곳 × 디스플레이 패널(HS 1개), 모든 조합이 30만 달러 미만"


def test_probe_doc_keeps_plan_and_best():
    pb = X._probe_doc(PROF, list(LOG), "2025")
    assert pb["year"] == "2025" and pb["min_kusd"] == 300 and pb["n_hs"] == 1 and pb["tried"] == 2 and pb["miss"] == 0
    assert pb["sites"] == ["경기도 화성시", "대전광역시 유성구"]
    assert pb["used"] == [{"name": "디스플레이 패널", "hits": 12, "hs": ["852491"]}]     # 반도체 4번 < 5번 — 안 떠본다
    assert [b["kusd"] for b in pb["best"]] == [270.0, 0]


def test_channel_why_lines():
    pb = X._probe_doc(PROF, list(LOG), "2025")
    assert X.channel_why(PROF, pb) == [HEAD, "가장 큰 조합: 대전광역시 유성구 × 디스플레이 패널(HS 852491) 27만 달러"]
    zero = X._probe_doc(PROF, [dict(x, kusd=0) for x in LOG], "2025")
    assert X.channel_why(PROF, zero)[1] == "떠본 2조합 모두 0 — 이 주소에선 이 품목 수출이 안 잡힌다(신고서의 제조장소가 다른 곳일 수 있다)"
    assert X.channel_why(PROF, None, "2025") == [HEAD, "조합별 값은 이 결과에 없다(관세청 캐시에도 없음) — 다음 갱신부터 남는다"]
    miss = X._probe_doc(PROF, list(LOG[:1]), "2025", miss=1)
    assert X.channel_why(PROF, miss)[1].endswith("27만 달러 · 캐시에 없는 조합 1개는 모름")
    weak = dict(PROF, products=[_pr("반도체", 4)])
    assert X.channel_why(weak, None, "2025") == ["통로를 떠보지 않음 — 주력 제품 낱말이 5번↑ 나와야 관세청에 묻는다(가장 많이 나온 반도체 4번)"]


def _cache_rows(sd, hs, rows, year="2025"):
    p = {"strtYymm": "%s01" % year, "endYymm": "%s12" % year, "HsSgn": hs, "sidoCd": sd}
    path = K._path("시군구품목별", p)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(rows, fh, ensure_ascii=False)


ROWS_30 = [{"sggNm": "대전광역시 유성구", "expUsdAmt": 200.0}, {"sggNm": "대전광역시 유성구", "expUsdAmt": 70.0},
           {"sggNm": "대전광역시 서구", "expUsdAmt": 5000.0}]


def test_probe_cached_reads_cache_only(monkeypatch, tmp_path):
    monkeypatch.setattr(K, "CACHE", str(tmp_path / "관세청"))
    assert X.probe_cached(PROF, "2025") is None                     # 캐시에 아무것도 없으면 모른다
    _cache_rows("30", "852491", ROWS_30)
    pb = X.probe_cached(PROF, "2025")
    assert pb["tried"] == 1 and pb["miss"] == 1 and pb["year"] == "2025"        # 경기(41)는 캐시에 없다
    assert pb["best"] == [{"sgg": "대전광역시 유성구", "hs": "852491", "item": "디스플레이 패널", "kusd": 270.0}]
    assert X.channel_why(PROF, pb) == [HEAD, "가장 큰 조합: 대전광역시 유성구 × 디스플레이 패널(HS 852491) 27만 달러 · 캐시에 없는 조합 1개는 모름"]


class _Resp:
    status_code = 200
    text = ("<response><header><resultCode>00</resultCode><resultMsg>OK</resultMsg></header><body><items>"
            "<item><priodTitle>2025.01</priodTitle><sggNm>울산광역시 남구</sggNm><hsSgn>850423</hsSgn><expUsdAmt>1,234</expUsdAmt></item>"
            "</items></body></response>")


def test_cache_only_reads_what_get_wrote(monkeypatch, tmp_path):
    monkeypatch.setattr(K, "CACHE", str(tmp_path / "관세청"))
    monkeypatch.setattr(K, "_key", lambda: "k")
    monkeypatch.setattr(K.time, "sleep", lambda s: None)
    calls = []
    monkeypatch.setattr(requests, "get", lambda url, params=None, timeout=None: calls.append(params) or _Resp())
    rows = K.시군구품목별("202501", "202512", "850423", "31")
    assert len(calls) == 1 and rows[0]["expUsdAmt"] == 1234.0
    monkeypatch.setattr(requests, "get", _boom)
    assert K.캐시만("시군구품목별", "202501", "202512", HsSgn="850423", sidoCd="31") == rows
    assert K.캐시만("시군구품목별", "202501", "202512", HsSgn="999999", sidoCd="31") is None
    assert K.캐시만("시군구품목별", "202401", "202512", HsSgn="850423", sidoCd="31") is None      # 2024년 구간이 없다


def test_build_one_without_channel_keeps_probe(monkeypatch):
    prof = copy.deepcopy(PROF)
    prof["products"][0]["hs"] = ["852491", "852492"]
    seen = []

    def rows(sd, h, a, b):
        seen.append((sd, h, a, b))
        return [{"sggNm": "대전광역시 유성구", "expUsdAmt": 120.0}, {"sggNm": "대전광역시 유성구", "expUsdAmt": 150.0}] if sd == "30" and h == "852491" else []
    monkeypatch.setattr(X, "_rows", rows)
    r = X.build_one(None, {"code": "000004", "name": "통로없음"}, prof)
    year = X._spans()[0][0][:4]
    assert r["status"] == "통로 없음" and r["channels"] == [] and r["profile"] is prof
    assert len(seen) == 4 and {s[2] for s in seen} == {year + "01"}         # 거르기 해 한 번씩만(통로가 없으니 앞뒤 해는 안 부른다)
    pb = r["probe"]
    assert pb["year"] == year and pb["tried"] == 4 and pb["n_hs"] == 2
    assert pb["best"][0] == {"sgg": "대전광역시 유성구", "hs": "852491", "item": "디스플레이 패널", "kusd": 270.0}


def test_build_all_records_dropped(monkeypatch, tmp_path):
    monkeypatch.setattr(X, "CACHE", str(tmp_path))
    comps = [{"code": c, "name": n, "reports": []} for c, n in (("000001", "남음"), ("000002", "빠짐"), ("000003", "실패"))]
    S = types.SimpleNamespace(INDEX={"companies": comps}, sector_map=lambda: {"stocks": {"000002": {"industry": "은행"}}})
    inds = {}

    def screen(S_, c, industry):
        inds[c["code"]] = industry
        if c["code"] == "000002":
            return None, {"stage": 1, "kind": "no_product", "lines": ["주력 제품을 못 잡음 — 가짜"], "report": "r", "industry": industry,
                          "hq": None, "plants": [], "found": []}
        if c["code"] == "000003":
            raise ValueError("boom")
        return {"products": []}, None
    monkeypatch.setattr(X, "screen", screen)
    monkeypatch.setattr(X, "build_one", lambda S_, c, p: {"code": c["code"], "name": c["name"], "status": "ok", "signals": {"last": "202608"}})
    items = X.build_all(S, progress=lambda *a: None)
    assert [x["code"] for x in items] == ["000001"] and inds["000002"] == "은행"
    with open(tmp_path / "result.json", "r", encoding="utf-8") as fh:
        d = json.load(fh)
    assert d["month"] == "202608" and [x["code"] for x in d["items"]] == ["000001"]
    dr = {x["code"]: x for x in d["dropped"]}
    assert set(dr) == {"000002", "000003"}
    assert dr["000002"]["name"] == "빠짐" and dr["000002"]["kind"] == "no_product" and dr["000002"]["industry"] == "은행"
    assert dr["000003"]["kind"] == "error" and dr["000003"]["stage"] is None
    assert dr["000003"]["lines"] == ["이번 계산에서 실패 — ValueError: boom"]


# ---------------------------------------------------------------- 서버 회사 칸(export_co_view)
def _mon(last="202608", n=24, v=100.0):
    out, y, m = {}, int(last[:4]), int(last[4:])
    for _ in range(n):
        out["%04d%02d" % (y, m)] = v
        y, m = (y - 1, 12) if m == 1 else (y, m - 1)
    return dict(sorted(out.items()))


def _ok(code, name, grade="B", corr=0.48, cov=19.0, state="가속", y3=54.0, unit=28.0, reported=False, last="202608"):
    ser = _mon()
    ser["202510"], ser["202411"] = 0.0, 0.0             # 2025-10 = 0(전년 100 → −100%) · 2025-11 의 전년(2024-11) = 0(증감 없음)
    ser["202608"] = 150.0
    ser = {k: v for k, v in ser.items() if k <= last}   # last < 결과 달 = 이 회사 통로에 그 뒤 관세청 행이 없다(실제: 한미반도체 2026-06)
    return {"code": code, "name": name, "status": "ok", "grade": grade, "series": dict(ser), "series_long": ser,
            "profile": {"report": "2025-12 사업보고서", "hq": {"sido": "31", "sgg": "울산광역시 남구"}, "plants": [], "products": ["변압기"]},
            "channels": [{"sido": "31", "sgg": "울산광역시 남구", "hs": "850423", "item": "변압기", "hsName": "변압기", "t12": 10.0, "share": 100.0}],
            "signals": {"last": last, "y3": y3, "state": state},
            "validation": {"corr": corr, "n": 10, "coverage": cov, "pairs": [], "last_rev_q": "2026Q2"},
            "aligned": {"cur_q": "2026Q3", "prev_q": "2026Q2", "months": [m for m in ("202607", "202608") if m <= last], "reported": reported,
                        "cur": 54.0 if last >= "202607" else None,
                        "prev": 11.0, "acc": 43.0, "est": 7.0, "err": 37.0, "lumpy": False, "state": state,
                        "qs": [{"q": "2025Q4", "x": 10.0, "r": 8.0}, {"q": "2026Q1", "x": 12.0, "r": 9.0}, {"q": "2026Q2", "x": 11.0, "r": 10.0},
                               {"q": "2026Q3", "x": 54.0, "r": None, "now": True, "n": 2}]},
            "partial": {"months": ["202607", "202608"], "yoy": 54.0},
            "national": [{"hs": "850423", "unit_yoy": unit, "name": "변압기", "top": [["US", 60.0], ["CN", 20.0]]}]}


def _none(code, name, probe=True):
    x = {"code": code, "name": name, "status": "통로 없음", "channels": [], "profile": copy.deepcopy(PROF)}
    if probe:
        x["probe"] = X._probe_doc(PROF, list(LOG), "2025")
    return x


REP_Q3 = {"stamp": "2026-09", "label": "분기보고서", "tag": "", "rcept": "20261121000123", "sections": []}     # 결과 계산(11-20) 뒤 접수
NAMES = {"000001": "믿음", "000002": "빠짐", "000003": "다시읽음", "000004": "통로없음", "000005": "옛통로", "000006": "캐시없음",
         "000007": "짧음", "000008": "따로", "000009": "늦게"}


def _result():
    items = [_ok("000001", "믿음"), _none("000004", "통로없음"), _none("000005", "옛통로", probe=False), _none("000006", "캐시없음", probe=False),
             {"code": "000007", "name": "짧음", "status": "ok", "signals": None, "series": _mon(n=5), "profile": {}, "channels": []},
             _ok("000008", "따로", grade="C", corr=0.1, cov=30.0, last="202606")]
    dropped = [{"code": "000002", "name": "빠짐", "stage": 1, "kind": "no_product",
                "lines": ["주력 제품을 못 잡음 — 사전에 걸린 낱말 라면 2번: 모두 업종(은행) 품목이 아니라 뺐다", "거점은 잡힘: 본사 경기도 성남시"],
                "report": "2025-12 사업보고서", "industry": "은행", "hq": "경기도 성남시", "plants": ["경기도 화성시"], "n_plants": 3,
                "found": [{"name": "라면", "hits": 2, "fit": False}]}]
    return {"at": "2026-11-20T03:00", "month": "202608", "n_all": 9, "items": items, "dropped": dropped}


@pytest.fixture
def world(monkeypatch, tmp_path):
    return _setup(monkeypatch, tmp_path)


def _setup(monkeypatch, tmp_path):
    for mod, k in ((requests, "get"), (requests, "post"), (urllib.request, "urlopen")):
        monkeypatch.setattr(mod, k, _boom)
    d = _result()
    monkeypatch.setattr(SRV, "export_view", lambda: d)
    monkeypatch.setitem(SRV._EXP, "mt", 1.0)
    SRV.EXP_CO.update(key=None, d={})
    comps = [{"code": c, "name": n, "reports": [REP_Q3] if c == "000001" else [], "sections": []} for c, n in NAMES.items()]
    monkeypatch.setitem(SRV.INDEX, "companies", comps)
    monkeypatch.setitem(SRV.INDEX, "built", 5)
    monkeypatch.setattr(SRV, "_listed_names", lambda: {SRV._norm_corp("없는회사"): "123450"})
    monkeypatch.setattr(SRV, "corp_code_of", lambda code: "00999999" if code == "123450" else None)
    monkeypatch.setattr(SRV, "sector_map", _boom)                     # 업종표는 캐시만(_exp_sect_cached) — 네이버로 다시 받지 않는다
    monkeypatch.setattr(SRV, "_exp_sect_cached", lambda: {"000003": {"industry": "가짜업종"}, "000009": {"industry": "기계"}})
    profs = {"000003": _prof(products=[_pr("공작기계", 3)]), "000009": _prof(products=[_pr("공작기계", 3)])}
    monkeypatch.setattr(SRV.EXPM, "profile", lambda S, c: copy.deepcopy(profs.get(c["code"])))
    monkeypatch.setattr(K, "CACHE", str(tmp_path / "관세청"))
    return d


def test_ab_company_full_panel(world):
    r = SRV.export_co_view("000001")
    assert r["reach"] == 3 and r["grade"] == "B" and r["lines"] == [] and r["src"] == "결과"
    assert r["grade_line"].startswith("상관 0.48(10분기) · 수출/매출 19% — B")
    assert r["code"] == "000001" and r["name"] == "믿음" and r["basis"] == "202608" and r["at"] == "2026-11-20T03:00"
    assert r["stages"] == SRV.EXP_STAGES and r["n"] == [9, 6, 2, 1]
    assert r["item"]["code"] == "000001" and r["last"] == "202608"
    ms = r["months"]
    assert [m["ym"] for m in ms][:2] == ["202509", "202510"] and ms[-1]["ym"] == "202608" and len(ms) == 12
    by = {m["ym"]: m for m in ms}
    assert by["202510"]["v"] == 0 and by["202510"]["yoy"] == -100.0
    assert by["202511"]["ly"] == 0 and by["202511"]["yoy"] is None
    assert by["202608"]["yoy"] == pytest.approx(50.0)
    now = r["now"]
    assert now["cur_q"] == "2026Q3" and now["months_label"] == "7~8월" and now["reported"] is False and now["cur"] == 54.0
    assert now["due"] == SRV.EXL.due_label("2026Q3", dt.date.today())
    assert now["filed"] == {"label": "분기보고서", "date": "2026-11-21", "when": "after"}   # 결과 계산 뒤에 수집된 그 분기 보고서
    assert now["after"] == {"label": "7~8월", "yoy": 54.0}
    assert r["groups"] == {"chips": [{"k": "state", "label": "가속"}, {"k": "up", "label": "이익에 우호적 · 단가 +28%"}], "note": ""}


def test_c_company_says_why(world):
    r = SRV.export_co_view("000008")
    assert r["reach"] == 2 and r["grade"] == "C"
    assert r["lines"] == ["매출과 같이 안 움직임 — 통관 ↔ 매출 증가율 상관 0.10(10분기), 0.3 미만"] == [r["grade_line"]]
    assert r["groups"]["note"].startswith("신뢰도 C — ") and [c["k"] for c in r["groups"]["chips"]] == ["state"]
    # 통로 기록이 결과 달(8월)보다 먼저(6월) 끝남 — 표는 0 으로 채우지 않고 6월에서 끝난다(관세청 행 없음 = 0 인지 아직 안 냈는지 모른다)
    assert r["last"] == "202606" and r["basis"] == "202608" and r["months"][-1]["ym"] == "202606"


def test_q_report_when_against_result_time():
    c = {"reports": [{"stamp": "2026-09", "label": "분기보고서", "tag": "", "rcept": "20261114000001"}]}
    assert SRV._exp_q_report(c, "2026Q3", "2026-11-16T00:28") == {"label": "분기보고서", "date": "2026-11-14", "when": "before"}
    assert SRV._exp_q_report(c, "2026Q3", "2026-11-14T00:28")["when"] == "same"
    assert SRV._exp_q_report(c, "2026Q3", "2026-11-13T00:28")["when"] == "after"
    assert SRV._exp_q_report(c, "2026Q3")["when"] is None and SRV._exp_q_report(c, "2026Q2", "2026-11-16") is None


def test_dropped_record_from_result(world):
    r = SRV.export_co_view("000002")
    assert r["reach"] == 0 and r["src"] == "결과" and r["lines"] == world["dropped"][0]["lines"]
    assert r["drop"] == {"kind": "no_product", "report": "2025-12 사업보고서", "industry": "은행", "hq": "경기도 성남시", "plants": ["경기도 화성시"], "n_plants": 3,
                         "found": [{"name": "라면", "hits": 2, "fit": False}]}
    assert "item" not in r and "months" not in r


def test_old_result_rescreens_report(world):
    r = SRV.export_co_view("000003")
    assert r["reach"] == 0 and r["src"] == "보고서 다시 읽음" and r["drop"]["kind"] == "no_product"
    assert r["lines"][0] == "주력 제품을 못 잡음 — 사전에 걸린 낱말 공작기계 3번: 모두 업종(가짜업종) 품목이 아니라 뺐다"
    r = SRV.export_co_view("000009")                                  # 지금 보고서로는 통과 — 결과를 만든 뒤에 수집됐다
    assert r["reach"] == 0 and r["drop"]["kind"] == "missing"
    assert r["lines"][0] == "이번 결과에 없음 — 지금 보고서로는 거점·주력 제품이 잡히는데 2026-11-20T03:00 계산에 안 들어갔다"
    assert r["lines"][1].startswith("결과를 만든 뒤에 수집됐거나")
    assert r["drop"] == {"kind": "missing", "report": "2025-12 사업보고서", "industry": "기계", "hq": "서울특별시 종로구", "plants": [],   # 잡힌 거점 · 제품도 보인다
                         "n_plants": 0, "found": [{"name": "공작기계", "hits": 3, "fit": True}]}
    world["partial"] = True                                           # 손으로 띄운 '전체' 가 도는 중 — 차례가 아직 안 왔을 수 있다
    SRV.EXP_CO.update(key=None, d={})
    assert SRV.export_co_view("000009")["lines"][1] == "부분 결과(계산 중이거나 중간에 멈춤) — 이 회사 차례가 아직 안 왔을 수 있다"
    world["stopped"] = "관세청 하루 한도 — 500/995에서 멈춤"
    SRV.EXP_CO.update(key=None, d={})
    assert SRV.export_co_view("000009")["lines"][1] == "관세청 하루 한도 — 500/995에서 멈춤"


def test_no_channel_with_probe(world):
    r = SRV.export_co_view("000004")
    assert r["reach"] == 1 and r["src"] == "결과" and r["probe"]["tried"] == 2
    assert r["lines"] == [HEAD, "가장 큰 조합: 대전광역시 유성구 × 디스플레이 패널(HS 852491) 27만 달러"]


def test_no_channel_old_result_reads_customs_cache(world):
    _cache_rows("30", "852491", ROWS_30)
    r = SRV.export_co_view("000005")
    assert r["reach"] == 1 and r["src"] == "관세청 캐시 다시 읽음" and r["probe"]["year"] == "2025"      # 결과 달 2026-08 → 거르기 해 2025
    assert r["lines"][1] == "가장 큰 조합: 대전광역시 유성구 × 디스플레이 패널(HS 852491) 27만 달러 · 캐시에 없는 조합 1개는 모름"
    r = SRV.export_co_view("000006")                                  # 같은 계획이라 같은 캐시를 읽는다 — 캐시를 지우면 모른다고 적는다
    assert r["src"] == "관세청 캐시 다시 읽음"
    for f in os.listdir(K.CACHE):
        os.remove(os.path.join(K.CACHE, f))
    SRV.EXP_CO.update(key=None, d={})
    r = SRV.export_co_view("000006")
    assert r["reach"] == 1 and r["src"] == "결과" and r["probe"] is None
    assert r["lines"] == [HEAD, "조합별 값은 이 결과에 없다(관세청 캐시에도 없음) — 다음 갱신부터 남는다"]


def test_probe_year_follows_build_date():
    # 생산자(_spans)는 '계산한 날의 지난달이 든 해의 작년'을 거른다 — 결과 달이 아니라 만든 날로
    assert SRV._exp_probe_year({"at": "2026-11-16T00:28"}, "202610") == "2025"
    assert SRV._exp_probe_year({"at": "2027-01-20T03:00"}, "202611") == "2025"
    assert SRV._exp_probe_year({"at": "2027-02-05T01:00"}, "202612") == "2026"     # 1월 치가 나오기 전 2월 계산
    assert SRV._exp_probe_year({}, "202608") == "2025" and SRV._exp_probe_year({}, None) is None


def test_short_record(world):
    r = SRV.export_co_view("000007")
    assert r["reach"] == 1 and r["lines"] == ["수출은 찍히나 기록이 5개월뿐 — 15개월↑ 있어야 전년 같은 달 대비 증가율 신호를 낸다"]


def test_outside_collection(world):
    r = SRV.export_co_view(q="없는회사")
    assert r["reach"] == -1 and r["code"] == "123450" and r["name"] == "없는회사"
    assert r["lines"][0].startswith("수집 밖 — 기업추적이 보고서를 모으는 9곳에 없다")
    assert r["lines"][1].startswith("DART 상장사 목록에는 있다(종목코드 123450)")
    r = SRV.export_co_view(q="모름회사")
    assert r["reach"] == -1 and r["code"] is None and r["name"] == "모름회사" and "못 찾았다" in r["lines"][1]
    r = SRV.export_co_view("999999")
    assert r["reach"] == -1 and r["code"] == "999999" and r["name"] == "999999"


def test_find_by_name_or_code(world, monkeypatch):
    assert SRV._exp_find("", "000001")[1:] == ("000001", "믿음")          # 6자리(숫자 낀) 찾기는 종목코드
    assert SRV._exp_find("", "믿음")[1:] == ("000001", "믿음")
    assert SRV._exp_find("", "  옛통 ")[1:] == ("000005", "옛통로")      # 포함 맞춤
    assert SRV._exp_find("", "") == (None, None, None)
    assert SRV.export_co_view("", "") == {"error": "회사를 고르지 않았다 — 이름이나 종목코드"}
    names = {SRV._norm_corp(k): v for k, v in (("없는회사", "123450"), ("옛통", "555550"), ("믿음공식이름", "000001"))}
    monkeypatch.setattr(SRV, "_listed_names", lambda: names)
    assert SRV._exp_find("", "옛통") == (None, "555550", "옛통")          # 상장사 이름 그대로가 수집된 '옛통로' 포함 맞춤보다 먼저
    c, code, name = SRV._exp_find("", "믿음공식이름")                     # DART 이름이 다른 수집 회사 — 그 회사로
    assert c["code"] == code == "000001" and name == "믿음"
    assert SRV._exp_find("", "통로")[1:] == ("000004", "통로없음")        # 상장사에 없으면 포함 맞춤


def test_cache_keyed_on_result_and_index(world, monkeypatch):
    a = SRV.export_co_view("000001")
    assert SRV.export_co_view("000001") is a
    monkeypatch.setitem(SRV._EXP, "mt", 2.0)                          # 결과 파일이 바뀌면 다시 짓는다
    b = SRV.export_co_view("000001")
    assert b is not a and SRV.export_co_view("000001") is b
    monkeypatch.setitem(SRV.INDEX, "built", 6)                        # 색인이 바뀌어도(새 보고서)
    c = SRV.export_co_view("000001")
    assert c is not b and SRV.export_co_view("000001") is c
    real = dt.date

    class _NextDay(real):                                             # 날이 바뀌어도(제출 기한 'D+n' 은 오늘 기준)
        @classmethod
        def today(cls):
            return real.today() + dt.timedelta(days=1)
    monkeypatch.setattr(SRV.dt, "date", _NextDay)
    assert SRV.export_co_view("000001") is not c
    o = SRV.export_co_view(q="없는회사")                               # 수집 밖 이름은 안 기억한다(값싸다)
    assert SRV.export_co_view(q="없는회사") is not o


def test_error_passes_through(world, monkeypatch):
    monkeypatch.setattr(SRV, "export_view", lambda: {"error": "아직 결과가 없다"})
    assert SRV.export_co_view("000001") == {"error": "아직 결과가 없다"}


def test_groups_rules():
    def x(state, y3=54.0, unit=28.0):
        return {"signals": {"state": state, "y3": y3}, "national": [{"unit_yoy": unit}]}
    assert SRV._exp_groups(x("가속", y3=5.0), "A")["chips"][1] == {"k": "up", "label": "이익에 우호적"}          # 단가는 y3 10↑ · 단가 5↑ 일 때만
    assert SRV._exp_groups(x("고성장 유지", unit=2.0), "B")["chips"][1] == {"k": "up", "label": "이익에 우호적"}
    assert SRV._exp_groups(x("꺾임"), "B")["chips"][1] == {"k": "dn", "label": "변곡 경보"}
    g = SRV._exp_groups(x("보합"), "B")
    assert len(g["chips"]) == 1 and g["note"].startswith("상태 '보합' — ")
    g = SRV._exp_groups({"signals": {}}, "C")
    assert g["chips"] == [{"k": "state", "label": "보합"}] and g["note"].startswith("신뢰도 C")


def test_now_when_reported_and_months_edge():
    al = _ok("000001", "믿음", reported=True)["aligned"]
    now = SRV._exp_now(None, al, None)
    assert now["reported"] is True and "due" not in now and "filed" not in now and "after" not in now
    assert SRV._exp_now(None, None, None) is None
    assert SRV._exp_months12({}) == []
    ms = SRV._exp_months12({"202601": 10.0, "202603": 20.0})           # 빈 달은 0, 전년 없으면 증감 없음
    assert len(ms) == 12 and ms[-1] == {"ym": "202603", "v": 20.0, "ly": None, "yoy": None} and ms[-2]["v"] == 0


def test_sector_cache_never_fetches(monkeypatch):
    monkeypatch.setattr(SRV, "sector_map", _boom)
    monkeypatch.setitem(SRV.SECT_STATE, "map", None)
    monkeypatch.setattr(SRV, "SECT", types.SimpleNamespace(load=lambda: {"stocks": {"000001": {"industry": "기계"}}}))
    assert SRV._exp_sect_cached() == {"000001": {"industry": "기계"}}
    monkeypatch.setattr(SRV, "SECT", None)
    assert SRV._exp_sect_cached() == {}


def test_route_wired_and_readonly_allows():
    with open(os.path.join(BASE, "서버.py"), "r", encoding="utf-8") as fh:
        src = fh.read()
    assert 'if path == "/api/export/co":' in src and 'export_co_view(q.get("code", ""), q.get("q", ""))' in src
    assert SRV._ro_block("/api/export/co", {"code": "000001"}) is None and SRV._ro_block("/api/export/co", {"q": "없는회사"}) is None


# ---------------------------------------------------------------- 화면(웹/index.html 칸) — 헤드리스 크롬
# 위 가짜 세상에서 서버 함수가 낸 실제 응답을 fetch 가짜로 넘겨 그린다(서버 · 실제 캐시는 안 쓴다, 바깥 주소는 DNS 에서 막는다).
# 크롬 · node(22+, WebSocket 내장)가 없으면 건너뛴다. 틀은 test_탭_새탭_화면.py 와 같다.
HTML = os.path.join(BASE, "웹", "index.html")
CHROMES = [os.environ.get("CHROME") or "", r"C:\Program Files\Google\Chrome\Application\chrome.exe",
           r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
           r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"]
CHROME = next((p for p in CHROMES if p and os.path.isfile(p)), None)
NODE = shutil.which("node")

HARNESS = r'''
const fs=require('fs'), {spawn}=require('child_process'), {pathToFileURL}=require('url');
const [,, PORT, HTML, FIX, PROF, CHROME]=process.argv;
if(typeof WebSocket!=='function'){ console.log(JSON.stringify({skip:'node 에 WebSocket 없음(22+ 필요)'})); process.exit(0); }
const P=JSON.parse(fs.readFileSync(FIX,'utf8'));
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const ch=spawn(CHROME,['--headless=new','--remote-debugging-port='+PORT,'--user-data-dir='+PROF,'--no-first-run','--no-default-browser-check','--disable-extensions',
  '--disable-background-networking','--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE localhost','--window-size=1500,1200','about:blank'],{stdio:'ignore'});
const guard=setTimeout(()=>{ try{ ch.kill(); }catch(e){} console.log(JSON.stringify({error:'timeout'})); process.exit(3); },100000);
const STUB=`(()=>{ const P=${JSON.stringify(P)}; window.__calls=[];
  const R=o=>new Response(JSON.stringify(o),{headers:{'content-type':'application/json'}});
  window.fetch=u=>{ u=String(u); window.__calls.push(u);
    if(/\\/api\\/status/.test(u)) return Promise.resolve(R({ready:true,companies:4,reports:0}));
    if(/\\/api\\/companies/.test(u)) return Promise.resolve(R(Object.values(P.company).map(c=>({code:c.code,name:c.name}))));
    const m=u.match(/\\/api\\/company\\?code=(\\w+)/);
    if(m){ const c=P.company[m[1]]; return Promise.resolve(c?R(c):new Response('',{status:404})); }
    if(u.includes('/api/export/co?')){ const q=new URLSearchParams(u.split('?')[1]), k=q.has('q')?'q='+q.get('q'):'code='+q.get('code');
      return Promise.resolve(R(P.co[k]||{error:'가짜 응답 없음 '+k})); }
    if(u.includes('/api/export/auto')) return Promise.resolve(R({on:true,have:'202608',want:'202608',running:false}));
    if(u.includes('/api/exlead')) return Promise.resolve(R(P.lead));
    if(/\\/api\\/export($|\\?)/.test(u)) return Promise.resolve(R({error:'전 종목 화면 — 이 시험 밖'}));
    return new Promise(()=>{}); }; })();`;
const PANEL=`(()=>{ const b=document.querySelector('.expCo'); if(!b) return null;
  const T=s=>[...b.querySelectorAll(s)].map(e=>e.textContent.trim()), one=s=>{ const e=b.querySelector(s); return e?e.textContent.trim():null; };
  return {title:one('.expCoH > b'), code:one('.expCoH > small'), tag:one('.expCoTag'), tagCls:(b.querySelector('.expCoTag')||{}).className||'',
    fun:[...b.querySelectorAll('.expCoFun > div')].map(d=>d.className+'|'+d.textContent), why:T('.expCoWhy > div'), src:T('.expCoSrc'),
    kv:[...b.querySelectorAll('.expCoKV dt')].map(dt=>[dt.textContent, dt.nextElementSibling.textContent.trim()]),
    mon:[...b.querySelectorAll('.expCoMon tr')].map(r=>[...r.children].map(c=>c.textContent)),
    chips:T('.expCoGrp > .expSt, .expCoGrp > .expCoChip'), lead:T('.expCoGrp > .expCoLead, .expCoGrp > .expLeadTier'),
    qtr:!!b.querySelector('.expCoTwo .expQtr svg'), det:!!b.querySelector('.expDetBox'), find:!!b.querySelector('.expCoFind input'),
    sub:one('.expCoH > .sub'), em:T('.expCoTwo em')}; })()`;
const TAG=re=>`(()=>{ const t=document.querySelector('.expCo .expCoTag'); return !!t&&${re}.test(t.textContent); })()`;
const TYPE=v=>`(()=>{ const i=document.querySelector('.expCo .expCoFind input'); i.focus(); i.value=${JSON.stringify(v)}; i.dispatchEvent(new Event('input',{bubbles:true})); return true; })()`;
(async()=>{ let out={};
  try{
    const targets=async()=>(await (await fetch('http://127.0.0.1:'+PORT+'/json/list')).json()).filter(t=>t.type==='page');
    let list=null; for(let i=0;i<200&&!list;i++){ try{ list=await targets(); }catch(e){ await sleep(100); } }
    const ws=new WebSocket(list[0].webSocketDebuggerUrl); await new Promise((res,rej)=>{ ws.onopen=res; ws.onerror=rej; });
    let id=0; const pend=new Map(), ev=[];
    ws.onmessage=m=>{ const d=JSON.parse(m.data); if(d.id&&pend.has(d.id)){ pend.get(d.id)(d); pend.delete(d.id); } else ev.push(d); };
    const send=(method,params={})=>new Promise(res=>{ const i=++id; pend.set(i,res); ws.send(JSON.stringify({id:i,method,params})); });
    const js=async x=>{ const r=await send('Runtime.evaluate',{expression:x,awaitPromise:true,returnByValue:true}); if(r.result.exceptionDetails) throw new Error(JSON.stringify(r.result.exceptionDetails).slice(0,600)); return r.result.result.value; };
    const W=async(x,n=100)=>{ for(let i=0;i<n;i++){ const v=await js(x); if(v) return v; await sleep(50); } throw new Error('기다림 끝: '+x.slice(0,160)); };
    const load=async url=>{ ev.length=0; await send('Page.navigate',{url}); for(let i=0;i<200;i++){ await sleep(50); if(ev.some(e=>e.method==='Page.loadEventFired')) break; } };
    await send('Page.enable'); await send('Runtime.enable'); await send('Network.enable');
    await send('Network.setBlockedURLs',{urls:['*fonts.googleapis.com*','*fonts.gstatic.com*','*cdnjs*','*jsdelivr*','*unpkg*']});
    await send('Emulation.setDeviceMetricsOverride',{width:1500,height:1200,deviceScaleFactor:1,mobile:false});
    await send('Page.addScriptToEvaluateOnNewDocument',{source:STUB});
    await load(pathToFileURL(HTML).href);
    await W(`S.companies.length===4`);
    // 회사를 고르기 전 — 칸은 안내 · 찾기만, 회사 칸 요청 없음
    await js(`jump('exp')`); await W(`!!document.querySelector('.expCo .expCoFind input')`);
    out.empty=await js(PANEL); out.emptyCalls=await js(`window.__calls.filter(u=>u.includes('/api/export/co')).length`);
    // A·B — 깔때기 끝까지 · 수출 선행 묶음은 /api/exlead 응답으로 붙는다
    await js(`pick('000001')`); await W(TAG('/신뢰도/')); await W(`!!document.querySelector('.expCo .expLeadTier')`);
    out.ab=await js(PANEL);
    await js(`pick('000008')`); await W(TAG('/3단계/')); await sleep(200); out.c=await js(PANEL);
    await js(`pick('000004')`); await W(TAG('/2단계/')); out.none=await js(PANEL);
    await js(`pick('000002')`); await W(TAG('/1단계/')); out.drop=await js(PANEL);
    // 칸 안 찾기 — 수집 밖 이름 + Enter: 왼쪽 회사는 그대로, 칸만 그 이름
    await js(TYPE('없는회사')); out.acNone=await js(`[...document.querySelectorAll('.expCo .expCoAc > div')].map(d=>d.textContent)`);
    await js(`document.querySelector('.expCo .expCoFind input').dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true}))`);
    await W(TAG('/수집 밖/')); out.out=await js(PANEL); out.outCo=await js('S.co&&S.co.code'); out.outQ=await js('S.expCoQ');
    // 위 검색창으로 다른 회사 → 다시 그 회사: 칸 찾기 이름(없는회사)은 버려져 다시 안 뜬다
    await js(`pick('000004')`); await W(TAG('/2단계/')); out.awayQ=await js('S.expCoQ');
    await js(`pick('000002')`); await W(TAG('/1단계/')); out.reback=(await js(PANEL)).title;
    // 칸 안 찾기 — 수집된 회사는 자동완성에서 고르면 위 검색창처럼 그 회사로(왼쪽도 바뀐다)
    await js(TYPE('믿')); out.ac=await js(`[...document.querySelectorAll('.expCo .expCoAc > div')].map(d=>d.textContent)`);
    await js(`document.querySelector('.expCo .expCoAc > div').dispatchEvent(new MouseEvent('mousedown',{bubbles:true,cancelable:true}))`);
    await W(`!!(S.co&&S.co.code==='000001')`); await W(TAG('/신뢰도/'));
    out.back={co:await js('S.co.code'), q:await js(`$('#q').value`), expCoQ:await js('S.expCoQ'), title:(await js(PANEL)).title};
    // 이름 일부 + Enter — 바로 고르지 않고 서버(q=)로: 상장사 이름 그대로가 없으면 수집된 이름 일부 → 그 회사로(왼쪽도 바뀐다)
    await js(TYPE('통로'));
    await js(`document.querySelector('.expCo .expCoFind input').dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true}))`);
    await W(`!!(S.co&&S.co.code==='000004')`); await W(TAG('/2단계/'));
    out.part={co:await js('S.co.code'), q:await js(`$('#q').value`), expCoQ:await js('S.expCoQ'), title:(await js(PANEL)).title};
    out.calls=await js(`window.__calls.filter(u=>u.includes('/api/export/co'))`);
    out.exc=ev.filter(e=>e.method==='Runtime.exceptionThrown').map(e=>JSON.stringify(e.params.exceptionDetails).slice(0,300));
    await send('Browser.close').catch(()=>{});
  }catch(e){ out={error:String(e&&e.message||e)}; }
  clearTimeout(guard); try{ ch.kill(); }catch(e){}
  // 출력이 커서(10KB 안팎) 파이프에 다 쓴 뒤에 나간다 — 곧바로 process.exit 하면 윈도 파이프에서 잘릴 수 있다
  process.stdout.write(JSON.stringify(out)+'\n',()=>process.exit(0));
})();
'''


def _co_rec(code, name):
    return {"code": code, "name": name, "from": "2020-03", "to": "2026-08", "count": 0, "bytes": 0, "reports": [], "sections": []}


@pytest.fixture(scope="module")
def ui(tmp_path_factory):
    if not (CHROME and NODE):
        pytest.skip("크롬 · node 가 없다")
    d = tmp_path_factory.mktemp("expco")
    with pytest.MonkeyPatch.context() as mp:                # 회사 칸 응답 = 위 가짜 세상에서 서버 함수가 낸 그대로
        _setup(mp, d)
        _cache_rows("30", "852491", ROWS_30)
        co = {"code=" + c: SRV.export_co_view(c) for c in ("000001", "000002", "000004", "000008")}
        co["q=없는회사"] = SRV.export_co_view(q="없는회사")
        co["q=통로"] = SRV.export_co_view(q="통로")
        co = json.loads(json.dumps(co, ensure_ascii=False))
    fix = {"company": {c: _co_rec(c, NAMES[c]) for c in ("000001", "000002", "000004", "000008")}, "co": co,
           "lead": {"rows": [{"code": "000001", "tier": "발굴", "tier_label": "발굴", "why": []}], "rules": {"clue": 20}}}
    js, fx = d / "harness.js", d / "fix.json"
    js.write_text(HARNESS, encoding="utf-8")
    fx.write_text(json.dumps(fix, ensure_ascii=False), encoding="utf-8")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
    p = subprocess.run([NODE, str(js), str(port), HTML, str(fx), str(d / "prof"), CHROME],
                       capture_output=True, text=True, encoding="utf-8", timeout=130)
    lines = [x for x in (p.stdout or "").splitlines() if x.startswith("{")]
    assert lines, "harness 출력 없음(rc %s): %s | %s" % (p.returncode, (p.stdout or "")[:400], (p.stderr or "")[-800:])
    out = json.loads(lines[-1])
    if out.get("skip"):
        pytest.skip(out["skip"])
    assert not out.get("error"), out.get("error")
    out["co"] = co
    return out


def test_ui_no_company_shows_prompt_only(ui):
    e = ui["empty"]
    assert e["title"] == "회사 하나 보기" and e["find"] and e["tag"] is None and e["fun"] == [] and ui["emptyCalls"] == 0


def test_ui_ab_company(ui):
    a = ui["ab"]
    assert a["title"] == "믿음" and a["code"] == "000001" and a["tag"] == "신뢰도 B — 깔때기 끝까지" and "r4" in a["tagCls"]
    assert [f.split("|")[0] for f in a["fun"]] == ["pass"] * 4 and a["fun"][0] == "pass|✓ 9수집된 회사"
    assert a["why"] == [] and a["src"] == []
    kv = dict(a["kv"])
    assert kv["통로 (거점 × 품목)"] == "울산광역시 남구 × 변압기(HS 850423) 100%"
    assert kv["마지막 반영"].startswith("2026년 8월치까지 · 2026-11-20 03:00 계산 · 2026년 9월치는 10월 15일께 공개")
    assert kv["신뢰도"] == "B " + ui["co"]["code=000001"]["grade_line"]
    assert kv["아직 공시 안 된 분기"] == "3분기(7·8월) 통관 +54% · 직전 2분기 +11% · 매출 추정 +7% ±37"
    assert kv[""].startswith("결과 계산(11-20) 때는 이 분기 매출이 결과에 없었다 · 제출 기한 ")
    assert kv[""].endswith(" · 분기보고서 11-21 접수(결과 계산 뒤) — 지금은 수집됨(매출과 맞대기는 다음 계산 때)")
    assert a["em"][0] == "월별 통관 수출 — 최근 12개월, 전년 같은 달 대비"
    assert kv["공시 뒤 달"] == "7~8월 통관 전년 대비 +54%"
    assert a["chips"] == ["가속", "이익에 우호적 · 단가 +28%"] and a["lead"] == ["수출은 먼저 올랐다 — 발굴"]
    assert [r[0] for r in a["mon"]] == ["", "통관 수출", "전년 같은 달", "증감"] and all(len(r) == 13 for r in a["mon"])
    assert a["mon"][0][1] == "25.9월" and a["mon"][0][5] == "26.1월" and a["mon"][3][2] == "-100%" and a["mon"][3][3] == "—"
    assert a["qtr"] and a["det"]


def test_ui_c_company(ui):
    c = ui["c"]
    assert c["tag"] == "3단계에서 빠짐(C) — 매출과 같이 안 움직임" and c["why"] == [ui["co"]["code=000008"]["grade_line"]]   # 태그 = 이유 첫 줄 머리
    assert [f.split("|")[0] for f in c["fun"]] == ["pass", "pass", "pass", "fail"]
    assert c["chips"] == ["가속"] and c["lead"] == []                 # C 는 수출 선행 묶음 자리를 지운다
    # 통로 기록이 결과 달보다 먼저 끝남 — '다음 달 공개'를 이 회사 마지막 달로 셈하지 않고, 그 뒤 달은 행이 없다고 적는다
    assert dict(c["kv"])["마지막 반영"] == ("2026년 6월치까지 — 결과는 2026년 8월치까지인데 그 뒤 달은 이 회사 통로에 관세청 행이 없다"
                                          "(수출 0 이거나 관세청이 아직 안 냄) · 2026-11-20 03:00 계산 · 2026년 9월치는 10월 15일께 공개")
    assert c["mon"][0][-1] == "6월" and c["em"][0].endswith(" · 2026년 6월치에서 끝남(위 마지막 반영)")
    assert dict(c["kv"])["아직 공시 안 된 분기"].startswith("3분기 통관 — 이 분기 달은 이 회사 통로에 관세청 행이 없다 · 직전 2분기 +11%")


def test_ui_no_channel_company(ui):
    n = ui["none"]
    assert n["tag"] == "2단계에서 빠짐 — 그 주소에서 수출이 안 찍힘" and n["why"] == ui["co"]["code=000004"]["lines"]
    assert [f.split("|")[0] for f in n["fun"]] == ["pass", "pass", "fail", "skip"]
    kv = dict(n["kv"])
    assert kv["보고서에서 뽑은 거점"] == "본사 대전광역시 유성구 · 경기도 화성시"
    assert kv["주력 제품"] == "디스플레이 패널 12번 · 반도체 4번"
    assert kv["떠본 조합 (2025년)"] == "대전광역시 유성구 × 디스플레이 패널(HS 852491) 27만 달러"     # 이유 줄과 같은 단위
    assert kv["근거"] == "2025-12 사업보고서"


def test_ui_dropped_company(ui):
    r = ui["drop"]
    assert r["tag"] == "1단계에서 빠짐 — 주력 제품을 못 잡음" and r["why"] == ui["co"]["code=000002"]["lines"]
    assert [f.split("|")[0] for f in r["fun"]] == ["pass", "fail", "skip", "skip"]
    assert r["kv"] == [["보고서에서 뽑은 거점", "본사 경기도 성남시 · 경기도 화성시 외 2곳"], ["사전에 걸린 낱말", "라면 2번(업종 불일치)"],
                       ["근거", "2025-12 사업보고서 · 업종 은행"]]


def test_ui_search_outside_name_keeps_left_company(ui):
    assert ui["acNone"] == ["수집된 회사에 없다 — Enter = 왜 없는지"]
    o = ui["out"]
    assert o["title"] == "없는회사" and o["code"] == "123450" and o["tag"] == "수집 밖"
    assert o["fun"][0].startswith("fail|✗") and o["kv"] == [] and o["why"] == ui["co"]["q=없는회사"]["lines"]
    assert ui["outCo"] == "000002" and ui["outQ"] == {"q": "없는회사", "co": "000002"}
    assert ui["awayQ"] is None and ui["reback"] == "빠짐"             # 다른 회사로 갔다 오면 칸 찾기 이름은 버려졌다


def test_ui_search_collected_name_picks_company(ui):
    assert ui["ac"] == ["믿음000001"]
    assert ui["back"] == {"co": "000001", "q": "믿음", "expCoQ": None, "title": "믿음"}
    assert ui["part"] == {"co": "000004", "q": "통로없음", "expCoQ": None, "title": "통로없음"}          # 일부 + Enter → 서버가 찾은 수집 회사로
    assert "/api/export/co?q=" + "%ED%86%B5%EB%A1%9C" in ui["calls"]                                   # 바로 고르지 않고 서버(q=통로)에 물었다
    assert "/api/export/co?q=" + "%EC%97%86%EB%8A%94%ED%9A%8C%EC%82%AC" in ui["calls"]
    assert ui["calls"].count("/api/export/co?code=000001") == 2 and "/api/export/co?code=000002" in ui["calls"]


def test_ui_no_exceptions(ui):
    assert ui["exc"] == []
