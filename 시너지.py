# -*- coding: utf-8 -*-
"""
시너지 발굴 — 수주가 실적과 주가로 넘어가는 길목을 잡는다.

점수(2026-10-20 v3 — docs/superpowers/specs/2026-10-20-synergy-score-v3-design.md) = 부분 셋 ⅓씩 − 위험 표지 하나당 10.

  수주   매출로 빠져나가는 속도보다 빨리 쌓이나(북투빌), 잔고가 연매출의 몇 배인지가 1년 새 늘었나(배수 변화)
  값     PER 이 자기 과거보다 싼가(PER 자기 역사 % 가 낮을수록)
  여지   흑자 회사의 4분기 합 영업이익률이 아직 낮아 오를 여지가 있나
  위험   12개월 안 희석(CB · BW · EB · 유상증자 · 제3자배정) · 부실(회생 · 감사의견 · 관리종목 · 실질심사 · 횡령 …) 공시

2026-10-20 재검토: v2(선행 .35 · 전환 .25 · 가격 .25 · 확인 0)는 둔화를 뺀 회사 안에서 2020년 뒤 순위 힘이 없었다(상⅓ − 하⅓ −0.8, bt_report v3.m1_v2).
그 순위를 가장 많이 움직이던 가격(반영 갭)은 2020년 뒤 부호가 뒤집혔다 — 뺐다. 확인(수주 공시)도 기간마다 부호가 바뀌어 뺐다(정보로만).
v3 부품은 그 감사를 보고 골랐다 — 백테스트는 표본 안 확인, 진짜 시험은 forward 기록이다. 아래 줄들은 v2 때 적은 검증 기록이다.
  - 매출 가속은 12개월 초과수익과 관계가 없었다. 전환 부분에서 뺐다.
  - 영업이익률은 낮을수록 뒤 수익률이 좋았다. 한 분기 값보다 4분기 합이 더 강하고 고르다.
    전환 부분은 4분기 합 이익률 하나만 쓴다 — 다만 부분 IC 는 작다(약하다). 직전 분기 대비 변화는 큰 적자 분기 뒤
    본전만 돼도 '개선'으로 잡혀(가온칩스 −19% → +1.5%) 뺐다.
  - 적자(4분기 합 영업이익 ≤ 0 또는 순이익 ≤ 0 — loss4)는 전환 부분 '해당 없음'(None → 점수 계산에서 50 대입) — 가산도 감점도 아니다.
    예전 식(−max(m4, 0))은 적자를 전환 최상위 동률로 올려 상위 20 중 적자가 10곳이었다(2026-10-14 감사). 지금 상장된
    회사만 있어 망해서 사라진 적자 회사가 빠졌고, 1년 뒤 −30%↓ 비율도 흑자보다 높다. 화면에 '4분기 적자 — 턴어라운드
    베팅'으로 따로 표시하고 흑자만 보는 거름을 둔다.
    전환 '해당 없음'의 기준은 '4분기 적자' 표시(loss4 — 영업 또는 순손실)와 같다(2026-10-15 (a) 로 통일 — 그 전엔 영업이익률 ≤ 0
    만 봐서 순손실 · 영업 미세 흑자 회사(코스모화학 op +14억 · ni −249억)가 표시를 달고도 전환 최상위에 섰다). 흑자(둘 다 > 0)만 백분위.
  - 북투빌이 잔고 증가율보다 강했다.
  - 기간은 1년이 가장 좋았다. 짧으면 분기 잡음, 길면 이미 반영된 옛 이야기다.
  - 형태로는 '잔고/연매출 배수의 1년 변화'가 가장 고르다. 다른 잔고 지표는 2019년 전엔 약했다.
    잔고 증가율은 둔화 판정(잔고 감소)에 이미 쓰이고, 둔화를 뺀 나머지 안에서는 힘이 없었다.
    그래서 선행 = 북투빌 .5 + 배수 변화 .5 — 예전 식(잔고 증가율 .6 + 북투빌 .4)과의 차이(교체 효과)는 잡음 범위다.
  - PER 수준은 관계가 없었다. 가격 부분은 반영 갭만 쓴다(갭의 2020년 뒤 신호는 없거나 음 — 교체 후보, forward 뒤 결정).
    PER 의 '자기 역사 백분위'(per_pct, 낮을수록 싸다)는 둔화 뺀 표본에서 앞/뒤 부호가 같아 추천필터 '싼 수주'와 열로만
    넣는다(표본 안 값 — 점수 식엔 아직 안 넣는다).
  - 확인(수주 공시)과 악재 감점은 과거 공시 목록이 없어 검증하지 못했다. 확인은 가중 0(표시만), 악재 감점은 그대로다.
  - 점수 예측력의 대부분은 '둔화'(잔고 1년 감소)를 가르는 데서 나온다. 둔화를 뺀 나머지 안에서는 작고 불확실하다.
  - 부분 결측: 선행이 없으면 점수 없음. 전환 · 가격 · 확인이 없으면 50(중앙) 대입 — 재정규화하지 않는다(한 항목만으로
    점수가 서는 행이 생기지 않게).

2026-10-14 v2: 전환 적자 해당 없음 · 결측 50 · 확인 가중 0 · 추천필터 '싼 수주'(둔화 아님 · 북투빌 ≥ 1.1 · 잔고 − 매출
≥ +15%p · PER 자기 역사 ≤ 50%). 문턱은 docs/superpowers/specs/2026-10-14-synergy-value-design.md 1절에 먼저 적었다.

수주잔고는 분기 보고서에만 나와 최대 석 달 늦다. 그 사이 새 계약은 거래소
공시(단일판매·공급계약체결)로 먼저 나온다. 이 공시 원문에는 계약금액과
'최근 매출액 대비 %'가 정형 칸으로 들어 있어 바로 읽힌다.

단계:
  잠복   수주는 쌓이는데 매출·주가는 아직 — 가장 이른 자리
  점화   쌓인 수주가 매출 가속·이익률 개선으로 넘어오는 중
  반영   주가가 수주보다 앞서 간 곳 — 과거 수익은 잠복과 구분되지 않았다
  둔화   잔고가 줄거나 들어오는 수주가 매출보다 적다
  관찰   뚜렷하지 않음
단계 넷(잠복 · 점화 · 반영 · 관찰)의 과거 12개월 초과수익은 90% 구간이 서로 겹친다 — 단계는 수익을 가르지 못했다.
"""
import os
import re
import math
import io
import json
import html
import time
import zipfile
import datetime as dt

import requests

BASE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(BASE, ".cache", "시너지", "계약")
DART = "https://opendart.fss.or.kr/api"


# ---------------------------------------------------------------- 계약 공시 원문
def _num(s):
    s = (s or "").strip().replace(",", "")
    if not s or s == "-":
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _field(t, label, pat=r"([^\n]+)"):
    m = re.search(label + r"\s*\n\s*" + pat, t)
    return m.group(1).strip() if m else None


def parse_contract(text):
    """단일판매ㆍ공급계약체결 원문에서 정형 칸을 읽는다."""
    t = re.sub(r"<[^>]+>", "\n", text)
    t = html.unescape(t)
    t = re.sub(r"[ \t ]+", " ", t)
    t = re.sub(r"\s*\n\s*", "\n", t)
    i = t.find("판매ㆍ공급계약 구분")
    if i < 0:
        i = t.find("판매·공급계약 구분")
    body = t[i:] if i >= 0 else t
    out = {
        "kind": _field(body, r"판매[ㆍ·]공급계약 구분"),
        "title": _field(body, r"- 체결계약명"),
        "amount": _num(_field(body, r"계약금액\(원\)", r"([\d,\-]+)")),
        "revenue": _num(_field(body, r"최근매출액\(원\)", r"([\d,\-]+)")),
        "pct": _num(_field(body, r"매출액대비\(%\)", r"([\d\.,\-]+)")),
        "party": _field(body, r"3\. 계약상대"),
        "region": _field(body, r"4\. 판매[ㆍ·]공급지역"),
        "start": _field(body, r"시작일", r"(\d{4}-\d{2}-\d{2}|-)"),
        "end": _field(body, r"종료일", r"(\d{4}-\d{2}-\d{2}|-)"),
        "signed": _field(body, r"계약\(수주\)일자", r"(\d{4}-\d{2}-\d{2}|-)"),
    }
    if out["pct"] is None and out["amount"] and out["revenue"]:
        out["pct"] = out["amount"] / out["revenue"] * 100
    # 자회사 공시(지주사가 대신 낸 것)는 '자회사의 주요경영사항'이 제목에 붙는다
    out["subsidiary"] = "자회사" in t[:600]
    return out


def contract(api_key, rcept):
    """공시 한 건. 원문을 받아 읽고 캐시한다. 일시 오류는 캐시하지 않는다."""
    os.makedirs(CACHE, exist_ok=True)
    cp = os.path.join(CACHE, rcept + ".json")
    if os.path.exists(cp):
        try:
            return json.load(open(cp, encoding="utf-8"))
        except Exception:
            pass
    try:
        r = requests.get(DART + "/document.xml", timeout=60,
                         params={"crtfc_key": api_key, "rcept_no": rcept})
    except Exception:
        return None
    if r.content[:2] != b"PK":
        return None
    text = ""
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        for name in z.namelist():
            raw = z.read(name)
            for enc in ("utf-8", "cp949", "euc-kr"):
                try:
                    text += raw.decode(enc)
                    break
                except UnicodeDecodeError:
                    continue
    out = parse_contract(text)
    out["rcept"] = rcept
    with open(cp, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False)
    time.sleep(0.2)
    return out


# ---------------------------------------------------------------- 주가
INTEGRATED_FROM = "20260914"        # 이날 종가부터 네이버 캐시 = KRX+NXT 통합 종가(2026-11-22 감사 C18)
INTEGRATED_BAND = (0.62, 1.45)      # 통합 종가 기준 상 · 하한가는 ±30% 를 몇 % 넘는다(실측 ×0.687 ~ ×1.353)


def _adjusted(prices, ds):
    """액면분할·병합 보정. 하루 가격제한폭(±30%)을 넘는 움직임은 시장이 아니라
    주식 수가 바뀐 것이다. 그 앞의 가격을 비율만큼 고쳐 이어 붙인다.
    상장 직후 5거래일은 제한폭이 달라 건드리지 않는다.
    INTEGRATED_FROM 뒤 날은 통합 종가라 KRX 종가 기준 상 · 하한가가 ±31% 를 넘는다 — 그 날은 INTEGRATED_BAND 밖만 사건으로 본다
    (예전엔 티엘비 11-11 상한가 ×1.317 을 분할로 읽어 1개월 −20% · 시총 7,410억으로 보였다; 실제 +5% · 9,756억). 그 앞 날은 전과 같다."""
    adj = [prices[d] for d in ds]
    for i in range(len(ds) - 1, 5, -1):
        a, b = adj[i - 1], adj[i]
        lo, hi = INTEGRATED_BAND if ds[i] >= INTEGRATED_FROM else (0.69, 1.31)
        if a and b and not (lo <= b / a <= hi):
            k = b / a
            for j in range(i):
                adj[j] *= k
    return adj


def price_stats(prices, snap_date=None):
    """주가 요약. 분할 보정한 종가로 1개월·3개월·1년 수익률, 52주 고점 대비,
    그리고 snap_date 이후 변화 배수(시가총액 스냅샷을 오늘로 옮길 때 쓴다)."""
    if not prices:
        return {}
    ds = sorted(prices)
    adj = _adjusted(prices, ds)
    last = dt.datetime.strptime(ds[-1], "%Y%m%d")

    def idx_before(days=None, date=None):
        ref = date or (last - dt.timedelta(days=days)).strftime("%Y%m%d")
        k = None
        for i, d in enumerate(ds):
            if d <= ref:
                k = i
            else:
                break
        return k

    out = {"now": prices[ds[-1]], "date": ds[-1]}
    for key, days in (("p1m", 30), ("p3m", 91), ("p1y", 365)):
        k = idx_before(days)
        out[key] = (adj[-1] / adj[k] - 1) * 100 if k is not None and adj[k] else None
    ref = (last - dt.timedelta(days=365)).strftime("%Y%m%d")
    win = [adj[i] for i, d in enumerate(ds) if d > ref] or adj[-1:]
    hi = max(win)
    out["dd52"] = (adj[-1] / hi - 1) * 100 if hi else None
    if snap_date:
        k = idx_before(date=snap_date)
        out["since_snap"] = adj[-1] / adj[k] if k is not None and adj[k] else None
    return out


def price_change(prices, days):
    """최근 종가 대비 days 일 전 종가의 변화율(%). prices = {'YYYYMMDD': 종가}"""
    if not prices:
        return None, None
    ds = sorted(prices)
    last = ds[-1]
    ref = (dt.datetime.strptime(last, "%Y%m%d") - dt.timedelta(days=days)).strftime("%Y%m%d")
    old = [i for i, d in enumerate(ds) if d <= ref]
    if not old:
        return None, prices[last]
    adj = _adjusted(prices, ds)
    p0 = adj[old[-1]]
    return ((adj[-1] / p0 - 1) * 100 if p0 else None), prices[last]


# ---------------------------------------------------------------- 점수·단계
def _pct_rank(vals):
    clean = sorted(v for v in vals if v is not None)
    n = len(clean)
    if n < 2:
        return lambda v: None
    def f(v):
        if v is None:
            return None
        lo = sum(1 for x in clean if x < v)
        eq = sum(1 for x in clean if x == v)
        return (lo + eq / 2.0) / n * 100
    return f


def per_pct_at(entries, t):
    """시점 t 에 이미 접수된 분기 줄 중 마지막 줄의 PER 자기 역사 백분위.
    entries = [(접수일 'YYYYMMDD', per_pct), …] (순서 무관). 접수일 ≤ t 인 줄만 본다 — 미래 분기는 안 본다.
    백테스트가 분기 패널(과거)을 이 규칙으로 붙인다(서버는 2026-11-23 부터 value_now)."""
    best = None
    for filed, pct in entries or ():
        if filed and filed <= t and (best is None or filed > best[0]):
            best = (filed, pct)
    return best[1] if best else None


VALUE_WIN, VALUE_MIN = 40, 8        # 자기 역사 창 — 'cut' 아닌 양수 PER_TTM 마지막 40개 · 8개 이상(DRK.now_per · 백테스트와 같다)


def value_now(points, now, row_q):
    """값(PER 자기 역사) 입력 — 가속도 원장 points + DRK.now_per 결과 now(마지막 종가 ÷ 최신 4분기 지배 EPS) + 행의 실적 분기 row_q.
    2026-11-23(감사 C02): 예전엔 풍경 캐시(10-22 에 굳은 10-21 주가 ÷ 2분기 EPS)를 그대로 옮겼다. 이제 볼 때마다 새로 셈한다.
    EPS 분기가 row_q 와 다르면(수주 · 여지는 새 분기, PER 은 옛 분기) per · per_pct 를 비운다. 적자 · 분할 직후 등은 now 의 reason.
    per_med = 같은 창의 중앙값. per_why = 비운 까닭(화면 풍선 · 해석 문장). 돌려주는 키는 _syn_row 가 행에 그대로 붙인다."""
    out = {"per": None, "per_pct": None, "per_med": None, "per_date": (now or {}).get("date"),
           "per_q": (now or {}).get("eps_label"), "per_why": None}
    if not now:
        out["per_why"] = "가속도 원장 없음"
        return out
    if now.get("per") is None:
        out["per_why"] = now.get("reason") or "PER 없음"
        return out
    if row_q and now.get("eps_label") != row_q:
        out["per_why"] = "EPS 가 %s 까지 — 실적 분기 %s 와 달라 비움" % (now.get("eps_label"), row_q)
        return out
    hist = [p["PER_TTM"] for p in points or () if (p.get("PER_TTM") or 0) > 0 and "cut" not in (p.get("품질") or [])][-VALUE_WIN:]
    out["per"] = now["per"]
    if len(hist) < VALUE_MIN or now.get("pct") is None:
        out["per_why"] = "PER 이력 %d개 — 8개 미만이라 자기 역사 자리 없음" % len(hist)
        return out
    s = sorted(hist)
    out["per_pct"] = now["pct"]
    out["per_med"] = s[len(s) // 2]
    return out


def period_end(stamp):
    """보고서 기간 'YYYY-MM' → 그달 마지막 날 'YYYYMMDD'(잔고 기준일). 모양이 다르면 None."""
    try:
        y, m = (int(x) for x in str(stamp).split("-"))
        nxt = dt.date(y + (m == 12), m % 12 + 1, 1)
    except Exception:
        return None
    return (nxt - dt.timedelta(days=1)).strftime("%Y%m%d")


def date_pct(rows, key="_s", tkey="t", min_n=6):
    """같은 날짜(tkey) 안 순위 백분위(0~100, 동률은 가운데 — _pct_rank)로 key 칸을 바꿔 돌려준다. 상⅓−하⅓ 같은 묶음 비교의
    컷을 날짜 안에서 매길 때 쓴다(도구/억울_백테스트.tercile_test by_date). 전체 표본을 한 번에 자르면(pooled) 컷이 미래 날짜 행에
    기대고 기간 효과(2020년 뒤 수준 차)가 묶음 차이에 섞인다(2026-10-15 리뷰). key 가 None 인 행과 표본이 min_n 미만인 날짜는 뺀다."""
    by = {}
    for r in rows:
        if r.get(key) is not None:
            by.setdefault(r.get(tkey), []).append(r)
    out = []
    for g in by.values():
        if len(g) < min_n:
            continue
        f = _pct_rank([r[key] for r in g])
        for r in g:
            r[key] = f(r[key])
        out.extend(g)
    return out


def lead_of(backlog_yoy, rev4_yoy):
    """잔고 − 매출 선행(%p) = 잔고 1년 증가율 − 4분기 합 매출 1년 변화. 둘 다 있을 때만(추천필터 leadMin 이 읽는다)."""
    return (backlog_yoy - rev4_yoy) if (backlog_yoy is not None and rev4_yoy is not None) else None


def gap_of(backlog_yoy, price_1y, cap=300.0):
    """반영 갭(%p) = min(잔고 1년 증가율, 300) − min(주가 1년, 300). 양쪽을 자른다 — 예전엔 잔고만 잘라
    1년 주가 2배↑ 회사가 가격 부분 꼭대기에 올랐다(2026-10-14 감사 ⑦). 서버 _syn_row 와 백테스트 row_at 이 같이 쓴다."""
    if backlog_yoy is None or price_1y is None:
        return None
    return min(backlog_yoy, cap) - min(price_1y, cap)


# 가중치(2026-10-20 v3 — docs/superpowers/specs/2026-10-20-synergy-score-v3-design.md 1절). 부분 셋을 같은 무게로 — 가중을 고르지 않는다.
#   수주  북투빌 · 잔고/연매출 배수 1년 변화(예전 '선행')
#   값    PER 자기 역사 % 가 낮을수록(자기 과거보다 쌀수록) — 두 기간 · 모든 표본에서 같은 부호였던 가치 항목 가운데 가장 강하고 고르다
#   여지  흑자 회사끼리 4분기 합 영업이익률이 낮을수록(예전 '전환') — 약하지만 두 기간 같은 부호
# 뺀 것: 가격(반영 갭 — 2020년 뒤 부호가 뒤집혔는데 최근 12개월 말 둔화 뺀 순위 분산의 46% 를 만들었다) · 확인(수주 공시 — 기간마다 부호가 바뀜, 금액 이력 없음).
WEIGHTS = {"수주": 1 / 3, "값": 1 / 3, "여지": 1 / 3}
# 화면 막대 · 머리말 · 해석이 같이 쓰는 부분 정의(서버가 synergy_view 로 넘긴다 — 화면에 식을 따로 적지 않는다)
PARTS = [
    {"key": "수주", "abbr": "수", "desc": "들어온 수주가 매출보다 빨리 쌓이나 — 북투빌 · 잔고/연매출 배수 1년 변화의 백분위 평균. 없으면 점수 없음"},
    {"key": "값", "abbr": "값", "desc": "PER 이 자기 과거보다 싼가 — PER 자기 역사 % 가 낮을수록 높다. PER 이 없으면(순손실 · 이력 짧음) 50"},
    {"key": "여지", "abbr": "여", "desc": "흑자 회사 중 이익률이 낮은 쪽 — 4분기 합 영업이익률이 낮을수록 높다(과거 낮은 쪽이 조금 나았다 · 약함, 건설처럼 원래 낮은 업종도 높게 나온다). 4분기 적자는 50"},
]
RISK_PEN = 10           # 위험 표지 하나당 감점
# 위험 표지(12개월, 원본 공시 · 서로 다른 날 수 — 도구/공시분류.py classify 범주). 서버는 공시위험.json 의 s12, 백테스트는 시점마다 다시 센다.
RISK_DIL = ("CB발행", "BW발행", "EB발행", "유상증자", "제3자배정")
RISK_BAD = ("회생절차", "파산신청", "감사의견비적정", "관리종목_사유", "관리종목_우려", "실질심사", "상폐우려", "횡령배임",
            "불성실_지정", "자본잠식", "보고서지연", "투자주의환기")
RISK_NAME = {"CB발행": "CB 발행", "BW발행": "BW 발행", "EB발행": "EB 발행", "유상증자": "유상증자", "제3자배정": "제3자배정",
             "회생절차": "회생절차", "파산신청": "파산신청", "감사의견비적정": "감사의견 비적정", "관리종목_사유": "관리종목 사유",
             "관리종목_우려": "관리종목 우려", "실질심사": "실질심사", "상폐우려": "상폐 우려", "횡령배임": "횡령·배임",
             "불성실_지정": "불성실공시 지정", "자본잠식": "자본잠식", "보고서지연": "보고서 지연", "투자주의환기": "투자주의환기"}


def risk_flags(s12):
    """12개월 위험 공시 셈 → 위험 표지 문자열 목록(희석 · 부실, 각 하나). s12 = {범주: 날 수 | {"n": 날 수, "last": 'YYYYMMDD'}}.
    문자열은 '희석 — CB 발행 · 유상증자 (12개월, 마지막 2026-08-12)' 꼴 — 앞 두 글자(희석 · 부실)가 종류다."""
    def n_of(v):
        return (v.get("n") or 0) if isinstance(v, dict) else (v or 0)

    def last_of(cats):
        ds = [v.get("last") for c, v in (s12 or {}).items() if c in cats and isinstance(v, dict) and v.get("last") and n_of(v) > 0]
        return max(ds) if ds else None
    out = []
    for kind, cats in (("희석", RISK_DIL), ("부실", RISK_BAD)):
        hit = [c for c in cats if n_of((s12 or {}).get(c)) > 0]
        if not hit:
            continue
        d = last_of(hit)
        out.append("%s — %s (12개월%s)" % (kind, " · ".join(RISK_NAME.get(c, c) for c in hit),
                                          (", 마지막 %s-%s-%s" % (d[:4], d[4:6], d[6:8])) if d else ""))
    return out


# ---------------------------------------------------------------- 추천필터
# 화면 오른쪽 '추천필터'. 한 번 누르면 아래 거름값이 '직접 설정 필터'에 채워진다.
# 키 이름은 화면(웹/index.html SYN_DEF)과 같다. 도구/시너지_백테스트.py 가 같은 정의로 과거 성과를 잰다.
# 문턱은 같은 표본에서 정했다(표본 안 값 — 앞 기간만 보면 다른 컷이 낫기도 하다). '싼 수주' 문턱만은
# 2026-10-14 설계 문서(docs/superpowers/specs/2026-10-14-synergy-value-design.md 1절)에 결과를 보기 전에 먼저 적었다.
# 행 필드 가정: lead = 잔고 1년 증가율 − 4분기 합 매출 1년 변화(%p), per_pct = PER 자기 역사 백분위(낮을수록 싸다) —
# 서버 _syn_row 와 백테스트 row_at 이 채운다. 없으면(적자 · 이력 부족 · 풍경 없음) 그 키를 쓰는 필터는 통과 못 한다.
_NOT_SLOW = ["잠복", "점화", "반영", "관찰"]
SYN_REC = [      # 순서: '싼 수주'(가치 대비 가격을 재는 유일한 거름) 먼저, 그 뒤 과거 성과가 좋고 위험이 낮은 것부터
    {"id": "cheap", "name": "싼 수주",
     "desc": "둔화 아님 · 북투빌 1.1↑ · 잔고가 매출보다 15%p 빨리 늘고 · PER 이 자기 역사 중앙값 아래 — "
             "잔고는 느는데 시장이 아직 안 믿는 자리. PER 없는 회사(적자 · 이력 부족)는 해당 없음(감점 아님)",
     "f": {"stages": _NOT_SLOW, "btbMin": 1.1, "leadMin": 15, "perPctMax": 50}},
    {"id": "room", "name": "이익률 여지",
     "desc": "4분기 합 영업이익·순이익 모두 흑자지만 영업이익률 6% 이하 — 쌓인 수주가 매출로 넘어오면 이익률이 오를 자리",
     "f": {"stages": _NOT_SLOW, "btbMin": 1.1, "m4Min": 0, "m4Max": 6, "noLoss": True}},
    {"id": "outpace", "name": "잔고가 매출을 앞지름",
     "desc": "새 수주가 매출보다 1.3배 빨리 쌓이고, 잔고가 연매출의 몇 배인지가 1년 새 0.3년 넘게 늘었다",
     "f": {"stages": _NOT_SLOW, "btbMin": 1.3, "coverChgMin": 0.3}},
    {"id": "gap", "name": "덜 오른 수주",
     "desc": "잔고 증가가 주가 상승을 50%p 넘게 앞선다 — 수주는 쌓였는데 주가는 아직",
     "f": {"stages": _NOT_SLOW, "btbMin": 1.1, "gapMin": 50}},
    {"id": "safe", "name": "흑자·무사고",
     "desc": "4분기 흑자, 12개월 안 희석 · 부실 공시 없음, 잔고 소진 아님 — 턴어라운드 베팅을 뺀 보수적 목록",
     "f": {"stages": _NOT_SLOW, "btbMin": 1.0, "noLoss": True, "noFlags": True}},
    {"id": "turn", "name": "턴어라운드 베팅",
     "desc": "4분기 적자인데 수주가 빠르게 쌓인다 — 과거 수익률은 높았지만 크게 잃은 경우도 많다",
     "f": {"stages": _NOT_SLOW, "btbMin": 1.2, "onlyLoss": True}},
    {"id": "noslow", "name": "둔화 빼기",
     "desc": "잔고가 줄거나 소진 중인 곳만 뺀다 — 과거에 유일하게 뒤처진 무리(나머지 대비 뒤처짐, 절대값은 0 걸침 · "
             "다시 돌린 검증 값은 README 참고). 가장 넓은 출발점",
     "f": {"stages": _NOT_SLOW}},
]


def rec_pass(r, f):
    """추천필터 거름 — 화면 synPass 의 같은 키만 옮겼다(백테스트용). noFlags 는 위험 표지(risk_flags) — 2026-10-20 v3 부터 백테스트도
    시점마다 공시 목록으로 센다(그 전엔 과거 자료가 없어 보지 않았다)."""
    def num(v):
        return None if v in (None, "") else float(v)

    def ge(v, m):
        return num(m) is None or (v is not None and v >= num(m))

    def le(v, m):
        return num(m) is None or (v is not None and v <= num(m))
    m4 = r.get("margin4")
    return ((not f.get("stages") or r.get("stage") in f["stages"])
            and ge(r.get("btb"), f.get("btbMin")) and ge(r.get("backlog_yoy"), f.get("yoyMin"))
            and ge(r.get("cover_chg"), f.get("coverChgMin")) and ge(r.get("gap"), f.get("gapMin"))
            and ge(m4, f.get("m4Min")) and le(m4, f.get("m4Max"))
            # 2026-10-14 v2: 잔고 − 매출 선행(%p) 하한, PER 자기 역사 백분위 상한. per_pct 가 None(적자 · 이력 부족 ·
            # 풍경 없음)이면 '해당 없음' — perPctMax 가 있는 필터는 통과 못 한다(감점은 아니다)
            and ge(r.get("lead"), f.get("leadMin")) and le(r.get("per_pct"), f.get("perPctMax"))
            and not (f.get("noLoss") and r.get("loss4")) and not (f.get("onlyLoss") and not r.get("loss4"))
            and not (f.get("noFlags") and r.get("flags")))


def _margin(r):
    """4분기 합 영업이익률. 지주사처럼 발산한 값은 뺀다."""
    m = r.get("margin4")
    return m if (m is not None and abs(m) <= 100) else None


def _profit4(r):
    """전환 백분위에 드는 흑자 행인가 — 4분기 합 영업이익률 > 0 이고 loss4(영업이익 또는 순이익 4분기 합 ≤ 0 — 서버 _syn_row ·
    백테스트 row_at 이 채우는 '4분기 적자' 표시)가 아니다. 2026-10-15 (a): 전환 '해당 없음' 기준을 loss4 와 같게 — 순손실 ·
    영업 미세 흑자 회사(코스모화학 op +14억 · ni −249억)가 '4분기 적자' 표시를 달고 전환 최상위에 서던 것을 없앤다.
    loss4 키가 없는 행(옛 패널 · 시험 행)은 지금처럼 영업이익률 > 0 만 본다."""
    m = _margin(r)
    return m is not None and m > 0 and not r.get("loss4")


def score(rows):
    """rows 는 build_row 결과. 신뢰할 수 있는 행끼리 백분위를 매긴다(2026-10-20 v3 — 수주 · 값 · 여지 ⅓씩 − 위험 표지 10).
    r["flags"] 는 위험 표지(risk_flags) — 서버 · 백테스트가 채운다."""
    ok = [r for r in rows if r["reliable"]]
    R = {
        "btb": _pct_rank([r.get("btb") for r in ok]),
        "cov": _pct_rank([r.get("cover_chg") for r in ok]),
        # PER 자기 역사 % — 낮을수록 싸다. 백분위를 뒤집어 '쌀수록 높게'
        "per": _pct_rank([r.get("per_pct") for r in ok]),
        # 이익률은 낮을수록 좋다 — 늘어날 여지(수주 산업의 영업 레버리지). 지주사처럼 발산한 값은 뺀다.
        # 흑자(영업이익 · 순이익 4분기 합 둘 다 > 0, _profit4)만 백분위. 적자는 '해당 없음'(None → 아래서 50 대입): 예전 식
        # −max(m4, 0) 은 적자를 전부 최상위 동률로 올렸다(상위 20 중 적자 10곳, 2026-10-14 감사) — 가산도 감점도 아닌 중앙 자리에 둔다.
        "low": _pct_rank([-_margin(r) for r in ok if _profit4(r)]),
    }
    N = {"btb": sum(1 for r in ok if r.get("btb") is not None), "cov": sum(1 for r in ok if r.get("cover_chg") is not None),
         "per": sum(1 for r in ok if r.get("per_pct") is not None), "low": sum(1 for r in ok if _profit4(r))}

    def blend(parts):
        tot = wsum = 0.0
        for v, w in parts:
            if v is None:
                continue
            tot += v * w
            wsum += w
        return tot / wsum if wsum else None

    wtot = sum(WEIGHTS.values())
    for r in rows:
        if not r["reliable"]:
            r["score"], r["parts"], r["pdet"] = None, {}, {}
            continue
        m = _margin(r)
        pp = R["per"](r.get("per_pct"))
        pb, pc = R["btb"](r.get("btb")), R["cov"](r.get("cover_chg"))
        # 해석(explain)이 '몇 곳 중 어느 자리라 이 점수'를 적을 재료 — 부분 점수 계산엔 안 쓴다
        r["pdet"] = {"btb": pb, "cov": pc, "per": pp, "n_btb": N["btb"], "n_cov": N["cov"], "n_per": N["per"], "n_low": N["low"]}
        parts = {
            "수주": blend([(pb, 0.5), (pc, 0.5)]),
            "값": (100.0 - pp) if pp is not None else None,
            "여지": R["low"](-m) if _profit4(r) else None,
        }
        r["parts"] = {k: (round(v) if v is not None else None) for k, v in parts.items()}
        # 수주가 없으면 점수 없음. 나머지 부분의 결측은 50(중앙) 대입 — 재정규화하지 않는다(한 항목만으로 점수가 서지 않게)
        if parts["수주"] is None:
            r["score"] = None
            continue
        s = sum((50.0 if parts[k] is None else parts[k]) * WEIGHTS[k] for k in WEIGHTS) / wtot
        s -= RISK_PEN * len(r.get("flags") or [])
        r["score"] = round(max(s, 0), 1)
    return rows


def _half_up(x):
    """화면 표(JS toFixed)와 같은 반올림 — 파이썬 round 는 .5 를 짝수로 보내 표 숫자와 어긋났다(2026-10-20 리뷰)."""
    return int(math.floor(x + 0.5))


def _rank(pct, hi="큰 순", lo="작은 순"):
    """백분위(0~100, 높을수록 위) → '큰 순 상위 n%'(위쪽 절반) 또는 '작은 순 상위 m%'(아래쪽 절반). n · m 은 1 이상."""
    return ("%s 상위 %d%%" % (hi, max(1, _half_up(100 - pct)))) if pct >= 50 else ("%s 상위 %d%%" % (lo, max(1, _half_up(pct))))


# 부분 점수가 높을 때 · 낮을 때 뜻(장점 · 약점 줄)
_GOOD = {"수주": "수주가 매출보다 빨리 쌓인다", "값": "PER 이 자기 과거 대비 싼 편이다",
         "여지": "흑자인데 이익률이 낮은 편(매출이 늘면 오를 수 있는 자리 — 과거 근거 약함)"}
_BAD = {"수주": "수주가 매출보다 빨리 쌓이지 않는다", "값": "PER 이 자기 과거 대비 싸지 않다",
        "여지": "이익률이 이미 높은 편 — 오를 자리가 적다"}


def explain(r):
    """점수 해석(종목명을 누르면 이름 아래 펼친다 — 스펙 3절, 2026-10-20 사용자 요청으로 줄을 나눔).
    [[이름, 내용], …] — 점수 · 수주 · 값 · 여지 · 위험 · 장점 · 약점 (+ 단계 주의). 각 부분은 '몇 곳 중 어느 자리라 몇 점'을 실제 숫자로 적는다.
    점수 줄 산수는 '≈' — 부분은 정수로 반올림해 보이고 점수는 반올림 전 부분으로 셈한다(차이 0.5 안)."""
    if not r.get("reliable"):
        return [["점수", "없음 — " + (r.get("why_not") or "잔고 값을 믿기 어렵다") + ". 순위 밖이다."]]
    P, D = r.get("parts") or {}, r.get("pdet") or {}
    if r.get("score") is None:
        if r.get("backlog_yoy") is None:
            why = "1년 전 잔고가 없어 수주 속도(북투빌 · 배수 변화)를 셀 수 없다"
        elif r.get("cover") is None:            # cover = 잔고 ÷ 4분기 매출 — 매출이 없으면 None
            why = "최근 4분기 매출이 없어 북투빌 · 잔고/연매출 배수를 셀 수 없다"
        else:
            why = "북투빌 · 잔고/연매출 배수 1년 변화를 셀 수 없다"
        return [["점수", "없음 — " + why + "."]]
    flags = r.get("flags") or []

    def f(x):
        return "—" if x is None else "%d" % _half_up(x)
    fp = lambda k: "50" if P.get(k) is None else f(P[k])      # noqa: E731 — 빈 부분은 50 으로 센다
    head = "%s ≈ (수주 %s + 값 %s + 여지 %s) ÷ 3" % (f(r["score"]), fp("수주"), fp("값"), fp("여지"))
    if flags:
        head += " − 위험 %d" % (RISK_PEN * len(flags))
        raw = sum(50.0 if P.get(k) is None else P[k] for k in ("수주", "값", "여지")) / 3 - RISK_PEN * len(flags)
        if raw < 0:
            head += "(0 아래는 0)"
    head += " — 각 부분은 그날 잔고를 믿을 수 있는 회사끼리의 백분위(높을수록 좋다)"

    # 수주 — 북투빌 · 배수 변화 각각의 자리, 그 평균
    btb, cov, cch = r.get("btb"), r.get("cover"), r.get("cover_chg")
    sj = []
    if btb is not None:
        sj.append("1년간 들어온 수주가 매출로 나간 것의 %.1f배(북투빌)%s" % (
            btb, (": %d곳 중 %s" % (D["n_btb"], _rank(D["btb"]))) if D.get("btb") is not None else ""))
    if cch is not None:
        sj.append("잔고가 연매출의 %s, 1년 새 %+.1f년%s" % (
            ("%.1f년치" % cov) if cov is not None else "몇 년치(모름)", cch,
            (": %d곳 중 %s" % (D["n_cov"], _rank(D["cov"], "많이 는 순", "적게 는 순"))) if D.get("cov") is not None else ""))
    l_su = "%s점 — %s" % (f(P.get("수주")), " · ".join(sj) or "수주 속도")
    if D.get("btb") is not None and D.get("cov") is not None:
        l_su += " → 두 자리(백분위 %d · %d)의 평균" % (_half_up(D["btb"]), _half_up(D["cov"]))
    elif sj:
        l_su += " → 한쪽만 있어 그 자리 그대로"

    # 값 — 자기 과거 PER 가운데 지금 자리, 목록 안에서 그 자리를 다시 줄 세움
    pp, per, pmed = r.get("per_pct"), r.get("per"), r.get("per_med")
    if pp is None:
        l_val = "50점(빈칸) — PER 자기 역사가 없다(%s) — 중간으로 셈" % (r.get("per_why") or "순손실 · 이력 짧음 · 원장 없음")
    else:
        now = ("지금 PER %.1f배%s — " % (per, ("(자기 과거 중앙 %.1f배)" % pmed) if pmed else "")) if per and per > 0 else ""
        ab = ", 자기 과거보다 싸다" if pp <= 30 else (", 자기 과거보다 비싸다" if pp >= 70 else "")
        l_val = "%s점 — %s자기 과거 PER 가운데 %d%% 자리(낮을수록 쌈)%s" % (f(P.get("값")), now, _half_up(pp), ab)
        if P.get("값") is not None:
            l_val += " → PER 자기 역사가 있는 %d곳 중 '자기 과거 대비 싼 정도' %s" % (
                D.get("n_per") or 0, _rank(P["값"], "싼 순", "비싼 순"))

    # 여지 — 흑자 회사 중 이익률이 낮은 순
    m4 = _margin(r)
    if r.get("loss4"):
        l_room = "50점(빈칸) — 4분기 합 영업이익 또는 순이익이 적자 — 중간으로 셈(흑자 전환 베팅)"
    elif m4 is None:
        l_room = "50점(빈칸) — 4분기 합 이익률을 모른다 — 중간으로 셈"
    else:
        l_room = "%s점 — 4분기 합 영업이익률 %.1f%%" % (f(P.get("여지")), m4)
        if P.get("여지") is not None:
            l_room += " → 흑자 %d곳 중 이익률 %s(낮을수록 높게 준다 — 과거 낮은 쪽이 조금 나았다, 약함)" % (
                D.get("n_low") or 0, _rank(P["여지"], "낮은 순", "높은 순"))

    l_risk = ("−%d — %s" % (RISK_PEN * len(flags), " / ".join(x.replace(" — ", ": ", 1) for x in flags))) if flags else "0 — 12개월 안 희석(CB · BW · 유상증자 …) · 부실(감사의견 · 관리종목 · 횡령 …) 공시 없음"

    have = sorted(((k, P[k]) for k in ("수주", "값", "여지") if P.get(k) is not None), key=lambda kv: -kv[1])
    good = [k for k, v in have if v >= 60]
    bad = [k for k, v in reversed(have) if v <= 40]
    l_good = " · ".join("%s %s — %s" % (k, f(P[k]), _GOOD[k]) for k in good) or "두드러진 것 없음(60점 넘는 부분 없음)"
    l_bad = [("%s %s — %s" % (k, f(P[k]), _BAD[k])) for k in bad]
    l_bad += ["%s 빈칸(50) — %s" % (k, "PER 자기 역사 없음" if k == "값" else ("4분기 적자" if r.get("loss4") else "이익률 모름"))
              for k in ("값", "여지") if P.get(k) is None]
    l_bad += ["위험 공시 −%d" % (RISK_PEN * len(flags))] if flags else []
    out = [["점수", head], ["수주", l_su], ["값", l_val], ["여지", l_room], ["위험", l_risk],
           ["장점", l_good], ["약점", " · ".join(l_bad) or "없음(40점 아래 부분 없음)"]]
    if r.get("stage") == "반영":
        out.append(["주의", "반영 단계 — " + (r.get("stage_why") or "주가가 수주보다 앞서 갔다")])
    elif r.get("stage") == "둔화":         # 점수는 단계를 안 본다 — 과거에 유일하게 뒤처진 무리라 따로 적는다
        out.append(["주의", "둔화 단계 — 잔고가 줄거나 들어오는 수주가 매출보다 적다(과거에 유일하게 뒤처진 무리). 점수와 따로 본다"])
    return out


def stage(r):
    """단계와 그 이유 한 줄."""
    y, btb = r["backlog_yoy"], r["btb"]
    acc, mgn, yoyr = r["rev_accel"], r["margin_delta"], r["rev_yoy"]
    px, per = r["price_1y"], r["per"]
    if y is None:
        return "관찰", "1년 전 잔고가 없어 비교할 수 없다"
    if y < 0 or (btb is not None and btb < 0.9):
        return "둔화", "잔고가 줄거나, 들어오는 수주가 매출로 나가는 것보다 적다"
    if px is not None and px >= max(50.0, y * 1.5):
        return "반영", "주가가 수주보다 앞서 갔다 (주가 %+.0f%% vs 수주 %+.0f%%)" % (px, y)
    if per and per >= 40:
        return "반영", "PER %.0f배 — 이익에 비해 주가가 이미 높다" % per
    # 매출이 아직 역성장이면 가속이 붙어도 '덜 나빠진' 것이다 (엠앤씨솔루션 -4%). 점화로 보지 않는다.
    if y >= 10 and acc is not None and acc > 0 and (yoyr is None or yoyr > 0) \
            and (mgn is None or mgn >= 0):
        return "점화", "쌓인 수주가 매출 가속·이익률로 넘어오는 중"
    if y >= 15 and (btb is None or btb >= 1.1) and \
            (acc is None or acc <= 0 or (yoyr is not None and yoyr < y / 2)):
        # 주가가 수주 증가의 절반 넘게 이미 올랐으면 '아직'이 아니다 (자이에스앤디 +190% vs +201%)
        if px is None or px < y * 0.5:
            return "잠복", "수주는 쌓이는데 매출·주가는 아직 따라오지 않았다"
        return "관찰", "수주와 주가가 함께 올랐다 (주가 %+.0f%% vs 수주 %+.0f%%) — 상당 부분 반영" % (px, y)
    if y < 10:
        return "관찰", "잔고 증가가 10% 미만이라 선행 신호가 약하다"
    return "관찰", "수주는 늘었지만 매출 전환·주가 괴리 어느 쪽도 뚜렷하지 않다"


def questions(r, peers):
    """생각을 넓히는 질문. 숫자가 말해주지 않는 것을 다음에 확인하게 한다.
    peers 는 같은 업종에서 잔고를 믿을 수 있는 다른 회사들."""
    q = []
    y, btb, cov = r["backlog_yoy"], r["btb"], r["cover"]
    px, dd, mgn, acc = r["price_1y"], r.get("dd52"), r["margin_delta"], r["rev_accel"]
    if cov and cov >= 3 and px is not None and px < 0:
        q.append("연매출 %.1f년치 잔고가 있는데 주가는 1년 %+.0f%%. 시장은 무엇을 의심하나 — "
                 "수주 취소, 저가 수주에 따른 마진, 인도 지연, 운전자본·자금 조달?" % (cov, px))
    if btb and btb >= 2 and (acc is None or acc <= 0):
        q.append("수주가 매출보다 %.1f배 빨리 쌓인다. 매출은 언제부터 붙나 — 공정률·인도 일정, "
                 "그리고 생산능력(CAPA) 증설 공시가 뒤따르는지" % btb)
    if y is not None and y >= 30 and mgn is not None and mgn < 0:
        q.append("잔고는 %+.0f%% 늘었는데 영업이익률은 %+.1f%%p. 물량을 싸게 받은 것인가, "
                 "원가가 오른 것인가 — 수주 단가와 원재료 가격 추이" % (y, mgn))
    if dd is not None and dd <= -30 and y is not None and y >= 20:
        q.append("주가는 52주 고점 대비 %.0f%%인데 잔고는 %+.0f%%. 빠진 이유가 업황인가 "
                 "이 회사만의 문제인가 — 최근 악재 공시와 같은 업종 주가를 같이 볼 것" % (dd, y))
    # 적자 판정은 행의 4분기 합 적자 플래그(loss4 — 영업 또는 순손실)로. 예전엔 r["per"] 로 봤는데 2026-10-14 v2 부터 per 가
    # 풍경(오늘) PER(없으면 None)이라 풍경 없는 흑자 회사까지 '적자' 질문이 붙었다(2026-10-15 리뷰 고침)
    if r.get("loss4") and y is not None and y >= 20:
        q.append("적자인데 잔고는 쌓인다. 잔고 × 목표 이익률로 흑자 전환 시점을 역산해 보자")
    for c in r.get("parties_listed", [])[:2]:
        q.append("거래상대 %s 은(는) 왜 발주를 늘리나? 그 회사의 설비투자·수주 사이클을 따라가면 "
                 "다음 수혜처가 보인다" % c["name"])
    for c in r.get("customer_of", [])[:1]:
        q.append("%s 이(가) 이 회사에 %s 규모를 발주했다. 발주가 느는 쪽은 투자를 늘리는 쪽이다 — "
                 "이 회사 자체의 수요 전망은?" % (c["supplier"], c["amount_txt"]))
    if r["same_as"]:
        q.append("같은 잔고를 %s 도 적는다. 지주사와 자회사 중 어느 쪽이 더 싸게 사는 길인가 — "
                 "지분율과 지주 할인율" % ", ".join(r["same_as"]))
    if peers:
        up = [p for p in peers if (p["backlog_yoy"] or 0) >= 15]
        if len(up) >= 2:
            names = ", ".join(p["name"] for p in up[:3])
            q.append("같은 업종 %s 도 잔고가 늘고 있다. 업종 전체의 사이클인가, 이 회사만의 이야기인가 — "
                     "업종 안에서 반영 갭이 가장 큰 곳은?" % names)
        elif r["backlog_yoy"] and r["backlog_yoy"] >= 20 and not up:
            q.append("같은 업종에서 잔고가 느는 곳이 이 회사뿐이다. 점유율을 빼앗는 것인가, "
                     "특정 고객 한 곳에 기대는 것인가")
    if r["stage"] == "반영":
        q.append("주가가 먼저 갔다. 다음 분기 잔고 증가율이 꺾이면 무엇이 남나 — 컨센서스가 이미 "
                 "무엇을 가정하는지")
    return q[:5]


def reasons(r):
    """사람이 읽는 근거 문장들."""
    out = []
    won = lambda v: ("%.1f조" % (v / 1e12)) if abs(v) >= 1e12 else ("%.0f억" % (v / 1e8))
    if r["backlog_yoy"] is not None:
        s = "수주잔고 1년 새 %+.0f%% (%s" % (r["backlog_yoy"], won(r["backlog"]))
        if r["cover"]:
            s += ", 연매출의 %.1f년치" % r["cover"]
        out.append(s + ")")
    if r["btb"] is not None:
        out.append("북투빌 %.2f — 1년간 들어온 수주가 매출로 나간 것의 %.2f배%s"
                   % (r["btb"], r["btb"], " (잔고가 쌓이는 중)" if r["btb"] > 1 else " (잔고 소진 중)"))
    if r["rev_accel"] is not None:
        s = "매출 증가율 %+.1f%% (직전 분기보다 %+.1f%%p)" % (r["rev_yoy"] or 0, r["rev_accel"])
        if r["margin_delta"] is not None:
            s += ", 영업이익률 %+.1f%%p" % r["margin_delta"]
        out.append(s)
    if r["new_contracts"]:
        tot = sum(c.get("amount") or 0 for c in r["new_contracts"])
        out.append("마지막 정기보고서 이후 수주 공시 %d건, %s%s"
                   % (len(r["new_contracts"]), won(tot),
                      (" — 연매출의 %.0f%%" % r["new_pct"]) if r["new_pct"] else ""))
    if r["price_1y"] is not None and r["backlog_yoy"] is not None:
        # 양쪽 다 300 에서 자른다(gap_of) — 잘린 쪽을 다 적어야 독자가 셈한 값과 맞는다(2026-10-15 리뷰: 주가 +337% 쪽 각주가 빠져 있었다)
        cut = [nm for nm, v in (("잔고 증가율", r["backlog_yoy"]), ("주가 1년", r["price_1y"])) if v > 300]
        out.append("주가 1년 %+.0f%% vs 수주잔고 %+.0f%% → 반영 갭 %+.0f%%p%s"
                   % (r["price_1y"], r["backlog_yoy"], r["gap"],
                      (" (%s은 300%%로 잘라 계산)" % " · ".join(cut)) if cut else ""))
    # 접수일 주가 ÷ 최근 4분기 주당이익. 서버가 per_filed(접수일) · per(오늘, 풍경)를 따로 주면 접수일 쪽을 적는다 —
    # 표의 'PER' 열은 오늘 주가 기준(풍경)이라 문장에 기준을 명시한다(2026-10-14 감사 #14)
    pf = r.get("per_filed") if "per_filed" in r else r.get("per")
    if pf:
        out.append("PER(접수일 주가) %.1f배" % pf if pf > 0 else "최근 4분기 적자")
    for f in r["flags"]:
        out.append("주의: " + f)
    if r["same_as"]:
        out.append("같은 잔고를 적은 회사: %s (지주·자회사 중복)" % ", ".join(r["same_as"]))
    return out
