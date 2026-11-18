# -*- coding: utf-8 -*-
"""
공포 국면 — 자료 받기 · 시장 폭 · 지수 사건 연구 · 섹터 · 공포 때 싸진 회사(최신 · 검증) (2026-10-26). 잣대 · 사건 · 주 지표는 공포.py(2026-10-26 설계 때 정함 · 외부 검증 없음).

단계
  latest  CBOE · ECOS 받기(6시간 캐시) → 시장 폭(.cache/price 988 종목) → 지수 사건 연구 13 × KOSPI · KOSDAQ → 최신 후보. 1~2분.
  full    latest + 섹터(사건 뒤 같은 가중 바스켓) + 후보 검증(공포 사건 날 · 모든 달말 패널). 몇 분.
후보 잣대(초안을 다듬음 — 문턱 고정, 성과를 보고 바꾸지 않는다)
  적격   시세 있음 · 자본총계 > 0 · 주식 수 앎 · 금융(KSIC 641 · 65 · 6612 · 업종 '금융') · 지주(KSIC 649 · 715, 이름 '홀딩스 · 지주', 영업이익 > 매출) 아님 ·
         재무 단위가 맞음(PBR 0.03~30 — 외화로 적는 회사는 원화 시가총액 ÷ 달러 자본이 된다) · 20일 평균 거래대금 ≥ 10억.
  ① 낙폭  52주(365일) 최고 종가 대비 −30% 이하.
  ② 저PBR 시가총액(그날 종가 × 그날까지 알던 마지막 분기 주식 수) ÷ 지배주주 자본(마지막 분기 자본총계 × 지배 비율 — 풍경 캐시 연말(기말 = 그해 12-31) ·
         최근 분기 값, 기말 + 100일 뒤에 안 것으로 · 그 분기가 별도 재무면 곱하지 않음)이 그날 적격 종목 가운데 하위 30%.
  ③ 흑자  4분기 합 영업이익 > 0(그날 아는 값).
  후보 = 적격 그리고 ① ② ③. 수급 전환(외국인 + 기관 5일 합 > 0 그리고 20일 합 < 0, Tech KIS 스냅샷)은 지금만 있어 검증 못 함 — 표시만.
시점: 판단은 사는 날 하루 전 종가와 그날까지 접수된 보고서(탑픽.py 엄격 규칙), 사는 날 종가에 산다. 수익은 한국 거래일 60 · 120일 뒤 종가.
검증: 사건 날마다 (후보 평균 − 같은 날 적격 전 종목 평균) — 사건 평균 · 위기 묶음(max(h, 120) 거래일 안 사건) 부트스트랩 90% 구간 · 독립 묶음 10 미만이면 판정 안 함.
  모든 달말은 h 길이(달) 덩어리째 다시 뽑는다(창이 겹친다). 같은 잣대를 모든 달말에도(공포든 아니든) 돌려
  '공포 때 더 잘 먹히나'를 본다. 사건은 공포.py 의 묶음 규칙 그대로(VIX 30 첫 돌파 · 공포 + 낙폭 · KOSPI −20%).
한계: 지금 살아 있는 회사만(생존 편향 — 후보 · 기준 둘 다에 걸려 차이엔 덜하지만 0 은 아니다) · 2011 이후 · 사건 수가 적다 ·
  지배 비율은 연말(과 최근 분기) 값 — 풍경 캐시가 없는 회사 · 못 쓰는 해 · 풍경 첫 해(지금 2011) 기말 + 100일 전은 비율 1(자본총계 그대로) ·
  풍경 값은 DART 마지막 판(정정 포함)이라 정정분도 기말 + 100일에 안 것으로 친다(탑픽 엄격 규칙보다 느슨 — 비율은 천천히 변한다) · 주식 수는 순이익 ÷ EPS 역산(탑픽과 같다).
실행: py -3.13 -X utf8 도구/공포_백테스트.py [--full] [--offline] [--boot N] [--placebo N] [--out 폴더] [--codes 쉼표]
결과: .cache/공포/result.json(화면) · bt.json(섹터 · 후보 검증) · breadth.json · run.log(서버가 띄울 때)
"""
import os, sys, re, json, time, math, random, argparse, bisect, datetime as dt, statistics as stx, importlib.util as ilu

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.dirname(HERE)
CACHE = os.path.join(BASE, ".cache")
OUT = os.path.join(CACHE, "공포")
TECH_SNAP = os.path.join(os.path.dirname(os.path.dirname(BASE)), "Tech", "cache", "kis", "snapshot.json")
BT_EVENTS = ("vix30", "fear_dd", "kdd20")            # 섹터 · 후보 검증에 쓰는 사건(지수 연구와 같은 묶음 규칙)
BT_H = (60, 120)
MIN_ELIG = 100                                       # 적격이 이보다 적은 날(자료가 얇던 2011 초 등)은 검증에서 뺀다
CTRL_LAG = 100                                       # 지배 비율은 기말 + 이 날수 뒤에 안 것으로(사업보고서 90일 · 분기 45일보다 늦게)
PBR_SANE = (0.03, 30.0)                              # 이 밖이면 재무 단위가 어긋난 것으로(외화로 적는 회사 · 단위 실수)
HOLD_NAME = re.compile(r"홀딩스|지주")
START = "20110103"                                   # 가격 캐시 2010~ + 200일선 · 52주 창
TH = {"dd": -30.0, "pbr_pct": 30.0, "tv": 1e9}
TH_TEXT = {"dd": "52주 최고 종가 대비 −30% 이하", "pbr_pct": "PBR 이 그날 적격 종목 하위 30%", "tv": "20일 평균 거래대금 ≥ 10억",
           "profit": "4분기 합 영업이익 > 0"}


def _load(name, file):
    sp = ilu.spec_from_file_location(name, os.path.join(BASE, file))
    m = ilu.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


G = _load("공포", "공포.py")
T = _load("탑픽", "탑픽.py")
DRK = _load("드러켄밀러", "드러켄밀러.py")
TK = _load("기술", "기술.py")


def log(*a):
    print(*a, flush=True)


def _json(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return None


def _save(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, path)


def r_(v, d=4):
    return None if v is None else round(v, d)


# ---------------------------------------------------------------- 재료
def load_names():
    """종목.txt → {code: (이름, 시장)}."""
    out = {}
    try:
        for ln in open(os.path.join(BASE, "종목.txt"), encoding="utf-8", errors="replace"):
            m = re.match(r"^([0-9][0-9A-Z]{5})\s*#\s*\d+위\s+(.*?)\s+\((KOSPI|KOSDAQ)", ln)
            if m:
                out[m.group(1)] = (m.group(2).strip(), m.group(3))
    except OSError:
        pass
    return out


def load_sectors():
    m = _json(os.path.join(CACHE, "업종", "map.json")) or {}
    return {c: (x.get("sector") or "기타") for c, x in (m.get("stocks") or {}).items()}


def load_price_dict(codes):
    out = {}
    for c in codes:
        s = _json(os.path.join(CACHE, "price", c + ".json"))
        if s:
            out[c] = s
    return out


def price_codes():
    try:
        return sorted(f[:-5] for f in os.listdir(os.path.join(CACHE, "price")) if f.endswith(".json") and re.match(r"^[0-9][0-9A-Z]{5}\.json$", f))
    except OSError:
        return []


# ---------------------------------------------------------------- 시장 폭
def breadth(px, cal):
    """한국 달력 cal 위 — 날마다 (200일 이동평균 위 종목 비율, 52주 신저가 종목 비율, 센 종목 수). 종목 자기 날짜로 창을 잰다.
    끝 쪽에 아직 그날 시세가 안 들어온 종목이 많은 날(센 수가 지난 20일 중앙의 80% 미만)은 버린다 — 일부만 센 비율이 튀지 않게."""
    from collections import deque
    calset = set(cal)
    above, low, cnt = {}, {}, {}
    for code, s in px.items():
        ks = sorted(k for k in s if s[k])
        vs = [s[k] for k in ks]
        run = 0.0
        dq = deque()                                   # 지난 252 개 최저의 자리(단조 큐)
        for i, (d, v) in enumerate(zip(ks, vs)):
            run += v
            if i >= 200:
                run -= vs[i - 200]
            while dq and vs[dq[-1]] >= v:
                dq.pop()
            dq.append(i)
            while dq[0] <= i - 252:
                dq.popleft()
            if i < 251 or d not in calset:
                continue
            sma = run / 200
            cnt[d] = cnt.get(d, 0) + 1
            if v > sma:
                above[d] = above.get(d, 0) + 1
            if dq[0] == i:                             # 그날이 지난 52주 최저(같은 값이면 새 날이 최저로 남는다)
                low[d] = low.get(d, 0) + 1
    ds = [d for d in cal if cnt.get(d, 0) >= 50]
    keep = []
    for i, d in enumerate(ds):
        ref = stx.median([cnt[x] for x in ds[max(0, i - 20):i]]) if i >= 5 else cnt[d]
        if cnt[d] >= 0.8 * ref:
            keep.append(d)
    return {"d": keep, "above200": [r_(above.get(d, 0) / cnt[d] * 100, 2) for d in keep], "low52": [r_(low.get(d, 0) / cnt[d] * 100, 2) for d in keep],
            "n": [cnt[d] for d in keep], "asof": keep[-1] if keep else None}


# ---------------------------------------------------------------- 섹터
def sector_study(px, sectors, F, ev_dates, horizons=BT_H, nboot=2000):
    """사건 날(산 날 j)마다 섹터 같은 가중 바스켓 h 거래일 수익 − 같은 날 전 종목 같은 가중 수익. 섹터 '기타'는 뺀다."""
    D = F["d"]
    pos = {d: i for i, d in enumerate(D)}
    P = T.Prices(px)
    members = {}
    for c in px:
        members.setdefault(sectors.get(c, "기타"), []).append(c)
    out = {}
    for key, evs in ev_dates.items():
        res = {"events": [], "h": {}}
        for h in horizons:
            per_sec = {}
            used = []
            for e in evs:
                j = pos.get(e["buy"])
                if j is None or j + h >= len(D) or e["buy"] < START:
                    continue
                d0, d1 = D[j], D[j + h]
                allr = [x for c in px for x in [P.ret(c, d0, d1)] if x is not None]
                if len(allr) < 100:
                    continue
                m_all = stx.fmean(allr)
                used.append({"buy": d0, "all": r_(m_all, 2), "n": len(allr)})
                for sec, cs in members.items():
                    if sec == "기타":
                        continue
                    rs = [x for c in cs for x in [P.ret(c, d0, d1)] if x is not None]
                    if len(rs) >= 5:
                        per_sec.setdefault(sec, []).append((stx.fmean(rs) - m_all, stx.fmean(rs), len(rs), j))
            rows = []
            for sec, xs in per_sec.items():
                ex = [x[0] for x in xs]
                at = {x[3]: x[0] for x in xs}
                groups = [[at[p] for p in c] for c in G.clusters(list(at), max(h, G.CLUSTER))]
                ci = G.boot_groups(groups, nboot, seed=3 + h) if len(groups) >= 3 else None
                rows.append({"sector": sec, "n": len(xs), "n_eff": len(groups), "ex": r_(stx.fmean(ex), 2), "raw": r_(stx.fmean([x[1] for x in xs]), 2),
                             "hit": r_(sum(1 for v in ex if v > 0) / len(ex), 3), "ci": [r_(ci[0], 2), r_(ci[1], 2)] if ci else None,
                             "members": round(stx.fmean([x[2] for x in xs]))})
            rows.sort(key=lambda r: -(r["ex"] or -99))
            res["h"][str(h)] = {"rows": rows, "events": used, "all_mean": r_(stx.fmean([u["all"] for u in used]), 2) if used else None}
        out[key] = res
    return out


# ---------------------------------------------------------------- 종목 — 한 날의 행
def ctrl_points(rows, lag=CTRL_LAG):
    """풍경 캐시 rows → [(안 날, 지배 비율 또는 None)] 날짜순. 연말 줄은 year 만 있고 end 가 없다 — 기말을 그해 12-31 로 본다
    (12월 결산이 아닌 곳 · 리츠는 실제 기말보다 늦게 안 것으로 — 미래가 섞이지 않는 쪽). 최근 분기 줄은 자기 end. 같은 기말이면 분기 줄(자기 end) 값.
    못 쓰는 해(자본잠식 · 지배 ≤ 0 · 지배 > 자본총계 × 1.05 · 빈 값)는 None — 그해를 안 날부터 비율을 모른다(자본총계 그대로), 옛 해 비율을 끌고 가지 않는다.
    2026-11-19 전엔 end 가 없는 연말 줄을 버려 2026-10-08(20260630 + 100일) 전 PBR 이 모두 자본총계 기준이었다."""
    at = {}
    for r in sorted(rows or [], key=lambda r: bool(r.get("end"))):            # 연말 줄 먼저 — 같은 기말의 분기 줄이 덮는다
        end = str(r.get("end") or ("%s1231" % r["year"] if r.get("year") else ""))
        try:
            k = T.shift(end, lag) if re.fullmatch(r"\d{8}", end) else None    # 2023.0 · 'abcd' 같은 year 는 날짜가 안 된다 — 뺀다(실행은 계속)
        except ValueError:
            k = None
        if k is None:
            continue
        e, ec = r.get("eq"), r.get("eq_ctrl")
        at[k] = min(1.0, ec / e) if (e and ec and e > 0 and 0 < ec <= e * 1.05) else None
    return sorted(at.items())


def load_ctrl(codes):
    """종목마다 풍경 캐시(.cache/landscape/<code>.json) rows → ctrl_points. 쓸 비율이 하나도 없는 종목은 뺀다."""
    out = {}
    for c in codes:
        xs = ctrl_points((_json(os.path.join(CACHE, "landscape", c + ".json")) or {}).get("rows"))
        if any(v is not None for _, v in xs):
            out[c] = xs
    return out


class Ctx:
    def __init__(self, codes, offline=True):
        t0 = time.time()
        self.names = load_names()
        self.sectors = load_sectors()
        self.ser, self.fin, self.ofs = {}, {}, {}
        for code in codes:
            p = os.path.join(CACHE, "druck", code + ".json")
            if not os.path.exists(p):
                continue
            d = DRK.read_cache(p)
            if d is None:
                continue
            s = T.series_of(d, None, None, strict=True)
            if s:
                self.ser[code] = s
                self.fin[code] = d.get("basis") == "영업이익"
                # 별도(OFS) 원장 분기 — 연결 원장이 없어 별도로 적은 분기(2012 소형사 등). 그 자본총계엔 비지배가 없어 지배 비율을 곱하지 않는다
                self.ofs[code] = {q["n"] for q in d.get("points") or [] if q.get("fs") == "OFS" and q.get("n") is not None}
        # 금융(은행 · 보험 · 증권 — 매출 개념이 달라 PBR 이 늘 낮다) · 지주(지분법 지주 할인)는 저PBR 잣대에서 뺀다 — 업종코드(KSIC)는 탑픽과 같은 규칙
        try:
            TB = _load("탑픽_백테스트", os.path.join("도구", "탑픽_백테스트.py"))
            corp_of = TB.load_corp_map()
            ksic = TB.load_ksic({c: corp_of.get(c) for c in self.ser if corp_of.get(c)})
            FINK, HOLDK = TB.FIN_KSIC, TB.HOLDCO_KSIC
        except Exception as e:
            log("업종코드 못 읽음(금융 · 지주 거르기는 시리즈 기준만): %s" % e)
            ksic, FINK, HOLDK = {}, ("641", "65", "6612"), "64992"
        self.ksic = ksic
        for c in self.ser:
            k = str(ksic.get(c) or "")
            self.fin[c] = self.fin.get(c, False) or k.startswith(FINK) or self.sectors.get(c) == "금융"
        # 지주 — KSIC 64992 만으로는 모자란다(효성 · HDC = 649, 솔브레인홀딩스 · 심텍홀딩스 = 715 회사본부, POSCO홀딩스 · 세아베스틸지주는 사업 업종코드).
        # 업종코드 649 · 715 또는 이름에 '홀딩스' · '지주'(금융지주는 이미 금융)
        self.holdco = {c for c in self.ser if str(ksic.get(c) or "").startswith(("649", "715")) or HOLD_NAME.search((self.names.get(c) or ("",))[0])}
        # 지배 비율(지배주주 자본 ÷ 자본총계) — 풍경 캐시 rows(연말 · 최근 분기)의 eq_ctrl ÷ eq, 기말 + CTRL_LAG 일 뒤에 안 것으로
        self.ctrl = load_ctrl(self.ser)
        log("시리즈 %d 개 · 금융 %d · 지주 %d · 지배 비율 %d (%.0f초)" % (len(self.ser), sum(self.fin.values()), len(self.holdco), len(self.ctrl), time.time() - t0))
        t0 = time.time()
        self.pxd = load_price_dict(codes)
        self.P = T.Prices(self.pxd)
        ohl = {}
        for code in self.ser:
            s = _json(os.path.join(CACHE, "ohlcv", code + ".json"))
            if s:
                ohl[code] = s
        splits = {c: sp for c in ohl for sp in [T.split_days(self.ser.get(c) or [], ohl[c], None)] if sp}
        self.TV = T.Turnover(ohl, splits)
        del ohl
        log("가격 %d · 거래 %d (%.0f초)" % (len(self.pxd), len(self.TV.pre), time.time() - t0))

    def ctrl_ratio(self, code, d, n=None):
        """그날까지 안 마지막 지배 비율 — 없거나 그해 값을 못 쓰면 None(자본총계 그대로 쓴다).
        n = 비율을 곱할 자본총계의 분기 — 별도(OFS) 원장 분기면 None(별도 자본총계엔 비지배가 없다)."""
        if n is not None and n in self.ofs.get(code, ()):
            return None
        xs = self.ctrl.get(code)
        if not xs:
            return None
        i = bisect.bisect_right([x[0] for x in xs], d) - 1
        return xs[i][1] if i >= 0 else None

    def dd52(self, code, d):
        ks = self.P.ks.get(code)
        if not ks:
            return None
        i = bisect.bisect_right(ks, d) - 1
        if i < 0 or T.days_between(ks[i], d) > T.STALE:
            return None
        lo = bisect.bisect_left(ks, T.shift(d, -365))
        if i - lo < 150:
            return None
        hi = max(self.P.vs[code][lo:i + 1])
        return (self.P.vs[code][i] / hi - 1) * 100 if hi else None

    def row(self, code, d):
        s = self.ser.get(code)
        if not s:
            return None
        pxf = lambda x: self.P.at(code, x)[0]                       # noqa: E731
        try:
            m = T.metrics(s, d, pxf, tv=self.TV.tv(code, d), fin=self.fin.get(code, False))
        except Exception:
            return None
        if m is None:
            return None
        K = T.known_until(s, d)
        last = K[-1] if K else {}
        eq_all = last.get("eq")
        cr = self.ctrl_ratio(code, d, last.get("n"))
        eq = eq_all * cr if (eq_all and cr) else eq_all                  # 지배주주 자본(비율을 모르면 자본총계)
        # 시가총액 — 그 분기 자기 주식 수(믿을 만할 때). 4분기 중앙(sh4)은 유상 · 무상증자 뒤 두 분기 늦게 따라와 PBR 을 낮춘다
        sh = last.get("sh") if last.get("sh_ok") else None
        mcap = (m["px"] * sh) if (m["px"] and sh) else m["mcap"]
        pbr = (mcap / eq) if (mcap and eq and eq > 0) else None
        why = []
        if m["px"] is None:
            why.append("시세 없음")
        if pbr is None:
            why.append("PBR 못 잼")
        elif not (PBR_SANE[0] <= pbr <= PBR_SANE[1]):
            why.append("재무 단위 어긋남(외화 재무 등)")
        if m["fin"]:
            why.append("금융")
        if m["hold"] or code in self.holdco:
            why.append("지주")
        if "stale" in m["flags"]:
            why.append("묵은 재무")
        if m["tv"] is None or m["tv"] < TH["tv"]:
            why.append("거래대금 10억 미만")
        per = m["per"] if (m["per"] is None or m["per"] <= 2000) else None
        return {"code": code, "d": d, "px": m["px"], "mcap": mcap, "eq": eq, "ctrl": cr, "pbr": pbr, "per": per, "ttm": m["ttm"], "tv": m["tv"],
                "dd": self.dd52(code, d), "elig": not why, "why": why, "lab": m["label"]}


def judge_day(rows, th=TH):
    """같은 날 행들 → 저PBR 문턱(적격 하위 30% 경계값) · 행마다 관문. 후보 = 적격 그리고 낙폭 · 저PBR · 흑자."""
    el = [r for r in rows if r["elig"]]
    pb = sorted(r["pbr"] for r in el)
    cut = G._q(pb, th["pbr_pct"] / 100) if pb else None
    for r in rows:
        r["g_dd"] = r["dd"] is not None and r["dd"] <= th["dd"]
        r["g_pbr"] = cut is not None and r["pbr"] is not None and r["pbr"] <= cut
        r["g_profit"] = r["ttm"] is not None and r["ttm"] > 0
        r["cand"] = r["elig"] and r["g_dd"] and r["g_pbr"] and r["g_profit"]
        r["n_gate"] = sum((r["g_dd"], r["g_pbr"], r["g_profit"]))
    return cut


GROUPS = (("all", "적격 전 종목", lambda r: True), ("dd", "낙폭만", lambda r: r["g_dd"]), ("pbr", "저PBR 만", lambda r: r["g_pbr"]),
          ("dd_pbr", "낙폭 + 저PBR", lambda r: r["g_dd"] and r["g_pbr"]), ("cand", "후보(낙폭 + 저PBR + 흑자)", lambda r: r["cand"]))


def panel_day(C, codes, d_judge, d_buy, d_ends):
    """한 날 — 판단일 d_judge(사기 하루 전) 행 → 관문, 산 날 d_buy 종가 → d_ends{h: 날짜} 수익(%). 그룹별 평균 · 수."""
    rows = [r for r in (C.row(c, d_judge) for c in codes) if r]
    cut = judge_day(rows)
    el = [r for r in rows if r["elig"]]
    out = {"judge": d_judge, "buy": d_buy, "n_elig": len(el), "pbr_cut": r_(cut, 3), "g": {}}
    for h, d1 in d_ends.items():
        for r in el:
            r["f%d" % h] = C.P.ret(r["code"], d_buy, d1)
    for gk, _, fn in GROUPS:
        sel = [r for r in el if fn(r)]
        g = {"n": len(sel)}
        for h in d_ends:
            vs = [r["f%d" % h] for r in sel if r.get("f%d" % h) is not None]
            g[str(h)] = r_(stx.fmean(vs), 3) if vs else None
            g["n%d" % h] = len(vs)
        out["g"][gk] = g
    return out, rows


def pooled(days, h, gk, nboot=2000, seed=5, min_n=3, pos=None, monthly=False):
    """날마다 (그룹 평균 − 적격 평균) — 날 평균 · 90% 구간 · 이긴 날 비율 · 판정. 그룹이 min_n 곳 미만인 날은 뺀다.
    구간: 사건 날은 위기 묶음(산 날 자리 pos 로 max(h, CLUSTER) 거래일 안이면 한 묶음)을 통째로, 모든 달말은 h 거래일 길이(달 수) 덩어리째 다시 뽑는다.
    판정은 독립 묶음(덩어리) 수가 MIN_NEFF 미만이면 하지 않는다."""
    diffs, ps = [], []
    for k, x in enumerate(days):
        g, a = x["g"].get(gk) or {}, x["g"].get("all") or {}
        if g.get("n%d" % h, 0) >= min_n and g.get(str(h)) is not None and a.get(str(h)) is not None:
            diffs.append(g[str(h)] - a[str(h)])
            ps.append((pos or {}).get(x.get("buy"), k))
    if not diffs:
        return {"n": 0}
    if monthly:
        L = max(1, math.ceil(h / 21))
        groups = [diffs[i:i + L] for i in range(0, len(diffs), L)]
    else:
        idx = {p: i for i, p in enumerate(ps)}
        groups = [[diffs[idx[p]] for p in c] for c in G.clusters(ps, max(h, G.CLUSTER))]
    ci = G.boot_groups(groups, nboot, seed) if len(groups) >= 2 else None
    return {"n": len(diffs), "n_eff": len(groups), "mean": r_(stx.fmean(diffs), 2), "median": r_(stx.median(diffs), 2),
            "hit": r_(sum(1 for v in diffs if v > 0) / len(diffs), 3), "ci": [r_(ci[0], 2), r_(ci[1], 2)] if ci else None,
            "verdict": G.verdict(ci, None, len(groups))}


def screener_bt(C, codes, F, ev_dates, nboot):
    """공포 사건 날 패널 · 모든 달말 패널 → 그룹별 날 평균 차이."""
    D = F["d"]
    pos = {d: i for i, d in enumerate(D)}
    res = {"events": {}, "monthly": {}}
    for key, evs in ev_dates.items():
        days = []
        for e in evs:
            j = pos.get(e["buy"])
            if j is None or j < 1 or D[j - 1] < START:
                continue
            ends = {h: D[j + h] for h in BT_H if j + h < len(D)}
            if not ends:
                continue
            day, _ = panel_day(C, codes, D[j - 1], D[j], ends)
            day["sig"] = e["sig"]
            log("  사건 %s %s — 적격 %d · 후보 %d%s" % (key, D[j], day["n_elig"], day["g"]["cand"]["n"], "" if day["n_elig"] >= MIN_ELIG else " (적격이 적어 뺌)"))
            if day["n_elig"] >= MIN_ELIG:
                days.append(day)
        res["events"][key] = {"days": days, "pooled": {str(h): {gk: pooled(days, h, gk, nboot, pos=pos) for gk, _, _ in GROUPS[1:]} for h in BT_H}}
    # 모든 달말 — 판단일 = 그달 마지막 한국 거래일, 산 날 = 다음 거래일
    ends_m = []
    for i in range(1, len(D)):
        if D[i][:6] != D[i - 1][:6] and D[i - 1] >= START:
            ends_m.append(i - 1)
    mdays = []
    t0 = time.time()
    for k, i in enumerate(ends_m):
        j = i + 1
        ends = {h: D[j + h] for h in BT_H if j + h < len(D)}
        if not ends:
            continue
        day, _ = panel_day(C, codes, D[i], D[j], ends)
        if day["n_elig"] >= MIN_ELIG:
            mdays.append(day)
        if k % 24 == 0:
            log("  달말 %s (%d/%d, %.0f초)" % (D[i], k + 1, len(ends_m), time.time() - t0))
    res["monthly"] = {"days": [{"judge": x["judge"], "buy": x["buy"], "n_elig": x["n_elig"], "g": x["g"]} for x in mdays],
                      "pooled": {str(h): {gk: pooled(mdays, h, gk, nboot, seed=9, monthly=True) for gk, _, _ in GROUPS[1:]} for h in BT_H}}
    return res


# ---------------------------------------------------------------- 최신 후보
def load_flows():
    """Tech KIS 스냅샷 → ({code: {f5, o5, f20, o20}}, 기준일). 없으면 ({}, None)."""
    d = _json(TECH_SNAP) or {}
    return d.get("flows") or {}, d.get("date")


def rs_day(C, codes, d):
    """그날 상대강도 — 기술.rs_raw(IBD 식: 2×63봉 + 126 · 189 · 252봉 수익률)를 그날 시세 있는 전 종목 안 1~99 로(99가 가장 강하다).
    봉이 252 개 안 되거나(상장 1년 안) 그날 종가가 묵었으면 빠진다. → ({code: 1~99}, {code: [63, 126, 189, 252봉 수익률 %]})."""
    raw, parts = {}, {}
    for c in codes:
        ks = C.P.ks.get(c)
        if not ks:
            continue
        i = bisect.bisect_right(ks, d) - 1
        if i < 252 or T.days_between(ks[i], d) > T.STALE:
            continue
        v = TK.rs_raw({"c": C.P.vs[c]}, i)
        if v is None:
            continue
        raw[c] = v
        parts[c] = [r_(TK._roc(C.P.vs[c], i, n), 1) for n in (63, 126, 189, 252)]
    return TK.rank99(raw), parts


def latest(C, codes, F):
    D = F["d"]
    # 판단일 = 가격 캐시가 가장 많이 들어온 마지막 날(오늘 종가는 내일 산다)
    cnt = {}
    for c in codes:
        ks = C.P.ks.get(c)
        if ks:
            cnt[ks[-1]] = cnt.get(ks[-1], 0) + 1
    tops = sorted(cnt.items(), key=lambda kv: (-kv[1], kv[0]))
    d = max((k for k, v in cnt.items() if v >= 0.5 * tops[0][1]), default=D[-1]) if tops else D[-1]
    rows = [r for r in (C.row(c, d) for c in codes) if r]
    cut = judge_day(rows)
    rs, rsp = rs_day(C, codes, d)
    flows, fd = load_flows()
    out = []
    for r in rows:
        if not r["elig"] or r["n_gate"] < 2:
            continue
        f = flows.get(r["code"])
        turn = None
        if f:
            turn = (f.get("f5", 0) + f.get("o5", 0)) > 0 and (f.get("f20", 0) + f.get("o20", 0)) < 0
        nm, mk = C.names.get(r["code"], (r["code"], None))
        out.append({"code": r["code"], "name": nm, "mkt": mk, "sector": C.sectors.get(r["code"], "기타"), "cand": r["cand"],
                    "g_dd": r["g_dd"], "g_pbr": r["g_pbr"], "g_profit": r["g_profit"], "dd": r_(r["dd"], 1), "pbr": r_(r["pbr"], 2),
                    "per": r_(r["per"], 1), "mcap": r_((r["mcap"] or 0) / 1e8, 0), "tv": r_((r["tv"] or 0) / 1e8, 1), "lab": r["lab"],
                    "rs": rs.get(r["code"]), "rs_p": rsp.get(r["code"]),
                    "flow": ({"f5": f.get("f5"), "o5": f.get("o5"), "f20": f.get("f20"), "o20": f.get("o20"), "turn": turn} if f else None)})
    out.sort(key=lambda x: (not x["cand"], x["pbr"] if x["pbr"] is not None else 99))          # 수급 전환은 검증 못 한 조건 — 순서에 안 쓴다
    el = [r for r in rows if r["elig"]]
    return {"d": d, "pbr_cut": r_(cut, 3), "n_rows": len(rows), "n_elig": len(el), "n_cand": sum(1 for x in out if x["cand"]),
            "n_dd": sum(1 for r in el if r["g_dd"]), "rows": out, "rs_n": len(rs), "flows_asof": fd, "flows_n": len(flows), "th": TH, "th_text": TH_TEXT}


# ---------------------------------------------------------------- 실행
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--full", action="store_true")
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--boot", type=int, default=G.NBOOT)
    ap.add_argument("--placebo", type=int, default=G.NPLACEBO)
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--codes", default="")
    a = ap.parse_args()
    t_all = time.time()
    built = dt.datetime.now().isoformat(timespec="seconds")
    data, meta = G.fetch_all(net=not a.offline)
    for k, m in meta.items():
        log("자료 %-8s %5d 줄  %s ~ %s" % (k, m["n"], m["from"], m["to"]))
    if not (data.get("kospi") and data.get("vix")):
        log("KOSPI · VIX 자료가 없어 멈춘다")
        sys.exit(2)
    kx = _json(os.path.join(CACHE, "price_idx", "KOSPI.json"))
    qx = _json(os.path.join(CACHE, "price_idx", "KOSDAQ.json"))
    codes = [c for c in a.codes.split(",") if c] or price_codes()
    t0 = time.time()
    px = load_price_dict(codes)
    F0 = G.build_frame(data, kx, qx, None)
    br = breadth(px, F0["d"])
    _save(os.path.join(a.out, "breadth.json"), dict(br, built=built, n_codes=len(px)))
    log("시장 폭 %d 일 · 마지막 %s (%.0f초)" % (len(br["d"]), br["asof"], time.time() - t0))
    t0 = time.time()
    R, F = G.run_index(data, meta, kx, qx, br, nboot=a.boot, nplacebo=a.placebo)
    log("지수 사건 연구 (%.0f초)" % (time.time() - t0))
    bchart = {"d": br["d"][::5], "above200": br["above200"][::5], "low52": br["low52"][::5]}
    t0 = time.time()
    C = Ctx(codes)
    L = latest(C, codes, F)
    log("최신 후보 %s — 적격 %d · 후보 %d (%.0f초)" % (L["d"], L["n_elig"], L["n_cand"], time.time() - t0))
    res = dict(R, built=built, mode="full" if a.full else "latest", breadth={"asof": br["asof"], "chart": bchart, "n_codes": len(px)}, latest=L,
               limits=["지수 사건은 겹침을 줄인 뒤라 많아야 수십 개, 같은 위기에 붙은 사건은 한 묶음으로 센다 — 구간이 넓다",
                       "KOSPI · KOSDAQ 은 가격지수(배당 빠짐, 해마다 1.5~2%) — 사건 · 평소 둘 다 빠져 비교는 공정하다. 달러 기준은 KOSPI ÷ 원/달러",
                       "2000-07 전 토요일 반일장은 뺐다(거래일 수가 시대마다 같아지게) · 2009-09 뒤 VIX3M 에 없는 VIX 날(미국 휴일의 얇은 값)도 뺐다",
                       "VIX 는 2003-09 에 계산법이 바뀌었고 그 전 값은 CBOE 가 거꾸로 계산해 채운 것이다",
                       "외국인 순매수는 시가총액 대비로 잰다 — 원화 금액은 시장이 커진 만큼 커져 시대끼리 비교가 안 된다",
                       "시장 폭 · 섹터 · 종목은 지금 살아 있는 회사만(생존 편향, 2011~) — 2011 년엔 500여 종목, 지금은 950여 종목",
                       "VKOSPI 는 공공데이터포털(금융위원회 지수시세정보)에서 2020-01 부터만 받을 수 있다 — 지금 판 · 'VKOSPI 30 첫 돌파'(탐색)는 그 기간뿐이고, 30년 사건 연구의 한국 변동성 사건은 KOSPI 20일 실현변동성(한발 늦다)으로 잰다",
                       "종목 수급(외국인 · 기관)은 최근 30일만 있어 과거 검증을 못 했다 — 표시만",
                       "여러 사건 × 기간 × 지수를 함께 보면 우연히 좋아 보이는 칸이 생긴다 — 판정 문장은 주 지표에만, 나머지는 q 로"])
    _save(os.path.join(a.out, "result.json"), res)
    if a.full:
        t0 = time.time()
        evd = {k: R["ev_dates"].get(k) or [] for k in BT_EVENTS}
        sec = sector_study(px, C.sectors, F, evd, nboot=min(a.boot, 3000))
        log("섹터 (%.0f초)" % (time.time() - t0))
        t0 = time.time()
        sb = screener_bt(C, codes, F, evd, nboot=min(a.boot, 3000))
        log("후보 검증 (%.0f초)" % (time.time() - t0))
        _save(os.path.join(a.out, "bt.json"), {"v": G.VERSION, "built": built, "events": list(BT_EVENTS), "h": list(BT_H), "start": START,
                                               "th": TH, "th_text": TH_TEXT, "groups": [[k, n] for k, n, _ in GROUPS], "sectors": sec, "screener": sb,
                                               "n_codes": len(codes), "n_series": len(C.ser)})
    log("끝 (%.0f초)" % (time.time() - t_all))


if __name__ == "__main__":
    main()
