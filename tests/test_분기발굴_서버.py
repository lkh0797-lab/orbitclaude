# -*- coding: utf-8 -*-
"""서버 분기 발굴 배선(2026-12-18) — 판 서빙(pipes 빼고) · 밤 갱신 판정 · 실행 잠금 · 조회 전용 · 자식 프로세스 · 카드(캐시만) · 경로.
서버를 띄우지 않고 모듈만 읽는다. 쓰기는 tmp_path 에만."""
import os, sys, json, time, importlib.util as ilu
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
_sp = ilu.spec_from_file_location("서버_분기발굴_시험", os.path.join(BASE, "서버.py"))
SRV = ilu.module_from_spec(_sp); _sp.loader.exec_module(SRV)


_REAL_MINE = SRV._qdisc_mine


def _dir(mp, tmp_path):
    mp.setattr(SRV, "_qdisc_mine", lambda: {})          # 개인 장부 · 매매 일지(실제 파일)를 읽지 않는다
    mp.setattr(SRV, "QDISC_DIR", str(tmp_path))
    mp.setattr(SRV, "_INDF", {})
    mp.setattr(SRV, "QDISC", {"running": None, "mode": None, "at": None, "rc": None, "py": None, "secs": None, "error": None})
    mp.setattr(SRV, "READONLY", False)


def _latest():
    row = {"code": "000001", "name": "가나", "lab": "2026Q3", "date": "20261114", "pos": ["P1"], "neg": [], "idea": True}
    return {"asof": "20261217", "ideas": [row], "excluded": [], "warns": [],
            "pipes": {"000001": [{"lab": "2026Q3", "filed": "20261114", "blog_yoy": 40.0}]}}


def test_view_empty_then_reads_files_without_pipes(monkeypatch, tmp_path):
    _dir(monkeypatch, tmp_path)
    v = SRV.qdisc_view()
    assert v["latest"] is None and v["bt"] is None and v["files"] == {"latest": None, "bt": None} and v["run"]["running"] is None
    (tmp_path / "latest.json").write_text(json.dumps(_latest()), encoding="utf-8")
    (tmp_path / "bt.json").write_text(json.dumps({"H1": {"diff": 5.2}}), encoding="utf-8")
    v = SRV.qdisc_view()
    assert v["latest"]["asof"] == "20261217" and "pipes" not in v["latest"] and v["bt"]["H1"]["diff"] == 5.2 and v["files"]["latest"]
    assert "pipes" in SRV._ind_file("qdisc_latest", str(tmp_path / "latest.json"))       # 캐시된 원본은 그대로(카드가 읽는다)
    # 판을 바꾸면 다시 읽는다(mtime)
    d = _latest(); d["asof"] = "20261218"
    (tmp_path / "latest.json").write_text(json.dumps(d), encoding="utf-8")
    os.utime(tmp_path / "latest.json", (time.time() + 5, time.time() + 5))
    assert SRV.qdisc_view()["latest"]["asof"] == "20261218"


def test_nightly_full_when_bt_missing_or_old(monkeypatch, tmp_path):
    _dir(monkeypatch, tmp_path)
    calls = []
    monkeypatch.setattr(SRV, "_qdisc_run", lambda mode="latest": calls.append(mode) or True)
    SRV._qdisc_nightly()
    (tmp_path / "bt.json").write_text("{}", encoding="utf-8")
    SRV._qdisc_nightly()
    old = time.time() - SRV.QDISC_BT_MAX_AGE - 10
    os.utime(tmp_path / "bt.json", (old, old))
    SRV._qdisc_nightly()
    assert calls == ["full", "latest", "full"]


def test_run_args_fallback_and_lock(monkeypatch, tmp_path):
    _dir(monkeypatch, tmp_path)
    monkeypatch.setattr(SRV, "BT_PY", "py -3.13")
    seen = []

    class P:
        def __init__(self, rc):
            self.returncode = rc
    monkeypatch.setattr(SRV.subprocess, "run", lambda cmd, **kw: seen.append(cmd) or P(103 if cmd[0] == "py" else 0))
    assert SRV._qdisc_run("latest") is True
    assert len(seen) == 2 and seen[1][0] == sys.executable and seen[1][-1].endswith("분기발굴.py") and "-X" in seen[1]   # 판만 — 플래그 없음
    assert SRV.QDISC["rc"] == 0 and SRV.QDISC["running"] is None and SRV.QDISC["mode"] == "latest"
    assert os.path.exists(tmp_path / "run.log")
    assert SRV._qdisc_run("full") is True and seen[-1][-1] == "--full" and seen[-1][-2].endswith("분기발굴.py")
    assert SRV.QDISC["mode"] == "full"
    assert SRV._qdisc_run("아무거나") is True and seen[-1][-1].endswith("분기발굴.py")   # 모르는 mode 는 판만
    SRV.QDISC["running"] = "full"
    assert SRV.qdisc_kick("latest") is False and SRV._qdisc_run("latest") is False
    assert SRV.QDISC["mode"] == "latest"                      # 거절된 실행은 mode 를 바꾸지 않는다


def test_kick_starts_thread_but_not_in_readonly(monkeypatch, tmp_path):
    _dir(monkeypatch, tmp_path)
    started = []
    monkeypatch.setattr(SRV.threading, "Thread", lambda target, args=(), daemon=None: type("T", (), {"start": lambda self: started.append(args)})())
    assert SRV.qdisc_kick("full") is True and started == [("full",)]
    monkeypatch.setattr(SRV, "READONLY", True)
    assert SRV.qdisc_kick("latest") is False and len(started) == 1


def test_card_reads_caches_only(monkeypatch, tmp_path):
    _dir(monkeypatch, tmp_path)
    (tmp_path / "latest.json").write_text(json.dumps(_latest()), encoding="utf-8")
    ordd = tmp_path / "수주공시"; ordd.mkdir()
    (ordd / "000001.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(SRV, "ORD_DIR", str(ordd))
    monkeypatch.setattr(SRV, "company_by_code", lambda code: {"code": code, "name": "가나", "reports": []} if code == "000001" else None)
    nets = []

    def fake_ord(c, budget=0, net=True):
        nets.append((budget, net))
        return [{"date": "20260929", "kind": "체결", "sub": False, "amount": 9, "read": True, "rcept": "a"},       # 분기 말 전 — 뺀다
                {"date": "20261020", "kind": "체결", "sub": False, "amount": 100, "read": True, "party": "갑", "rcept": "b"},
                {"date": "20261105", "kind": "체결", "sub": True, "amount": 50, "read": True, "rcept": "c"},        # 자회사 — 뺀다
                {"date": "20261201", "kind": "해지", "sub": False, "amount": None, "read": True, "rcept": "d"},     # 해지 — 뺀다
                {"date": "20261210", "kind": "체결", "sub": False, "amount": None, "read": False, "rcept": "e"}]
    monkeypatch.setattr(SRV, "_ord_series", fake_ord)
    monkeypatch.setattr(SRV, "_vcmap_vc_years", lambda code: {
        "2025": {"label": "2025 사업보고서", "customers": [{"name": "A사", "pct": 12.0, "kind": "named"}, {"name": "B사", "pct": 40.0, "kind": "named"},
                                                     {"name": "가려짐", "kind": "hidden"}],
                 "materials": [{"item": "강판", "pct": 30.0, "suppliers": [{"name": "포스코"}, {"name": "포스코"}]}, {"item": "도료", "suppliers": [{"name": "KCC"}]}]},
        "2026-09": {"partial": True, "customers": [{"name": "C사", "pct": 99.0, "kind": "named"}]}})
    d = SRV.qdisc_card("000001")
    assert nets == [(0, False)]                                               # 네트워크 없이 · 원문 새로 안 읽음
    assert d["where"] == "ideas" and d["lab"] == "2026Q3" and d["pipe"][0]["blog_yoy"] == 40.0
    o = d["orders"]
    assert o["have"] is True and o["after"] == "20260930" and [x["rcept"] for x in o["items"]] == ["e", "b"]
    assert o["n"] == 2 and o["amount"] == 100 and o["unread"] == 1
    v = d["vc"]
    assert v["year"] == "2025" and [x["name"] for x in v["customers"]] == ["B사", "A사"]
    assert [x["name"] for x in v["suppliers"]] == ["포스코", "KCC"] and v["n_suppliers"] == 2
    assert SRV.qdisc_card("999999") is None and SRV.qdisc_card("") is None


def test_card_without_board_or_order_list(monkeypatch, tmp_path):
    _dir(monkeypatch, tmp_path)
    monkeypatch.setattr(SRV, "ORD_DIR", str(tmp_path / "없음"))
    monkeypatch.setattr(SRV, "company_by_code", lambda code: {"code": code, "name": "가나", "reports": []})
    monkeypatch.setattr(SRV, "_ord_series", lambda *a, **k: (_ for _ in ()).throw(AssertionError("목록 캐시가 없으면 안 부른다")))
    monkeypatch.setattr(SRV, "_vcmap_vc_years", lambda code: {})
    d = SRV.qdisc_card("000001")
    assert d["row"] is None and d["pipe"] == [] and d["orders"] == {"have": False, "after": None, "n": 0, "amount": None, "unread": 0, "items": []}
    assert d["vc"]["year"] is None and d["vc"]["customers"] == []


def _handler(path, **hdr):
    from http.client import HTTPMessage
    import types
    h = object.__new__(SRV.Handler)
    m = HTTPMessage()
    m["Host"] = "127.0.0.1:8770"
    for k, v in hdr.items():
        m[k.replace("_", "-")] = v
    h.path, h.headers = path, m
    h.server = types.SimpleNamespace(server_address=("127.0.0.1", 8770))
    sent = []
    h._send = lambda code, body, ctype=None: sent.append((code, body))
    return h, sent


SAME = {"sec_fetch_site": "same-origin", "referer": "http://127.0.0.1:8770/"}


def test_routes_and_readonly(monkeypatch, tmp_path):
    _dir(monkeypatch, tmp_path)
    kicks = []
    monkeypatch.setattr(SRV, "qdisc_kick", lambda mode="latest": kicks.append(mode) or True)
    monkeypatch.setattr(SRV, "qdisc_card", lambda code: {"code": code} if code == "000001" else None)
    h, sent = _handler("/api/qdisc", **SAME)
    h.do_GET()
    assert sent[-1][0] == 200 and "run" in sent[-1][1] and kicks == []
    h, sent = _handler("/api/qdisc?run=full", **SAME)
    h.do_GET()
    assert sent[-1][0] == 200 and kicks == ["full"]
    h, sent = _handler("/api/qdisc?run=latest", sec_fetch_site="cross-site")      # 다른 사이트에서 온 요청 — 계산을 띄우지 않는다
    h.do_GET()
    assert sent[-1][0] == 403 and kicks == ["full"]
    h, sent = _handler("/api/qdisc?run=아무거나", **SAME)
    h.do_GET()
    assert sent[-1][0] == 200 and kicks == ["full"]
    h, sent = _handler("/api/qdisc/card?code=000001")
    h.do_GET()
    assert sent[-1] == (200, {"code": "000001"})
    h, sent = _handler("/api/qdisc/card?code=999999")
    h.do_GET()
    assert sent[-1][0] == 404
    monkeypatch.setattr(SRV, "READONLY", True)                                   # 조회 전용 — run 은 403, 판 · 카드는 읽힌다
    h, sent = _handler("/api/qdisc?run=latest", **SAME)
    h.do_GET()
    assert sent[-1][0] == 403 and sent[-1][1].get("readonly") is True and kicks == ["full"]
    h, sent = _handler("/api/qdisc", **SAME)
    h.do_GET()
    assert sent[-1][0] == 200
    h, sent = _handler("/api/qdisc/card?code=000001", **SAME)
    h.do_GET()
    assert sent[-1][0] == 200


def test_watch_facts_read_qdisc_facts_file(monkeypatch, tmp_path):
    _dir(monkeypatch, tmp_path)
    assert SRV._watch_qdisc("000001") == {}                                     # 파일 없음 — 사실 없음(auto 넣기가 그 가설을 뺀다)
    (tmp_path / "facts.json").write_text(json.dumps({"v": 1, "asof": "20261217", "rows": {"000001": {
        "lab": "2026Q3", "date": "20261114", "ni_yoy": 10.0, "px_yoy": 50.0, "ni_px": -40.0, "per_pct": 72.0, "pos": ["P1"], "neg": ["N2", "N3"]}}}),
        encoding="utf-8")
    f = SRV._watch_qdisc("000001", "20261114000999")
    assert f["ni_px"]["v"] == -40.0 and f["ni_px"]["ok"] and f["qd_per_pct"]["v"] == 72.0 and f["ni_px"]["ver"] == "q1"
    assert not SRV._watch_qdisc("000001", "20270214000001")["ni_px"]["ok"]       # 새 보고서가 나왔는데 판은 옛것 — 판정 보류
    assert SRV._watch_qdisc("999999") == {}


def test_mine_marks_watch_and_hold_without_prices(monkeypatch, tmp_path):
    _dir(monkeypatch, tmp_path)

    class FW:
        def default_path(self):
            return "w"

        def load(self, p):
            return {"entries": [{"code": "000001", "why": "분기 발굴 2026Q3 — P1", "closed": None},
                                {"code": "000002", "src": {"tab": "qdisc"}, "closed": None},
                                {"code": "000003", "why": "다른 까닭", "closed": None},
                                {"code": "000004", "closed": {"date": "x"}}]}

    seen = []

    class FT:
        def default_path(self):
            return "t"

        def load(self, p):
            return {"trades": [1]}

        def book(self, trades, price_of, bench):
            seen.append(price_of("000005"))
            return {"open": [{"code": "000005"}, {"code": "000003"}]}
    monkeypatch.setattr(SRV, "_qdisc_mine", _REAL_MINE)
    monkeypatch.setattr(SRV, "WATCH", FW())
    monkeypatch.setattr(SRV, "TRD", FT())
    m = SRV._qdisc_mine()
    assert m == {"000001": {"watch": True, "wq": True}, "000002": {"watch": True, "wq": True},
                 "000003": {"watch": True, "hold": True}, "000005": {"hold": True}}
    assert seen == [(None, None)]                                                # 가격을 부르지 않는다
    assert SRV.qdisc_view()["mine"] == {} and SRV.qdisc_view(mine=True)["mine"] == m
    monkeypatch.setattr(SRV, "READONLY", True)
    assert SRV._qdisc_mine() == {}


def test_view_route_gives_mine_only_to_local_host(monkeypatch, tmp_path):
    _dir(monkeypatch, tmp_path)
    monkeypatch.setattr(SRV, "_qdisc_mine", lambda: {"000001": {"watch": True}})
    h, sent = _handler("/api/qdisc", **SAME)
    h.do_GET()
    assert sent[-1][1]["mine"] == {"000001": {"watch": True}}
    h, sent = _handler("/api/qdisc", **SAME)
    h.headers.replace_header("Host", "evil.example:8770")                      # 다른 이름으로 돌아온 요청 — 개인 표시는 빈다
    h.do_GET()
    assert sent[-1][0] == 200 and sent[-1][1]["mine"] == {}


def test_score_reads_qdisc_forward(monkeypatch, tmp_path):
    _dir(monkeypatch, tmp_path)
    fwd = tmp_path / "forward"
    fwd.mkdir()
    f = fwd / "20261218.json"
    f.write_text("{}", encoding="utf-8")
    os.utime(f, (1.9e9, 1.9e9))
    monkeypatch.setattr(SRV, "SCORE_FWD", str(tmp_path / "저평가_없음"))
    monkeypatch.setattr(SRV, "TOPPICK_DIR", str(tmp_path / "탑픽_없음"))
    monkeypatch.setattr(SRV, "_score_journal_path", lambda: str(tmp_path / "일지_없음.csv"))
    assert SRV._score_qdisc_dir() == str(fwd) and SRV._score_inputs_mtime() == 1.9e9
    real = SRV.os.listdir
    monkeypatch.setattr(SRV.os, "listdir", lambda d: (_ for _ in ()).throw(FileNotFoundError(d)) if "forward" in str(d) else real(d))
    assert SRV._score_inputs_mtime() == 0.0                                      # 있다던 폴더를 못 읽어도 채점은 멈추지 않는다
    monkeypatch.setattr(SRV.os, "listdir", real)
    seen = {}

    class FakeSCR:
        SCHEMA = 7

        def run(self, fwd_dir, jp, load, univ, today=None, toppick_dir=None, qdisc_dir=None):
            seen.update(qd=qdisc_dir)
            return {"schema": 7}

        def load_journal(self, p):
            return []
    monkeypatch.setattr(SRV, "SCR", FakeSCR())
    monkeypatch.setattr(SRV, "FIN", None)
    monkeypatch.setattr(SRV, "TRD", None)
    monkeypatch.setattr(SRV, "SCORE_DIR", str(tmp_path / "score"))
    monkeypatch.setattr(SRV, "SCORE", {"running": True, "at": None, "result": None, "error": None})
    monkeypatch.setattr(SRV, "_score_universe", lambda: [])
    SRV._run_score()
    assert seen["qd"] == str(fwd) and SRV.SCORE["error"] is None and SRV.SCORE["result"]["inputs_mtime"] == 1.9e9
