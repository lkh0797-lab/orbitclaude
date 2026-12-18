# -*- coding: utf-8 -*-
"""
덩달아 하락(파일 이름 휩쓸림) — 낙폭 쪼개기(시장 · 업종 · 회사 몫) · 지금 판 · 달말 패널 검증 (2026-10-27, EXHIBIT 11). 규칙은 휩쓸림.py(2026-10-27 설계 때 정함 · 외부 검증 없음).

단계
  latest  가격 캐시 988 종목 + KOSPI(ECOS + price_idx 이어 붙임) + 가속도 캐시 → 마지막 종가일의 전 종목 분해 · 갈래 · 사업 · 값 자리 · 신호판 K 붙임. 1분쯤.
  full    latest + 2013-01~ 달말 패널(판단일 달말 종가 → 다음 거래일에 사서 126 · 252 거래일) → 주 지표 · 격자 · 갈라 보기 · 민감도. 몇 분.
시점: 판단은 달말 종가와 기준일 ≤ 그날인 분기 값, 베타는 낙폭 창(120 거래일) 앞 250 거래일. 산다 = 다음 거래일 종가. 초과 = 종목 − 같은 날 전 종목 평균(생존 종목).
한계: 지금 살아 있는 회사만(생존 편향) · 2013 이후 · 해 덩어리 13개 · 베타는 과거 추정 · KSIC 2자리 업종은 거칠다 · 분기 값은 마지막으로 받은 원장.
실행: py -3.13 -X utf8 도구/휩쓸림_백테스트.py [--full] [--boot N] [--out 폴더] [--codes 쉼표] [--months N]
결과: .cache/휩쓸림/result.json(화면 · 지금 판) · bt.json(패널 검증) · run.log(서버가 띄울 때)
"""
import os, sys, re, json, time, math, argparse, bisect, datetime as dt, importlib.util as ilu

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.dirname(HERE)
CACHE = os.path.join(BASE, ".cache")
OUT = os.path.join(CACHE, "휩쓸림")
PX_START = "20100104"
REGIME_DD = -15.0                  # 그날 KOSPI 가 1년 고점보다 이만큼 빠져 있으면 '시장 국면'(갈라 보기용)
SPLIT = "20200101"                 # 앞 / 뒤


def _load(name, file):
    sp = ilu.spec_from_file_location(name, os.path.join(BASE, file))
    m = ilu.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


SW = _load("휩쓸림", "휩쓸림.py")
G = _load("공포", "공포.py")
DRK = _load("드러켄밀러", "드러켄밀러.py")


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
    return None if v is None or (isinstance(v, float) and not math.isfinite(v)) else round(v, d)


# ---------------------------------------------------------------- 재료
def load_names():
    out = {}
    try:
        for ln in open(os.path.join(BASE, "종목.txt"), encoding="utf-8", errors="replace"):
            m = re.match(r"^([0-9][0-9A-Z]{5})\s*#\s*\d+위\s+(.*?)\s+\((KOSPI|KOSDAQ)", ln)
            if m:
                out[m.group(1)] = (m.group(2).strip(), m.group(3))
    except OSError:
        pass
    return out


def price_codes():
    try:
        return sorted(f[:-5] for f in os.listdir(os.path.join(CACHE, "price")) if f.endswith(".json") and re.match(r"^[0-9][0-9A-Z]{5}\.json$", f))
    except OSError:
        return []


def load_kospi():
    """ECOS KOSPI(공포 캐시) 뒤에 price_idx/KOSPI.json 을 이어 붙인다(공포.splice_recent) → 날짜 오름차순 (dates, closes)."""
    base = ((_json(os.path.join(CACHE, "공포", "ecos_802Y001_0001000.json")) or {}).get("v")) or {}
    extra = _json(os.path.join(CACHE, "price_idx", "KOSPI.json")) or {}
    merged, added = G.splice_recent(base, extra) if base else (dict(extra), [])
    ds = sorted(d for d, v in merged.items() if d >= PX_START and isinstance(v, (int, float)) and v > 0)
    return ds, np.array([merged[d] for d in ds], dtype=float), added


def load_corp_ksic(codes):
    try:
        TB = _load("탑픽_백테스트", os.path.join("도구", "탑픽_백테스트.py"))
        corp_of = TB.load_corp_map()
        return TB.load_ksic({c: corp_of.get(c) for c in codes if corp_of.get(c)})
    except Exception as e:
        log("업종코드 못 읽음: %s" % e)
        return {}


def _days(a, b):
    return (dt.date(int(b[:4]), int(b[4:6]), int(b[6:8])) - dt.date(int(a[:4]), int(a[4:6]), int(a[6:8]))).days


# ---------------------------------------------------------------- 맥락 — 달력 위에 가격 · 분기 값
class Ctx:
    def __init__(self, codes):
        t0 = time.time()
        self.names = load_names()
        self.D, self.K, added = load_kospi()
        self.pos = {d: i for i, d in enumerate(self.D)}
        self.Dn = np.array([_days(PX_START, d) for d in self.D])          # 달력 자리 → 날 수(묵음 재기)
        log("KOSPI %d 일 %s ~ %s (이어 붙인 날 %d)" % (len(self.D), self.D[0], self.D[-1], len(added)))
        self.px = {}
        for c in codes:
            s = _json(os.path.join(CACHE, "price", c + ".json"))
            if not s:
                continue
            ks = sorted(k for k in s if isinstance(s[k], (int, float)) and s[k] > 0 and k >= PX_START)
            if len(ks) < 2:
                continue
            # KOSPI 달력 끝 뒤의 바(지수가 아직 안 붙은 날)는 버린다 — 안 그러면 마지막 자리에 다음 날 종가가 겹쳐 수익률 · 베타 짝이 어긋난다(2026-10-27 검토)
            n_after = sum(1 for k in ks if k > self.D[-1])
            if n_after:
                self.n_after = getattr(self, "n_after", 0) + n_after
                ks = [k for k in ks if k <= self.D[-1]]
                if len(ks) < 2:
                    continue
            kp = np.searchsorted(np.array(self.D), np.array(ks), side="right") - 1          # 바 날짜 → 그날 또는 바로 앞 달력 자리
            cl = np.array([s[k] for k in ks], dtype=float)
            keep = np.ones(len(kp), dtype=bool)
            keep[:-1] = kp[:-1] != kp[1:]                                                 # 같은 자리에 둘이면 뒤 것
            kp, cl = kp[keep], cl[keep]
            ok = kp >= 0
            kp, cl = kp[ok], cl[ok]
            if len(kp) < 2:
                continue
            lcl = np.log(cl)
            lk = np.log(self.K[kp])
            self.px[c] = {"kp": kp, "cl": cl, "rr": np.diff(lcl), "mm": np.diff(lk)}
        log("가격 %d 종목 · KOSPI 끝(%s) 뒤 바 %d개 버림 (%.0f초)" % (len(self.px), self.D[-1], getattr(self, "n_after", 0), time.time() - t0))
        t0 = time.time()
        self.pts, self.basis = {}, {}
        for c in self.px:
            p = os.path.join(CACHE, "druck", c + ".json")
            d = DRK.read_cache(p) if os.path.exists(p) else None
            if d:
                self.pts[c] = sorted([x for x in (d.get("points") or []) if x.get("n") is not None], key=lambda x: x["n"])
                self.basis[c] = d.get("basis")
        self.ksic = load_corp_ksic(list(self.px))
        self.fin = {c: SW.is_fin(self.ksic.get(c), self.basis.get(c)) for c in self.px}
        self.hold = {c: SW.is_hold(self.ksic.get(c), (self.names.get(c) or (c,))[0]) for c in self.px}
        self.sec = {c: SW.ksic2(self.ksic.get(c)) for c in self.px}
        log("분기 값 %d · 업종코드 %d · 금융 %d · 지주 %d (%.0f초)" % (len(self.pts), sum(1 for c in self.px if self.ksic.get(c)), sum(self.fin.values()),
                                                                 sum(self.hold.values()), time.time() - t0))

    # -- 가격
    def close_at(self, c, p, stale=SW.STALE):
        """달력 자리 p 의 종가 — 그 자리 또는 바로 앞 바, 날 수로 stale 안이면. (종가, 바 인덱스) 아니면 (None, None)."""
        x = self.px.get(c)
        if x is None or p < 0 or p >= len(self.D):
            return None, None
        i = int(np.searchsorted(x["kp"], p, side="right")) - 1
        if i < 0 or self.Dn[p] - self.Dn[x["kp"][i]] > stale:
            return None, None
        return float(x["cl"][i]), i

    def live(self, c, p):
        x = self.px.get(c)
        if x is None:
            return False
        i0 = int(np.searchsorted(x["kp"], p - 252, side="left"))
        i1 = int(np.searchsorted(x["kp"], p, side="right"))
        return i1 - i0 >= SW.LIVE_BARS

    def ensure_ew(self):
        """보통 종목 잣대(2026-12-16 보조) — 같은 무게 지수 self.E(달력 자리마다 수준, 첫 자리 1)와 종목마다 같은 바 사이 지수 로그 수익률 mm_ew.
        그날 수익률 = 앞 달력 자리에도 바가 있던 종목들의 단순 수익률 평균(SW.ew_daily — ±35% 자름 · 30종목 미만이면 0). 한 번만 만든다."""
        if getattr(self, "E", None) is not None:
            return
        n = len(self.D)
        tot, cnt = np.zeros(n), np.zeros(n)
        for x in self.px.values():
            kp, cl = x["kp"], x["cl"]
            if len(kp) < 2:
                continue
            nxt = kp[1:] == kp[:-1] + 1
            r = cl[1:] / cl[:-1] - 1
            ok = nxt & np.isfinite(r)
            np.add.at(tot, kp[1:][ok], np.clip(r[ok], -SW.EW_CLIP, SW.EW_CLIP))
            np.add.at(cnt, kp[1:][ok], 1)
        day = np.where(cnt >= SW.EW_MIN_N, tot / np.maximum(cnt, 1), 0.0)
        day[0] = 0.0
        self.E = np.cumprod(1 + day)
        self.ew_n = cnt
        lE = np.log(self.E)
        for x in self.px.values():
            x["mm_ew"] = np.diff(lE[x["kp"]])

    def ensure_daily(self):
        """떨어진 모양(2026-12-16 보조)용 — 종목 × 달력 자리 일간 단순 수익률(앞 자리에 바가 있을 때만, ±35% 자름) · 업종(KSIC 2자리)마다 날별 합 · 수,
        KOSPI · 같은 무게 지수 날별 수익률. 한 번만 만든다."""
        if getattr(self, "Rm", None) is not None:
            return
        self.ensure_ew()
        codes = list(self.px)
        self.ci = {c: i for i, c in enumerate(codes)}
        n = len(self.D)
        Rm = np.full((len(codes), n), np.nan)
        for c, x in self.px.items():
            kp, cl = x["kp"], x["cl"]
            if len(kp) < 2:
                continue
            nxt = kp[1:] == kp[:-1] + 1
            r = cl[1:] / cl[:-1] - 1
            Rm[self.ci[c], kp[1:][nxt]] = np.clip(r[nxt], -SW.EW_CLIP, SW.EW_CLIP)
        self.Rm = Rm
        self.secS = {}
        for sec in {v for v in self.sec.values() if v}:
            idx = [self.ci[c] for c in codes if self.sec.get(c) == sec]
            sub = Rm[idx]
            self.secS[sec] = (np.nansum(sub, axis=0), np.sum(~np.isnan(sub), axis=0))
        self.eday = np.concatenate([[np.nan], self.E[1:] / self.E[:-1] - 1])

    def shape(self, c, p0, p_t):
        """떨어진 모양 — 낙폭 창(p0 뒤 첫 날 ~ p_t) 날마다 종목 · 동료 평균(자기 제외 PEERS_MIN↑, 아니면 같은 무게 지수) → SW.shape_of.
        jd_d(가장 큰 혼자 급락일 날짜) · jd_r(그날 종목 수익률)를 더한다. 못 재면 None."""
        self.ensure_daily()
        i = self.ci.get(c)
        if i is None:
            return None
        w = slice(p0 + 1, p_t + 1)
        ri = self.Rm[i, w]
        ed = self.eday[w]
        peer = ed.copy()
        sec = self.sec.get(c)
        if sec in self.secS:
            S, N = self.secS[sec]
            have = ~np.isnan(ri)
            ns = N[w] - have
            ss = S[w] - np.where(have, ri, 0.0)
            peer = np.where(ns >= SW.PEERS_MIN, ss / np.maximum(ns, 1), ed)
        f = lambda v: None if (v is None or not np.isfinite(v)) else float(v)
        out = SW.shape_of([f(v) for v in ri], [f(v) for v in peer])
        k = out["jd_i"]
        out["jd_d"] = self.D[p0 + 1 + k] if k is not None else None
        out["jd_r"] = float(ri[k]) if k is not None else None
        return out

    def beta(self, c, p0, win=SW.BETA_WIN, key="mm"):
        """낙폭 창이 시작하는 자리 p0 앞 win 거래일의 바들로 OLS 베타(일간 로그 수익률, 같은 바 사이 KOSPI — key="mm_ew" 면 같은 무게 지수). 바가 적으면 None."""
        x = self.px.get(c)
        if x is None or key not in x:
            return None, 0
        i0 = int(np.searchsorted(x["kp"], p0 - win, side="left"))
        i1 = int(np.searchsorted(x["kp"], p0, side="right"))
        n = i1 - i0
        if n < SW.BETA_MIN_N:
            return None, n
        ys, xs = x["rr"][i0:i1 - 1], x[key][i0:i1 - 1]
        if len(xs) < 2:
            return None, n
        xm, ym = xs.mean(), ys.mean()
        sxx = float(((xs - xm) ** 2).sum())
        if sxx <= 0:
            return None, n
        return float(((xs - xm) * (ys - ym)).sum() / sxx), n

    def ret(self, c, p0, p1):
        a, _ = self.close_at(c, p0)
        b, _ = self.close_at(c, p1)
        return (b / a - 1) if (a and b) else None

    def buy_pos(self, c, p_t, max_gap=3):
        """판단일 자리 p_t 다음 바 — 달력 자리로 max_gap 안(연휴는 달력에 없으니 건너뛴다 · 거래정지만 걸러진다)일 때 그 바의 달력 자리."""
        x = self.px.get(c)
        if x is None:
            return None
        i = int(np.searchsorted(x["kp"], p_t, side="right"))
        if i >= len(x["kp"]) or x["kp"][i] - p_t > max_gap:
            return None
        return int(x["kp"][i])

    def kospi_dd(self, p, n=252):
        lo = max(0, p - n)
        hi = self.K[lo:p + 1].max()
        return (self.K[p] / hi - 1) * 100 if hi > 0 else None


# ---------------------------------------------------------------- 한 날의 판
def panel_day(C, codes, p_t, forward=True, windows=(SW.W,) + SW.W_SENS):
    """달력 자리 p_t(판단일) — 종목마다 창별 (수익률 · 베타 · 분해 · 갈래) · 사업 · 값 자리 · 적격 · (앞을 보면) 6 · 12개월 초과수익.
    돌려주는 것: (갈래가 있는 행들[창 120 기준으로 r ≤ −20 인 회사] + 적격 전 종목의 초과수익 묶음, 그날 요약)."""
    D = C.D
    t = D[p_t]
    C.ensure_ew()
    base = {}
    for w in windows:
        p0 = p_t - w
        if p0 - SW.BETA_WIN < 0:
            return [], [], {"t": t, "skip": "창 앞 자료 부족"}
        m = C.K[p_t] / C.K[p0] - 1
        rows = {}
        for c in codes:
            if c not in C.px or not C.live(c, p_t):
                continue
            r = C.ret(c, p0, p_t)
            if r is None:
                continue
            b, nb = C.beta(c, p0)
            bs = SW.shrink(b)
            if bs is None:
                continue
            rows[c] = {"r": r, "b": bs, "b_raw": b, "nb": nb}
            if w == SW.W:                                                     # 보통 종목 잣대 베타(같은 창 앞 250 거래일, 같은 반 당김)
                be, _ = C.beta(c, p0, key="mm_ew")
                rows[c]["b_ew"] = SW.shrink(be)
        # 업종 동료(자기 제외 PEERS_MIN 이상) 평균 r · 평균 β
        grp = {}
        for c, x in rows.items():
            grp.setdefault(C.sec.get(c), []).append(c)
        for c, x in rows.items():
            peers = [y for y in grp.get(C.sec.get(c)) or [] if y != c] if C.sec.get(c) else []
            if len(peers) >= SW.PEERS_MIN:
                x["r_s"] = sum(rows[y]["r"] for y in peers) / len(peers)
                x["b_s"] = sum(rows[y]["b"] for y in peers) / len(peers)
                x["n_peers"] = len(peers)
            else:
                x["r_s"] = x["b_s"] = None
                x["n_peers"] = len(peers)
            d = SW.decompose(x["r"], m, x["b"], x["r_s"], x["b_s"])
            x.update(d)
            x["share"] = SW.own_share(x["r"] * 100, x["own"] * 100)
            x["cls"] = SW.cls_of(x["r"] * 100, x["own"] * 100)
            x["cls_s"] = SW.cls_of(x["r"] * 100, x["own"] * 100, share=SW.SHARE_SENS)
        m_ew = None
        if w == SW.W:
            # 보통 종목 잣대 — 같은 동료(자기 제외 PEERS_MIN↑)로 평균 r · 평균 β_ew. 보조라 갈래 · 후보에는 안 쓴다
            m_ew = float(C.E[p_t] / C.E[p0] - 1)
            for c, x in rows.items():
                be = x.get("b_ew")
                x["mkt_ew"] = x["sec_ew"] = x["own_ew"] = x["share_ew"] = x["cls_ew"] = None
                if be is None:
                    continue
                peers = [y for y in grp.get(C.sec.get(c)) or [] if y != c and rows[y].get("b_ew") is not None] if C.sec.get(c) else []
                r_s = sum(rows[y]["r"] for y in peers) / len(peers) if len(peers) >= SW.PEERS_MIN else None
                b_s = sum(rows[y]["b_ew"] for y in peers) / len(peers) if len(peers) >= SW.PEERS_MIN else None
                d = SW.decompose(x["r"], m_ew, be, r_s, b_s)
                x["mkt_ew"], x["sec_ew"], x["own_ew"] = d["mkt"], d["sec"], d["own"]
                x["share_ew"] = SW.own_share(x["r"] * 100, d["own"] * 100)
                x["cls_ew"] = SW.cls_of(x["r"] * 100, d["own"] * 100)
        base[w] = {"m": m, "m_ew": m_ew, "rows": rows}
    main = base[SW.W]["rows"]
    # 앞 수익률 — 적격 전 종목 평균을 그날 기준으로(같은 통계 — 평균끼리)
    fwd = {}
    if forward:
        for c in main:
            pb = C.buy_pos(c, p_t)
            if pb is None:
                continue
            f = {}
            for hk, h in SW.HORIZONS.items():
                if pb + h < len(D):
                    f[hk] = C.ret(c, pb, pb + h)
            fwd[c] = f
    out, elig_rows = [], []
    for c, x in main.items():
        elig = not C.fin.get(c) and not C.hold.get(c)
        px_t, _ = C.close_at(c, p_t)
        bz = SW.biz_of(C.pts.get(c) or [], t)
        vz = SW.per_zone(C.pts.get(c) or [], t, px_t)
        pz = SW.pbr_zone(C.pts.get(c) or [], t, px_t)
        row = {"code": c, "t": t, "px": px_t, "r": x["r"], "m": base[SW.W]["m"], "b": x["b"], "b_raw": x["b_raw"], "nb": x["nb"],
               "mkt": x["mkt"], "sec": x["sec"], "own": x["own"], "has_sec": x["has_sec"], "n_peers": x["n_peers"], "r_s": x["r_s"],
               "share": x["share"], "cls": x["cls"], "cls_s": x["cls_s"],
               "biz": bz.get("cls"), "dm": bz.get("dm"), "g_op": bz.get("g_op"), "g_rev": bz.get("g_rev"), "turn": bz.get("turn"), "lab": bz.get("lab"),
               "known": bz.get("known"), "biz_why": bz.get("why"), "opm": bz.get("opm"),
               "val": vz.get("zone"), "per": vz.get("per"), "pct": vz.get("pct"), "val_n": vz.get("n"),
               "elig": elig, "fin": C.fin.get(c, False), "hold": C.hold.get(c, False), "sec2": C.sec.get(c),
               "b_ew": x.get("b_ew"), "mkt_ew": x.get("mkt_ew"), "sec_ew": x.get("sec_ew"), "own_ew": x.get("own_ew"), "share_ew": x.get("share_ew"),
               "cls_ew": x.get("cls_ew"), "pbr": pz.get("pbr"), "pbr_pct": pz.get("pct"), "pbr_zone": pz.get("zone"), "pbr_n": pz.get("n")}
        for w in SW.W_SENS:
            y = base[w]["rows"].get(c)
            row["r%d" % w] = y["r"] if y else None
            row["cls%d" % w] = y["cls"] if y else None
        row["cand"] = SW.is_cand(row)
        sh = C.shape(c, p_t - SW.W, p_t) if (row["cls"] is not None or row.get("cls_ew") is not None) else None
        for k in ("jd_n", "jd_gap", "rel_log", "jd_rel_log", "jd_d", "jd_r"):
            row[k] = sh.get(k) if sh else None
        if forward:
            f = fwd.get(c) or {}
            for hk in SW.HORIZONS:
                row["f" + hk] = f.get(hk)
        if row["cls"] is not None or row.get("cls_ew") is not None or any(row.get("cls%d" % w) for w in SW.W_SENS):
            out.append(row)
        if elig:
            elig_rows.append(row)
    if forward:
        for hk in SW.HORIZONS:
            vs = [f[hk] for f in fwd.values() if f.get(hk) is not None]
            mean_all = (sum(vs) / len(vs)) if len(vs) >= 100 else None
            for row in elig_rows + [r for r in out if not r["elig"]]:
                fv = row.get("f" + hk)
                row["ex" + hk] = (fv - mean_all) * 100 if (fv is not None and mean_all is not None) else None
            base[SW.W]["mean_" + hk] = mean_all
            base[SW.W]["n_" + hk] = len(vs)
    cls_rows = [r for r in out if r["cls"] is not None]
    summ = {"t": t, "n_live": len(main), "n_elig": len(elig_rows), "m": base[SW.W]["m"], "kospi_dd": C.kospi_dd(p_t),
            "n_drop": sum(1 for r in cls_rows if r["elig"]), "n_swept": sum(1 for r in cls_rows if r["elig"] and r["cls"] == "swept"),
            "n_mixed": sum(1 for r in cls_rows if r["elig"] and r["cls"] == "mixed"), "n_own": sum(1 for r in cls_rows if r["elig"] and r["cls"] == "own"),
            "n_swept_up": sum(1 for r in cls_rows if r["elig"] and r["cls"] == "swept" and r["biz"] == "up"),
            "n_cand": sum(1 for r in cls_rows if r["cand"]), "mean_12m": base[SW.W].get("mean_12m"), "n_12m": base[SW.W].get("n_12m"),
            "m_ew": base[SW.W].get("m_ew"), "r_med": SW._median([x["r"] for x in main.values()]), "r_mean": SW._mean([x["r"] for x in main.values()]),
            "n_drop_ew": sum(1 for r in out if r["elig"] and r.get("cls_ew") is not None),
            "n_swept_ew": sum(1 for r in out if r["elig"] and r.get("cls_ew") == "swept")}
    return out, elig_rows, summ


EP_MIN = 10                        # 과거 사례(2026-12-16 보조) — 후보가 이만큼 이상인 달이 이어진 구간마다 후보가 가장 많은 달 하나


def episodes(C, rows, months, nmin=EP_MIN):
    """과거에 후보가 무더기로 나온 달 — 그 달 후보 명단과 1년 뒤(산 날 다음 거래일부터 252 거래일) 결과, 같은 달 '회사 탓 · 사업↑' 평균.
    생존 종목 패널이라 그 뒤 상장폐지된 회사는 없다(명단에서 빠져 있다)."""
    runs, cur = [], []
    for s in months:
        if (s.get("n_cand") or 0) >= nmin:
            cur.append(s)
        elif cur:
            runs.append(cur); cur = []
    if cur:
        runs.append(cur)
    by_t = {}
    for r in rows:
        if r.get("elig") and r.get("cls") is not None:
            by_t.setdefault(r["t"], []).append(r)
    out = []
    for run in runs:
        s = max(run, key=lambda x: x["n_cand"])
        R_ = by_t.get(s["t"]) or []
        cand = [r for r in R_ if r.get("cand")]
        own = [r for r in R_ if r.get("cls") == "own" and r.get("biz") == "up"]
        sw = [r for r in R_ if r.get("cls") == "swept" and r.get("biz") == "up"]
        lst = []
        for r in sorted(cand, key=lambda x: -(x.get("ex12m") if x.get("ex12m") is not None else -1e9)):
            nm, mk = C.names.get(r["code"], (r["code"], None))
            lst.append({"code": r["code"], "name": nm, "sec": SW.KSIC2.get(r.get("sec2") or "", r.get("sec2")), "r": r_(r["r"] * 100, 1),
                        "f12": r_(r["f12m"] * 100, 1) if r.get("f12m") is not None else None, "ex12": r_(r.get("ex12m"), 1),
                        "val": r.get("val"), "jd_n": r.get("jd_n"), "cls_ew": r.get("cls_ew")})
        out.append({"t": s["t"], "run": [run[0]["t"], run[-1]["t"]], "kospi_dd": r_(s.get("kospi_dd"), 1), "m": r_((s.get("m") or 0) * 100, 1),
                    "n_cand": len(cand), "n_drop": s.get("n_drop"), "cand": SW.summ([r["ex12m"] for r in cand if r.get("ex12m") is not None]),
                    "swept_up": SW.summ([r["ex12m"] for r in sw if r.get("ex12m") is not None]),
                    "own_up": SW.summ([r["ex12m"] for r in own if r.get("ex12m") is not None]),
                    "cand_jd0": SW.summ([r["ex12m"] for r in cand if r.get("ex12m") is not None and r.get("jd_n") == 0]),
                    "cand_jd1": SW.summ([r["ex12m"] for r in cand if r.get("ex12m") is not None and (r.get("jd_n") or 0) >= 1]),
                    "rows": lst})
    return {"nmin": nmin, "list": out}


def month_ends(D, start, end):
    """달의 마지막 달력 자리들 — start ≤ 날짜 ≤ end."""
    out = []
    for i in range(len(D) - 1):
        if D[i][:6] != D[i + 1][:6] and start <= D[i] <= end:
            out.append(i)
    return out


# ---------------------------------------------------------------- 패널 검증
def _slim(r, keys=("code", "t", "r", "b", "mkt", "sec", "own", "share", "cls", "cls_s", "biz", "val", "elig", "cand", "ex6m", "ex12m", "sec2",
                   "r60", "cls60", "r250", "cls250", "cls_ew", "jd_n", "f12m")):
    return {k: r.get(k) for k in keys}


def study(C, codes, nboot):
    D = C.D
    today = dt.date.today().strftime("%Y%m%d")
    last_t = SW.shift(today, -400)                                   # 12개월 뒤 종가가 있어야 한다(넉넉히)
    ends = month_ends(D, SW.START, last_t)
    rows, elig_all, months = [], [], []
    t0 = time.time()
    for k, p in enumerate(ends):
        out, el, s = panel_day(C, codes, p, forward=True)
        if s.get("skip"):
            continue
        if s["n_elig"] < 100 or s.get("mean_12m") is None:
            log("  달말 %s 뺌 — 적격 %d · 12개월 수익 있는 종목 %s" % (s["t"], s["n_elig"], s.get("n_12m")))
            continue
        rows.extend(_slim(r) for r in out if r["cls"] is not None or r.get("cls_ew") is not None or any(r.get("cls%d" % w) for w in SW.W_SENS))
        elig_all.extend({"code": r["code"], "t": r["t"], "ex6m": r.get("ex6m"), "ex12m": r.get("ex12m"), "biz": r.get("biz"), "val": r.get("val")} for r in el)
        months.append(s)
        if k % 12 == 0:
            log("  달말 %s — 살아 있는 %d · 20%% 넘게 빠진 %d · 덩달아 하락 %d · 후보 %d (%.0f초)" % (s["t"], s["n_live"], s["n_drop"], s["n_swept"], s["n_cand"], time.time() - t0))
    log("패널 %d 달 · 갈래 행 %d · 적격 행 %d (%.0f초)" % (len(months), sum(1 for r in rows if r["cls"]), len(elig_all), time.time() - t0))
    E = [r for r in rows if r["elig"] and r["cls"] is not None]
    up = [r for r in E if r["biz"] == "up"]
    A = [r for r in up if r["cls"] == "swept"]
    B = [r for r in up if r["cls"] == "own"]
    primary = SW.compare(A, B, "ex12m", nboot, seed=5)
    primary.update({"text": SW.PRIMARY["text"], "n_a": len(A), "n_b": len(B)})
    grid = {}
    for ck, _ in SW.CLS:
        for bk, _ in SW.BIZ:
            sel = [r for r in E if r["cls"] == ck and r["biz"] == bk]
            grid["%s|%s" % (ck, bk)] = {"12m": SW.vs_base(sel, "ex12m", nboot, seed=7), "6m": SW.vs_base(sel, "ex6m", nboot, seed=8)}
    for ck, _ in SW.CLS:                                             # 사업 모름까지 합친 갈래 전체
        sel = [r for r in E if r["cls"] == ck]
        grid["%s|all" % ck] = {"12m": SW.vs_base(sel, "ex12m", nboot, seed=9), "6m": SW.vs_base(sel, "ex6m", nboot, seed=10)}
    cand = [r for r in E if r["cand"]]
    res = {"v": SW.VERSION, "built": dt.datetime.now().isoformat(timespec="seconds"), "rules": {"hash": SW.rules_hash(), "frozen": SW.FROZEN, "log": SW.RULES_LOG},
           "start": months[0]["t"] if months else None, "end": months[-1]["t"] if months else None, "n_months": len(months),
           "n_rows": len(E), "n_firms": len({r["code"] for r in E}), "n_up": len(up), "nboot": nboot,
           "primary": primary, "primary_6m": SW.compare(A, B, "ex6m", nboot, seed=6), "grid": grid,
           "cand": {"12m": SW.vs_base(cand, "ex12m", nboot, seed=11), "6m": SW.vs_base(cand, "ex6m", nboot, seed=12), "n": len(cand), "firms": len({r["code"] for r in cand})},
           "cand_vs_elig": SW.compare(cand, elig_all, "ex12m", nboot, seed=13, vs="적격 전 종목", nseed=1),     # 참고 칸(적격 9만 행) — 씨앗 하나
           "cand_vs_own_up": SW.compare(cand, B, "ex12m", nboot, seed=14),
           "robust": SW.robust(A, B, "ex12m"),
           "cand_val": {vk: SW.vs_base([r for r in A if r["val"] == vk], "ex12m", nboot, seed=15) for vk, _ in SW.VAL},
           "cand_val_none": SW.vs_base([r for r in A if r["val"] is None], "ex12m", nboot, seed=16),
           "eras": {"early": SW.compare([r for r in A if r["t"] < SPLIT], [r for r in B if r["t"] < SPLIT], "ex12m", nboot, seed=17),
                    "late": SW.compare([r for r in A if r["t"] >= SPLIT], [r for r in B if r["t"] >= SPLIT], "ex12m", nboot, seed=18)},
           "regime": {}, "beta": {}, "sens": {}, "monthly": months, "limits": []}
    reg = {s["t"]: (s["kospi_dd"] is not None and s["kospi_dd"] <= REGIME_DD) for s in months}
    res["regime"] = {"dd": REGIME_DD, "n_months_in": sum(1 for v in reg.values() if v),
                     "in": SW.compare([r for r in A if reg.get(r["t"])], [r for r in B if reg.get(r["t"])], "ex12m", nboot, seed=19),
                     "out": SW.compare([r for r in A if not reg.get(r["t"])], [r for r in B if not reg.get(r["t"])], "ex12m", nboot, seed=20),
                     "swept_in": SW.vs_base([r for r in A if reg.get(r["t"])], "ex12m", nboot, seed=21),
                     "swept_out": SW.vs_base([r for r in A if not reg.get(r["t"])], "ex12m", nboot, seed=22)}
    for ck, _ in SW.CLS:
        bs = sorted(r["b"] for r in E if r["cls"] == ck and r["b"] is not None)
        rm = SW._median([r["r"] for r in E if r["cls"] == ck])
        res["beta"][ck] = {"n": len(bs), "median": r_(SW._median(bs), 3), "p10": r_(SW._q(bs, .1), 3), "p90": r_(SW._q(bs, .9), 3),
                           "r_med": r_(rm * 100, 2) if rm is not None else None}
    # 민감도 — 갈래 경계 ⅓ · ⅔, 창 60 · 250(사업↑ 안에서 덩달아 하락 − 회사 탓)
    A2 = [r for r in up if r["cls_s"] == "swept"]
    B2 = [r for r in up if r["cls_s"] == "own"]
    res["sens"]["share"] = dict(SW.compare(A2, B2, "ex12m", nboot, seed=23), n_a=len(A2), n_b=len(B2), what="갈래 경계 ⅓ · ⅔")
    # 떨어진 모양(2026-12-16 보조, 문턱은 결과를 보기 전에 정함) — 혼자 급락한 날 없음 대 있음. 참고 칸(판정 문장은 주 지표에만)
    shp = {}
    for key, base_rows in (("drop_up", up), ("swept_up", A)):
        z = [r for r in base_rows if r.get("jd_n") == 0]
        o = [r for r in base_rows if (r.get("jd_n") or 0) >= 1]
        cmp_ = SW.compare(z, o, "ex12m", nboot, seed=40 + len(shp), vs="혼자 급락한 날 있음", nseed=1)     # 참고 칸 — 씨앗 하나
        cmp_.pop("verdict", None)
        shp[key] = {"none": SW.vs_base(z, "ex12m", nboot, seed=42 + len(shp)), "some": SW.vs_base(o, "ex12m", nboot, seed=44 + len(shp)), "diff": cmp_}
    shp["jump"] = SW.JUMP
    res["shape"] = shp
    res["episodes"] = episodes(C, rows, months)
    # 잣대 — 보통 종목(같은 무게 지수)으로 쪼갠 갈래(2026-12-16 보조, 결과를 보고 고른 것 아님 — 지금 판의 KOSPI 쏠림을 보고 더한 칸)
    Ee = [r for r in rows if r["elig"] and r.get("cls_ew") is not None and r["biz"] == "up"]
    Ae, Be = [r for r in Ee if r["cls_ew"] == "swept"], [r for r in Ee if r["cls_ew"] == "own"]
    res["sens"]["ew"] = dict(SW.compare(Ae, Be, "ex12m", nboot, seed=30), n_a=len(Ae), n_b=len(Be), what="잣대 보통 종목(같은 무게 지수)")
    for w in SW.W_SENS:
        Ew = [r for r in rows if r["elig"] and r.get("cls%d" % w) is not None and r["biz"] == "up"]
        Aw = [r for r in Ew if r["cls%d" % w] == "swept"]
        Bw = [r for r in Ew if r["cls%d" % w] == "own"]
        res["sens"]["w%d" % w] = dict(SW.compare(Aw, Bw, "ex12m", nboot, seed=24 + w), n_a=len(Aw), n_b=len(Bw), what="창 %d 거래일" % w)
    res["limits"] = ["지금 살아 있는 회사만(생존 편향) — 두 갈래 다 걸려 차이엔 덜하지만 0 은 아니다",
                     "달말 %d번 · 해 덩어리 %d개(판정 하한 %d) — 12개월 창이 겹쳐 회사 단위 · 해 단위 구간 가운데 넓은 쪽을 본다" % (len(months), len({m["t"][:4] for m in months}), SW.MIN_NEFF),
                     "베타는 낙폭 창 앞 250 거래일 추정(바뀐 베타는 못 잡는다) · 1 쪽으로 반 당김",
                     "업종은 KSIC 2자리(거칠다 — 26 에 반도체 · 디스플레이 · 전자부품이 함께) · 동료 5곳 미만이면 업종 몫 0",
                     "분기 값은 마지막으로 받은 원장(정정값일 수 있다) · 기준일 = 정정 포함(엄격) · 분기 말 + 120일 넘은 늦은 정정은 모름",
                     "전 종목 기준은 생존 종목 평균(KOSPI 가 아니다) — 후보도 평균이라 같은 통계끼리",
                     "여러 칸을 함께 보면 우연히 좋아 보이는 칸이 생긴다 — 판정 문장은 주 지표에만"]
    return res


# ---------------------------------------------------------------- 지금 판
def flow_of(C, c, p_t, px, w=SW.W):
    """흐름(2026-12-16 보조, 표시만) — 1년(252 거래일) 고점 대비 · 낙폭 창 안 저점 뒤 반등 · 저점이 몇 거래일 전이었나. 못 재면 None 들."""
    x = C.px.get(c)
    out = {"dd_hi": None, "hi_ago": None, "reb": None, "lo_ago": None}
    if x is None or px is None:
        return out
    kp, cl = x["kp"], x["cl"]
    i1 = int(np.searchsorted(kp, p_t, side="right"))
    i0 = int(np.searchsorted(kp, p_t - 252, side="left"))
    if i1 - i0 >= 2:
        j = i0 + int(np.argmax(cl[i0:i1]))
        out["dd_hi"], out["hi_ago"] = px / float(cl[j]) - 1, int(p_t - kp[j])
    iw = int(np.searchsorted(kp, p_t - w, side="left"))
    if i1 - iw >= 2:
        j = iw + int(np.argmin(cl[iw:i1]))
        out["reb"], out["lo_ago"] = px / float(cl[j]) - 1, int(p_t - kp[j])
    return out


def _ym_prev(m):
    return "%04d%s" % (int(m[:4]) - 1, m[4:])


BL_MAX_AGE = 200          # 수주 잔고 시작 보고서가 창 시작보다 이 날 수 넘게 묵으면 안 쓴다(분기 보고서 한 번 + 여유)


def _months(after, upto):
    """after 다음 달부터 upto 까지 YYYYMM 목록(달력 달)."""
    y, m = int(after[:4]), int(after[4:6])
    out = []
    while True:
        m += 1
        if m > 12:
            y, m = y + 1, 1
        k = "%04d%02d" % (y, m)
        if k > upto:
            return out
        out.append(k)


def _cal_shift(d, days):
    import datetime as _dt
    return (_dt.datetime.strptime(d[:8], "%Y%m%d") + _dt.timedelta(days=days)).strftime("%Y%m%d")


def evidence(code, d0, d1, exp_items):
    """빠지는 동안의 사업 증거(2026-12-16 보조, 표시만 · 과거 재현 없음) — 다른 탭 캐시를 그대로 읽는다.
    exp = 수출 추적(지역 · 품목 통관 수출로 본 그 회사 통로): 낙폭 창 안 달들(d0 다음 달 ~ 마지막 달) 합 ÷ 1년 전 같은 달들 합 − 1 · 등급 · 상태.
    bl  = 수주 잔고(정기보고서 수주상황): 창 시작 전 마지막 보고서(값 있고 BL_MAX_AGE 일 안) → d1 까지 마지막 보고서(값 있고 창 시작 뒤) 변화(접수일 기준).
    cs  = 컨센서스(다음 분기): 영업이익 · 매출 1년 전 실적 대비, 기록이 쌓인 뒤 영업이익 추정 변화(기록은 2026-11 부터라 창 전체를 덮지 못한다)."""
    out = {}
    it = exp_items.get(code)
    if it and it.get("status") == "ok" and isinstance(it.get("series"), dict):
        sr = it["series"]
        # 달력 달(d0 다음 달 ~ min(d1 달, 자료 마지막 달)) — 빈 달은 두 해 모두 0(수출추적.py 와 같이). 있는 달만 고르면 두 해가 다른 달을 견준다(검토 12-19)
        last = max((m for m in sr if re.fullmatch(r"\d{6}", str(m))), default=None)
        ms = _months(d0[:6], min(d1[:6], last)) if last else []
        num = lambda v: v if isinstance(v, (int, float)) else 0
        cur = sum(num(sr.get(m)) for m in ms)
        prv = sum(num(sr.get(_ym_prev(m))) for m in ms)
        sig = it.get("signals") or {}
        ch = (it.get("channels") or [{}])[0]
        if len(ms) >= 2 and prv > 0:
            out["exp"] = {"win": cur / prv - 1, "m0": ms[0], "m1": ms[-1], "grade": it.get("grade"), "state": sig.get("state"),
                          "item": ch.get("item"), "where": ch.get("sgg"),
                          "corr": (it.get("validation") or {}).get("corr"), "nq": (it.get("validation") or {}).get("n"), "cover": (it.get("validation") or {}).get("coverage")}
    S = _json(os.path.join(CACHE, "수주", code + ".json")) or {}
    # 보고서 전부(값 없는 보고서 포함) — 시작 = 창 시작 전 '마지막' 보고서, 끝 = d1 까지 마지막 보고서. 둘 다 값이 있어야 하고
    # 시작은 창 시작 BL_MAX_AGE 일 안(값 없는 보고서를 건너뛰어 몇 년 전 값과 견주지 않게 — 검토 12-19), 끝은 창 시작 뒤.
    pts = sorted((k[:8], v.get("value") if isinstance(v.get("value"), (int, float)) and v["value"] > 0 else None)
                 for k, v in S.items() if isinstance(v, dict) and re.match(r"^\d{8}", k))
    a = [x for x in pts if x[0] <= d0]
    b = [x for x in pts if x[0] <= d1]
    if a and b and a[-1][1] and b[-1][1] and d0 < b[-1][0] and a[-1][0] >= _cal_shift(d0, -BL_MAX_AGE):
        out["bl"] = {"d0": a[-1][0], "d1": b[-1][0], "v0": a[-1][1], "v1": b[-1][1], "chg": b[-1][1] / a[-1][1] - 1}
    Q = _json(os.path.join(CACHE, "consensus", code + "_quarter.json")) or {}
    rows = Q.get("rows") or {}
    kq = next((c["key"] for c in Q.get("cols") or [] if c.get("consensus")), None)
    if kq:
        op, rv = (rows.get("영업이익") or {}), (rows.get("매출액") or {})
        o1, o0 = op.get(kq), op.get(_ym_prev(kq))
        r1, r0 = rv.get(kq), rv.get(_ym_prev(kq))
        cs = {"q": kq, "op": o1, "op_yoy": (o1 / o0 - 1) if (isinstance(o1, (int, float)) and isinstance(o0, (int, float)) and o0 > 0) else None,
              "rev_yoy": (r1 / r0 - 1) if (isinstance(r1, (int, float)) and isinstance(r0, (int, float)) and r0 > 0) else None,
              "turn": bool(isinstance(o1, (int, float)) and isinstance(o0, (int, float)) and o0 <= 0 < o1)}
        H = [h for h in ((_json(os.path.join(CACHE, "consensus", code + "_quarter_기록.json")) or {}).get("_이력") or []) if h.get("분기") == kq
             and isinstance(h.get("영업이익"), (int, float))]
        if len(H) >= 2 and H[0]["영업이익"] > 0:
            cs.update(rev=H[-1]["영업이익"] / H[0]["영업이익"] - 1, rev_from=(H[0].get("기록일") or "").replace("-", ""))
        if o1 is not None:
            out["cs"] = cs
    return out


def _ev_round(ev):
    for k in ("exp", "bl", "cs"):
        for f in ("win", "chg", "op_yoy", "rev_yoy", "rev"):
            if ev.get(k) and ev[k].get(f) is not None:
                ev[k][f] = r_(ev[k][f] * 100, 1)
    return ev


def idx_ret(name, d0, d1):
    """price_idx/<name>.json 의 d0 → d1 수익률(그날 또는 바로 앞 값). 못 재면 None — 머리 줄 맥락용."""
    s = _json(os.path.join(CACHE, "price_idx", name + ".json")) or {}
    s = s.get("bars", s) if isinstance(s, dict) else {}
    ks = sorted(k for k, v in s.items() if isinstance(v, (int, float)) and v > 0) if isinstance(s, dict) else []
    a = [k for k in ks if k <= d0]
    b = [k for k in ks if k <= d1]
    return (s[b[-1]] / s[a[-1]] - 1) if (a and b and b[-1] > a[-1]) else None


def latest(C, codes):
    D = C.D
    cnt = {}
    for c in codes:
        x = C.px.get(c)
        if x is not None:
            d = D[int(x["kp"][-1])]
            cnt[d] = cnt.get(d, 0) + 1
    tops = sorted(cnt.items(), key=lambda kv: (-kv[1], kv[0]))
    d = max((k for k, v in cnt.items() if v >= 0.5 * tops[0][1]), default=D[-1]) if tops else D[-1]
    p_t = C.pos[d]
    out, el, s = panel_day(C, codes, p_t, forward=False)
    beads = _json(os.path.join(CACHE, "신호판", "_result.json")) or {}
    expx = _json(os.path.join(CACHE, "수출추적", "result.json")) or {}
    exp_items = {i.get("code"): i for i in expx.get("items") or []}
    d_from = D[p_t - SW.W]
    brow = {r["code"]: r for r in beads.get("rows") or []}
    fear = (_json(os.path.join(CACHE, "공포", "result.json")) or {}).get("now") or {}
    rows = []
    for r in out:
        if r["cls"] is None:
            continue
        nm, mk = C.names.get(r["code"], (r["code"], None))
        b = brow.get(r["code"]) or {}
        bd = b.get("beads") or {}
        su = bd.get("su") or {}
        earn = bd.get("earn") or {}
        rows.append({"code": r["code"], "name": nm, "mkt": mk, "sec2": r["sec2"], "sec_name": SW.KSIC2.get(r["sec2"] or "", r["sec2"]), "n_peers": r["n_peers"],
                     "px": r["px"], "r": r_(r["r"] * 100, 2), "m": r_(r["m"] * 100, 2), "r_s": r_(r["r_s"] * 100, 2) if r["r_s"] is not None else None,
                     "b": r_(r["b"], 2), "b_raw": r_(r["b_raw"], 2), "nb": r["nb"],
                     "mkt_p": r_(r["mkt"] * 100, 2), "sec_p": r_(r["sec"] * 100, 2), "own_p": r_(r["own"] * 100, 2), "share": r_(r["share"], 3),
                     "cls": r["cls"], "cls_s": r["cls_s"], "r60": r_((r.get("r60") or 0) * 100, 2) if r.get("r60") is not None else None, "cls60": r.get("cls60"),
                     "r250": r_((r.get("r250") or 0) * 100, 2) if r.get("r250") is not None else None, "cls250": r.get("cls250"),
                     "biz": r["biz"], "dm": r_(r["dm"], 2), "g_op": r_(r["g_op"], 1), "g_rev": r_(r["g_rev"], 1), "turn": r["turn"], "lab": r["lab"], "known": r["known"],
                     "biz_why": r["biz_why"], "opm": r_(r["opm"], 1),
                     "val": r["val"], "per": r_(r["per"], 1), "pct": r_(r["pct"], 1), "val_n": r["val_n"],
                     "elig": r["elig"], "fin": r["fin"], "hold": r["hold"], "cand": r["cand"],
                     "b_ew": r_(r.get("b_ew"), 2), "mkt_ew_p": r_(r["mkt_ew"] * 100, 2) if r.get("mkt_ew") is not None else None,
                     "sec_ew_p": r_(r["sec_ew"] * 100, 2) if r.get("sec_ew") is not None else None,
                     "own_ew_p": r_(r["own_ew"] * 100, 2) if r.get("own_ew") is not None else None, "share_ew": r_(r.get("share_ew"), 3), "cls_ew": r.get("cls_ew"),
                     "pbr": r_(r.get("pbr"), 2), "pbr_pct": r_(r.get("pbr_pct"), 1), "pbr_zone": r.get("pbr_zone"), "pbr_n": r.get("pbr_n"),
                     **{k: (r_(v * 100, 2) if k in ("dd_hi", "reb") and v is not None else v) for k, v in flow_of(C, r["code"], p_t, r["px"]).items()},
                     "jd_n": r.get("jd_n"), "jd_gap": r_(r.get("jd_gap"), 1), "jd_d": r.get("jd_d"), "jd_r": r_(r["jd_r"] * 100, 1) if r.get("jd_r") is not None else None,
                     "rel": r_(math.expm1(r["rel_log"]) * 100, 1) if r.get("rel_log") is not None else None,
                     "jd_rel": r_(math.expm1(r["jd_rel_log"]) * 100, 1) if r.get("jd_rel_log") is not None else None,
                     "ev": _ev_round(evidence(r["code"], d_from, d, exp_items)),
                     "beads": ({"k": b.get("k"), "k_ref": b.get("k_ref"), "gates": [g.get("name") for g in (b.get("gates") or [])],
                                "on": [k for k, v in bd.items() if isinstance(v, dict) and v.get("on")],
                                "su": ({"btb": su.get("btb"), "cover_chg": su.get("cover_chg"), "stage": su.get("stage")} if su.get("known") else None),
                                "earn": ({"A": earn.get("A"), "B": earn.get("B"), "op_yoy": earn.get("op_yoy"), "rev_yoy": earn.get("rev_yoy")} if earn.get("known") else None),
                                "dip": ((bd.get("dip") or {}).get("tier") if (bd.get("dip") or {}).get("known") else None),
                                "sector": b.get("sector"), "industry": b.get("industry")} if b else None)})
    rows.sort(key=lambda x: (not x["cand"], 0 if x["cls"] == "swept" else 1 if x["cls"] == "mixed" else 2, x["r"]))
    grid = {}
    for ck, _ in SW.CLS:
        for bk, _ in list(SW.BIZ) + [("none", "모름")]:
            grid["%s|%s" % (ck, bk)] = sum(1 for r in rows if r["elig"] and r["cls"] == ck and (r["biz"] or "none") == bk)
    cls_all = {ck: sum(1 for r in out if r["cls"] == ck) for ck, _ in SW.CLS}
    cand = [r for r in rows if r["cand"]]
    val_split = {"cheap": sum(1 for r in cand if r["val"] == "cheap"), "mid": sum(1 for r in cand if r["val"] == "mid"), "none": sum(1 for r in cand if r["val"] is None)}
    E = [r for r in rows if r["elig"]]
    ew = {"swept": sum(1 for r in E if r.get("cls_ew") == "swept"), "mixed": sum(1 for r in E if r.get("cls_ew") == "mixed"),
          "own": sum(1 for r in E if r.get("cls_ew") == "own"),
          "swept_keep": sum(1 for r in E if r["cls"] == "swept" and r.get("cls_ew") == "swept"),
          "cand_keep": sum(1 for r in cand if r.get("cls_ew") == "swept")}
    return {"asof": d, "p_t": p_t, "win_from": D[p_t - SW.W], "beta_from": D[p_t - SW.W - SW.BETA_WIN], "beta_to": D[p_t - SW.W],
            "kospi": {"m": r_(s["m"] * 100, 2), "dd252": r_(s["kospi_dd"], 2), "last": D[-1]},
            "fear": {"asof": fear.get("asof"), "dd": fear.get("dd"), "vkospi": fear.get("vkospi"), "vkospi_zone": fear.get("vkospi_zone"), "vix": fear.get("vix"), "vix_zone": fear.get("vix_zone")},
            "counts": {"n_live": s["n_live"], "n_elig": s["n_elig"], "n_drop": s["n_drop"], "n_swept": s["n_swept"], "n_mixed": s["n_mixed"], "n_own": s["n_own"],
                       "n_swept_up": s["n_swept_up"], "n_cand": s["n_cand"], "n_drop_all": sum(cls_all.values()), "cls_all": cls_all, "grid": grid,
                       "n_fin_hold_drop": sum(1 for r in rows if not r["elig"]),
                       "cand_val": val_split, "cand_runup": sum(1 for r in cand if (r.get("r250") or 0) > 0),
                       "cand_pbr": {z: sum(1 for r in cand if r.get("pbr_zone") == z) for z in ("cheap", "mid", "rich")}, "ew": ew,
                       "cand_jd0": sum(1 for r in cand if r.get("jd_n") == 0), "swept_jd0": sum(1 for r in E if r["cls"] == "swept" and r.get("jd_n") == 0),
                       "drop_jd0": sum(1 for r in E if r.get("jd_n") == 0),
                       "cand_ev": {k: sum(1 for r in cand if (r.get("ev") or {}).get(k)) for k in ("exp", "bl", "cs")}},
            "exp_month": expx.get("month"),
            "shape": {"jump": SW.JUMP},
            "typ": {"ew": r_(s["m_ew"] * 100, 2) if s.get("m_ew") is not None else None, "med": r_(s["r_med"] * 100, 2) if s.get("r_med") is not None else None,
                    "mean": r_(s["r_mean"] * 100, 2) if s.get("r_mean") is not None else None, "n": s["n_live"],
                    "kosdaq": r_((idx_ret("KOSDAQ", D[p_t - SW.W], d) or 0) * 100, 2) if idx_ret("KOSDAQ", D[p_t - SW.W], d) is not None else None},
            "headline": SW.headline(s["n_drop"], s["n_swept"], s["n_swept_up"], s["n_cand"], val_split), "rows": rows,
            "beads_asof": beads.get("asof"), "beads_at": beads.get("at")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--full", action="store_true")
    ap.add_argument("--boot", type=int, default=2000)
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--codes", default="")
    ap.add_argument("--months", type=int, default=0, help="시험용 — 마지막 N 달만")
    a = ap.parse_args()
    t_all = time.time()
    built = dt.datetime.now().isoformat(timespec="seconds")
    codes = [c for c in a.codes.split(",") if c] or price_codes()
    C = Ctx(codes)
    t0 = time.time()
    L = latest(C, codes)
    log("지금 판 %s — 살아 있는 %d · 20%% 넘게 빠진 %d · 덩달아 하락 %d · 후보 %d (%.0f초)" % (L["asof"], L["counts"]["n_live"], L["counts"]["n_drop"], L["counts"]["n_swept"],
                                                                        L["counts"]["n_cand"], time.time() - t0))
    res = dict(L, v=SW.VERSION, built=built, mode="full" if a.full else "latest",
               rules={"hash": SW.rules_hash(), "frozen": SW.FROZEN, "log": SW.RULES_LOG, "primary": SW.PRIMARY["text"], "min_neff": SW.MIN_NEFF},
               th={"w": SW.W, "w_sens": list(SW.W_SENS), "beta_win": SW.BETA_WIN, "beta_min_n": SW.BETA_MIN_N, "shrink": SW.SHRINK, "clip": list(SW.BETA_CLIP), "drop": SW.DROP,
                   "share": list(SW.SHARE), "share_sens": [r_(x, 4) for x in SW.SHARE_SENS], "peers_min": SW.PEERS_MIN, "biz": SW.TH, "lag_max": SW.LAG_MAX, "fin_stale": SW.FIN_STALE,
                   "val": [SW.VAL_CHEAP, SW.VAL_RICH, SW.PER_MIN_N], "horizons": SW.HORIZONS},
               names={"cls": [list(x) for x in SW.CLS], "biz": [list(x) for x in SW.BIZ], "val": [list(x) for x in SW.VAL], "cls_plain": SW.CLS_PLAIN},
               limits=["지금 살아 있는 회사만(생존 편향) · 가격 2010~ · 분기 값은 가속도 캐시(마지막으로 받은 원장)",
                       "베타는 낙폭 창(120 거래일) 앞 250 거래일 추정, 1 쪽으로 반 당김 · 업종은 KSIC 2자리(동료 5곳 미만이면 업종 몫 0)",
                       "신호판 K · 빨간불은 지금 판만 있다(과거 재현 없음) — 후보를 가르는 데 쓰지 않는다",
                       "분기 값이 늦은 정정(분기 말 + 120일) · 묵음(200일)이면 '사업 모름' — 후보가 되지 않는다",
                       "'덩달아 하락'은 낙폭의 까닭이 시장 · 업종 쪽이라는 뜻이지, 오른다는 뜻이 아니다 — 과거 성적은 ④ 한 칸에만"])
    _save(os.path.join(a.out, "result.json"), res)
    if a.full:
        t0 = time.time()
        if a.months:
            SW.START = max(SW.START, SW.shift(dt.date.today().strftime("%Y%m%d"), -400 - 31 * a.months))
        bt = study(C, codes, a.boot)
        P = bt["primary"]
        log("주 지표 덩달아 하락 − 회사 탓(사업↑, 12개월): %+.2f%%p %s n %d · %d · n_eff %d — %s (%.0f초)" % (P["diff"] or 0, P.get("ci"), P["n_a"], P["n_b"], P["n_eff"], P["verdict"], time.time() - t0))
        _save(os.path.join(a.out, "bt.json"), bt)
    log("끝 (%.0f초)" % (time.time() - t_all))


if __name__ == "__main__":
    main()
