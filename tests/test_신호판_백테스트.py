# -*- coding: utf-8 -*-
"""도구/신호판_백테스트.py — ③ 낙폭 갈래 사본(drop_day)이 덩달아 하락 도구(panel_day 창 120)와 같은 값을 내는지 ·
v1 모드가 화면의 v1 검증 bt.json 을 덮지 않는지(2026-12-17 검토 backtest-drop-day-copy-untested · backtest-v1-rerun-overwrites)."""
import os
import sys
import random
import importlib.util as ilu

import pytest

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_tp = ilu.spec_from_file_location("신호판_백테스트_시험", os.path.join(BASE, "도구", "신호판_백테스트.py"))
TB = ilu.module_from_spec(_tp)
_tp.loader.exec_module(TB)
_hp = ilu.spec_from_file_location("휩쓸림_백테스트_신호판시험", os.path.join(BASE, "도구", "휩쓸림_백테스트.py"))
HB = ilu.module_from_spec(_hp)
_hp.loader.exec_module(HB)


class FakeC:
    """휩쓸림_백테스트.Ctx 의 꼴만 — 달력 560 자리 · 14종목(업종 26 일곱 · 20 다섯 · 없음 둘) · 셋에 하나는 뒤 120일 내리막 · 하나는 죽은 종목."""

    def __init__(self, seed=3):
        rnd = random.Random(seed)
        n = 560
        self.D = ["2024%04d" % i for i in range(n)]
        self.K = [100.0]
        for _ in range(1, n):
            self.K.append(self.K[-1] * (1 + rnd.uniform(-0.016, 0.015)))
        self.E = list(self.K)
        self.codes = ["%06d" % (i + 1) for i in range(14)]
        self.P = {}
        for j, c in enumerate(self.codes):
            p = [40.0 + j]
            for i in range(1, n):
                drift = -0.004 if (j % 3 == 0 and i > n - 130) else 0.0
                p.append(p[-1] * (1 + drift + rnd.uniform(-0.03, 0.03)))
            self.P[c] = p
        self.px = {c: {} for c in self.codes}
        self.sec = {c: ("26" if j < 7 else "20" if j < 12 else None) for j, c in enumerate(self.codes)}
        self.fin = {c: False for c in self.codes}
        self.hold = {c: False for c in self.codes}
        self.pts = {}
        self.dead = self.codes[5]

    def ensure_ew(self):
        pass

    def live(self, c, p):
        return c != self.dead

    def ret(self, c, a, b):
        return self.P[c][b] / self.P[c][a] - 1

    def beta(self, c, p0, key="mm"):
        return 0.55 + 0.09 * (int(c) % 7) + (0.05 if key == "mm_ew" else 0.0), 200

    def close_at(self, c, p):
        return self.P[c][p], None

    def shape(self, c, a, b):
        return None

    def kospi_dd(self, p):
        return 0.0


def test_drop_day_matches_swept_panel_day():
    C = FakeC()
    p_t = len(C.D) - 3
    out, rwin = TB.drop_day(C, HB.SW, p_t)
    rows, _elig, _summ = HB.panel_day(C, list(C.px), p_t, forward=False)
    pan = {r["code"]: r for r in rows if r["cls"] is not None}
    assert out and set(out) == set(pan)                         # 갈래가 매겨진 회사가 같다(죽은 종목 · 덜 빠진 종목 빠짐)
    assert C.dead not in out and C.dead in rwin                  # 죽은 종목은 표엔 없고 같은 창 수익률만 남는다
    for c, x in out.items():
        y = pan[c]
        assert x["cls"] == y["cls"]
        assert x["r"] == pytest.approx(y["r"] * 100, abs=1e-9)
        assert x["own_p"] == pytest.approx(y["own"] * 100, abs=1e-9)
        assert x["mkt_p"] == pytest.approx(y["mkt"] * 100, abs=1e-9) and x["sec_p"] == pytest.approx(y["sec"] * 100, abs=1e-9)
        assert x["share"] == pytest.approx(y["share"], abs=1e-12) and x["n_peers"] == y["n_peers"]
    assert {x["cls"] for x in out.values()} - {None}               # 적어도 한 갈래는 있다(시험이 빈 비교로 통과하지 않게)


class _Built(Exception):
    pass


def _stub(monkeypatch):
    def build(*a, **k):
        raise _Built()

    def v2(a):
        raise AssertionError("v2 가 불렸다")
    monkeypatch.setattr(TB, "build", build)
    monkeypatch.setattr(TB, "main_v2", v2)


def test_v1_default_out_refused_mode_required(monkeypatch, tmp_path):
    _stub(monkeypatch)
    assert TB.KM.VERSION >= 2
    monkeypatch.setattr(sys, "argv", ["신호판_백테스트.py", "v1"])            # 기본 폴더 = 화면의 v1 검증 bt.json — 계산 전에 멈춘다
    with pytest.raises(SystemExit) as e:
        TB.main()
    assert e.value.code == 2
    monkeypatch.setattr(sys, "argv", ["신호판_백테스트.py"])                  # 모드 없음 — 멈춘다(전엔 v1 이 기본이었다)
    with pytest.raises(SystemExit) as e:
        TB.main()
    assert e.value.code == 2
    monkeypatch.setattr(sys, "argv", ["신호판_백테스트.py", "v1", "--out", str(tmp_path)])   # 다른 폴더면 계산으로 간다
    with pytest.raises(_Built):
        TB.main()


def test_v1_primary_def_names_current_base_keys():
    src = open(os.path.join(BASE, "도구", "신호판_백테스트.py"), encoding="utf-8").read()
    assert "근거 신호(수주 · 엇갈림 · 값 · 눌림 · 사슬)" not in src         # 글은 KM.BASE_KEYS 에서 만든다
    names = " · ".join(TB.KM.BEAD_BY[k]["name"] for k in TB.KM.BASE_KEYS)
    assert names == "수주 · 엇갈림 · 눌림 · 사슬"
