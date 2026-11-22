# -*- coding: utf-8 -*-
"""시너지 표 정렬(웹/index.html synSortRows, 2026-11-23 감사 C17) — 함수 글을 index.html 에서 떼어 node 로 돌린다.
정렬 열이 지금 열 묶음에 없으면(묶음을 바꾼 뒤) 방향을 물려받지 않고 점수 높은 순. 빈 값은 방향과 상관없이 맨 뒤.
node 가 없으면 건너뛴다."""
import json, os, shutil, subprocess
import pytest

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HTML = os.path.join(BASE, "웹", "index.html")
NODE = shutil.which("node")


def _fn_src(name):
    s = open(HTML, encoding="utf-8").read()
    i = s.index("function %s(" % name)
    j, depth = s.index("{", i), 0
    for k in range(j, len(s)):
        if s[k] == "{":
            depth += 1
        elif s[k] == "}":
            depth -= 1
            if depth == 0:
                return s[i:k + 1]
    raise AssertionError("함수 끝을 못 찾음")


def _run(rows, cols_keys, sort):
    js = _fn_src("synSortRows") + """
const cols=%s.map(k=>({k, v: k==='score'? (r=>r.score) : (r=>r[k])}));
console.log(JSON.stringify(synSortRows(%s, cols, %s).map(r=>r.id)));""" % (
        json.dumps(cols_keys), json.dumps(rows), json.dumps(sort))
    out = subprocess.run([NODE, "-e", js], capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


ROWS = [{"id": "a", "score": 30, "per_pct": 10}, {"id": "b", "score": 80, "per_pct": 90},
        {"id": "c", "score": 55, "per_pct": None}, {"id": "d", "score": None, "per_pct": 50}]

pytestmark = pytest.mark.skipif(not NODE, reason="node 없음")


def test_column_in_set_uses_its_direction():
    assert _run(ROWS, ["score", "per_pct"], {"key": "per_pct", "dir": 1}) == ["a", "d", "b", "c"]


def test_column_missing_from_set_falls_back_to_score_high_first():
    assert _run(ROWS, ["btb"], {"key": "per_pct", "dir": 1}) == ["b", "c", "a", "d"]


def test_score_ascending_does_not_carry_into_set_without_score():
    assert _run(ROWS, ["btb"], {"key": "score", "dir": 1}) == ["b", "c", "a", "d"]


def test_blanks_last_both_ways():
    assert _run(ROWS, ["score", "per_pct"], {"key": "per_pct", "dir": -1}) == ["b", "d", "a", "c"]


# ---- '값 모름' 꼬리표(2026-11-23) — 점수는 있는데 값(PER 자기 역사)이 빈칸이라 50 으로 센 행. 식은 그대로, 표시만
def _tag(row):
    js = _fn_src("synValTag") + "\nconsole.log(JSON.stringify(synValTag(%s)));" % json.dumps(row, ensure_ascii=False)
    out = subprocess.run([NODE, "-e", js], capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_val_tag_when_scored_without_value():
    t = _tag({"score": 70, "per_pct": None, "per_why": "적자(최근 4분기 EPS 합 ≤ 0)"})
    assert t["text"] == "값 모름" and "적자" in t["title"] and "50" in t["title"]


def test_no_val_tag_when_value_exists_or_no_score():
    assert _tag({"score": 70, "per_pct": 30}) is None
    assert _tag({"score": None, "per_pct": None}) is None
