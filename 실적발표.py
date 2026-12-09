"""실적발표추적 — 잠정실적 공시를 읽어 발표 전에 기록해 둔 컨센서스와 맞대고, 발표 전날 → 다음 거래일 주가가 시장보다
올랐나 빠졌나를 본다 (2026-11-04 사용자: "실적발표추적 이라는 이름의 탭으로" — 판정 · 주가 반응 · 발표 예정 · 상세, EXHIBIT 13).

규칙 · 문턱 · 공시 읽기는 여기 한 곳(순수 — 네트워크 없음). 수집은 도구/실적발표_수집.py(DART 공시 목록 · 원문, 네이버 컨센서스 · 주가),
서버는 .cache/실적발표/result.json 을 읽어 준다.

- 실적 = DART '영업(잠정)실적(공정공시)' 원문 표(당해실적 · 전기 · 전년동기). 자회사 것(자회사의 주요경영사항)은 뺀다.
  같은 분기 정정 공시는 한 줄로 — 발표일은 첫 공시, 숫자는 마지막 정정(빈 칸은 앞 판으로 채움).
- 예상치 = 네이버 금융 분기 컨센서스(다음 한 칸)를 날마다 적어 둔 기록(재무.record_consensus) 가운데 발표일 전 마지막 것.
  발표일 당일 기록은 CONS_CUT(07:00 — KIND 공시 시작) 전 것만. 네이버는 지난 기대치를 돌려주지 않아, 기록이 없으면 판정하지 않는다.
- 판정(영업이익, 실제 − 예상) ÷ |예상|: 서프라이즈 ≥ +10% · 보통 · 미스 ≤ −5% · 쇼크 ≤ −10%(반올림한 % 로). 예상 이익이 예상 매출의
  SMALL_MARGIN% 밑인데 차이가 매출의 SMALL_BASE% 안이면 그 판정만 보통(작은 예상 이익 위의 큰 % — 흑자 ↔ 적자 뒤집힘은 그대로),
  실제 ÷ 예상 매출이 REV_SANE 밖이면 기준이 다를 수 있어 대조하지 않는다.
- 예상치 기록이 없으면 전년 동기 영업이익으로만 가른다(증익 · 비슷 · 감익 · 흑자전환 · 적자전환 · 적자지속) — 판정과 섞지 않고 '전년비'로 적는다.
- 주가 반응 = 발표 전날 종가 → 발표 다음 거래일 종가(장 전 · 장중 · 장 뒤 발표를 모두 담는다)에서 같은 기간 시장(코스피 · 코스닥 지수)을 뺀 것.
  좋은데 빠짐 = 서프라이즈(예상치 없으면 증익 · 흑자전환)인데 시장 대비 −REACT_FLAG%p 아래, 나쁜데 오름 = 미스 · 쇼크(없으면 감익 · 적자전환)인데 +REACT_FLAG%p 위.
- 사실만 적는다 — 사고팔라는 말 · '매수 기회' · '기대 수익' 같은 말은 화면에 쓰지 않는다.
"""
from __future__ import annotations

import bisect
import datetime as dt
import html
import math
import re
import statistics

VERSION = 2                    # 2: 검토 반영 — 작은 예상 이익 규칙은 판정을 바꿀 때만 · 반응 기준일 = 영업이익이 처음 나온 공시 · 지수는 그날 값만 ·
#                                    예상치 '마지막 확인' 날로 묵음 · 코스닥 IR 서식 · 닫힌 관심 장부 뺌 · 글자 든 종목코드(0126Z0)
PARSE_V = 1                    # 잠정실적 · 결산실적공시 예고 원문 읽기 판 — 바꾸면 그 원문 캐시를 다시 읽는다
IR_V = 2                       # IR 개최 안내 읽기 판(2: 코스닥 · 코넥스 서식 — '1. 일시' 아래 두 줄에 날 · 실시목적 · 실시방법 · 주요내용)
DOC_V = {"prelim": PARSE_V, "notice": PARSE_V, "ir": IR_V}
CODE_RE = re.compile(r"[0-9][0-9A-Z]{5}")     # 종목코드 — 2025 뒤 거래소는 글자 든 코드도 낸다(삼성에피스홀딩스 0126Z0). \d 는 전각 숫자도 받아서 안 쓴다

SURPRISE = 10.0                # 영업이익 (실제 − 예상) ÷ |예상| × 100 이 이 이상이면 서프라이즈
MISS = -5.0                    # 이 이하면 미스
SHOCK = -10.0                  # 이 이하면 쇼크 — 그 사이는 보통
SMALL_MARGIN = 1.0             # 예상 영업이익이 예상 매출의 1% 밑(작은 예상 이익)이고
SMALL_BASE = 0.5               # |실제 − 예상| < 예상 매출의 0.5% 면 % 가 부푼 것 — 그 판정만 보통으로(부호가 바뀐 것은 아니다)
REV_SANE = (0.6, 1.6)          # 실제 매출 ÷ 예상 매출이 이 밖이면 기준(연결 · 별도 · 단위)이 다를 수 있다 — 대조 안 함
YOY_UP, YOY_DN = 10.0, -10.0   # 전년 동기 영업이익 대비(예상치 없을 때만)
REACT_FLAG = 3.0               # 좋은데 빠짐 · 나쁜데 오름 — 시장 대비 반응(%p)
CONS_CUT = "07:00"             # 발표일 당일 컨센서스 기록은 이 시각 전 것만 '발표 전'
CONS_STALE = 7                 # 발표 전 마지막으로 이 PC 가 예상치를 본(확인한) 날이 발표일보다 이만큼(일) 넘게 앞이면 '오래된 예상치'
FEW = 10                       # 묶음 표본이 이보다 적으면 '표본 적음'
SEASON_DAYS = 100              # 분기 말 뒤 이 날수 안의 잠정실적을 그 분기 시즌으로 본다
CHECK_TOL = 1.5                # 원문의 증감율(%)과 우리가 센 값의 차이가 이보다 크면 '검산 어긋남'

JUDGE = ("서프라이즈", "보통", "미스", "쇼크")
GOOD_J, BAD_J = ("서프라이즈",), ("미스", "쇼크")
GOOD_Y, BAD_Y = ("증익", "흑자전환"), ("감익", "적자전환")

TITLE_PRELIM = re.compile(r"영업\(잠정\)실적")
TITLE_NOTICE = re.compile(r"결산실적공시\s*예고")
TITLE_IR = re.compile(r"기업설명회\(IR\)\s*개최")
AMEND = re.compile(r"^\s*\[(기재정정|첨부정정|첨부추가|변경등록)\]")
UNIT = {"원": 1.0, "천원": 1e3, "백만원": 1e6, "억원": 1e8, "십억원": 1e9, "조원": 1e12}


def is_prelim(nm):
    """회사 자기 잠정실적 공시인가 — 자회사 · 종속회사 것(지주사가 대신 낸 것)과 '전망' 공시는 아니다."""
    nm = nm or ""
    return bool(TITLE_PRELIM.search(nm)) and "자회사" not in nm and "종속회사" not in nm and "전망" not in nm


def is_notice(nm):
    nm = nm or ""
    return bool(TITLE_NOTICE.search(nm)) and "자회사" not in nm


def is_ir(nm):
    nm = nm or ""
    return bool(TITLE_IR.search(nm)) and "결과" not in nm and "자회사" not in nm


def is_amend(nm):
    return bool(AMEND.search(nm or ""))


# ---------------------------------------------------------------- 원문 표 읽기
_TR = re.compile(r"<tr\b[^>]*>(.*?)</tr>", re.S | re.I)
_TD = re.compile(r"<t[dheu]\b[^>]*>(.*?)</t[dheu]>", re.S | re.I)
_TAG = re.compile(r"<[^>]+>")
_STYLE = re.compile(r"<(style|script)\b.*?</\1>", re.S | re.I)
_DATE = re.compile(r"(\d{4})\s*[-./년]\s*(\d{1,2})\s*[-./월]\s*(\d{1,2})")


def _clean(s):
    return re.sub(r"\s+", " ", html.unescape(_TAG.sub(" ", s or ""))).strip()


def rows_of(doc):
    """원문 → 표 줄마다 칸 글 [[칸, …], …] (스타일 · 스크립트 뺌)."""
    doc = _STYLE.sub(" ", doc or "")
    return [[_clean(c) for c in _TD.findall(tr)] for tr in _TR.findall(doc)]


def text_of(doc):
    return _clean(_STYLE.sub(" ", doc or ""))


def num(s):
    """'1,234' · '-1,234' · '(1,234)' · '△1,234' → 수. '-' · 빈칸 · 글 → None."""
    s = (s or "").strip().replace(",", "").replace(" ", "")
    if not s or s in ("-", "－", "—", "N/A"):
        return None
    neg = False
    if s.startswith(("△", "▲", "(")) or (s.startswith("-") and len(s) > 1):
        neg = s[0] in "△▲(-"
        s = s.lstrip("△▲(-").rstrip(")")
    try:
        v = float(s)
    except ValueError:
        return None
    return -v if neg else v


def _date(s):
    m = _DATE.search(s or "")
    if not m:
        return None
    try:
        return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def _dates(s):
    out = []
    for m in _DATE.finditer(s or ""):
        try:
            out.append(dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3))))
        except ValueError:
            pass
    return out


METRICS = (
    ("지배순이익", re.compile(r"^(지배기업|지배회사|지배주주)")),
    ("매출액", re.compile(r"^(매출액|매출$|영업수익|순영업수익|수익\(매출액\))")),
    ("영업이익", re.compile(r"^영업\s*(이익|손익|손실)")),
    ("세전이익", re.compile(r"^법인세\s*(비용)?\s*차감\s*전")),
    ("당기순이익", re.compile(r"^당기\s*순\s*(이익|손익|손실)")),
)


def metric_of(label):
    lab = (label or "").replace(" ", "")
    for k, rx in METRICS:
        if rx.search(lab):
            return k
    return None


def _unit(text):
    m = re.search(r"단위\s*[:：]?\s*(조원|십억원|억원|백만원|천원|원)", text or "")
    return (m.group(1), UNIT[m.group(1)]) if m else (None, None)


def qkey(end):
    """분기 말 날짜 → 네이버 분기 키 'YYYYMM'."""
    return "%d%02d" % (end.year, end.month)


def qlabel(key):
    """'202609' → '2026.3Q'(달력 분기 — 결산월이 12월이 아닌 회사도 분기 말 달로)."""
    try:
        y, m = int(key[:4]), int(key[4:6])
    except (TypeError, ValueError):
        return key or ""
    return "%d.%dQ" % (y, (m + 2) // 3)


def _months(a, b):
    return (b.year - a.year) * 12 + b.month - a.month + (1 if b.day >= 28 else 0)


def parse_prelim(doc):
    """잠정실적 원문 → {start, end, months, key, unit, cum_start, vals{지표: {cur, prev, qoq, base, yoy, cum, cum_base}}, check, why}.
    값은 원 단위. 못 읽으면 vals 가 비고 why 에 까닭."""
    rows = rows_of(doc)
    text = text_of(doc)
    out = {"v": PARSE_V, "vals": {}, "why": None}
    # 정정 공시는 앞에 '정정사항' 표(정정전 · 정정후)가 붙는다 — 본 서식('실적기간' 줄)부터만 읽는다
    s0 = next((i for i, c in enumerate(rows) if c and c[0].replace(" ", "") == "실적기간"), 0)
    rows = rows[s0:]
    body = " ".join(" ".join(c) for c in rows)
    per = {}
    for cells in rows:
        if not cells:
            continue
        lab = cells[0].replace(" ", "")
        if lab in ("당기실적", "전기실적", "전년동기실적", "당기누계실적", "전년동기누적실적", "전년동기누계실적"):
            ds = _dates(" ".join(cells[1:]))
            if len(ds) >= 2:
                per.setdefault(lab, (ds[0], ds[1]))
    if "당기실적" in per:
        a, b = per["당기실적"]
        out.update(start=a.isoformat(), end=b.isoformat(), months=_months(a, b), key=qkey(b))
    else:   # 실적기간 표가 없는 꼴 — 머리줄의 '(2026년 3분기)' · '(26년 3분기)' · "('26.3Q)"
        m = re.search(r"\(\s*(\d{2,4})\s*년\s*([1-4])\s*분기\s*\)", body) or re.search(r"\(\s*'?(\d{2,4})\s*\.\s*([1-4])\s*Q\s*\)", body)
        if m:
            y = int(m.group(1))
            y = y + 2000 if y < 100 else y
            q = int(m.group(2))
            end = dt.date(y, 3 * q, (31, 30, 30, 31)[q - 1])
            out.update(start=dt.date(y, 3 * q - 2, 1).isoformat(), end=end.isoformat(), months=3, key=qkey(end))
    if "당기누계실적" in per:
        out["cum_start"] = per["당기누계실적"][0].isoformat()
    uname, mul = _unit(body)
    if not mul:
        uname, mul = _unit(text)
    out["unit"] = uname
    if not mul:
        out["why"] = "단위를 못 읽음"
        return out
    vals, cur_m, seen = {}, None, set()
    for cells in rows:
        if not cells:
            continue
        m = metric_of(cells[0])
        rest = cells[1:] if m else cells
        if m:
            cur_m = m
        if not rest or cur_m is None:
            continue
        head = rest[0].replace(" ", "")
        if head.startswith("당해"):
            slot, vs = "q", rest[1:]
        elif head.startswith("누계") or head.startswith("누적"):
            slot, vs = "cum", rest[1:]
        elif m and num(rest[0]) is not None:
            slot, vs = "q", rest
        else:
            if not m:
                cur_m = None                          # 지표 묶음 밖의 줄 — 다음 지표 줄까지 값을 받지 않는다
            continue
        if (cur_m, slot) in seen:
            continue                                  # 첫 표만(연결 표 뒤 별도 표가 붙는 꼴)
        seen.add((cur_m, slot))
        nums = [num(x) for x in vs]
        if len(vs) >= 7:
            cur, prev, qoq, base, yoy = nums[0], nums[1], nums[2], nums[4], nums[5]
        elif len(vs) >= 5:
            cur, prev, qoq, base, yoy = nums[0], nums[1], nums[2], nums[3], nums[4]
        elif len(vs) >= 3:
            cur, prev, qoq, base, yoy = nums[0], None, None, nums[1], nums[2]
        else:
            continue
        d = vals.setdefault(cur_m, {})
        if slot == "q":
            d.update(cur=None if cur is None else cur * mul, prev=None if prev is None else prev * mul, qoq=qoq,
                     base=None if base is None else base * mul, yoy=yoy)
        else:
            d.update(cum=None if cur is None else cur * mul, cum_base=None if base is None else base * mul)
    out["vals"] = vals
    # 검산 — 원문의 전년동기대비 증감율과 우리가 센 증감율(기준 > 0 일 때만)
    bad = []
    for k, d in vals.items():
        c, b, y = d.get("cur"), d.get("base"), d.get("yoy")
        if c is not None and b and b > 0 and y is not None and c > 0:
            if abs((c / b - 1) * 100 - y) > CHECK_TOL and abs((c / b - 1) * 100 - y) > abs(y) * 0.02:
                bad.append(k)
    out["check"] = "검산 어긋남(%s)" % "·".join(bad) if bad else "ok"
    if not vals:
        out["why"] = "실적 표를 못 읽음"
    elif "end" not in out:
        out["why"] = "실적 기간을 못 읽음"
    m = re.search(r"정보제공\s*\(?예정\)?\s*일자\s*([0-9]{4}[-./년 ]+[0-9]{1,2}[-./월 ]+[0-9]{1,2})", text)
    if m:
        d0 = _date(m.group(1))
        out["info_date"] = d0.isoformat() if d0 else None
    return out


def _lab(cell):
    """칸 글 → 이름표 비교용('3. 개최목적' → '개최목적', 빈칸 없앰)."""
    return re.sub(r"^\d+\s*[.)]\s*", "", cell or "").replace(" ", "")


def field(rows, names):
    """이름표 칸(names 가운데 하나)의 값 — 같은 줄 뒤 칸들, 비었으면 다음 줄. 없으면 ''."""
    for i, cells in enumerate(rows):
        for k, c in enumerate(cells):
            if _lab(c) in names:
                v = " ".join(x for x in cells[k + 1:] if x).strip()
                if not v and i + 1 < len(rows):
                    v = " ".join(x for x in rows[i + 1] if x).strip()
                if v:
                    return v
    return ""


def parse_notice(doc):
    """결산실적공시 예고 → {date(공시예정일), start, end, key} 또는 why."""
    rows = rows_of(doc)
    out = {"v": PARSE_V}
    start = _date(field(rows, ("시작일",)))
    end = _date(field(rows, ("종료일",)))
    when = _date(field(rows, ("결산실적공시예정일", "공시예정일", "결산실적공시예정일자")))
    if when is None:
        t = text_of(doc)
        m = re.search(r"공시\s*예정\s*일\D{0,30}?(\d{4}\s*[-./년]\s*\d{1,2}\s*[-./월]\s*\d{1,2})", t)
        when = _date(m.group(1)) if m else None
        if start is None:
            m = re.search(r"시작일\D{0,10}(\d{4}-\d{2}-\d{2})", t)
            start = _date(m.group(1)) if m else None
        if end is None:
            m = re.search(r"종료일\D{0,10}(\d{4}-\d{2}-\d{2})", t)
            end = _date(m.group(1)) if m else None
    if when:
        out["date"] = when.isoformat()
    if start:
        out["start"] = start.isoformat()
    if end:
        out["end"] = end.isoformat()
        out["key"] = qkey(end)
        if start:
            out["months"] = _months(start, end)
    if not when:
        out["why"] = "공시예정일을 못 읽음"
    return out


IR_NOT = re.compile(r"NDR|탐방|방문|세미나|포럼|컨퍼런스\s*참[가석]|Conference\s*참[가석]|박람회|전시회|해외\s*IR", re.I)
_IR_LAB = re.compile(r"^\s*(?:\(\d+\)|\d+\s*[.)]|[가-하]\s*[.)]|[①-⑳]|[-·•○●□■※])\s*")


def _ir_lab(cell):
    return _IR_LAB.sub("", cell or "").split(":")[0].split("：")[0].replace(" ", "")


def _ir_when(rows, names, k=3):
    """이름표(일시 · 개최일시 …) 줄부터 k 줄 안의 첫 날짜와 그 뒤 첫 시각 → (date, 'HH:MM' | None).
    유가증권 서식은 같은 줄(['1. 일시 및 장소', '일시', '2026-11-11', '10:30']), 코스닥 · 코넥스 서식은 두 줄 아래
    (['1. 일시', '행사일', …] → ['시작일', '종료일', '시작시간', …] → ['2026-10-19', '2026-10-19', '10:00', '11:00'])."""
    for i, cells in enumerate(rows):
        if not any(_ir_lab(c) in names for c in cells):
            continue
        for j in range(i, min(len(rows), i + k + 1)):
            txt = " ".join(rows[j])
            m = _DATE.search(txt)
            if not m:
                continue
            d = _date(m.group(0))
            tm = re.search(r"(\d{1,2}):(\d{2})", txt[m.end():])
            return d, ("%02d:%s" % (int(tm.group(1)), tm.group(2)) if tm else None)
    return None, None


def _ir_field(rows, names):
    for i, cells in enumerate(rows):
        for k, c in enumerate(cells):
            if _ir_lab(c) in names:
                v = " ".join(x for x in cells[k + 1:] if x).strip()
                if not v and i + 1 < len(rows):
                    v = " ".join(x for x in rows[i + 1] if x).strip()
                if v:
                    return v
    return ""


def parse_ir(doc):
    """기업설명회(IR) 개최 안내 → {date, time, purpose, method, earn(실적 설명회인가), key(목적의 'YYYY년 N분기')}.
    유가증권(개최목적 · 개최방법 · 주요 설명회내용)과 코스닥 · 코넥스(실시목적 · 실시방법 · 주요내용) 서식을 다 읽고, 표에서 못 찾으면 글에서."""
    rows = rows_of(doc)
    out = {"v": IR_V}
    d0, t0 = _ir_when(rows, ("일시", "개최일시", "일자", "개최일자", "행사일", "일시및장소"))
    got = {"purpose": _ir_field(rows, ("개최목적", "실시목적", "목적")), "method": _ir_field(rows, ("개최방법", "실시방법", "방법")),
           "content": _ir_field(rows, ("주요설명회내용(요약)", "주요설명회내용", "주요내용", "설명회내용"))}
    if d0 is None:
        t = text_of(doc)
        m = re.search(r"(?:개최\s*)?일\s*[시자]\D{0,40}?(\d{4}\s*[-./년]\s*\d{1,2}\s*[-./월]\s*\d{1,2})(?:\D{0,30}?(\d{1,2}):(\d{2}))?", t)
        if m:
            d0 = _date(m.group(1))
            t0 = "%02d:%s" % (int(m.group(2)), m.group(3)) if m.group(2) else None
        for k, w in (("purpose", r"(?:개최|실시)\s*목적"), ("method", r"(?:개최|실시)\s*방법"), ("content", r"주요\s*(?:설명회\s*)?내용")):
            if not got[k]:
                mm = re.search(w + r"\s*(?:\(요약\))?\s*[:：]?\s*(.{1,120}?)(?=\s\d+\s*\.\s|$)", t)
                got[k] = mm.group(1).strip() if mm else ""
    if d0:
        out["date"] = d0.isoformat()
        if t0:
            out["time"] = t0
    for k in ("purpose", "method", "content"):
        if got.get(k):
            out[k] = got[k][:160]
    blob = " ".join(got.get(k, "") for k in ("purpose", "content"))
    out["earn"] = bool(re.search(r"실적|결산", blob)) and not IR_NOT.search(blob + " " + got.get("method", ""))
    m = re.search(r"(\d{2,4})\s*년\s*([1-4])\s*분기", blob) or re.search(r"(\d{2,4})\s*년\s*(연간|결산|4분기)", blob)
    if m:
        y = int(m.group(1))
        y = y + 2000 if y < 100 else y
        q = 4 if not m.group(2).isdigit() else int(m.group(2))
        out["key"] = "%d%02d" % (y, 3 * q)
    if not d0:
        out["why"] = "일시를 못 읽음"
    return out


# ---------------------------------------------------------------- 정정 묶기
def merge_versions(versions):
    """같은 회사 · 같은 분기 공시들 [(rcept_dt, rcept_no, report_nm, parsed)] (오래된 순) → 한 줄.
    발표일 = 첫 공시(정정 아닌 것이 있으면 그 가운데 첫 것), 숫자 = 마지막 판부터 앞 판으로 빈 지표를 채움."""
    if not versions:
        return None
    vs = sorted(versions, key=lambda x: (x[0], x[1]))
    orig = [v for v in vs if not is_amend(v[2])]
    first = (orig or vs)[0]
    vals = {}
    for v in reversed(vs):
        for k, d in ((v[3] or {}).get("vals") or {}).items():
            if k not in vals and d.get("cur") is not None:
                vals[k] = d
    last = vs[-1][3] or {}
    return {"d": first[0], "rcept": first[1], "amends": [v[1] for v in vs if v[1] != first[1]], "vals": vals,
            "unit": last.get("unit") or (first[3] or {}).get("unit"), "check": last.get("check"),
            "start": last.get("start") or (first[3] or {}).get("start"), "end": last.get("end") or (first[3] or {}).get("end"),
            "months": last.get("months") or (first[3] or {}).get("months"), "key": last.get("key") or (first[3] or {}).get("key")}


# ---------------------------------------------------------------- 예상치 · 판정
def _before(day, at, t):
    """기록(at 날, t 시각)이 발표일 day 전인가 — 당일은 CONS_CUT 전 기록만."""
    return bool(at) and (at < day or (at == day and bool(t) and t < CONS_CUT))


def pick_consensus(hist, key, d):
    """컨센서스 기록(재무.consensus_history) 가운데 발표일 d('YYYYMMDD') 전 마지막 것
    → {영업이익, 매출액, 당기순이익, at(값이 그렇게 바뀐 날), at_t, seen(발표 전 마지막으로 이 값을 본 날), age, stale} | None.
    d 당일 기록은 CONS_CUT 전 것만. 이력은 값이 바뀔 때만 한 줄 쌓이고(재무.record_consensus), 같은 값을 다시 보면 그 줄의 확인일 · 확인시각을
    고친다 — 다음 줄(바뀐 값)이 없는 한 그 값은 확인일까지 걸려 있었다. age = 발표일 − seen(확인일이 발표 뒤면 발표일까지 걸려 있던 것)."""
    if not hist or not key or not d:
        return None
    day = "%s-%s-%s" % (d[:4], d[4:6], d[6:8])
    best = None
    for e in hist.get("_이력") or []:
        if e.get("분기") != key:
            continue
        if _before(day, e.get("기록일") or "", e.get("기록시각") or ""):
            best = e
    if best is None:
        return None
    seen = best.get("기록일")
    cf = best.get("확인일")
    if cf and cf > seen:
        seen = min(cf, day)                  # 확인이 발표 뒤여도 그 사이 바뀐 줄이 없었다 = 발표 때 걸려 있던 값
    try:
        age = (dt.date(int(d[:4]), int(d[4:6]), int(d[6:8])) - dt.date.fromisoformat(seen)).days
    except (TypeError, ValueError):
        age = None
    return {"영업이익": best.get("영업이익"), "매출액": best.get("매출액"), "당기순이익": best.get("당기순이익"),
            "at": best.get("기록일"), "at_t": best.get("기록시각"), "seen": seen, "age": age, "stale": age is not None and age > CONS_STALE}


def gap_pct(act, est):
    if act is None or est is None or est == 0:
        return None
    return (act - est) / abs(est) * 100


def judge(act, est, rev_act=None, rev_est=None):
    """영업이익 실제 vs 예상 → (판정, 차이%(소수 한 자리), 까닭). 판정 None = 대조 못 함.
    문턱은 화면에 보이는 반올림 값으로 가른다(+9.96% 가 '+10.0% 보통'으로 보이지 않게).
    작은 예상 이익 규칙은 문턱 판정을 보통으로 되돌릴 때만 — 부호가 같고, 예상 이익이 예상 매출의 SMALL_MARGIN% 밑이고, 차이가 SMALL_BASE% 안일 때."""
    if act is None or est is None:
        return None, None, "예상치 또는 실적 없음"
    g = gap_pct(act, est)
    g = None if g is None else round(g, 1)
    if rev_act and rev_est and rev_est > 0 and rev_act > 0 and not (REV_SANE[0] <= rev_act / rev_est <= REV_SANE[1]):
        return None, g, "매출이 예상의 %.1f배 — 기준(연결 · 별도 · 단위)이 다를 수 있어 대조하지 않는다" % (rev_act / rev_est)
    if g is None:                                      # 예상 0
        return ("서프라이즈" if act > 0 else "쇼크" if act < 0 else "보통"), None, None
    v = "서프라이즈" if g >= SURPRISE else "쇼크" if g <= SHOCK else "미스" if g <= MISS else "보통"
    if (v != "보통" and rev_est and rev_est > 0 and (act > 0) == (est > 0)
            and abs(est) < rev_est * SMALL_MARGIN / 100 and abs(act - est) < rev_est * SMALL_BASE / 100):
        return "보통", g, ("문턱으로는 %s 이지만 예상 이익이 예상 매출의 %.0f%% 밑이고 차이가 매출의 %.1f%% 안 — 작은 예상 이익 위에서 %% 가 부푼 것"
                         % (v, SMALL_MARGIN, SMALL_BASE))
    return v, g, None


def yoy_class(cur, base):
    """전년 동기 영업이익 대비 → (갈래, 증감%)."""
    if cur is None or base is None:
        return None, None
    if base > 0 and cur > 0:
        p = (cur / base - 1) * 100
        return ("증익" if p >= YOY_UP else "감익" if p <= YOY_DN else "비슷"), p
    if base <= 0 < cur:
        return "흑자전환", None
    if cur <= 0 < base:
        return "적자전환", None
    return "적자지속", None


def tone(j, y):
    """좋음 · 나쁨 · None 과 그 기준('예상' | '전년')."""
    if j:
        return ("good" if j in GOOD_J else "bad" if j in BAD_J else None), "예상"
    if y:
        return ("good" if y in GOOD_Y else "bad" if y in BAD_Y else None), "전년"
    return None, None


def flag(tn, x):
    if tn is None or x is None:
        return None
    if tn == "good" and x <= -REACT_FLAG:
        return "좋은데 빠짐"
    if tn == "bad" and x >= REACT_FLAG:
        return "나쁜데 오름"
    return None


# ---------------------------------------------------------------- 주가 반응
def reaction(px, mkt, d, final_ok=None):
    """px · mkt = {YYYYMMDD: 종가}, d = 발표일. → {b: 전날, a: 다음 거래일, r, m, x, r0(발표일 하루), r1(다음 날 하루), r5, x5, r20, x20, prov}.
    r = a 종가 ÷ b 종가 − 1 (%), m = 같은 날들 시장, x = r − m (%p). k 거래일 = a 부터 k 번째 거래일 종가 ÷ b 종가.
    final_ok(날짜) 가 False 면 그날 종가는 아직 확정 전(prov)."""
    if not px or not d:
        return None
    ds = sorted(px)
    i = bisect.bisect_left(ds, d)
    if i == 0:
        return None
    b = ds[i - 1]
    j = bisect.bisect_right(ds, d)

    def m_at(x):
        """그날 지수 종가만 — 지수 캐시에 그날이 없으면(받기 실패 · 묵은 캐시) 짧은 창으로 바꿔 쓰지 않고 비운다(시장 대비 = 기다림)."""
        return (mkt or {}).get(x)

    out = {"b": b}
    pb, mb = px[b], m_at(b)
    if not pb:
        return None
    if i < len(ds) and ds[i] == d:
        out["r0"] = round((px[d] / pb - 1) * 100, 2)
    if j >= len(ds):
        return out
    a = ds[j]
    out["a"] = a
    r = px[a] / pb - 1
    out["r"] = round(r * 100, 2)
    out["r1"] = round((px[a] / px[ds[j - 1]] - 1) * 100, 2)        # 다음 거래일 하루(발표일이 휴장이면 r 과 같다)
    ma = m_at(a)
    if mb and ma:
        out["m"] = round((ma / mb - 1) * 100, 2)
        out["x"] = round(out["r"] - out["m"], 2)
    for k in (5, 20):
        jj = j + k - 1
        if jj < len(ds) and (final_ok is None or final_ok(ds[jj])):      # 끝 날 종가가 굳은 것만(장중 봉으로 5 · 20일을 내지 않는다)
            rk = px[ds[jj]] / pb - 1
            out["r%d" % k] = round(rk * 100, 2)
            me = m_at(ds[jj])
            if mb and me:
                out["x%d" % k] = round((rk - (me / mb - 1)) * 100, 2)
    if final_ok is not None and not final_ok(a):
        out["prov"] = True
    return out


# ---------------------------------------------------------------- 발표 예정 추정
def same_weekday_next_year(d):
    """작년 그날 → 올해 같은 요일 가장 가까운 날(+364일)."""
    return d + dt.timedelta(days=364)


MONTHLY = (1, 2)               # 실적 기간이 1~2개월 = 월 매출 공시(현대차 · 기아 · 카지노 · 백화점 · 가스공사 — '영업(잠정)실적' 이름으로 달마다) — 분기 실적이 아니다


def season_of(key):
    """분기 키 → 시즌(그 날 또는 그 앞의 달력 분기 말). 결산월이 달력과 다른 회사의 '10월 말 분기'는 9월 시즌과 같이 나온다."""
    try:
        y, m = int(key[:4]), int(key[4:6])
    except (TypeError, ValueError):
        return key
    q = (m // 3) * 3
    return "%d12" % (y - 1) if q == 0 else "%d%02d" % (y, q)


def season_key(today):
    """오늘 기준 '지금 시즌' = 가장 최근에 끝난 분기 말 키."""
    y, m = today.year, today.month
    q_end_m = ((m - 1) // 3) * 3          # 이번 분기 앞 분기의 마지막 달
    if q_end_m == 0:
        return "%d12" % (y - 1)
    return "%d%02d" % (y, q_end_m)


def key_end(key):
    y, m = int(key[:4]), int(key[4:6])
    return dt.date(y, m, (31, 28 + (y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)), 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)[m - 1])


def prev_key(key, n=1):
    y, m = int(key[:4]), int(key[4:6])
    t = y * 12 + (m - 1) - 3 * n
    return "%d%02d" % (t // 12, t % 12 + 1)


def fix_ytd_quarters(q):
    """상세 그림의 분기 줄(key · rev/op/ni/oni · 같은 보고서에 실린 전년 같은 분기 값 *_p · src) 중
    첫 정기 보고서가 누적(반기 = 1~2분기 합, 3분기 = 1~3분기 합, 사업 = 1년)만 실어 그 누적이 분기 값으로 들어간 분기를 바로잡는다
    (새로 상장한 회사 — 가속도 캐시 2025Q2 매출이 1~2분기 합인 식). 다음 해 1~n분기 보고서의 전년 값(*_p) 합이 그 분기 값과 맞으면
    누적으로 보고, 다음 해 같은 분기 보고서의 전년 값(3개월)으로 바꾼다 — fix='누적'. 그 분기의 *_p 도 누적끼리라 지운다.
    가속도 캐시(원장)는 건드리지 않는다 — 이 함수는 넘겨받은 줄만 고친다."""
    byk = {x.get("key"): x for x in q if x.get("key")}
    for k, x in byk.items():
        n = int(k[4:6]) // 3
        if n < 2 or x.get("src") != "DART":
            continue
        pv = byk.get(prev_key(k))
        if pv and pv.get("src") == "DART" and any(pv.get(m) is not None for m in ("rev", "op")):
            continue                                                  # 같은 해 앞 분기 보고서가 있으면 첫 보고서가 아니다
        nxt = [byk.get(prev_key(k, -4 + j)) for j in range(n)]     # 다음 해 n분기, n-1분기, …, 1분기
        sums, apart = [], False
        for m in ("rev", "op"):                                       # 매출 · 영업이익 둘 다(있는 것 모두) 누적 합과 맞아야
            v, ps = x.get(m), [(p or {}).get(m + "_p") for p in nxt]
            if v is None or any(p is None for p in ps):
                continue
            s = sum(ps)
            sums.append(abs(v - s) <= 0.005 * max(abs(v), abs(s)))
            apart = apart or abs(v - ps[0]) > 0.03 * max(abs(ps[0]), 1.0)   # 3개월 값과는 달라야(누적 = 3개월이면 고칠 것 없음)
        hit = bool(sums) and all(sums) and apart
        if hit:
            for m in ("rev", "op", "ni", "oni"):
                x[m] = (nxt[0] or {}).get(m + "_p")
                x[m + "_p"] = None
            x["fix"] = "누적"
    return q


def mark_stub_quarters(q):
    """분할 · 신설 첫 기간 — 첫 정기 보고서 분기가 3개월이 안 되는 회사(한화비전 2024Q3 = 9월 한 달, OCI 2023Q2 = 5~6월).
    고르는 법: 첫 DART 분기 k0 의 매출이 ① 다음 해 같은 분기 보고서에 실린 전년 값(rev_p)과 같고(그 보고서도 짧은 기간끼리 맞댐)
    ② 다음 분기 보고서엔 전년 값이 없고(그 전엔 회사가 없었다 — 다음 분기가 4분기면 그 다음 분기로 본다: 4분기 줄은 사업보고서 − 3분기
    누적이라 전년 값이 원래 없다, 이노션 2015Q3 같은 새 상장사를 거른다) ③ 다음 분기 매출의 80% 에 못 미치면 part=True.
    그림은 그 분기를 테두리만 그리고, 그 분기를 기준으로 하는 전분기 · 전년 동기 대비를 비운다. 전체 줄(자르기 전)에 돌린다.
    가속도 원장 v6 부터는 원장이 설립일까지 보고 '품질 stub' 을 단다 — ann_detail 은 그걸 쓰고, 이 함수는 옛 판 원장에만 부른다."""
    ks = sorted(x["key"] for x in q if x.get("key") and x.get("src") == "DART")
    if not ks:
        return q
    byk = {x.get("key"): x for x in q if x.get("key")}
    x0 = byk[ks[0]]
    v = x0.get("rev")
    ny, nx = byk.get(prev_key(ks[0], -4)), byk.get(prev_key(ks[0], -1))
    if v is None or v <= 0 or not ny or not nx:
        return q
    nq = nx if nx["key"][4:6] != "12" else byk.get(prev_key(ks[0], -2))
    p, w = ny.get("rev_p"), nx.get("rev")
    if p is None or abs(p - v) > 0.005 * max(abs(p), abs(v)) or not nq or nq.get("rev_p") is not None or w is None or not v < 0.8 * w:
        return q
    x0["part"] = True
    return q


def refill_bad_quarters(q):
    """손익 표를 못 읽은 분기(가속도 원장 품질 'neg' — 매출이 0 이하로 읽혀 지웠고 같은 표의 영업이익 · 순이익도 엉뚱하다: 삼성카드 2023Q2
    영업이익 7.7억 ↔ 앞뒤 분기 1,900억대) — ann_detail 이 값을 비우고 bad='neg' 를 단 줄을, 다음 해 같은 분기 보고서에 함께 실린 그 분기 값
    (*_p — 회사가 다시 적은 3개월 값)으로 채운다 — refill=True. 다음 해 보고서가 없거나 그 보고서도 못 읽었으면 빈 칸 그대로(비교 기준에서 빠진다)."""
    byk = {x.get("key"): x for x in q if x.get("key")}
    for k, x in byk.items():
        if not x.get("bad"):
            continue
        ny = byk.get(prev_key(k, -4))
        if not ny or ny.get("src") != "DART" or ny.get("bad") or not any(ny.get(m + "_p") is not None for m in ("rev", "op", "ni")):
            continue
        for m in ("rev", "op", "ni", "oni"):
            x[m] = ny.get(m + "_p")
        x["refill"] = True
    return q


FS_OF = {"연결": "CFS", "별도": "OFS"}


def _pow10(r):
    """비가 10의 거듭제곱(±5%)인가 — 천 원 ↔ 백만 원 같은 단위 오독의 표지(달러 · 위안 환율 같은 비와 가른다)."""
    return r > 0 and abs(r / 10 ** round(math.log10(r)) - 1) <= 0.05


def drop_unit_breaks(q, row):
    """보고 단위 · 통화가 공시와 다른 정기 보고서 분기를 비운다(두산밥캣 2024Q1~ = 달러 보고 — 원화 공시 값의 1/1,300 쯤. 가속도 원장 v6 은
    원화로 바꿔 두므로 여기 걸리지 않는다 — 옛 판 원장용).
    닻: 이번 잠정 공시(row)에 함께 실린 직전 분기 매출(p.rev) ↔ 그 분기 보고서 매출, 전년 동기 매출(b.rev) ↔ 4분기 앞 보고서 매출.
    기준(연결 · 별도)이 공시와 다른 보고서는 닻으로 쓰지 않는다(지주사 별도 공시 매출은 연결의 1% 밑일 수 있다 — 단위가 아니라 기준 차이).
    닻마다 따로 본다 — 비가 [0.01, 100] 밖인 닻이 하나라도 있으면(다른 닻이 맞아도 — 달러로 바꾼 첫 두 시즌) 그 닻 분기와 자릿수가 같은
    (100배 안) 정기 보고서 분기의 값 · 전년 값을 지우고 unit_bad=True(잠정 줄은 그대로 — 그 분기는 ann_detail 이 잠정 줄로 바꿔 끼운다).
    다만 이력 안에 100배 넘는 계단이 없으면(이력 전체가 한 단위) 비가 10의 거듭제곱일 때는 공시 쪽 단위 오독으로 보고 지우지 않는다 —
    잘못 읽은 공시 하나가 앞뒤가 맞는 이력을 지우지 못하게."""
    if not row or not row.get("key"):
        return q
    byk = {x.get("key"): x for x in q if x.get("key")}
    k, fb = row["key"], FS_OF.get(row.get("basis"))
    bad = []
    for kk, b in ((prev_key(k), (row.get("p") or {}).get("rev")), (prev_key(k, 4), (row.get("b") or {}).get("rev"))):
        x = byk.get(kk)
        v = (x or {}).get("rev")
        if not x or x.get("src") == "잠정" or not v or not b or v <= 0 or b <= 0:
            continue
        if fb and x.get("fs") and x["fs"] != fb:
            continue
        if not 0.01 <= b / v <= 100:
            bad.append((b / v, {m: x.get(m) for m in ("rev", "op", "ni")}))   # 닻 분기 값 — 지우기 전에 떠 둔다(그 분기도 지워진다)
    if not bad:
        return q
    ref = bad[0][1]

    def same_unit(y):
        # 자릿수 비교 — 매출로, 매출이 빈 분기는 영업이익 · 순이익으로(같은 줄끼리). 견줄 값이 없으면 None
        m = next((m for m in ("rev", "op", "ni") if y.get(m) and ref.get(m)), None)
        return None if m is None else 0.01 <= abs(y[m] / ref[m]) <= 100
    hist = [(y, same_unit(y)) for y in q if y.get("src") != "잠정"]
    if not any(s is False for _, s in hist) and _pow10(bad[0][0]):
        return q
    for y, s in hist:
        if not s:
            continue
        for m in ("rev", "op", "ni", "oni"):
            y[m] = None
            y[m + "_p"] = None
        y["unit_bad"] = True
    return q


def mark_basis_gaps(q, filings):
    """잠정 줄(분기 보고서 대신 들어간 잠정실적 칸)마다 막대 기준(연결 · 별도)과 다른지 단다 — gap=True 면 그림이 그 칸 막대를 빼고 표시만.
    filings = {분기 키: 그 잠정 공시 줄(result.json — basis · p 직전 분기 값 · b 전년 동기 값)}.
    ① 그 분기 앞(없으면 뒤) 가장 가까운 정기 보고서 분기의 fs 와 공시 basis 를 맞댄다 — 이력 전체의 다수결이 아니다(별도 → 연결로 바꾼
       세아제강 · 케이씨텍 · LS마린솔루션은 옛 별도 분기가 더 많아도 최근 분기가 연결). 라벨이 달라도 공시에 함께 실린 직전 분기 · 전년 동기
       값이 그 분기 보고서 값과 다 0.5% 안이면(둘 이상 맞대어) 같은 기준으로 본다(명인제약은 영업이익이 2.4% 달라 다른 기준 그대로).
    ② fs 가 없는 이력(네이버 재무 요약)은 값으로 — 공시의 직전 분기 · 전년 동기 매출이 그 칸 막대와 같은 쪽으로 5% 넘게(닻 하나뿐이면
       10%) 어긋나면 기준이 다르다고 본다(SK리츠 별도 공시 ↔ 네이버 0.61배 — 고쳐 실린 값이 아니다).
    함께 다는 것: hfs(그 칸 앞 막대의 fs), gap_how('fs' | 'anchor'), gap_ab([공시 값, 막대 값, 막대 분기] — anchor 때)."""
    byk = {x.get("key"): x for x in q if x.get("key")}
    hist = sorted(k for k, x in byk.items() if x.get("src") in ("DART", "네이버") and any(x.get(m) is not None for m in ("rev", "op", "ni")))
    for x in q:
        if x.get("src") != "잠정" or not x.get("key"):
            continue
        for f in ("gap", "hfs", "gap_how", "gap_ab"):
            x.pop(f, None)
        k, fil = x["key"], filings.get(x["key"]) or {}
        before, after = [kk for kk in hist if kk < k], [kk for kk in hist if kk > k]
        near = byk[before[-1]] if before else (byk[after[0]] if after else None)
        if not near:
            continue
        pairs = [(byk[kk], o) for kk, o in ((prev_key(k), fil.get("p")), (prev_key(k, 4), fil.get("b")))
                 if o and kk in byk and byk[kk].get("src") in ("DART", "네이버")]
        hfs, fb = near.get("fs"), FS_OF.get(x.get("basis"))
        if hfs:
            x["hfs"] = hfs
        if hfs and fb:
            if hfs == fb:
                continue
            cmp = [abs(o[m] - y[m]) <= 0.005 * max(abs(o[m]), abs(y[m])) for y, o in pairs for m in ("rev", "op", "ni")
                   if o.get(m) is not None and y.get(m) is not None and (o[m] or y[m])]
            if len(cmp) >= 2 and all(cmp):
                continue
            x["gap"], x["gap_how"] = True, "fs"
        elif not hfs:
            rs = [(o["rev"] / y["rev"], o["rev"], y["rev"], y["key"]) for y, o in pairs
                  if (o.get("rev") or 0) > 0 and (y.get("rev") or 0) > 0]
            lim = 0.05 if len(rs) > 1 else 0.10
            if rs and (all(r > 1 + lim for r, *_ in rs) or all(r < 1 - lim for r, *_ in rs)):
                x["gap"], x["gap_how"], x["gap_ab"] = True, "anchor", list(rs[0][1:])
    return q


# ---------------------------------------------------------------- 관심종목(파일만 읽는다 — 네트워크 없음)
def watch_codes(base):
    """관심 장부(개인/관심장부.json — 환경변수 ORBIT_WATCH_PATH 가 있으면 그 파일, 닫힌 항목 뺌) · 매매 일지(아직 남은 보유) ·
    이 탭의 별표(개인/실적발표/관심.json) → {코드: 출처들}."""
    import json
    import os

    def rd(p):
        try:
            with open(p, "r", encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, ValueError):
            return {}
    out = {}
    ok = CODE_RE
    led = os.environ.get("ORBIT_WATCH_PATH") or os.path.join(base, "개인", "관심장부.json")
    for e in (rd(led) or {}).get("entries") or []:
        c = str(e.get("code") or "")
        if ok.fullmatch(c) and not e.get("closed"):          # 관심장부.py 는 닫으면 e["closed"] = {date, why}
            out.setdefault(c, []).append("관심 장부")
    pos = {}
    for t in (rd(os.path.join(base, "개인", "매매일지.json")) or {}).get("trades") or []:
        c = str(t.get("code") or "")
        if ok.fullmatch(c):
            try:
                q = float(t.get("qty") or 0)
            except (TypeError, ValueError):
                q = 0
            pos[c] = pos.get(c, 0) + (q if t.get("side") == "buy" else -q)
    for c, q in pos.items():
        if q > 0:
            out.setdefault(c, []).append("보유")
    for c in (rd(os.path.join(base, "개인", "실적발표", "관심.json")) or {}).get("codes") or []:
        if ok.fullmatch(str(c)):
            out.setdefault(str(c), []).append("별표")
    return out


# ---------------------------------------------------------------- 시즌 요약
def _stat(xs):
    xs = [x for x in xs if x is not None]
    if not xs:
        return {"n": 0}
    return {"n": len(xs), "mean": round(statistics.fmean(xs), 2), "med": round(statistics.median(xs), 2),
            "up": round(sum(1 for x in xs if x > 0) / len(xs) * 100, 1), "few": len(xs) < FEW}


def summarize(rows):
    """시즌 줄들(수집기 build 의 줄 — j 판정 · yc 전년 갈래 · cons 예상치 · re 반응 · fl 꼬리표) →
    {n, judged, by_judge{판정: n}, by_yoy{갈래: n — 예상치 없는 줄만}, react{묶음: 시장 대비 반응 통계}, flags{…: n}, pending}.
    반응은 확정 종가(prov 아님)만 센다."""
    out = {"n": len(rows), "judged": 0, "by_judge": {}, "by_yoy": {}, "react": {}, "flags": {}, "pending": 0}
    groups = {}
    for r in rows:
        j, y = r.get("j"), r.get("yc")
        if j:
            out["judged"] += 1
            out["by_judge"][j] = out["by_judge"].get(j, 0) + 1
        elif y and not r.get("cons"):
            out["by_yoy"][y] = out["by_yoy"].get(y, 0) + 1
        if r.get("fl"):
            out["flags"][r["fl"]] = out["flags"].get(r["fl"], 0) + 1
        rx = r.get("re") or {}
        x = None if rx.get("prov") else rx.get("x")
        if x is None:
            out["pending"] += 1
            continue
        g = ("예상 · " + j) if j else ("전년 · " + y) if (y and not r.get("cons")) else None
        if g:
            groups.setdefault(g, []).append(x)
        groups.setdefault("전체", []).append(x)
    order = ["전체"] + ["예상 · " + j for j in JUDGE] + ["전년 · " + y for y in ("흑자전환", "증익", "비슷", "감익", "적자전환", "적자지속")]
    out["react"] = {g: _stat(groups[g]) for g in order if g in groups}
    return out
