# -*- coding: utf-8 -*-
"""
신호판 백테스트 — 근거 신호가 2개↑ 켜진 회사가 1개만 켜진 회사보다 12개월 뒤 나았나 (2026-10-20, 스펙 §3 — 미리 정한 규칙, 결과를 보고 바꾸지 않는다)
  탭 하나하나는 이미 쟀다. 여기서 새로 재는 건 **겹침이 보태는 몫**이다.
격자   = .cache/value/bt_panel.json(저평가 패널 — 2014-04~2025-09 보고서 접수일마다 961곳, ex12m = 다음 거래일 진입 · 전 종목 중앙 대비). 접수일(date)에 알 수 있던 것만.
신호   = 신호판.string — 서버와 같은 함수. 재료 시점 재현:
  값    행 per_pct(분기 패널 자기 역사 백분위) · 눌림 행의 저평가 후보 · 빨간불 · 부채 · 점수(value/score.json 가중 · 분포 — 분포는 표본 전체 것, 표본 안 재현)
  엇갈림 · 자홍  .cache/druck 같은 분기 점(label = lab, 기준일 ≤ date+5일): TTM 영업이익률 − 4분기 전, 분기 말 주가 1년 변화(네이버 수정주가)
  수주 · 둔화    .cache/시너지/bt_panel.json 월말 행(date 이전 45일 안) — 그 월말 믿을 수 있는 행끼리 시너지.score → 수주 부분
  사슬  .cache/밸류체인 date 에 접수된 마지막 보고서 매출처 표(비중 10%↑ · 수집 회사로 이어지는 이름) 중 3개월 수익률 전 종목 상위 10% 고객
  위험  시너지_백테스트.risk_s12(12개월 희석 · 부실, 2013-12-31 이후) — 작전주 꼴 · KIS 는 시점 재현 없음(못 넣는다)
  참고  실적 A = 행 op_yoy ≥ 20 & rev_yoy ≥ 5, B = druck 영업이익_TTM 이 앞 12분기↑ 최대보다 큼 · 수출 = 수출선행/bt_rows 단서(date 이전 45일) · 글 = 궤도 요약 그 보고서 배수 ≥ 1.5
주 지표 M1 = 빨간불 없는 행에서 K ≥ 2 중앙 − K = 1 중앙. 회사 재표본 90%(W.boot) · 해 재표본 90%(boot_year) · ~2019 / 2020~.
  라벨: 넷(회사 하한 · 해 하한 · 앞 · 뒤) 모두 > 0 '근거 있음' · 모두 < 0 '반대' · 그 밖 '근거 약함'.
보조(결론엔 안 씀): K 묶음표 · M2(눌림 켜진 행 안 둘째 신호) · 수주 관측 가능한 행 안 M1 · 신호 쌍 10 · 참고 보태는 몫 · 빨간불 확인 · 겹침(자카드) · 덮임.
실행: py -3.13 도구/신호판_백테스트.py v1 --out <다른 폴더>        결과: bt.json · bt_rows.json · bt.md
  주의(2026-12-16): 신호판 VERSION 2 부터 근거 신호에서 값이 빠졌다 — 지금 v1 을 다시 돌리면 새 K 로 잰다(bt.json 의 base_keys 가 그 판을 적는다).
  그래서 VERSION 2 이상에서 v1 을 기본 폴더(.cache/신호판 — 화면이 읽는 v1 검증 bt.json)에 쓰려 하면 멈춘다(2026-12-17). 모드는 꼭 적는다.
VERSION 2 세 겹(설계 docs/superpowers/specs/2026-12-16-beads-fit-design.md 2절, 사전 등록 0efa22f):
  py -3.13 도구/신호판_백테스트.py v2     결과: .cache/신호판/bt_v2.json(화면) · bt_v2_rows.json · bt_v2.md — 주 지표 M3(빠진 행 안 A − 나머지, 씨앗 5개)
"""
import os
import sys
import json
import bisect
import time
import datetime as dt
import statistics as st
import importlib.util as ilu

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, BASE)
_sp = ilu.spec_from_file_location("시너지_백테스트", os.path.join(HERE, "시너지_백테스트.py"))
SB = ilu.module_from_spec(_sp)
_sp.loader.exec_module(SB)
W, S, SYN = SB.W, SB.S, SB.SYN
_kp = ilu.spec_from_file_location("신호판", os.path.join(BASE, "신호판.py"))
KM = ilu.module_from_spec(_kp)
_kp.loader.exec_module(KM)

OUT = os.path.join(S.CACHE_DIR, "신호판")
VAL_PANEL = os.path.join(S.CACHE_DIR, "value", "bt_panel.json")
VAL_SCORE = os.path.join(S.CACHE_DIR, "value", "score.json")
SYN_PANEL = os.path.join(S.CACHE_DIR, "시너지", "bt_panel.json")
EXL_ROWS = os.path.join(S.CACHE_DIR, "수출선행", "bt_rows.json")
VC_DIR = os.path.join(S.CACHE_DIR, "밸류체인")
SYN_LAG, EXL_LAG, DRK_LAG = 45, 45, 5
EXL_FROM = "20220801"
MIN_SIDE = 6


def J(p):
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


# ---------------------------------------------------------------- 재료 시점 재현
def _load_syn():
    """시너지 월말 패널 → {code: [(t, row) …]} — 월말마다 믿을 수 있는 행끼리 시너지.score 를 돌려 수주 부분을 붙인다(서버 _run_synergy 와 같은 함수)."""
    rows = J(SYN_PANEL)
    by_t = {}
    for r in rows:
        r.setdefault("flags", [])
        r.setdefault("reliable", False)          # 옛 패널 행엔 키가 없다(= 믿을 수 없음)
        by_t.setdefault(r["t"], []).append(r)
    for t, g in by_t.items():
        SYN.score(g)
    by = {}
    for r in rows:
        by.setdefault(r["code"], []).append((r["t"], r))
    for v in by.values():
        v.sort(key=lambda x: x[0])
    return by


def _asof(lst, d, lag):
    """[(날짜, x) …] 오름차순에서 날짜 ≤ d 이고 d − 날짜 ≤ lag 일인 마지막 x."""
    if not lst:
        return None
    i = bisect.bisect_right([x[0] for x in lst], d) - 1
    if i < 0:
        return None
    t, x = lst[i]
    return x if W.shift(t, lag) >= d else None


def _qend(label):
    y, q = int(label[:4]), int(label[5:])
    return "%04d%02d%02d" % (y, 3 * q, (31, 30, 30, 31)[q - 1])


_DRK = {}


def _druck(code):
    """{label: {dm, dp, ttm_hi, op_yoy_f, rev_yoy_f, known, win, n}} — 분기마다 엇갈림 재료 · TTM 신고점 여부.
    win = 이익률 창 8분기(n−7..n, 원장에 있는 점) 기준일 가운데 가장 늦은 날 — v2 는 그날 이 날까지 알았을 때만 dm 을 쓴다(2026-12-17)."""
    if code in _DRK:
        return _DRK[code]
    d = S._druck_read(code)
    out = {}
    pts = sorted((p for p in (d or {}).get("points") or [] if p.get("n") is not None), key=lambda p: p["n"])
    by_n = {p["n"]: p for p in pts}

    def m_of(p):
        a, b = p.get("영업이익_TTM"), p.get("매출_TTM")
        return a / b * 100 if (a is not None and b) and b > 0 else None
    for p in pts:
        n, lab = p["n"], p.get("label")
        if not lab:
            continue
        m0, p4 = m_of(p), by_n.get(n - 4)
        m4 = m_of(p4) if p4 else None
        qe = _qend(lab)
        dp = W.ret(code, W.shift(qe, -365), qe)
        prev = [q.get("영업이익_TTM") for q in pts if q["n"] < n and q.get("영업이익_TTM") is not None]
        ttm = p.get("영업이익_TTM")
        win = max((str(by_n[j].get("기준일") or "") for j in range(n - 7, n + 1) if j in by_n), default="")
        out[lab] = {"dm": (m0 - m4) if (m0 is not None and m4 is not None) else None, "dp": dp, "known": str(p.get("기준일") or ""), "win": win,
                    "B": bool(ttm is not None and len(prev) >= 12 and ttm > max(prev)), "label": lab}
    _DRK[code] = out
    return out


_ORB = {}


def _orbit(code):
    """{접수일: (x, tier, label, stamp)} — 궤도 요약 캐시(평소 대비 배수)."""
    if code in _ORB:
        return _ORB[code]
    c = S.company_by_code(code)
    rows = S._orbit_sum_rows(c) if c else None
    out = {}
    if rows:
        S.orbit_scale(rows)
        for r in rows:
            if r.get("x") is not None and not r.get("tag"):
                out[r["rcept"][:8]] = (r["x"], r.get("tier"), r.get("label"), r.get("stamp"))
    _ORB[code] = out
    return out


_NAMES = {"d": None}


def _names():
    if _NAMES["d"] is None:
        _NAMES["d"] = S._listed_names()
    return _NAMES["d"]


def _link(nm):
    """매출처 이름 → 수집 회사 코드(서버 valuechain_view.link 의 한글 쪽만 — 영문 별명 색인은 안 쓴다)."""
    import re
    cn = S._vc_canon(nm)
    names = _names()
    for cand in (cn, re.sub(r"\(\*+\)|\s*본사$|\(주\)|㈜|주식회사", "", nm or "").strip()):
        cd = names.get(S._norm_corp(cand))
        if cd and cd in W.PX:
            return cd
    return None


_VC = {}


def _vc(code):
    """[(접수일, [(고객코드, 이름, 비중) …], 해) …] 접수일 순 — 밸류체인 캐시 해마다 매출처 표."""
    if code in _VC:
        return _VC[code]
    out = []
    try:
        d = J(os.path.join(VC_DIR, code + ".json"))
    except Exception:
        d = {}
    for y, dy in (d.get("years") or {}).items():
        rc = str(dy.get("rcept") or "")
        if len(rc) < 8:
            continue
        custs = []
        for x in dy.get("customers") or []:
            if x.get("kind") != "named" or (x.get("pct") or 0) < KM.TH["chain_pct"]:
                continue
            cd = _link(x["name"])
            if cd and cd != code:
                custs.append((cd, x["name"], x["pct"]))
        out.append((rc[:8], custs, y))
    out.sort(key=lambda x: x[0])
    _VC[code] = out
    return out


_P3 = {}


def _p3(date):
    """date 기준 3개월 수익률 전 종목 백분위 {code: pct}."""
    if date in _P3:
        return _P3[date]
    rs = {c: v for c in W.PX for v in [W.ret(c, W.shift(date, -91), date)] if v is not None}
    f = SYN._pct_rank(list(rs.values()))
    _P3[date] = {c: f(v) for c, v in rs.items()}
    return _P3[date]


def _val_tier(r, spec, fin):
    """저평가 등급 재현 — 후보(PER ≤ 200 · 순이익 1년 ≥ −5 · 52주 −25%↓) · 빨간불 없음 · 부채 < 200(비금융) · 점수 ≥ 50 → 저평가, 후보인데 못 넘으면 관찰, 후보 아니면 None."""
    dd, ni, per = r.get("dd"), r.get("ni_yoy"), r.get("per")
    if dd is None or dd > KM.TH["dd"]:
        return None, None, []
    cand = per is not None and per <= 200 and ni is not None and ni >= KM.TH["ni"]
    if not cand:
        return "후보 밖", None, []
    red = []
    bg = (r.get("blog_yoy") - r["rev_yoy"]) if (r.get("blog_yoy") is not None and r.get("rev_yoy") is not None) else None
    lg = (r.get("liab_yoy") - r["rev_yoy"]) if (r.get("liab_yoy") is not None and r.get("rev_yoy") is not None) else None
    if bg is not None and bg <= -15:
        red.append("잔고가 매출보다 느리다")
    if lg is not None and lg <= -15:
        red.append("선수금이 매출보다 느리다")
    if r.get("mp_yoy") is not None and r["mp_yoy"] <= -10:
        red.append("업종 제품 가격 하락")
    if r.get("cyc") is not None and r.get("rev_yoy") is not None and r["cyc"] <= -10 and r["rev_yoy"] > 5:
        red.append("업종 재고 쌓임")
    if r.get("debt_eq") is not None and r["debt_eq"] >= 200 and not fin:
        red.append("부채비율 200%↑")
    tot = wsum = 0.0
    for wt in spec.get("weights") or []:
        k = wt["key"]
        if fin and k in ("debt_eq", "rev_yoy"):
            continue
        sv, v = spec["dist"].get(k) or [], r.get(k)
        if v is None or not sv:
            continue
        pc = (bisect.bisect_left(sv, v) + bisect.bisect_right(sv, v)) / 2 / len(sv) * 100
        tot += (pc if wt["dir"] > 0 else 100 - pc) * wt["w"]
        wsum += wt["w"]
    score = tot / wsum if wsum >= 2 else None
    tier = "저평가" if (not red and not fin and score is not None and score >= KM.TH["score"]) else "관찰"
    return tier, score, red


def build(limit=None):
    t0 = time.time()
    VP = [r for r in J(VAL_PANEL) if r.get("ex12m") is not None and r.get("date") and r.get("lab")]
    VP.sort(key=lambda r: (r["date"], r["code"]))
    if limit:
        VP = VP[:limit]
    spec = J(VAL_SCORE)
    SPB = _load_syn()
    EX = {}
    try:
        for x in J(EXL_ROWS):
            EX.setdefault(x["code"], []).append((x["d"], x))
        for v in EX.values():
            v.sort(key=lambda x: x[0])
    except Exception:
        EX = {}
    print("격자 %d행 · 시너지 %d곳 · 수출 %d곳 — %.0f초" % (len(VP), len(SPB), len(EX), time.time() - t0), flush=True)
    rows = []
    for i, r in enumerate(VP):
        code, date, lab = r["code"], r["date"], r["lab"]
        if date < SB._RISK_FROM:
            continue
        fin = bool(S.VAL_FIN.search(W.IND.get(code) or ""))
        # 수주 · 둔화
        sr = _asof(SPB.get(code, []), date, SYN_LAG)
        syn = None
        if sr is not None:
            syn = {"reliable": bool(sr.get("reliable")), "p_su": (sr.get("parts") or {}).get("수주"), "stage": sr.get("stage"), "btb": sr.get("btb"), "cover_chg": sr.get("cover_chg")}
        # 엇갈림 · 자홍 · 실적 B
        dk = _druck(code).get(lab)
        gap = None
        if dk and dk["known"] and dk["known"] <= W.shift(date, DRK_LAG):
            gap = {"dm": dk["dm"], "dp": dk["dp"], "label": lab}
        # 값 · 눌림
        val = {"per": r.get("per"), "pct": r.get("per_pct"), "n": None}
        tier, score, red = _val_tier(r, spec, fin)
        dip = None if tier is None else {"tier": tier, "score": score, "dd": r.get("dd"), "ni_yoy": r.get("ni_yoy"), "red": red, "fell": True}
        # 사슬
        vc = _vc(code)
        chain = None
        hit = [x for x in vc if x[0] <= date]
        if hit:
            _, custs, y = hit[-1]
            if custs:
                p3 = _p3(date)
                chain = {"custs": [{"code": cd, "name": nm, "pct": pct, "p3": p3.get(cd)} for cd, nm, pct in custs], "year": y}
        # 참고 — 실적 · 수출 · 글
        earn = None
        if r.get("op_yoy") is not None or (dk and dk.get("B")):
            earn = {"A": bool(r.get("op_yoy") is not None and r.get("rev_yoy") is not None and r["op_yoy"] >= KM.TH["op_yoy"] and r["rev_yoy"] >= KM.TH["rev_yoy"]),
                    "B": bool(dk and dk.get("B")), "op_yoy": r.get("op_yoy"), "rev_yoy": r.get("rev_yoy"), "fin": fin}
        exp = None
        if code in EX and date >= EXL_FROM:
            ex = _asof(EX[code], date, EXL_LAG)
            exp = {"clue": bool(ex), "grade": (ex or {}).get("grade"), "cur": (ex or {}).get("cur")}
        ob = _orbit(code)
        text = None
        for dd_ in (date, W.shift(date, -1), W.shift(date, 1), W.shift(date, -2), W.shift(date, 2), W.shift(date, -3), W.shift(date, 3)):
            if dd_ in ob:
                x, tier_t, label_t, stamp = ob[dd_]
                text = {"x": x, "tier": tier_t, "label": label_t, "stamp": stamp}
                break
        flags = SYN.risk_flags(SB.risk_s12(code, date))
        inp = {"code": code, "syn": syn, "gap": gap, "val": val, "dip": dip, "chain": chain, "earn": earn, "exp": exp, "text": text,
               "risk": {"level": None, "flags": flags, "kis": []}}
        s = KM.string(inp)
        rows.append({"code": code, "t": r["t"], "date": date, "y": r["ex12m"], "k": s["k"], "k_ref": s["k_ref"], "n_known": s["n_known"],
                     "on": {k: b["on"] for k, b in s["beads"].items()}, "known": {k: b["known"] for k, b in s["beads"].items()},
                     "gated": s["gated"], "gates": [g["key"] for g in s["gates"]]})
        if i % 3000 == 0:
            print("  %d/%d — %.0f초" % (i, len(VP), time.time() - t0), flush=True)
    print("신호 줄 %d행 · 회사 %d곳 — %.0f초" % (len(rows), len({r["code"] for r in rows}), time.time() - t0), flush=True)
    return rows


# ---------------------------------------------------------------- 재기
def _med(xs):
    return st.median(xs) if xs else None


def _diff_fn(fa, fb):
    def f(sub):
        a = [r["y"] for r in sub if fa(r)]
        b = [r["y"] for r in sub if fb(r)]
        return (st.median(a) - st.median(b)) if (len(a) >= MIN_SIDE and len(b) >= MIN_SIDE) else None
    return f


def grp(rows):
    ys = [r["y"] for r in rows]
    return {"n": len(rows), "firms": len({r["code"] for r in rows}), "med": _med(ys), "mean": (sum(ys) / len(ys)) if ys else None,
            "hit": (sum(1 for y in ys if y > 0) / len(ys) * 100) if ys else None, "crash": (sum(1 for y in ys if y <= -30) / len(ys) * 100) if ys else None,
            "early": _med([r["y"] for r in rows if r["t"] < W.SPLIT]), "late": _med([r["y"] for r in rows if r["t"] >= W.SPLIT])}


def test(rows, fa, fb, label=True):
    """fa 묶음 중앙 − fb 묶음 중앙 · 회사 · 해 재표본 90% · 앞/뒤 · 라벨."""
    f = _diff_fn(fa, fb)
    sub = [r for r in rows if fa(r) or fb(r)]
    if sum(1 for r in sub if fa(r)) < MIN_SIDE or sum(1 for r in sub if fb(r)) < MIN_SIDE:
        return None
    c, yr = W.boot(sub, f), SB.boot_year(sub, f)
    e, l = f([r for r in sub if r["t"] < W.SPLIT]), f([r for r in sub if r["t"] >= W.SPLIT])
    four = (c[0], yr[0], e, l)
    four_hi = (c[1], yr[1], e, l)
    lab = None
    if label:
        if all(x is not None and x > 0 for x in four):
            lab = "근거 있음"
        elif all(x is not None and x < 0 for x in four_hi):
            lab = "반대"
        else:
            lab = "근거 약함"
    return {"diff": f(sub), "ci": list(c), "ci_year": list(yr), "early": e, "late": l, "a": grp([r for r in sub if fa(r)]), "b": grp([r for r in sub if fb(r)]), "label": lab}


def jaccard(rows, a, b):
    x = sum(1 for r in rows if r["on"][a] and r["on"][b])
    u = sum(1 for r in rows if r["on"][a] or r["on"][b])
    return (x / u) if u else None


def report(rows):
    clear = [r for r in rows if not r["gated"]]
    rep = {"v": KM.VERSION, "at": dt.datetime.now().isoformat(timespec="seconds"), "grid": "value/bt_panel.json 보고서 접수일",
           "dates": [min(r["date"] for r in rows), max(r["date"] for r in rows)], "n": len(rows), "firms": len({r["code"] for r in rows}),
           "n_clear": len(clear), "risk_from": SB._RISK_FROM, "base_keys": KM.BASE_KEYS, "ref_keys": KM.REF_KEYS,
           "primary_def": "빨간불(12개월 희석 · 부실 · 둔화 · 자홍) 없는 행에서 근거 신호(%s) 2개↑ 켜진 묶음의 12개월 초과수익 중앙 − 1개 켜진 묶음의 중앙. "
                          % " · ".join(KM.BEAD_BY[k]["name"] for k in KM.BASE_KEYS) +
                          "회사 · 해 재표본 90% 하한 > 0 이고 ~2019 · 2020~ 둘 다 > 0 이면 '근거 있음', 넷 다 < 0 이면 '반대', 그 밖은 '근거 약함'. 자료 없는 신호는 꺼짐으로 센다."}
    k2, k1, k0 = (lambda r: r["k"] >= 2), (lambda r: r["k"] == 1), (lambda r: r["k"] == 0)
    rep["primary"] = test(clear, k2, k1)
    rep["k_groups"] = {("K=%d" % k if k < 3 else "K≥3"): grp([r for r in clear if (r["k"] == k if k < 3 else r["k"] >= 3)]) for k in (0, 1, 2, 3)}
    rep["k2_vs_k0"] = test(clear, k2, k0, label=False)
    rep["k1_vs_k0"] = test(clear, k1, k0, label=False)
    dipon = [r for r in clear if r["on"]["dip"]]
    rep["m2_dip_second"] = test(dipon, lambda r: r["k"] >= 2, lambda r: r["k"] == 1, label=False)
    rep["su_known"] = test([r for r in clear if r["known"]["su"]], k2, k1, label=False)
    rep["all_known"] = test([r for r in clear if r["n_known"] >= 4], k2, k1, label=False)
    pairs = {}
    for i, a in enumerate(KM.BASE_KEYS):
        for b in KM.BASE_KEYS[i + 1:]:
            both = lambda r, a=a, b=b: r["on"][a] and r["on"][b]
            only = lambda r, a=a, b=b: r["on"][a] != r["on"][b]
            pairs["%s+%s" % (a, b)] = {"test": test(clear, both, only, label=False), "jaccard": jaccard(clear, a, b),
                                       "n_both": sum(1 for r in clear if both(r))}
    rep["pairs"] = pairs
    ref = {}
    k1p = [r for r in clear if r["k"] >= 1]
    for key in KM.REF_KEYS:
        sub = [r for r in k1p if r["known"][key]]
        ref[key] = test(sub, lambda r, key=key: r["on"][key], lambda r, key=key: not r["on"][key], label=False)
    rep["ref_addon"] = ref
    base_addon = {}
    for key in KM.BASE_KEYS:
        sub = [r for r in clear if r["known"][key] and (r["k"] - (1 if r["on"][key] else 0)) >= 1]
        base_addon[key] = test(sub, lambda r, key=key: r["on"][key], lambda r, key=key: not r["on"][key], label=False)
    rep["base_addon"] = base_addon
    k1all = [r for r in rows if r["k"] >= 1]
    rep["gate_check"] = {"all": test(k1all, lambda r: r["gated"], lambda r: not r["gated"], label=False)}
    for g in KM.GATES:
        rep["gate_check"][g["key"]] = test(k1all, lambda r, g=g: g["key"] in r["gates"], lambda r: not r["gated"], label=False)
    cov = {}
    for key in [b["key"] for b in KM.BEADS]:
        cov[key] = {"known": sum(1 for r in rows if r["known"][key]), "on": sum(1 for r in rows if r["on"][key]),
                    "by_year": {y: [sum(1 for r in rows if r["t"][:4] == y and r["known"][key]), sum(1 for r in rows if r["t"][:4] == y and r["on"][key])]
                                for y in sorted({r["t"][:4] for r in rows})}}
    rep["coverage"] = cov
    rep["gates_n"] = {g["key"]: sum(1 for r in rows if g["key"] in r["gates"]) for g in KM.GATES}
    rep["limits"] = [
        "표본 = 2026-10-01 시가총액 상위 1,000곳 가운데 수집된 곳 — 상장폐지뿐 아니라 그 뒤 작아진 회사도 없다 · 견주는 전 종목 중앙도 지금 상장 종목 · 묶음끼리 차이도 이 선택에서 자유롭지 않다",
        "눌림 점수 분포(value/score.json)와 시너지 수주 부분은 표본 전체에서 고른 것 — 표본 안 재현",
        "작전주 꼴 · KIS 상태 · 차트 · 리포트는 과거 시점 재현이 없어 빨간불 · 참고에 못 넣었다(빨간불은 12개월 희석 · 부실 · 둔화 · 자홍만)",
        "값 신호는 2017년 전 거의 빈칸(PER 자기 역사 8분기↑), 수출은 2022-08 뒤만, 사슬은 지금 파서 · 지금 이름 잇기(영문 별명 없음)",
        "보고서 접수일 격자라 같은 회사가 해마다 4번 겹친다 — 회사 · 해 재표본으로 감안. 자료 없는 신호는 꺼짐으로 세므로 자료가 많은 회사가 K 가 높기 쉽다(수주 관측 행 · 넷↑ 관측 행 표로 확인)",
    ]
    return rep


def _p(v, d=1):
    return "—" if v is None else ("%+." + str(d) + "f") % v


def _ci(c):
    return "—" if not c or c[0] is None else "[%s, %s]" % (_p(c[0]), _p(c[1]))


def _tline(name, t):
    if not t:
        return "| %s | — | | | | | |\n" % name
    return "| %s | %s | %s | %s | %s | %s | %d / %d | %s |\n" % (name, _p(t["diff"]), _ci(t["ci"]), _ci(t["ci_year"]), _p(t["early"]), _p(t["late"]), t["a"]["n"], t["b"]["n"], t.get("label") or "")


def md(rep):
    o = ["# 신호판 백테스트 — %s\n\n" % rep["at"][:16].replace("T", " "),
         "격자 %s %s~%s · %d행 · %d곳 · 빨간불 없는 행 %d. 주 지표: %s\n\n" % (rep["grid"], rep["dates"][0], rep["dates"][1], rep["n"], rep["firms"], rep["n_clear"], rep["primary_def"]),
         "| 비교 | 차이(%p) | 90% 회사 | 90% 해 | ~2019 | 2020~ | 행 a / b | 라벨 |\n|---|---|---|---|---|---|---|---|\n",
         _tline("**M1 K≥2 − K=1**", rep["primary"]), _tline("K≥2 − K=0", rep["k2_vs_k0"]), _tline("K=1 − K=0", rep["k1_vs_k0"]),
         _tline("M2 눌림 켜진 행 안 K≥2 − K=1", rep["m2_dip_second"]), _tline("수주 관측 행 안 K≥2 − K=1", rep["su_known"]), _tline("넷↑ 관측 행 안 K≥2 − K=1", rep["all_known"]),
         "\n## K 묶음(빨간불 없음)\n\n| 묶음 | 행 | 회사 | 중앙 | 이긴 % | −30%↓ % | ~2019 | 2020~ |\n|---|---|---|---|---|---|---|---|\n"]
    for k, g in rep["k_groups"].items():
        o.append("| %s | %d | %d | %s | %s | %s | %s | %s |\n" % (k, g["n"], g["firms"], _p(g["med"]), _p(g["hit"], 0), _p(g["crash"], 0), _p(g["early"]), _p(g["late"])))
    o.append("\n## 신호 쌍 — 둘 다 켜짐 − 하나만 켜짐 (빨간불 없음)\n\n| 쌍 | 둘 다 행 | 차이 | 90% 회사 | ~2019 | 2020~ | 자카드 |\n|---|---|---|---|---|---|---|\n")
    for k, p in rep["pairs"].items():
        t = p["test"]
        o.append("| %s | %d | %s | %s | %s | %s | %s |\n" % (k, p["n_both"], _p(t["diff"]) if t else "—", _ci(t["ci"]) if t else "—", _p(t["early"]) if t else "—", _p(t["late"]) if t else "—", "—" if p["jaccard"] is None else "%.2f" % p["jaccard"]))
    o.append("\n## 신호 하나가 보태는 몫 — 다른 근거 신호 1개↑ 켜진 행 안에서 켜짐 − 꺼짐\n\n| 신호 | 차이 | 90% 회사 | 90% 해 | ~2019 | 2020~ | 행 |\n|---|---|---|---|---|---|---|\n")
    for key in KM.BASE_KEYS + KM.REF_KEYS:
        t = (rep["base_addon"] if key in rep["base_addon"] else rep["ref_addon"]).get(key)
        o.append("| %s%s | %s | %s | %s | %s | %s | %s |\n" % (KM.BEAD_BY[key]["name"], "" if key in KM.BASE_KEYS else "(참고)", _p(t["diff"]) if t else "—", _ci(t["ci"]) if t else "—", _ci(t["ci_year"]) if t else "—", _p(t["early"]) if t else "—", _p(t["late"]) if t else "—", ("%d / %d" % (t["a"]["n"], t["b"]["n"])) if t else "—"))
    o.append("\n## 빨간불 확인 — K≥1 행에서 빨간불 있음 − 없음(음수여야)\n\n| 빨간불 | 차이 | 90% 회사 | ~2019 | 2020~ | 행 |\n|---|---|---|---|---|---|\n")
    for k, t in rep["gate_check"].items():
        o.append("| %s | %s | %s | %s | %s | %s |\n" % (k, _p(t["diff"]) if t else "—", _ci(t["ci"]) if t else "—", _p(t["early"]) if t else "—", _p(t["late"]) if t else "—", ("%d / %d" % (t["a"]["n"], t["b"]["n"])) if t else "—"))
    o.append("\n## 덮임 — 신호마다 관측 가능 / 켜짐 행\n\n| 신호 | 관측 | 켜짐 |\n|---|---|---|\n")
    for key, c in rep["coverage"].items():
        o.append("| %s | %d | %d |\n" % (KM.BEAD_BY[key]["name"], c["known"], c["on"]))
    o.append("\n## 한계\n\n" + "".join("- %s\n" % x for x in rep["limits"]))
    return "".join(o)


# ================================================================ VERSION 2 — 세 겹(① 본질 · ② 근거 · ③ 시장 탓 낙폭) 검증 (2026-12-16)
# 설계 docs/superpowers/specs/2026-12-16-beads-fit-design.md 2절 — 돌리기 전에 커밋(0efa22f, 사전 등록). 결과를 보고 규칙 · 주 지표를 바꾸지 않는다.
# 세 겹은 서버와 같은 함수(신호판.fin_summary · industry_totals · industry_ranks · fit_inputs · string)로 그날(접수일) 알 수 있던 재료에서 다시 매긴다:
#   본질 · 업황 · 경쟁력 = 가속도 원장 기준일 ≤ 그날 · KSIC = 서버와 같은 induty.json(_ksic_of) · 수주 = 시너지 월말 패널 45일 안(v1 과 같음)
#   낙폭 = 그날 이하 마지막 KOSPI 거래일에서 덩달아 하락 지금 판(도구/휩쓸림_백테스트.panel_day 창 120)과 같은 계산 — Ctx · 휩쓸림.py 함수는 읽기만
#   엇갈림 · 자홍 주가 다리 = 그날 종가의 1년 변화(G-5) — 보조로 v1 분기 말 판도 나란히 잰다
#   v3(2026-12-17, 설계 1절 끝 VERSION 3 — 0396072 로 먼저 등록): 파랑 = 분기 말 다리 · 자홍 = 그날 다리, 보조로 VERSION 2 판(둘 다 그날)을 나란히. 결과 bt_v3.*
SEEDS = (7, 11, 13, 17, 19)
FELL = ("yes", "half", "no")
OUT_V2 = ("bt_v2.json", "bt_v2_rows.json", "bt_v2.md")
OUT_V3 = ("bt_v3.json", "bt_v3_rows.json", "bt_v3.md")      # VERSION 3 — bt_v2.* 는 VERSION 2 판 숫자로 남긴다(화면 상자가 어느 판인지 가르게)


def _swept_ctx():
    """덩달아 하락과 같은 재료(가격 캐시 전 종목 · KOSPI 달력 · KSIC) — 도구/휩쓸림_백테스트.Ctx 를 읽기만 한다."""
    sp = ilu.spec_from_file_location("휩쓸림_백테스트_신호판", os.path.join(HERE, "휩쓸림_백테스트.py"))
    HB = ilu.module_from_spec(sp)
    sp.loader.exec_module(HB)
    return HB, HB.Ctx(HB.price_codes())


def drop_day(C, SWm, p_t):
    """달력 자리 p_t(판단일)의 덩달아 하락 표 — panel_day 창 120 과 같은 계산: 살아 있는(252 자리 안 바 150↑) 종목마다 120 거래일 수익률 ·
    창 앞 250 거래일 베타(1 쪽으로 반 당김) · 업종(KSIC 2자리, 자기 빼고 5곳↑) 평균 r · β → 시장 · 업종 · 회사 몫 · 갈래.
    돌려줌 ({code: 표 행(갈래 있는 것만 — 지금 판 result.json 행과 같은 칸)}, {code: 같은 창 수익률 %(살았든 아니든 — 표에 없는 회사의 '안 빠짐 · 모름')})."""
    p0 = p_t - SWm.W
    if p0 - SWm.BETA_WIN < 0:
        return {}, {}
    m = C.K[p_t] / C.K[p0] - 1
    rows, rwin = {}, {}
    for c in C.px:
        r = C.ret(c, p0, p_t)
        if r is not None:
            rwin[c] = r * 100
        if r is None or not C.live(c, p_t):
            continue
        b, _ = C.beta(c, p0)
        bs = SWm.shrink(b)
        if bs is None:
            continue
        rows[c] = {"r": r, "b": bs}
    grp_ = {}
    for c in rows:
        grp_.setdefault(C.sec.get(c), []).append(c)
    out = {}
    for c, x in rows.items():
        sec = C.sec.get(c)
        peers = [y for y in grp_.get(sec) or [] if y != c] if sec else []
        r_s = b_s = None
        if len(peers) >= SWm.PEERS_MIN:
            r_s = sum(rows[y]["r"] for y in peers) / len(peers)
            b_s = sum(rows[y]["b"] for y in peers) / len(peers)
        d = SWm.decompose(x["r"], m, x["b"], r_s, b_s)
        cls = SWm.cls_of(x["r"] * 100, d["own"] * 100)
        if cls is None:
            continue
        out[c] = {"cls": cls, "r": x["r"] * 100, "mkt_p": d["mkt"] * 100, "sec_p": d["sec"] * 100, "own_p": d["own"] * 100,
                  "share": SWm.own_share(x["r"] * 100, d["own"] * 100), "sec2": sec, "n_peers": len(peers)}
    return out, rwin


class FitMat:
    """세 겹 재료 — 회사마다 원장 점 · 기준일 · 금융 · 지주 · KSIC 2자리(서버 _run_beads 와 같은 길). 그날 전 종목 fin_summary · 업종 합 · 순위."""

    def __init__(self, codes):
        self.pts, self.kd, self.fin, self.hold, self.sec = {}, {}, {}, {}, {}
        for code in codes:
            d = S._druck_read(code)
            pts = [p for p in (d or {}).get("points") or [] if p.get("n") is not None and str(p.get("기준일") or "")[:8]]
            if not pts:
                continue
            ksic = S._ksic_of(S.corp_code_of(code) or "")
            co = S.company_by_code(code) or {}
            self.pts[code] = pts
            self.kd[code] = sorted({str(p["기준일"])[:8] for p in pts})
            self.fin[code] = KM.is_fin(ksic, (d or {}).get("basis"))
            self.hold[code] = KM.is_hold(ksic, co.get("name") or code)
            self.sec[code] = ksic[:2] if len(ksic) >= 2 else None
        self.cache, self.day = {}, {}

    def fs(self, code, t):
        """fin_summary(점, t) — 아는 점 묶음(기준일 ≤ t)이 같으면 다시 셈하지 않고 낡음(200일)만 그날로 다시 잰다."""
        kd = self.kd.get(code)
        if not kd:
            return None
        i = bisect.bisect_right(kd, t)
        if i == 0:
            return None
        key = (code, i)
        if key not in self.cache:
            self.cache[key] = KM.fin_summary(self.pts[code], t, self.fin[code], self.hold[code])
        base = self.cache[key]
        if base is None:
            return None
        out = dict(base)
        try:
            out["stale"] = (KM._d8(t) - KM._d8(base["qend"])).days > KM.FIT_STALE
        except (TypeError, ValueError):
            out["stale"] = True
        return out

    def at(self, t):
        """그날 (fsums, 업종 합, 순위) — 격자는 날짜순이라 마지막 날 하나만 들고 있는다."""
        if t not in self.day:
            fsums = {c: self.fs(c, t) for c in self.pts}
            self.day = {t: (fsums, KM.industry_totals(fsums, self.sec), KM.industry_ranks(fsums, self.sec))}
        return self.day[t]


def build_v2(limit=None, ver=2):
    """ver 2 = 엇갈림 · 자홍 둘 다 그날 다리(보조 = v1 분기 말 판) · ver 3 = 파랑 분기 말 · 자홍 그날(보조 = VERSION 2 판)."""
    t0 = time.time()
    HB, C = _swept_ctx()
    SWm = HB.SW
    VP = [r for r in J(VAL_PANEL) if r.get("ex12m") is not None and r.get("date") and r.get("lab")]
    VP.sort(key=lambda r: (r["date"], r["code"]))
    if limit:
        VP = VP[:limit]
    spec = J(VAL_SCORE)
    SPB = _load_syn()
    EX = {}
    try:
        for x in J(EXL_ROWS):
            EX.setdefault(x["code"], []).append((x["d"], x))
        for v in EX.values():
            v.sort(key=lambda x: x[0])
    except Exception:
        EX = {}
    FM = FitMat([c["code"] for c in S.INDEX.get("companies", []) if c.get("code")])
    print("격자 %d행 · 시너지 %d곳 · 수출 %d곳 · 원장 %d곳 · 가격 %d종목 · KOSPI %s~%s — %.0f초"
          % (len(VP), len(SPB), len(EX), len(FM.pts), len(C.px), C.D[0], C.D[-1], time.time() - t0), flush=True)
    rows, drop_cache = [], {}
    for i, r in enumerate(VP):
        code, date, lab = r["code"], r["date"], r["lab"]
        if date < SB._RISK_FROM:
            continue
        fin = bool(S.VAL_FIN.search(W.IND.get(code) or ""))
        sr = _asof(SPB.get(code, []), date, SYN_LAG)
        syn = None
        if sr is not None:
            syn = {"reliable": bool(sr.get("reliable")), "p_su": (sr.get("parts") or {}).get("수주"), "stage": sr.get("stage"), "btb": sr.get("btb"), "cover_chg": sr.get("cover_chg")}
        dk = _druck(code).get(lab)
        gap = gap_q = None
        cut_ = W.shift(date, DRK_LAG)
        if dk and dk["known"] and dk["known"] <= cut_:
            # 이익률 다리도 그날 알던 분기만 — 창 8분기에 그날 모르던 분기(뒤에 정정된 앞 분기)가 끼면 dm 없음(2026-12-17, fin_summary 와 같은 생각)
            dm_ = dk["dm"] if (dk.get("win") and dk["win"] <= cut_) else None
            gap = {"dm": dm_, "dp": W.ret(code, W.shift(date, -365), date), "label": lab}      # 그날 종가 1년(G-5)
            gap_q = {"dm": dm_, "dp": dk["dp"], "label": lab}                                     # v1 — 분기 말 종가 1년
        gap_v3 = dict(gap_q, dp_day=gap["dp"]) if gap_q else None                                  # VERSION 3 — 파랑 분기 말 · 자홍 그날
        val = {"per": r.get("per"), "pct": r.get("per_pct"), "n": None}
        tier, score, red = _val_tier(r, spec, fin)
        dip = None if tier is None else {"tier": tier, "score": score, "dd": r.get("dd"), "ni_yoy": r.get("ni_yoy"), "red": red, "fell": True}
        vc = _vc(code)
        chain = None
        hit = [x for x in vc if x[0] <= date]
        if hit:
            _, custs, y = hit[-1]
            if custs:
                p3 = _p3(date)
                chain = {"custs": [{"code": cd, "name": nm, "pct": pct, "p3": p3.get(cd)} for cd, nm, pct in custs], "year": y}
        earn = None
        if r.get("op_yoy") is not None or (dk and dk.get("B")):
            earn = {"A": bool(r.get("op_yoy") is not None and r.get("rev_yoy") is not None and r["op_yoy"] >= KM.TH["op_yoy"] and r["rev_yoy"] >= KM.TH["rev_yoy"]),
                    "B": bool(dk and dk.get("B")), "op_yoy": r.get("op_yoy"), "rev_yoy": r.get("rev_yoy"), "fin": fin}
        exp = None
        if code in EX and date >= EXL_FROM:
            ex = _asof(EX[code], date, EXL_LAG)
            exp = {"clue": bool(ex), "grade": (ex or {}).get("grade"), "cur": (ex or {}).get("cur")}
        ob = _orbit(code)
        text = None
        for dd_ in (date, W.shift(date, -1), W.shift(date, 1), W.shift(date, -2), W.shift(date, 2), W.shift(date, -3), W.shift(date, 3)):
            if dd_ in ob:
                x, tier_t, label_t, stamp = ob[dd_]
                text = {"x": x, "tier": tier_t, "label": label_t, "stamp": stamp}
                break
        flags = SYN.risk_flags(SB.risk_s12(code, date))
        # ③ 낙폭 — 그날 이하 마지막 KOSPI 거래일
        p_t = bisect.bisect_right(C.D, date) - 1
        if p_t not in drop_cache:
            drop_cache.clear()
            drop_cache[p_t] = drop_day(C, SWm, p_t) if p_t >= 0 else ({}, {})
        drows, rwin = drop_cache[p_t]
        fsums, tots, ranks = FM.at(date)
        inp = {"code": code, "syn": syn, "gap": gap_v3 if ver >= 3 else gap, "val": val, "dip": dip, "chain": chain, "earn": earn, "exp": exp, "text": text,
               "risk": {"level": None, "flags": flags, "kis": []}}
        inp.update(KM.fit_inputs(code, fsums.get(code), FM.sec.get(code), tots, ranks, drows.get(code), rwin.get(code)))
        s = KM.string(inp)
        sq = KM.string(dict(inp, gap=gap if ver >= 3 else gap_q))          # 나란히 잰 다른 판(v2: v1 분기 말 · v3: VERSION 2 그날)
        f = s["fit"]
        g = f["ground"]
        rw = rwin.get(code)
        rows.append({"code": code, "t": r["t"], "date": date, "y": r["ex12m"], "k": s["k"], "k_ref": s["k_ref"], "n_known": s["n_known"],
                     "on": {k: b["on"] for k, b in s["beads"].items()}, "known": {k: b["known"] for k, b in s["beads"].items()},
                     "gated": s["gated"], "gates": [x["key"] for x in s["gates"]],
                     "tier": s["tier"], "body": f["body"]["v"], "ground": g["v"], "su": g["su"]["v"], "ind": g["ind"]["v"], "top": g["top"]["v"],
                     "drop": f["drop"]["v"], "rwin": rw, "fell": rw is not None and rw <= KM.FIT_DROP,
                     "k_alt": sq["k"], "gap_alt_on": sq["beads"]["gap"]["on"], "gap_alt_known": sq["beads"]["gap"]["known"], "gated_alt": sq["gated"]})
        if i % 3000 == 0:
            print("  %d/%d — %.0f초" % (i, len(VP), time.time() - t0), flush=True)
    print("세 겹 줄 %d행 · 회사 %d곳 — %.0f초" % (len(rows), len({r["code"] for r in rows}), time.time() - t0), flush=True)
    return rows


def _env(cis):
    """씨앗마다 구간 → 바깥 끝(하나라도 없으면 없음)."""
    if not cis or any(c is None or c[0] is None or c[1] is None for c in cis):
        return [None, None]
    return [min(c[0] for c in cis), max(c[1] for c in cis)]


def test_env(rows, fa, fb):
    """주 지표 M3 — fa 중앙 − fb 중앙 · 회사 · 해 재표본 90% 를 씨앗 5개로(바깥 끝) · 앞/뒤 · 라벨(v1 test 와 같은 넷)."""
    f = _diff_fn(fa, fb)
    sub = [r for r in rows if fa(r) or fb(r)]
    if sum(1 for r in sub if fa(r)) < MIN_SIDE or sum(1 for r in sub if fb(r)) < MIN_SIDE:
        return None
    cs = [list(W.boot(sub, f, seed=s)) for s in SEEDS]
    ys = [list(SB.boot_year(sub, f, seed=s)) for s in SEEDS]
    c, yr = _env(cs), _env(ys)
    e, l = f([r for r in sub if r["t"] < W.SPLIT]), f([r for r in sub if r["t"] >= W.SPLIT])
    four, four_hi = (c[0], yr[0], e, l), (c[1], yr[1], e, l)
    if all(x is not None and x > 0 for x in four):
        lab = "근거 있음"
    elif all(x is not None and x < 0 for x in four_hi):
        lab = "반대"
    else:
        lab = "근거 약함"
    return {"diff": f(sub), "ci": c, "ci_year": yr, "early": e, "late": l, "a": grp([r for r in sub if fa(r)]), "b": grp([r for r in sub if fb(r)]),
            "label": lab, "seeds": {"seeds": list(SEEDS), "ci": cs, "ci_year": ys}}


def report_v2(rows, ver=2):
    fell = [r for r in rows if r["drop"] in FELL]
    clear = [r for r in rows if not r["gated"]]
    rep = {"v": KM.VERSION, "at": dt.datetime.now().isoformat(timespec="seconds"), "grid": "value/bt_panel.json 보고서 접수일",
           "dates": [min(r["date"] for r in rows), max(r["date"] for r in rows)], "n": len(rows), "firms": len({r["code"] for r in rows}),
           "n_fell": sum(1 for r in rows if r["fell"]), "n_drop": len(fell), "risk_from": SB._RISK_FROM, "spec": "docs/superpowers/specs/2026-12-16-beads-fit-design.md (0efa22f%s)" % (" · VERSION 3 0396072" if ver >= 3 else ""),
           "base_keys": KM.BASE_KEYS, "ref_keys": KM.REF_KEYS,
           "primary_def": "120거래일 −20%↓ 빠져 ③ 갈래가 매겨진 행(시장 · 업종 탓 · 반반 · 회사 탓)만 놓고, 세 겹 모두(A: ① 본질 맞다 · ② 근거 맞다 · ③ 시장 · 업종 탓) 행의 "
                          "12개월 초과수익 중앙 − 빠진 나머지 행의 중앙. 회사 재표본 · 해 재표본 90% 를 씨앗 5개로 — 다섯 가운데 바깥 끝. "
                          "넷(회사 하한 · 해 하한 · ~2019 · 2020~) 다 > 0 '근거 있음', 넷(상한 · 앞 · 뒤) 다 < 0 '반대', 그 밖 '근거 약함'."}
    A = lambda r: r["tier"] == "A"
    rep["primary"] = test_env(fell, A, lambda r: not A(r))
    y_, n_ = (lambda key: (lambda r: r[key] == "yes")), (lambda key: (lambda r: r[key] == "no"))
    b_yes = [r for r in fell if r["body"] == "yes"]
    bg_yes = [r for r in b_yes if r["ground"] == "yes"]
    gap_day = [r for r in clear if r["known"]["gap"] and (r["k"] - (1 if r["on"]["gap"] else 0)) >= 1]
    rep["v"] = ver
    gap_alt = [r for r in rows if not r["gated_alt"] and r["gap_alt_known"] and (r["k_alt"] - (1 if r["gap_alt_on"] else 0)) >= 1]
    if ver >= 3:
        nm = ("새 K M1 — 빨간불 없는 행 근거 2개↑ − 1개(v1 과 같은 표본 · 엇갈림 다리는 결과를 본 뒤 골랐다 — 새 근거가 아니다)",
              "엇갈림 보태는 몫 — 분기 말 종가 1년 판(VERSION 3 · 결과를 본 뒤 고른 판 — 새 근거 아님)", "엇갈림 보태는 몫 — 그날 종가 1년 판(VERSION 2 정의, 나란히)")
    else:
        nm = ("새 K M1 — 빨간불 없는 행 근거 2개↑ − 1개(v1 과 같은 표본이라 새 근거가 아니다)",
              "엇갈림 보태는 몫 — 그날 종가 1년 판(VERSION 2)", "엇갈림 보태는 몫 — 분기 말 종가 1년 판(v1 정의, 나란히)")
    sup = [
        [nm[0], test(clear, lambda r: r["k"] >= 2, lambda r: r["k"] == 1, label=False)],
        [nm[1], test(gap_day, lambda r: r["on"]["gap"], lambda r: not r["on"]["gap"], label=False)],
        [nm[2], test(gap_alt, lambda r: r["gap_alt_on"], lambda r: not r["gap_alt_on"], label=False)],
        ["빠진 행 안 A + B − 나머지", test(fell, lambda r: r["tier"] in ("A", "B"), lambda r: r["tier"] not in ("A", "B"), label=False)],
        ["층 ① — 빠진 행 안 본질 맞다 − 아니다", test(fell, y_("body"), n_("body"), label=False)],
        ["층 ② — 빠진 행 · ① 맞다 안 근거 맞다 − 아니다", test(b_yes, y_("ground"), n_("ground"), label=False)],
        ["층 ③ — 빠진 행 · ①② 맞다 안 시장 · 업종 탓 − 회사 탓", test(bg_yes, y_("drop"), n_("drop"), label=False)],
        ["근거 하나 — 빠진 행 · ① 맞다 안 수주 맞다 − 아니다(잰 행만)", test(b_yes, y_("su"), n_("su"), label=False)],
        ["근거 하나 — 빠진 행 · ① 맞다 안 업황 맞다 − 아니다(잰 행만)", test(b_yes, y_("ind"), n_("ind"), label=False)],
        ["근거 하나 — 빠진 행 · ① 맞다 안 경쟁력 맞다 − 아니다(잰 행만)", test(b_yes, y_("top"), n_("top"), label=False)],
    ]
    rep["sup"] = sup
    rep["tiers"] = [["A 세 겹 모두", grp([r for r in rows if r["tier"] == "A"])], ["B 세 겹(반반)", grp([r for r in rows if r["tier"] == "B"])],
                    ["C 본질 · 근거만", grp([r for r in rows if r["tier"] == "C"])], ["D 그 밖", grp([r for r in rows if r["tier"] == "D"])],
                    ["빠진 행 — A 밖(M3 비교 묶음)", grp([r for r in fell if r["tier"] != "A"])], ["빠진 행 전체", grp(fell)], ["전체", grp(rows)]]
    cols = [["n", "행"], ["fell", "빠진 행"], ["drop", "갈래 매김"], ["body", "① 잼"], ["su", "수주 잼"], ["ind", "업황 잼"], ["top", "경쟁력 잼"], ["A", "A"], ["B", "B"]]
    cov = []
    for yy in sorted({r["t"][:4] for r in rows}):
        R = [r for r in rows if r["t"][:4] == yy]
        cov.append([yy, {"n": len(R), "fell": sum(1 for r in R if r["fell"]), "drop": sum(1 for r in R if r["drop"] in FELL),
                         "body": sum(1 for r in R if r["body"] != "unk"), "su": sum(1 for r in R if r["su"] != "unk"), "ind": sum(1 for r in R if r["ind"] != "unk"),
                         "top": sum(1 for r in R if r["top"] != "unk"), "A": sum(1 for r in R if r["tier"] == "A"), "B": sum(1 for r in R if r["tier"] == "B")}])
    rep["coverage"], rep["coverage_cols"] = cov, cols
    rep["drop_n"] = {k: sum(1 for r in rows if r["drop"] == k) for k in ("yes", "half", "no", "up", "unk")}
    rep["limits"] = [
        "표본 = 2026-10-01 시가총액 상위 1,000곳 가운데 수집된 곳 — 상장폐지뿐 아니라 그 뒤 작아진 회사도 없다 · 견주는 전 종목 중앙도 지금 상장 종목 · 묶음끼리 차이도 이 선택에서 자유롭지 않다",
        "KSIC 는 지금 분류를 과거에 쓴다 · 수주 패널은 171곳 월말뿐 · 자본총계는 비지배 포함 · 원장 값은 마지막으로 받은 것(정정은 기준일로만 거름)",
        "업황(동료 합 4분기 연속 · 자기 4분기 연속) · 경쟁력(영업이익률과 ROE 둘 다 업종 상위 10%) 문턱 둘은 이번에 새로 정했다(외부 검증 없음)",
        "낙폭 갈래는 덩달아 하락 탭과 같은 함수로 그날 다시 쪼갰다 — 그 탭 검증에서 급락 국면(지수 −15%↓) 안에서는 거의 못 갈랐다",
        "작전주 꼴 · KIS 상태는 과거 재현이 없어 빨간불에 못 넣었다(빨간불은 12개월 희석 · 부실 · 둔화 · 자홍) — ① 본질은 그중 위험 · 둔화만 본다",
        "보고서 접수일 격자라 같은 회사가 해마다 4번 겹친다 — 회사 · 해 재표본으로 감안",
        "근거 하나 — 수주 줄이 빈 것은 구조상이다: 수주 아니다 = 북투빌 < 1 = 잔고 감소 = 둔화 빨간불이라 ① 에서 먼저 걸러진다 — 구조상 빈칸",
    ]
    if ver >= 3:
        rep["limits"].append("엇갈림 파랑 다리(분기 말)는 그날 다리 결과(+0.8 → −0.9)와 v1 숫자(+6.4)를 본 뒤 사용자가 고른 판이다 — 이 표의 엇갈림 · 새 K 숫자는 새 근거가 아니다(자홍은 그날 다리)")
    return rep


def md_v2(rep):
    o = ["# 신호판 세 겹 검증(VERSION %d) — %s\n\n" % (rep["v"], rep["at"][:16].replace("T", " ")),
         "설계 %s. 격자 %s %s~%s · %d행 · %d곳 · 120거래일 −20%%↓ 빠진 행 %d · 갈래 매긴 행 %d.\n\n주 지표: %s\n\n"
         % (rep["spec"], rep["grid"], rep["dates"][0], rep["dates"][1], rep["n"], rep["firms"], rep["n_fell"], rep["n_drop"], rep["primary_def"]),
         "| 비교 | 차이(%p) | 90% 회사 | 90% 해 | ~2019 | 2020~ | 행 a / b | 라벨 |\n|---|---|---|---|---|---|---|---|\n",
         _tline("**M3 빠진 행 안 A − 나머지(씨앗 5개 바깥 끝)**", rep["primary"])]
    for nm, t in rep["sup"]:
        o.append(_tline(nm, t))
    o.append("\n## 묶음표(12개월 초과수익)\n\n| 묶음 | 행 | 회사 | 중앙 | 이긴 % | −30%↓ % | ~2019 | 2020~ |\n|---|---|---|---|---|---|---|---|\n")
    for k, g in rep["tiers"]:
        o.append("| %s | %d | %d | %s | %s | %s | %s | %s |\n" % (k, g["n"], g["firms"], _p(g["med"]), _p(g["hit"], 0), _p(g["crash"], 0), _p(g["early"]), _p(g["late"])))
    o.append("\n## 덮임 — 해마다 잰 행\n\n| 해 | " + " | ".join(n for _, n in rep["coverage_cols"]) + " |\n|" + "---|" * (len(rep["coverage_cols"]) + 1) + "\n")
    for yy, c in rep["coverage"]:
        o.append("| %s | %s |\n" % (yy, " | ".join(str(c[k]) for k, _ in rep["coverage_cols"])))
    o.append("\n낙폭 갈래 수: %s\n" % " · ".join("%s %d" % (k, v) for k, v in rep["drop_n"].items()))
    o.append("\n## 한계\n\n" + "".join("- %s\n" % x for x in rep["limits"]))
    return "".join(o)


def main_v2(a):
    ver = 3 if a.mode == "v3" else 2
    rows = build_v2(a.limit, ver)
    rep = report_v2(rows, ver)
    os.makedirs(a.out, exist_ok=True)
    fj, fr, fm = (os.path.join(a.out, x) for x in (OUT_V3 if ver >= 3 else OUT_V2))
    with open(fj, "w", encoding="utf-8") as fh:
        json.dump(rep, fh, ensure_ascii=False)
    with open(fr, "w", encoding="utf-8") as fh:
        json.dump(rows, fh, ensure_ascii=False)
    text = md_v2(rep)
    with open(fm, "w", encoding="utf-8") as fh:
        fh.write(text)
    print(text)


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=("v1", "v2", "v3"), help="v1 = 근거 신호 켜진 수(bt.json) · v2 = 세 겹 주 지표 M3(bt_v2.json) · "
                    "v3 = 같은 M3, 엇갈림 파랑 분기 말 · 자홍 그날(bt_v3.json) — 꼭 적는다(2026-12-17)")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args()
    if a.mode == "v1" and KM.VERSION >= 2 and os.path.abspath(a.out) == os.path.abspath(OUT):
        ap.error("VERSION %d 에서 v1 을 기본 폴더에 쓰면 화면의 v1 검증(값이 근거이던 판) bt.json 이 새 K 결과로 덮인다 — --out 으로 다른 폴더를 준다" % KM.VERSION)
    if a.mode in ("v2", "v3"):
        return main_v2(a)
    rows = build(a.limit)
    rep = report(rows)
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "bt.json"), "w", encoding="utf-8") as fh:
        json.dump(rep, fh, ensure_ascii=False)
    with open(os.path.join(a.out, "bt_rows.json"), "w", encoding="utf-8") as fh:
        json.dump(rows, fh, ensure_ascii=False)
    text = md(rep)
    with open(os.path.join(a.out, "bt.md"), "w", encoding="utf-8") as fh:
        fh.write(text)
    print(text)


if __name__ == "__main__":
    main()
