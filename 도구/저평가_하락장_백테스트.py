# -*- coding: utf-8 -*-
"""
저평가 — 하락장 매수 백테스트 (2026-12-19). 규칙은 결과를 보기 전에 docs/저평가_하락장백테스트_설계.md 에 적었다.

KOSPI 낙폭 국면(1년 최고 종가 대비 −10% 첫날 시작 · −5% 위로 돌아오면 끝, 깊이 −20%↓ = 하락장)마다 세 진입일
  E1 −10% 첫날 · E2 −20% 첫날(하락장만) · E3 국면 안 저점 +10% 반등 첫날
의 신호일 s 에 — s 이하 종가와 s 까지 첫 접수된 분기 보고서만으로 — 저평가 네 관문을 다시 세운다(서버 _pipe_rows · _val_rank 그대로,
점수 = .cache/value/score.json). s 다음 KOSPI 거래일 b 종가에 같은 비중으로 사서 3 · 6 · 12개월(달력 91 · 182 · 365일) 뒤를 잰다.
같이 보는 것: 관찰(후보 중 등급 못 받음) · 후보 전체(세 관문) · 같은 표본 전 종목(같은 비중) · KOSPI · KOSDAQ.

한계 — 표본은 2026-10-01 시총 상위 1,000곳(상장폐지 0곳, 생존 편향 큼) · 점수 가중치는 이 기간 안 표본으로 골랐다(새 근거 아님) ·
공시 위험 · 증권사 상태는 과거로 못 돌려 빼고 센다 · 재무는 DART 마지막 판일 수 있다 · 수수료 · 슬리피지 무시.

실행: py -3.13 -X utf8 도구/저평가_하락장_백테스트.py            (회사별 분기 재료를 새로 만들고 잰다 — 수십 분, 네트워크 없음)
      py -3.13 -X utf8 도구/저평가_하락장_백테스트.py --report   (만들어 둔 재료로 다시 잰다 — 몇 분)
결과: .cache/value/crash_bt.json(화면 /api/value_crash 가 읽는다) · crash_bt_comp.json(재료)
"""
import os
import sys
import json
import time
import bisect
import datetime as dt
import functools

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.dirname(HERE)
CACHE = os.path.join(BASE, ".cache")
OUT_DIR = os.path.join(CACHE, "value")
OUT = os.path.join(OUT_DIR, "crash_bt.json")
COMP = os.path.join(OUT_DIR, "crash_bt_comp.json")
DOC = "docs/저평가_하락장백테스트_설계.md"
V = 1

EP = {"win": 252, "start": -0.10, "end": -0.05, "bear": -0.20, "bounce": 0.10, "from": "20130101"}
H = {"3m": 91, "6m": 182, "12m": 365}
THIN = 0.5                 # 판정할 수 있었던 회사가 주가 있는 표본의 이 몫 미만이면 평균에서 뺀다
STALE_Q = 240              # 기준 분기 말이 신호일보다 이 날수 넘게 앞이면 '묵은 재무'로 판정하지 않는다(백테스트에만 있는 문)
PER_MIN = 1.0              # PER 이 이보다 작으면 재무 단위 어긋남(시가총액 < 1년 순이익) — 판정하지 않고, PER 자기 역사에서도 뺀다(_pipe_rows per_ok 의 per ≥ 1 과 같다)
YEARS = list(range(2011, 2028))
ENTRY = [("E1", "−10% 첫날"), ("E2", "−20% 첫날"), ("E3", "저점 +10% 반등")]
GROUPS = ("val", "obs", "cand", "all", "kospi", "kosdaq")
KEEP = ("ni_ttm", "eps_ttm", "ni_yoy", "eps_yoy", "rev_yoy", "rev_ttm", "op_ttm", "per", "blog_yoy", "liab_yoy", "wip_yoy",
        "mp_yoy", "cyc", "debt", "eq_total", "capex_yoy", "roe", "roe_chg", "opm_pct", "cfo_ttm")
RULES_TEXT = [
    "국면: KOSPI 가 지난 252 거래일 최고 종가보다 10% 이상 내려선 첫날 시작, 고점 대비 −5% 위로 돌아오면 끝. 국면 안 최저가 −20% 이하면 하락장, 아니면 조정(이름은 끝난 뒤에야 안다).",
    "진입: E1 −10% 첫날 · E2 −20% 첫날(하락장만) · E3 그날까지 국면 최저 종가보다 10% 오른 첫날. 신호일 종가가 나온 뒤 판단하고 다음 거래일 종가에 산다.",
    "판정: 신호일까지 첫 접수된 분기 보고서와 신호일 이하 수정 종가만으로 저평가 네 관문을 다시 센다(지금 화면과 같은 코드 · 같은 점수표). 공시 위험 · 증권사 상태는 과거로 못 돌려 뺐다.",
    "수익: 같은 비중으로 사서 91 · 182 · 365일 뒤 이하 마지막 종가. 수수료 · 세금 · 슬리피지 없음.",
]
CAVEATS = [
    "사건이 몇 개뿐이다 — 평균 몇 개로 규칙을 믿을 수 없다. 같은 국면의 E1 · E2 · E3 은 겹친 돈이라 따로 센다.",
    "표본은 2026-10-01 시가총액 상위 1,000곳 — 지금 살아남아 커진 회사만, 그 사이 상장폐지된 회사는 0곳이다(생존 편향). 수익률 수준이 크게 부풀어 있어 KOSPI 보다 '같은 표본 전 종목'과의 차이를 먼저 본다.",
    "점수 항목 · 가중치는 2014~2025 공시일 표본의 12개월 수익률을 보고 골랐다 — 이 사건들도 그 기간 안이라 새 근거가 아니다(표본 안).",
    "수수료 · 세금 · 슬리피지를 무시했다. 한 사건에 산 종목이 적으면 몇 종목이 평균을 좌우한다.",
    "재무는 DART 마지막 판(정정 포함)일 수 있고, 분할 · 병합 보정은 지금 주식 수 기준이다.",
]


# ---------------------------------------------------------------- 날짜
@functools.lru_cache(maxsize=None)
def shift(d, days):
    return (dt.datetime.strptime(d, "%Y%m%d") + dt.timedelta(days=days)).strftime("%Y%m%d")


def qend(lab):
    y, q = int(lab[:4]), int(lab[5])
    return "%d%s" % (y, {1: "0331", 2: "0630", 3: "0930", 4: "1231"}[q])


def qn(lab):
    return int(lab[:4]) * 4 + int(lab[5])


# ---------------------------------------------------------------- 국면 — 지수 종가만(그날까지의 창). 결과를 보기 전에 고정
def episodes(dates, closes, p=EP):
    """KOSPI 낙폭 국면 목록. dd = 종가 ÷ 지난 win 거래일(그날 포함) 최고 종가 − 1.
    시작 = dd ≤ start 첫날, 끝 = dd > end 첫날(그날은 국면 밖). E1 = 시작 · E2 = dd ≤ bear 첫날 · E3 = 그날까지 국면 최저 × (1+bounce) 이상 첫날.
    자리는 dates 의 번호. 시작이 p['from'] 앞인 국면은 뺀다(그 전부터 이어진 국면은 그 날 '첫날'이 아니다)."""
    out, cur, n, w = [], None, len(closes), p["win"]
    for i in range(n):
        hi = max(closes[max(0, i - w + 1):i + 1])
        dd = closes[i] / hi - 1
        if cur is None:
            if dd <= p["start"]:
                cur = {"start": i, "low": i, "depth": dd, "E1": i, "E2": i if dd <= p["bear"] else None, "E3": None}
            continue
        if dd > p["end"]:
            cur["end"] = i
            out.append(cur)
            cur = None
            continue
        if closes[i] < closes[cur["low"]]:
            cur["low"] = i
        cur["depth"] = min(cur["depth"], dd)
        if cur["E2"] is None and dd <= p["bear"]:
            cur["E2"] = i
        if cur["E3"] is None and closes[i] >= closes[cur["low"]] * (1 + p["bounce"]):
            cur["E3"] = i
    if cur is not None:
        cur["end"] = None
        out.append(cur)
    for e in out:
        e["kind"] = "하락장" if e["depth"] <= p["bear"] else "조정"
        e["dd_at"] = {}
    return [e for e in out if dates[e["start"]] >= p["from"]]


def dd_series(closes, w=EP["win"]):
    return [closes[i] / max(closes[max(0, i - w + 1):i + 1]) - 1 for i in range(len(closes))]


# ---------------------------------------------------------------- 그날의 저평가 — s 까지 아는 것만
def known_labs(comp, s):
    """s 까지 첫 접수된 분기(접수일을 모르는 분기는 아는 것으로 치지 않는다)."""
    f = comp["filed"]
    return [l for l in comp["labs"] if f.get(l) and f[l] <= s]


def state_at(comp, px, s, rank_fn=None, spec=None, mp_skip=False, industry=None):
    """한 회사의 신호일 s 상태 — 서버 _val_one 과 같은 값(주가 · 재무는 s 까지). 주가가 없으면 None.
    돌려주는 것: judge(4분기 EPS 로 판정할 수 있었나) · fell(−25%↓) · cand(세 관문) · tier(저평가/관찰, cand 일 때)."""
    d, p = px["d"], px["p"]
    i = bisect.bisect_right(d, s) - 1
    if i < 0 or shift(d[i], 10) < s or not p[i]:
        return None
    now = p[i]
    lo = bisect.bisect_left(d, shift(s, -365))
    hi_i = max(range(lo, i + 1), key=lambda k: p[k])
    dd = (now / p[hi_i] - 1) * 100
    R = comp["R"]
    kl = known_labs(comp, s)
    lab = next((l for l in reversed(kl[-2:]) if (R.get(l) or {}).get("ni_ttm") is not None
                and (R.get(l) or {}).get("eps_ttm") is not None), None)
    if lab and qend(lab) < shift(s, -STALE_Q):
        lab = None
    et = R[lab].get("eps_ttm") if lab else None
    per = now / et if et and et > 0 else None
    bad = per is not None and per < PER_MIN          # 재무 단위 어긋남(LG 2016~18 EPS 70억 원 → PER 0.00001) — 판정하지 않는다
    out = {"code": comp["code"], "name": comp.get("name"), "price": now, "price_d": d[i], "dd": dd, "lab": lab,
           "judge": lab is not None and not bad, "bad_unit": bad, "fell": dd <= -25, "cand": False}
    if not out["fell"] or not out["judge"]:
        return out

    def back(days):
        k = bisect.bisect_right(d, shift(s, -days)) - 1
        return (now / p[k] - 1) * 100 if k >= 0 and p[k] else None
    x = R[lab]
    ni, ry = x.get("ni_ttm"), x.get("rev_yoy")
    hist = [R[l]["per"] for l in kl if qn(lab) - 40 <= qn(l) < qn(lab) and (R[l].get("per") or 0) >= PER_MIN]
    g = lambda k: (x[k] - ry) if x.get(k) is not None and ry is not None else None
    rev, op, cfo, eqt, debt = x.get("rev_ttm"), x.get("op_ttm"), x.get("cfo_ttm"), x.get("eq_total"), x.get("debt")
    nyoy = x.get("ni_yoy")
    out.update({
        "hi": p[hi_i], "hi_d": d[hi_i], "px_yoy": back(365), "ret3m": back(91), "ret1m": back(30),
        "per": per, "per_pct": (sum(1 for v in hist + [per] if v <= per) / (len(hist) + 1) * 100) if per and len(hist) >= 8 else None,
        "peg": per / min(max(nyoy, 1.0), 100.0) if per and nyoy is not None and nyoy > 0 else None,
        "ni4": ni, "ni_yoy": nyoy, "eps_yoy": x.get("eps_yoy"), "rev_yoy": ry,
        "opm": op / rev * 100 if (rev and op is not None and rev > 0) else None, "opm_pct": x.get("opm_pct"),
        "roe": x.get("roe"), "roe_chg": x.get("roe_chg"),
        "debt_eq": debt / eqt * 100 if (debt is not None and eqt and eqt > 0) else None,
        "cfo_ni": cfo / ni if (cfo is not None and ni and ni > 0) else None,
        "mp_yoy": None if mp_skip else x.get("mp_yoy"), "cyc": None if mp_skip else x.get("cyc"),
        "bgap": g("blog_yoy"), "lgap": g("liab_yoy"), "wgap": g("wip_yoy"), "capex_yoy": x.get("capex_yoy"),
        "industry": industry,
    })
    out["cand"] = bool(per and per <= 200 and nyoy is not None and nyoy >= -5)
    if out["cand"] and rank_fn is not None:
        rank_fn(out, spec)
    return out


# ---------------------------------------------------------------- 수익률
def hold_ret(px, b, days, last):
    """b 종가에 사서 b + days 이하 마지막 종가. b 에 종가가 없으면(그날 안 거래) None · 끝날이 자료 끝(last) 뒤면 'wait'.
    돌려줌: (수익률 %, 끊김 — 끝날 전 10일 넘게 시세가 없었나)."""
    d, p = px["d"], px["p"]
    i0 = bisect.bisect_left(d, b)
    if i0 >= len(d) or d[i0] != b or not p[i0]:
        return None
    end = shift(b, days)
    if end > last:
        return "wait"
    j = bisect.bisect_right(d, end) - 1
    return (p[j] / p[i0] - 1) * 100, shift(d[j], 10) < end


def mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def basket(pxs, codes, b, last):
    """같은 비중 바스켓 — {h: 평균 %} · {h: 끊김 수} · {h: 잰 종목 수}. 아직이면 그 h 는 None."""
    ret, cut, n = {}, {}, {}
    for h, days in H.items():
        if shift(b, days) > last:
            ret[h], cut[h], n[h] = None, 0, 0
            continue
        rs, c = [], 0
        for code in codes:
            r = hold_ret(pxs[code], b, days, last)
            if r is None or r == "wait":
                continue
            rs.append(r[0])
            c += r[1]
        ret[h], cut[h], n[h] = mean(rs), c, len(rs)
    return ret, cut, n


def idx_ret(px, b, last):
    out = {}
    for h, days in H.items():
        r = hold_ret(px, b, days, last)
        out[h] = None if r is None or r == "wait" else r[0]
    return out


def one_rets(px, b, last):
    out = {}
    for h, days in H.items():
        r = hold_ret(px, b, days, last)
        out[h] = None if r is None or r == "wait" else round(r[0], 2)
    return out


def evaluate_entry(comps, pxs, s, b, last, rank_fn, spec, meta, kospi, kosdaq):
    """한 진입(신호일 s · 사는 날 b) — 묶음별 바스켓 수익과 산 종목."""
    st = {}
    for code, comp in comps.items():
        px = pxs.get(code)
        if not px:
            continue
        m = meta.get(code) or {}
        r = state_at(comp, px, s, rank_fn, spec, mp_skip=m.get("mp_skip", False), industry=m.get("industry"))
        if r is not None:
            st[code] = r
    tradable = [c for c in st if hold_ret(pxs[c], b, 0, last) is not None]
    judge = [c for c in st if st[c]["judge"]]
    cand = [c for c in tradable if st[c]["cand"]]
    val = [c for c in cand if st[c].get("tier") == "저평가"]
    obs = [c for c in cand if st[c].get("tier") != "저평가"]
    e = {"s": s, "b": b, "n_univ": len(st), "n_trade": len(tradable), "n_judge": len(judge),
         "judge_share": round(len(judge) / len(st), 3) if st else 0, "n_fell": sum(1 for c in st if st[c]["fell"]),
         "n_cand": len(cand), "n_val": len(val), "n_obs": len(obs), "ret": {}, "cut": {}, "n_meas": {}}
    e["thin"] = e["judge_share"] < THIN
    for g, codes in (("val", val), ("obs", obs), ("cand", cand), ("all", tradable)):
        e["ret"][g], e["cut"][g], e["n_meas"][g] = basket(pxs, codes, b, last)
    e["ret"]["kospi"] = idx_ret(kospi, b, last)
    e["ret"]["kosdaq"] = idx_ret(kosdaq, b, last)
    e["picks"] = sorted(({"code": c, "name": st[c]["name"], "score": st[c].get("score"), "per": st[c].get("per"),
                          "dd": st[c]["dd"], "ni_yoy": st[c].get("ni_yoy"), "lab": st[c]["lab"], "ret": one_rets(pxs[c], b, last)}
                         for c in val), key=lambda x: -(x["score"] or 0))
    for x in e["picks"]:
        for k in ("score", "per", "dd", "ni_yoy"):
            x[k] = None if x[k] is None else round(x[k], 1)
    for g in e["ret"]:
        e["ret"][g] = {h: (None if v is None else round(v, 2)) for h, v in e["ret"][g].items()}
    return e


def summarize(events):
    """진입마다 — 사건 평균 · 차이 평균 · 이긴 사건 수. 자료 얇은 사건 · 아직인 기간은 뺀다."""
    out = {}
    for ek, _ in ENTRY:
        rows = [x for ev in events for x in ev["entries"] if x["e"] == ek and not x["thin"]]
        sm = {"n_events": len(rows), "mean": {}, "diff": {}, "wins": {}}
        for h in H:
            ok = [x for x in rows if x["ret"]["val"][h] is not None and x["n_val"] > 0]
            sm["mean"][h] = {g: (round(mean([x["ret"][g][h] for x in ok]), 2) if ok and mean([x["ret"][g][h] for x in ok]) is not None else None)
                             for g in GROUPS}
            sm["diff"][h], sm["wins"][h] = {}, {}
            for vs in ("kospi", "all", "obs"):
                ds_ = [x["ret"]["val"][h] - x["ret"][vs][h] for x in ok if x["ret"][vs][h] is not None]
                sm["diff"][h][vs] = round(mean(ds_), 2) if ds_ else None
                sm["wins"][h][vs] = [sum(1 for v in ds_ if v > 0), len(ds_)]
            sm["n"] = sm.get("n") or {}
            sm["n"][h] = len(ok)
        out[ek] = sm
    return out


def run(comps, pxs, meta, kospi, kosdaq, rank_fn, spec, fear_kdd20=None):
    """국면 → 진입 → 평가 → 결과 한 덩이."""
    dates, closes = kospi["d"], kospi["p"]
    last = dates[-1]
    eps = episodes(dates, closes)
    dds = dd_series(closes)
    events = []
    for ep in eps:
        ev = {"start": dates[ep["start"]], "end": dates[ep["end"]] if ep["end"] is not None else None, "ongoing": ep["end"] is None,
              "low_d": dates[ep["low"]], "depth": round(ep["depth"] * 100, 1), "kind": ep["kind"],
              "peak_d": None, "entries": []}
        lo = max(0, ep["start"] - EP["win"] + 1)
        ev["peak_d"] = dates[max(range(lo, ep["start"] + 1), key=lambda k: closes[k])]
        for ek, en in ENTRY:
            i = ep.get(ek)
            if i is None:
                continue
            if i + 1 >= len(dates):
                ev["entries"].append({"e": ek, "name": en, "s": dates[i], "b": None, "pending": True})
                continue
            x = evaluate_entry(comps, pxs, dates[i], dates[i + 1], last, rank_fn, spec, meta, kospi, kosdaq)
            x.update(e=ek, name=en, kospi_dd=round(dds[i] * 100, 1), kospi_close=closes[i])
            ev["entries"].append(x)
            print("  %s %s %s → 사는 날 %s · 후보 %d · 저평가 %d · 판정 몫 %.0f%%" % (ev["start"], ek, dates[i], dates[i + 1], x["n_cand"], x["n_val"],
                                                                     x["judge_share"] * 100), flush=True)
        events.append(ev)
    return {"v": V, "at": time.time(), "built": dt.datetime.now().strftime("%Y-%m-%d %H:%M"), "doc": DOC,
            "rules": dict(EP, h=H, thin=THIN, stale_q=STALE_Q), "rules_text": RULES_TEXT, "caveats": CAVEATS,
            "entries": [{"key": k, "name": n} for k, n in ENTRY], "last": last,
            "universe": {"n": len(comps), "src": "종목.txt — 2026-10-01 네이버 시가총액 상위 1,000곳(수집한 회사)", "delisted": 0},
            "score_spec": (spec or {}).get("weights"), "fear_kdd20": fear_kdd20 or [],
            "events": events, "summary": summarize([e for e in events])}


# ---------------------------------------------------------------- 재료(서버 모듈이 필요한 곳)
def load_server():
    import importlib.util as ilu
    os.chdir(BASE)
    sp = ilu.spec_from_file_location("srv_crash", os.path.join(BASE, "서버.py"))
    S = ilu.module_from_spec(sp)
    argv, sys.argv = sys.argv, ["x"]
    sp.loader.exec_module(S)
    sys.argv = argv
    S.INDEX.update(json.load(open(S.INDEX_PATH, encoding="utf-8")))
    FIN = S.FIN
    orig = FIN.fetch_statement

    def cached_only(corp_code, year, reprt_code, fs_div="CFS"):       # 네트워크 차단 — 캐시에 있는 재무 응답만
        path = os.path.join(FIN.FIN_DIR, "%s_%s_%s_%s.json" % (corp_code, year, reprt_code, fs_div))
        if not os.path.exists(path):
            return {"status": "013", "list": []}
        return orig(corp_code, year, reprt_code, fs_div)
    FIN.fetch_statement = cached_only
    return S


def read_px(S, code):
    try:
        with open(os.path.join(CACHE, "price", code + ".json"), encoding="utf-8") as fh:
            pr = json.load(fh)
    except Exception:
        return None
    if not pr:
        return None
    ks = sorted(pr)
    adj = S.SYN._adjusted(pr, ks) if S.SYN is not None else [pr[k] for k in ks]
    return {"d": ks, "p": [float(v) for v in adj]}


def read_idx(name):
    with open(os.path.join(CACHE, "price_idx", name + ".json"), encoding="utf-8") as fh:
        s = json.load(fh)
    ks = sorted(s)
    return {"d": ks, "p": [float(s[k]) for k in ks]}


def prep_one(S, c, px):
    """회사 하나의 분기 재료 — {code, name, labs, filed(첫 접수일), R(분기 값 중 쓰는 것만)}."""
    code = c["code"]
    corp = S.corp_code_of(code)
    if not corp or not px:
        return None
    FIN = S.FIN
    try:
        mi = FIN.statement_matrix(corp, YEARS, "IS", "q")
        mb = FIN.statement_matrix(corp, YEARS, "BS", "q")
        mc = FIN.statement_matrix(corp, YEARS, "CF", "q")
    except Exception:
        return None
    try:
        blog = S.BACK.company_series(c, S.read_section, max_reports=80) if S.BACK is not None else []
    except Exception:
        blog = []
    macro = None
    if S.MACRO is not None:
        try:
            macro = S.MACRO.for_company(corp, FIN.API_KEY, net=False)
        except Exception:
            macro = None
    pxi = {"d": [int(k) for k in px["d"]], "p": px["p"], "r": px["p"]}
    try:
        pr = S._pipe_rows(c, mi, mb, mc, px=pxi, blog_pts=blog, macro=macro)
    except Exception:
        return None
    if not pr:
        return None
    filed = {}
    for r in c["reports"]:
        y, m = r["stamp"].split("-")
        if not r["tag"] and m in S.Q_OF_MONTH:
            lab = "%sQ%d" % (y, S.Q_OF_MONTH[m])
            filed[lab] = min(filed.get(lab, "99999999"), r["rcept"][:8])
    R = {}
    for lab in pr["labs"]:
        x = pr["rows"][lab]
        R[lab] = {k: (round(x[k], 6) if isinstance(x.get(k), float) else x.get(k)) for k in KEEP if x.get(k) is not None}
    return {"code": code, "name": c["name"], "labs": pr["labs"], "filed": {l: filed[l] for l in pr["labs"] if l in filed}, "R": R}


def build_comps(S, pxs):
    from concurrent.futures import ThreadPoolExecutor, as_completed
    cos = list(S.INDEX["companies"])
    out, k = {}, 0
    with ThreadPoolExecutor(max_workers=8) as ex:
        futs = {ex.submit(prep_one, S, c, pxs.get(c["code"])): c["code"] for c in cos}
        for f in as_completed(futs):
            k += 1
            try:
                r = f.result()
            except Exception:
                r = None
            if r:
                out[r["code"]] = r
            if k % 50 == 0:
                print("  재료 %d/%d" % (k, len(futs)), flush=True)
    os.makedirs(OUT_DIR, exist_ok=True)
    tmp = COMP + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump({"v": V, "built": time.time(), "years": [YEARS[0], YEARS[-1]], "comps": out}, fh, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, COMP)
    return out


def fear_dates():
    try:
        with open(os.path.join(CACHE, "공포", "result.json"), encoding="utf-8") as fh:
            ev = (json.load(fh).get("ev_dates") or {}).get("kdd20") or []
        return [x for x in ev if (x.get("sig") or "") >= EP["from"]]
    except Exception:
        return []


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    t0 = time.time()
    S = load_server()
    pxs = {c["code"]: read_px(S, c["code"]) for c in S.INDEX["companies"]}
    pxs = {k: v for k, v in pxs.items() if v}
    if "--report" in sys.argv and os.path.exists(COMP):
        with open(COMP, encoding="utf-8") as fh:
            comps = json.load(fh)["comps"]
        print("재료 %d곳 읽음" % len(comps), flush=True)
    else:
        print("재료 만드는 중 — %d곳" % len(pxs), flush=True)
        comps = build_comps(S, pxs)
        print("재료 %d곳 (%.0f초)" % (len(comps), time.time() - t0), flush=True)
    spec = S._val_score_spec()
    smap = (S.sector_map() or {}).get("stocks", {})
    meta = {c: {"industry": (smap.get(c.upper(), {}) or {}).get("industry"), "mp_skip": c in S.VAL_MP_SKIP} for c in comps}
    res = run(comps, {k: pxs[k] for k in comps if k in pxs}, meta, read_idx("KOSPI"), read_idx("KOSDAQ"), S._val_rank, spec, fear_dates())
    res["secs"] = round(time.time() - t0)
    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(res, fh, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, OUT)
    print("\n== 요약(자료 얇은 사건 뺌) — 저평가 같은 비중", flush=True)
    for ek, en in ENTRY:
        sm = res["summary"][ek]
        for h in H:
            m, df, w = sm["mean"][h], sm["diff"][h], sm["wins"][h]
            if not sm["n"].get(h):
                continue
            print("  %s %-10s %3s 사건 %d  저평가 %s  전 종목 %s  KOSPI %s  관찰 %s | − KOSPI %s(%d/%d) − 전 종목 %s(%d/%d) − 관찰 %s(%d/%d)" % (
                ek, en, h, sm["n"][h], m["val"], m["all"], m["kospi"], m["obs"], df["kospi"], *w["kospi"], df["all"], *w["all"], df["obs"], *w["obs"]))
    print("끝 %.0f초 → %s" % (time.time() - t0, OUT), flush=True)


if __name__ == "__main__":
    main()
