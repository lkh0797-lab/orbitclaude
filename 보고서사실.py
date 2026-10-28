# -*- coding: utf-8 -*-
"""
보고서 사실 — 정기보고서의 표에서 사실을 읽어 직전(또는 전년 동기) 보고서와 맞댄다 (궤도 탭, 2026-10-28).

궤도 · 변화 브리핑 · 분기 변화는 모두 문장을 맞댄다 — 표 칸(18자 미만 · 숫자)은 잡음으로 버린다. 그래서 생산능력 · 가동률 · 연구개발비 ·
등기임원 · 직원 수 · 최대주주 지분 · 발행주식 · 사업목적 · 제재 · 계열회사 수 · 설비 투자 계획이 바뀌어도 화면에 없었다.
여기 함수는 순수 함수(파일 · 네트워크 없음). 서버(서버.facts_view)가 원문을 읽어 extract() 를 부르고, 보고서를 시점순으로 compare() 에 넘긴다.

  extract(texts)        {섹션 표준명: 원문} → 한 보고서의 사실 dict (키 = FACTS 의 키, 없으면 빠진다)
  compare(reps, basis)  시점순 [{rcept, stamp, label, facts}] → 보고서마다 변화 목록(비교 짝 · 등급 · 원문 형광펜 문자열)
  rules_hash()          문턱 · 규칙의 지문(바꾸면 RULES_LOG 한 줄 + FROZEN 새로)

원문 꼴(수집기 strip_markup): 표의 칸은 한 줄에 하나, 빈 줄은 행 경계이기도 하고 칸 안 줄바꿈이기도 하다(2019 이전은 칸마다 빈 줄).
그래서 빈 줄을 믿지 않는다 — 칸(빈 줄 아닌 줄)의 순서 위에서 닻(성별 · 출생년월 · '최대주주 본인' · 날짜 · 라벨)으로 행을 잡는다.

어기지 않을 것: 생성 문장 없음(제목 · 상세는 고정 틀 + 숫자 · 원문 칸) · 사실이 양쪽 보고서에 다 있을 때만 변화 · 문턱은 미리 정하고 결과 보고 안 바꿈 ·
오른다 내린다 좋다 나쁘다 없음.
"""
import hashlib
import json
import re

VERSION = 2            # 읽기 판(캐시 지문) — 규칙 지문(rules_hash)과는 별개. 2(2026-10-28 리뷰): 등기임원여부 칸 없는 행 제외(SK하이닉스 미등기 145명) ·
#                        최대주주 첫 표만(BNK · 풍산홀딩스 지분 두 배) · 끊긴 이름('SK스퀘어' / '㈜') · 직원 수 산식(정규직 + 기간제 = 합계) · 연구개발비 이름 붙은 합계 먼저 ·
#                        원 단위만 · 100배 섞임 비움 · 머리 순번이 거꾸로면 하위 목록(BNK 제재) · 사업목적 칸 이어 붙이기 · 투자 줄 빈 뼈대 버림 · 기관 이름 잇기 조건 ·
#                        편집기 찌꺼기 · 표 칸은 글이 아님 · 쉼표에서 끊긴 숫자 잇기 · 생산능력 키 = 앞 칸 이어받기(합계 줄 버림) · 표 머리 뒤에서만 · 대표이사후보추천위원 아님
FROZEN = "20261028"
RULES_LOG = [("20261028", "사실 14가지 · 문턱 · 비교 짝(자산 꼴 = 시점순 직전 · 흐름 꼴 = 전년 동기) · 등급을 정함(자료를 받은 날 · 외부 검증 없음)"),
             ("20261028", "리뷰 반영(같은 날, 문턱 숫자는 그대로) — 자산 꼴 짝은 15개월(MAX_GAP) 안의 직전만 · 기타비상무이사 · 비상임이사는 '기타'(작음) · "
                          "최대주주 변동현황 글이 새로 생기면 보통(표의 최대주주 변경이 중요) · 제재 금액 모름은 과징금 · 고발 말이 있을 때만 보통 · "
                          "흐름 꼴은 누적/연간 기준이 같고 20배(UNIT_JUMP) 안일 때만 · 계열회사 수는 개수와 %(affil_pct 5/15) 둘 다 · "
                          "발행주식 정확한 정수 배는 액면분할 · 병합일 수 있다고 덧붙임 · 연구개발비 ÷ 매출 문턱은 수준에 비례(25% · 50%), 100% 넘으면 안 견줌 · "
                          "제재는 고발 · 영업정지 같은 말이 있으면 금액이 작아도 보통")]

# ── 문턱(미리 정함) — (보통, 중요). 그 아래는 변화로 치지 않는다(사실 궤적 표에는 값이 그대로 보인다) ─────────────────────
TH = {
    "emp": (10.0, 30.0),          # 직원 수 변화 %
    "owner_total": (1.0, 3.0),    # 최대주주 측(특수관계인 포함) 지분율 %p
    "owner_self": (0.5, 3.0),     # 최대주주 본인 지분율 %p
    "shares": (1.0, 5.0),         # 발행주식총수(보통주) %
    "capa": (20.0, 50.0),         # 생산능력 %(전년 동기)
    "util": (10.0, 20.0),         # 가동률 %p(전년 동기)
    "rnd": (20.0, 50.0),          # 연구개발비 %(전년 동기)
    "rnd_ratio": (1.0, 3.0),      # 연구개발비 ÷ 매출 %p(전년 동기)
    "affil": (2, 5),              # 계열회사 수 차이(개) — 그리고 affil_pct 이상
    "affil_pct": (5.0, 15.0),     # 계열회사 수 변화 %(2026-10-28 리뷰 반영 — 기업집단 전체 수라서)
}
# 금액의 크기(변화 브리핑 INV_MAT 과 같은 잣대): 중요 = 영업이익 10%↑ 또는 매출 2%↑ · 작음 = 영업이익 2% · 매출 0.5% 미만
SIZE_BIG = (10.0, 2.0)
SIZE_SMALL = (2.0, 0.5)
MAX_GAP = 15           # 달 — 자산 꼴의 비교 짝은 이 안의 직전 보고서만(2026-10-28 리뷰 반영, RULES_LOG 둘째 줄)

GRADES = ("작음", "보통", "중요")
# 사실마다: 분류(cat) · 비교 짝(mode: stock = 시점순 직전 보고서 · flow = 같은 종류 전년 동기) · 화면 이름
FACTS = {
    "emp":       {"cat": "사람",     "mode": "stock", "name": "직원 수",             "sec": "임원 및 직원 등에 관한 사항"},
    "exec":      {"cat": "사람",     "mode": "stock", "name": "등기임원",             "sec": "임원 및 직원 등에 관한 사항"},
    "owner":     {"cat": "지배구조", "mode": "stock", "name": "최대주주 지분",         "sec": "주주에 관한 사항"},
    "shares":    {"cat": "지배구조", "mode": "stock", "name": "발행주식총수",          "sec": "회사의 개요"},
    "rnd":       {"cat": "연구개발", "mode": "flow",  "name": "연구개발비",           "sec": "사업의 내용"},
    "capa":      {"cat": "생산·설비", "mode": "flow",  "name": "생산능력",             "sec": "사업의 내용"},
    "util":      {"cat": "생산·설비", "mode": "flow",  "name": "가동률",               "sec": "사업의 내용"},
    "capex":     {"cat": "생산·설비", "mode": "stock", "name": "설비 투자 계획",        "sec": "사업의 내용"},
    "affil":     {"cat": "계열",     "mode": "stock", "name": "계열회사 수",           "sec": "계열회사 등에 관한 사항"},
    "purpose":   {"cat": "사업·정관", "mode": "stock", "name": "정관 사업목적",         "sec": "회사의 개요"},
    "charter":   {"cat": "사업·정관", "mode": "stock", "name": "정관 변경",            "sec": "회사의 개요"},
    "sanction":  {"cat": "제재",     "mode": "stock", "name": "제재",                 "sec": "그 밖에 투자자 보호를 위하여 필요한 사항"},
    "txt":       {"cat": "사업·조직", "mode": "stock", "name": "회사가 적은 변동",       "sec": None},
}
TXT_HEADS = [   # (키, 섹션, 머리 정규식, 화면 이름, 없다가 생기면 등급)
    ("newbiz",      "이사의 경영진단 및 분석의견", r"신규\s*사업\s*(?:및|과)\s*중단\s*사업|신규\s*사업\s*및",         "신규 사업 · 중단 사업", "보통"),
    ("org",         "이사의 경영진단 및 분석의견", r"조직의\s*변경",                                               "조직의 변경",           "보통"),
    ("merger",      "회사의 개요",                 r"합병\s*등에\s*관한|합병\s*,\s*분할|합병\s*및\s*분할",             "합병 · 분할 · 영업 양수도", "보통"),
    ("bizchange",   "회사의 개요",                 r"업종\s*또는\s*주된\s*사업의\s*변화|주된\s*사업의\s*변화",         "업종 · 주된 사업의 변화", "보통"),
    ("ownerchange", "주주에 관한 사항",            r"^\s*\d{1,2}\s*\.\s*최대주주\s*(?:의\s*)?변동\s*(?:현황|내역)",   "최대주주 변동",         "보통"),
    ("rename",      "회사의 개요",                 r"상호의\s*변경",                                               "상호 변경",             "작음"),
]
SECS = sorted({v["sec"] for v in FACTS.values() if v["sec"]} | {h[1] for h in TXT_HEADS})

# ── 칸 · 머리 ──────────────────────────────────────────────────────────────────────────────────────
NUM_RE = re.compile(r"^[(（]?\s*([△▲\-−]?)\s*(\d[\d,]*(?:\.\d+)?)\s*[)）]?\s*(%|[가-힣A-Za-z㎡㎥]{0,3})$")
DATE_RE = re.compile(r"^\d{4}\s*[.년\-/]\s*\d{1,2}(?:\s*[.월\-/]\s*\d{1,2}\s*일?)?\.?$")
DATE_CELL = re.compile(r"^(\d{4})\s*[.년\-/]\s*(\d{1,2})\s*[.월\-/]\s*(\d{1,2})\s*일?\.?$")
YM_CELL = re.compile(r"^\d{4}\s*[.년\-/]\s*\d{1,2}\s*월?\.?$")
BAD_SUF = ("년", "월", "일", "기", "회", "차", "호", "조", "항", "분기")
UNIT_RE = re.compile(r"단\s*위\s*[:：]?\s*([^)\]\n]{1,30})")
UNIT_MUL = (("조원", 1e12), ("억원", 1e8), ("천만원", 1e7), ("백만원", 1e6), ("백만", 1e6), ("천원", 1e3), ("원", 1.0))
STUB_RE = re.compile(r"기재하지\s*않습니다|기재\s*예정")
NONE_RE = re.compile(r"해당\s*사항\s*(?:이\s*)?없|변동\s*(?:사항|내역)?[은이]?\s*없|변동이\s*발생하지\s*않|변동\s*없|없습니다|없음\s*$|^\s*-\s*$")
SENT_END = re.compile(r"(?<=[다음함됨임요])\.\s*")
RESIDUE_RE = re.compile(r"◆click◆|\d{5}#\*?_|\.dsl\b|삽입$")          # DART 편집기 찌꺼기('◆click◆『최대주주 변동내역』 삽입' · '11011#*_수주상황.dsl')
SKEL_RE = re.compile(r"[\s\d,.()\[\]㈜·ㆍ\-~%:;'\"“”‘’]")
HEAD_WORDS = re.compile(r"^(?:구\s*분|부\s*문|사\s*업\s*부\s*문|품\s*목|주요\s*품목|사업소|수량|금액|성\s*명|관\s*계|주식의\s*종류|비\s*고|합\s*계|총\s*계|소\s*계|계|"
                        r"제\s*\d+\s*기.*|당기.*|전기.*|전전기.*|\d{4}년.*|기준일.*|\(단위.*|\(기준일.*)$")


def numcell(s):
    """칸 하나 → {v, pct, suf, raw} 또는 None. 날짜(2025.07.26) · 제N기 · '2019년' 같은 것은 숫자가 아니다. 괄호 · △ · ▲ · − 는 음수."""
    t = (s or "").strip()
    if not t:
        return None
    u = t.replace(" ", "")
    if DATE_RE.match(u) or re.match(r"^제\d+기", u) or re.match(r"^'\d{2}", u):
        return None
    m = NUM_RE.match(u)
    if not m:
        return None
    sign, body, suf = m.groups()
    if suf in BAD_SUF:
        return None
    try:
        v = float(body.replace(",", ""))
    except ValueError:
        return None
    if sign or u.startswith(("(", "（")):
        v = -v
    return {"v": v, "pct": suf == "%", "suf": suf, "raw": t}


def unit_mul(line):
    """'(단위 : 백만원, %)' → 1e6. 외화 · 명 · 주 · 대 처럼 원이 아니면 None."""
    m = UNIT_RE.search(line or "")
    if not m:
        return None
    u = m.group(1).replace(" ", "")
    if re.search(r"달러|USD|US\$|\$|EUR|유로|JPY|엔|위안|CNY|RMB", u):
        return None
    for k, mul in UNIT_MUL:
        if k in u:
            return mul
    return None


def head_level(ln):
    """머리글 단계 — 0 로마숫자 · 1 '3.' · 2 '가.' · 3 '(1)' '1)' '[표 이름]' '(가동률)'. 머리가 아니면 None. 70자 넘는 줄은 본문."""
    s = (ln or "").strip()
    if not s or len(s) > 70:
        return None
    if re.match(r"^[IVXⅠ-Ⅻ]+\s*\.\s*\S", s):
        return 0
    if re.match(r"^\d{1,2}\s*\.\s*[가-힣A-Za-z(\[]", s):
        return 1
    if re.match(r"^[가나다라마바사아자차카타파하]\s*\.\s*\S", s):
        return 2
    if re.match(r"^(?:\(\s*\d{1,2}\s*\)|\d{1,2}\s*\))\s*\S", s):
        return 3
    if re.match(r"^\([가-힣A-Za-z\s·ㆍ,/]{2,24}\)$", s) and not re.match(r"^\((?:단위|기준일)", s):
        return 3
    if re.match(r"^\[[^\]]{2,40}\]$", s):
        return 3
    return None


HEAD_MARK_DOT = re.compile(r"^[가나다라마바사아자차카타파하]\.$")                       # '라.'  + 다음 줄 '미등기임원 현황'
HEAD_MARK_BARE = re.compile(r"^(?:[가나다라마바사아자차카타파하]|\d{1,2}|[IVXⅠ-Ⅻ]+)$")   # '마'   + 다음 줄 '. 합병 등에 관한 사항'


SPLIT_NUM_HEAD = re.compile(r"^[△▲\-]?\d{1,3}(?:,\d{3})*,$")      # '370,362,' — 다음 줄 '093' 과 한 숫자(삼성 2021-03 생산능력)
SPLIT_NUM_TAIL = re.compile(r"^\d{3}(?:,\d{3})*$")


def lines_of(text):
    """줄 목록 — 머리글이 '라.' / '미등기임원 현황' 또는 '마' / '. 합병 등에 관한 사항' 처럼 두 줄로 끊긴 것(2021~2023 삼성)은 한 줄로 잇는다.
    표 칸 '1' · '남' 같은 한 글자 줄은 잇지 않는다(다음 줄이 '.' 로 시작할 때만). 쉼표에서 끊긴 숫자('370,362,' / '093')도 잇는다."""
    L = [ln.rstrip("\r").strip() for ln in (text or "").split("\n")]
    out, i = [], 0
    while i < len(L):
        ln = L[i]
        if SPLIT_NUM_HEAD.match(ln):
            j = i + 1
            while j < len(L) and j <= i + 2 and not L[j]:
                j += 1
            if j < len(L) and SPLIT_NUM_TAIL.match(L[j]):
                out.append(ln + L[j])
                i = j + 1
                continue
        if HEAD_MARK_DOT.match(ln) or HEAD_MARK_BARE.match(ln):
            j = i + 1
            while j < len(L) and j <= i + 2 and not L[j]:
                j += 1
            nxt = L[j] if j < len(L) else ""
            ok = bool(nxt) and len(nxt) <= 120 and (nxt.startswith(".") if HEAD_MARK_BARE.match(ln) else
                                                     (numcell(nxt) is None and head_level(nxt) is None and nxt not in ("-", "−")))
            if ok:
                mark = ln if ln.endswith(".") else ln + "."
                tail = nxt[1:].strip() if nxt.startswith(".") else nxt
                out.append(mark + " " + tail)
                i = j + 1
                continue
        out.append(ln)
        i += 1
    return out


LETTERS = "가나다라마바사아자차카타파하"
HEAD_NUM = re.compile(r"^\s*(\d{1,2})\s*\.")
HEAD_LET = re.compile(r"^\s*([가나다라마바사아자차카타파하])\s*\.")


def _head_order(ln, lv):
    """머리의 순번 — 단계 1 은 숫자, 단계 2 는 가나다 자리. 없으면 None."""
    if lv == 1:
        m = HEAD_NUM.match(ln or "")
        return int(m.group(1)) if m else None
    if lv == 2:
        m = HEAD_LET.match(ln or "")
        return LETTERS.index(m.group(1)) if m else None
    return None


def find_block(lines, start_rx, max_len=80, min_lines=0, stop_rx=None, at=0):
    """start_rx 가 맞는 첫 줄(길이 ≤ max_len)부터, 그보다 낮거나 같은 단계의 다음 머리(또는 stop_rx) 앞까지 [a, b). 없으면 None.
    시작 머리가 머리 꼴이 아니면(표 안 라벨) 단계 3 으로 본다. min_lines 안에서는 멈추지 않는다(머리 바로 아래 '1) 같은 제목' 때문).
    순번이 거꾸로 가는 머리는 하위 목록이다 — '3. 제재 등과 관련된 사항' 아래의 '1. 제재현황'(BNK) · '다. 자본관리' 아래 '1. 영업이익'(HD) 에서 멈추지 않는다.
    같은 단계는 시작 머리의 순번보다 큰 것, 윗 단계(숫자)는 시작 앞 가장 가까운 숫자 머리의 순번보다 큰 것만 멈춘다."""
    rx = re.compile(start_rx) if isinstance(start_rx, str) else start_rx
    srx = re.compile(stop_rx) if isinstance(stop_rx, str) else stop_rx
    a = next((i for i in range(at, len(lines)) if len(lines[i]) <= max_len and rx.search(lines[i])), None)
    if a is None:
        return None
    lv = head_level(lines[a])
    lv = 3 if lv is None else lv
    own = _head_order(lines[a], lv)
    parent = own if lv == 1 else None
    if parent is None:
        for i in range(a - 1, -1, -1):
            if head_level(lines[i]) == 1:
                parent = _head_order(lines[i], 1)
                break
            if head_level(lines[i]) == 0:
                break
    b = len(lines)
    for j in range(a + 1, len(lines)):
        if j - a < min_lines:
            continue
        if srx is not None and len(lines[j]) <= max_len and srx.search(lines[j]):
            b = j
            break
        hl = head_level(lines[j])
        if hl is None or hl > lv:
            continue
        o = _head_order(lines[j], hl)
        if hl == 1 and parent is not None and o is not None and o <= parent:
            continue                                   # 숫자 머리가 거꾸로 — 하위 목록
        if hl == 2 and lv == 2 and own is not None and o is not None and o <= own:
            continue                                   # 가나다 머리가 거꾸로 — 하위 목록
        b = j
        break
    return a, b


def cells(lines, a=0, b=None):
    """빈 줄을 뺀 (줄 번호, 칸) 목록."""
    b = len(lines) if b is None else b
    return [(i, lines[i]) for i in range(a, b) if lines[i]]


def run_after(cs, k, max_n=12, skip_nonnum=0):
    """cs[k] 다음부터 이어지는 숫자 칸들(‘-’ · ‘〃’ 는 건너뛰되 끊지 않음). 숫자 앞에 숫자 아닌 칸을 skip_nonnum 개까지 허용."""
    out, j, skipped = [], k + 1, 0
    while j < len(cs) and len(out) < max_n:
        c = cs[j][1]
        if c in ("-", "−", "〃", "해당없음", "해당사항없음"):
            j += 1
            continue
        n = numcell(c)
        if n is None:
            if not out and skipped < skip_nonnum:
                skipped += 1
                j += 1
                continue
            break
        out.append(n)
        j += 1
    return out


def unit_above(cs, k, span=60):
    """칸 k 위로 span 칸 안의 '(단위 …)' 줄 → 원 단위 배수(없으면 None)."""
    for j in range(k - 1, max(-1, k - span), -1):
        if "단위" in cs[j][1]:
            return unit_mul(cs[j][1])
    return None


def skel(s):
    return SKEL_RE.sub("", s or "")


def corp_key(name):
    """회사 이름 견주기 — ㈜ · (주) · 주식회사 · 띄어쓰기 · 문장부호를 지운다('HD현대(주)' = 'HD현대㈜' = '에이치디현대 주식회사' 는 아니다)."""
    u = re.sub(r"㈜|\(주\)|주식회사|\(유\)|유한회사", "", name or "")
    return skel(u).lower()


def sentences(text):
    return [x.strip() for x in SENT_END.split(text or "") if x and x.strip()]


# ── 사실 읽기 ──────────────────────────────────────────────────────────────────────────────────────
def is_stub(text):
    return not text or (len(text) < 2000 and STUB_RE.search(text) is not None)


TENURE_RE = re.compile(r"^\d+(?:\.\d+)?\s*(?:년(?:\s*\d+\s*개월)?|개월)$|^\d{1,2}\.\d+$")


def _emp_slots(cs, k, max_n=12):
    """'합 계' 칸 다음 칸들 → [(값, 원문)] 과 근속연수 칸의 자리. '-' 는 0, 근속연수('8.5' · '18년 4개월' · '13개월')에서 멈춘다. 글 칸이 오면 멈춘다."""
    out, tenure = [], None
    for j in range(k + 1, min(len(cs), k + 1 + max_n)):
        c = cs[j][1].strip()
        u = c.replace(" ", "")
        if u in ("-", "−", "〃"):
            out.append((0, c))
            continue
        if TENURE_RE.match(u) and out:
            tenure = len(out)
            break
        n = numcell(c)
        if n is None or n["pct"] or "." in n["raw"]:
            break
        out.append((int(n["v"]), c))
    return out, tenure


def fact_emp(text):
    """직원 등의 현황 표의 '합 계' 행 → 직원 수.
    합계 칸은 산식으로 찾는다 — 오늘 꼴 [정규직 · 단시간 · 기간제 · 단시간 · 합계] 는 정규직 + 기간제 = 합계, 옛 꼴은 앞 칸들의 합 = 합계.
    산식이 안 맞으면 근속연수 칸 앞의 가장 큰 정수. 둘 다 안 되면 비운다(정규직 수를 직원 수로 읽던 것 — 하이트진로 '18년 4개월' 꼴, 2026-10-28 리뷰)."""
    L = lines_of(text)
    # '1. 임원 및 직원의 현황' 은 임원 표까지 덮는다 — 그 안 첫 '합 계'(현대로템 2017-09 21,250 + 4,778 = 26,028, 산식까지 맞음)를 직원 수로 읽던 것. 직원 소머리에서만 시작
    blk = find_block(L, r"(?<!및\s)(?<!및)직원\s*(?:등\s*)?(?:의\s*)?현황", max_len=50, min_lines=3)
    if not blk:
        return None
    cs = cells(L, *blk)
    for k, (i, c) in enumerate(cs):
        if not re.match(r"^(?:합\s*계|총\s*계)$", c):
            continue
        slots, tenure = _emp_slots(cs, k)
        v = [s[0] for s in slots]
        pick = None
        if len(v) >= 5 and v[4] > 0 and abs(v[0] + v[2] - v[4]) <= 1:
            pick = 4
        else:
            for p in range(2, min(len(v), 7)):                  # 옛 꼴 · [남 · 여 · 계] — 앞 칸들(양수 둘 이상)의 합 = 이 칸
                if v[p] > 0 and abs(sum(v[:p]) - v[p]) <= 1 and sum(1 for x in v[:p] if x > 0) >= 2:
                    pick = p
                    break
        if pick is None and tenure == 1 and v and v[0] > 0:
            pick = 0                                            # 합계 하나만 적은 꼴
        if pick is None:
            continue                                            # 칸만 늘어놓고 합계가 없는 꼴(SK하이닉스 2013-03 '8,067 · 11,929 · 173') — 비운다
        return {"v": v[pick], "raw": slots[pick][1], "line": cs[k][0]}
    return None


NAME_KO = re.compile(r"^[가-힣]{2,5}$")
NAME_EN = re.compile(r"^[A-Za-z][A-Za-z .\-']{1,30}$")
NAME_STOP = {"성명", "성별", "직위", "구분", "선임", "해임", "재선임", "신규", "임원", "직원", "합계", "소계", "상근", "비상근", "사내이사", "사외이사", "감사", "이사",
             "대표", "본인", "계", "총계", "담당", "업무", "경력", "주요경력", "기타", "없음", "해당없음", "남", "여", "등기임원", "미등기임원", "사장", "부사장", "전무", "상무"}
GENDER = ("남", "여")
REG_RE = re.compile(r"미등기|등기임원|사내이사|사외이사|기타비상무|비상무이사|비상임이사|감사(?:위원)?$|감사$|감\s+사$")
CEO_RE = re.compile(r"대표\s*이사(?!\s*(?:후보|추천|선임|평가|위원))|\bCEO\b|대표\s*집행|각자\s*대표|공동\s*대표")   # '대표이사후보추천위원'(KB금융 사외이사) 은 아니다
PAST_RE = re.compile(r"^(?:ㆍ|·|-|\s)*(?:前|\(전\)|전\)|전\s|엑스)")


def _name(c):
    u = re.sub(r"[\s·ㆍ]", "", c or "")
    if NAME_KO.match(u) and u not in NAME_STOP:
        return u
    if NAME_EN.match((c or "").strip()):
        return (c or "").strip()
    return None


def fact_exec(text):
    """등기임원 표 → [{name, pos, reg(사내·사외·감사·기타), ceo}]. 닻 = [성명][남|여][YYYY.MM] (성별 없는 옛 꼴은 [성명][YYYY.MM]).
    미등기임원 표(머리 '나. 미등기임원')는 들어오지 않게 블록을 끊고, 한 표에 섞인 옛 꼴은 등기임원여부 칸으로 거른다."""
    L = lines_of(text)
    blk = find_block(L, r"등기\s*임원|임원\s*(?:의\s*)?현황", max_len=40, min_lines=6,
                     stop_rx=r"^(?:[가나다라마바사아자차카타파하]\s*\.|\d{1,2}\s*\))\s*.*(?:미등기|직원|선임\s*후보|해임\s*대상|겸직|보수)")
    if not blk:
        return None
    cs = cells(L, *blk)
    anchors = []
    for k in range(1, len(cs) - 1):
        c = cs[k][1]
        if c in GENDER and YM_CELL.match(cs[k + 1][1].replace(" ", "")):
            nm = _name(cs[k - 1][1])
            if nm:
                anchors.append((k - 1, k + 2, nm))
        elif YM_CELL.match(c.replace(" ", "")) and cs[k - 1][1] not in GENDER:
            nm = _name(cs[k - 1][1])
            if nm and not (k >= 2 and cs[k - 2][1] in GENDER):
                anchors.append((k - 1, k + 1, nm))
    rows, seen = [], set()
    for idx, (k0, k1, nm) in enumerate(anchors):
        end = anchors[idx + 1][0] if idx + 1 < len(anchors) else min(len(cs), k1 + 24)
        body = [cs[j][1] for j in range(k1, end)]
        if len(body) < 3:
            continue
        pos = body[0]
        reg_cell = next((x for x in body[:4] if REG_RE.search(x)), "")
        if not reg_cell or "미등기" in reg_cell:
            continue                      # 등기임원여부 칸이 없는 행 = 미등기임원 표(SK하이닉스 2017 · 2020 은 머리 없이 145명이 이어진다) · 미등기 표시 행
        # 대표이사는 직위 · 등기임원여부 · 담당업무(상근여부 바로 뒤 칸)에서만 — 주요경력의 '前 ○○ 대표이사' 는 아니다
        stay = next((n for n, x in enumerate(body[:4]) if re.match(r"^(?:상근|비상근)$", x.replace(" ", ""))), None)
        duty = body[stay + 1] if stay is not None and stay + 1 < len(body) else ""
        ceo = any(CEO_RE.search(x) and not PAST_RE.match(x) for x in (pos, reg_cell, duty))
        u = (pos + "|" + reg_cell).replace(" ", "")
        if "사외" in u:
            reg = "사외"
            ceo = False                                    # 사외이사는 대표이사가 아니다
        elif re.search(r"기타비상무|비상무|비상임", u) and not ceo:
            reg = "기타"                                   # 기타비상무이사 · 비상임이사 — '이사' 가 들어 있어도 사내이사가 아니다(BNK 2022-03, 리뷰)
        elif "감사" in u and "감사위원" not in u:
            reg = "감사"
        elif re.search(r"사내이사|등기임원|대표이사|이사|회장|사장|부사장|전무|상무|CEO|COO|CFO", u):
            reg = "사내"
        else:
            reg = "기타"
        if nm in seen:
            continue
        seen.add(nm)
        rows.append({"name": nm, "pos": pos[:20], "reg": reg, "ceo": bool(ceo), "line": cs[k0][0]})
    if not rows:
        return None
    return {"rows": rows, "n": len(rows), "ceo": [r["name"] for r in rows if r["ceo"]]}


OWNER_SELF = re.compile(r"^(?:최대주주\s*본인|본인|최대주주)$")
OWNER_TOTAL = re.compile(r"^(?:계|합\s*계|총\s*계)$")
KIND_COMMON = re.compile(r"보통|의결권\s*있|기명식")
KIND_ANY = re.compile(r"보통|우선|종류|의결권|기명|주식")


def _owner_nums(cs, k):
    """닻 칸 k 다음: (주식 종류 칸?) + 숫자 4개(기초 주식수 · 지분율 · 기말 주식수 · 지분율). '-' 는 0."""
    j, kind = k + 1, ""
    if j < len(cs) and numcell(cs[j][1]) is None and cs[j][1] not in ("-", "−"):
        if KIND_ANY.search(cs[j][1]):
            kind = cs[j][1].replace(" ", "")
            j += 1
        else:
            return None, kind
    nums = []
    while j < len(cs) and len(nums) < 4:
        c = cs[j][1]
        if c in ("-", "−"):
            nums.append({"v": 0.0, "raw": c})
            j += 1
            continue
        n = numcell(c)
        if n is None:
            break
        nums.append(n)
        j += 1
    return (nums if len(nums) == 4 else None), kind


def fact_owner(text):
    """최대주주 및 특수관계인 표 → 최대주주 이름 · 본인 기말 지분율(보통주 행 합) · '계' 행 기말 지분율, 기초도 같이.
    첫 표 하나만 읽는다 — '계' 행을 먹었거나, 본인 행 뒤에 새 머리 · 새 '(기준일' · 이름이 다른 본인 행이 나오면 끝(최대주주의 최대주주 표 ·
    보고기간 뒤 기준일 표를 더해 지분이 두 배가 되던 것 — BNK 2019-09 · 풍산홀딩스 2022-12, 2026-10-28 리뷰)."""
    L = lines_of(text)
    blk = find_block(L, r"최대주주\s*(?:및|와)\s*(?:그\s*)?특수관계인", max_len=60, min_lines=8)
    cs = cells(L, *blk) if blk else cells(L)
    name, self1, self0, sh, total1, total0, line = None, 0.0, 0.0, 0.0, None, None, None
    got_self = False
    for k, (i, c) in enumerate(cs):
        u = c.replace(" ", "")
        hl = head_level(c) if got_self else None
        if got_self and (u.startswith("(기준일") or (hl is not None and (hl <= 2 or c.startswith("[") or re.match(r"^(?:\(\s*\d{1,2}\s*\)|\d{1,2}\s*\))", c)))):
            break                                      # 새 머리 · 새 표 — '(우선주)' 같은 괄호 칸은 머리로 보지 않는다
        if OWNER_SELF.match(u) and k >= 1:
            nums, kind = _owner_nums(cs, k)
            if nums is None or (kind and not KIND_COMMON.search(kind)):
                continue
            nm = re.sub(r"\s+", "", cs[k - 1][1])
            if len(corp_key(nm)) < 2 and k >= 2 and numcell(cs[k - 2][1]) is None and len(cs[k - 2][1]) <= 30:
                nm = re.sub(r"\s+", "", cs[k - 2][1]) + nm          # 'SK스퀘어' / '㈜' 처럼 칸 안에서 끊긴 이름(SK하이닉스 2024-09)
            if name is None:
                name, line = nm, cs[k - 1][0]
            elif corp_key(re.sub(r"\(.*?\)$", "", nm)) != corp_key(re.sub(r"\(.*?\)$", "", name)):
                break                                  # 다른 이름의 '본인' — 다른 표(최대주주의 최대주주)
            self0 += nums[1]["v"]
            self1 += nums[3]["v"]
            sh += nums[2]["v"]
            got_self = True
        elif OWNER_TOTAL.match(u) and got_self and total1 is None:
            nums, kind = _owner_nums(cs, k)
            if nums is None or (kind and not KIND_COMMON.search(kind)):
                continue
            total0, total1 = nums[1]["v"], nums[3]["v"]
            break                                      # 첫 표의 '계' 까지
    if not got_self or name is None or not (0 <= self1 <= 100):
        return None
    if total1 is not None and not (0 <= total1 <= 100 and total1 + 0.01 >= self1):
        total1, total0 = None, None
    return {"name": name, "nkey": corp_key(name), "self": round(self1, 2), "self0": round(self0, 2), "total": (round(total1, 2) if total1 is not None else None),
            "total0": (round(total0, 2) if total0 is not None else None), "shares": sh, "line": line}


SHARES_RE = re.compile(r"^(?:[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ]+\s*\.\s*)?발행\s*주식\s*(?:의\s*)?총\s*수\s*(?:\([^)]*\))?$")


def fact_shares(text):
    """'발행주식총수' 라벨 뒤 첫 숫자(보통주 · 당기말)."""
    cs = cells(lines_of(text))
    for k, (i, c) in enumerate(cs):
        if SHARES_RE.match(c):
            nums = run_after(cs, k, max_n=6)
            if nums and nums[0]["v"] > 0:
                return {"v": int(nums[0]["v"]), "raw": nums[0]["raw"], "line": i}
    return None


RND_TOTAL = re.compile(r"^(?:연구\s*개발\s*비(?:용)?\s*(?:총\s*계|합\s*계|계)(?:\s*\(\*?\d\))?|경상\s*연구\s*개발\s*비(?:용)?\s*(?:총\s*계|합\s*계|계)?|연구\s*개발\s*비(?:용)?\s*(?:지출)?\s*총액)$")
RND_ANYTOTAL = re.compile(r"^(?:합\s*계|총\s*계)$")
RND_RATIO = re.compile(r"연구\s*개발\s*비(?:용)?\s*(?:/|÷|대)\s*매출|매출액?\s*대비\s*(?:연구개발비(?:용)?\s*)?비율|연구\s*개발\s*비(?:용)?\s*비율")
PERIOD_RE = re.compile(r"^제\s*\d+\s*기")


RND_ANCHOR = re.compile(r"연구\s*개발\s*비용|연구\s*개발\s*비\s*(?:지출|현황|내역)")


def _unit_near(cs, k, span=60):
    """칸 k 위로 span 칸 안의 가장 가까운 '(단위 …)' 줄 → (원 배수 또는 None, 그 칸 번호). '명' · '건' 같은 단위면 (None, 번호), 없으면 (None, None)."""
    for j in range(k - 1, max(-1, k - span), -1):
        if "단위" in cs[j][1]:
            return unit_mul(cs[j][1]), j
    return None, None


def fact_rnd(text):
    """[연구개발비용] 표 → 당기 연구개발비(원) · 매출 대비 비율(%).
    「6. 주요계약 및 연구개발활동」 전체가 블록이라 담당조직 인원 · 주요계약 표의 '합계' 가 먼저 나온다(압타바이오 · 에이비엘바이오 · 나이벡, 2026-10-28 리뷰) —
    ① 이름 붙은 합계 줄(연구개발비용 계 · 총계 · 합계, 경상연구개발비, 연구개발비 총액)만 먼저 보고 ② 없을 때만 맨 '합계 · 총계' 를 연구개발비용 머리(또는 표 이름 · 문장)
    뒤 40칸 안, 그 사이에 원 단위 줄이 있을 때 쓴다. 단위가 원이 아니면(명) 돈이 아니다. 첫 두 기수가 100배 넘게 다르면(당기만 원으로 적음 — GST 2019-09) 비운다."""
    L = lines_of(text)
    blk = find_block(L, r"\[\s*연구\s*개발\s*비용\s*\]|연구\s*개발\s*비용|연구\s*개발\s*활동", max_len=60, min_lines=4)
    if not blk:
        return None
    a, b = blk
    cs = cells(L, a, min(len(L), b))
    periods = [c for i, c in cs if PERIOD_RE.match(c.replace(" ", "")) and len(c) <= 14][:6]
    anchors = [k for k, (i, c) in enumerate(cs) if RND_ANCHOR.search(c) and len(c) <= 400]
    out = {}

    def take(k, i):
        nums = run_after(cs, k, max_n=8)
        if not nums or nums[0]["v"] <= 0 or nums[0]["pct"]:
            return None
        mul, _uj = _unit_near(cs, k)
        if not mul:
            return None
        pos = [n["v"] for n in nums[:2] if n["v"] > 0]
        if len(pos) == 2 and max(pos) / min(pos) >= 100:
            return "bad"
        out.update({"v": nums[0]["v"] * mul, "raw": nums[0]["raw"], "line": i, "unit": mul, "n_cols": len(nums)})
        return "ok"

    got = None
    for k, (i, c) in enumerate(cs):
        if RND_TOTAL.match(c):
            got = take(k, i)
            if got:
                break
    if got is None:
        for k, (i, c) in enumerate(cs):
            if not RND_ANYTOTAL.match(c):
                continue
            an = [x for x in anchors if x < k and k - x <= 40]
            _mul, uj = _unit_near(cs, k)
            if not an or uj is None or uj < an[-1]:
                continue
            got = take(k, i)
            if got:
                break
    for k, (i, c) in enumerate(cs):
        u = c.replace(" ", "")
        if "ratio" not in out and RND_RATIO.search(u):
            nums = run_after(cs, k, max_n=6, skip_nonnum=2)
            if nums and (nums[0]["pct"] or 0 <= nums[0]["v"] <= 100):
                out.update({"ratio": nums[0]["v"], "raw_ratio": nums[0]["raw"], "line_ratio": i})
                break
    if "v" not in out and "ratio" not in out:
        return None
    out["periods"] = periods
    out["part"] = bool(PART_RE.search(periods[0])) if periods else None     # 첫 기수가 분기 · 반기 · 누적이면 — 연간과 견주지 않는다
    return out


MODE_RE = {"capa": re.compile(r"생산\s*능력"), "prod": re.compile(r"생산\s*실적"), "util": re.compile(r"가동\s*[률율]")}
LABEL_SKIP = re.compile(r"단위|기준일|^\s*\)\s*$|^\(|산출\s*근거|생산능력|생산실적|가동|제\s*\d+\s*기|수량|금액|^구\s*분$|^부\s*문$|^품\s*목$|^사업\s*부문$|^주요\s*품목$|^사업소$|"
                        r"^(?:당|전|전전)\s*기\s*(?:말|누적|실적)?$|^(?:당|전)\s*분기|^(?:당|전)\s*반기|^누적|^실제|^평균|대수$|시간$|^기\s*초|^기\s*말|^증감|^비\s*고$|"
                        r"^합\s*계$|^총\s*계$|^소\s*계$|^계$")              # '전기' 는 지난 기 머리일 때만 — '전기유한공사' · '전기전자' 는 라벨(HD)


PROSE_RE = re.compile(r"[.,]$|습니다|입니다|였으며|으며|하였|있습|됩니다|기준으로|대비|[가-힣]{2,}[은는이가을를의]\s")


def _run_from(cs, k, max_n=12):
    """cs[k] 부터 이어지는 숫자 묶음 → (숫자들, 마지막으로 먹은 칸의 다음 번호). '-' · '〃' 는 건너뛰되 끊지 않는다."""
    out, j = [], k
    while j < len(cs) and len(out) < max_n:
        c = cs[j][1]
        if c in ("-", "−", "〃"):
            j += 1
            continue
        n = numcell(c)
        if n is None:
            break
        out.append(n)
        j += 1
    while j > k + 1 and cs[j - 1][1] in ("-", "−", "〃"):    # 꼬리의 '-' 는 다음 행 몫일 수 있다
        j -= 1
    return out, j


GROUP_RE = re.compile(r"부\s*문$|사업부$|㈜|\(주\)|Co\.|Ltd|Inc\.?|Corp|GmbH|LLC|법인$|공장$|사업장$|유한공사$")
PART_RE = re.compile(r"분기|반기|누적|개월")


WORD1 = {"등", "및", "외", "의", "또", "각"}                # 한 글자여도 낱말인 것 — 'TV, 모니터 등'


def clean_label(s):
    """표 칸 라벨 정리 — 칸 머리 띄어쓰기 찌꺼기('디 지 털 콕핏' → '디지털 콕핏', '전기전자부 문' → '전기전자부문', '사 업부 문' → '사업부문')를
    한 글자 덩어리끼리 · 앞뒤 낱말에 붙인다. '등' · '및' 같은 한 글자 낱말은 그대로."""
    toks = (s or "").split()
    out, lead = [], ""
    i = 0
    while i < len(toks):
        t = toks[i]
        if len(t) == 1 and re.match(r"[가-힣]", t) and t not in WORD1:
            run = t
            while i + 1 < len(toks) and len(toks[i + 1]) == 1 and re.match(r"[가-힣]", toks[i + 1]) and toks[i + 1] not in WORD1:
                i += 1
                run += toks[i]
            if len(run) >= 2:
                out.append(run)
            elif out and re.search(r"[가-힣]$", out[-1]):
                out[-1] += run                                  # '전기전자부 문'
            else:
                lead = run                                      # '사 업부 문' — 다음 낱말 앞에
        else:
            out.append(lead + t if lead else t)
            lead = ""
        i += 1
    if lead:
        out.append(lead)
    j = 1
    while j < len(out):                                         # '디지 털콕핏' — 앞 토막이 두 글자 이하인 한글끼리도 붙인다('디지털 콕핏' · '모니터 등' 은 그대로)
        a_, b_ = out[j - 1], out[j]
        if (re.fullmatch(r"[가-힣]+", a_) and re.fullmatch(r"[가-힣]+", b_) and len(a_) <= 2
                and a_ not in WORD1 and b_ not in WORD1):
            out[j - 1:j + 1] = [a_ + b_]
            continue
        j += 1
    return " ".join(out)


def _prod_key(labels, group):
    """한 행의 라벨(≤3) → (제품, 묶음). 회사 · 부문 꼴 라벨이 끝에 있으면 [제품, 회사] 꼴(HD), 앞에 있으면 [부문, 제품] 꼴(삼성).
    회사 · 부문 꼴이 없는데 라벨이 둘 이상이면 첫 라벨이 묶음(SDC · Harman). 라벨이 하나면 앞 행의 묶음을 이어 쓴다(병합 칸이 사라진 행)."""
    merged, frag = [], False                                   # frag = 마지막 항목이 한 글자 토막들로 지어졌나
    for x in labels:
        if not x:
            continue
        one = len(x) == 1 and re.match(r"[가-힣]", x) and x not in WORD1
        if merged and frag:
            merged[-1] += x                                    # '디' / '지' / '털콕핏' — 칸 안에서 끊긴 한 글자들을 다음 칸까지 잇는다
            frag = bool(one)
        else:
            merged.append(x)
            frag = bool(one)
    labels = [clean_label(x) for x in merged]
    if not labels:
        return None, group
    gi = [n for n, x in enumerate(labels) if GROUP_RE.search(x)]
    if gi and gi[-1] == len(labels) - 1 and gi[0] > 0:
        return labels[0], " ".join(labels[1:])                  # [제품, 회사(칸 안에서 끊겨 두 칸일 수도)]
    if gi and gi[0] == 0:
        return (" ".join(labels[1:]) or labels[0]), labels[0] if len(labels) > 1 else group
    if len(labels) >= 2:
        return " ".join(labels[1:]), labels[0]
    return labels[0], group


TOTAL_LABEL = re.compile(r"합\s*계|소\s*계|총\s*계|^계$")


def _row_labels(cs, k, max_n=6):
    """숫자 묶음 cs[k] 앞의 라벨 칸들(문서 순서) — 숫자 · '-' · 표 머리 · 단위 · 문장에서 멈춘다. 줄 안의 '생산능력' 같은 갈래 칸은 건너뛴다.
    칸 안에서 끊긴 한 글자들('디' / '지' / '털콕핏')은 다음 칸까지 잇는다."""
    labels = []
    for j in range(k - 1, max(-1, k - 1 - max_n), -1):
        cj = cs[j][1]
        if numcell(cj) is not None or cj in ("-", "−"):
            break
        uj = cj.replace(" ", "")
        if any(rx.search(uj) for rx in MODE_RE.values()):
            continue
        if LABEL_SKIP.search(cj) or len(cj) > 40 or DATE_RE.match(uj) or PROSE_RE.search(cj):
            break
        labels.append(cj)
    labels.reverse()
    merged, frag = [], False
    for x in labels:
        one = len(x) == 1 and re.match(r"[가-힣]", x) and x not in WORD1
        if merged and frag:
            merged[-1] += x
        else:
            merged.append(x)
        frag = bool(one)
    return [clean_label(x) for x in merged]


def fact_prod(text):
    """생산능력 · 가동률 — 다. 생산능력, 생산실적, 가동률 블록의 숫자 묶음마다 (제품 · 묶음 라벨, 첫 숫자 / 가동률은 % 칸).
    생산능력 행은 숫자가 둘 이상(기수 열)이어야 한다 — 옛 보고서의 토막 난 문장 속 숫자를 행으로 읽지 않게.
    키는 '제품 · 묶음'(병합 칸이 사라진 행은 앞 행의 묶음을 잇는다 — 같은 제품명이 회사마다 있을 때 '(2)' 순번으로 짝짓던 것). 첫 기수 머리에 분기 · 반기 · 누적이
    있으면 part=True — 비교 짝과 기준이 다르면 견주지 않는다."""
    L = lines_of(text)
    blk = find_block(L, r"생산\s*능력", max_len=60, min_lines=3)
    if not blk:
        return None
    a, b = blk
    if head_level(L[a]) is None:            # 표 안 라벨('생산능력')에서 시작했으면 제품 이름이 그 위에 있다
        a = max(0, a - 8)
    cs = cells(L, a, b)
    p0 = next((c for i, c in cs if PERIOD_RE.match(c.replace(" ", "")) and len(c) <= 20), None)
    part = bool(PART_RE.search(p0)) if p0 else None
    mode = "capa"
    capa, util = {}, {}
    product, prev_full = None, []
    in_table = False                         # 표 머리('(단위' · '부 문' · '품 목' · '구 분') 뒤에서만 행을 읽는다 — 표 위 문장이 칸처럼 토막 난 것('영' / '상기기' / '77.7%', 삼성 2021-06) 은 행이 아니다
    k = 0
    while k < len(cs):
        i, c = cs[k]
        u = c.replace(" ", "")
        hits = [m for m, rx in MODE_RE.items() if rx.search(u)]
        if numcell(c) is None:
            if len(hits) == 1 and len(u) <= 24:
                mode = hits[0]
                if head_level(c) is not None or re.match(r"^\(.{2,14}\)$", u):
                    in_table, prev_full = False, []    # '(가동률)' · '바. 당해 사업연도의 가동률' — 새 표가 온다
            elif u.startswith("(단위") or re.match(r"^(?:부문|품목|구분|사업부문|주요품목|제품|사업소)$", u):
                in_table = True
            elif not hits and not LABEL_SKIP.search(c) and len(c) <= 40 and not DATE_RE.match(u) and not PROSE_RE.search(c):
                product = c
            k += 1
            continue
        nums, k_end = _run_from(cs, k, max_n=12)
        if not nums or not in_table:
            k = max(k_end, k + 1) if nums else k + 1
            continue
        own = _row_labels(cs, k)
        if not own and product:
            own = [clean_label(product)]                   # '생산실적' · '가동율(%)' 줄 — 제품은 앞 줄의 것(인터로조)
        if not own:
            k = max(k_end, k + 1)
            continue
        # 병합 칸은 첫 줄에만 있고 다음 줄에서 사라진다 — 모자란 앞 칸을 앞 줄에서 이어받아 줄마다 안정된 키(HD 는 사업소, 하이트진로는 품목이 병합)
        full = prev_full[:len(prev_full) - len(own)] + own if 0 < len(own) < len(prev_full) else own
        prev_full = full
        if any(TOTAL_LABEL.search(x) for x in own):
            k = max(k_end, k + 1)
            continue                                       # 합계 · 소계 줄은 제품이 아니다
        key = re.sub(r"\s+", "", "·".join(full))
        name = " ".join(own)
        if len(own) == 1 and GROUP_RE.search(own[0]) and len(full) > 1:
            name = full[-2] + " " + own[0]                 # '전주공장' 만 있는 줄 — '맥주 전주공장'
        row = {"line": cs[k][0], "name": name[:60], "part": part, "ctx": (full[-len(own) - 1] if len(full) > len(own) else "")}
        if mode == "capa" and not nums[0]["pct"] and len(nums) >= 2 and nums[0]["v"] > 0:
            if key not in capa:
                capa[key] = dict(row, v=nums[0]["v"], raw=nums[0]["raw"])
        elif mode == "util":
            pc = next((n for n in nums if n["pct"]), None)
            if pc is None and 0 < nums[0]["v"] <= 100:
                pc = nums[0]
            if pc is not None and 0 < pc["v"] <= 200 and key not in util:
                util[key] = dict(row, v=pc["v"], raw=pc["raw"])
        k = max(k_end, k + 1)
    if not capa and not util:
        return None
    for d in (capa, util):                                 # 같은 보고서 안에서 이름이 겹치면 이어받은 앞 칸을 붙인다('고압차단기 · 현대중공(중국)')
        seen = {}
        for x in d.values():
            seen[x["name"]] = seen.get(x["name"], 0) + 1
        for x in d.values():
            if seen[x["name"]] > 1 and x["ctx"]:
                x["name"] = (x["name"] + " · " + x["ctx"])[:60]
            x.pop("ctx", None)
    return {"capa": capa, "util": util}


def fact_affil(text):
    """'계열회사의 수' 표 → 상장 · 비상장 · 계."""
    cs = cells(lines_of(text))
    for k, (i, c) in enumerate(cs):
        if not (re.search(r"계열회사의\s*수", c) and len(c) <= 30):
            continue
        j = k + 1
        while j < len(cs) and re.match(r"^(?:상\s*장|비\s*상\s*장|계|합\s*계|구\s*분)$", cs[j][1]):     # 소머리
            j += 1
        if j < len(cs) and numcell(cs[j][1]) is None:                                            # 기업집단 이름('-' 일 수도)
            j += 1
        vals = []
        while j < len(cs) and len(vals) < 3:
            x = cs[j][1]
            if x in ("-", "−"):
                vals.append((0, x))
            else:
                n = numcell(x)
                if n is None or n["pct"]:
                    break
                vals.append((int(n["v"]), x))
            j += 1
        if not vals:
            return None
        if len(vals) == 1:
            return {"v": vals[0][0], "listed": None, "unlisted": None, "raw": vals[0][1], "line": cs[j - 1][0]}
        listed, unlisted = vals[0][0], vals[1][0]
        total = vals[2][0] if len(vals) == 3 and vals[2][0] == listed + unlisted else listed + unlisted
        return {"v": total, "listed": listed, "unlisted": unlisted, "raw": vals[-1][1], "line": cs[j - 1][0]}
    return None


PURPOSE_ST = re.compile(r"^(?:영위|미영위|영위예정|영위중|미영위\(.*\)|영위\(.*\))$")


def fact_purpose(text):
    """[사업목적 현황] 표 → [{no, text, status}]. 사업목적 칸이 칸 안 줄바꿈으로 여러 줄이면(HD현대일렉트릭 2024-06 55번 '신ㆍ재생에너지' / '관련 사업(발전사업' / …)
    영위 여부 칸이나 다음 번호 칸까지 이어 붙인다 — 안 그러면 같은 줄이 보고서마다 추가 · 삭제로 뒤바뀐다(2026-10-28 리뷰)."""
    L = lines_of(text)
    blk = find_block(L, r"\[\s*사업\s*목적\s*현황\s*\]|사업\s*목적\s*현황", max_len=40, min_lines=2)
    if not blk:
        return None
    cs = cells(L, *blk)
    rows = []
    for k in range(len(cs) - 1):
        c = cs[k][1]
        if not (re.match(r"^\d{1,3}$", c) and re.search(r"[가-힣]", cs[k + 1][1]) and numcell(cs[k + 1][1]) is None):
            continue
        parts, st, j = [], "", k + 1
        while j < len(cs) and j <= k + 6:
            x = cs[j][1]
            u = x.replace(" ", "")
            if PURPOSE_ST.match(u):
                st = u
                break
            if re.match(r"^\d{1,3}$", x) or (parts and head_level(x) is not None):
                break
            parts.append(x)
            j += 1
        txt = " ".join(parts).strip()
        if len(skel(txt)) < 2:
            continue
        rows.append({"no": int(c), "text": txt[:160], "key": skel(txt)[:80], "status": st, "line": cs[k + 1][0]})
    return {"rows": rows, "n": len(rows)} if rows else None


def fact_charter(text):
    """정관 이력 표 → [{date, text}] (날짜 칸이 닻)."""
    L = lines_of(text)
    blk = find_block(L, r"정관\s*이력|정관\s*변경\s*(?:이력|내역|사항)|정관의\s*최근\s*개정", max_len=40, min_lines=2)
    if not blk:
        return None
    cs = cells(L, *blk)
    rows = []
    for k, (i, c) in enumerate(cs):
        m = DATE_CELL.match(c.replace(" ", ""))
        if not m:
            continue
        date = "%s.%02d.%02d" % (m.group(1), int(m.group(2)), int(m.group(3)))
        body = []
        for j in range(k + 1, min(len(cs), k + 30)):
            if DATE_CELL.match(cs[j][1].replace(" ", "")) or head_level(cs[j][1]) is not None:
                break
            body.append(cs[j][1])
        txt = " ".join(x for x in body if not re.match(r"^제\s*\d+\s*기\s*(?:정기|임시)?\s*(?:주주총회)?$|^(?:정기|임시)\s*주주총회$|^-$", x.replace(" ", "")))[:200]
        rows.append({"date": date, "text": txt, "line": i})
    return {"rows": rows, "n": len(rows)} if rows else None


MONEY_RE = re.compile(r"(?<![\d.])(\d[\d,]*(?:\.\d+)?)\s*(조|억|천만|백만|천|만)?\s*원(?![가-힣])")


def money_won(s):
    """글 속 원화 금액 가운데 가장 큰 것 — '과태료 126,794천원' → 1.26794e8, '0.8백만원' → 8e5. 외화 · 금액 없음은 None."""
    best = None
    for m in MONEY_RE.finditer((s or "").replace(" ", "")):
        try:
            v = float(m.group(1).replace(",", ""))
        except ValueError:
            continue
        v *= {"조": 1e12, "억": 1e8, "천만": 1e7, "백만": 1e6, "천": 1e3, "만": 1e4, None: 1.0}[m.group(2)]
        if best is None or v > best:
            best = v
    return best


ORG_RE = re.compile(r"(?:청|부|원|위원회|법원|공사|국|처|서|시|군|구|당국|기관|성|단체|공단|협회|거래소|금감원|검찰|경찰|세관|Court|Agency|Ministry|Department|"
                    r"Commission|Office|Authority|Bureau|Administration|Council|Government|Municipal|Regulator|Service|Board|Tribunal)\s*(?:\(.*\))?$|"
                    r"공정거래|금융위|금융감독|국세|관세|노동|환경|법원|검찰|경찰|EU|FTC|SEC|DOJ|EPA|CMA|FCC|BIS|OFAC")
WHO_RE = re.compile(r"당사|법인|종속|자회사|임직원|대표|이사|직원|㈜|\(주\)|회사|^\(|\)$|본인|개인|임원")
HEAVY_RE = re.compile(r"과징금|고발|기소|구속|영업\s*정지|업무\s*정지|자격\s*제한|등록\s*취소|허가\s*취소|면허\s*취소|시정명령|검찰\s*송치|형사|징역")


def fact_sanction(text):
    """제재 [요약] 표 → [{date, org, who, what, amount, won}] (날짜 칸이 닻)."""
    L = lines_of(text)
    blk = find_block(L, r"^\d{1,2}\s*\.\s*제재", max_len=40, min_lines=2)
    if not blk:
        return None
    cs = cells(L, *blk)
    rows = []
    for k, (i, c) in enumerate(cs):
        m = DATE_CELL.match(c.replace(" ", ""))
        if not m:
            continue
        date = "%s.%02d.%02d" % (m.group(1), int(m.group(2)), int(m.group(3)))
        body = []
        for j in range(k + 1, min(len(cs), k + 10)):
            if DATE_CELL.match(cs[j][1].replace(" ", "")) or len(cs[j][1]) > 120:
                break
            body.append(cs[j][1])
        if len(body) < 2:
            continue
        if (len(body[0]) <= 4 and len(body) >= 3 and not ORG_RE.search(body[0]) and not WHO_RE.search(body[1]) and numcell(body[1]) is None
                and len(body[1]) <= 30 and ORG_RE.search(body[0] + body[1])):
            body = [body[0] + body[1]] + body[2:]                    # '광주' / '광역시청' 처럼 칸 안에서 끊긴 기관 이름 — '대법원' 처럼 혼자 기관이면 잇지 않는다(BNK, 리뷰)
        if not ORG_RE.search(body[0]):
            continue                                                 # 기관이 아니면 제재 표의 행이 아니다(사고 · 소송 목록)
        wons = [(money_won(x), x) for x in body[:6]]
        wons = [(w, x) for w, x in wons if w]
        won, amt = (max(wons, key=lambda t: t[0]) if wons else (None, ""))
        if not amt:
            amt = next((x for x in body[:6] if re.search(r"(?:USD|US\$|\$|EUR|UZS|CNY|RMB|JPY|GBP)\s*[\d,.]+", x) and len(x) <= 40), "")
        what = " · ".join(x for x in body[1:4] if x != amt)[:60]
        rows.append({"date": date, "org": body[0][:30], "who": body[1][:30], "what": what, "amount": amt[:40], "won": won,
                     "heavy": bool(HEAVY_RE.search(" ".join(body[:5]))), "key": date + "|" + skel(body[0])[:4], "line": i})
    return {"rows": rows, "n": len(rows)} if rows else None


PERIOD_CELL = re.compile(r"^'?\d{2,4}\s*['.년]\s*\d{1,2}\s*[~∼\-–]|^'?\d{2,4}\s*['.년]\s*\d{1,2}\s*[.월]?\s*$")


def fact_capex(text):
    """설비의 신설 · 매입 계획(진행중인 투자) 표 → [{key, won}] — 행 = 빈 줄 묶음, 이름 = 투자기간 칸 바로 앞 라벨, 금액 = 가장 큰 숫자(총투자액)."""
    L = lines_of(text)
    blk = find_block(L, r"설비의\s*신설|신설\s*[ㆍ·,]?\s*매입\s*계획|진행\s*중인\s*투자|투자\s*계획\s*등?$", max_len=60, min_lines=3)
    if not blk:
        return None
    a, b = blk
    mul, rows, grp = None, [], []
    def flush():
        if not grp:
            return
        labels = [x for x in grp if numcell(x) is None and x not in ("-", "−") and not re.match(r"^[\d(△▲\-]", x)]
        nums = [numcell(x) for x in grp if numcell(x) is not None]
        if not labels or not nums:
            return
        if any(re.match(r"^(?:합\s*계|총\s*계|소\s*계)$", x.replace(" ", "")) for x in labels):
            return
        kidx = next((j for j, x in enumerate(grp) if PERIOD_CELL.match(x.replace(" ", ""))), None)
        corp = re.compile(r"㈜|\(주\)|Co\.|Inc\.|Ltd|Corp|GmbH|LLC|부\s*문$|^당사$|^회사명$")
        key = None
        if kidx is not None:
            for j in range(kidx - 1, -1, -1):
                if numcell(grp[j]) is None and not corp.search(grp[j]) and not PERIOD_CELL.match(grp[j].replace(" ", "")):
                    key = grp[j]
                    break
        if key is None:
            cands = [x for x in labels if not corp.search(x) and not PERIOD_CELL.match(x.replace(" ", "")) and not DATE_RE.match(x.replace(" ", ""))]
            key = max(cands, key=len) if cands else None
        if key is None or len(key) < 2 or re.match(r"^(?:합\s*계|총\s*계|소\s*계)$", key.replace(" ", "")):
            return
        if len(skel(key)) < 2 or not re.search(r"[가-힣A-Za-z]{2}", key):
            return                     # 뼈대가 빈 이름("'21'01~'23.12" 같은 기간 칸) — 앞 보고서와 견줄 수 없어 매번 '새 줄' 로 오르던 것(HD 2021, 리뷰)
        best = max(nums, key=lambda n: n["v"])
        if best["v"] <= 0:
            return
        rows.append({"key": key[:60], "skey": skel(key)[:40], "won": best["v"] * mul if mul else None, "raw": best["raw"], "line": None})
    for i in range(a, b):
        ln = L[i]
        if not ln:
            flush()
            grp = []
            continue
        if "단위" in ln and unit_mul(ln):
            mul = unit_mul(ln)
            continue
        grp.append(ln)
    flush()
    seen, out = set(), []
    for r in rows:
        if r["skey"] in seen:
            continue
        seen.add(r["skey"])
        out.append(r)
    return {"rows": out, "n": len(out), "unit": mul} if out else None


def fact_txt(text, head_rx):
    """머리(예 '다. 신규 사업 및 중단 사업') 아래 글 → 없다는 말인지 · 문장 뼈대 목록 · 첫 문장."""
    L = lines_of(text)
    rx = re.compile(head_rx)
    a = next((i for i, ln in enumerate(L) if len(ln) <= 120 and rx.search(ln) and (head_level(ln) is not None or len(ln) <= 60)), None)
    if a is None:
        return None
    lv = head_level(L[a])
    lv = 3 if lv is None else lv
    m = rx.search(L[a])
    first = L[a][m.end():].strip(" :：-ㆍ·")
    body = [first] if len(first) >= 4 and not RESIDUE_RE.search(first) else []
    for j in range(a + 1, min(len(L), a + 40)):
        if head_level(L[j]) is not None:            # 어느 단계든 다음 머리(표 이름 · 괄호 제목 포함)에서 끝 — 첫 문장들만 견준다
            break
        ln = L[j]
        if not ln or RESIDUE_RE.search(ln) or ln.startswith(("(기준일", "(단위", "※", "☞", "- ※", "▶", "*")):
            continue                                # 주석 · 참조 줄은 사건이 아니다(삼성 2022-06 '※ 소유주식수 및 지분율은 …')
        if re.match(r"^[-−–—\s]*$", ln) or (len(ln) < 20 and not SENT_END.search(ln + " ") and not NONE_RE.search(ln)):
            continue                                # 표 칸(이름 · 숫자 · 날짜 · '-') — 글이 아니다(BNK 최대주주 변동내역 표가 '새 문장' 으로, 리뷰)
        body.append(ln)
    txt = " ".join(body)[:2000]
    sents = [s for s in sentences(txt) if len(s) >= 12]
    none = (not sents) or bool(NONE_RE.search(sents[0]) and len(skel(sents[0])) < 80) or bool(len(skel(txt)) < 60 and NONE_RE.search(txt))
    return {"none": none, "skels": [skel(s)[:120] for s in sents][:40], "sents": [s[:220] for s in sents][:40], "first": (sents[0] if sents else txt)[:300], "line": a}


def extract(texts):
    """{섹션 표준명: 원문} → 사실 dict. 분기 stub('기재하지 않습니다') 섹션은 없는 것으로."""
    T = {k: ("" if is_stub(v) else (v or "")) for k, v in (texts or {}).items()}
    out = {}
    viii = T.get("임원 및 직원 등에 관한 사항", "")
    if viii:
        for key, fn in (("emp", fact_emp), ("exec", fact_exec)):
            v = fn(viii)
            if v:
                out[key] = v
    vii = T.get("주주에 관한 사항", "")
    if vii:
        v = fact_owner(vii)
        if v:
            out["owner"] = v
    one = T.get("회사의 개요", "")
    if one:
        for key, fn in (("shares", fact_shares), ("purpose", fact_purpose), ("charter", fact_charter)):
            v = fn(one)
            if v:
                out[key] = v
    two = T.get("사업의 내용", "")
    if two:
        v = fact_rnd(two)
        if v:
            out["rnd"] = v
        v = fact_prod(two)
        if v:
            if v["capa"]:
                out["capa"] = v["capa"]
            if v["util"]:
                out["util"] = v["util"]
        v = fact_capex(two)
        if v:
            out["capex"] = v
    nine = T.get("계열회사 등에 관한 사항", "")
    if nine:
        v = fact_affil(nine)
        if v:
            out["affil"] = v
    xi = T.get("그 밖에 투자자 보호를 위하여 필요한 사항", "")
    if xi:
        v = fact_sanction(xi)
        if v:
            out["sanction"] = v
    txt = {}
    for key, sec, rx, name, grade in TXT_HEADS:
        t = T.get(sec, "")
        if not t:
            continue
        v = fact_txt(t, rx)
        if v:
            txt[key] = v
    if txt:
        out["txt"] = txt
    return out


# ── 비교 ───────────────────────────────────────────────────────────────────────────────────────────
def fmt_int(v):
    try:
        return "{:,}".format(int(round(v)))
    except (TypeError, ValueError):
        return "—"


def fmt_won(v):
    if v is None:
        return "—"
    a = abs(v)
    if a >= 1e12:
        return "%.1f조원" % (v / 1e12)
    if a >= 1e8:
        return "%s억원" % fmt_int(v / 1e8)
    if a >= 1e6:
        return "%s백만원" % fmt_int(v / 1e6)
    return "%s원" % fmt_int(v)


UNIT_JUMP = 20.0       # 흐름 꼴 값이 이 배수 넘게 다르면 단위가 바뀐 것으로 보고 견주지 않는다(삼성 2022-03 생산능력 +124,779%)
RATIO_MAX = 100.0      # 연구개발비 ÷ 매출이 이 % 를 넘으면(매출이 아주 작다) 비율 변화는 견주지 않는다 — 금액 변화만


def _unit_ok(a, b):
    if not a or not b or a <= 0 or b <= 0:
        return False
    r = b / a
    return 1.0 / UNIT_JUMP < r < UNIT_JUMP


def pct_change(a, b):
    if a is None or b is None or a == 0:
        return None
    return (b / a - 1) * 100


def grade_num(delta, th):
    """|delta| 가 (보통, 중요) 문턱 어디에 드나 — 아래면 None."""
    if delta is None:
        return None
    d = abs(delta)
    if d >= th[1]:
        return "중요"
    if d >= th[0]:
        return "보통"
    return None


def grade_size(won, basis):
    """금액의 크기 → (등급, 매출 대비 %, 영업이익 대비 %). 기준이 없으면 보통."""
    rev = (basis or {}).get("rev")
    op = (basis or {}).get("op")
    p_rev = won / rev * 100 if won and rev and rev > 0 else None
    p_op = won / op * 100 if won and op and op > 0 else None
    if p_rev is None and p_op is None:
        return "보통", None, None
    if (p_op is not None and p_op >= SIZE_BIG[0]) or (p_rev is not None and p_rev >= SIZE_BIG[1]):
        return "중요", p_rev, p_op
    if (p_op is None or p_op < SIZE_SMALL[0]) and (p_rev is None or p_rev < SIZE_SMALL[1]):
        return "작음", p_rev, p_op
    return "보통", p_rev, p_op


def _item(fact, kind, grade, title, detail, before=None, after=None, delta=None, unit="", hi=None, extra=None):
    meta = FACTS.get(fact, FACTS["txt"])
    d = {"fact": fact, "cat": meta["cat"], "kind": kind, "grade": grade, "title": title, "detail": detail,
         "before": before, "after": after, "delta": (round(delta, 2) if isinstance(delta, float) else delta), "unit": unit,
         "sec": meta["sec"], "hi": hi}
    if extra:
        d.update(extra)
    return d


def months_between(a, b):
    """'YYYY-MM' 두 시점 사이 달 수(b − a)."""
    try:
        return (int(b[:4]) - int(a[:4])) * 12 + int(b[5:7]) - int(a[5:7])
    except (TypeError, ValueError):
        return 999


def _partner(reps, i, key, mode):
    """사실 key 를 가진 비교 짝 — stock: 시점순 직전(MAX_GAP 달 안) · flow: 같은 종류 · 전년 같은 달. 없으면 None.
    자산 꼴도 너무 먼 보고서와는 맞대지 않는다 — 몇 해 못 읽다 다시 읽힌 사실이 '267명 → 711명 (+166%)' 같은 10년치 변화로 오르던 것(GST, 2026-10-28 리뷰)."""
    cur = reps[i]
    if mode == "flow":
        want = "%d-%s" % (int(cur["stamp"][:4]) - 1, cur["stamp"][5:])
        for j in range(i - 1, -1, -1):
            r = reps[j]
            if r["stamp"] == want and r["label"] == cur["label"] and key in (r.get("facts") or {}):
                return j
        return None
    for j in range(i - 1, -1, -1):
        if months_between(reps[j]["stamp"], cur["stamp"]) > MAX_GAP:
            return None
        if key in (reps[j].get("facts") or {}):
            return j
    return None


def _seen(reps, i, fact, key):
    """보고서 i 앞의 모든 보고서에서 fact 의 행 key 집합 — 분기가 표를 빼먹었다 다시 실어도 옛 줄이 '새 줄' 로 올라오지 않게."""
    out = set()
    for jj in range(0, i):
        f = (reps[jj].get("facts") or {}).get(fact)
        if f:
            out.update(r[key] for r in f.get("rows") or [] if r.get(key))
    return out


def _vs(reps, j, how):
    r = reps[j]
    return {"rcept": r["rcept"], "stamp": r["stamp"], "label": r["label"], "how": how}


def _cmp_num(fact, title, a, b, th, unit, hi, pp=False, fmt=fmt_int):
    """숫자 사실 — pp 면 %p 차이, 아니면 % 변화."""
    if a is None or b is None:
        return None
    delta = (b - a) if pp else pct_change(a, b)
    g = grade_num(delta, th)
    if g is None:
        return None
    if pp:
        detail = "%s%% → %s%% (%+.1f%%p)" % (("%.1f" % a).rstrip("0").rstrip("."), ("%.1f" % b).rstrip("0").rstrip("."), delta)
    else:
        detail = "%s%s → %s%s (%+.1f%%)" % (fmt(a), unit, fmt(b), unit, delta)
    return _item(fact, "num", g, title, detail, before=a, after=b, delta=delta, unit=unit, hi=hi)


def changes_of(reps, i, basis=None):
    """보고서 i 의 변화 목록(등급 · 크기 순)."""
    cur = reps[i]
    F = cur.get("facts") or {}
    out = []

    def add(it, j, how, fact):
        if it is None:
            return
        it["vs"] = _vs(reps, j, how)
        it["file"] = ((F.get(fact) or {}).get("file") if fact != "txt" else None)
        out.append(it)

    # 직원 수
    if "emp" in F:
        j = _partner(reps, i, "emp", "stock")
        if j is not None:
            a, b = reps[j]["facts"]["emp"]["v"], F["emp"]["v"]
            add(_cmp_num("emp", "직원 수", a, b, TH["emp"], "명", F["emp"]["raw"]), j, "직전", "emp")
    # 등기임원
    if "exec" in F:
        j = _partner(reps, i, "exec", "stock")
        if j is not None:
            A, B = reps[j]["facts"]["exec"], F["exec"]
            an = {r["name"]: r for r in A["rows"]}
            bn = {r["name"]: r for r in B["rows"]}
            ceo_b = sorted(B.get("ceo") or [])
            # 대표이사는 양쪽 다 읽혔을 때만 — 어느 해 표가 대표이사 표시를 빼먹으면(HD현대일렉트릭 2020) '— → 조석' 같은 거짓 교체가 생긴다
            jc = next((jj for jj in range(i - 1, -1, -1) if months_between(reps[jj]["stamp"], cur["stamp"]) <= MAX_GAP
                       and ((reps[jj].get("facts") or {}).get("exec") or {}).get("ceo")), None)
            ceo_a = sorted(reps[jc]["facts"]["exec"]["ceo"]) if jc is not None else []
            if ceo_b and ceo_a and ceo_a != ceo_b:
                it = _item("exec", "row", "중요", "대표이사", "%s → %s" % (" · ".join(ceo_a), " · ".join(ceo_b)),
                           before=" · ".join(ceo_a), after=" · ".join(ceo_b), hi=ceo_b[0])
                add(it, jc, "직전", "exec")
            for nm, r in bn.items():
                if nm not in an and not r["ceo"]:
                    g = "보통" if r["reg"] == "사내" else "작음"
                    add(_item("exec", "row", g, "%s 선임" % ("사내이사" if r["reg"] == "사내" else "사외이사" if r["reg"] == "사외" else "감사" if r["reg"] == "감사" else "임원"),
                              "%s(%s)" % (nm, r["pos"]), after=nm, hi=nm), j, "직전", "exec")
            for nm, r in an.items():
                if nm not in bn and not r["ceo"]:
                    g = "보통" if r["reg"] == "사내" else "작음"
                    add(_item("exec", "row", g, "%s 퇴임" % ("사내이사" if r["reg"] == "사내" else "사외이사" if r["reg"] == "사외" else "감사" if r["reg"] == "감사" else "임원"),
                              "%s(%s)" % (nm, r["pos"]), before=nm, hi=None), j, "직전", "exec")
    # 최대주주
    if "owner" in F:
        j = _partner(reps, i, "owner", "stock")
        if j is not None:
            A, B = reps[j]["facts"]["owner"], F["owner"]
            ka, kb = corp_key(A["name"]), corp_key(B["name"])
            if len(ka) >= 2 and len(kb) >= 2 and ka != kb and not ka.endswith(kb) and not kb.endswith(ka):   # '하이트' / '홀딩스(주)' 토막은 같은 이름
                add(_item("owner", "row", "중요", "최대주주 변경", "%s → %s" % (A["name"], B["name"]), before=A["name"], after=B["name"], hi=B["name"]), j, "직전", "owner")
            add(_cmp_num("owner", "최대주주 본인 지분율", A["self"], B["self"], TH["owner_self"], "%", "%.2f" % B["self"] if B["self"] else None, pp=True), j, "직전", "owner")
            if A.get("total") is not None and B.get("total") is not None:
                add(_cmp_num("owner", "최대주주 측(특수관계인 포함) 지분율", A["total"], B["total"], TH["owner_total"], "%", "%.2f" % B["total"], pp=True), j, "직전", "owner")
    # 발행주식총수 — 정수 배(50 : 1 등)면 액면분할 · 병합일 수 있다고 덧붙인다(삼성 2018-06 +4,900%)
    if "shares" in F:
        j = _partner(reps, i, "shares", "stock")
        if j is not None:
            a, b = reps[j]["facts"]["shares"]["v"], F["shares"]["v"]
            it = _cmp_num("shares", "발행주식총수(보통주)", a, b, TH["shares"], "주", F["shares"]["raw"])
            if it and a and b:
                hi_, lo_ = max(a, b), min(a, b)
                if hi_ % lo_ == 0 and hi_ // lo_ >= 2:
                    it["detail"] += " · 정확히 %d배 — 액면%s일 수 있다" % (hi_ // lo_, "분할" if b > a else "병합")
            add(it, j, "직전", "shares")
    # 연구개발비(전년 동기) — 기준(누적 · 연간)이 다르거나 20배 넘게 차이 나면(단위가 바뀐 듯) 견주지 않는다
    if "rnd" in F:
        j = _partner(reps, i, "rnd", "flow")
        if j is not None:
            A, B = reps[j]["facts"]["rnd"], F["rnd"]
            same = A.get("part") is None or B.get("part") is None or A.get("part") == B.get("part")
            if same and A.get("v") and B.get("v") and _unit_ok(A["v"], B["v"]):
                it = _cmp_num("rnd", "연구개발비(전년 동기 대비)", A["v"], B["v"], TH["rnd"], "", B.get("raw"), fmt=fmt_won)
                add(it, j, "전년 동기", "rnd")
            ra, rb = A.get("ratio"), B.get("ratio")
            if ra is not None and rb is not None and max(ra, rb) <= RATIO_MAX:
                # 문턱은 수준에 비례 — 2% → 5% 와 60% → 63% 는 같은 3%p 가 아니다(매출이 작은 바이오는 400% → 1,000% 로 출렁인다)
                th = (max(TH["rnd_ratio"][0], 0.25 * max(ra, rb)), max(TH["rnd_ratio"][1], 0.5 * max(ra, rb)))
                add(_cmp_num("rnd", "연구개발비 ÷ 매출", ra, rb, th, "%", B.get("raw_ratio"), pp=True), j, "전년 동기", "rnd")
    # 생산능력 · 가동률(전년 동기) — 같은 제품 · 묶음끼리, 기준이 같고 단위가 안 바뀐 것만
    for fact, title, th, pp in (("capa", "생산능력", TH["capa"], False), ("util", "가동률", TH["util"], True)):
        if fact in F:
            j = _partner(reps, i, fact, "flow")
            if j is not None:
                A, B = reps[j]["facts"][fact], F[fact]
                for key, b in B.items():
                    a = A.get(key)
                    if not a:
                        continue
                    if a.get("part") is not None and b.get("part") is not None and a["part"] != b["part"]:
                        continue
                    if not pp and not _unit_ok(a["v"], b["v"]):
                        continue
                    add(_cmp_num(fact, "%s · %s" % (title, b.get("name") or key), a["v"], b["v"], th, "", b["raw"], pp=pp), j, "전년 동기", fact)
    # 설비 투자 계획 — 새로 적힌 줄(앞선 어느 보고서에도 없던 줄만)
    if "capex" in F:
        j = _partner(reps, i, "capex", "stock")
        if j is not None:
            A = _seen(reps, i, "capex", "skey")
            for r in F["capex"]["rows"]:
                if r["skey"] in A:
                    continue
                g, p_rev, p_op = grade_size(r["won"], basis) if r["won"] else ("보통", None, None)
                detail = "총투자액 %s" % fmt_won(r["won"]) if r["won"] else "금액 미상"
                if p_rev is not None:
                    detail += " (매출 %.1f%%)" % p_rev
                add(_item("capex", "row", g, "투자 새로 적힘 · %s" % r["key"], detail, after=r["won"], hi=r["key"], extra={"p_rev": p_rev, "p_op": p_op}), j, "직전", "capex")
    # 계열회사 수
    if "affil" in F:
        j = _partner(reps, i, "affil", "stock")
        if j is not None:
            a, b = reps[j]["facts"]["affil"]["v"], F["affil"]["v"]
            d = b - a
            p = abs(d) / a * 100 if a else 100.0          # 기업집단 전체의 수라 큰 그룹(SK 800곳)은 몇 곳 움직임이 흔하다 — 개수와 % 를 함께 본다
            g = ("중요" if abs(d) >= TH["affil"][1] and p >= TH["affil_pct"][1] else
                 "보통" if abs(d) >= TH["affil"][0] and p >= TH["affil_pct"][0] else None)
            if g:
                add(_item("affil", "num", g, "계열회사 수", "%d → %d (%+d)" % (a, b, d), before=a, after=b, delta=d, unit="개", hi=F["affil"]["raw"]), j, "직전", "affil")
    # 정관 사업목적 — 추가(앞선 어느 보고서에도 없던 줄) · 삭제 · 영위 시작
    if "purpose" in F:
        j = _partner(reps, i, "purpose", "stock")
        if j is not None:
            A = {r["key"]: r for r in reps[j]["facts"]["purpose"]["rows"]}
            B = {r["key"]: r for r in F["purpose"]["rows"]}
            ever = _seen(reps, i, "purpose", "key")
            for k, r in B.items():
                if k not in ever:
                    add(_item("purpose", "row", "보통", "사업목적 추가", r["text"][:120], after=r["text"][:120], hi=r["text"][:40]), j, "직전", "purpose")
                elif A[k]["status"] and r["status"] and A[k]["status"] != r["status"] and r["status"].startswith("영위") and not r["status"].startswith("영위예정"):
                    add(_item("purpose", "row", "보통", "사업목적 영위 시작", r["text"][:120], before=A[k]["status"], after=r["status"], hi=r["text"][:40]), j, "직전", "purpose")
            for k, r in A.items():
                if k not in B:
                    add(_item("purpose", "row", "작음", "사업목적 삭제", r["text"][:120], before=r["text"][:120]), j, "직전", "purpose")
    # 정관 변경 — 새 날짜 줄(앞선 어느 보고서에도 없던 날짜)
    if "charter" in F:
        j = _partner(reps, i, "charter", "stock")
        if j is not None:
            A = _seen(reps, i, "charter", "date")
            for r in F["charter"]["rows"]:
                if r["date"] not in A:
                    add(_item("charter", "row", "작음", "정관 변경 %s" % r["date"], r["text"][:160], after=r["date"], hi=r["date"]), j, "직전", "charter")
    # 제재 — 새 줄(앞선 어느 보고서에도 없던 줄만). 금액을 알면 크기로, 모르면 과징금 · 고발 · 영업정지 같은 말이 있을 때만 보통, 아니면 작음
    if "sanction" in F:
        j = _partner(reps, i, "sanction", "stock")
        if j is not None:
            A = _seen(reps, i, "sanction", "key")
            for r in F["sanction"]["rows"]:
                if r["key"] in A:
                    continue
                if r["won"]:
                    g, p_rev, p_op = grade_size(r["won"], basis)
                    if g == "작음" and r.get("heavy"):
                        g = "보통"                         # 고발 · 영업정지 · 자격 제한은 금액이 작아도(공정위 과징금 67억 + 법인고발, HD 2025-01)
                else:
                    g, p_rev, p_op = ("보통" if r.get("heavy") else "작음"), None, None
                detail = " · ".join(x for x in (r["what"], r["amount"]) if x) or r["org"]
                add(_item("sanction", "row", g, "제재 %s %s" % (r["date"], r["org"]), detail, after=r["won"], hi=r["org"], extra={"p_rev": p_rev, "p_op": p_op}), j, "직전", "sanction")
    # 회사가 적은 변동(글)
    if "txt" in F:
        for key, sec, rx, name, g_new in TXT_HEADS:
            if key not in F["txt"]:
                continue
            j = None
            for jj in range(i - 1, -1, -1):
                if months_between(reps[jj]["stamp"], cur["stamp"]) > MAX_GAP:
                    break
                if key in ((reps[jj].get("facts") or {}).get("txt") or {}):
                    j = jj
                    break
            if j is None:
                continue
            A, B = reps[j]["facts"]["txt"][key], F["txt"][key]
            it = None
            if A["none"] and not B["none"]:
                it = _item("txt", "txt", g_new, name, B["first"][:200], after=B["first"][:200], hi=B["first"][:80], extra={"sub": key})
            elif not A["none"] and not B["none"]:
                old = set()
                for jj in range(0, i):                                   # 앞선 어느 보고서에든 있던 문장은 새 문장이 아니다
                    t_ = ((reps[jj].get("facts") or {}).get("txt") or {}).get(key)
                    if t_:
                        old.update(t_["skels"])
                new = [(s, r) for s, r in zip(B["skels"], B.get("sents") or []) if s not in old and len(s) >= 20 and not NONE_RE.search(r)]
                if new:
                    sent = new[0][1]
                    it = _item("txt", "txt", ("보통" if key == "ownerchange" else "작음"), name + " · 새 문장", sent[:200], hi=sent[:80], extra={"sub": key})
            if it and key == "ownerchange" and any(x["title"] == "최대주주 변경" for x in out):
                it = None                                   # 표에서 이미 '최대주주 변경' 을 잡았다 — 같은 사건을 두 번 올리지 않는다
            if it:
                it["sec"] = sec
                add(it, j, "직전", "txt")
    order = {"중요": 0, "보통": 1, "작음": 2}
    out.sort(key=lambda x: (order.get(x["grade"], 3), -(abs(x.get("p_rev") or 0)), -(abs(x["delta"]) if isinstance(x.get("delta"), (int, float)) else 0)))
    for n, it in enumerate(out, 1):
        it["id"] = n
    return out


def compare(reps, basis_of=None):
    """시점순 reps → [[변화]] (같은 순서). basis_of(rcept) → {"rev", "op"} 또는 None(크기 등급용)."""
    out = []
    for i in range(len(reps)):
        basis = basis_of(reps[i]["rcept"]) if basis_of else None
        try:
            out.append(changes_of(reps, i, basis))
        except Exception as e:           # 한 보고서가 깨져도 나머지는 낸다
            out.append([{"fact": "err", "cat": "", "kind": "err", "grade": "작음", "title": "읽기 실패", "detail": str(e)[:200], "id": 1}])
    return out


def tracks(reps, n=8):
    """사실 궤적 표 — 최근 n 보고서 × 사실 값. [{key, name, unit, cells:[{rcept, v, raw}]}]"""
    last = reps[-n:]
    rows = []
    def put(key, name, unit, get):
        cells_ = []
        any_ = False
        for r in last:
            v = get(r.get("facts") or {})
            any_ = any_ or v is not None
            cells_.append({"rcept": r["rcept"], "v": v})
        if any_:
            rows.append({"key": key, "name": name, "unit": unit, "cells": cells_})
    put("emp", "직원 수", "명", lambda F: (F.get("emp") or {}).get("v"))
    put("exec", "등기임원 수", "명", lambda F: (F.get("exec") or {}).get("n"))
    put("ceo", "대표이사", "", lambda F: (" · ".join((F.get("exec") or {}).get("ceo") or []) or None) if F.get("exec") else None)
    put("owner_self", "최대주주 본인 지분율", "%", lambda F: (F.get("owner") or {}).get("self"))
    put("owner_total", "최대주주 측 지분율", "%", lambda F: (F.get("owner") or {}).get("total"))
    put("shares", "발행주식총수(보통주)", "주", lambda F: (F.get("shares") or {}).get("v"))
    put("rnd", "연구개발비", "원", lambda F: (F.get("rnd") or {}).get("v"))
    put("rnd_ratio", "연구개발비 ÷ 매출", "%", lambda F: (F.get("rnd") or {}).get("ratio"))
    keys_c, keys_u, names = [], [], {}
    for r in last:
        F = r.get("facts") or {}
        for k, x in (F.get("capa") or {}).items():
            if k not in keys_c:
                keys_c.append(k)
            names["capa|" + k] = (x or {}).get("name") or k          # 뒤 보고서의 이름이 이긴다
        for k, x in (F.get("util") or {}).items():
            if k not in keys_u:
                keys_u.append(k)
            names["util|" + k] = (x or {}).get("name") or k
    for k in keys_u[:4]:
        put("util|" + k, "가동률 · " + names["util|" + k], "%", lambda F, k=k: ((F.get("util") or {}).get(k) or {}).get("v"))
    for k in keys_c[:4]:
        put("capa|" + k, "생산능력 · " + names["capa|" + k], "", lambda F, k=k: ((F.get("capa") or {}).get(k) or {}).get("v"))
    put("affil", "계열회사 수", "개", lambda F: (F.get("affil") or {}).get("v"))
    put("purpose", "정관 사업목적 수", "개", lambda F: (F.get("purpose") or {}).get("n"))
    return rows


def rules_hash():
    body = {"th": TH, "size": [SIZE_BIG, SIZE_SMALL], "max_gap": MAX_GAP, "unit_jump": UNIT_JUMP, "ratio_max": RATIO_MAX, "ratio_scale": (0.25, 0.5),
            "modes": {k: v["mode"] for k, v in FACTS.items()},
            "txt": [(h[0], h[4]) for h in TXT_HEADS], "exec": "ceo 중요 · 사내 보통 · 사외/감사/기타비상무 작음", "purpose": "추가 보통 · 삭제 작음 · 영위 시작 보통",
            "charter": "작음", "sanction": "금액 크기(무거운 말이면 보통 이상) · 금액 없으면 무거운 말일 때 보통, 아니면 작음", "capex": "금액 크기(없으면 보통)"}
    return hashlib.sha256(json.dumps(body, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:12]
