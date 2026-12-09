"""실적발표추적 수집 — DART 공시 목록 · 원문(잠정실적 · 결산실적공시 예고 · IR 개최 안내) · 네이버 컨센서스 기록 · 주가
→ .cache/실적발표/result.json (EXHIBIT 13, 2026-11-04).

    python 도구/실적발표_수집.py [--stage all|cons|list|docs|build] [--seasons N] [--max-docs N] [--out DIR]

- cons  : 네이버 분기 컨센서스를 유니버스(종목.txt) · 발표 예정 · 관심 종목마다 받아 .cache/consensus/{코드}_quarter_기록.json 에 남긴다
          (재무.fetch_consensus — 값이 바뀔 때만 이력에 한 줄). 네이버는 지난 기대치를 돌려주지 않아 '발표 전 예상치'는 이 기록뿐이다 —
          서버가 날마다 07:00(KIND 공시 시작) 전에 부른다. 컨센서스가 없던 회사는 7일에 한 번만 다시 묻는다.
- list  : 공시 목록 캐시(.cache/공시목록/I_*.jsonl — 저평가 밤 갱신이 06:30 께 채운다) + 그 뒤 오늘까지 DART list.json(거래소공시 I)
          → recent.json(받은 줄 120일 보관). 이 도구는 공시목록 캐시에 쓰지 않는다(다른 도구 몫).
- docs  : 이번 시즌(가장 최근에 끝난 분기 — --seasons 로 앞 시즌도) 잠정실적 · 최근 60일 결산실적공시 예고 · 최근 21일 IR 개최 안내 원문
          → doc/{접수번호}.json (읽은 결과만, 실적발표.PARSE_V). 받지 못한 것은 다음에 다시.
- build : 원문 읽은 것 + 컨센서스 기록 + 주가(네이버 일봉 하루 캐시 — 재무.fetch_prices) + 시장 지수 → result.json
- all   : list → docs → build (cons 는 따로)

규칙 · 문턱 · 공시 읽기는 실적발표.py(순수). DART 키는 설정.py(.env) — 출력 · 로그 · 파일에 남기지 않는다(오류 글에서도 지운다).
"""
from __future__ import annotations

import argparse
import datetime as dt
import io
import json
import os
import re
import sys
import tempfile
import time
import zipfile

import requests

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
import 재무 as F  # noqa: E402
import 실적발표 as AN  # noqa: E402

CACHE = os.path.join(BASE, ".cache")
OUT = os.environ.get("ORBIT_ANN_DIR") or os.path.join(CACHE, "실적발표")
LIST_DIR = os.path.join(CACHE, "공시목록")
IDX_DIR = os.path.join(CACHE, "price_idx")
CONS_DIR = os.path.join(CACHE, "consensus")
DART_LIST = "https://opendart.fss.or.kr/api/list.json"
DART_DOC = "https://opendart.fss.or.kr/api/document.xml"
KEEP = ("rcept_no", "rcept_dt", "corp_code", "corp_name", "stock_code", "corp_cls", "report_nm")
NOTICE_DAYS = 60              # 결산실적공시 예고 — 이만큼 지난 접수까지 읽는다
IR_DAYS = 21                  # IR 개최 안내 — 보통 1~2주 전에 낸다
LIVE_MAX_DAYS = 10            # 공시목록 캐시가 묵었을 때 DART 에서 직접 받는 최대 날수
RECENT_KEEP = 120             # recent.json 보관 날수
CONS_RECHECK = 7              # 컨센서스가 없던 회사를 다시 묻는 간격(일)
MKT = {"Y": "코스피", "K": "코스닥", "N": "코넥스"}


def log(*a):
    print(" ".join(str(x) for x in a), flush=True)


def scrub(msg):
    s = str(msg)
    k = getattr(F, "API_KEY", None) or ""
    return s.replace(k, "***") if k else s


def write_json(path, obj, indent=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=indent)
    os.replace(tmp, path)


def read_json(path, default=None):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


def ymd(d):
    return d.strftime("%Y%m%d")


def pday(s):
    return dt.date(int(s[:4]), int(s[4:6]), int(s[6:8]))


def universe():
    """종목.txt — 시총 큰 순 6자리 코드 → {code: 순위}."""
    out = {}
    try:
        with open(os.path.join(BASE, "종목.txt"), "r", encoding="utf-8") as fh:
            for ln in fh:
                m = re.match(r"\s*([0-9][0-9A-Z]{5})\b", ln)          # 글자 든 코드(0126Z0)도 — 서버가 종목.txt 를 읽는 꼴과 같게
                if m and m.group(1) not in out:
                    out[m.group(1)] = len(out) + 1
    except OSError:
        pass
    return out


def watch_codes():
    """관심 장부 · 매매 일지(아직 남은 보유) · 이 탭의 별표 → 종목코드 집합(실적발표.watch_codes)."""
    return set(AN.watch_codes(BASE))


# ---------------------------------------------------------------- list
def _relevant(nm):
    return AN.is_prelim(nm) or AN.is_notice(nm) or AN.is_ir(nm)


def cached_rows(lo, hi):
    """공시목록 캐시에서 [lo, hi] 날의 관련 공시 줄 + 가장 최근 분기 파일의 마지막 날."""
    out, last = [], None
    for y in range(int(lo[:4]), int(hi[:4]) + 1):
        for q in range(1, 5):
            qa = "%d%02d01" % (y, 3 * q - 2)
            qb = "%d%02d31" % (y, 3 * q)
            if qb < lo or qa > hi:
                continue
            p = os.path.join(LIST_DIR, "I_%dQ%d.jsonl" % (y, q))
            try:
                with open(p, "r", encoding="utf-8") as fh:
                    mx = None
                    for ln in fh:
                        try:
                            r = json.loads(ln)
                        except ValueError:
                            continue
                        d = r.get("rcept_dt") or ""
                        mx = d if mx is None or d > mx else mx
                        if lo <= d <= hi and _relevant(r.get("report_nm")):
                            out.append({k: (r.get(k) or "").strip() for k in KEEP})
                    if mx and (last is None or mx > last):
                        last = mx
            except OSError:
                continue
    return out, last


def live_rows(bgn, end):
    """DART list.json 거래소공시(I) [bgn, end] 전부 → 관련 줄. 실패하면 예외(키는 지운 글)."""
    rows, page = [], 1
    while True:
        try:
            r = requests.get(DART_LIST, timeout=30, params={"crtfc_key": F.API_KEY, "bgn_de": bgn, "end_de": end, "pblntf_ty": "I",
                                                            "page_no": page, "page_count": 100})
            js = r.json()
        except Exception as e:
            raise RuntimeError(scrub("DART 목록 %s~%s %d쪽: %s: %s" % (bgn, end, page, type(e).__name__, e)))
        st = js.get("status")
        if st == "013":
            break
        if st != "000":
            raise RuntimeError("DART 목록 status %s %s" % (st, scrub(js.get("message") or "")))
        for x in js.get("list") or []:
            if _relevant(x.get("report_nm")):
                rows.append({k: (x.get(k) or "").strip() for k in KEEP})
        if page >= int(js.get("total_page") or 1):
            break
        page += 1
        time.sleep(0.3)
    return rows


def stage_list(today, season):
    """→ (관련 공시 줄 전부, 알림 글 목록). 시즌 창 · 작년 같은 창 · 최근 예고/IR 창을 덮는다."""
    errs = []
    end = AN.key_end(season)
    lo = min(end + dt.timedelta(days=1) - dt.timedelta(days=366), today - dt.timedelta(days=NOTICE_DAYS))
    rows, last = cached_rows(ymd(lo), ymd(today))
    rec = read_json(os.path.join(OUT, "recent.json"), {}) or {}
    have = {r["rcept_no"]: r for r in rec.get("rows") or []}
    bgn = max(pday(last) if last else today - dt.timedelta(days=LIVE_MAX_DAYS), today - dt.timedelta(days=LIVE_MAX_DAYS))
    try:
        live = live_rows(ymd(bgn), ymd(today))
        for r in live:
            have[r["rcept_no"]] = r
        log("목록: 캐시 %d줄(마지막 %s) + DART %s~%s %d줄" % (len(rows), last, ymd(bgn), ymd(today), len(live)))
    except RuntimeError as e:
        errs.append(str(e))
        log("목록 실패:", e)
    keep_from = ymd(today - dt.timedelta(days=RECENT_KEEP))
    kept = [r for r in have.values() if r.get("rcept_dt", "") >= keep_from]
    write_json(os.path.join(OUT, "recent.json"), {"at": dt.datetime.now().isoformat(timespec="seconds"), "rows": kept})
    allr = {r["rcept_no"]: r for r in rows}
    for r in kept:
        allr[r["rcept_no"]] = r
    return sorted(allr.values(), key=lambda r: (r["rcept_dt"], r["rcept_no"])), errs


# ---------------------------------------------------------------- docs
def doc_path(rc):
    return os.path.join(OUT, "doc", rc + ".json")


def fetch_doc(rc):
    try:
        r = requests.get(DART_DOC, params={"crtfc_key": F.API_KEY, "rcept_no": rc}, timeout=60)
    except Exception as e:
        raise RuntimeError(scrub("%s: %s" % (type(e).__name__, e)))
    if r.content[:2] != b"PK":
        head = r.content[:300].decode("utf-8", "replace")
        m = re.search(r'"?status"?\s*[:>]\s*"?(\d{3})', head)
        raise RuntimeError("원문 아님(status %s)" % (m.group(1) if m else "?"))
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
    return text


def kind_of(nm):
    return "prelim" if AN.is_prelim(nm) else "notice" if AN.is_notice(nm) else "ir" if AN.is_ir(nm) else None


def doc_targets(rows, today, seasons):
    wins = [(AN.key_end(s) + dt.timedelta(days=1), AN.key_end(s) + dt.timedelta(days=AN.SEASON_DAYS)) for s in seasons]
    n_lo, i_lo = ymd(today - dt.timedelta(days=NOTICE_DAYS)), ymd(today - dt.timedelta(days=IR_DAYS))
    out = []
    for r in rows:
        if not AN.CODE_RE.fullmatch(r.get("stock_code") or ""):
            continue
        k, d = kind_of(r["report_nm"]), r["rcept_dt"]
        if k == "prelim" and any(ymd(a) <= d <= ymd(b) for a, b in wins):
            out.append((k, r))
        elif k == "notice" and d >= n_lo:
            out.append((k, r))
        elif k == "ir" and d >= i_lo:
            out.append((k, r))
    return out


def stage_docs(rows, today, seasons, max_docs):
    errs, n_new, n_skip = [], 0, 0
    for k, r in doc_targets(rows, today, seasons):
        p = doc_path(r["rcept_no"])
        old = read_json(p)
        if old and old.get("v") == AN.DOC_V[k]:
            n_skip += 1
            continue
        if n_new >= max_docs:
            errs.append("원문 %d건 한도 — 나머지는 다음에" % max_docs)
            break
        try:
            doc = fetch_doc(r["rcept_no"])
        except RuntimeError as e:
            msg = str(e)
            errs.append("%s %s %s: %s" % (r["rcept_dt"], r["corp_name"], r["report_nm"][:30], msg))
            if "status 020" in msg:                     # 하루 한도 — 더 부르지 않는다
                break
            time.sleep(0.3)
            continue
        parsed = AN.parse_prelim(doc) if k == "prelim" else AN.parse_notice(doc) if k == "notice" else AN.parse_ir(doc)
        rec = {"v": AN.DOC_V[k], "kind": k, "rcept_no": r["rcept_no"], "rcept_dt": r["rcept_dt"], "code": r["stock_code"],
               "corp_code": r["corp_code"], "name": r["corp_name"], "cls": r["corp_cls"], "report_nm": r["report_nm"],
               "p": parsed, "at": dt.datetime.now().isoformat(timespec="seconds")}
        if parsed.get("why"):
            rec["raw"] = doc[:200000]        # 못 읽은 원문은 남긴다 — 읽기 판을 고친 뒤 다시 받지 않고 맞춰 볼 수 있게
        write_json(p, rec)
        n_new += 1
        time.sleep(0.25)
    log("원문: 새로 %d건 · 있던 것 %d건 · 못 받음 %d건" % (n_new, n_skip, len(errs)))
    return errs


def load_docs():
    out = []
    d0 = os.path.join(OUT, "doc")
    try:
        names = os.listdir(d0)
    except OSError:
        return out
    for f in names:
        if f.endswith(".json"):
            x = read_json(os.path.join(d0, f))
            if x and x.get("v") == AN.DOC_V.get(x.get("kind")):
                x.pop("raw", None)
                out.append(x)
    return out


# ---------------------------------------------------------------- 주가
def _final_ok_fn(path, today):
    """그날 종가가 굳었나 — 오늘 봉은 캐시를 FINAL_AT 뒤에 받았을 때만."""
    try:
        mt = dt.datetime.fromtimestamp(os.path.getmtime(path))
    except OSError:
        mt = None
    fin = dt.datetime.combine(today, dt.time(*F.FINAL_AT))
    t = ymd(today)
    return lambda d: d < t or (d == t and mt is not None and mt >= fin)


def idx_prices(sym):
    """네이버 지수 일봉 종가 {YYYYMMDD: 종가} — 서버 _idx_prices 와 같은 파일(.cache/price_idx/{sym}.json)."""
    p = os.path.join(IDX_DIR, sym + ".json")
    if os.path.exists(p) and F._cache_ok(p, 86400):
        d = read_json(p)
        if d:
            return d
    try:
        r = requests.get(F.NAVER, timeout=30, headers={"User-Agent": "Mozilla/5.0"},
                         params={"symbol": sym, "requestType": "1", "startTime": "20100101", "endTime": ymd(dt.date.today()), "timeframe": "day"})
        r.raise_for_status()
        rows = json.loads(r.text.replace("'", '"'))
        d = {str(x[0]).strip(): float(x[4]) for x in rows[1:] if x and len(x) >= 5 and re.fullmatch(r"\d{8}", str(x[0]).strip()) and x[4]}
        if len(d) > 100:
            write_json(p, d)
            return d
        log("지수 %s 받기: 줄이 %d개뿐 — 받아 둔 파일을 쓴다" % (sym, len(d)))
    except Exception as e:
        log("지수 %s 받기 실패: %s — 받아 둔 파일을 쓴다" % (sym, type(e).__name__))
    d = read_json(p, {}) or {}
    try:                                     # 받아 둔 파일의, 쓸 때 아직 굳지 않았던 봉(장중 · 20:10 전)은 뺀다
        cut = ymd(F.last_final(dt.datetime.fromtimestamp(os.path.getmtime(p))).date())
        d = {k: v for k, v in d.items() if k <= cut}
    except OSError:
        pass
    return d


# ---------------------------------------------------------------- cons
def stage_cons(extra=()):
    st_p = os.path.join(OUT, "cons_state.json")
    st = read_json(st_p, {}) or {}
    uni = universe()
    codes = list(uni) + [c for c in extra if c not in uni]
    now = dt.datetime.now()
    t0, n_call, n_has, n_skip, n_ok = time.time(), 0, 0, 0, 0
    for i, c in enumerate(codes):
        s = st.get(c) or {}
        if s.get("has") is False and s.get("at") and (now - dt.datetime.fromisoformat(s["at"])).days < CONS_RECHECK and c not in extra:
            n_skip += 1
            continue
        cp = os.path.join(CONS_DIR, "%s_quarter.json" % c)
        fresh = os.path.exists(cp) and time.time() - os.path.getmtime(cp) < 21600
        try:
            d = F.fetch_consensus(c, "quarter")
        except Exception as e:
            log("컨센서스 %s: %s" % (c, type(e).__name__))
            continue
        n_ok += bool(d.get("cols"))
        ck = [x["key"] for x in d.get("cols") or [] if x.get("consensus") and x.get("key")]
        rws = d.get("rows") or {}
        has = any((rws.get(r) or {}).get(k) is not None for k in ck for r in ("영업이익", "매출액"))    # 칸만 있고 값이 빈 회사 = 예상치 없음
        if d.get("cols"):
            st[c] = {"at": now.isoformat(timespec="seconds"), "has": has}
        n_has += has
        if not fresh:
            n_call += 1
            time.sleep(0.12)
        if i % 200 == 199:
            log("컨센서스 %d/%d · 부름 %d · 있음 %d · %.0f초" % (i + 1, len(codes), n_call, n_has, time.time() - t0))
    # 이번 실행 요약 — 서버는 '오늘 끝났나'를 파일 시각이 아니라 이것(받은 곳 수)으로 본다(다 실패한 날을 끝난 날로 치지 않게)
    st["_run"] = {"at": now.isoformat(timespec="seconds"), "codes": len(codes), "ok": n_ok, "calls": n_call, "skip": n_skip}
    write_json(st_p, st)
    log("컨센서스 끝: %d곳 · 받음 %d · 부름 %d · 예상치 있음 %d · 건너뜀 %d · %.0f초" % (len(codes), n_ok, n_call, n_has, n_skip, time.time() - t0))


def cons_now(code, key):
    """지금 걸린 그 분기 예상치(캐시 파일만 — 네트워크 없음) {영업이익, 매출액, 당기순이익} | None, 그리고 그 캐시의 지난 실적 칸."""
    d = read_json(os.path.join(CONS_DIR, "%s_quarter.json" % code)) or {}
    rows = d.get("rows") or {}
    cols = {c.get("key"): c for c in d.get("cols") or []}
    est = None
    if key in cols and cols[key].get("consensus"):
        est = {k: (rows.get(k) or {}).get(key) for k in ("영업이익", "매출액", "당기순이익")}
        if all(v is None for v in est.values()):
            est = None
    return est, rows, cols


# ---------------------------------------------------------------- build
def _vals(d):
    """원문 지표 → 짧은 이름 {rev, op, ni, oni}(당해 실적) · base(전년동기) · prev(전기)."""
    m = {"rev": "매출액", "op": "영업이익", "ni": "당기순이익", "oni": "지배순이익"}
    cur = {k: (d.get(v) or {}).get("cur") for k, v in m.items()}
    base = {k: (d.get(v) or {}).get("base") for k, v in m.items()}
    prev = {k: (d.get(v) or {}).get("prev") for k, v in m.items()}
    return cur, base, prev


def _pct(c, b):
    return None if c is None or b is None or b <= 0 or c <= 0 else round((c / b - 1) * 100, 1)


def build_rows(docs, rows_list, today, season):
    """잠정실적 원문 → 회사 · 분기마다 한 줄(판정 · 반응 · 꼬리표)."""
    names = {r["stock_code"]: (r["corp_name"], r["corp_cls"]) for r in rows_list if r.get("stock_code")}
    uni = universe()
    groups = {}
    for x in docs:
        if x.get("kind") != "prelim":
            continue
        p = x.get("p") or {}
        if p.get("months") in AN.MONTHLY:                     # 월 매출 공시 — 같은 분기 키의 분기 실적과 섞으면 발표일 · 숫자가 틀린다
            continue
        key = p.get("key")
        if not key:                                           # 기간을 못 읽음 — 접수일로 시즌을 짐작
            d0 = pday(x["rcept_dt"])
            key = AN.season_key(d0)
        basis = "연결" if "연결" in (x.get("report_nm") or "") else "별도"
        groups.setdefault((x["code"], key, p.get("months") or 3), {}).setdefault(basis, []).append((x["rcept_dt"], x["rcept_no"], x["report_nm"], p))
    idx = {"Y": idx_prices("KOSPI"), "K": idx_prices("KOSDAQ")}
    by_rc = {x.get("rcept_no"): x for x in docs}
    t = ymd(today)
    out = []
    for (code, key, _mo), by in groups.items():
        basis = "연결" if "연결" in by else "별도"
        mv = AN.merge_versions(by[basis])
        allv = sorted((v for vs in by.values() for v in vs), key=lambda v: (v[0], v[1]))
        first = ([v for v in allv if not AN.is_amend(v[2])] or allv)[0]          # 처음 낸 공시(어느 기준이든)
        opv = next((v for v in allv if (((v[3] or {}).get("vals") or {}).get("영업이익") or {}).get("cur") is not None), None)
        # 반응 · 예상치 기준일 = 영업이익이 처음 나온 공시 — 매출만 먼저 내고 몇 주 뒤 정정으로 이익을 내는 회사(서울반도체 · 서울바이오시스)는
        # 첫 공시 날 주가에 이익 판정을 붙이면 안 된다(검토 2026-11-04). 영업이익이 끝내 없으면 첫 공시
        ev = opv if opv is not None and (opv[0], opv[1]) > (first[0], first[1]) else first
        mv["d"], mv["rcept"] = ev[0], ev[1]
        nm, cls = names.get(code, (None, None))
        doc0 = by_rc.get(mv["rcept"]) or {}
        nm = nm or doc0.get("name") or code
        cls = cls or doc0.get("cls") or ""
        cur, base, prev = _vals(mv["vals"])
        row = {"code": code, "name": nm, "mkt": MKT.get(cls, "기타"), "cls": cls, "d": mv["d"], "rc": mv["rcept"], "am": mv["amends"],
               "key": key, "season": AN.season_of(key), "basis": basis, "unit": mv.get("unit"), "chk": mv.get("check"), "v": cur, "b": base, "p": prev,
               "yy": {k: _pct(cur.get(k), base.get(k)) for k in ("rev", "op", "ni")}, "rank": uni.get(code),
               "months": mv.get("months")}
        if key[4:6] not in ("03", "06", "09", "12"):
            row["fq"] = int(key[4:6])                          # 결산월이 달력과 다른 회사 — 분기 말 달
        if mv.get("months") and mv["months"] != 3:
            row["note"] = "실적 기간 %d개월 — 분기 예상치와 대조하지 않는다" % mv["months"]
        if cur.get("op") is None and cur.get("rev") is not None:
            row["rev_only"] = True                             # 매출만 미리 알린 공시
        if first[0] != ev[0]:
            row["d0"] = first[0]                               # 첫 공시(매출만 등) — 반응 · 예상치는 d(영업이익이 나온 공시) 기준
        row["docs"] = [[v[0], v[1], ("정정" if AN.is_amend(v[2]) else "원 공시") + (" · 연결" if "연결" in v[2] else " · 별도")] for v in allv]
        cons = AN.pick_consensus(F.consensus_history(code, "quarter"), key, mv["d"]) if mv.get("months") in (3, None) else None
        row["cons"] = None
        if cons:
            row["cons"] = {"op": cons.get("영업이익"), "rev": cons.get("매출액"), "ni": cons.get("당기순이익"), "at": cons.get("at"),
                           "at_t": cons.get("at_t"), "seen": cons.get("seen"), "age": cons.get("age"), "stale": cons.get("stale")}
            j, g, why = AN.judge(cur.get("op"), cons.get("영업이익"), cur.get("rev"), cons.get("매출액"))
            gr, gn = AN.gap_pct(cur.get("rev"), cons.get("매출액")), AN.gap_pct(cur.get("ni"), cons.get("당기순이익"))
            row.update(j=j, jw=why, g={"op": g, "rev": None if gr is None else round(gr, 1), "ni": None if gn is None else round(gn, 1)})
        else:
            row.update(j=None, jw=None, g=None)
        yc, yp = AN.yoy_class(cur.get("op"), base.get("op"))
        row["yc"] = yc
        tn, tb = AN.tone(row["j"], None if row["cons"] else yc)
        row.update(tn=tn, tb=tb)
        # 주가 반응 — 모든 시즌(주가 캐시는 종목마다 하루 한 번 받는다 — 앞 시즌 줄이 '기다림'으로 남지 않게)
        px = F.fetch_prices(code) or {}
        pp = os.path.join(F.PRICE_DIR, code + ".json")
        re_ = AN.reaction(px, idx.get(cls) or {}, mv["d"], _final_ok_fn(pp, today))
        row["re"] = re_
        row["fl"] = AN.flag(tn, (re_ or {}).get("x")) if re_ and not re_.get("prov") else None
        row["fl_prov"] = AN.flag(tn, (re_ or {}).get("x")) if re_ and re_.get("prov") else None
        if mv["d"] == t:
            row["today"] = True
        out.append(row)
    out.sort(key=lambda r: (-int(r["d"]), r.get("rank") or 99999))       # 최근 발표 먼저, 같은 날은 시총 큰 곳 먼저
    return out


def build_upcoming(docs, rows_list, rows, today, season):
    """발표 예정 — 아직 이번 시즌 잠정실적이 없는 회사: 결산실적공시 예고(정확한 날) > IR(실적 설명) > 작년 이맘때(추정).
    작년 창에서 잠정실적을 세 번 넘게 낸 회사는 월 매출 공시를 같이 내는 곳이라(목록에는 기간이 없다) 추정하지 않는다."""
    done = {r["code"] for r in rows if r.get("season", r["key"]) == season}
    uni = universe()
    t = ymd(today)
    wk = ymd(today - dt.timedelta(days=7))
    notice, ir, est = {}, {}, {}
    for x in docs:
        code, p = x.get("code"), x.get("p") or {}
        if code in done or not p.get("date"):
            continue
        d = p["date"].replace("-", "")
        base = {"name": x.get("name"), "cls": x.get("cls"), "rc": x["rcept_no"]}
        if x.get("kind") == "notice" and p.get("key") in (season, None):
            if code not in notice or x["rcept_no"] > notice[code]["rc"]:          # 예고를 다시 냈으면(날 바뀜) 마지막 것
                notice[code] = dict(base, d=d)
        elif x.get("kind") == "ir" and p.get("earn") and p.get("key") in (season, None) and d >= wk:
            if code not in ir or d < ir[code]["d"]:                                # 실적 설명 IR 가운데 가장 이른 것
                ir[code] = dict(base, d=d, ir_t=p.get("time"), ir_m=p.get("method"), ir_p=p.get("purpose"))
    # 작년 이맘때 — 작년 같은 분기 시즌 창의 첫 잠정실적(정정 · 자회사 뺌) + 364일(같은 요일)
    end = AN.key_end(season)
    ly_end = end.replace(year=end.year - 1)
    ly_lo, ly_hi = ymd(ly_end + dt.timedelta(days=1)), ymd(ly_end + dt.timedelta(days=AN.SEASON_DAYS))
    n_ly = {}
    for r in rows_list:
        c = r.get("stock_code") or ""
        if ly_lo <= r["rcept_dt"] <= ly_hi and AN.is_prelim(r["report_nm"]) and not AN.is_amend(r["report_nm"]) and AN.CODE_RE.fullmatch(c):
            n_ly[c] = n_ly.get(c, 0) + 1
            if c not in est or r["rcept_dt"] < est[c]["ly"]:
                est[c] = {"name": r["corp_name"], "cls": r["corp_cls"], "ly": r["rcept_dt"]}
    est = {c: e for c, e in est.items() if n_ly.get(c, 0) <= 2}
    up = {}
    for c in set(notice) | set(ir) | set(est):
        if c in done:
            continue
        if c in notice:
            u = dict(notice[c], src="예고")
            if c in ir:
                u.update(ir_d=ir[c]["d"], ir_t=ir[c].get("ir_t"))
        elif c in ir:
            u = dict(ir[c], src="IR")
        else:
            e = est[c]
            u = {"name": e["name"], "cls": e["cls"], "d": ymd(AN.same_weekday_next_year(pday(e["ly"]))), "src": "추정"}
        if c in est:
            u["ly"] = est[c]["ly"]
        up[c] = dict(u, code=c)
    out = []
    for c, u in up.items():
        u["mkt"] = MKT.get(u.get("cls") or "", "기타")
        u["rank"] = uni.get(c)
        est, crow, cols = cons_now(c, season)
        u["cons"] = {"op": est.get("영업이익"), "rev": est.get("매출액")} if est else None
        lyk = "%d%s" % (int(season[:4]) - 1, season[4:])
        if lyk in cols and not cols[lyk].get("consensus"):
            u["ly_op"] = (crow.get("영업이익") or {}).get(lyk)
        u["late"] = u["d"] < t
        out.append(u)
    out.sort(key=lambda u: (u["d"], u.get("rank") or 99999))
    return out


def stage_build(rows_list, today, season, errs):
    docs = load_docs()
    rows = build_rows(docs, rows_list, today, season)
    up = build_upcoming(docs, rows_list, rows, today, season)
    seasons = {season: 0}                    # 이번 시즌은 발표가 아직 없어도 칩에 둔다(시즌 첫날 앞 시즌으로 건너갈 길이 사라지지 않게)
    for r in rows:
        seasons[r["season"]] = seasons.get(r["season"], 0) + 1
    cur = [r for r in rows if r["season"] == season]
    n_doc = {k: sum(1 for x in docs if x.get("kind") == k) for k in ("prelim", "notice", "ir")}
    n_doc["monthly"] = sum(1 for x in docs if x.get("kind") == "prelim" and (x.get("p") or {}).get("months") in AN.MONTHLY)
    n_doc.update({k + "_bad": sum(1 for x in docs if x.get("kind") == k and (x.get("p") or {}).get("why")) for k in ("notice", "ir")})
    bad = [{"code": x["code"], "name": x.get("name"), "d": x["rcept_dt"], "rc": x["rcept_no"], "why": (x.get("p") or {}).get("why")}
           for x in docs if x.get("kind") == "prelim" and (x.get("p") or {}).get("why")
           and AN.season_of((x.get("p") or {}).get("key") or season) == season]
    res = {"v": AN.VERSION, "parse_v": AN.PARSE_V, "made": dt.datetime.now().isoformat(timespec="seconds"), "today": ymd(today),
           "season": season, "season_label": AN.qlabel(season), "season_end": AN.key_end(season).isoformat(),
           "seasons": [{"key": k, "label": AN.qlabel(k), "n": n} for k, n in sorted(seasons.items(), reverse=True)],
           "rows": rows, "upcoming": up, "stats": AN.summarize(cur), "docs": n_doc, "unread": bad[:40],
           "errors": [scrub(e) for e in errs][:30],
           "rules": {"surprise": AN.SURPRISE, "miss": AN.MISS, "shock": AN.SHOCK, "small_base": AN.SMALL_BASE, "small_margin": AN.SMALL_MARGIN,
                     "rev_sane": AN.REV_SANE,
                     "yoy_up": AN.YOY_UP, "yoy_dn": AN.YOY_DN, "flag": AN.REACT_FLAG, "cons_cut": AN.CONS_CUT, "stale": AN.CONS_STALE,
                     "season_days": AN.SEASON_DAYS}}
    write_json(os.path.join(OUT, "result.json"), res)
    log("만듦: 시즌 %s · 발표 %d곳(판정 %d) · 예정 %d곳 · 줄 전체 %d" % (season, len(cur), sum(1 for r in cur if r.get("j")), len(up), len(rows)))
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", default="all", choices=("all", "cons", "list", "docs", "build"))
    ap.add_argument("--seasons", type=int, default=1, help="원문을 읽을 시즌 수(이번 시즌부터 앞으로)")
    ap.add_argument("--max-docs", type=int, default=1500)
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    global OUT
    if a.out:
        OUT = a.out
    os.makedirs(OUT, exist_ok=True)
    today = dt.date.today()
    season = AN.season_key(today)
    seasons = [season] + [AN.prev_key(season, i) for i in range(1, max(1, a.seasons))]
    t0 = time.time()
    log("== 실적발표 %s · 시즌 %s · %s" % (a.stage, season, dt.datetime.now().strftime("%Y-%m-%d %H:%M")))
    if a.stage == "cons":
        prev = read_json(os.path.join(OUT, "result.json"), {}) or {}
        extra = [u["code"] for u in prev.get("upcoming") or [] if u.get("code")] + sorted(watch_codes())
        stage_cons(extra)
        log("끝 %.0f초" % (time.time() - t0))
        return 0
    rows_list, errs = stage_list(today, season)
    if a.stage == "list":
        return 0
    if a.stage in ("all", "docs"):
        errs += stage_docs(rows_list, today, seasons, a.max_docs)
    if a.stage in ("all", "build"):
        stage_build(rows_list, today, season, errs)
    log("끝 %.0f초" % (time.time() - t0))
    return 0


if __name__ == "__main__":
    sys.exit(main())
