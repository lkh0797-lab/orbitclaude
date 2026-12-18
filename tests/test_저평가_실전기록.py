# -*- coding: utf-8 -*-
"""저평가 실전 기록(.cache/value/forward/YYYYMMDD.json) — 그날 첫 기록만 남는다(2026-12-16, 서버._val_forward_write).
서버를 띄우지 않고 모듈만 읽는다. 쓰는 곳은 tmp_path 뿐(실제 캐시 · 차트 발굴 폴더는 건드리지 않는다)."""
import os, sys, json, tempfile, importlib.util as ilu
import pytest

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
_sp = ilu.spec_from_file_location("서버_저평가기록_시험", os.path.join(BASE, "서버.py"))
SRV = ilu.module_from_spec(_sp); _sp.loader.exec_module(SRV)

DAY = "20261217"
KEYS = {"code", "name", "tier", "score", "price", "price_d", "per", "per_pct", "comp", "dd", "lab", "risk"}


def _bytes(p):
    with open(p, "rb") as fh:
        return fh.read()


def test_first_record_of_the_day_is_kept(tmp_path):
    fd = str(tmp_path / "forward")
    assert SRV._val_forward_write(fd, DAY, {"at": 1.0, "rows": [{"code": "000010", "price": 1000}]}) is True
    p = os.path.join(fd, DAY + ".json")
    first, mt = _bytes(p), os.path.getmtime(p)
    assert json.loads(first.decode("utf-8"))["rows"] == [{"code": "000010", "price": 1000}]
    assert SRV._val_forward_write(fd, DAY, {"at": 2.0, "rows": [{"code": "000010", "price": 1100}]}) is False
    assert _bytes(p) == first and os.path.getmtime(p) == mt          # 두 번째는 한 글자도 안 바꾼다
    assert os.listdir(fd) == [DAY + ".json"]                          # 임시 파일이 남지 않는다
    assert SRV._val_forward_write(fd, "20261218", {"at": 3.0, "rows": []}) is True      # 다음 날은 새 파일


@pytest.mark.skipif(os.name != "nt", reason="있는 파일을 덮지 않는 os.rename 은 윈도 규칙")
def test_writer_that_lands_first_wins(tmp_path, monkeypatch):
    """있는지 본 뒤 · 이름을 바꾸기 전에 다른 쪽(다른 PC · 다른 스레드)이 먼저 쓰면 먼저 쓴 기록이 남는다."""
    fd = str(tmp_path / "forward")
    p = os.path.join(fd, DAY + ".json")
    real = tempfile.mkstemp

    def racing(*a, **k):
        out = real(*a, **k)
        with open(p, "w", encoding="utf-8") as fh:
            fh.write('{"at": "먼저 쓴 쪽", "rows": []}')
        return out

    monkeypatch.setattr(tempfile, "mkstemp", racing)
    assert SRV._val_forward_write(fd, DAY, {"at": "나중 쪽", "rows": []}) is False
    assert json.loads(_bytes(p).decode("utf-8"))["at"] == "먼저 쓴 쪽"
    assert os.listdir(fd) == [DAY + ".json"]


def test_failed_write_leaves_nothing_and_the_day_stays_open(tmp_path):
    fd = str(tmp_path / "forward")
    with pytest.raises(TypeError):
        SRV._val_forward_write(fd, DAY, {"at": 1.0, "rows": [{"bad": object()}]})
    assert os.listdir(fd) == []                                       # 반쯤 쓴 파일 · 임시 파일 없음
    assert SRV._val_forward_write(fd, DAY, {"at": 2.0, "rows": []}) is True


def test_scorer_reads_only_the_record(tmp_path):
    if SRV.SCR is None:
        pytest.skip("서버가 기록채점.py 를 읽지 못함")
    fd = tmp_path / "forward"
    SRV._val_forward_write(str(fd), DAY, {"at": 1.0, "rows": [{"code": "000010", "price_d": "20261216"}]})
    (fd / (DAY + ".k3j9x2ab.tmp")).write_text('{"rows": [{"code": "X", "price_d": "20261217"}]}', encoding="utf-8")    # 꺼져서 남은 임시 파일
    (fd / (DAY + " (1).json")).write_text('{"rows": [{"code": "Y", "price_d": "20261217"}]}', encoding="utf-8")        # 드라이브 충돌 사본
    snaps = SRV.SCR.load_forward(str(fd))
    assert [s["file"] for s in snaps] == [DAY + ".json"] and snaps[0]["data_date"] == "20261216"


@pytest.fixture
def run_value(monkeypatch, tmp_path):
    """_run_value 를 가짜 재료로 — 한 종목, 부를 때마다 주어진 값의 행을 낸다."""
    row = {}
    monkeypatch.setattr(SRV, "VAL_DIR", str(tmp_path))
    monkeypatch.setattr(SRV, "VAL", {"running": True, "done": 0, "total": 0, "phase": "", "at": 0, "rows": [], "n_fell": 0, "n_univ": 0})
    monkeypatch.setattr(SRV, "INDEX", {"companies": [{"code": "000010", "name": "가짜"}], "built": 1})
    monkeypatch.setattr(SRV, "_val_one", lambda c: dict(row))
    monkeypatch.setattr(SRV, "_val_score_spec", lambda: None)
    monkeypatch.setattr(SRV, "_universe_info", lambda: ({}, None))
    monkeypatch.setattr(SRV, "sector_map", lambda: {"stocks": {}})
    monkeypatch.setattr(SRV, "_val_apply_risk", lambda rows: rows)
    monkeypatch.setattr(SRV, "_val_export_tech", lambda rows=None: None)      # 차트 발굴 폴더에 쓰지 않게

    def go(**kw):
        row.clear()
        row.update({"code": "000010", "name": "가짜", "cand": True, "per": 5.0, "per_pct": 10.0, "comp": -30.0,
                    "dd": -20.0, "px_yoy": -10.0, "lab": "2026Q3"}, **kw)
        SRV._run_value()
        return SRV.VAL
    return go


def test_rerun_same_day_updates_screen_but_keeps_first_record(run_value, tmp_path, capsys):
    day = SRV.dt.date.today().strftime("%Y%m%d")
    v = run_value(price=1000, price_d="20261216")                     # 아침 06:30 — 전날 종가
    assert v["phase"] == "" and v["rows"][0]["price"] == 1000
    p = tmp_path / "forward" / (day + ".json")
    morning = p.read_bytes()
    rec = json.loads(morning.decode("utf-8"))
    assert set(rec) == {"at", "score_spec", "rows"} and set(rec["rows"][0]) == KEYS and rec["rows"][0]["price"] == 1000
    v = run_value(price=1100, price_d=day)                            # 같은 날 저녁 '다시 계산' — 그날 종가
    assert v["phase"] == "" and v["rows"][0]["price"] == 1100
    assert json.loads((tmp_path / "_result.json").read_text(encoding="utf-8"))["rows"][0]["price"] == 1100   # 화면 결과는 새 값
    assert p.read_bytes() == morning                                  # 실전 기록은 아침 것 그대로
    out = capsys.readouterr().out
    assert "그대로 둔다" in out and "실전 기록 실패" not in out
    assert os.listdir(tmp_path / "forward") == [day + ".json"]
