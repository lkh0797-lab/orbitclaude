# -*- coding: utf-8 -*-
"""분기 발굴(도구/분기발굴.py, 2026-12-18) — 칩 문턱 · 판 · 과거 성적 · 실전 기록 · 최신 행 계산. 서버는 읽지 않고(가짜 QB), 쓰기는 tmp_path 에만.
칩은 사전 등록(docs/분기발굴_설계.md 1절) 문턱 그대로여야 하고, 기록은 한 번 잘못 남기면 못 고친다."""
import os, sys, json, random, importlib.util as ilu
import pytest
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_sp = ilu.spec_from_file_location("분기발굴_시험", os.path.join(BASE, "도구", "분기발굴.py"))
M = ilu.module_from_spec(_sp); _sp.loader.exec_module(M)


def R(**kw):
    r = dict(code="000001", lab="2026Q3", t="20261115", date="20261114", rev_yoy=10.0)
    r.update(kw)
    return r


# ---------------------------------------------------------------- 칩
def test_chip_thresholds_match_preregistration():
    assert M._p1(R(blog_yoy=25.0)) is True            # 25 − 10 = 15 → 켜짐
    assert M._p1(R(blog_yoy=24.9)) is False
    assert M._p1(R(blog_yoy=None)) is None and M._p1(R(rev_yoy=None, blog_yoy=50.0)) is None
    assert M._n1(R(blog_yoy=-5.0)) is True and M._n1(R(blog_yoy=-4.9)) is False
    assert M._p3(R(rev_yoy=5.0, cyc=10.0)) is True and M._p3(R(rev_yoy=5.1, cyc=30.0)) is False
    assert M._p3(R(cyc=None)) is None
    assert M._p4(R(rev_yoy=-3.0, mp_yoy=10.0)) is True and M._p4(R(rev_yoy=-3.0, mp_yoy=9.9)) is False
    assert M._n2(R(ni_yoy=10.0, px_yoy=40.0)) is True and M._n2(R(ni_yoy=10.0, px_yoy=39.9)) is False
    assert M._n2(R(ni_yoy=None, px_yoy=40.0)) is None
    assert M._n3(R(per_pct=70.0)) is True and M._n3(R(per_pct=69.9)) is False and M._n3(R()) is None


def test_p2_needs_front_like_the_tool():
    # 도구 RULES 는 (gap or -1e9) >= 0 — 앞단 차이가 딱 0 이면 '안 늘음'(0.0 이 거짓). 그 버릇까지 같게.
    assert M._p2(R(wip_yoy=30.0, blog_yoy=10.0)) is False
    assert M._p2(R(wip_yoy=30.0, blog_yoy=10.1)) is True
    assert M._p2(R(wip_yoy=30.0, liab_yoy=12.0)) is True
    assert M._p2(R(wip_yoy=29.9, blog_yoy=50.0)) is False
    assert M._p2(R(wip_yoy=None, blog_yoy=50.0)) is None


def test_judge():
    j = M.judge(R(blog_yoy=40.0))
    assert j == {"pos": ["P1"], "neg": [], "evaluable": True, "idea": True}
    j = M.judge(R(blog_yoy=40.0, per_pct=80.0))
    assert j["pos"] == ["P1"] and j["neg"] == ["N3"] and not j["idea"]
    j = M.judge(R(per_pct=10.0))                        # 더하기 칩을 하나도 판정 못 함 → 표본 밖
    assert j["evaluable"] is False and j["idea"] is False
    j = M.judge(R(cyc=0.0))                              # 판정은 되나 안 켜짐
    assert j["evaluable"] is True and j["idea"] is False


# ---------------------------------------------------------------- 과거 성적
def _panel(effect=6.0, firms=40, seed=3):
    rnd = random.Random(seed)
    rows = []
    for f in range(firms):
        for q in range(48):                                   # 2014 … 2025 — 앞(2020 전) · 뒤 둘 다
            y, k = 2014 + q // 4, q % 4 + 1
            on = rnd.random() < 0.3
            rows.append({"code": "%06d" % f, "lab": "%dQ%d" % (y, k), "t": "%d%02d15" % (y, k * 3), "date": "%d%02d14" % (y, k * 3),
                         "rev_yoy": 0.0, "blog_yoy": 30.0 if on else 0.0, "per_pct": 50.0,
                         "ex12m": rnd.gauss(effect if on else 0.0, 5.0), "ex6m": rnd.gauss(0, 3), "drev4": rnd.gauss(8 if on else 0, 4)})
    return rows


def test_bt_stats_finds_planted_effect():
    res = M.bt_stats(_panel(), nboot=100)
    h = res["H1"]
    assert h["diff"] > 3 and h["ci"][0] > 0 and h["pass"] is True and res["rules"]["idea"] is True
    assert res["universe"] == 40 * 48 and set(res["years"]) == {str(y) for y in range(2014, 2026)}
    assert h["early"] > 0 and h["late"] > 0
    assert res["rev4"]["diff"] > 3
    none = M.bt_stats(_panel(effect=0.0), nboot=100)
    assert none["rules"]["idea"] is False


# ---------------------------------------------------------------- 판
def _slim(code, date, **kw):
    r = R(code=code, date=date, name="회사" + code[-2:], ind=kw.pop("ind", "기계"), **kw)
    return M.slim(r, M.judge(r))


def test_board_orders_by_date_not_chip_count_and_drops_stale():
    L = {"000001": _slim("000001", "20261110", blog_yoy=40.0, wip_yoy=50.0),      # 칩 둘, 더 이른 공시
         "000002": _slim("000002", "20261114", blog_yoy=40.0),                     # 칩 하나, 더 늦은 공시
         "000003": _slim("000003", "20261114", blog_yoy=40.0, per_pct=90.0),       # 빼기 칩 → 빠진 곳
         "000004": _slim("000004", "20261113", blog_yoy=-20.0),                    # 잔고 마름
         "000005": _slim("000005", "20260515", blog_yoy=40.0, ind="화학")}          # 묵음(217일)
    b = M.board(L, "20261217")
    assert [r["code"] for r in b["ideas"]] == ["000002", "000001"]
    assert [r["code"] for r in b["excluded"]] == ["000003"] and b["excluded"][0]["neg"] == ["N3"]
    assert [r["code"] for r in b["warns"]] == ["000004"]
    assert b["stale"] == ["000005"] and b["n"]["ideas"] == 2 and b["n"]["fresh"] == 4
    assert b["inds"][0]["ind"] == "기계" and b["inds"][0]["ideas"] == 2 and b["inds"][0]["n"] == 4
    assert b["ideas"][0]["gaps"]["blog"] == 30.0


# ---------------------------------------------------------------- 실전 기록
def _lt(asof):
    return {"v": M.VERSION, "at": "2026-12-18 02:30", "asof": asof}


def test_forward_first_record_only(tmp_path):
    fd = str(tmp_path / "fw")
    L = {"000001": _slim("000001", "20261114", blog_yoy=40.0), "000002": _slim("000002", "20261114")}
    LT = M.forward_step(_lt("20261217"), L, fd, "20261218")
    assert LT["fwd"]["written"] == "20261218.json" and LT["changes"] is None
    p = os.path.join(fd, "20261218.json")
    raw, mt = open(p, "rb").read(), os.path.getmtime(p)
    rec = json.loads(raw)
    assert rec["asof"] == "20261217" and rec["n"] == {"rows": 2, "live": 1} and [r["code"] for r in rec["rows"]] == ["000001", "000002"]
    L2 = {"000001": _slim("000001", "20261114", blog_yoy=5.0)}
    LT2 = M.forward_step(_lt("20261217"), L2, fd, "20261218")                   # 같은 날 다시
    assert LT2["fwd"] == {"dir": fd, "written": None, "skip": "오늘 기록 있음"}
    assert open(p, "rb").read() == raw and os.path.getmtime(p) == mt
    LT3 = M.forward_step(_lt("20261217"), dict(L), fd, "20261219")              # 다음 날인데 기준일이 그대로
    assert LT3["fwd"]["skip"].startswith("같은 기준일 기록 있음")
    LT4 = M.forward_step(_lt("20261218"), dict(L), fd, "20261218")              # 기준일 = 오늘
    assert LT4["fwd"]["skip"].startswith("기준일이 오늘")
    LT5 = M.forward_step(_lt("20261218"), dict(L), fd, "20261219", write=False)
    assert LT5["fwd"]["skip"].startswith("시험 실행") and not os.path.exists(os.path.join(fd, "20261219.json"))
    assert sorted(os.listdir(fd)) == ["20261218.json"]


def test_forward_compare_in_out_since(tmp_path):
    fd = str(tmp_path / "fw")
    L1 = {"000001": _slim("000001", "20261114", blog_yoy=40.0), "000002": _slim("000002", "20261114", blog_yoy=40.0),
          "000003": _slim("000003", "20261114")}
    M.forward_step(_lt("20261216"), L1, fd, "20261217")
    L2 = {"000001": _slim("000001", "20261114", blog_yoy=40.0),                      # 그대로
          "000002": _slim("000002", "20261114", blog_yoy=40.0, per_pct=75.0),        # 빼기 칩 켜짐 → 나감
          "000003": _slim("000003", "20261114", cyc=20.0, rev_yoy=0.0)}              # 새로 켜짐
    LT = M.forward_step(_lt("20261217"), L2, fd, "20261218")
    ch = LT["changes"]
    assert ch["prev_asof"] == "20261216" and [x["code"] for x in ch["in"]] == ["000003"] and ch["in"][0]["why"] == "판정 바뀜"
    assert [x["code"] for x in ch["out"]] == ["000002"] and ch["out"][0]["why"] == ["빼기 칩 N3"]
    assert L2["000001"]["since"] == "20261216" and L2["000003"]["since"] == "20261217"


def test_fwd_files_ignores_copies_and_tmp(tmp_path):
    for n in ("20261217.json", "20261217 (1).json", "20261218.json.123.tmp", "note.txt", "20261218.json"):
        (tmp_path / n).write_text("{}", encoding="utf-8")
    assert [f for f, _ in M.fwd_files(str(tmp_path))] == ["20261217", "20261218"]


# ---------------------------------------------------------------- 최신 행 — 가짜 QB(서버 · 주가 캐시 없이)
class NS:
    def __init__(self, **kw):
        self.__dict__.update(kw)


def _qb(rows_by_lab, prices, reports, ind=None):
    import bisect
    labs = sorted(rows_by_lab, key=lambda l: (int(l[:4]), int(l[5])))
    ks = sorted(prices)

    def px_at(code, d):
        i = bisect.bisect_right(ks, d) - 1
        return prices[ks[i]] if i >= 0 else None

    def ret(code, d0, d1):
        a, b = px_at(code, d0), px_at(code, d1)
        return (b / a - 1) * 100 if a and b else None

    def next_day(code, d):
        j = bisect.bisect_right(ks, d)
        return ks[j] if j < len(ks) else None
    import datetime as dt
    W = NS(ret=ret, next_day=next_day, PX={"000001": (ks, [prices[k] for k in ks])}, IND=ind or {"000001": "기계"},
           shift=lambda d, n: (dt.datetime.strptime(d, "%Y%m%d") + dt.timedelta(days=n)).strftime("%Y%m%d"))
    S = NS(INDEX={"companies": [{"code": "000001", "name": "가나", "reports": reports}]}, corp_code_of=lambda c: "C" + c,
           CACHE_DIR=os.path.join(BASE, "tests", "_없는_캐시_폴더"), IS_YEARS=10, QTR_YEARS=6,
           BACK=None, MACRO=None, read_section=None, Q_OF_MONTH={"03": 1, "06": 2, "09": 3, "12": 4},
           _pipe_rows=lambda c, mi, mb, mc, px=None, blog_pts=None, macro=None: {"labs": labs, "rows": rows_by_lab})
    FIN = NS(statement_matrix=lambda *a: {}, API_KEY=None)
    pxd = {"d": [int(k) for k in ks], "p": [prices[k] for k in ks], "r": [prices[k] for k in ks]}

    def adj_at(px, t):
        i = bisect.bisect_right(px["d"], int(t)) - 1
        return px["p"][i] if i >= 0 else None
    return NS(S=S, W=W, FIN=FIN, YEARS=range(2014, 2027), prices=lambda code: pxd, adj_at=adj_at,
              qn=lambda lab: int(lab[:4]) * 4 + int(lab[5]))


def _fixture():
    rows = {}
    for i in range(12):                                   # 2024Q1 … 2026Q4 — 분기 말 PER 10, 11, … 21
        y, q = 2024 + i // 4, i % 4 + 1
        rows["%dQ%d" % (y, q)] = {"per": 10.0 + i, "eps_ttm": 100.0, "rev_yoy": 0.0, "ni_yoy": 30.0, "blog_yoy": 40.0}
    reps = [{"stamp": "2026-09", "tag": "", "rcept": "20261114000123"},
            {"stamp": "2026-09", "tag": "[기재정정]", "rcept": "20261101000001"},     # 정정은 공시일로 안 쓴다
            {"stamp": "2026-06", "tag": "", "rcept": "20260814000123"}]
    prices = {"20251113": 1000.0, "20261113": 1500.0, "20261114": 1500.0, "20261117": 1530.0, "20261217": 1800.0}
    return rows, reps, prices


def test_rows_for_uses_filing_date_values():
    rows, reps, prices = _fixture()
    QB = _qb(rows, prices, reps)
    out = M.rows_for(QB, QB.S.INDEX["companies"][0])
    assert [r["lab"] for r in out] == ["2026Q2", "2026Q3"]                     # 공시된 분기만(2026Q4 · 정정 공시일 안 씀)
    r = out[-1]
    assert r["date"] == "20261114" and r["t"] == "20261115"
    assert r["per"] == pytest.approx(15.0)                                     # 공시일 종가 1500 ÷ EPS 100
    hist = [10.0 + i for i in range(10)]                                       # 2026Q3 전 분기 말 PER 10~19
    assert r["per_pct"] == pytest.approx(sum(v <= 15 for v in hist + [15.0]) / 11 * 100)
    assert r["peg"] == pytest.approx(15.0 / 30.0)
    assert M.judge(r)["neg"] == []                                             # 순이익 30 − 주가 50 = −20 → N2 아님 · PER 64% → N3 아님
    assert r["px_yoy"] == pytest.approx(50.0)                                  # 1년 전 1000 → 1500
    nv = M.now_vals(QB, r, "20261217")
    assert nv["entry"] == "20261117" and nv["px_since"] == pytest.approx((1800 / 1530 - 1) * 100)
    assert nv["per_now"] == pytest.approx(18.0)


def test_matrix_cache_used_only_when_sig_matches(tmp_path):
    rows, reps, prices = _fixture()
    QB = _qb(rows, prices, reps)
    calls = []
    QB.FIN.statement_matrix = lambda corp, years, stmt, mode: calls.append((stmt, years[0], years[-1])) or {"periods": [], "raw": True}
    QB.S.CACHE_DIR = str(tmp_path)
    os.makedirs(tmp_path / "matrix")
    c = {"code": "000001", "reports": [{"rcept": "20261114000123"}]}
    (tmp_path / "matrix" / "000001_IS_q_10.json").write_text(json.dumps({"sig": "20261114000123", "periods": [{"label": "2026Q3"}], "rows": []}), encoding="utf-8")
    (tmp_path / "matrix" / "000001_BS_q_6.json").write_text(json.dumps({"sig": "20260814000123", "periods": [], "rows": []}), encoding="utf-8")
    src = {}
    assert M.matrix(QB, c, "C1", "IS", 10, src)["periods"] == [{"label": "2026Q3"}]          # 맞음 → 캐시
    assert M.matrix(QB, c, "C1", "BS", 6, src).get("raw") is True                            # 옛 sig → 원장으로
    assert M.matrix(QB, c, "C1", "CF", 6, src).get("raw") is True                            # 파일 없음 → 원장으로
    assert src == {"cache": 1, "raw": 2} and [s for s, _, _ in calls] == ["BS", "CF"]
    import datetime as dt
    y = dt.date.today().year
    assert calls[0][1:] == (y - 5, y)


def test_rows_for_passes_macro_and_counts_failures():
    rows, reps, prices = _fixture()
    QB = _qb(rows, prices, reps)
    seen = []
    pipe = QB.S._pipe_rows
    QB.S._pipe_rows = lambda c, mi, mb, mc, px=None, blog_pts=None, macro=None: seen.append(macro) or pipe(c, mi, mb, mc)
    QB.FIN.API_KEY = "키"
    QB.S.MACRO = NS(for_company=lambda corp, key: {"corp": corp, "key": key, "price": {"202609": 1.0}})
    c = QB.S.INDEX["companies"][0]
    assert M.rows_for(QB, c) and seen[-1] == {"corp": "C000001", "key": "키", "price": {"202609": 1.0}}
    def boom(corp, key):
        raise OSError("캐시 없음")
    QB.S.MACRO = NS(for_company=boom)
    src = {}
    assert M.rows_for(QB, c, src=src) and seen[-1] is None
    assert src["macro_err"] == 1 and src["macro_msg"].startswith("OSError")


def test_coverage_counts_judgeable_chips():
    rs = [R(blog_yoy=30.0, per_pct=50.0), R(cyc=5.0), R(rev_yoy=None)]
    cov = M.coverage(rs)
    assert cov == {"P1": 1, "P2": 0, "P3": 1, "P4": 0, "N1": 1, "N2": 0, "N3": 1}


def test_main_writes_latest_and_record_only_when_asked(tmp_path, monkeypatch):
    rows, reps, prices = _fixture()
    QB = _qb(rows, prices, reps)
    monkeypatch.setattr(M, "load_qb", lambda: QB)
    monkeypatch.setattr(M, "QBT_REPORT", str(tmp_path / "없음.json"))
    out = str(tmp_path / "out")
    assert M.main(["--out", out, "--today", "20261218"]) == 0               # 다른 --out · --forward 없음 → 기록 안 씀
    LT = json.load(open(os.path.join(out, "latest.json"), encoding="utf-8"))
    assert LT["asof"] == "20261217" and LT["fwd"]["skip"] and not os.path.exists(os.path.join(out, "forward"))
    assert [r["code"] for r in LT["ideas"]] == ["000001"] and LT["ideas"][0]["pos"] == ["P1"] and LT["ideas"][0]["now"]["entry"] == "20261117"
    assert {c["id"] for c in LT["chips"]} == {"P1", "P2", "P3", "P4", "N1", "N2", "N3"}
    pp = LT["pipes"]["000001"]                                                # 판에 오른 회사만 · 12분기 · 공시일
    assert list(LT["pipes"]) == ["000001"] and len(pp) == 12 and pp[-1]["lab"] == "2026Q4" and pp[-1]["filed"] is None
    assert pp[-2] == dict(pp[-2], lab="2026Q3", filed="20261114", blog_yoy=40.0, per=20.0)
    assert LT["bt"] is None and "run" in LT and "_pipes" not in LT["run"]
    fd = str(tmp_path / "fw")
    assert M.main(["--out", out, "--forward", fd, "--today", "20261218"]) == 0
    assert os.listdir(fd) == ["20261218.json"]
    assert M.main(["--out", out, "--forward", fd, "--today", "20261219", "--codes", "000001"]) == 0   # 몇 곳만 → 안 씀
    assert os.listdir(fd) == ["20261218.json"]
    rec = json.load(open(os.path.join(fd, "20261218.json"), encoding="utf-8"))
    assert "pipes" not in rec and all("_pipe" not in r and "_hist" not in r for r in rec["rows"])   # 기록은 판정 줄만


def test_full_runs_bt_then_board(tmp_path, monkeypatch):
    rows, reps, prices = _fixture()
    QB = _qb(rows, prices, reps)
    monkeypatch.setattr(M, "load_qb", lambda: QB)
    monkeypatch.setattr(M, "QBT_REPORT", str(tmp_path / "없음.json"))
    panel = tmp_path / "panel.json"
    panel.write_text(json.dumps(_panel(firms=12)), encoding="utf-8")
    out = str(tmp_path / "out")
    assert M.main(["--out", out, "--today", "20261218", "--full", "--panel", str(panel)]) == 0
    LT = json.load(open(os.path.join(out, "latest.json"), encoding="utf-8"))
    assert os.path.exists(os.path.join(out, "bt.json")) and LT["bt"]["H1"]["n_on"] > 0
    out2 = str(tmp_path / "out2")                                             # 패널이 없어도 판은 만든다
    assert M.main(["--out", out2, "--today", "20261218", "--full", "--panel", str(tmp_path / "없는.json")]) == 0
    assert os.path.exists(os.path.join(out2, "latest.json")) and not os.path.exists(os.path.join(out2, "bt.json"))
    assert M.main(["--out", out2, "--bt", "--panel", str(tmp_path / "없는.json")]) == 2
    thin = tmp_path / "thin.json"                                             # 얇은 패널(칸이 None) — 찍다가 죽지 않고 판까지
    thin.write_text(json.dumps(_panel(firms=12)[:5]), encoding="utf-8")
    out3 = str(tmp_path / "out3")
    assert M.main(["--out", out3, "--bt", "--panel", str(thin)]) == 0
    assert M.main(["--out", out3, "--today", "20261218", "--full", "--panel", str(thin)]) == 0
    assert os.path.exists(os.path.join(out3, "latest.json"))
    monkeypatch.setattr(M, "bt_stats", lambda panel, nboot=500: 1 / 0)    # 과거 성적이 터져도 판은 만든다
    out4 = str(tmp_path / "out4")
    assert M.main(["--out", out4, "--today", "20261218", "--full", "--panel", str(panel)]) == 0
    assert os.path.exists(os.path.join(out4, "latest.json")) and not os.path.exists(os.path.join(out4, "bt.json"))


def test_main_writes_facts_for_watch_but_not_with_codes(tmp_path, monkeypatch):
    """관심 장부 사실 파일 — 판정 가능 회사 전부(판에서 내려가도 남게). --codes 는 일부라 쓰지 않는다(다른 회사 사실을 지우지 않게)."""
    rows, reps, prices = _fixture()
    monkeypatch.setattr(M, "load_qb", lambda: _qb(rows, prices, reps))
    monkeypatch.setattr(M, "QBT_REPORT", str(tmp_path / "없음.json"))
    out = str(tmp_path / "out")
    assert M.main(["--out", out, "--today", "20261218"]) == 0
    fp = os.path.join(out, "facts.json")
    F = json.load(open(fp, encoding="utf-8"))
    LT = json.load(open(os.path.join(out, "latest.json"), encoding="utf-8"))
    assert F["v"] == M.VERSION and F["asof"] == LT["asof"] and len(F["rows"]) == LT["run"]["evaluable"]
    r = F["rows"]["000001"]
    assert set(r) == set(M.FACT_KEYS) | {"ni_px"} and r["lab"] == "2026Q3" and r["date"] == "20261114" and r["idea"] is True and r["live"] is True
    assert r["ni_px"] == LT["ideas"][0]["gaps"]["ni_px"]
    before = open(fp, encoding="utf-8").read()
    os.utime(fp, (1e9, 1e9))
    assert M.main(["--out", out, "--today", "20261218", "--codes", "000001"]) == 0
    assert os.path.getmtime(fp) == 1e9 and open(fp, encoding="utf-8").read() == before


# ---------------------------------------------------------------- 4단계 (사전 등록 9절)
def test_mark_streak_new_vs_continuing():
    idea = dict(blog_yoy=40.0)                 # P1 켜짐 · 빼기 없음
    no = dict(blog_yoy=10.0)                   # P1 판정되나 꺼짐
    P = [R(code="A", lab="2025Q4", **idea), R(code="A", lab="2026Q1", **idea), R(code="A", lab="2026Q2", **idea),
         R(code="B", lab="2025Q4", **no), R(code="B", lab="2026Q1", **idea),
         R(code="C", lab="2026Q1", **idea)]     # 앞 분기 행 없음
    M.mark_streak(P)
    g = {(r["code"], r["lab"]): r for r in P}
    assert g[("A", "2025Q4")]["_prev"] is None and g[("A", "2025Q4")]["_run"] == 1
    assert g[("A", "2026Q1")]["_prev"] is True and g[("A", "2026Q1")]["_run"] == 2      # 해 넘김 Q4 → Q1
    assert g[("A", "2026Q2")]["_run"] == 3
    assert g[("B", "2026Q1")]["_prev"] is False and g[("B", "2026Q1")]["_run"] == 1
    assert g[("B", "2025Q4")]["_run"] == 0 and g[("C", "2026Q1")]["_prev"] is None


def test_vc_links_and_point_in_time(tmp_path):
    comps = [{"code": "100000", "name": "가나(주)"}, {"code": "200000", "name": "다라"}, {"code": "300000", "name": "마바"}]
    def w(code, years):
        (tmp_path / (code + ".json")).write_text(json.dumps({"years": years}, ensure_ascii=False), encoding="utf-8")
    w("100000", {"2020": {"rcept": "20210325000123", "materials": [{"item": "x", "suppliers": [{"name": "주식회사 다라"}]}]},
                 "2026-06": {"rcept": "20260814000001", "partial": True, "materials": [{"suppliers": [{"name": "마바"}]}]}})
    w("300000", {"2022": {"rcept": "20230320000009", "customers": [{"kind": "named", "name": "가나"}, {"kind": "type", "name": "다라"}]}})
    L = M.vc_links(comps, str(tmp_path))
    assert ("100000", "200000", "20210325") in L                    # 가나의 매입처 다라
    assert ("100000", "300000", "20230320") in L                    # 마바의 매출처 가나 → 마바가 가나의 공급처
    assert not any(d == "20260814" for _, _, d in L)                # 반기 부분 칸은 안 씀
    assert not any(s == "200000" and d == "20230320" for _, s, d in L)   # 이름 없는 유형 줄은 안 씀
    by = {}
    for b, s, d in L:
        by.setdefault(b, []).append((b, s, d))
    assert M.suppliers_at(by, "100000", "20210324") == []           # 보고서 접수 전엔 모른다
    assert M.suppliers_at(by, "100000", "20220101") == ["200000"]
    assert M.suppliers_at(by, "100000", "20230320") == ["200000", "300000"]
    assert M.suppliers_at(by, "100000", "20230326") == ["300000"]   # 730일 넘은 2021-03-25 보고서는 빠짐


def test_bt_step4_finds_planted_effects():
    rnd = random.Random(3)
    P, links = [], []
    for i in range(60):
        code = "%06d" % i
        sup = "%06d" % (900000 + i % 20)
        links += [(code, sup, "%d0301" % y) for y in range(2013, 2026)]
        for y in range(2014, 2026):
            for q in (1, 2, 3, 4):
                on = rnd.random() < .3
                P.append(dict(code=code, lab="%dQ%d" % (y, q), t="%d%02d15" % (y, q * 3), date="%d%02d14" % (y, q * 3),
                              rev_yoy=10.0, blog_yoy=40.0 if on else 10.0, ex12m=rnd.gauss(0, 5)))
    M.mark_streak(P)
    for r in P:                                  # 새로 켜진 아이디어에 +6 을 심는다
        if r["_idea"] and r["_prev"] is False:
            r["ex12m"] += 6
    idea_at = {(r["code"], r["date"]): r["_idea"] for r in P}
    seen = {}
    def exfn(code, t):                           # 공급처 — 사는 쪽이 아이디어인 날 뒤에 +5
        k = (code, t)
        if k not in seen:
            seen[k] = rnd.gauss(0, 5)
        return seen[k] + (5 if any(idea_at.get((b, t)) for b, s, _ in links if s == code) else 0)
    res = M.bt_step4(P, links, exfn, nboot=100)
    assert res["H4"]["pass"] is True and res["H4r"]["pass"] is False
    assert res["H5"]["pass"] is True and res["decide"] == {"new_badge": True, "run_badge": False, "spill": True}
    assert set(res["runs"]) <= {"1", "2", "3+"} and res["H5_n"]["buyers"] == 60


def test_bt_step4_no_effect_does_not_pass():
    rnd = random.Random(5)
    P = []
    for i in range(60):
        for y in range(2014, 2026):
            for q in (1, 2, 3, 4):
                P.append(dict(code="%06d" % i, lab="%dQ%d" % (y, q), t="%d%02d15" % (y, q * 3), date="%d%02d14" % (y, q * 3),
                              rev_yoy=10.0, blog_yoy=40.0 if rnd.random() < .3 else 10.0, ex12m=rnd.gauss(0, 5)))
    res = M.bt_step4(P, [], lambda c, t: None, nboot=100)
    assert not (res["H4"]["pass"] and res["H4r"]["pass"])
    assert res["H5"]["n_on"] == 0 and res["H5"]["pass"] is None


def test_spill_of_lists_listed_suppliers_of_ideas():
    links = [("A", "S1", "20260315"), ("B", "S1", "20250320"), ("A", "S2", "20230301"), ("C", "S3", "20260315")]
    ideas = [{"code": "A", "name": "에이", "pos": ["P1"]}, {"code": "B", "name": "비", "pos": ["P4"]}]
    ev = {"S1": {"live": True, "pos": ["P3"], "neg": []}}
    names = {"S1": {"name": "공급1", "ind": "부품"}}
    sp, of = M.spill_of(ideas, links, ev, "20261218", names)
    assert [e["code"] for e in sp] == ["S1"]                           # S2 는 730일 넘음 · S3 의 사는 쪽 C 는 아이디어 아님
    assert [b["code"] for b in sp[0]["buyers"]] == ["A", "B"] and sp[0]["name"] == "공급1"
    assert sp[0]["self"] == {"idea": True, "pos": ["P3"], "neg": []}
    assert of == {"A": ["S1"], "B": ["S1"]}
