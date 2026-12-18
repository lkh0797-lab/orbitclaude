# -*- coding: utf-8 -*-
"""탑픽 실전 기록(도구/탑픽_백테스트.forward_step · main 배선, 2026-12-16) — tmp_path 폴더로만. 진짜 .cache/toppick 은 건드리지 않는다.
기록은 한 번 잘못 남기면 못 고친다: 그날 첫 기록만 · 같은 기준일 두 번 안 씀 · --asof · --codes · 다른 --out 은 안 씀을 본다."""
import os, sys, json, importlib.util as ilu
import pytest
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
_sp = ilu.spec_from_file_location("탑픽_백테스트_실전시험", os.path.join(BASE, "도구", "탑픽_백테스트.py"))
M = ilu.module_from_spec(_sp); _sp.loader.exec_module(M)

D1, D2, D3 = "20261216", "20261217", "20261218"      # 기준일(asof) — 어제 종가
W1, W2, W3 = "20261217", "20261218", "20261219"      # 쓴 날(today) — 밤 갱신은 다음 날 새벽


def _row(code, cand=False, risk_out=False, label="2026Q3", A=True, B=False, C1=True, C2=True, L=True, per=10.0, rank=None):
    r = {"code": code, "name": "회사" + code[-2:], "px": 1000.0, "per": per, "mcap": 5000, "tv": 30.0, "label": label, "known": "20261114",
         "A": A, "B": B, "C1": C1, "C2": C2, "L": L, "cand": cand}
    if cand:
        r.update(risk_out=risk_out, rank=rank, score=50.0, why=["실적 개선"], gap=40.0, pct=10.0, op_yoy=30.0, mcap_g=5.0, flags=[], first=None)
    return r


def _pick(code, rank, **kw):
    return _row(code, cand=True, rank=rank, **kw)


def _case(asof, today, rows, why=None):
    """(LT, rec) — LT 는 forward_step 이 읽고 쓰는 칸만."""
    rec = {"rows": {r["code"]: dict(r) for r in rows}, "why": dict(why or {})}
    LT = {"v": 3, "th": {"c1": 30.0}, "at": "%s-%s-%sT02:03:00" % (today[:4], today[4:6], today[6:]), "today": today, "asof": asof, "last_px": asof,
          "rows": [{"code": r["code"]} for r in rows if r.get("cand") and not r.get("risk_out")],
          "risky": [{"code": r["code"]} for r in rows if r.get("cand") and r.get("risk_out")]}
    return LT, rec


def test_first_record_written_once_and_never_overwritten(tmp_path):
    fd = str(tmp_path / "forward")
    LT, rec = _case(D1, W1, [_pick("000001", 1), _row("000002", C2=False), _row("000003", cand=True, risk_out=True)],
                    {"000009": {"label": None, "why": ["분기 자료 없음"]}})
    fw = M.forward_step(LT, rec, fd)
    assert fw == {"n": 1, "first": D1, "written": W1 + ".json", "skip": None, "prev_asof": None}
    assert LT["changes"] is None                                          # 견줄 앞 기록이 없다
    assert LT["rows"][0]["kind"] is None and LT["rows"][0]["since"] is None and "kind" not in LT["risky"][0]
    p = tmp_path / "forward" / (W1 + ".json")
    j = json.loads(p.read_text(encoding="utf-8"))
    assert (j["asof"], j["today"], j["first_asof"], j["prev_asof"], j["v"]) == (D1, W1, D1, None, 3)
    assert [r["code"] for r in j["rows"]] == ["000001", "000002", "000003"] and j["n"] == {"elig": 3, "cand": 2, "pick": 1}
    assert j["x"] == {"000009": {"label": None, "why": ["분기 자료 없음"]}}
    raw = p.read_bytes()
    # 같은 날 다시(낮에 '최신 후보 다시') — 판정이 바뀌어도 덮어쓰지 않는다
    LT2, rec2 = _case(D1, W1, [_pick("000001", 1), _pick("000002", 2)])
    fw2 = M.forward_step(LT2, rec2, fd)
    assert fw2["written"] is None and fw2["skip"] == "오늘 기록 있음" and fw2["n"] == 1 and fw2["first"] == D1
    assert p.read_bytes() == raw and os.listdir(fd) == [W1 + ".json"]      # 임시 파일도 남지 않는다


def test_skip_rules(tmp_path):
    fd = str(tmp_path / "forward")
    M.forward_step(*_case(D1, W1, [_pick("000001", 1)]), fd)
    # 이튿날 새벽인데 시세가 안 들어와 기준일이 그대로(주말 · 수집 실패) — 같은 기준일을 두 번 남기지 않는다
    fw = M.forward_step(*_case(D1, W2, [_pick("000001", 1)]), fd)
    assert fw["written"] is None and fw["skip"].startswith("같은 기준일 기록 있음") and fw["n"] == 1
    # 저녁에 그날 종가로 센 것(기준일 = 오늘) — 밤 갱신이 다음 날 남긴다
    fw = M.forward_step(*_case(D2, D2, [_pick("000001", 1)]), fd)
    assert fw["written"] is None and fw["skip"].startswith("기준일이 오늘")
    # --asof · --codes(시험 실행) — 견주기는 하되 남기지 않는다
    LT, rec = _case(D2, W2, [_pick("000002", 1)])
    fw = M.forward_step(LT, rec, fd, write=False)
    assert fw["written"] is None and fw["skip"].startswith("시험 실행") and LT["changes"]["prev_asof"] == D1
    assert [x["code"] for x in LT["changes"]["in"]] == ["000002"] and [x["code"] for x in LT["changes"]["out"]] == ["000001"]
    assert sorted(os.listdir(fd)) == [W1 + ".json"]


def test_changes_since_kind_and_reasons(tmp_path):
    fd = str(tmp_path / "forward")
    day1 = [_pick("000001", 1), _pick("000002", 2), _row("000003", C2=False), _row("000004", cand=True, risk_out=True),
            _row("000005", A=False, label="2026Q2"), _pick("000006", 3), _pick("000007", 4)]
    M.forward_step(*_case(D1, W1, day1, {"000008": {"label": "2026Q3", "why": ["거래 자료 없음"]}}), fd)
    day2 = [_pick("000001", 1), _row("000002", C2=False), _pick("000003", 2), _pick("000004", 3), _pick("000005", 4),
            _pick("000008", 5), _pick("000009", 6), _row("000010")]
    LT, rec = _case(D2, W2, day2, {"000006": {"label": "2026Q3", "why": ["이력 12분기 미만"]}})
    fw = M.forward_step(LT, rec, fd)
    ch = LT["changes"]
    assert fw["written"] == W2 + ".json" and fw["n"] == 2 and fw["first"] == D1 and fw["prev_asof"] == D1
    assert ch["prev_asof"] == D1 and ch["prev_file"] == W1 and ch["n_prev"] == 4 and ch["v_changed"] is False
    assert {x["code"]: (x["kind"], x["why"]) for x in ch["in"]} == {
        "000003": ("price", ["C2 넘음"]),            # 같은 분기 — 가격 관문을 새로 넘음
        "000004": ("price", ["공시 위험 풀림"]),
        "000005": ("new", ["새 보고서"]),
        "000008": ("price", ["새로 적격"]),          # 앞 기록엔 적격이 아니었다(같은 분기)
        "000009": ("new", ["앞 기록에 없음"])}
    assert [x["code"] for x in ch["in"]] == ["000003", "000004", "000005", "000008", "000009"]        # 지금 순위 순
    assert {x["code"]: x["why"] for x in ch["out"]} == {"000002": ["C2"], "000006": ["적격 아님", "이력 12분기 미만"],
                                                       "000007": ["유니버스에서 빠짐"]}
    k2 = {r["code"]: (r["kind"], r["since"]) for r in LT["rows"]}
    assert k2["000001"] == ("held", None)                              # 첫 기록부터 후보 — 시작을 모른다
    assert k2["000003"] == ("price", D2) and k2["000005"] == ("new", D2)
    j = json.loads((tmp_path / "forward" / (W2 + ".json")).read_text(encoding="utf-8"))
    assert j["prev_asof"] == D1 and j["first_asof"] == D1
    jr = {r["code"]: r for r in j["rows"]}
    assert (jr["000003"]["since"], jr["000003"]["kind"]) == (D2, "price") and "since" not in jr["000002"]
    # 사흘째 — 이어서 후보면 since 를 물려받는다. 새 보고서로 판정이 바뀌어 빠지면 까닭 앞에 '새 보고서'
    day3 = [_pick("000001", 1), _pick("000003", 2), _row("000004", A=False, label="2026Q4"), _pick("000005", 3),
            _pick("000008", 4), _pick("000009", 5)]
    LT3, rec3 = _case(D3, W3, day3)
    M.forward_step(LT3, rec3, fd)
    k3 = {r["code"]: (r["kind"], r["since"]) for r in LT3["rows"]}
    assert k3["000003"] == ("held", D2) and k3["000001"] == ("held", None)
    assert LT3["changes"]["in"] == [] and {x["code"]: x["why"] for x in LT3["changes"]["out"]} == {"000004": ["새 보고서", "실적(A 또는 B)"]}
    assert LT3["fwd"]["n"] == 3 and LT3["fwd"]["first"] == D1


def test_scan_ignores_conflict_copies_temp_and_broken(tmp_path):
    fd = tmp_path / "forward"
    fd.mkdir()
    (fd / "20261217 (1).json").write_text(json.dumps({"asof": "20261216", "rows": []}), encoding="utf-8")     # Drive 겹침 사본
    (fd / "20261217.json.123.tmp").write_text("{}", encoding="utf-8")
    (fd / "20261218.json").write_text("{broken", encoding="utf-8")
    (fd / "20261216.json").write_text(json.dumps({"asof": "20261215", "v": 2, "rows": [_pick("000001", 1)]}), encoding="utf-8")
    files = M.fwd_files(str(fd))
    assert [f for f, _ in files] == ["20261216", "20261218"]
    newest, prev = M.fwd_scan(files, "20261217")
    assert newest["asof"] == prev["asof"] == "20261215" and prev["_file"] == "20261216"
    LT, rec = _case("20261217", "20261219", [_pick("000001", 1)])
    M.forward_step(LT, rec, str(fd))
    assert LT["changes"]["v_changed"] is True and LT["fwd"]["written"] == "20261219.json"     # 규칙 판이 바뀐 뒤 — 견주되 적는다


def test_numbers_are_json_safe():
    assert M._r(float("nan")) is None and M._r(float("inf")) is None and M._r(None) is None and M._r("x") is None
    assert M._r(1.26, 1) == 1.3 and M._r(5.6, 0) == 6 and isinstance(M._r(5.6, 0), int)


def test_write_failure_is_reported_not_raised(tmp_path, monkeypatch):
    with pytest.raises(ValueError):                                    # NaN 은 쓰지 않는다 — 임시 파일도 지운다
        M.fwd_write(str(tmp_path / "f2"), W1, {"x": float("nan")})
    assert os.listdir(tmp_path / "f2") == []

    def boom(*a, **k):
        raise PermissionError("드라이브가 잡고 있음")
    monkeypatch.setattr(M, "fwd_write", boom)
    LT, rec = _case(D1, W1, [_pick("000001", 1)])
    fw = M.forward_step(LT, rec, str(tmp_path / "forward"))
    assert fw["written"] is None and fw["skip"].startswith("쓰기 실패") and fw["n"] == 0


# ---------------------------------------------------------------- main 배선 — 재료는 모두 가짜, 기본 --out 은 tmp 로 바꿔 둔다
class _P:
    ks = {}

    def last_date(self, c):
        return None

    def codes(self):
        return []


class _TV:
    pre = {}


def _main(monkeypatch, tmp_path, argv):
    real = tmp_path / "real"                                           # 기본 --out 자리(진짜 .cache/toppick 이 아니다)
    monkeypatch.setattr(M, "OUT", str(real))
    monkeypatch.setattr(M, "FWD_DIR", str(real / "forward"))
    for name, f in {"load_universe": lambda: ({}, None), "load_index": lambda: {}, "load_corp_map": lambda: {}, "load_ksic": lambda m: {},
                    "load_disclosures": lambda codes: ({}, {}), "load_series": lambda *a, **k: ({}, 0, {}, []), "load_risk": lambda: ({}, None),
                    "load_prices": lambda codes: _P(), "load_turnover": lambda *a: (_TV(), {}), "load_sectors": lambda: ({}, None)}.items():
        monkeypatch.setattr(M, name, f)

    def fake_latest(*a, rec=None, asof=None, **k):
        if rec is not None:
            rec["rows"]["000001"] = _pick("000001", 1)
        return {"v": 3, "th": {}, "at": "2026-12-17T02:03:00", "today": W1, "asof": asof or D1, "last_px": D1, "n_univ": 1,
                "counts": {"elig": 1}, "rows": [], "near": [], "ref": [], "risky": []}
    monkeypatch.setattr(M, "latest", fake_latest)
    monkeypatch.setattr(sys, "argv", ["탑픽_백테스트.py", "--latest"] + argv)
    M.main()
    return real


def test_main_scratch_out_never_touches_forward(monkeypatch, tmp_path):
    out = tmp_path / "scratch"
    real = _main(monkeypatch, tmp_path, ["--out", str(out)])
    lt = json.loads((out / "latest.json").read_text(encoding="utf-8"))
    assert "fwd" not in lt and "changes" not in lt and not (real / "forward").exists()


def test_main_default_out_writes_and_asof_codes_do_not(monkeypatch, tmp_path):
    real = _main(monkeypatch, tmp_path, [])
    lt = json.loads((real / "latest.json").read_text(encoding="utf-8"))
    assert lt["fwd"]["written"] == W1 + ".json" and lt["changes"] is None and os.listdir(real / "forward") == [W1 + ".json"]
    os.remove(real / "forward" / (W1 + ".json"))                      # 오늘 기록이 없는 자리에서 — 그래도 안 쓴다
    for extra in (["--asof", D1], ["--codes", "000001"]):
        _main(monkeypatch, tmp_path, extra)
        lt = json.loads((real / "latest.json").read_text(encoding="utf-8"))
        assert lt["fwd"]["written"] is None and lt["fwd"]["skip"].startswith("시험 실행") and os.listdir(real / "forward") == []


def test_main_forward_flag_and_failure_keep_latest(monkeypatch, tmp_path):
    out, fd = tmp_path / "scratch", tmp_path / "fwd"
    _main(monkeypatch, tmp_path, ["--out", str(out), "--forward", str(fd)])
    assert os.listdir(fd) == [W1 + ".json"]

    def boom(*a, **k):
        raise RuntimeError("깨짐")
    monkeypatch.setattr(M, "forward_step", boom)
    _main(monkeypatch, tmp_path, ["--out", str(out), "--forward", str(fd)])
    lt = json.loads((out / "latest.json").read_text(encoding="utf-8"))
    assert lt["fwd"]["skip"].startswith("실전 기록 실패") and lt["asof"] == D1                # 기록이 깨져도 최신 후보는 남는다
