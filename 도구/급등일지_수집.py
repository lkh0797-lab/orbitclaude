"""급등 일지 수집 — 키움 REST(통합 시세) · DART 공시 · 한투 뉴스 제목 → 개인/급등일지/YYYY/YYYYMMDD.json (조회 전용, EXHIBIT 12).

    <kwcli 파이썬> 도구/급등일지_수집.py [--date YYYYMMDD] [--stage all|raw|build|after|index|restore] [--tech-py PATH] [--no-news] [--no-dart]

- raw   : 키움 종목 목록(상태) · 거래대금 순위(300억 원까지) · 그 종목들의 일별주가(고가 · 수급) · 선정 종목의 테마 · 기본정보 · 지수
          → raw/YYYYMMDD.json. 순위 API 는 '오늘' 단면만 준다 — 오늘(KST) 날짜만 된다. NXT 애프터마켓(20:00)이 끝나야 통합 고가 ·
          거래대금이 정해져 서버는 20:20 에 부른다.
- build : raw + DART 공시(전날 · 그날) + 한투 뉴스 제목(Tech news, 전날 15:30 ~ 그날 · 그 사이 주말) → YYYY/YYYYMMDD.json (근거 · 주된 근거).
          이미 있는 기록의 '그 뒤'는 지킨다.
- after : 최근 기록(45일)의 그 뒤 1 · 5 · 20 거래일 수익률(키움 일봉 수정주가)과 시장 대비(업종 일봉 001 · 101 — 15:45 전엔 오늘 봉 뺌),
          그 뒤 닷새 공시(닷새가 다 지난 뒤 한 번).
- index : 모든 날 요약 + 쌓인 통계 → index.json.
- restore : 놓친 날(확정 기록 없는 거래일)을 키움 일별주가 전 종목 훑기로 다시 만들고 뉴스 못 받은 날은 뉴스만 다시 → after → index.
한 PC 에서 같은 일지 폴더에 쓰는 수집기는 한 번에 하나(RunLock — 쥐었으면 코드 LOCKED 로 곧 끝난다).
규칙 · 문턱 · 분류는 급등일지.py(순수). 실행 파이썬은 kwcli 도구 venv(키움 라이브러리 kiwoom — 서버가 고른다).
키움 키 · 토큰은 kiwoom 라이브러리(kiwoomcli setup 계좌), DART 키는 설정.py(.env) — 출력 · 로그 · 파일에 남기지 않는다.
뉴스 제목은 언론사 저작물이라 개인/ 아래(깃 제외)에만 둔다.
"""
from __future__ import annotations

import argparse
import datetime as dt
import glob
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import time

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)

_u, _dom = os.environ.get("USERNAME", ""), os.environ.get("USERDOMAIN") or os.environ.get("COMPUTERNAME") or ""
if _u and _dom and "\\" not in _u:
    # kwcli 는 설정 폴더를 icacls /grant:r %USERNAME%:F 로 잠근다 — 사용자 이름 = 컴퓨터 이름인 PC 에서는 컴퓨터 계정으로 풀려
    # 사용자가 잠긴다(2026-11-03 실측). 키움 라이브러리를 부르기 전에 '도메인\사용자'로
    os.environ["USERNAME"] = "%s\\%s" % (_dom, _u)


def _load(name):
    sp = importlib.util.spec_from_file_location(name, os.path.join(BASE, name + ".py"))
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


G = _load("급등일지")
OUT = os.path.join(BASE, "개인", "급등일지")
TECH_DIR = os.environ.get("CHART_SCREENER_DIR") or os.path.normpath(os.path.join(BASE, "..", "..", "Tech"))
DART = "https://opendart.fss.or.kr/api/list.json"
KST = dt.timezone(dt.timedelta(hours=9))
AFTER_DAYS = 45


def now():
    return dt.datetime.now(KST)


def log(*a):
    print(" ".join(str(x) for x in a), flush=True)


def write_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def read_json(path):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def rec_path(date, out=OUT):
    return os.path.join(out, date[:4], date + ".json")


def raw_path(date, out=OUT):
    return os.path.join(out, "raw", date + ".json")


def closed_path(date, out=OUT):
    """거래일이 아닌 평일(휴장) 표시 — 서버가 그날 저녁 다시 띄우지 않게."""
    return os.path.join(out, "closed", date + ".json")


LOCK_DIR = os.path.join(os.environ.get("LOCALAPPDATA") or tempfile.gettempdir(), "기업추적")


def lock_paths(out=OUT):
    """이 PC 의 수집기 잠금(일지 폴더마다 하나) — (잠금 파일, 누가 쥐었나 JSON). 서버 _surge_busy 가 같은 길을 본다."""
    key = hashlib.sha1(os.path.normcase(os.path.abspath(out)).encode("utf-8")).hexdigest()[:12]
    p = os.path.join(LOCK_DIR, "surge_" + key)
    return p + ".lock", p + ".json"


class RunLock:
    """같은 일지 폴더에 쓰는 수집기는 이 PC 에서 한 번에 하나 — 서버(뷰어가 여럿이어도) · 손으로 띄운 수집기가 겹쳐 같은 raw · 기록 ·
    index 를 덮고 키움 호출을 두 배로 쓰지 않게(검토 2026-12-10: 07:16 손 복원이 도는 중에 뷰어를 다시 켜면 5분 뒤 두 번째 복원이
    떴다). OS 파일 잠금이라 프로세스가 죽으면 저절로 풀린다(남은 잠금 파일은 해가 없다)."""

    def __init__(self, out=OUT):
        self.path, self.info = lock_paths(out)
        self.fh = None

    def _try(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        fh = open(self.path, "a+b")
        try:
            if os.name == "nt":
                import msvcrt
                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            fh.close()
            return False
        self.fh = fh
        return True

    def acquire(self, wait=10.0, **info):
        """쥐면 True(누가 · 언제를 JSON 에) — 남이 쥐었으면 wait 초까지 다시 보고 False(서버가 잠깐 들여다보는 동안이면 곧 풀린다)."""
        end = time.monotonic() + wait
        while not self._try():
            if time.monotonic() >= end:
                return False
            time.sleep(0.5)
        try:
            with open(self.info, "w", encoding="utf-8") as fh:
                json.dump(dict(info, pid=os.getpid(), at=now().isoformat(timespec="seconds")), fh, ensure_ascii=False)
        except OSError:
            pass
        return True

    def holder(self):
        return read_json(self.info) or {}

    def release(self):
        if self.fh is None:
            return
        try:
            if os.name == "nt":
                import msvcrt
                self.fh.seek(0)
                msvcrt.locking(self.fh.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.fh.fileno(), fcntl.LOCK_UN)
        except OSError:
            pass
        self.fh.close()
        self.fh = None


def rec_files(out=OUT):
    """기록 파일(YYYY/YYYYMMDD.json)만, 날짜 순 — 드라이브 충돌 사본('20261208 (1).json') 같은 것은 뺀다(같은 날이 두 번 세지 않게)."""
    return sorted(f for f in glob.glob(os.path.join(out, "2*", "*.json")) if re.fullmatch(r"\d{8}\.json", os.path.basename(f)))


class KW:
    """키움 REST — 공식 예제와 같은 get_client().fetch_page(api_id, path, body, cont_yn, next_key). 호출 사이 delay 초,
    호출 한도(1700 · 1701 · 1702)면 쉬었다가 세 번까지 다시."""

    def __init__(self, delay=0.25, client=None):
        import requests
        from kiwoom import KiwoomError, get_client
        self.c = client or get_client()
        self.err, self.net, self.delay, self.last, self.calls = KiwoomError, requests.RequestException, delay, 0.0, 0

    def page(self, api_id, path, body, ck=None, nk=None):
        """한 쪽. 호출 한도(1700 · 1701 · 1702)와 연결 · 시간 초과(키움 라이브러리가 감싸지 않는 requests 예외)는 세 번까지 다시."""
        for attempt in range(4):
            w = self.delay - (time.monotonic() - self.last)
            if w > 0:
                time.sleep(w)
            try:
                r = self.c.fetch_page(api_id=api_id, path=path, body=body, cont_yn=ck, next_key=nk)
                self.last, self.calls = time.monotonic(), self.calls + 1
                return r
            except self.err as e:
                self.last = time.monotonic()
                if re.search(r"170[012]", str(e)) and attempt < 3:
                    time.sleep(1.5 * (attempt + 1))
                    continue
                raise
            except self.net:
                self.last = time.monotonic()
                if attempt < 3:
                    time.sleep(2.0 * (attempt + 1))
                    continue
                raise

    def pages(self, api_id, path, body, key, max_pages=10, stop=None):
        out, ck, nk = [], None, None
        for _ in range(max_pages):
            r = self.page(api_id, path, body, ck, nk)
            rows = r.body.get(key) or []
            out += [x for x in rows if isinstance(x, dict)]
            if stop and stop(rows):
                break
            ck, nk = r.continuation.cont_yn, r.continuation.next_key
            if ck != "Y":
                break
        return out


def top_themes(th, k=3):
    """그날 많이 오른 테마 k 개(구성 종목을 받을 것) — 등락률 0.00 은 0 이다(없는 값만 맨 뒤)."""
    fr = lambda t: G.num(t.get("flu_rt"))                                             # noqa: E731
    return sorted(th or [], key=lambda t: -(fr(t) if fr(t) is not None else -999))[:k]


INFO_KEYS = ("code", "name", "state", "auditInfo", "orderWarning", "marketName", "upName", "upSizeName", "companyClassName", "listCount", "regDay")
BASIC_KEYS = ("mac", "per", "pbr", "roe", "eps", "bps", "sale_amt", "bus_pro", "cup_nga", "setl_mm", "250hgst", "250lwst", "dstr_rt", "flo_stk")


def stage_raw(kw, date, out=OUT):
    if date != now().strftime("%Y%m%d"):
        raise SystemExit("순위 API 는 오늘 단면만 준다 — %s 는 만들 수 없다(오늘 %s)" % (date, now().strftime("%Y%m%d")))
    r = kw.page("ka10086", "/api/dostk/mrkcond", {"stk_cd": "005930_AL", "qry_dt": date, "indc_tp": "1"})
    probe = r.body.get("daly_stkpc") or []
    if not probe or str(probe[0].get("date")) != date:
        last = probe[0].get("date") if probe else None
        log("거래일 아님 — %s (삼성전자 마지막 일별 %s)" % (date, last))
        if (probe and (now().hour, now().minute) >= (16, 0)  # 장이 끝난 뒤 응답은 왔는데 그날 행이 없다 = 휴장(응답이 비거나 이른 시각이면 다음에 다시)
                and re.fullmatch(r"\d{8}", str(last or "")) and str(last) < date):
            write_json(closed_path(date, out), {"date": date, "at": now().isoformat(timespec="seconds"), "last": last})
        return None
    prev_date = next((str(x.get("date")) for x in probe if str(x.get("date")) < date), None)
    master = {}
    for mk in ("0", "10"):                                   # 코스피 · 코스닥 목록(ETF · ETN 이 섞여 와서 is_company 로 거른다)
        for x in kw.pages("ka10099", "/api/dostk/stkinfo", {"mrkt_tp": mk}, "list", max_pages=20):
            if x.get("code"):
                master[str(x["code"])] = {k: x.get(k) for k in INFO_KEYS}
    if not master:
        raise SystemExit("키움 종목 목록(ka10099)이 비었다 — 오늘 단면을 다시 받아야 한다")
    tv_of = lambda x: (G.num(x.get("trde_prica")) or 0) * 1e6
    ranks = kw.pages("ka10032", "/api/dostk/rkinfo", {"mrkt_tp": "000", "mang_stk_incls": "1", "stex_tp": "3"}, "trde_prica_upper",
                     max_pages=30, stop=lambda rows: bool(rows) and tv_of(rows[-1]) < G.TV_MIN)
    cands, seen = [], set()
    for x in ranks:
        code = str(x.get("stk_cd") or "").split("_")[0]
        if code in seen or tv_of(x) < G.TV_MIN:
            continue
        seen.add(code)
        cands.append({"code": code, "name": x.get("stk_nm"), "tv": tv_of(x), "flu_rt": G.num(x.get("flu_rt")),
                      "stock": G.is_company(master.get(code))})           # ETF · ETN 은 키움 코스피 목록에도 섞여 와서 시장 이름으로 거른다
    if not cands or not any(c["stock"] for c in cands):      # 거래일이면 큰 회사는 늘 300억을 넘는다 — 비면 응답이 잘못된 것
        raise SystemExit("거래대금 순위(ka10032)가 비었거나 회사 주식이 없다(%d곳) — 오늘 단면을 다시 받아야 한다" % len(cands))
    daily, hits, excluded, errs, run = {}, [], [], [], [0]

    def safe(what, fn):
        """한 종목 조회가 실패해도 그날을 멈추지 않는다 — 사유를 모으고, 연달아 5번이면(인증 · 점검) 멈춘다."""
        try:
            v = fn()
            run[0] = 0
            return v
        except Exception as e:
            errs.append("%s: %s" % (what, str(e)[:120]))
            run[0] += 1
            if run[0] >= 5:
                raise SystemExit("키움 조회가 연달아 실패 — " + errs[-1])
            return None

    for c in cands:
        if not c["stock"]:
            continue
        rr = safe("일별주가 " + c["code"], lambda: kw.page("ka10086", "/api/dostk/mrkcond",
                                                         {"stk_cd": c["code"] + "_AL", "qry_dt": date, "indc_tp": "1"}))
        if rr is None:
            continue
        daily[c["code"]] = (rr.body.get("daly_stkpc") or [])[:3]
        d = G.day_row(daily[c["code"]], date)
        ok, bad = G.picked(d, master.get(c["code"]))
        if ok:
            hits.append(c["code"])
        elif bad:
            excluded.append({"code": c["code"], "name": c["name"], "why": bad, "hi_chg": d["hi_chg"], "chg": d["chg"], "tv": d["tv"]})
    themes, members, basic = {}, {}, {}
    for code in hits:
        th = safe("테마 " + code, lambda: kw.pages("ka90001", "/api/dostk/thme", {"qry_tp": "2", "stk_cd": code, "date_tp": "1",
                                                                              "flu_pl_amt_tp": "3", "stex_tp": "3"}, "thema_grp", max_pages=2)) or []
        themes[code] = th
        for t in top_themes(th):
            cd = t.get("thema_grp_cd")
            if cd and cd not in members:
                members[cd] = safe("테마 종목 " + cd, lambda: kw.pages("ka90002", "/api/dostk/thme", {"date_tp": "1", "thema_grp_cd": cd,
                                                                                                 "stex_tp": "3"}, "thema_comp_stk", max_pages=3)) or []
        b = safe("기본정보 " + code, lambda: kw.page("ka10001", "/api/dostk/stkinfo", {"stk_cd": code}).body) or {}
        basic[code] = {k: b.get(k) for k in BASIC_KEYS}
    market = {}
    for nm, mk, cd in (("코스피", "0", "001"), ("코스닥", "1", "101")):
        b = safe("업종 " + cd, lambda: kw.page("ka20001", "/api/dostk/sect", {"mrkt_tp": mk, "inds_cd": cd}).body)
        if b:
            market[nm] = {k: b.get(k) for k in ("cur_prc", "flu_rt", "rising", "fall", "upl", "lst", "stdns", "trde_prica")}
    raw = {"v": G.VERSION, "date": date, "prev_date": prev_date, "at": now().isoformat(timespec="seconds"), "calls": kw.calls,
           "n_master": len(master), "cands": cands, "daily": daily, "hits": hits, "excluded": excluded,
           "info": {c: master[c] for c in list(daily)}, "names": sorted({str(v.get("name") or "") for v in master.values() if v.get("name")}),
           "themes": themes, "members": members, "basic": basic, "market": market,
           "errors": errs}
    write_json(raw_path(date, out), raw)
    log("raw %s — 거래대금 300억↑ %d곳(주식 %d) · 선정 %d · 부실 제외 %d · 키움 %d번" %
        (date, len(cands), len(daily), len(hits), len(excluded), kw.calls))
    return raw


# ---------------------------------------------------------------- 네이버 길 — 키움 없이 같은 날 단면(2026-11-04 사용자: "키움꺼에 의존하지 않고 만들 수도 있나")
# 네이버 모바일 증권도 통합(KRX+NXT) 시세다(같은 날 한화솔루션 고가 29,100 · 한진칼우 +30% · 이에스티 고가 20,700 이 키움과 같았다).
# 전 종목 목록(marketValue: 거래대금 · 종류 · 거래정지) → 300억↑ 주식만 실시간 조회(polling: 고가 · 저가 · 시가 · 종가 · 전일비) →
# 키움 일별 행 꼴로 바꿔 day_row · picked · build 를 그대로 쓴다. 네이버에 없는 것: 관리종목 · 투자주의환기 표시 · 투자자 수급 금액 ·
# 키움 테마 — 부실 상태는 가장 최근 키움 단면(raw)의 상태 칸을 빌리고, 없으면 '부실 확인 못 함'을 오류 칸에 남긴다.
NV_LIST = "https://m.stock.naver.com/api/stocks/marketValue/%s?page=%d&pageSize=100"
NV_POLL = "https://polling.finance.naver.com/api/realtime/domestic/stock/%s"
NV_BASIC = "https://m.stock.naver.com/api/stock/%s/basic"
NV_INDEX = "https://m.stock.naver.com/api/index/%s/basic"
NV_DAY = "https://fchart.stock.naver.com/sise.nhn?symbol=%s&timeframe=day&count=%d&requestType=0"
NV_MARKET = {"KOSPI": "거래소", "KOSDAQ": "코스닥"}          # 키움 marketName 꼴로(G.market_of 가 그대로 읽게)


class NV:
    """네이버 — 요청 사이 delay 초, 실패하면 두 번까지 다시. 키나 계정이 필요 없다."""

    def __init__(self, delay=0.15, opener=None):
        import urllib.request
        self.req, self.delay, self.last, self.calls = urllib.request, delay, 0.0, 0
        self.open = opener or (lambda url: self.req.urlopen(self.req.Request(url, headers={"User-Agent": "Mozilla/5.0",
                                                                                         "Referer": "https://m.stock.naver.com/"}), timeout=15).read())

    def raw(self, url):
        for attempt in range(3):
            w = self.delay - (time.monotonic() - self.last)
            if w > 0:
                time.sleep(w)
            try:
                b = self.open(url)
                self.last, self.calls = time.monotonic(), self.calls + 1
                return b
            except Exception:
                self.last = time.monotonic()
                if attempt == 2:
                    raise
                time.sleep(1.0 * (attempt + 1))

    def json(self, url):
        return json.loads(self.raw(url).decode("utf-8"))


def _nv_num(x):
    try:
        return float(str(x).replace(",", ""))
    except (TypeError, ValueError):
        return None


def last_kiwoom_info(out=OUT, upto=None):
    """가장 최근 키움 단면(raw, source 가 naver 가 아닌 것)의 종목 상태 — 네이버에 없는 관리 · 환기 · 경고 칸을 빌린다. (날짜, {code: info}).
    복원 raw(restored)는 건너뛴다 — 상태를 G.restore_info 로 줄여(시장경보 지움) 그날 밤 키움 단면이 아니다."""
    for f in sorted(glob.glob(os.path.join(out, "raw", "2*.json")), reverse=True):
        d = os.path.basename(f)[:8]
        if not re.fullmatch(r"\d{8}\.json", os.path.basename(f)) or (upto and d > upto):
            continue
        r = read_json(f) or {}
        if r.get("source", "kiwoom") != "naver" and not r.get("restored") and r.get("info"):
            return d, r["info"]
    return None, {}


def nv_day_rows(nv, code, date, n=3):
    """네이버 일봉(fchart) — [(YYYYMMDD, 시, 고, 저, 종, 거래량)] 오래된 것 먼저."""
    txt = nv.raw(NV_DAY % (code, n)).decode("euc-kr", "replace")
    out = []
    for m in re.finditer(r'<item data="([^"]+)"', txt):
        p = m.group(1).split("|")
        if len(p) >= 6 and re.fullmatch(r"\d{8}", p[0]):
            out.append((p[0],) + tuple(_nv_num(x) for x in p[1:6]))
    return out


def stage_raw_naver(nv, date, out=OUT, status_from=None):
    """네이버로 그날 단면 → raw/YYYYMMDD.json(source 'naver'). 키움 raw 와 같은 꼴이라 build 를 그대로 쓴다."""
    if date != now().strftime("%Y%m%d"):
        raise SystemExit("네이버 목록도 오늘 단면만 준다 — %s 는 만들 수 없다(오늘 %s)" % (date, now().strftime("%Y%m%d")))
    errs = []
    old = read_json(raw_path(date, out)) or {}
    if old.get("source", "kiwoom") != "naver" and str(old.get("at") or "")[11:16] >= "20:10":
        raise SystemExit("키움 확정 단면이 이미 있다(%s) — 네이버로 덮지 않는다" % old.get("at"))
    idx = {nm: nv.json(NV_INDEX % nm) for nm in ("KOSPI", "KOSDAQ")}
    if str((idx["KOSPI"] or {}).get("localTradedAt") or "")[:10].replace("-", "") != date:
        log("거래일 아님(네이버 KOSPI 마지막 %s)" % (idx["KOSPI"] or {}).get("localTradedAt"))
        return None
    bars = nv_day_rows(nv, "005930", date, 5)
    prev_date = next((b[0] for b in reversed(bars) if b[0] < date), None)
    rows = []
    for mk in ("KOSPI", "KOSDAQ"):
        page = 1
        while page <= 40:
            js = nv.json(NV_LIST % (mk, page))
            st = js.get("stocks") or []
            for s in st:
                rows.append((mk, s))
            if not st or page * 100 >= int(js.get("totalCount") or 0):
                break
            page += 1
    if not rows:
        raise SystemExit("네이버 종목 목록이 비었다 — 다시 받아야 한다")
    if status_from:
        sdate, kinfo = os.path.basename(status_from)[:8], (read_json(status_from) or {}).get("info") or {}
    else:
        sdate, kinfo = last_kiwoom_info(out, date)
    if kinfo:
        errs.append("부실 상태(관리 · 환기 · 경고)는 키움 %s 단면 것 — 네이버엔 그 표시가 없다" % sdate)
    else:
        errs.append("부실 상태 확인 못 함 — 네이버엔 관리 · 환기 표시가 없고 빌릴 키움 단면도 없다(키움 기록 때 다시 거른다)")
    master, cands, names = {}, [], set()
    stocks = [(mk, s) for mk, s in rows if s.get("stockEndType") == "stock"]
    for mk, s in rows:
        code, nm = str(s.get("itemCode") or ""), str(s.get("stockName") or "")
        if not code:
            continue
        names.add(nm)
        k = kinfo.get(code) or {}
        stop = ((s.get("tradeStopType") or {}).get("name") or "TRADING") != "TRADING"
        master[code] = {"code": code, "name": nm, "marketName": NV_MARKET[mk] if s.get("stockEndType") == "stock" else "ETF",
                        "state": "거래정지" if stop else str(k.get("state") or ""), "auditInfo": k.get("auditInfo"), "orderWarning": k.get("orderWarning"),
                        "upName": k.get("upName"), "upSizeName": k.get("upSizeName"), "companyClassName": k.get("companyClassName"),
                        "regDay": k.get("regDay"), "status_from": sdate if k else None}
        tv = _nv_num(s.get("accumulatedTradingValueRaw")) or 0
        if tv >= G.TV_MIN:
            cands.append({"code": code, "name": nm, "tv": tv, "flu_rt": _nv_num(s.get("fluctuationsRatio")), "stock": s.get("stockEndType") == "stock",
                          "mcap": _nv_num(s.get("marketValueRaw"))})
    cands.sort(key=lambda c: -c["tv"])
    if not any(c["stock"] for c in cands):
        raise SystemExit("네이버 목록에 거래대금 300억↑ 주식이 없다(%d곳) — 응답이 잘못된 것" % len(cands))
    daily, hits, excluded = {}, [], []
    codes = [c["code"] for c in cands if c["stock"]]
    for i in range(0, len(codes), 20):
        try:
            js = nv.json(NV_POLL % ",".join(codes[i:i + 20]))
        except Exception as e:
            errs.append("네이버 실시간 %d~: %s" % (i, type(e).__name__))
            continue
        for d in js.get("datas") or []:
            code = str(d.get("itemCode") or "")
            c, h, lo, o = (_nv_num(d.get(k)) for k in ("closePriceRaw", "highPriceRaw", "lowPriceRaw", "openPriceRaw"))
            ch, fr, tv = _nv_num(d.get("compareToPreviousClosePriceRaw")), _nv_num(d.get("fluctuationsRatioRaw")), _nv_num(d.get("accumulatedTradingValueRaw"))
            if not code or not c or fr is None or ch is None:
                continue
            daily[code] = [{"date": date, "open_pric": "%d" % (o or 0), "high_pric": "%d" % (h or 0), "low_pric": "%d" % (lo or 0), "close_pric": "%d" % c,
                            "flu_rt": "%+.2f" % fr, "pred_rt": "%+d" % ch, "amt_mn": "%.0f" % ((tv or 0) / 1e6)}]
    basic = {}
    for code in codes:
        dd = G.day_row(daily.get(code), date)
        ok, bad = G.picked(dd, master.get(code))
        if ok:
            hits.append(code)
        elif bad:
            excluded.append({"code": code, "name": master[code]["name"], "why": bad, "hi_chg": dd["hi_chg"], "chg": dd["chg"], "tv": dd["tv"]})
    for code in hits:
        try:
            b = nv.json(NV_BASIC % code)
            if b.get("newlyListed") is True or (b.get("newlyListed") not in (False, None) and str(b.get("newlyListed")).lower() == "true"):
                master[code]["regDay"] = date
            elif not master[code].get("regDay"):
                hist = nv_day_rows(nv, code, date, 3)               # 일봉이 그날 하나뿐이면 새내기
                if hist and hist[0][0] == date:
                    master[code]["regDay"] = date
        except Exception as e:
            errs.append("네이버 기본 %s: %s" % (code, type(e).__name__))
        mc = next((c.get("mcap") for c in cands if c["code"] == code), None)
        basic[code] = {"mac": "%.0f" % (mc / 1e8) if mc else None}
    up = sum(1 for _, s in stocks if (_nv_num(s.get("fluctuationsRatio")) or 0) > 0)
    dn = sum(1 for _, s in stocks if (_nv_num(s.get("fluctuationsRatio")) or 0) < 0)
    market = {}
    for nm, mk in (("코스피", "KOSPI"), ("코스닥", "KOSDAQ")):
        sub = [s for m2, s in stocks if m2 == mk]
        market[nm] = {"flu_rt": (idx[mk] or {}).get("fluctuationsRatio"), "rising": str(sum(1 for s in sub if (_nv_num(s.get("fluctuationsRatio")) or 0) > 0)),
                      "fall": str(sum(1 for s in sub if (_nv_num(s.get("fluctuationsRatio")) or 0) < 0))}
    raw = {"v": G.VERSION, "source": "naver", "date": date, "prev_date": prev_date, "at": now().isoformat(timespec="seconds"), "calls": nv.calls,
           "n_master": len(master), "cands": [{k: c[k] for k in ("code", "name", "tv", "flu_rt", "stock")} for c in cands], "daily": daily, "hits": hits,
           "excluded": excluded, "info": {c: master[c] for c in daily}, "names": sorted(n for n in names if n), "themes": {}, "members": {},
           "basic": basic, "market": market, "errors": errs}
    write_json(raw_path(date, out), raw)
    log("raw(네이버) %s — 거래대금 300억↑ %d곳(주식 %d) · 선정 %d · 부실 제외 %d · 네이버 %d번 · 오름 %d 내림 %d" %
        (date, len(cands), len(daily), len(hits), len(excluded), nv.calls, up, dn))
    return raw


NV_NEWS = "https://m.stock.naver.com/api/news/stock/%s?pageSize=20&page=%d"


def _norm_title(t):
    """제목 맞추기용 — HTML 표시 · 말줄임 · 기호 · 띄어쓰기를 지운다(네이버는 긴 제목을 '...' 로 자른다)."""
    import html
    t = html.unescape(str(t or "")).strip()
    t = re.sub(r"(\.\.\.|…)\s*$", "", t)
    return re.sub(r"[\W_]+", "", t)


NV_NEWS_PAGE = 20             # 네이버 뉴스 한 쪽 기사 수(pageSize) — 이보다 적게 오면 목록 끝
NV_BACK_PAGES = 20            # 지난날 기록(복원 · 다시 받기)은 그날 앞까지 닿게 더 깊이(오래된 기사가 나오면 곧 멈춘다)


def naver_news(codes, prev, errs, nv=None, pages=3):
    """네이버 종목 뉴스(m.stock.naver.com/api/news/stock) — ({code: [{d, t, src, title, url, pc:'NV'}]}, {code: 그 시간을 다 덮었나}).
    전날(직전 거래일)보다 오래된 기사가 나오면 그만 받는다. 원문 주소(mobileNewsUrl)를 준다 — 화면의 기사 링크.
    '덮었나'는 전날보다 오래된 기사까지 닿았거나 목록이 끝났을 때만 참 — 쪽 한도에 걸려 그 앞을 못 봤으면 거짓(받기는 됐어도
    그 시간 기사가 없었다고 말할 수 없다. 검토 2026-12-10: 몇 주 전 날을 복원하면 최근 3쪽이 그날에 닿지 않는다)."""
    import html
    nv = nv or NV()
    out, got = {}, {}
    for c in codes:
        rows, ok, reach = [], True, False
        for pg in range(1, pages + 1):
            try:
                js = nv.json(NV_NEWS % (c, pg))
            except Exception as e:
                errs.append("네이버 뉴스 %s: %s" % (c, type(e).__name__))
                ok = False
                break
            if not isinstance(js, list):                     # 목록이 아닌 응답(오류 꼴) — 받지 못한 것으로
                errs.append("네이버 뉴스 %s: 응답 꼴 %s" % (c, type(js).__name__))
                ok = False
                break
            old, n_it = False, 0
            for grp in js:
                for it in (grp or {}).get("items") or []:
                    n_it += 1
                    dtm = str(it.get("datetime") or "")
                    if len(dtm) < 12:
                        continue
                    if dtm[:8] < prev:
                        old = True
                        continue
                    url = str(it.get("mobileNewsUrl") or "")
                    rows.append({"d": dtm[:8], "t": dtm[8:12] + "00", "src": it.get("officeName"), "pc": "NV",
                                 "title": html.unescape(str(it.get("title") or "")).strip(),
                                 "url": url if url.startswith("https://n.news.naver.com/") else None})
            if old or n_it < NV_NEWS_PAGE:                   # 전날 앞까지 닿았거나 목록 끝
                reach = True
                break
        out[c], got[c] = rows, ok and reach
    return out, got


def merge_news(kis, nvr):
    """한투 제목에 네이버 원문 주소를 붙이고(같은 기사 — 앞부분이 같으면), 한투에 없는 네이버 기사는 더한다."""
    kis, nvr = list(kis or []), list(nvr or [])
    used = set()
    out = []
    for k in kis:
        nk = _norm_title(k.get("title"))
        hit = None
        for i, n in enumerate(nvr):
            if i in used or not n.get("url"):
                continue
            nn = _norm_title(n.get("title"))
            if len(nn) >= 10 and len(nk) >= 10 and (nk.startswith(nn) or nn.startswith(nk)):
                hit = i
                break
        row = dict(k)
        if hit is not None:
            used.add(hit)
            row["url"] = nvr[hit]["url"]
        out.append(row)
    seen = {_norm_title(r.get("title")) for r in out}
    for i, n in enumerate(nvr):
        nn = _norm_title(n.get("title"))
        if i in used or not nn or any(s2.startswith(nn) or nn.startswith(s2) for s2 in seen if len(s2) >= 10 and len(nn) >= 10):
            continue
        seen.add(nn)
        out.append(dict(n))
    return out


def corp_map():
    """종목코드 → DART 고유번호(.cache/CORPCODE.xml — 수집기가 받아 둔 것)."""
    p = os.path.join(BASE, ".cache", "CORPCODE.xml")
    try:
        text = open(p, "rb").read().decode("utf-8", "replace")
    except OSError:
        return {}
    out = {}
    for m in re.finditer(r"<list>(.*?)</list>", text, re.S):
        s = re.search(r"<stock_code>(.*?)</stock_code>", m.group(1), re.S)
        c = re.search(r"<corp_code>(.*?)</corp_code>", m.group(1), re.S)
        if s and c and s.group(1).strip():
            out[s.group(1).strip()] = c.group(1).strip()
    return out


def corp_of(cm, code):
    """종목코드 → DART 고유번호. CORPCODE.xml 에는 보통주 코드만 있다 — 우선주(끝자리 ≠ 0)는 보통주(끝자리 0)로 찾는다."""
    code = str(code or "")
    return cm.get(code) or (cm.get(code[:-1] + "0") if code and code[-1] != "0" else None)


def dart_list(corp, bgn, end, key, errs):
    """그 기간 공시 목록 — 없으면 [](013), 받지 못하면 None(사유는 errs 에, 키가 든 주소는 남기지 않는다)."""
    import requests
    try:
        r = requests.get(DART, params={"crtfc_key": key, "corp_code": corp, "bgn_de": bgn, "end_de": end, "page_count": 100}, timeout=30)
        js = r.json()
    except Exception as e:                                   # 키가 든 주소를 남기지 않는다 — 종류만
        errs.append("DART %s: %s" % (corp, type(e).__name__))
        return None
    if js.get("status") == "013":
        return []
    if js.get("status") != "000":
        errs.append("DART %s: %s" % (corp, js.get("status")))
        return None
    return [{"date": str(x.get("rcept_dt") or ""), "title": str(x.get("report_nm") or "").strip(), "rcept_no": x.get("rcept_no"),
             "flr": x.get("flr_nm"), "kind": G.dart_kind(x.get("report_nm"))} for x in js.get("list") or []]


def _clean(s):
    """하위 프로세스 출력 한 줄을 오류 칸에 — 긴 토큰 꼴(키 · 토큰일 수 있는 것)은 지운다."""
    return re.sub(r"[A-Za-z0-9+/=_\-]{24,}", "…", str(s or "")).strip()[:160]


def _kis_reach(d, lo14, hi14):
    """한투 뉴스 캐시(Tech kis_news)가 [lo14, hi14](YYYYMMDDHHMMSS) 를 빈틈없이 덮나 — 마지막 받기(at)가 hi14 뒤이고, 꼬리가
    lo14 앞까지 닿았거나(oldest) 끝까지 받았고(complete · 하한이 그 앞), 머리가 끊겨 남은 빈 구간(gaps)이 그 사이에 없을 때.
    Tech 는 쪽 · 시간 한도로 꼬리가 끊겨도 at 을 새로 적는다(capped) — 'at 이 새것'만으로는 그날까지 받았는지 모른다."""
    if not isinstance(d, dict):
        return False
    at = re.sub(r"\D", "", str(d.get("at") or ""))[:14]
    if len(at) < 14 or at < hi14:
        return False
    ids = [str(r.get("id") or "") for r in d.get("rows") or [] if isinstance(r, dict) and r.get("id")]
    oldest = str(d.get("oldest") or (min(ids) if ids else ""))
    floor = str(d.get("floor") or "")
    if not ((len(oldest) >= 14 and oldest[:14] <= lo14) or (d.get("complete") is True and (not floor or floor <= lo14[:8]))):
        return False
    for g in d.get("gaps") or []:
        if isinstance(g, (list, tuple)) and len(g) == 2 and str(g[1])[:14] < hi14 and str(g[0])[:14] > lo14:
            return False
    return True


def tech_news(codes, tech_py, errs, days=5, pages=3, budget=240, win=None):
    """한투 뉴스 제목 — Tech `news` 를 하위 프로세스로(조회 전용) → Tech/cache/kis/news/<code>.json 을 읽는다.
    ({code: rows | None}, {code: 받았나}). 캐시가 없으면 None(받지 못함), 이번에 못 받았어도 받아 둔 캐시는 쓴다.
    win = (전날, 그날) 이면 '받았나' = 캐시가 그 시간(전날 15:30 ~ 그날 끝 · 오늘이면 지금까지)을 빈틈없이 덮었나(_kis_reach) —
    쪽 · 시간 한도로 그날 앞까지 못 닿은 종목은 '뉴스:' 오류로 남겨 다음에 다시 받게 한다. win 이 없으면 예전처럼 이번 실행 뒤에
    받았나(at)로만 가른다(Tech 는 일부 종목만 실패해도 코드 0 으로 끝난다).
    pages = 종목마다 쪽 수 한도, budget = 전체 초 한도(하위 프로세스는 그 + 90초에 끊는다) — 지난날 복원은 더 앞까지 받아야 해서 늘린다."""
    if not codes or not tech_py or not os.path.exists(tech_py):
        if codes:
            errs.append("뉴스: Tech 파이썬 없음")
        return {c: None for c in codes}, {c: False for c in codes}
    start = now().replace(microsecond=0).isoformat()
    try:
        pr = subprocess.run([tech_py, "-m", "chart_screener", "news", "--codes", ",".join(codes), "--days", str(max(5, int(days))), "--pages", str(int(pages)),
                             "--budget", str(int(budget)), "--per-sec", "1"], cwd=TECH_DIR, stdin=subprocess.DEVNULL, capture_output=True,
                            timeout=int(budget) + 90, env=dict(os.environ, PYTHONIOENCODING="utf-8"), creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if pr.returncode != 0:
            txt = (pr.stdout or b"").decode("utf-8", "replace") + "\n" + (pr.stderr or b"").decode("utf-8", "replace")
            tail = [x for x in txt.splitlines() if x.strip()][-1:]
            errs.append("뉴스: Tech news 코드 %s%s" % (pr.returncode, (" — " + _clean(tail[0])) if tail else ""))
    except subprocess.TimeoutExpired:
        errs.append("뉴스: Tech news 시간 초과(%d초)" % (int(budget) + 90))
    except Exception as e:
        errs.append("뉴스: %s" % type(e).__name__)
    lo14 = hi14 = None
    if win:
        lo14 = "%s153000" % win[0]
        hi14 = min("%s235959" % win[1], re.sub(r"\D", "", start)[:14])
    out, got = {}, {}
    for c in codes:
        d = read_json(os.path.join(TECH_DIR, "cache", "kis", "news", c + ".json"))
        out[c] = (d.get("rows") or []) if isinstance(d, dict) else None
        fresh = isinstance(d, dict) and str(d.get("at") or "") >= start
        got[c] = _kis_reach(d, lo14, hi14) if win else fresh
        if not got[c]:
            errs.append("뉴스: %s %s" % (c, "그날까지 못 닿음(쪽 · 시간 한도 — 다음에 이어 받는다)" if fresh else
                                          "이번에 못 받음" + ("(받아 둔 제목만)" if out[c] else "")))
    return out, got


def theme_rows(raw, code):
    out = []
    for t in raw.get("themes", {}).get(code) or []:
        cd = t.get("thema_grp_cd")
        mem = [{"code": str(m.get("stk_cd") or "").split("_")[0], "name": m.get("stk_nm"), "flu_rt": G.num(m.get("flu_rt"))}
               for m in raw.get("members", {}).get(cd) or []]
        out.append({"cd": cd, "nm": t.get("thema_nm"), "flu_rt": G.num(t.get("flu_rt")), "rising": G.num(t.get("rising_stk_num")),
                    "fall": G.num(t.get("fall_stk_num")), "n": G.num(t.get("stk_num")), "members": mem})
    return sorted(out, key=lambda t: -(t["flu_rt"] if t["flu_rt"] is not None else -999))


def in_window(n, date, prev):
    """그 시간 뉴스인가 — 그날 · 전날(직전 거래일) 15:30 뒤 · 그 사이 주말 · 휴일."""
    dd, tt = str(n.get("d") or ""), str(n.get("t") or "")
    return dd == date or prev < dd < date or (dd == prev and tt >= "153000")


def news_rows(rows, date, prev, name, longer=(), pref=False):
    """그 시간 뉴스 — 그날 · 전날(직전 거래일) 15:30 뒤 · 그 사이 주말 · 휴일(월요일 기록이면 토 · 일 기사도). 최신 먼저.
    거래소 · 코스닥 공시 · 파생 시장조치(제공사 F · G · I)는 근거로 안 센다(disc — 급등 뒤 알림).
    name = 이름 하나 또는 [(이름, longer), ...] — 그 뒤 이름을 바꾼 회사는 그 시간 기사의 옛 이름도 본다(복원 — 이름은 지금 목록)."""
    names = [(name, longer)] if isinstance(name, str) or name is None else list(name)
    out = []
    for n in rows or []:
        if in_window(n, date, prev):
            dd, tt = str(n.get("d") or ""), str(n.get("t") or "")
            disc = G.is_disc(n)
            out.append({"d": dd, "t": tt, "src": n.get("src"), "pc": n.get("pc"), "title": n.get("title"), "disc": disc, "url": n.get("url"),
                        "ok": (not disc) and any(G.news_ok(n.get("title"), nm, lg, pref) for nm, lg in names),
                        "tags": [] if disc else G.news_tags(n.get("title"))})
    out.sort(key=lambda r: (r["d"], r["t"]), reverse=True)
    return out


NEWS_KEEP = 12                # 기록에 남기는 제목 수(근거로 고른 제목은 늘 남긴다)


def stage_build(date, out=OUT, tech_py=None, no_news=False, no_dart=False, news_pages=3, news_budget=240):
    """raw → 그날 기록(공시 · 뉴스 · 근거). news_pages · news_budget = 한투 뉴스 쪽 수 · 초 한도(지난날 복원 · 다시 받기는 늘린다)."""
    raw = read_json(raw_path(date, out))
    if not raw:
        raise SystemExit("raw 없음 — %s" % date)
    errs, prev = list(raw.get("errors") or []), raw.get("prev_date") or date
    info_of = lambda c: (raw.get("info") or {}).get(c) or {}                     # noqa: E731
    # 고르기 · 빼기를 build 에서 다시 건다 — 규칙이 바뀌어도(2026-11-04 스팩 제외) 저장된 단면으로 그날 기록을 다시 만들 수 있게
    excluded, hits = list(raw.get("excluded") or []), []
    for c in raw.get("hits") or []:
        d0 = G.day_row((raw.get("daily") or {}).get(c), date)
        ok, bad = G.picked(d0, dict(info_of(c), code=c))
        if ok:
            hits.append(c)
        elif bad and d0 and not any(x.get("code") == c for x in excluded):
            excluded.append({"code": c, "name": info_of(c).get("name"), "why": bad, "hi_chg": d0["hi_chg"], "chg": d0["chg"], "tv": d0["tv"]})
    dart, dart_got = {}, {}
    if hits and not no_dart:
        import 설정
        key, cm = 설정.dart_api_key(), corp_map()
        if not key:
            errs.append("DART 키 없음 — 공시를 받지 못함")
        elif not cm:
            errs.append("DART 고유번호 목록(.cache/CORPCODE.xml)이 비었다 — 공시를 받지 못함")
        for c in hits if key and cm else []:
            corp = corp_of(cm, c)
            if not corp:
                new = str(info_of(c).get("regDay") or "") == date
                errs.append("DART 고유번호 없음 — %s %s%s" % (c, info_of(c).get("name") or "", "(새내기 — 목록이 아직 안 바뀐 것)" if new else ""))
                continue
            got = dart_list(corp, prev, date, key, errs)
            if got is not None:
                dart[c], dart_got[c] = got, True
            time.sleep(0.15)
    back = (now().date() - dt.datetime.strptime(min(prev, date), "%Y%m%d").date()).days       # Tech --days 는 오늘부터 센다 — 지난날 기록이면 그만큼 더
    news, news_got = ({}, {}) if no_news else tech_news(hits, tech_py, errs, days=max(1, back) + 3,      # 긴 연휴 뒤에도 전날 15:30 까지 닿게
                                                        pages=news_pages, budget=news_budget, win=(prev, date))
    nv_pages = 3 if date >= now().strftime("%Y%m%d") else NV_BACK_PAGES                       # 지난날이면 그날 앞까지 닿게 더 깊이
    nvn, nv_got = ({}, {}) if no_news else naver_news(hits, prev, errs, pages=nv_pages)       # 원문 주소 · 한투에 없는 기사
    names = raw.get("names") or [str(v.get("name") or "") for v in (raw.get("info") or {}).values()]
    old = read_json(rec_path(date, out)) or {}
    old_after = {it.get("code"): (it.get("after"), it.get("dart_after")) for it in old.get("items") or []}
    old_fin = {it.get("code"): it for it in old.get("items") or [] if it.get("fin")}       # after 가 채운 확정 수급(다시 build 해도 지킨다)
    # 그날 밤 단면의 아직 확정 전 칸(FIN_HM 위 설명) — 신용잔고율(0.00 자리값) · 외국계 순매수는 비우고, 외인비는 전날과 같으면 비운다
    # (바뀌었으면 그날 것). 다음 날 after 가 확정값으로 채운다(검토 2026-12-10)
    same_night = night_at(date, raw.get("at"))                 # 다음 날 FIN_HM 전에 받은 시세(그날 밤 · 자정 넘은 복원 훑기)
    items = []
    for c in hits:
        info = info_of(c)
        d = G.day_row((raw.get("daily") or {}).get(c), date)
        if d and same_night:
            d["credit"] = None
            d["flows"]["외국계"] = None
            p = next((G.num(r.get("for_rt")) for r in (raw.get("daily") or {}).get(c) or [] if str(r.get("date")) < date), None)
            if p is not None and d.get("for_hold") == p:
                d["for_hold"] = None
        b = (raw.get("basic") or {}).get(c) or {}
        th = theme_rows(raw, c)
        pref = c[-1:] != "0"
        nm = G.base_name(info.get("name"), pref)
        longer = [n for n in names if nm and nm in n and n != nm and n != info.get("name")]      # SK ⊂ SK하이닉스
        # 그 시간 한투 기사의 대표 종목 이름(c1 = 이 종목) — 그 뒤 이름을 바꾼 회사면 옛 이름도 본다(복원은 이름이 지금 목록 것)
        alias = sorted({str(r.get("n1") or "").strip() for r in news.get(c) or []
                        if str(r.get("c1") or "") == c and in_window(r, date, prev)} - {"", str(info.get("name") or "")})
        nms = [(info.get("name"), longer)] + [(a, [n for n in names if G.base_name(a, pref) and G.base_name(a, pref) in n and n != G.base_name(a, pref)
                                                   and n != a]) for a in alias]
        rows = news_rows(merge_news(news.get(c), nvn.get(c)) if (news.get(c) is not None or nvn.get(c)) else None, date, prev,
                         nms, pref=pref)
        listed = str(info.get("regDay") or "") == date
        fresh = listed and (d or {}).get("prev") is None          # 앞선 시세가 있으면 이전 · 재상장(기준가가 공모가가 아니다)
        item = {"code": c, "name": info.get("name"), "market": G.market_of(info), "sector": info.get("upName"), "size": info.get("upSizeName"),
                "tags": G.tags_of(info) + (["이전·재상장"] if listed and not fresh else []), "new_listing": fresh, **(d or {}),
                "mcap": (G.num(b.get("mac")) or 0) * 1e8 or None,
                "fund": {"per": G.num(b.get("per")), "pbr": G.num(b.get("pbr")), "roe": G.num(b.get("roe")),
                         "rev": (G.num(b.get("sale_amt")) * 1e8 if G.num(b.get("sale_amt")) is not None else None),
                         "op": (G.num(b.get("bus_pro")) * 1e8 if G.num(b.get("bus_pro")) is not None else None),
                         "ni": (G.num(b.get("cup_nga")) * 1e8 if G.num(b.get("cup_nga")) is not None else None),
                         "hi250": G.price(b.get("250hgst")), "lo250": G.price(b.get("250lwst"))},
                "themes": [{k: t[k] for k in ("cd", "nm", "flu_rt", "rising", "fall", "n")} for t in th[:4]],
                "theme": G.theme_strength(th, c), "dart": dart.get(c) or [],
                "dart_got": None if no_dart else dart_got.get(c, False),
                "news": rows, "news_got": None if no_news else bool(news_got.get(c) or nv_got.get(c))}
        if alias:
            item["alias"] = alias                                            # 그 시간 기사의 다른(옛) 이름
        f0 = old_fin.get(c)
        if f0 and same_night:
            item.update(credit=f0.get("credit"), for_hold=f0.get("for_hold"), flows=f0.get("flows") or item.get("flows"), fin=f0["fin"])
            if f0.get("flow_tv"):
                item["flow_tv"] = f0["flow_tv"]
        item["why"], item["group"] = G.why(item), G.group_of(item)            # 근거는 그 시간 제목 전부로 고른다
        keep = rows[:NEWS_KEEP]
        pick = next((r for r in rows[NEWS_KEEP:] if str(r.get("title") or "").strip() == item["why"]["line"]), None)
        item["news"], item["news_n"] = keep + ([pick] if pick else []), len(rows)
        a, da = old_after.get(c, (None, None))
        if a:
            item["after"] = a
        if da is not None:
            item["dart_after"] = da
        items.append(item)
    items.sort(key=lambda r: -(r.get("hi_chg") or 0))
    mk = {nm: {"flu_rt": G.num(m.get("flu_rt")), "rising": G.num(m.get("rising")), "fall": G.num(m.get("fall")),
               "upl": G.num(m.get("upl")), "lst": G.num(m.get("lst"))} for nm, m in (raw.get("market") or {}).items()}
    rec = {"v": G.VERSION, "date": date, "prev_date": prev, "made": now().isoformat(timespec="seconds"), "raw_at": raw.get("at"),
           "source": raw.get("source", "kiwoom"),
           "basis": {"hi_min": G.HI_MIN, "tv_min": G.TV_MIN, "hold_min": G.HOLD_MIN,
                     "price": "네이버 통합 시세(KRX+NXT)" if raw.get("source") == "naver" else "키움 통합 시세(KRX+NXT)",
                     "base": "기준가 = 종가 ÷ (1 + 등락률)"},
           "market": mk, "counts": {"cands": len(raw.get("cands") or []), "stocks": len(raw.get("daily") or {}), "hits": len(items),
                                    "excluded": len(excluded)},
           "headline": G.headline(date, items, excluded), "excluded": excluded,
           "items": items, "errors": errs}
    if raw.get("restored"):
        rec["restored"] = raw["restored"]                     # 그날 밤 기록을 놓쳐 나중에 일별 시세로 다시 만든 날
    write_json(rec_path(date, out), rec)
    log("build %s — %d곳 · 공시 %d건 · 뉴스 %d건 · 오류 %d" % (date, len(items), sum(len(i["dart"]) for i in items),
                                                       sum(i["news_n"] for i in items), len(errs)))
    for e in errs[:8]:
        log("  오류: " + e)
    return rec


def _bars(kw, code, today):
    rows = kw.pages("ka10081", "/api/dostk/chart", {"stk_cd": code, "base_dt": today, "upd_stkpc_tp": "1"}, "stk_dt_pole_chart_qry", max_pages=1)
    return [(str(r.get("dt")), G.price(r.get("cur_prc")), G.price(r.get("high_pric")), G.price(r.get("low_pric"))) for r in rows if r.get("dt")]


AFTER_CUTOFF = (15, 45)       # 이 시각(KST) 전에는 오늘 일봉 · 지수 봉이 장중 값이다 — 그 뒤 칸을 장중 값으로 굳히지 않게 빼고 센다


def _shift(date, days):
    return (dt.datetime.strptime(date, "%Y%m%d") + dt.timedelta(days=days)).strftime("%Y%m%d")


# 그날 밤 키움 일별주가의 아직 확정 전 칸 — 2026-12-10 대조(12-08 20:20 · 12-04 21:16 기록 8종목씩, 지금 다시 받은 같은 날 값과):
# 외국계 순매수 16/16 다름(부호도 뒤집힘) · 신용잔고율 0.00 자리값 · 외인비 20:20 엔 전날 값(21:16 엔 맞음). 종가 · 거래대금 · 개인 · 기관 ·
# 프로그램은 16/16 같다. 다음 날 07:49 에 받은 값은 신용이 거의 다 채워져 있었다(142곳 중 138). 그래서 다음 날 FIN_HM 전에 받은 시세
# (night_at — 그날 밤 기록 · 자정 넘은 복원)는 build 가 셋을 비우고(외인비는 전날과 같을 때만), 다음 날 FIN_HM 뒤 after 가 확정값으로
# 한 번 채운다(fin). 서버는 그 아침 after 를 하루 한 번 띄운다(_surge_fin_due).
FIN_HM = (8, 0)


def night_at(date, at):
    """그날 시세를 다음 날 FIN_HM 전에 받았나(at = ISO, KST) — 그날 밤 기록(20:20 · 21:40 · 23:30 까지 다시)이든, 자정을 넘긴 복원 훑기 ·
    새벽에 켠 PC 의 복원이든 외국계 창구 · 신용잔고율 · 외국인 보유가 아직 확정 전일 수 있다(검토 2026-12-10: 날짜가 같은지만 보면
    00:00~08:00 에 받은 임시 값이 확정으로 굳었다). 서버 _surge_night · 화면 sgNight 와 같은 규칙."""
    at, date = str(at or ""), str(date or "")
    if not (re.fullmatch(r"\d{8}", date) and re.match(r"\d{4}-\d\d-\d\dT\d\d:\d\d", at)):
        return False
    n = _shift(date, 1)
    return at[:16] < "%s-%s-%sT%02d:%02d" % (n[:4], n[4:6], n[6:8], *FIN_HM)


def night_raw(rec):
    """그날 밤 값(다음 날 FIN_HM 전에 받은 시세)으로 만든 기록인가 — 복원이라도 그 전에 훑었으면 같다."""
    return night_at(rec.get("date"), rec.get("raw_at"))


def fin_ready(date, today, at):
    """그날 확정 수급을 받을 때인가 — 다음 날 08:00 뒤(신용잔고율은 다음 날 채워진다)."""
    return date < today and (_shift(date, 1) < today or (at.hour, at.minute) >= FIN_HM)


def fin_fill(it, rows, date, stamp, src=None):
    """다시 받은 그날 일별 행으로 그날 밤 칸을 채운다 — 신용 · 외인비 · 외국계는 덮고, 빈 수급(네이버 길)은 채운다. 근거 · 갈래도 다시.
    네이버 길 기록은 거래대금이 KRX 몫뿐이라 통합 수급과 맞댈 밑(flow_tv)을 키움 통합 거래대금으로 따로 둔다(검토 2026-12-10)."""
    d = G.day_row(rows, date)
    if not d:
        return False
    fl = dict(it.get("flows") or {})
    for k, v in d["flows"].items():
        if k == "외국계" or fl.get(k) is None:
            fl[k] = v
    it.update(credit=d["credit"], for_hold=d["for_hold"], flows=fl, fin=stamp)
    if src == "naver" and d.get("tv"):
        it["flow_tv"] = d["tv"]
    it["why"], it["group"] = G.why(it), G.group_of(it)
    return True


def stage_after(kw, today, out=OUT, no_dart=False, at=None):
    """최근 기록(AFTER_DAYS)의 그 뒤 수익률 · 시장 대비 · 그 뒤 닷새 공시를 채운다(끝난 것은 건너뜀). 그날 밤 기록의 확정 전 수급 칸도
    다음 날 한 번 채운다(fin_fill). 종목 하나 · 지수 하나가 실패해도 나머지는 채운다 — (갱신 건수, 오류 목록). at = 지금(KST, 시험용)."""
    at = at or now()
    lim = _shift(today, -AFTER_DAYS)
    files = sorted(f for f in rec_files(out) if lim <= os.path.basename(f)[:8] < today)
    recs = [(f, read_json(f)) for f in files]
    errs, n = [], 0
    live = at.strftime("%Y%m%d") == today and (at.hour, at.minute) < AFTER_CUTOFF
    need = {it["code"] for _, r in recs if r for it in r.get("items") or [] if not G.done(it)}
    idx, bars = {}, {}
    if need and kw is None:
        errs.append("키움 연결 실패 — 그 뒤 수익률을 세지 못했다")
    if need and kw is not None:
        for nm, cd in (("코스피", "001"), ("코스닥", "101")):
            try:
                rows = kw.pages("ka20006", "/api/dostk/chart", {"inds_cd": cd, "base_dt": today}, "inds_dt_pole_qry", max_pages=1)
                idx[nm] = {str(r.get("dt")): G.price(r.get("cur_prc")) for r in rows if r.get("dt") and not (live and str(r.get("dt")) == today)}
            except Exception as e:
                errs.append("업종 일봉 %s: %s" % (cd, _clean("%s %s" % (type(e).__name__, e))))
        for c in sorted(need):
            try:
                bars[c] = [b for b in _bars(kw, c, today) if not (live and b[0] == today)]
            except Exception as e:                           # 상장폐지 · 연결 끊김 — 그 종목만 건너뛴다
                errs.append("일봉 %s: %s" % (c, _clean("%s %s" % (type(e).__name__, e))))
    key, cm = None, {}
    if not no_dart:
        import 설정
        key, cm = 설정.dart_api_key(), corp_map()
    dirty, n_fin = set(), 0
    fill = [(f, r, it) for f, r in recs if r and night_raw(r) and fin_ready(r["date"], today, at) for it in r.get("items") or [] if not it.get("fin")]
    if fill and kw is None:
        errs.append("키움 연결 실패 — 그날 밤 수급 칸을 확정값으로 채우지 못했다")
    for f, r, it in fill if kw is not None else []:
        try:
            rows = kw.pages("ka10086", "/api/dostk/mrkcond", {"stk_cd": it["code"] + "_AL", "qry_dt": r["date"], "indc_tp": "1"}, "daly_stkpc", max_pages=1)
        except Exception as e:
            errs.append("확정 수급 %s %s: %s" % (r["date"], it.get("code"), _clean("%s %s" % (type(e).__name__, e))))
            continue
        if fin_fill(it, rows, r["date"], today, r.get("source")):
            r["headline"] = G.headline(r["date"], r.get("items") or [], r.get("excluded") or [])
            dirty.add(f)
            n_fin += 1
    for f, r in recs:
        if not r:
            continue
        ch = f in dirty
        for it in r.get("items") or []:
            c = it.get("code")
            if not G.done(it) and c in bars and it.get("market") in idx:     # 지수를 못 받은 날은 건너뛴다(시장 대비 칸을 잃지 않게)
                a = G.after(bars[c], r["date"], idx.get(it.get("market")) or None)
                if a:
                    a["upd"] = today
                    it["after"], ch, n = a, True, n + 1
            to = _shift(r["date"], 5)
            corp = corp_of(cm, c) if key else None
            if corp and "dart_after" not in it and today > to:      # 닷새가 다 지난 뒤 한 번 — 받지 못하면 다음에 다시
                got = dart_list(corp, _shift(r["date"], 1), to, key, errs)
                if got is not None:
                    it["dart_after"] = [x for x in got if x.get("kind") != "noise"][:10]
                    ch = True
        if ch:
            write_json(f, r)
    fin_note = (" · 그날 밤 수급 칸 확정 %d/%d종목" % (n_fin, len(fill))) if fill else ""
    if not need:
        log("after — 채울 그 뒤 수익률 없음%s%s" % (fin_note, " · 오류 %d" % len(errs) if errs else ""))
    else:
        log("after — %d종목 · %d건 갱신%s%s · 키움 %d번%s" % (len(bars), n, fin_note, " · 오늘 봉 뺌(장중)" if live else "", kw.calls if kw else 0,
                                                      (" · 오류 %d" % len(errs)) if errs else ""))
    for e in errs[:8]:
        log("  오류: " + e)
    return n, errs


ITEM_KEYS = ("code", "name", "market", "sector", "group", "chg", "hi_chg", "fade", "tv", "mcap", "tags", "new_listing")


def stage_index(out=OUT, after_errs=None):
    """모든 날 요약 + 쌓인 통계 → index.json. after_errs 가 None 이면(이번에 그 뒤를 안 셌으면) 지난 오류를 그대로 둔다."""
    days, items = [], []
    for f in rec_files(out):
        r = read_json(f)
        if not r or not r.get("date"):
            continue
        its = r.get("items") or []
        days.append({"date": r["date"], "n": len(its), "keep": sum(1 for i in its if i.get("group") == "지킴"),
                     "excluded": len(r.get("excluded") or []), "headline": r.get("headline"), "made": r.get("made"),
                     "market": r.get("market"), "errors": len(r.get("errors") or []), "restored": bool(r.get("restored"))})
        for it in its:
            row = {k: it.get(k) for k in ITEM_KEYS}
            row.update(date=r["date"], why=it.get("why"), after=it.get("after"),
                       theme={k: (it.get("theme") or {}).get(k) for k in ("nm", "flu_rt", "others", "strong")})
            items.append(row)
    old = read_json(os.path.join(out, "index.json")) or {}
    ae = {"at": now().isoformat(timespec="seconds"), "errors": list(after_errs)[:20]} if after_errs is not None else old.get("after")
    idx = {"v": G.VERSION, "made": now().isoformat(timespec="seconds"), "days": days[::-1], "items": items[::-1], "stats": G.stats(items),
           "after": ae}
    write_json(os.path.join(out, "index.json"), idx)
    log("index — %d일 · %d건" % (len(days), len(items)))
    return idx


# ---------------------------------------------------------------- 복원 — 놓친 날을 일별 시세로 다시 만든다(2026-12-10)
# 사용자: "여기 급등일지는 내가 개입안하면 매번 업데이트가 안되는데 자동 업데이트가 되도록 도와줘봐" — PC 가 꺼져 있었거나(전원 끄기)
# 자던 날은 20:20 기록이 빠졌다. 거래대금 순위(ka10032)는 오늘 단면만 주지만 일별주가(ka10086, 통합 _AL)는 지난날도 준다(한 번에
# 20거래일). 전 종목(회사 주식 약 2,700)을 한 번씩 훑어 그날 장중 +20% · 거래대금 300억↑ 종목을 다시 고르고, 그날 밤 raw 와 같은 꼴로
# 써서 build(공시 · 뉴스) · after · index 를 그대로 쓴다. 시세 · 거래대금 · 개인 · 기관 · 프로그램 수급은 그날 확정값(20:10 뒤 값과 같다).
# 외국계 창구 · 신용잔고율 · 외국인 보유는 다음 날 FIN_HM 뒤에 받아야 확정 — 훑기를 그 전에 시작했으면(자정 넘은 훑기 · 새벽에 켠 PC)
# 그날 밤 기록처럼 비우고 그 뒤 after 가 채운다(night_at · raw 의 at = 훑기를 시작한 때).
# 그날 값이 아닌 것(기록의 restored 칸과 화면에 적는다): 부실 상태(복원한 날 키움 목록 — G.restore_info) · 테마 구성(지금 구성, 등락률은
# 그날 일별 시세로 다시 셈) · 시총 · PER · PBR(지금 값 × 그날 가격 ÷ 지금 가격, 그날 가격은 오늘 기준 수정주가) · 회사 이름 · 시장
# 구분(지금 목록 — 뉴스는 그 시간 기사의 옛 이름도 본다) · 그 뒤 상장폐지된 종목(지금 목록에 없어 빠진다). 상한 · 하한 수는 거래소 칸 대신
# 훑은 회사 가운데 종가가 가격제한 끝에 닿은 곳(limit_prices — 기준가를 못 세면 등락률 ±LIMIT, 상장 첫날 · 정리매매 · 앞 시세 없음은 뺀다).
# 그날 밤 확정 raw 가 남아 있으면(기록만 못 썼다 — 전원이 build 중에 꺼짐) 다시 훑지 않고 그 raw 로 build 만 한다(그날 단면은 다시 못 받는다).
READY = (20, 10)              # 서버 SURGE_READY — 그날 이 시각 뒤 시세로 만든 기록이 확정
RESTORE_BACK = 40             # 오늘에서 이만큼(달력 일) 안쪽만 복원 — 서버 SURGE_BACK 과 같게(그 뒤 수익률 AFTER_DAYS 안 · 상태 · 테마가 덜 바뀐 때)
RESTORE_TODAY = (23, 30)      # 이 시각 뒤면 오늘도 복원(서버 SURGE_LAST — 그 전까지는 그날 자동 기록이 맡는다)
SCAN_DELAY = 0.1              # 훑기 호출 사이(초) — 2,700종목 × 쪽 수(호출 한도 1700 대는 KW 가 쉬었다 다시)
SCAN_FAIL = 0.01              # 훑기 실패가 이 몫(또는 5종목)을 넘으면 그날들을 굳히지 않는다(다음에 다시)
SCAN_MIN = 1000               # 회사 목록 · 그날 거래한 종목이 이보다 적으면 응답이 잘못된 것(코스피 + 코스닥 회사는 2,500곳 넘는다)
DAY_KEYS = ("date", "open_pric", "high_pric", "low_pric", "close_pric", "flu_rt", "pred_rt", "amt_mn", "ind", "orgn", "frgn", "prm",
            "crd_remn_rt", "for_rt")
LIMIT = 29.5                  # 기준가를 못 셀 때만 쓰는 상한 · 하한 등락률(%) — 200원 밑은 상한가가 이보다 작을 수 있어 limit_prices 를 먼저 쓴다
TICKS = ((2000, 1), (5000, 5), (20000, 10), (50000, 50), (200000, 100), (500000, 500))   # 호가 단위(2023-01-25 뒤 코스피 · 코스닥 같음) — 그 위 1,000
NEWS_BACK_PAGES = 40          # 지난날 뉴스 — 종목마다 쪽 수 한도(한 쪽 40행)
RESTORE_SOFT = 90 * 60        # 복원을 시작하고 이만큼(초) 지나면 새 날 build 를 더 시작하지 않는다 — 남은 날은 raw 가 있어 다음 차례에
#                               훑기 없이 build 만 한다(서버 실행 한도 3시간 안에 after · index 까지 끝내게)
RESTORE_RULE = 2              # 복원 raw 규칙판(restored.rule) — 2 = 시총 · PER · PBR 을 오늘 기준 수정주가로, 상한 · 하한 = 종가가 가격제한 끝
#                               (상장 첫날 · 정리매매 · 앞선 시세 없음 뺌). 없으면 1 = 360daf9(실제 종가로 · 등락률 ±29.5%) — 화면이 문구를 가른다
CLOSE_HM = (16, 0)            # 오늘이 휴장인지는 이 시각 뒤에만 가른다(그 전엔 오늘 일별 행이 아직 없을 수 있다 — stage_raw 와 같게)


def tick_of(p):
    """그 가격의 호가 단위(TICKS)."""
    return next((t for top, t in TICKS if p < top), 1000)


def limit_prices(base):
    """기준가 → (상한가, 하한가) | (None, None). 가격제한폭 = 기준가 × 30% 에서 기준가 호가 단위 미만을 버린 값 — 상한가가 윗 가격대로
    넘어가면 그 가격대 호가 단위로 내린다(검토 2026-12-10: 등락률 ±29.5% 로 세면 200원 밑 상한가를 놓치고, +29.5% 와 상한가 사이
    종가를 상한으로 셌다)."""
    try:
        b = int(round(float(base)))
    except (TypeError, ValueError):
        return None, None
    if b <= 0:
        return None, None
    t = tick_of(b)
    w = b * 3 // 10 // t * t
    up, lo = b + w, b - w
    return up - up % tick_of(up), -(-lo // tick_of(lo)) * tick_of(lo)     # 하한가가 호가 단위에 안 맞으면(기준가가 격자 밖) 올린다


def at_limit(x):
    """그날 종가가 가격제한 끝인가(day_row 한 줄) — 1 상한 · −1 하한 · 0 아님. 기준가를 못 세면 등락률 ±LIMIT 으로."""
    up, lo = limit_prices(x.get("base"))
    c, chg = x.get("close"), x.get("chg")
    if up is None or not c:
        return 0 if chg is None else 1 if chg >= LIMIT else -1 if chg <= -LIMIT else 0
    return 1 if c >= up else -1 if c <= lo else 0


def final_at(date, at):
    """그 시각(ISO)이 그날 READY 뒤인가 — 그날 밤이든 그 뒤 날짜든(복원). 서버 _surge_final 과 같은 규칙."""
    at = str(at or "")
    return bool(re.match(r"\d{4}-\d\d-\d\dT\d\d:\d\d", at)) and at[:16] >= "%s-%s-%sT%02d:%02d" % (date[:4], date[4:6], date[6:8], *READY)


def rec_final(date, out=OUT):
    """그날 확정 기록이 있나 — 그날 READY 뒤 시세(raw_at)로 만든 것(그날 밤 자동 기록이든 나중 복원이든). 서버 _surge_final 과 같은 규칙."""
    return final_at(date, (read_json(rec_path(date, out)) or {}).get("raw_at"))


def first_day(out=OUT):
    """일지 첫날(가장 이른 기록) — 없으면 None(아직 시작 전 — 복원할 것 없음)."""
    fs = rec_files(out)
    return os.path.basename(fs[0])[:8] if fs else None


def restore_span(at=None, out=OUT):
    """복원 범위 (lo, hi) — 일지 첫날 · RESTORE_BACK 일 전 가운데 늦은 날부터 어제까지(RESTORE_TODAY 뒤면 오늘까지). 없으면 None."""
    at = at or now()
    first = first_day(out)
    if not first:
        return None
    today = at.strftime("%Y%m%d")
    lo = max(first, (at - dt.timedelta(days=RESTORE_BACK)).strftime("%Y%m%d"))
    hi = today if (at.hour, at.minute) >= RESTORE_TODAY else _shift(today, -1)
    return (lo, hi) if lo <= hi else None


def news_retry_days(lo, hi, out=OUT):
    """뉴스를 못 받은 기록(오류 칸 '뉴스:' — Tech 시간 초과 · 일부 종목 못 받음) 가운데 아직 다시 받지 않은 날(news_retry 없음)."""
    days = []
    for f in rec_files(out):                                 # 충돌 사본은 빼고 본다(서버 _surge_days_in 과 같게)
        d = os.path.basename(f)[:8]
        if lo <= d <= hi and d not in days:
            r = read_json(f) or {}
            if not r.get("news_retry") and any(str(e).startswith("뉴스:") for e in r.get("errors") or []):
                days.append(d)
    return days


def trading_days(kw, upto):
    """거래일(최신 먼저) — 삼성전자 통합 일별주가의 날짜, upto 부터 3쪽(약 60거래일)."""
    rows = kw.pages("ka10086", "/api/dostk/mrkcond", {"stk_cd": "005930_AL", "qry_dt": upto, "indc_tp": "1"}, "daly_stkpc", max_pages=3)
    return sorted({str(r.get("date")) for r in rows if re.fullmatch(r"\d{8}", str(r.get("date") or ""))}, reverse=True)


def _scan(kw, top, low, npg):
    """전 종목 일별주가 훑기 — (master, 회사 코드, {code: [행 low~top, 최신 먼저]}, 실패 목록)."""
    master = {}
    for mk in ("0", "10"):
        for x in kw.pages("ka10099", "/api/dostk/stkinfo", {"mrkt_tp": mk}, "list", max_pages=20):
            if x.get("code"):
                master[str(x["code"])] = {k: x.get(k) for k in INFO_KEYS}
    codes = sorted(c for c, v in master.items() if G.is_company(v))
    if len(codes) < SCAN_MIN:
        raise SystemExit("키움 종목 목록(ka10099)이 모자라다(회사 %d곳) — 다음에 다시" % len(codes))
    rows, fails, run, t0 = {}, [], 0, time.time()
    keep, kw.delay = kw.delay, min(kw.delay, SCAN_DELAY)
    try:
        for i, c in enumerate(codes):
            try:
                got = kw.pages("ka10086", "/api/dostk/mrkcond", {"stk_cd": c + "_AL", "qry_dt": top, "indc_tp": "1"}, "daly_stkpc", max_pages=npg)
                rows[c] = [{k: r.get(k) for k in DAY_KEYS} for r in got if low <= str(r.get("date") or "") <= top]
                run = 0
            except Exception as e:                           # 상장폐지 직전 · 일시 오류 — 그 종목만(연달아 5번이면 인증 · 점검으로 보고 멈춘다)
                fails.append("%s %s" % (c, _clean("%s %s" % (type(e).__name__, e))[:80]))
                run += 1
                if run >= 5:
                    raise SystemExit("키움 일별주가가 연달아 실패 — " + fails[-1])
            if (i + 1) % 500 == 0:
                log("restore 훑기 %d/%d · 키움 %d번 · %.0f초" % (i + 1, len(codes), kw.calls, time.time() - t0))
    finally:
        kw.delay = keep
    if len(fails) > max(5, SCAN_FAIL * len(codes)):
        raise SystemExit("일별주가 %d종목 실패(%d곳 중) — 다음에 다시: %s" % (len(fails), len(codes), "; ".join(fails[:3])))
    return master, codes, rows, fails


def _restore_raw(kw, date, prev, master, codes, rows, fails, memo, at, out=OUT):
    """훑은 일별주가로 그날 raw 를 만든다(stage_raw 와 같은 꼴 + restored). 그날 밤 키움 확정 단면은 덮지 않는다(raw_keep 이 먼저 거른다)."""
    old = read_json(raw_path(date, out)) or {}
    if final_at(date, old.get("at")) and old.get("source", "kiwoom") != "naver" and not old.get("restored"):
        raise SystemExit("그날 밤 키움 확정 단면이 있다(%s) — 복원으로 덮지 않는다" % old.get("at"))
    errs, run = [], [0]

    def safe(what, fn):
        try:
            v = fn()
            run[0] = 0
            return v
        except Exception as e:
            errs.append("%s: %s" % (what, _clean(str(e))[:120]))
            run[0] += 1
            if run[0] >= 5:
                raise SystemExit("키움 조회가 연달아 실패 — " + errs[-1])
            return None

    info_of = lambda c: G.restore_info(master.get(c))                                         # noqa: E731
    day = {}
    for c in codes:
        d = G.day_row(rows.get(c), date)
        if d:
            day[c] = d
    if len(day) < SCAN_MIN:
        raise SystemExit("%s 일별주가가 %d종목뿐 — 거래일이 아니거나 응답이 잘못됐다" % (date, len(day)))
    cands = sorted(({"code": c, "name": master[c].get("name"), "tv": d["tv"], "flu_rt": d["chg"], "stock": True}
                    for c, d in day.items() if (d.get("tv") or 0) >= G.TV_MIN), key=lambda x: -x["tv"])
    daily, hits, excluded = {}, [], []
    for x in cands:
        c, d = x["code"], day[x["code"]]
        daily[c] = [r for r in rows[c] if str(r.get("date")) <= date][:3]
        ok, bad = G.picked(d, dict(info_of(c), code=c))
        if ok:
            hits.append(c)
        elif bad:
            excluded.append({"code": c, "name": x["name"], "why": bad, "hi_chg": d["hi_chg"], "chg": d["chg"], "tv": d["tv"]})
    chg = lambda c: (day.get(c) or {}).get("chg")                                              # noqa: E731

    def once(box, key, what, fn):
        """조회를 여러 날이 나눠 쓴다 — 받은 것만 기억한다(실패는 그날 오류 칸에 남기고 다음 날 다시 묻는다. 검토 2026-12-10:
        실패를 빈 값으로 기억하면 뒤 날들이 오류 줄 없이 테마 · 시총 · 지수를 잃고 확정이 됐다)."""
        if key not in memo[box]:
            v = safe(what, fn)
            if v is None:
                return None
            memo[box][key] = v
        return memo[box][key]

    themes, members, basic = {}, {}, {}
    for c in hits:
        th, mem_of = [], {}
        for t in once("themes", c, "테마 " + c, lambda: kw.pages("ka90001", "/api/dostk/thme", {"qry_tp": "2", "stk_cd": c, "date_tp": "1",
                                                                                           "flu_pl_amt_tp": "3", "stex_tp": "3"}, "thema_grp", max_pages=2)) or []:
            cd = t.get("thema_grp_cd")
            if not cd:
                continue
            got = once("members", cd, "테마 종목 " + cd, lambda: kw.pages("ka90002", "/api/dostk/thme", {"date_tp": "1", "thema_grp_cd": cd,
                                                                                                    "stex_tp": "3"}, "thema_comp_stk", max_pages=3))
            ms = [{"stk_cd": m.get("stk_cd"), "stk_nm": m.get("stk_nm"), "flu_rt": chg(str(m.get("stk_cd") or "").split("_")[0])}
                  for m in got or []]                        # 구성을 못 받은 테마는 동반으로 셀 수 없다(오류 칸에 — 그날 밤 길과 같게)
            v = [m["flu_rt"] for m in ms if m["flu_rt"] is not None]
            mem_of[cd] = ms
            th.append({"thema_grp_cd": cd, "thema_nm": t.get("thema_nm"), "stk_num": len(ms), "flu_rt": round(sum(v) / len(v), 2) if v else None,
                       "rising_stk_num": sum(1 for x in v if x > 0), "fall_stk_num": sum(1 for x in v if x < 0)})
        themes[c] = th
        for t in top_themes(th):
            members[t["thema_grp_cd"]] = mem_of[t["thema_grp_cd"]]
        b = once("basic", c, "기본정보 " + c, lambda: kw.page("ka10001", "/api/dostk/stkinfo", {"stk_cd": c}).body) or {}
        close, cur = day[c].get("close"), G.price(b.get("cur_prc"))
        # 시총 · PER · PBR = 지금 값 × (그날 가격 ÷ 지금 가격) — 두 가격이 같은 주식 수 기준이어야 해서 그날 가격은 오늘 기준 수정주가
        # (ka10081 base_dt = 오늘 — 키움: 권리발생일 뒤 날짜로 물어야 수정된다). 그날 뒤 무상증자 · 분할 권리락이 있으면 실제 종가로
        # 나눈 값은 그 배수만큼 틀린다(검토 2026-12-10). 못 받으면 실제 종가(그 사이 권리락이 없으면 같다 — 오류 칸에 남는다)
        adj = once("adj", c, "일봉(오늘 기준) " + c, lambda: _bars(kw, c, memo["today"]))
        px = next((x[1] for x in adj or [] if x[0] == date and x[1]), None) or close
        k = px / cur if cur and px else None
        sc = lambda key: (round(G.num(b.get(key)) * k, 2) if k is not None and G.num(b.get(key)) is not None else None)   # noqa: E731
        bars = safe("일봉 " + c, lambda: _bars(kw, c, date)) or []       # 그날 기준 — 그날 뒤 권리락을 되돌리지 않아 그날 가격 그대로
        win = sorted((x for x in bars if x[0] <= date), reverse=True)[:250]
        hs, ls = [x[2] for x in win if x[2]], [x[3] for x in win if x[3]]
        basic[c] = dict({key: b.get(key) for key in BASIC_KEYS}, mac=sc("mac"), per=sc("per"), pbr=sc("pbr"),
                        **{"250hgst": max(hs) if hs else None, "250lwst": min(ls) if ls else None})

    def no_limit(c, x):
        """가격제한(±30%)이 없는 날 — 상장 첫날(공모가 60~400%) · 앞선 거래가 없는 날(재상장 · 긴 정지 뒤) · 정리매매. 상한 · 하한으로 세지 않는다."""
        inf = info_of(c)
        return (x.get("prev") is None or str(inf.get("regDay") or "") == date or str(inf.get("orderWarning") or "") == "2"
                or "정리매매" in str(inf.get("state") or "") + str(inf.get("auditInfo") or ""))

    market = {}
    for nm, cd in (("코스피", "001"), ("코스닥", "101")):
        ix = once("index", cd, "업종 일봉 " + cd, lambda: {str(r.get("dt")): G.price(r.get("cur_prc")) for r in
                                                       kw.pages("ka20006", "/api/dostk/chart", {"inds_cd": cd, "base_dt": memo["top"]},
                                                                "inds_dt_pole_qry", max_pages=1) if r.get("dt")}) or {}
        sel = [(c, x) for c, x in day.items() if G.market_of(master.get(c)) == nm and x.get("chg") is not None]
        v = [x["chg"] for _, x in sel]
        lim = [at_limit(x) for c, x in sel if not no_limit(c, x)]
        market[nm] = {"cur_prc": ix.get(date), "flu_rt": round((ix[date] / ix[prev] - 1) * 100, 2) if ix.get(date) and ix.get(prev) else None,
                      "rising": sum(1 for x in v if x > 0), "fall": sum(1 for x in v if x < 0), "stdns": sum(1 for x in v if x == 0),
                      "upl": sum(1 for x in lim if x > 0), "lst": sum(1 for x in lim if x < 0)}
    if fails:
        errs.insert(0, "복원 훑기 — 일별주가 %d종목 실패(%d곳 중): 그 종목은 빠졌을 수 있다(%s)" % (len(fails), len(codes), ", ".join(f.split()[0] for f in fails[:5])))
    stamp = at.isoformat(timespec="seconds")
    raw = {"v": G.VERSION, "date": date, "prev_date": prev, "at": stamp, "calls": kw.calls, "n_master": len(master),
           "cands": cands, "daily": daily, "hits": hits, "excluded": excluded,
           "info": {c: info_of(c) for c in daily}, "names": memo["names"],
           "themes": themes, "members": members, "basic": basic, "market": market, "errors": errs,
           "restored": {"at": stamp, "scanned": len(codes), "failed": len(fails), "traded": len(day), "rule": RESTORE_RULE}}
    write_json(raw_path(date, out), raw)
    log("restore raw %s — 거래대금 300억↑ %d곳 · 선정 %d · 부실 제외 %d · 훑은 %d종목(그날 거래 %d)" %
        (date, len(cands), len(hits), len(excluded), len(codes), len(day)))
    return raw


def raw_keep(date, out=OUT, manual=False):
    """그날 raw 를 다시 훑지 않고 그대로 build 할까 — 그날 READY 뒤 시세로 만든 확정 raw 가 있다(그날 밤 키움 · 네이버 단면이나
    지난 복원 — 기록만 못 썼다: 전원이 build 중에 꺼졌거나 복원이 시간 한도로 build 를 미뤘다). 그날 밤 키움 단면은 순위 · 시장경보 ·
    그날 상태가 든 유일한 것이라 덮지 않는다(검토 2026-12-10). 수동(--date)이면 그날 밤 키움 단면만 지키고 네이버 · 복원 raw 는
    다시 훑어 고친다(네이버 길은 KRX 몫 거래대금이라 종목을 놓친다 — 11-12 코세스)."""
    r = read_json(raw_path(date, out)) or {}
    if not final_at(date, r.get("at")) or not isinstance(r.get("hits"), list):
        return False
    return not manual or (r.get("source", "kiwoom") != "naver" and not r.get("restored"))


def stage_restore(kw, out=OUT, dates=None, tech_py=None, no_news=False, no_dart=False, at=None, soft=RESTORE_SOFT):
    """빠진 날(확정 기록 없는 거래일)을 일별 시세로 다시 만들고, 뉴스를 못 받은 날은 뉴스만 다시 받는다. dates = 그날들만(수동).
    평일인데 거래일이 아닌 날은 closed/ 에 적는다(서버가 다시 묻지 않게 — 지난날이나 장 마감 뒤 오늘만). 그날 확정 raw 가 남은 날은
    훑지 않고 build 만(raw_keep). soft 초가 지나면 새 build 를 시작하지 않는다(남은 날은 다음 차례). 만든 날 목록 — 하루라도 실패하면
    끝에 SystemExit(나머지는 남긴다)."""
    at = at or now()
    t0 = time.monotonic()
    today = at.strftime("%Y%m%d")
    span = (min(dates), max(dates)) if dates else restore_span(at, out)
    if not span:
        log("restore — 일지가 아직 없다(첫 기록 전)")
        return []
    lo, hi = span
    cal = trading_days(kw, min(hi, today))
    if not cal:
        raise SystemExit("거래일 목록(삼성전자 일별주가)이 비었다 — 다음에 다시")
    after_close = (at.hour, at.minute) >= CLOSE_HM
    d = dt.datetime.strptime(lo, "%Y%m%d")
    while d.strftime("%Y%m%d") <= hi:                        # 평일 휴장 — 목록이 그날 앞까지 닿고 그날이 지난날(오늘이면 장 마감 뒤)일 때만
        s = d.strftime("%Y%m%d")                             # (오늘 아침 · 앞날은 일별 행이 아직 없을 뿐 — 검토 2026-12-10: --date 오늘이 휴장으로 적혀 20:20 기록을 막았다)
        if (d.weekday() < 5 and s not in cal and cal[-1] < s and (s < today or (s == today and after_close))
                and not os.path.exists(closed_path(s, out))):
            write_json(closed_path(s, out), {"date": s, "at": at.isoformat(timespec="seconds"), "by": "restore", "last": next((c for c in cal if c < s), None)})
            log("restore — %s 휴장으로 적음" % s)
        d += dt.timedelta(days=1)
    todo = sorted(x for x in cal if lo <= x <= hi and (x in dates if dates else not rec_final(x, out)))
    # 뉴스만 다시 받기 — 뉴스 · 공시를 끄고 돌리면(--no-news · --no-dart) 다시 만든 기록이 있던 근거를 잃고 '다시 받음'만 찍힌다(검토 2026-12-10)
    retry = [] if (dates or no_news or no_dart) else [x for x in news_retry_days(lo, hi, out) if x not in todo and os.path.exists(raw_path(x, out))]
    for x in sorted(set(dates or []) - set(todo)):
        log("restore — %s 는 %s" % (x, "아직 그날 일별 시세가 없다(오늘 장 마감 전 · 앞날)" if x >= today or x > cal[0] else "거래일이 아니다"))
    if not todo and not retry:
        log("restore — 빠진 날 없음(%s~%s)" % (lo, hi))
        return []
    keep = [x for x in todo if raw_keep(x, out, manual=bool(dates))]
    scan = [x for x in todo if x not in keep]
    log("restore — 빠진 날 %s%s%s" % (", ".join(todo) or "없음", (" (그날 확정 raw 로 build 만: " + ", ".join(keep) + ")") if keep else "",
                                    (" · 뉴스 다시 받을 날 " + ", ".join(retry)) if retry else ""))
    fails, made, bad = [], list(keep), set()                 # bad = 못 만든 날(실패 글 수가 아니다 — 훑기 하나가 여러 날을 막는다)
    if scan:
        top, prevs = max(scan), {x: next((c for c in cal if c < x), None) for x in scan}
        low = prevs[min(scan)] or min(scan)
        npg = max(1, -(-sum(1 for c in cal if low <= c <= top) // 20))     # 한 쪽 20거래일 — 그날들과 맨 앞날의 전날까지
        # raw 의 '받은 때' = 훑기를 시작한 때(끝난 때가 아니다 — 23:50 에 시작해 자정을 넘긴 훑기는 그날 밤 값이다: night_at, 검토 2026-12-10)
        scan_at, master = now(), None
        try:
            master, codes, rows, sfails = _scan(kw, top, low, npg)
        except SystemExit as e:                              # 훑기가 실패해도 이미 raw 가 있는 날 · 뉴스 다시 받기는 만든다(그날들은 다음 차례)
            fails.append("훑기(%s): %s" % (", ".join(scan), e))
            bad.update(scan)
        except Exception as e:
            fails.append("훑기(%s): %s" % (", ".join(scan), _clean("%s %s" % (type(e).__name__, e))))
            bad.update(scan)
        memo = {"themes": {}, "members": {}, "basic": {}, "index": {}, "adj": {}, "top": top, "today": today,
                "names": sorted({str(v.get("name") or "") for v in (master or {}).values() if v.get("name")})}
        for x in sorted(scan, reverse=True) if master is not None else []:
            try:
                _restore_raw(kw, x, prevs[x] or x, master, codes, rows, sfails, memo, scan_at, out)
                made.append(x)
            except SystemExit as e:
                fails.append("%s: %s" % (x, e))
                bad.add(x)
            except Exception as e:
                fails.append("%s: %s" % (x, _clean("%s %s" % (type(e).__name__, e))))
                bad.add(x)
    built, left = [], []
    for x in sorted(made, reverse=True) + retry:
        if time.monotonic() - t0 > soft:                     # 남은 날은 raw 가 있어 다음 차례에 build 만(뉴스 다시 받기는 다음에 다시)
            left.append(x)
            continue
        try:
            old = read_json(rec_path(x, out)) or {}
            n_hits = len((read_json(raw_path(x, out)) or {}).get("hits") or [])
            rec = stage_build(x, out, tech_py, no_news, no_dart, news_pages=NEWS_BACK_PAGES, news_budget=min(600, 60 + 20 * n_hits))
            if x in retry:
                rec["news_retry"] = int(old.get("news_retry") or 0) + 1          # 한 번만 다시 — 또 못 받아도 그대로 둔다
                write_json(rec_path(x, out), rec)
            built.append(x)
        except SystemExit as e:
            fails.append("%s build: %s" % (x, e))
            bad.add(x)
        except Exception as e:
            fails.append("%s build: %s" % (x, _clean("%s %s" % (type(e).__name__, e))))
            bad.add(x)
    if left:
        log("restore — %d분이 지나 다음 차례로 미룸: %s" % (soft // 60, ", ".join(left)))
    log("restore — 다시 만든 날 %s%s · 키움 %d번" % (", ".join(built) or "없음", (" · 실패 " + "; ".join(fails)[:300]) if fails else "", kw.calls))
    if fails:
        raise SystemExit("복원 %d일 실패 — %s" % (len(bad), "; ".join(fails)[:300]))
    return built


def main(argv=None):
    ap = argparse.ArgumentParser(description="급등 일지 수집(조회 전용)")
    ap.add_argument("tag", nargs="*", help="서버가 붙이는 이름표(무시)")
    ap.add_argument("--date", default="")
    ap.add_argument("--stage", default="all", choices=("all", "raw", "build", "after", "index", "restore"),
                    help="restore = 빠진 날(확정 기록 없는 거래일)을 일별 시세로 다시 만들고 뉴스 못 받은 날은 뉴스만 다시(--date 면 그날만) → after → index")
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--tech-py", default="")
    ap.add_argument("--no-news", action="store_true")
    ap.add_argument("--no-dart", action="store_true")
    ap.add_argument("--source", default="kiwoom", choices=("kiwoom", "naver", "auto"),
                    help="그날 단면 — kiwoom(기본) · naver(키움 없이) · auto(키움이 실패하면 네이버)")
    ap.add_argument("--status-from", default="", help="네이버 길에서 부실 상태를 빌릴 키움 raw 파일(기본 = 가장 최근 키움 raw)")
    a = ap.parse_args(argv)
    lock = RunLock(a.out)
    if not lock.acquire(wait=LOCK_WAIT, stage=a.stage, date=a.date or now().strftime("%Y%m%d")):
        h = lock.holder()
        log("다른 급등 일지 수집이 돌고 있다(%s%s) — 이번엔 그만둔다(끝나면 다시)" %
            (h.get("stage") or "?", (" · %s 부터 · pid %s" % (str(h.get("at") or "").replace("T", " ")[5:16], h.get("pid"))) if h else ""))
        return LOCKED
    try:
        return _run(a)
    finally:
        lock.release()


LOCKED = 3                    # 다른 수집기가 잠금을 쥐어 아무것도 안 하고 끝남(서버는 실패로 치지 않는다)
LOCK_WAIT = 10.0              # 잠금을 기다리는 초(서버가 잠깐 들여다보는 동안이면 곧 풀린다)


def _run(a):
    today = now().strftime("%Y%m%d")
    date = a.date or today
    t0, fails, state = time.time(), [], {"raw": None, "after_errs": None}

    def step(name, fn):
        """한 단계가 실패해도 다음 단계(특히 index)는 돈다 — 실패는 모아 끝에 코드 1."""
        try:
            return fn()
        except SystemExit as e:
            fails.append("%s: %s" % (name, e))
        except Exception as e:
            fails.append("%s: %s" % (name, _clean("%s %s" % (type(e).__name__, e))))
        log("실패 — " + fails[-1])
        return None

    kw = None
    if a.stage in ("all", "raw", "after", "restore") and not (a.source == "naver" and a.stage not in ("after", "restore")):
        kw = step("키움 연결", KW)
    if a.stage == "restore" and kw is not None:
        step("restore", lambda: stage_restore(kw, a.out, [a.date] if a.date else None, a.tech_py or None, a.no_news, a.no_dart))
    if a.stage in ("all", "raw"):
        n0 = len(fails)
        if a.source in ("kiwoom", "auto") and kw is not None:
            state["raw"] = step("raw", lambda: stage_raw(kw, date, a.out))
        kfail = fails[n0:] or (["키움 연결 실패"] if a.source == "auto" and kw is None else [])
        if a.source == "naver" or (a.source == "auto" and state["raw"] is None and kfail and not os.path.exists(closed_path(date, a.out))):
            res = step("raw(네이버)", lambda: stage_raw_naver(NV(), date, a.out, a.status_from or None))
            if res is not None and kfail:                     # 키움이 실패했지만 네이버로 그날 단면을 남겼다 — 실패로 치지 않고 기록에 적는다
                res.setdefault("errors", []).insert(0, "키움 단면 실패 — 네이버로 만들었다: " + "; ".join(kfail)[:200])
                write_json(raw_path(date, a.out), res)
                del fails[n0:n0 + len(kfail)]
            state["raw"] = res
    if a.stage == "build" or (a.stage == "all" and state["raw"] is not None):
        step("build", lambda: stage_build(date, a.out, a.tech_py or None, a.no_news, a.no_dart))
    if a.stage in ("after", "restore") or (a.stage == "all" and a.source != "naver"):     # 그 뒤 수익률은 키움 일봉 — 네이버 길(키움 없이)에선 건너뛴다
        res = step("after", lambda: stage_after(kw, today, a.out, a.no_dart))
        state["after_errs"] = res[1] if res else None
    if a.stage in ("all", "build", "after", "index", "restore"):
        step("index", lambda: stage_index(a.out, state["after_errs"]))
    log("끝 %.0f초%s" % (time.time() - t0, (" · 실패 %d" % len(fails)) if fails else ""))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
