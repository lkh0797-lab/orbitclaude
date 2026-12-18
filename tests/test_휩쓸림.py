# -*- coding: utf-8 -*-
"""휩쓸림(순수 모듈) 시험 — 합성 자료만(네트워크 없음)."""
import os, sys, random, importlib.util as ilu

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
_sp = ilu.spec_from_file_location("휩쓸림_시험", os.path.join(BASE, "휩쓸림.py"))
SW = ilu.module_from_spec(_sp)
_sp.loader.exec_module(SW)


def test_beta_recovers_slope():
    rng = random.Random(3)
    xs = [rng.gauss(0, 0.01) for _ in range(400)]
    ys = [1.7 * x + rng.gauss(0, 0.002) for x in xs]
    b = SW.beta(xs, ys)
    assert abs(b - 1.7) < 0.05
    assert SW.beta([0.0, 0.0, 0.0], [1, 2, 3]) is None          # 시장이 안 움직였으면 None
    assert SW.beta([1], [1]) is None


def test_shrink_pulls_toward_one_and_clips():
    assert abs(SW.shrink(1.0) - 1.0) < 1e-12
    assert abs(SW.shrink(2.0) - 1.5) < 1e-12
    assert abs(SW.shrink(0.0) - 0.5) < 1e-12
    assert SW.shrink(9.0) == SW.BETA_CLIP[1]
    assert SW.shrink(-3.0) == SW.BETA_CLIP[0]
    assert SW.shrink(None) is None
    assert SW.shrink(float("nan")) is None


def test_decompose_is_identity():
    d = SW.decompose(-0.30, -0.20, 1.2, r_s=-0.28, b_s=1.1)
    assert abs(d["mkt"] + d["sec"] + d["own"] - (-0.30)) < 1e-12
    assert abs(d["mkt"] - (-0.24)) < 1e-12
    assert abs(d["sec"] - (-0.28 + 0.22)) < 1e-12
    assert d["has_sec"]
    d2 = SW.decompose(-0.30, -0.20, 1.2)                          # 업종 없으면 업종 몫 0
    assert d2["sec"] == 0.0 and not d2["has_sec"]
    assert abs(d2["own"] - (-0.06)) < 1e-12
    assert SW.decompose(None, -0.2, 1.0) is None


def test_cls_boundaries():
    # r −40 · 회사 몫 −8 → 비중 0.2 → 휩쓸림 ; −20 → 0.5 반반 ; −32 → 0.8 회사 탓
    assert SW.cls_of(-40.0, -8.0) == "swept"
    assert SW.cls_of(-40.0, -20.0) == "mixed"
    assert SW.cls_of(-40.0, -32.0) == "own"
    assert SW.cls_of(-40.0, -10.0) == "swept"                     # 경계 = 휩쓸림
    assert SW.cls_of(-40.0, -30.0) == "own"                       # 경계 = 회사 탓
    assert SW.cls_of(-40.0, 3.0) == "swept"                       # 회사 몫이 + 면 비중 ≤ 0
    assert SW.cls_of(-19.9, -15.0) is None                        # 덜 빠진 회사는 갈래 없음
    assert SW.cls_of(-20.0, -10.0) == "mixed"
    assert SW.cls_of(-20.0, -15.0) == "own"
    assert SW.own_share(5.0, -1.0) is None
    assert SW.cls_of(-40.0, -14.0, share=SW.SHARE_SENS) == "mixed"   # ⅓ 경계에선 0.35 → 반반


def _pt(n, rev, op, known, eps=100.0, per=None, q=None):
    return {"n": n, "label": "%dQ%d" % (n // 4, n % 4 + 1), "매출_TTM": rev, "영업이익_TTM": op, "기준일": known, "EPS_TTM": eps,
            "PER_TTM": per, "품질": q or []}


def test_biz_up_by_margin_and_growth():
    # 2024Q4(n=8099, 분기 말 20241231) 기준일 20250320 · 2025Q4 기준일 20260320
    pts = [_pt(8099, 1000.0, 50.0, "20250320"), _pt(8103, 1100.0, 70.0, "20260320")]
    b = SW.biz_of(pts, "20260401")
    assert b["cls"] == "up" and abs(b["dm"] - (70.0 / 1100.0 * 100 - 5.0)) < 1e-9 and abs(b["g_op"] - 40.0) < 1e-9
    # 이익률 같고 이익 +20 · 매출 +5 → 탑픽 A 로 up
    pts = [_pt(8099, 1000.0, 50.0, "20250320"), _pt(8103, 1250.0, 62.5, "20260320")]
    assert SW.biz_of(pts, "20260401")["cls"] == "up"
    # 이익률 −1%p · 이익 감소 → down
    pts = [_pt(8099, 1000.0, 50.0, "20250320"), _pt(8103, 1000.0, 40.0, "20260320")]
    assert SW.biz_of(pts, "20260401")["cls"] == "down"
    # 변화 작으면 flat
    pts = [_pt(8099, 1000.0, 50.0, "20250320"), _pt(8103, 1020.0, 51.5, "20260320")]
    assert SW.biz_of(pts, "20260401")["cls"] == "flat"


def test_biz_point_in_time_and_staleness():
    pts = [_pt(8099, 1000.0, 50.0, "20250320"), _pt(8103, 1100.0, 70.0, "20260320")]
    # 기준일 전엔 2025Q4 를 모른다 → 2024Q4 가 마지막(아직 묵지 않은 2025-06), 4분기 전 없음
    b = SW.biz_of(pts, "20250601")
    assert b["cls"] is None and "4분기 전" in b["why"]
    assert SW.biz_of(pts, "20260310")["cls"] is None            # 2026-03 엔 2024Q4 가 묵었다
    # 늦은 정정: 기준일이 분기 말 + 120일 넘음
    late = [_pt(8099, 1000.0, 50.0, "20250320"), _pt(8103, 1100.0, 70.0, "20260601")]
    assert SW.biz_of(late, "20260610")["cls"] is None
    # 묵은 분기: 분기 말에서 200일 넘게 지남
    assert SW.biz_of(pts, "20260901")["cls"] is None
    # 흑자 전환(tiny 넘김) → up ; 기저가 1% 미만이면 g_op 무의미
    turn = [_pt(8099, 1000.0, -5.0, "20250320"), _pt(8103, 1000.0, 30.0, "20260320")]
    bt = SW.biz_of(turn, "20260401")
    assert bt["cls"] == "up" and bt["turn"] and bt["g_op"] is None
    tiny = [_pt(8099, 1000.0, 5.0, "20250320"), _pt(8103, 1000.0, 9.0, "20260320")]   # 기저 0.5% → 증가율 무의미, dm +0.4 → flat
    bt2 = SW.biz_of(tiny, "20260401")
    assert bt2["tiny"] and bt2["g_op"] is None and bt2["cls"] == "flat"
    deeper = [_pt(8099, 1000.0, -20.0, "20250320"), _pt(8103, 1000.0, -60.0, "20260320")]   # 적자가 깊어짐 → down
    bt3 = SW.biz_of(deeper, "20260401")
    assert bt3["deeper"] and bt3["cls"] == "down" and bt3["g_op"] is None
    # 4분기 전 값의 기준일이 t 뒤(늦은 정정)면 그날 몰랐던 것 — 모름
    amended = [_pt(8099, 1000.0, 50.0, "20260325"), _pt(8103, 1100.0, 70.0, "20260320")]
    assert SW.biz_of(amended, "20260322")["cls"] is None
    assert SW.biz_of(amended, "20260401")["cls"] == "up"


def test_per_zone_uses_known_history_only():
    pts = [_pt(8080 + i, 1000.0, 50.0, "2021%02d15" % (3 * (i % 4) + 3) if False else SW.shift("20210315", 91 * i), eps=100.0, per=10.0 + i)
           for i in range(10)]
    t = pts[-1]["기준일"]
    z = SW.per_zone(pts, t, px=1000.0)                           # PER 10 vs 역사 10..19 → 하위 자리
    assert z["per"] == 10.0 and z["n"] == 10 and z["zone"] == "cheap"
    z2 = SW.per_zone(pts, t, px=2000.0)                          # PER 20 → 모두 이하 → 100 → 비싸다
    assert z2["zone"] == "rich"
    z3 = SW.per_zone(pts[:5], pts[4]["기준일"], px=1000.0)        # 표본 8 미만
    assert z3["zone"] is None and z3["per"] == 10.0
    cut = [dict(p, 품질=["cut"]) for p in pts]
    assert SW.per_zone(cut, t, px=1000.0)["zone"] is None        # cut 은 역사에서 뺀다
    assert SW.per_zone(pts, "20200101", px=1000.0)["zone"] is None


def test_pbr_zone_uses_known_history_only():
    # 분기마다 공시일 주가 1000 · 주식 수 10 · 자본총계 10000 + 1000i → PBR 1.0, 0.909, … (자본이 늘수록 낮아진다)
    pts = [dict(_pt(8080 + i, 1000.0, 50.0, SW.shift("20210315", 91 * i)), 주가=1000.0, 주식수=10.0, 자본총계=10000.0 + 1000.0 * i) for i in range(10)]
    t = pts[-1]["기준일"]
    z = SW.pbr_zone(pts, t, px=400.0)                            # 400 × 10 ÷ 19000 = 0.21 → 역사 모두보다 낮다 → 싸다
    assert abs(z["pbr"] - 400.0 * 10 / 19000.0) < 1e-12 and z["n"] == 10 and z["zone"] == "cheap" and z["pct"] == 0
    assert SW.pbr_zone(pts, t, px=5000.0)["zone"] == "rich"     # 2.6 → 모두 이하 → 100
    assert SW.pbr_zone(pts[:5], pts[4]["기준일"], px=400.0)["zone"] is None          # 역사 8 미만
    assert SW.pbr_zone([dict(p, 품질=["cut"]) for p in pts], t, px=400.0)["zone"] is None
    assert SW.pbr_zone([dict(p, 자본총계=-5.0) for p in pts], t, px=400.0)["pbr"] is None   # 자본잠식이면 PBR 없음
    assert SW.pbr_zone(pts, "20200101", px=400.0)["zone"] is None                     # 그날 안 분기 없음
    # 그날 뒤에 안 분기는 쓰지 않는다 — t 를 앞으로 당기면 마지막으로 안 자본총계가 바뀐다
    z2 = SW.pbr_zone(pts, pts[8]["기준일"], px=400.0)
    assert abs(z2["pbr"] - 400.0 * 10 / 18000.0) < 1e-12 and z2["n"] == 9


def test_ew_daily_clips_and_needs_breadth():
    assert abs(SW.ew_daily([0.01] * 40) - 0.01) < 1e-12                           # 3.12+ 의 sum 은 보정 합산이라 3.11 과 끝자리가 다르다
    assert abs(SW.ew_daily([0.0] * 39 + [5.0]) - SW.EW_CLIP / 40) < 1e-12        # 자료 오류 같은 +500% 는 ±35% 로 자른다
    assert SW.ew_daily([0.02] * 10) == 0.0                                        # 30 종목 미만이면 그날은 0
    assert abs(SW.ew_daily([None, float("nan")] + [0.01] * 30) - 0.01) < 1e-12


def test_elig_helpers_and_cand():
    assert SW.is_fin("64120") and SW.is_fin("6512") and SW.is_fin("2811", basis="영업이익") and not SW.is_fin("2811")
    assert SW.is_hold("64992", "효성") and SW.is_hold("71531", "x") and SW.is_hold("2811", "LS지주") and not SW.is_hold("2811", "LS ELECTRIC")
    assert SW.ksic2("26121") == "26" and SW.ksic2("") is None
    assert SW.is_cand({"elig": True, "cls": "swept", "biz": "up", "val": "mid"})
    assert not SW.is_cand({"elig": True, "cls": "swept", "biz": "up", "val": "rich"})
    assert not SW.is_cand({"elig": True, "cls": "own", "biz": "up", "val": None})
    assert SW.is_cand({"elig": True, "cls": "swept", "biz": "up", "val": None})


def test_boot_blocks_and_compare():
    rng = random.Random(1)
    A = [{"code": "A%d" % (i % 30), "t": "%d0131" % (2013 + i % 13), "ex12": 8.0 + rng.gauss(0, 10)} for i in range(600)]
    B = [{"code": "B%d" % (i % 30), "t": "%d0131" % (2013 + i % 13), "ex12": 0.0 + rng.gauss(0, 10)} for i in range(600)]
    c = SW.compare(A, B, nboot=300)
    assert c["n_eff"] == 13 and c["ci"][0] > 0 and c["verdict"] == "회사 탓보다 나았다"
    assert c["n_seed"] == SW.NSEED == 5 and c["seed_pass"] == 5 and c["firms_a"] == 30 and c["firms_b"] == 30
    assert c["ci"][0] <= min(c["ci_year"][0], c["ci_firm"][0]) and c["ci"][1] >= max(c["ci_year"][1], c["ci_firm"][1])
    one = SW.compare(A, B, nboot=300, nseed=1)
    assert one["n_seed"] == 1 and one["ci"][0] >= c["ci"][0] and one["ci"][1] <= c["ci"][1]      # 씨앗 하나 구간은 바깥 구간 안에
    # 효과가 0 근처면 씨앗마다 갈릴 수 있다 — 바깥 구간은 0 을 걸친다
    rng2 = random.Random(9)
    A0 = [{"code": "A%d" % (i % 30), "t": "%d0131" % (2013 + i % 13), "ex12": 0.6 + rng2.gauss(0, 10)} for i in range(600)]
    z = SW.compare(A0, B, nboot=200)
    assert z["seed_pass"] <= z["n_seed"] and (z["seed_pass"] == z["n_seed"] or z["verdict"] == "회사 탓과 차이를 확신할 수 없다")
    c2 = SW.compare(A[:40], B[:40], nboot=200)                   # 해 덩어리 13 이지만 … 표본 작아도 n_eff 로만 거른다
    assert c2["n_eff"] == 13
    few = SW.compare([r for r in A if r["t"][:4] < "2018"], [r for r in B if r["t"][:4] < "2018"], nboot=200)
    assert few["n_eff"] == 5 and few["verdict"] == "표본이 적어 판단하지 않음"
    v = SW.vs_base(A, nboot=200)
    assert v["ci"][0] > 0 and v["n_eff"] == 13 and v["firms"] == 30
    rb = SW.robust(A, B)
    assert rb["sign"] == 1 and rb["n_years"] == 13 and rb["same_sign_years"] >= 10 and "5" in rb["drop"] and rb["drop"]["5"] < rb["diff"]
    assert rb["loo"]["min_year"] in rb["years"] and rb["loo"]["min"] <= rb["loo"]["max"]
    assert SW.compare(A, B, nboot=100, vs="적격 전 종목")["verdict"] == "적격 전 종목보다 나았다"
    assert SW.verdict([-3, -1], [-2, -0.5], 12) == "회사 탓보다 못했다"
    assert SW.verdict([-1, 2], [1, 3], 12) == "회사 탓과 차이를 확신할 수 없다"
    assert SW.boot_blocks({"2013": [1.0]}) is None


def test_rules_hash_and_headline():
    h = SW.rules_hash()
    assert len(h) == 12 and h == SW.rules_hash()
    assert SW.headline(0, 0, 0, 0).startswith("120 거래일")
    s = SW.headline(312, 140, 52, 37)
    assert "312곳" in s and "140곳" in s and "52곳은 사업이 올라가고" in s and "후보)은 37곳" in s
    assert "매수" not in s and "바닥" not in s and "기대" not in s
    s2 = SW.headline(312, 140, 52, 37, {"cheap": 10, "mid": 15, "none": 12})
    assert s2.startswith(s) and "(싸다 10 · 보통 15 · 값 자리 모름 12)" in s2
    assert SW.headline(312, 140, 52, 0, {"cheap": 0, "mid": 0, "none": 0}) == SW.headline(312, 140, 52, 0)
    for d in (SW.CLS_PLAIN, SW.PRIMARY):
        for v in d.values():
            assert "매수 기회" not in v and "바닥" not in v


def test_shape_of_counts_solo_days_against_peers():
    import math
    # 날 0: 동료와 같이 −5% · 날 1: 혼자 −12%(동료 −1%) · 날 2: 값 없음 · 날 3: 혼자 −8%(동료 0) — 문턱 −7%p
    ri = [-0.05, -0.12, None, -0.08]
    peer = [-0.05, -0.01, 0.0, 0.0]
    out = SW.shape_of(ri, peer)
    assert out["jd_n"] == 2
    assert out["jd_i"] == 1 and abs(out["jd_gap"] - (-11.0)) < 1e-9
    rel = (math.log(0.88) - math.log(0.99)) + math.log(0.92)
    assert abs(out["rel_log"] - rel) < 1e-12
    assert abs(out["jd_rel_log"] - rel) < 1e-12
    # 동료와 같이만 빠졌으면 혼자 급락한 날은 없다
    assert SW.shape_of([-0.1, -0.1], [-0.1, -0.08])["jd_n"] == 0
