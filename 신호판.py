# -*- coding: utf-8 -*-
"""신호판 — 흩어진 탭의 신호를 회사마다 한 줄로 계산한다 (2026-10-20, docs/superpowers/specs/2026-10-20-beads-design.md).

신호 열 개(정보가 들어오는 순서) + 빨간불 셋 + 내 기록. 문턱은 **그 탭 것 그대로** — 여기서 새로 맞추지 않는다.
  근거 신호(K 에 센다 — 그 탭 과거 검증에서 12개월 초과수익 90% 구간이 0 을 비켰다): 수주 · 엇갈림 · 눌림 · 사슬 (VERSION 1 엔 값도)
  참고 신호(보이지만 K 밖 — 검증이 없거나 실패했거나 주가 신호가 아니었다): 수출 · 실적 · 글 · 값 · 차트 · 리포트
  빨간불(하나라도 있으면 줄을 어둡게): 위험(공시 위험 · 12개월 희석 · 부실 · KIS) · 둔화(시너지 단계) · 자홍(이익률↓ · 주가↑)
순위 = (VERSION 2) 세 겹 묶음 → 빨간불 → K → 참고 신호 수 → 시가총액 순. 점수를 합치지 않는다.

서버(`beads_view`)와 백테스트(`도구/신호판_백테스트.py`)가 **같은 함수**(`string`)를 부른다 — 입력은 정규화한 dict 하나(아래 `string` 설명).
켜짐 · 꺼짐 · 자료 없음(그 회사엔 그 자료가 없다)을 가른다: 자료 없는 신호는 K 에서 꺼짐으로 센다(해석 줄 표시 ◌).
이름(2026-10-21): 처음 '꿰미 · 구슬 · 가림'이었다 — 사용자가 안 와닿는다 해 '신호판 · 신호 · 빨간불'로 바꿨다. 안쪽 이름(beads · BEADS · gates)은 그대로.
재료 고침(2026-12-16, docs/신호판_목적맞춤_진단_인계.md 1단계 — 규칙 · 문턱은 그대로): 주가 단면을 가격 파일로 한 날에 맞춰 직접 만든다(xs_build),
값은 가속도 원장 마지막 분기 지배 EPS · 단면 기준일 종가로 다시 잰다, 못 읽은 재료(수출 결과 오류 · 낡은 궤도 요약 · 저평가 계산 밖)와 '없음'을 가른다,
재료 날짜 줄(materials)은 묵은 재료를 stale 로 표시한다.
VERSION 2(2026-12-16, docs/superpowers/specs/2026-12-16-beads-fit-design.md — 진단 인계 G절 1~5 를 과거 검증 전에 정함):
  세 겹 판정(fit_of) — ① 본질(빨간불 위험 · 둔화 · 흑자 · 순이익 1년 −5% 이내) · ② 근거(수주 북투빌 ≥1 · 업황 동료 + 자기 매출 4분기 연속 ↑ ·
  업종 안 경쟁력 상위 10%) · ③ 시장 탓 낙폭(덩달아 하락 갈래) → 묶음 A · B · C · D. 순위 = 묶음 → 빨간불 → K → 참고 수 → 시총.
  근거 신호 = 수주 · 엇갈림 · 눌림 · 사슬(값은 참고로 내림). 엇갈림 · 자홍의 주가 다리 = 판단일 종가의 1년 변화(전엔 분기 말 종가).
VERSION 3(2026-12-17 사용자 결정, 설계 1절 끝 — 0396072 로 먼저 등록): 엇갈림 파랑(근거 K)의 주가 다리 = 이익률을 잰 마지막 분기의 분기 말 종가 1년 변화(v1 정의),
  자홍 빨간불의 주가 다리 = 판정일 종가 1년 변화 그대로. 입력 gap 에 dp(분기 말) · dp_day(판정일)를 함께 준다 — dp_day 가 없으면 dp 하나로 둘 다 본다(옛 입력).
  V3 의 엇갈림 숫자는 결과를 본 뒤 고른 판이라 새 근거가 아니다. 세 겹 · 묶음 · 문턱 · K 구성은 그대로.
"""
import bisect
import datetime as dt
import math
import re

VERSION = 3

# ---------------------------------------------------------------- 문턱(그 탭 것을 복사 — tests/test_신호판.py 가 같음을 고정한다)
TH = {
    "su": 200.0 / 3,     # 수주 — 시너지 수주 부분 점수(그날 믿을 수 있는 회사끼리 북투빌 · 잔고/매출 변화 백분위 평균) 상⅓
    "op_yoy": 20.0,      # 실적 A — 탑픽.TH["op_yoy"]
    "rev_yoy": 5.0,      # 실적 A — 탑픽.TH["rev_yoy"]
    "text_x": 1.5,       # 글 — 궤도 ORBIT_TIERS '큼' 경계(평소 대비 배수)
    "gap_m": 0.5,        # 엇갈림 · 자홍 — TTM 영업이익률 1년 변화 %p (도구/엇갈림_백테스트 M_TH)
    "gap_p": 5.0,        # 엇갈림 · 자홍 — 1년 주가 변화 % (P_TH)
    "val_pct": 30.0,     # 값 — PER 자기 역사 하위 30%(시너지 '싸다' · 분기 변화 · 저평가 깃발이 쓰는 수)
    "val_n": 8,          # 값 — PER 자기 역사 표본 8분기↑(수출 선행과 같다)
    "dd": -25.0,         # 눌림 — 서버 VAL_DD
    "ni": -5.0,          # 눌림 — 서버 VAL_NI
    "score": 50.0,       # 눌림 — 서버 VAL_MIN
    "chain_pct": 10.0,   # 사슬 — 매출처 비중 10%↑
    "chain_p3": 90.0,    # 사슬 — 고객 3개월 수익률 전 종목 상위 10%(밸류체인 후속주 백테스트의 주도주 정의)
    "chart_days": 7,     # 차트 — 최근 스캔 7일 안
    "rep_up": 20.0,      # 리포트 — 180일 목표가 평균 상승여력 %
    "rep_n": 2,          # 리포트 — 증권사 2곳↑
}
STAGE_SLOW = "둔화"
RISK_RED = ("상폐 절차", "보고서 없음", "작전주 꼴")      # 공시위험 level — 저평가 DRISK_RED 와 같다

# 신호 정의 — key · 이름 · 출처 탭(data-t) · 종류(근거 base / 참고 ref) · 문턱 글 · 과거 검증 한 줄(그 탭 README 숫자, 2026-10-20)
# plain(2026-10-22) = 화면 상자의 첫 줄 — 이 신호가 켜지면 무슨 뜻이고 과거에 통했는지를 숫자 없이. 숫자(rule · ev)는 '자세히 보기'로.
BEADS = [
    {"key": "exp", "name": "수출", "tab": "exp", "tab_name": "수출 추적", "kind": "ref",
     "plain": "공시보다 먼저 보이는 매출 — 이 회사 주소지 × 품목으로 잡은 통관 수출이 아직 공시 안 된 분기에 크게 늘었다. 그 분기 매출이 좋게 나올 조짐이지, 주가 신호로는 검증이 엇갈려 세지 않는다.",
     "rule": "수출 선행 단서 A·B — 아직 공시 안 된 분기 통관 +20%↑ · 덩어리 아님",
     "ev": "다음 분기 매출을 먼저 읽는다(순위상관 0.37) — 주가 신호는 아니었다(90일 t 1.0~1.7)"},
    {"key": "su", "name": "수주", "tab": "cat", "tab_name": "호재기업", "kind": "base",
     "plain": "일감이 쌓이고 있다 — 수주 잔고가 매출에 견줘 또래 수주 회사보다 빠르게 늘어, 매출이 따라올 여지가 있는 회사. 과거에 시장을 앞섰지만(규칙을 고른 자료로 잰 성적이라 후할 수 있다) 다른 신호 위에 더 보태는 몫은 뚜렷하지 않았다.",
     "rule": "시너지 수주 부분 ≥ 67(그날 믿을 수 있는 회사끼리 북투빌 · 잔고/매출 1년 변화 백분위 평균 상⅓) · 단계 둔화 아님",
     "ev": "v3 상⅓−하⅓ +10.6 [+4.4, +16.7](표본 안) · 북투빌 ≥1 +10.7 [+6.0, +15.7] · 둔화 단계만 뒤처짐 −1.4"},
    {"key": "earn", "name": "실적", "tab": "top", "tab_name": "탑픽", "kind": "ref",
     "plain": "지금 실적이 좋다 — 영업이익이 크게 늘었거나 흑자로 돌아섰거나 적어도 3년 만의 최대 이익. 다만 좋은 실적만으로는 더 오르지 않았다 — 우위는 '싸기까지 한' 쪽에서 왔다.",
     "rule": "탑픽 A(영업이익 YoY ≥ +20% & 매출 ≥ +5%, 또는 흑자 전환 · 기저 1% 규칙) 또는 B(TTM 영업이익 12분기↑ 신고점)",
     "ev": "저PER 과 차이를 확신할 수 없다 +1.1 [−0.3, +5.5] · 실적 조건만 −0.8 — 우위는 '자기 역사로 싸다'에서 왔다"},
    {"key": "text", "name": "글", "tab": "orbit", "tab_name": "궤도", "kind": "ref",
     "plain": "회사가 최근 정기보고서의 사업 설명을 평소보다 많이 새로 썼다(정정 공시가 아니라 새 문장의 양) — 무엇이 바뀌었는지 읽어 볼 만하다는 표시일 뿐, 좋은지 나쁜지는 말해 주지 않고 주가도 앞서지 못했다.",
     "rule": "최근 정기보고서가 평소 대비 1.5×↑ 새로 씀(큼 · 격변)",
     "ev": "선행 점수 표본 밖 실패(Q5−Q1 3개월 −1.9%p) · 문장 변화량 우리 표본 확인 안 됨"},
    {"key": "gap", "name": "엇갈림", "tab": "druck", "tab_name": "가속도", "kind": "base",
     "plain": "수익성은 좋아졌는데 주가는 빠졌다 — 영업이익률이 1년 새 올랐는데(매출이 늘었다는 뜻은 아님) 주가는 1년 동안 내린 회사. 시장이 아직 안 알아봤을 수 있는 쪽이다. 주가는 이익률을 잰 그 분기의 분기 말 종가로 잰다(VERSION 3 — 엇갈림 탭 검증과 같은 정의). 그 분기 말 뒤에 빠진 것은 이 칩이 아니라 ③ 낙폭과 주가 칸(판정일 주가)이 보여 준다.",
     "rule": "TTM 영업이익률 1년 변화 ≥ +0.5%p 이고 1년 주가 ≤ −5%(그 분기 말 종가 — VERSION 3, 2026-12-16~17 판은 판정일 종가)",
     "ev": "파랑 +2.6 [+1.1, +4.7] (3,537번, 이긴 53.5%) · 생존 맞춤 +2.3 (앞 기간 +0.2 약함) — 엇갈림 탭 검증(분기 말 주가로 잰 값). 판정일 다리로 재면 보태는 몫이 0 을 품어(+0.8 → −0.9) 분기 말로 되돌렸다 — 결과를 본 뒤 고른 판이라 새 근거가 아니다"},
    {"key": "val", "name": "값", "tab": "druck", "tab_name": "가속도", "kind": "ref",
     "plain": "자기 과거에 견줘 싸다 — 지금 PER 이 이 회사가 여태 받아 온 PER 가운데 낮은 쪽(흑자일 때만 잰다). 수주와 같이 켜졌을 때는 좋았지만 다른 근거 신호 위에 겹치면 보탬이 없거나 오히려 뒤져(신호판 v1 검증 −4.4) 2026-12-16 부터 참고로 센다(K 밖).",
     "rule": "PER 자기 역사 하위 30%(가속도 원장 PER_TTM 최근 40분기 — 검증과 같은 창) · 표본 8분기↑ · 흑자. 지금 PER = 단면 기준일 종가 ÷ 원장 마지막 분기 지배 EPS(4분기 합, DRK.now_per)",
     "ev": "싼 수주 +10.9 [+6.2, +17.3] · PSR 자기 역사 하위 30% +2.2 · 분기 변화 PER 하위 30% +1.4 [−0.1, +3.0](약함) · 저평가 안에서는 반대(−9.5, 뚜렷하지 않음)"},
    {"key": "dip", "name": "눌림", "tab": "val", "tab_name": "저평가", "kind": "base",
     "plain": "이익은 지켰는데 주가만 눌렸다 — 순이익이 거의 안 줄었는데 한 해 고점에서 크게 내린 회사 가운데, 빨간불이 없고 점수까지 넘어 저평가 탭에서 '저평가' 등급을 받은 곳. 빠진 것만으론 시장 수준이고 등급을 받은 쪽이 조금 앞섰다(점수는 같은 자료로 고른 것이라 후할 수 있다).",
     "rule": "저평가 등급(공시 위험 · KIS 반영 뒤) — 이익 지킴(순이익 1년 ≥ −5%) · 52주 −25%↓ · 빨간불 없음 · 점수 50↑",
     "ev": "저평가 − 관찰 +4.3 [+1.8, +6.9] · 중앙 +3.3 · 54% 이김 · 점수 구성은 표본 안"},
    {"key": "chain", "name": "사슬", "tab": "tl", "tab_name": "밸류체인", "kind": "base",
     "plain": "큰 고객의 주가가 먼저 달렸다 — 매출의 큰 몫을 사 주는 상장 고객사가 최근 석 달 주가 상승률로 전 종목 맨 윗줄에 들었다. 공급사가 뒤따르나 보는 신호인데, 과거엔 같은 업종 아무 종목이 오른 것과 구분이 안 됐고 고객사 이름이 적힌 회사가 드물어 거의 켜지지 않는다.",
     "rule": "최신 매출처 표의 상장 고객(비중 10%↑ · 같은 그룹 아님) 중 3개월 수익률 전 종목 상위 10% 인 곳이 있다",
     "ev": "공급망 후속 6개월 백분위 +3.25 [+1.93, +4.62] — 같은 업종 아무 종목 +1.92 와 구간 겹침"},
    {"key": "chart", "name": "차트", "tab": "tech", "tab_name": "차트 발굴", "kind": "ref",
     "plain": "차트가 매수 자리 꼴(컵 · 돌파 · 눌림 같은)이 됐다 — 가장 최근 차트 발굴 스캔(한 주 안)에 잡힌 회사. 들어갈 때를 고르는 참고일 뿐, 지금 스캔 규칙은 과거 검증 전이고 옛 규칙으로 잰 것도 저평가 위에 더 보태는 몫은 없었다.",
     "rule": "마지막 스캔 날(7일 안) 일지에 들어 있다(지금 식 규칙 — 검증 전)",
     "ev": "저평가 위에 보태는 몫 확인 안 됨(옛 규칙, 12개월 −1.0 [−6.4, +3.4]) · 박스 돌파 +2.7(6개월)"},
    {"key": "rep", "name": "리포트", "tab": "rep", "tab_name": "리포트", "kind": "ref",
     "plain": "여러 증권사가 최근 낸 목표가 평균이 지금 주가를 크게 웃돈다 — 애널리스트 눈엔 주가가 아직 덜 따라왔다는 뜻. 리포트는 신호 가운데 가장 늦게 오는 정보라 검증 없이 참고로만 둔다.",
     "rule": "180일 증권사 2곳↑ 목표가 평균 상승여력 ≥ +20%",
     "ev": "검증 없음(늦은 신호)"},
]
GATES = [
    {"key": "risk", "name": "위험", "tab": "val",
     "plain": "상장폐지 절차 · 작전주 꼴 공시 · 주식 희석(유상증자 · 전환사채 등) · 부실 공시가 걸려 있다 — 다른 신호가 아무리 많아도 먼저 거른다.",
     "rule": "공시위험 상폐 절차 · 보고서 없음 · 작전주 꼴 / 12개월 희석(CB · BW · EB · 유상증자 · 3자배정) · 부실 / KIS 관리 · 정지 · 정리매매 · 투자위험",
     "ev": "작전주 꼴 + 배당 없음: 상폐 24개월 재현율 64% · 걸러낸 비율 8.2% · 부실 공시 12개월 −4.7"},
    {"key": "slow", "name": "둔화", "tab": "cat",
     "plain": "일감이 줄고 있다 — 수주 잔고가 줄었거나 들어오는 수주가 매출에 못 미친다(호재기업 탭의 둔화 단계). 수주 단계 가운데 이 무리만 과거에 나머지보다 뒤처져 먼저 거른다.",
     "rule": "시너지 단계 둔화(잔고 감소 또는 북투빌 < 1)", "ev": "과거에 유일하게 뒤처진 무리 −1.4"},
    {"key": "magenta", "name": "자홍", "tab": "druck",
     "plain": "수익성은 나빠지는데 주가만 올랐다 — 영업이익률은 내렸는데 지난 1년 주가는 오른 회사. 엇갈림의 반대로, 과거에 뚜렷하게 뒤처졌다. 주가 조건이라 ① 본질 판정에는 쓰지 않는다.",
     "rule": "TTM 영업이익률 1년 −0.5%p↓ 이고 1년 주가 +5%↑(판정일 종가 — 엇갈림 파랑의 분기 말 다리와 다르다, VERSION 3)", "ev": "−3.5 [−4.5, −2.3] · 생존 맞춤 −3.0 [−4.4, −1.2]"},
]
BASE_KEYS = [b["key"] for b in BEADS if b["kind"] == "base"]
REF_KEYS = [b["key"] for b in BEADS if b["kind"] == "ref"]
BEAD_BY = {b["key"]: b for b in BEADS}


def _f(x):
    try:
        return None if x is None else float(x)
    except (TypeError, ValueError):
        return None


def _bead(on, known=True, **val):
    """신호 하나 {on, known, …재료}. known=False 면 on 은 늘 False."""
    d = {"on": bool(on) and bool(known), "known": bool(known)}
    d.update(val)
    return d


def _nn(**kw):
    """None 이 아닌 칸만 — 자료 없는 신호에 까닭 · 날짜를 붙일 때(빈 칸으로 결과 파일을 불리지 않게)."""
    return {k: v for k, v in kw.items() if v is not None}


# ---------------------------------------------------------------- 신호 함수 — 정규화한 재료 → 신호
def bead_exp(x):
    """수출 — x = {clue, tier, cur, months_label, cur_q, grade} (수출 선행 행) · {err: 까닭}(수출 추적 결과를 못 읽음 — 자료 없음, '통로 없음'과 가른다)
    · {cut: 까닭}(결과는 읽었는데 큰 통로의 통관 자료가 끊김 — 자료 없음, '못 읽음'이 아니다) · None 이면 통로 없음(빈)."""
    if not x:
        return _bead(False, False)
    if x.get("err"):
        return _bead(False, False, err=str(x["err"]))
    if x.get("cut"):
        return _bead(False, False, cut=str(x["cut"]))
    return _bead(bool(x.get("clue")), True, tier=x.get("tier"), cur=_f(x.get("cur")), months=x.get("months_label"), q=x.get("cur_q"), grade=x.get("grade"))


def bead_su(x):
    """수주 — x = {reliable, p_su, stage, btb, cover_chg, score}. 믿을 수 없는 행 · 행 없음 → 자료 없음."""
    if not x or not x.get("reliable") or _f(x.get("p_su")) is None:
        return _bead(False, False, stage=(x or {}).get("stage"))
    p = _f(x["p_su"])
    return _bead(p >= TH["su"] and x.get("stage") != STAGE_SLOW, True, p=p, stage=x.get("stage"), btb=_f(x.get("btb")), cover_chg=_f(x.get("cover_chg")), score=_f(x.get("score")))


def bead_earn(x):
    """실적 — x = 탑픽 판정 {A, B, op_yoy, rev_yoy, turn, ttm_g, label, known, fin, hold}. 금융 · 지주 · 판정 없음 → 자료 없음."""
    if not x or x.get("fin") or x.get("hold"):
        return _bead(False, False)
    return _bead(bool(x.get("A")) or bool(x.get("B")), True, A=bool(x.get("A")), B=bool(x.get("B")), op_yoy=_f(x.get("op_yoy")), rev_yoy=_f(x.get("rev_yoy")),
                 turn=bool(x.get("turn")), ttm_g=_f(x.get("ttm_g")), label=x.get("label"), d=x.get("known"))


def bead_text(x):
    """글 — x = 최근 정기보고서 궤도 행 {x(배수), tier, label, stamp, gist} · {why: 까닭}(궤도 요약이 없거나 새 보고서 뒤 낡음 — 자료 없음).
    배수 없음(첫 보고서 · 정정) → 자료 없음."""
    if not x or _f(x.get("x")) is None:
        return _bead(False, False, **_nn(why=(x or {}).get("why")))
    return _bead(_f(x["x"]) >= TH["text_x"], True, x=_f(x["x"]), tier=x.get("tier"), label=x.get("label"), stamp=x.get("stamp"), gist=x.get("gist"))


def gap_of(dm, dp):
    """엇갈림 칸 색 — (TTM 영업이익률 1년 변화 %p, 1년 주가 %) → 'blue' · 'magenta' · None. 화면 drkGapOf · 도구/엇갈림_백테스트 와 같은 문턱."""
    dm, dp = _f(dm), _f(dp)
    if dm is None or dp is None:
        return None
    if dm >= TH["gap_m"] and dp <= -TH["gap_p"]:
        return "blue"
    if dm <= -TH["gap_m"] and dp >= TH["gap_p"]:
        return "magenta"
    return None


def _dp_day(x):
    """자홍 다리 — 판정일 종가 1년(VERSION 3). dp_day 가 없는 옛 입력은 dp 하나로 둘 다 본다."""
    return x.get("dp_day") if "dp_day" in x else x.get("dp")


def bead_gap(x):
    """엇갈림 — x = {dm, dp, label, d, pd[, dp_day, pd_day]}. 파랑 = (dm, dp 분기 말 다리) · 자홍 색은 (dm, dp_day 판정일 다리).
    dm 또는 dp 가 없으면 자료 없음. 자홍 빨간불은 gates_of 가 같은 재료로 본다."""
    if not x:
        return _bead(False, False)
    if _f(x.get("dm")) is None or _f(x.get("dp")) is None:
        return _bead(False, False)
    blue = gap_of(x["dm"], x["dp"]) == "blue"
    c = "blue" if blue else ("magenta" if gap_of(x["dm"], _dp_day(x)) == "magenta" else None)
    return _bead(blue, True, dm=_f(x["dm"]), dp=_f(x["dp"]), dp_day=_f(_dp_day(x)), color=c, label=x.get("label"), d=x.get("d"))


def bead_val(x):
    """값 — x = val_input 결과 {per, pct, n, date, q, why}(2026-12-16 까지는 풍경 decide {per, pct, n, date}). PER 없음(적자) · 표본 < 8 → 자료 없음(why = 까닭)."""
    if not x or _f(x.get("pct")) is None or (_f(x.get("per")) or 0) <= 0 or (x.get("n") is not None and int(x["n"]) < TH["val_n"]):
        x = x or {}
        return _bead(False, False, per=_f(x.get("per")), **_nn(why=x.get("why"), q=x.get("q"), date=x.get("date")))
    return _bead(_f(x["pct"]) <= TH["val_pct"], True, per=_f(x.get("per")), pct=_f(x["pct"]), n=x.get("n"), date=x.get("date"), zone=x.get("zone"),
                 **_nn(q=x.get("q")))


# 눌림 — 저평가 후보 밖 까닭(서버 _run_value 가 남기는 out, 2026-12-16). 앞 여섯은 저평가가 끝까지 재서 '후보 아님'이라 낸 것 → 꺼짐(관측 가능).
# 뒤 넷은 저평가가 재지 못한 것 → 자료 없음. '?' = 까닭을 남기기 전 결과(주가 단면으로 −25% 넘게 빠진 것만 안다).
DIP_OUT_KNOWN = ("up", "ni", "ni?", "loss", "per", "?")
DIP_OUT_UNKNOWN = ("fin", "stale", "nodata", "univ")


def bead_dip(x):
    """눌림 — x = 저평가 후보 행 {tier, score, dd, ni_yoy, red, lab, fell} · 후보 밖 {out: 까닭(DIP_OUT_*), dd, ni_yoy, per, lab, src}
    · None = 옛 뜻(52주 −25% 안 빠짐, 꺼짐 — 서버는 2026-12-16 부터 늘 까닭을 넘긴다)."""
    if not x:
        return _bead(False, True, fell=False)
    o = x.get("out")
    if o:
        return _bead(False, o in DIP_OUT_KNOWN, fell=None if o in ("nodata", "univ") else o != "up", out=o,
                     **_nn(dd=_f(x.get("dd")), ni_yoy=_f(x.get("ni_yoy")), per=_f(x.get("per")), lab=x.get("lab"), src=x.get("src")))
    return _bead(x.get("tier") == "저평가", True, fell=bool(x.get("fell", True)), tier=x.get("tier"), score=_f(x.get("score")), dd=_f(x.get("dd")),
                 ni_yoy=_f(x.get("ni_yoy")), red=list(x.get("red") or []), why=list(x.get("tier_why") or [])[:2], lab=x.get("lab"))


def bead_chain(x):
    """사슬 — x = {custs: [{code, name, pct, p3}], year}. 이어지는 상장 고객(비중 10%↑)이 없으면 자료 없음."""
    custs = [c for c in ((x or {}).get("custs") or []) if c.get("code") and (_f(c.get("pct")) or 0) >= TH["chain_pct"]]
    if not custs:
        return _bead(False, False, n=0)
    hits = [c for c in custs if _f(c.get("p3")) is not None and _f(c["p3"]) >= TH["chain_p3"]]
    return _bead(bool(hits), True, n=len(custs), hits=[{"code": c["code"], "name": c.get("name"), "pct": _f(c.get("pct")), "p3": _f(c.get("p3"))} for c in hits],
                 custs=[{"code": c["code"], "name": c.get("name"), "pct": _f(c.get("pct")), "p3": _f(c.get("p3"))} for c in custs][:6], year=(x or {}).get("year"))


def bead_chart(x):
    """차트 — x = {rows: [{pattern, stage, asof}], has_journal}. 일지 자체가 없으면 자료 없음."""
    if not x or not x.get("has_journal"):
        return _bead(False, False)
    rows = list(x.get("rows") or [])
    return _bead(bool(rows), True, rows=rows[:4])


def bead_rep(x):
    """리포트 — x = {up, n, n180, tp_avg, price}. 리포트 모음이 데워져 있지 않으면 빈."""
    if not x or not x.get("warm"):
        return _bead(False, False)
    up, n = _f(x.get("up")), int(x.get("n") or 0)
    return _bead(up is not None and n >= TH["rep_n"] and up >= TH["rep_up"], True, up=up, n=n, n180=x.get("n180"), tp=_f(x.get("tp_avg")))


def gates_of(inp):
    """빨간불 [{key, name, why}] — 위험(공시 level · 12개월 표지 · KIS) · 둔화 · 자홍."""
    out = []
    rk = inp.get("risk") or {}
    why = []
    if rk.get("level") in RISK_RED:
        why.append("공시 위험 " + rk["level"])
    why += [x.replace(" — ", ": ", 1) for x in (rk.get("flags") or [])]
    why += ["증권사 상태 " + x for x in (rk.get("kis") or [])]
    if why:
        out.append({"key": "risk", "name": "위험", "why": " · ".join(why)})
    syn = inp.get("syn") or {}
    if syn.get("reliable") and syn.get("stage") == STAGE_SLOW:
        out.append({"key": "slow", "name": "둔화", "why": "시너지 단계 둔화 — 잔고가 줄거나 들어오는 수주가 매출보다 적다"})
    g = inp.get("gap") or {}
    if gap_of(g.get("dm"), _dp_day(g)) == "magenta":                 # 자홍 = 판정일 다리(VERSION 3 — 파랑만 분기 말)
        out.append({"key": "magenta", "name": "자홍", "why": "이익률 1년 %+.1f%%p 인데 주가 1년 %+.0f%%%s" % (
            _f(g["dm"]), _f(_dp_day(g)), ("(판정일 %s 종가)" % _md(g["pd_day"])) if g.get("pd_day") else "")})
    return out


# ---------------------------------------------------------------- 세 겹 — 본질 · 근거 · 시장 탓 낙폭 (2026-12-16, VERSION 2)
# 목적(사용자 말): 본질은 그대로 · 좋아질 근거(수주 잔고가 쌓임 · 매출이 느는 업황 · 업종 안 경쟁력 최상위)가 있는데 · 시장 흔들림으로 억울하게 빠진 회사.
# 규칙은 docs/superpowers/specs/2026-12-16-beads-fit-design.md §1(진단 인계 G절 1~5 — 과거 검증을 돌리기 전에 정함, 결과를 보고 바꾸지 않는다).
# 판정 = yes(맞다) · no(아니다) · unk(모름), 낙폭은 half(반반) · up(안 빠짐)도. 묶음은 '목적에 맞는 모양'일 뿐 오른다는 뜻이 아니다.
# 서버와 과거 검증이 같은 길을 쓴다: fin_summary(회사마다) → industry_totals · industry_ranks(그날 전 회사) → fit_inputs(회사마다) → string(fit_of).
FIT_STALE = 200        # 일 — 마지막 분기 말이 그날보다 이보다 앞서면 모름(휩쓸림.FIN_STALE)
FIT_PEERS = 5          # 업황 동료(자기 제외) · 경쟁력 묶음(자기 포함) 최소 곳 수(휩쓸림.PEERS_MIN)
FIT_BTB = 1.0          # 수주 — 북투빌 ≥ 1(들어오는 수주 ≥ 매출 = 잔고가 쌓인다, 시너지 검증 '북투빌 ≥1 +10.7')
FIT_TOP = 90.0         # 경쟁력 — 업종 안 가운데 자리 백분위 ≥ 90(상위 10%, G-3)
# 2026-12-17 검토: 등록 글(G-3)에 없던 두 규칙 — 영업이익률 ±100% 상한(FIT_OPM_MAX) · 지주는 경쟁력 모름 · 순위에서 뺌 — 을 뺐다.
#   (B 52 대 어림 53 의 까닭이 이 둘이었다 — 동진쎄미켐. 넣으려면 다음 등록 판으로 미리 정하고 다시 잰다, 설계 문서 '다음 판 후보')
FIT_DROP = -20.0       # 낙폭 — 120 거래일 −20%(휩쓸림.DROP — 덩달아 하락 표에 없는 회사를 가를 때)
FIN_KSIC = ("64", "65", "66")
HOLD_KSIC = ("649", "715")
# ③ 이 읽는 덩달아 하락 표의 규칙판 — 표 result.json 의 v · th 가 이와 다르면 재료 칸이 빨강(2026-12-17, 시험이 휩쓸림.py 상수와 맞댄다)
SWEPT_RULES = {"v": 1, "w": 120, "drop": -20.0, "share": [0.25, 0.75], "peers_min": 5, "fin_stale": 200}
BODY_GATES = ("risk", "slow")      # ① 본질이 보는 빨간불(G-1 — 자홍은 주가 조건이라 뺀다)
GATE_TAB = {"risk": "저평가", "slow": "호재기업", "magenta": "가속도"}   # 빨간불 정의가 있는 탭(explain 꼬리표)
TIER_ORDER = {"A": 0, "B": 1, "C": 2, "D": 3}
# '② 근거 맞다' — 과거 검증 판정 말 '근거 있음' · '근거 약함'과 글자가 겹치지 않게(2026-12-17 검토 ui-02, 이름 · 규칙 그대로)
TIER_TXT = {"A": "세 겹 모두 — 본질 그대로 · ② 근거 맞다 · 시장 · 업종 몫으로 빠짐",
            "B": "세 겹(반반) — 본질 그대로 · ② 근거 맞다 · 빠진 몫의 ¼~¾ 가 회사 몫",
            "C": "본질 · 근거만 — 시장 탓 낙폭은 아님(안 빠짐 · 회사 탓 · 모름)",
            "D": "그 밖 — 본질 · 근거 가운데 하나라도 아니다 또는 모름"}
FIT_WORD = {"yes": "맞다", "no": "아니다", "unk": "모름", "half": "반반", "up": "안 빠짐"}
DROP_WORD = {"yes": "시장 · 업종 탓", "half": "반반", "no": "회사 탓", "up": "안 빠짐", "unk": "모름"}


def is_fin(ksic, basis=None):
    """금융(KSIC 64~66) 또는 가속도 원장 기준 지표가 영업이익(매출 줄 없음) — 휩쓸림.is_fin 과 같다(시험이 고정)."""
    return str(ksic or "").startswith(FIN_KSIC) or basis == "영업이익"


def is_hold(ksic, name):
    """지주(KSIC 649 · 715 또는 이름에 홀딩스 · 지주) — 휩쓸림.is_hold 와 같다."""
    return str(ksic or "").startswith(HOLD_KSIC) or bool(re.search(r"홀딩스|지주", name or ""))


def _unk(why):
    return {"v": "unk", "why": why}


def swept_rules_diff(swj):
    """덩달아 하락 표(result.json)의 규칙판이 SWEPT_RULES 와 다른 칸 — ['w 60 ≠ 120', …]. 같으면 []."""
    th = (swj or {}).get("th") or {}
    out = [] if (swj or {}).get("v") == SWEPT_RULES["v"] else ["v %s ≠ %s" % ((swj or {}).get("v"), SWEPT_RULES["v"])]
    for k, want in SWEPT_RULES.items():
        if k == "v":
            continue
        got = th.get(k)
        same = (list(got) == want) if isinstance(want, list) and isinstance(got, (list, tuple)) else (got == want)
        if not same:
            out.append("%s %s ≠ %s" % (k, got, want))
    return out


def fs_none_why(points, t):
    """fin_summary 가 None 일 때 까닭 — 원장 없음 · 원장에 자료 분기 없음(val_input 과 같은 가름) · 그날 알던 분기 없음."""
    if not points:
        return "가속도 원장 없음"
    if not any(p.get("fs") for p in points):
        return "원장에 자료 분기 없음(결산월이 달라 못 쌓음 · 리츠 등)"
    return "그날(%s) 알던 원장 분기 없음 — 기준일이 모두 뒤" % t


def _qend_n(n):
    """분기 번호 n(= 연도 × 4 + 분기 − 1, 가속도 원장) → 분기 말 'YYYYMMDD'(휩쓸림.qend)."""
    y, q = n // 4, n % 4 + 1
    return "%04d%02d%02d" % (y, 3 * q, (31, 30, 30, 31)[q - 1])


def fin_summary(points, t, fin=False, hold=False, stale=FIT_STALE):
    """그날 t('YYYYMMDD')에 알던 가속도 원장 숫자 — 기준일 ≤ t 인 점만(정정으로 뒤에 바뀐 값은 그날 몰랐다, 휩쓸림.known_points 와 같은 거름).
    돌려줌 {lab, n, known, qend, stale, ni, ni4, op, rev, eq, opm, roe, revs, fin, hold} · 점이 없으면 None.
      ni / ni4 = 마지막 분기 L / L−4 의 지배순이익 4분기 합(네 분기 다 알 때만 · 분할 신설 첫 기간(stub)이 끼면 없음 — 원장 매출_TTM 과 같은 규칙)
      op · rev = 영업이익 · 매출액 4분기 합(L) — 지배순이익처럼 그날 알던 네 분기로 더한다(2026-12-17: 전엔 원장 영업이익_TTM · 매출_TTM 을 그대로 읽어
                 뒤에 정정된 앞 분기가 과거 검증에 섞였다. 원장 합과 같은 규칙 — 매출액 0 · 빠짐 · stub 이면 없음)
      eq = 자본총계(L, 비지배 포함), opm = op ÷ rev(매출 > 0 일 때), roe = ni ÷ eq(자본 ≤ 0 이면 없음)
      revs = [매출 4분기 합(L − k) for k in 0..7] — 업황(L, L−1, L−2, L−3 각각을 4분기 앞과 견준다), 모르는 분기는 None.
      hold 는 기록만 — 경쟁력 규칙에 안 쓴다(2026-12-17)."""
    kp = sorted((p for p in points or () if p.get("n") is not None and str(p.get("기준일") or "")[:8] and str(p.get("기준일"))[:8] <= str(t)),
                key=lambda p: p["n"])
    if not kp:
        return None
    by = {p["n"]: p for p in kp}
    last = kp[-1]
    n = last["n"]

    def ttm(m, key, nz=False):
        w = [by.get(j) for j in range(m - 3, m + 1)]
        if any(x is None or _f(x.get(key)) is None or (nz and not _f(x.get(key))) or "stub" in (x.get("품질") or []) for x in w):
            return None
        return sum(_f(x[key]) for x in w)

    def val(m, key):
        x = by.get(m)
        return None if x is None else _f(x.get(key))
    ni, ni4 = ttm(n, "지배순이익"), ttm(n - 4, "지배순이익")
    op, rev, eq = ttm(n, "영업이익"), ttm(n, "매출액", True), val(n, "자본총계")
    opm = op / rev * 100 if (op is not None and rev and rev > 0) else None
    roe = ni / eq * 100 if (ni is not None and eq and eq > 0) else None
    qe = _qend_n(n)
    try:
        st_ = (_d8(t) - _d8(qe)).days > stale
    except (TypeError, ValueError):
        st_ = True
    return {"lab": last.get("label"), "n": n, "known": str(last.get("기준일"))[:8], "qend": qe, "stale": st_,
            "ni": ni, "ni4": ni4, "op": op, "rev": rev, "eq": eq, "opm": opm, "roe": roe,
            "revs": [ttm(n - k, "매출액", True) for k in range(8)], "fin": bool(fin), "hold": bool(hold)}


def _ind_ok(fs):
    return bool(fs) and not fs["stale"] and not fs["fin"] and all(r is not None for r in fs["revs"])


def industry_totals(fsums, sec_of):
    """업황 동료 합 — {KSIC 2자리: {n, cur[4], prev[4], who}}: 그 업종에서 8분기 매출 4분기 합을 다 아는(낡지 않은 · 금융 아닌) 회사의
    매출_TTM(L−k) 합(cur[k])과 4분기 앞 합(prev[k]). 동료마다 자기 마지막 분기 L 에서 센다. fsums = {code: fin_summary}, sec_of = {code: KSIC 2자리}."""
    out = {}
    for cd, fs in fsums.items():
        s = sec_of.get(cd)
        if not s or not _ind_ok(fs):
            continue
        g = out.setdefault(s, {"n": 0, "cur": [0.0] * 4, "prev": [0.0] * 4, "who": set()})
        g["n"] += 1
        g["who"].add(cd)
        for k in range(4):
            g["cur"][k] += fs["revs"][k]
            g["prev"][k] += fs["revs"][k + 4]
    return out


def industry_ranks(fsums, sec_of):
    """경쟁력 묶음 — {KSIC 2자리: {opm: 정렬한 영업이익률들, roe: 정렬한 ROE 들}} — 낡지 않은 회사만, 영업이익률은 금융 빼고(G-3 — 금융은 ROE 하나)."""
    out = {}
    for cd, fs in fsums.items():
        s = sec_of.get(cd)
        if not s or not fs or fs["stale"]:
            continue
        g = out.setdefault(s, {"opm": [], "roe": []})
        if fs["opm"] is not None and not fs["fin"]:
            g["opm"].append(fs["opm"])
        if fs["roe"] is not None:
            g["roe"].append(fs["roe"])
    for g in out.values():
        g["opm"].sort()
        g["roe"].sort()
    return out


def _mid_pct(v, sv):
    """가운데 자리 백분위 — 같은 값은 가운데로(저평가 점수와 같은 식)."""
    return (bisect.bisect_left(sv, v) + bisect.bisect_right(sv, v)) / 2.0 / len(sv) * 100


def su_of(syn):
    """② 수주 — 믿을 수 있는 잔고(시너지 reliable)에서 북투빌 ≥ 1 · 단계 둔화 아님. 믿을 수 있는 잔고가 없으면 모름."""
    if not syn or not syn.get("reliable"):
        return _unk("믿을 수 있는 수주 잔고 없음")
    btb = _f(syn.get("btb"))
    if syn.get("stage") == STAGE_SLOW:
        return {"v": "no", "why": "단계 둔화" + ((" · 북투빌 %.2f배" % btb) if btb is not None else ""), "btb": btb}
    if btb is None:
        return _unk("북투빌을 모름 · 단계 %s" % (syn.get("stage") or "—"))
    return {"v": "yes" if btb >= FIT_BTB else "no", "why": "북투빌 %.2f배(1 이상 = 잔고가 쌓인다) · 단계 %s" % (btb, syn.get("stage") or "—"), "btb": btb}


def ind_of(code, fs, sec2, tots):
    """② 업황(G-2) — 같은 KSIC 2자리 동료(자기 제외 5곳↑) 매출 4분기 합의 합이 최근 4분기 연속 1년 전보다 크다 **그리고** 자기 매출 4분기 합도.
    동료 아니다 → 아니다 · 동료 모름 → 모름 · 동료 맞다 → 자기 맞다/아니다/모름. 금융은 모름."""
    if fs and fs.get("fin"):
        return _unk("금융 — 매출 합으로 업황을 재지 않음")
    g = (tots or {}).get(sec2) if sec2 else None
    if not g:
        return _unk("업종 코드 없음" if not sec2 else "업종 동료 매출이 없음")
    n, cur, prev = g["n"], list(g["cur"]), list(g["prev"])
    if code in g["who"]:
        n -= 1
        cur = [cur[k] - fs["revs"][k] for k in range(4)]
        prev = [prev[k] - fs["revs"][k + 4] for k in range(4)]
    if n < FIT_PEERS:
        return {"v": "unk", "why": "업종 동료 %d곳 — 5곳 미만" % n, "peers": n}
    up = sum(1 for k in range(4) if cur[k] > prev[k])
    pg = (cur[0] / prev[0] - 1) * 100 if prev[0] > 0 else None
    base = {"peers": n, "peer_up": up, "peer_g": pg}
    if up < 4:
        return dict(base, v="no", why="업종 동료 %d곳 매출 합 — 최근 4분기 가운데 %d분기만 1년 전보다 큼" % (n, up))
    head = "업종 동료 %d곳 매출 합 4분기 연속 ↑(마지막 %s)" % (n, _pct_txt(pg))
    if not fs or fs["stale"] or any(r is None for r in fs["revs"]):
        return dict(base, v="unk", why=head + " · 자기 매출 8분기를 모름")
    own = sum(1 for k in range(4) if fs["revs"][k] > fs["revs"][k + 4])
    og = (fs["revs"][0] / fs["revs"][4] - 1) * 100 if fs["revs"][4] else None
    base.update(own_up=own, own_g=og)
    if own < 4:
        return dict(base, v="no", why=head + " · 자기 매출 4분기 합은 %d분기만 1년 전보다 큼" % own)
    return dict(base, v="yes", why=head + " · 자기도 4분기 연속 ↑(%s)" % _pct_txt(og))


def top_of(fs, sec2, ranks, why=None):
    """② 경쟁력(G-3) — 같은 KSIC 2자리(자기 포함 5곳↑) 안 영업이익률 · ROE 가운데 자리 백분위가 둘 다 ≥ 90(금융은 ROE 하나).
    why = fs 가 None 일 때 까닭(fs_none_why). 글의 '상위 N%' 는 올림(문턱 못 넘은 값이 '상위 10%' 로 안 보이게) · N곳은 지표마다 순위 표본 수."""
    if not fs:
        return _unk(why or "가속도 원장 없음")
    if fs["stale"]:
        return _unk("마지막 분기 %s — 200일 넘게 지남" % (fs.get("lab") or "—"))
    g = (ranks or {}).get(sec2) if sec2 else None
    if not g:
        return _unk("업종 코드 없음")
    keys = ("roe",) if fs.get("fin") else ("opm", "roe")
    nm = {"opm": "영업이익률", "roe": "ROE"}
    pc = {}
    for k in keys:
        v, sv = fs.get(k), g[k]
        if v is None:
            return _unk("%s 모름" % nm[k] + (" — 자본 ≤ 0 또는 순이익 4분기 합 없음" if k == "roe" else " — 매출 · 영업이익 4분기 합 없음(또는 매출 ≤ 0)"))
        if len(sv) < FIT_PEERS:
            return {"v": "unk", "why": "업종 안 %s 잰 곳 %d — 5곳 미만" % (nm[k], len(sv)), "n": len(sv)}
        pc[k] = _mid_pct(v, sv)
    ok = all(pc[k] >= FIT_TOP for k in keys)
    txt = " · ".join("%s %.1f%%(%d곳 가운데 상위 %d%%)" % (nm[k], fs[k], len(g[k]), max(1, math.ceil(100 - pc[k] - 1e-9))) for k in keys)
    return {"v": "yes" if ok else "no", "why": "업종 안 %s — 상위 10%% 안%s" % (txt, "" if ok else " 아님"),
            "opm_p": pc.get("opm"), "roe_p": pc.get("roe"), "n": len(g["roe"]), "n_opm": len(g["opm"]) if "opm" in keys else None}


def drop_of(row, r_win=None):
    """③ 시장 탓 낙폭 — row = 덩달아 하락 결과 행(cls · r · mkt_p · sec_p · own_p · share, 휩쓸림 규칙 그대로) 또는 None.
    표에 없으면 같은 창(win_from~asof) 수익률 r_win(%)로 가른다: −20% 위 = 안 빠짐 · 아래 = 모름(표에 없다고 '안 빠짐'으로 단정하지 않는다) · 시세 없음 = 모름."""
    if row:
        r, cls = _f(row.get("r")), row.get("cls")
        if cls in ("swept", "mixed", "own"):
            v = {"swept": "yes", "mixed": "half", "own": "no"}[cls]
            mkt, sec, own, sh = _f(row.get("mkt_p")), _f(row.get("sec_p")), _f(row.get("own_p")), _f(row.get("share"))
            why = "120거래일 %s = 시장 %s · 업종 %s · 회사 %s" % (_pct_txt(r), _pct_txt(mkt), _pct_txt(sec), _pct_txt(own))
            if sh is not None:                # 갈래와 어긋나지 않게 소수 한 자리 — 반반은 25.1~74.9%(0.747 이 '75%' 로 찍혀 회사 탓처럼 읽혔다, 2026-12-17)
                pc_ = round(sh * 100, 1)
                pc_ = min(25.0, pc_) if cls == "swept" else max(75.0, pc_) if cls == "own" else min(74.9, max(25.1, pc_))
                why += " — 회사 몫 %.1f%%" % pc_
            return {"v": v, "cls": cls, "r": r, "mkt": mkt, "sec": sec, "own": own, "share": sh, "why": why + "(¼ 이하 시장 · 업종 탓 · ¾ 이상 회사 탓)"}
        if r is not None and r > FIT_DROP:
            return {"v": "up", "r": r, "why": "120거래일 %s — −20%% 안" % _pct_txt(r)}
    r = _f(r_win)
    if r is None:
        return _unk("120거래일 창 시세 · 베타 없음")
    if r > FIT_DROP:
        return {"v": "up", "r": r, "why": "120거래일 %s — −20%% 안" % _pct_txt(r)}
    return {"v": "unk", "r": r, "why": "120거래일 %s 빠졌는데 덩달아 하락 표에 없음(상장 1년 미만 · 베타 창 없음 등) — 시장 탓인지 모름" % _pct_txt(r)}


def fit_inputs(code, fs, sec2, tots, ranks, drop_row=None, r_win=None, fs_why=None):
    """회사 하나의 세 겹 재료 — string 입력에 합친다(inp.update). 서버와 과거 검증이 같은 함수. fs_why = fs 가 None 인 까닭(fs_none_why)."""
    return {"fs": fs, "fs_why": fs_why, "sec2": sec2, "ind": ind_of(code, fs, sec2, tots), "top": top_of(fs, sec2, ranks, fs_why), "drop": drop_of(drop_row, r_win)}


def body_of(fs, gates, why=None):
    """① 본질 — 아니다: 빨간불(위험 · 둔화 — G-1) · 지배순이익 4분기 합 ≤ 0 · 영업이익 4분기 합 ≤ 0(매출 줄이 있는 회사 = 금융 아님 또는 매출 4분기 합을 앎) · 지배순이익 4분기 합 1년 −5% 넘게 줄었다.
    모름: 원장 없음 · 마지막 분기가 200일 넘게 앞 · 4분기 합(매출 줄이 있으면 영업이익도) 또는 1년 전 4분기 합을 모름. 맞다: 그 밖.
    why = fs 가 None 일 때 까닭(fs_none_why). −5% 는 맞다(경계 — 부동소수로 −5.000000000000004 가 되지 않게 6자리로 견준다)."""
    red = [g for g in gates or () if g.get("key") in BODY_GATES]
    if red:
        return {"v": "no", "why": "빨간불 " + " · ".join(g["name"] for g in red)}
    if not fs:
        return _unk(why or "가속도 원장 없음")
    if fs["stale"]:
        return _unk("마지막 분기 %s — 200일 넘게 지남" % (fs.get("lab") or "—"))
    ni, ni4, op = fs["ni"], fs["ni4"], fs["op"]
    if ni is None:
        return _unk("지배순이익 4분기 합을 모름(%s)" % (fs.get("lab") or "—"))
    if ni <= 0:
        return {"v": "no", "why": "지배순이익 4분기 합 적자(%s)" % fs.get("lab")}
    # 매출 줄이 있는 회사 = 금융 아님(매출 합이 None 이어도 — 매출 0 · 빠진 분기) 또는 매출 4분기 합을 앎(금융 분류 지주 · 증권 · 창투도) — 2026-12-17
    # 판정 순서: 이 '모름' 가지가 뒤의 '−5% 넘게 줄었다 → 아니다' 보다 먼저 끝난다(설계 문서 §1 덧글).
    rev_line = not fs.get("fin") or fs.get("rev") is not None
    if op is None and rev_line:                       # 등록 글: 4분기 합을 모르면 모름(전엔 건너뛰어 지배순이익만으로 맞다가 날 수 있었다)
        return _unk("흑자 · 영업이익 4분기 합을 모름(%s)" % fs.get("lab"))
    if op is not None and rev_line and op <= 0:
        return {"v": "no", "why": "영업이익 4분기 합 적자(%s)" % fs.get("lab")}
    if ni4 is None:
        return _unk("흑자 · 1년 전 지배순이익 4분기 합을 모름(%s)" % fs.get("lab"))
    if ni4 <= 0:
        return {"v": "yes", "why": "흑자 전환 — 1년 전 지배순이익 4분기 합은 적자(%s)" % fs.get("lab")}
    gr = (ni / ni4 - 1) * 100
    if round(gr, 6) < TH["ni"]:
        return {"v": "no", "why": "지배순이익 4분기 합 1년 %s(−5%% 밑, %s)" % (_pct_txt(gr), fs.get("lab")), "ni_g": gr}
    return {"v": "yes", "why": "흑자 · 지배순이익 4분기 합 1년 %s(%s)" % (_pct_txt(gr), fs.get("lab")), "ni_g": gr}


def tier_of(body, ground, drop):
    """묶음 — A 세 겹 모두 · B 세 겹(낙폭 반반) · C 본질 · 근거만 · D 그 밖."""
    if body == "yes" and ground == "yes":
        return "A" if drop == "yes" else "B" if drop == "half" else "C"
    return "D"


def fit_of(inp, gates=None):
    """세 겹 판정 {body, ground{v, su, ind, top}, drop, tier}. ② = 셋 가운데 하나라도 맞다면 맞다 · 셋 다 모르면 모름 · 그 밖 아니다.
    inp 에 fs · ind · top · drop 이 없으면(옛 호출 · 시험) 그 칸은 모름 → 묶음 D."""
    gates = gates_of(inp) if gates is None else gates
    body = body_of(inp.get("fs"), gates, inp.get("fs_why"))
    parts = {"su": su_of(inp.get("syn")), "ind": inp.get("ind") or _unk("업황 재료 없음"), "top": inp.get("top") or _unk("경쟁력 재료 없음")}
    vs = [p["v"] for p in parts.values()]
    gv = "yes" if "yes" in vs else ("unk" if all(v == "unk" for v in vs) else "no")
    drop = inp.get("drop") or _unk("낙폭 재료 없음")
    return {"body": body, "ground": dict(parts, v=gv), "drop": drop, "tier": tier_of(body["v"], gv, drop["v"])}


def string(inp):
    """회사 하나의 신호 줄. inp = {code, name, exp, syn, earn, text, gap, val, dip, chain, chart, rep, risk, mine, fs, ind, top, drop, …} — 키마다 위 bead_* · fit 재료(없으면 None).
    돌려줌 {beads{key: 신호}, k(근거 켜짐 수), k_ref(참고 켜짐 수), n_known(근거 관측 가능 수), gates[], gated(bool), fit, tier, rank_key}.
    순위(VERSION 2) = 묶음 → 빨간불 → K → 참고 수 → 시총."""
    beads = {
        "exp": bead_exp(inp.get("exp")), "su": bead_su(inp.get("syn")), "earn": bead_earn(inp.get("earn")), "text": bead_text(inp.get("text")),
        "gap": bead_gap(inp.get("gap")), "val": bead_val(inp.get("val")), "dip": bead_dip(inp.get("dip")), "chain": bead_chain(inp.get("chain")),
        "chart": bead_chart(inp.get("chart")), "rep": bead_rep(inp.get("rep")),
    }
    k = sum(1 for key in BASE_KEYS if beads[key]["on"])
    k_ref = sum(1 for key in REF_KEYS if beads[key]["on"])
    n_known = sum(1 for key in BASE_KEYS if beads[key]["known"])
    gates = gates_of(inp)
    fit = fit_of(inp, gates)
    cap_rank = inp.get("cap_rank")
    return {"beads": beads, "k": k, "k_ref": k_ref, "n_known": n_known, "gates": gates, "gated": bool(gates), "fit": fit, "tier": fit["tier"],
            "rank_key": (TIER_ORDER[fit["tier"]], bool(gates), -k, -k_ref, cap_rank if isinstance(cap_rank, int) else 10 ** 6, str(inp.get("code") or ""))}


# ---------------------------------------------------------------- 해석 — 신호마다 숫자 한 줄
def _pct_txt(v, d=0):
    return "—" if v is None else ("%+." + str(d) + "f%%") % v


def _md(d):
    """'YYYYMMDD' → 'MM-DD'."""
    d = str(d or "")
    return d[4:6] + "-" + d[6:8] if len(d) == 8 else "—"


def _pick_txt(lead, p):
    """'내 기록' 한 조각 — 처음 뽑힌 날부터 지금까지(서버가 넘긴 기록 채점 picks 그대로: 진입 = 다음 거래일 종가 · 분할 보정 · 비용 전)."""
    s = "%s %s%s" % (lead, _md(p.get("first")), ("(" + " · ".join(p["pats"]) + ")") if p.get("pats") else "")
    now, n = p.get("now"), "기록 %d일" % (p.get("n") or 0)
    if now:
        ex = ("전 종목 중앙 대비 %sp" % _pct_txt(now[1], 1)) if now[1] is not None else "전 종목 대비 없음"
        s += " → %s 종가부터 %s까지 %s(%s, %d거래일, %s)" % (_md(p.get("entry_d")), _md(p.get("to")), _pct_txt(now[0], 1), ex, now[2], n)
    elif p.get("noprice"):
        s += " — 주가 없음(%s)" % n
    else:
        s += " — 아직 진입 전, 첫 숫자 %s(%s)" % (_md(p.get("due")), n)
    return s + (" · 거래 끊김" if p.get("stalled") else "")


def _line(key, b, inp):
    nm = BEAD_BY[key]["name"]
    mark = "●" if b["on"] else ("◌" if not b["known"] else "○")
    if key == "exp":
        if not b["known"]:
            body = ("수출 추적 결과를 못 읽음 — " + b["err"]) if b.get("err") else ("통관 자료 끊김 — " + b["cut"]) if b.get("cut") else \
                "통관 통로 없음(공장 · 품목이 관세청 집계와 안 맞음)"
        else:
            body = "%s단서%s — 아직 공시 안 된 %s 통관 %s(%s)" % (b.get("grade") or "", "" if b["on"] else " 아님", b.get("q") or "분기", _pct_txt(b.get("cur")), b.get("months") or "")
            if b.get("tier"):
                body += " · 수출 선행 " + b["tier"]
    elif key == "su":
        if not b["known"]:
            body = "잔고를 믿을 수 없거나 없다" + ((" · 단계 " + b["stage"]) if b.get("stage") else "")
        else:
            body = "수주 부분 %d점(상⅓ = 67↑)" % round(b["p"])
            if b.get("btb") is not None:
                body += " — 북투빌 %.1f배" % b["btb"]
            if b.get("cover_chg") is not None:
                body += " · 잔고/연매출 1년 %+.1f년" % b["cover_chg"]
            body += " · 단계 %s" % (b.get("stage") or "—")
            if b.get("stage") == STAGE_SLOW:
                body += "(둔화라 켜지 않음)"
    elif key == "earn":
        if not b["known"]:
            body = "금융 · 지주이거나 분기 숫자가 없다(탑픽 적격 밖)"
        else:
            parts = []
            if b.get("A"):
                parts.append("흑자 전환" if b.get("turn") and (b.get("op_yoy") is None) else "영업이익 YoY %s · 매출 %s" % (_pct_txt(b.get("op_yoy")), _pct_txt(b.get("rev_yoy"))))
            if b.get("B"):
                parts.append("TTM 영업이익 신고점" + ((" (%+.0f%%)" % b["ttm_g"]) if b.get("ttm_g") is not None else ""))
            if not parts:
                parts.append("영업이익 YoY %s · 매출 %s — A(+20 · +5) 도 B(신고점) 도 아님" % (_pct_txt(b.get("op_yoy")), _pct_txt(b.get("rev_yoy"))))
            body = " · ".join(parts) + ((" (%s)" % b["label"]) if b.get("label") else "")
    elif key == "text":
        if not b["known"]:
            body = b.get("why") or "견줄 직전 보고서가 없다"
        else:
            body = "%s %s 평소 대비 %.1f× (%s)" % (b.get("stamp") or "", b.get("label") or "보고서", b["x"], b.get("tier") or "—")
            if b.get("gist"):
                body += " — " + b["gist"]
    elif key == "gap":
        if not b["known"]:
            body = "TTM 이익률 1년 변화 또는 1년 주가를 모른다"
        else:
            g_ = inp.get("gap") or {}
            body = "이익률 1년 %+.1f%%p · 주가 1년 %+.0f%% (%s%s)" % (b["dm"], b["dp"], b.get("label") or "",
                                                                 (" · 분기 말 %s 종가" % _md(g_["pd"])) if g_.get("pd") else "")
            if g_.get("pd_day") and b.get("dp_day") is not None:     # 자홍 다리(VERSION 3) — 판정일 종가
                body += " · 판정일 %s 종가 1년 %+.0f%%" % (_md(g_["pd_day"]), b["dp_day"])
            body += {"blue": " — 파랑(이익률↑ · 주가↓)", "magenta": " — 자홍(이익률↓ · 주가↑, 빨간불)"}.get(b.get("color"), " — 엇갈리지 않음")
    elif key == "val":
        if not b["known"]:
            body = b.get("why") or "PER 자기 역사 없음(적자 · 표본 8분기 미만)"
            if b.get("per") is not None and not b.get("why"):
                body += " — PER %.1f배" % b["per"]
        else:
            body = "PER %.1f배 — 자기 과거 PER 가운데 %d%% 자리(30 이하 = 싸다)" % (b["per"], round(b["pct"]))
            if b.get("q") or b.get("date"):
                body += " · EPS %s · %s 종가" % (b.get("q") or "—", _md(b.get("date")))
    elif key == "dip":
        o = b.get("out")
        dd = ("52주 고점 대비 %+.0f%%" % b["dd"]) if b.get("dd") is not None else None
        if o == "up" or (not o and not b.get("fell", True)):
            body = (dd + " — −25% 안 빠짐(저평가 후보 밖)") if dd else "52주 고점 −25% 안 빠짐(저평가 후보 밖)"
        elif o:
            why = {"ni": "순이익 1년 %s(−5%% 밑, 이익 못 지킴)" % _pct_txt(b.get("ni_yoy")),
                   "ni?": "순이익 1년 변화를 못 잼(1년 전 적자이거나 자료 없음 — 이익 지킴을 확인 못 함)",
                   "loss": "적자(최근 4분기 주당순이익 ≤ 0 — PER 없음)",
                   "per": "PER %s배 — 200배 넘음" % ("%.0f" % b["per"] if b.get("per") is not None else "—"),
                   "?": "까닭은 다음 저평가 계산부터 보인다",
                   "fin": "재무 표를 못 읽어 저평가가 재지 못함",
                   "stale": "최근 두 분기 순이익 · EPS 가 없어 저평가가 재지 못함" + ((" (마지막 %s)" % b["lab"]) if b.get("lab") else ""),
                   "nodata": "주가 또는 DART 회사 코드가 없어 저평가가 재지 못함",
                   "univ": "저평가 계산에 없는 회사"}.get(o, o)
            if o in DIP_OUT_KNOWN:
                body = ((dd + " 빠졌지만 ") if dd else "") + "저평가 후보 밖 — " + why
            else:
                body = ((dd + " 빠졌는데 ") if dd else "") + why
        else:
            body = "저평가 %s" % (b.get("tier") or "—")
            if b.get("score") is not None:
                body += " 점수 %d" % round(b["score"])
            if b.get("dd") is not None:
                body += " · 52주 고점 대비 %+.0f%%" % b["dd"]
            if b.get("ni_yoy") is not None:
                body += " · 순이익 1년 %+.0f%%" % b["ni_yoy"]
            if b.get("red"):
                body += " · 빨간불: " + " · ".join(b["red"][:2])
            elif b.get("why") and b.get("tier") != "저평가":
                body += " · " + " · ".join(b["why"])
    elif key == "chain":
        if not b["known"]:
            body = "매출처 표에 이어지는 상장 고객(비중 10%↑)이 없다"
        else:
            if b["on"]:
                body = "고객 " + " · ".join("%s(매출의 %.0f%%, 3개월 상위 %d%%)" % (h.get("name") or h["code"], h["pct"] or 0, max(1, round(100 - (h["p3"] or 0)))) for h in b["hits"][:3]) + " 가 올랐다"
            else:
                body = "상장 고객 " + " · ".join("%s(%.0f%%%s)" % (c.get("name") or c["code"], c["pct"] or 0, (", 3개월 자리 %d" % round(c["p3"])) if c.get("p3") is not None else "") for c in b["custs"][:3]) + " — 아직 안 올랐다"
            if b.get("year"):
                body += " (%s 매출처 표)" % b["year"]
    elif key == "chart":
        body = "스캔 일지 없음" if not b["known"] else (("최근 스캔: " + " · ".join("%s%s(%s)" % (r.get("pattern") or "", (" " + r["stage"]) if r.get("stage") else "", r.get("asof") or "") for r in b["rows"])) if b["on"] else "최근 7일 스캔에 없음")
    elif key == "rep":
        body = "리포트 모음이 아직 안 데워졌다" if not b["known"] else ("증권사 %d곳 목표가 평균 상승여력 %s" % (b["n"], _pct_txt(b.get("up"))) if b.get("n") else "180일 안 목표가 낸 증권사 없음")
    else:
        body = ""
    return [mark + " " + nm, body + " [%s]" % BEAD_BY[key]["tab_name"]]


def explain(row):
    """[[신호, 내용], …] — 머리 한 줄(근거 n/m · 참고 n · 빨간불) → 신호 열 개(정보 순서) → 빨간불 → 내 기록. 숫자는 모두 입력 재료 값."""
    s = row.get("string") or string(row)
    B = s["beads"]
    head = "근거 신호 %d개 켜짐(관측 가능 %d/%d) · 참고 %d개" % (s["k"], s["n_known"], len(BASE_KEYS), s["k_ref"])
    head += (" · 빨간불 " + " · ".join(g["name"] for g in s["gates"])) if s["gates"] else " · 빨간불 없음"
    out = [["요약", head]]
    f = s.get("fit")
    if f:                                 # 세 겹(VERSION 2) — 묶음 · ① 본질 · ② 근거 셋 · ③ 왜 빠졌나
        out.append(["묶음 " + f["tier"], TIER_TXT[f["tier"]]])
        bw = f["body"]["why"]           # 빨간불이 까닭이면 그 빨간불의 탭(위험 = 저평가 · 둔화 = 호재기업), 아니면 가속도 원장(2026-12-17 검토 ui-07)
        bt = [GATE_TAB[g["key"]] for g in s["gates"] if g["key"] in BODY_GATES] if bw.startswith("빨간불") else ["가속도"]
        out.append(["① 본질 " + FIT_WORD[f["body"]["v"]], bw + (" [%s]" % " · ".join(bt) if bt else "")])
        g = f["ground"]
        for key, nm, tab in (("su", "수주", "호재기업"), ("ind", "업황", "가속도"), ("top", "경쟁력", "가속도")):
            out.append(["② %s %s" % (nm, FIT_WORD[g[key]["v"]]), g[key]["why"] + " [%s]" % tab])
        out.append(["③ 왜 빠졌나 — " + DROP_WORD[f["drop"]["v"]], f["drop"]["why"] + " [덩달아 하락]"])
    for b in BEADS:
        out.append(_line(b["key"], B[b["key"]], row))
    for g in s["gates"]:
        out.append(["빨간불 " + g["name"], g["why"]])
    m = row.get("mine") or {}
    if m:
        bits = [t for ok, t in ((m.get("watch"), "관심 장부에 있다"), (m.get("hold"), "보유 중")) if ok]
        pk = m.get("pick") or {}
        for k, lead in (("v", "저평가로 처음 뽑힌"), ("t", "차트 발굴에 처음 잡힌")):
            if pk.get(k):
                bits.append(_pick_txt(lead, pk[k]) + " [기록 채점]")
        if bits:
            out.append(["내 기록", " · ".join(bits)])
    return out


def counts(rows):
    """신호마다 {on, known} 수 · K 분포 — 화면 설명 띠."""
    per = {b["key"]: {"on": 0, "known": 0} for b in BEADS}
    gates = {g["key"]: 0 for g in GATES}
    kd = {}
    tiers = {t: 0 for t in TIER_ORDER}
    fit = {k: {} for k in ("body", "ground", "su", "ind", "top", "drop")}
    for r in rows:
        s = r["string"]
        for k, b in s["beads"].items():
            per[k]["on"] += b["on"]
            per[k]["known"] += b["known"]
        for g in s["gates"]:
            gates[g["key"]] += 1
        kd[s["k"]] = kd.get(s["k"], 0) + 1
        f = s.get("fit")
        if f:
            tiers[f["tier"]] += 1
            for k, v in (("body", f["body"]["v"]), ("ground", f["ground"]["v"]), ("su", f["ground"]["su"]["v"]), ("ind", f["ground"]["ind"]["v"]),
                         ("top", f["ground"]["top"]["v"]), ("drop", f["drop"]["v"])):
                fit[k][v] = fit[k].get(v, 0) + 1
    return {"beads": per, "gates": gates, "k": {str(k): v for k, v in sorted(kd.items())}, "tier": tiers, "fit": fit}


# ---------------------------------------------------------------- 주가 단면 — 모든 회사를 한 날(기준일)에 맞춘다 (2026-12-16)
# 예전엔 밸류체인 지도의 단면(.cache/vcmap/_xs.json)을 빌려 썼다 — 그 탭을 열 때만 다시 만들어 11-03 에 굳었고, 가장 흔한 마지막 날에
# 봉이 없는 회사(그날 늦게 받은 파일 287곳)는 수익률 자리가 비었다(사슬의 고객 자리 · 표 3개월 자리). 이제 신호판이 계산할 때마다 가격 파일로 만든다.
XS_LIVE_DAYS = 14      # 기준일 고르기 — 가장 늦은 마지막 봉에서 14일 안에 봉이 있는 회사만 센다(상장폐지 · 오래 정지 뺌)
XS_SHARE = 0.9         # 기준일 = 그 회사들의 90% 가 봉을 가진 가장 늦은 날
XS_STALE_DAYS = 7      # 마지막 봉이 기준일보다 7일 넘게 앞선 회사(거래 정지) — 수익률 자리(p1 · p3 · p6) 없음
XS_RECENT_DAYS = 120   # 기준일 닻 검사의 모수 — 가장 늦은 마지막 봉에서 120일 안에 봉이 있는 파일(오래전 상장폐지 뺌)


def _d8(d):
    return dt.datetime.strptime(str(d), "%Y%m%d").date()


def _shift8(d8, days):
    """'YYYYMMDD' 에서 days 일 앞(밸류체인_지도._shift 와 같다)."""
    return (_d8(d8) - dt.timedelta(days=days)).strftime("%Y%m%d")


def xs_date(lasts, live_days=XS_LIVE_DAYS, share=XS_SHARE):
    """단면 기준일 — lasts = 회사마다 마지막 봉 날짜('YYYYMMDD'). 가장 늦은 날에서 live_days 안인 회사 가운데 share 가 봉을 가진 가장 늦은 날.
    파일이 반쯤만 새로 받아진 때(12-16 밤: 12-16 봉 493곳 · 12-15 607곳)엔 그날이 아니라 거의 모두가 가진 앞날을 고른다. 없으면 None.
    창의 닻(가장 늦은 마지막 봉)은 그 창 안 회사가 최근 파일(닻 후보 가운데 가장 늦은 날에서 XS_RECENT_DAYS 안)의 과반일 때만 쓴다 — 아니면 다음 늦은 날로
    (2026-12-17 검토: 15일 넘게 꺼졌다 켜 몇 곳만 새로 받은 순간 그 몇 곳의 날을 기준일로 골라 그들끼리 자리를 매겼다)."""
    ls = sorted((str(d) for d in lasts if d), reverse=True)
    if not ls:
        return None
    base = sum(1 for d in ls if d >= _shift8(ls[0], XS_RECENT_DAYS))
    live = ls
    for a in sorted(set(ls), reverse=True):
        lo = _shift8(a, live_days)
        live = [d for d in ls if d >= lo]
        if 2 * len(live) > base:
            break
    return live[max(1, math.ceil(share * len(live))) - 1]


def xs_stats(series, D):
    """[(날짜, 보정 종가)] 날짜순 → 기준일 D 에 맞춘 {d, px, hi, hd, dd, r1, r3, r6, r12} — 밸류체인_지도.px_stats 와 같은 칸 · 같은 식인데
    닻이 그 회사 마지막 봉이 아니라 D 다: px = D 또는 그 앞 마지막 종가, 52주 = D 부터 365일, n개월 = D 에서 30 · 91 · 182일 앞(그날 또는 그 앞 마지막 종가).
    D 앞 봉이 없으면 None."""
    ds = [x[0] for x in series]
    i = bisect.bisect_right(ds, D)
    if i == 0:
        return None
    ds, cs = ds[:i], [x[1] for x in series[:i]]
    lo = min(bisect.bisect_left(ds, _shift8(D, 365)), len(ds) - 1)     # 마지막 봉이 1년 넘게 앞이면 그 봉 하나
    hi_i = max(range(lo, len(cs)), key=lambda k: cs[k])
    out = {"d": ds[-1], "px": cs[-1], "hi": cs[hi_i], "hd": ds[hi_i], "dd": round((cs[-1] / cs[hi_i] - 1) * 100, 1) if cs[hi_i] else None}
    for n, k in (("r1", 30), ("r3", 91), ("r6", 182), ("r12", 365)):    # r12 = 판정일 1년(VERSION 3 에선 자홍 다리 · 주가 칸 — 파랑은 분기 말)
        j = bisect.bisect_right(ds, _shift8(D, k)) - 1
        out[n] = round((cs[-1] / cs[j] - 1) * 100, 1) if j >= 0 and cs[j] else None
    return out


def xs_build(series_by_code, D=None, stale_days=XS_STALE_DAYS):
    """{code: [(날짜, 보정 종가)] 날짜순} → {date, rows: {code: xs_stats + late · stale · p1 · p3 · p6}, n, n_late, n_stale}.
    D 를 안 주면 xs_date(마지막 봉들). late = 마지막 봉이 D 앞(그 뒤 거래 없음 · 늦은 파일), stale = stale_days 넘게 앞(거래 정지) — 자리 없음.
    자리 = stale 아닌 회사끼리 수익률 백분위(밸류체인_지도.xs_ranks 와 같은 식: 그 값 이하 비율 × 100 반올림)."""
    if D is None:
        D = xs_date([s[-1][0] for s in series_by_code.values() if s])
    rows = {}
    if not D:
        return {"date": None, "rows": rows, "n": 0, "n_late": 0, "n_stale": 0}
    cut = _shift8(D, stale_days)
    for cd, s in series_by_code.items():
        st = xs_stats(s, D) if s else None
        if st:
            st["late"], st["stale"] = st["d"] < D, st["d"] < cut
            rows[cd] = st
    for n in ("1", "3", "6"):
        vals = sorted(r["r" + n] for r in rows.values() if not r["stale"] and r.get("r" + n) is not None)
        for r in rows.values():
            v = r.get("r" + n)
            r["p" + n] = round(bisect.bisect_right(vals, v) / len(vals) * 100) if (vals and not r["stale"] and v is not None) else None
    return {"date": D, "rows": rows, "n": len(rows), "n_late": sum(1 for r in rows.values() if r["late"]),
            "n_stale": sum(1 for r in rows.values() if r["stale"])}


# ---------------------------------------------------------------- 값 재료 — 가속도 원장 + 단면 기준일 종가 (2026-12-16)
# 예전엔 풍경 캐시의 decide 를 옮겼다 — 988곳 가운데 950곳이 10-22 에 굳은 10-21 주가 ÷ 2026Q2 EPS 였다(풍경은 회사 화면을 열 때만 다시 그린다).
# 이제 DRK.now_per(서버가 단면 기준일까지 자른 가격 파일 · 바깥 호출 없음)로 잰다 — 시너지 감사 C02(시너지.value_now)와 같은 길 · 검증(최근 40분기)과 같은 창.
# 같은 날 · 같은 EPS 분기로 맞춰 풍경 decide 와 견주면 PER 중앙 차 0(73% 가 2% 안) · 켜짐 일치 602/644(2026-12-16 잼).
VAL_WIN = 40           # PER 자기 역사 창 — DRK.NOW_PCT_WIN · 시너지.VALUE_WIN 과 같다(tests 가 고정)


def val_input(points, now):
    """값 재료 {per, pct, n, date, q, why} — points = 가속도 원장, now = DRK.now_per 결과(단면 기준일 종가 ÷ 원장 마지막 분기 지배 EPS 4분기 합).
    n = PER_TTM 이력('cut' 아닌 양수, 마지막 VAL_WIN 개) 수. PER 이 없거나 이력이 8분기 미만이면 pct 없이 why 에 까닭."""
    hist = [p["PER_TTM"] for p in points or () if (p.get("PER_TTM") or 0) > 0 and "cut" not in (p.get("품질") or [])][-VAL_WIN:]
    out = {"per": None, "pct": None, "n": len(hist), "date": (now or {}).get("date"), "q": (now or {}).get("eps_label"), "why": None}
    if not now:
        if not points:
            out["why"] = "가속도 원장 없음 — 가속도 탭에서 쌓으면 잰다"
        elif not any(p.get("fs") for p in points):
            out["why"] = "원장에 자료 분기 없음(결산월이 달라 못 쌓음 · 리츠 등) — 값을 잴 수 없다"
        else:
            out["why"] = "가속도 원장으로 지금 PER 을 못 셈(계산 오류)"
    elif now.get("stale"):
        out["why"] = "원장을 쌓은 뒤 주가 자료가 다시 보정됨(분할 · 병합) — 가속도 원장을 다시 쌓으면 잰다"
    elif now.get("per") is None:
        out["why"] = now.get("reason") or "PER 없음"
    else:
        out["per"] = now["per"]
        if now.get("pct") is None or len(hist) < TH["val_n"]:
            out["why"] = "PER 이력 %d분기 — 8분기 미만이라 자기 역사 자리 없음 · PER %.1f배" % (len(hist), now["per"])
        else:
            out["pct"] = now["pct"]
    return out


# ---------------------------------------------------------------- 재료 날짜 줄 — 결론 줄 바로 밑, 묵은 재료는 빨간 글 (2026-12-16)
MAT_DAY_LAG = 4        # 매일 새로 되는 재료가 평일로 4일 넘게 묵으면 빨강 — 주말은 안 세고 평일 휴장 이틀까지 봐준다
#                        (2026-12-17 검토: 달력 4일이라 연말 휴장 · 신정 뒤 2027-01-04 에 가장 새 단면(12-30)이 빨강이었다)
MAT_MONTH_READY = 20   # 수출 통관 달 — 이달 20일부터는 지난달 치가 있어야, 그 전엔 지지난달 치까지 있으면 묵지 않음(관세청 월 자료는 보통 중순에 나온다)


def weekdays_between(a, b):
    """a(date) 다음 날부터 b(date)까지 평일(월~금) 수 — b <= a 면 0."""
    n, d = 0, a
    while d < b:
        d += dt.timedelta(days=1)
        if d.weekday() < 5:
            n += 1
    return n


def _next_weekday(d):
    while d.weekday() >= 5:
        d += dt.timedelta(days=1)
    return d


def quarter_due(today):
    """오늘(date) 기준 보고 기한이 지난 가장 최근 분기 'YYYYQn' — 1분기 5-15 · 반기 8-14 · 3분기 11-14 · 사업보고서 이듬해 3-31.
    기한이 주말이면 다음 평일로 밀고, 기한 다음 날(밤 원장 반영 뒤)부터 넘어간다(2026-12-17 검토: 기한 당일 · 주말에 값 · 엇갈림 칸이 거짓 빨강)."""
    def past(y, m, d):
        return today > _next_weekday(dt.date(y, m, d))
    y = today.year
    for q, (m, d) in ((3, (11, 14)), (2, (8, 14)), (1, (5, 15))):
        if past(y, m, d):
            return "%dQ%d" % (y, q)
    return "%dQ4" % (y - 1) if past(y, 3, 31) else "%dQ3" % (y - 1)


def month_due(today, ready=MAT_MONTH_READY):
    """오늘(date) 기준 이미 나왔어야 할 가장 최근 통관 달 'YYYYMM' — ready 일부터 지난달, 그 전엔 지지난달."""
    y, m = today.year, today.month - (1 if today.day >= ready else 2)
    while m <= 0:
        y, m = y - 1, m + 12
    return "%04d%02d" % (y, m)


def material(key, name, val, kind, today, note=None, bad=None):
    """재료 날짜 줄 한 칸 {key, name, val, kind, stale, note}. kind = day('YYYYMMDD' — 오늘까지 평일로 MAT_DAY_LAG 일 넘게 묵으면 stale) ·
    q('YYYYQn' — 보고 기한이 지난 가장 최근 분기보다 앞이면 stale) · m('YYYYMM' — month_due 보다 앞이면 stale) ·
    info(묵음 판정 없음, val 이 없을 때만 stale). val 이 없으면 stale. 화면에 내기 전 beads_view 가 그날 날짜로 다시 판정한다(rejudge).
    bad = 날짜와 무관하게 빨강인 까닭(덩달아 하락 표 기준일 ≠ 판정일 · 규칙판 다름 · 업종 코드 0곳 등, 2026-12-17) — 있으면 늘 stale."""
    if kind == "day":
        try:
            st = weekdays_between(_d8(val), today) > MAT_DAY_LAG
        except (TypeError, ValueError):
            st = True
    elif kind == "q":
        st = not val or str(val) < quarter_due(today)
    elif kind == "m":
        st = not val or str(val) < month_due(today)
    else:
        st = val is None
    out = {"key": key, "name": name, "val": val, "kind": kind, "stale": bool(st or bad), "note": note}
    if bad:
        out["bad"] = bad
    return out


def rejudge(mats, today):
    """저장된 재료 칸들을 오늘(date) 기준으로 다시 판정한 새 목록 — 결과가 며칠 묵은 채 보이는 때(조회 전용 PC · 뷰어가 꺼져 있던 뒤)에도 빨강이 켜지게."""
    out = []
    for m in mats or ():
        if isinstance(m, dict) and m.get("kind"):
            out.append(material(m.get("key"), m.get("name"), m.get("val"), m.get("kind"), today, m.get("note"), m.get("bad")))
        else:
            out.append(m)
    return out
