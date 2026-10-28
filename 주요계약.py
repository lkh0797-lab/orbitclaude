# -*- coding: utf-8 -*-
"""경영상의 주요계약 — 사업의 내용 '주요계약' 블록(과 상세표의 '…주요계약(상세)')의 계약 줄을 읽고(fact_contract) 앞선 보고서와 견준다(changes).

보고서사실.py 가 함수 안에서 불러 쓴다 — 칸 풀기 · 금액 · 등급 · 비교 짝 잣대는 그 모듈 것을 그대로 쓴다. 읽기(fact_contract)를 바꾸면
보고서사실.READ_V(보고서마다 다시 읽기), 견주기(changes)를 바꾸면 CON_V(규칙 지문 → 변화 다시 계산)를 올리고 RULES_LOG · rules_hash 의 'contract' 글을 함께 고친다.

원문은 칸 = 한 줄 · 병합 칸은 빠지고 · 칸 안 줄바꿈도 빈 줄이라 빈 줄을 믿지 않는다 — 표는 머리 칸 이름으로 열 꼴을 정하고 체결일 칸을 행 닻으로,
표 밖은 '이름표 : 값' 상세 블록으로 읽는다. 설계 · 함정: docs/superpowers/specs/2026-10-28-report-facts-design.md §8.
"""
import datetime
import difflib
import math
import re
import unicodedata

from 보고서사실 import (numcell, head_level, lines_of, cells, UNIT_RE, months_between, _month_add, _item, fmt_won, grade_size,
                    TH, MAX_GAP, DEAL_MAX, DEAL_BACK)

LETTERS = "가나다라마바사아자차카타파하"
MARKER_RE = re.compile(r"^\s*(?:[IVXⅠ-Ⅻ]+\s*\.|\d{1,2}\s*-\s*\d{1,2}\s*[.)]|\d{1,2}\s*[.)]|\(\s*\d{1,2}\s*\)|[" + LETTERS + r"]\s*\.|[" + LETTERS + r"]\s*\)"
                       r"|\(\s*[" + LETTERS + r"]\s*\)|[①-⑳]|\[\s*계약\s*\d+\s*\]|■|□|○|◆|◇|▶|※|[-•·])\s*")
CON_SUB = re.compile(r"^(?:경영상(?:의)?주요계약|비경상적(?:인)?(?:주요|중요)계약|주요계약(?!및연구)|중요계약(?!및연구))")
CON_PARENT = re.compile(r"주요계약및연구개발")
CON_END = re.compile(r"^(?:연구개발(?:활동|담당|비용|실적|조직|$)|연구개발활동|기타참고사항)")
SEC_WORDS = re.compile(r"^(?:\(제조서비스업\)|\(금융업\))?(?:사업의개요|주요제품|원재료|생산|매출|수주|위험관리|파생|연구개발|기타참고|기타투자|투자의사결정|시장위험|"
                       r"경영상의주요계약|주요계약|지적재산|환경|품질|영업|판매|부문별|재무|사업부문)")


def _wf(s):
    return re.sub(r"\s+", "", s or "")


def _strip_marker(s):
    return MARKER_RE.sub("", s or "", count=1)


def _joined(L, i, n=6):
    """머리글 줄 i + 칸 안에서 끊긴 짧은 토막들('가. 경' / '영' / '상' / '의 주요계약', 한화에어로스페이스 2021-12)을 띄어쓰기 없이 잇는다."""
    s = L[i] or ""
    j = i + 1
    while j < len(L) and j - i <= n and L[j] and len(L[j].strip()) <= 3:
        s += L[j]
        j += 1
    if len(_wf(_strip_marker(L[i]))) <= 3 and j < len(L) and L[j]:
        s += L[j]
    return _wf(s)


def _headish(ln):
    """머리글 꼴 줄 — 머리 표시로 시작(본문에 붙은 머리 '가. 경영상의 주요계약 등공시서류…' 도)."""
    return bool(ln) and bool(MARKER_RE.match(ln)) and not re.match(r"^\s*[-•·※]", ln)


def _sec_no(ln):
    m = re.match(r"^\s*(\d{1,2})\s*\.", ln or "")
    return int(m.group(1)) if m else None


def con_blocks(L):
    """주요계약 블록들 [(a, b)] — 하위 머리('가. 경영상의 주요계약' · '1) 경영상의 주요계약' · '가. 주요 계약' · '가. 비경상적 주요 계약' ·
    옛 '9. 경영상의 주요계약 등')에서, 없으면 '6. 주요계약 및 연구개발활동' 에서 시작해 연구개발 머리 · 다음 큰 머리 · 기타 참고사항에서 끝."""
    out = []
    i = 0
    n = len(L)
    while i < n:
        ln = L[i]
        if not ln or not _headish(ln):
            i += 1
            continue
        jt = _strip_marker(_joined(L, i))
        if re.search(r"참고|참조|바랍니다|기재하였|기재하고", jt[:120]):
            i += 1                                       # '…- 6. 주요계약 및 연구개발활동- 6-1 주요 계약을 참고하시기 바랍니다.'(SK 파생거래 절) — 머리가 아니라 참조 문장
            continue
        parent = bool(CON_PARENT.search(jt[:40]))
        sub = bool(CON_SUB.match(jt))
        if not (parent or sub):
            i += 1
            continue
        if parent:                                       # 상위 머리 — 바로 아래(30줄 안)에 하위 머리가 있으면 그것부터
            nxt = next((k for k in range(i + 1, min(n, i + 30)) if L[k] and _headish(L[k]) and CON_SUB.match(_strip_marker(_joined(L, k)))), None)
            if nxt is not None:
                i = nxt
                continue
        P = _sec_no(ln) if (_sec_no(ln) and (parent or head_level(ln) == 1)) else None
        if P is None:
            for k in range(i - 1, max(-1, i - 400), -1):
                if L[k] and head_level(L[k]) == 1 and _sec_no(L[k]):
                    P = _sec_no(L[k])
                    break
                if L[k] and head_level(L[k]) == 0:
                    break
        b = n
        for k in range(i + 1, min(n, i + 2500)):
            lk = L[k]
            if not lk:
                continue
            if head_level(lk) == 0:
                b = k
                break
            if _headish(lk):
                jt2 = _strip_marker(_joined(L, k))
                if CON_END.match(jt2) or re.match(r"^\d{1,2}-\d{1,2}\)?연구", _wf(lk)):
                    b = k
                    break
                no = _sec_no(lk)
                if no and P and no > P and head_level(lk) == 1 and (_con_col(lk) if len(lk) <= 40 else None) is None and SEC_WORDS.match(jt2):
                    b = k                                     # 다음 사업의 내용 소제목('7. 기타 참고사항') — 상세 블록 이름표('8. 회계처리방법' · '11. 기타사항')는 아니다
                    break
            elif re.search(r"연구개발\s*(?:활동|담당\s*조직)", lk) and len(lk) < 80 and re.match(r"^\s*(?:\d|[" + LETTERS + r"])", lk):
                b = k
                break
        out.append((i, b))
        i = b if b > i else i + 1
    return out


# ── 머리 칸 → 열 꼴 ─────────────────────────────────────────────────────────────────────────────
def _con_col(c):
    """주요계약 표 · 이름표 칸의 꼴 — item · party · entity · gubun · cat · region · date · dateper · end · total · recv · stage · content · note ·
    ignore · mark(각주 칸). 모르면 None."""
    if re.fullmatch(r"\s*(?:\(\s*주\s*\d*(?:\s*,\s*\d+)*\s*\)|주\s*\d+\s*\)|\(?\s*\*+\s*\d*\s*\)?)\s*", c or ""):
        return "mark"                                     # 머리 칸 뒤 각주 칸 '(주1)' · '주2)' · '(*)'(알테오젠 — 이것에서 머리가 끊기면 뒤 열이 밀린다)
    u = _wf(_strip_marker(c or ""))
    u = re.sub(r"\(?\*+\d*\)?|\(?주\d+(?:,\d+)*\)?|주\d+\)", "", u)
    if not u or len(u) > 40:
        return None
    if re.fullmatch(r"\(?주\)?|\(\*+\)", c.strip()):
        return "mark"
    b = u
    if re.fullmatch(r"No\.?|번호|순번", b):
        return "ignore"
    if re.search(r"대금수수방법|수수\(?지급\)?방법|지급방법|회계처리방법|계약당시진행단계|대금지급|계약조건|대상기술", b):
        return "ignore"
    if re.search(r"주당|액면|주식수|만기일|이자율|금리", b):
        return "ignore"                                   # '신주의 주당발행금액 36,000원' 은 계약 금액이 아니다(SK디스커버리 주주간계약)
    if re.search(r"계약체결시기및계약기간|계약체결시기또는계약(?:의)?기간|계약체결일및기간|계약일\(기간\)|계약체결시기및기간", b):
        return "dateper"
    if re.fullmatch(r"(?:최초)?계약(?:체결)?(?:일|일자|시기|시점)(?:\(.*\))?|체결(?:일|시기|일자)|계약일자\(체결or발효\)|의사결정시점|계약시점|매매계약일|계약체결", b):
        return "date"
    if re.fullmatch(r"계약(?:종료|만료)(?:일|시기|일자)?|종료(?:일|시기)", b):
        return "end"
    if re.fullmatch(r"계약기간|기간|계약(?:의)?기간|사업기간|펀드기간", b):
        return "dateper"
    if re.fullmatch(r"총계약(?:금액?|규모|총액)?(?:\(.*\))?", b):
        return "total"                                    # 칸 안에서 끊긴 '총' / '계약금' — 수취 칸이 아니다(올릭스)
    if re.search(r"수취금액|총수취금액|수취/지급금액|지급금액|선급금|UpfrontPayment|계약금$|수령금액|유입\s*금액", b):
        return "recv"
    if re.search(r"총계약금액|계약총액|계약금액|계약규모|총계약규모|^금액|출자금액|약정금액|기술료|총계약금|MilestonePayments|발행금액|거래금액|매매금액|"
                 r"인수금액|양도가액|양수가액|처분금액|취득금액|투자금액|매매대금|계약금총액", b):
        return "total"
    if re.search(r"진행단계|개발단계|진행경과|개발진행경과|진행상황", b):
        return "stage"
    if re.fullmatch(r"계약(?:의)?상대방|상대방|거래처|거래선|거래상대방|계약처|대상기관명|계약당사자.*|계약상대|계약상대방및.*|투자자|인수인|인수자|양수인|양수자|상대회사|계약자", b):
        return "party"
    if re.fullmatch(r"해당법인|해당회사|당사측당사자|회사명|계약주체|법인명|사업회사", b):
        return "entity"
    if b == "구분":
        return "gubun"
    if re.fullmatch(r"품목|품목명|계약품목|제품명|계약명|계약대상|관련기술|게임명|품명|제품|대상제품|대상품목|펀드명|계약의명칭|계약명칭", b):
        return "item"
    if re.fullmatch(r"계약의종류|계약유형|계약종류및목적|제품유형|질환분야|계약형태|유형|계약구분|계약종류", b):
        return "cat"
    if re.fullmatch(r"대상지역|계약지역|지역|판매지역", b):
        return "region"
    if re.search(r"계약(?:의)?(?:목적|내용|개요)|^목적$|^내용$|주요계약내용|계약상의주요내용|상세내용|계약의목적및내용", b):
        return "content"
    if re.fullmatch(r"비고|기타|기타사항|비고\(.*\)", b):
        return "note"
    return None


MONEY_ROLES = ("total", "recv")
TEXT_ROLES = ("item", "party", "entity", "gubun", "cat", "region", "content", "note", "stage", "ignore")


# ── 날짜 ────────────────────────────────────────────────────────────────────────────────────────
# 하나의 날짜 토막: '2019.11.29' · '2012.01.31.' · '2024.7.30' · '2018. 12. 18.' · '2025-05-22' · '2016년 05월 19일' · '2024년 10월' · '2016.03' · '2020.12.'
# · "'23.03" · '84.01.16' · '2019년 1분기'. 정밀도(day · month · quarter)를 함께 낸다.
D_DAY = re.compile(r"(?<!\d)((?:19|20)\d{2})\s*[.\-/년]\s*(\d{1,2})\s*[.\-/월]\s*(\d{1,2})(?!\d)\s*일?")
D_MON = re.compile(r"(?<!\d)((?:19|20)\d{2})\s*(?:[.\-/]\s*|년\s*)(\d{1,2})(?!\d)(?!\s*[.\-/]\s*\d)\s*월?")
D_YY = re.compile(r"(?<![\d.])'?(\d{2})\s*[.\-]\s*(\d{1,2})(?:\s*[.\-]\s*(\d{1,2}))?(?![\d.])")
D_QTR = re.compile(r"(?<!\d)((?:19|20)\d{2})\s*년\s*([1-4])\s*분기")
D0_LABEL = re.compile(r"최초\s*계약(?:\s*체결)?\s*(?:일|일자|시기|시점)?\s*[:：]|(?<!변경)(?<!변경\s)(?:최초\s*)?계약\s*체결\s*(?:일|일자|시기|시점)?\s*[:：]?|매매\s*계약\s*일\s*[:：]?|(?<!변경)계약\s*일\s*[:：]|체결\s*일\s*[:：]|"
                       r"의사결정\s*시점\s*[:：]?|계약\s*체결\s*[:：]")
AMEND_RE = re.compile(r"변경\s*계약|계약\s*연장|연장\s*계약|지위\s*승계|재체결|갱신|자동\s*연장")


def _date_tok(s, year=None):
    """문자열 맨 앞 쪽의 첫 날짜 → ('YYYY-MM-DD' | 'YYYY-MM' | 'YYYY-Qn', 정밀도) 또는 (None, None). 날짜가 아닌 글자 사이의 것은 안 읽는다."""
    t = s or ""
    best = None
    for rx, kind in ((D_DAY, "d"), (D_QTR, "q"), (D_MON, "m")):
        m = rx.search(t)
        if m and (best is None or m.start() < best[0].start()):
            best = (m, kind)
    m2 = D_YY.search(t)
    if m2 and (best is None or m2.start() < best[0].start()):
        yy, mm, dd = int(m2.group(1)), int(m2.group(2)), m2.group(3)
        if 1 <= mm <= 12 and (dd is None or 1 <= int(dd) <= 31) and (t.strip().startswith("'") or dd is not None):
            y = (1900 + yy) if yy >= 80 else (2000 + yy)
            return ("%04d-%02d-%02d" % (y, mm, int(dd)), "d") if dd else ("%04d-%02d" % (y, mm), "m")
    if not best:
        return None, None
    m, kind = best
    y, mo = int(m.group(1)), int(m.group(2))
    if kind == "q":
        return "%04d-Q%d" % (y, mo), "q"
    if not 1 <= mo <= 12:
        return None, None
    if kind == "d":
        d = int(m.group(3))
        if not 1 <= d <= 31:
            return None, None
        return "%04d-%02d-%02d" % (y, mo, d), "d"
    return "%04d-%02d" % (y, mo), "m"


def d0_of(cell, label_only=False):
    """계약체결일 칸 · 글 → 첫 체결일(d0). 칸이 날짜로 시작하면 그 날짜(뒤의 '(변경계약 체결일2021.3.23)' · '2022.04.05,…' 은 변경),
    '계약체결일 : 2025.11.03' 같은 이름표가 있으면 그 뒤 날짜. 정밀도와 함께 → (d0, 정밀도) 또는 (None, None)."""
    t = re.sub(r"\(?\*+\d*\)?|\(?주\d+(?:,\d+)*\)?|주\d+\)", " ", cell or "")
    t = re.sub(r"(?<=\d)(?=(?:19|20)\d\d[.년])", " ", t)             # '2018.07.262018.11.05' — 붙은 날짜 가르기
    m = D0_LABEL.search(t)
    if m:
        d, p = _date_tok(t[m.end():m.end() + 24])
        if d:
            return d, p
    if label_only:
        return None, None
    s = t.strip().lstrip("-•·□■○ ").strip()
    if not re.match(r"^'?\d", s):
        return None, None
    d, p = _date_tok(s[:24])
    if not d:
        return None, None
    if re.match(r"^'?[\d.\-/년월일\s]+(?:부터|[~∼])", s):
        return d, p                                          # '2017년 5월 17일부터 10년간' · '2016년 05월 19일부터 Royalty term expiration 까지' — 첫 날짜 바로 뒤의 '~' 만
        #                                                      ('2025년 06월 09일 PF 리파이낸싱 금융약정(2025.06.16~…) 체결에 따라' 는 주석 글, SK멀티유틸리티)
    s = re.split(r"계약\s*(?:종료|만료|기간)|(?:종료|만료)\s*(?:일|시점|시기)\s*[:：]", s)[0]   # '2022.03.07계약종료일 : 영구' — 이어 붙은 종료일 이름표
    rest = re.sub(r"\(.*?\)|[\d.\-/년월일분기,\s'*]", "", s)
    rest = re.sub(r"까지|이후|현재|최초|계약|체결|변경|연장|갱신|발효|효력|기준|예정|간|내|중|경|초|말|및|등|기|상", "", rest)
    if len(rest) > 2:
        return None, None                                     # 날짜로 시작하는 글('2023년 10월 WHO 허가 승인') — 체결일 칸이 아니다
    return d, p


def _endish(c):
    """계약종료일 칸 꼴 — 날짜 · '-' · '영구' · '제품 출시 후 10년' · '로열티 기간 만료일' · 'Royalty term expiration' · '특허만료일' …"""
    u = (c or "").strip()
    if not u or len(u) > 90:
        return False
    if u in ("-", "−", "–", "—") or _date_tok(u)[0]:
        return True
    return bool(re.search(r"영구|만료|종료|출시|까지|후\s*\d|년|특허|로열티|royalty|expir|term|해당\s*없|미정|자동\s*연장|계약\s*기간|시점|체결일로부터|완료\s*시|"
                          r"시\s*$|종결|만기|소멸|존속|유효|합의|계속|\(주\d*\)|^\(?주\)?$", u, re.I))


# ── 금액 ────────────────────────────────────────────────────────────────────────────────────────
FX_GRADE = {"USD": 1400.0, "EUR": 1500.0, "JPY": 9.3, "CNY": 195.0, "GBP": 1800.0, "CHF": 1600.0, "HKD": 180.0, "SGD": 1050.0, "AUD": 920.0, "CAD": 1020.0}
CUR_TOK = (r"US\s*\$|U\$|USD|＄|\$|EUR|€|JPY|¥|CNY|RMB|GBP|£|CHF|HKD|HK\$|SGD|AUD|CAD")
CUR_NORM = {"US$": "USD", "U$": "USD", "USD": "USD", "＄": "USD", "$": "USD", "달러": "USD", "불": "USD", "EUR": "EUR", "€": "EUR", "유로": "EUR",
            "JPY": "JPY", "¥": "JPY", "엔": "JPY", "엔화": "JPY", "CNY": "CNY", "RMB": "CNY", "위안": "CNY", "GBP": "GBP", "£": "GBP", "파운드": "GBP",
            "CHF": "CHF", "HKD": "HKD", "HK$": "HKD", "SGD": "SGD", "AUD": "AUD", "CAD": "CAD"}
SCALE_W = (("조", 1e12), ("억", 1e8), ("천만", 1e7), ("백만", 1e6), ("십만", 1e5), ("만", 1e4), ("천", 1e3))
SCALE_E = (("billion", 1e9), ("bn", 1e9), ("b", 1e9), ("million", 1e6), ("mil", 1e6), ("mn", 1e6), ("mm", 1e6), ("m", 1e6), ("k", 1e3))
UNDISC = re.compile(r"비\s*공\s*개|미\s*공\s*개|공개\s*하지|공개\s*유보|공시\s*유보|합의\s*하에|비밀\s*유지|영업\s*(?:비밀|기밀)|대외비|기재\s*(?:를\s*)?생략|기재\s*하지\s*않|^\(?NA\)?$|^\(?미정\)?$|^\(?주\)$|"
                     r"^\(?\*+\d*\)?$|^\(?주\s*\d+\)?$|^-?\s*주\d+\)$")
NOT_MONEY = re.compile(r"계약서에\s*의함|척당|주당|\d\s*주(?![가-힣])|%|bp|지분율")


def _cur(tok):
    t = (tok or "").replace(" ", "")
    return CUR_NORM.get(t.upper(), CUR_NORM.get(t, "USD"))


def unit_ctx(unit_line, header_cell=""):
    """단위 줄 · 머리 칸('계약금액(천원)' · '해외(US$ mil.)') → {'KRW': 배수, 'USD': 배수, …}."""
    out = {}
    for src in (header_cell or "", unit_line or ""):
        m = UNIT_RE.search(src)
        body = m.group(1) if m else src
        hm = re.search(r"\(([^)]*(?:원|\$|USD|달러|엔|EUR|mil)[^)]*)\)", src)
        if not m and hm:
            body = hm.group(1)
        for part in re.split(r"(?<!\d)[,，]|[,，](?!\d)|/", body):   # 숫자 속 쉼표('1,000 USD')는 가르지 않는다
            p = part.replace(" ", "")
            if not p:
                continue
            sc = 1.0
            nm = re.search(r"(?<![\d.])(\d{1,3}(?:,\d{3})+|\d{2,})(?=(?:원|USD|US\$|\$|달러|EUR|유로|엔|JPY|위안|CNY|불))", p, re.I)
            if nm:
                sc = float(nm.group(1).replace(",", ""))   # '(단위 : 1,000 USD)'(유바이오로직스)
            else:
                for k, v in SCALE_W:
                    if k in p:                                # 'USD : 백만불'(이수화학) — 배수 말이 통화 말 뒤에 와도
                        sc = v
                        break
            em = re.search(r"(mil(?:lion)?\.?|mn|bn|billion)", p, re.I)
            if em:
                sc = 1e9 if em.group(1).lower().startswith(("b",)) else 1e6
            c = re.search(CUR_TOK + r"|달러|엔|유로|위안|불", p, re.I)
            if c:
                out.setdefault(_cur(c.group(0)), sc)
            elif "원" in p or "KRW" in p.upper():
                out.setdefault("KRW", sc)
    return out


TOT_RE = re.compile(r"(?:총|전체)\s*(?:계약\s*)?(?:금액|규모|액|대금)?\s*(?:은|는|이)?\s*(?:최대\s*)?[:：]?\s*(?=(?:약\s*)?(?:" + CUR_TOK + r"|[\d\\₩￦]))", re.I)
# 금액 칸의 부분('1) 선급금 : $8,000,000 (약 114억 원)2) 개발 마일스톤 : 최대 $111,000,000 - 임상 1상 개시 시점까지 최대 $11,000,000 …') —
# 번호 · 동그라미 번호 · 부분 이름(괄호 속 '(판매 마일스톤)' 은 아님)에서 끊고, 부분마다 첫 금액만 더한다(아래 세부 금액까지 더하면 53억 달러가 된다, 셀트리온 Kaigene)
PART_RE = re.compile(r"(?<![\d,.])(?=[1-9]\s*\)\s*[가-힣A-Za-z])|(?=[①-⑳])|(?=(?:계약금|선급금|반환\s*불가|upfront|마일스톤|milestone|로열티|royalty)[^:：()]{0,12}[:：])", re.I)
# 부분 이름은 뒤에 ':' 가 올 때만 — '판매 마일스톤 단계별 지급(순매출 $40억 달성 시 …)' 의 '$40억' 은 부분이 아니다(셀트리온 Kaigene 47억 달러)


def money(cell, ctx=None):
    """금액 칸 → {'ccy', 'v'(원래 통화), 'won'(등급용), 'und'(비공개)} 또는 None(금액 아님 · '-').
    '243,504 (USD180,000,000)' 은 외화가 정체(원화는 환율로 매번 바뀐다) · '총 …' · '전체 계약 규모는 최대 $…' 가 있으면 그 금액 ·
    없으면 부분(계약금 · 마일스톤)마다 첫 금액의 합(통화가 섞이면 원화로 더해 큰 부분의 통화로)."""
    s = re.sub(r"\(?\*+\d*\)?|\(?주\d+(?:,\d+)*\)|주\d+\)|\(전기말[^)]*\)", " ", cell or "").strip()
    if not s or s in ("-", "−", "–", "—"):
        return None
    ctx = ctx or {}
    if NOT_MONEY.search(s) and not re.search(CUR_TOK + r"|원|달러", s):
        return None
    m = TOT_RE.search(s)
    if m:
        t = _money_one(s[m.end():m.end() + 60], ctx)
        if t and t.get("v"):
            return t
    parts = [p for p in PART_RE.split(s) if p and p.strip()]
    if len(parts) >= 2:
        got = [t for t in (_money_one(p, ctx) for p in parts) if t and t.get("v")]
        if len(got) >= 2:
            big = max(got, key=lambda t: t.get("won") or 0)
            ccy = big["ccy"]
            if all(t.get("won") for t in got):
                won = sum(t["won"] for t in got)
                v = won / FX_GRADE[ccy] if ccy in FX_GRADE else won
            else:
                won, v = None, sum(t["v"] for t in got if t["ccy"] == ccy)
            return {"ccy": ccy, "v": v, "won": won, "und": False}
        if len(got) == 1:
            return got[0]
    return _money_one(s, ctx)


KRW_AMT = re.compile(r"(?<![\d.,])(\d[\d,]*(?:\.\d+)?)\s*(조|억|천만|백만|만|천)?\s*(?:(\d[\d,]*(?:\.\d+)?)\s*(억|천만|백만|만))?\s*(원)?")
KRW_SC = {"조": 1e12, "억": 1e8, "천만": 1e7, "백만": 1e6, "만": 1e4, "천": 1e3, None: 1.0}


def _first_won(s):
    """글 속 첫 원화 금액 — '…원' 이 붙었거나 억 · 조 단위(뒤에 '원' 이 없어도: '전체 계약 규모는 최대 7,125억이며', 셀트리온 머스트바이오).
    가장 큰 것을 고르면 '계약금: 280억원 … 가치평가금액(132,405백만원)' 에서 평가액을 계약금으로 읽는다(현대바이오)."""
    t = s or ""
    for m in KRW_AMT.finditer(t):
        unit, won = m.group(2), m.group(5)
        if not won and unit not in ("조", "억"):
            continue
        if not won and re.match(r"\s*(?:주|명|개|건|톤|대|척|회)", t[m.end():m.end() + 3]):
            continue                                       # '1억주' — 주식 수
        try:
            v = float(m.group(1).replace(",", "")) * KRW_SC[unit]
            if m.group(3):
                v += float(m.group(3).replace(",", "")) * KRW_SC[m.group(4)]
        except (ValueError, KeyError):
            continue
        if v > 0:
            return v
    return None


def _money_one(s, ctx):
    """한 부분의 첫 금액(외화 표시 · '달러' 말 · 원화 · '\\' 원 기호 · 억/조 · 비공개 · 단위를 아는 맨 숫자)."""
    s = (s or "").strip()
    if not s:
        return None
    if NOT_MONEY.search(s) and not re.search(CUR_TOK + r"|원|달러", s):
        return None
    vals = []
    # 통화 표시가 붙은 금액
    for m in re.finditer(r"(" + CUR_TOK + r")\s*([\d,]+(?:\.\d+)?)(?![\d,])\s*(billion|bn|million|mil|mn|MM|M|B|K|조|억|천만|백만|만|천)?(?![A-Za-z])", s, re.I):
        try:
            v = float(m.group(2).replace(",", ""))
        except ValueError:
            continue
        ccy = _cur(m.group(1))
        sw = m.group(3)
        # 단위 줄의 배수는 작은 숫자에만('US$ 1,373.0' in 'US$ mil.') — 'US$13,000,000' · 하위 칸에서 바꿔 적은 'USD 5000000' 에 또 곱하면 백만 배
        sc = dict(SCALE_W).get(sw) if sw in dict(SCALE_W) else (dict(SCALE_E).get(sw.lower()) if sw else (ctx.get(ccy, 1.0) if v < 1e5 else 1.0))
        vals.append((m.start(), ccy, v * (sc or 1.0)))
    for m in re.finditer(r"([\d,]+(?:\.\d+)?)\s*(조|억|천만|백만|만|천)?\s*(달러|불|유로|엔화?|위안|파운드)", s):
        try:
            v = float(m.group(1).replace(",", ""))
        except ValueError:
            continue
        vals.append((m.start(), _cur(m.group(3)), v * (dict(SCALE_W).get(m.group(2), 1.0) if m.group(2) else 1.0)))
    if vals:
        _, ccy, v = min(vals, key=lambda x: x[0])
        return {"ccy": ccy, "v": v, "won": v * FX_GRADE[ccy] if ccy in FX_GRADE else None, "und": False}
    w = _first_won(s)
    if w:
        return {"ccy": "KRW", "v": w, "won": w, "und": False}
    m = re.match(r"^\s*[\\₩￦]\s*([\d,]+(?:\.\d+)?)", s)                 # '\8,000,000,000' — 원화 기호가 역슬래시로(알테오젠 · 카카오 옛 표)
    if m:
        try:
            v = float(m.group(1).replace(",", ""))
            v *= ctx.get("KRW", 1.0) if v < 1e7 else 1.0     # '\150,000' in '(단위 : 백만원)' 은 1,500억(SK) — 이미 큰 숫자는 원 그대로
            return {"ccy": "KRW", "v": v, "won": v, "und": False}
        except ValueError:
            pass
    if UNDISC.search(s):
        return {"ccy": None, "v": None, "won": None, "und": True}
    n = numcell(re.sub(r"\(.*?\)", "", s).strip())
    if n and not n["pct"] and n["v"] > 0:
        if "KRW" in ctx or not ctx:
            sc = ctx.get("KRW")
            if sc is None:
                return None                                   # 단위를 모르는 맨 숫자 — 금액을 모른다
            v = n["v"] * sc
            return {"ccy": "KRW", "v": v, "won": v, "und": False}
        if len(ctx) == 1:
            ccy, sc = next(iter(ctx.items()))
            v = n["v"] * sc
            return {"ccy": ccy, "v": v, "won": v * FX_GRADE[ccy] if ccy in FX_GRADE else None, "und": False}
    return None


def _moneyish(c, ctx=None):
    """금액 열에 들어갈 칸인가 — 금액 · '-' · 각주 표시 · 짧은 '비공개'. 긴 문장(주석 '(주1) … 비공개 …')은 아니다."""
    u = (c or "").strip()
    if u in ("-", "−", "–", "—", "(주)") or re.fullmatch(r"\(?\*+\d*\)?|\(?주\s*\d*\)?|-?\s*주\d+\)|\(NA\)|\(미정\)|\(유보\)", u):
        return True
    if len(u) > 400:
        return False
    m = money(u, ctx)
    if m is not None:
        if m.get("und") and (len(u) > 70 or len(re.sub(r"\(.*?\)|비\s*공\s*개|공시\s*유보|양사|합의\s*(?:하에|에\s*의해)|에\s*의해|의해|\s", "", u)) > 8):
            return False                                  # '비공개' 말이 든 긴 글(주석) — 금액 칸이 아니다
        return True                                       # 금액이 든 긴 칸('1) 선급금 : $8,000,000 (약 115억원) 2) 마일스톤 …')은 금액 칸
    return bool(re.search(r"해당\s*(?:사항)?\s*없|공동\s*연구", u)) and len(u) < 30


# ── 진행단계 ─────────────────────────────────────────────────────────────────────────────────────
STAGE_RANKS = ((8, re.compile(r"출시|발매|시판(?!\s*허가)|판매\s*(?:중|개시|시작)|상업화\s*(?:완료|개시)|launch", re.I)),
               (7, re.compile(r"(?:품목|시판|판매)?\s*허가\s*(?:취득|승인|완료|획득|받)|(?:FDA|EMA|EU|MFDS|NMPA|PMDA|식약처)\s*(?:최종\s*)?(?:허가|승인)|approv", re.I)),
               (6, re.compile(r"\bNDA\b|\bBLA\b|\bMAA\b|허가\s*(?:신청|제출)|신청서\s*제출|filing|submitted", re.I)),
               (5, re.compile(r"3\s*상|phase\s*(?:3|III)\b|P3\b|P?2\s*[ab]?\s*/\s*3\b", re.I)),
               (4, re.compile(r"2\s*[ab]?\s*상|phase\s*(?:2|II)\b|P2[ab]?\b", re.I)),
               (3, re.compile(r"1\s*[ab]?\s*상|phase\s*(?:1|I)\b|P1\b", re.I)),
               (2, re.compile(r"\bIND\b|\bCTA\b", re.I)),
               (1, re.compile(r"비임상|전임상|preclinical|후보\s*물질", re.I)))


def stage_rank(text):
    """진행단계 글의 가장 높은 단계(0 = 모름). '예정' · '준비' · '계획'(임상 단계는 'IND' · '신청' 도 — '글로벌 임상 3상 IND 신청', 사노피)이
    붙으면 0.5 낮춘다. 'IND 승인' 은 2."""
    t = text or ""
    best = 0.0
    for r, rx in STAGE_RANKS:
        for m in rx.finditer(t):
            if r == 7 and re.search(r"IND|CTA|임상", t[max(0, m.start() - 12):m.end()]):
                continue
            tail = t[m.end():m.end() + 8]
            v = r - (0.5 if re.search(r"예정|준비|계획" + (r"|IND|CTA|신청" if 3 <= r <= 5 else ""), tail) else 0.0)
            best = max(best, v)
        if best >= r:
            break
    return best


TERM_RE = re.compile(r"(?<!전)(?<!전\s)(?:계약\s*(?:해지|해제|종료)(?!\s*(?:일|시점|시기|시|까지|후|기간|사유|권))|해지\s*(?:통보|합의|되었|하였|됨|관련))"
                     r"(?!\s*(?:를|을)?\s*조건)|권리\s*반환|개발\s*중단|중단\s*결정|과제\s*종료|계약\s*만료로|terminat", re.I)
# '12개월전 해지통보를 조건으로 3년씩 자동연장' 은 해지가 아니다(유한 2014 Distribution Agreement)
# '미기재 내용(계약종료일, 계약금액 등)' · '계약 종료 시까지' 는 해지가 아니다(유한양행 제이인츠바이오)
KIND_RX = (("in", re.compile(r"라이(?:선|센)스\s*-?\s*인(?!수)|license\s*-?\s*in\b|기술\s*도입|인\s*라이(?:선|센)스", re.I)),    # 'License In(기술이전)' 은 도입
           ("out", re.compile(r"라이(?:선|센)스\s*-?\s*아웃|license\s*-?\s*out|기술\s*이전|기술\s*수출|아웃\s*라이(?:선|센)스", re.I)),
           ("alliance", re.compile(r"기술\s*제휴|공동\s*(?:연구|개발)|공동개발")),
           ("sales", re.compile(r"판매|판권|공급\s*계약|위탁\s*생산|CMO|CDMO|유통|수출\s*계약", re.I)))
ENTITY_LINE = re.compile(r"^\s*\[\s*(?:주요\s*)?(?:종속\s*회사)?[^\]]{2,40}\]\s*$|^\s*\(\s*[가나다라마바사]\s*\)\s*[A-Za-z가-힣].{2,40}(?:Inc\.?|Ltd\.?|㈜|\(주\)|Corp\.?|LLC)")
CORP_WORDS = re.compile(r"㈜|\(주\)|주식회사|\(유\)|유한회사|\b(?:Inc|Ltd|LLC|Corp|Co|GmbH|S\.?A|AG|plc|Limited|Corporation|Company|B\.V|N\.V|L\.P)\b\.?|社", re.I)


def _kind_of(text, cur="other"):
    for k, rx in KIND_RX:
        if rx.search(text or ""):
            return k
    return cur


HDR_FRAG = re.compile(r"계약(?:상의|상|상대|의|체결)?|총|대상|주요|개발|진행|최초|체결|수취|지급|해당|계약금액|계약체결")   # 칸 안에서 끊긴 머리의 앞 토막


def _chdr(cs, k, max_cells=40):
    """주요계약 표 머리 → ([(꼴, 칸)], 데이터 첫 칸 번호). 칸 안에서 끊긴 짧은 머리('계약' / '체결시기' · '계약상의' / '주요내용')는 잇고,
    머리 칸 뒤 각주 칸('(주1)')은 버린다. 해외(US$ mil.) · 국내(백만원) 하위 칸은 'sub'."""
    cols, j = [], k
    while j < len(cs) and j - k < max_cells:
        c = cs[j][1]
        if not cols and (c.lstrip().startswith(("(기준일", "[기준일")) or ("단위" in c and len(c) <= 60)):
            j += 1
            continue
        if cols and re.fullmatch(r"\s*(?:해외|국내|원화|외화)\s*(?:\(.*\))?\s*", c):
            cols.append(("sub", c))
            j += 1
            continue
        t = _con_col(c)
        if t is None and HDR_FRAG.fullmatch(_wf(c)):
            got = None
            for span in (2, 3):
                if j + span <= len(cs) and all(HDR_FRAG.fullmatch(_wf(x[1])) for x in cs[j + 1:j + span - 1]):
                    t2 = _con_col("".join(x[1] for x in cs[j:j + span]))
                    if t2 not in (None, "mark"):
                        got = (t2, " ".join(x[1] for x in cs[j:j + span]), span)
                        break
            if got:
                cols.append(got[:2])
                j += got[2]
                continue
        if t == "mark":
            if cols:
                j += 1
                continue
            break
        if t is None and cols and len(_wf(c)) <= 12 and not re.search(r"\d", c) and re.search(r"금액|일자|기간|내용|단계|조건|방법|현황|여부|비율|시기", c) \
                and j + 1 < len(cs) and _con_col(cs[j + 1][1]) not in (None, "mark"):
            cols.append(("ignore", c))                    # 모르는 머리 칸('마일스톤 유입 금액') 뒤에 아는 머리 칸이 이어지면 머리는 계속된다(오스코텍)
            j += 1
            continue
        if t is None:
            break
        cols.append((t, c))
        j += 1
    return cols, j


def _is_table_head(cs, k):
    """cs[k] 에서 주요계약 표 머리가 시작하나 — 꼴 셋 이상 · 날짜 열(체결일 또는 체결시기 및 기간)과 상대방 · 품목 · 내용 열 하나."""
    t = _con_col(cs[k][1])
    if t in (None, "mark", "sub"):
        return None
    cols, kd = _chdr(cs, k)
    roles = [r for r, c in cols if r not in ("mark", "sub")]
    if len(roles) < 3 or not ({"date", "dateper"} & set(roles)) or not ({"party", "item", "content"} & set(roles)):
        return None
    return cols, kd


def _frag_num(cs, x, end, ctx):
    """칸 안 줄바꿈으로 끊긴 글 속 작은 숫자('무주양수' ⏎ '1' ⏎ '호기 …' · '신한울' ⏎ '3,4' ⏎ '호기 …' · '(THYRISTOR) 2' ⏎ '세트') —
    괄호 뺀 칸이 한두 자리 숫자(쉼표 목록)이고 통화 표시가 없으며 다음 칸이 금액 · 날짜가 아닌 글."""
    c = cs[x][1]
    if re.search(CUR_TOK + r"|원|달러", c) or not re.fullmatch(r"\s*\d{1,2}(?:\s*,\s*\d{1,2})*\s*", re.sub(r"\([^()]*\)", "", c)):
        return False
    nx = cs[x + 1][1] if x + 1 < end else ""
    return bool(nx) and not _moneyish(nx, ctx) and not d0_of(nx)[0]


def _table_rows(cs, kd, end, cols, ctx):
    """표 데이터 칸 → 행. 체결일 칸이 닻이다: 닻 앞 칸 = 앞 열들(오른쪽 맞춤, 병합으로 빠진 앞쪽 칸은 앞 행에서 이어받음),
    닻 뒤 칸 = 뒤 열들을 칸의 꼴로 하나씩(돈 열은 돈 같은 칸만 · 종료일 열은 종료일 같은 칸만 · 글 열은 아무 칸).
    뒤 열을 다 채우고 다음 닻 앞에 남은 칸이 앞 열 수보다 많으면 앞쪽 남는 칸은 앞 행의 이어짐(칸 안 줄바꿈)."""
    roles = [t for t, c in cols if t not in ("mark", "sub")]
    i_d = next((n for n, r in enumerate(roles) if r in ("date", "dateper")), None)
    if i_d is None:
        return [], [], []
    lead_roles, trail_roles = roles[:i_d], roles[i_d + 1:]
    nl = len(lead_roles)
    money_roles = [r for r in trail_roles if r in MONEY_ROLES]
    subs = [c for t, c in cols if t == "sub"]
    per = len(subs) // len(money_roles) if (money_roles and subs and len(subs) % len(money_roles) == 0) else 1
    sub_ctx = [unit_ctx("", s) for s in subs]
    rows, pending = [], []
    x = kd
    while x < end:
        c = cs[x][1]
        d, p = d0_of(c)
        if d is None:
            if pending and pending[-1].count("(") > pending[-1].count(")"):
                pending[-1] += " " + c                       # 괄호가 안 닫힌 칸('타법인 주식매매 계약 체결(' ⏎ '(주)넵튠 보통주)') — 칸 안 줄바꿈(카카오)
            elif pending and re.fullmatch(r"\s*(?:\(\s*주\s*\d+\s*\)|주\s*\d+\s*\))?\s*(?:\((?!\s*주\s*\d)[^()]{1,24}\)\s*){1,2}", c):
                pending[-1] += " " + c                       # 'MSD' ⏎ '(주3)(스위스)' — 괄호 토막은 앞 칸의 이어짐(알테오젠 2024-12). 각주 표시뿐인 칸 '주1)' 은
                #                                              그 열의 값이다(셀트리온 Kaigene 대상지역 — 붙이면 품목이 상대방 자리로 밀린다)
            else:
                pending.append(c)
            x += 1
            continue
        if rows and len(pending) > nl:
            rows[-1]["cont"].extend(pending[:len(pending) - nl])
            lead = pending[len(pending) - nl:] if nl else []
        else:
            lead = pending[-nl:] if (nl and pending) else []
        if rows and nl >= 2 and len(lead) == nl and "stage" in trail_roles and stage_rank(lead[0]) > 0 and not stage_rank(lead[-1]):
            rows[-1]["cont"].append(lead[0])                  # 앞 행 진행단계의 이어진 문단(병합으로 품목이 빠진 행 앞)
            lead = lead[1:]
        pending = []
        vals = [None] * (nl - len(lead)) + list(lead)
        for n in range(nl):
            if vals[n] is None and rows:
                vals[n] = rows[-1]["lead"][n]
        row = {"lead": vals, "date": c, "d0": d, "prec": p, "trail": {}, "cont": [], "own": len(lead)}
        x += 1
        for ri, role in enumerate(trail_roles):
            if x >= end:
                break
            nc = cs[x][1]
            if role in ("end", "dateper"):
                nxt_money = ri + 1 < len(trail_roles) and trail_roles[ri + 1] in MONEY_ROLES
                if _endish(nc) or (nxt_money and not _moneyish(nc, ctx) and x + 1 < end and _moneyish(cs[x + 1][1], ctx) and len(nc) <= 90):
                    row["trail"][role] = nc                   # 종료일 칸 다음 칸이 금액이면 이 칸은 종료일('총 계약금액 수취 완료 시', 알테오젠)
                    x += 1
                    if re.search(r"[~∼]\s*$", nc) and x < end and len(cs[x][1]) <= 14 and _date_tok(cs[x][1])[0]:
                        row["trail"][role] += " " + cs[x][1]     # '2024.01.02 ~' ⏎ '2024.08.02' — 끝 날짜는 새 행 닻이 아니다(한전 한수원 표)
                        x += 1
                continue
            if d0_of(nc)[0] is not None and len(nc) <= 40:
                break                                         # 다음 행의 체결일 — 이 행의 뒤 칸은 여기까지
            if role in MONEY_ROLES:
                mi = money_roles.index(role)
                got = None
                for s in range(per):                          # 금액 열이 '해외(US$ mil.)' · '국내(백만원)' 하위 칸으로 나뉘면 칸마다 그 단위로(알테오젠 2024-12)
                    if x >= end:
                        break
                    c2 = cs[x][1]
                    sc = sub_ctx[mi * per + s] if per > 1 else ctx
                    if not (_moneyish(c2, ctx) or _moneyish(c2, sc)):
                        break
                    x += 1
                    while x < end and len(cs[x][1]) < 30 and re.fullmatch(r"\s*(?:\(.*\)|-?\s*주\d+\)|\(?\*+\d*\)?)\s*", cs[x][1]) and not d0_of(cs[x][1])[0]:
                        c2 += " " + cs[x][1]                  # '5.0' ⏎ '(로열티별도)' · '(주1)'
                        x += 1
                    if per == 1:
                        got = c2
                    elif got is None:
                        m_ = money(c2, sc)
                        if m_ and m_.get("und"):
                            got = "비공개"
                        elif m_ and m_.get("v"):
                            got = ("%.0f원" % m_["v"]) if m_["ccy"] == "KRW" else ("%s %.0f" % (m_["ccy"], m_["v"]))
                if got is not None:
                    row["trail"][role] = got
                continue
            row["trail"][role] = nc
            x += 1
            if ri + 1 < len(trail_roles) and trail_roles[ri + 1] in MONEY_ROLES:
                while x < end and len(row["trail"][role]) < 300 and not d0_of(cs[x][1])[0] and                         (not _moneyish(cs[x][1], ctx) or _frag_num(cs, x, end, ctx)):
                    row["trail"][role] += " " + cs[x][1]         # 다음 열이 금액이면 금액 칸이 올 때까지 글 칸의 이어짐('무주양수' ⏎ '1' ⏎ '호기 발전기 …')
                    x += 1
        rows.append(row)
    if rows and pending:
        rows[-1]["cont"].extend(pending)
    return rows, lead_roles, trail_roles


AMT_LABEL = re.compile(r"(?:총\s*)?(?:계약|매매|인수|양수|양도|거래|취득|처분|투자|출자|약정|공사)\s*(?:금액|대금|가액|규모|액)\s*(?:\([^)]{0,12}\))?\s*[:：]?\s*")
KV_TITLE = re.compile(r"^\s*(?:\(\s*\d{1,2}\s*\)|\[\s*계약\s*\d+\s*\]|[" + LETTERS + r"]\s*\)\s*품목|[①-⑳]\s*품목|■\s*품목|※\s*품목|"
                      r"\d{1,2}\s*\)\s*(?=\S)|[" + LETTERS + r"]\s*[.)]\s*(?=\S))")


SUBHEAD_RE = re.compile(r"(?:라이(?:선|센)스|License|기술|판매|판권|기타|공동|제휴|주요|경영|공급|위탁|수출|지분|투자)[^.:：]{0,24}계약|계약\s*총괄표|총괄표")


def _sub_head(c):
    """계약 종류 소제목 — '가. 라이선스 아웃(License-out) 계약' · '다. 기술제휴계약' · '마. 기타계약' · '[기술이전 계약 총괄표]' · '① 주요 판매계약 총괄표'."""
    u = (c or "").strip()
    if len(u) > 90 or not (MARKER_RE.match(u) or u.startswith("[")):
        return False
    body = _strip_marker(u)[:60] if not u.startswith("[") else u[:60]
    return bool(SUBHEAD_RE.search(body)) and not re.search(r"[:：]\s*\S", body[:30])


def _kv_label(c):
    """이름표 칸 — 표시('1.' · '①' · '■' · '가)')로 시작하는 짧은 칸이 상세 블록 꼴(계약상대방 · 계약기간 …)."""
    u = (c or "").strip()
    return len(u) <= 26 and bool(MARKER_RE.match(u)) and _con_col(u) not in (None, "mark", "sub") and not re.search(r"\d{4}", u)


def _table_end(cs, kd, ctx):
    """표 데이터의 끝 — 다음 표 머리 · 주석 줄(※ · '주1) 설명') · 상세 블록 이름표('1. 계약상대방' · '①계약상대방') · 종류 소제목.
    번호로 시작하는 금액 칸('1) 개발 마일스톤: $1,000만…')은 끝이 아니다(셀트리온)."""
    end = kd
    while end < len(cs):
        ce = cs[end][1]
        if end > kd and _is_table_head(cs, end):
            break
        if _moneyish(ce, ctx) or d0_of(ce)[0]:
            end += 1
            continue
        if re.match(r"^\s*\(?\s*주\s*\d*\s*\)?\s*$", ce):
            nx = cs[end + 1][1] if end + 1 < len(cs) else ""
            if len(nx) >= 20 and PROSE_END.search(nx) and not _moneyish(nx, ctx):
                break                                         # 표 아래 '(주1)' ⏎ '발전소 준공이 하반기로 예정됨에 따라 …' — 주석(SK멀티유틸리티)
            end += 1                                          # 칸 안 각주 표시
            continue
        if _foot_end(ce) or _kv_label(ce) or _sub_head(ce) or _label_cell(ce) or re.fullmatch(r"\s*(?:합\s*계|총\s*계)\s*", ce) \
                or CANON_LABEL.fullmatch(_wf(_strip_marker(ce))) or re.match(r"^\s*\[[^\]]{1,30}(?:부문|사업부|본부|법인|회사)\]|^\s*\[[^\]]{2,30}\]\s*대상\s*회사", ce):
            break                                         # '[화력발전부문] 대상회사 : …' — 다음 표의 머리 줄(한전). '[항체1] 임상 1상 진행중' 은 칸 값(유한)
        end += 1
    return end


CANON_LABEL = re.compile(r"품목(?:명)?|계약(?:의)?상대방|상대방|계약상대|거래상대방|대상지역|계약지역|계약체결일|계약일|체결일|계약기간|총계약금액|계약금액|"
                         r"수취금액|지급금액|계약(?:의)?내용|계약목적|진행단계|개발진행경과|계약조건|회계처리방법|대상기술|기타사항|계약종료일")
# 맨 이름표 칸(상세 블록의 '대상지역' · '계약체결일') — 표 칸 값이 이것과 똑같은 일은 없다. 이것을 표로 읽으면 '국내 | 대상지역' 줄이 생긴다(유한양행 기타 계약)
FOOT_BULLET = re.compile(r"^\s*[-•]\s*(?:상기|위\s|당사(?:는|의)|작성\s*기준일|제출일|보고서\s*작성|공시서류|미기재|진행\s*단계는|본\s*계약|해당\s*계약|계약\s*금액은)")


PROSE_END = re.compile(r"(?:니다|이다|예정|됨|함|였음|있음)\s*\.?\s*$|에\s*따라|입니다|습니다|하였")


def _foot_end(c):
    """표 아래 주석 줄 — '※ …' · '(주1) 설명 …'(표시 뒤 글이 열두 자 넘게) · '- 상기 …' · '- 진행단계는 대외비로 …'. 상대방 칸 이어짐
    '(주3)(스위스)' 는 주석이 아니다(알테오젠 2024-12). 주석을 마지막 줄 진행단계에 붙이면 다른 계약의 해지 · 단계가 그 줄에 걸린다(유한양행 프로세사)."""
    u = (c or "").strip()
    if re.match(r"^[※☞▶]", u) or FOOT_BULLET.match(u):
        return True
    m = re.match(r"^(?:\(\s*주\s*\d+\s*\)|주\s*\d*\s*\)|\(\s*\*\s*\d*\s*\)|\*)\s*(.*)$", u)
    return bool(m) and len(m.group(1)) >= 12


LABEL_ROLES = ("item", "party", "date", "dateper", "total", "recv", "content", "region")


def _label_cell(c):
    """표가 끝나고 이름표 블록이 시작하는 칸 — 이름표 : 값('가) 품목 : YH14618'). 이것을 표 칸으로 읽으면 상세 블록의 '대상지역' · '전 세계' 가
    요약 표의 품목 · 상대방으로 붙는다(유한양행). 맨 이름표 꼴 값('연구개발단계' · '총 계약금액 수취 완료 시')은 표 칸이라 끝이 아니다."""
    u = (c or "").strip()
    m = re.match(r"^\s*([^:：]{2,14}?)\s*[:：]\s*\S", u)
    return bool(m) and len(u) <= 80 and _con_col(m.group(1)) in LABEL_ROLES


def _resolve_gubun(vals):
    """'구분' 열 — 모두 숫자면 순번, 회사 이름 꼴이면 계약 주체(entity), 아니면 종류(cat)."""
    vs = [v for v in vals if v]
    if vs and all(re.fullmatch(r"\s*\d{1,3}\s*", v) for v in vs):
        return "ignore"
    if vs and sum(1 for v in vs if CORP_WORDS.search(v)) >= max(1, len(vs) // 2):
        return "entity"
    return "cat"


def _rec_from_row(row, lead_roles, trail_roles, ctx, gubun_as):
    f = {}
    for r, v in zip(lead_roles, row["lead"]):
        if v is not None:
            f.setdefault(r if r != "gubun" else gubun_as, v)
    for r, v in row["trail"].items():
        f.setdefault(r if r != "gubun" else gubun_as, v)
    rest = list(row["cont"])
    p_ = (f.get("party") or "").strip()
    if p_ and len(p_) <= 2 and rest:                        # 상대방 칸이 '(' ⏎ '주' ⏎ ')' ⏎ '센추리' 로 끊겼다(한전 한수원 표)
        while rest and len(p_) < 40 and len(rest[0].strip()) <= 30:
            nxt = rest.pop(0).strip()
            p_ += nxt
            if len(nxt) > 2:
                break
        f["party"] = p_
    cont = " ".join(c for c in rest if not numcell(c) and not re.fullmatch(r"\s*\(.{0,12}\)\s*|\s*[-−]\s*", c))   # 못 받은 금액 칸 · 괄호 토막은 글에 안 붙인다
    text_last = next((r for r in reversed(trail_roles) if r in ("stage", "note", "content")), None)
    if cont and text_last:
        f[text_last] = (f.get(text_last, "") + " " + cont).strip()
    return f


TERMTXT_RE = re.compile(r"만료일|만료\s*시|exclusiv|주년|로열티\s*(?:지급)?\s*기간|royalty\s*term", re.I)
# 진행단계 자리에 계약기간 글이 들어온 줄('아래 3 가지 중, 가장 긴 기간 1) … 특허 만료일 …', 녹십자 Mirum) — 단계를 모른다고 본다


def _record(f, d0, prec, kind, ent, ctx, sec, date_cell=""):
    party = re.split(r"\s(?:\(\d{1,2}\)|\d{1,2}[.)])\s|\s*[▲■※☞]", (f.get("party") or "").strip())[0].strip()
    # '에디슨모터스㈜ (2) 계약의 목적 및 내용 - …' · '… 4호 2. 대상자산' · '지엘마린 유한회사 ▲ 관련 공시: …' — 다음 이름표 · 덧말 앞까지
    item = (f.get("item") or "").strip()
    tot = money(f.get("total"), ctx) if f.get("total") else None
    if (tot is None or tot.get("und")) and not f.get("total"):
        for src in (f.get("content"), f.get("note"), f.get("cat")):
            m = AMT_LABEL.search(src or "")
            if m:
                t2 = money(src[m.end():m.end() + 40], ctx)
                if t2 and t2.get("v"):
                    tot = t2
                    break
    recv = money(f.get("recv"), ctx) if f.get("recv") else None
    end = f.get("end") or ""
    if not end and f.get("dateper"):
        m = re.search(r"계약\s*(?:종료|만료)\s*(?:일|시기)?\s*[:：]?\s*(.{0,30})", f["dateper"])
        if m:
            end = m.group(1)
    stage = re.sub(r"^\s*(?:(?:[\d.,\-]+|\([^()]{1,12}\))\s+)+", "", f.get("stage") or "")      # 앞에 붙은 못 받은 금액 · 괄호 토막('0.0 EMA …' · '(P/S별도) …')
    alltxt = " ".join(x for x in (f.get("stage"), f.get("note")) if x)     # 종료일 글('계약 종료 시점까지')은 해지 말이 아니다
    tm = TERM_RE.search(alltxt)
    return {"kind": kind, "ent": (ent or f.get("entity") or "")[:40], "party": party[:80], "item": item[:80], "d0": d0, "prec": prec,
            "end": end[:60], "tot": tot, "recv": recv, "stage": stage[:300], "rank": 0.0 if TERMTXT_RE.search(stage) else stage_rank(stage),
            "term": bool(tm), "tt": alltxt[max(0, tm.start() - 40):tm.end() + 40].strip() if tm else "",     # 해지 말 앞뒤 — 화면 근거
            "content": (f.get("content") or "")[:120], "sec": sec, "hi": (party or item or date_cell)[:40]}


INNER_STOP = re.compile(r"(?:대한민국|한국|국내|미국|영국|중국|일본|독일|프랑스|스위스|인도|브라질|캐나다|호주|네덜란드|벨기에|이스라엘|싱가포르|대만|홍콩|스페인|"
                        r"이탈리아|스웨덴|덴마크|아일랜드|오스트리아|핀란드|노르웨이|러시아|베트남|태국|인도네시아|말레이시아|필리핀|멕시코|남미|유럽|아시아|글로벌|"
                        r"usa|us|uk|eu|china|japan|korea|germany|france|switzerland|india)|자회사|종속회사|계열회사|관계회사|로열티별도|psb별도|비공개")   # 괄호 속 나라 · 관계 말은 이름 키가 아니다


def _pkeys(s):
    """상대방 · 품목 이름 키들 — 본 이름(괄호 · 법인 표기 · 각주 · 띄어쓰기 뗌) + 괄호 속 이름마다 하나('GPC(글로벌 제약사)' 와 '비공개(글로벌 제약사)')."""
    t = unicodedata.normalize("NFKC", s or "")
    t = re.sub(r"\(?\*+\d*\)?|\(?주\d+(?:,\d+)*\)?|주\d+\)|\[[^\]]*\]", "", t)       # '㈜휴온스 [이하 "휴온스"]' 의 덧말도 뗀다
    keys = []
    for inner in re.findall(r"\(([^()]{2,40})\)", t):
        k = re.sub(r"[\W_]+", "", CORP_WORDS.sub("", re.sub(r"구\.|사명\s*변경\s*전\s*[:：]?|과거\s*[:：]?|\d+$", "", inner))).lower()[:24]
        if len(k) >= 2 and not re.fullmatch(r"\d+|[a-z]{1,2}", k) and not INNER_STOP.fullmatch(k):
            keys.append(k)
    main = re.sub(r"\([^()]*\)", "", t)
    k = re.sub(r"[\W_]+", "", CORP_WORDS.sub("", main)).lower()[:24]
    if len(k) >= 2:
        keys.insert(0, k)
    return keys


def _akey(m):
    if not m or not m.get("v"):
        return None
    return "%s%s" % (m["ccy"], ("%.3g" % m["v"]))


def _aliases(r):
    out = set()
    d0 = r.get("d0")
    pk, ik = _pkeys(r.get("party")), _pkeys(r.get("item"))
    ak = _akey(r.get("tot"))
    for p in pk:
        if d0:
            out.add("dp|%s|%s" % (d0, p))
        if ak:
            out.add("pa|%s|%s" % (p, ak))
    for k in ik[:1]:
        if d0:
            out.add("di|%s|%s" % (d0, k))
        if ak:
            out.add("ia|%s|%s" % (k, ak))
    if d0 and ak:
        out.add("ma|%s|%s" % (d0[:7], ak))
    return out


def _can_append(role, have, c):
    """이름표 : 값 레코드에서 값 칸 뒤에 오는 칸을 그 값에 이어 붙이나 — 글 칸(내용 · 비고 · 진행단계)만 길게, 이름 칸은 짧은 이어짐 한두 칸,
    금액 · 날짜 칸은 괄호 덧말('(로열티별도)')만. 금액 칸에 뒤 칸을 다 붙이면 '138,000백만원 우선배당률 2.5% … 주당발행금액인 36,000원' 이 된다(SK디스커버리)."""
    if not have:
        return True
    if role in ("content", "note", "stage"):
        return True
    if role in ("party", "item", "region", "gubun", "cat", "entity"):
        return len(c.strip()) <= 30 and len(have) <= 60
    return bool(re.fullmatch(r"\s*\(.{1,28}\)\s*", c or ""))


DERIV_RE = re.compile(r"스왑|swap|파생\s*상품|통화\s*선도|선물환|헤지|헷지|이자율\s*(?:스왑|변동)", re.I)


def _days(a, b):
    """'YYYY-MM-DD' 두 날 사이 날 수(b − a). 못 읽으면 큰 수."""
    try:
        return (datetime.date(int(b[:4]), int(b[5:7]), int(b[8:10])) - datetime.date(int(a[:4]), int(a[5:7]), int(a[8:10]))).days
    except (TypeError, ValueError):
        return 99999


def _parse_block(L, a, b, kind0, ent0, sec, unit_hint=""):
    """한 블록 → 계약 레코드들 · 블록이 '없음' 인지. 표(체결일 닻) 먼저, 남은 칸은 이름표 : 값 레코드."""
    cs = cells(L, a, b)
    recs, used = [], set()
    kind, ent = kind0, ent0
    unit_line = unit_hint
    kinds_at = {}
    for x in range(len(cs)):
        c = cs[x][1]
        if _sub_head(c):
            kind = _kind_of(c[:80], "other")                 # 소제목('다. 기술제휴계약' · '마. 기타계약')마다 종류를 다시 — 값 칸의 '판매' 같은 말로는 안 바꾼다
        if ENTITY_LINE.match(c):
            ent = re.sub(r"[\[\]]|주요\s*종속\s*회사", "", c).strip()[:40]
        if "단위" in c and len(c) < 70:
            unit_line = c
        kinds_at[x] = (kind, ent, unit_line)
    x = 0
    while x < len(cs):
        th = _is_table_head(cs, x) if x not in used else None
        if not th:
            x += 1
            continue
        cols, kd = th
        k_, e_, u_ = kinds_at.get(x, (kind0, ent0, unit_line))
        hdr_amt = next((c for t, c in cols if t == "total"), "")
        ctx = unit_ctx(u_, hdr_amt + " " + " ".join(c for t, c in cols if t == "sub"))
        end = _table_end(cs, kd, ctx)
        if DERIV_RE.search(" ".join(c for _, c in cs[max(0, x - 4):x]) + " " + " ".join(c for t, c in cols)):
            for y in range(x, end):                       # 이자율스왑 · 통화선도 표(SK · NAVER 블록 안) — 경영상 계약이 아니다
                used.add(y)
            x = max(end, x + 1)
            continue
        rows, lr, tr = _table_rows(cs, kd, end, cols, ctx)
        gubun_vals = [r_["lead"][lr.index("gubun")] for r_ in rows if "gubun" in lr]
        gas = _resolve_gubun(gubun_vals) if "gubun" in lr or "gubun" in tr else "cat"
        for r_ in rows:
            f = _rec_from_row(r_, lr, tr, ctx, gas)
            if re.fullmatch(r"[\s\-−]*", " ".join(v or "" for v in r_["lead"])) and not f.get("party") and not f.get("item"):
                continue                                       # '-' 만 있는 자리 행(휴젤 2024-12)
            if any(re.search(r"^합\s*계$|^총\s*계$", (v or "").strip()) for v in r_["lead"]):
                continue
            recs.append(_record(f, r_["d0"], r_["prec"], _kind_of(" ".join(c for t, c in cols), k_), e_, ctx, sec, r_["date"]))
        for y in range(x, end):
            used.add(y)
        x = end
    # 이름표 : 값 레코드(표 밖 칸) — 상세 블록 · 글 항목
    kv = []
    st = {"cur": None, "last": None}

    def push():
        c_ = st["cur"]
        if c_ and (c_.get("date") or c_.get("dateper") or c_.get("_d0txt")):
            kv.append(dict(c_))
        st["cur"], st["last"] = None, None

    def fresh(k_, e_, u_, title=""):
        st["cur"] = {"_title": title, "_kind": k_, "_ent": e_, "_unit": u_}
        st["last"] = None

    def boundary(role):
        """이미 찬 품목 · 상대방 · 체결일 이름표가 다시 오면 다음 계약(상세 블록이 '품목 :' · '①계약상대방' 로 이어진다)."""
        c_ = st["cur"]
        return bool(c_) and role in ("item", "party", "date") and bool(c_.get(role)) and bool(c_.get("party") or c_.get("date") or c_.get("dateper"))

    def next_rec(k_, e_, u_, tail):
        """다음 계약으로 — 앞 계약의 마지막 값 뒤에 붙은 짧은 칸('SK온' ⏎ '계약체결시기')은 다음 계약의 이름이다(SK디스커버리 2026-03)."""
        push()
        fresh(k_, e_, u_)
        if tail:
            role_, cell_ = tail
            v_ = (kv[-1].get(role_) or "") if (role_ and kv) else ""
            if role_ is None:
                st["cur"]["_title"] = cell_
            elif v_.endswith(cell_) and len(v_) > len(cell_):
                kv[-1][role_] = v_[:-len(cell_)].strip()
                st["cur"]["_title"] = cell_
    for x in range(len(cs)):
        if x in used:
            continue
        c = cs[x][1]
        k_, e_, u_ = kinds_at.get(x, (kind0, ent0, unit_line))
        parts = [p for p in re.split(r"(?:(?<=\S)\s*|^)(?=(?:[-•□○]|\([가나다라마바사아자차카타파하]\)|\(\d{1,2}\))\s*[가-힣A-Za-z][^:：\n]{0,18}[:：])", c)
                 if p and p.strip()]                       # 줄 가운데 '(가) 계약상대방: Tersan' 도 이름표(LS마린솔루션 글 블록)
        inline = []
        for p in parts:
            m = re.match(r"^\s*[-•□○■]?\s*([^:：]{2,22}?)\s*[:：]\s*(.*)$", p)
            if m and _con_col(m.group(1)) not in (None, "mark", "sub", "ignore"):
                inline.append((_con_col(m.group(1)), m.group(2).strip()))
        prev_tail, st["tail"] = st.get("tail"), None
        if KV_TITLE.match(c) and not inline and not _con_col(c) and len(c) <= 60:
            push()                                       # 긴 '(1) 대주주인 SK디스커버리㈜와 투자자 간에 체결된 …' 은 값 속 글이지 새 계약 머리가 아니다
            fresh(_kind_of(c, k_), e_, u_, _strip_marker(c)[:80])
            if D0_LABEL.search(c):
                st["cur"]["_d0txt"] = c
            continue
        if inline:
            for role, val in inline:
                if st["cur"] is None:
                    fresh(k_, e_, u_)
                elif boundary(role):
                    next_rec(k_, e_, u_, prev_tail)
                cur = st["cur"]
                cur[role] = (cur.get(role, "") + " " + val).strip() if (role in ("stage", "content", "note") or not cur.get(role)) else cur[role]
                st["last"] = role
            continue
        role = _con_col(c) if len(c) <= 30 else None
        if role not in (None, "mark", "sub"):
            if st["cur"] is None:
                fresh(k_, e_, u_)
            elif boundary(role):
                next_rec(k_, e_, u_, prev_tail)
            st["last"] = role
            continue
        cur, last = st["cur"], st["last"]
        free = len(c.strip()) <= 30 and not re.search(r"[:：]", c)
        if cur is not None and last and last != "ignore" and _can_append(last, cur.get(last, ""), c):
            cur[last] = (cur.get(last, "") + " " + c).strip()[:400]
            if free:
                st["tail"] = (last, c.strip())
        elif cur is not None and D0_LABEL.search(c):
            cur["_d0txt"] = (cur.get("_d0txt", "") + " " + c)[:400]
        elif free:
            st["tail"] = (None, c.strip())               # 어디에도 안 붙은 짧은 칸 — 바로 뒤가 새 계약이면 그 이름
    push()
    n_table = len(recs)
    for kr in kv:
        d0, p = d0_of(kr.get("date", ""))
        if not d0:
            d0, p = d0_of(kr.get("dateper", ""), label_only=False)
        if not d0:
            d0, p = d0_of(kr.get("_d0txt", "") or kr.get("dateper", ""), label_only=True)
        if not d0:
            continue
        f = {k: v for k, v in kr.items() if not k.startswith("_")}
        if not f.get("item") and kr.get("_title"):
            f["item"] = re.split(r"당사는|당사의|\s-\s|-\s*계약", kr["_title"])[0]
        ctx = unit_ctx(kr.get("_unit", ""))
        rec = _record(f, d0, p, kr.get("_kind") or kind0, kr.get("_ent") or ent0, ctx, sec)
        recs.append(rec)
    # 같은 계약이 요약 표와 상세 블록에 함께 — 상세 레코드는 표 행과 별칭이 겹치거나, 표에서 하나뿐인 체결일(일 단위)과 같으면 버린다.
    # 표 행끼리는 별칭이 겹쳐도 다른 계약이다(MedImmune Ltd · LLC 같은 날)
    out = recs[:n_table]
    t_alias = set()
    t_days = {}
    for r in out:
        t_alias |= _aliases(r)
        if r.get("prec") == "d":
            t_days[(r["kind"], r["d0"])] = t_days.get((r["kind"], r["d0"]), 0) + 1
    for r in recs[n_table:]:
        al = _aliases(r)
        pk = set(_pkeys(r.get("party")))
        twin = [t for t in out[:n_table] if (_aliases(t) & al) or (r.get("prec") == "d" and t.get("prec") == "d" and t["d0"] == r["d0"] and t["kind"] == r["kind"])
                or (pk and r.get("prec") == "d" and t.get("prec") == "d" and (set(_pkeys(t.get("party"))) & pk) and abs(_days(t["d0"], r["d0"])) <= 7)]
        if twin or al & t_alias or (r.get("prec") == "d" and t_days.get((r["kind"], r["d0"])) == 1):
            for t in twin:                                 # 같은 계약의 상세 블록 — 요약 표 줄에 해지 말 · 더 높은 단계를 옮긴다
                if r["term"] and not t["term"]:            # (HLB On Therapeutics 상세 '계약해지 통보' · 프레스티지 요약 '제품 등록 신청 준비 중')
                    t["term"], t["tt"] = True, r.get("tt") or ""
                t["rank"] = max(t.get("rank") or 0, r.get("rank") or 0)
            continue                                       # 표 줄과 같은 계약(별칭 · 같은 종류의 하나뿐인 체결일 · 같은 상대방과 이레 안 — 알테오젠 Sandoz 07.29 / 07.30)
        t_alias |= al
        out.append(r)
    body = " ".join(c for _, c in cs[1:])[:600]
    none = not out and bool(re.search(r"해당\s*(?:사항)?\s*(?:이\s*)?없|없습니다|없음", body))
    return out, none


def _d0m(r):
    """체결일의 달('YYYY-MM') — 분기 정밀도는 그 분기 마지막 달."""
    d = r.get("d0") or ""
    m = re.match(r"(\d{4})-Q([1-4])$", d)
    return "%s-%02d" % (m.group(1), int(m.group(2)) * 3) if m else d[:7]


def _same_deal(q, r):
    """같은 계약이 다르게 적힌 두 줄인가 — 상대방 이름이 겹치고 체결일이 이레(일 단위) · 같은 달 안이며 금액이 없거나 2% 안
    (알테오젠 Sandoz 07.29 / 07.30 · SK케미칼 GPO 5,100만 / 5,068만 달러). 이름이 아주 다르면 같은 달 · 같은 금액일 때만(HaDEA = European Health and
    Digital Executive Agency). 같은 날 금액이 다른 MedImmune Ltd · LLC · 같은 날 지분투자 20억과 라이선스 12억 달러(피노바이오)는 다른 계약."""
    if q.get("prec") == r.get("prec") == "d":
        near = abs(_days(q["d0"], r["d0"])) <= 7
    else:
        near = _d0m(q) == _d0m(r)
    if not near:
        return False
    tq, tr = q.get("tot") or {}, r.get("tot") or {}
    if tq.get("won") and tr.get("won"):
        close = abs(tq["won"] - tr["won"]) <= 0.02 * max(tq["won"], tr["won"])
    elif tq.get("v") and tr.get("v") and tq.get("ccy") == tr.get("ccy"):
        close = abs(tq["v"] - tr["v"]) <= 0.02 * max(tq["v"], tr["v"])
    elif tq.get("v") and tr.get("v"):
        close = False
    else:
        close = None
    if set(_pkeys(q.get("party"))) & set(_pkeys(r.get("party"))):
        return close is not False
    return bool(close) and _akey(tq) == _akey(tr) and _d0m(q) == _d0m(r)


def fact_contract(two, dt="", stamp=None):
    """경영상의 주요계약 → {rows:[레코드], none, n}. 사업의 내용의 주요계약 블록(여럿이면 모두 — 녹십자 종속회사 블록)과,
    사업의 내용이 가리키면 상세표의 '…주요계약(상세)' · '…판매계약(상세)' 블록. 블록이 없으면 None(그 해는 견주지 않는다)."""
    recs, found, none_all = [], False, True
    L = lines_of(two or "")
    for a, b in con_blocks(L):
        found = True
        ent = ""
        for k in range(a - 1, max(-1, a - 60), -1):
            if L[k] and ENTITY_LINE.match(L[k]):
                ent = re.sub(r"[\[\]]|주요\s*종속\s*회사", "", L[k]).strip()[:40]
                break
        rs, none = _parse_block(L, a, b, "other", ent, "사업의 내용")
        recs.extend(rs)
        none_all = none_all and (none or not rs)
    if dt and re.search(r"상세표\s*-?\s*\d+\s*\.?\s*[^'\"’]{0,30}(?:주요\s*계약|판매\s*계약)\s*\(?\s*상세", two or ""):
        D = lines_of(dt)
        for i, ln in enumerate(D):
            if ln and len(ln) <= 60 and re.search(r"(?:주요\s*계약|판매\s*계약)\s*[(\[]?\s*상세", ln):
                b = next((k for k in range(i + 1, len(D)) if D[k] and re.match(r"^\s*\d{1,2}\s*\.\s*\S.{0,40}[(\[]\s*상세", D[k])), len(D))
                rs, none = _parse_block(D, i, b, _kind_of(ln, "other"), "", "상세표")
                recs.extend(rs)
                found = True
                none_all = none_all and (none or not rs)
                break
    if not found:
        return None
    kept = []
    for r in recs:                                         # 두 표 · 두 갈래에 함께 적힌 같은 계약은 한 줄(_same_deal)
        if not any(_same_deal(q, r) for q in kept):
            kept.append(r)
    recs = kept
    # 지금 보고서 안에서 하나뿐인 체결일(일 단위)은 그것만으로도 별칭(이름 · 금액이 모두 바뀐 같은 계약)
    cnt = {}
    for r in recs:
        if r.get("prec") == "d":
            cnt[r["d0"]] = cnt.get(r["d0"], 0) + 1
    for r in recs:
        al = _aliases(r)
        if r.get("prec") == "d" and cnt.get(r["d0"]) == 1:
            al.add("d|%s" % r["d0"])
        r["k"] = sorted(al)
    return {"rows": recs, "none": (not recs) and none_all, "n": len(recs)}


# ── 견주기 ──────────────────────────────────────────────────────────────────────────────────────────
CON_V = 1              # 견주기 판 — 보고서사실.rules_hash 에 들어간다(캐시된 변화 목록을 다시 계산하게)
KIND_KO = {"out": "기술 수출", "in": "기술 도입", "alliance": "공동 연구 · 제휴", "sales": "판매 · 공급"}
SEC = "사업의 내용"
BAD_NAME = re.compile(r"^'?\d{2,4}\s*[.\-/년]|^[\d,.\s]+$|^[-+]?\s*\d[\d,.]*\s*%|%$|^(?:시작일|종료일|만기일|기간|합계|소계|-)$|습니다|하였|였으며|됩니다|입니다|예정됨|"
                      r"에\s*따라|있음$|주요\s*계약|경영상|체결\s*시기|계약\s*기간|계약의\s*(?:목적|내용|체결)|"
                      r"^(?:전\s*세계|글로벌|국내|해외|아시아|유럽|미국|중국|일본|북미|남미|중남미|동남아)(?:\s*\(.*\))?$")
# '경영상의 주요계약 등■ 철강 부문' 같은 머리 글(동국홀딩스) · 상대방 칸에 들어온 지역 말('아시아' — 셀트리온 2020 Takeda 영업양수)


def _bad_name(s):
    """이름 칸에 들어간 날짜 · 이름표 · 글 토막('2024년 10월 28일' · '시작일' · '발전소 준공이 하반기로 예정됨에 따라 …')."""
    u = (s or "").strip()
    return not u or len(u) > 60 or bool(BAD_NAME.search(u))


def _money_s(m):
    """금액 → 화면 글('USD 87,750,000(등급용 환율로 약 1,229억원)' · '1,500억원' · '금액 비공개')."""
    if not m:
        return "금액 없음"
    if m.get("und"):
        return "금액 비공개"
    if m["ccy"] == "KRW":
        return _won_s(m["v"])
    s = "%s %s" % (m["ccy"], "{:,.0f}".format(m["v"]))
    return s + ("(등급용 환율로 약 %s)" % _won_s(m["won"]) if m.get("won") else "")


def _won_s(v):
    """원화 — 10억 아래는 소수 한 자리 억('1.5억원' · '1.44억' 을 '1억원' 으로 반올림하지 않게), 나머지는 보고서사실.fmt_won."""
    if v is not None and 1e8 <= abs(v) < 1e9:
        return ("%.2f" % (v / 1e8)).rstrip("0").rstrip(".") + "억원"
    return fmt_won(v)


def _name(r):
    """화면 이름 — 상대방, 없거나 날짜 · 글 토막이면 품목. 둘 다 아니면 ''(새 계약으로 올리지 않는다)."""
    s = next((x for x in (r.get("party"), r.get("item")) if not _bad_name(x)), "")
    return re.sub(r"\s*(?:\(\s*주\s*\d+\s*\)|주\s*\d+\s*\)|\(\s*\*+\s*\d*\s*\))\s*", " ", s).strip()[:40]     # 'MSD 주3)(글로벌 제약사)' → 'MSD (글로벌 제약사)'


def _rev_grade(won, basis):
    """금액 ÷ TTM 매출 → TH['deal'](5% 보통 · 20% 중요 · 그 아래 작음). 매출 기준이 없으면 보통."""
    rev = (basis or {}).get("rev")
    if not won:
        return "작음", None
    if not rev or rev <= 0:
        return "보통", None
    p = won / rev * 100
    return ("중요" if p >= TH["deal"][1] else "보통" if p >= TH["deal"][0] else "작음"), p


def _renewal(r, g):
    """새 줄 r 이 짝에서 빠진 줄 g 의 갱신인가 — 상대방이 겹치고, 품목 · 내용이 비슷하고(60%), 금액이 없거나 30% 안."""
    if not (set(_pkeys(r.get("party"))) & set(_pkeys(g.get("party")))):
        return False
    a = re.sub(r"\W+", "", (r.get("item") or "") + (r.get("content") or ""))
    b = re.sub(r"\W+", "", (g.get("item") or "") + (g.get("content") or ""))
    if (a or b) and difflib.SequenceMatcher(None, a, b).ratio() < 0.6:
        return False
    ea, eb = re.sub(r"\W+", "", r.get("ent") or ""), re.sub(r"\W+", "", g.get("ent") or "")
    if ea and ea == eb and (not (a or b) or difflib.SequenceMatcher(None, a, b).ratio() >= 0.8):
        return True
    wa, wb = (r.get("tot") or {}).get("won"), (g.get("tot") or {}).get("won")
    return not (wa and wb) or abs(wa - wb) <= 0.3 * max(wa, wb)


def _counts(rows):
    cnt = {}
    for r in rows:
        for a in r.get("k") or []:
            cnt[a] = cnt.get(a, 0) + 1
    return cnt


def _pair(r, P_rows, c_cnt, p_cnt):
    """지금 줄의 짝 줄 — 양쪽에서 하나뿐인 별칭을 가장 많이 나눈 줄(줄 순서는 안 본다, 알테오젠 2025-12 순서 바뀜 · 같은 수면 짝 없음)."""
    mine = {a for a in r.get("k") or [] if c_cnt.get(a) == 1}
    best, nb, tie = None, 0, False
    for p in P_rows:
        n = sum(1 for a in p.get("k") or [] if a in mine and p_cnt.get(a) == 1)
        if n > nb:
            best, nb, tie = p, n, False
        elif n and n == nb:
            tie = True
    return None if (tie or not nb) else best


def changes(reps, i, basis=None):
    """보고서 i 의 주요계약 변화 → [(항목, 짝 번호, '직전')]. 새 계약 · 해지 · 받은 금액 · 개발 단계만 —
    빠진 줄(최근 3년 목록 · 정책상 뺌) · 이름 · 날짜 고침 · 연장 · 금액 정정 · 원화 환산 출렁임은 올리지 않는다."""
    cur = reps[i]
    F = (cur.get("facts") or {}).get("contract")
    if not F or not F.get("rows"):
        return []
    j = None
    for jj in range(i - 1, -1, -1):
        if months_between(reps[jj]["stamp"], cur["stamp"]) > MAX_GAP:
            break
        if (reps[jj].get("facts") or {}).get("contract"):
            j = jj                                       # 주요계약 블록을 찾은 가장 가까운 앞 보고서(표든 '해당사항 없음' 이든)
            break
    if j is None:
        return []
    P = reps[j]["facts"]["contract"]
    rows, P_rows = F["rows"], P.get("rows") or []
    out = []
    # 새 계약 — 앞선 어느 보고서에도 없던 줄(별칭 하나라도 겹치면 같은 계약). 짝에 표가 있으면 계약일이 짝 시점 6개월(DEAL_BACK) 전 이후,
    # 짝이 '없음'(또는 못 읽음)이면 짝 시점 뒤에 맺은 것만 — 처음 실린 표의 옛 계약은 새 계약이 아니다(셀트리온 HEM파마 2023-11 이 2025-12 에 처음)
    ever, ever_rows, ever_end = set(), [], set()
    for jj in range(0, i):
        st_ = reps[jj]["stamp"]
        for r in (((reps[jj].get("facts") or {}).get("contract") or {}).get("rows") or []):
            ever.update(r.get("k") or [])
            ever_rows.append(r)
            e_ = _date_tok(r.get("end") or "")[0]
            if r.get("term") or (e_ and e_[:7] <= st_):
                ever_end.update(r.get("k") or [])        # 앞선 보고서에서 이미 해지 · 종료로 적힌 계약 — 다시 올리지 않는다
    floor = _month_add(reps[j]["stamp"], -DEAL_BACK) if P_rows else _month_add(reps[j]["stamp"], 1)

    def seen(r):
        if set(r.get("k") or []) & ever:
            return True
        return any(_same_deal(q, r) for q in ever_rows)  # 같은 상대방 · 체결일 이레 안(보고서마다 07.29 / 07.30 으로 다르게 적은 같은 계약, 알테오젠 Sandoz)
    ceil = _month_add(cur["stamp"], 6)                 # 보고 시점 반년 넘게 뒤의 '체결일' 은 만기일 · 종료일을 잘못 읽은 것(SK 이자율스왑 2025-11-24)
    new = [r for r in rows if not seen(r) and floor <= _d0m(r) <= ceil and _name(r)]   # 이름(상대방 · 품목)이 없는 줄은 올리지 않는다
    cur_keys = {k for r in rows for k in (r.get("k") or [])}
    gone = [g for g in P_rows if not (set(g.get("k") or []) & cur_keys)]
    if gone:                                              # 짝의 옛 줄이 빠지고 같은 상대방 · 같은 내용 줄이 새 날짜로 — 갱신 · 다시 적은 날짜(3개월 단위 매입 계약 ·
        new = [r for r in new if not any(_renewal(r, g) for g in gone)]   # 해마다 새로 맺는 S/C · 임대차 갱신, 대주전자재료 · HS효성 · 넥슨게임즈 · 효성)
    n_sec = {}
    for r in rows:
        n_sec[r.get("sec")] = n_sec.get(r.get("sec"), 0) + 1
    for sec, n in n_sec.items():
        if sum(1 for r in new if r.get("sec") == sec) > max(8, 0.5 * n):
            new = [r for r in new if r.get("sec") != sec]      # 새 줄이 너무 많다 — 표 꼴이 바뀐 것(거짓 새 계약보다 빈 칸)
    graded = []
    for r in new:
        tot = r.get("tot") or {}
        if tot.get("won"):
            g, p = _rev_grade(tot["won"], basis)
        else:
            g, p = ("보통" if r.get("kind") == "out" else "작음"), None     # 금액 비공개 · 없음 — 기술 수출만 보통
        graded.append((g, p, r))
    graded.sort(key=lambda x: ({"중요": 0, "보통": 1, "작음": 2}[x[0]], -(x[1] or 0)))
    small = []
    for n, (g, p, r) in enumerate(graded):
        if g == "작음" or n >= DEAL_MAX:
            small.append(r)
            continue
        item = r.get("item") if (r.get("party") and not _bad_name(r.get("item")) and not (r.get("item") or "").startswith(_name(r)[:30])) else None
        bits = ["체결 " + r["d0"], KIND_KO.get(r.get("kind")), item, _money_s(r.get("tot"))]
        detail = " · ".join(x for x in bits if x)
        if p is not None:
            detail += " · TTM 매출의 %.1f%%" % p
        it = _item("contract", "row", g, "새 주요계약 · %s" % _name(r), detail, after=(r.get("tot") or {}).get("v"), hi=r.get("hi"), extra={"p_rev": p})
        it["sec"] = r.get("sec") or SEC
        out.append(it)
    if small:
        names = ", ".join(_name(r)[:20] for r in small[:4]) + (" 외 %d건" % (len(small) - 4) if len(small) > 4 else "")
        it = _item("contract", "row", "작음", "새 주요계약 %d건(작은 것)" % len(small), names, hi=small[0].get("hi"))
        it["sec"] = small[0].get("sec") or SEC
        out.append(it)
    # 짝 줄끼리(양쪽에서 하나뿐인 별칭으로 짝) — 해지 · 받은 금액 · 개발 단계
    if P_rows:
        c_cnt, p_cnt = _counts(rows), _counts(P_rows)
        for r in rows:
            p = _pair(r, P_rows, c_cnt, p_cnt)
            nm, sec = _name(r), r.get("sec") or SEC
            if p is None or not nm:
                continue                                  # 이름 없는 줄(표 꼴이 흔들린 줄)은 견주지 않는다
            e_now = _date_tok(r.get("end") or "")[0]
            e_was = _date_tok(p.get("end") or "")[0]
            ended = bool(e_now and not e_was and e_now[:7] <= cur["stamp"] and not AMEND_RE.search(r.get("end") or "") and not p.get("term"))
            # 짝이 이미 진행단계 · 비고에 해지 · 종료를 적었고 이번엔 종료일 칸만 채웠으면 새 해지가 아니다(유한 베링거 · 에스티팜 Multiverse)
            termed = bool(r.get("term") and not p.get("term"))
            if (ended or termed) and not (set(r.get("k") or []) & ever_end):
                expired = ended and not termed and re.search(r"만료", r.get("end") or "")
                if r.get("kind") in ("out", "in") and not expired:
                    g, pr = _rev_grade((r.get("tot") or {}).get("won"), basis)
                    g = "중요" if g == "중요" else "보통"            # 기술 수출 · 도입의 해지는 적어도 보통
                else:
                    g, pr = "작음", None
                why = ("종료일 %s → %s" % ((p.get("end") or "-")[:30], (r.get("end") or "")[:30])) if ended else (r.get("tt") or r.get("stage") or "")[:120]
                bits = [KIND_KO.get(r.get("kind")), ("체결 " + r["d0"]) if r.get("d0") else None, why]
                it = _item("contract", "row", g, "계약 해지 · 종료 · %s" % nm, " · ".join(x for x in bits if x), hi=r.get("hi"), extra={"p_rev": pr})
                it["sec"] = sec
                out.append(it)
                continue
            a, b = p.get("recv") or {}, r.get("recv") or {}
            ta, tb = (p.get("tot") or {}).get("v"), (r.get("tot") or {}).get("v")
            fx = bool(a.get("v") and b.get("v") and ta and tb and tb != ta and abs(b["v"] / a["v"] - tb / ta) < 0.02)
            if a.get("v") and b.get("v") and a.get("ccy") == b.get("ccy") and a["v"] * 1.05 <= b["v"] <= a["v"] * 20 and not fx:
                # 5% 아래는 같은 외화 금액의 기말 환율 환산 출렁임이 많다(에스티큐브 1,347 → 1,389백만원 = USD 1,000,000 그대로)
                dv = b["v"] - a["v"]                          # 받은(또는 낸) 금액이 늘었다 — 같은 통화일 때만 · 줄어든 것은 정의 바꿈이 많아 안 본다 ·
                #                                               스무 배 넘게 뛴 것은 단위 · 칸이 바뀐 것(이수화학 USD 1 → 1,000,000)
                dwon = dv if b["ccy"] == "KRW" else (dv * FX_GRADE[b["ccy"]] if b["ccy"] in FX_GRADE else None)
                g, p_rev, _ = grade_size(dwon, basis) if dwon else ("보통", None, None)
                plus = fmt_won(dv) if b["ccy"] == "KRW" else "%s %s" % (b["ccy"], "{:,.0f}".format(dv))
                it = _item("contract", "num", g, "받은 · 낸 계약금 늘어남 · %s" % nm, "%s → %s (+%s)" % (_money_s(a), _money_s(b), plus),
                           before=a["v"], after=b["v"], hi=r.get("hi"), extra={"p_rev": p_rev})
                it["sec"] = sec
                out.append(it)
            ra, rb = p.get("rank") or 0, r.get("rank") or 0
            if _wf(p.get("stage")) == _wf(r.get("stage")) or not _wf(p.get("stage")) or not _wf(r.get("stage")):
                ra = rb = 0                               # (프레스티지 PHARMAPARK · 대웅 Oxapharma — 병합 칸 · 빈 칸)
            if ra > 0 and rb >= math.ceil(ra) + 1:
                # 한 단계 넘게 올랐을 때만 — '2상 준비 · IND 승인'(3.5) → '2상 진행'(4) 같은 반 단계는 칸이 글을 늦게 따라온 것이 많다(강스템바이오텍 · 한미 어퍼메드)
                it = _item("contract", "txt", "보통" if rb >= 6 else "작음", "개발 단계 · %s" % nm,
                           "%s → %s" % ((p.get("stage") or "")[:80], (r.get("stage") or "")[:80]), hi=r.get("hi"))
                it["sec"] = sec
                out.append(it)
    return [(it, j, "직전") for it in out]
