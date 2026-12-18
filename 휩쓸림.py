# -*- coding: utf-8 -*-
"""덩달아 하락(파일 이름 휩쓸림 — 2026-10-28 화면 이름을 바꿈) — 낙폭을 시장 몫 · 업종 몫 · 회사 몫으로 쪼갠다 (2026-10-27, EXHIBIT 11, docs/superpowers/specs/2026-10-27-swept-design.md).

순수 모듈: 백테스트 도구(도구/휩쓸림_백테스트.py) · 시험(tests/test_휩쓸림.py)이 **같은 함수**를 부른다. 서버는 파일을 읽어 주기만 한다.
새 점수 없음 — 셋으로 쪼갠 낙폭(합 = 낙폭)과, 다른 탭의 문턱 그대로 쓴 사업 방향 · 값 자리를 나란히 놓고, 판정은 과거 패널(주 지표 한 칸)이 한다.

원칙
  1. 그날 알 수 있던 숫자만 — 베타는 낙폭 창이 시작하기 전 250 거래일, 분기 값은 기준일(정정 포함) ≤ 그날.
  2. 분해는 항등식 — 시장 몫 + 업종 몫 + 회사 몫 = 회사 수익률. 어디에도 상수를 끼워 맞추지 않는다.
  3. 문턱은 그 탭 것 그대로(가속도 ±0.5%p · 탑픽 +20 · +5 · 1% · 궤도 v2 30 · 75) — 여기서 새로 맞추지 않는다.
  4. 주 지표 · 창 · 갈래 경계는 설계 때 고정 — 규칙 지문(sha256 앞 12자리) · 고정일을 결과에 적는다. 결과를 보고 바꾸지 않는다.
  5. '덩달아 하락'(swept)은 '시장 · 업종 탓'이라는 뜻이지 오른다는 뜻이 아니다 — 화면 문구도 그렇게만.
"""
import re, math, json, bisect, hashlib, datetime as dt

VERSION = 1

# ---------------------------------------------------------------- 창 · 베타 · 갈래(2026-10-27 설계 때 정함 — 결과를 보고 바꾸지 않는다)
W = 120                          # 낙폭 창(거래일) — 약 6개월
W_SENS = (60, 250)               # 민감도 창
BETA_WIN = 250                   # 베타 추정 — 낙폭 창이 시작하기 전 이만큼의 거래일
BETA_MIN_N = 150                 # 바가 이보다 적으면 베타 없음(행 없음)
SHRINK = 0.5                     # 베타를 1 쪽으로 반 당긴다(작은 종목 베타의 소음)
BETA_CLIP = (0.25, 2.5)
DROP = -20.0                     # 이보다 더 빠진 회사만 갈래를 매긴다(%)
SHARE = (0.25, 0.75)             # 회사 몫 비중 — 이하 덩달아 하락 · 이상 회사 탓 · 사이 반반
SHARE_SENS = (1 / 3, 2 / 3)
PEERS_MIN = 5                    # 업종(KSIC 2자리) 동료가 이보다 적으면 업종 몫 0
LIVE_BARS = 150                  # 지난 252 거래일 안 바 수 — 이보다 적으면 시세 없는 것으로
STALE = 10                       # 일 — 마지막 바가 이보다 오래됐으면 그날 시세 없음

# 사업(문턱은 그 탭 것 그대로) · 값 자리(궤도 v2)
TH = {"gap_m": 0.5,              # 가속도 엇갈림 — TTM 영업이익률 1년 변화 %p
      "op_g": 20.0,              # 탑픽 A — 영업이익 +20%
      "rev_g": 5.0,              # 탑픽 A — 매출 +5%
      "tiny": 0.01}              # 탑픽 — 기저 영업이익이 매출의 1% 미만이면 증가율 무의미
LAG_MAX = 120                    # 일 — 기준일이 분기 말 + 이보다 늦으면(늦은 정정) 그 분기는 쓰지 않는다(엇갈림 백테스트)
FIN_STALE = 200                  # 일 — 마지막 분기 말이 그날보다 이보다 앞서면 '사업 모름'
VAL_CHEAP, VAL_RICH, PER_MIN_N = 30.0, 75.0, 8
PER_RANGE = (0.0, 300.0)
PBR_RANGE = (0.0, 50.0)          # PBR 자리(2026-12-16 보조) — 값 자리와 같은 문턱(30 · 75 · 8개)을 쓴다. 후보 정의에는 안 쓴다

# 보통 종목 잣대(2026-12-16 보조) — 같은 무게 지수: 그날 바가 이어진 생존 종목의 일간 단순 수익률 평균을 날마다 잇는다.
# KOSPI 는 시가총액 무게라 대형주 몇이 끌면 '시장 몫'(베타 × KOSPI)이 보통 종목이 겪은 것보다 크게 잡힌다 — 이 잣대로도 쪼개 나란히 보인다.
# 갈래 · 후보 · 주 지표는 KOSPI 잣대 그대로(규칙 고정). 이 잣대의 갈래는 표시와 민감도 한 칸에만.
EW_CLIP = 0.35                   # 하루 ±35% 밖은 자료 오류로 보고 자른다(가격제한폭 ±30%)
EW_MIN_N = 30                    # 그날 바가 이어진 종목이 이보다 적으면 그날 지수는 움직이지 않은 것으로

# 떨어진 모양(2026-12-16 보조 — 문턱은 패널 결과를 보기 전에 정함) — 낙폭 창 120 거래일을 날마다 본다.
#   혼자 급락한 날 = 그날 종목 수익률이 같은 KSIC 2자리 동료(자기 제외 PEERS_MIN↑) 평균보다 JUMP %p 넘게 낮은 날(동료가 모자라면 같은 무게 지수 대비).
#   동료 대비 누적 = 날마다 (종목 로그 수익률 − 동료 평균 로그 수익률)의 합, 그 가운데 혼자 급락한 날들의 몫.
#   (처음엔 '시장 급락일 · 나머지 날'로 창 수익률을 나누려 했으나 이번 창은 KOSPI −2% 넘는 날이 120일 중 41일이라 변동성만 보여 줘 뺐다 — 2026-12-16, 패널 결과 보기 전)
# 갈래 · 후보 · 주 지표에는 안 쓴다. 과거 패널에서 '혼자 급락한 날 없음' 대 '있음'을 참고 칸으로만 잰다(판정 문장 없음).
JUMP = -7.0

FIN_KSIC = ("64", "65", "66")
HOLD_KSIC = ("649", "715")
HOLD_NAME = re.compile(r"홀딩스|지주")
HORIZONS = {"6m": 126, "12m": 252}
MIN_NEFF = 10                    # 해(年) 덩어리가 이보다 적으면 판정하지 않음(공포와 같다)
CI_LEVEL = (0.05, 0.95)
NSEED = 5                        # 판정 구간은 씨앗 5개 · 해 · 회사 부트스트랩의 바깥 구간 — 구간 끝이 0 에 걸치면 씨앗에 따라 판정이 갈리는 것을 막는다
START = "20130131"               # 패널 첫 달말(분기 4개 전 TTM 이 있기 시작하는 때)

FROZEN = "20261027"
RULES_LOG = [("20261027", "주 지표 · 창 120 · 갈래 ¼ · ¾ · 사업 · 값 문턱을 정함(자료를 받은 날 · 외부 검증 없음)"),
             ("20261027", "검토(찾기 · 반박 18건) 뒤 같은 날: 판정 구간을 씨앗 5개 바깥 구간으로(구간 끝이 0 에 걸쳐 씨앗에 따라 판정이 갈렸다) · "
                          "적자가 깊어진 회사를 사업↓로 · 4분기 전 값도 기준일 ≤ 그날인 것만 · 산다 = 다음 거래일(달력 자리로) — 주 지표 · 창 · 갈래 경계는 그대로"),
             ("20261028", "화면 말만 바꿈 — '휩쓸림' → '덩달아 하락'(사용자: 와닿지 않는다). 주 지표 글의 낱말이 바뀌어 지문이 바뀌었을 뿐 "
                          "창 · 갈래 경계 · 문턱 · 숫자는 그대로"),
             ("20261216", "보조만 더함 — 보통 종목(같은 무게 지수) 잣대로도 쪼갠 값 · 그 잣대 갈래로 잰 민감도 한 칸 · PBR 자리 · 1년 수익률 · 1년 고점 대비 · "
                          "창 저점 뒤 반등 · 후보를 값 자리(싸다 · 보통 · 모름)로 가른 수. 주 지표 · 창 · 갈래 경계 · 문턱 · 후보 정의는 그대로(지문 그대로)"),
             ("20261216", "보조만 더함 — 떨어진 모양: 혼자 급락한 날(그날 동료 평균보다 7%p 넘게 더 빠진 날) 수 · 동료 대비 누적과 그 가운데 혼자 급락한 날들의 몫. "
                          "문턱 −7%p 는 패널 결과를 보기 전에 정함. 과거 패널 비교는 참고 칸만(판정 문장 없음)")]
PRIMARY = {"text": "달말 패널(2013-01~)에서 120 거래일 수익률 −20% 이하 · 사업↑ 인 행만 놓고, 덩달아 하락 평균 12개월 초과수익 − 회사 탓 평균 12개월 초과수익 "
                   "(초과 = 종목 − 같은 날 전 종목 평균). 구간은 해 덩어리 · 회사 단위 부트스트랩 90% 가운데 넓은 쪽, 중앙값도 같은 식. "
                   "2026-10-27 설계 때 정함(자료를 받은 날 · 외부 검증 없음)",
           "a": "swept", "b": "own", "biz": "up", "h": "12m"}
VERDICT_V = "평균 · 중앙 구간(해 · 회사 · 씨앗 NSEED 개의 바깥 구간) 둘 다 같은 쪽으로 0 비킴 · 해 덩어리 ≥ MIN_NEFF (2)"

CLS = (("swept", "덩달아 하락"), ("mixed", "반반"), ("own", "회사 탓"))
BIZ = (("up", "사업↑"), ("flat", "사업 보통"), ("down", "사업↓"))
VAL = (("cheap", "싸다"), ("mid", "보통"), ("rich", "비싸다"))
CLS_NAME, BIZ_NAME, VAL_NAME = dict(CLS), dict(BIZ), dict(VAL)
CLS_PLAIN = {"swept": "낙폭의 4분의 3 넘게가 시장 · 업종 몫 — 이 회사만의 몫은 4분의 1 이하",
             "mixed": "시장 · 업종 몫과 회사 몫이 섞였다",
             "own": "낙폭의 4분의 3 넘게가 이 회사만의 몫"}

# KSIC 2자리 이름(통계청 표준산업분류 10차 — 공개 표) — 화면 표시용. 모르는 코드는 숫자 그대로.
KSIC2 = {"10": "식료품", "11": "음료", "13": "섬유", "14": "의복", "15": "가죽·신발", "16": "목재", "17": "펄프·종이", "18": "인쇄", "19": "석유정제",
         "20": "화학", "21": "의약품", "22": "고무·플라스틱", "23": "비금속광물", "24": "1차금속", "25": "금속가공", "26": "전자부품·컴퓨터·통신",
         "27": "의료·정밀·광학", "28": "전기장비", "29": "기계", "30": "자동차", "31": "기타운송장비", "32": "가구", "33": "기타제조", "35": "전기·가스",
         "38": "폐기물·자원", "41": "종합건설", "42": "전문건설", "45": "자동차판매", "46": "도매", "47": "소매", "49": "육상운송", "50": "수상운송",
         "51": "항공운송", "52": "창고·운송서비스", "55": "숙박", "56": "음식점", "58": "출판·소프트웨어", "59": "영상·음반", "60": "방송", "61": "통신",
         "62": "컴퓨터프로그래밍", "63": "정보서비스", "64": "금융", "65": "보험", "66": "금융·보험 서비스", "68": "부동산", "70": "연구개발", "71": "전문서비스",
         "72": "건축기술·엔지니어링", "73": "기타 전문·과학", "74": "사업시설관리", "75": "사업지원", "85": "교육", "86": "보건", "90": "창작·예술",
         "91": "스포츠·오락"}


# ---------------------------------------------------------------- 날짜
def shift(d, days):
    return (dt.datetime.strptime(str(d)[:8], "%Y%m%d") + dt.timedelta(days=days)).strftime("%Y%m%d")


def days_between(a, b):
    try:
        return (dt.datetime.strptime(str(b)[:8], "%Y%m%d") - dt.datetime.strptime(str(a)[:8], "%Y%m%d")).days
    except Exception:
        return None


def qend(n):
    """분기 번호 n(= 연도 × 4 + 분기 − 1, 가속도 캐시) → 분기 말 YYYYMMDD."""
    y, q = n // 4, n % 4 + 1
    return "%04d%02d%02d" % (y, 3 * q, (31, 30, 30, 31)[q - 1])


# ---------------------------------------------------------------- 베타 · 분해 · 갈래
def beta(xs, ys):
    """OLS 기울기 — ys(종목 일간 수익률)를 xs(KOSPI 일간 수익률)에 회귀. 점이 2 미만이거나 xs 가 안 움직였으면 None."""
    n = len(xs)
    if n < 2 or n != len(ys):
        return None
    mx = sum(xs) / n
    my = sum(ys) / n
    sxx = sum((x - mx) * (x - mx) for x in xs)
    if sxx <= 0:
        return None
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    return sxy / sxx


def shrink(b, w=SHRINK, clip=BETA_CLIP):
    """베타를 1 쪽으로 w 만큼 당기고 clip 안으로 자른다. None 은 None."""
    if b is None or not math.isfinite(b):
        return None
    v = (1 - w) * b + w * 1.0
    return max(clip[0], min(clip[1], v))


def decompose(r, m, b, r_s=None, b_s=None):
    """회사 수익률 r 을 셋으로 — 시장 몫 β·m · 업종 몫 (r_S − β̄_S·m) · 회사 몫(나머지). 셋의 합은 r. 업종이 없으면 업종 몫 0.
    모두 비율(0.2 = 20%). r · m · b 가 없으면 None."""
    if r is None or m is None or b is None:
        return None
    mkt = b * m
    sec = (r_s - b_s * m) if (r_s is not None and b_s is not None) else 0.0
    own = r - mkt - sec
    return {"mkt": mkt, "sec": sec, "own": own, "has_sec": r_s is not None and b_s is not None}


def own_share(r, own):
    """회사 몫 비중 = 회사 몫 ÷ 수익률 — 수익률이 0 이상이면 None(갈래를 매기지 않는다)."""
    if r is None or own is None or r >= 0:
        return None
    return own / r


def cls_of(r, own, drop=DROP, share=SHARE):
    """r(%) 가 drop 이하인 회사만 — 회사 몫 비중 ≤ share[0] 덩달아 하락 · ≥ share[1] 회사 탓 · 사이 반반. 아니면 None."""
    if r is None or own is None or r > drop:
        return None
    s = own_share(r, own)
    if s is None:
        return None
    return "swept" if s <= share[0] else "own" if s >= share[1] else "mixed"


# ---------------------------------------------------------------- 사업(가속도 · 탑픽 문턱) · 값 자리(궤도 v2)
def margin(p):
    mt, ot = (p or {}).get("매출_TTM"), (p or {}).get("영업이익_TTM")
    return ot / mt * 100 if isinstance(mt, (int, float)) and mt > 0 and isinstance(ot, (int, float)) else None


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None


def known_points(points, t):
    """기준일 ≤ t 인 점(가속도 캐시 points) — n 순으로. 기준일이 없는 점은 모르는 것으로 뺀다."""
    out = [p for p in points or [] if p.get("n") is not None and isinstance(p.get("기준일"), str) and p["기준일"][:8] <= t]
    out.sort(key=lambda p: p["n"])
    return out


def biz_of(points, t, th=TH, lag_max=LAG_MAX, fin_stale=FIN_STALE):
    """그날 t 까지 안 마지막 분기 → 사업 갈래 up / flat / down, 아니면 None(모름) 과 까닭.
    up   = dm ≥ gap_m 또는 (g_op ≥ op_g 그리고 g_rev ≥ rev_g, 기저 영업이익 ≥ 매출의 tiny) 또는 흑자 전환(전 TTM ≤ 0 < 지금, 지금 이익 ≥ 매출의 tiny)
    down = dm ≤ −gap_m 그리고 (g_op < 0 또는 적자 전환 또는 적자가 더 깊어짐)
    4분기 전 값도 기준일 ≤ t 인 점만(정정으로 뒤에 바뀐 값은 그날 몰랐다).
    늦은 정정(기준일 > 분기 말 + lag_max) · 묵은 분기(분기 말 + fin_stale < t) · 4분기 전 TTM 없음 → 모름."""
    K = known_points(points, t)
    if not K:
        return {"cls": None, "why": "분기 값 없음"}
    p = K[-1]
    n = p["n"]
    qe = qend(n)
    lag = days_between(qe, p["기준일"][:8])
    if lag is None or lag > lag_max:
        return {"cls": None, "why": "늦은 정정(기준일 − 분기 말 %s일)" % lag, "lab": p.get("label")}
    if (days_between(qe, t) or 0) > fin_stale:
        return {"cls": None, "why": "묵은 분기(%s)" % p.get("label"), "lab": p.get("label")}
    by = {x["n"]: x for x in K}
    p4 = by.get(n - 4)
    m, m4 = margin(p), margin(p4)
    ot, ot4 = _num(p.get("영업이익_TTM")), _num((p4 or {}).get("영업이익_TTM"))
    rt, rt4 = _num(p.get("매출_TTM")), _num((p4 or {}).get("매출_TTM"))
    if p4 is None or m is None or m4 is None or ot is None or ot4 is None or rt is None or rt4 is None or rt4 <= 0:
        return {"cls": None, "why": "4분기 전 TTM 없음(그날까지 안 것 가운데)", "lab": p.get("label")}
    dm = m - m4
    tiny = ot4 < rt4 * th["tiny"]
    g_op = (ot / ot4 - 1) * 100 if (ot4 > 0 and not tiny) else None
    g_rev = (rt / rt4 - 1) * 100
    turn = ot4 <= 0 < ot and ot >= rt * th["tiny"]
    loss = ot4 > 0 >= ot
    deeper = ot4 <= 0 and ot < ot4                                   # 적자가 더 깊어짐
    up = dm >= th["gap_m"] or (g_op is not None and g_op >= th["op_g"] and g_rev >= th["rev_g"]) or turn
    down = dm <= -th["gap_m"] and ((g_op is not None and g_op < 0) or loss or deeper)
    cls = "up" if up else "down" if (down and not up) else "flat"
    return {"cls": cls, "dm": dm, "g_op": g_op, "g_rev": g_rev, "turn": turn, "loss": loss, "deeper": deeper, "tiny": tiny, "lab": p.get("label"),
            "known": p["기준일"][:8], "qend": qe, "opm": m}


def per_zone(points, t, px):
    """그날 종가 px ÷ 마지막으로 안 EPS_TTM(> 0) 의 PER 과, 기준일 ≤ t 인 분기 PER_TTM(0 < PER < 300 · 'cut' 아닌 것) 8개↑ 속 자리.
    → {per, pct, zone, n} · 못 재면 zone None."""
    K = known_points(points, t)
    if not K or px is None:
        return {"per": None, "pct": None, "zone": None, "n": 0}
    eps = _num(K[-1].get("EPS_TTM"))
    per = px / eps if (eps and eps > 0) else None
    hist = [x.get("PER_TTM") for x in K if _num(x.get("PER_TTM")) is not None and PER_RANGE[0] < x["PER_TTM"] < PER_RANGE[1]
            and "cut" not in (x.get("품질") or [])]
    if per is None or not (PER_RANGE[0] < per < PER_RANGE[1]) or len(hist) < PER_MIN_N:
        return {"per": per, "pct": None, "zone": None, "n": len(hist)}
    pct = sum(1 for v in hist if v <= per) / len(hist) * 100
    return {"per": per, "pct": pct, "zone": val_zone(pct), "n": len(hist)}


def pbr_zone(points, t, px):
    """PBR 자리(보조 — 후보 정의에 안 쓴다). 그날 종가 px × 마지막으로 안 주식 수(지금 기준) ÷ 마지막으로 안 자본총계(비지배 포함),
    자기 역사 = 기준일 ≤ t 인 분기마다 (공시일 주가 × 주식 수 ÷ 자본총계) — PBR_RANGE 안 · 'cut' 아닌 것 8개↑ 속 자리.
    주가 · 주식 수는 둘 다 지금 기준(수정)이라 곱이 그때 시가총액이다. → {pbr, pct, zone, n} · 못 재면 zone None."""
    K = known_points(points, t)
    if not K or px is None:
        return {"pbr": None, "pct": None, "zone": None, "n": 0}
    last = K[-1]
    sh, eq = _num(last.get("주식수")), _num(last.get("자본총계"))
    pbr = px * sh / eq if (sh and sh > 0 and eq and eq > 0) else None
    hist = []
    for x in K:
        p, s, e = _num(x.get("주가")), _num(x.get("주식수")), _num(x.get("자본총계"))
        if p and s and e and p > 0 and s > 0 and e > 0 and "cut" not in (x.get("품질") or []):
            v = p * s / e
            if PBR_RANGE[0] < v < PBR_RANGE[1]:
                hist.append(v)
    if pbr is None or not (PBR_RANGE[0] < pbr < PBR_RANGE[1]) or len(hist) < PER_MIN_N:
        return {"pbr": pbr, "pct": None, "zone": None, "n": len(hist)}
    pct = sum(1 for v in hist if v <= pbr) / len(hist) * 100
    return {"pbr": pbr, "pct": pct, "zone": val_zone(pct), "n": len(hist)}


def ew_daily(rets, clip=EW_CLIP, min_n=EW_MIN_N):
    """그날 이어진 종목들의 일간 단순 수익률 목록 → 같은 무게 평균(±clip 으로 자름). 종목이 min_n 보다 적으면 0(그날 지수는 그대로)."""
    v = [max(-clip, min(clip, x)) for x in rets if x is not None and math.isfinite(x)]
    return sum(v) / len(v) if len(v) >= min_n else 0.0


def shape_of(ri, peer, jump=JUMP):
    """떨어진 모양(순수 — 같은 길이의 날별 목록). ri = 그날 종목 단순 수익률, peer = 그날 동료 평균(또는 같은 무게 지수), 없는 날은 None.
    → jd_n(혼자 급락한 날 수) · jd_i(동료 대비 가장 크게 빠진 혼자 급락일의 자리) · jd_gap(그날 동료 대비 %p) ·
      rel_log(둘 다 있는 날마다 log(1+종목) − log(1+동료) 의 합) · jd_rel_log(그 가운데 혼자 급락한 날들의 합)."""
    jd_n, jd_i, jd_gap, rel, jd_rel = 0, None, None, 0.0, 0.0
    for k, (r, p) in enumerate(zip(ri, peer)):
        if r is None or p is None or not (math.isfinite(r) and math.isfinite(p)) or r <= -1 or p <= -1:
            continue
        d = math.log1p(r) - math.log1p(p)
        rel += d
        g = (r - p) * 100
        if g <= jump:
            jd_n += 1
            jd_rel += d
            if jd_gap is None or g < jd_gap:
                jd_i, jd_gap = k, g
    return {"jd_n": jd_n, "jd_i": jd_i, "jd_gap": jd_gap, "rel_log": rel, "jd_rel_log": jd_rel}


def val_zone(pct):
    if pct is None:
        return None
    return "cheap" if pct <= VAL_CHEAP else "rich" if pct >= VAL_RICH else "mid"


# ---------------------------------------------------------------- 적격
def ksic2(k):
    k = str(k or "")
    return k[:2] if len(k) >= 2 else None


def is_fin(ksic, basis=None):
    return str(ksic or "").startswith(FIN_KSIC) or basis == "영업이익"


def is_hold(ksic, name):
    return str(ksic or "").startswith(HOLD_KSIC) or bool(HOLD_NAME.search(name or ""))


def is_cand(row):
    """후보(미리 정함) = 적격 · 덩달아 하락 · 사업↑ · 값 자리 비싸다 아님."""
    return bool(row.get("elig")) and row.get("cls") == "swept" and row.get("biz") == "up" and row.get("val") != "rich"


# ---------------------------------------------------------------- 통계(패널 행 → 구간 · 판정)
def _q(vs, p):
    if not vs:
        return None
    s = sorted(vs)
    k = (len(s) - 1) * p
    i = int(math.floor(k))
    j = min(i + 1, len(s) - 1)
    return s[i] + (s[j] - s[i]) * (k - i)


def _mean(vs):
    return sum(vs) / len(vs) if vs else None


def _median(vs):
    if not vs:
        return None
    s = sorted(vs)
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2


def boot_blocks(groups_a, groups_b=None, nboot=2000, seed=5, stat="mean", lo=CI_LEVEL[0], hi=CI_LEVEL[1]):
    """덩어리(key → 값 목록) 단위 재표본 90% 구간. groups_b 가 있으면 같은 덩어리 뽑기로 (A 통계 − B 통계), 없으면 A 통계.
    덩어리는 두 쪽의 key 합집합 — 한 쪽만 있는 덩어리도 통째로 뽑힌다. 덩어리가 2 미만이면 None."""
    import random
    keys = sorted(set(groups_a) | set(groups_b or {}))
    if len(keys) < 2:
        return None
    f = _mean if stat == "mean" else _median
    rng = random.Random(seed)
    G = len(keys)
    out = []
    for _ in range(nboot):
        a, b = [], []
        for _ in range(G):
            k = keys[rng.randrange(G)]
            a.extend(groups_a.get(k) or [])
            if groups_b is not None:
                b.extend(groups_b.get(k) or [])
        fa = f(a)
        if fa is None:
            continue
        if groups_b is None:
            out.append(fa)
        else:
            fb = f(b)
            if fb is None:
                continue
            out.append(fa - fb)
    if len(out) < 2:
        return None
    out.sort()
    return [out[int(lo * (len(out) - 1))], out[int(hi * (len(out) - 1))]]


def wider(c1, c2):
    """두 구간 가운데 넓은 쪽 — 둘을 합친 바깥 구간. 하나만 있으면 그것."""
    if c1 and c2:
        return [min(c1[0], c2[0]), max(c1[1], c2[1])]
    return c1 or c2


def verdict(ci, ci_med=None, n_eff=None, vs="회사 탓"):
    """판정 문장 — 해 덩어리가 MIN_NEFF 미만이면 판단하지 않는다. 평균 · 중앙 구간이 같은 쪽으로 0 을 비켜야 '나았다 · 못했다'."""
    if not ci or (n_eff is not None and n_eff < MIN_NEFF):
        return "표본이 적어 판단하지 않음"
    up = ci[0] > 0 and (ci_med is None or ci_med[0] > 0)
    dn = ci[1] < 0 and (ci_med is None or ci_med[1] < 0)
    if up:
        return "%s보다 나았다" % vs
    if dn:
        return "%s보다 못했다" % vs
    return "%s과 차이를 확신할 수 없다" % vs


def by_key(rows, key, val):
    out = {}
    for r in rows:
        v = r.get(val)
        if v is None:
            continue
        out.setdefault(key(r), []).append(v)
    return out


def summ(vs):
    if not vs:
        return {"n": 0}
    return {"n": len(vs), "mean": _mean(vs), "median": _median(vs), "hit": sum(1 for v in vs if v > 0) / len(vs),
            "p10": _q(vs, .1), "p90": _q(vs, .9), "crash": sum(1 for v in vs if v <= -30) / len(vs)}


def _envelope(cis):
    """구간 목록의 바깥 구간 — 하나라도 없으면 None."""
    if not cis or any(c is None for c in cis):
        return None
    return [min(c[0] for c in cis), max(c[1] for c in cis)]


def compare(rows_a, rows_b, val="ex12", nboot=2000, seed=5, vs="회사 탓", nseed=NSEED):
    """A − B: 평균 · 중앙 차이와 (해 덩어리 · 회사 단위 · 씨앗 nseed 개) 구간의 바깥 구간, n_eff(두 쪽이 다 있는 해의 수), 판정(vs = B 의 이름).
    seed_pass = 씨앗마다 (해 · 회사 넓은 쪽) 평균 · 중앙 구간이 둘 다 같은 쪽으로 0 을 비킨 씨앗 수 — 구간 끝이 0 에 걸치면 씨앗에 따라 갈린다(2026-10-27 검토)."""
    A, B = summ([r[val] for r in rows_a if r.get(val) is not None]), summ([r[val] for r in rows_b if r.get(val) is not None])
    if not A["n"] or not B["n"]:
        return {"a": A, "b": B, "diff": None, "verdict": "표본이 적어 판단하지 않음", "n_eff": 0, "n_seed": nseed, "seed_pass": 0}
    ya, yb = by_key(rows_a, lambda r: r["t"][:4], val), by_key(rows_b, lambda r: r["t"][:4], val)
    fa, fb = by_key(rows_a, lambda r: r["code"], val), by_key(rows_b, lambda r: r["code"], val)
    L = {"y": [], "f": [], "my": [], "mf": []}
    seed_pass = 0
    for k in range(max(1, nseed)):
        s = seed + 1000 * k
        cy, cf = boot_blocks(ya, yb, nboot, s, "mean"), boot_blocks(fa, fb, nboot, s + 1, "mean")
        my, mf = boot_blocks(ya, yb, nboot, s + 2, "median"), boot_blocks(fa, fb, nboot, s + 3, "median")
        L["y"].append(cy); L["f"].append(cf); L["my"].append(my); L["mf"].append(mf)
        ck, mk = wider(cy, cf), wider(my, mf)
        if ck and mk and ((ck[0] > 0 and mk[0] > 0) or (ck[1] < 0 and mk[1] < 0)):
            seed_pass += 1
    ci_y, ci_f, cm_y, cm_f = _envelope(L["y"]), _envelope(L["f"]), _envelope(L["my"]), _envelope(L["mf"])
    ci, cm = wider(ci_y, ci_f), wider(cm_y, cm_f)
    n_eff = len(set(ya) & set(yb))
    return {"a": A, "b": B, "diff": A["mean"] - B["mean"], "diff_med": A["median"] - B["median"], "ci": ci, "ci_med": cm,
            "ci_year": ci_y, "ci_firm": ci_f, "n_eff": n_eff, "n_seed": max(1, nseed), "seed_pass": seed_pass,
            "firms_a": len(fa), "firms_b": len(fb), "verdict": verdict(ci, cm, n_eff, vs)}


def robust(rows_a, rows_b, val="ex12"):
    """무너짐 점검 — A − B 평균 차이를 꼬리 · 해를 빼고 다시 잰다(부호 쪽으로 가장 유리한 행부터 뺀다).
    drop[k] = A 에서 효과 쪽 꼬리 k 행을 빼고 · loo = 해 하나씩 빼고(min · max 와 그 해) · years = 해마다 차이 · n."""
    A = [r for r in rows_a if r.get(val) is not None]
    B = [r for r in rows_b if r.get(val) is not None]
    if not A or not B:
        return None
    ma, mb = _mean([r[val] for r in A]), _mean([r[val] for r in B])
    d0 = ma - mb
    sign = 1 if d0 >= 0 else -1
    As = sorted(A, key=lambda r: -sign * r[val])
    drop = {}
    for k in (1, 5, 10):
        if len(As) > k + 5:
            drop[str(k)] = _mean([r[val] for r in As[k:]]) - mb
    years = sorted({r["t"][:4] for r in A} | {r["t"][:4] for r in B})
    loo, per = {}, {}
    for y in years:
        a_y = [r[val] for r in A if r["t"][:4] == y]
        b_y = [r[val] for r in B if r["t"][:4] == y]
        per[y] = {"n_a": len(a_y), "n_b": len(b_y), "diff": (_mean(a_y) - _mean(b_y)) if (a_y and b_y) else None,
                  "a": _mean(a_y), "b": _mean(b_y)}
        a_x = [r[val] for r in A if r["t"][:4] != y]
        b_x = [r[val] for r in B if r["t"][:4] != y]
        if a_x and b_x:
            loo[y] = _mean(a_x) - _mean(b_x)
    lo_y = min(loo, key=loo.get) if loo else None
    hi_y = max(loo, key=loo.get) if loo else None
    return {"diff": d0, "sign": sign, "drop": drop, "loo": {"min": loo.get(lo_y), "min_year": lo_y, "max": loo.get(hi_y), "max_year": hi_y}, "years": per,
            "same_sign_years": sum(1 for v in per.values() if v["diff"] is not None and (v["diff"] > 0) == (sign > 0)),
            "n_years": sum(1 for v in per.values() if v["diff"] is not None)}


def vs_base(rows, val="ex12", nboot=2000, seed=5):
    """한 묶음의 전 종목 대비 초과(값은 이미 초과) — 평균 · 해 덩어리 구간 · 회사 구간(넓은 쪽) · n_eff."""
    S = summ([r[val] for r in rows if r.get(val) is not None])
    if not S["n"]:
        return S
    ya = by_key(rows, lambda r: r["t"][:4], val)
    fa = by_key(rows, lambda r: r["code"], val)
    ci = wider(boot_blocks(ya, None, nboot, seed, "mean"), boot_blocks(fa, None, nboot, seed + 1, "mean"))
    return dict(S, ci=ci, n_eff=len(ya), firms=len(fa))


# ---------------------------------------------------------------- 규칙 지문
def rules_hash():
    blob = json.dumps({"w": W, "w_sens": W_SENS, "beta_win": BETA_WIN, "beta_min_n": BETA_MIN_N, "shrink": SHRINK, "clip": BETA_CLIP, "drop": DROP,
                       "share": SHARE, "share_sens": SHARE_SENS, "peers_min": PEERS_MIN, "th": TH, "lag_max": LAG_MAX, "fin_stale": FIN_STALE,
                       "val": [VAL_CHEAP, VAL_RICH, PER_MIN_N], "fin": FIN_KSIC, "hold": HOLD_KSIC, "horizons": HORIZONS, "min_neff": MIN_NEFF,
                       "nseed": NSEED, "ci": CI_LEVEL, "primary": PRIMARY, "verdict": VERDICT_V, "start": START, "biz_down": "deeper"},
                      ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:12]


def headline(n_drop, n_swept, n_up, n_cand, val_split=None):
    """머리 한 줄 — 고정 틀(생성 문장 없음). 숫자만 다르다. n_up = 덩달아 하락 가운데 사업↑, n_cand = 그중 값 자리가 비싸다가 아닌 후보.
    val_split = 후보를 값 자리로 가른 수 {cheap, mid, none} — '비싸다 아님'에는 값 자리를 못 잰 회사(모름)도 들어 있어 따로 적는다(2026-12-16)."""
    if not n_drop:
        return "120 거래일에 20% 넘게 빠진 회사가 없다"
    s = ("120 거래일에 20%% 넘게 빠진 회사 %d곳 — 그중 %d곳은 낙폭의 4분의 3 넘게가 시장 · 업종 몫(덩달아 하락), 그중 %d곳은 사업이 올라가고, "
         "값 자리가 비싸다가 아닌 곳(후보)은 %d곳" % (n_drop, n_swept, n_up, n_cand))
    if val_split and n_cand:
        s += "(싸다 %d · 보통 %d · 값 자리 모름 %d)" % (val_split.get("cheap", 0), val_split.get("mid", 0), val_split.get("none", 0))
    return s
