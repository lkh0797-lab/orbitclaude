# -*- coding: utf-8 -*-
"""
DART 주요계정 분기 대조 — 가속도 분기 손익(우리가 고른 줄)을 같은 공시에서 DART 가 뽑은 매출액 · 영업이익 · 당기순이익과 맞댄다(2026-12-10).

가속도 선은 단일회사 전체 재무제표(fnlttSinglAcntAll)에서 우리가 줄을 골라 읽은 값이다(재무.py PICK · 드러켄밀러.py, 원장이 없는 해는
본문재무.py). 주요계정(다중회사 fnlttMultiAcnt)은 같은 공시에서 DART 가 뽑은 세 줄이다. 둘이 다르면 우리 줄 고르기를 확인할 거리다.
회사 공시 자체의 오류 · 증권사(FnGuide) 정의와의 차이는 못 잡는다 — 한투 분기 대조(2026-11-11 종료)를 완전히 대신하지 못한다.
DART 만 쓴다(증권사 자료 아님). 설계 · 인계: docs/DART주요계정_분기대조_인계.md.

첫 실호출로 정한 것(2026-12-10, 메인 PC — 전 종목 995곳 · 보고서 3개 · 표본 9곳 × 2015~2026 전 보고서):
  * 한 번에 corp_code 쉼표로 최대 100곳(넘으면 021). 연결(CFS) · 별도(OFS) 줄이 같이 온다. 응답에 corp_code · stock_code 칸이 둘 다 있다.
  * 손익 줄 이름은 표준 글자뿐: '매출액' · '영업이익'(금융사 '영업이익(손실)') · '당기순이익(손실)'(ord 가 다른 두 줄 — 값은 늘 같다).
    그 밖에 법인세차감전 순이익 · 총포괄손익 · 영업비용 · 이자수익 · 순이자손익 … 금융사는 매출액 줄이 없다.
  * 1분기 · 반기 · 3분기 보고서: thstrm_amount = 3개월, thstrm_add_amount = 누적(삼성전자 2025 3분기 86.1조 · 누적 239.8조). thstrm_dt 는 손익
    줄에도 누적 기간('2025.01.01 ~ 2025.09.30')만 적혀 기간을 못 가른다. 사업보고서는 thstrm_amount = 연간(누적 칸 없음).
  * 자료는 2015 사업보고서부터(2015 1~3분기 = 013 — 전 표본). 금융사(KB금융 · 신한지주 · 삼성화재 · 삼성생명 · 미래에셋증권 등)는 2023 3분기부터 —
    가속도가 본문 표를 읽는 금융사 2015~2022 는 주요계정도 없어 맞댈 수 없다.
  * currency 는 KRW 말고 USD · JPY · CNY 도 있다(엘브이엠씨 · 두산밥캣 2023 사업보고서~ · 코오롱티슈진 …) — 가속도 점은 원화로 바꾼 값이라 맞대지 않는다.
  * 정정 공시가 나면 그 보고서 줄의 rcept_no 가 정정 접수번호로 바뀐다(KB금융 2025 반기 → 20260324) — 최근 보고서는 밤마다 다시 받는다.

캐시: 보고서(연도 × reprt_code) 하나에 파일 하나 — .cache/fin_key/<연도>_<reprt_code>.json
    {"v", "year", "reprt", "at"(마지막으로 쓴 때), "full_at"(대상 회사를 모두 물은 때),
     "firms": {종목코드: {"rc": 접수번호, "CFS"|"OFS": {"rev"|"op"|"ni": [3개월(사업보고서는 연간), 누적], "cur": 통화}}},
     "none": {종목코드: 물은 때}}   — 응답에 빠진 회사(그 회사 '없음')
회사마다 파일을 만들지 않는다(드라이브에서 작은 파일 수천 개는 느리다 — KH 2026-12-09 `ls .cache/druck/` 2분 넘음).
"""
import os
import re
import json
import time
import datetime as dt
from concurrent.futures import ThreadPoolExecutor

BASE = os.path.dirname(os.path.abspath(__file__))
DIR = os.path.join(BASE, ".cache", "fin_key")
URL = "https://opendart.fss.or.kr/api/fnlttMultiAcnt.json"
V = 1
CHUNK = 100                 # 한 번에 물을 회사 수(API 상한 — 넘으면 021)
PAUSE = 0.25                # 초 — 호출 사이
RECENT = 8                  # 최근 보고서 수 — 밤마다 대상 회사를 모두 다시 묻는다(늦은 제출 · 정정)
RECENT_EVERY = 20 * 3600    # 초 — 최근 보고서를 모두 다시 묻는 간격(하룻밤에 한 번)
BUDGET = 100                # 한 번 돌 때 옛 보고서 채우기 호출 상한(최근 보고서 다시 받기는 따로 — 8 × 10번 남짓)
FIRST = (2015, "11011")     # 자료가 있는 첫 보고서(2015 1~3분기는 013)
REPRTS = ("11013", "11012", "11014", "11011")           # 1분기 · 반기 · 3분기 · 사업보고서 = 분기 1~4
Q_OF = {r: i + 1 for i, r in enumerate(REPRTS)}
PERIOD_END = {"11013": (3, 31), "11012": (6, 30), "11014": (9, 30), "11011": (12, 31)}
ASK_AFTER, TRUST_AFTER = 14, 100   # 일 — 재무._stale_013 과 같다: 기간 끝 + 14일 뒤부터 묻고, 기간 끝 + 100일 전에 받은 '없음'은 하루 한 번 다시 묻는다
KEEP = ("000", "013")       # 캐시하는 상태(정상 · 데이터 없음). 020 요청 제한 · 800 점검 · 네트워크 오류 등은 캐시하지 않고 그 자리에서 멈춘다
NAMES = {"매출액": "rev", "영업이익": "op", "영업이익(손실)": "op", "당기순이익(손실)": "ni", "당기순이익": "ni"}
ITEMS = (("rev", "매출액"), ("op", "영업이익"), ("ni", "당기순이익"))     # 주요계정 칸 ↔ 가속도 점 칸
TOL, FLOOR = 0.02, 1e8      # 다름 = 2% 넘게 그리고 1억 원 넘게 — 서버 KFIN_TOL · 한투 · 키움 대조와 같다
SKIP_TAGS = ("fx", "unit", "ytd")   # 가속도 점이 원장 값을 고친 분기(외화 → 원화 · 보고서 단위 배수 · 첫 보고서 누적) — 주요계정은 고치기 전 값이라 맞대지 않는다

_get = None                 # 시험이 바꿔 끼우는 HTTP get(None 이면 requests.get)
_FIRM = {}                  # 종목코드 → (파일 서명, {(연도, 분기): 그 회사 칸}) — 화면이 같은 회사를 거듭 물을 때 파일을 다시 풀지 않게
_FIRM_MAX = 64


# ---------------------------------------------------------------- 작은 도구
def _mask(msg):
    """예외 문장의 키 값(crtfc_key 등)을 가리고 한 줄 · 300자로(서버._no_secret 과 같은 규칙)."""
    msg = re.sub(r"(?i)((?:crtfc_key|api_?key|appkey|appsecret|secret|token)=)[^&\s'\"]+", r"\1***", str(msg))
    return " ".join(msg.split())[:300]


def _num(v):
    """'333,605,938,000,000' · '-1,234' · '(1,234)' → 수. 빈 칸 · '-' 는 None."""
    if v is None:
        return None
    s = str(v).strip().replace(",", "").replace(" ", "")
    if not s or s in ("-", "--"):
        return None
    neg = s.startswith("(") and s.endswith(")")
    try:
        x = float(s.strip("()"))
    except ValueError:
        return None
    x = -x if neg else x
    return int(x) if x.is_integer() else x


def _isnum(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _path(year, reprt, d=None):
    return os.path.join(d or DIR, "%d_%s.json" % (int(year), reprt))


def _bytes(path):
    try:
        with open(path, "rb") as fh:
            return fh.read()
    except OSError:
        return None


def _load(b):
    """보고서 파일 바이트 → dict — 깨졌거나 판이 다르면 None."""
    if b is None:
        return None
    try:
        f = json.loads(b.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None
    return f if isinstance(f, dict) and f.get("v") == V else None


def read(year, reprt, d=None):
    """보고서 파일 하나 — 없거나 판이 다르면 None."""
    return _load(_bytes(_path(year, reprt, d)))


def _write(path, obj, tries=5, wait=0.2):
    """원자 쓰기(.tmp → replace). 읽는 쪽이 파일을 열고 있으면(드라이브 · 백신) 몇 번 다시. 못 쓰면 False."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, separators=(",", ":"))
    for i in range(tries):
        try:
            os.replace(tmp, path)
            return True
        except OSError:
            time.sleep(wait * (i + 1))
    try:
        os.remove(tmp)
    except OSError:
        pass
    return False


def _end(year, reprt):
    mo, dy = PERIOD_END[reprt]
    return dt.datetime(int(year), mo, dy)


def _iso(t):
    return t.isoformat(timespec="seconds")


def _parse_iso(s):
    try:
        return dt.datetime.fromisoformat(str(s))
    except (TypeError, ValueError):
        return None


def label(n):
    """분기 키 n(연도 × 4 + 분기 − 1) → '2025Q3'."""
    return "%dQ%d" % (n // 4, n % 4 + 1)


# ---------------------------------------------------------------- 받기
def parse(rows, corp_to_stock=None):
    """응답 줄 → {종목코드: {"rc", "CFS"|"OFS": {"rev"|"op"|"ni": [3개월, 누적], "cur"}}}. 손익 줄(sj_div IS)만 본다.
    회사는 corp_code 로 맞춘다(물은 회사 표 corp_to_stock) — 없으면 stock_code 칸. 같은 이름 둘째 줄(당기순이익 ord 61 · 62)은 버린다(ord 작은 것)."""
    corp_to_stock = corp_to_stock or {}
    out = {}

    def ordk(r):
        try:
            return int(r.get("ord") or 0)
        except (TypeError, ValueError):
            return 0
    for r in sorted(rows or [], key=ordk):
        sc = corp_to_stock.get(str(r.get("corp_code") or "").strip()) or str(r.get("stock_code") or "").strip()
        if not sc:
            continue
        e = out.setdefault(sc, {"rc": None})
        rc = str(r.get("rcept_no") or "").strip()
        if rc and (e["rc"] is None or rc > e["rc"]):
            e["rc"] = rc
        fs = r.get("fs_div")
        if r.get("sj_div") != "IS" or fs not in ("CFS", "OFS"):
            continue
        k = NAMES.get(re.sub(r"\s+", "", str(r.get("account_nm") or "")))
        if not k:
            continue
        f = e.setdefault(fs, {})
        if k in f:
            continue
        f[k] = [_num(r.get("thstrm_amount")), _num(r.get("thstrm_add_amount"))]
        cur = str(r.get("currency") or "").strip().upper()
        if cur:
            f.setdefault("cur", cur)
    return out


def _call(corps, year, reprt, key):
    """한 번 부르기 — (상태, 줄, 문장). 네트워크 · HTTP · JSON 오류는 상태 'net'(문장의 키는 가림)."""
    get = _get
    if get is None:
        import requests
        get = requests.get
    try:
        r = get(URL, timeout=60, params={"crtfc_key": key, "corp_code": ",".join(corps), "bsns_year": str(year), "reprt_code": reprt})
        r.raise_for_status()
        js = r.json()
    except Exception as e:
        return "net", [], _mask("%s: %s" % (type(e).__name__, e))
    if not isinstance(js, dict):
        return "net", [], "응답이 JSON 객체가 아님"
    return str(js.get("status") or ""), js.get("list") or [], _mask(js.get("message") or "")


def fetch(year, reprt, want, key, now=None, d=None, net=None, full=False):
    """want = {종목코드: 고유번호} — 이 보고서에서 물을 회사. CHUNK 곳씩 부르고 보고서 파일에 합쳐 쓴다(응답에 있는 회사 = firms,
    물었는데 빠진 회사 = none — 예전에 받은 값이 있으면 그대로 둔다). 000 · 013 만 반영하고, 그 밖 상태(020 · 800 · 021 · 네트워크 …)를
    만나면 반영하지 않고 멈춘다(앞서 받은 덩이는 쓴다). net = {"budget": n|None, "used": k} — 부를 때마다 used 를 올리고 바닥나면 멈춘다.
    full 이면(대상 회사를 모두 물음) 끝까지 돌았을 때 full_at 을 단다. 반환 {calls, got, none, status, stop, msg}."""
    now = now or dt.datetime.now()
    f = read(year, reprt, d) or {"v": V, "year": int(year), "reprt": reprt, "firms": {}, "none": {}}
    firms, none = f.setdefault("firms", {}), f.setdefault("none", {})
    stocks = sorted(want)
    res = {"calls": 0, "got": 0, "none": 0, "status": None, "stop": None, "msg": ""}
    wrote = False
    for i in range(0, len(stocks), CHUNK):
        if net is not None and net.get("budget") is not None and net.get("used", 0) >= net["budget"]:
            res["stop"] = "budget"
            break
        part = stocks[i:i + CHUNK]
        st, rows, msg = _call([want[s] for s in part], year, reprt, key)
        res["calls"] += 1
        if net is not None:
            net["used"] = net.get("used", 0) + 1
        res["status"] = st
        if st not in KEEP:
            res["stop"], res["msg"] = st, msg
            break
        got = parse(rows, {want[s]: s for s in part}) if st == "000" else {}
        stamp = _iso(now)
        for s in part:
            if s in got:
                firms[s] = got[s]
                none.pop(s, None)
                res["got"] += 1
            elif s not in firms:
                none[s] = stamp
                res["none"] += 1
        wrote = True
        if i + CHUNK < len(stocks):
            time.sleep(PAUSE)
    if wrote:
        f["at"] = _iso(now)
        if full and res["stop"] is None:
            f["full_at"] = _iso(now)
        if not _write(_path(year, reprt, d), f):
            res["stop"], res["msg"] = "write", "보고서 파일을 쓰지 못함(잠김)"
    return res


def reports_due(now):
    """물을 보고서 — FIRST 부터 기간 끝 + ASK_AFTER 일이 지난 마지막 보고서까지(오래된 순)."""
    out, y = [], FIRST[0]
    while True:
        for rp in REPRTS:
            if (y, REPRTS.index(rp)) < (FIRST[0], REPRTS.index(FIRST[1])):
                continue
            if now <= _end(y, rp) + dt.timedelta(days=ASK_AFTER):
                return out
            out.append((y, rp))
        y += 1


def _stale_none(at, year, reprt, now):
    """'없음'을 다시 물을 때인가 — 기간 끝 + TRUST_AFTER 일 전에 받은 '없음'을, 기간 끝 + ASK_AFTER 일이 지난 뒤 하루에 한 번(재무._stale_013)."""
    t = _parse_iso(at)
    if t is None:
        return True
    end = _end(year, reprt)
    return t < end + dt.timedelta(days=TRUST_AFTER) and now > end + dt.timedelta(days=ASK_AFTER) and now - t > dt.timedelta(days=1)


def due(year, reprt, f, want, now, recent=False):
    """이 보고서에서 물을 회사(정렬) — 파일이 없거나 최근 보고서를 RECENT_EVERY 동안 모두 묻지 않았으면 대상 전부,
    아니면 파일에 없는 회사 · 다시 물을 '없음'(_stale_none)만."""
    if f is None:
        return sorted(want)
    if recent:
        t = _parse_iso(f.get("full_at"))
        if t is None or (now - t).total_seconds() >= RECENT_EVERY:
            return sorted(want)
    firms, none = f.get("firms") or {}, f.get("none") or {}
    return sorted(s for s in want if s not in firms and (s not in none or _stale_none(none[s], year, reprt, now)))


def refresh(want, key, now=None, d=None, budget=BUDGET, recent=RECENT, readonly=False, log=None):
    """밤 받기. want = {종목코드: 고유번호}(가속도 대상 회사). 최근 recent 개 보고서는 하룻밤 한 번 대상 회사를 모두 다시 묻고(늦은 제출 · 정정),
    그 앞 보고서는 파일에 없는 회사 · 다시 물을 '없음'만 budget 번 안에서 — 최근 보고서부터. 020(요청 제한) · 800 · 네트워크 오류면 멈춘다.
    조회 전용(readonly 또는 GIUP_READONLY=1)이거나 키가 없으면 부르지 않는다. 반환 {at, calls, reports, stop, msg, secs}."""
    now = now or dt.datetime.now()
    t0 = time.time()
    out = {"at": _iso(now), "calls": 0, "reports": 0, "stop": None, "msg": ""}
    if readonly or os.environ.get("GIUP_READONLY") == "1":
        out["stop"] = "readonly"
        return out
    if not key:
        out["stop"] = "nokey"
        return out
    reps = reports_due(now)
    rec = reps[-recent:] if recent else []
    old = reps[:len(reps) - len(rec)]
    net_old = {"budget": budget, "used": 0}
    for y, rp in list(reversed(rec)) + list(reversed(old)):
        isrec = (y, rp) in rec
        if not isrec and net_old["used"] >= budget:
            break
        ask = due(y, rp, read(y, rp, d), want, now, isrec)
        if not ask:
            continue
        r = fetch(y, rp, {s: want[s] for s in ask}, key, now, d, None if isrec else net_old, full=isrec and len(ask) == len(want))
        out["calls"] += r["calls"]
        out["reports"] += 1
        if log is not None:
            log("주요계정 %d %s: 물음 %d · 받음 %d · 없음 %d · 호출 %d%s" % (y, rp, len(ask), r["got"], r["none"], r["calls"],
                                                                 (" · 멈춤 " + str(r["stop"])) if r["stop"] else ""))
        if r["stop"] and r["stop"] != "budget":
            out["stop"], out["msg"] = r["stop"], r.get("msg") or ""
            break
    out["secs"] = round(time.time() - t0)
    return out


# ---------------------------------------------------------------- 분기 단독 값
def _sig(d=None):
    """보고서 파일 서명 — (이름, 크기, 시각) 목록. 폴더가 없으면 ()."""
    try:
        with os.scandir(d or DIR) as it:
            return tuple(sorted((e.name, e.stat().st_size, e.stat().st_mtime_ns) for e in it
                                if re.fullmatch(r"\d{4}_\d{5}\.json", e.name)))
    except OSError:
        return ()


def firm_reports(stock, d=None):
    """한 회사의 보고서별 칸 {(연도, 분기): {"rc", "CFS"|"OFS": {...}}} 과 {(연도, 분기): 물었는데 없음} — 파일 서명이 같으면 기억한 것.
    반환 (칸, 없음, 받은 보고서 수, 마지막으로 쓴 때). 파일 44개(8MB)는 스레드 여덟로 나눠 읽는다 — 구글 드라이브에서 한 줄로 읽으면
    0.8초, 나눠 읽으면 0.1초(2026-12-10 잰 값). 풀기(json)는 하나씩 — 이 회사 칸만 남기고 버려 32비트 뷰어 메모리를 늘리지 않는다."""
    sig = _sig(d)
    got = _FIRM.get((d, stock))
    if got is not None and got[0] == sig:
        return got[1]
    reps, none, nfile, last = {}, set(), 0, None
    names = [nm for nm, _, _ in sig if nm[5:10] in Q_OF]
    with ThreadPoolExecutor(max_workers=8) as ex:
        blobs = list(ex.map(lambda nm: _bytes(os.path.join(d or DIR, nm)), names))
    for name, b in zip(names, blobs):
        y, rp = name[:4], name[5:10]
        f = _load(b)
        if f is None:
            continue
        nfile += 1
        if f.get("at") and (last is None or f["at"] > last):
            last = f["at"]
        e = (f.get("firms") or {}).get(stock)
        if e is not None:
            reps[(int(y), Q_OF[rp])] = e
        elif stock in (f.get("none") or {}):
            none.add((int(y), Q_OF[rp]))
    val = (reps, none, nfile, last)
    if len(_FIRM) >= _FIRM_MAX:
        _FIRM.pop(next(iter(_FIRM)))
    _FIRM[(d, stock)] = (sig, val)
    return val


def _pair(e, k):
    """칸 하나의 [3개월(사업보고서는 연간), 누적] — 없으면 [None, None]."""
    v = e.get(k) if isinstance(e, dict) else None
    v = list(v) if isinstance(v, (list, tuple)) else []
    return (v + [None, None])[:2]


def _cum(pv, k, pq):
    """앞 분기(pq) 보고서의 누적 — 누적 칸, 1분기는 누적 칸이 비면 3개월 칸(1분기는 3개월 = 누적)."""
    amt, add = _pair(pv, k)
    if _isnum(add):
        return add
    return amt if pq == 1 and _isnum(amt) else None


def quarters(reps):
    """보고서별 칸 → 분기 단독 {n: {"CFS"|"OFS": {"rev", "op", "ni", "cur", "rc"}}} — 가속도(드러켄밀러.series)와 같은 정의:
    1~3분기 = 3개월 칸. 반기 · 3분기의 3개월 칸에 누적이 적혔으면(3개월 = 누적 — DL 2024) 같은 기준(fs) 앞 분기 누적을 뺀다
    (앞 보고서는 있는데 같은 기준 칸이 없으면 비움 · 앞 보고서가 아예 없거나 앞 분기 누적이 없으면 그대로 — _fix_cum_in_quarter).
    그 판정 줄은 매출, 매출 줄이 없는 금융사는 영업이익이다 — 가속도 원장은 매출로만 판정해서 금융사의 같은 일을 놓친다(흥국화재 2026 반기 ·
    3분기 = 누적, 2026-12-10 이 대조로 찾음). 대조가 원장과 같은 사각지대를 갖지 않게 여기서는 영업이익으로도 본다.
    4분기 = 사업보고서 연간 − 같은 기준 · 같은 통화 3분기 누적(없으면 그 기준은 빼 둔다 — 가짜 분기를 만들지 않는다). 3분기 줄 이름이
    어긋났으면 4분기 그 칸도 가짜다 — acc_check 가 거른다(롯데렌탈 2023 4분기 '영업이익' −1.79조). 연간과 3분기의 줄 구성이 다른 것
    자체는 흔하고(매출 줄이 한쪽에만 — 전 종목 195건) 대개 맞으니 그것만으로 빼지 않는다."""
    out = {}
    for (y, q), e in reps.items():
        n = y * 4 + q - 1
        for fs in ("CFS", "OFS"):
            cur = e.get(fs)
            if not isinstance(cur, dict):
                continue
            if q == 4:
                q3 = (reps.get((y, 3)) or {}).get(fs)
                if not isinstance(q3, dict) or (q3.get("cur") or "KRW") != (cur.get("cur") or "KRW"):
                    continue
                vals = {}
                for k, _ in ITEMS:
                    a, c = _pair(cur, k)[0], _pair(q3, k)[1]
                    vals[k] = a - c if _isnum(a) and _isnum(c) else None
            else:
                vals = {k: _pair(cur, k)[0] for k, _ in ITEMS}
                qk = "rev" if _isnum(_pair(cur, "rev")[0]) else "op"
                rv, rcum = _pair(cur, qk)
                if q in (2, 3) and _isnum(rv) and rv == rcum and (y, q - 1) in reps:
                    pv = reps[(y, q - 1)].get(fs)
                    if not isinstance(pv, dict):
                        vals = {k: None for k, _ in ITEMS}          # 앞 분기가 다른 기준뿐 — 뗄 수 없다(가속도 basis)
                    elif _cum(pv, qk, q - 1) is not None:
                        vals = {}
                        for k, _ in ITEMS:
                            c, p = _pair(cur, k)[1], _cum(pv, k, q - 1)
                            vals[k] = c - p if _isnum(c) and _isnum(p) else None
            vals.update(cur=cur.get("cur") or "KRW", rc=e.get("rc"))
            out.setdefault(n, {})[fs] = vals
    return out


# ---------------------------------------------------------------- 대조
def _off(av, ov, tol=TOL, floor=FLOOR):
    """다름 — tol(2%) 넘게 그리고 floor(1억 원) 넘게."""
    return abs(ov - av) > max(tol * abs(av), floor)


def _misnamed(k, av, a, p, tol=TOL, floor=FLOOR):
    """주요계정 쪽 줄 이름 어긋남 — 주요계정의 k 칸 값이 우리 다른 줄(j) 값과 같고 주요계정에 j 줄이 없다(롯데렌탈 2021 3분기 ~ 2023 3분기:
    '영업이익' 칸에 매출 · 매출 줄 없음). 우리 줄 고르기와 상관없는 DART 쪽 일이라 다름으로 치지 않는다. 거꾸로 우리 k 가 주요계정의
    다른 줄과 같은 경우(우리가 줄을 잘못 고름)는 걸러내지 않는다 — 그건 잡아야 할 다름이다."""
    for j, g in ITEMS:
        oj = p.get(g)
        if j != k and a.get(j) is None and _isnum(oj) and not _off(av, oj, tol, floor):
            return True
    return False


def acc_check(pts, accq, tol=TOL, floor=FLOOR):
    """가속도 점 vs 주요계정 분기 단독. 점마다 그 점의 기준(fs — CFS/OFS)과 같은 기준의 주요계정 값을 찾아 매출 · 영업이익 · 순이익을 맞댄다.
    우리 쪽은 그 분기 보고서 값(매출액 · 영업이익 · 당기순이익 — '_전' 재작성은 쓰지 않는다. 두 쪽 모두 같은 보고서라 재작성 문제가 없다).
    다름 = tol(2%) 넘게 그리고 floor(1억 원) 넘게. 맞대지 않는 분기: 원장 값을 고친 점(SKIP_TAGS) · 주요계정이 원화가 아님 · 같은 기준 줄 없음.
    주요계정 쪽 줄 이름이 어긋난 칸(_misnamed)은 견주지 않고 그 분기를 label 로 센다(다른 칸은 그대로 견준다). 3분기 칸이 어긋났으면
    같은 기준 · 같은 칸의 4분기(연간 − 3분기 누적)도 견주지 않는다.
    반환 {chk: {n(str): {rev|op|ni: {acc, ours, pct}}}, ncmp(견준 칸), nq(견준 분기), qs(견준 분기 n 목록), from, to(견준 첫 · 끝 분기 n),
          skip: {tag, cur, fs, none, label}(맞대지 않은 점 수 — 까닭별, label 은 칸을 뺀 분기 수)}. pct = (우리 − 주요계정) ÷ |주요계정| × 100."""
    chk, ncmp, ns, mis = {}, 0, [], set()
    skip = {"tag": 0, "cur": 0, "fs": 0, "none": 0, "label": 0}
    for p in sorted(pts or [], key=lambda x: x.get("n") if isinstance(x.get("n"), int) else -1):
        n, fs = p.get("n"), p.get("fs")
        if not isinstance(n, int) or fs not in ("CFS", "OFS"):
            continue
        if any(t in (p.get("품질") or []) for t in SKIP_TAGS):
            skip["tag"] += 1
            continue
        by = accq.get(n)
        if not by:
            skip["none"] += 1
            continue
        a = by.get(fs)
        if not a:
            skip["fs"] += 1
            continue
        if (a.get("cur") or "KRW") != "KRW":
            skip["cur"] += 1
            continue
        row, cmp_, lab = {}, False, False
        for k, f in ITEMS:
            av, ov = a.get(k), p.get(f)
            if not _isnum(av) or not _isnum(ov):
                continue
            off = _off(av, ov, tol, floor)
            if off and (_misnamed(k, av, a, p, tol, floor) or (n % 4 == 3 and (n - 1, fs, k) in mis)):
                mis.add((n, fs, k))
                lab = True
                continue
            cmp_ = True
            ncmp += 1
            if off:
                row[k] = {"acc": av, "ours": ov, "pct": round((ov - av) / abs(av) * 100, 1) if av else None}
        if lab:
            skip["label"] += 1
        if cmp_:
            ns.append(n)
        if row:
            chk[str(n)] = row
    return {"chk": chk, "ncmp": ncmp, "nq": len(ns), "qs": sorted(ns), "from": min(ns) if ns else None, "to": max(ns) if ns else None,
            "skip": skip}


def view(stock, pts, d=None):
    """/api/druck/aux 의 acc — acc_check 결과에 받은 때 · 맞대지 못한 까닭(why)을 더한다. 파일만 읽는다(DART 를 부르지 않는다).
    nall = 가속도 자료 분기 수(기준 fs 가 있는 점)."""
    reps, none, nfile, last = firm_reports(stock, d)
    nall = sum(1 for p in pts or [] if p.get("fs") in ("CFS", "OFS"))
    if not nfile:
        return {"chk": {}, "ncmp": 0, "nq": 0, "qs": [], "nall": nall, "at": None,
                "why": "DART 주요계정을 아직 받지 않음 — 밤 가속도 미리 계산(02:00) 끝에 받는다"}
    res = acc_check(pts, quarters(reps))
    res.update(nall=nall, at=last, why="")
    if not res["nq"]:
        if not reps and not none:
            res["why"] = "이 회사는 DART 주요계정을 아직 묻지 않음 — 다음 밤에 받는다"
        elif not reps:
            res["why"] = "DART 주요계정에 이 회사 자료가 없음"
        elif res["skip"]["cur"]:
            res["why"] = "DART 주요계정 통화가 원화가 아님 — 맞대지 않음"
        else:
            res["why"] = "맞댈 분기가 없음 — 주요계정은 2015 사업보고서부터, 금융사는 2023 3분기부터"
    return res
