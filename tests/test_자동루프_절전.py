# -*- coding: utf-8 -*-
"""뷰어 자동 루프 — PC 가 절전해도 정한 시각(또는 깬 직후)에 도는가(2026-11-19).

Windows 8+ 의 time.sleep 은 절전한 시간을 세지 않는다. 00:08 에 '20:20 까지' 한 번 길게 잔 급등 일지 루프가 새벽 절전
4시간 13분만큼 밀려 다음날 00:33 에 깼다(11-17 기록 빠짐) · 11-12 는 78분 밀려 21:38(키움이 실패한 늦은 시각).
차트 발굴 20:15 스캔도 같은 만큼 밀렸다(flows_20261117.json 이 11-18 00:42). 가짜 시계로 절전을 흉내 낸다 — 네트워크 · 파일 쓰기 없음.
"""
import datetime as dt
import importlib.util as ilu
import inspect
import os
import re
import sys

import pytest

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
_vp = ilu.spec_from_file_location("서버_절전_시험", os.path.join(BASE, "서버.py"))
SRV = ilu.module_from_spec(_vp)
_vp.loader.exec_module(SRV)

D = dt.datetime


class _Stop(BaseException):
    """루프를 끝내는 신호 — 루프 안 except Exception 에 먹히지 않게 BaseException."""


class _PC:
    """벽시계와 time.sleep 을 함께 흉내 낸다. sleep(s) 는 깨어 있는 시간 s 를 흘린다 — 그 사이 절전(naps)에 들어가면 타이머가
    멈췄다가 깬 뒤 남은 만큼 마저 흐른다(Windows 8+ 의 time.sleep 처럼 절전 시간은 세지 않는다)."""

    def __init__(self, start, naps=()):
        self.t = start
        self.naps = sorted(naps)          # [(절전 시작, 깬 때)]
        self.calls = []

    def sleep(self, s):
        self.calls.append(s)
        end = self.t + dt.timedelta(seconds=s)
        for a, b in self.naps:
            if self.t <= a < end:
                end = b + (end - a)
        self.t = end


def _clock(mp, pc):
    class _DT(dt.datetime):
        @classmethod
        def now(cls, tz=None):
            t = pc.t
            return cls(t.year, t.month, t.day, t.hour, t.minute, t.second, t.microsecond)
    mp.setattr(SRV.dt, "datetime", _DT)
    mp.setattr(SRV.time, "sleep", pc.sleep)


NIGHT_1117 = [(D(2026, 11, 17, 2, 44), D(2026, 11, 17, 6, 57))]          # 실제 절전(이벤트 로그 Power-Troubleshooter)
EVENING_1116 = [(D(2026, 11, 16, 15, 38), D(2026, 11, 16, 21, 14))]


# ---------------------------------------------------------------- 도우미
def test_sleep_until_is_on_time_after_a_night_nap(monkeypatch):
    pc = _PC(D(2026, 11, 17, 0, 8), NIGHT_1117)
    _clock(monkeypatch, pc)
    SRV._sleep_until(D(2026, 11, 17, 20, 20))
    assert D(2026, 11, 17, 20, 20) <= pc.t <= D(2026, 11, 17, 20, 21)
    assert max(pc.calls) <= 60 and min(pc.calls) > 0                  # 잘게 잔다 — 한 번에 길게 자지 않는다


def test_sleep_until_returns_soon_after_waking_past_the_time(monkeypatch):
    pc = _PC(D(2026, 11, 16, 15, 0), EVENING_1116)                     # 20:20 은 자는 동안 지나갔다
    _clock(monkeypatch, pc)
    SRV._sleep_until(D(2026, 11, 16, 20, 20))
    assert D(2026, 11, 16, 21, 14) <= pc.t <= D(2026, 11, 16, 21, 15)


def test_sleep_until_keeps_the_one_minute_floor(monkeypatch):
    pc = _PC(D(2026, 11, 17, 20, 20))
    _clock(monkeypatch, pc)
    SRV._sleep_until(D(2026, 11, 17, 20, 0))                           # 이미 지난 시각 — 옛 max(60, …) 처럼 1분은 쉰다
    assert pc.t == D(2026, 11, 17, 20, 21)


# ---------------------------------------------------------------- 급등 일지 · 차트 발굴 루프
def _surge(mp, tmp_path, pc):
    mp.setattr(SRV, "SURGE_DIR", str(tmp_path))                       # 기록 · 휴장 표시 없음 → 평일 20:10 뒤면 할 때
    mp.setattr(SRV, "_INDF", {})
    ran = []

    def run(mode="all"):
        ran.append((pc.t, mode))
        raise _Stop
    mp.setattr(SRV, "_surge_run", run)
    return ran


def test_surge_loop_runs_at_2020_despite_night_nap(monkeypatch, tmp_path):
    """11-17 재현 — 뷰어 00:05 시작 · 02:44~06:57 절전. 옛 루프는 다음날 00:33 에 깨 그날을 놓쳤다."""
    pc = _PC(D(2026, 11, 17, 0, 5), NIGHT_1117)
    _clock(monkeypatch, pc)
    ran = _surge(monkeypatch, tmp_path, pc)
    with pytest.raises(_Stop):
        SRV._surge_auto_loop()
    assert ran[0][1] == "all" and D(2026, 11, 17, 20, 20) <= ran[0][0] <= D(2026, 11, 17, 20, 21)


def test_surge_loop_catches_up_right_after_evening_wake(monkeypatch, tmp_path):
    """11-16 재현(뷰어가 살아 있었다면) — 15:38~21:14 절전. 깬 뒤 1분 안에 기록한다(23:30 전이면 그날 기록이 산다)."""
    pc = _PC(D(2026, 11, 16, 0, 5), EVENING_1116)
    _clock(monkeypatch, pc)
    ran = _surge(monkeypatch, tmp_path, pc)
    with pytest.raises(_Stop):
        SRV._surge_auto_loop()
    assert D(2026, 11, 16, 21, 14) <= ran[0][0] <= D(2026, 11, 16, 21, 16)


def test_tech_scan_runs_at_2015_despite_night_nap(monkeypatch):
    pc = _PC(D(2026, 11, 17, 0, 5), NIGHT_1117)
    last = D(2026, 11, 16, 20, 40).timestamp()                         # 어제 저녁 스캔은 했다 — 켤 때 따라잡기는 없다
    _clock(monkeypatch, pc)
    monkeypatch.setattr(SRV, "_tech_reports", lambda: [(last, "scan_20261116.html")])
    ran = []

    def run(auto=False):
        ran.append(pc.t)
        raise _Stop
    monkeypatch.setattr(SRV, "tech_run", run)
    with pytest.raises(_Stop):
        SRV._tech_auto_loop()
    assert D(2026, 11, 17, 20, 15) <= ran[0] <= D(2026, 11, 17, 20, 16)


# ---------------------------------------------------------------- 정한 시각을 기다리는 루프는 모두 벽시계로
WALL_LOOPS = ("_druck_auto_loop", "_exp_auto_loop", "_val_auto_loop", "_vocal_auto_loop", "_tech_auto_loop", "_ind_auto_loop",
              "_vc_auto_loop", "_watch_auto_loop", "_fear_auto_loop", "_swept_auto_loop", "_surge_auto_loop")


def test_wall_clock_loops_use_sleep_until():
    for name in WALL_LOOPS:
        src = inspect.getsource(getattr(SRV, name))
        assert "_sleep_until(" in src, name
        assert not re.search(r"time\.sleep\(\s*max\(", src), name


def test_no_long_single_sleep_left_in_server():
    with open(os.path.join(BASE, "서버.py"), "r", encoding="utf-8") as fh:
        src = fh.read()
    assert not re.search(r"time\.sleep\(\s*max\(\s*\d+\s*,", src)       # '정한 시각까지 한 번에' 는 절전만큼 늦는다 — _sleep_until 을 쓴다
