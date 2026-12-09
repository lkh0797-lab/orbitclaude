# 파싱 정확도 감사 (2026-10-30)

정기보고서 표 파서(보고서사실 · 밸류체인 · 본문재무)를 세 기준에 맞대 잰 감사. 결과: `parse-audit-report.html`
(게시본 https://claude.ai/artifact/DhdtLa9aRtujsgbTeoL9Ac).

## 기준
- **A · 공식 API** — `audit_api.py 200 20261030`: 무작위 보고서 200건의 직원 수 · 등기임원 · 대표이사 · 최대주주 지분 · 발행주식을
  DART 정기보고서 주요정보 API(empSttus · exctvSttus · hyslrSttus · stockTotqySttus)와. 응답은 `audit_api_cache/`. → `compare_api.py`
- **B · 원문 블라인드 추출** — `prep_b.py 20`: 9개 갈래(연구개발비 · 생산능력/가동률 · 설비투자 · 계열/정관/제재 · 수주 · 원재료 · 주요계약 ·
  고객사/수출 · 제품) × 원문에 그 표 머리가 있는 보고서 20건. 파서 출력은 `audit_b_parser.json`, 에이전트 추출은 `audit_b_truth.json`
  (워크플로 parse-audit-blind-extract — 에이전트는 파서 결과 · 코드 · 캐시를 안 본다). → `compare_b.py`
- **C · 본문 재무제표** — `audit_fin.py 150 20261030`: 본문재무.statement 의 핵심 계정 7개를 `.cache/fin`(DART 전체재무제표 API)과.
- **판정** — `prep_a_dis.py` · `prep_adj.py` → 워크플로 parse-audit-adjudicate(원문을 읽고 파서 / 기준 / 정의 차이 / 범위 밖) →
  `collect_verdicts.py <워크플로 실행 폴더들>` → `final_metrics.py`(사실마다 정밀도 · 재현율 · 정확도 + Wilson 95% 구간, 원인 묶음).

## 다시 재기(파서를 고친 뒤)
같은 표본으로 전후를 비교한다: `audit_api.py` 를 다시 돌리면(캐시된 API 응답은 그대로) 파서 쪽만 새로 읽는다. B 는 `prep_b.py` 가
같은 씨앗(20261031)으로 같은 보고서를 다시 뽑아 파서 출력만 새로 쓰고, 기존 `audit_b_truth.json`(블라인드 추출)을 그대로 쓴다
(판정에서 기준이 틀렸다고 본 줄은 `audit_adj_verdicts.json` 로 바로잡힌다).

## 고친 뒤 다시 재기 — 고친 기준(remeasure.py)
`compare_api.py` · `compare_b.py` 숫자는 기준(API · 추출)이 틀린 몫을 그대로 안고 있다. 판정이 뒤집은 값을 원문 값으로 바꾼 '고친 기준'에 옛 파서와
새 파서를 함께 대려면: 옛 결과 파일(audit_api_result.json · audit_b_parser.json)을 `before_v4/` 처럼 떠 둔 뒤 위 순서로 새 출력을 만들고
`remeasure.py before_v4` → 사실마다 옛/새, 고쳐진 · 깨진 사례, 판정을 안 거친 새 줄(`remeasure.json` — 원문으로 따로 가린다).
변화 원장 전후는 `ledger_run.py <모듈 폴더> <출력> N SEED`(옛 판 보고서사실.py 를 다른 폴더에 떠서) 두 번 + `ledger_diff.py`.
괄호 줄 · stub 섹션 조사는 `paren_survey.py` · `stub_survey2.py`.

2026-10-30 읽기 판 5(괄호 칸 · is_stub · 같이 드러난 것 넷): 깨짐 0 · 판정 안 된 새 줄 1(신영증권 2021-06 금정호 — 원문 칸은 '사내이사' 인데
보수 표 · API 는 아님, 오답으로 셈). 직원 수 90.1 → 97.7% · 등기임원 재현율 91.7 → 96.1% · 대표이사 91.4 → 94.9% · 설비투자 줄 18.2 → 30.3% ·
원재료 품목 40.4 → 44.7%(정밀도 유지) · 최대주주 본인 96.7 → 98.4% · 계 88.0 → 89.5% · 발행주식 97.7 → 98.3%.

## 원문 대조 검증 라운드(검증/ — 읽기 판 6)
파서를 고친 뒤 옛 판과 다르게 읽은 곳을 원문으로 가린다. 옛 판 = `검증/old_mod.py`(커밋 1d3edbd 의 보고서사실.py, 판 4).
1. `검증/ab.py N 씨앗 출력.json`(무작위 보고서 전체 사실) · `검증/scan_two.py N 씨앗 출력.json`(사업의 내용 표 사실) — 옛/새가 다른 보고서와 값.
2. `ledger_run.py <모듈 폴더> <출력> 60 2031` 옛/새 두 번 → `검증/ledger_diff.py 옛.json 새.json --json 차이.json`(새로 생긴 · 사라진 알림, 못 읽게 된 사실).
3. `검증/prep_verify2.py AB.json TWO.json 차이.json 접두 씨앗 K` → 갈래별 조각(회사당 2건). `검증/verify_round4.js` = 조각마다 판정 에이전트 + 코드 검토 1 워크플로.
4. `검증/read_round.py journal.jsonl 출력.json` → 판정 집계(새 판 맞음 · 회귀 · 둘 다 틀림 · 둘 다 괜찮음). 회귀를 고치고 시험을 더한 뒤 다음 라운드는 새 씨앗.
`검증/series_chk.py 회사앞부분 사실 시작해 끝해` = 한 회사의 보고서마다 옛/새 알림.
도구는 모두 `extract(texts, stamp, corp=회사 이름)` 으로 부른다 — corp(수집 폴더 이름의 회사 부분)가 없으면 담당업무 '㈜○○ 대표이사' 를 늘 다른 회사로 본다(서버와 같게, 5차 검토).
라운드 기록: 1차 153 · 2차 140 + 검토 8 · 3차 96 + 검토 8 · 4차 160 + 검토 12 · 5차 62 + 검토 17(모두 고침, 판정 라운드는 여기서 멈춤 — 설계서 §10).
2026-10-30: 1차 153건 · 2차 140건 + 검토 8 · 3차 96건 + 검토 8 → 판 6(설계서 §10). '못 읽게 된 사실' 이 몇 회사에 몰리면 회귀부터 의심(태광 원재료 26 보고서 — 괄호 비율 줄).

## 한계
추출 · 판정 에이전트도 Claude — 같은 모델의 맹점은 A · C 의 공식 API 만 막는다. B 는 갈래마다 20건이라 구간이 넓다. 2016~2026 보고서만.
