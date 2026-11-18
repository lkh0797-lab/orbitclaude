# -*- coding: utf-8 -*-
"""공포 백테스트 지배 비율(지배주주 자본 ÷ 자본총계) — 풍경 캐시 연말 줄은 year 만 있고 end 가 없다.
연말 줄은 기말 = 그해 12-31, 최근 분기 줄은 자기 end — 둘 다 기말 + CTRL_LAG 일 뒤부터 안 것으로. 못 쓰는 해는 None(그날부터 자본총계 그대로),
별도(OFS) 원장 분기의 자본총계엔 비율을 곱하지 않는다.
2026-11-19 버그: end 가 없는 연말 줄을 버려 20260630 + 100일(2026-10-08) 전에는 모든 날 PBR 을 자본총계로 쟀다."""
import os
import json
import importlib.util as ilu

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_tp = ilu.spec_from_file_location("공포_백테스트_지배_시험", os.path.join(BASE, "도구", "공포_백테스트.py"))
TOOL = ilu.module_from_spec(_tp)
_tp.loader.exec_module(TOOL)

# 풍경 캐시 모양 그대로 — 연말 줄(year 만) 둘 + 최근 분기 줄(end · q) 하나
ROWS = [{"year": 2024, "eq": 100.0, "eq_ctrl": 80.0},
        {"year": 2025, "eq": 200.0, "eq_ctrl": 180.0},
        {"year": 2026, "ttm": "2026.2Q", "q": 2, "end": "20260630", "eq": 300.0, "eq_ctrl": 210.0}]


def _known(end):
    return TOOL.T.shift(end, TOOL.CTRL_LAG)


def _before(d):
    return TOOL.T.shift(d, -1)


def _ctx(rows, code="X", ofs=()):
    """Ctx.__init__ 은 캐시 수백 개를 읽는다 — 지배 비율 · 별도 분기만 채운 빈 Ctx(배선은 test_init_* 가 본다)."""
    C = TOOL.Ctx.__new__(TOOL.Ctx)
    xs = TOOL.ctrl_points(rows)
    C.ctrl = {code: xs} if xs else {}
    C.ofs = {code: set(ofs)}
    return C


def test_annual_row_ratio_used_before_quarter_row_is_known():
    C = _ctx(ROWS)
    k24, k25, kq = _known("20241231"), _known("20251231"), _known("20260630")
    assert kq == "20261008"                                                   # 버그 때 처음 비율을 알던 날
    assert C.ctrl_ratio("X", _before(k24)) is None                            # 2024 연말 줄도 아직 모른다
    assert C.ctrl_ratio("X", k24) == 0.8
    assert C.ctrl_ratio("X", _before(k25)) == 0.8
    assert C.ctrl_ratio("X", k25) == 0.9                                      # 2025 연말 줄
    assert C.ctrl_ratio("X", "20260630") == 0.9                               # 분기 기말 당일 — 분기 줄은 아직 모른다
    assert C.ctrl_ratio("X", _before(kq)) == 0.9
    assert C.ctrl_ratio("X", kq) == 0.7                                       # 분기 줄을 안 뒤
    assert C.ctrl_ratio("Y", kq) is None                                      # 풍경이 없는 회사 — 자본총계 그대로


def test_unusable_year_resets_ratio_instead_of_carrying_old_one():
    rows = [{"year": 2019, "eq": 100.0, "eq_ctrl": 83.0},
            {"year": 2020, "eq": 100.0, "eq_ctrl": 120.0},                    # 지배 > 자본총계 × 1.05(비지배 음수) — 못 쓴다
            {"year": 2021, "eq": -5.0, "eq_ctrl": -4.0},                      # 자본잠식
            {"year": 2022, "eq": 100.0, "eq_ctrl": -3.0},                     # 지배 ≤ 0
            {"year": 2023, "eq": 100.0, "eq_ctrl": None},                     # 빈 값
            {"year": 2024, "eq": 100.0, "eq_ctrl": 60.0}]
    C = _ctx(rows)
    assert C.ctrl_ratio("X", _known("20191231")) == 0.83
    for y in (2020, 2021, 2022, 2023):                                        # 2019 의 0.83 을 끌고 가지 않는다
        assert C.ctrl_ratio("X", _known("%d1231" % y)) is None
        assert C.ctrl_ratio("X", _before(_known("%d1231" % (y + 1)))) is None
    assert C.ctrl_ratio("X", _known("20241231")) == 0.6


def test_ctrl_points_cap_bound_and_odd_rows():
    pts = TOOL.ctrl_points([{"year": 2024, "eq": 100.0, "eq_ctrl": 104.0},   # 반올림 차이(≤ × 1.05) — 1 로 자른다
                            {"year": 2025, "eq": 100.0, "eq_ctrl": 106.0},   # × 1.05 넘음 — None
                            {"eq": 100.0, "eq_ctrl": 90.0},                  # year · end 둘 다 없음 — 뺀다
                            {"year": 2023.0, "eq": 100.0, "eq_ctrl": 90.0},  # 날짜가 안 되는 year — 뺀다(실행은 계속)
                            {"year": "abcd", "eq": 100.0, "eq_ctrl": 90.0},
                            {"year": "2022", "eq": 100.0, "eq_ctrl": 50.0}]) # 글자 year 도 된다
    assert pts == [(_known("20221231"), 0.5), (_known("20241231"), 1.0), (_known("20251231"), None)]
    assert TOOL.ctrl_points(None) == [] and TOOL.ctrl_points([]) == []


def test_same_period_end_quarter_row_wins_whatever_the_order():
    a = {"year": 2025, "eq": 200.0, "eq_ctrl": 180.0}
    q = {"year": 2025, "ttm": "2025.4Q", "q": 4, "end": "20251231", "eq": 200.0, "eq_ctrl": 170.0}
    for rows in ([a, q], [q, a]):                                             # 분기 줄이 앞에 와도 — 정렬이 분기 줄을 뒤로 보낸다
        assert TOOL.ctrl_points(rows) == [(_known("20251231"), 0.85)]


def test_ofs_quarter_equity_gets_no_ratio():
    C = _ctx(ROWS, ofs=(8099,))                                               # 별도 원장 분기 — 비지배가 없어 비율을 곱하지 않는다
    d = _known("20251231")
    assert C.ctrl_ratio("X", d, 8099) is None
    assert C.ctrl_ratio("X", d, 8100) == 0.9 and C.ctrl_ratio("X", d) == 0.9


def test_load_ctrl_reads_landscape_files(monkeypatch, tmp_path):
    land = tmp_path / "landscape"
    land.mkdir()
    (land / "X.json").write_text(json.dumps({"rows": ROWS}), encoding="utf-8")
    (land / "Z.json").write_text(json.dumps({"rows": [{"year": 2025, "eq": -1.0, "eq_ctrl": 1.0}]}), encoding="utf-8")   # 쓸 비율 없음
    monkeypatch.setattr(TOOL, "CACHE", str(tmp_path))
    got = TOOL.load_ctrl(["X", "Z", "W"])                                     # W = 풍경 파일 없음
    assert list(got) == ["X"] and got["X"] == TOOL.ctrl_points(ROWS)


def test_init_wires_landscape_ratio_and_ofs_quarters(monkeypatch, tmp_path):
    """Ctx.__init__ 배선 — 원래 버그가 있던 곳. 무거운 캐시 읽기는 막고 풍경 · druck 만 임시 폴더에서."""
    (tmp_path / "druck").mkdir()
    (tmp_path / "druck" / "X.json").write_text("{}", encoding="utf-8")
    (tmp_path / "landscape").mkdir()
    (tmp_path / "landscape" / "X.json").write_text(json.dumps({"rows": ROWS}), encoding="utf-8")
    pts = [{"n": 8099, "fs": "OFS"}, {"n": 8100, "fs": "CFS"}, {"n": 8101, "fs": None}]

    class FakeDruck:
        @staticmethod
        def read_cache(p):
            return {"basis": "매출", "points": pts}

    def no_load(*a, **k):
        raise RuntimeError("업종코드 없음 — 시험")

    monkeypatch.setattr(TOOL, "CACHE", str(tmp_path))
    monkeypatch.setattr(TOOL, "DRK", FakeDruck)
    monkeypatch.setattr(TOOL, "_load", no_load)
    monkeypatch.setattr(TOOL, "load_names", lambda: {})
    monkeypatch.setattr(TOOL, "load_sectors", lambda: {})
    monkeypatch.setattr(TOOL, "load_price_dict", lambda codes: {})
    monkeypatch.setattr(TOOL.T, "series_of", lambda d, *a, **k: [{"n": 8100}])
    C = TOOL.Ctx(["X"])
    assert C.ctrl == {"X": TOOL.ctrl_points(ROWS)} and C.ofs == {"X": {8099}}
    assert C.ctrl_ratio("X", "20260630") == 0.9                               # 분기 줄을 알기 전 — 2025 연말 비율
