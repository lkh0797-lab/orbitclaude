"""급등 일지 — 장중 +20% 를 찍은 거래대금 300억 원 이상 종목을 날마다 한 장씩 남기고, 왜 올랐나를 근거로 적는다
(2026-11-04 사용자: "금일 장중 20% 이상 올랐던 이력이 있는 종목 · 거래대금 300억 이상 · 관리종목 같은 부실기업 제외 ·
왜 올랐는지 분석 · 하루하루 단위 기록이 되게 하고 이 기록들이 쌓이는 게 핵심", EXHIBIT 12).

규칙 · 문턱 · 근거 분류는 여기 한 곳(순수 — 네트워크 없음). 수집은 도구/급등일지_수집.py(키움 REST · DART 공시 · 한투 뉴스 제목),
서버는 개인/급등일지/ 파일을 읽어 준다.

- 기준: 키움 통합 시세(KRX+NXT — 기업추적 · Tech 와 같은 관례). 장중 고가 ÷ 기준가 − 1 ≥ HI_MIN, 거래대금(통합) ≥ TV_MIN.
  기준가 = 종가 ÷ (1 + 등락률) — 전일 종가와 같되 권리락 · 분할 날에는 거래소가 조정한 값이다.
- 키움 순위 API 는 '오늘' 단면만 준다 — 지난날은 다시 못 만든다. 그래서 날마다 저장한다(쌓이는 것이 핵심).
- 부실 제외(BAD_*): 관리종목 · 거래정지 · 정리매매 · 투자주의환기종목. 투자주의 · 투자경고 · 투자위험 · 단기과열은 급등에 따라붙는
  시장경보라 빼지 않고 꼬리표로만 단다. ETF · ETN 은 '기업'이 아니라 뺀다(is_company — 키움 코스피 목록에 섞여 온다).
- 왜 올랐나: 공시(DART) · 뉴스 제목(한투) · 테마 동반(키움) · 수급(키움 일별 순매수) · 시장을 근거로 모으고, 정해진 순서로
  '가장 가까운 근거' 하나를 고른다(KIND 우선순위). 근거가 있다는 것이지 그 때문에 올랐다고 증명하는 것은 아니다 — 화면 문구도 그렇게.
- 그 뒤: 다음 거래일부터 1 · 5 · 20 거래일 종가 수익률과 같은 기간 시장(코스피/코스닥) 대비를 날마다 채운다 — 쌓이면 어떤 근거의
  급등이 이어졌나를 볼 수 있다(표본이 작을 때는 숫자만, 판정 없음).
"""
from __future__ import annotations

import re
import statistics

VERSION = 5                   # 2: 신규 상장 · 테마 동반을 그 종목 뺀 다른 종목으로 · 뉴스는 까닭 꼬리표 먼저
#                               3: 수급 = 개인 순매도 · 거래소 공시 뉴스 제외 · 주말 뉴스 · 근거는 그 시간 뉴스 전부로(저장은 12건 + 고른 것)
#                               4: 스팩 제외(build 가 raw 의 상태로 다시 거른다)
#                               5: news_got = 그 시간(전날 15:30 ~ 그날)을 끝까지 덮었나(한투 캐시 꼬리 · 빈 구간, 네이버 끝 쪽) —
#                                  못 덮었으면 '없음'이 아니라 '못 봄' · 그 시간 기사의 옛 이름(alias)도 본다 · 그날 밤 확정 전 칸
#                                  (신용잔고율 0.00 · 외국계 순매수 · 아직 전날 외인비)은 비우고 다음 날 after 가 확정값으로 채운다(fin)
#                                  (2026-12-10 검토)
HI_MIN = 20.0                 # 장중 고가 ÷ 기준가 − 1 (%) 이 이 이상
TV_MIN = 300e8                # 거래대금(통합, 원) 이 이 이상
HORIZONS = (1, 5, 20)         # 그 뒤 거래일
HOLD_MIN = 20.0               # 종가도 +20% 이상이면 '지킴', 아니면 '밀림'
FEW = 20                      # 묶음 표본이 이보다 적으면 '표본 적음'

BAD_STATE = ("관리종목", "거래정지", "정리매매")                       # ka10099 state(파이프 구분)
BAD_AUDIT = ("관리종목", "거래정지", "투자주의환기종목", "정리매매")     # ka10099 auditInfo(감리구분)
WARN_CODE = {"2": "정리매매", "3": "단기과열", "4": "투자위험", "5": "투자경고"}   # ka10099 orderWarning(5 는 스펙 오기 '투자경과')
BAD_WARN = ("정리매매",)
TAG_AUDIT = ("투자주의", "투자경고", "투자위험", "단기과열")

# 공시 종류 — DART report_nm 의 낱말(앞이 먼저). 'noise' 는 근거로 세지 않는다(지분 보고 · IR · 발행 실적 등)
DART_KIND = (
    ("실적", ("영업(잠정)실적", "잠정실적", "매출액또는손익구조", "손익구조30%", "손익구조 30%")),
    ("계약", ("단일판매", "공급계약")),
    ("임상·허가·기술", ("투자판단관련주요경영사항", "임상", "품목허가", "기술이전", "기술도입", "특허")),
    ("인수·합병", ("합병", "분할", "영업양수", "영업양도", "타법인주식및출자증권취득", "공개매수", "주식양수도", "최대주주변경",
                 "최대주주 변경", "경영권")),
    ("주주환원", ("자기주식취득", "자기주식 취득", "자기주식소각", "주식소각", "현금ㆍ현물배당", "현금·현물배당", "기업가치제고", "무상증자")),
    ("자금 조달", ("유상증자", "전환사채", "신주인수권부사채", "교환사채")),
    ("거래소", ("조회공시", "현저한시황변동", "현저한 시황변동", "투자주의", "투자경고", "투자위험", "단기과열", "매매거래정지")),
    ("noise", ("임원ㆍ주요주주", "임원·주요주주", "주식등의대량보유", "기업설명회", "증권발행실적", "투자설명서", "일괄신고",
               "대규모기업집단", "결산실적공시예고", "주주총회소집", "의결권대리행사")),
)
CATALYST = ("실적", "계약", "임상·허가·기술", "인수·합병", "주주환원")     # 공시 중 '올린 근거'로 보는 종류(자금 조달 · 거래소 · 기타는 곁가지)
# 앞선 사건을 거두거나 끝내는 공시 · 지난 공시 정정 · 주식 분할/병합은 낱말이 같아도 '올린 근거'가 아니다 → '기타'
# (검토 2026-11-04: '공급계약해지' → 계약, '주식분할결정' → 인수·합병, '자기주식취득결과보고서' → 주주환원 으로 잘못 갔다)
DART_NOT = ("해지", "취소", "철회", "결과보고", "종료", "담보제공", "주식분할", "주식병합")
DART_AMEND = ("[기재정정]", "[첨부정정]", "[첨부추가]", "[변경등록]")

# 뉴스 제목 — 같은 줄의 목록형 자동 기사(거래량 증가 종목 · 상위 종목 등)는 근거에서 뺀다
NEWS_NOISE = re.compile(r"종목\s*\((코스피|코스닥|KOSPI|KOSDAQ)\)|상위\s*\d*\s*종목|거래량\s*(증가|급증)\s*종목|이 시각|"
                        r"마감 시황|시황\]|개장 시황|코스(?:피|닥)\s?\d{1,2},?\d{3}(?:\.\d+)?|코스(?:피|닥)\s*(?:지수|상승 마감|하락 마감|약보합|강보합)|"
                        r"외국인 순매수 상위|기관 순매수 상위|\[표\]|\[fnRASSI\]|특징 ?업종|업종 동향")
# 지수 수준(코스피 2,600)만 시황으로 본다 — '코스피200 · 코스닥150 편입'은 회사 사건이다(검토 2026-11-04)
NEWS_TAG = (
    ("자금 조달", ("유상증자", "전환사채", "신주인수권", "교환사채", "CB 발행", "BW 발행")),
    ("특징주", ("특징주", "[특징", "강세", "급등", "상한가", "신고가", "주가 ↑", "↑")),
    ("상장", ("신규 상장", "신규상장", "상장 첫날", "상장첫날", "공모가", "따블", "IPO", "코스닥 입성", "증시 입성")),
    ("수주·계약", ("수주", "계약", "공급", "납품")),
    ("실적", ("실적", "영업이익", "흑자", "매출", "어닝")),
    ("인수·합병", ("인수", "합병", "M&A", "지분", "경영권", "매각")),
    ("임상·허가·기술", ("임상", "허가", "승인", "FDA", "특허", "기술이전", "신약", "개발 성공")),
    ("정책·테마", ("정부", "정책", "수혜", "관련주", "테마", "법안", "규제", "美", "블루웨이브", "블루 웨이브", "중간선거", "대선", "관세", "IRA")),
    ("사업·투자", ("MOU", "협약", "출시", "진출", "설립", "공장", "팩토리", "구상", "착공", "증설")),
)
NEWS_TRAP = re.compile(r"신주인수권|인수인|공급망|공급과잉|공급 과잉")    # '인수' · '공급'이 들어가도 그 뜻이 아닌 말 — 꼬리표 붙이기 전에 지운다
# 묶음 기사 — 'A 상한가, B +24.86%, C +17.23%' 처럼 같이 오른 종목을 늘어놓은 제목(까닭은 없고 동반 상승만 알려 준다).
# 이름 + 퍼센트 마디가 서로 다른 이름으로 둘 이상이고 쉼표로 이어져야 한다(한 회사 '매출 +30% 영업이익 +50%' 는 아니다 — 검토 2026-11-04)
NEWS_COMOVE = re.compile(r"([가-힣A-Za-z][가-힣A-Za-z0-9&]+)\s*(?:\(\d{6}\))?\s*(?:상한가|[+＋]\d+(?:\.\d+)?%)")
NEWS_SKIP = ("매출", "영업이익", "순이익", "주가", "거래량", "시총", "목표가")
THEME_RISE = 3.0              # 같은 테마 '다른 종목' 평균 등락률(%) 이 이 이상(2곳 이상일 때)이거나
THEME_COMOVE = 2              # 같은 테마에서 +10% 넘게 오른 다른 종목이 이 이상이면 '테마 동반'
# 테마 자체 등락률은 쓰지 않는다 — 키움 테마는 4~14종목이라 급등한 그 종목 하나가 평균을 끌어올린다(한화솔루션 +25% → 태양광 4종목 +10%)
FLOW_SHARE = 0.10             # 개인 순매도 ÷ 거래대금 ≥ 이것이면 '수급'(= 기관 · 외국인 · 기타법인이 산 몫)
# 키움 ka10086 의 외국인 순매수는 거래소가 수량으로만 주고 그날 밤엔 0 이다(2026-11-04 실측) · '외국계'(frgn)는 외국계 증권사 창구라
# 투자자 갈래(개인 · 기관)와 겹친다 — 그래서 '기관 + 외국계'가 아니라 개인이 판 몫으로 센다(투자자 갈래 순매수의 합은 0).
DISC_PC = frozenset("FGI")    # 한투 뉴스 제공사 F 거래소 공시 · G 코스닥 공시 · I 파생 시장조치(Tech kis_news.DISC_PC) — 급등의 결과 알림이라 뉴스 근거로 안 센다


def num(x):
    """키움 숫자 문자열 → float | None. '+74100' · '-1,234' 는 숫자, '--402313' 은 음수(부호 + 음수 값), '' · '-' 는 None."""
    s = str(x if x is not None else "").replace(",", "").strip()
    if not s:
        return None
    m = re.match(r"^([+-]*)(\d+(?:\.\d+)?)$", s)
    if not m:
        return None
    v = float(m.group(2))
    return -v if "-" in m.group(1) else v


def price(x):
    """가격 칸 — 앞 부호는 전일 대비 방향이라 크기만."""
    v = num(x)
    return abs(v) if v is not None else None


COMPANY_MARKET = {"거래소": "코스피", "코스닥": "코스닥"}   # ka10099 marketName — 코스피 목록(mrkt_tp 0)에도 'ETF' · 'ETN' 이 섞여 온다(2026-11-04 실측)


def market_of(info):
    """회사 주식이면 '코스피' · '코스닥', ETF · ETN 등이면 ''."""
    return COMPANY_MARKET.get(str((info or {}).get("marketName") or ""), "")


def is_company(info):
    return bool(market_of(info))


def is_spac(info):
    """스팩(기업인수목적회사)인가 — 키움 companyClassName 또는 이름에 '스팩'(아이엠스팩1호 · 하나금융29호스팩 …)."""
    info = info or {}
    return "스팩" in str(info.get("companyClassName") or "") or "스팩" in str(info.get("name") or "")


def bad_reason(info):
    """빼는 사유 — 부실(관리종목 · 거래정지 · 정리매매 · 투자주의환기종목)과 스팩(2026-11-04 사용자: "스팩1호 이딴거는 제외해라" —
    사업이 없는 합병용 껍데기라 '왜 올랐나'를 볼 것이 없다). 없으면 ''."""
    info = info or {}
    if is_spac(info):
        return "스팩"
    st = str(info.get("state") or "")
    for w in BAD_STATE:
        if w in st:
            return w
    au = str(info.get("auditInfo") or "")
    for w in BAD_AUDIT:
        if w in au:
            return w
    wn = WARN_CODE.get(str(info.get("orderWarning") or ""), "")
    return wn if wn in BAD_WARN else ""


def restore_info(info):
    """복원(지난날을 나중에 다시 만들 때)에 쓸 종목 상태 — 지금 키움 목록(ka10099)에서 그날 값으로 볼 만한 것만 남긴다.
    거래정지는 뺀다(그날 거래가 있었으니 그날은 아니었다 — 급등 뒤 지정된 것). 시장경보(투자주의 · 경고 · 위험 · 단기과열)는
    날마다 바뀌어 지난날 것을 알 수 없으니 꼬리표로 붙이지 않는다. 관리종목 · 정리매매 · 투자주의환기종목은 남긴다(잘 안 바뀐다)."""
    info = dict(info or {})
    keep = lambda s, ws: "|".join(w for w in ws if w in str(s or ""))                       # noqa: E731
    info["state"] = keep(info.get("state"), ("관리종목", "정리매매"))
    info["auditInfo"] = keep(info.get("auditInfo"), ("관리종목", "투자주의환기종목", "정리매매"))
    info["orderWarning"] = "2" if str(info.get("orderWarning") or "") == "2" else ""          # 2 = 정리매매만
    return info


def tags_of(info):
    """빼지 않는 꼬리표 — 시장경보(투자주의 · 경고 · 위험 · 단기과열) · 스팩 · 우선주."""
    info = info or {}
    out = []
    au = str(info.get("auditInfo") or "")
    out += [w for w in TAG_AUDIT if w in au]
    wn = WARN_CODE.get(str(info.get("orderWarning") or ""), "")
    if wn and wn not in BAD_WARN and wn not in out:
        out.append(wn)
    if "스팩" in str(info.get("companyClassName") or "") or "스팩" in str(info.get("name") or ""):
        out.append("스팩")
    code = str(info.get("code") or "")
    if code and code[-1] != "0":          # 보통주는 끝자리 0, 우선주는 5 · 7 · 9 · K 등(이름 끝 '우'로 보면 보통주를 잘못 짚는다)
        out.append("우선주")
    return out


def day_row(rows, date):
    """ka10086 일별 행(최신 먼저) → 그날 {open, high, low, close, base, chg, hi_chg, lo_chg, tv, flows} | None.
    기준가 = 종가 ÷ (1 + 등락률). 거래대금(amt_mn) 은 백만원 → 원. 수급(indc_tp=1 금액)은 백만원 → 원."""
    r0 = next((r for r in rows or [] if str(r.get("date")) == date), None)
    if not r0:
        return None
    o, h, l, c, fr = (price(r0.get("open_pric")), price(r0.get("high_pric")), price(r0.get("low_pric")),
                      price(r0.get("close_pric")), num(r0.get("flu_rt")))
    if not c or fr is None or not h:
        return None
    base = c / (1 + fr / 100.0)
    pd = num(r0.get("pred_rt"))                           # 전일비(원) — 있으면 기준가 = 종가 − 전일비(등락률 반올림 오차 없음)
    if pd is not None and c - pd > 0 and abs((c / (c - pd) - 1) * 100 - fr) < 0.06:
        base = c - pd
    prev = next((price(r.get("close_pric")) for r in rows if str(r.get("date")) < date), None)
    mn = lambda k: (num(r0.get(k)) * 1e6 if num(r0.get(k)) is not None else None)
    return {"open": o, "high": h, "low": l, "close": c, "base": round(base, 2), "prev": prev,
            "chg": round(fr, 2), "hi_chg": round((h / base - 1) * 100, 2), "lo_chg": round((l / base - 1) * 100, 2) if l else None,
            "fade": round((c / h - 1) * 100, 2), "tv": mn("amt_mn"),
            "flows": {"개인": mn("ind"), "기관": mn("orgn"), "외국계": mn("frgn"), "프로그램": mn("prm")},
            "credit": num(r0.get("crd_remn_rt")), "for_hold": num(r0.get("for_rt"))}


def picked(day, info):
    """선정 — 장중 +HI_MIN% · 거래대금 TV_MIN 이상. 부실이면 (False, 사유)."""
    if not day or day.get("hi_chg") is None or day["hi_chg"] < HI_MIN or (day.get("tv") or 0) < TV_MIN:
        return False, ""
    why = bad_reason(info)
    return (False, why) if why else (True, "")


def dart_kind(title):
    raw = str(title or "").strip()
    t = re.sub(r"\s+", "", raw)
    if any(w in t for w in DART_NOT) or (raw.startswith(DART_AMEND) and not any(w in t for w in ("임원ㆍ주요주주", "주식등의대량보유"))):
        return "기타"
    for kind, words in DART_KIND:
        if any(re.sub(r"\s+", "", w) in t for w in words):
            return kind
    return "기타"


_EDGE = r"[가-힣A-Za-z0-9]"
_JOSA = ("은", "는", "이", "가", "을", "를", "의", "과", "와", "도", "에", "로", "측", "만", "株")


def base_name(name, pref=False):
    """제목에서 찾을 이름 — 괄호 뺌. 우선주면 끝의 '우' · '2우B' · '1우' 를 떼고 보통주 이름으로(한진칼우 → 한진칼)."""
    nm = re.sub(r"\(.*?\)", "", str(name or "")).strip()
    if pref:
        nm = re.sub(r"\d?우[A-Z]?$", "", nm).strip()
    return nm


def name_in(title, nm, longer=()):
    """제목에 그 회사 이름이 '따로' 있나 — 앞뒤가 글자 · 숫자로 이어지면 다른 낱말(대동 ⊂ 대동기어), 뒤에는 조사만 허락.
    longer = 이 이름을 품은 다른 상장사 이름들(SK ⊂ SK하이닉스) — 그 이름의 일부로 나온 자리는 세지 않는다."""
    t = str(title or "")
    if not nm:
        return False
    for m in re.finditer(re.escape(nm), t):
        i, j = m.start(), m.end()
        if i > 0 and re.match(_EDGE, t[i - 1]):
            continue
        if j < len(t) and re.match(_EDGE, t[j]) and not t.startswith(_JOSA, j):
            continue
        if any(t.find(L, max(0, i - len(L)), j + len(L)) != -1 and _covers(t, L, i, j) for L in longer):
            continue
        return True
    return False


def _covers(t, L, i, j):
    """제목 t 의 [i, j) 자리가 더 긴 이름 L 이 나온 자리 안에 들어 있나."""
    k = t.find(L, max(0, j - len(L)))
    while k != -1 and k <= i:
        if k + len(L) >= j:
            return True
        k = t.find(L, k + 1)
    return False


def news_ok(title, name, longer=(), pref=False):
    """근거로 쓸 뉴스 제목인가 — 목록형 자동 기사는 뺀다. 회사 이름이 제목에 '따로' 있어야 한다(name_in)."""
    t = str(title or "")
    if not t or NEWS_NOISE.search(t):
        return False
    return name_in(t, base_name(name, pref), longer)


def is_disc(row):
    """한투 뉴스 가운데 거래소 · 코스닥 공시 · 파생 시장조치(제공사 F · G · I) 인가 — 급등 뒤 알림(가격제한폭 확대 · 풍문 해명 등)이라 근거가 아니다."""
    return str((row or {}).get("pc") or "") in DISC_PC


def news_tags(title):
    """제목 꼬리표 — NEWS_TAG 순서(함정 낱말은 지우고 본다, '해지'가 든 제목엔 수주·계약을 달지 않는다).
    서로 다른 이름 + 퍼센트(또는 상한가) 마디가 쉼표로 둘 이상 늘어선 묶음 기사면 끝에 '동반'."""
    t = str(title or "")
    clean = NEWS_TRAP.sub("", t)
    out = [k for k, ws in NEWS_TAG if any(w in (t if k == "자금 조달" else clean) for w in ws)]
    if "해지" in t and "수주·계약" in out:
        out.remove("수주·계약")
    names = {m.group(1) for m in NEWS_COMOVE.finditer(t) if m.group(1) not in NEWS_SKIP}
    if len(names) >= 2 and ("," in t or "，" in t):
        out.append("동반")
    return out


def theme_strength(themes, code):
    """테마 동반 — 그 종목을 뺀 같은 테마 다른 종목들로 센다(키움 테마는 작아서 그 종목이 테마 등락률을 끌어올린다).
    {nm, cd, flu_rt(테마 전체), others(다른 종목 평균), n_others, rising, n, comove: [다른 종목 +10%↑], strong} | None.
    구성 종목(members)을 못 받은 테마는 others 가 없어 동반으로 치지 않는다."""
    best = None
    for t in themes or []:
        mem = [m for m in (t.get("members") or []) if m.get("code") != code and m.get("flu_rt") is not None]
        others = round(sum(m["flu_rt"] for m in mem) / len(mem), 2) if mem else None
        mates = [m for m in mem if m["flu_rt"] >= 10]
        cand = {"nm": t.get("nm"), "cd": t.get("cd"), "flu_rt": t.get("flu_rt"), "others": others, "n_others": len(mem),
                "rising": t.get("rising"), "n": t.get("n"), "comove": sorted(mates, key=lambda m: -m["flu_rt"])[:6], "n_comove": len(mates)}
        cand["strong"] = bool(mem) and ((len(mem) >= 2 and others >= THEME_RISE) or len(mates) >= THEME_COMOVE)
        key = (cand["strong"], others if others is not None else -999)
        if best is None or key > (best["strong"], best["others"] if best["others"] is not None else -999):
            best = cand
    return best


def _reason(tags):
    """뉴스 꼬리표 가운데 '까닭' 하나 — 특징주 · 동반은 까닭이 아니다(기사 갈래 · 같이 오른 종목 목록)."""
    return next((t for t in tags or [] if t not in ("특징주", "동반", "자금 조달")), None)


def why(item):
    """근거 모음 → {main, tags, line}. 순서: 신규 상장 → 공시(올린 종류) → 뉴스(까닭 꼬리표 있는 제목 → 특징주 → 그 밖) →
    테마 동반 → 수급 → 미상. 공시 · 뉴스는 그날과 전날(장 마감 뒤 공시 · 밤사이 기사) 것만 수집기가 넘긴다.
    근거가 있다는 것이지 그 때문에 올랐다는 증명이 아니다."""
    tags, line = [], ""
    dart = [d for d in item.get("dart") or [] if d.get("kind") not in ("noise",)]
    cat = [d for d in dart if d.get("kind") in CATALYST]
    news = [n for n in item.get("news") or [] if n.get("ok")]
    th = item.get("theme") or None
    fl = item.get("flows") or {}
    tv = item.get("flow_tv") or item.get("tv") or 0                # flow_tv = 네이버 길 기록에 키움 통합 수급을 채웠을 때의 통합 거래대금
    sold = -fl["개인"] if fl.get("개인") is not None else None       # 개인이 판 몫 = 기관 · 외국인 · 기타법인이 산 몫
    if item.get("new_listing"):
        tags.append("상장")
    if cat:
        tags.append("공시")
    if news:
        tags.append("뉴스")
    if th and th.get("strong"):
        tags.append("테마")
    if tv and sold is not None and sold >= FLOW_SHARE * tv:
        tags.append("수급")
    rs = [n for n in news if _reason(n.get("tags"))]
    co = [n for n in news if "동반" in (n.get("tags") or [])]
    ft = [n for n in news if "특징주" in (n.get("tags") or [])]
    if item.get("new_listing"):
        main = "신규 상장"
        line = "상장 첫날 — 기준가 %s원(공모가 · 분할 재상장이면 평가가격)" % ("{:,.0f}".format(item["base"]) if item.get("base") else "—")
    elif cat:
        d = cat[0]
        main, line = "공시 · " + d["kind"], "%s %s" % (d.get("date", "")[4:6] + "-" + d.get("date", "")[6:8] if d.get("date") else "", d.get("title", ""))
    elif rs:
        n = rs[0]
        main, line = "뉴스 · " + _reason(n["tags"]), n.get("title", "")
    elif th and th.get("strong"):                 # 이름 붙은 테마 동반이 까닭 없는 묶음 기사 · 특징주보다 가깝다(2026-11-04 첫날 한화솔루션)
        main = "테마 동반"
        line = "%s — 다른 %d종목 평균 %+.1f%% · +10%%↑ %d곳" % (th.get("nm"), th.get("n_others") or 0, th.get("others") or 0,
                                                          th.get("n_comove", len(th.get("comove") or [])))
    elif co:
        main, line = "뉴스 · 동반 상승", co[0].get("title", "")
    elif ft:
        main, line = "뉴스 · 특징주", ft[0].get("title", "")
    elif news:
        main, line = "뉴스", news[0].get("title", "")
    elif "수급" in tags:
        main, line = "수급", "개인 순매도 %.0f억(거래대금의 %.0f%%) — 기관 · 외국인 · 기타법인이 산 몫" % (sold / 1e8, sold / tv * 100)
    else:
        main = "근거 미상"
        line = "그날 · 전날 회사 공시와 회사 이름이 든 뉴스 제목이 없고 테마 동반도 약하다"
        if dart:
            line = "올린 종류가 아닌 공시만 — " + dart[0].get("title", "")
        miss = [k for k, f in (("공시", "dart_got"), ("뉴스", "news_got")) if item.get(f) is False]
        skip = [k for k, f in (("공시", "dart_got"), ("뉴스", "news_got")) if f in item and item[f] is None]   # --no-dart · --no-news 로 만든 기록
        if miss:                                   # 못 받은 자료가 있으면 '없다'고 쓰지 않는다
            line = "%s 를 받지 못했다 — 근거가 없었던 것이 아니라 다 보지 못한 것일 수 있다" % " · ".join(miss)
        elif skip:
            line = "%s 를 받지 않고 만든 기록 — 근거가 없었던 것이 아니라 보지 않은 것이다" % " · ".join(skip)
    return {"main": main, "tags": tags, "line": line.strip()}


def group_of(item):
    """종가까지 +HOLD_MIN% 지킴 / 장중만 찍고 밀림."""
    return "지킴" if (item.get("chg") or 0) >= HOLD_MIN else "밀림"


def after(bars, date, idx=None):
    """그 뒤 — bars = [(YYYYMMDD, 종가, 고가, 저가)] 오름차순(수정 주가), idx = {날짜: 지수 종가}.
    {c0, r1, r5, r20, x1, x5, x20, gap1, max5, min5, n} — 아직 오지 않은 날은 없음. c0 = 그날 종가(같은 수정 계열)."""
    bars = sorted(b for b in bars or [] if b and b[1])
    i0 = next((i for i, b in enumerate(bars) if b[0] == date), None)
    if i0 is None:
        return None
    c0 = bars[i0][1]
    out = {"c0": c0, "n": len(bars) - 1 - i0}
    for k in HORIZONS:
        if i0 + k < len(bars):
            out["r%d" % k] = round((bars[i0 + k][1] / c0 - 1) * 100, 2)
            if idx:
                a, b = idx.get(bars[i0][0]), idx.get(bars[i0 + k][0])
                if a and b:
                    out["x%d" % k] = round(out["r%d" % k] - (b / a - 1) * 100, 2)
    nxt = bars[i0 + 1:i0 + 6]
    if nxt:
        out["max5"] = round((max(b[2] or b[1] for b in nxt) / c0 - 1) * 100, 2)
        out["min5"] = round((min(b[3] or b[1] for b in nxt) / c0 - 1) * 100, 2)
    return out


def done(item):
    a = item.get("after") or {}
    return all(("r%d" % k) in a for k in HORIZONS)


def _stat(xs):
    xs = [x for x in xs if x is not None]
    if not xs:
        return {"n": 0}
    return {"n": len(xs), "mean": round(sum(xs) / len(xs), 2), "med": round(statistics.median(xs), 2),
            "up": round(sum(1 for x in xs if x > 0) / len(xs) * 100, 1)}


def stats(items):
    """쌓인 기록 요약 — 묶음(전체 · 지킴/밀림 · 주된 근거 · 시장)마다 그 뒤 1 · 5 · 20 거래일 수익률과 시장 대비(평균 · 중앙 · 오른 비율 · n).
    판정은 하지 않는다 — n 이 FEW 보다 작으면 few 표시."""
    def block(rows):
        b = {"n": len(rows)}
        for k in HORIZONS:
            b["r%d" % k] = _stat([(r.get("after") or {}).get("r%d" % k) for r in rows])
            b["x%d" % k] = _stat([(r.get("after") or {}).get("x%d" % k) for r in rows])
            b["few%d" % k] = b["r%d" % k]["n"] < FEW               # 기간마다 — 20일 칸은 1일 칸보다 늦게 찬다
        b["few"] = b["few%d" % HORIZONS[0]]
        return b
    out = {"all": block(items), "group": {}, "main": {}, "market": {}}
    for key, f in (("group", group_of), ("main", lambda r: str((r.get("why") or {}).get("main") or "").split(" · ")[0]),
                   ("market", lambda r: r.get("market") or "")):
        seen = {}
        for r in items:
            seen.setdefault(f(r), []).append(r)
        out[key] = {k: block(v) for k, v in sorted(seen.items(), key=lambda kv: -len(kv[1])) if k}
    themes, names = {}, {}
    for r in items:
        t = (r.get("theme") or {})
        if t.get("strong") and t.get("nm"):
            themes[t["nm"]] = themes.get(t["nm"], 0) + 1
        names[(r.get("code"), r.get("name"))] = names.get((r.get("code"), r.get("name")), 0) + 1
    out["themes"] = sorted(([k, v] for k, v in themes.items()), key=lambda kv: -kv[1])[:15]
    out["repeat"] = sorted(([c, n, v] for (c, n), v in names.items() if v >= 2), key=lambda x: -x[2])[:20]
    return out


def headline(date, items, excluded):
    keep = sum(1 for r in items if group_of(r) == "지킴")
    return ("%s-%s 장중 +%d%% 넘게 오른 거래대금 %d억 원 이상 %d곳 — 종가까지 +%d%% 지킨 곳 %d · 밀린 곳 %d%s"
            % (date[4:6], date[6:8], HI_MIN, TV_MIN / 1e8, len(items), HOLD_MIN, keep, len(items) - keep,
               (" · 뺀 곳 %d(부실 · 스팩)" % len(excluded)) if excluded else ""))
