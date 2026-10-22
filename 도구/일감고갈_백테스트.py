# -*- coding: utf-8 -*-
"""
일감 고갈 경보가 과거에 맞았나 (2026-10-23)

규칙 — 결과를 보기 전에 정했다(2026-10-23):
  경보 = 일감 줄(산업.blog_row — 일감 하위탭 표 · 고갈 경보가 쓰는 바로 그 함수)의 '잔고 1년 증가율 − 매출(4분기, 같은 구조) 증가율'이
         산업.LAG_GAP(−15%p) 이하. 문턱은 일감 하위탭 '둔화가 먼저'와 같다(새로 고르지 않았다). 20섹터 전부.
  주 지표 = 공시 분기(달력)마다 섹터 중립 12개월 수익률의 중앙값 차이 — '같이 감'(−15 < 차이 < +15) − '고갈'(≤ −15).
         분기마다 두 무리 모두 5줄 이상인 분기만, 분기 평균, Newey-West(지연 3 — 12개월 창이 네 분기 겹친다) 90% 구간.
  판정 = '검증 통과' ⇔ 회사 단위 부트스트랩 90% 아래끝 > 0 그리고 2016~2019 · 2020~ 평균 둘 다 > 0. 아니면 '약한 근거'.
         (같은 회사가 여러 분기 반복돼 분기 NW 구간만으로는 좁게 나온다 — 2026-10-23 재현 점검이 짚었다)
         분기가 6개 안 되면 '약한 근거'. 부트스트랩은 1만 번(seed 7), 옆에 2천 번 × seed 1~5 의 아래끝 범위를 같이 적어
         그 범위가 0 을 걸치면 '경계선'이라고 붙인다(판정 글자는 그대로).

검토 뒤 고친 것(2026-10-23, 첫 판 숫자를 본 뒤 — 바뀐 숫자는 README 에 둘 다 적었다):
  · 잔고 거름 — 첫 판은 .cache/수주 값을 다 썼다. 수주 탭 · 분기 변화 탭처럼 읽은 방식이 다른 두 시점은 1년 변화를 내지 않고,
    검산 안 된 이상값(검산된 값 중앙값과 5배↑)은 뺀다(산업._blog_pick · blog_row). 화면 일감 표도 같이 바뀐다.
  · 자회사 빼기 — 1년 전 잔고에서는 1년 전에 연결이던 자회사만 빼고, 두 시점 모두 연결인 자회사가 한쪽에만 잔고가 있으면 1년 변화를 내지 않는다
    (한화에어로스페이스 2019-12: 한화시스템 상장 전 잔고가 없어 가짜 −18%가 '고갈'로 잡혔다).
  · 진입 — 뺀 자회사의 같은 시점 보고서가 모회사보다 늦게 나왔으면 그 날 다음 거래일.
  · 부트스트랩 1천 번 → 1만 번(첫 판의 아래끝 +0.09 는 seed 에 따라 −0.24 ~ +0.47 로 흔들렸다).
  다시 점검 뒤(같은 날):
  · 12월 말 잔고의 연결 목록 = edges[Y] ∪ edges[Y+1](edges[Y] 는 Y−1 말 · Y 말 모두 연결) — 한화오션이 든 한화에어로스페이스 2024-12 · 2025-12 가 가짜 급증 · 급감이었다.
    1~3분기에 그해 들어오거나 나간 자회사(잔고 2%↑)가 있으면 1년 변화를 내지 않는다(산업._kids_stamp).
  · 이상값 중앙값은 그 점까지 최근 16개 점만(산업._blog_pick) — 회사 전체 이력 중앙값은 뒤의 값을 보는 미래 정보였고, 옛 단위 오류가 최근 값을 다 지웠다.

섹터 중립 수익률 = 그 회사 12개월 수익률 − 같은 섹터 다른 구성원(그날 · 1년 뒤 시세가 있는 곳, 3곳↑) 수익률의 중앙값.
진입 = 잔고를 적은 보고서 접수일(접수번호 앞 8자리) 다음 거래일 종가, 청산 = 진입 + 365일(그날 또는 그 전 10일 안 마지막 종가).
잔고는 그 보고서의 값(.cache/수주, 정정 보고서 값은 없다 — 2026-10-23 확인), 매출은 산업 패널(나중 정정값일 수 있다).

참고로 같이 잰다(판정에 안 쓴다): 고갈 대 나머지 전부, 시장 대비, 원인(잔고 감소 / 매출이 앞섬), 잔고 몇 년치(1년↑ / 1년↓),
수주 5섹터 / 나머지 15섹터, 연도별, 그리고 분기 변화 탭 정의(.cache/quarter/bt_panel.json — 2026-10-22 검증에서 +6.32 가 나온 표본)의 같은 지표.

한계 — 지금 상장된 회사 · 지금 섹터 구성만(생존 편향), 중앙값 기준(평균은 꼬리가 두꺼워 흔들린다), 2016~2025 사이클 2~3번.
이 비교(같이 감 − 고갈)는 2026-10-22 분기 변화 정의 검증에서 열 개 남짓 비교 가운데 하나로 나왔다 — 이 판(일감 표 정의)은 그 뒤 미리 정한 규칙으로 처음 잰 것.

실행: python 도구/일감고갈_백테스트.py      결과: .cache/산업/lag_bt.json (서버 일감 하위탭이 읽는다)
64비트 파이썬으로 돌린다(.cache/색인.json 133MB 를 읽는다).
"""
import os
import sys
import json
import math
import time
import bisect
import random
import datetime as dt
import statistics as st

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
import 산업 as IND          # noqa: E402  (산업_섹터만 읽는 순수 모듈 — 키 · 네트워크 없음)
import 산업_섹터 as SEC     # noqa: E402

CACHE = os.path.join(BASE, ".cache")
OUT = os.path.join(CACHE, "산업", "lag_bt.json")
HOLD = 365
STALE = 10
MIN_PEERS = 3
MIN_ROWS = 5
NW_LAG = 3
FIRST = "20160101"


# ---------------------------------------------------------------- 시세
class Prices:
    """종목코드 → (날짜들, 종가들). .cache/price/<코드>.json = {YYYYMMDD: 종가}."""

    def __init__(self, d=os.path.join(CACHE, "price"), data=None):
        self.px = {}
        if data is not None:
            for c, s in data.items():
                ks = sorted(s)
                self.px[c] = (ks, [s[k] for k in ks])
            return
        for f in os.listdir(d) if os.path.isdir(d) else []:
            if not f.endswith(".json"):
                continue
            try:
                with open(os.path.join(d, f), "r", encoding="utf-8") as fh:
                    s = json.load(fh)
            except Exception:
                continue
            if s:
                ks = sorted(s)
                self.px[f[:-5]] = (ks, [s[k] for k in ks])
        self._ret = {}
        self._mkt = {}

    @staticmethod
    def shift(d, days):
        return (dt.datetime.strptime(d, "%Y%m%d") + dt.timedelta(days=days)).strftime("%Y%m%d")

    def at(self, code, d):
        ks, vs = self.px.get(code, ((), ()))
        i = bisect.bisect_right(ks, d) - 1
        if i < 0 or self.shift(ks[i], STALE) < d:
            return None
        return vs[i]

    def next_day(self, code, d):
        """d 다음 거래일 — 그 전 마지막 종가가 10일 안에 있어야 한다(오래 멈춘 종목은 None)."""
        ks = self.px.get(code, ((), ()))[0]
        j = bisect.bisect_right(ks, d)
        if j == 0 or j >= len(ks) or self.shift(ks[j - 1], STALE) < d:
            return None
        return ks[j]

    def ret(self, code, d0, d1):
        k = (code, d0, d1)
        r = getattr(self, "_ret", None)
        if r is None:
            self._ret = r = {}
        if k not in r:
            a, b = self.at(code, d0), self.at(code, d1)
            r[k] = (b / a - 1) * 100 if (a and b) else None
        return r[k]

    def market_median(self, d0, d1):
        m = getattr(self, "_mkt", None)
        if m is None:
            self._mkt = m = {}
        k = (d0, d1)
        if k not in m:
            v = [x for c in self.px for x in [self.ret(c, d0, d1)] if x is not None]
            m[k] = st.median(v) if len(v) >= 5 else None
        return m[k]

    def last_date(self):
        return max((v[0][-1] for v in self.px.values() if v[0]), default=None)


# ---------------------------------------------------------------- 통계
def band(gap):
    if gap is None:
        return None
    return "dn" if gap <= IND.LAG_GAP else ("on" if gap >= -IND.LAG_GAP else "mid")


def fq(d):
    """접수일 'YYYYMMDD' → 공시 분기 'YYYYQn'."""
    return "%sQ%d" % (d[:4], (int(d[4:6]) - 1) // 3 + 1)


def quarter_spreads(rows, key, a, b, mn=MIN_ROWS):
    """공시 분기마다 median(a 무리) − median(b 무리). 두 무리 모두 mn 줄 이상인 분기만. [(분기, 차이)]"""
    by = {}
    for r in rows:
        if r.get(key) is not None:
            by.setdefault(r["fq"], []).append(r)
    out = []
    for q in sorted(by):
        x = [r[key] for r in by[q] if a(r)]
        y = [r[key] for r in by[q] if b(r)]
        if len(x) >= mn and len(y) >= mn:
            out.append((q, st.median(x) - st.median(y)))
    return out


def nw(xs, lag=NW_LAG):
    """평균과 Newey-West(Bartlett) 표준오차."""
    n = len(xs)
    if n < 2:
        return (xs[0] if xs else None), None
    m = sum(xs) / n
    e = [x - m for x in xs]
    s = sum(v * v for v in e) / n
    for l in range(1, min(lag, n - 1) + 1):
        s += 2 * (1 - l / (lag + 1)) * sum(e[i] * e[i - l] for i in range(l, n)) / n
    return m, math.sqrt(max(s, 0.0) / n)


def summarize(sp):
    """분기 차이 목록 → 화면 · 판정에 쓰는 요약. 분기가 6개 미만이면 None."""
    if len(sp) < 6:
        return None
    v = [x for _, x in sp]
    m, se = nw(v)
    early = [x for q, x in sp if q < "2020"]
    late = [x for q, x in sp if q >= "2020"]
    r1 = lambda x: None if x is None else round(x, 2)
    return {"n_q": len(v), "mean": r1(m), "lo": r1(m - 1.645 * se) if se else None, "hi": r1(m + 1.645 * se) if se else None,
            "t": r1(m / se) if se else None, "pos": sum(1 for x in v if x > 0),
            "early": r1(sum(early) / len(early)) if early else None, "late": r1(sum(late) / len(late)) if late else None,
            "q0": sp[0][0], "q1": sp[-1][0]}


def firm_boot(rows, key, a, b, B=1000, seed=7):
    """회사 단위 부트스트랩 — 회사를 복원 추출해 분기 차이 평균을 다시 잰다. 90% 구간."""
    firms = sorted({r["code"] for r in rows})
    by = {}
    for r in rows:
        by.setdefault(r["code"], []).append(r)
    rnd = random.Random(seed)
    vals = []
    for _ in range(B):
        sample = []
        for f in (rnd.choice(firms) for _ in firms):
            sample += by[f]
        sp = quarter_spreads(sample, key, a, b)
        if len(sp) >= 6:
            vals.append(sum(x for _, x in sp) / len(sp))
    if len(vals) < B // 2:
        return None
    vals.sort()
    return [round(vals[int(len(vals) * 0.05)], 2), round(vals[int(len(vals) * 0.95)], 2)]


# ---------------------------------------------------------------- 표본
def sector_map(result):
    """_result.json members_all → {섹터: [코드]}, {코드: [섹터들]}."""
    mem, secs = {}, {}
    for s in result.get("sectors") or []:
        mem[s["key"]] = [m["code"] for m in s.get("members_all") or []]
        for m in s.get("members_all") or []:
            secs.setdefault(m["code"], []).append(s["key"])
    return mem, secs


def neutral(px, code, sec, mem, t1, t2):
    """(자기 수익률, 섹터 중립, 시장 대비)."""
    a = px.ret(code, t1, t2)
    if a is None:
        return None, None, None
    oth = [x for c in mem.get(sec, []) if c != code for x in [px.ret(c, t1, t2)] if x is not None]
    mk = px.market_median(t1, t2)
    return a, (a - st.median(oth) if len(oth) >= MIN_PEERS else None), (a - mk if mk is not None else None)


def lag_rows(P, blog, filed, mem, secs, px, last, meta=None):
    """일감 표 정의(산업.blog_row)로 과거 줄을 다시 만든다 — (회사, 잔고 시점, 섹터)마다 한 줄.
    진입일 = 그 시점 잔고 보고서와, 거기서 뺀 자회사 같은 시점 보고서 가운데 늦은 접수일의 다음 거래일."""
    out = []
    for c, ss in secs.items():
        pts = blog.get(c) or {}
        for stp in sorted(pts):
            d0 = filed.get((c, stp))
            if not d0 or d0 < FIRST:
                continue
            for sec in ss:
                r = IND.blog_row(P, blog, c, sec, stp, meta)
                if not r or r.get("gap") is None:
                    continue
                d = max([d0] + [filed[(k, stp)] for k in r.get("kids") or () if (k, stp) in filed])
                t1 = px.next_day(c, d)
                if not t1:
                    continue
                t2 = Prices.shift(t1, HOLD)
                if t2 > last:
                    continue
                a, sn, mk = neutral(px, c, sec, mem, t1, t2)
                if sn is None:
                    continue
                out.append({"code": c, "sec": sec, "at": stp, "date": d, "fq": fq(d), "gap": r["gap"], "yoy": r["yoy"],
                            "years": r["years"], "band": band(r["gap"]), "ret": a, "sn": sn, "mk": mk})
    return out


def panel_rows(path, mem, secs, px, last):
    """분기 변화 탭 정의(bt_panel — 서버 _pipe_rows)의 같은 표본 — 대표 섹터(산업_섹터.OVERRIDE) 하나에 둔다."""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            P = json.load(fh)
    except Exception:
        return []
    out = []
    for r in P:
        if r.get("blog_yoy") is None or r.get("rev_yoy") is None or not r.get("date"):
            continue
        ss = secs.get(r["code"])
        if not ss:
            continue
        sec = ss[0] if len(ss) == 1 else SEC.OVERRIDE[r["code"]][0]
        t1 = px.next_day(r["code"], r["date"])
        if not t1:
            continue
        t2 = Prices.shift(t1, HOLD)
        if t2 > last:
            continue
        a, sn, mk = neutral(px, r["code"], sec, mem, t1, t2)
        if sn is None:
            continue
        g = r["blog_yoy"] - r["rev_yoy"]
        out.append({"code": r["code"], "sec": sec, "date": r["date"], "fq": fq(r["date"]), "gap": g, "yoy": r["blog_yoy"],
                    "band": band(g), "sn": sn, "mk": mk})
    return out


BOOT_B = 10000
BOOT_SEEDS = (1, 2, 3, 4, 5)
BOOT_B_SEED = 2000


def evaluate(rows, boot=True, B=BOOT_B, seeds=BOOT_SEEDS, b_seed=BOOT_B_SEED):
    """주 지표 · 판정 · 참고 비교. 나눠 보는 비교(원인 · 몇 년치 · 섹터 묶음)도 주 지표와 같은 최소 줄 수."""
    mid = lambda r: r["band"] == "mid"
    dn = lambda r: r["band"] == "dn"
    rest = lambda r: r["band"] != "dn"
    head = summarize(quarter_spreads(rows, "sn", mid, dn))
    out = {"n": len(rows), "firms": len({r["code"] for r in rows}),
           "n_band": {k: sum(1 for r in rows if r["band"] == k) for k in ("on", "mid", "dn")},
           "dates": [min(r["date"] for r in rows), max(r["date"] for r in rows)] if rows else None,
           "head": head}
    if boot and head:
        out["head_boot"] = firm_boot(rows, "sn", mid, dn, B=B)
        los = [x[0] for x in (firm_boot(rows, "sn", mid, dn, B=b_seed, seed=s) for s in seeds) if x]
        out["boot_lo_range"] = [min(los), max(los)] if los else None
        out["boot_b"] = B
        ok = bool(out["head_boot"] and out["head_boot"][0] > 0 and (head["early"] or 0) > 0 and (head["late"] or 0) > 0)
        out["verdict"] = "검증 통과" if ok else "약한 근거"
        out["borderline"] = bool(los and min(los) <= 0 < max(los))
    elif boot and rows:
        out["verdict"] = "약한 근거"                 # 분기가 6개 안 된다 — 미리 정한 규칙대로
    out["vs_rest"] = summarize(quarter_spreads(rows, "sn", rest, dn))
    if boot and out["vs_rest"]:
        out["vs_rest_boot"] = firm_boot(rows, "sn", rest, dn, B=b_seed)
    out["market"] = summarize(quarter_spreads(rows, "mk", mid, dn))
    out["cause"] = {"잔고 감소": summarize(quarter_spreads(rows, "sn", mid, lambda r: dn(r) and (r.get("yoy") or 0) < 0)),
                    "매출이 앞섬": summarize(quarter_spreads(rows, "sn", mid, lambda r: dn(r) and (r.get("yoy") or 0) >= 0))}
    big = lambda r: (r.get("years") or 0) >= 1
    out["cover"] = {"1년치 이상": summarize(quarter_spreads([r for r in rows if big(r)], "sn", mid, dn)),
                    "1년치 아래": summarize(quarter_spreads([r for r in rows if not big(r)], "sn", mid, dn))}
    o5 = set(SEC.ORDER_DRIVEN)
    out["group"] = {"수주 5섹터": summarize(quarter_spreads([r for r in rows if r["sec"] in o5], "sn", mid, dn)),
                    "나머지 15섹터": summarize(quarter_spreads([r for r in rows if r["sec"] not in o5], "sn", mid, dn))}
    sp = quarter_spreads(rows, "sn", mid, dn)
    yrs = {}
    for q, x in sp:
        yrs.setdefault(q[:4], []).append(x)
    out["years"] = {y: round(sum(v) / len(v), 2) for y, v in sorted(yrs.items())}
    return out


def filed_points(index):
    """(잔고, 접수일, 방식 메타) — 산업._backlog_points 와 같은 잇기 · 같은 거름(산업._blog_pick), 접수일 = 접수번호 앞 8자리."""
    meta = {}
    blog, err = IND._backlog_points(index, meta)
    if err:
        raise RuntimeError(err)
    filed = {(c, s): m[2][:8] for c, mm in meta.items() for s, m in mm.items()}
    return blog, filed, meta


def main():
    t0 = time.time()
    say = lambda *a: print(*a, flush=True)
    with open(os.path.join(CACHE, "산업", "_result.json"), "r", encoding="utf-8") as fh:
        result = json.load(fh)
    with open(os.path.join(CACHE, "산업", "panel.json"), "r", encoding="utf-8") as fh:
        panel = json.load(fh)
    seg = IND._load(os.path.join(CACHE, "산업", "부문.json")) or {}
    P = IND.Panel(panel, seg)
    say("색인 읽는 중")
    with open(os.path.join(CACHE, "색인.json"), "r", encoding="utf-8") as fh:
        index = json.load(fh)
    blog, filed, meta = filed_points(index)
    del index
    say("시세 읽는 중")
    px = Prices()
    last = px.last_date()
    mem, secs = sector_map(result)
    say("일감 줄 만드는 중")
    rows = lag_rows(P, blog, filed, mem, secs, px, last, meta)
    say("줄 %d · 회사 %d" % (len(rows), len({r["code"] for r in rows})))
    res = {"v": 1, "at": time.strftime("%Y-%m-%d %H:%M"), "rule": {"gap": IND.LAG_GAP, "hold_days": HOLD, "min_rows": MIN_ROWS,
                                                                     "nw_lag": NW_LAG, "min_peers": MIN_PEERS},
           "price_last": last, "main": evaluate(rows)}
    prow = panel_rows(os.path.join(CACHE, "quarter", "bt_panel.json"), mem, secs, px, last)
    res["panel_def"] = evaluate(prow, boot=False) if prow else None
    res["notes"] = ["지금 상장된 회사 · 지금 섹터 구성으로 과거를 잰다(생존 편향)",
                    "중앙값 기준 — 분기 안 평균은 꼬리 몇 회사에 흔들린다",
                    "매출은 나중 정정값일 수 있다(4분기 매출 일부는 다음 해 3분기 보고서로 다시 계산됨) · 잔고는 그 보고서 값 · 연결 목록은 그 해 사업보고서 기준",
                    "같이 감 − 고갈 비교는 2026-10-22 분기 변화 정의 검증에서 여러 비교 가운데 나왔다 — 일감 표 정의는 2026-10-23 미리 정한 규칙으로 잰 것",
                    "첫 판(2026-10-23 새벽)을 본 뒤 잔고 거름 · 자회사 빼기 · 부트스트랩 횟수를 고쳤다(파일 머리 주석)"]
    res["secs"] = round(time.time() - t0, 1)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(res, fh, ensure_ascii=False)
    os.replace(tmp, OUT)
    m = res["main"]
    say("판정 %s · 주 지표 %s · 회사 부트 %s" % (m.get("verdict"), json.dumps(m.get("head"), ensure_ascii=False), m.get("head_boot")))
    say("분기 변화 정의 %s" % json.dumps((res["panel_def"] or {}).get("head"), ensure_ascii=False))
    return res


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
