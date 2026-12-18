# -*- coding: utf-8 -*-
"""
공포 국면 — 지금 얼마나 무서운가 · 과거 공포 때 샀다면 · 공포 때 싸진 회사 (2026-10-26, EXHIBIT 10)

사용자 초안(공포 대시보드 · 이벤트 스터디 · 저평가 후보)을 '월가 운용역이 믿을 수 있는 자료'로 다듬은 판. 원칙:
  1. 그날 알 수 있던 숫자만 — 미국 VIX 종가(뉴욕 16:15 = 서울 다음 날 05:15/06:15)는 그 '다음' 한국 거래일 종가에 산다.
     한국 장 마감 숫자(KOSPI 낙폭 · 외국인 순매수 · 회사채 금리 · 환율 · 시장 폭)로 낸 신호는 하루 뒤 종가에 산다.
     백분위는 그날까지의 지난 10년(2,520 거래일)만으로 — 미국 숫자는 미국 거래일로 재고(휴일 행은 뺀다) 한국 날짜에 붙인다.
  2. 사건은 묶어서 센다 — 공포는 몇 주씩 이어지므로 '처음 넘은 날'만, 그 뒤 60 거래일은 같은 사건. 구간은 '위기 묶음'(120 거래일 또는 기간 안에
     붙은 사건들)을 통째로 다시 뽑는 부트스트랩, 평소 쪽도 기간 길이 덩어리로 다시 뽑아 그 불확실성까지 넣는다.
  3. 늘 '평소'와 비교한다 — 같은 기간 아무 날(평균 − 평균 · 중앙 − 중앙), 아무 날 묶음(위약), 변동성이 같은 날들(변동성 맞춤).
  4. 무너지지 않는가를 화면에 — 가장 큰 사건 빼기 · 한 사건씩 빼기 · 올해 빼기 · 시대 넷 · KOSDAQ · 달러 기준 · 문턱 × 기간 × 묶음 격자.
  5. 주 지표는 2026-10-26 설계 때 정했다(자료를 받은 날 · 외부 검증 없음) — 규칙 지문(sha256)과 고정일을 결과에 적고, 그 뒤 새 사건만이 진짜 표본 밖이다.
     주 지표 = 'VIX 30 첫 돌파 → KOSPI 60 거래일 수익률 − 같은 기간 평소(평균 − 평균), 위기 묶음 부트스트랩 90% 구간'.
     판정 문장은 주 지표에만 — 평균 · 중앙 구간이 둘 다 0 위면 '평소보다 나았다', 둘 다 0 아래면 '못했다', 아니면 '차이를 확신할 수 없다'.
     나머지 칸은 참고 — 거짓 발견 보정 q(양쪽 위약 p, 주 지표 뺀 칸 모두가 한 무리)와 독립 묶음 수로만 표시한다.

자료(무료 · 공식 · 키는 .env — 화면 · 로그에 남기지 않는다)
  CBOE  VIX(1990~) · VIX3M(2009-09~) 일별 종가 — 지수를 만드는 거래소가 내는 CSV(cdn.cboe.com). 2009-09 뒤 VIX3M 에 없는 VIX 날(미국 휴일의 얇은 값)은 뺀다.
  ECOS  802Y001 KOSPI(1995~) · KOSDAQ(2003~) · 외국인 순매수 유가증권(2003~, 억원) · 유가증권 시가총액(2003~, 억원) /
        817Y002 국고채 3년 · 회사채 3년 AA- / 731Y001 원/달러 매매기준율 — 한국은행 경제통계. 2000-07 전 토요일 반일장은 뺀다.
  공공데이터포털 금융위원회_지수시세정보 V2 · 파생상품지수 '코스피 200 변동성지수'(VKOSPI, 2020-01~, 키 DATA_GO_KR_KEY) — 한국 공포지수.
        그 전 기간은 이 경로로 받을 수 없어, 30년 사건 연구의 한국 변동성 사건은 KOSPI 20일 실현변동성으로 잰다.
이 파일은 받기(fetch_*) + 순수 함수 — 도구/공포_백테스트.py 와 시험이 같이 쓴다. 캐시 .cache/공포/.
"""
import bisect
import csv
import datetime as dt
import hashlib
import io
import json
import math
import os
import random
import re
import statistics as st
import time

VERSION = 2
BASE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(BASE, ".cache", "공포")

CBOE_URL = "https://cdn.cboe.com/api/global/us_indices/daily_prices/%s_History.csv"
ECOS_URL = "https://ecos.bok.or.kr/api/StatisticSearch/%s/json/kr/%d/%d/%s/D/%s/%s/%s"
TTL = 6 * 3600                 # 받은 지 이보다 오래면 다시(CBOE 는 뉴욕 장 뒤, ECOS 는 그날 저녁 · 다음 날 아침에 붙는다)

# 이름 → (출처, 표 · 기호, 항목, 화면 이름, 단위)
SERIES = {
    "vix":     ("cboe", "VIX", None, "VIX (미국 S&P500 30일 내재변동성)", "pt"),
    "vix3m":   ("cboe", "VIX3M", None, "VIX3M (3개월 내재변동성)", "pt"),
    "kospi":   ("ecos", "802Y001", "0001000", "KOSPI", "pt"),
    "kosdaq":  ("ecos", "802Y001", "0089000", "KOSDAQ", "pt"),
    "frgn":    ("ecos", "802Y001", "0030000", "외국인 순매수 (유가증권)", "억원"),
    "mcap":    ("ecos", "802Y001", "0183000", "시가총액 (유가증권)", "억원"),
    "ktb3":    ("ecos", "817Y002", "010200000", "국고채 3년", "%"),
    "aa3":     ("ecos", "817Y002", "010300000", "회사채 3년 AA-", "%"),
    "usdkrw":  ("ecos", "731Y001", "0000001", "원/달러", "원"),
    "vkospi":  ("dgk", "getDerivationProductMarketIndex_V2", "코스피 200 변동성지수", "VKOSPI (코스피200 30일 내재변동성)", "pt"),
    "pbr_kospi":  ("krx", "kospi", None, "KOSPI PBR (KRX 가중 주가순자산비율, 2002-04~)", "배"),
    "pbr_kosdaq": ("krx", "kosdaq", None, "KOSDAQ PBR (KRX 가중 주가순자산비율, 2005-10~)", "배"),
}
# KRX 지수 사이트(index.krx.co.kr 지수 상세 > 기간별, 로그인 없음) — 지수 PBR. 2026-12-16 사용자 "해당 시점 때마다 PBR 은 어땠는지 코스피와 코스닥으로".
# KRX 는 코스피 PBR 을 2002-04-23, 코스닥을 2005-10-04 부터 준다(그 전은 0 · 빈칸). 레버리지백테스트_v2 의 kospi_pbr_import.py · kosdaq_pbr_fetch.py 와 같은 화면 · 같은 열.
KRX_IDX_URL = "https://index.krx.co.kr"
KRX_IDX_BLD = "/IDX/03/0304/03040101/mkd03040101T2_02"
KRX_PBR = {"kospi": ({"idx_cd": "1001", "ind_tp_cd": "1", "idx_ind_cd": "001"}, 2002),
           "kosdaq": ({"idx_cd": "2001", "ind_tp_cd": "2", "idx_ind_cd": "001"}, 2005)}
DGK_URL = "https://apis.data.go.kr/1160100/GetMarketIndexInfoService_V2/%s"
VK_MIN_N = 250                 # VKOSPI 는 2020~ 뿐이라 백분위 최소 창을 1년으로(화면에 창 길이를 적는다)
ECOS_START = {"802Y001": "19950103", "817Y002": "19950103", "731Y001": "19950103"}
VIX3M_FROM = "20090918"        # 이 날 뒤 VIX3M 에 없는 VIX 날은 미국 휴일의 얇은 값으로 보고 뺀다

WIN = 2520                     # 백분위 창 — 지난 10년(거래일)
MIN_N = 1260                   # 창이 5년 안 되면 백분위를 안 낸다
COOL = 60                      # 사건 묶음 — 사건 뒤 이 거래일 안의 새 신호는 같은 사건
CLUSTER = 120                  # 위기 묶음 — 앞 사건과 이 거래일(또는 기간 h 가운데 긴 쪽) 안이면 같은 위기로 보고 부트스트랩에서 통째로 뽑는다
HORIZONS = (5, 20, 60, 120, 250)
PATH_MAX = 250
FROZEN = "20261026"            # 규칙을 정한 날 — 이 뒤 사건만 표본 밖
RULES_LOG = [("20261026", "주 지표 · 사건 12 · 문턱을 정함"),
             ("20261027", "VKOSPI(2020~) 지표와 탐색 사건 'VKOSPI 30 첫 돌파'를 더함 — 주 지표 · 다른 사건 · 문턱은 그대로")]
PRIMARY = {"event": "vix30", "h": 60, "series": "kospi",
           "text": "VIX 30 첫 돌파 → KOSPI 60 거래일 수익률 − 같은 기간 평소 60 거래일 수익률(평균 − 평균), 위기 묶음 부트스트랩 90% 구간 — 2026-10-26 설계 때 정함(자료를 받은 날 · 외부 검증 없음)"}
ERAS = (("19950101", "20021231", "1995–2002"), ("20030101", "20091231", "2003–2009"), ("20100101", "20191231", "2010–2019"), ("20200101", "29991231", "2020–"))
NBOOT = 3000
NPLACEBO = 3000
MIN_NEFF = 10                  # 독립 묶음이 이보다 적으면 판정 · 보정 칸에서 뺀다
CI_LEVEL = (0.05, 0.95)        # 90% 구간
VERDICT_V = "평균·중앙 구간 둘 다 같은 쪽으로 0 비킴 · n_eff≥MIN_NEFF · 주 지표만 (2)"
MAP_H, MAP_GAP = 60, 20        # 지도 — 기간 · 국면을 끊는 빈틈(거래일)
VIX_ZONES = ((0, 15, "평온"), (15, 20, "보통"), (20, 30, "불안"), (30, 40, "공포"), (40, 999, "극단 공포"))
MAP_VIX = ((0, 20, "VIX 20 밑"), (20, 30, "VIX 20~30"), (30, 999, "VIX 30 이상"))
MAP_DD = ((-0.10, 1.0, "고점 −10% 안"), (-0.20, -0.10, "−10 ~ −20%"), (-0.30, -0.20, "−20 ~ −30%"), (-9.0, -0.30, "−30% 밑"))
GRID = {"thr": (25, 27.5, 30, 32.5, 35, 40), "h": (20, 40, 60, 80, 120), "cool": (40, 60, 90, 120)}


# ---------------------------------------------------------------- 설정 · 캐시
def _get(key):
    try:
        import importlib.util as ilu
        sp = ilu.spec_from_file_location("설정", os.path.join(BASE, "설정.py"))
        m = ilu.module_from_spec(sp)
        sp.loader.exec_module(m)
        return m.get(key)
    except Exception:
        return os.environ.get(key)


def _load(path):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return None


def _save(path, d):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(d, fh, ensure_ascii=False)
    os.replace(tmp, path)


def _scrub(text, secret):
    t = str(text)
    if secret:
        t = t.replace(secret, "***")
    return t[:300]


def rules_hash():
    """규칙 지문 — 주 지표 · 사건 · 문턱 · 창이 바뀌면 바뀐다(sha256 앞 12자리). 고정일과 함께 결과에 적는다."""
    blob = json.dumps({"primary": PRIMARY, "events": EVENTS, "win": WIN, "min_n": MIN_N, "cool": COOL, "cluster": CLUSTER,
                       "horizons": HORIZONS, "zones": VIX_ZONES, "map": [MAP_VIX, MAP_DD, MAP_H, MAP_GAP], "min_neff": MIN_NEFF,
                       "nboot": NBOOT, "nplacebo": NPLACEBO, "ci": CI_LEVEL, "grid": GRID, "eras": ERAS, "verdict": VERDICT_V},
                      ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:12]


# ---------------------------------------------------------------- 받기
def parse_cboe_csv(text):
    """CBOE 일별 CSV(DATE,OPEN,HIGH,LOW,CLOSE · MM/DD/YYYY — 두 칸짜리면 끝 칸) → {YYYYMMDD: 종가}. 종가가 비거나 0 이하면 뺀다."""
    out = {}
    rd = csv.reader(io.StringIO(text))
    head, ci = None, None
    for row in rd:
        if not row:
            continue
        if head is None:
            head = [c.strip().upper() for c in row]
            ci = head.index("CLOSE") if "CLOSE" in head else len(head) - 1
            continue
        try:
            d = row[head.index("DATE")].strip()
            c = float(row[ci])
        except (ValueError, IndexError):
            continue
        p = d.split("/")
        if len(p) != 3 or c <= 0:
            continue
        out["%04d%02d%02d" % (int(p[2]), int(p[0]), int(p[1]))] = c
    return out


def fetch_cboe(sym, net=True, ttl=TTL):
    """CBOE 지수 일별 종가 {YYYYMMDD: 값} · 받은 시각. 못 받으면 받아 둔 것."""
    path = os.path.join(CACHE, "cboe_%s.json" % sym)
    d = _load(path)
    if d and (not net or time.time() - d.get("ts", 0) < ttl):
        return d.get("v") or {}, d.get("ts")
    if not net:
        return (d or {}).get("v") or {}, (d or {}).get("ts")
    try:
        import requests
        r = requests.get(CBOE_URL % sym, timeout=60, headers={"User-Agent": "Mozilla/5.0"})       # 머리글은 latin-1 만 — 한글을 넣으면 요청이 안 나간다
        r.raise_for_status()
        v = parse_cboe_csv(r.text)
    except Exception:
        v = {}
    if len(v) > 100:
        _save(path, {"ts": time.time(), "v": v, "src": CBOE_URL % sym})
        return v, time.time()
    return (d or {}).get("v") or {}, (d or {}).get("ts")


def fetch_ecos(table, item, start=None, net=True, ttl=TTL):
    """ECOS 일별 {YYYYMMDD: 값} · 받은 시각. 1만 줄씩 나눠 받는다. 키는 오류 문자열에서도 지운다."""
    path = os.path.join(CACHE, "ecos_%s_%s.json" % (table, item))
    d = _load(path)
    if d and (not net or time.time() - d.get("ts", 0) < ttl):
        return d.get("v") or {}, d.get("ts")
    key = _get("ECOS_API_KEY")
    if not key or not net:
        return (d or {}).get("v") or {}, (d or {}).get("ts")
    start = start or ECOS_START.get(table, "19950103")
    end = time.strftime("%Y%m%d")
    v, lo, step, err = {}, 1, 10000, None
    try:
        import requests
        while lo < 200000:
            js = requests.get(ECOS_URL % (key, lo, lo + step - 1, table, start, end, item), timeout=90).json()
            blk = js.get("StatisticSearch") or {}
            rows = blk.get("row") or []
            for x in rows:
                try:
                    v[str(x["TIME"])] = float(x["DATA_VALUE"])
                except (KeyError, TypeError, ValueError):
                    pass
            total = int(blk.get("list_total_count") or 0)
            if not rows or lo + step - 1 >= total:
                break
            lo += step
    except Exception as e:
        err = _scrub(e, key)
    if len(v) > 100:
        _save(path, {"ts": time.time(), "v": v, "item": item, "table": table})
        return v, time.time()
    if err:
        print("ECOS 받기 실패 %s/%s: %s" % (table, item, err), flush=True)
    return (d or {}).get("v") or {}, (d or {}).get("ts")


def fetch_dgk(op, idx_nm, net=True, ttl=TTL):
    """공공데이터포털 금융위원회_지수시세정보 V2 — 지수 하나의 일별 종가 {YYYYMMDD: 값} · 받은 시각. 1천 줄씩. 키는 오류 문자열에서도 지운다."""
    path = os.path.join(CACHE, "dgk_%s.json" % idx_nm.replace(" ", "_"))
    d = _load(path)
    if d and (not net or time.time() - d.get("ts", 0) < ttl):
        return d.get("v") or {}, d.get("ts")
    key = _get("DATA_GO_KR_KEY")
    if not key or not net:
        return (d or {}).get("v") or {}, (d or {}).get("ts")
    v, page, err = {}, 1, None
    try:
        import requests
        while page < 60:
            js = requests.get(DGK_URL % op, timeout=60, params={"serviceKey": key, "resultType": "json", "numOfRows": "1000",
                                                                 "pageNo": str(page), "idxNm": idx_nm}).json()
            body = (js.get("response") or {}).get("body") or {}
            items = (body.get("items") or {}).get("item") or []
            for x in items:
                try:
                    if x.get("idxNm") == idx_nm:
                        v[str(x["basDt"])] = float(x["clpr"])
                except (KeyError, TypeError, ValueError):
                    pass
            if not items or page * 1000 >= int(body.get("totalCount") or 0):
                break
            page += 1
    except Exception as e:
        err = _scrub(e, key)
    if len(v) > 100:
        _save(path, {"ts": time.time(), "v": v, "op": op, "idx": idx_nm})
        return v, time.time()
    if err:
        print("공공데이터포털 받기 실패 %s: %s" % (idx_nm, err), flush=True)
    return (d or {}).get("v") or {}, (d or {}).get("ts")


def fetch_krx_pbr(name, net=True, ttl=TTL):
    """KRX 지수 PBR(그날 종가 기준 가중 주가순자산비율) {YYYYMMDD: 값} · 받은 시각. 처음엔 PBR 이 나오는 해부터 해마다 한 번,
    그 뒤로는 캐시 마지막 해부터만 다시 받는다(그 해 값은 통째로 덮는다 — 장중에 받은 값도 다음에 고쳐진다).
    사이트가 robots.txt 로 자동 수집을 막아 두어 필요한 만큼만, 요청 사이 1초씩 쉰다. 한 해라도 실패하면 캐시를 안 바꾼다(다음에 다시)."""
    path = os.path.join(CACHE, "krx_pbr_%s.json" % name)
    d = _load(path) or {}
    old = d.get("v") or {}
    if old and (not net or time.time() - d.get("ts", 0) < ttl):
        return old, d.get("ts")
    if not net:
        return old, d.get("ts")
    params, y0 = KRX_PBR[name]
    lt = time.localtime()
    end = time.strftime("%Y%m%d", lt if lt.tm_hour >= 16 else time.localtime(time.time() - 86400))   # 16시 전 오늘 값은 장중이라 안 받는다
    v, err, got = dict(old), None, 0
    try:
        import requests
        hd = {"User-Agent": "Mozilla/5.0"}
        for y in range(int(max(old)[:4]) if old else y0, int(end[:4]) + 1):
            otp = requests.get(KRX_IDX_URL + "/contents/COM/GenerateOTP.jspx", params={"bld": KRX_IDX_BLD, "name": "form"}, headers=hd, timeout=30).text
            r = requests.post(KRX_IDX_URL + "/contents/IDX/99/IDX99000001.jspx", headers=hd, timeout=90,
                              data={"code": otp, **params, "fromdate": "%d0101" % y, "todate": min("%d1231" % y, end)})
            rows = r.json().get("output") or []
            got += len(rows)
            for x in rows:
                dd = re.sub(r"\D", "", str(x.get("trd_dd", "")))
                try:
                    pv = float(str(x.get("wt_stkprc_netasst_rto", "")).replace(",", ""))
                except ValueError:
                    continue
                if len(dd) == 8 and dd <= end and pv > 0:
                    v[dd] = pv
            time.sleep(1)
    except Exception as e:
        err = type(e).__name__
    if not err and got == 0:          # 응답은 왔는데 줄이 0 — 꼴이 바뀌었거나 막힘. 캐시를 새것으로 찍지 않는다(검토 12-19)
        err = "빈 응답(줄 0)"
    if err:
        print("KRX PBR 받기 실패 %s: %s" % (name, err), flush=True)
        return v, d.get("ts")
    if len(v) > 100:
        _save(path, {"ts": time.time(), "v": v, "src": KRX_IDX_URL + " 지수 상세 > 기간별 · " + params["idx_cd"] + " · wt_stkprc_netasst_rto"})
        return v, time.time()
    return old, d.get("ts")


def fetch_all(net=True):
    """SERIES 전부 → ({이름: {날짜: 값}}, {이름: {label, unit, src, n, from, to, ts}}). 비어 돌아온 자료는 meta 에 empty=True."""
    data, meta = {}, {}
    for name, (src, a, b, label, unit) in SERIES.items():
        if src == "cboe":
            v, ts = fetch_cboe(a, net)
            where = "CBOE %s_History.csv" % a
        elif src == "dgk":
            v, ts = fetch_dgk(a, b, net)
            where = "공공데이터포털 금융위원회_지수시세정보 · %s" % b
        elif src == "krx":
            v, ts = fetch_krx_pbr(a, net)
            where = "KRX 지수 사이트(index.krx.co.kr) %s PBR" % ("코스피" if a == "kospi" else "코스닥")
        else:
            v, ts = fetch_ecos(a, b, net=net)
            where = "ECOS %s · %s" % (a, b)
        data[name] = v
        ks = sorted(v)
        meta[name] = {"label": label, "unit": unit, "src": where, "n": len(ks), "from": ks[0] if ks else None, "to": ks[-1] if ks else None,
                      "ts": ts, "empty": not ks}
    return data, meta


def clean(data):
    """받은 자료 다듬기 — (다듬은 사본, 뺀 것 기록). 미국: 2009-09 뒤 VIX3M 에 없는 VIX 날(휴일 얇은 값). 한국: 토요일 반일장(~2000-07)."""
    out = {k: dict(v or {}) for k, v in data.items()}
    log = {}
    vix, v3 = out.get("vix") or {}, out.get("vix3m") or {}
    if v3:
        lo, hi = max(VIX3M_FROM, min(v3)), max(v3)
        drop = sorted(d for d in vix if lo <= d <= hi and d not in v3)        # VIX3M 이 받아진 범위 안에서만 — VIX3M 이 늦게 붙은 날은 휴일이 아니다
        for d in drop:
            vix.pop(d, None)
        log["vix_holiday"] = drop
        log["vix_after_v3"] = sum(1 for d in vix if d > hi)                     # VIX3M 이 아직 없는 최근 날(비율만 비고 VIX 는 그대로)
    sat = []
    for name in ("kospi", "kosdaq", "frgn", "mcap", "ktb3", "aa3", "usdkrw", "vkospi"):
        s = out.get(name) or {}
        for d in [d for d in s if _weekday(d) == 5]:
            s.pop(d)
            if name == "kospi":
                sat.append(d)
    log["saturday"] = len(sat)
    return out, log


def _weekday(d):
    try:
        return dt.date(int(d[:4]), int(d[4:6]), int(d[6:8])).weekday()
    except Exception:
        return -1


def splice_recent(base, extra, tol=0.0005, overlap=5):
    """base(공식, ECOS) 끝 뒤의 날을 extra(같은 지수의 다른 캐시)로 잇는다 — 겹친 마지막 overlap 일이 tol 안에서 같을 때만.
    (이어 붙인 사본, 이은 날 목록) — 안 맞으면 base 그대로."""
    if not base or not extra:
        return dict(base or {}), []
    last = max(base)
    common = sorted(d for d in base if d in extra)[-overlap:]
    if len(common) < 3:
        return dict(base), []
    for d in common:
        a, b = base[d], extra[d]
        if not a or abs(a - b) / abs(a) > tol:
            return dict(base), []
    add = sorted(d for d in extra if d > last and _weekday(d) < 5)
    out = dict(base)
    for d in add:
        out[d] = extra[d]
    return out, add


# ---------------------------------------------------------------- 시계열 도구(순수)
def sorted_series(d):
    ks = sorted(d)
    return ks, [d[k] for k in ks]


def asof(dates_src, vals_src, dates_dst, strict=True):
    """dates_dst 각 날짜에 src 의 '그 날 이전(strict) / 이하' 마지막 값과 그 날짜. 값이 없으면 None.
    strict=True — 미국 종가를 한국 날짜에 붙일 때(미국 D 종가는 한국 D+1 부터 안다)."""
    out_v, out_d = [], []
    for d in dates_dst:
        i = (bisect.bisect_left(dates_src, d) if strict else bisect.bisect_right(dates_src, d)) - 1
        if i >= 0:
            out_v.append(vals_src[i])
            out_d.append(dates_src[i])
        else:
            out_v.append(None)
            out_d.append(None)
    return out_v, out_d


def trailing_pct(vals, win=WIN, min_n=MIN_N):
    """그날 값의 지난 win 개(그날 제외) 가운데 자리(0~100) — (작은 값 수 + 같은 값 × ½) ÷ 개수. None 은 건너뛴다. 개수 < min_n 이면 None."""
    out = [None] * len(vals)
    window, q = [], []
    for i, v in enumerate(vals):
        if v is not None and len(window) >= min_n:
            lo = bisect.bisect_left(window, v)
            hi = bisect.bisect_right(window, v)
            out[i] = (lo + 0.5 * (hi - lo)) / len(window) * 100
        if v is not None:
            bisect.insort(window, v)
            q.append(v)
            if len(q) > win:
                old = q.pop(0)
                window.pop(bisect.bisect_left(window, old))
    return out


def rvol(closes, n=20):
    """연율 실현변동성(%) — 지난 n 개 일간 로그수익률 표준편차 × √252 × 100."""
    out = [None] * len(closes)
    r = [None] + [math.log(closes[i] / closes[i - 1]) if (closes[i] and closes[i - 1]) else None for i in range(1, len(closes))]
    for i in range(n, len(closes)):
        w = r[i - n + 1:i + 1]
        if any(x is None for x in w):
            continue
        out[i] = st.pstdev(w) * math.sqrt(252) * 100
    return out


def drawdown(closes, n=252):
    """지난 n 거래일(그날 포함) 최고 종가 대비 낙폭(0 이하, 비율)."""
    from collections import deque
    out = [None] * len(closes)
    dq = deque()
    for i, c in enumerate(closes):
        while dq and closes[dq[-1]] <= c:
            dq.pop()
        dq.append(i)
        while dq[0] <= i - n:
            dq.popleft()
        if i >= n - 1 and closes[dq[0]]:
            out[i] = c / closes[dq[0]] - 1
    return out


def roll_sum(vals, n):
    out = [None] * len(vals)
    s, bad = 0.0, 0
    for i, v in enumerate(vals):
        s += v if v is not None else 0.0
        bad += v is None
        if i >= n:
            o = vals[i - n]
            s -= o if o is not None else 0.0
            bad -= o is None
        if i >= n - 1 and bad == 0:
            out[i] = s
    return out


def chg(vals, n):
    """n 개 전 대비 변화율(비율)."""
    return [(vals[i] / vals[i - n] - 1) if (i >= n and vals[i] and vals[i - n]) else None for i in range(len(vals))]


def zone(v, zones):
    if v is None:
        return None
    for lo, hi, name in zones:
        if lo <= v < hi:
            return name
    return None


def _days(a, b):
    try:
        return (dt.date(int(b[:4]), int(b[4:6]), int(b[6:])) - dt.date(int(a[:4]), int(a[4:6]), int(a[6:]))).days
    except Exception:
        return None


def _fresh(a, b, lim):
    """a(값의 날짜)가 b 보다 lim 일 넘게 묵지 않았나 — 같은 날(0일)도 참."""
    x = _days(a, b)
    return x is not None and 0 <= x <= lim


# ---------------------------------------------------------------- 한국 달력 위의 한 판
def us_frame(data):
    """미국 거래일 위 — VIX · VIX3M · 비율(같은 날 둘 다 있을 때) · 10년 백분위(미국 거래일로)."""
    vd, vv = sorted_series(data.get("vix") or {})
    m3 = data.get("vix3m") or {}
    U = {"d": vd, "vix": vv, "vix_pct": trailing_pct(vv)}
    rd = [d for d in vd if d in m3]
    rv = [data["vix"][d] / m3[d] for d in rd]
    U["rd"], U["ratio"], U["ratio_pct"] = rd, rv, trailing_pct(rv)
    U["vix3m"] = [m3.get(d) for d in vd]
    return U


def build_frame(data, kospi_extra=None, kosdaq_extra=None, breadth=None):
    """한국 거래일(KOSPI 날짜, 토요일 뺌) 위에 모든 숫자를 그날 알 수 있던 값으로 붙인 판.
    미국 숫자는 strict asof(그날보다 앞선 미국 날짜, 백분위는 미국 거래일로 잰 값), 한국 숫자는 그날 값(장 마감 뒤에 안다 → 신호는 하루 뒤에 산다)."""
    kos = data.get("kospi") or {}
    spliced = {}
    if kospi_extra:
        kos, spliced["kospi"] = splice_recent(kos, kospi_extra)
    kq = data.get("kosdaq") or {}
    if kosdaq_extra:
        kq, spliced["kosdaq"] = splice_recent(kq, kosdaq_extra)
    D, K = sorted_series({d: v for d, v in kos.items() if _weekday(d) < 5})
    F = {"d": D, "kospi": K, "spliced": spliced}
    F["kosdaq"] = [kq.get(d) for d in D]                         # 같은 날 값만(KOSDAQ 은 2003~)
    U = us_frame(data)
    F["vix"], F["vix_d"] = asof(U["d"], U["vix"], D, strict=True)
    F["vix_pct"], _ = asof(U["d"], U["vix_pct"], D, strict=True)
    F["vix_ratio"], F["vix3m_d"] = asof(U["rd"], U["ratio"], D, strict=True)
    F["vix_ratio_pct"], _ = asof(U["rd"], U["ratio_pct"], D, strict=True)
    # 새 미국 종가가 들어온 한국 날 · 한국이 마지막으로 본 값 대비 변화(급등 신호는 이것 — 한국 휴장 사이 움직임도 다 담는다)
    F["vix_fresh"] = [d is not None and (i == 0 or d != F["vix_d"][i - 1]) for i, d in enumerate(F["vix_d"])]
    F["vix_chg1"] = [(F["vix"][i] / F["vix"][i - 1] - 1) if (i and F["vix_fresh"][i] and F["vix"][i] and F["vix"][i - 1]) else None
                     for i in range(len(D))]
    for name in ("frgn", "mcap", "ktb3", "aa3", "usdkrw", "vkospi", "pbr_kospi", "pbr_kosdaq"):
        sd, sv = sorted_series(data.get(name) or {})
        v, dd = asof(sd, sv, D, strict=False)
        v = [x if (x is not None and xd is not None and _fresh(xd, d, 7)) else None for x, xd, d in zip(v, dd, D)]   # 일주일 넘게 묵은 값은 없음
        F[name] = v
        F[name + "_d"] = dd
    F["frgn"] = [v if dd == d else None for v, dd, d in zip(F["frgn"], F["frgn_d"], D)]   # 외국인은 그날 값만(앞날 값을 끌어오지 않는다)
    F["spread_aa"] = [((a - b) * 100) if (a is not None and b is not None) else None for a, b in zip(F["aa3"], F["ktb3"])]      # bp
    F["rv20"] = rvol(K, 20)
    F["dd252"] = drawdown(K, 252)
    F["frgn5"] = roll_sum(F["frgn"], 5)
    F["frgn20"] = roll_sum(F["frgn"], 20)
    # 시장이 커진 만큼 금액이 커지므로 시가총액 대비(%)로 잰다 — 백분위 · 사건 · 극단 판정은 모두 이것
    F["frgn20_cap"] = [(f / m * 100) if (f is not None and m) else None for f, m in zip(F["frgn20"], F["mcap"])]
    F["fx20"] = chg(F["usdkrw"], 20)
    F["kospi_usd"] = [(k / u) if (k and u) else None for k, u in zip(K, F["usdkrw"])]
    if breadth:
        bd = breadth.get("d") or []
        bi = {d: i for i, d in enumerate(bd)}
        F["above200"] = [(breadth["above200"][bi[d]] if d in bi else None) for d in D]
        F["breadth_n"] = [(breadth["n"][bi[d]] if (d in bi and breadth.get("n")) else None) for d in D]
    else:
        F["above200"] = [None] * len(D)
        F["breadth_n"] = [None] * len(D)
    for k in ("rv20", "dd252", "frgn20_cap", "spread_aa", "fx20", "above200"):
        F[k + "_pct"] = trailing_pct(F[k])
    # PBR — 화면에 '그때 값 · 지난 10년 가운데 자리'로만 쓴다(사건 · 판정엔 안 쓴다). 자리는 그날 값만으로(앞날 값을 끌어온 날을 두 번 세지 않게)
    for k in ("pbr_kospi", "pbr_kosdaq"):
        F[k + "_pct"] = trailing_pct([v if dd == d else None for v, dd, d in zip(F[k], F[k + "_d"], D)])
    # VKOSPI — 백분위 · 사건은 그날 값만(앞날 값을 끌어온 날을 표본에 두 번 넣지 않게), 화면의 '지금'만 일주일 안의 마지막 값을 끌어온다
    F["vkospi_s"] = [v if dd == d else None for v, dd, d in zip(F["vkospi"], F["vkospi_d"], D)]
    ps = trailing_pct(F["vkospi_s"], WIN, VK_MIN_N)                          # 2020~ 뿐 — 창이 10년이 안 된다(화면에 적는다)
    F["vkospi_pct"], F["vkospi_n"] = [], []
    c, lp = 0, None
    for x, xs, p_ in zip(F["vkospi"], F["vkospi_s"], ps):
        if xs is not None:
            c += 1
            lp = p_
        F["vkospi_pct"].append(lp if x is not None else None)
        F["vkospi_n"].append(min(c, WIN))
    return F


# ---------------------------------------------------------------- 사건
def fire(cond, cool=COOL, fresh_only=True):
    """cond[i] 가 참인 날 가운데 — (fresh_only 면 전날 거짓이었고) 앞 사건에서 cool 거래일이 지난 날. 사건 자리 목록."""
    out, last = [], -10 ** 9
    for i, c in enumerate(cond):
        if not c:
            continue
        if fresh_only and i > 0 and cond[i - 1]:
            continue
        if i - last <= cool:
            continue
        out.append(i)
        last = i
    return out


def _ge(xs, t):
    return [x is not None and x >= t for x in xs]


def _le(xs, t):
    return [x is not None and x <= t for x in xs]


def _any_back(cond, n):
    """지난 n 일(그날 포함) 안에 한 번이라도 참."""
    out, last = [], -10 ** 9
    for i, c in enumerate(cond):
        if c:
            last = i
        out.append(i - last < n)
    return out


EVENTS = [
    # key, 이름, 무리, 규칙 설명, 산다(0 = 신호 그날 종가 — 미국 숫자는 이미 하루 늦게 붙었다 · 1 = 하루 뒤 종가)
    ("vix30", "VIX 30 첫 돌파", "미국 공포", "VIX 종가가 30 이상으로 올라선 첫날(앞 사건 뒤 60 거래일은 같은 사건)", 0),
    ("vix20", "VIX 20 첫 돌파", "미국 공포", "VIX 종가가 20 이상으로 올라선 첫날", 0),
    ("vix40", "VIX 40 첫 돌파", "미국 공포", "VIX 종가가 40 이상으로 올라선 첫날", 0),
    ("vixjump", "VIX +30% 급등", "미국 공포", "한국이 마지막으로 본 VIX 보다 30% 이상 뛴 새 종가가 들어온 날", 0),
    ("vixp95", "VIX 10년 중 상위 5%", "미국 공포", "VIX 가 지난 10년(미국 거래일) 값 가운데 상위 5% 안으로 들어선 첫날", 0),
    ("inv", "VIX 기간구조 역전", "미국 공포", "VIX ÷ VIX3M ≥ 1 — 단기 공포가 3개월 공포보다 비싸진 첫날(2009-09~, 2008 은 자료 없음)", 0),
    ("kdd20", "KOSPI 고점 대비 −20%", "한국 낙폭", "KOSPI 가 지난 1년 최고 종가보다 20% 이상 내려선 첫날", 1),
    ("krv95", "KOSPI 변동성 10년 중 상위 5%", "한국 낙폭", "KOSPI 20일 실현변동성이 지난 10년 상위 5% 안으로 들어선 첫날(VKOSPI 대신)", 1),
    ("vkospi30", "VKOSPI 30 첫 돌파", "한국 공포", "한국 공포지수 VKOSPI(코스피200 내재변동성) 종가가 30 이상으로 올라선 첫날(2020~ 자료뿐 — 2026-10-27 추가, 탐색)", 1),
    ("breadth15", "200일선 위 종목 15% 밑", "한국 낙폭", "가격 캐시 종목 가운데 200일 이동평균 위에 있는 비율이 15% 밑으로 내려선 첫날(2011~, 지금 살아 있는 종목만)", 1),
    ("frgn5", "외국인 20일 순매도 10년 중 하위 5%", "한국 수급", "유가증권 외국인 20일 순매수 ÷ 시가총액이 지난 10년 하위 5% 안으로 들어선 첫날", 1),
    ("spread95", "회사채 스프레드 10년 중 상위 5%", "한국 신용", "회사채 3년 AA- − 국고채 3년 금리차가 지난 10년 상위 5% 안으로 들어선 첫날", 1),
    ("fear_dd", "공포 + 낙폭", "묶음", "지난 10 거래일 안에 VIX ≥ 30 그리고 KOSPI 고점 대비 −15% 밑", 1),
    ("fear_dd_flow", "공포 + 낙폭 + 수급 반전", "묶음",
     "공포 + 낙폭에 더해 외국인 5일 순매수 합 > 0, 그 직전 20일 합 < 0(팔다가 사기 시작) — 초안의 세 조건", 1),
]
EVENT_KEYS = [e[0] for e in EVENTS]


def event_conditions(F):
    """{key: cond 목록} — EVENTS 순서."""
    n = len(F["d"])
    vix = F["vix"]
    fear10 = _any_back(_ge(vix, 30), 10)
    dd15 = _le(F["dd252"], -0.15)
    prev20 = [F["frgn20"][i - 5] if i >= 5 else None for i in range(n)]
    flow = [(a is not None and a > 0) and (b is not None and b < 0) for a, b in zip(F["frgn5"], prev20)]
    return {
        "vix30": _ge(vix, 30), "vix20": _ge(vix, 20), "vix40": _ge(vix, 40), "vixjump": _ge(F["vix_chg1"], 0.30),
        "vixp95": _ge(F["vix_pct"], 95), "inv": _ge(F["vix_ratio"], 1.0),
        "kdd20": _le(F["dd252"], -0.20), "krv95": _ge(F["rv20_pct"], 95), "frgn5": _le(F["frgn20_cap_pct"], 5), "vkospi30": _ge(F["vkospi_s"], 30),
        "spread95": _ge(F["spread_aa_pct"], 95), "breadth15": _le(F["above200"], 15.0),
        "fear_dd": [a and b for a, b in zip(fear10, dd15)],
        "fear_dd_flow": [a and b and c for a, b, c in zip(fear10, dd15, flow)],
    }


NEED = {"vix30": ["vix"], "vix20": ["vix"], "vix40": ["vix"], "vixjump": ["vix"], "vixp95": ["vix_pct"], "inv": ["vix_ratio"],
        "kdd20": ["dd252"], "krv95": ["rv20_pct"], "frgn5": ["frgn20_cap_pct"], "spread95": ["spread_aa_pct"], "breadth15": ["above200"],
        "fear_dd": ["vix", "dd252"], "fear_dd_flow": ["vix", "dd252", "frgn20"], "vkospi30": ["vkospi_s"]}


def event_window(F, key):
    """그 사건을 셀 수 있는 첫 자리(자료가 다 있는 첫날) — 기저율도 이 날부터 센다(같은 기간 비교)."""
    need = NEED[key]
    for i in range(len(F["d"])):
        if all(F[k][i] is not None for k in need):
            return i
    return None


# ---------------------------------------------------------------- 사건 뒤
def forward(closes, j, horizons=HORIZONS):
    """j 날 종가에 샀을 때 — {h: {ret, mae, trough, rec}}(h 거래일 뒤 자료가 없으면 그 h 는 없음).
    mae = 그동안 가장 낮은 종가 ÷ 산 값 − 1(≤0) · trough = 그 날까지 거래일 · rec = 산 값을 되찾은 첫 거래일(그 기간 안, 못 찾으면 None)."""
    out = {}
    if j is None or j >= len(closes) or not closes[j]:
        return out
    c0 = closes[j]
    lo, lo_k, rec, under = c0, 0, None, False
    k_done = 0
    for h in sorted(horizons):
        if j + h >= len(closes) or closes[j + h] is None:
            break
        for k in range(k_done + 1, h + 1):
            c = closes[j + k]
            if c is None:
                continue
            if c < lo:
                lo, lo_k = c, k
            if c < c0:
                under = True
            elif under and rec is None:
                rec = k
        k_done = h
        out[h] = {"ret": closes[j + h] / c0 - 1, "mae": lo / c0 - 1, "trough": lo_k, "rec": rec if under else 0}
    return out


def path(closes, j, kmax=PATH_MAX):
    """j 부터 k 거래일 뒤 누적 수익률(비율) 목록(자료 있는 데까지)."""
    if j is None or j >= len(closes) or not closes[j]:
        return []
    c0 = closes[j]
    out = []
    for k in range(0, min(kmax, len(closes) - 1 - j) + 1):
        c = closes[j + k]
        if c is None:
            break
        out.append(round(c / c0 - 1, 5))
    return out


def _q(vs, p):
    if not vs:
        return None
    s = sorted(vs)
    x = (len(s) - 1) * p
    lo = int(math.floor(x))
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (x - lo)


def summ(vs):
    if not vs:
        return {"n": 0}
    return {"n": len(vs), "mean": st.fmean(vs), "median": st.median(vs), "hit": sum(1 for v in vs if v > 0) / len(vs),
            "p10": _q(vs, .10), "p25": _q(vs, .25), "p75": _q(vs, .75), "p90": _q(vs, .90), "min": min(vs), "max": max(vs)}


def wilson(k, n, z=1.645):
    """이긴 비율의 90% 구간(윌슨)."""
    if not n:
        return None
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return [max(0.0, c - h), min(1.0, c + h)]


def sign_p(k, n):
    """부호 검정 단측 p — n 번 가운데 k 번 이상 평소 중앙을 넘을 확률(동전 반반)."""
    if not n:
        return None
    return sum(math.comb(n, i) for i in range(k, n + 1)) / 2 ** n


def boot_ci(vs, base_mean, nboot=2000, seed=7, lo=.05, hi=.95):
    """사건을 하나씩 다시 뽑아(복원) 평균 − 기저 평균의 lo · hi 분위 — 섹터 · 후보 검증(날 단위)이 쓴다."""
    if len(vs) < 2:
        return None
    rng = random.Random(seed)
    n = len(vs)
    ms = sorted(sum(vs[rng.randrange(n)] for _ in range(n)) / n - base_mean for _ in range(nboot))
    return [ms[int(lo * (nboot - 1))], ms[int(hi * (nboot - 1))]]


def clusters(js, gap):
    """사건 자리(오름차순) → 묶음(자리 목록들). 앞 사건과 gap 거래일 미만이면 같은 묶음."""
    out = []
    for j in sorted(js):
        if out and j - out[-1][-1] < gap:
            out[-1].append(j)
        else:
            out.append([j])
    return out


def base_blocks(closes, s0, n, h):
    """평소 표본을 기간 길이(최소 20) 덩어리로 — 덩어리마다 (h 거래일 수익률 합, 개수). 덩어리를 다시 뽑아 평소 평균의 불확실성을 잰다."""
    L = max(h, 20)
    out = []
    for a in range(s0, n - h, L):
        s, c = 0.0, 0
        for j in range(a, min(a + L, n - h)):
            if closes[j] and closes[j + h]:
                s += closes[j + h] / closes[j] - 1
                c += 1
        if c:
            out.append((s, c))
    return out


def boot_cluster(groups, blocks, nboot=NBOOT, seed=7, stat="mean", base_fixed=None):
    """위기 묶음(사건 수익률 목록들)을 통째로 다시 뽑아 사건 통계 − 평소 통계(덩어리 다시 뽑기)의 90% 구간.
    stat='median' 이면 사건 중앙 − 평소 중앙(base_fixed, 표본이 커 고정)."""
    if len(groups) < 2 or not blocks:
        return None
    rng = random.Random(seed)
    G, Bn = len(groups), len(blocks)
    ds = []
    for _ in range(nboot):
        vs = []
        for _ in range(G):
            vs.extend(groups[rng.randrange(G)])
        if stat == "median":
            ds.append(st.median(vs) - base_fixed)
        else:
            s = c = 0.0
            for _ in range(Bn):
                b = blocks[rng.randrange(Bn)]
                s += b[0]
                c += b[1]
            ds.append(sum(vs) / len(vs) - s / c)
    ds.sort()
    return [ds[int(.05 * (nboot - 1))], ds[int(.95 * (nboot - 1))]]


def placebo(pool, n, ev_mean, nrep=NPLACEBO, seed=11, pools=None):
    """같은 기간 아무 날 n 개를 뽑은 평균 nrep 번 — 사건 평균의 자리(0~100) · 단측 p(≥) · 양쪽 p.
    pools(사건마다 자기 뽑기 바구니 — 변동성 맞춤)가 주어지면 사건 k 몫은 pools[k] 에서 뽑는다."""
    if (not pool and not pools) or n < 1 or ev_mean is None:
        return None
    rng = random.Random(seed)
    ms = []
    if pools:
        for _ in range(nrep):
            ms.append(sum(p[rng.randrange(len(p))] for p in pools) / len(pools))
    else:
        m = len(pool)
        for _ in range(nrep):
            ms.append(sum(pool[rng.randrange(m)] for _ in range(n)) / n)
    ge = sum(1 for x in ms if x >= ev_mean)
    le = sum(1 for x in ms if x <= ev_mean)
    p_ge, p_le = (ge + 1) / (nrep + 1), (le + 1) / (nrep + 1)
    return {"pct": (nrep - ge) / nrep * 100, "p": p_ge, "p2": min(1.0, 2 * min(p_ge, p_le)), "mean": st.fmean(ms), "p5": _q(ms, .05), "p95": _q(ms, .95)}


def bh(ps):
    """벤야미니-호흐베르크 q — 입력 순서대로. None 은 None."""
    idx = [i for i, p in enumerate(ps) if p is not None]
    m = len(idx)
    q = [None] * len(ps)
    if not m:
        return q
    order = sorted(idx, key=lambda i: ps[i])
    run = 1.0
    for rank in range(m, 0, -1):
        i = order[rank - 1]
        run = min(run, ps[i] * m / rank)
        q[i] = run
    return q


def verdict(ci, ci_med=None, n_eff=None):
    """주 지표의 판정 문장 — 독립 묶음이 MIN_NEFF 미만이면 판단하지 않는다. 평균 · 중앙 구간이 같은 쪽으로 0 을 비켜야 '나았다 · 못했다'."""
    if not ci or (n_eff is not None and n_eff < MIN_NEFF):
        return "표본이 적어 판단하지 않음"
    up = ci[0] > 0 and (ci_med is None or ci_med[0] > 0)
    dn = ci[1] < 0 and (ci_med is None or ci_med[1] < 0)
    if up:
        return "평소보다 나았다"
    if dn:
        return "평소보다 못했다"
    return "차이를 확신할 수 없다"


def _pool(closes, s0, n, h, cond=None):
    return [closes[j + h] / closes[j] - 1 for j in range(s0, n - h) if closes[j] and closes[j + h] and (cond is None or cond(j))]


def study(F, key, idx_events, series="kospi", buy_lag=0, horizons=HORIZONS, nboot=NBOOT, nplacebo=NPLACEBO, w0=None, cond=None, light=False):
    """사건 하나의 연구 — 사건마다 산 날 · 결과, 기간마다 사건 vs 평소(같은 기간), 경로 다발, 무너짐 점검.
    light=True 면 기간마다 평균 차이 · 위기 묶음 구간만(격자용)."""
    closes = F[series]
    D = F["d"]
    n = len(D)
    if w0 is None:
        w0 = event_window(F, key) or 0
    s0 = next((i for i in range(w0, n) if closes[i] is not None), None)        # 결과 지수가 있는 첫날(KOSDAQ 은 2003~)
    rows = []
    for i in idx_events:
        j = i + buy_lag
        if j >= n or s0 is None or j < s0 or closes[j] is None:
            continue
        fw = forward(closes, j, horizons)
        rows.append({"i": i, "sig": D[i], "buy": D[j], "j": j, "fw": fw, "path": [] if light else path(closes, j)})
    out = {"key": key, "series": series, "buy_lag": buy_lag, "n_events": len(rows), "from": D[s0] if s0 is not None else None, "h": {}}
    if s0 is None:
        return out, rows
    last_year = D[-1][:4]
    rv = F.get("rv20")
    for h in horizons:
        rr = [r for r in rows if h in r["fw"]]
        ev = [r["fw"][h]["ret"] for r in rr]
        pool = _pool(closes, s0, n, h)
        E, B = summ(ev), summ(pool)
        groups = [[r["fw"][h]["ret"] for r in rr if r["j"] in g] for g in clusters([r["j"] for r in rr], max(h, CLUSTER))]
        blocks = base_blocks(closes, s0, n, h)
        res = {"ev": E, "base": B, "n_eff": len(groups)}
        if not (E["n"] and B["n"]):
            out["h"][str(h)] = res
            continue
        res["ex_mean"] = E["mean"] - B["mean"]
        res["ex_median"] = E["median"] - B["median"]
        res["ci"] = boot_cluster(groups, blocks, nboot, seed=7 + h)
        if light:
            out["h"][str(h)] = res
            continue
        ev_mae = [r["fw"][h]["mae"] for r in rr]
        pool_mae = []
        for j in range(s0, n - h, 5):                                          # 평소 추가 하락은 5일 간격으로만(같은 분포, 계산만 줄인다)
            if closes[j]:
                seg = [c for c in closes[j:j + h + 1] if c is not None]
                pool_mae.append(min(seg) / closes[j] - 1)
        res.update({"mae": summ(ev_mae), "base_mae": summ(pool_mae),
                    "mae_le10": (sum(1 for x in ev_mae if x <= -0.10) / len(ev_mae)) if ev_mae else None,
                    "base_mae_le10": (sum(1 for x in pool_mae if x <= -0.10) / len(pool_mae)) if pool_mae else None,
                    "trough": st.fmean([r["fw"][h]["trough"] for r in rr]) if rr else None,
                    "rec_med": _q([r["fw"][h]["rec"] for r in rr if r["fw"][h]["rec"] is not None], .5),
                    "no_rec": sum(1 for r in rr if r["fw"][h]["rec"] is None) / len(rr) if rr else None})
        res["ci_med"] = boot_cluster(groups, blocks, nboot, seed=17 + h, stat="median", base_fixed=B["median"])
        res["hit_ci"] = wilson(sum(1 for v in ev if v > 0), len(ev))
        k_sign = sum(1 for v in ev if v > B["median"])
        res["sign"] = {"k": k_sign, "n": len(ev), "p": sign_p(k_sign, len(ev))}
        res["placebo"] = placebo(pool, len(ev), E["mean"], nplacebo, seed=11 + h)
        # 변동성 맞춤 — 사건 날 KOSPI 20일 변동성 '수준'의 십분위(같은 기간 전 표본으로 자른 경계)가 같은 날들만 평소로.
        # 비교의 잣대일 뿐 신호가 아니라 전 표본 경계를 쓴다(1997~99 처럼 10년 백분위가 아직 없는 사건도 맞출 수 있게). 못 맞춘 사건은 빼고 수를 적는다
        if rv:
            lv = sorted(rv[j] for j in range(s0, n - h) if rv[j] is not None)
            if len(lv) >= 100:
                edges = [lv[int(len(lv) * k / 10)] for k in range(1, 10)]
                dec = lambda j: None if rv[j] is None else bisect.bisect_right(edges, rv[j])     # noqa: E731
                bydec = {}
                for j in range(s0, n - h):
                    k = dec(j)
                    if k is not None and closes[j] and closes[j + h]:
                        bydec.setdefault(k, []).append(closes[j + h] / closes[j] - 1)
                mt = [(r["fw"][h]["ret"], bydec.get(dec(r["i"]))) for r in rr if dec(r["i"]) is not None and bydec.get(dec(r["i"]))]
                if mt:
                    em = st.fmean([x[0] for x in mt])
                    vm_base = st.fmean([st.fmean(p) for _, p in mt])
                    res["vm"] = {"n": len(mt), "ev": em, "base": vm_base, "ex": em - vm_base,
                                 "placebo": placebo(None, len(mt), em, nplacebo, seed=31 + h, pools=[p for _, p in mt])}
        # 조건이 켜져 있던 모든 날(날 가중) — 첫날에 다 사는 것 vs 공포가 이어지는 동안 아무 날.
        # 국면마다 먼저 평균하면 안 된다 — 국면이 얼마나 길지는 끝나야 알고, 짧게 끝난 국면은 대개 시장이 바로 움직여서다(미래가 섞인다)
        if cond is not None:
            vs, nr, last = [], 0, -10 ** 9
            for j in range(s0, n - h):
                jj = j + buy_lag
                if cond[j] and jj < n - h and closes[jj] and closes[jj + h]:
                    if j - last > 5:
                        nr += 1
                    vs.append(closes[jj + h] / closes[jj] - 1)
                    last = j
            if vs:
                res["during"] = {"n_runs": nr, "n_days": len(vs), "mean": st.fmean(vs)}
        # 무너짐 점검 — 가장 큰 사건 · 둘 빼기, 한 사건씩 빼기, 올해 빼기, 시대 넷
        if len(ev) >= 3:
            order = sorted(range(len(ev)), key=lambda k: -ev[k])
            ex_wo = lambda ks: st.fmean([v for k, v in enumerate(ev) if k not in ks]) - B["mean"]     # noqa: E731
            loo = [(st.fmean(ev[:k] + ev[k + 1:]) - B["mean"], rr[k]["buy"]) for k in range(len(ev))]
            res["drop"] = {"top1": ex_wo(order[:1]), "top2": ex_wo(order[:2]), "bot1": ex_wo(order[-1:]), "bot2": ex_wo(order[-2:]),
                           "top": {"buy": rr[order[0]]["buy"], "ret": ev[order[0]]}, "bot": {"buy": rr[order[-1]]["buy"], "ret": ev[order[-1]]}}
            res["loo"] = {"min": min(loo)[0], "max": max(loo)[0], "min_drop": min(loo)[1], "max_drop": max(loo)[1]}
        ev_y = [r["fw"][h]["ret"] for r in rr if r["buy"][:4] != last_year]
        pool_y = _pool(closes, s0, n, h, cond=lambda j: D[j][:4] != last_year)
        if ev_y and pool_y:
            res["ex_year"] = {"year": last_year, "n": len(ev_y), "ex": st.fmean(ev_y) - st.fmean(pool_y)}
        eras = []
        for a, b, lab in ERAS:
            e2 = [r["fw"][h]["ret"] for r in rr if a <= r["buy"] <= b]
            b2 = _pool(closes, s0, n, h, cond=lambda j: a <= D[j] <= b)
            eras.append({"era": lab, "n": len(e2), "ev": st.fmean(e2) if e2 else None, "base": st.fmean(b2) if b2 else None,
                         "ex": (st.fmean(e2) - st.fmean(b2)) if (e2 and b2) else None})
        res["eras"] = eras
        out["h"][str(h)] = res
    if light:
        return out, rows
    # 경로 다발 — k 마다 사건 중앙 · 25/75 분위 vs 평소 중앙 · 25/75(같은 통계끼리)
    cone = []
    for k in range(0, PATH_MAX + 1, 5):
        vs = [r["path"][k] for r in rows if len(r["path"]) > k]
        if not vs:
            break
        bvs = [closes[j + k] / closes[j] - 1 for j in range(s0, n - k, 3) if closes[j] and closes[j + k]] if k else [0.0]
        cone.append({"k": k, "n": len(vs), "med": _q(vs, .5), "p25": _q(vs, .25), "p75": _q(vs, .75),
                     "bmed": _q(bvs, .5), "b25": _q(bvs, .25), "b75": _q(bvs, .75)})
    out["cone"] = cone
    # 기다렸다 사면 — 신호 뒤 0 · 5 · 10 · 20 거래일에 샀을 때 60일(또는 주 기간) 평균 − 평소
    hD = 60 if 60 in horizons else horizons[len(horizons) // 2]
    pool60 = _pool(closes, s0, n, hD)
    bm = st.fmean(pool60) if pool60 else None
    delay = []
    for dly in (0, 5, 10, 20):
        vs = [closes[r["j"] + dly + hD] / closes[r["j"] + dly] - 1 for r in rows
              if r["j"] + dly + hD < n and closes[r["j"] + dly] and closes[r["j"] + dly + hD]]
        delay.append({"d": dly, "n": len(vs), "ex": (st.fmean(vs) - bm) if (vs and bm is not None) else None})
    out["delay"] = {"h": hD, "rows": delay}
    return out, rows


def episode_rows(F, rows):
    """화면 표 — 사건마다 신호일 · 산 날 · 그때 숫자 · 기간별 수익률 · 최대 추가 하락 · 바닥까지 · 되찾기까지."""
    out = []
    for r in rows:
        i = r["i"]
        out.append({"sig": r["sig"], "buy": r["buy"], "vix": _r(F["vix"][i], 1), "vix_d": F["vix_d"][i], "dd": _r(F["dd252"][i], 4),
                    "kospi": _r(F["kospi"][r["j"]], 2), "frgn20": _r(F["frgn20"][i], 0),
                    "pbr_k": _r(F["pbr_kospi"][i], 2), "pbr_q": _r(F["pbr_kosdaq"][i], 2),
                    "pbr_k_pct": _r(F["pbr_kospi_pct"][i], 0), "pbr_q_pct": _r(F["pbr_kosdaq_pct"][i], 0),
                    "fw": {str(h): {"ret": _r(x["ret"], 4), "mae": _r(x["mae"], 4), "trough": x["trough"], "rec": x["rec"]} for h, x in r["fw"].items()}})
    return out


def _r(v, d):
    return None if v is None else round(v, d)


# ---------------------------------------------------------------- 격자 — 문턱 × 기간 × 묶음
def grid(F, nboot=1000):
    """VIX 문턱 · 기간 · 묶음 길이를 바꿔도 주 지표가 남는가 — 칸마다 평균 차이 · 위기 묶음 90% 구간 · 사건 수."""
    out = {"thr": list(GRID["thr"]), "h": list(GRID["h"]), "cool": list(GRID["cool"]), "cells": {}}
    w0 = event_window(F, "vix30")
    for thr in GRID["thr"]:
        cond = _ge(F["vix"], thr)
        for cool in GRID["cool"]:
            idx = [i for i in fire(cond, cool) if i >= w0]
            s, _ = study(F, "vix30", idx, "kospi", 0, GRID["h"], nboot=nboot, w0=w0, light=True)
            for h in GRID["h"]:
                x = s["h"].get(str(h)) or {}
                out["cells"]["%s|%s|%s" % (thr, cool, h)] = {"ex": _r(x.get("ex_mean"), 4), "ci": [_r(v, 4) for v in x["ci"]] if x.get("ci") else None,
                                                              "n": (x.get("ev") or {}).get("n", 0), "n_eff": x.get("n_eff")}
    cl = [v for v in out["cells"].values() if v["ci"]]
    out["share_pos"] = (sum(1 for v in cl if v["ci"][0] > 0) / len(cl)) if cl else None
    out["share_neg"] = (sum(1 for v in cl if v["ci"][1] < 0) / len(cl)) if cl else None
    return out


# ---------------------------------------------------------------- 지금
INDICATORS = [
    # key, 이름, 쉬운 말, 공포 쪽(+1 = 클수록 무섭다), 단위, 출처 키
    ("vix", "VIX", "미국 주식이 앞으로 한 달 얼마나 출렁일 거라고 옵션 값에 매겨졌나", 1, "pt", "vix"),
    ("vix_ratio", "VIX ÷ VIX3M", "1 을 넘으면 '당장'이 '석 달 뒤'보다 무섭다(기간구조 역전) — 공황 때 흔하지만 VIX 20 밑에서도 가끔 나온다", 1, "배", "vix3m"),
    ("vkospi", "VKOSPI", "한국 공포지수 — 코스피200 이 앞으로 한 달 얼마나 출렁일지 옵션 값에 매겨진 숫자(2020~ 자료라 자리는 그 기간 안에서)", 1, "pt", "vkospi"),
    ("rv20", "KOSPI 20일 변동성", "지난 20 거래일 KOSPI 가 실제로 얼마나 출렁였나(연율) — VKOSPI 가 없을 때 대신, 실제 출렁임이라 한발 늦다", 1, "%", "kospi"),
    ("dd252", "KOSPI 고점 대비", "지난 1년 최고 종가에서 얼마나 내려와 있나(가격지수 · 원화)", -1, "%", "kospi"),
    ("above200", "200일선 위 종목", "가격 캐시 종목 가운데 200일 이동평균 위에 있는 비율 — 낮을수록 시장 전체가 무너졌다(지금 살아 있는 종목만)", -1, "%", "breadth"),
    ("frgn20_cap", "외국인 20일 순매수", "유가증권 외국인이 지난 20 거래일 사고판 합 ÷ 시가총액 — 시장이 커진 만큼 금액도 커지니 비율로 잰다", -1, "%", "frgn"),
    ("spread_aa", "회사채 스프레드", "회사채 3년 AA- − 국고채 3년(bp) — 벌어지면 돈 빌리기가 무서워졌다", 1, "bp", "aa3"),
    ("fx20", "원/달러 20일 변화", "원/달러가 20 거래일 동안 얼마나 올랐나(+ = 원화 약세) — 외국인 이탈 압력", 1, "%", "usdkrw"),
]
KR_KEYS = ("vkospi", "rv20", "dd252", "above200", "frgn20_cap", "spread_aa", "fx20")


def last_valid(xs, i):
    while i >= 0 and xs[i] is None:
        i -= 1
    return i


def us_latest(data):
    """미국 숫자의 가장 새 값 — 한국 판(F)은 마지막 한국 거래일까지만이라 그 뒤에 나온 VIX 종가를 못 담는다(오늘 아침의 금요일 종가 같은).
    {vix: (날짜, 값, 미국 10년 백분위), vix_ratio: (...), vix_chg1: 전 미국 거래일 대비}."""
    U = us_frame(data)
    out = {}
    if U["d"]:
        out["vix"] = (U["d"][-1], U["vix"][-1], U["vix_pct"][-1])
        out["vix_chg1"] = (U["vix"][-1] / U["vix"][-2] - 1) if len(U["vix"]) > 1 and U["vix"][-2] else None
    if U["rd"]:
        out["vix_ratio"] = (U["rd"][-1], U["ratio"][-1], U["ratio_pct"][-1])
    return out


def now_state(F, meta, breadth_asof=None, us=None):
    """오늘 판 — 지표마다 값 · 10년 백분위 · 극단 여부 · 1년 스파크라인(5일 간격) · 기준일.
    us(us_latest) 가 한국 판보다 새 미국 종가를 가지면 VIX · 비율 칸은 그 값."""
    n = len(F["d"])
    last = n - 1
    us = us or {}
    out = []
    for key, name, plain, sign, unit, src in INDICATORS:
        i = last_valid(F[key], last)
        if i < 0:
            out.append({"key": key, "name": name, "plain": plain, "sign": sign, "value": None})
            continue
        v = F[key][i]
        p = F.get(key + "_pct", [None] * n)[i]
        us_d = None
        if key in us and us[key][0] and us[key][0] > ((F["vix_d"] if key == "vix" else F["vix3m_d"])[i] or ""):
            us_d, v, p = us[key]
        fear_pct = None if p is None else (p if sign > 0 else 100 - p)
        if key in ("vix", "vix_ratio"):
            asof_d = us_d or (F["vix_d"][i] if key == "vix" else F["vix3m_d"][i])
        elif key == "above200":
            asof_d = breadth_asof or F["d"][i]
        elif key == "spread_aa":
            asof_d = F["aa3_d"][i]
        elif key == "fx20":
            asof_d = F["usdkrw_d"][i]
        elif key == "vkospi":
            asof_d = F["vkospi_d"][i]                                            # 자료 날짜(하루 늦게 붙어 한국 판 마지막 날보다 앞설 수 있다)
        else:
            asof_d = F["d"][i]
        spark = [_r(F[key][k], 4) for k in range(max(0, i - 250), i + 1, 5)]
        x = {"key": key, "name": name, "plain": plain, "sign": sign, "unit": unit, "value": _r(v, 4), "pct": _r(p, 1),
             "fear_pct": _r(fear_pct, 1), "extreme": (fear_pct is not None and fear_pct >= 90), "asof": asof_d,
             "stale_days": _days(asof_d, F["d"][last]) if asof_d else None, "spark": spark, "src": (meta.get(src) or {}).get("src")}
        if key == "frgn20_cap":
            x["raw"] = _r(F["frgn20"][i], 0)
        if key == "above200":
            x["n"] = F["breadth_n"][i]
        if key == "vkospi":
            x["win_n"] = F["vkospi_n"][i]
        out.append(x)
    # 한국 변동성은 한 줄만 — VKOSPI 가 있으면 그 줄에 실현변동성을 작은 글로 붙이고 실현변동성 줄은 뺀다(같은 것을 두 번 세지 않게)
    vk = next((x for x in out if x["key"] == "vkospi"), None)
    rv = next((x for x in out if x["key"] == "rv20"), None)
    if vk and vk.get("value") is not None and (vk.get("stale_days") or 0) <= 7:
        if rv:
            vk["sub"] = {"name": "실제 출렁임(20일)", "value": rv.get("value"), "fear_pct": rv.get("fear_pct")}
            out.remove(rv)
    elif vk:
        out.remove(vk)
    vi = last_valid(F["vix"], last)
    vix = F["vix"][vi] if vi >= 0 else None
    vix_d = F["vix_d"][vi] if vi >= 0 else None
    vchg = None
    if us.get("vix") and us["vix"][0]:
        vix_d, vix, vchg = us["vix"][0], us["vix"][1], us.get("vix_chg1")
    di = last_valid(F["dd252"], last)
    dd = F["dd252"][di] if di >= 0 else None
    kr = [x for x in out if x["key"] in KR_KEYS and x.get("value") is not None]
    vk = next((x for x in out if x["key"] == "vkospi"), None)
    return {"asof": F["d"][last], "vix": vix, "vix_d": vix_d, "vix_zone": zone(vix, VIX_ZONES), "vix_chg1": _r(vchg, 4),
            "vkospi": vk["value"] if vk else None, "vkospi_d": vk["asof"] if vk else None, "vkospi_zone": zone(vk["value"], VIX_ZONES) if vk else None,
            "vkospi_pct": vk["pct"] if vk else None, "vkospi_win": vk.get("win_n") if vk else None,
            "dd": _r(dd, 4), "map_vix": zone(vix, MAP_VIX), "map_dd": zone(dd, MAP_DD),
            "ind": out, "n_extreme": sum(1 for x in out if x.get("extreme")), "n_ind": sum(1 for x in out if x.get("value") is not None),
            "kr_extreme": sum(1 for x in kr if x.get("extreme")), "kr_n": len(kr)}


def boot_groups(groups, nboot=2000, seed=5, lo=CI_LEVEL[0], hi=CI_LEVEL[1], shift=0.0):
    """묶음(값 목록들)을 통째로 다시 뽑아 '모든 값의 평균 − shift' 의 lo · hi 분위. 묶음이 2개 미만이면 None."""
    groups = [g for g in groups if g]
    if len(groups) < 2:
        return None
    rng = random.Random(seed)
    G = len(groups)
    ms = []
    for _ in range(nboot):
        s = c = 0
        for _ in range(G):
            g = groups[rng.randrange(G)]
            s += sum(g)
            c += len(g)
        ms.append(s / c - shift)
    ms.sort()
    return [ms[int(lo * (nboot - 1))], ms[int(hi * (nboot - 1))]]


def fear_map(F, us=None, h=MAP_H, gap=MAP_GAP):
    """미국 공포(VIX 세 칸) × 한국 손상(KOSPI 낙폭 네 칸) 지도 — 칸마다 그 자리에 있던 날마다 다음 날 종가에 샀을 때 h 일 수익의 평균(날 가중) − 평소.
    날 가중인 까닭: 국면(20 거래일 넘게 끊기면 새 국면)마다 먼저 평균하면, 국면이 얼마나 길지는 끝나야 알고 짧게 끝난 국면은 대개 시장이 바로 움직여서라
    미래가 섞인다. 대신 구간은 같은 위기(앞 국면 끝에서 CLUSTER 거래일 안에 시작한 국면)를 통째로 다시 뽑아 겹친 날을 한 덩어리로 다룬다.
    지금 칸은 오늘이 든 국면을 뺀다(자기 자신을 과거로 세지 않게). 예측이 아니라 비슷했던 때의 기록이다."""
    D, C = F["d"], F["kospi"]
    n = len(D)
    last = n - 1
    s0 = event_window(F, "fear_dd") or 0
    base = _pool(C, s0, n, h)
    bm = st.fmean(base) if base else None
    vi, di = last_valid(F["vix"], last), last_valid(F["dd252"], last)
    vnow = (us or {}).get("vix", (None, F["vix"][vi] if vi >= 0 else None))[1]
    zv_now, zd_now = zone(vnow, MAP_VIX), zone(F["dd252"][di] if di >= 0 else None, MAP_DD)
    fwd = lambda j: (C[j + 1 + h] / C[j + 1] - 1) if (j + 1 + h <= last and C[j + 1] and C[j + 1 + h]) else None     # noqa: E731
    cells = []
    for _, _, zv in MAP_VIX:
        for _, _, zd in MAP_DD:
            days = [j for j in range(s0, n) if zone(F["vix"][j], MAP_VIX) == zv and zone(F["dd252"][j], MAP_DD) == zd]
            runs, cur, prev = [], [], -10 ** 9
            for j in days:
                if j - prev > gap and cur:
                    runs.append(cur)
                    cur = []
                cur.append(j)
                prev = j
            if cur:
                runs.append(cur)
            here = zv == zv_now and zd == zd_now
            cur_run = runs.pop() if (here and runs and last - runs[-1][-1] <= gap) else None
            if cur_run:                                                            # 이번 위기(지금 국면 앞 CLUSTER 안에 끝난 국면)도 과거로 세지 않는다
                while runs and cur_run[0] - runs[-1][-1] < CLUSTER:
                    runs.pop()
            crises, cr = [], []                                                    # 위기 묶음 — 앞 국면 끝에서 CLUSTER 안에 시작하면 같은 위기
            for rr in runs:
                if cr and rr[0] - cr[-1][-1] >= CLUSTER:
                    crises.append(cr)
                    cr = []
                cr.append(rr)
            if cr:
                crises.append(cr)
            groups = [[v for rr in c for j in rr for v in [fwd(j)] if v is not None] for c in crises]
            vals = [v for g in groups for v in g]
            cell = {"vix": zv, "dd": zd, "n_runs": len(runs), "n_crises": sum(1 for g in groups if g), "n_days": len(vals), "here": here}
            if vals:
                cell["mean"] = st.fmean(vals)
                cell["ex"] = cell["mean"] - bm if bm is not None else None
                cell["hit"] = sum(1 for v in vals if v > 0) / len(vals)
                gm = [st.fmean(g) for g in groups if g]
                cell["worst"] = min(gm) if gm else None
                if cell["n_crises"] >= 3 and bm is not None:
                    cell["ci"] = boot_groups(groups, 2000, seed=5, shift=bm)
                if here:
                    cell["runs"] = [{"start": D[rr[0]], "end": D[rr[-1]], "len": len(rr), "ret": _r(st.fmean(xs), 4) if xs else None}   # end = 그 칸에 있던 마지막 날(화면 ① 차트의 청록 띠 끝)
                                    for rr in runs for xs in [[v for j in rr for v in [fwd(j)] if v is not None]]]
            if cur_run:
                cell["cur_start"] = D[cur_run[0]]
                cell["cur_days"] = len(cur_run)
            cells.append(cell)
    return {"h": h, "base": bm, "vix_now": vnow, "zv": zv_now, "zd": zd_now, "cells": cells,
            "vix_zones": [z[2] for z in MAP_VIX], "dd_zones": [z[2] for z in MAP_DD], "from": D[s0] if D else None}


FEAR_GAP = 20                  # 화면 '공포 국면 30년' — VIX 30 이상인 날이 이 거래일 안에 다시 오면 한 기간(화면 묶음일 뿐 · 사건 · 판정과 무관)


def fear_hist(F, gap=FEAR_GAP, us=None):
    """화면 '공포 국면 30년'(2026-10-30 사용자 "VIX 가 공포 국면일 때를 KOSPI 차트에 겹쳐") — 매일 KOSPI · VIX(그날 아침 아는 뉴욕 종가),
    공포 띠 [시작, 끝, 1 = VIX 30~40 공포 · 2 = 40 이상 극단 공포](같은 단계가 이어진 날들) · 공포 기간 표.
    기간 = VIX 30 이상인 날을 gap 거래일 안이면 하나로 묶은 것. KOSPI 는 기간 첫날의 전 거래일 종가(공포가 들기 전)부터 잰다 —
    그 전날 이미 빠진 몫은 '시작 때 1년 고점 대비'(dd0)로 따로 적는다. 지난 일을 적을 뿐 사건 연구 · 판정과 섞지 않는다.
    us = 미국 VIX 날짜순 (날짜들, 값들) — 기간의 'VIX 최고'는 그 기간의 뉴욕 종가 전부에서(한국 휴일 전날 종가는 한국 날에 안 붙어 빠지던 것 —
    2010-05-20 45.79, 검토), 날짜도 뉴욕 날. 마지막 공포 날 뒤 gap 거래일이 아직 안 지났으면 open — 기간이 더 이어질 수 있어 '진행 중',
    KOSPI 는 마지막 날까지(now)."""
    D, K, V = F["d"], F["kospi"], F["vix"]
    VD = F.get("vix_d") or [None] * len(D)
    lvl = [0 if v is None else 2 if v >= 40 else 1 if v >= 30 else 0 for v in V]
    bands, i = [], 0
    while i < len(D):
        if lvl[i]:
            j = i
            while j + 1 < len(D) and lvl[j + 1] == lvl[i]:
                j += 1
            bands.append([D[i], D[j], lvl[i]])
            i = j + 1
        else:
            i += 1
    spans = []
    for i, l in enumerate(lvl):
        if l and spans and i - spans[-1][1] - 1 <= gap:
            spans[-1][1] = i
        elif l:
            spans.append([i, i])
    ud, uv = us if us else ([], [])
    last = len(D) - 1
    rows = []
    for a, b in spans:
        p = a - 1 if a > 0 else a                                        # 공포가 들기 전 날
        op = last - b <= gap                                             # 다음 공포 날이 오면 이 기간에 붙는다 — 아직 끝났다고 못 한다
        z = last if op else b                                            # 최저 · 등락은 진행 중이면 오늘까지
        pk = max(range(a, b + 1), key=lambda k: V[k] if V[k] is not None else -1)
        peak, peak_d = V[pk], VD[pk] or D[pk]
        if ud and VD[a]:                                                 # 뉴욕 종가 전부 — 첫 공포 종가부터 기간 다음 한국 날에 붙은 종가 앞까지
            hi_d = VD[b + 1] if (b + 1 < len(D) and VD[b + 1]) else "99999999"
            js = [j for j in range(bisect.bisect_left(ud, VD[a]), len(ud)) if ud[j] < hi_d and uv[j] is not None]
            if js:
                jm = max(js, key=lambda j: uv[j])
                if uv[jm] > (peak or -1):
                    peak, peak_d = uv[jm], ud[jm]
        ks = [k for k in range(a, z + 1) if K[k] is not None]
        lo = min(ks, key=lambda k: K[k]) if ks else None
        k0 = K[p]
        rows.append({"s": D[a], "e": D[b], "n": b - a + 1, "days": sum(1 for k in range(a, b + 1) if lvl[k]),
                     "ext": sum(1 for k in range(a, b + 1) if lvl[k] == 2), "peak": _r(peak, 2), "peak_d": peak_d,
                     "k0": _r(k0, 2), "k0_d": D[p], "k1": _r(K[z], 2), "k1_d": D[z],
                     "ret": _r(K[z] / k0 - 1, 4) if (k0 and K[z]) else None,
                     "lo": _r(K[lo], 2) if lo is not None else None, "lo_d": D[lo] if lo is not None else None,
                     "lo_ret": _r(K[lo] / k0 - 1, 4) if (k0 and lo is not None) else None,
                     "dd0": _r((F.get("dd252") or [None] * len(D))[p], 4), "open": op})
        for key, col in (("pk", "pbr_kospi"), ("pq", "pbr_kosdaq")):           # PBR — 공포 전 날 · 그 사이 가장 낮았던 값
            P_ = F.get(col) or [None] * len(D)
            ps = [k for k in range(a, z + 1) if P_[k] is not None]
            rows[-1][key + "0"] = _r(P_[p], 2)
            rows[-1][key + "_lo"] = _r(min(P_[k] for k in ps), 2) if ps else None
    return {"d": D, "k": [_r(x, 2) for x in K], "v": [_r(x, 2) for x in V], "lvl": lvl, "bands": bands, "episodes": rows, "gap": gap,
            "pk": [_r(x, 2) for x in (F.get("pbr_kospi") or [None] * len(D))], "pq": [_r(x, 2) for x in (F.get("pbr_kosdaq") or [None] * len(D))]}


def chart_series(F, step=5):
    """화면 '① 1995 년부터' 차트 — VIX · KOSPI · VKOSPI(5 거래일 간격 + 마지막 날). VKOSPI 는 2020~ 뿐(앞은 None),
    값은 F['vkospi'](일주일 안의 마지막 값 — 하루 늦게 붙어 마지막 한국 날엔 전날 값) · 그 자료 날짜 vkospi_d.
    2026-11-11 사용자 "VKOSPI 가 63.93 인데 그래프에 반영이 안 돼" — 처음 판은 VIX · KOSPI 만 그렸다."""
    D = F["d"]
    VK, VKD = F.get("vkospi") or [None] * len(D), F.get("vkospi_d") or [None] * len(D)
    chart = {"d": [], "vix": [], "kospi": [], "dd": [], "vkospi": [], "vkospi_d": [], "pbr_k": [], "pbr_q": [], "pbr_k_pct": [], "pbr_q_pct": []}
    idxs = list(range(0, len(D), step))
    if D and idxs[-1] != len(D) - 1:
        idxs.append(len(D) - 1)
    for i in idxs:
        chart["d"].append(D[i])
        chart["vix"].append(_r(F["vix"][i], 2))
        chart["kospi"].append(_r(F["kospi"][i], 2))
        chart["dd"].append(_r(F["dd252"][i], 4))
        chart["vkospi"].append(_r(VK[i], 2))
        chart["vkospi_d"].append(VKD[i] if VK[i] is not None else None)
        for k, col in (("pbr_k", "pbr_kospi"), ("pbr_q", "pbr_kosdaq")):        # PBR(2002 · 2005~) · 지난 10년 가운데 자리
            chart[k].append(_r((F.get(col) or [None] * len(D))[i], 2))
            chart[k + "_pct"].append(_r((F.get(col + "_pct") or [None] * len(D))[i], 0))
    return chart


def live_signals(F, ev_dates, lag_of, within=260):
    """이번 국면 성적표 — 지난 within 거래일 안에 켜진 사건마다 산 날부터 오늘까지 수익 · 그동안 가장 깊었던 하락(KOSPI)."""
    D, C = F["d"], F["kospi"]
    pos = {d: i for i, d in enumerate(D)}
    last = len(D) - 1
    out = []
    for key, evs in ev_dates.items():
        for e in evs:
            j = pos.get(e["buy"])
            if j is None or last - j > within or not C[j]:
                continue
            seg = [c for c in C[j:last + 1] if c]
            out.append({"key": key, "sig": e["sig"], "buy": e["buy"], "days": last - j, "ret": _r(C[last] / C[j] - 1, 4),
                        "mae": _r(min(seg) / C[j] - 1, 4), "oos": e["sig"] > FROZEN})
    out.sort(key=lambda x: x["buy"], reverse=True)
    return out


# ---------------------------------------------------------------- 전체 — 지수 단계
def run_index(data, meta, kospi_extra=None, kosdaq_extra=None, breadth=None, nboot=NBOOT, nplacebo=NPLACEBO, with_grid=True):
    """지수 단계 결과 한 덩이(JSON 으로 저장할 모양) — 지금 · 지도 · 사건 연구 13 × 세 지수 · 보정 · 격자 · 성적표."""
    data, cleaned = clean(data)
    F = build_frame(data, kospi_extra, kosdaq_extra, breadth)
    conds = event_conditions(F)
    studies, episodes, ev_dates = {}, {}, {}
    lag = {e[0]: e[4] for e in EVENTS}
    for key in EVENT_KEYS:
        w0 = event_window(F, key)
        if w0 is None:
            continue
        idx = [i for i in fire(conds[key]) if i >= w0]
        res = {}
        for series in ("kospi", "kospi_usd", "kosdaq"):
            s, rows = study(F, key, idx, series=series, buy_lag=lag[key], nboot=nboot, nplacebo=nplacebo, w0=w0, cond=conds[key])
            res[series] = s
            if series == "kospi":
                episodes[key] = episode_rows(F, rows)
                ev_dates[key] = [{"sig": r["sig"], "buy": r["buy"]} for r in rows]
        studies[key] = res
    # 거짓 발견 보정 — 주 지표를 뺀 모든 칸(사건 × 기간 × 세 지수) 가운데 독립 묶음이 MIN_NEFF 이상인 칸을 한 무리로, 양쪽 위약 p
    fam = []
    for k, res in studies.items():
        for ser, s in res.items():
            for h, x in s["h"].items():
                if not x.get("placebo"):
                    continue
                if k == PRIMARY["event"] and ser == PRIMARY["series"] and h == str(PRIMARY["h"]):
                    continue
                if (x.get("n_eff") or 0) < MIN_NEFF:
                    continue
                fam.append((k, ser, h))
    qs = bh([studies[k][ser]["h"][h]["placebo"]["p2"] for k, ser, h in fam])
    for (k, ser, h), q in zip(fam, qs):
        studies[k][ser]["h"][h]["q"] = q
    P = studies.get(PRIMARY["event"], {}).get(PRIMARY["series"], {}).get("h", {}).get(str(PRIMARY["h"]))
    if P:
        P["verdict"] = verdict(P.get("ci"), P.get("ci_med"), P.get("n_eff"))
    chart = chart_series(F)
    us = us_latest(data)
    oos = sum(1 for e in ev_dates.get(PRIMARY["event"], []) if e["sig"] > FROZEN)
    return {"v": VERSION, "now": now_state(F, meta, (breadth or {}).get("asof"), us), "map": fear_map(F, us=us),
            "live": live_signals(F, ev_dates, lag),
            "events": [{"key": e[0], "name": e[1], "family": e[2], "rule": e[3], "buy_lag": e[4]} for e in EVENTS],
            "studies": studies, "episodes": episodes, "ev_dates": ev_dates, "primary": PRIMARY,
            "rules": {"hash": rules_hash(), "frozen": FROZEN, "oos_primary": oos, "family": len(fam), "min_neff": MIN_NEFF, "log": RULES_LOG},
            "grid": grid(F) if with_grid else None,
            "params": {"win": WIN, "min_n": MIN_N, "cool": COOL, "cluster": CLUSTER, "horizons": list(HORIZONS), "nboot": nboot, "nplacebo": nplacebo},
            "chart": chart, "fear_hist": fear_hist(F, us=sorted_series(data.get("vix") or {})), "meta": meta, "cleaned": {"vix_holiday": cleaned.get("vix_holiday", []), "saturday": cleaned.get("saturday", 0)},
            "spliced": F.get("spliced") or {}, "kr_last": F["d"][-1] if F["d"] else None}, F
