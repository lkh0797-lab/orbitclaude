# -*- coding: utf-8 -*-
"""
분기 발굴 — 분기 보고서의 표 숫자로 고른 아이디어 (2026-12-18, 설계 · 사전 등록 docs/분기발굴_설계.md)

회사마다 가장 최근 정기보고서를 공시일 기준으로 판정한다. 규칙은 분기 변화 파이프라인(서버._pipe_rows)의 문턱 그대로다.
  더하기 칩  P1 잔고 − 매출 ≥ +15%p · P2 재고+계약자산 − 매출 ≥ +20%p(앞단도 늘음) ·
             P3 업종 재고 순환 ≥ +10%p · 회사 매출 ≤ +5% · P4 수출물가 ≥ +10% · 회사 매출 ≤ +5%
  빼기 칩    N1 잔고 − 매출 ≤ −15%p · N2 순이익 − 주가 ≤ −30%p(가격이 앞서 감) · N3 PER 자기 역사 상위 30%
  아이디어 = 더하기 하나 이상 · 빼기 없음. 칩 수로 줄 세우지 않는다(사전 등록 H2 실패) — 공시일 새것 먼저.
판정할 수 없는 칩(재료 없음)은 '안 켜짐'. 주가 칩(N2 · N3)은 검증과 같게 공시일 값으로 본다 — 지금 값은 참고(now)로만.

실행
  python 도구/분기발굴.py                    최신 판(.cache/분기발굴/latest.json) + 실전 기록(forward/YYYYMMDD.json, 그날 첫 기록만)
  python 도구/분기발굴.py --codes 005930,…   몇 곳만(기록 안 남김)
  python 도구/분기발굴.py --bt               아이디어 묶음의 과거 성적(.cache/quarter/bt_panel.json → bt.json). 서버를 안 읽는다
  python 도구/분기발굴.py --full             과거 성적 → 판(서버 밤 갱신이 bt.json 이 7일 넘게 묵었을 때)
판(latest.json)의 pipes = 판에 오른 회사(아이디어 · 빠진 곳 · 잔고 마름)의 12분기 숫자 — 카드가 쓴다(서버는 계산 안 함).
  --out 폴더 · --forward 폴더(기록 폴더를 따로) · --today YYYYMMDD(시험)
재무는 캐시만 읽는다(도구/분기변화_백테스트.py 를 불러 그 네트워크 차단 · 주가 · 보정 함수를 그대로 쓴다).
한계 — 지금 상장된 회사만(생존 편향) · 과거 성적은 규칙을 찾은 그 패널 안(낙관적) — 진짜 시험은 실전 기록.
"""
import os
import re
import sys
import json
import time
import random
import bisect
import datetime as dt
import statistics as st
import importlib.util

VERSION = 1
HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.dirname(HERE)
OUT = os.path.join(BASE, ".cache", "분기발굴")
PANEL = os.path.join(BASE, ".cache", "quarter", "bt_panel.json")
QBT_REPORT = os.path.join(BASE, ".cache", "quarter", "bt_report.json")
SPLIT = "20200101"
STALE_DAYS = 140                 # 가장 최근 공시가 이보다 묵으면 '재료 묵음'(한 철 + 여유) — 아이디어 목록에 안 올린다
FWD_RE = re.compile(r"^(\d{8})\.json$")             # Drive 겹침 사본('… (1).json') · 임시 파일은 맞지 않는다
FWD_LOOK = 40


# ---------------------------------------------------------------- 칩 — 도구/분기변화_백테스트.py RULES · RULES_IN 과 같은 문턱
def gap(r, k):
    return r[k] - r["rev_yoy"] if r.get(k) is not None and r.get("rev_yoy") is not None else None


def _p1(r):
    g = gap(r, "blog_yoy")
    return None if g is None else g >= 15


def _p2(r):      # RULES '재고+계약자산 > 매출 +20%p · 앞단도 늘음' 그대로(… or -1e9 까지)
    g = gap(r, "wip_yoy")
    return None if g is None else (g >= 20 and any((gap(r, k) or -1e9) >= 0 for k in ("blog_yoy", "liab_yoy")))


def _p3(r):
    if r.get("cyc") is None or r.get("rev_yoy") is None:
        return None
    return r["cyc"] >= 10 and r["rev_yoy"] <= 5


def _p4(r):
    if r.get("mp_yoy") is None or r.get("rev_yoy") is None:
        return None
    return r["mp_yoy"] >= 10 and r["rev_yoy"] <= 5


def _n1(r):
    g = gap(r, "blog_yoy")
    return None if g is None else g <= -15


def _n2(r):
    if r.get("ni_yoy") is None or r.get("px_yoy") is None:
        return None
    return r["ni_yoy"] - r["px_yoy"] <= -30


def _n3(r):
    return None if r.get("per_pct") is None else r["per_pct"] >= 70


# (id, 짧은 이름, 설명, 판정, 분기 변화 bt_report 의 규칙 이름)
POS = [("P1", "잔고", "수주잔고 증가율 − 매출 증가율 ≥ +15%p", _p1, "잔고 > 매출 +15%p"),
       ("P2", "생산", "재고+계약자산 증가율 − 매출 증가율 ≥ +20%p · 잔고나 선수금도 매출만큼 늘음", _p2,
        "재고+계약자산 > 매출 +20%p · 앞단도 늘음"),
       ("P3", "업황 재고 순환", "업종 출하 − 재고 증가율 ≥ +10%p · 회사 매출 전년 대비 ≤ +5%", _p3,
        "업황 회복 · 회사 매출 아직(재고 순환 +10%p↑ · 매출 +5%↓)"),
       ("P4", "수출물가", "업종 수출물가 전년 대비 ≥ +10% · 회사 매출 ≤ +5%", _p4,
        "업종 가격 상승 · 회사 매출 아직(수출물가 +10%↑ · 매출 +5%↓)")]
NEG = [("N1", "잔고 마름", "수주잔고 증가율 − 매출 증가율 ≤ −15%p", _n1, "잔고 < 매출 −15%p"),
       ("N2", "가격 앞섬", "순이익 증가율 − 주가 1년 수익률 ≤ −30%p", _n2, "순이익 − 주가 ≤ −30%p (앞서 감)"),
       ("N3", "PER 역사 상위", "공시일 PER 이 자기 역사(최근 10년) 상위 30%", _n3, "PER 자기 역사 상위 30%")]


def coverage(rows):
    """칩마다 판정할 수 있었던 회사 수 — 재료(본문 잔고 · 업황 · 주가)가 빠지면 칩이 소리 없이 '안 켜짐'이 되므로 판에 싣는다."""
    return {cid: sum(1 for r in rows if f(r) is not None) for cid, _, _, f, _ in POS + NEG}


def judge(r):
    """한 행 판정 — {pos, neg, evaluable, idea}. evaluable = 더하기 칩 가운데 하나라도 판정할 수 있음(사전 등록 표본)."""
    pv = [(cid, f(r)) for cid, _, _, f, _ in POS]
    nv = [(cid, f(r)) for cid, _, _, f, _ in NEG]
    pos = [c for c, v in pv if v is True]
    neg = [c for c, v in nv if v is True]
    ev = any(v is not None for _, v in pv)
    return {"pos": pos, "neg": neg, "evaluable": ev, "idea": ev and bool(pos) and not neg}


# ---------------------------------------------------------------- 과거 성적 (--bt) — 0단계 시험과 같은 계산
def boot(rows, fn, n=500, seed=7):
    """회사 단위 부트스트랩 90% 구간(도구/억울_백테스트.boot 와 같다)."""
    firms = sorted({r["code"] for r in rows})
    by = {}
    for r in rows:
        by.setdefault(r["code"], []).append(r)
    rnd = random.Random(seed)
    vals = sorted(v for v in (fn([x for f in (rnd.choice(firms) for _ in firms) for x in by[f]]) for _ in range(n)) if v is not None)
    return (vals[int(len(vals) * .05)], vals[int(len(vals) * .95)]) if vals else (None, None)


def contrast(rs, flag, y="ex12m", nboot=500):
    """flag 행 − 나머지, 중앙값 차이 · 회사 부트스트랩 90% · 앞/뒤 기간 · 통과(차 > 0 · 아래끝 > 0 · 앞뒤 > 0)."""
    rs = [dict(r, _f=bool(flag(r))) for r in rs if r.get(y) is not None]
    on = [r[y] for r in rs if r["_f"]]
    off = [r[y] for r in rs if not r["_f"]]

    def diff(sub):
        a = [r[y] for r in sub if r["_f"]]
        b = [r[y] for r in sub if not r["_f"]]
        return st.median(a) - st.median(b) if len(a) >= 8 and len(b) >= 8 else None
    d = diff(rs)
    lo, hi = boot(rs, diff, n=nboot) if nboot and d is not None else (None, None)
    e = diff([r for r in rs if r["t"] < SPLIT])
    l = diff([r for r in rs if r["t"] >= SPLIT])
    ok = None if None in (d, lo, e, l) else (d > 0 and lo > 0 and e > 0 and l > 0)
    return {"n_on": len(on), "firms_on": len({r["code"] for r in rs if r["_f"]}), "n_off": len(off),
            "on": st.median(on) if on else None, "off": st.median(off) if off else None,
            "hit_on": sum(v > 0 for v in on) / len(on) * 100 if on else None,
            "hit_off": sum(v > 0 for v in off) / len(off) * 100 if off else None,
            "diff": d, "ci": [lo, hi], "early": e, "late": l, "pass": ok}


def bt_stats(panel, nboot=500):
    """사전 등록 H1 · H2 · H3 + 보조. panel = 도구/분기변화_백테스트.py 의 bt_panel 행들."""
    U = []
    for r in panel:
        if r.get("ex12m") is None:
            continue
        j = judge(r)
        if j["evaluable"]:
            U.append(dict(r, _j=j))
    idea = lambda r: r["_j"]["idea"]
    out = {"v": VERSION, "at": time.strftime("%Y-%m-%d %H:%M"), "panel": len(panel), "universe": len(U),
           "firms": len({r["code"] for r in U}), "dates": [min((r["date"] for r in U), default=None), max((r["date"] for r in U), default=None)]}
    out["H1"] = contrast(U, idea, nboot=nboot)
    out["H2"] = contrast([r for r in U if idea(r)], lambda r: len(r["_j"]["pos"]) >= 2, nboot=nboot)
    out["H3"] = contrast([r for r in U if r["_j"]["pos"]], lambda r: not r["_j"]["neg"], nboot=nboot)
    out["rev4"] = contrast(U, idea, y="drev4", nboot=min(nboot, 200))
    out["m6"] = contrast(U, idea, y="ex6m", nboot=min(nboot, 200))
    cheap = [r for r in U if r.get("per_pct") is not None and (idea(r) or r["per_pct"] <= 30)]
    out["vs_cheap"] = contrast(cheap, idea, nboot=min(nboot, 200))
    yrs = {}
    for y in sorted({r["t"][:4] for r in U}):
        a = [r["ex12m"] for r in U if r["t"][:4] == y and idea(r)]
        b = [r["ex12m"] for r in U if r["t"][:4] == y and not idea(r)]
        yrs[y] = {"n": len(a), "diff": (st.median(a) - st.median(b)) if len(a) >= 8 and len(b) >= 8 else None}
    out["years"] = yrs
    seas = {}
    for r in U:
        if idea(r):
            seas.setdefault(r["lab"], set()).add(r["code"])
    out["per_season"] = {k: len(v) for k, v in sorted(seas.items())}
    # 화면 규칙 — 사전 등록 1절 '결과에 따라 할 것'
    out["rules"] = {"idea": bool(out["H1"]["pass"]), "rank_by_chips": bool(out["H2"]["pass"]), "neg_filter": bool(out["H3"]["pass"])}
    return out


# ---------------------------------------------------------------- 4단계 (--bt4) — 사전 등록 docs/분기발굴_설계.md 9절 그대로
VC_DIR = os.path.join(BASE, ".cache", "밸류체인")
LINK_DAYS = 730                   # 공급 관계를 '아는' 기간 — 그 연간 보고서 접수일이 t 이전 730일 안


def qprev(lab):
    y, q = int(lab[:4]), int(lab[5])
    return "%dQ4" % (y - 1) if q == 1 else "%dQ%d" % (y, q - 1)


def mark_streak(panel):
    """행마다 _idea(판정) · _prev(같은 회사 바로 앞 분기 행이 있나 · 그 행이 아이디어였나) · _run(이어진 철 수, 아이디어 행만)."""
    by = {}
    for r in panel:
        by[(r["code"], r["lab"])] = r
    for r in panel:
        r["_idea"] = judge(r)["idea"]
    for r in sorted(panel, key=lambda x: (x["code"], x["lab"])):
        p = by.get((r["code"], qprev(r["lab"])))
        r["_prev"] = None if p is None else bool(p["_idea"])
        r["_run"] = ((p.get("_run") or 0) + 1 if p is not None and p["_idea"] else 1) if r["_idea"] else 0
    return panel


def _norm_name(s):
    return re.sub(r"\(주\)|㈜|주식회사|\(유\)|\s", "", s or "").lower()


def vc_links(companies, vc_dir=VC_DIR):
    """연간 밸류체인 표에서 상장 회사끼리의 공급 관계 — [(사는 쪽, 파는 쪽, 보고서 접수일)].
    A 의 매입처 표에 B → (A, B), A 의 매출처 표에 B → (B, A). 반기 부분 칸은 안 쓴다. 이름은 완전 일치만."""
    names = {}
    for c in companies:
        if c.get("code") and c.get("name"):
            names.setdefault(_norm_name(c["name"]), set()).add(c["code"])
    out = set()
    for c in companies:
        a = c.get("code")
        j = _json(os.path.join(vc_dir, "%s.json" % a)) if a else None
        for y, yd in ((j or {}).get("years") or {}).items():
            if not isinstance(yd, dict) or yd.get("partial"):
                continue
            d = str(yd.get("rcept") or "")[:8]
            if not re.fullmatch(r"\d{8}", d):
                continue
            for x in yd.get("customers") or []:
                if isinstance(x, dict) and x.get("kind") == "named":
                    for b in names.get(_norm_name(x.get("name")), ()):
                        if b != a:
                            out.add((b, a, d))
            for m in yd.get("materials") or []:
                for s in (m.get("suppliers") or []) if isinstance(m, dict) else []:
                    for b in names.get(_norm_name((s or {}).get("name") if isinstance(s, dict) else None), ()):
                        if b != a:
                            out.add((a, b, d))
    return sorted(out)


def suppliers_at(links, buyer, t):
    """t 에 알 수 있던 buyer 의 상장 공급처 — 보고서 접수일 ≤ t 이고 t 이전 LINK_DAYS 안."""
    lo = (dt.datetime.strptime(t, "%Y%m%d") - dt.timedelta(days=LINK_DAYS)).strftime("%Y%m%d")
    return sorted({s for b, s, d in links.get(buyer, ()) if lo <= d <= t})


def bt_step4(panel, links, exfn, nboot=500):
    """H4 · H4r · H5 + 보조. links = vc_links 결과, exfn(code, t) = t 다음 그 회사 거래일부터 12개월 초과수익(없으면 None)."""
    mark_streak(panel)
    U = [r for r in panel if r.get("ex12m") is not None and judge(r)["evaluable"]]
    out = {"v": VERSION, "at": time.strftime("%Y-%m-%d %H:%M"), "universe": len(U)}
    I = [r for r in U if r["_idea"] and r["_prev"] is not None]
    out["H4"] = contrast(I, lambda r: not r["_prev"], nboot=nboot)
    out["H4r"] = contrast(I, lambda r: r["_prev"], nboot=nboot)
    runs = {}
    for r in U:
        if r["_idea"]:
            k = "3+" if r["_run"] >= 3 else str(r["_run"])
            runs.setdefault(k, []).append(r["ex12m"])
    out["runs"] = {k: {"n": len(v), "med": st.median(v)} for k, v in sorted(runs.items())}
    by = {}
    for b, s, d in links:
        by.setdefault(b, []).append((b, s, d))
    pairs = []
    for r in U:
        for s in suppliers_at(by, r["code"], r["date"]):
            v = exfn(s, r["date"])
            if v is not None:
                pairs.append({"code": s, "buyer": r["code"], "t": r["t"], "ex12m": v, "_f": r["_idea"],
                              "_dem": bool({"P1", "P2"} & set(judge(r)["pos"]))})
    f = lambda r: r["_f"]
    out["H5"] = contrast(pairs, f, nboot=nboot)
    out["H5_n"] = {"pairs": len(pairs), "buyers": len({p["buyer"] for p in pairs}), "suppliers": len({p["code"] for p in pairs}),
                   "idea_buyers": len({p["buyer"] for p in pairs if p["_f"]})}
    top = [b for b, _ in sorted(((b, sum(1 for p in pairs if p["buyer"] == b)) for b in {p["buyer"] for p in pairs}),
                                key=lambda x: -x[1])[:3]]
    out["H5_top3"] = top
    out["H5_wo_top3"] = contrast([p for p in pairs if p["buyer"] not in top], f, nboot=min(nboot, 200))
    out["H5_demand"] = contrast([p for p in pairs if p["_dem"] or not p["_f"]], f, nboot=min(nboot, 200))
    out["decide"] = {"new_badge": bool(out["H4"]["pass"]), "run_badge": bool(out["H4r"]["pass"]), "spill": bool(out["H5"]["pass"])}
    return out


def spill_of(ideas, links, ev, asof, names):
    """판의 아이디어 회사마다 지금 아는 상장 공급처 → ([{code, name, ind, buyers[{code, name, pos}], self{idea, pos, neg}}], {사는 쪽: [공급처]}).
    공급처는 사는 아이디어 회사가 많은 순, 같으면 코드 순. 사전 등록 H5 가 통과해 화면에 싣는다(9-1절)."""
    by = {}
    for b, s, d in links:
        by.setdefault(b, []).append((b, s, d))
    sup, of = {}, {}
    for r in ideas:
        ss = suppliers_at(by, r["code"], asof)
        if ss:
            of[r["code"]] = ss
        for s in ss:
            e = sup.setdefault(s, {"code": s, "name": names.get(s, {}).get("name"), "ind": names.get(s, {}).get("ind") or "", "buyers": []})
            e["buyers"].append({"code": r["code"], "name": r.get("name"), "pos": r.get("pos") or []})
    for s, e in sup.items():
        me = ev.get(s)
        e["self"] = {"idea": bool(me.get("live")), "pos": me.get("pos") or [], "neg": me.get("neg") or []} if me else None
    return sorted(sup.values(), key=lambda e: (-len(e["buyers"]), e["code"])), of


def run_bt4(out, panel_path=PANEL):
    """4단계 시험 → out/bt4.json. 주가는 분기 변화 도구(QB.W)의 캐시."""
    panel = _json(panel_path)
    if not isinstance(panel, list) or not panel:
        print("분기 변화 패널이 없다", flush=True)
        return 2
    QB = load_qb()
    W = QB.W
    links = vc_links(QB.S.INDEX["companies"])

    def exfn(code, t):
        t1 = W.next_day(code, t)
        if t1 is None:
            return None
        a = W.ret(code, t1, W.shift(t1, 365))
        b = W.grp_ret("__all__", t1, W.shift(t1, 365))
        return a - b if a is not None and b is not None else None
    res = bt_step4(panel, links, exfn)
    res["links"] = len(links)
    _write_json(os.path.join(out, "bt4.json"), res)
    f = lambda v: "—" if v is None else "%+.1f" % v
    for k in ("H4", "H4r", "H5", "H5_wo_top3", "H5_demand"):
        h = res[k]
        ci = h.get("ci") or [None, None]
        print("%-10s %s곳 %s건 vs %s건 · 차 %s [%s, %s] 앞 %s 뒤 %s · 통과 %s" % (
            k, h["firms_on"], h["n_on"], h["n_off"], f(h["diff"]), f(ci[0]), f(ci[1]), f(h["early"]), f(h["late"]), h["pass"]), flush=True)
    print("이어진 철 수 %s · 짝 %s · 상위 사는 쪽 %s" % (res["runs"], res["H5_n"], res["H5_top3"]), flush=True)
    return 0


# ---------------------------------------------------------------- 최신 행 — 도구/분기변화_백테스트.one 과 같은 계산(미래 수익률만 뺌)
PIPE_KEYS = ("rev_ttm", "rev_yoy", "op_ttm", "ni_ttm", "ni_yoy", "blog", "blog_yoy", "liab", "liab_yoy", "wip", "wip_yoy",
             "per", "px", "opm_ttm", "mp_yoy", "cyc")
def matrix(QB, c, corp, stmt, n, src=None):
    """분기 변화 탭(서버._qtr_pipe → matrix_cached)이 쓰는 매트릭스 캐시를 먼저 읽는다 — 회사마다 3개 파일(원장 ~100개 대신).
    최신 보고서 접수번호(sig)가 다르면(그 뒤 새 보고서) 원장 캐시로 다시 짠다(네트워크는 QB 가 막음). 캐시에 쓰지 않는다."""
    S = QB.S
    p = os.path.join(S.CACHE_DIR, "matrix", "%s_%s_q_%d.json" % (c["code"], stmt, n))
    sig = c["reports"][-1]["rcept"] if c.get("reports") else ""
    j = _json(p)
    if isinstance(j, dict) and j.get("sig") == sig and isinstance(j.get("periods"), list) and not j.get("transient"):
        if src is not None:
            src["cache"] = src.get("cache", 0) + 1
        return j
    if src is not None:
        src["raw"] = src.get("raw", 0) + 1
    this = dt.date.today().year
    return QB.FIN.statement_matrix(corp, list(range(this - n + 1, this + 1)), stmt, "q")


def rows_for(QB, c, max_reports=28, src=None):
    """한 회사의 공시된 분기마다 행 — one() 과 같은 값(공시일 PER · 자기 역사 백분위 · PEG · 1년 주가) + 지금 참고값.
    재무 햇수는 분기 변화 탭과 같다(손익 10년 · 재무상태 · 현금흐름 6년) — 검증 패널(2014~)보다 PER 역사가 짧을 수 있다.
    max_reports: 본문 수주잔고를 읽을 최근 보고서 수(화면 _pipe_rows 기본 28 — 최근 분기의 전년 대비에는 충분)."""
    S, W = QB.S, QB.W
    code = c["code"]
    corp = S.corp_code_of(code)
    px = QB.prices(code)
    if not corp or not px:
        return []
    try:
        mi = matrix(QB, c, corp, "IS", getattr(S, "IS_YEARS", 10), src)
        mb = matrix(QB, c, corp, "BS", getattr(S, "QTR_YEARS", 6), src)
        mc = matrix(QB, c, corp, "CF", getattr(S, "QTR_YEARS", 6), src)
    except Exception:
        return []
    try:
        blog = S.BACK.company_series(c, S.read_section, max_reports=max_reports) if S.BACK is not None else []
    except Exception:
        blog = []
    macro = None
    if S.MACRO is not None:
        try:
            macro = S.MACRO.for_company(corp, QB.FIN.API_KEY)
        except Exception as e:          # 업황 자료가 없으면 P3 · P4 가 '안 켜짐'이 된다 — 조용히 넘기지 않고 센다(coverage · macro_err)
            macro = None
            if src is not None:
                src["macro_err"] = src.get("macro_err", 0) + 1
                src.setdefault("macro_msg", "%s: %s" % (type(e).__name__, str(e)[:160]))
    pr = S._pipe_rows(c, mi, mb, mc, px=px, blog_pts=blog, macro=macro)
    if not pr:
        return []
    labs, R = pr["labs"], pr["rows"]
    filed = {}
    for r in c["reports"]:
        y, m = r["stamp"].split("-")
        if not r["tag"] and m in S.Q_OF_MONTH:
            lab = "%sQ%d" % (y, S.Q_OF_MONTH[m])
            filed[lab] = min(filed.get(lab, "99999999"), r["rcept"][:8])
    qn = QB.qn
    # 카드용 12분기 파이프라인(분기 말 숫자 — 판정엔 안 씀). 줄마다 같은 목록을 가리킨다(복사 없음)
    pipe = [dict({k: _r1(R[l].get(k)) for k in PIPE_KEYS}, lab=l, filed=filed.get(l)) for l in labs[-12:]]
    out = []
    for lab in labs:
        t = filed.get(lab)
        if not t or t < "20140101":
            continue
        r = R[lab]
        p_adj = QB.adj_at(px, t)
        et = r.get("eps_ttm")
        per = p_adj / et if p_adj and et and et > 0 else None
        hist = [R[l]["per"] for l in labs if qn(l) < qn(lab) and qn(l) >= qn(lab) - 40 and (R[l].get("per") or 0) > 0]
        per_pct = (sum(1 for v in hist + [per] if v <= per) / (len(hist) + 1) * 100) if per and len(hist) >= 8 else None
        g = r.get("ni_yoy")
        peg = per / min(max(g, 1.0), 100.0) if per and g is not None and g > 0 else None
        row = {"code": code, "lab": lab, "t": t[:6] + "15", "date": t,
               "rev_yoy": r.get("rev_yoy"), "blog_yoy": r.get("blog_yoy"), "liab_yoy": r.get("liab_yoy"), "wip_yoy": r.get("wip_yoy"),
               "capex_yoy": r.get("capex_yoy"), "ni_yoy": g, "px_yoy": W.ret(code, W.shift(t, -365), t), "per": per, "per_pct": per_pct,
               "peg": peg, "opm_pct": r.get("opm_pct"), "mp_yoy": r.get("mp_yoy"), "cyc": r.get("cyc"),
               # 카드용 숫자(판정엔 안 씀)
               "blog": r.get("blog"), "cover": r.get("cover"), "rev_ttm": r.get("rev_ttm"), "op_ttm": r.get("op_ttm"),
               "ni_ttm": r.get("ni_ttm"), "eps_ttm": et, "_hist": hist, "_pipe": pipe}
        out.append(row)
    return out


def now_vals(QB, row, asof):
    """지금 참고값 — 공시 다음 거래일 종가부터 asof 까지 주가, 오늘 종가로 본 PER 자기 역사 백분위(판정엔 안 씀)."""
    W, code = QB.W, row["code"]
    t1 = W.next_day(code, row["date"])
    since = W.ret(code, t1, asof) if t1 and t1 <= asof else None
    px = QB.prices(code)
    p_now = QB.adj_at(px, asof) if px else None
    et = row.get("eps_ttm")
    per_now = p_now / et if p_now and et and et > 0 else None
    h = row.get("_hist") or []
    pct_now = (sum(1 for v in h + [per_now] if v <= per_now) / (len(h) + 1) * 100) if per_now and len(h) >= 8 else None
    return {"entry": t1, "px_since": since, "per_now": per_now, "per_pct_now": pct_now}


# ---------------------------------------------------------------- 판 — 최신 행들로
KEEP = ("code", "name", "ind", "lab", "date", "rev_yoy", "blog_yoy", "liab_yoy", "wip_yoy", "ni_yoy", "px_yoy", "per", "per_pct", "peg",
        "opm_pct", "mp_yoy", "cyc", "blog", "cover", "rev_ttm", "op_ttm", "ni_ttm")


def _r1(v):
    return round(v, 1) if isinstance(v, float) else v


def slim(row, j, now=None):
    d = {k: _r1(row.get(k)) for k in KEEP}
    d.update(pos=j["pos"], neg=j["neg"], idea=j["idea"],
             gaps={"blog": _r1(gap(row, "blog_yoy")), "liab": _r1(gap(row, "liab_yoy")), "wip": _r1(gap(row, "wip_yoy")),
                   "ni_px": _r1(row["ni_yoy"] - row["px_yoy"]) if row.get("ni_yoy") is not None and row.get("px_yoy") is not None else None})
    if now:
        d["now"] = {k: _r1(v) for k, v in now.items()}
    return d


def _age(a, b):
    try:
        return (dt.datetime.strptime(b, "%Y%m%d") - dt.datetime.strptime(a, "%Y%m%d")).days
    except (TypeError, ValueError):
        return None


def mark_live(latest, asof):
    """줄마다 age(공시 뒤 날 수) · fresh(STALE_DAYS 안) · live(아이디어 · fresh) — 판 · 기록 · 견주기가 같이 쓴다."""
    for r in latest.values():
        a = _age(r.get("date"), asof)
        r["age"] = a
        r["fresh"] = a is not None and a <= STALE_DAYS
        r["live"] = bool(r.get("idea")) and r["fresh"]
    return latest


def board(latest, asof):
    """latest = {code: 행(slim, judge 포함 · date)} → 판. 아이디어는 공시일 새것 먼저(칩 수로 안 세움)."""
    mark_live(latest, asof)
    fresh = {c: r for c, r in latest.items() if r["fresh"]}
    stale = [c for c, r in latest.items() if not r["fresh"]]
    order = lambda r: (-int(r.get("date") or 0), r["code"])
    ideas = sorted((r for r in fresh.values() if r["live"]), key=order)
    excl = sorted((r for r in fresh.values() if r["pos"] and r["neg"]), key=order)
    warns = sorted((r for r in fresh.values() if "N1" in r["neg"]), key=order)
    inds = {}
    for r in fresh.values():
        k = r.get("ind") or "(업종 없음)"
        e = inds.setdefault(k, {"ind": k, "n": 0, "ideas": 0, "codes": []})
        e["n"] += 1
        if r["live"]:
            e["ideas"] += 1
            e["codes"].append(r["code"])
    ind = sorted((e for e in inds.values() if e["ideas"]), key=lambda e: (-e["ideas"], -e["ideas"] / e["n"], e["ind"]))
    for e in ind:
        e["share"] = round(e["ideas"] / e["n"] * 100, 1)
    seasons = {}
    for r in ideas:
        seasons[r["lab"]] = seasons.get(r["lab"], 0) + 1
    return {"ideas": ideas, "excluded": excl, "warns": warns, "inds": ind, "stale": sorted(stale),
            "n": {"latest": len(latest), "fresh": len(fresh), "stale": len(stale), "ideas": len(ideas), "excluded": len(excl),
                  "warns": len(warns), "by_label": dict(sorted(seasons.items(), reverse=True))}}


# ---------------------------------------------------------------- 실전 기록 — 탑픽(도구/탑픽_백테스트.py)과 같은 규칙
def _json(p):
    try:
        with open(p, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return None


def _fwd_ok(j):
    return isinstance(j, dict) and isinstance(j.get("rows"), list) and bool(re.fullmatch(r"\d{8}", str(j.get("asof") or "")))


def fwd_files(fdir):
    try:
        names = os.listdir(fdir)
    except OSError:
        return []
    return sorted((m.group(1), os.path.join(fdir, n)) for n in names for m in [FWD_RE.match(n)] if m)


def fwd_scan(files, asof, look=FWD_LOOK):
    """새 것부터 — (가장 새 기록, 기준일이 asof 보다 앞선 가장 최근 기록)."""
    newest = prev = None
    for f, p in reversed(files[-look:]):
        j = _json(p)
        if not _fwd_ok(j):
            continue
        j["_file"] = f
        if newest is None:
            newest = j
        if j["asof"] < asof:
            prev = j
            break
    return newest, prev


def fwd_compare(latest, prev):
    """앞 기록과 견준 아이디어 들고 남 — {in, out} (앞 기록이 없으면 None). 아이디어 줄에 since(기록에서 처음 아이디어가 된 기준일)."""
    if not prev:
        return None
    pr = {r.get("code"): r for r in prev.get("rows") or [] if isinstance(r, dict) and r.get("code")}
    ins, outs = [], []
    for c, r in sorted(latest.items()):
        p = pr.get(c)
        if r.get("live"):
            if p and p.get("live"):
                r["since"] = p.get("since") or prev.get("asof")
                continue
            why = ("새 보고서" if p and p.get("lab") != r.get("lab") else "판정 바뀜") if p else "앞 기록에 없음"
            ins.append({"code": c, "name": r.get("name"), "lab": r.get("lab"), "pos": r.get("pos"), "why": why})
        elif p and p.get("live"):
            why = ["새 보고서"] if p.get("lab") != r.get("lab") else []
            why += ["빼기 칩 " + "·".join(r.get("neg") or [])] if r.get("neg") else []
            why += ["더하기 칩 꺼짐"] if not r.get("pos") else []
            why += ["재료 묵음"] if not r.get("fresh") else []
            outs.append({"code": c, "name": r.get("name"), "lab": r.get("lab"), "why": why or ["판정 바뀜"]})
    for c, p in sorted(pr.items()):
        if c not in latest and p.get("live"):
            outs.append({"code": c, "name": p.get("name"), "lab": p.get("lab"), "why": ["이번 판에 없음(재료 · 유니버스)"]})
    return {"prev_asof": prev.get("asof"), "prev_file": prev.get("_file"), "in": ins, "out": outs, "v_changed": prev.get("v") != VERSION}


def fwd_write(fdir, today, record):
    """그날 첫 기록만 — 이미 있으면 False. 임시 파일에 다 쓴 뒤 이름을 바꾼다(윈도의 os.rename 은 있는 파일을 덮지 않는다)."""
    os.makedirs(fdir, exist_ok=True)
    path = os.path.join(fdir, today + ".json")
    if os.path.exists(path):
        return False
    tmp = "%s.%d.tmp" % (path, os.getpid())
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(record, fh, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        os.rename(tmp, path)
    except FileExistsError:
        return False
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return True


def forward_step(LT, latest, fdir, today, write=True):
    """판 LT 에 앞 기록과 견준 것(changes · since)을 싣고, 조건이 맞으면 오늘 기록을 남긴다 → LT['fwd'] = {written, skip}.
    쓰는 조건: write · 기준일 < 오늘 · 오늘 파일 없음 · 가장 새 기록의 기준일이 지금보다 앞섬."""
    asof = LT["asof"]
    mark_live(latest, asof or today)
    newest, prev = fwd_scan(fwd_files(fdir), asof or "")
    LT["changes"] = fwd_compare(latest, prev)
    for r in latest.values():
        if r.get("live") and "since" not in r:
            r["since"] = asof if prev else None
    skip = written = None
    if not write:
        skip = "시험 실행(--codes · 다른 --out)"
    elif not asof or asof >= today:
        skip = "기준일이 오늘 — 다음 날 남긴다"
    elif os.path.exists(os.path.join(fdir, today + ".json")):
        skip = "오늘 기록 있음"
    elif newest and newest["asof"] >= asof:
        skip = "같은 기준일 기록 있음(%s)" % newest.get("_file")
    if not skip:
        rec = {"v": VERSION, "at": LT["at"], "today": today, "asof": asof, "prev_asof": prev.get("asof") if prev else None,
               "stale_days": STALE_DAYS, "n": {"rows": len(latest), "live": sum(1 for r in latest.values() if r.get("live"))},
               "rows": [latest[c] for c in sorted(latest)]}
        try:
            written = (today + ".json") if fwd_write(fdir, today, rec) else None
            skip = None if written else "오늘 기록 있음"
        except Exception as e:
            skip = "쓰기 실패: %s" % e
    LT["fwd"] = {"dir": fdir, "written": written, "skip": skip}
    return LT


# ---------------------------------------------------------------- 실행
FACT_KEYS = ("lab", "date", "ni_yoy", "px_yoy", "per_pct", "pos", "neg", "idea", "live")


def facts_of(ev, LT):
    """관심 장부가 읽는 작은 사실 파일 — {v, at, asof, rows{code: {lab, date, ni_yoy, px_yoy, ni_px, per_pct, pos, neg, idea, live}}}.
    판(latest.json)은 아이디어 · 빠짐 · 경고만 싣지만 관심 장부 회사가 판에서 내려가도 사실은 남아야 한다."""
    return {"v": VERSION, "at": LT.get("at"), "asof": LT.get("asof"),
            "rows": {c: dict({k: r.get(k) for k in FACT_KEYS}, ni_px=(r.get("gaps") or {}).get("ni_px")) for c, r in sorted(ev.items())}}


def _write_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = "%s.%d.tmp" % (path, os.getpid())
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, allow_nan=False, default=str)
    os.replace(tmp, path)


def chip_meta():
    """칩 설명 + 분기 변화 검증 성적(bt_report.json 의 같은 규칙, 해당 − 나머지)."""
    rep = (_json(QBT_REPORT) or {}).get("rules") or {}
    out = []
    for sign, lst in (("+", POS), ("-", NEG)):
        for cid, name, desc, _, rule in lst:
            ev = (rep.get(rule) or {})
            px, rv = ev.get("ex12m") or {}, ev.get("drev4") or {}
            out.append({"id": cid, "sign": sign, "name": name, "desc": desc, "rule": rule,
                        "ex12m": {k: px.get(k) for k in ("diff", "ci", "early", "late", "n_on")} if px else None,
                        "drev4": {k: rv.get(k) for k in ("diff", "ci")} if rv else None})
    return out


def load_qb():
    """도구/분기변화_백테스트.py 를 불러온다 — 서버 모듈 · 주가 캐시 · 재무 캐시만 읽기(네트워크 차단)가 같이 따라온다."""
    spec = importlib.util.spec_from_file_location("qbt", os.path.join(HERE, "분기변화_백테스트.py"))
    QB = importlib.util.module_from_spec(spec)
    argv, sys.argv = sys.argv, ["x"]
    try:
        spec.loader.exec_module(QB)
    finally:
        sys.argv = argv
    return QB


def build(QB, codes=None, log=print):
    """최신 행 {code: slim} · 기준일 · 실패 수."""
    S, W = QB.S, QB.W
    comps = [c for c in S.INDEX["companies"] if c.get("code") and (not codes or c["code"] in codes)]
    asof = max((ks[-1] for ks, _ in W.PX.values() if ks), default=None)
    latest, failed, empty, src, pipes = {}, [], 0, {}, {}
    t0 = time.time()
    for i, c in enumerate(comps, 1):
        try:
            rows = rows_for(QB, c, src=src)
        except Exception as e:
            failed.append({"code": c["code"], "err": str(e)[:200]})
            rows = []
        if rows:
            r = max(rows, key=lambda x: (x["date"], x["lab"]))
            r["name"], r["ind"] = c.get("name"), W.IND.get(c["code"]) or ""
            j = judge(r)
            latest[c["code"]] = slim(r, j, now_vals(QB, r, asof) if asof else None)
            latest[c["code"]]["evaluable"] = j["evaluable"]
            pipes[c["code"]] = r.get("_pipe") or []
        else:
            empty += 1
        if i % 100 == 0:
            log("  %d/%d · %.0f초" % (i, len(comps), time.time() - t0))
    return latest, asof, {"companies": len(comps), "empty": empty, "failed": failed, "matrix": src, "sec": round(time.time() - t0),
                          "_pipes": pipes}


def run_bt(out, panel_path=PANEL):
    """아이디어 묶음의 과거 성적 → out/bt.json. 패널이 없으면 2."""
    panel = _json(panel_path)
    if not isinstance(panel, list) or not panel:
        print("분기 변화 패널이 없다 — python 도구/분기변화_백테스트.py 먼저", flush=True)
        return 2
    res = bt_stats(panel)
    _write_json(os.path.join(out, "bt.json"), res)
    h = res["H1"]
    f = lambda v: "—" if v is None else "%+.1f" % v          # 표본이 얇으면(한쪽 8건 미만) 칸이 None — 찍다가 죽지 않게(검토 12-18)
    ci = h.get("ci") or [None, None]
    print("아이디어 − 나머지 12개월 %s [%s, %s] 앞 %s 뒤 %s · 규칙 %s" % (
        f(h["diff"]), f(ci[0]), f(ci[1]), f(h["early"]), f(h["late"]), res["rules"]), flush=True)
    return 0


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)

    def opt(k, d=None):
        if k in a:
            i = a.index(k)
            v = a[i + 1]
            del a[i:i + 2]
            return v
        return d
    out = opt("--out", OUT)
    fdir = opt("--forward")
    today = opt("--today") or dt.date.today().strftime("%Y%m%d")
    codes = opt("--codes")
    panel_path = opt("--panel", PANEL)
    if "--bt4" in a:                      # 4단계 시험(사전 등록 9절) — 한 번만
        return run_bt4(out, panel_path)
    if "--bt" in a:                       # 과거 성적만
        return run_bt(out, panel_path)
    if "--full" in a:                     # 과거 성적 → 판(밤 갱신이 bt.json 이 묵었을 때 · 화면 '검증 포함 다시')
        try:
            ok = run_bt(out, panel_path) == 0
        except Exception as e:                                # 과거 성적이 어떻게 실패해도 판은 만든다
            print("과거 성적 오류: %s: %s" % (type(e).__name__, e), flush=True)
            ok = False
        if not ok:
            print("과거 성적을 못 냈다 — 판은 그대로 만든다(앞 bt.json 이 있으면 그것을 싣는다)", flush=True)
    codes = set(codes.split(",")) if codes else None
    write = codes is None and (out == OUT or fdir is not None)
    fdir = fdir or os.path.join(out, "forward")
    QB = load_qb()
    latest, asof, run = build(QB, codes, log=lambda s: print(s, flush=True))
    pipes = run.pop("_pipes", {})
    ev = {c: r for c, r in latest.items() if r.pop("evaluable", False)}
    LT = {"v": VERSION, "at": time.strftime("%Y-%m-%d %H:%M"), "today": today, "asof": asof, "stale_days": STALE_DAYS,
          "run": dict(run, latest=len(latest), evaluable=len(ev)), "chips": chip_meta(), "bt": _json(os.path.join(out, "bt.json"))}
    LT["coverage"] = cov = coverage(list(ev.values()))
    forward_step(LT, ev, fdir, today, write=write)
    if codes is None:                     # 관심 장부 사실(N2 · N3 짝) — 판정 가능 회사 전부. --codes 는 일부라 다른 회사 사실을 지우지 않게 안 쓴다
        _write_json(os.path.join(out, "facts.json"), facts_of(ev, LT))
    LT.update(board(ev, asof or today))
    # 파급(4단계 H5 통과) — 아이디어 회사의 상장 공급처. 밸류체인 캐시만 읽는다. 실패해도 판은 남긴다
    LT["bt4"] = _json(os.path.join(out, "bt4.json"))
    try:
        comps = QB.S.INDEX.get("companies") or []
        names = {c["code"]: {"name": c.get("name"), "ind": QB.W.IND.get(c["code"]) or ""} for c in comps if c.get("code")}
        LT["spill"], LT["spill_by"] = spill_of(LT["ideas"], vc_links(comps), ev, asof or today, names)
    except Exception as e:
        LT["spill"], LT["spill_by"], LT["spill_err"] = [], {}, "%s: %s" % (type(e).__name__, str(e)[:160])
    # 카드용 12분기 — 판에 오른 회사만(실전 기록에는 안 싣는다: 기록은 판정 줄만)
    shown = {r["code"] for k in ("ideas", "excluded", "warns") for r in LT[k]}
    LT["pipes"] = {c: pipes.get(c) or [] for c in sorted(shown)}
    _write_json(os.path.join(out, "latest.json"), LT)
    print("분기 발굴 — 기준일 %s · 회사 %d · 판정 %d · 아이디어 %d · 빠짐 %d · 잔고 마름 %d · 묵음 %d · 실패 %d · 기록 %s" % (
        asof, run["companies"], len(ev), LT["n"]["ideas"], LT["n"]["excluded"], LT["n"]["warns"], LT["n"]["stale"],
        len(run["failed"]), LT["fwd"]["written"] or LT["fwd"]["skip"]), flush=True)
    print("칩마다 판정한 회사 — " + " · ".join("%s %d" % kv for kv in cov.items()) + " · 재무 %s" % (run.get("matrix") or {}), flush=True)
    dead = [k for k, v in cov.items() if not v]
    if ev and dead:
        print("경고: 판정한 회사가 0인 칩 %s — 재료(본문 잔고 · 업황 캐시 · 주가)를 확인할 것" % dead, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
