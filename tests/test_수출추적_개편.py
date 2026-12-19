# -*- coding: utf-8 -*-
"""수출 추적 — 2026-07-01 행정구역 개편 잇기와 '자료 끊김'(2026-12-16, 수출추적.py _stitch · _place · _norm_addr · _cut).
인천 구 개편(서구 → 서해구 · 검단구, 중구 · 동구 → 제물포구 · 영종구 — 코드는 그대로, 7월 치부터 새 이름)과
광주 · 전남 → 전남광주통합특별시(7월 치부터 새 시도 코드 12). 가짜 관세청 응답 · 가짜 시군구 이름표만 쓴다.
바깥 호출(requests · urlopen)은 부르면 시험이 깨진다."""
import os, sys, json, shutil, subprocess, importlib.util as ilu
import urllib.request
import pytest
import requests

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
_sp = ilu.spec_from_file_location("수출추적_개편_시험", os.path.join(BASE, "수출추적.py"))
X = ilu.module_from_spec(_sp); _sp.loader.exec_module(X)
K = X.K

NAMES = {"28": ["인천광역시 남동구", "인천광역시 동구", "인천광역시 서구", "인천광역시 중구"],
         "29": ["광주광역시 광산구", "광주광역시 동구", "광주광역시 북구"],
         "46": ["전라남도 광양시", "전라남도 여수시", "전라남도 영암군"],
         "31": ["울산광역시 남구", "울산광역시 울주군"],
         "41": ["경기도 화성시"]}


def _boom(*a, **k):
    raise AssertionError("바깥 호출 — %r" % (a[:1],))


def today(monkeypatch, y, m):
    """계산하는 날을 y년 m월로 — 지난달 = 결과 끝 달(_spans)."""
    def back(n):
        i = y * 12 + m - 1 - n
        return "%04d%02d" % (i // 12, i % 12 + 1)
    monkeypatch.setattr(X, "_months_back", back)


@pytest.fixture(autouse=True)
def _env(monkeypatch, tmp_path):
    for mod, k in ((requests, "get"), (requests, "post"), (urllib.request, "urlopen")):
        monkeypatch.setattr(mod, k, _boom)
    monkeypatch.setattr(X, "_sgg", lambda: {k: list(v) for k, v in NAMES.items()})
    monkeypatch.setattr(X, "RETRY_WAIT", 0)
    monkeypatch.setattr(K, "CACHE", str(tmp_path / "빈_관세청"))      # 진짜 관세청 캐시는 안 읽는다(캐시만 · 오류 뒤 묵은 캐시)
    today(monkeypatch, 2026, 12)                 # 지난달 2026-11 — 거르기 해 2025, 앞뒤 2023 · 2024 · 2026.1~11


def _yms(a, b):
    out, i, j = [], int(a[:4]) * 12 + int(a[4:]) - 1, int(b[:4]) * 12 + int(b[4:]) - 1
    while i <= j:
        out.append("%04d%02d" % (i // 12, i % 12 + 1))
        i += 1
    return out


def ser(sgg, hs, a, b, v=100.0):
    """sgg 의 hs 수출이 a~b 달마다 v(천 달러) — 관세청 시군구 응답 줄 꼴."""
    return [{"priodTitle": "%s.%s" % (ym[:4], ym[4:]), "sggNm": sgg, "hsSgn": hs, "korePrlstNm": "가짜 품목", "expUsdAmt": v}
            for ym in _yms(a, b)]


class Customs:
    """가짜 관세청 시군구 API — 시도 코드별 줄. 부른 (시도, HS, 시작, 끝)을 적는다. err = {시도: 오류 글}."""
    def __init__(self, data, err=None):
        self.data, self.err, self.calls = data, err or {}, []

    def __call__(self, a, b, hs6, sido):
        self.calls.append((sido, hs6, a, b))
        if sido in self.err:
            raise K.관세청오류(self.err[sido])
        return [dict(x) for x in self.data.get(sido, []) if x["hsSgn"] == hs6 and a <= X._ym_of(x) <= b]


def customs(monkeypatch, data, err=None):
    c = Customs(data, err)
    monkeypatch.setattr(K, "시군구품목별", c)
    return c


def prof(*sites, hs=("848690",), name="반도체 장비"):
    """sites = (시도, 시군구) … — 첫째가 본사, 나머지는 공장."""
    ps = [{"sido": sd, "sgg": sg, "how": "주소"} for sd, sg in sites]
    return {"hq": ps[0], "plants": ps[1:], "products": [{"name": name, "hs": list(hs), "hits": 10}]}


def months(ch, a, b):
    return [ch["months_long"].get(k, 0) for k in _yms(a, b)]


# ---------------------------------------------------------------- 인천 — 코드는 그대로, 7월 치부터 새 이름
def test_incheon_seogu_continues_into_new_names(monkeypatch):
    c = customs(monkeypatch, {"28": ser("인천광역시 서구", "848690", "202001", "202606", 100)
                              + ser("인천광역시 서해구", "848690", "202607", "202611", 70)
                              + ser("인천광역시 검단구", "848690", "202607", "202611", 30)
                              + ser("인천광역시 남동구", "848690", "202001", "202611", 999)})
    ch = X._channels_fast(prof(("28", "인천광역시 서구")))
    assert len(ch) == 1 and ch[0]["sgg"] == "인천광역시 서구" and "cut" not in ch[0]
    assert months(ch[0], "202604", "202611") == [100] * 8           # 6월 서구 100 → 7월부터 서해구 70 + 검단구 30
    assert {s for s, *_ in c.calls} == {"28"}                       # 인천은 코드가 그대로 — 새 코드를 안 묻는다


def test_incheon_junggu_donggu_one_place(monkeypatch):
    # 중구 · 동구 → 제물포구 · 영종구는 1:1 이 아니다 — 넷을 한 땅으로 더한다. 본사 중구 · 공장 동구여도 통로는 하나(두 번 안 더한다)
    customs(monkeypatch, {"28": ser("인천광역시 중구", "721049", "202001", "202606", 70)
                          + ser("인천광역시 동구", "721049", "202001", "202606", 30)
                          + ser("인천광역시 영종구", "721049", "202603", "202606", 5)      # 7월 전에도 영종구 줄이 있었다(실제 2026-03~06)
                          + ser("인천광역시 제물포구", "721049", "202607", "202611", 90)
                          + ser("인천광역시 영종구", "721049", "202607", "202611", 10)})
    p = prof(("28", "인천광역시 중구"), ("28", "인천광역시 동구"), hs=("721049",), name="냉연·도금 강판")
    ch = X._channels_fast(p)
    assert len(ch) == 1 and ch[0]["sgg"] == "인천광역시 동구"          # 이름 순 첫째 하나
    assert months(ch[0], "202601", "202611") == [100, 100, 105, 105, 105, 105, 100, 100, 100, 100, 100]
    assert X._plan(p)[0] == {"28": {"인천광역시 동구"}}


def test_name_groups():
    assert X._place("인천광역시 서구") == {"인천광역시 서구", "인천광역시 서해구", "인천광역시 검단구"}
    assert X._place("인천광역시 동구") == X._place("인천광역시 영종구") == X._place("인천광역시 제물포구")
    assert X._place("경기도 화성시") == {"경기도 화성시"}
    assert X._one_per_place({"인천광역시 중구", "인천광역시 동구", "인천광역시 남동구"}) == {"인천광역시 동구", "인천광역시 남동구"}


# ---------------------------------------------------------------- 광주 · 전남 — 7월 치부터 새 시도 코드 12
@pytest.mark.parametrize("new_name", ["전남광주통합특별시 광산구", "광주광역시 광산구", "전남광주통합특별시광산구"])
def test_gwangju_stitches_new_code(monkeypatch, new_name):
    c = customs(monkeypatch, {"29": ser("광주광역시 광산구", "401110", "202001", "202606", 50)
                              + ser("광주광역시 북구", "401110", "202001", "202606", 5),
                              "12": ser(new_name, "401110", "202601", "202611", 50)        # 새 코드가 7월 전 달을 돌려줘도
                              + ser("전남광주통합특별시 여수시", "401110", "202607", "202611", 999)})
    ch = X._channels_fast(prof(("29", "광주광역시 광산구"), hs=("401110",), name="타이어"))
    assert len(ch) == 1 and "cut" not in ch[0]
    assert months(ch[0], "202601", "202611") == [50] * 11           # 1~6월을 두 번 안 더한다 · 여수 줄은 안 붙는다
    assert ("29", "401110", "202601", "202611") in c.calls           # 옛 코드는 예전 구간 그대로(캐시 열쇠가 같다)
    assert ("12", "401110", "202607", "202611") in c.calls           # 새 코드는 7월부터만
    assert not any(s == "12" and b < "202607" for s, _, a, b in c.calls)


def test_jeonnam_yeosu_stitches(monkeypatch):
    customs(monkeypatch, {"46": ser("전라남도 여수시", "271019", "202001", "202606", 300),
                          "12": ser("전남광주통합특별시 여수시", "271019", "202607", "202611", 330)})
    ch = X._channels_fast(prof(("46", "전라남도 여수시"), hs=("271019",), name="석유제품"))
    assert months(ch[0], "202605", "202608") == [300, 300, 330, 330] and "cut" not in ch[0]


def test_2027_probe_year_spans_reform(monkeypatch):
    today(monkeypatch, 2027, 2)                                      # 지난달 2027-01 → 거르기 해 2026(상반기 옛 코드 · 하반기 새 코드)
    c = customs(monkeypatch, {"29": ser("광주광역시 광산구", "401110", "202001", "202606", 50),
                              "12": ser("전남광주통합특별시 광산구", "401110", "202607", "202701", 50)})
    log = []
    ch = X._channels_fast(prof(("29", "광주광역시 광산구"), hs=("401110",), name="타이어"), log=log)
    assert log[0]["kusd"] == 600                                     # 2026년 12달 다 센다
    assert ("29", "401110", "202601", "202612") in c.calls and ("12", "401110", "202607", "202612") in c.calls
    assert ("12", "401110", "202701", "202701") in c.calls            # 2027년은 새 코드만
    assert not any(s == "29" and a >= "202607" for s, _, a, b in c.calls)
    assert months(ch[0], "202605", "202701") == [50] * 9 and "cut" not in ch[0]


# ---------------------------------------------------------------- 새 주소(2027년 3월 사업보고서부터) → 옛 통로 이름
@pytest.mark.parametrize("addr,want", [
    ("전남광주통합특별시 광산구 하남산단6번로 1", ("29", "광주광역시 광산구")),
    ("전남광주통합특별시 여수시 여수산단로 1", ("46", "전라남도 여수시")),
    ("전남광주 영암군 삼호읍", ("46", "전라남도 영암군")),
    ("인천광역시 서해구 원창로 1", ("28", "인천광역시 서구")),
    ("인천광역시 검단구 1", ("28", "인천광역시 서구")),
    ("인천광역시 제물포구 1", ("28", "인천광역시 중구")),
    ("인천광역시 영종구 공항로 1", ("28", "인천광역시 중구")),
    ("광주광역시 광산구 1", ("29", "광주광역시 광산구")),                 # 옛 주소는 그대로
    ("전라남도 광양시 1", ("46", "전라남도 광양시")),
    ("울산광역시 남구 고사동 110", ("31", "울산광역시 남구")),
])
def test_new_addresses_read_as_old_channels(addr, want):
    assert X._norm_addr(addr) == want


def test_new_address_found_in_report_text():
    m = X.ADDR_RX.search("본점 소재지 : 전남광주통합특별시 광산구 하남산단6번로 1")
    assert m and X._norm_addr(m.group(1)) == ("29", "광주광역시 광산구")
    assert X._base_names()["여수"] == ("46", "전라남도 여수시")        # '여수공장' 같은 도시 이름 찾기는 그대로


# ---------------------------------------------------------------- 자료 끊김(_cut) — 가짜 급감을 막는다
def test_cut_when_new_code_returns_nothing(monkeypatch):
    customs(monkeypatch, {"46": ser("전라남도 여수시", "271019", "202001", "202606", 300)
                          + ser("전라남도 광양시", "271019", "202001", "202606", 20)})    # 새 코드(12)는 아무것도 안 준다
    ch = X._channels_fast(prof(("46", "전라남도 여수시"), hs=("271019",), name="석유제품"))
    assert ch[0]["cut"] == {"from": "202607", "why": "응답 끊김", "new": [], "only": False}


def test_cut_when_new_code_errors_but_quota_stops(monkeypatch):
    data = {"46": ser("전라남도 여수시", "271019", "202001", "202606", 300)}
    p = prof(("46", "전라남도 여수시"), hs=("271019",), name="석유제품")
    customs(monkeypatch, data, err={"12": "시군구품목별 결과코드 99 잘못된 시도"})
    cut = X._channels_fast(p)[0]["cut"]
    assert cut["why"] == "응답 끊김" and cut["only"] is True           # 응답에 이 통로뿐이었다 — 진짜로 멈췄을 수도 있다
    customs(monkeypatch, data, err={"12": "시군구품목별 게이트웨이 22 LIMITED NUMBER OF SERVICE REQUESTS EXCEEDS ERROR."})
    with pytest.raises(X.한도초과):                                  # 하루 한도는 빈 응답으로 넘기지 않고 멈춘다
        X._channels_fast(p)


def test_old_code_error_retries_then_stale_cache_then_fails(monkeypatch):
    data = {"41": ser("경기도 화성시", "848690", "202001", "202611", 100)}
    p = prof(("41", "경기도 화성시"))
    # 한 번 실패하고 다시 물으면 된다 — 값이 그대로 이어진다
    c = Customs(data); n = {"i": 0}
    def flaky(a, b, hs6, sido):
        n["i"] += 1
        if n["i"] == 1:
            raise K.관세청오류("시군구품목별 HTTP 500")
        return c(a, b, hs6, sido)
    monkeypatch.setattr(K, "시군구품목별", flaky)
    assert X._channels_fast(p)[0]["months"]["202606"] == 100
    # 계속 실패 — 묵은 캐시가 있으면 그것을 쓴다(빈 응답으로 넘겨 그 달들을 0 으로 만들지 않는다)
    customs(monkeypatch, {}, err={"41": "시군구품목별 HTTP 500"})
    monkeypatch.setattr(K, "캐시만", lambda name, a, b, **k: Customs(data)(a, b, k["HsSgn"], k["sidoCd"]))
    assert X._channels_fast(p)[0]["months"]["202606"] == 100
    # 캐시도 없다 — 조용히 0 이 아니라 오류로 올린다(build_all 이 그 회사를 '이번 계산에서 실패'로 남긴다)
    monkeypatch.setattr(K, "캐시만", lambda *a, **k: None)
    with pytest.raises(K.관세청오류):
        X._channels_fast(p)


def test_name_change_is_cut_and_new_names_kept(monkeypatch):
    # 다음 개편 꼴 — 같은 시도 코드인데 내 이름이 사라지고 그달 처음 보는 이름이 나왔다
    customs(monkeypatch, {"41": ser("경기도 화성시", "848690", "202001", "202606", 100)
                          + ser("경기도 오산시", "848690", "202001", "202611", 10)
                          + ser("경기도 화성특례시", "848690", "202607", "202611", 100)})
    ch = X._channels_fast(prof(("41", "경기도 화성시")))
    assert ch[0]["cut"] == {"from": "202607", "why": "이름 바뀜", "new": ["경기도 화성특례시"], "only": False}


def test_unknown_new_code_name_is_reported(monkeypatch):
    customs(monkeypatch, {"29": ser("광주광역시 광산구", "401110", "202001", "202606", 50),
                          "12": ser("전남광주통합특별시 광주시", "401110", "202607", "202611", 50)})   # 끝 낱말이 옛 이름과 안 맞는다
    cut = X._channels_fast(prof(("29", "광주광역시 광산구"), hs=("401110",), name="타이어"))[0]["cut"]
    assert cut["why"] == "이름 바뀜" and cut["new"] == ["전남광주통합특별시 광주시"]


def test_real_stop_is_not_cut(monkeypatch):
    # 응답은 이어지고(같은 시도 다른 곳은 계속 낸다) 새 이름도 없다 — 이 회사가 정말 멈춘 것
    customs(monkeypatch, {"41": ser("경기도 화성시", "848690", "202001", "202606", 100)
                          + ser("경기도 오산시", "848690", "202001", "202611", 10)})
    assert "cut" not in X._channels_fast(prof(("41", "경기도 화성시")))[0]


def test_grouped_new_names_do_not_make_real_stop_a_rename(monkeypatch):
    # 인천 서구 정유(SK이노베이션)가 2026-06 부터 멈췄다(실제는 4월 · 5월에 5천 달러). 7월 개편으로 서해구(내 묶음) · 제물포구(남의 묶음)가 처음 나와도
    # 개편 탓이 아니다 — 진짜 멈춤이라 끊김으로 안 본다(통로는 그대로 남아 줄어든 값을 보인다).
    customs(monkeypatch, {"28": ser("인천광역시 서구", "271012", "202001", "202605", 60000)
                          + ser("인천광역시 서해구", "271012", "202607", "202611", 0)
                          + ser("인천광역시 제물포구", "271012", "202607", "202611", 5)
                          + ser("인천광역시 중구", "271012", "202001", "202606", 5)})
    assert "cut" not in X._channels_fast(prof(("28", "인천광역시 서구"), hs=("271012",), name="석유제품"))[0]


def test_late_name_short_gap_sparse_are_not_cut(monkeypatch):
    rest = ser("경기도 오산시", "848690", "202001", "202611", 10)
    # 새 이름이 멈추고 넉 달 뒤에 나왔다 — 개편이 아니다
    customs(monkeypatch, {"41": ser("경기도 화성시", "848690", "202001", "202606", 100) + rest
                          + ser("경기도 새이름시", "848690", "202610", "202611", 5)})
    assert "cut" not in X._channels_fast(prof(("41", "경기도 화성시")))[0]
    # 마지막 한 달만 비었다(그달 치가 늦게 들어오는 일) — 두 달↑ 비어야 끊김
    customs(monkeypatch, {"41": ser("경기도 화성시", "848690", "202001", "202610", 100)})
    assert "cut" not in X._channels_fast(prof(("41", "경기도 화성시")))[0]
    # 띄엄띄엄 나가던 통로(앞 12개월 중 6달) — 응답이 통째로 비어도 끊김으로 안 본다
    odd = [x for x in ser("경기도 화성시", "848690", "202001", "202606", 100) if int(x["priodTitle"][-2:]) % 2]
    customs(monkeypatch, {"41": odd})
    assert "cut" not in X._channels_fast(prof(("41", "경기도 화성시")))[0]


# ---------------------------------------------------------------- 회사 단위(build_one) — 자름 · 뺌
def _build(monkeypatch, p):
    monkeypatch.setattr(X, "validate", lambda S, c, mon: {"corr": 0.7, "n": 10, "coverage": 50.0, "pairs": [], "last_rev_q": "2026Q2"})
    monkeypatch.setattr(X, "national", lambda hs, months=24: None)
    return X.build_one(None, {"code": "000001", "name": "가짜"}, p)


def test_big_cut_truncates_company(monkeypatch):
    # 금호타이어 꼴 — 큰 통로(광주)가 끊기고 작은 통로(울산)만 이어진다: 예전엔 '3분기 −100%'
    customs(monkeypatch, {"29": ser("광주광역시 광산구", "401110", "202001", "202606", 500),
                          "31": ser("울산광역시 남구", "401110", "202001", "202611", 30)})
    r = _build(monkeypatch, prof(("29", "광주광역시 광산구"), ("31", "울산광역시 남구"), hs=("401110",), name="타이어"))
    assert r["cut"]["mode"] == "자름" and r["cut"]["from"] == "202607" and r["cut"]["share"] == pytest.approx(94.3)
    assert max(r["series"]) == max(r["series_long"]) == "202606"        # 끊긴 달부터는 회사 시계열에 없다
    assert [x["sgg"] for x in r["channels"]] == ["광주광역시 광산구", "울산광역시 남구"]     # 통로 목록은 그대로
    assert r["cut"]["channels"] == [{"sgg": "광주광역시 광산구", "hs": "401110", "item": "타이어",
                                     "from": "202607", "why": "응답 끊김", "new": [], "only": True}]
    assert r["signals"]["state"] == "자료 끊김" and r["implied"] is None     # 화면 상태 · 매출 기여는 끊긴 달 앞 숫자로 내지 않는다


def test_small_cut_dropped_rest_continues(monkeypatch):
    # 작은 통로(10% 밑)가 끊기면 그 통로만 모든 달에서 뺀다 — 회사 시계열은 끝 달까지 간다
    customs(monkeypatch, {"31": ser("울산광역시 울주군", "271019", "202001", "202611", 1000),
                          "46": ser("전라남도 여수시", "271019", "202001", "202606", 40)})
    r = _build(monkeypatch, prof(("31", "울산광역시 울주군"), ("46", "전라남도 여수시"), hs=("271019",), name="석유제품"))
    assert r["cut"]["mode"] == "뺌" and r["cut"]["share"] == pytest.approx(3.8)
    assert [x["sgg"] for x in r["channels"]] == ["울산광역시 울주군"]
    assert max(r["series"]) == "202611" and set(r["series"].values()) == {1000}     # 앞 달에서도 뺐다 — 달마다 같은 꼴
    assert r["signals"]["state"] != "자료 끊김" and r["implied"] is not None        # 뺌은 회사 상태를 그대로 낸다


def test_no_cut_no_key(monkeypatch):
    customs(monkeypatch, {"31": ser("울산광역시 울주군", "271019", "202001", "202611", 1000)})
    r = _build(monkeypatch, prof(("31", "울산광역시 울주군"), hs=("271019",), name="석유제품"))
    assert "cut" not in r and max(r["series"]) == "202611" and r["signals"]["state"] != "자료 끊김"


# ---------------------------------------------------------------- 자료 끊김을 받는 곳 — 관심 장부 · 화면 · 각주(2026-12-16)
_wsp = ilu.spec_from_file_location("관심장부_개편_시험", os.path.join(BASE, "관심장부.py"))
W = ilu.module_from_spec(_wsp); _wsp.loader.exec_module(W)
AL = {"cur": -3.0, "cur_q": "2026Q2", "months": ["202604", "202605", "202606"], "lumpy": False, "state": "보합", "prev": 2.0}
ITEM = {"status": "ok", "grade": "A", "channels": [{"sgg": "광주광역시 광산구", "hs": "401110"}]}


def test_watch_export_fact_cut_is_unknown():
    # 자름 — 끊긴 달 앞 분기 값을 관심 장부가 새 기준으로 받지 않는다(덩어리 수출처럼 ok=False)
    f = W.export_facts(dict(ITEM, cut={"mode": "자름", "from": "202607"}), AL, 1)["export"]
    assert f["ok"] is False and f["why"].startswith("자료 끊김") and "202607" in f["why"] and f["x"]["state"] == "자료 끊김"
    g = W.export_facts(dict(ITEM, cut={"mode": "뺌", "from": "202607"}), AL, 1)["export"]      # 뺌 · 끊김 없음은 예전 그대로
    h = W.export_facts(dict(ITEM), AL, 1)["export"]
    assert g == h and h["ok"] is True and h["x"]["state"] == "보합" and "why" not in h


def test_screen_shows_cut_state_and_fixed_footnote():
    with open(os.path.join(BASE, "웹", "index.html"), encoding="utf-8") as fh:
        html = fh.read()
    assert "'자료 끊김':{c:'nu'" in html                                   # 상태 표(말풍선 뜻)
    order = next(l for l in html.splitlines() if l.startswith("const EXP_ORDER="))
    assert order.rstrip().endswith("'덩어리 수출','자료 끊김'];")             # 거름 단추 · 표 순서 맨 끝
    assert "function expCutNote(c)" in html and "if(x.cut) box.appendChild(expCutNote(x.cut));" in html     # 펼친 행에 끊긴 통로
    assert "제조장소 우편번호" in html and "수출자 등록 주소" not in html
    with open(os.path.join(BASE, "수출추적.py"), encoding="utf-8") as fh:
        assert "등록 주소" not in fh.read()


# ---------------------------------------------------------------- 캐시만 읽기(probe_cached) · 새 달 떠보기(available) · 다른 시도
def _cache(sd, hs, a, b, rows):
    path = K._path("시군구품목별", {"strtYymm": a, "endYymm": b, "HsSgn": hs, "sidoCd": sd})
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(rows, fh, ensure_ascii=False)


def test_probe_cached_stitches_cached_codes(monkeypatch, tmp_path):
    monkeypatch.setattr(K, "CACHE", str(tmp_path / "관세청"))
    p = prof(("29", "광주광역시 광산구"), hs=("401110",), name="타이어")
    _cache("29", "401110", "202601", "202612", ser("광주광역시 광산구", "401110", "202601", "202606", 50))
    assert X.probe_cached(p, "2026") is None                         # 새 코드 캐시가 없으면 그 조합은 모른다
    _cache("12", "401110", "202607", "202612", ser("전남광주통합특별시 광산구", "401110", "202607", "202612", 50))
    pb = X.probe_cached(p, "2026")
    assert pb["tried"] == 1 and pb["miss"] == 0 and pb["best"][0]["kusd"] == 600


def test_available_asks_new_code_from_july(monkeypatch):
    seen = []

    def get(name, params, ttl):
        seen.append(params["sidoCd"])
        return [{"priodTitle": "%s.%s" % (params["strtYymm"][:4], params["strtYymm"][4:]), "expUsdAmt": 1.0}]
    monkeypatch.setattr(K, "_get", get)
    assert X.available("202611", [("46", "271019")]) and seen == ["12"]
    assert X.available("202606", [("46", "271019")]) and seen == ["12", "46"]
    assert X.available("202611", [("41", "854232")]) and seen[-1] == "41"


def test_other_sidos_ask_exactly_as_before(monkeypatch):
    # 개편과 무관한 시도는 예전과 같은 구간으로만 묻는다 — 캐시 열쇠 · 호출 수가 그대로
    c = customs(monkeypatch, {"41": ser("경기도 화성시", "848690", "202001", "202611", 100)})
    X._channels_fast(prof(("41", "경기도 화성시")))
    spans = [("202501", "202512"), ("202301", "202312"), ("202401", "202412"), ("202601", "202611"),
             ("202001", "202012"), ("202101", "202112"), ("202201", "202212")]
    assert sorted(c.calls) == sorted(("41", "848690", a, b) for a, b in spans)


# ---------------------------------------------------------------- 문턱 옆 표시(2026-12-19, docs/수출추적_등급_가이드.md 5절)
def _edge_js():
    with open(os.path.join(BASE, "웹", "index.html"), encoding="utf-8") as fh:
        html = fh.read()
    i = html.index("function expEdge(g,v){")
    j = html.index("\nfunction expEdgeTag", i)
    return html, html[i:j]


def test_screen_marks_grades_next_to_threshold():
    html, fn = _edge_js()
    assert "const eg=expEdgeTag(x.grade,v); if(eg) g.appendChild(eg);" in html          # 전 종목 표 등급 칸
    assert "const w=expEdge(j.grade,x.validation);" in html                            # 회사 칸 신뢰도 줄
    assert "'문턱 옆' = " in html.replace("\\'", "'")                                     # 각주 뜻
    node = shutil.which("node")
    if not node:
        pytest.skip("node 없음")
    cases = [("A", {"corr": 0.61, "coverage": 50}, True), ("A", {"corr": 0.84, "coverage": 18}, False),
             ("B", {"corr": 0.33, "coverage": 46}, True), ("B", {"corr": 0.45, "coverage": 146}, True),
             ("B", {"corr": 0.45, "coverage": 5.5}, True), ("B", {"corr": 0.45, "coverage": 40}, False),
             ("C", {"corr": 0.29, "coverage": 40}, False), ("B", {"corr": None, "coverage": None}, False)]
    js = fn + "\nconst C=" + json.dumps(cases) + ";\nprocess.stdout.write(JSON.stringify(C.map(([g,v])=>!!expEdge(g,v))),()=>process.exit(0));"
    p = subprocess.run([node, "-e", js], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert p.returncode == 0, p.stderr
    assert json.loads(p.stdout) == [c[2] for c in cases]
