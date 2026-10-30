# -*- coding: utf-8 -*-
"""서버 보고서 사실 배선 — facts_view(원문 · 가속도 캐시만 · 네트워크 없음 · 캐시 sig · 새 보고서만 다시 읽기) · 라우트 · 화면 배선 · 모듈 없을 때 500."""
import os
import sys
import json
import importlib.util as ilu

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
_sp = ilu.spec_from_file_location("서버_보고서사실_시험", os.path.join(BASE, "서버.py"))
SRV = ilu.module_from_spec(_sp)
_sp.loader.exec_module(SRV)
_tp = ilu.spec_from_file_location("보고서사실_시험_픽스처", os.path.join(BASE, "tests", "test_보고서사실.py"))
FX = ilu.module_from_spec(_tp)
_tp.loader.exec_module(FX)

NORMS = ["회사의 개요", "사업의 내용", "이사의 경영진단 및 분석의견", "주주에 관한 사항", "임원 및 직원 등에 관한 사항", "계열회사 등에 관한 사항", "그 밖에 투자자 보호를 위하여 필요한 사항"]


def _src(name="서버.py"):
    with open(os.path.join(BASE, name), "r", encoding="utf-8") as fh:
        return fh.read()


def _texts():
    return {
        "20250320000001": FX.texts(two=FX.two(rnd=2000, capa=60000, util="95.0%")),
        "20250814000001": {"임원 및 직원 등에 관한 사항": FX.viii(), "주주에 관한 사항": FX.vii(), "사업의 내용": FX.two(rnd=1500, capa=50000, util="90.0%")},
        "20260318000001": FX.texts(viii=FX.viii(ceo="김새대표", inside=(), emp=1150), one=FX.one(shares=9000000),
                                   xi=FX.xi(extra="\n\n2025.11.15\n검찰청\n당사\n기소 및 과징금\n5,000백만원\n-\n형법")),
    }


def _company(tmp_path, monkeypatch):
    monkeypatch.setattr(SRV, "CACHE_DIR", str(tmp_path))
    monkeypatch.setattr(SRV, "FACT_DIR", str(tmp_path / "보고서사실"))
    T = _texts()
    secs = lambda rc: [{"file": "%02d_%s.txt" % (i + 2, n), "title": n, "norm": n, "bytes": 1000} for i, n in enumerate(NORMS) if n in T[rc]]
    c = {"code": "000001", "name": "시험회사", "count": 4, "reports": [
        {"stamp": "2024-12", "label": "사업보고서", "tag": "", "rcept": "20250320000001", "sections": secs("20250320000001")},
        {"stamp": "2024-12", "label": "사업보고서", "tag": "[정정]", "rcept": "20250401000001", "sections": secs("20250320000001")},     # 정정은 뺀다
        {"stamp": "2025-06", "label": "반기보고서", "tag": "", "rcept": "20250814000001", "sections": secs("20250814000001")},
        {"stamp": "2025-12", "label": "사업보고서", "tag": "", "rcept": "20260318000001", "sections": secs("20260318000001")}]}
    monkeypatch.setattr(SRV, "INDEX", {"companies": [c], "built": 0})
    monkeypatch.setattr(SRV, "_sec_text", lambda c_, r, norm: T.get(r["rcept"], {}).get(norm, ""))
    pts = [{"n": 8099, "label": "2024Q4", "기준일": "20250320", "매출_TTM": 1e11, "영업이익_TTM": 1e10},
           {"n": 8101, "label": "2025Q2", "기준일": "20250814", "매출_TTM": 1.2e11, "영업이익_TTM": 1.1e10}]
    monkeypatch.setattr(SRV, "_fund_druck", lambda code: ({"points": pts, "basis": "매출"}, False))
    def _no_net(*a, **k):
        raise AssertionError("요청 경로에서 네트워크 함수가 불렸다")
    monkeypatch.setattr(SRV, "invest_view", _no_net)
    monkeypatch.setattr(SRV, "reports_view", _no_net)
    return c


def test_view_reads_tables_compares_and_caches(monkeypatch, tmp_path):
    _company(tmp_path, monkeypatch)
    v = SRV.facts_view("000001")
    assert v["code"] == "000001" and not v.get("error") and v["fv"] == SRV.FACT.VERSION and v["rules"]["hash"] == SRV.FACT.rules_hash()
    assert [r["rcept"] for r in v["reports"]] == ["20250320000001", "20250814000001", "20260318000001"]        # 정정 제외 · 시점순
    assert all("facts" not in r and r["has"] for r in v["reports"])                                              # 화면엔 사실 원본 없이 변화 · 궤적만
    C = {x["title"]: x for x in v["reports"][2]["changes"]}
    assert C["대표이사"]["grade"] == "중요" and C["대표이사"]["file"] == "06_임원 및 직원 등에 관한 사항.txt" and C["대표이사"]["hi"] == "김새대표"
    assert C["직원 수"]["detail"] == "1,000명 → 1,150명 (+15.0%)" and C["연구개발비(전년 동기 대비)"]["vs"]["stamp"] == "2024-12"
    assert C["제재 2025.11.15 검찰청"]["grade"] == "중요" and round(C["제재 2025.11.15 검찰청"]["p_op"], 2) == 45.45     # 접수일(2026-03) 직전 점 2025Q2 영업이익 110억 대비 50억
    assert v["reports"][2]["n"]["중요"] >= 3 and v["counts"]["중요"] == sum(r["n"]["중요"] for r in v["reports"])
    assert any(t["key"] == "emp" for t in v["tracks"]) and v["limits"] and v["facts_meta"]["emp"]["mode"] == "stock"
    p = os.path.join(str(tmp_path / "보고서사실"), "000001.json")
    d = json.load(open(p, encoding="utf-8"))
    assert d["sig"] == v["sig"] and all("facts" in r for r in d["reports"])                                       # 캐시엔 사실 원본도
    # 같은 sig 면 다시 읽지 않는다
    monkeypatch.setattr(SRV.FACT, "extract", lambda *a, **k: (_ for _ in ()).throw(AssertionError("다시 읽으면 안 된다")))
    assert SRV.facts_view("000001")["reports"][2]["changes"][0]["title"] == v["reports"][2]["changes"][0]["title"]
    assert SRV.facts_view("없는코드") is None


def test_new_report_reuses_old_facts_and_reads_only_the_new_one(monkeypatch, tmp_path):
    c = _company(tmp_path, monkeypatch)
    SRV.facts_view("000001")
    c["reports"].append({"stamp": "2026-03", "label": "분기보고서", "tag": "", "rcept": "20260515000001",
                         "sections": [{"file": "09_임원 및 직원 등에 관한 사항.txt", "title": "x", "norm": "임원 및 직원 등에 관한 사항", "bytes": 1}]})
    seen = []
    real = SRV.FACT.extract
    def spy(texts, stamp=None, **kw):                  # kw = corp(회사 이름, 대표이사 판정)
        seen.append(sorted(texts))
        return real(texts, stamp, **kw)
    monkeypatch.setattr(SRV.FACT, "extract", spy)
    monkeypatch.setattr(SRV, "_sec_text", lambda c_, r, norm: FX.viii(ceo="김새대표", inside=(), emp=1400) if r["rcept"] == "20260515000001" and norm == "임원 및 직원 등에 관한 사항" else "")
    v = SRV.facts_view("000001")
    assert len(seen) == 1 and len(v["reports"]) == 4                                                          # 새 보고서 하나만 읽는다
    C = {x["title"]: x for x in v["reports"][3]["changes"]}
    assert C["직원 수"]["detail"] == "1,150명 → 1,400명 (+21.7%)" and C["직원 수"]["vs"]["stamp"] == "2025-12"
    # refresh 는 전부 다시
    seen.clear()
    monkeypatch.setattr(SRV, "_sec_text", lambda c_, r, norm: _texts().get(r["rcept"], {}).get(norm, ""))
    SRV.facts_view("000001", refresh=True)
    assert len(seen) == 4


def test_failed_read_is_retried_on_the_next_build(monkeypatch, tmp_path):
    c = _company(tmp_path, monkeypatch)
    T = _texts()
    calls = {"n": 0}

    def flaky(c_, r, norm):
        if r["rcept"] == "20250814000001" and norm == "임원 및 직원 등에 관한 사항":
            calls["n"] += 1
            if calls["n"] == 1:
                return ""                          # 드라이브가 잠깐 끊김 — 색인엔 있는 섹션이 빈 글
        return T.get(r["rcept"], {}).get(norm, "")
    monkeypatch.setattr(SRV, "_sec_text", flaky)
    v1 = SRV.facts_view("000001")
    r1 = v1["reports"][1]
    assert r1.get("err") and r1["has"] == [] and v1["errs"] and "반기보고서" in v1["errs"][0]
    d = json.load(open(os.path.join(str(tmp_path / "보고서사실"), "000001.json"), encoding="utf-8"))
    assert d["reports"][1]["facts"] is None                                  # 빈 사실로 굳지 않는다
    c["reports"].append({"stamp": "2026-03", "label": "분기보고서", "tag": "", "rcept": "20260515000001", "sections": []})
    v2 = SRV.facts_view("000001")                                            # 새 보고서(sig 바뀜) → 실패했던 보고서를 다시 읽는다
    assert not v2["reports"][1].get("err") and "emp" in v2["reports"][1]["has"] and v2["errs"] == []


def test_route_wiring_screen_and_module_guard(monkeypatch, tmp_path):
    s = _src()
    assert 'if path == "/api/facts":' in s and 'facts_view(q.get("code", ""), refresh=refresh)' in s and "refresh and not self._same_origin_get()" in s
    h = _src(os.path.join("웹", "index.html"))
    assert "orbFacts(facts, code)" in h and "'/api/facts?code='" in h and "function ofRender(" in h and ".ofTrack" in h and "orbTipF" in h
    assert "last[i].label+'|'+String(last[i].stamp).slice(5)" in h                # 궤적 색: 흐름 꼴은 같은 종류 · 같은 달끼리(리뷰)
    assert "S.ofAll===code" in h and "S.ofAll=code" in h                          # '더 보기' 는 그 회사에서만
    assert "S.kind!==c.vs.label" in h                                             # 비교: 종류 거르기가 짝을 숨기면 푼다
    _company(tmp_path, monkeypatch)
    monkeypatch.setattr(SRV, "FACT", None)
    v = SRV.facts_view("000001")
    assert v.get("module") and "보고서사실.py" in v["error"]
