# -*- coding: utf-8 -*-
"""
보고서 사실 — 정기보고서의 표에서 사실을 읽어 직전(또는 전년 동기) 보고서와 맞댄다 (궤도 탭, 2026-10-28).

궤도 · 변화 브리핑 · 분기 변화는 모두 문장을 맞댄다 — 표 칸(18자 미만 · 숫자)은 잡음으로 버린다. 그래서 생산능력 · 가동률 · 연구개발비 ·
등기임원 · 직원 수 · 최대주주 지분 · 발행주식 · 사업목적 · 제재 · 계열회사 수 · 설비 투자 계획이 바뀌어도 화면에 없었다.
같은 날 수주 계약 목록(새 계약 · 수주잔고) · 주요 원재료 표(품목 · 비율 · 매입처)를 더했다(사용자 "수주 계약 목록이랑 원재료 매입처 표도 읽게").
여기 함수는 순수 함수(파일 · 네트워크 없음). 서버(서버.facts_view)가 원문을 읽어 extract() 를 부르고, 보고서를 시점순으로 compare() 에 넘긴다.

  extract(texts)        {섹션 표준명: 원문} → 한 보고서의 사실 dict (키 = FACTS 의 키, 없으면 빠진다)
  compare(reps, basis)  시점순 [{rcept, stamp, label, facts}] → 보고서마다 변화 목록(비교 짝 · 등급 · 원문 형광펜 문자열)
  rules_hash()          문턱 · 규칙의 지문(바꾸면 RULES_LOG 한 줄 + FROZEN 새로)

원문 꼴(수집기 strip_markup): 표의 칸은 한 줄에 하나, 빈 줄은 행 경계이기도 하고 칸 안 줄바꿈이기도 하다(2019 이전은 칸마다 빈 줄).
그래서 빈 줄을 믿지 않는다 — 칸(빈 줄 아닌 줄)의 순서 위에서 닻(성별 · 출생년월 · '최대주주 본인' · 날짜 · 라벨)으로 행을 잡는다.

어기지 않을 것: 생성 문장 없음(제목 · 상세는 고정 틀 + 숫자 · 원문 칸) · 사실이 양쪽 보고서에 다 있을 때만 변화 · 문턱은 미리 정하고 결과 보고 안 바꿈 ·
오른다 내린다 좋다 나쁘다 없음.
"""
import difflib
import hashlib
import json
import re

try:
    import 수주 as ORDER_MOD      # 수주잔고 합계는 수주.py(수주 탭 · 궤도 v2 의 수주잔고 선)와 같은 값을 쓴다 — 같은 화면에 두 숫자가 서지 않게
except Exception:                 # pragma: no cover — 수주.py 가 없으면 계약 목록만 읽는다
    ORDER_MOD = None

READ_V = 6             # 읽기 판 — 규칙 지문(rules_hash)과는 별개. 2(2026-10-28 리뷰): 등기임원여부 칸 없는 행 제외(SK하이닉스 미등기 145명) ·
#                        최대주주 첫 표만(BNK · 풍산홀딩스 지분 두 배) · 끊긴 이름('SK스퀘어' / '㈜') · 직원 수 산식(정규직 + 기간제 = 합계) · 연구개발비 이름 붙은 합계 먼저 ·
#                        원 단위만 · 100배 섞임 비움 · 머리 순번이 거꾸로면 하위 목록(BNK 제재) · 사업목적 칸 이어 붙이기 · 투자 줄 빈 뼈대 버림 · 기관 이름 잇기 조건 ·
#                        편집기 찌꺼기 · 표 칸은 글이 아님 · 쉼표에서 끊긴 숫자 잇기 · 생산능력 키 = 앞 칸 이어받기(합계 줄 버림) · 표 머리 뒤에서만 · 대표이사후보추천위원 아님
#                        3(2026-10-28 사용자 "수주 계약 목록이랑 원재료 매입처 표도"): 수주 계약 목록(사업의 내용 · 상세표) · 수주잔고(수주.py) · 주요 원재료 표(품목 · 비율 · 매입처)
#                        4(2026-10-28 사용자 "주요계약 표도"): 경영상의 주요계약(주요계약.py — 표 · 상세 블록 · 상세표의 '…주요계약(상세)')
#                        5(2026-10-30 파싱 감사 "진행시켜"): 괄호 칸('(단시간근로자)' · '(감사위원)')은 다음 칸이 단위 줄 · 문장 · 번호 머리일 때만 제목(paren_cell) ·
#                        짧은 분기 섹션은 생략 · 참조 줄과 머리를 뺀 칸이 8개 아래일 때만 stub · 글 머리 아래 첫 문장이 '기재하지 않습니다' · '생략' 이면 그 글 없음
#                        6(2026-10-30 원문 대조 3 · 4 · 5차 검증): 설비 투자 블록 범위 · 여러 블록 · 이름 칸 등급 · 수주 빈 칸 표(기초 + 신규 − 수익 = 기말) · 매입처 두 줄 칸 ·
#                        최대주주 앞부분만 같은 이름 · 다른 회사 대표이사 칸(extract 의 corp) · 각주 마디 · 기준일 뒤 임원 표 · 생산능력 산출 하위표 · 독립이사 ·
#                        진행률 적용 수주 표(RULES_LOG 마지막 두 줄). 4 · 5차는 판 6 배포 전에 고쳐 판을 올리지 않았다(fv 602 캐시 없음)
# 캐시 지문 = 읽기 판 × 100 + 수주.py 의 판 — 수주잔고 합계는 그 모듈 값이라 그 판이 바뀌면 보고서마다 다시 읽어야 한다(옛 3.7조를 캐시에서 계속 쓰던 것, 리뷰)
VERSION = READ_V * 100 + int(getattr(ORDER_MOD, "VERSION", 0) or 0)
FROZEN = "20261028"
RULES_LOG = [("20261028", "사실 14가지 · 문턱 · 비교 짝(자산 꼴 = 시점순 직전 · 흐름 꼴 = 전년 동기) · 등급을 정함(자료를 받은 날 · 외부 검증 없음)"),
             ("20261028", "리뷰 반영(같은 날, 문턱 숫자는 그대로) — 자산 꼴 짝은 15개월(MAX_GAP) 안의 직전만 · 기타비상무이사 · 비상임이사는 '기타'(작음) · "
                          "최대주주 변동현황 글이 새로 생기면 보통(표의 최대주주 변경이 중요) · 제재 금액 모름은 과징금 · 고발 말이 있을 때만 보통 · "
                          "흐름 꼴은 누적/연간 기준이 같고 20배(UNIT_JUMP) 안일 때만 · 계열회사 수는 개수와 %(affil_pct 5/15) 둘 다 · "
                          "발행주식 정확한 정수 배는 액면분할 · 병합일 수 있다고 덧붙임 · 연구개발비 ÷ 매출 문턱은 수준에 비례(25% · 50%), 100% 넘으면 안 견줌 · "
                          "제재는 고발 · 영업정지 같은 말이 있으면 금액이 작아도 보통"),
             ("20261028", "수주 · 원재료 표 추가(사용자 요청, 등급 문턱은 결과를 보기 전에 정함 · 거짓 변화 거르개는 110여 곳 표본을 보고 더함) — "
                          "수주잔고(수주.py 값, 같은 방식 · 표면 양쪽 검산 일치인 직전 보고서와) 10%/30% 이면서 변화폭이 TTM 매출의 5%/20% · "
                          "새 수주 계약(앞선 보고서에 없던 계약 줄 · 계약일이 비교 짝 6개월 전 이후 · 같은 금액 줄이 짝에 있으면 이름 바뀜) 금액이 TTM 매출의 5%/20% · "
                          "원재료 품목 비율(전년 동기) 5%p/15%p · 새 원재료 품목은 비율 10% 이상 보통 · 새 매입처는 그 품목 비율 20% 이상이고 "
                          "맨 앞(주 매입처)에 적혔을 때 보통, 아니면 작음"),
             ("20261028", "리뷰 반영(같은 날, 문턱 숫자는 그대로 · 988곳 × 최근 12 보고서 · 300곳 × 2015~19 훑기) — '외 N개 현장' 묶음 줄 · \"'25.06.17\" · "
                          "'24-12-18' 날짜 · '수주상황[상세]' 머리 · 빈 수량 칸 행 · 짝에서 못 읽은 줄(수주 블록 글 칸 지문) · 같은 이름 규칙은 지금 빠진 옛 줄과만, "
                          "계약일이 있으면 석 달 안 · 옛 보고서는 수주 머리 아래 표만 · 쉼표로 이어지는 매입처 목록 · 사업목적 KeyError · 캐시 지문에 수주.py 판"),
             ("20261028", "경영상의 주요계약 추가(사용자 요청, 등급 문턱은 수주 계약과 같은 TH['deal'] · 결과를 보기 전에 정함) — 새 계약(앞선 보고서에 "
                          "없던 줄 · 체결일이 짝 시점 6개월 전 이후, 짝이 '없음'이면 짝 시점 뒤) 금액 ÷ TTM 매출 5%/20%, 금액 없으면 기술 수출만 보통 · "
                          "해지(종료일이 '-' 에서 보고 시점 이전 날짜로, 또는 진행단계 · 비고에 해지 말) 기술 수출 · 도입은 적어도 보통, 그 밖과 기간 만료는 작음 · "
                          "받은 · 낸 계약금이 같은 통화로 늘면 금액 크기 잣대 · 개발 단계가 오르면 허가 신청 이상 보통, 아래 작음 · 빠진 줄 · 이름 바뀜 · 연장 · "
                          "금액 정정 · 원화 환산 출렁임은 안 올림 · 외화는 등급용 고정 환율(주요계약.FX_GRADE)"),
             ("20261028", "주요계약 원문 대조 검증 두 번(80건 · 40건) 뒤 거르개(같은 날, 문턱 숫자는 그대로) — 짝에서 빠진 옛 줄의 갱신 · 다시 적은 날짜는 새 계약 아님 · "
                          "짝이 이미 해지 말을 적었으면 종료일 칸만 채운 것은 새 해지 아님(상세 블록의 해지 말 · 높은 단계는 요약 표 줄로) · 받은 금액은 5% 이상 · 스무 배 안 · "
                          "총액과 같은 비율로 움직인 재환산 빼고 · 개발 단계는 한 단계 넘게 오를 때만(반 단계 · 빈 글 · 같은 글 아님) · 파생상품 표 · 참조 문장 블록 · "
                          "이름이 날짜 · 글 토막 · 항목 이름표인 줄은 올리지 않음"),
             ("20261030", "파싱 감사(공식 API 200건 · 원문 블라인드 추출 180건 · 판정 255건) 뒤 읽기 판 5(문턱 숫자는 그대로) — 괄호만 있는 칸은 다음 칸이 "
                          "단위 줄 · 문장 · 번호 머리일 때만 소제목 · 짧은 분기 섹션은 칸 8개 · 값 칸 3개 이상이면 읽음(값이 '-' 뿐인 뼈대 섹션은 여전히 버림) · "
                          "글 머리 아래 첫 문장이 '기재하지 않습니다' 이면 그 글을 안 적은 것, '해당사항이 없어 기재를 생략합니다' 는 없음 · "
                          "표가 끝까지 읽히자 드러난 것(코드 검토 2회 · 무작위 3,000 + 5,000 보고서 옛/새 차이 293건 원문 판정 2회 · 변화 원장 36 · 60곳 전후) — "
                          "임원: 행 뒤 '신규 선임 … 아래' · 선임 후보 표는 임원 아님 · 겸직 표시와 회사 표시 뒤의 대표이사는 다른 회사 · 담당업무 '사외이사' 는 사외 · "
                          "각주 붙은 이름('임종룡주1)')은 읽되 그 사람의 사임 · 퇴임 · 임기만료 각주나 '(퇴임)' 칸이 있으면 뺌 · 최대주주 이름은 괄호 덧말 떼고 견줌 · "
                          "생산능력: 품목 셋 이상이 모두 꼭 그 보고서 기간의 배수(결산월 뒤 3달 = 4배 · ¼, 6달 = 2배 · ½, 9달 = 4/3 · ¾)면 기간 기준 바뀜으로 안 견줌 · "
                          "합계 줄 · 지금 기 칸이 '-' 인 줄 · 유형자산 변동표 줄 · 산출근거 글은 제품 아님 · 괄호 덧말('(오산)')은 제품 이름에 붙임 · "
                          "원재료: 줄 수가 비슷한데 비율 합이 전년 동기 짝과 1.8배(MAT_PCT_BASIS) 넘게 다르면 비율 기준 바뀜 · 부문 칸이 매입유형 · 품목 토막이고 같은 품목 이름이 "
                          "여러 줄이면 그 품목 비율 안 견줌 · 품목 칸 둘째 줄 괄호는 앞 칸에 · 모르는 숫자 머리 칸('중량(KG)') 뒤 '비 고' 인 표는 건너뜀 · "
                          "머리 칸: 둘째 줄 괄호('(비율)' · '(VAT포함)') · '및 …' · 단위 꼬리 '(%)' 는 앞 머리에 · '4.' / '매출' / '에 관한 사항' 세 줄 머리는 한 줄 · "
                          "수주: '기본 도급금액' · '미청구공사' 열 · 괄호 둘째 줄은 이름에 · '건별로 기재하지 않는다' 면 계약 목록 아님 · "
                          "설비 투자: '(가) …' 블록은 '(나) …' 에서 끝 · 비고 칸 토막(칸 넷 이하 · 기간 없음 · 글 숫자) 줄 아님 · 이름 고르는 기간 칸은 옛 꼴('25.01~'26.12, 백틱만 더) · "
                          "해만 적힌 칸('2013')은 금액 아님 · '150톤 전기로' 는 이름 · 자산 형태 · 지역 · '기타' · 되풀이 짧은 칸보다 다른 칸 · "
                          "일반어(자산 · 지역 · 효과 · 갈래) 이름 줄은 새 투자로 안 올림 · 앞서 본 이름과 글자 둘 · 짝에서 빠진 이름과 글자 셋 안쪽 차이이고 금액 두 배 안이면 새 투자 아님 · "
                          "짝에서 빠진 같은 금액(0.5%) 줄이 있으면 이름 바뀜(유효숫자 둘 이하는 이름도 40% 닮거나 짝 이름이 일반어일 때만)"),
             ("20261030", "원문 대조 3차 검증(옛/새 차이 96건 판정 · 코드 검토 1회) 뒤 읽기 판 6(문턱 숫자는 그대로) — "
                          "설비 투자: 블록은 같은 번호 머리('4.' 뒤 '4.') · '[○○부문]' 뒤 거꾸로 간 머리 · 회사 나눔 줄('○ 유니온스틸' · '▶ JW생명과학')에서 끝 · "
                          "'6)' 머리는 '(1)' · '(2)' 를 품음 · 블록이 여럿이면(회사마다 적은 표) 다 읽음 · 칸 둘째 줄 괄호 덧말은 앞 이름에 · 기간 칸이 묶음 첫 칸이면 "
                          "빈 줄 앞 묶음의 라벨이 이름 · 날짜로 시작하는 상태 칸 · 연령 구간 · 통화 칸은 이름 아님 · '2)' · '2020년 및' 은 금액 아님 · "
                          "해만 적힌 숫자뿐인 묶음은 행 아님 · 이름 = 이름 > 효과 · 갈래 > 자산 형태 > 되풀이 칸(효과 · 자산 말은 길어도 되풀이면 되풀이 칸) · "
                          "한 보고서 안 꼭 같은 금액(유효숫자 셋 이상)의 뒷줄은 앞줄과 같은 투자 · 비교: 지금 보고서에 함께 적힌 줄은 이름 바뀐 짝 아님 · "
                          "닮은 이름은 숫자도 글자로 보고 앞 두 글자가 같아야 · 이름 한쪽이 다른 쪽을 품거나 반 넘게 닮고 금액 5% 안이면 같은 투자 · "
                          "이 줄의 다른 이름 칸이 앞선 줄의 이름 · 이름 칸이면 같은 투자 · "
                          "수주: 빈 칸을 비운 표는 기초 + 신규 − 수익 = 기말 이 꼭 한 자리에서 맞을 때 그 자리에 놓고, 빈 줄 건너 이어지는 숫자 묶음은 같은 행 · "
                          "떨어진 숫자는 이름 · 상대 칸 아님 · '이전사업' 은 날짜 말 아님 · "
                          "원재료: 매입처 칸 두 줄은 한 값 · '38,678' / '(98.4)' 는 금액 · 비율 · 쉼표 · 빗금으로 끊긴 칸은 이음 · 비율 합 기준 바뀜은 한쪽 합이 105% 넘을 때만 · "
                          "최대주주: 앞부분만 같은 다른 회사(엘아이지 → 엘아이지넥스원)는 바뀐 것 · 최대주주 측 99.5% 이상은 안 읽음 · "
                          "임원: 회사 표시 뒤 대표이사는 그 회사 대표(담당업무 둘째 줄 '대표이사' 는 이 회사) · 기준일 뒤 표 머리('결산일이후 변동사항' · "
                          "'… 이후 … 신규선임 및 퇴임') 아래는 임원 아님 · 각주는 그 사람 마디(다른 임원 이름 · '…하고' 앞까지)의 사임 · 퇴임만, '대표이사 사임' 은 대표 자리만 · "
                          "생산능력: '생산능력의 산출근거' · '산출방법' · '평균가동시간' 아래 표는 생산능력 아님 · 지난 기가 '-' 인 줄도 기수 칸 둘 이상이면 행"),
             ("20261030", "원문 대조 4 · 5차 검증(변화 원장 60곳 전후 차이 160건 · 62건 판정 · 코드 검토 2회) 뒤 같은 읽기 판 6(배포 전, 문턱 숫자는 그대로) — "
                          "임원: 2026년 '독립이사' 는 사외 · 직위 기타비상무이사가 담당업무 '사외이사' 보다 앞섬 · 담당업무 둘째 줄은 대표 자리('대표이사' · '(대표이사)' · "
                          "'(CEO)' · '대표이사,' · '현) 대표이사, CFO')만, 회사 이름 붙은 주요경력('원익대표이사')은 아님 · 회사 표시 뒤 대표이사는 대표 말에 가장 가까운 "
                          "회사가 이 회사(수집 폴더 이름 corp)일 때만 이 회사 대표 — 주주 표와 맞대던 4차 규칙은 분기 · 자회사에서 뒤집혀 뺌 · 각주는 이 표의 것만"
                          "(첫 행 ~ 마지막 행 뒤 30칸) · 마디는 다른 임원 · ',이름사외이사' · '…하고' 앞까지 · '재선임' · '… 예정' 은 퇴임 아님 · "
                          "설비 투자: 머리 · 첫 줄이 '해당사항 없음' 인 블록은 안 읽되 회사 번호(②)가 이어지면 읽음 · 끝에 단위가 붙은 머리도 시작 · 블록은 글머리표 뒤 회사 줄 · "
                          "'[부문]가.' 붙은 줄 · 바로 아래 같은 번호 · 설비 말 없는 숫자 머리(표 칸 안 이어 적은 번호 목록은 아님) · 거꾸로 간 가나다에서 끝 · "
                          "블록마다 단위를 새로(외화 단위는 금액 모름) · 긴 문장 끝 '(단위 : 백만원)' · 표 머리 칸 · 문장 토막 · 기준일 · 날짜 · 통화 칸은 이름 아님 · "
                          "회사 이름은 자산 형태 아래 · 숫자뿐인 묶음(숫자 하나여도)은 앞 라벨 묶음의 첫 이름, 그 이름이 앞 행과 같으면 그 행의 다음 이름 칸 ·끊긴 효과 말은 이어 붙이고 알림 안 함 · 같은 이름은 앞 줄만 · "
                          "비교의 품음 · 닮음(0.6) 규칙은 짝과 최근 4 보고서만 · "
                          "원재료: '(98.4)' 비율 줄은 빈 줄 건너도 금액 칸에 붙임 · 外 · 등으로 끝난 매입처는 접지 않음 · 조사로 끝난 칸은 다음 칸과 이음 · "
                          "'(제 29기)' 는 기간 머리 · 비율 합 100% 표에서 비율이 금액 몫과 5%p 넘게 어긋난 줄은 안 견줌(한 줄만 빼면 나머지가 비례하면 금액 오타라 견줌) · "
                          "기준 바뀜은 한쪽 합이 105% 넘고 1.3배 넘게 다를 때만 · 새 품목 이름이 빠진 품목 이름을 품으면 이름 바뀜 · 창이 '-' 뿐이면 앞 묶음을 라벨로 남기지 않음 · "
                          "생산능력: 산출 하위표는 머리 · 짧은 가동률 칸에서 끝 · 산출근거 칸('×' · '=' · '대당', '*' 는 숫자 사이만) · 각주 표시만 있는 칸('(*2)')은 라벨 · 제품 아님 ·"
                          "수주: '진행률' 은 제 열 · 진행률 적용 표는 숫자 묶음 앞 칸이 창(수량 · 금액 하위 칸이 있으면 안 읽음) · 두 줄로 끊긴 날짜 칸은 이음 · "
                          "해만 적힌 수주일자는 날짜(비교 문턱은 해끼리) · 날짜만 있고 제 이름이 없는 행은 따로 된 계약 아님 · '월곶~판교' 는 기간 아님 · "
                          "짧은 머리는 다음 머리와 잇되('기본' / '도급금액') 제 열 이름('수주내용')은 안 이음 · 머리 둘째 줄 '(예정)일' 은 꼬리가 머리 말일 때만"
                          "('(주)디섹' 은 데이터) · 발주처 '기타' 줄은 나머지 고객의 합이라 계약 아님")]

# ── 문턱(미리 정함) — (보통, 중요). 그 아래는 변화로 치지 않는다(사실 궤적 표에는 값이 그대로 보인다) ─────────────────────
TH = {
    "emp": (10.0, 30.0),          # 직원 수 변화 %
    "owner_total": (1.0, 3.0),    # 최대주주 측(특수관계인 포함) 지분율 %p
    "owner_self": (0.5, 3.0),     # 최대주주 본인 지분율 %p
    "shares": (1.0, 5.0),         # 발행주식총수(보통주) %
    "capa": (20.0, 50.0),         # 생산능력 %(전년 동기)
    "util": (10.0, 20.0),         # 가동률 %p(전년 동기)
    "rnd": (20.0, 50.0),          # 연구개발비 %(전년 동기)
    "rnd_ratio": (1.0, 3.0),      # 연구개발비 ÷ 매출 %p(전년 동기)
    "affil": (2, 5),              # 계열회사 수 차이(개) — 그리고 affil_pct 이상
    "affil_pct": (5.0, 15.0),     # 계열회사 수 변화 %(2026-10-28 리뷰 반영 — 기업집단 전체 수라서)
    "backlog": (10.0, 30.0),      # 수주잔고 변화 %(시점순 직전 · 같은 방식으로 읽은 값)
    "backlog_rev": (5.0, 20.0),   # 그리고 변화폭 ÷ TTM 매출 % — 둘 중 낮은 등급, 변화폭이 매출의 5% 미만이면 올리지 않는다(SK오션플랜트 분기마다 ±30%)
    "deal": (5.0, 20.0),          # 새 수주 계약 금액 ÷ TTM 매출 %
    "mat_pct": (5.0, 15.0),       # 원재료 품목 비율 %p(전년 동기)
    "mat_new": (10.0, 101.0),     # 새 원재료 품목 — 비율 10% 이상 보통(중요 없음)
    "sup_big": (20.0, 101.0),     # 새 매입처 — 그 품목 비율 20% 이상 보통(중요 없음)
}
# 금액의 크기(변화 브리핑 INV_MAT 과 같은 잣대): 중요 = 영업이익 10%↑ 또는 매출 2%↑ · 작음 = 영업이익 2% · 매출 0.5% 미만
SIZE_BIG = (10.0, 2.0)
SIZE_SMALL = (2.0, 0.5)
MAX_GAP = 15           # 달 — 자산 꼴의 비교 짝은 이 안의 직전 보고서만(2026-10-28 리뷰 반영, RULES_LOG 둘째 줄)

GRADES = ("작음", "보통", "중요")
# 사실마다: 분류(cat) · 비교 짝(mode: stock = 시점순 직전 보고서 · flow = 같은 종류 전년 동기) · 화면 이름
FACTS = {
    "emp":       {"cat": "사람",     "mode": "stock", "name": "직원 수",             "sec": "임원 및 직원 등에 관한 사항"},
    "exec":      {"cat": "사람",     "mode": "stock", "name": "등기임원",             "sec": "임원 및 직원 등에 관한 사항"},
    "owner":     {"cat": "지배구조", "mode": "stock", "name": "최대주주 지분",         "sec": "주주에 관한 사항"},
    "shares":    {"cat": "지배구조", "mode": "stock", "name": "발행주식총수",          "sec": "회사의 개요"},
    "rnd":       {"cat": "연구개발", "mode": "flow",  "name": "연구개발비",           "sec": "사업의 내용"},
    "capa":      {"cat": "생산·설비", "mode": "flow",  "name": "생산능력",             "sec": "사업의 내용"},
    "util":      {"cat": "생산·설비", "mode": "flow",  "name": "가동률",               "sec": "사업의 내용"},
    "capex":     {"cat": "생산·설비", "mode": "stock", "name": "설비 투자 계획",        "sec": "사업의 내용"},
    "order":     {"cat": "수주",     "mode": "stock", "name": "수주 계약 · 잔고",      "sec": "사업의 내용"},
    "mat":       {"cat": "원재료",   "mode": "stock", "name": "원재료 · 매입처",       "sec": "사업의 내용"},
    "contract":  {"cat": "계약",     "mode": "stock", "name": "경영상의 주요계약",     "sec": "사업의 내용"},
    "affil":     {"cat": "계열",     "mode": "stock", "name": "계열회사 수",           "sec": "계열회사 등에 관한 사항"},
    "purpose":   {"cat": "사업·정관", "mode": "stock", "name": "정관 사업목적",         "sec": "회사의 개요"},
    "charter":   {"cat": "사업·정관", "mode": "stock", "name": "정관 변경",            "sec": "회사의 개요"},
    "sanction":  {"cat": "제재",     "mode": "stock", "name": "제재",                 "sec": "그 밖에 투자자 보호를 위하여 필요한 사항"},
    "txt":       {"cat": "사업·조직", "mode": "stock", "name": "회사가 적은 변동",       "sec": None},
}
TXT_HEADS = [   # (키, 섹션, 머리 정규식, 화면 이름, 없다가 생기면 등급)
    ("newbiz",      "이사의 경영진단 및 분석의견", r"신규\s*사업\s*(?:및|과)\s*중단\s*사업|신규\s*사업\s*및",         "신규 사업 · 중단 사업", "보통"),
    ("org",         "이사의 경영진단 및 분석의견", r"조직의\s*변경",                                               "조직의 변경",           "보통"),
    ("merger",      "회사의 개요",                 r"합병\s*등에\s*관한|합병\s*,\s*분할|합병\s*및\s*분할",             "합병 · 분할 · 영업 양수도", "보통"),
    ("bizchange",   "회사의 개요",                 r"업종\s*또는\s*주된\s*사업의\s*변화|주된\s*사업의\s*변화",         "업종 · 주된 사업의 변화", "보통"),
    ("ownerchange", "주주에 관한 사항",            r"^\s*\d{1,2}\s*\.\s*최대주주\s*(?:의\s*)?변동\s*(?:현황|내역)",   "최대주주 변동",         "보통"),
    ("rename",      "회사의 개요",                 r"상호의\s*변경",                                               "상호 변경",             "작음"),
]
SECS = sorted({v["sec"] for v in FACTS.values() if v["sec"]} | {h[1] for h in TXT_HEADS} | {"상세표"})   # 상세표 = '수주상황(상세)' 계약 목록(대우건설 · 한화에어로스페이스)

# ── 칸 · 머리 ──────────────────────────────────────────────────────────────────────────────────────
NUM_RE = re.compile(r"^[(（]?\s*([△▲\-−]?)\s*(\d[\d,]*(?:\.\d+)?)\s*[)）]?\s*(%|[가-힣A-Za-z㎡㎥]{0,3})$")
DATE_RE = re.compile(r"^\d{4}\s*[.년\-/]\s*\d{1,2}(?:\s*[.월\-/]\s*\d{1,2}\s*일?)?\.?$")
DATE_CELL = re.compile(r"^(\d{4})\s*[.년\-/]\s*(\d{1,2})\s*[.월\-/]\s*(\d{1,2})\s*일?\.?$")
YM_CELL = re.compile(r"^\d{4}\s*[.년\-/]\s*\d{1,2}\s*월?\.?$")
BAD_SUF = ("년", "월", "일", "기", "회", "차", "호", "조", "항", "분기")
UNIT_RE = re.compile(r"단\s*위\s*[:：]?\s*([^)\]\n]{1,30})")
UNIT_MUL = (("조원", 1e12), ("십억원", 1e9), ("억원", 1e8), ("천만원", 1e7), ("백만원", 1e6), ("백만", 1e6), ("천원", 1e3), ("원", 1.0))
STUB_RE = re.compile(r"기재하지\s*않습니다|기재\s*예정")
NONE_RE = re.compile(r"해당\s*사항\s*(?:이\s*)?없|변동\s*(?:사항|내역)?[은이]?\s*없|변동이\s*발생하지\s*않|변동\s*없|없습니다|없음\s*$|^\s*-\s*$")
SENT_END = re.compile(r"(?<=[다음함됨임요])\.\s*")
RESIDUE_RE = re.compile(r"◆click◆|\d{5}#\*?_|\.dsl\b|삽입$")          # DART 편집기 찌꺼기('◆click◆『최대주주 변동내역』 삽입' · '11011#*_수주상황.dsl')
SKEL_RE = re.compile(r"[\s\d,.()\[\]㈜·ㆍ\-~%:;'\"“”‘’]")
HEAD_WORDS = re.compile(r"^(?:구\s*분|부\s*문|사\s*업\s*부\s*문|품\s*목|주요\s*품목|사업소|수량|금액|성\s*명|관\s*계|주식의\s*종류|비\s*고|합\s*계|총\s*계|소\s*계|계|"
                        r"제\s*\d+\s*기.*|당기.*|전기.*|전전기.*|\d{4}년.*|기준일.*|\(단위.*|\(기준일.*)$")


def numcell(s):
    """칸 하나 → {v, pct, suf, raw} 또는 None. 날짜(2025.07.26) · 제N기 · '2019년' 같은 것은 숫자가 아니다. 괄호 · △ · ▲ · − 는 음수."""
    t = (s or "").strip()
    if not t:
        return None
    u = t.replace(" ", "")
    if DATE_RE.match(u) or re.match(r"^제\d+기", u) or re.match(r"^'\d{2}", u):
        return None
    m = NUM_RE.match(u)
    if not m:
        return None
    sign, body, suf = m.groups()
    if suf in BAD_SUF:
        return None
    try:
        v = float(body.replace(",", ""))
    except ValueError:
        return None
    if sign or u.startswith(("(", "（")):
        v = -v
    return {"v": v, "pct": suf == "%", "suf": suf, "raw": t}


def unit_mul(line):
    """'(단위 : 백만원, %)' → 1e6. 외화 · 명 · 주 · 대 처럼 원이 아니면 None."""
    m = UNIT_RE.search(line or "")
    if not m:
        return None
    u = m.group(1).replace(" ", "")
    if re.search(r"달러|USD|US\$|\$|EUR|유로|JPY|엔|위안|CNY|RMB", u):
        return None
    for k, mul in UNIT_MUL:
        if k in u:
            return mul
    return None


PAREN_ONLY = re.compile(r"^\([가-힣A-Za-z\s·ㆍ,/]{2,24}\)$")
SENT_TAIL = re.compile(r"(?:다|음|함|됨|임|요)\s*\.?\s*$")


def head_level(ln):
    """머리글 단계 — 0 로마숫자 · 1 '3.' · 2 '가.' · 3 '(1)' '1)' '[표 이름]' '(가동률)'. 머리가 아니면 None. 70자 넘는 줄은 본문.
    괄호만 있는 줄은 표 칸일 때가 더 많다 — 표를 걷는 곳은 paren_cell 로 다음 칸을 함께 본다."""
    s = (ln or "").strip()
    if not s or len(s) > 70:
        return None
    if re.match(r"^[IVXⅠ-Ⅻ]+\s*\.\s*\S", s):
        return 0
    if re.match(r"^\d{1,2}\s*\.\s*[가-힣A-Za-z(\[]", s):
        return 1
    if re.match(r"^[가나다라마바사아자차카타파하]\s*\.\s*\S", s):
        return 2
    if re.match(r"^(?:\(\s*\d{1,2}\s*\)|\d{1,2}\s*\))\s*\S", s):
        return 3
    if PAREN_ONLY.match(s) and not re.match(r"^\((?:단위|기준일)", s):
        return 3
    if re.match(r"^\[[^\]]{2,40}\]$", s):
        return 3
    return None


def paren_cell(ln, nxt):
    """괄호만 있는 줄이 표 칸인가('(단시간근로자)' · '(감사위원)' · '(본 인)' · '(당기분)' · 칸 안 줄바꿈 '(자동차 및 중장비 부품)').
    다음 칸이 단위 · 기준일 줄 · 문장 · 번호 머리면 제목('(가동률)' + '(단위 : 천개)', '(산업의 특성)' + 글), 아니면 칸. 무작위 300개 보고서의
    괄호 줄 4,505개 가운데 88% 가 칸이었고, 칸을 소제목으로 봐 표가 끊겨 직원 수 · 등기임원 · 최대주주 · 설비 투자 · 원재료 28건을 놓쳤다(2026-10-30 파싱 감사)."""
    s = (ln or "").strip()
    if not PAREN_ONLY.match(s) or re.match(r"^\((?:단위|기준일)", s):
        return False
    t = (nxt or "").strip()
    if not t:
        return False
    if t.replace(" ", "").startswith(("(단위", "단위", "[단위", "<단위", "(기준일", "기준일", "[기준일")):
        return False
    if len(t) >= 40 or (len(t) >= 15 and SENT_TAIL.search(t)):
        return False
    return head_level(t) is None or bool(re.match(r"^\([^)]*\)$", t))


SUB_GA = re.compile(r"^(?:\(\s*(?!사\s*\))[가나다라마바사아자차카타파하]\s*\)|(?!사\s*\))[가나다라마바사아자차카타파하]\s*\))\s*\S")   # '(가) …' · '가) …' 소항목('(사)' = 사단법인 아님)


def _next_ne(lines, j, span=6):
    """lines[j] 다음의 빈 줄 아닌 줄(span 줄 안, 없으면 '')."""
    return next((lines[k] for k in range(j + 1, min(len(lines), j + 1 + span)) if lines[k]), "")


HEAD_MARK_DOT = re.compile(r"^[가나다라마바사아자차카타파하]\.$")                       # '라.'  + 다음 줄 '미등기임원 현황'
HEAD_MARK_BARE = re.compile(r"^(?:[가나다라마바사아자차카타파하]|\d{1,2}|[IVXⅠ-Ⅻ]+)$")   # '마'   + 다음 줄 '. 합병 등에 관한 사항'


SPLIT_NUM_HEAD = re.compile(r"^[△▲\-]?\d{1,3}(?:,\d{3})*,$")      # '370,362,' — 다음 줄 '093' 과 한 숫자(삼성 2021-03 생산능력)
SPLIT_NUM_TAIL = re.compile(r"^\d{3}(?:,\d{3})*$")


def lines_of(text):
    """줄 목록 — 머리글이 '라.' / '미등기임원 현황' 또는 '마' / '. 합병 등에 관한 사항' 처럼 두 줄로 끊긴 것(2021~2023 삼성)은 한 줄로 잇는다.
    표 칸 '1' · '남' 같은 한 글자 줄은 잇지 않는다(다음 줄이 '.' 로 시작할 때만). 쉼표에서 끊긴 숫자('370,362,' / '093')도 잇는다."""
    L = [ln.rstrip("\r").strip() for ln in (text or "").split("\n")]
    out, i = [], 0
    while i < len(L):
        ln = L[i]
        if SPLIT_NUM_HEAD.match(ln):
            j = i + 1
            while j < len(L) and j <= i + 2 and not L[j]:
                j += 1
            if j < len(L) and SPLIT_NUM_TAIL.match(L[j]):
                out.append(ln + L[j])
                i = j + 1
                continue
        if re.match(r"^\d{1,2}\.$", ln):                  # '4.' / '매출' / '에 관한 사항' — 세 줄로 끊긴 머리(신세계 2013~2016, 검증)
            j = i + 1
            while j < len(L) and j <= i + 2 and not L[j]:
                j += 1
            j2 = j + 1
            while j2 < len(L) and j2 <= j + 2 and not L[j2]:
                j2 += 1
            nxt, nxt2 = (L[j] if j < len(L) else ""), (L[j2] if j2 < len(L) else "")
            if nxt and len(nxt) <= 12 and re.match(r"^[가-힣]", nxt) and re.match(r"^(?:에\s*관한|에\s*대한)", nxt2):
                out.append(ln + " " + nxt + " " + nxt2)
                i = j2 + 1
                continue
        if HEAD_MARK_DOT.match(ln) or HEAD_MARK_BARE.match(ln):
            j = i + 1
            while j < len(L) and j <= i + 2 and not L[j]:
                j += 1
            nxt = L[j] if j < len(L) else ""
            ok = bool(nxt) and len(nxt) <= 120 and (nxt.startswith(".") if HEAD_MARK_BARE.match(ln) else
                                                     (numcell(nxt) is None and head_level(nxt) is None and nxt not in ("-", "−")))
            if ok:
                mark = ln if ln.endswith(".") else ln + "."
                tail = nxt[1:].strip() if nxt.startswith(".") else nxt
                out.append(mark + " " + tail)
                i = j + 1
                continue
        out.append(ln)
        i += 1
    return out


LETTERS = "가나다라마바사아자차카타파하"
HEAD_NUM = re.compile(r"^\s*(\d{1,2})\s*\.")
HEAD_LET = re.compile(r"^\s*([가나다라마바사아자차카타파하])\s*\.")


def _head_order(ln, lv):
    """머리의 순번 — 단계 1 은 숫자, 단계 2 는 가나다 자리. 없으면 None."""
    if lv == 1:
        m = HEAD_NUM.match(ln or "")
        return int(m.group(1)) if m else None
    if lv == 2:
        m = HEAD_LET.match(ln or "")
        return LETTERS.index(m.group(1)) if m else None
    return None


BRACKET_SEG = re.compile(r"^\[[^\]]{1,30}(?:부문|사업부|본부)\]$")      # '[집단에너지부문]' — 부문마다 가나다 절이 새로 시작하는 보고서의 나눔 줄
BULLET_CO = re.compile(r"^[○◎●■□◇◆▶▷►]\s*\S{2}.{0,37}$")                  # '○ 유니온스틸' · '▶ JW신약' — 지주회사 보고서의 회사 나눔 줄


def _num_list(lines, j, o):
    """j 줄('1. 서비스안정성 확보')이 이어 적힌 번호 목록의 한 줄인가 — 바로 앞 줄이 o-1 번이거나, 1 번이고 바로 다음 줄이 2 번.
    표 칸 안의 목록('1. 서비스안정성 확보' / '2. 정보보안 및 보호' / '3. 신속한 장애복구')을 다음 절 머리로 보고 투자 표를 끊던 것(NHN KCP, 5차 검토)."""
    p = j - 1
    while p >= 0 and not lines[p].strip():
        p -= 1
    if p >= 0 and head_level(lines[p]) == 1 and _head_order(lines[p], 1) == o - 1:
        return True
    nx = _next_ne(lines, j)
    return o == 1 and bool(nx) and head_level(nx) == 1 and _head_order(nx, 1) == 2


def find_block(lines, start_rx, max_len=80, min_lines=0, stop_rx=None, at=0, sub_ga=False, tight=False):
    """start_rx 가 맞는 첫 줄(길이 ≤ max_len)부터, 그보다 낮거나 같은 단계의 다음 머리(또는 stop_rx) 앞까지 [a, b). 없으면 None.
    시작 머리가 머리 꼴이 아니면(표 안 라벨) 단계 3 으로 본다. min_lines 안에서는 멈추지 않는다(머리 바로 아래 '1) 같은 제목' 때문).
    순번이 거꾸로 가는 머리는 하위 목록이다 — '3. 제재 등과 관련된 사항' 아래의 '1. 제재현황'(BNK) · '다. 자본관리' 아래 '1. 영업이익'(HD) 에서 멈추지 않는다.
    같은 단계는 시작 머리의 순번보다 큰 것, 윗 단계(숫자)는 시작 앞 가장 가까운 숫자 머리의 순번보다 큰 것만 멈춘다.
    tight(설비 투자) — 하위 목록 첫 머리 없이 온 같은 번호('4. 향후 투자계획' 뒤 '4. 매출 및 수주상황', 대동)와 '[○○부문]' 바로 뒤 거꾸로 간 머리
    (삼천리 '[집단에너지부문]' / '가. 주요 제품')에서 멈추고, '6)' 머리는 그 아래 '(1)' · '(2)' 에서 멈추지 않는다(HD건설기계, 3차 검증)."""
    rx = re.compile(start_rx) if isinstance(start_rx, str) else start_rx
    srx = re.compile(stop_rx) if isinstance(stop_rx, str) else stop_rx
    a = next((i for i in range(at, len(lines)) if len(lines[i]) <= max_len and rx.search(lines[i])), None)
    if a is None:
        return None
    lv = head_level(lines[a])
    if lv is None and sub_ga and SUB_GA.match(lines[a]):
        lv = 4                                         # '(가) 진행중인 투자' — '(1)' 아래 단계, 다음 '(나) 향후 투자계획' 에서 끝(현대제철 2013-12, 검토)
    lv = 3 if lv is None else lv
    own = _head_order(lines[a], lv)
    parent = own if lv == 1 else None
    if parent is None:
        for i in range(a - 1, -1, -1):
            if head_level(lines[i]) == 1:
                parent = _head_order(lines[i], 1)
                break
            if head_level(lines[i]) == 0:
                break
    b = len(lines)
    bare_paren = bool(re.match(r"^\d{1,2}\s*\)", lines[a].strip()))
    sub_seen = False

    def seg_before(j):
        """j 바로 앞(빈 줄 건너) 줄이 시작 뒤의 '[○○부문]' 나눔 줄이면 그 줄 번호."""
        p = j - 1
        while p > a and not lines[p].strip():
            p -= 1
        return p if p > a and BRACKET_SEG.match(lines[p].strip()) else None
    for j in range(a + 1, len(lines)):
        lj = lines[j].strip()
        if tight and len(lj) == 1 and lj in "○◎●■□◇◆▶▷►":
            nx = _next_ne(lines, j)
            if nx and len(nx.strip()) <= 30 and not re.search(r"투자|계획|신설|매입|단위|설비", nx):
                b = j
                break                                  # 글머리표만 있는 줄 다음 줄이 회사 이름('■' / '해성디에스', 해성산업 2021-06 — 4차 검토)
        if tight and lj and lj[0] in "○◎●■□◇◆▶▷►":
            first = re.split(r"\s+", lj[1:].strip(), maxsplit=1)[0] if lj[1:].strip() else ""
            if ((BULLET_CO.match(lj) and not re.search(r"투자|계획|신설|매입|단위", lj))
                    or (re.search(r"[A-Za-z]{2}|㈜|\(주\)|주식회사", first) and not re.search(r"투자|계획|신설|매입|단위|설비", lj[:30]))):
                b = j
                break                                  # '○ 유니온스틸' · '▶ JW생명과학 당사의 생산은 …' — 다음 회사의 절(그 회사 생산설비 표를 투자로 읽던 것,
                #                                        동국홀딩스 · JW홀딩스, 3 · 4차 검증)
        if tight and j > a and re.match(r"^\[[^\]]{1,30}(?:부문|사업부|본부)\]\s*(?:[가-하]\s*\.|\d{1,2}\s*\.|\(\s*\d{1,2}\s*\))", lj):
            b = j
            break                                      # '[발전부문]가. 주요 매입처…' — 나눔 줄과 새 절 머리가 한 줄(삼천리 2023-06, 4차 검증)
        if tight and j - a < min_lines and lv == 1 and head_level(lines[j]) == 1 and own is not None and _head_order(lines[j], 1) == own:
            b = j
            break                                      # 바로 아래 같은 번호 머리('4. 설비의 신설…' 두 줄 아래 '4. 매출 및 수주상황', 사조산업 — 4차 검증)
        if j - a < min_lines:
            continue
        if srx is not None and len(lines[j]) <= max_len and srx.search(lines[j]):
            b = j
            break
        hl = head_level(lines[j])
        if hl is None and lv == 4 and len(lines[j]) <= 70 and SUB_GA.match(lines[j]):
            hl = 4
        if hl is None or hl > lv:
            continue
        if hl == 3 and paren_cell(lines[j], _next_ne(lines, j)):
            continue                                   # 괄호 칸('(단시간근로자)' · '(감사위원)') — 머리가 아니다
        if tight and hl == 3 and bare_paren and re.match(r"^\(\s*\d{1,2}\s*\)", lines[j].strip()):
            continue                                   # '6) 설비의 신설…' 아래 '(1) 진행중인 투자' · '(2) 향후 투자계획' — 한 단계 아래
        o = _head_order(lines[j], hl)
        if hl == 1 and parent is not None and o is not None and o <= parent:
            if tight and (seg_before(j) is not None or (o == parent and not sub_seen) or not re.search(r"투자|설비|신설|매입|계획", lines[j])) \
                    and (seg_before(j) is not None or not _num_list(lines, j, o)):
                #     설비 투자 말이 없는 숫자 머리('3. 영업활동에 필요한 소유 부동산' · '4. 매출 및 수주상황')는 하위 목록이 아니라 다음 절(LG · GS, 4차 검토)
                b = seg_before(j) or j
                break
            sub_seen = True
            continue                                   # 숫자 머리가 거꾸로 — 하위 목록
        if hl == 2 and lv == 2 and own is not None and o is not None and o <= own:
            if tight:
                b = j                                  # 설비 투자 '라.' 뒤 거꾸로 간 '가.' 는 다음 회사 · 부문의 절 — 바로 앞 나눔 줄('[연결대상 종속회사]' ·
                p = j - 1                              # '1) 비철금속 … (대상회사 : SMH, SMC)')부터 뺀다(고려아연 2018-09, 4차 검증)
                while p > a and (not lines[p].strip() or head_level(lines[p]) == 3 or BRACKET_SEG.match(lines[p].strip())):
                    if lines[p].strip():
                        b = p
                    p -= 1
                break
            continue                                   # 가나다 머리가 거꾸로 — 하위 목록
        b = j
        break
    return a, b


def cells(lines, a=0, b=None):
    """빈 줄을 뺀 (줄 번호, 칸) 목록."""
    b = len(lines) if b is None else b
    return [(i, lines[i]) for i in range(a, b) if lines[i]]


def run_after(cs, k, max_n=12, skip_nonnum=0):
    """cs[k] 다음부터 이어지는 숫자 칸들(‘-’ · ‘〃’ 는 건너뛰되 끊지 않음). 숫자 앞에 숫자 아닌 칸을 skip_nonnum 개까지 허용."""
    out, j, skipped = [], k + 1, 0
    while j < len(cs) and len(out) < max_n:
        c = cs[j][1]
        if c in ("-", "−", "〃", "해당없음", "해당사항없음"):
            j += 1
            continue
        n = numcell(c)
        if n is None:
            if not out and skipped < skip_nonnum:
                skipped += 1
                j += 1
                continue
            break
        out.append(n)
        j += 1
    return out


def unit_above(cs, k, span=60):
    """칸 k 위로 span 칸 안의 '(단위 …)' 줄 → 원 단위 배수(없으면 None)."""
    for j in range(k - 1, max(-1, k - span), -1):
        if "단위" in cs[j][1]:
            return unit_mul(cs[j][1])
    return None


def skel(s):
    return SKEL_RE.sub("", s or "")


def corp_key(name):
    """회사 이름 견주기 — ㈜ · (주) · 주식회사 · 띄어쓰기 · 문장부호를 지운다('HD현대(주)' = 'HD현대㈜' = '에이치디현대 주식회사' 는 아니다)."""
    u = re.sub(r"㈜|\(주\)|주식회사|\(유\)|유한회사", "", name or "")
    return skel(u).lower()


def sentences(text):
    return [x.strip() for x in SENT_END.split(text or "") if x and x.strip()]


# ── 사실 읽기 ──────────────────────────────────────────────────────────────────────────────────────
OMIT_RE = re.compile(r"기재하지\s*않|기재\s*예정|기재(?:를|을)?\s*생략|생략합니다|참고하시기\s*바랍니다|참조하시기\s*바랍니다|해당\s*사항\s*(?:이\s*)?없")
OMIT_TXT = re.compile(r"기재하지\s*않|기재\s*예정|기재(?:를|을)?\s*생략|생략합니다")
NOTHING_RE = re.compile(r"없어|없으므로|없기\s*때문|없는\s*관계로")       # '…이 없어 기재를 생략합니다' — 생략이 아니라 없음
STUB_CELLS = 8
GENDER_CELLS = ("남", "여")


def is_stub(text):
    """분기 stub — 짧고(2000자 아래) '기재하지 않습니다' · '기재 예정' 이 있으면서, 생략 · 참조 · '해당사항 없음' 줄과 머리 · 기준일 · 단위 줄을 빼면
    칸이 STUB_CELLS 개 아래이거나 값 칸(0 아닌 숫자 · 생년월 · 성별)이 셋 아래인 섹션. 한 항목만 생략하고 표는 다 적은 섹션(임원 표 + '직원은 기재하지
    않습니다', 소액주주 현황만 생략)은 stub 이 아니다 — 섹션을 통째로 버려 직원 수 · 등기임원 · 최대주주 · 발행주식 · 계열회사 16건(보고서 7개)을 놓치던 것(2026-10-30
    파싱 감사). 값이 모두 '-' 인 뼈대 표만 남긴 섹션은 stub(한전기술 분기 IX — 계열회사 수가 216 → 0 → 217 로 출렁이던 것). 400개 보고서의 stub 255곳 가운데 233곳은 칸 0~4개."""
    if not text:
        return True
    if len(text) >= 2000 or STUB_RE.search(text) is None:
        return False
    n = vals = 0
    prev = ""
    for ln in lines_of(text):
        s = ln.strip()
        if not s:
            continue
        p, prev = prev, s
        if OMIT_RE.search(s) or head_level(s) is not None or s.startswith(("(기준일", "(단위", "※", "☞", "*")) or s in (")", "-", "−"):
            continue
        n += 1
        u = s.replace(" ", "")
        nc = numcell(s)
        if (nc is not None and nc["v"] != 0) or s in GENDER_CELLS or ((YM_CELL.match(u) or DATE_CELL.match(u)) and not p.startswith("(기준일")):
            vals += 1
        if n >= STUB_CELLS and vals >= 3:
            return False
    return True


TENURE_RE = re.compile(r"^\d+(?:\.\d+)?\s*(?:년(?:\s*\d+\s*개월)?|개월)$|^\d{1,2}\.\d+$")


def _emp_slots(cs, k, max_n=12):
    """'합 계' 칸 다음 칸들 → [(값, 원문)] 과 근속연수 칸의 자리. '-' 는 0, 근속연수('8.5' · '18년 4개월' · '13개월')에서 멈춘다. 글 칸이 오면 멈춘다."""
    out, tenure = [], None
    for j in range(k + 1, min(len(cs), k + 1 + max_n)):
        c = cs[j][1].strip()
        u = c.replace(" ", "")
        if u in ("-", "−", "〃"):
            out.append((0, c))
            continue
        if TENURE_RE.match(u) and out:
            tenure = len(out)
            break
        n = numcell(c)
        if n is None or n["pct"] or "." in n["raw"]:
            break
        out.append((int(n["v"]), c))
    return out, tenure


def fact_emp(text):
    """직원 등의 현황 표의 '합 계' 행 → 직원 수.
    합계 칸은 산식으로 찾는다 — 오늘 꼴 [정규직 · 단시간 · 기간제 · 단시간 · 합계] 는 정규직 + 기간제 = 합계, 옛 꼴은 앞 칸들의 합 = 합계.
    산식이 안 맞으면 근속연수 칸 앞의 가장 큰 정수. 둘 다 안 되면 비운다(정규직 수를 직원 수로 읽던 것 — 하이트진로 '18년 4개월' 꼴, 2026-10-28 리뷰)."""
    L = lines_of(text)
    # '1. 임원 및 직원의 현황' 은 임원 표까지 덮는다 — 그 안 첫 '합 계'(현대로템 2017-09 21,250 + 4,778 = 26,028, 산식까지 맞음)를 직원 수로 읽던 것. 직원 소머리에서만 시작
    blk = find_block(L, r"(?<!및\s)(?<!및)직원\s*(?:등\s*)?(?:의\s*)?현황", max_len=50, min_lines=3)
    if not blk:
        return None
    cs = cells(L, *blk)
    for k, (i, c) in enumerate(cs):
        if not re.match(r"^(?:합\s*계|총\s*계)$", c):
            continue
        slots, tenure = _emp_slots(cs, k)
        v = [s[0] for s in slots]
        pick = None
        if len(v) >= 5 and v[4] > 0 and abs(v[0] + v[2] - v[4]) <= 1:
            pick = 4
        else:
            for p in range(2, min(len(v), 7)):                  # 옛 꼴 · [남 · 여 · 계] — 앞 칸들(양수 둘 이상)의 합 = 이 칸
                if v[p] > 0 and abs(sum(v[:p]) - v[p]) <= 1 and sum(1 for x in v[:p] if x > 0) >= 2:
                    pick = p
                    break
        if pick is None and tenure == 1 and v and v[0] > 0:
            pick = 0                                            # 합계 하나만 적은 꼴
        if pick is None:
            continue                                            # 칸만 늘어놓고 합계가 없는 꼴(SK하이닉스 2013-03 '8,067 · 11,929 · 173') — 비운다
        return {"v": v[pick], "raw": slots[pick][1], "line": cs[k][0]}
    return None


NAME_KO = re.compile(r"^[가-힣]{2,5}$")
NAME_EN = re.compile(r"^[A-Za-z][A-Za-z .\-']{1,30}$")
NAME_STOP = {"성명", "성별", "직위", "구분", "선임", "해임", "재선임", "신규", "임원", "직원", "합계", "소계", "상근", "비상근", "사내이사", "사외이사", "감사", "이사",
             "대표", "본인", "계", "총계", "담당", "업무", "경력", "주요경력", "기타", "없음", "해당없음", "남", "여", "등기임원", "미등기임원", "사장", "부사장", "전무", "상무"}
GENDER = ("남", "여")
REG_RE = re.compile(r"미등기|등기임원|사내이사|사외이사|독립\s*이사|기타비상무|비상무이사|비상임이사|감사(?:위원)?$|감사$|감\s+사$")   # '독립이사' — 2026년 사외이사의 새 이름(4차 검토)
CEO_RE = re.compile(r"대표\s*이사(?!\s*(?:후보|추천|선임|평가|위원))|\bCEO\b|대표\s*집행|각자\s*대표|공동\s*대표")   # '대표이사후보추천위원'(KB금융 사외이사) 은 아니다
CEO_BARE = re.compile(r"^(?:현\s*\)\s*)?[(\[]?\s*(?:각자\s*|공동\s*)?(?:대표\s*이사|CEO|대표\s*집행\s*임원)(?:\s*(?:사장|부사장|회장|부회장))?\s*[)\]]?"
                      r"(?:\s*[,，/]\s*(?:CFO|COO|CTO|CSO|사장|부사장|회장|부회장|이사회\s*의장|의장)?)*\s*$")
# 담당업무 둘째 줄로 올 수 있는 대표 자리만 — '(대표이사)' · '(CEO)' · '대표이사,' · '현) 대표이사, CFO' 도(포스코인터내셔널 · 피델릭스 · 대한해운 ·
# 두산밥캣, 5차 검토). 앞에 회사 이름이 붙은 주요경력 '대동기어대표이사,동아대' · '서서울CC 대표이사' 는 아니다
PAST_RE = re.compile(r"^(?:ㆍ|·|-|\s)*(?:前|\(전\)|전\)|전\s|엑스)")
NEW_EXEC_RE = re.compile(r"선임.{0,30}(?:아래|다음과)|(?:아래|다음과).{0,30}선임|선임\s*후보|(?:결산일|기준일|종료일)\s*(?:\([^)]{0,16}\))?\s*이후|"
                         r"이후.{0,40}(?:신규\s*선임|선임\s*및\s*퇴임|변동\s*(?:사항|내역|현황)|변경\s*사항)")
# 신규 선임 표 · 주총 선임 후보 표 · 기준일 뒤 표 머리('※ 결산일이후 변동사항' · '… 이후 제출일 현재까지 신규선임 및 퇴임 임원 현황', POSCO · LG화학, 3차 검증).
# '선임 예정' 만으로는 아니다 — 경력 칸 'DL이앤씨㈜ 사외이사 선임 예정'(케이티 2020-12, 검증)
GONE_NOTE = re.compile(r"사임|퇴임|해임|사직|전출|임기\s*만료")
OTHER_PERSON = re.compile(r"[,，][가-힣]{2,4}(?:사외이사|사내이사|독립이사|기타비상무이사|이사|감사|후보자?)")
POST_ONLY = re.compile(r"(?:대표\s*이사|의장|위원장|위원)\s*(?:직)?\s*(?:을|를|에서)?\s*$")       # '대표이사 사임' — 대표 자리만 내려놓고 이사는 그대로


def _gone_note(nt, nm, mark, others):
    """각주 nt 가 이 사람(nm)이 물러났다고 하는가. 이름(없으면 표시로 시작한 각주 전체)부터 다른 임원 이름 · 다음 마디('…하고' · '…하였으며') 앞까지에
    사임 · 퇴임 말이 있고, 그 말이 '대표이사 사임'(대표 자리만)이 아닐 때 — 한 각주가 앞사람 퇴임과 뒷사람 선임을 함께 적어 뒷사람까지 지우던 것(알테오젠 2025-12, 3차 검증)."""
    if nm in nt:
        seg = nt[nt.index(nm) + len(nm):]
    elif mark and not re.fullmatch(r"\*+", mark) and nt.lstrip("*(").startswith(mark.lstrip("*(")):
        seg = nt
    else:
        return False
    cut = min([seg.find(o) for o in others if o and o in seg] + [len(seg)])
    oth = OTHER_PERSON.search(seg)                  # 표에 없는 다른 사람 '…,박상은사외이사가 …'(애경산업 2025-06, 4차 검토)
    cut = min(cut, oth.start()) if oth else cut
    seg = re.split(r"하고|하였고|하였으며|되었고|되었으며|되고|이며|으며|;", seg[:cut], maxsplit=1)[0]
    m = GONE_NOTE.search(seg)
    if not m or re.search(r"재\s*선임", seg) or re.match(r"\s*예정", seg[m.end():]):
        return False                                # '… 재선임 및 … 임기만료 예정'(케이뱅크 2023-12, 4차 검토)
    return not POST_ONLY.search(seg[:m.start()])


def _same_owner(ka, kb):
    """두 최대주주 이름 키가 같은 사람 · 회사인가 — 같거나, 끊긴 토막('하이트' / '홀딩스(주)' 의 '홀딩스'), 뒤에 '외 3인' · '등' 만 붙은 것.
    앞부분만 같은 다른 회사(엘아이지 → 엘아이지넥스원 · 두산 → 두산중공업 · 녹십자 → 녹십자홀딩스)는 바뀐 것이다(3차 검증)."""
    if ka == kb or ka.endswith(kb) or kb.endswith(ka):
        return True
    short, long_ = (ka, kb) if len(ka) <= len(kb) else (kb, ka)
    return long_.startswith(short) and bool(re.fullmatch(r"외인?|등|외?특수관계인|및특수관계인|본인", long_[len(short):]))


CORP_NAMED = re.compile(r"(?:㈜|\(주\)|주식회사)\s*([가-힣A-Za-z][가-힣A-Za-z0-9&.\-]{1,19})|([가-힣A-Za-z][가-힣A-Za-z0-9&.\-]{1,19})\s*(?:㈜|\(주\)|주식회사)")


def _ceo_in(x, corp=None):
    """칸이 이 회사 대표이사를 말하는가 — 지난 경력('前 …') · 다른 회사 대표는 아니다. 대표 말 앞에 회사 표시(㈜ · (주) · 주식회사)가 있으면
    대표 말에 가장 가까운 그 회사 이름이 이 회사(corp — 수집 폴더의 회사 이름)일 때만 이 회사 대표('㈜LG유플러스 대표이사 부회장' ·
    '(주)GS리테일 대표이사'). 그 밖의 회사는 주주 · 자회사 · 합작사 모두 다른 회사('- (주)GS 대표이사' · '(주)효성 회장 및 대표이사' ·
    '㈜씨텍 대표이사' · '롯데첨단소재㈜ 대표이사 겸임'), 회사 이름을 모르면(corp 없음) 회사 표시만으로 다른 회사.
    주주 표와 맞대던 4차 규칙은 주주 표가 빈 분기 · 자회사 대표에서 보고서마다 뒤집혔다(GS리테일 · 효성티앤씨 · LG유플러스 · 롯데케미칼, 5차 검토).
    '공동관리인(겸직,대표이사)' 는 이 회사(DH오토넥스)."""
    m = CEO_RE.search(x or "")
    if not m or PAST_RE.match(x):
        return False
    pre = x[:m.start()]
    if not re.search(r"㈜|\(주\)|주식회사", pre):
        return True
    if not corp:
        return False
    near = max(CORP_NAMED.finditer(pre), key=lambda q: q.end(), default=None)
    return bool(near) and corp_key(near.group(1) or near.group(2)) == corp_key(corp)


def _name(c):
    u = re.sub(r"[\s·ㆍ]", "", c or "")
    u = re.sub(r"(?:\(?주\d+\)|\*+\d*)$", "", u)          # 각주 붙은 이름 '임종룡주1)' · '김철수*'(우리금융지주 · 명인제약, 검증)
    if NAME_KO.match(u) and u not in NAME_STOP:
        return u
    if NAME_EN.match((c or "").strip()):
        return (c or "").strip()
    return None


def fact_exec(text, corp=None):
    """등기임원 표 → [{name, pos, reg(사내·사외·감사·기타), ceo}]. 닻 = [성명][남|여][YYYY.MM] (성별 없는 옛 꼴은 [성명][YYYY.MM]).
    미등기임원 표(머리 '나. 미등기임원')는 들어오지 않게 블록을 끊고, 한 표에 섞인 옛 꼴은 등기임원여부 칸으로 거른다."""
    L = lines_of(text)
    blk = find_block(L, r"등기\s*임원|임원\s*(?:의\s*)?현황", max_len=40, min_lines=6,
                     stop_rx=r"^(?:[가나다라마바사아자차카타파하]\s*\.|\d{1,2}\s*\))\s*.*(?:미등기|직원|선임\s*후보|해임\s*대상|겸직|보수)")
    if not blk:
        return None
    cs = cells(L, *blk)
    anchors = []
    for k in range(1, len(cs) - 1):
        c = cs[k][1]
        if c in GENDER and YM_CELL.match(cs[k + 1][1].replace(" ", "")):
            nm = _name(cs[k - 1][1])
            if nm:
                anchors.append((k - 1, k + 2, nm))
        elif YM_CELL.match(c.replace(" ", "")) and cs[k - 1][1] not in GENDER:
            nm = _name(cs[k - 1][1])
            if nm and not (k >= 2 and cs[k - 2][1] in GENDER):
                anchors.append((k - 1, k + 1, nm))
    cut = None
    if anchors:                           # 임원 행 뒤 '신규 선임된 임원 현황은 아래와 같습니다' · 주총 선임 후보 표 — 기준일 뒤 사람이다(아이티센글로벌 2019-12)
        cut = next((n for n in range(anchors[0][0] + 1, len(cs)) if len(cs[n][1]) >= 15 and NEW_EXEC_RE.search(cs[n][1])), None)
        if cut is not None:
            anchors = [x for x in anchors if x[0] < cut]
    rows, seen = [], set()
    notes = []                            # 각주 — 한 줄에 이어 붙은 '*주1)… *주2)… *주3)…' 은 표시마다 나눈다(알테오젠 2024-09, 검증)
    # 각주는 이 표의 것만 — 첫 행부터 마지막 행 뒤 30칸(기준일 뒤 표 머리가 먼저면 거기)까지. 뒤 표(겸직 · 선임 후보)의 '주1) … 퇴임: 양기현, 박연호' 가
    # 같은 표시 '임종룡주1)' 의 행을 지워 임원 7명이 다 빠지던 것(우리금융지주 2023-12, 4차 검토)
    n_lo = anchors[0][0] if anchors else 0
    n_hi = min(cut if (anchors and cut is not None) else len(cs), (anchors[-1][1] + 30) if anchors else len(cs))
    for n_, (_, c) in enumerate(cs):
        if not (n_lo <= n_ < n_hi):
            continue
        if len(c) >= 10 and re.match(r"^\s*(?:[※*]|\(?\s*주\s*\d+\s*\))", c):
            if n_ + 1 < len(cs) and not re.match(r"^\s*(?:[※*]|\(?\s*주\s*\d+\s*\))", cs[n_ + 1][1]) and len(cs[n_ + 1][1]) <= 40:
                c = c + cs[n_ + 1][1]         # 다음 줄로 넘어간 각주 끝('…24.03.28자로 임' / '기만료로 퇴임', 알테오젠 2024-03)
            notes += [p for p in re.split(r"(?<![(*])(?=\*?\(?주\d+\))|(?=\*(?=[가-힣]))", re.sub(r"\s+", "", c)) if p]
    for idx, (k0, k1, nm) in enumerate(anchors):
        end = anchors[idx + 1][0] if idx + 1 < len(anchors) else min(len(cs), k1 + 24)
        body = [cs[j][1] for j in range(k1, end)]
        if len(body) < 3:
            continue
        if any(len(x) <= 24 and re.search(r"\(\s*퇴\s*임\s*\)|^\s*(?:퇴\s*임|사\s*임)\s*$", x) for x in body[:12]):
            continue                      # '등기임원(퇴임)' — 기준일 전에 물러난 사람(알테오젠 2023-03, 검증)
        raw = re.sub(r"[\s·ㆍ]", "", cs[k0][1])
        mark = raw[len(nm):] if raw.startswith(nm) and len(raw) > len(nm) else ""
        if mark and any(_gone_note(nt, nm, mark, [a[2] for a in anchors if a[2] != nm]) for nt in notes):
            continue                      # 각주 붙은 이름 + '…사임함' 각주('이승주*' · '양원호(주1)' — 이름 각주를 읽게 되며 다시 들어오던 퇴임자, 검증)
        pos = body[0]
        reg_cell = next((x for x in body[:4] if REG_RE.search(x)), "")
        if not reg_cell or "미등기" in reg_cell:
            continue                      # 등기임원여부 칸이 없는 행 = 미등기임원 표(SK하이닉스 2017 · 2020 은 머리 없이 145명이 이어진다) · 미등기 표시 행
        # 대표이사는 직위 · 등기임원여부 · 담당업무(상근여부 바로 뒤 칸)에서만 — 주요경력의 '前 ○○ 대표이사' 는 아니다
        stay = next((n for n, x in enumerate(body[:4]) if re.match(r"^(?:상근|비상근)$", x.replace(" ", ""))), None)
        duty = body[stay + 1] if stay is not None and stay + 1 < len(body) else ""
        duty2 = body[stay + 2] if stay is not None and stay + 2 < len(body) else ""
        duty2 = duty2 if CEO_BARE.match(duty2.strip()) else ""     # 담당업무 둘째 줄이 꼭 '대표이사' 일 때만('㈜LG유플러스 CEO' / '대표이사') — 주요경력 첫 줄
        #                                                            '원익대표이사' · 'IMM PE 대표이사' 를 대표이사로 읽던 것(원익홀딩스 · 대한전선 · 동화기업, 4차 검증)
        ceo = any(_ceo_in(x, corp) for x in (pos, reg_cell, duty, duty2))
        u = (pos + "|" + reg_cell).replace(" ", "")
        if "사외" in u or "독립이사" in u or (re.match(r"^\s*(?:사\s*외|독\s*립)\s*이\s*사(?!\s*후\s*보)", duty) and not re.search(r"기타비상무|비상무|비상임", u)):
            #                                         직위 '이사' · 담당업무 '사외이사'(지역난방공사, 검증) — 직위가 '기타비상무이사' 면 그쪽(인카금융서비스, 4차 검증)
            reg = "사외"
            ceo = False                                    # 사외이사는 대표이사가 아니다
        elif re.search(r"기타비상무|비상무|비상임", u) and not ceo:
            reg = "기타"                                   # 기타비상무이사 · 비상임이사 — '이사' 가 들어 있어도 사내이사가 아니다(BNK 2022-03, 리뷰)
        elif "감사" in u and "감사위원" not in u:
            reg = "감사"
        elif re.search(r"사내이사|등기임원|대표이사|이사|회장|사장|부사장|전무|상무|CEO|COO|CFO", u):
            reg = "사내"
        else:
            reg = "기타"
        if nm in seen:
            continue
        seen.add(nm)
        rows.append({"name": nm, "pos": pos[:20], "reg": reg, "ceo": bool(ceo), "line": cs[k0][0]})
    if not rows:
        return None
    return {"rows": rows, "n": len(rows), "ceo": [r["name"] for r in rows if r["ceo"]]}


OWNER_SELF = re.compile(r"^(?:최대주주\s*본인|본인|최대주주)$")
OWNER_TOTAL = re.compile(r"^(?:계|합\s*계|총\s*계)$")
KIND_COMMON = re.compile(r"보통|의결권\s*있|기명식")
KIND_ANY = re.compile(r"보통|우선|종류|의결권|기명|주식")


def _owner_nums(cs, k):
    """닻 칸 k 다음: (주식 종류 칸?) + 숫자 4개(기초 주식수 · 지분율 · 기말 주식수 · 지분율). '-' 는 0.
    관계 칸이 두 줄('최대주주' / '(본 인)', 현대백화점 2021-03)이면 괄호 줄을 건너뛴다."""
    j, kind = k + 1, ""
    if j < len(cs) and PAREN_ONLY.match(cs[j][1].strip()) and not KIND_ANY.search(cs[j][1]):
        j += 1
    if j < len(cs) and numcell(cs[j][1]) is None and cs[j][1] not in ("-", "−"):
        if KIND_ANY.search(cs[j][1]):
            kind = cs[j][1].replace(" ", "")
            j += 1
        else:
            return None, kind
    nums = []
    while j < len(cs) and len(nums) < 4:
        c = cs[j][1]
        if c in ("-", "−"):
            nums.append({"v": 0.0, "raw": c})
            j += 1
            continue
        n = numcell(c)
        if n is None:
            break
        nums.append(n)
        j += 1
    return (nums if len(nums) == 4 else None), kind


def fact_owner(text):
    """최대주주 및 특수관계인 표 → 최대주주 이름 · 본인 기말 지분율(보통주 행 합) · '계' 행 기말 지분율, 기초도 같이.
    첫 표 하나만 읽는다 — '계' 행을 먹었거나, 본인 행 뒤에 새 머리 · 새 '(기준일' · 이름이 다른 본인 행이 나오면 끝(최대주주의 최대주주 표 ·
    보고기간 뒤 기준일 표를 더해 지분이 두 배가 되던 것 — BNK 2019-09 · 풍산홀딩스 2022-12, 2026-10-28 리뷰)."""
    L = lines_of(text)
    blk = find_block(L, r"최대주주\s*(?:및|와)\s*(?:그\s*)?특수관계인", max_len=60, min_lines=8)
    cs = cells(L, *blk) if blk else cells(L)
    name, self1, self0, sh, total1, total0, line = None, 0.0, 0.0, 0.0, None, None, None
    others1 = 0.0                                      # 본인 아닌 행(특수관계인)의 기말 지분율 합 — '계' 행 검산용
    got_self = False
    for k, (i, c) in enumerate(cs):
        u = c.replace(" ", "")
        hl = head_level(c) if got_self else None
        if got_self and (u.startswith("(기준일") or (hl is not None and (hl <= 2 or c.startswith("[") or re.match(r"^(?:\(\s*\d{1,2}\s*\)|\d{1,2}\s*\))", c)))):
            break                                      # 새 머리 · 새 표 — '(우선주)' 같은 괄호 칸은 머리로 보지 않는다
        if got_self and numcell(c) is None and not OWNER_SELF.match(u) and not OWNER_TOTAL.match(u) and c not in ("-", "−") and not KIND_ANY.search(c):
            nums_o, kind_o = _owner_nums(cs, k)
            if nums_o is not None and not (kind_o and not KIND_COMMON.search(kind_o)):
                others1 += nums_o[3]["v"]
        if OWNER_SELF.match(u) and k >= 1:
            nums, kind = _owner_nums(cs, k)
            if nums is None or (kind and not KIND_COMMON.search(kind)):
                continue
            nm = re.sub(r"\s+", "", cs[k - 1][1])
            if PAREN_ONLY.match(cs[k - 1][1].strip()) and k >= 2 and numcell(cs[k - 2][1]) is None:
                nm = re.sub(r"\s+", "", cs[k - 2][1])            # 이름 칸 둘째 줄 '(등기)' — 이름은 그 앞 칸(한미글로벌 '김종훈' / '(등기)', 검증)
            if len(corp_key(nm)) < 2 and k >= 2 and numcell(cs[k - 2][1]) is None and len(cs[k - 2][1]) <= 30:
                nm = re.sub(r"\s+", "", cs[k - 2][1]) + nm          # 'SK스퀘어' / '㈜' 처럼 칸 안에서 끊긴 이름(SK하이닉스 2024-09)
            if name is None:
                name, line = nm, cs[k - 1][0]
            elif corp_key(re.sub(r"\(.*?\)$", "", nm)) != corp_key(re.sub(r"\(.*?\)$", "", name)):
                break                                  # 다른 이름의 '본인' — 다른 표(최대주주의 최대주주)
            self0 += nums[1]["v"]
            self1 += nums[3]["v"]
            sh += nums[2]["v"]
            got_self = True
        elif OWNER_TOTAL.match(u) and got_self and total1 is None:
            nums, kind = _owner_nums(cs, k)
            if nums is None or (kind and not KIND_COMMON.search(kind)):
                continue
            total0, total1 = nums[1]["v"], nums[3]["v"]
            break                                      # 첫 표의 '계' 까지
    if not got_self or name is None or not (0 <= self1 <= 100):
        return None
    if total1 is not None and not (0 <= total1 <= 100 and total1 + 0.01 >= self1):
        total1, total0 = None, None
    if total1 is not None and total1 >= 99.5 and self1 + others1 + 1.0 < total1:
        total1, total0 = None, None          # '계' 100% 인데 행 합이 그에 한참 못 미친다 — 발행주식 총수 줄을 '계' 로 읽은 것(산일전기 2026-03 행 합 45%, 3차 검증).
        #                                      행 합도 100% 면 진짜 100%(상장 전 HD현대중공업 2020-12)
    return {"name": name, "nkey": corp_key(name), "self": round(self1, 2), "self0": round(self0, 2), "total": (round(total1, 2) if total1 is not None else None),
            "total0": (round(total0, 2) if total0 is not None else None), "shares": sh, "line": line}


SHARES_RE = re.compile(r"^(?:[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ]+\s*\.\s*)?발행\s*주식\s*(?:의\s*)?총\s*수\s*(?:\([^)]*\))?$")


def fact_shares(text):
    """'발행주식총수' 라벨 뒤 첫 숫자(보통주 · 당기말)."""
    cs = cells(lines_of(text))
    for k, (i, c) in enumerate(cs):
        if SHARES_RE.match(c):
            nums = run_after(cs, k, max_n=6)
            if nums and nums[0]["v"] > 0:
                return {"v": int(nums[0]["v"]), "raw": nums[0]["raw"], "line": i}
    return None


RND_TOTAL = re.compile(r"^(?:연구\s*개발\s*비(?:용)?\s*(?:총\s*계|합\s*계|계)(?:\s*\(\*?\d\))?|경상\s*연구\s*개발\s*비(?:용)?\s*(?:총\s*계|합\s*계|계)?|연구\s*개발\s*비(?:용)?\s*(?:지출)?\s*총액)$")
RND_ANYTOTAL = re.compile(r"^(?:합\s*계|총\s*계)$")
RND_RATIO = re.compile(r"연구\s*개발\s*비(?:용)?\s*(?:/|÷|대)\s*매출|매출액?\s*대비\s*(?:연구개발비(?:용)?\s*)?비율|연구\s*개발\s*비(?:용)?\s*비율")
PERIOD_RE = re.compile(r"^제\s*\d+\s*기")


RND_ANCHOR = re.compile(r"연구\s*개발\s*비용|연구\s*개발\s*비\s*(?:지출|현황|내역)")


def _unit_near(cs, k, span=60):
    """칸 k 위로 span 칸 안의 가장 가까운 '(단위 …)' 줄 → (원 배수 또는 None, 그 칸 번호). '명' · '건' 같은 단위면 (None, 번호), 없으면 (None, None)."""
    for j in range(k - 1, max(-1, k - span), -1):
        if "단위" in cs[j][1]:
            return unit_mul(cs[j][1]), j
    return None, None


def fact_rnd(text):
    """[연구개발비용] 표 → 당기 연구개발비(원) · 매출 대비 비율(%).
    「6. 주요계약 및 연구개발활동」 전체가 블록이라 담당조직 인원 · 주요계약 표의 '합계' 가 먼저 나온다(압타바이오 · 에이비엘바이오 · 나이벡, 2026-10-28 리뷰) —
    ① 이름 붙은 합계 줄(연구개발비용 계 · 총계 · 합계, 경상연구개발비, 연구개발비 총액)만 먼저 보고 ② 없을 때만 맨 '합계 · 총계' 를 연구개발비용 머리(또는 표 이름 · 문장)
    뒤 40칸 안, 그 사이에 원 단위 줄이 있을 때 쓴다. 단위가 원이 아니면(명) 돈이 아니다. 첫 두 기수가 100배 넘게 다르면(당기만 원으로 적음 — GST 2019-09) 비운다."""
    L = lines_of(text)
    blk = find_block(L, r"\[\s*연구\s*개발\s*비용\s*\]|연구\s*개발\s*비용|연구\s*개발\s*활동", max_len=60, min_lines=4)
    if not blk:
        return None
    a, b = blk
    cs = cells(L, a, min(len(L), b))
    periods = [c for i, c in cs if PERIOD_RE.match(c.replace(" ", "")) and len(c) <= 14][:6]
    anchors = [k for k, (i, c) in enumerate(cs) if RND_ANCHOR.search(c) and len(c) <= 400]
    out = {}

    def take(k, i):
        nums = run_after(cs, k, max_n=8)
        if not nums or nums[0]["v"] <= 0 or nums[0]["pct"]:
            return None
        mul, _uj = _unit_near(cs, k)
        if not mul:
            return None
        pos = [n["v"] for n in nums[:2] if n["v"] > 0]
        if len(pos) == 2 and max(pos) / min(pos) >= 100:
            return "bad"
        out.update({"v": nums[0]["v"] * mul, "raw": nums[0]["raw"], "line": i, "unit": mul, "n_cols": len(nums)})
        return "ok"

    got = None
    for k, (i, c) in enumerate(cs):
        if RND_TOTAL.match(c):
            got = take(k, i)
            if got:
                break
    if got is None:
        for k, (i, c) in enumerate(cs):
            if not RND_ANYTOTAL.match(c):
                continue
            an = [x for x in anchors if x < k and k - x <= 40]
            _mul, uj = _unit_near(cs, k)
            if not an or uj is None or uj < an[-1]:
                continue
            got = take(k, i)
            if got:
                break
    for k, (i, c) in enumerate(cs):
        u = c.replace(" ", "")
        if "ratio" not in out and RND_RATIO.search(u):
            nums = run_after(cs, k, max_n=6, skip_nonnum=2)
            if nums and (nums[0]["pct"] or 0 <= nums[0]["v"] <= 100):
                out.update({"ratio": nums[0]["v"], "raw_ratio": nums[0]["raw"], "line_ratio": i})
                break
    if "v" not in out and "ratio" not in out:
        return None
    out["periods"] = periods
    out["part"] = bool(PART_RE.search(periods[0])) if periods else None     # 첫 기수가 분기 · 반기 · 누적이면 — 연간과 견주지 않는다
    return out


MODE_RE = {"capa": re.compile(r"생산\s*능력"), "prod": re.compile(r"생산\s*실적"), "util": re.compile(r"가동\s*[률율]")}
CALC_HEAD = re.compile(r"산출\s*(?:근거|방법|기준)|평균\s*가동\s*시간|가동\s*(?:가능\s*)?시간|생산\s*가능\s*량|1일\s*생산")   # 생산능력 산출 하위표의 머리
LABEL_SKIP = re.compile(r"단위|기준일|^\s*\)\s*$|^\(|산출\s*근거|생산능력|생산실적|가동|제\s*\d+\s*기|수량|금액|^구\s*분$|^부\s*문$|^품\s*목$|^사업\s*부문$|^주요\s*품목$|^사업소$|"
                        r"^(?:당|전|전전)\s*기\s*(?:말|누적|실적)?$|^(?:당|전)\s*분기|^(?:당|전)\s*반기|^누적|^실제|^평균|대수$|시간$|^기\s*초|^기\s*말|^증감|^비\s*고$|"
                        r"^합\s*계$|^총\s*계$|^소\s*계$|^계$")              # '전기' 는 지난 기 머리일 때만 — '전기유한공사' · '전기전자' 는 라벨(HD)


PROSE_RE = re.compile(r"[.,]$|습니다|입니다|였으며|으며|하였|있습|됩니다|기준으로|대비|[가-힣]{2,}[은는이가을를의]\s")


def _run_from(cs, k, max_n=12):
    """cs[k] 부터 이어지는 숫자 묶음 → (숫자들, 마지막으로 먹은 칸의 다음 번호). '-' · '〃' 는 건너뛰되 끊지 않는다."""
    out, j = [], k
    while j < len(cs) and len(out) < max_n:
        c = cs[j][1]
        if c in ("-", "−", "〃"):
            j += 1
            continue
        n = numcell(c)
        if n is None:
            break
        out.append(n)
        j += 1
    while j > k + 1 and cs[j - 1][1] in ("-", "−", "〃"):    # 꼬리의 '-' 는 다음 행 몫일 수 있다
        j -= 1
    return out, j


GROUP_RE = re.compile(r"부\s*문$|사업부$|㈜|\(주\)|Co\.|Ltd|Inc\.?|Corp|GmbH|LLC|법인$|공장$|사업장$|유한공사$")
PART_RE = re.compile(r"분기|반기|누적|개월")


WORD1 = {"등", "및", "외", "의", "또", "각"}                # 한 글자여도 낱말인 것 — 'TV, 모니터 등'


def clean_label(s):
    """표 칸 라벨 정리 — 칸 머리 띄어쓰기 찌꺼기('디 지 털 콕핏' → '디지털 콕핏', '전기전자부 문' → '전기전자부문', '사 업부 문' → '사업부문')를
    한 글자 덩어리끼리 · 앞뒤 낱말에 붙인다. '등' · '및' 같은 한 글자 낱말은 그대로."""
    toks = (s or "").split()
    out, lead = [], ""
    i = 0
    while i < len(toks):
        t = toks[i]
        if len(t) == 1 and re.match(r"[가-힣]", t) and t not in WORD1:
            run = t
            while i + 1 < len(toks) and len(toks[i + 1]) == 1 and re.match(r"[가-힣]", toks[i + 1]) and toks[i + 1] not in WORD1:
                i += 1
                run += toks[i]
            if len(run) >= 2:
                out.append(run)
            elif out and re.search(r"[가-힣]$", out[-1]):
                out[-1] += run                                  # '전기전자부 문'
            else:
                lead = run                                      # '사 업부 문' — 다음 낱말 앞에
        else:
            out.append(lead + t if lead else t)
            lead = ""
        i += 1
    if lead:
        out.append(lead)
    j = 1
    while j < len(out):                                         # '디지 털콕핏' — 앞 토막이 두 글자 이하인 한글끼리도 붙인다('디지털 콕핏' · '모니터 등' 은 그대로)
        a_, b_ = out[j - 1], out[j]
        if (re.fullmatch(r"[가-힣]+", a_) and re.fullmatch(r"[가-힣]+", b_) and len(a_) <= 2
                and a_ not in WORD1 and b_ not in WORD1):
            out[j - 1:j + 1] = [a_ + b_]
            continue
        j += 1
    return " ".join(out)


def _prod_key(labels, group):
    """한 행의 라벨(≤3) → (제품, 묶음). 회사 · 부문 꼴 라벨이 끝에 있으면 [제품, 회사] 꼴(HD), 앞에 있으면 [부문, 제품] 꼴(삼성).
    회사 · 부문 꼴이 없는데 라벨이 둘 이상이면 첫 라벨이 묶음(SDC · Harman). 라벨이 하나면 앞 행의 묶음을 이어 쓴다(병합 칸이 사라진 행)."""
    merged, frag = [], False                                   # frag = 마지막 항목이 한 글자 토막들로 지어졌나
    for x in labels:
        if not x:
            continue
        one = len(x) == 1 and re.match(r"[가-힣]", x) and x not in WORD1
        if merged and frag:
            merged[-1] += x                                    # '디' / '지' / '털콕핏' — 칸 안에서 끊긴 한 글자들을 다음 칸까지 잇는다
            frag = bool(one)
        else:
            merged.append(x)
            frag = bool(one)
    labels = [clean_label(x) for x in merged]
    if not labels:
        return None, group
    gi = [n for n, x in enumerate(labels) if GROUP_RE.search(x)]
    if gi and gi[-1] == len(labels) - 1 and gi[0] > 0:
        return labels[0], " ".join(labels[1:])                  # [제품, 회사(칸 안에서 끊겨 두 칸일 수도)]
    if gi and gi[0] == 0:
        return (" ".join(labels[1:]) or labels[0]), labels[0] if len(labels) > 1 else group
    if len(labels) >= 2:
        return " ".join(labels[1:]), labels[0]
    return labels[0], group


TOTAL_LABEL = re.compile(r"합\s*계|소\s*계|총\s*계|^계$")
ACCT_RE = re.compile(r"취\s*득|상\s*계\s*액|감가\s*상각|손상\s*차손|증\s*\(\s*감\s*\)|대\s*체\s*액|^\s*대\s*체\s*(?:\(\s*\*?\s*\d*\s*\))?\s*$|처\s*분|장부\s*가액|환율\s*변동|사업\s*결합")   # '대체(*)'(SK스퀘어, 4차 검증)
CALC_NOTE = re.compile(r"\d\s*[×*]\s*\d|[×=]\s*\d|\d\s*[=]|대당|당\s*연\s*\d")    # 산출근거 칸('총 기계 보유 75대 × 5.5억개 = 413억개' · '한 대당 연 5.5억개 생산', 서흥)
# '*' 는 숫자 사이일 때만 — 각주 표시 '엠앤엠(*1)' · 'F&C(*3)' 는 산출근거가 아니다(LS · CJ, 5차 검토)
FOOT_CELL = re.compile(r"^\(?\s*(?:\*+\s*\d*|주\s*\d+)\s*\)?$")   # 각주 표시만 있는 칸('(*2)' · '*3' · '(주1)') — 라벨 · 제품이 아니다, 건너뛴다(서연이화 '중국' / '(*2)')


def _total_before(cs, k, span=6):
    """숫자 묶음 cs[k] 바로 앞의 라벨(‘-’ · 괄호 덧말 건너뛰고 처음 만나는 글 칸)이 합계 · 소계인가."""
    for j in range(k - 1, max(-1, k - 1 - span), -1):
        c = cs[j][1].strip()
        if c in ("-", "−", "〃") or PAREN_ONLY.match(c):
            continue
        if numcell(c) is not None:
            return False
        return bool(TOTAL_LABEL.search(c.replace(" ", "")))
    return False


def _row_labels(cs, k, max_n=6):
    """숫자 묶음 cs[k] 앞의 라벨 칸들(문서 순서) — 숫자 · '-' · 표 머리 · 단위 · 문장에서 멈춘다. 줄 안의 '생산능력' 같은 갈래 칸은 건너뛴다.
    칸 안에서 끊긴 한 글자들('디' / '지' / '털콕핏')은 다음 칸까지 잇는다."""
    labels = []
    for j in range(k - 1, max(-1, k - 1 - max_n), -1):
        cj = cs[j][1]
        if numcell(cj) is not None or cj in ("-", "−"):
            break
        uj = cj.replace(" ", "")
        if any(rx.search(uj) for rx in MODE_RE.values()):
            continue
        if PAREN_ONLY.match(cj.strip()) and not re.match(r"^\((?:단위|기준일)", cj.strip()):
            labels.append(cj)                          # 칸 안 둘째 줄 덧말('(오산)' · '(VCB)' · '(국내)') — 공장 · 기종이 키에 남게(신흥에스이씨 · LS일렉트릭, 2026-10-30 검증)
            continue
        if FOOT_CELL.match(cj.strip()) or CALC_NOTE.search(cj):
            continue                                   # 각주 표시 칸 · 산출근거 칸은 키가 아니다 — 보고서마다 바뀌어 전년 짝을 잃던 것(서흥 '…87대 × 5.3억개 = 460억개', 4차 검증)
        if LABEL_SKIP.search(cj) or len(cj) > 40 or DATE_RE.match(uj) or PROSE_RE.search(cj):
            break
        labels.append(cj)
    labels.reverse()
    merged, frag = [], False
    for x in labels:
        one = len(x) == 1 and re.match(r"[가-힣]", x) and x not in WORD1
        if merged and frag:
            merged[-1] += x
        else:
            merged.append(x)
        frag = bool(one)
    return [clean_label(x) for x in merged]


def fact_prod(text):
    """생산능력 · 가동률 — 다. 생산능력, 생산실적, 가동률 블록의 숫자 묶음마다 (제품 · 묶음 라벨, 첫 숫자 / 가동률은 % 칸).
    생산능력 행은 숫자가 둘 이상(기수 열)이어야 한다 — 옛 보고서의 토막 난 문장 속 숫자를 행으로 읽지 않게.
    키는 '제품 · 묶음'(병합 칸이 사라진 행은 앞 행의 묶음을 잇는다 — 같은 제품명이 회사마다 있을 때 '(2)' 순번으로 짝짓던 것). 첫 기수 머리에 분기 · 반기 · 누적이
    있으면 part=True — 비교 짝과 기준이 다르면 견주지 않는다."""
    L = lines_of(text)
    blk = find_block(L, r"생산\s*능력", max_len=60, min_lines=3)
    if not blk:
        return None
    a, b = blk
    if head_level(L[a]) is None:            # 표 안 라벨('생산능력')에서 시작했으면 제품 이름이 그 위에 있다
        a = max(0, a - 8)
    cs = cells(L, a, b)
    p0 = next((c for i, c in cs if PERIOD_RE.match(c.replace(" ", "")) and len(c) <= 20), None)
    part = bool(PART_RE.search(p0)) if p0 else None
    mode = "capa"
    capa, util = {}, {}
    product, prev_full = None, []
    in_table = False                         # 표 머리('(단위' · '부 문' · '품 목' · '구 분') 뒤에서만 행을 읽는다 — 표 위 문장이 칸처럼 토막 난 것('영' / '상기기' / '77.7%', 삼성 2021-06) 은 행이 아니다
    k = 0
    while k < len(cs):
        i, c = cs[k]
        u = c.replace(" ", "")
        hits = [m for m, rx in MODE_RE.items() if rx.search(u)]
        if numcell(c) is None:
            heady = head_level(c) is not None or bool(re.match(r"^[①-⑳⑴-⒇]", u)) or bool(SUB_GA.match(c)) or bool(re.match(r"^\(.{2,14}\)$", u))
            if heady and len(u) <= 30 and CALC_HEAD.search(u) and not re.search(r"생산\s*능력\s*(?:및|과|,|ㆍ|·)", c):
                mode, prev_full = "calc", []
                k += 1
                continue                                   # '(2) 생산능력의 산출근거' · '② 산출방법' · '(나) 평균가동시간' — 1일 생산가능량 · 가동시간 표는 생산능력이 아니다
                #                                            (유나이티드제약 액상Vial 2 → 25 '+1,144%', 3차 검증). 표 안 여부(in_table)는 그대로 — 다음 절이 '(단위' 머리 없이
                #                                            가동률 표를 이어 쓰는 보고서(대동 '② 당해 사업연도의 가동률…')
            if mode == "calc":
                if hits and (heady or (hits == ["util"] and len(u) <= 24)):
                    # 산출 표의 머리 칸 '생산능력' 이 아니라 다음 절 머리 · 가동률 표의 짧은 머리 칸('평균가동률(%)')에서 돌아간다 — '(2) 당해 사업연도의 가동률' 이
                    # 각주 줄에 붙은 대동 2022-06(4차 원장 대조). 산식 글('역일 x 가동율 x 작업율', 동국홀딩스 · '가동율 100%를 기준으로', 동성화인텍)은 아니다(4차 검증)
                    mode = "prod" if "prod" in hits else ("util" if "util" in hits else "capa")
                    prev_full = []
                    if head_level(c) is not None or re.match(r"^\(.{2,14}\)$", u):
                        in_table = False
                k += 1
                continue
            if len(hits) == 1 and len(u) <= 24:
                mode = hits[0]
                if head_level(c) is not None or re.match(r"^\(.{2,14}\)$", u):
                    in_table, prev_full = False, []    # '(가동률)' · '바. 당해 사업연도의 가동률' — 새 표가 온다
            elif u.startswith("(단위") or re.match(r"^(?:부문|품목|구분|사업부문|주요품목|제품|사업소)$", u):
                in_table = True
            elif (not hits and not LABEL_SKIP.search(c) and len(c) <= 40 and not DATE_RE.match(u) and not PROSE_RE.search(c)
                  and c.strip() not in ("-", "−", "〃") and not CALC_NOTE.search(c) and not FOOT_CELL.match(c.strip())):
                product = c                                # '-' 칸 · 산출근거 글('총기계보유75대×5.5억개=413억개')은 제품이 아니다(LG화학 · 서흥, 검증)
            k += 1
            continue
        nums, k_end = _run_from(cs, k, max_n=12)
        if not nums or not in_table:
            k = max(k_end, k + 1) if nums else k + 1
            continue
        if _total_before(cs, k):
            k = max(k_end, k + 1)
            continue                                       # '합 계' / '(금액 기준)' / '-' 뒤 숫자 — 합계 줄을 앞 제품('기 타' · '-') 이름으로 읽던 것(LG화학 · JW홀딩스, 검증)
        if k >= 1 and cs[k - 1][1].strip() in ("-", "−"):
            k = max(k_end, k + 1)
            continue                                       # 지금 기 칸이 '-' — 옆 칸(전기 · 연간 값)을 지금 값으로 읽지 않는다(부광약품 당의정 194 → 773 · 지역난방공사, 검증)
        own = _row_labels(cs, k)
        if any(ACCT_RE.search(x) for x in own):
            k = max(k_end, k + 1)
            continue                                       # 유형자산 변동표 줄('상계액' · '취득' · '감가상각비')은 제품이 아니다(해성디에스 · LG생활건강, 검증)
        if not own and product:
            own = [clean_label(product)]                   # '생산실적' · '가동율(%)' 줄 — 제품은 앞 줄의 것(인터로조)
        if not own:
            k = max(k_end, k + 1)
            continue
        # 병합 칸은 첫 줄에만 있고 다음 줄에서 사라진다 — 모자란 앞 칸을 앞 줄에서 이어받아 줄마다 안정된 키(HD 는 사업소, 하이트진로는 품목이 병합)
        full = prev_full[:len(prev_full) - len(own)] + own if 0 < len(own) < len(prev_full) else own
        prev_full = full
        if any(TOTAL_LABEL.search(x) for x in own):
            k = max(k_end, k + 1)
            continue                                       # 합계 · 소계 줄은 제품이 아니다
        key = re.sub(r"\s+", "", "·".join(full))
        name = " ".join(own)
        if len(own) == 1 and GROUP_RE.search(own[0]) and len(full) > 1:
            name = full[-2] + " " + own[0]                 # '전주공장' 만 있는 줄 — '맥주 전주공장'
        row = {"line": cs[k][0], "name": name[:60], "part": part, "ctx": (full[-len(own) - 1] if len(full) > len(own) else "")}
        ncol = 0
        while k + ncol < len(cs) and (numcell(cs[k + ncol][1]) is not None or cs[k + ncol][1] in ("-", "−", "〃")):
            ncol += 1                                      # 기수 칸 수 — 지난 기가 '-' 인 새 라인('동결건조 | 77 | - | -', 유나이티드제약 2013-09, 3차 검증)도 행
        if mode == "capa" and not nums[0]["pct"] and (len(nums) >= 2 or ncol >= 2) and nums[0]["v"] > 0:
            if key not in capa:
                capa[key] = dict(row, v=nums[0]["v"], raw=nums[0]["raw"])
        elif mode == "util":
            pc = next((n for n in nums if n["pct"]), None)
            if pc is None and 0 < nums[0]["v"] <= 100:
                pc = nums[0]
            if pc is not None and 0 < pc["v"] <= 200 and key not in util:
                util[key] = dict(row, v=pc["v"], raw=pc["raw"])
        k = max(k_end, k + 1)
    if not capa and not util:
        return None
    for d in (capa, util):                                 # 같은 보고서 안에서 이름이 겹치면 이어받은 앞 칸을 붙인다('고압차단기 · 현대중공(중국)')
        seen = {}
        for x in d.values():
            seen[x["name"]] = seen.get(x["name"], 0) + 1
        for x in d.values():
            if seen[x["name"]] > 1 and x["ctx"]:
                x["name"] = (x["name"] + " · " + x["ctx"])[:60]
            x.pop("ctx", None)
    return {"capa": capa, "util": util}


def fact_affil(text):
    """'계열회사의 수' 표 → 상장 · 비상장 · 계."""
    cs = cells(lines_of(text))
    for k, (i, c) in enumerate(cs):
        if not (re.search(r"계열회사의\s*수", c) and len(c) <= 30):
            continue
        j = k + 1
        while j < len(cs) and re.match(r"^(?:상\s*장|비\s*상\s*장|계|합\s*계|구\s*분)$", cs[j][1]):     # 소머리
            j += 1
        if j < len(cs) and numcell(cs[j][1]) is None:                                            # 기업집단 이름('-' 일 수도)
            j += 1
        vals = []
        while j < len(cs) and len(vals) < 3:
            x = cs[j][1]
            if x in ("-", "−"):
                vals.append((0, x))
            else:
                n = numcell(x)
                if n is None or n["pct"]:
                    break
                vals.append((int(n["v"]), x))
            j += 1
        if not vals:
            return None
        if len(vals) == 1:
            return {"v": vals[0][0], "listed": None, "unlisted": None, "raw": vals[0][1], "line": cs[j - 1][0]}
        listed, unlisted = vals[0][0], vals[1][0]
        total = vals[2][0] if len(vals) == 3 and vals[2][0] == listed + unlisted else listed + unlisted
        return {"v": total, "listed": listed, "unlisted": unlisted, "raw": vals[-1][1], "line": cs[j - 1][0]}
    return None


PURPOSE_ST = re.compile(r"^(?:영위|미영위|영위예정|영위중|미영위\(.*\)|영위\(.*\))$")


def fact_purpose(text):
    """[사업목적 현황] 표 → [{no, text, status}]. 사업목적 칸이 칸 안 줄바꿈으로 여러 줄이면(HD현대일렉트릭 2024-06 55번 '신ㆍ재생에너지' / '관련 사업(발전사업' / …)
    영위 여부 칸이나 다음 번호 칸까지 이어 붙인다 — 안 그러면 같은 줄이 보고서마다 추가 · 삭제로 뒤바뀐다(2026-10-28 리뷰)."""
    L = lines_of(text)
    blk = find_block(L, r"\[\s*사업\s*목적\s*현황\s*\]|사업\s*목적\s*현황", max_len=40, min_lines=2)
    if not blk:
        return None
    cs = cells(L, *blk)
    rows = []
    for k in range(len(cs) - 1):
        c = cs[k][1]
        if not (re.match(r"^\d{1,3}$", c) and re.search(r"[가-힣]", cs[k + 1][1]) and numcell(cs[k + 1][1]) is None):
            continue
        parts, st, j = [], "", k + 1
        while j < len(cs) and j <= k + 6:
            x = cs[j][1]
            u = x.replace(" ", "")
            if PURPOSE_ST.match(u):
                st = u
                break
            if re.match(r"^\d{1,3}$", x) or (parts and head_level(x) is not None and not paren_cell(x, cs[j + 1][1] if j + 1 < len(cs) else None)):
                break
            parts.append(x)
            j += 1
        txt = " ".join(parts).strip()
        if len(skel(txt)) < 2:
            continue
        rows.append({"no": int(c), "text": txt[:160], "key": skel(txt)[:80], "status": st, "line": cs[k + 1][0]})
    return {"rows": rows, "n": len(rows)} if rows else None


def fact_charter(text):
    """정관 이력 표 → [{date, text}] (날짜 칸이 닻)."""
    L = lines_of(text)
    blk = find_block(L, r"정관\s*이력|정관\s*변경\s*(?:이력|내역|사항)|정관의\s*최근\s*개정", max_len=40, min_lines=2)
    if not blk:
        return None
    cs = cells(L, *blk)
    rows = []
    for k, (i, c) in enumerate(cs):
        m = DATE_CELL.match(c.replace(" ", ""))
        if not m:
            continue
        date = "%s.%02d.%02d" % (m.group(1), int(m.group(2)), int(m.group(3)))
        body = []
        for j in range(k + 1, min(len(cs), k + 30)):
            if DATE_CELL.match(cs[j][1].replace(" ", "")) or (head_level(cs[j][1]) is not None and not paren_cell(cs[j][1], cs[j + 1][1] if j + 1 < len(cs) else None)):
                break
            body.append(cs[j][1])
        txt = " ".join(x for x in body if not re.match(r"^제\s*\d+\s*기\s*(?:정기|임시)?\s*(?:주주총회)?$|^(?:정기|임시)\s*주주총회$|^-$", x.replace(" ", "")))[:200]
        rows.append({"date": date, "text": txt, "line": i})
    return {"rows": rows, "n": len(rows)} if rows else None


MONEY_RE = re.compile(r"(?<![\d.])(\d[\d,]*(?:\.\d+)?)\s*(조|억|천만|백만|천|만)?\s*원(?![가-힣])")


def money_won(s):
    """글 속 원화 금액 가운데 가장 큰 것 — '과태료 126,794천원' → 1.26794e8, '0.8백만원' → 8e5. 외화 · 금액 없음은 None."""
    best = None
    for m in MONEY_RE.finditer((s or "").replace(" ", "")):
        try:
            v = float(m.group(1).replace(",", ""))
        except ValueError:
            continue
        v *= {"조": 1e12, "억": 1e8, "천만": 1e7, "백만": 1e6, "천": 1e3, "만": 1e4, None: 1.0}[m.group(2)]
        if best is None or v > best:
            best = v
    return best


ORG_RE = re.compile(r"(?:청|부|원|위원회|법원|공사|국|처|서|시|군|구|당국|기관|성|단체|공단|협회|거래소|금감원|검찰|경찰|세관|Court|Agency|Ministry|Department|"
                    r"Commission|Office|Authority|Bureau|Administration|Council|Government|Municipal|Regulator|Service|Board|Tribunal)\s*(?:\(.*\))?$|"
                    r"공정거래|금융위|금융감독|국세|관세|노동|환경|법원|검찰|경찰|EU|FTC|SEC|DOJ|EPA|CMA|FCC|BIS|OFAC")
WHO_RE = re.compile(r"당사|법인|종속|자회사|임직원|대표|이사|직원|㈜|\(주\)|회사|^\(|\)$|본인|개인|임원")
HEAVY_RE = re.compile(r"과징금|고발|기소|구속|영업\s*정지|업무\s*정지|자격\s*제한|등록\s*취소|허가\s*취소|면허\s*취소|시정명령|검찰\s*송치|형사|징역")


def fact_sanction(text):
    """제재 [요약] 표 → [{date, org, who, what, amount, won}] (날짜 칸이 닻)."""
    L = lines_of(text)
    blk = find_block(L, r"^\d{1,2}\s*\.\s*제재", max_len=40, min_lines=2)
    if not blk:
        return None
    cs = cells(L, *blk)
    rows = []
    for k, (i, c) in enumerate(cs):
        m = DATE_CELL.match(c.replace(" ", ""))
        if not m:
            continue
        date = "%s.%02d.%02d" % (m.group(1), int(m.group(2)), int(m.group(3)))
        body = []
        for j in range(k + 1, min(len(cs), k + 10)):
            if DATE_CELL.match(cs[j][1].replace(" ", "")) or len(cs[j][1]) > 120:
                break
            body.append(cs[j][1])
        if len(body) < 2:
            continue
        if (len(body[0]) <= 4 and len(body) >= 3 and not ORG_RE.search(body[0]) and not WHO_RE.search(body[1]) and numcell(body[1]) is None
                and len(body[1]) <= 30 and ORG_RE.search(body[0] + body[1])):
            body = [body[0] + body[1]] + body[2:]                    # '광주' / '광역시청' 처럼 칸 안에서 끊긴 기관 이름 — '대법원' 처럼 혼자 기관이면 잇지 않는다(BNK, 리뷰)
        if not ORG_RE.search(body[0]):
            continue                                                 # 기관이 아니면 제재 표의 행이 아니다(사고 · 소송 목록)
        wons = [(money_won(x), x) for x in body[:6]]
        wons = [(w, x) for w, x in wons if w]
        won, amt = (max(wons, key=lambda t: t[0]) if wons else (None, ""))
        if not amt:
            amt = next((x for x in body[:6] if re.search(r"(?:USD|US\$|\$|EUR|UZS|CNY|RMB|JPY|GBP)\s*[\d,.]+", x) and len(x) <= 40), "")
        what = " · ".join(x for x in body[1:4] if x != amt)[:60]
        rows.append({"date": date, "org": body[0][:30], "who": body[1][:30], "what": what, "amount": amt[:40], "won": won,
                     "heavy": bool(HEAVY_RE.search(" ".join(body[:5]))), "key": date + "|" + skel(body[0])[:4], "line": i})
    return {"rows": rows, "n": len(rows)} if rows else None


PERIOD_CELL = re.compile(r"^'?\d{2,4}\s*['.년]\s*\d{1,2}\s*[~∼\-–]|^'?\d{2,4}\s*['.년]\s*\d{1,2}\s*[.월]?\s*$")
# 설비 투자 행 이름이 될 수 없는 칸 — 자산 형태('기계장치 外') · 투자 효과('생산능력증대' · '매출 및 수익증대') · 투자 갈래('신설 및 증설' · '보완투자') ·
# 지역('국 내' · '인천, 포항,당진'). 괄호 칸을 고쳐 표가 끝까지 읽히자 현대제철 · 효성 표에서 이런 칸이 이름이 되어 같은 투자가 해마다 '새로 적힘' 으로 오르던 것(2026-10-30 검토)
CAPEX_HARD = re.compile(       # 이름 고를 때 뒤로 — 자산 형태 · 지역 · '기타'
    r"^(?:국\s*내|해\s*외|국\s*내\s*외|기\s*타|"
    r"(?:기\s*계\s*장\s*치|건\s*물|토\s*지|구\s*축\s*물|차량\s*운반구|공\s*기\s*구(?:\s*비\s*품)?|비\s*품|유형\s*자산|무형\s*자산|설\s*비|시\s*설|기\s*계|장\s*비|"
    r"생산\s*설비|건설\s*중인\s*자산)(?:\s*(?:外|외|등|및\s*기타))?)$")
CAPEX_GENERIC = re.compile(    # 새 투자로 올리지 않는 이름 — 위 + 투자 효과 · 갈래(그 표에서 이름 칸일 수는 있다 — 아세아 '품질개선')
    r"^(?:신\s*설|증\s*설|신\s*설\s*(?:및|/|·|ㆍ)\s*증\s*(?:설|대)|신규\s*투자\s*(?:/|및)?\s*증\s*대|신규\s*투자|합\s*리\s*화|보\s*완\s*투\s*자|유\s*지\s*보\s*수|"
    r"보\s*수\s*유\s*지|설비\s*개선|생산\s*(?:성|능력)\s*(?:향상|증대|증가|확충|확대)|원가\s*절감|품질\s*(?:향상|개선)|(?:매출|수익)(?:\s*및\s*수익)?\s*(?:증대|확대)|"
    r"경쟁력\s*(?:강화|제고)|(?:생산\s*)?효율(?:\s*성)?\s*(?:향상|개선|증대|제고)|사업\s*영역\s*확대|"
    r"(?:안전|환경|안전\s*환경|환경\s*안전)\s*(?:개선|강화|관리)|품질\s*확보)$")
PLACES = set("서울 부산 대구 인천 광주 대전 울산 세종 경기 강원 충북 충남 전북 전남 경북 경남 제주 포항 당진 순천 광양 여수 구미 창원 평택 아산 천안 청주 "
             "화성 시화 안산 오산 이천 군산 익산 김천 거제 울진 서산 대산 온산 오창 진천 음성 김해 양산 진주 원주 춘천 목포 영암 나주 반월 남동 송도 "
             "국내 해외 본사 중국 미국 일본 베트남 인도 유럽 멕시코 브라질 폴란드 헝가리 체코 인도네시아 태국 말레이시아".split())
ASSET_WORDS = set("토지 건물 구축물 기계장치 기계 설비 장비 시설 차량 차량운반구 공구 공기구 공기구비품 비품 집기 집기비품 금형 소프트웨어 유형자산 무형자산 건설중인자산 "
                  "환경설비 생산설비 부대설비 공장설비 전산설비 전산기기 사무기기 건축물 부대시설 기타 등 外 "
                  "부속설비 건물부속설비 치공구 시설장치 기계설비 건 사용권자산".split())        # '건,구축물' · '건물부속설비' · '치공구'(3차 검증) · '사용권자산'(삼천리, 4차)


def _capex_hard(x):
    """설비 투자 칸이 이름이 못 되는 자산 형태 · 지역 · '기타' 인가 — 끝 쉼표 · 가운뎃점은 떼고, 쉼표로 이은 지명 · 자산 목록('인천, 포항,당진' · '토지, 건물')도.
    '연고, 크림제' 같은 제품 목록은 이름이다(JW홀딩스)."""
    s = re.sub(r"[\s,.·ㆍ]+$", "", (x or "").strip())
    if CAPEX_HARD.match(s):
        return True
    toks = [re.sub(r"(?:外|외|등)$", "", t.replace(" ", "")) for t in re.split(r"\s*[,ㆍ·/]\s*", s) if t]
    toks = [t for t in toks if t]
    sp = [t for t in re.split(r"\s+", s) if t]
    if len(sp) >= 2 and all(re.sub(r"(?:外|외|등)$", "", t) in PLACES for t in sp):
        return True                              # 띄어 쓴 지명 '충남 당진'(JW홀딩스 토지 칸, 4차 검증)
    if len(toks) == 1:
        return toks[0] in ASSET_WORDS            # '환경설비 등'(아모레퍼시픽, 검증)
    return len(toks) >= 2 and all(t in PLACES or t in ASSET_WORDS for t in toks)


def _capex_generic(x):
    """어느 투자인지 모르는 이름인가 — 자산 형태 · 지역 · '기타' 와 투자 효과 · 갈래('생산능력증대' · '보완투자' · '신설/증대,'),
    그 말들을 쉼표로 늘어놓은 것('생산성향상, 매출증대', 나이벡 — 5차 검증)."""
    if _capex_hard(x) or CAPEX_GENERIC.match(re.sub(r"[\s,.·ㆍ]+$", "", (x or "").strip())):
        return True
    parts = [t for t in re.split(r"\s*[,，ㆍ·/]\s*", (x or "").strip()) if t]
    return len(parts) >= 2 and all(_capex_hard(t) or CAPEX_GENERIC.match(t) for t in parts)
YEAR_SPAN = re.compile(r"^'?\d{2,4}년?[~∼\-–]'?\d{2,4}(?:년|$)")       # 해만 적힌 기간('2017년 ~ 2019년' · '2017~2019') — ISO 날짜 '2018-10-01' 은 아니다(JW홀딩스, 검증)
NOTE_MARK = re.compile(r"^(?:주\s*\d*\s*\)|\(\s*주\s*\d*\s*\)|\*+\s*\d*\)?)$")       # 각주 표시 칸 '주2)' · '(주1)' · '*1'
CAPEX_DATE_LED = re.compile(r"^'?(?:19|20)\d{2}(?:년|[.\-/~∼]\s*\d)|^'\d{2}[.년]")   # 날짜로 시작하는 상태 칸('2018.12.31/투자종료' · '2020년 완공') — '2000톤 프레스' 는 이름(태웅, 3차 검증)
CURRENCY_CELL = re.compile(r"^(?:USD|US\$|EUR|JPY|CNY|RMB|GBP|CHF|HKD|SGD|AUD|KRW|WON|원화|외화|통화)$", re.I)   # 통화 칸 — 합계의 둘째 통화 줄 'JPY' 가 행이 되던 것(흥아해운, 3차 검증)


def _join_qual(g):
    """칸 안 둘째 줄 괄호 덧말 → 앞 라벨에 잇는다('보수 유지' / '(노후설비 교체외)' — 덧말만 이름이 되어 다른 표의 '노후설비 교체외' 줄과 겹쳐 지워지던 것, 아세아시멘트, 3차 검증)."""
    out = []
    for x in g:
        if out and PAREN_ONLY.match(x.strip()) and numcell(out[-1]) is None and not PERIOD_CELL.match(_qn(out[-1])) and out[-1] not in DASHES:
            out[-1] = out[-1] + " " + x.strip()
        else:
            out.append(x)
    return out


def _qn(x):
    """기간 칸 견주기용 — 띄어쓰기를 지우고 백틱 · 굽은 따옴표를 ' 로('`22.01 ~ `25.12', HD건설기계 2022, 검증)."""
    return (x or "").replace(" ", "").replace("`", "'").replace("’", "'").replace("‘", "'")


def _period_ish(x):
    """투자기간 칸 — '25.01~'26.12 · 2025.03 · '2017년 ~ 2019년'(해만) · '`22.01 ~ `25.12'. 소수('13.4' · '143.69')는 아니다(검증)."""
    u = _qn(x)
    if YEAR_SPAN.match(u):
        return True
    return bool(PERIOD_CELL.match(u)) and bool(re.search(r"'|^\d{4}|년|월|[~∼\-–]", u))


CAPEX_START = r"설비의\s*신설|신설\s*[ㆍ·,]?\s*매입\s*계획|진행\s*중인\s*투자|투자\s*계획\s*등?\s*(?:\(\s*단\s*위[^)]{0,20}\))?$"   # '(나) 향후 투자계획 (단위 : 백만원)'(아이디스, 5차 검토)
CAPEX_MORE = re.compile(r"설비의\s*신설|신설\s*[ㆍ·,]?\s*매입\s*계획|진행\s*중인\s*투자|향후\s*투자\s*계획|설비\S{0,3}\s*투자\s*계획")   # '(2) 생산설비의 투자계획 등'(나이벡, 5차)    # 둘째 블록부터는 이 말의 머리만(회사마다 따로 적은 표)
CAPEX_BUCKET = re.compile(r"^\d+\s*(?:[~∼\-–]\s*\d+\s*)?(?:개월|년|일|분기)")         # 연령 구간 칸('7~12개월' · '6개월이하') — 매출채권 표가 블록에 든 것(대동, 3차 검증)
CAPEX_NUM_SUF = re.compile(r"^(?:|%|원|억|억원|만원|백만원|천원|조원|천|백만|조)$")      # 금액 칸의 꼬리 — '2020년 및' · '150톤' 은 금액이 아니다
CAPEX_NONE = re.compile(r"해당\s*사항\s*(?:이\s*)?없|(?:계획|투자|매입)\s*(?:등은|등이|은|는|이)?\s*없습니다|없습니다\s*\.?\s*$")   # 표 없는 블록
CAPEX_HEAD_WORD = re.compile(r"^(?:구분|비고|사업부문|부문|회사명?|투자(?:기간|대상|대상자산|효과|내용|금액|액|목적|명|항목)|총투자(?:금)?액|기투자액|향후투자액|당기투자액|"
                             r"자산형태|계획명칭|예상투자(?:총액|액)?|총액|연도별|투자|계획|실적|상반기|하반기|기대효과|(?:당|전)?(?:반기|분기|기)?이후|매입유형|구체적용도|투자예정금액|소요자금|비율|합계|소계|금액|투자금액|.{0,14}투자\s*금?액|\(당기분\)|\(당기분포함\)|\(당반기분\)|\(누적\))$")   # 표 머리 칸(고려아연 '비고' · 한국타이어 '향후 투자액', 4차 검토 · 한진 '예상 투자' / '총액' · BGF '투자' / '계획' · HD현대 '반기 이후', 5차 검토)
CAPEX_PROSE = re.compile(r"습니다|입니다|됩니다|합니다|다음과\s*같|아래와\s*같|^\(?\s*기준일")    # 문장 토막 · 기준일 칸(고려아연 '음과 같습니다.' · JW '(기준일 :', 4차 검토)
EFFECT_TAIL = re.compile(r"^(?:합\s*리\s*화|증\s*가|증\s*대|개\s*선|향\s*상|확\s*대|확\s*충|절\s*감|제\s*고)$")      # 칸 안에서 끊긴 효과 말의 꼬리


def fact_capex(text):
    """설비의 신설 · 매입 계획(진행중인 투자) 표 → [{key, won, alts}] — 행 = 빈 줄 묶음, 이름 = 투자기간 칸 바로 앞 라벨, 금액 = 가장 큰 숫자(총투자액).
    블록이 여럿이면(회사마다 '(2) 설비의 신설ㆍ매입 계획 등', 동국홀딩스 2014-03) 다 읽는다. alts = 이름으로 고르지 않은 이 행의 다른 이름 칸 뼈대."""
    L = lines_of(text)
    blocks, pos = [], 0
    while len(blocks) < 12:
        blk = find_block(L, CAPEX_START, max_len=60, min_lines=3, sub_ga=True, tight=True, at=pos)
        if not blk:
            break
        if blocks and not (CAPEX_MORE.search(L[blk[0]]) and (head_level(L[blk[0]]) is not None or SUB_GA.match(L[blk[0]]))):
            pos = blk[0] + 1
            continue
        head3 = [x for x in L[blk[0]:min(blk[1], blk[0] + 6)] if x][:3]
        head6 = [x for x in L[blk[0]:min(blk[1], blk[0] + 12)] if x][:6]
        if any(CAPEX_NONE.search(x) for x in head3) and not any(re.search(r"[②-⑳]", x) for x in head6):
            #            회사마다 번호를 단 블록('① 에스에프에이 … 계획은 없습니다' / '② 에스에프에이반도체' 표)은 한 회사만 없다(SFA, 5차 검토)
            pos = blk[0] + 1
            continue                     # 머리 · 첫 줄이 '해당사항 없음' · '…계획 등은 없습니다' — 표가 없다. 그 뒤 매출 표를 투자로 읽던 것(사조산업 · JW홀딩스, 4차 검증)
        blocks.append(blk)
        pos = max(blk[1], blk[0] + 1)
    if not blocks:
        return None
    mul, rows = None, []
    corp = re.compile(r"㈜|\(주\)|Co\.|Inc\.|Ltd|Corp|GmbH|LLC")
    nonname = re.compile(r"부\s*문$|^당사$|^회사명$|^(?:주요\s*)?(?:종속|지배|연결)\s*(?:회사|기업|대상)")
    bullet = re.compile(r"^\s*[-–·•※]\s*\S")

    def ok(x):
        return (numcell(x) is None and not nonname.search(x) and not CAPEX_HEAD_WORD.match(x.replace(" ", "")) and head_level(x) is None
                and not SUB_GA.match(x) and not CAPEX_PROSE.search(x) and not PERIOD_CELL.match(_qn(x)) and not DATE_RE.match(x.replace(" ", ""))
                and len(skel(x)) >= 2 and bool(re.search(r"[가-힣A-Za-z]{2}", x)) and not NOTE_MARK.match(x.strip())
                and not CAPEX_DATE_LED.match(_qn(x)) and not CURRENCY_CELL.match(x.strip()) and not CAPEX_BUCKET.match(x.strip()))

    def tier(x):
        """이름 칸 고르기 순서 — 0 이름 · 1 효과 · 갈래 말('생산능력증가', 칸이 끊긴 '작업장' / '합리화') · 2 자산 형태 · 지역 · '기타' ·
        2.5 회사 이름(회사마다 한 줄인 표에선 이것뿐 — 이마트 '㈜신세계푸드') · 2.7 글머리 글('- 신규점 출점 …', 분기마다 고쳐 쓴다) · 3 여러 줄에 되풀이되는 칸."""
        if skel(x)[:40] in const:
            return 3
        if bullet.match(x):
            return 2.7
        if corp.search(x):
            return 2.5
        if _capex_hard(x):
            return 2
        return 1 if (_capex_generic(x) or x in effs) else 0

    effs = set()

    def flush(grp, mul, orphan):
        if not grp:
            return
        hh = max((n for n, x in enumerate(orphan) if CAPEX_HEAD_WORD.match(x.replace(" ", ""))), default=-1)
        orphan = orphan[hh + 1:]         # 표 머리 칸 앞(머리 위 문장 토막 '설 투자는')은 행의 이름 칸이 아니다(고려아연 2018-09, 4차 검토)
        g2 = []
        for x in grp:                    # 칸 안에서 끊긴 효과 말('작업장' / '합리화' · '생산능력' / '증 가') — 이어 효과 칸으로(삼성중공업 2017-03, 4차 검증)
            if g2 and EFFECT_TAIL.match(x.strip()) and numcell(g2[-1]) is None and 2 <= len(skel(g2[-1])) <= 6 and not PERIOD_CELL.match(_qn(g2[-1])):
                g2[-1] = g2[-1] + " " + x.strip()
                effs.add(g2[-1])
            else:
                g2.append(x)
        grp = g2
        labels = [x for x in grp if numcell(x) is None and x not in ("-", "−")
                  and not (re.match(r"^[\d(△▲\-]", x) and not re.search(r"[가-힣A-Za-z]{2}", x))]   # '150톤 전기로' · '1.3만톤 Press' 는 이름(세아홀딩스, 검증)
        nums = [n for n in (numcell(x) for x in grp) if n is not None and CAPEX_NUM_SUF.match(n["suf"] or "")
                and not re.fullmatch(r"\d{1,2}\s*\)", n["raw"].strip())]                # '2)' 는 '2) 향후 투자계획' 머리의 번호(HD, 3차 검증)
        nums = [n for n in nums if not re.fullmatch(r"(?:19|20)\d{2}|\d{2}\.\d{2}\.?", n["raw"].strip())]   # '06.30' — 끊긴 기간 칸의 둘째 줄(아모레퍼시픽 2024-06, 5차)
        # 해만 적힌 칸('2013')은 금액이 아니다(KG스틸 2,013억, 검증) — 그것뿐인 묶음은 표 머리('구분 / 품목 / 2011 / 2010')다(삼천리 2011 '품목 20억', 3차 검증)
        pure = not labels and bool(orphan) and bool(nums)
        #      숫자 하나뿐인 묶음도 — 칸마다 빈 줄인 표('공급설비' / … / '71,826' / '' / '4,220', 삼천리 2014-03 · '700', 나이벡)는 숫자도
        #      하나씩 떨어진다(둘 이상만 받다가 행이 통째로 빠지던 것, 5차 원장). 끊긴 기간 칸 '06.30' 은 위에서 이미 뺐다
        if pure:
            labels = [x for x in orphan if ok(x)]       # 숫자뿐인 묶음 — 칸마다 빈 줄인 행('공급설비' / '' / 기간 / '' / '공급능력 증가' / '' / 67,868):
            #                                             앞에 떨어진 라벨의 첫 이름(표 머리 말 빼고, 삼천리 2023-06 — 4차 검토)
        if not labels or not nums:
            return
        if any(re.match(r"^(?:합\s*계|총\s*계|소\s*계)$", x.replace(" ", "")) for x in labels):
            return
        # 이름을 고르는 기간 칸은 옛 꼴 그대로('25.01~'26.12 · 2025.03 — 백틱만 더) — '2014년~2018년' · '2023-02~2025-12' 를 기간으로 보면 그 앞 구분 칸
        # ('신설' · '신/증설')이 이름이 돼 모든 줄이 한 줄로 합쳐졌다(현대백화점 · POSCO홀딩스, 검증)
        kidx = next((j for j, x in enumerate(grp) if PERIOD_CELL.match(_qn(x))), None)
        # 이름 = 투자기간 칸 바로 앞 라벨(없으면 가장 긴 라벨) 가운데 tier 가 가장 낮은 것 — 자산 형태 · 지역 · '기타' 와 되풀이 칸(구분 열 '시멘트' ·
        # 줄마다 같은 효과 '효율성 증대', 환인제약)은 뒤로, 그것뿐이면 그것을 쓴다(HD한국조선해양 '구축물外'). 효과 · 갈래 말('품질개선')은 그 표의 이름일 수 있어
        # 자산 형태보다 앞(아세아, 2026-10-30 검증). 각주 '주2)' 는 이름 아님. 기간 칸이 묶음 첫 칸이면 이름 칸은 빈 줄 앞 묶음에 떨어져 있다 —
        # 그 묶음의 라벨을 기간 앞 라벨로 본다(HD한국조선해양 '6도크 이지스함 소나' / 'DOCK RECESS' · '생산설비투자 外', 3차 검증)
        okid = next((j for j in range(len(orphan) - 1, -1, -1)
                     if PERIOD_CELL.match(_qn(orphan[j])) or _period_ish(orphan[j]) or CAPEX_DATE_LED.match(_qn(orphan[j]))), None)
        if pure:
            pool = list(labels)
        elif kidx == 0 and orphan:
            pool = [x for x in reversed(orphan) if ok(x)]
        elif kidx is None and okid is not None and PERIOD_CELL.match(_qn(orphan[okid])):
            pool = [orphan[j] for j in range(okid - 1, -1, -1) if ok(orphan[j])]
        elif kidx is None and okid is not None:
            pool = sorted([x for x in orphan[:okid] + labels if ok(x)], key=len, reverse=True)
            #        옛 기간 꼴이 아닌 기간('2019.01.01 ~ 2019.03.31')은 한 묶음일 때처럼 가장 긴 라벨 — 같은 행이 보고서마다 한 묶음 · 흩어진 묶음으로
            #        적혀도 같은 이름(아모레퍼시픽홀딩스 2018-12 · 2019-03, 4차 검증)
            #        기간 칸까지 빈 줄 앞 묶음에 떨어진 행('생산' / '증설수선' · '2018.01.01~2018.12.31' · 자산 / 효과 / 금액) — 그 기간 칸 앞 라벨이 이름
            #        (아모레퍼시픽홀딩스 2019-03 — 이름이 '생산효율성 제고' 로 바뀌어 '새로 적힘' 이 오르던 것, 4차 검증)
        else:
            pool = [grp[j] for j in range(kidx - 1, -1, -1) if ok(grp[j])] if kidx is not None else []
        if not pool:
            pool = sorted([x for x in labels if ok(x)], key=len, reverse=True)
        key = min(pool, key=tier) if pool else None
        if key is None or len(key) < 2 or re.match(r"^(?:합\s*계|총\s*계|소\s*계|총\s*투자\s*금?액)$", key.replace(" ", "")):
            return
        if len(skel(key)) < 2 or not re.search(r"[가-힣A-Za-z]{2}", key):
            return                     # 뼈대가 빈 이름("'21'01~'23.12" 같은 기간 칸) — 앞 보고서와 견줄 수 없어 매번 '새 줄' 로 오르던 것(HD 2021, 리뷰)
        if (len(grp) <= 4 and has_period and not any(_period_ish(x) for x in grp)
                and (any(n["suf"] and not n["pct"] for n in nums) or re.search(r"포함|\d\s*억|별도|제외", key))):
            return                     # 행이 아니라 앞 행 비고 칸의 토막('건설중인 자산' / '247억' / '포함', 삼성에스디에스 2018-09 — 2026-10-30 파싱 감사).
            #                            짧은 묶음만 — 기간 칸이 '2020년' / '07월' 로 끊긴 진짜 행(KG케미칼 2020-06 '16.0억원')은 아니다(검토)
        best = max(nums, key=lambda n: n["v"])
        if best["v"] <= 0:
            return
        sk = skel(key)[:40]
        alts = sorted({skel(x)[:40] for x in labels + list(orphan if (kidx == 0 or (kidx is None and okid is not None)) else [])
                       if ok(x) and tier(x) == 0 and cnt.get(skel(x)[:40], 0) < 2}
                      - {sk})[:6]                 # 그 보고서에서 이 줄에만 있는 이름 칸 — 여러 줄이 함께 가진 효과 글은 이 투자의 이름이 아니다
        row = {"key": key[:60], "skey": sk, "won": best["v"] * mul if mul else None, "raw": best["raw"], "line": None, "alts": alts,
               "_cands": [x for x in sorted(pool, key=tier) if x != key and tier(x) == 0][:4] if pure else []}
        if key in effs:
            row["gen"] = True                       # 끊긴 효과 말을 이은 이름 — 어느 투자인지 모른다(새 투자로 안 올림)
        rows.append(row)
    groups = []
    for a, b in blocks:
        grp, mul = [], None              # 블록마다 단위를 새로 — 앞 블록의 백만원이 외화 표로 넘어가 '586조원' 이 되던 것(SJG세종, 4차 검토)
        for i in range(a, b):
            ln = L[i]
            if not ln:
                groups.append((grp, mul))
                grp = []
                continue
            um = re.search(r"[\(\[<]\s*단\s*위\s*[:：][^)\]>]{1,20}[\)\]>]\s*$", ln)   # 긴 문장 끝에 붙은 '… (단위 : 백만원)'(대동, 5차 검토)
            if "단위" in ln and ((len(ln) <= 60 and re.match(r"^\s*[\(\[<]?\s*단\s*위\s*[:：]", ln)) or um):
                #                                    단위 머리만 — 칸 글 '…포장단위 변경에 따른 …'(JW홀딩스, 5차 검증)
                mul = unit_mul(ln[um.start():] if um else ln)       # 외화 · 섞인 단위('불, 유로화, 위엔, 원')면 None — 금액 미상
                continue
            grp.append(ln)
        groups.append((grp, mul))
    groups = [(_join_qual(g), m) for g, m in groups]
    has_period = any(_period_ish(x) for g, _ in groups for x in g)
    num_groups = [g for g, _ in groups if any(numcell(x) is not None for x in g)]
    cnt, gen = {}, set()
    for g in num_groups:
        for x in g:
            if numcell(x) is None and len(skel(x)) >= 2 and _capex_generic(x):
                gen.add(skel(x)[:40])
        for s in {skel(x)[:40] for x in g if numcell(x) is None and len(skel(x)) >= 2}:
            cnt[s] = cnt.get(s, 0) + 1
    # 여러 줄에 되풀이되는 칸 — 짧은 칸(구분 · 부문 열, 아세아 '시멘트' 여섯 줄)과 효과 · 자산 말('효율성 증대' 다섯 줄, 환인제약) — 그 줄의 이름이 아니다.
    # 긴 이름은 진행중 · 향후 두 표에 다 적혀도 이름이다
    const = {s for s, n in cnt.items() if n >= 2 and (len(s) <= 4 or s in gen)}
    orphan = []
    for g, m in groups:
        if not g:
            continue
        if not any(numcell(x) is not None for x in g):
            orphan = orphan + g          # 숫자 없는 묶음들 — 빈 줄로 떨어진 다음 행의 이름 · 기간 칸일 수 있다(그 행에 기간 칸이 없거나 첫 칸일 때만 쓴다)
            continue
        flush(g, m, orphan)
        orphan = []
    seen, out = set(), []
    for r in rows:
        cands = r.pop("_cands", None) or []
        if r["skey"] in seen:
            nx = next((c for c in cands if skel(c)[:40] not in seen), None)
            if not nx:
                continue                 # 같은 이름은 앞 줄만 — 다음 이름 칸으로 가르면 향후 표가 진행중 투자를 '새 이름'(사업부문 'Beautiful' · 자산 '지분투자')으로
                #                          다시 올렸다(LG생활건강 · 동국홀딩스, 5차 검증)
            r["key"], r["skey"] = nx[:60], skel(nx)[:40]   # 칸마다 빈 줄인 표의 숫자뿐인 행만 — 첫 이름이 앞 행과 같은 열 값('공급설비')이면 이 행의 다음
            #                                                  이름 칸('내용연수 연장', 삼천리 2014-03 — 5차 원장)
        if r["won"] and _sig(r["raw"]) >= 3 and any(x["won"] and abs(x["won"] - r["won"]) <= 1e-9 * r["won"] for x in out):
            continue                     # 꼭 같은 금액의 앞 줄 — 진행중 표의 투자를 향후 표가 구분 · 자산 이름으로 다시 적은 것(현대제철 '당진 특수강공장' · '특수강' 8,442억).
            #                              어림은 안 된다 — '법원~광탄 주배관' 296 옆 '율촌~덕례 주배관' 297 이 지워지던 것(한국가스공사, 3차 검증)
        seen.add(r["skey"])
        out.append(r)
    return {"rows": out, "n": len(out), "unit": mul} if out else None


# ── 표 읽기 도구(수주 계약 목록 · 원재료 표, 2026-10-28) ───────────────────────────────────────────
# 머리 칸의 이름으로 열의 꼴(숫자 열 몇 칸 · 숫자 앞 글 열 · 숫자 뒤 글 열)을 알고, 숫자 칸 묶음(창)을 닻으로 행을 잡는다.
# 새 꼴(2019~)은 한 행의 칸이 빈 줄 없이 이어지고 행 사이에 빈 줄이 온다 — 창이 든 묶음(빈 줄 사이)이 곧 그 행이다(창 앞 = 라벨,
# 창 뒤 = 비고 · 매입처). 창이 없는 묶음은 칸 안 줄바꿈으로 끊긴 앞 행의 뒤 칸('…(주),' / '(주)현대바이오랜드 등')이거나 병합 칸의 아래 줄.
# 옛 꼴(칸마다 빈 줄)은 빈 줄을 못 믿어 칸의 꼴(매입처 같은 글인지)로 가른다.

DASHES = ("-", "−", "–", "—")
PCT_PAREN = re.compile(r"^\(\s*(\d{1,3}(?:\.\d+)?)\s*%?\s*\)$")      # 금액 아래 줄의 괄호 비율 '(98.4)'
COMBO_RE = re.compile(r"^[(（]?([△▲\-−]?\d[\d,]*(?:\.\d+)?)[)）]?[(（](\d{1,3}(?:\.\d+)?)%?[)）]$")   # '846,480(32.6%)' · '421,790(50.4)'
FOREIGN_RE = re.compile(r"(천|백만|십억|억)?\s*(USD|US\$|달러|EUR|유로|JPY|엔화|위안|CNY|RMB)")
ORD_AGG_TEXT = re.compile(r"건\s*별\s*로?\s*(?:기재|공시)\s*(?:하는\s*것은|하지)|건\s*별\s*(?:수주\s*)?내역은?\s*.{0,20}(?:기재하지|생략)")
HDR_NUM_TYPES = {"mamt", "mamtpct", "pct", "amt", "bal", "bal?", "done", "open", "sub", "period", "date", "due"}   # 숫자 · 날짜 열 머리 — 뒤 괄호 줄은 그 머리의 둘째 줄
NUMCOL_RE = re.compile(r"중량|수량|단가|무게|용량|생산량|\(\s*(?:kg|㎏|톤|ton|t|ea|개|대|㎡|m/t|mt|l|ℓ|g)\s*\)", re.I)   # 숫자가 드는 모르는 머리 칸
END_RE = re.compile(r"^(?:※|☞|▶|\(\s*주\s*\d+\s*\)\s*\S.{3,}|주\s*\d*\s*\)\s*\S.{3,}|\(\s*\*\s*\d*\s*\)\s*\S.{3,}|\*\s*[가-힣A-Za-z(].{3,})")
MARK_RE = re.compile(r"^(?:\(\s*주\s*\d+\s*\)|주\s*\d*\s*\)|\(?\s*\*\s*\d*\s*\)?)$")     # '주3)' · '(주1)' · '*2' — 칸 안 각주 표시
TOTAL_WORD = re.compile(r"합계|총계|총합계|^계$|^total$|^합$")
SUBTOTAL_WORD = re.compile(r"소계")


def _numish(c):
    """숫자 칸 · 빈 자리('-') · 금액(비율) 한 칸 · 금액 아래 줄의 괄호 비율('(67.6%)', 태광 — 4차 원장 대조)."""
    u = (c or "").replace(" ", "")
    return u in DASHES or numcell(c) is not None or bool(COMBO_RE.match(u)) or bool(PCT_PAREN.match(u))


def _end_cell(c, nxt=None):
    """표가 끝나는 칸 — 주석(※ · '주1) 설명' · '* 설명') · 머리글 · 다음 표 단위 · 긴 문장. 각주 표시만 있는 칸('주3)' · '(주1)')은
    다음 칸이 긴 글일 때만 주석의 시작이다 — 아니면 행 안의 칸(산일전기 납기 '주3)', 아이에스동서 완공일 '(주1)'). '(주)…' 는 회사 이름."""
    if MARK_RE.match((c or "").strip()):
        return bool(nxt) and len(nxt) >= 15 and not _numish(nxt) and bool(re.search(r"[가-힣]{2}", nxt))
    if END_RE.match(c):
        return True
    if head_level(c) is not None and not re.match(r"^\((?:주|유|사|재)\)", c) and not paren_cell(c, nxt):
        return True
    if "단위" in c and len(c) <= 60 and c.lstrip().startswith(("(", "[", "단위")):
        return True
    return len(c) > 100 and bool(PROSE_RE.search(c))


def _hdr(cs, k, classify, max_cells=48):
    """cs[k] 부터 표 머리 칸 → ([(꼴, 칸)], 데이터 첫 칸 번호). 칸 안에서 끊긴 짧은 머리('수주' / '일자')는 잇는다.
    모르는 칸 하나 뒤에 아는 머리가 둘 이어지면 그 칸도 머리(꼴 'unk')로 본다 — 아니면 거기서 데이터가 시작한다."""
    cols, j = [], k
    while j < len(cs) and j - k < max_cells:
        c = cs[j][1]
        if not cols and (c.startswith("(기준일") or ("단위" in c and len(c) <= 60) or re.match(r"^\[[^\]]{1,30}\]$", c)):
            j += 1
            continue
        if (cols and re.fullmatch(r"\((?!주\)|유\))[^)]{1,6}\)(?:일자?|금?액|[률율]|기간|[연년]도)", c.strip())
                and classify(cols[-1][1] + c.strip()) not in (None, "label")):    # 꼬리가 머리 말일 때만 — 회사 칸 '(주)디섹' 을 머리로 먹던 것(5차 원장)
            name = cols[-1][1] + c.strip()                # '완공' / '(예정)일' — 앞 머리의 둘째 줄(HL홀딩스 — 이름 · 상대가 한 칸 밀리던 것, 5차 검증)
            cols[-1] = (classify(name), name)
            j += 1
            continue
        if cols and re.fullmatch(r"\(\s*제\s*\d+\s*기\s*(?:\d\s*분기|반기)?\s*\)", c.strip()):
            name = cols[-1][1] + c.strip()                # '2022년' / '(제 29기)' — 기간 머리의 둘째 줄(코칩 · 엘앤씨바이오, 4차 검증)
            t2 = classify(name)
            cols[-1] = (t2 if t2 not in (None, "label") else cols[-1][0], name)
            j += 1
            continue
        if cols and re.fullmatch(r"\((?:%|원|천원|백만원|억원|톤|개|kg|㎏|m/t|mt)\)", c.replace(" ", "").lower()):
            cols[-1] = (cols[-1][0], cols[-1][1] + c)   # '비율' / '(%)' — 칸 안에서 끊긴 단위 꼬리(세아홀딩스 2013-09)
            j += 1
            continue
        if cols and re.match(r"^(?:및|과|와)\s+\S", c.strip()) and len(c) <= 20 and cols[-1][0] in HDR_NUM_TYPES:
            cols[-1] = (cols[-1][0], cols[-1][1] + " " + c.strip())   # '신규계약액' / '및 계약변경액' — 칸 안에서 끊긴 머리(세아홀딩스 2015-12, 검증)
            j += 1
            continue
        if (cols and PAREN_ONLY.match(c.strip()) and not re.match(r"^\((?:단위|기준일)", c.strip())
                and (cols[-1][0] in HDR_NUM_TYPES or (j + 1 < len(cs) and classify(cs[j + 1][1]) not in (None, "label")))):
            name = cols[-1][1] + c.strip()                # '매입액' / '(비율)' · '계약금액' / '(VAT포함)' · '당기공사수익' / '(수주잔고)' — 머리 칸의 둘째 줄(검증)
            t2 = classify(name)
            cols[-1] = (t2 if t2 not in (None, "label") else cols[-1][0], name)
            j += 1
            continue
        t = classify(c)
        if t is None and j + 1 < len(cs) and len(skel(c)) <= 4 and not re.search(r"(?:내용|명|처|품목|구분|비고|현장|대상)$", c.replace(" ", "")):
            #   '기본' / '도급금액'(자이에스앤디). '진행률 (%)' 은 이제 제 열(prog)이라 '미청구공사' 와 잇지 않는다(대아티아이 — 4차 가드는 5차 검토에서 뺐다).
            #   제 열 이름인 머리('수주내용' — 다음 '수주일자' 와 붙어 상대 칸이 밀리던 것, SK가스 2016-03 5차 원장)는 잇지 않는다
            t2 = classify(c + cs[j + 1][1])
            if t2 is not None and t2 != "label":
                cols.append((t2, c + " " + cs[j + 1][1]))
                j += 2
                continue
        if t is None and cols and j + 2 < len(cs) and len(c) <= 40 and classify(cs[j + 1][1]) not in (None, "sub") \
                and classify(cs[j + 2][1]) is not None:
            cols.append(("unk", c))
            j += 1
            continue
        if t is None:
            break
        cols.append((t, c))
        j += 1
    return cols, j


def _layout(cols, numt):
    """머리 → {groups:[(꼴, 이름, 하위 이름들)], N: 창 칸 수, before: 숫자 앞 글 열, after: 숫자 뒤 글 열}. 꼴을 모르면 None."""
    main = [(t, c) for t, c in cols if t != "sub"]
    subs = [c for t, c in cols if t == "sub"]
    nums = [(t, c) for t, c in main if t in numt]
    if not nums:
        return None
    first = next(n for n, (t, c) in enumerate(main) if t in numt)
    last = max(n for n, (t, c) in enumerate(main) if t in numt)
    if any(t not in numt for t, c in main[first:last + 1]):
        return None                                    # 숫자 열 사이에 글 열 — 꼴을 모른다
    if subs:
        if len(subs) % len(nums):
            return None
        per = len(subs) // len(nums)
        groups = [(t, c, subs[g * per:(g + 1) * per]) for g, (t, c) in enumerate(nums)]
        n = len(subs)
    else:
        groups = [(t, c, [c]) for t, c in nums]
        n = len(nums)
    return {"groups": groups, "N": n, "before": main[:first], "after": main[last + 1:]}


def _gap(cs, x):
    """칸 x 앞에 빈 줄이 있나(묶음의 시작)."""
    return x > 0 and cs[x][0] - cs[x - 1][0] > 1


def _give_loose(pr, loose, tail_ok, n_after):
    """떠도는 칸 → 앞 행의 뒤 칸(칸 안 줄바꿈으로 끊긴 매입처) — 앞 칸이 쉼표로 끝나면 이어지는 목록(칸 수 제한 없이),
    아니면 그 열 꼴에 맞을 때만(열 수 + 3 칸까지). 쉼표 목록을 세 칸에서 끊어 남은 나라 이름이 다음 행의 품목이 되던 것(삼양사 2019-06, 리뷰)."""
    while loose:
        if pr["tail"] and pr["tail"][-1].rstrip().endswith((",", "，", "、")) and len(pr["tail"]) < 40:
            pr["tail"].append(loose.pop(0))
        elif len(pr["tail"]) < n_after + 3 and tail_ok is not None and tail_ok(loose[0], min(len(pr["tail"]), n_after - 1)):
            pr["tail"].append(loose.pop(0))
        else:
            break


def _segment(cs, k, end, N, T, tail_ok=None, n_after=0, max_extra=3, alt=None, fit=None, head_win=False):
    """데이터 칸 → 행 [{lead, extra, win, tail, line}]. 창 = N 칸(숫자 · '-'). 숫자 묶음이 N 보다 길면 앞(다른 열의 '-' · 날짜 숫자)과
    뒤(비고 · 매입처 열의 '-' T 칸까지)를 덜어낸다. 짧으면 라벨('1' · '2공장')로 본다. 덜어낼 앞 칸이 max_extra 를 넘으면 행 경계를 몰라 버린다.
    alt = (칸 수, 자리들) — 수량 · 금액 하위 칸 표에서 수량 칸이 비어 금액만 남은 행(농심홀딩스: 하위 여섯 칸에 숫자 셋)을 금액 자리에 놓는다.
    fit(R) — 짧은 묶음을 창 자리에 놓아 주는 표별 규칙(수주 표: 기초 + 신규 − 수익 = 기말). 못 놓으면 None."""
    xs = list(range(k, end))
    gaps = sum(1 for x in xs[1:] if _gap(cs, x))
    old = len(xs) > 8 and gaps > 0.7 * (len(xs) - 1)
    rows, lead, loose, last_loose = [], [], [], []
    x = k
    while x < end:
        c = cs[x][1]
        if not old and x > k and _gap(cs, x) and lead:
            loose.extend(lead)                          # 앞 묶음엔 창이 없었다 — 떠도는 칸
            last_loose = list(lead)
            lead = []
        if _numish(c):
            j = x + 1
            while j < end and _numish(cs[j][1]) and (old or not _gap(cs, j)):
                j += 1
            R = [cs[y][1] for y in range(x, j)]
            if len(R) < N and alt and len(R) == alt[0]:
                full = ["-"] * N
                for p, val in zip(alt[1], R):
                    full[p] = val
                R = full
            elif len(R) < N and fit is not None:
                f = None
                if not old and j < end and _numish(cs[j][1]) and _gap(cs, j):
                    # 빈 줄이 곧 빈 칸인 표 — 라벨 없이 빈 줄 건너 이어지는 숫자 묶음은 같은 행(빈 줄 하나 = 빈 칸 하나, 세아홀딩스
                    # '845,000' / '' / '659,566' '185,434' / '' / '408'). 기초 + 신규 − 수익 = 기말 이 맞을 때만 잇는다(3차 검증)
                    RR, RR2, jj, j2 = list(R), list(R), j, None
                    jr = None
                    while (len(RR) < N or len(RR2) < N) and jj < end and _numish(cs[jj][1]) and _gap(cs, jj):
                        jn = jj + 1
                        while jn < end and _numish(cs[jn][1]) and not _gap(cs, jn):
                            jn += 1
                        if len(RR) < N:
                            RR = RR + ["-"] * (cs[jj][0] - cs[jj - 1][0] - 1) + [cs[y][1] for y in range(jj, jn)]
                            jr = jn
                        if len(RR2) < N:
                            RR2 = RR2 + [cs[y][1] for y in range(jj, jn)]
                            j2 = jn
                        jj = jn
                    if jr is not None and len(RR) <= N:
                        f = fit(RR)
                        if f:
                            j = jr
                    if not f and j2 is not None and len(RR2) <= N:
                        f = fit(RR2)                   # 숫자마다 빈 줄인 표 — 빈 줄을 빈 칸으로 보지 않고 잇는다('119,648' / '' / '113,548' / '' / '6,100', 에스티팜 2016-12)
                        if f:
                            j = j2
                R = f or fit(R) or R
            if len(R) >= N:
                tp = 0                                  # 뒤 글 열의 '-' 만 덜어낸다 — 숫자는 창의 것(삼성 '기타 | - | 468,772 | 62.9%')
                while tp < min(T, len(R) - N) and R[len(R) - 1 - tp].replace(" ", "") in DASHES:
                    tp += 1
                s = 0 if head_win else len(R) - tp - N
                if s <= max_extra:
                    keep = []
                    if (not lead and last_loose and loose[-len(last_loose):] == last_loose
                            and any(v.replace(" ", "") not in DASHES for v in R[s:s + N])):
                        keep = last_loose                   # 빈 줄 바로 앞 묶음은 이 행의 라벨로 남긴다 — 숫자가 빈 줄 뒤에 온 행('Actuator' / '' / '817,356')의
                        loose = loose[:-len(last_loose)]    # 품목을 앞 행 매입처로 넘겨 '새 매입처 · Actuator' 가 오르던 것(LG이노텍 2023-03, 4차 검토).
                        #                                     창이 '-' 뿐(비고 칸)이면 아니다 — 매입처 'Starbucks Corporation' 이 품목이 되던 것(이마트 2021-12, 5차 검토)
                    if loose and rows and n_after and not old:
                        _give_loose(rows[-1], loose, tail_ok, n_after)
                    row = {"lead": lead if lead else list(loose) + list(keep), "extra": R[:s], "win": R[s:s + N], "line": cs[x + s][0], "tail": []}
                    lead, loose, last_loose = [], [], []
                    x = j
                    while x < end and n_after and not _numish(cs[x][1]) and not _end_cell(cs[x][1], cs[x + 1][1] if x + 1 < end else None):
                        if not old:
                            if _gap(cs, x):
                                break
                        elif len(row["tail"]) >= n_after or tail_ok is None or not tail_ok(cs[x][1], len(row["tail"])):
                            break
                        row["tail"].append(cs[x][1])
                        x += 1
                    rows.append(row)
                    continue
                lead, loose = [], []
            else:
                lead = lead + R
            x = j
            continue
        if _end_cell(c, cs[x + 1][1] if x + 1 < end else None):
            break
        lead.append(c)
        x += 1
    if loose and rows and n_after and not old:            # 표 끝의 떠도는 칸 — 마지막 행의 끊긴 매입처
        _give_loose(rows[-1], loose, tail_ok, n_after)
    return rows


CONT_TAIL = re.compile(r"(?:[가-힣](?:에|의|및|을|를)|으로|위한|하는|되는|위해)$")   # 조사로 끝난 칸은 말이 이어진다('…양극활물질 제조에' / '사용', 에코프로비엠 · '반도체 장비등의' / '제조부품', 테스 — 4차 검증)


def _join_cont(xs):
    """칸 안 줄바꿈으로 끊긴 목록 · 이름 — 쉼표 · 빗금으로 끝난 칸(또는 빗금 한 칸)은 다음 칸과 한 칸
    ('선박건조,' / '발전설비 등' · '특수강' / '/' / '대형단조' — 용도 칸 토막이 품목이 되던 것, 세아홀딩스 2013-09 · 삼성중공업 2015, 3차 검증)."""
    out = []
    for x in xs:
        s = (x or "").strip()
        p = out[-1].rstrip() if out else ""
        if out and (p.endswith((",", "，", "、", "/")) or s == "/" or CONT_TAIL.search(p)):
            out[-1] = p + ("" if (p.endswith("/") or s == "/") else " ") + s
        else:
            out.append(x)
    return out


def _join_tail(tail):
    """뒤 칸들 → 열 값들(쉼표로 끝난 칸은 다음 칸과 한 값)."""
    out = []
    for c in tail:
        if out and out[-1].rstrip().endswith((",", "，", "、")):
            out[-1] = out[-1].rstrip() + " " + c.strip()
        else:
            out.append(c.strip())
    return out


def _val(cell):
    """창 칸 → 숫자('-' = 0) 또는 None."""
    u = (cell or "").replace(" ", "")
    if u in DASHES:
        return 0.0
    m = COMBO_RE.match(u)
    if m:
        return float(m.group(1).replace(",", "").replace("△", "-").replace("▲", "-").replace("−", "-"))
    n = numcell(cell)
    return n["v"] if n else None


def _unit_of(text):
    """'(단위 : 백만원)' → (배수, None) · '(단위 : 천USD)' → (None, '천USD') · 돈이 아니면 (None, None)."""
    mul = unit_mul(text)
    if mul:
        return mul, None
    m = UNIT_RE.search(text or "")
    body = m.group(1) if m else (text or "")
    f = FOREIGN_RE.search(body.replace(" ", ""))
    if f:
        cur = {"달러": "USD", "US$": "USD", "유로": "EUR", "엔화": "JPY", "위안": "CNY", "RMB": "CNY"}.get(f.group(2), f.group(2))
        return None, (f.group(1) or "") + cur
    return None, None


def _tables(cs, a, b, classify, numt, prep=None):
    """cs[a:b] 의 표들 — '단위' 칸(또는 단위가 든 머리글) 뒤 머리 → [{cols, lay, k, end, unit, head}]. prep(cols) 로 머리를 고칠 수 있다."""
    out = []
    k = a
    while k < b:
        c = cs[k][1]
        if "단위" in c and len(c) <= 90:
            cols, kd = _hdr(cs, k + 1, classify)
            if prep and cols:
                cols = prep(cols)
            pg = next((n for n, (tk, c) in enumerate(cols) if tk == "prog"), None)
            lay = _layout(cols[:pg] if pg is not None else cols, numt) if cols else None
            if lay and pg is not None:
                lay["head_win"] = True                 # '진행률 적용 수주계약 현황' — 수주총액 · 기납품 · 잔고 뒤에 진행률 · 미청구공사 · 매출채권(총액 · 대손)이
                #                                        더 붙는다: 숫자 묶음의 앞 칸이 창(대아티아이 — 금액 자리에 진행률 84.30 이 오던 것, 4차 검증)
                if any(re.fullmatch(r"수\s*량", cs[x][1].strip()) for x in range(k, min(b, kd + 16))):
                    lay = None                         # 수량 · 금액 하위 칸이 있는 진행률 표는 창을 못 맞춘다 — 수량 '1' 이 금액이 됐다. 같은 계약은 앞
                    #                                    수주잔고 표에 있다(LS마린솔루션 2016-06, 5차 검토)
            if lay and kd + 1 < b and len(cs[kd][1]) <= 20 and NUMCOL_RE.search(cs[kd][1]) and classify(cs[kd + 1][1]) in ("note", "sup", "rel", "mono"):
                lay = None                             # 모르는 숫자 열('중량(KG)') 뒤에 아는 머리('비 고')가 또 온다 — 그 숫자가 창으로 읽혀 열이 밀린다(대창단조 2018-03).
                #                                        글 열('계약상대자' · '회사와의 특수한')은 옛 꼴대로 읽는다(제룡전기 · SP삼화, 2026-10-30 검토)
            if lay:
                end = kd
                while end < b and not (_end_cell(cs[end][1], cs[end + 1][1] if end + 1 < b else None) and not _numish(cs[end][1])):
                    end += 1
                head = ""
                for x in range(k, max(a - 1, k - 12), -1):
                    if head_level(cs[x][1]) is not None:
                        head = cs[x][1]
                        break
                out.append({"cols": cols, "lay": lay, "k": kd, "end": end, "unit": c, "head": head})
                k = max(kd, k + 1)
                continue
        k += 1
    return out


def _align(cells_, names):
    """행의 라벨 칸을 오른쪽부터 머리 글 열에 맞춘다(병합 칸은 앞쪽이 사라진다) → {열: 칸}."""
    out = {}
    for n, c in enumerate(reversed(cells_)):
        if n >= len(names):
            break
        out[names[len(names) - 1 - n]] = c
    return out


# ── 수주 계약 목록 · 수주잔고 ─────────────────────────────────────────────────────────────────────
ORD_PARENT = re.compile(r"매출\s*(?:실적\s*)?(?:및|과|와)\s*수주")
ORD_HEAD = re.compile(r"수주\s*(?:상\s*황|현\s*황|잔\s*고|실\s*적|내\s*역)|수주에\s*관한|계약\s*잔액")
ORD_SPECIFIC = re.compile(r"수주|기납품|계약잔액|도급액|완성공사|신규계약|계약금액|계약일|계약상대")
ORD_NUMT = ("open", "amt", "done", "bal", "bal?")
NAME_COL = re.compile(r"공사명|프로젝트|계약명|건명|품목|사업명|선종|제품|계약형태|내역|사업유형|현장명|계약내용|용도")
PARTY_COL = re.compile(r"발주|계약상대|상대방|고객|선주|수주처|거래처|수요처")
LIST_COL = re.compile(r"공사명|프로젝트|계약명|건명|계약상대|발주처|현장명")
FULLDATE = re.compile(r"^(\d{4})\s*[.\-/년]\s*(\d{1,2})\s*[.\-/월]\s*(\d{1,2})\s*일?\.?$")
YMDATE = re.compile(r"^(\d{4})\s*[.\-/년]\s*(\d{1,2})\s*월?\.?$")
YYMM = re.compile(r"^'?(\d{2})\s*\.\s*(\d{1,2})$")
YYMMDD = re.compile(r"^'?(\d{2})\s*[.\-/]\s*(\d{1,2})\s*[.\-/]\s*(\d{1,2})\.?$")    # "'25.06.17"(한국전력) · '24-12-18'(HJ중공업) — 이름 칸으로 읽혀 키가 깨지던 것(리뷰)
MONTH_ONLY = re.compile(r"^(\d{1,2})\s*월$")
AGG_NAME = re.compile(r"외\s*\d+\s*(?:개|건|곳|개소)")                       # '삼성서울병원 외 41개 현장' — 묶음 줄은 계약이 아니다(대표 이름이 분기마다 바뀐다, 리뷰)
SPAN_RE = re.compile(r"까지|부터|\d\s*\.?\s*[~∼]|[~∼]\s*'?\d|(?<![가-힣])이전(?![가-힣])|\d\s*(?:년|월|일)?\s*이전|현재|누적|계약별|상이")
PERIODISH = re.compile(r"까지|부터|\d\s*\.?\s*[~∼]|[~∼]\s*'?\d|(?<![가-힣])이전(?![가-힣])|\d\s*(?:년|월|일)?\s*이전|현재|누적|계약별|상이|참조|^\*\d*$|^\(?\*\d*\)?$|^주\s*\d*\)?$|^\(\s*주\s*\d*\s*\)$|^-$|^〃$|^'\d{2}")   # '이전사업'(육군 항공대대 이전사업)은 이름
NAME_BAD = re.compile(r"^(?:미정|미확정|기타.*|해당\s*(?:사항\s*)?없음|착공\s*후.*|.*\d\s*개월|\d{2,4}\s*년\s*\d{1,2}\s*월?|USD|EUR|JPY|CNY|CHF|GBP|HKD|SGD|AUD|"
                      r"원화|외화|국내|해외|내수|수출|수시|상시|연간|분기|월별|수의)$")   # 계약 이름이 아닌 칸(동부건설 '착공후 72개월' · '34년 2월' · 에스티팜 'USD' · 한국피아이엠 '수시')
TOTAL_RAW = re.compile(r"(?:^|\s)(?:합\s*|총\s*)?계\s*(?:\(\s*[A-Za-z0-9]{1,3}\s*\))?$")    # '합 계' · '계' · '국내토목 계(A)'
DEAL_MAX = 10          # 한 보고서에서 낱낱이 올리는 새 계약 수 — 나머지(작은 것)는 한 줄로 묶는다
DEAL_BACK = 6          # 달 — 새 계약의 계약일은 비교 짝 보고서 시점의 이 달 수 전 이후여야(목록에 늦게 실린 옛 계약은 새 계약이 아니다)


def _ord_col(c):
    """수주 표 머리 칸의 꼴 — sub(수량 · 금액) · open(기초) · bal(잔고) · bal?(기말 — 기초 열이 있을 때만) · done(납품 · 매출) · amt(수주총액 · 계약금액) ·
    date(수주일 · 계약일) · due(납기 · 완공) · note(비고) · label(품목 · 공사명 · 발주처 …). 모르면 None."""
    u = re.sub(r"\s+", "", c or "")
    if not u or len(u) > 40:
        return None
    b = re.sub(r"\(.*?\)|\[.*?\]|\*\d*|주\d\)", "", u)
    if not b:
        return None
    if re.fullmatch(r"수량|금액|척수|척|CGT|중량|물량|원화|외화|금액\S{0,6}", b) and not re.search(r"계약금액|수주금액", b):
        return "sub"
    if re.search(r"기초|전기말|전기이월", b):
        return "open"
    if re.search(r"잔고|잔액|수주잔", b):
        return "bal"
    if re.fullmatch(r"(?:당기)?기말|당기말", b):
        return "bal?"
    if re.search(r"기납품|완성공사|기성|매출|납품액|납품|공사\s*수익|미\s*청구\s*공사|초과\s*청구\s*공사", b):
        return "done"
    if re.search(r"수주총액|계약금액|수주금액|도급\s*금?액|계약총액|총계약|신규계약|당기수주|수주액|계약액|신규증감|신규수주|수주총계", b) or b in ("증감", "신규"):
        return "amt"
    if re.fullmatch(r"진행\s*[률율](?:%)?|공정\s*[률율](?:%)?", b):
        return "prog"                                # 진행률 — 이 열부터는 잔고 뒤 칸(미청구 · 매출채권 · 대손충당금)이라 창에 넣지 않는다
    if re.search(r"수주일|계약일|계약시기|체결일|착공일|수주시기|수주연월|계약연월|계약년월|수주연도|계약연도", b):
        return "date"
    if re.search(r"납기|완공|준공|완성기한|공사기간|납품기한|종료일|만기|인도|계약기간", b):
        return "due"
    if b == "비고":
        return "note"
    if re.fullmatch(r"품목|품목명|구분|사업부문|부문|회사|회사명|해당회사|사업|사업명|프로젝트|프로젝트명|공사명|발주처|발주자|계약상대방|계약상대|거래처|"
                    r"선종|제품|제품명|고객|고객사|지역|국가|계약명|선주|사업구분|내역|종류|상대방|대상회사|지배회사및주요종속회사|사업부|계약내용|수주처|"
                    r"계약형태|사업유형|사업유치국|공사구분|발주기관|현장명|건명|계약건명|용도|수요처|국내외|내수수출|주요계약명|주요계약|계약구분", b):
        return "label"
    return None


def _date_of(cells_, year=None):
    """라벨 칸들 중 계약 날짜 → 'YYYY-MM-DD' · 'YYYY-MM'(없으면 None). '~ 2025.12.31' · '2025.12.31 까지' 같은 기간 칸은 날짜가 아니다.
    '1월'(두산에너빌리티 계약시기)은 보고서 해, '17.12'(아이에스동서 계약일)는 2017-12."""
    for c in cells_:
        u = c.strip()
        if SPAN_RE.search(u):
            continue
        m = FULLDATE.match(u)
        if m:
            return "%s-%02d-%02d" % (m.group(1), int(m.group(2)), int(m.group(3)))
        m = YMDATE.match(u)
        if m and 1 <= int(m.group(2)) <= 12:
            return "%s-%02d" % (m.group(1), int(m.group(2)))
        m = MONTH_ONLY.match(u)
        if m and year and 1 <= int(m.group(1)) <= 12:
            return "%s-%02d" % (year, int(m.group(1)))
        m = re.fullmatch(r"((?:19|20)\d{2})\s*년?", u)
        if m:
            return m.group(1)                       # 해만 적힌 수주일자 '2016'(에스티팜 2016-12, 4차 검증) — 수주일자 열이 납기 앞이라 먼저 온 칸이 계약 날짜.
            #                                         두 줄로 끊긴 날짜('2016.' / '07.29')는 fact_order 가 먼저 잇는다(LS마린솔루션, 5차 검토)
        m = YYMMDD.match(u.replace(" ", ""))
        if m and 1 <= int(m.group(2)) <= 12 and 1 <= int(m.group(3)) <= 31:
            return "20%s-%02d-%02d" % (m.group(1), int(m.group(2)), int(m.group(3)))
        m = YYMM.match(u.replace(" ", ""))
        if m and 1 <= int(m.group(2)) <= 12:
            return "20%s-%02d" % (m.group(1), int(m.group(2)))
    return None


def _dateish(c):
    u = (c or "").strip()
    return bool(PERIODISH.search(u) or FULLDATE.match(u) or YMDATE.match(u) or MONTH_ONLY.match(u) or DATE_RE.match(u.replace(" ", ""))
                or YYMM.match(u.replace(" ", "")) or YYMMDD.match(u.replace(" ", "")))


def _join_paren(xs):
    """칸 안 둘째 줄 괄호 덧말을 앞 칸에 잇는다 — '메모리 검사장비' / '(단품 또는 세트)' 가 이름 '(단품 또는 세트)' 가 되던 것(테크윙, 검증)."""
    out = []
    for x in xs:
        if out and PAREN_ONLY.match((x or "").strip()):
            out[-1] = out[-1] + " " + x.strip()
        else:
            out.append(x)
    return out


def _ord_rows(cs, t, year):
    """수주 표 하나 → (행 [{path, own, name, party, date, amt, bal, total, sub}], 원 배수, 외화 단위). 꼴을 모르거나 수주 표가 아니면 ([], …)."""
    lay = t["lay"]
    mul, cur = _unit_of(t["unit"])
    groups = lay["groups"]
    has_ctx = bool(ORD_HEAD.search(t["head"] or "")) or any(ORD_SPECIFIC.search(re.sub(r"\s+", "", c)) for _, c in t["cols"])
    if any(g[0] == "bal?" for g in groups) and not any("기초" in re.sub(r"\s+", "", g[1]) for g in groups):
        return [], mul, cur                         # '당기말 · 전기말' 표(외화 자산 · 부채) — 수주가 아니다
    if not has_ctx or (mul is None and cur is None):
        return [], mul, cur
    per = lay["N"] // len(groups)

    def at(kind):
        """창에서 꼴 kind 의 값 칸 — 하위 칸(수량 · 금액)이면 금액 칸. 잔고는 마지막 열, 금액은 첫 열."""
        idx = None
        for g, (tk, name, subs) in enumerate(groups):
            if tk == kind or (kind == "bal" and tk == "bal?"):
                s = next((n for n, x in enumerate(subs) if re.search(r"금\s*액|원화", x)), len(subs) - 1)
                idx = g * per + s
                if kind != "bal":
                    break
        return idx

    bi, ai = at("bal"), at("amt")
    if bi is None and ai is None:
        return [], mul, cur
    after = lay["after"]

    def tail_ok(c, n):
        """옛 꼴에서 숫자 뒤 비고 칸 — 다음 행 라벨(짧은 이름)과 헷갈리지 않게 주석 같은 글만(효성중공업 '공시서류작성기준일 환율 적용 환산금액')."""
        return len(c) >= 12 or bool(re.search(r"환율|기준|적용|포함|참조|예정|별도|연결|추정|환산", c))
    alt = None
    if per > 1:                                      # 수량 · 금액 하위 칸 표 — 금액 자리(묶음마다)
        alt = (len(groups), [g * per + next((n for n, x in enumerate(subs) if re.search(r"금\s*액|원화", x)), per - 1)
                             for g, (tk, name, subs) in enumerate(groups)])
    oi, di = at("open"), at("done")

    def fit(R):
        """빈 칸을 '-' 없이 비운 표(세아홀딩스 2016~2018 — 기초 · 미청구 칸이 비어 한 행의 숫자가 셋 · 넷)의 짧은 묶음 →
        기초 + 신규 − 수익 = 기말 이 맞는 자리가 꼭 하나일 때 그 자리에 놓은 창(빈 자리 '-'). 묶음이 그 넷 중 셋 이상을 덮어야 한다(3차 검증)."""
        if per > 1 or ai is None or bi is None or di is None or len(R) < 3:
            return None
        vals = [_val(x) for x in R]
        if any(v is None for v in vals):
            return None
        n_, ids = lay["N"], [x for x in (oi, ai, di, bi) if x is not None]
        hits = []
        for s in range(0, n_ - len(R) + 1):
            pos = {s + q: v for q, v in enumerate(vals)}
            if sum(1 for x in ids if x in pos) < 3:
                continue
            o, a, d, b = (pos.get(oi, 0.0) if oi is not None else 0.0), pos.get(ai, 0.0), pos.get(di, 0.0), pos.get(bi, 0.0)
            if max(abs(o), abs(a), abs(b)) > 0 and abs(o + a - d - b) <= max(1.0, 0.001 * max(abs(o), abs(a), abs(b))):
                hits.append(s)
        if len(hits) != 1:
            return None
        w = ["-"] * n_
        w[hits[0]:hits[0] + len(R)] = R
        return w
    rows = _segment(cs, t["k"], t["end"], lay["N"], len(after), tail_ok=tail_ok, n_after=len(after), alt=alt, fit=fit, head_win=bool(lay.get("head_win")))
    lnames = [c for tk, c in lay["before"] if tk in ("label", "unk")]
    has_date = any(tk == "date" for tk, c in lay["before"])
    out, prev = [], []
    for r in rows:
        lead = [c for c in r["lead"] if not RESIDUE_RE.search(c)]
        date = _date_of(lead, year) if has_date else None
        if date is None and has_date and r["extra"]:
            date = _date_of(r["extra"][:1], year)
        labels = _join_paren([clean_label(c) for c in lead if not _dateish(c) and c not in ("〃", "\"") and not re.match(r"^상세\s*내역", c)
                              and not MARK_RE.match(c.strip()) and len(c) <= 80 and numcell(c) is None])   # 앞 행에서 떨어져 나온 숫자('408')는 이름 · 상대 칸이 아니다
        if not labels and not prev:
            continue
        full = prev[:len(prev) - len(labels)] + labels if 0 < len(labels) < len(prev) else (labels or prev)
        prev = full
        own = labels or full[-1:]
        al = _align(full, lnames) if lnames else {}
        name = next((v for kname, v in al.items() if NAME_COL.search(re.sub(r"\s+", "", kname))), None) or (own[-1] if own else "")
        party = next((v for kname, v in al.items() if PARTY_COL.search(re.sub(r"\s+", "", kname))), None)
        sk = [skel(x) for x in own]
        span = any(re.search(r"까지|부터|[~∼]", c) for c in lead)          # '2025.12.31일까지' — 계약이 아니라 부문 합(한화에어로스페이스 상세표 속 한화오션 상선 · 해양)
        sub = any(SUBTOTAL_WORD.search(x) for x in sk) or re.sub(r"\s+", "", party or "") in ("기타", "기타등", "그외", "기타고객", "기타거래처")
        #     발주처가 '기타' 인 줄은 나머지 고객을 묶은 합 — 계약이 아니다(대양전기공업 2011-12 '조명등기구 등 · 기타 506억', 5차 원장)
        out.append({"path": full, "own": own, "name": name, "party": party, "date": date, "span": span,
                    "name_own": bool(labels) and name in labels,   # 이름 칸이 앞 행에서 이어받은 것이면 따로 된 계약이 아니다(동부건설 '기타' 줄) —
                    #            제 날짜만 있는 행을 다른 계약으로 보면 납기 · 빈 줄에 삼켜진 행이 가짜 계약이 됐다(티앤엘 · 지역난방공사, 5차 검증)
                    "bal": _val(r["win"][bi]) if bi is not None else None, "amt": _val(r["win"][ai]) if ai is not None else None,
                    "raw_bal": r["win"][bi] if bi is not None else None, "raw_amt": r["win"][ai] if ai is not None else None,
                    "total": not sub and (any(TOTAL_WORD.search(x.lower()) for x in sk) or any(TOTAL_RAW.search(x.strip()) for x in own)),
                    "sub": sub})
    return out, mul, cur


def fact_order(two, dt="", stamp=None):
    """수주 → {total, deals}. total = 수주잔고 합계(수주.py 와 같은 값 · 같은 읽기 방식) · deals = 계약 목록의 계약 —
    사업의 내용 '수주상황' 표와 상세표 '수주상황(상세)' 에서, 서로 다른 계약일이 둘 이상 적혔거나 공사명 · 계약상대 열이 있는 표만.
    품목 · 부문별 요약 표는 목록이 아니다 — 행마다 같은 '기준일'(2017.03.31 = 보고서 시점)을 수주일자 칸에 적은 표(현대로템 2017~2020)도."""
    year = str(stamp)[:4] if stamp else None
    res = {"total": None, "deals": []}
    if ORDER_MOD is not None and two and "수주" in two:
        try:
            hit = ORDER_MOD.extract(two)
        except Exception:
            hit = None
        if hit and hit.get("value"):
            mult = ORDER_MOD._unit_mult(hit.get("unit"))[0] if (hit.get("method") or "").startswith("표") else None
            res["total"] = {"v": hit["value"], "method": hit.get("method"), "verified": bool(hit.get("verified")),
                            "hi": "{:,.0f}".format(hit["value"] / mult) if mult else None, "src": (hit.get("source") or "")[:160]}
    cellh = set()
    for sec, text in (("사업의 내용", two), ("상세표", dt)):
        if not text or "수주" not in text:
            continue
        L = lines_of(text)
        whole = False
        if sec == "상세표":
            blk = find_block(L, r"수주\s*(?:상황|현황)\s*[(\[]?\s*상세", max_len=60)     # '수주상황(상세)' · '수주상황[상세]'(DL이앤씨 2025-12, 리뷰)
            if not blk:
                continue
        else:
            at = next((i for i, ln in enumerate(L) if ln and len(ln) <= 60 and ORD_PARENT.search(ln) and head_level(ln) is not None), None)
            blk = find_block(L, ORD_PARENT, max_len=60, at=at) if at is not None else None
            if not blk:
                blk, whole = (0, len(L)), True
        cs = cells(L, *blk)
        cs2 = []
        for n_, (i_, c_) in enumerate(cs):              # 두 줄로 끊긴 날짜 칸('2016.' / '07.29') — 이어 한 칸으로. 둘째 줄이 숫자로 읽혀 창이 밀리던 것
            if cs2 and re.fullmatch(r"\d{1,2}\.\d{1,2}\.?", c_.strip()) and re.fullmatch(r"(?:19|20)\d{2}\s*\.{1,2}", cs2[-1][1].strip()):
                cs2[-1] = (cs2[-1][0], cs2[-1][1].strip().rstrip(".") + "." + c_.strip())   # (LS마린솔루션 2016-06 진행률 적용 수주, 5차 검토)
                continue
            cs2.append((i_, c_))
        cs = cs2
        # 수주 블록의 글 칸 지문 — 짝 보고서에서 파서가 놓친 줄(날짜 꼴 · 빈 수량 칸 · 끊긴 머리)이 다음 보고서에서 '새 계약' 으로 오르지 않게(리뷰)
        cellh.update(_cell_hash(c) for _, c in cs if 2 <= len(c) <= 120 and not _numish(c) and re.search(r"[가-힣A-Za-z]", c))
        if any(ORD_AGG_TEXT.search(c) for _, c in cs):
            continue                                     # '건별로 기재하는 것은 영업상 기밀 … 구분하여 기재' — 갈래 합계 표지 계약 목록이 아니다(테크윙, 검증)
        for t in _tables(cs, 0, len(cs), _ord_col, ORD_NUMT):
            if whole and not ORD_HEAD.search(t["head"] or ""):
                continue                                 # '매출 및 수주상황' 머리를 못 찾은 옛 보고서 — 수주 머리 아래 표만(스왑 · 선물환 표를 계약으로 읽던 것, 리뷰)
            rows, mul, cur = _ord_rows(cs, t, year)
            data = [r for r in rows if not r["total"] and not r["sub"]]
            if stamp:
                for r in data:                       # 보고서 시점 그 달 말일 = '기준일' 이지 계약일이 아니다
                    if r["date"] and len(r["date"]) == 10 and r["date"][:7] == str(stamp)[:7] and int(r["date"][8:10]) >= 28:
                        r["date"] = None                 # 달만 적힌 '2025년 12월' 은 그 달의 계약일 수 있다(대우건설 상세표)
            lcols = [re.sub(r"\s+", "", c) for tk, c in t["lay"]["before"] if tk == "label"]
            listy = len({r["date"] for r in data if r["date"]}) >= 2 or (
                len(data) >= 2 and any(LIST_COL.search(c) for c in lcols) and not any(re.fullmatch(r"구분|사업부문|부문", c) for c in lcols[:1]))
            if not listy:
                continue
            for r in data:
                v_amt = r["amt"] * mul if (r["amt"] is not None and mul) else r["amt"]
                v_bal = r["bal"] * mul if (r["bal"] is not None and mul) else r["bal"]
                if not r["name"] or not r["name_own"] or (not v_amt and not v_bal) or (r["span"] and not r["date"]) or NAME_BAD.match(r["name"].strip()) \
                        or AGG_NAME.search(r["name"]):
                    continue
                key = _dkey(r["name"]) + ("|" + _dkey(r["party"])[:16] if r["party"] else "") + ("|" + r["date"][:7] if r["date"] else "")
                res["deals"].append({"key": key, "name": r["name"][:80], "party": (r["party"] or "")[:60], "date": r["date"],
                                     "amt": v_amt, "bal": v_bal, "raw": r["raw_amt"] or r["raw_bal"], "sec": sec, "won": bool(mul), "cur": cur})
    seen, deals = set(), []
    for d in res["deals"]:
        if d["key"] not in seen:
            seen.add(d["key"])
            deals.append(d)
    res["deals"] = deals
    res["n"] = len(deals)
    res["cellh"] = sorted(cellh)
    if not res["total"] and not deals:
        return None
    return res


DKEY_RE = re.compile(r"[\s,.()\[\]㈜·ㆍ\-~%:;'\"“”‘’]")


def _dkey(s):
    """계약 이름 견주기 키 — skel 과 같되 숫자는 남긴다('신고리 #3,4' 와 '#5,6' · '1공구' 와 '2공구' 는 다른 계약)."""
    return DKEY_RE.sub("", s or "").lower()[:40]


def _cell_hash(c):
    """글 칸 지문 — 이름 키 앞 40자의 짧은 해시(캐시가 커지지 않게 6자)."""
    return hashlib.md5(_dkey(c).encode("utf-8")).hexdigest()[:6]


# ── 주요 원재료 · 매입처 ───────────────────────────────────────────────────────────────────────────
MAT_HEAD = re.compile(r"원\s*재\s*료|원\s*자\s*재|원\s*부\s*재\s*료|매\s*입\s*처")
MAT_NOT = re.compile(r"가격|변동|추이|공급\s*시장|안정|생산\s*설비|생산\s*능력|및\s*생산")
MAT_NUMT = ("mamt", "pct", "period", "mamtpct")
SUP_LOOK = re.compile(r"[,，、/·]|㈜|\(주\)|주식회사|\(유\)|社|Co\.|Ltd|Inc|Corp|GmbH|LLC|S\.A|\bAG\b|B\.V|外\s*$|등\s*$|외\s*$|[A-Za-z]{3,}")
REL_LOOK = re.compile(r"^(?:해당\s*(?:사항)?\s*없음|없음|미해당|해당무|무|특수\s*관계\s*없음|-|계열\s*회사|최대\s*주주|관계\s*회사|종속\s*회사|해당\s*없음\(.*\))$")
MONO_LOOK = re.compile(r"없음|특이|원활|안정|양호|독과점|공급|경쟁|다수|소수|과점|해당|구매|수급")
ORIGIN_RE = re.compile(r"^(?:국내|수입|내수|수출|해외|국외|내자|외자)$")   # 품목 아래 갈래 칸(머리 없는 열 — 휴온스 · DXVX)
KIND_VALUE = re.compile(r"^(?:원재료|부재료|원부재료|원재료등|부재료등|상품|제품|저장품|소모품|포장재료?|원료|자재|원자재|기타원재료|원재료및기타매입|매입유형)$")


def _mat_col(c):
    """원재료 표 머리 칸의 꼴 — rel(특수관계) · mono(독과점 · 안정성) · sup(매입처) · mamtpct(매입액(비율) 한 열) · mamt(매입액) · pct(비율) ·
    period(2025년 · 제58기) · item(품목) · use(용도) · kind(매입유형) · seg(사업부문 · 회사) · note(비고). 모르면 None."""
    u = re.sub(r"\s+", "", c or "")
    if not u or len(u) > 50:
        return None
    b = re.sub(r"\[.*?\]|\*\d*|주\d\)", "", u)
    if re.search(r"매입처와|특수한?관계|관계여부", b):
        return "rel"
    if re.search(r"독과점|안정성|공급시장", b):
        return "mono"
    if re.fullmatch(r"비고\((?:주요)?(?:매입처|구매처|공급처)\)", b) or re.search(r"매입처|구매처|공급처|공급업체|거래처", b):
        return "sup"
    if re.fullmatch(r"매입액\(비율\)|매입액\(비중\)|매입금액\(비율\)|매입액\(매출대비비중\)|매입액\(비율,%\)|매입액\(비율\)\S*", b):
        return "mamtpct"
    if re.fullmatch(r"(?:누적)?(?:매입|투입)(?:액|금액)(?:\(.*\))?|매입현황|매입실적|금액|원화|매입액\S{0,12}", b):
        return "mamt"
    if re.fullmatch(r"(?:매입)?(?:비율|비중|구성비)(?:\(%\))?|매입비율|매입비중", b):
        return "pct"
    if re.fullmatch(r"(?:20\d{2}|제\d+기|당기|전기|전전기)\S{0,14}", b) and not re.search(r"[가-힣]{3,}", re.sub(r"년|도|제|기|당|전|누계|누적|분기|반기|연간|말", "", b)):
        return "period"
    if re.fullmatch(r"품목|품목명|품명|원재료명|주요원재료|원재료등|주요품목|재료명|주요품목명|원부재료|품목\(구체적용도\)|원재료종류", b):
        return "item"
    if re.fullmatch(r"구체적용도|용도|사용처|구체적인용도|주요용도|사용용도", b):
        return "use"
    if re.fullmatch(r"매입유형|유형|매출유형|유형구분|매입구분", b):
        return "kind"
    if re.fullmatch(r"사업부문|부문|사업구분|사업부|사업|사업회사|회사|회사명|해당회사|대상회사|법인|법인명|소재지|주요제품명|제품|구분|사업부문및품목", b):
        return "seg"
    if b == "비고":
        return "note"
    return None


def _mat_prep(cols):
    """기간 머리(2025년 · 2024년 …) 뒤의 매입액 · 비율 칸은 기간의 하위 칸이다(롯데케미칼 · 휴온스 · SK아이이테크놀로지)."""
    if not any(t == "period" for t, c in cols):
        return cols
    last_p = max(n for n, (t, c) in enumerate(cols) if t == "period")
    return [(("sub" if (n > last_p and t in ("mamt", "pct", "mamtpct")) else t), c) for n, (t, c) in enumerate(cols)]


def _pct_swapped(rows):
    """비율 합이 100% 인 표(회사 전체 대비)에서 적힌 비율이 매입액 몫과 한참(5%p 넘게) 어긋난 줄(id) — 칸이 뒤바뀌거나 비율이 틀린 보고서.
    부문 안 비율 표(합이 100 넘음)는 안 본다. 한 줄만 빼면 나머지 비율이 금액에 꼭 비례하는 표는 그 줄의 금액 오타다 — 비율은 맞다
    ('19,122' 를 '91,122' 로 적은 STX엔진 2018-03). 작은 품목의 반올림 차(에스엠국일 11.8 ↔ 9.0)도 아니다(5차 검토)."""
    rs = [r for r in rows if r.get("pct") is not None]
    if len(rs) < 2 or not 98 <= sum(r["pct"] for r in rs) <= 102 or any(not r.get("amt") or r["amt"] <= 0 for r in rs):
        return set()
    tot = sum(r["amt"] for r in rs)
    off = {id(r) for r in rs if abs(r["pct"] - r["amt"] / tot * 100) > max(5.0, 0.25 * r["amt"] / tot * 100)}

    def prop(sub):
        tp, ta = sum(r["pct"] for r in sub), sum(r["amt"] for r in sub)
        return tp > 0 and all(abs(r["pct"] / tp - r["amt"] / ta) * 100 <= 1.0 for r in sub)
    if off and len(rs) >= 3 and any(prop([x for x in rs if x is not r]) for r in rs):
        return set()
    return off


def _sup_key(name):
    """매입처 이름 견주기 키 — 괄호 속 덧말을 떼고 corp_key."""
    return corp_key(re.sub(r"\(.*?\)|（.*?）", "", name or ""))


def _near_any(k, keys, ratio=0.8):
    """k 가 keys 중 하나와 글자 80% 넘게 같나(오타 · 띄어쓰기 · 법인 표기 차이)."""
    import difflib
    for s in keys:
        if s and abs(len(s) - len(k)) <= 3 and difflib.SequenceMatcher(None, k, s).ratio() >= ratio:
            return True
    return False


def _split_sup(s):
    """'HD Hyundai Electric China Co., Ltd, MASCHINENFABRIK REINHAUSEN GMBH, 럭스코 外' → 이름 목록(外 · 등 · 외 떼고)."""
    t = re.sub(r",\s*(Ltd|LTD|Inc|INC|LLC|S\.A|Co\b|CO\b|GmbH|GMBH|Corp|AG)\.?", r" \1", s or "")
    out = []
    for p in re.split(r"\s*[,，、/]\s*|\s+및\s+", t):
        p = re.sub(r"\s*(?:外|등|외)\s*(?:\d+\s*(?:개|곳)\s*(?:사|업체)?)?\s*$", "", p).strip(" .;")
        if len(corp_key(p)) >= 2 and not REL_LOOK.match(p) and not re.fullmatch(r"[\d,.\s%()]+", p):
            out.append(p[:60])
    return out


def fact_mat(two):
    """주요 원재료 현황 표 → {rows:[{key, ikey, item, seg, amt, pct, sup:[…], sup_raw}], has_sup, has_pct}. 매입처 · 비율 열이 있을 때만 그 값.
    기간 열이 여럿이면(2025년 · 2024년 …) 가장 최근 것. 합계 · 소계 줄은 뺀다."""
    L = lines_of(two)
    a = next((i for i, ln in enumerate(L) if ln and len(ln) <= 70 and MAT_HEAD.search(ln) and not MAT_NOT.search(ln) and head_level(ln) is not None), None)
    if a is None:
        return None
    blk = find_block(L, re.compile(re.escape(L[a])), max_len=70, min_lines=3, at=a)
    if not blk:
        return None
    cs = cells(L, max(0, blk[0] - 1), blk[1])

    def buy_table(t):
        """매입 표인가 — 품목 열이 있고, 단가 단위('원/TON' · 'Kg당')가 아니고, 매입액 열(또는 기간 열 아래 매입액 · 매입 표 머리 아래 기간 열)이 있다.
        가격변동추이 표('품목 | 2017년 | 2016년', 단위 원/TON)를 원재료 표로 읽어 '전기동(KG)' 이 새 품목으로 오르던 것(HD 2017)."""
        if not any(tk == "item" for tk, c in t["cols"]) or re.search(r"/\s*[A-Za-z톤개㎏㎥ℓ]|당\b|당\s*[,)]|당$", t["unit"] or ""):
            return False
        if any(tk in ("mamt", "mamtpct", "pct") for tk, c in t["cols"]):
            return True
        subs = " ".join(c for tk, c in t["cols"] if tk == "sub")
        return bool(re.search(r"매입|금액|투입", subs)) or bool(re.search(r"매입|투입", (t["head"] or "") + (L[blk[0]] or "")))
    tabs = [t for t in _tables(cs, 0, len(cs), _mat_col, MAT_NUMT, prep=_mat_prep) if buy_table(t)]
    if not tabs:
        return None
    t = tabs[0]
    lay = t["lay"]
    mul, cur = _unit_of(t["unit"])
    groups, N = lay["groups"], lay["N"]

    def score(name):
        m = re.search(r"(20\d{2})", name)
        if m:
            return int(m.group(1))
        m = re.search(r"제\s*(\d+)\s*기", name)
        if m:
            return int(m.group(1))
        return 9999 if "당기" in name else 0
    per = N // len(groups)
    pg = [g for g, x in enumerate(groups) if x[0] == "period"]
    g0 = max(pg, key=lambda g: score(groups[g][1])) if pg else None
    ai = pi = None
    combo = False
    for g, (tk, name, subs) in enumerate(groups):
        if tk == "period":
            if g != g0:
                continue
            for s, x in enumerate(subs):
                sx = re.sub(r"\s+", "", x)
                if re.search(r"비율|비중", sx) and not re.search(r"매입액|금액", sx) and pi is None:
                    pi = g * per + s
                elif ai is None and not re.search(r"수량|단가", sx):
                    ai = g * per + s
                    combo = bool(re.search(r"\(비율\)|\(비중\)", sx))
        elif tk == "mamt" and ai is None:
            ai = g * per + (per - 1)
        elif tk == "pct" and pi is None:
            pi = g * per + (per - 1)
        elif tk == "mamtpct" and ai is None:
            ai, combo = g * per, True
    if ai is None:
        return None
    seg_cs, seg_k, seg_end = cs, t["k"], t["end"]
    if combo and pi is None:
        # '매입액(비율)' 한 열 — 칸이 '846,480(32.6%)' 하나일 수도(HD), '68,608,270' · '11.03%' 둘일 수도(하이트진로)
        data_ = [cs[x][1] for x in range(t["k"], min(t["end"], t["k"] + 40))]
        if any(PCT_PAREN.match(c.strip()) and float(PCT_PAREN.match(c.strip()).group(1)) <= 100 for c in data_):
            # '38,678' / '(98.4)' — 금액 아래 줄의 괄호 비율은 금액 칸에 붙여 한 칸('38,678(98.4%)')으로. 빈 줄이 끼거나(HD건설기계 2024-06) 한 칸 꼴
            # '272(8%)' 과 섞여도(인바디 2014) 같은 창이 된다 — 괄호 비율이 금액 −98.4 로 읽히거나(삼성중공업 2015) 행이 빠지던 것(태광, 3 · 4차 검증)
            seg_cs, x, off = [], t["k"], 0
            while x < t["end"]:
                c = cs[x][1]
                if (x + 1 < t["end"] and numcell(c) is not None and not COMBO_RE.match(c.replace(" ", ""))
                        and PCT_PAREN.match(cs[x + 1][1].strip()) and float(PCT_PAREN.match(cs[x + 1][1].strip()).group(1)) <= 100):
                    #      괄호 안 값이 100 넘으면 비율이 아니다 — 모델 번호 '(466)'(서울바이오시스 2014-09, 5차 검증)
                    if seg_cs and re.fullmatch(r"\d{1,2}", seg_cs[-1][1].strip()) and re.match(r"^\d{1,3},\d{3}", c.strip())                             and cs[x][0] - cs[x - 1][0] == 1:
                        c = seg_cs.pop()[1].strip() + c.strip()     # 줄마다 끊긴 금액 '3' / '4,' / '303' — '34,303'(삼성중공업 2016-09, 5차 검증)
                    seg_cs.append((cs[x][0] - off, c.strip() + "(" + PCT_PAREN.match(cs[x + 1][1].strip()).group(1) + "%)"))
                    off += cs[x + 1][0] - cs[x][0]     # 붙인 줄만큼 뒤 칸 줄 번호를 당긴다 — 빈 줄(행 경계) 꼴은 그대로
                    x += 2
                    continue
                seg_cs.append((cs[x][0] - off, cs[x][1]))
                x += 1
            seg_k, seg_end = 0, len(seg_cs)
        elif not any(COMBO_RE.match(c.replace(" ", "")) for c in data_) and any(re.match(r"^\d{1,3}(?:\.\d+)?\s*%$", c.strip()) for c in data_):
            N, pi, combo = N + 1, ai + 1, False
    after = lay["after"]

    def tail_ok(c, n):
        kind = after[n][0] if 0 <= n < len(after) else None
        if kind == "sup":
            return bool(SUP_LOOK.search(c)) and not TOTAL_WORD.search(skel(c)) and not SUBTOTAL_WORD.search(skel(c))
        if kind == "rel":
            return bool(REL_LOOK.match(c.strip()))
        if kind == "mono":
            return len(c) > 15 or bool(MONO_LOOK.search(c))
        if kind == "note":
            return c.strip() in DASHES or (bool(SUP_LOOK.search(c)) and len(c) <= 80)
        return False
    rows = _segment(seg_cs, seg_k, seg_end, N, len(after), tail_ok=tail_ok, n_after=len(after))
    names = lay["before"]
    pos = {}
    for n, (tk, c) in enumerate(names):
        pos.setdefault(tk, n)                                     # 같은 꼴 열이 둘이면 앞 열(사업부문 · 회사명 → 사업부문)
    if "item" not in pos:
        return None
    p_item = pos["item"]
    n_after_item = len(names) - 1 - p_item
    sup_cols = [n for n, (tk, c) in enumerate(after) if tk == "sup" or (tk == "note" and not any(x[0] == "sup" for x in after))]
    has_sup_col = any(tk == "sup" for tk, c in names + after) or any(tk == "note" for tk, c in after)
    out, prev = [], {}
    for r in rows:
        raw_cells = [c for c in r["lead"] if not RESIDUE_RE.search(c) and not MARK_RE.match(c.strip())] + [x for x in r["extra"] if x.strip() not in DASHES]
        if any(TOTAL_WORD.search(skel(x).lower()) or SUBTOTAL_WORD.search(skel(x)) for x in raw_cells):
            continue                                              # 합계 · 소계 줄
        origin = next((c for c in raw_cells if ORIGIN_RE.match(skel(c))), None)
        cells_ = _join_cont(_join_paren([c for c in raw_cells if not ORIGIN_RE.match(skel(c))]))   # 'COPPER CLAD LAMINATE' / '(동박적층판)' — 칸의 둘째 줄(심텍홀딩스 · 세방전지, 검증)
        sup_b = None
        if len(cells_) >= len(names):
            al = _align(cells_, list(range(len(names))))
            item = al.get(p_item)
            seg = al.get(pos["seg"]) if "seg" in pos else prev.get("seg")
            if "sup" in pos:
                sup_b = al.get(pos["sup"])
        elif cells_:
            # 병합 칸이 사라진 행 — 품목 열은 거의 병합되지 않는다: 품목 뒤 열(용도 · 매입처 …)이 다 있다고 보고 오른쪽에서 센 자리, 모자라면 첫 칸.
            # 품목 앞 칸들은 왼쪽부터 사업부문 · 회사(새 사업부문이 시작되는 행 — 한화에어로스페이스 '방산 | …방산부문 | 재료 및 부품 등')
            cl = [c for c in cells_ if not (REL_LOOK.match(c.strip()) or (len(c) > 15 and MONO_LOOK.search(c)) or (len(c) > 40 and PROSE_RE.search(c)))]
            idx = max(0, len(cl) - 1 - n_after_item)
            item = cl[idx] if cl else None
            left = [c for c in cl[:idx] if not KIND_VALUE.match(skel(c))]       # '부재료' 는 매입 유형 칸 — 사업부문은 앞 행에서 이어받는다(아모레퍼시픽)
            seg = left[0] if (left and "seg" in pos and pos["seg"] < p_item) else prev.get("seg")
            if "sup" in pos and pos["sup"] > p_item:
                q = idx + (pos["sup"] - p_item)
                sup_b = cl[q] if q < len(cl) else None
        else:
            item, seg = prev.get("item"), prev.get("seg")          # '수입' 만 있는 행 — 앞 행 품목의 다른 갈래(휴온스 국내 / 수입)
        if not item or item.strip() in DASHES or item.strip() in ("〃", "\"", "″") or numcell(item) is not None or MARK_RE.match(item.strip()) \
                or (len(item) > 30 and PROSE_RE.search(item)) or KIND_VALUE.match(skel(item)) or re.search(r"\s계$", item.strip()):
            continue                                              # '원재료' · '부재료' 는 매입 유형이지 품목이 아니다(삼성 옛 표) · 'Harman 계' 는 소계
        prev = {"seg": seg, "item": item}
        item_c = clean_label(item) + (" · " + origin.strip() if origin else "")
        sk = skel(item_c)
        if not sk:
            continue
        amt_cell = r["win"][ai] if ai < len(r["win"]) else None
        amt = _val(amt_cell)
        pct = None
        if combo:
            m = COMBO_RE.match((amt_cell or "").replace(" ", ""))
            pct = float(m.group(2)) if m else None
        elif pi is not None and pi < len(r["win"]):
            n_ = numcell(r["win"][pi])
            m = PCT_PAREN.match((r["win"][pi] or "").strip())
            pct = float(m.group(1)) if m else (n_["v"] if n_ else None)
        if pct is not None and not (0 <= pct <= 100.5):
            pct = None                                            # '84,46'(한미반도체 84.46%) 같은 오타 — 비율로 읽지 않는다
        tv = _join_tail(r["tail"])
        if sup_cols and len(tv) > len(after):
            s0, more = sup_cols[0], len(tv) - len(after)       # 뒤 칸이 열보다 많다 — 매입처 칸이 두 줄('POSCO,NSC,JFE' / '두산엔진, 현대중공업 등').
            nxt = tv[s0 + 1:s0 + 1 + more]                     # 둘째 줄을 따로 두면 첫 줄만 매입처가 되어 다음 분기 '새 매입처' 로 오르던 것(삼성중공업 2015-09, 3차 검증)
            if nxt and all(tail_ok(c, s0) and not REL_LOOK.match(c.strip()) for c in nxt) and not re.search(r"(?:外|등|외)\s*$", tv[s0]):
                #    첫 줄이 '… 外' · '… 등' 으로 끝났으면 목록이 끝났다 — 뒤 칸은 다음 행 것('한국휴렛팩커드 外' 뒤 '(주)페럼인프라', 동국홀딩스 2024-06, 4차 검증)
                tv = tv[:s0] + [", ".join(tv[s0:s0 + 1 + more])] + tv[s0 + 1 + more:]
        sup_raw = sup_b
        if sup_raw is None:
            sup_raw = next((tv[n] for n in sup_cols if n < len(tv) and tv[n].strip() not in DASHES), None)
        segc = clean_label(seg) if seg else ""
        ikey = re.sub(r"(?:外|등|외)$", "", sk)[:40]
        out.append({"key": (skel(segc)[:20] + "·" if segc else "") + ikey, "ikey": ikey, "item": item_c[:60], "seg": segc[:40],
                    "amt": amt * mul if (amt is not None and mul) else amt, "raw": amt_cell, "pct": pct,
                    "sup": (_split_sup(sup_raw) if sup_raw else [])[:12], "sup_raw": (sup_raw or "")[:200]})
    seen, rows_ = set(), []
    for x in out:
        if x["key"] not in seen:
            seen.add(x["key"])
            rows_.append(x)
    if not rows_:
        return None
    return {"rows": rows_, "n": len(rows_), "has_sup": has_sup_col and any(x["sup"] for x in rows_),
            "has_pct": any(x["pct"] is not None for x in rows_), "won": bool(mul), "cur": cur}


def fact_txt(text, head_rx):
    """머리(예 '다. 신규 사업 및 중단 사업') 아래 글 → 없다는 말인지 · 문장 뼈대 목록 · 첫 문장."""
    L = lines_of(text)
    rx = re.compile(head_rx)
    a = next((i for i, ln in enumerate(L) if len(ln) <= 120 and rx.search(ln) and (head_level(ln) is not None or len(ln) <= 60)), None)
    if a is None:
        return None
    lv = head_level(L[a])
    lv = 3 if lv is None else lv
    m = rx.search(L[a])
    first = L[a][m.end():].strip(" :：-ㆍ·")
    body = [first] if len(first) >= 4 and not RESIDUE_RE.search(first) else []
    for j in range(a + 1, min(len(L), a + 40)):
        if head_level(L[j]) is not None:            # 어느 단계든 다음 머리(표 이름 · 괄호 제목 포함)에서 끝 — 첫 문장들만 견준다
            break
        ln = L[j]
        if not ln or RESIDUE_RE.search(ln) or ln.startswith(("(기준일", "(단위", "※", "☞", "- ※", "▶", "*")):
            continue                                # 주석 · 참조 줄은 사건이 아니다(삼성 2022-06 '※ 소유주식수 및 지분율은 …')
        if re.match(r"^[-−–—\s]*$", ln) or (len(ln) < 20 and not SENT_END.search(ln + " ") and not NONE_RE.search(ln)):
            continue                                # 표 칸(이름 · 숫자 · 날짜 · '-') — 글이 아니다(BNK 최대주주 변동내역 표가 '새 문장' 으로, 리뷰)
        body.append(ln)
    txt = " ".join(body)[:2000]
    sents = [s for s in sentences(txt) if len(s) >= 12]
    s0 = (sents[0] if sents else txt)[:300]
    said_none = False
    if OMIT_TXT.search(s0):
        if not (NONE_RE.search(s0) or NOTHING_RE.search(s0)):
            return None                             # '분기보고서에 기재하지 않습니다' — 이 보고서는 안 적었다(없음이 아니다)
        said_none = True                            # '해당사항이 없어 기재를 생략합니다' — 없음(동국제강 · 아이티켐, 2026-10-30 검토)
    none = said_none or (not sents) or bool(NONE_RE.search(sents[0]) and len(skel(sents[0])) < 80) or bool(len(skel(txt)) < 60 and NONE_RE.search(txt))
    return {"none": none, "skels": [skel(s)[:120] for s in sents][:40], "sents": [s[:220] for s in sents][:40], "first": (sents[0] if sents else txt)[:300], "line": a}


def _con():
    """주요계약.py — 이 모듈의 도우미를 쓰므로 다 읽힌 뒤에(함수 안에서) 부른다."""
    import 주요계약
    return 주요계약


def extract(texts, stamp=None, corp=None):
    """{섹션 표준명: 원문} → 사실 dict. 분기 stub('기재하지 않습니다') 섹션은 없는 것으로. stamp('YYYY-MM') = 보고서 시점 —
    '1월' 처럼 해 없이 적힌 계약시기(두산에너빌리티)를 그 해로 읽는다(없으면 계약일 없이). corp = 이 회사 이름(수집 폴더 이름) —
    임원 담당업무 '㈜LG유플러스 대표이사' 가 이 회사 대표인지 가른다(없으면 회사 표시가 붙은 대표는 다른 회사로 본다)."""
    T = {k: ("" if is_stub(v) else (v or "")) for k, v in (texts or {}).items()}
    out = {}
    vii = T.get("주주에 관한 사항", "")
    if vii:
        v = fact_owner(vii)
        if v:
            out["owner"] = v
    viii = T.get("임원 및 직원 등에 관한 사항", "")
    if viii:
        v = fact_emp(viii)
        if v:
            out["emp"] = v
        v = fact_exec(viii, corp=corp)                 # '㈜○○ 대표이사' 의 ○○ 가 이 회사일 때만 이 회사 대표
        if v:
            out["exec"] = v
    one = T.get("회사의 개요", "")
    if one:
        for key, fn in (("shares", fact_shares), ("purpose", fact_purpose), ("charter", fact_charter)):
            v = fn(one)
            if v:
                out[key] = v
    two = T.get("사업의 내용", "")
    if two:
        v = fact_rnd(two)
        if v:
            out["rnd"] = v
        v = fact_prod(two)
        if v:
            if v["capa"]:
                out["capa"] = v["capa"]
            if v["util"]:
                out["util"] = v["util"]
        v = fact_capex(two)
        if v:
            out["capex"] = v
        try:                      # 수주 · 원재료 읽기는 표 꼴 추정이 많다 — 한 표가 깨져도 그 보고서의 다른 사실까지 '읽기 실패' 로 잃지 않게
            v = fact_mat(two)
        except Exception:
            v = None
        if v:
            out["mat"] = v
    if two or T.get("상세표"):
        try:
            v = fact_order(two, T.get("상세표", ""), stamp=stamp)
        except Exception:
            v = None
        if v:
            out["order"] = v
        try:
            v = _con().fact_contract(two, T.get("상세표", ""), stamp)
        except Exception:
            v = None
        if v:
            out["contract"] = v
    nine = T.get("계열회사 등에 관한 사항", "")
    if nine:
        v = fact_affil(nine)
        if v:
            out["affil"] = v
    xi = T.get("그 밖에 투자자 보호를 위하여 필요한 사항", "")
    if xi:
        v = fact_sanction(xi)
        if v:
            out["sanction"] = v
    txt = {}
    for key, sec, rx, name, grade in TXT_HEADS:
        t = T.get(sec, "")
        if not t:
            continue
        v = fact_txt(t, rx)
        if v:
            txt[key] = v
    if txt:
        out["txt"] = txt
    return out


# ── 비교 ───────────────────────────────────────────────────────────────────────────────────────────
def fmt_int(v):
    try:
        return "{:,}".format(int(round(v)))
    except (TypeError, ValueError):
        return "—"


def fmt_won(v):
    if v is None:
        return "—"
    a = abs(v)
    if a >= 1e12:
        return "%.1f조원" % (v / 1e12)
    if a >= 1e8:
        return "%s억원" % fmt_int(v / 1e8)
    if a >= 1e6:
        return "%s백만원" % fmt_int(v / 1e6)
    return "%s원" % fmt_int(v)


UNIT_JUMP = 20.0       # 흐름 꼴 값이 이 배수 넘게 다르면 단위가 바뀐 것으로 보고 견주지 않는다(삼성 2022-03 생산능력 +124,779%)
# 생산능력 품목 둘 이상이 모두 꼭 그 보고서 기간의 배수(±0.5%)면 기간 기준(분기 · 반기 칸 ↔ 연간 능력)이 바뀐 것 — 휴메딕스 2017-03 ×4 · 2017-06 ×2.
# 기간에 맞는 배수만 본다: 사업보고서엔 없고, 3분기 ¾ 는 3분기에만(CJ프레시웨이 2023 −25% 를 네 분기 모두 막던 것). 기간 = 결산월에서 몇 달 뒤인가
# (달력 월이 아니다 — 6월 결산 GRT 의 사업보고서는 06, 9월 결산 방림의 반기는 03, 2026-10-30 검토)
BASIS_MULT = {3: (4.0, 0.25), 6: (2.0, 0.5), 9: (4.0 / 3, 0.75)}
MAT_PCT_BASIS = 1.8    # 원재료 비율 합(전년 동기 짝과)이 이 배수 넘게 다르면 비율 기준이 바뀐 것 — 품목 비율을 견주지 않는다(부문 둘이면 2배, 셋이면 3배)
BAD_SEG = re.compile(r"^\s*(?:원\s*재\s*료|부\s*재\s*료|원\s*부\s*재\s*료|상\s*품|제\s*품|저\s*장\s*품|기\s*타)\s*$|,")   # 부문 칸이 아닌 값(매입유형 · 품목 토막)


def _near_name(a, b, max_changes):
    """두 이름 뼈대가 글자 max_changes 개 안쪽만 다른가(넣기 · 빼기 · 바꾸기 합) — 같은 투자의 표기 차이. 앞부분만 같은 다른 점포 · 공장은 아니다."""
    if not a or not b or a == b:
        return a == b
    sm = difflib.SequenceMatcher(None, a, b)
    changed = sum(max(i2 - i1, j2 - j1) for tag, i1, i2, j1, j2 in sm.get_opcodes() if tag != "equal")
    return changed <= max_changes and sm.ratio() >= 0.6


def _won_close(a, b):
    """두 금액이 두 배 안인가(어느 한쪽 금액을 모르면 참)."""
    return not a or not b or 0.5 <= a / b <= 2.0


def _sig(raw):
    """숫자 칸의 유효숫자 수('8,442' → 4 · '36' → 2 · '100,000' → 1)."""
    return len(re.sub(r"0+$", "", re.sub(r"\D", "", raw or "")))


def _fy_month(reps):
    """결산월 — 사업보고서 시점의 달(없으면 12)."""
    return next((int(r["stamp"][5:7]) for r in reversed(reps) if r.get("label") == "사업보고서" and r.get("stamp")), 12)
RATIO_MAX = 100.0      # 연구개발비 ÷ 매출이 이 % 를 넘으면(매출이 아주 작다) 비율 변화는 견주지 않는다 — 금액 변화만


def _unit_ok(a, b):
    if not a or not b or a <= 0 or b <= 0:
        return False
    r = b / a
    return 1.0 / UNIT_JUMP < r < UNIT_JUMP


def pct_change(a, b):
    if a is None or b is None or a == 0:
        return None
    return (b / a - 1) * 100


def grade_num(delta, th):
    """|delta| 가 (보통, 중요) 문턱 어디에 드나 — 아래면 None."""
    if delta is None:
        return None
    d = abs(delta)
    if d >= th[1]:
        return "중요"
    if d >= th[0]:
        return "보통"
    return None


def grade_size(won, basis):
    """금액의 크기 → (등급, 매출 대비 %, 영업이익 대비 %). 기준이 없으면 보통."""
    rev = (basis or {}).get("rev")
    op = (basis or {}).get("op")
    p_rev = won / rev * 100 if won and rev and rev > 0 else None
    p_op = won / op * 100 if won and op and op > 0 else None
    if p_rev is None and p_op is None:
        return "보통", None, None
    if (p_op is not None and p_op >= SIZE_BIG[0]) or (p_rev is not None and p_rev >= SIZE_BIG[1]):
        return "중요", p_rev, p_op
    if (p_op is None or p_op < SIZE_SMALL[0]) and (p_rev is None or p_rev < SIZE_SMALL[1]):
        return "작음", p_rev, p_op
    return "보통", p_rev, p_op


def _item(fact, kind, grade, title, detail, before=None, after=None, delta=None, unit="", hi=None, extra=None):
    meta = FACTS.get(fact, FACTS["txt"])
    d = {"fact": fact, "cat": meta["cat"], "kind": kind, "grade": grade, "title": title, "detail": detail,
         "before": before, "after": after, "delta": (round(delta, 2) if isinstance(delta, float) else delta), "unit": unit,
         "sec": meta["sec"], "hi": hi}
    if extra:
        d.update(extra)
    return d


def months_between(a, b):
    """'YYYY-MM' 두 시점 사이 달 수(b − a)."""
    try:
        return (int(b[:4]) - int(a[:4])) * 12 + int(b[5:7]) - int(a[5:7])
    except (TypeError, ValueError):
        return 999


def _partner(reps, i, key, mode):
    """사실 key 를 가진 비교 짝 — stock: 시점순 직전(MAX_GAP 달 안) · flow: 같은 종류 · 전년 같은 달. 없으면 None.
    자산 꼴도 너무 먼 보고서와는 맞대지 않는다 — 몇 해 못 읽다 다시 읽힌 사실이 '267명 → 711명 (+166%)' 같은 10년치 변화로 오르던 것(GST, 2026-10-28 리뷰)."""
    cur = reps[i]
    if mode == "flow":
        want = "%d-%s" % (int(cur["stamp"][:4]) - 1, cur["stamp"][5:])
        for j in range(i - 1, -1, -1):
            r = reps[j]
            if r["stamp"] == want and r["label"] == cur["label"] and key in (r.get("facts") or {}):
                return j
        return None
    for j in range(i - 1, -1, -1):
        if months_between(reps[j]["stamp"], cur["stamp"]) > MAX_GAP:
            return None
        if key in (reps[j].get("facts") or {}):
            return j
    return None


def _month_add(stamp, n):
    """'YYYY-MM' + n 달 → 'YYYY-MM'."""
    try:
        y, m = int(stamp[:4]), int(stamp[5:7])
    except (TypeError, ValueError):
        return "0000-00"
    t = y * 12 + (m - 1) + n
    return "%04d-%02d" % (t // 12, t % 12 + 1)


def _seen(reps, i, fact, key):
    """보고서 i 앞의 모든 보고서에서 fact 의 행 key 집합 — 분기가 표를 빼먹었다 다시 실어도 옛 줄이 '새 줄' 로 올라오지 않게."""
    out = set()
    for jj in range(0, i):
        f = (reps[jj].get("facts") or {}).get(fact)
        if f:
            out.update(r[key] for r in f.get("rows") or [] if r.get(key))
    return out


def _vs(reps, j, how):
    r = reps[j]
    return {"rcept": r["rcept"], "stamp": r["stamp"], "label": r["label"], "how": how}


def _cmp_num(fact, title, a, b, th, unit, hi, pp=False, fmt=fmt_int):
    """숫자 사실 — pp 면 %p 차이, 아니면 % 변화."""
    if a is None or b is None:
        return None
    delta = (b - a) if pp else pct_change(a, b)
    g = grade_num(delta, th)
    if g is None:
        return None
    if pp:
        detail = "%s%% → %s%% (%+.1f%%p)" % (("%.1f" % a).rstrip("0").rstrip("."), ("%.1f" % b).rstrip("0").rstrip("."), delta)
    else:
        detail = "%s%s → %s%s (%+.1f%%)" % (fmt(a), unit, fmt(b), unit, delta)
    return _item(fact, "num", g, title, detail, before=a, after=b, delta=delta, unit=unit, hi=hi)


def changes_of(reps, i, basis=None):
    """보고서 i 의 변화 목록(등급 · 크기 순)."""
    cur = reps[i]
    F = cur.get("facts") or {}
    out = []

    def add(it, j, how, fact):
        if it is None:
            return
        it["vs"] = _vs(reps, j, how)
        it["file"] = ((F.get(fact) or {}).get("file") if fact != "txt" else None)
        out.append(it)

    # 직원 수
    if "emp" in F:
        j = _partner(reps, i, "emp", "stock")
        if j is not None:
            a, b = reps[j]["facts"]["emp"]["v"], F["emp"]["v"]
            add(_cmp_num("emp", "직원 수", a, b, TH["emp"], "명", F["emp"]["raw"]), j, "직전", "emp")
    # 등기임원
    if "exec" in F:
        j = _partner(reps, i, "exec", "stock")
        if j is not None:
            A, B = reps[j]["facts"]["exec"], F["exec"]
            an = {r["name"]: r for r in A["rows"]}
            bn = {r["name"]: r for r in B["rows"]}
            ceo_b = sorted(B.get("ceo") or [])
            # 대표이사는 양쪽 다 읽혔을 때만 — 어느 해 표가 대표이사 표시를 빼먹으면(HD현대일렉트릭 2020) '— → 조석' 같은 거짓 교체가 생긴다
            jc = next((jj for jj in range(i - 1, -1, -1) if months_between(reps[jj]["stamp"], cur["stamp"]) <= MAX_GAP
                       and ((reps[jj].get("facts") or {}).get("exec") or {}).get("ceo")), None)
            ceo_a = sorted(reps[jc]["facts"]["exec"]["ceo"]) if jc is not None else []
            if ceo_b and ceo_a and ceo_a != ceo_b:
                it = _item("exec", "row", "중요", "대표이사", "%s → %s" % (" · ".join(ceo_a), " · ".join(ceo_b)),
                           before=" · ".join(ceo_a), after=" · ".join(ceo_b), hi=ceo_b[0])
                add(it, jc, "직전", "exec")
            for nm, r in bn.items():
                if nm not in an and not r["ceo"]:
                    g = "보통" if r["reg"] == "사내" else "작음"
                    add(_item("exec", "row", g, "%s 선임" % ("사내이사" if r["reg"] == "사내" else "사외이사" if r["reg"] == "사외" else "감사" if r["reg"] == "감사" else "임원"),
                              "%s(%s)" % (nm, r["pos"]), after=nm, hi=nm), j, "직전", "exec")
            for nm, r in an.items():
                if nm not in bn and not r["ceo"]:
                    g = "보통" if r["reg"] == "사내" else "작음"
                    add(_item("exec", "row", g, "%s 퇴임" % ("사내이사" if r["reg"] == "사내" else "사외이사" if r["reg"] == "사외" else "감사" if r["reg"] == "감사" else "임원"),
                              "%s(%s)" % (nm, r["pos"]), before=nm, hi=None), j, "직전", "exec")
    # 최대주주
    if "owner" in F:
        j = _partner(reps, i, "owner", "stock")
        if j is not None:
            A, B = reps[j]["facts"]["owner"], F["owner"]
            # 괄호 덧말은 떼고 견준다 — '정부(지경부)' ↔ '정부(산업통상자원부)' · '정부' 는 같은 최대주주(지역난방공사 2013, 검증)
            ka, kb = corp_key(re.sub(r"\(.*?\)", "", A["name"])), corp_key(re.sub(r"\(.*?\)", "", B["name"]))
            if len(ka) >= 2 and len(kb) >= 2 and not _same_owner(ka, kb):
                add(_item("owner", "row", "중요", "최대주주 변경", "%s → %s" % (A["name"], B["name"]), before=A["name"], after=B["name"], hi=B["name"]), j, "직전", "owner")
            add(_cmp_num("owner", "최대주주 본인 지분율", A["self"], B["self"], TH["owner_self"], "%", "%.2f" % B["self"] if B["self"] else None, pp=True), j, "직전", "owner")
            if A.get("total") is not None and B.get("total") is not None:
                add(_cmp_num("owner", "최대주주 측(특수관계인 포함) 지분율", A["total"], B["total"], TH["owner_total"], "%", "%.2f" % B["total"], pp=True), j, "직전", "owner")
    # 발행주식총수 — 정수 배(50 : 1 등)면 액면분할 · 병합일 수 있다고 덧붙인다(삼성 2018-06 +4,900%)
    if "shares" in F:
        j = _partner(reps, i, "shares", "stock")
        if j is not None:
            a, b = reps[j]["facts"]["shares"]["v"], F["shares"]["v"]
            it = _cmp_num("shares", "발행주식총수(보통주)", a, b, TH["shares"], "주", F["shares"]["raw"])
            if it and a and b:
                hi_, lo_ = max(a, b), min(a, b)
                if hi_ % lo_ == 0 and hi_ // lo_ >= 2:
                    it["detail"] += " · 정확히 %d배 — 액면%s일 수 있다" % (hi_ // lo_, "분할" if b > a else "병합")
            add(it, j, "직전", "shares")
    # 연구개발비(전년 동기) — 기준(누적 · 연간)이 다르거나 20배 넘게 차이 나면(단위가 바뀐 듯) 견주지 않는다
    if "rnd" in F:
        j = _partner(reps, i, "rnd", "flow")
        if j is not None:
            A, B = reps[j]["facts"]["rnd"], F["rnd"]
            same = A.get("part") is None or B.get("part") is None or A.get("part") == B.get("part")
            if same and A.get("v") and B.get("v") and _unit_ok(A["v"], B["v"]):
                it = _cmp_num("rnd", "연구개발비(전년 동기 대비)", A["v"], B["v"], TH["rnd"], "", B.get("raw"), fmt=fmt_won)
                add(it, j, "전년 동기", "rnd")
            ra, rb = A.get("ratio"), B.get("ratio")
            if ra is not None and rb is not None and max(ra, rb) <= RATIO_MAX:
                # 문턱은 수준에 비례 — 2% → 5% 와 60% → 63% 는 같은 3%p 가 아니다(매출이 작은 바이오는 400% → 1,000% 로 출렁인다)
                th = (max(TH["rnd_ratio"][0], 0.25 * max(ra, rb)), max(TH["rnd_ratio"][1], 0.5 * max(ra, rb)))
                add(_cmp_num("rnd", "연구개발비 ÷ 매출", ra, rb, th, "%", B.get("raw_ratio"), pp=True), j, "전년 동기", "rnd")
    # 생산능력 · 가동률(전년 동기) — 같은 제품 · 묶음끼리, 기준이 같고 단위가 안 바뀐 것만
    for fact, title, th, pp in (("capa", "생산능력", TH["capa"], False), ("util", "가동률", TH["util"], True)):
        if fact in F:
            j = _partner(reps, i, fact, "flow")
            if j is not None:
                A, B = reps[j]["facts"][fact], F[fact]
                shared = [(A[k]["v"], b["v"]) for k, b in B.items() if A.get(k) and A[k]["v"] and b["v"]]
                period_jump = (fact == "capa" and len(shared) >= 3      # 셋 이상 — 같은 제품의 톤/年 · 톤/日 두 줄은 늘 함께 움직인다(CJ프레시웨이 2023-09, 검증)
                               and any(all(abs(y / x / m - 1) <= 0.005 for x, y in shared)
                                       for m in BASIS_MULT.get((int(cur["stamp"][5:7]) - _fy_month(reps)) % 12, ())))
                for key, b in B.items():
                    a = A.get(key)
                    if not a or period_jump:
                        continue                   # 모든 품목이 꼭 2배 · 4배 · ½ … — 반기 칸에 연간 능력을 적은 기준 바뀜(휴메딕스 2017-06)
                    if a.get("part") is not None and b.get("part") is not None and a["part"] != b["part"]:
                        continue
                    if not pp and not _unit_ok(a["v"], b["v"]):
                        continue
                    add(_cmp_num(fact, "%s · %s" % (title, b.get("name") or key), a["v"], b["v"], th, "", b["raw"], pp=pp), j, "전년 동기", fact)
    # 설비 투자 계획 — 새로 적힌 줄(앞선 어느 보고서에도 없던 줄만)
    if "capex" in F:
        j = _partner(reps, i, "capex", "stock")
        if j is not None:
            A = _seen(reps, i, "capex", "skey")
            now_keys = {r["skey"] for r in F["capex"]["rows"]}
            gone = [(r0["won"], r0["skey"], r0["key"]) for r0 in ((reps[j].get("facts") or {}).get("capex") or {}).get("rows") or []
                    if r0.get("won") and r0["skey"] not in now_keys]          # 짝 보고서에 있다가 지금 빠진 줄(금액 · 이름 뼈대 · 이름)
            # 앞선 보고서들의 줄(지금 보고서에도 그대로 있는 줄은 뺀다 — 함께 적힌 줄은 이름이 바뀐 짝일 수 없다: '내포열병합발전소 공급' 옆의
            # 새 '대구열병합발전소 공급'(한국가스공사 2021-03, 3차 검증)) — 이름 뼈대 → 금액 · 숫자 남긴 이름 키 → 금액 · 이름 아닌 이름 칸 뼈대 → 금액
            seen_won, seen_d, seen_alt, recent_won = {}, {}, {}, {}
            for jj in range(0, i):
                for r0 in ((reps[jj].get("facts") or {}).get("capex") or {}).get("rows") or []:
                    if r0["skey"] in now_keys:
                        continue
                    seen_won[r0["skey"]] = r0.get("won")
                    if jj >= i - 4:
                        recent_won[r0["skey"]] = r0.get("won")    # 최근 네 보고서 — 품은 이름 · 닮은 이름 5% 규칙은 이 안에서만(DL 'PB공장 증설 투자' 를 6년 전 줄로 지우던 것, 4차 검토)
                    seen_d[_dkey(r0["key"])] = r0.get("won")
                    for k_ in r0.get("alts") or []:
                        seen_alt[k_] = r0.get("won")
            for r in F["capex"]["rows"]:
                if r["skey"] in A or _capex_generic(r["key"]) or r.get("gen"):
                    continue                 # 일반어 이름(자산 형태 · 효과 · 갈래 · 지역)은 어느 투자인지 모른다 — 새 투자로 올리지 않는다(현대제철 · 효성, 검증)
                alts = set(r.get("alts") or [])
                if (alts and (any(k0 in alts and _won_close(r["won"], w) for w, k0, _ in gone)
                              or any(s0 in alts and _won_close(r["won"], w0) for s0, w0 in seen_won.items()))) \
                        or (r["skey"] in seen_alt and _won_close(r["won"], seen_alt[r["skey"]])):
                    continue                 # 이름 칸 고르기만 바뀐 같은 행 — 짝 · 앞선 보고서 행의 이름이 이 행의 다른 칸에, 또는 이 행의 이름이 앞선 행의 다른 칸에
                    #                          그대로 있다(동국홀딩스 2014-06 '유니온스틸' / '차이나' 행의 '개체보완등' · 한국가스공사 계획 '순천지사 사옥 이전', 3차 검증)
                if r["won"] and any((s0 in r["skey"] or r["skey"] in s0 or difflib.SequenceMatcher(None, s0, r["skey"]).ratio() >= 0.6)
                                    and w0 and abs(w0 - r["won"]) <= 0.05 * r["won"]
                                    for s0, w0 in list(recent_won.items()) + [(k0, w) for w, k0, _ in gone] if s0):
                    continue                 # 이름 한쪽이 다른 쪽을 품거나 반 넘게 닮고 금액이 5% 안 — 정산된 같은 투자('신사옥 건설' 3,790억 → 칸이 끊겨
                    #                          '건설' 3,645억, 한전기술 2015-09, 3차 검증)
                dk = _dkey(r["key"])
                if any(_near_name(dk, s0, 2) and dk[:2] == s0[:2] and _won_close(r["won"], w0) for s0, w0 in seen_d.items()) or \
                        any(_near_name(dk, _dkey(k1), 3) and dk[:2] == _dkey(k1)[:2] and _won_close(r["won"], w) for w, _, k1 in gone):
                    continue                 # 앞서 본 이름과 글자 둘 · 짝에서 빠진 이름과 글자 셋 안쪽만 다르고(숫자도 글자 — '포항 2고로' ≠ '광양 5고로' · 앞 두 글자는
                    #                          같아야 — 지명만 다른 '대구…' ≠ '내포…', 3차 검증) 금액이 두 배 안 — '공장증축' → '공장증축 등' ·
                    #                          '신기종 치구 등' → '신기종 형치구 등'(HD건설기계, 검증). '…아울렛 대전점' 뒤 '…아울렛 남양주점'(현대백화점) · '군산공장증축' 뒤의 훨씬 큰 '공장증축' 은 새 투자
                if r["won"] and any(abs(w - r["won"]) <= 0.005 * r["won"] and (_sig(r.get("raw")) >= 3 or _capex_generic(k1) or
                                                                              difflib.SequenceMatcher(None, k0, r["skey"]).ratio() >= 0.4)
                                    for w, k0, k1 in gone):
                    continue                 # 짝에서 빠진 같은 금액 줄 — 이름만 바뀐 같은 투자('특수강투자' → '특수강공장 건설', 현대제철 2014-03).
                    #                          유효숫자 둘 이하('36' 백만원)는 이름도 닮거나 짝 이름이 일반어여야('안전환경 개선' 으로 읽혔던 줄, HD건설기계 2021-06) —
                    #                          소액 줄이 수십 개인 표의 우연한 같은 금액(JW홀딩스, 검증)
                g, p_rev, p_op = grade_size(r["won"], basis) if r["won"] else ("보통", None, None)
                detail = "총투자액 %s" % fmt_won(r["won"]) if r["won"] else "금액 미상"
                if p_rev is not None:
                    detail += " (매출 %.1f%%)" % p_rev
                add(_item("capex", "row", g, "투자 새로 적힘 · %s" % r["key"], detail, after=r["won"], hi=r["key"], extra={"p_rev": p_rev, "p_op": p_op}), j, "직전", "capex")
    # 계열회사 수
    if "affil" in F:
        j = _partner(reps, i, "affil", "stock")
        if j is not None:
            a, b = reps[j]["facts"]["affil"]["v"], F["affil"]["v"]
            d = b - a
            p = abs(d) / a * 100 if a else 100.0          # 기업집단 전체의 수라 큰 그룹(SK 800곳)은 몇 곳 움직임이 흔하다 — 개수와 % 를 함께 본다
            g = ("중요" if abs(d) >= TH["affil"][1] and p >= TH["affil_pct"][1] else
                 "보통" if abs(d) >= TH["affil"][0] and p >= TH["affil_pct"][0] else None)
            if g:
                add(_item("affil", "num", g, "계열회사 수", "%d → %d (%+d)" % (a, b, d), before=a, after=b, delta=d, unit="개", hi=F["affil"]["raw"]), j, "직전", "affil")
    # 정관 사업목적 — 추가(앞선 어느 보고서에도 없던 줄) · 삭제 · 영위 시작
    if "purpose" in F:
        j = _partner(reps, i, "purpose", "stock")
        if j is not None:
            A = {r["key"]: r for r in reps[j]["facts"]["purpose"]["rows"]}
            B = {r["key"]: r for r in F["purpose"]["rows"]}
            ever = _seen(reps, i, "purpose", "key")
            for k, r in B.items():
                if k not in ever:
                    add(_item("purpose", "row", "보통", "사업목적 추가", r["text"][:120], after=r["text"][:120], hi=r["text"][:40]), j, "직전", "purpose")
                elif k in A and A[k]["status"] and r["status"] and A[k]["status"] != r["status"] and r["status"].startswith("영위") and not r["status"].startswith("영위예정"):
                    # k in A — 앞선 보고서엔 있었지만 짝(직전)엔 없던 줄에서 KeyError 로 그 보고서 변화 전체가 '읽기 실패' 가 되던 것(필에너지 2024-03 등 41곳 72건, 리뷰)
                    add(_item("purpose", "row", "보통", "사업목적 영위 시작", r["text"][:120], before=A[k]["status"], after=r["status"], hi=r["text"][:40]), j, "직전", "purpose")
            for k, r in A.items():
                if k not in B:
                    add(_item("purpose", "row", "작음", "사업목적 삭제", r["text"][:120], before=r["text"][:120]), j, "직전", "purpose")
    # 정관 변경 — 새 날짜 줄(앞선 어느 보고서에도 없던 날짜)
    if "charter" in F:
        j = _partner(reps, i, "charter", "stock")
        if j is not None:
            A = _seen(reps, i, "charter", "date")
            for r in F["charter"]["rows"]:
                if r["date"] not in A:
                    add(_item("charter", "row", "작음", "정관 변경 %s" % r["date"], r["text"][:160], after=r["date"], hi=r["date"]), j, "직전", "charter")
    # 제재 — 새 줄(앞선 어느 보고서에도 없던 줄만). 금액을 알면 크기로, 모르면 과징금 · 고발 · 영업정지 같은 말이 있을 때만 보통, 아니면 작음
    if "sanction" in F:
        j = _partner(reps, i, "sanction", "stock")
        if j is not None:
            A = _seen(reps, i, "sanction", "key")
            for r in F["sanction"]["rows"]:
                if r["key"] in A:
                    continue
                if r["won"]:
                    g, p_rev, p_op = grade_size(r["won"], basis)
                    if g == "작음" and r.get("heavy"):
                        g = "보통"                         # 고발 · 영업정지 · 자격 제한은 금액이 작아도(공정위 과징금 67억 + 법인고발, HD 2025-01)
                else:
                    g, p_rev, p_op = ("보통" if r.get("heavy") else "작음"), None, None
                detail = " · ".join(x for x in (r["what"], r["amount"]) if x) or r["org"]
                add(_item("sanction", "row", g, "제재 %s %s" % (r["date"], r["org"]), detail, after=r["won"], hi=r["org"], extra={"p_rev": p_rev, "p_op": p_op}), j, "직전", "sanction")
    # 수주잔고 — 수주.py 와 같은 값. 같은 방식(표·합계 · 표·단일행 · 표·행합산 · 문장)으로 읽은 시점순 직전 보고서와만 견준다 — 방식이 바뀌면
    # 범위가 다르다(현대로템 문장 18.8조 · 표 11.3조). 한 번에 5배 넘게 뛰거나 1/5 밑이면 읽기 착오로 보고 안 견준다(수주.trend 의 jumps 와 같은 잣대)
    if "order" in F and (F["order"].get("total") or {}).get("v"):
        B = F["order"]["total"]
        j = None
        for jj in range(i - 1, -1, -1):
            if months_between(reps[jj]["stamp"], cur["stamp"]) > MAX_GAP:
                break
            if ((((reps[jj].get("facts") or {}).get("order") or {}).get("total")) or {}).get("v"):
                j = jj
                break
        if j is not None:
            A = reps[j]["facts"]["order"]["total"]
            ok = (A.get("method") or "") == (B.get("method") or "") and (B.get("method") == "문장" or (A.get("verified") and B.get("verified")))
            # 표 값은 양쪽 다 검산(총액 − 납품 = 잔고)이 맞을 때만 — 검산 안 된 값(삼성중공업 2025-03 17.6조)과 견주면 거짓 +47%
            if ok and A["v"] > 0 and 0.2 <= B["v"] / A["v"] <= 5:
                it = _cmp_num("order", "수주잔고", A["v"], B["v"], TH["backlog"], "", B.get("hi"), fmt=fmt_won)
                rev = (basis or {}).get("rev")
                if it and rev:
                    p_rev = abs(B["v"] - A["v"]) / rev * 100
                    g2 = "중요" if p_rev >= TH["backlog_rev"][1] else "보통" if p_rev >= TH["backlog_rev"][0] else None
                    it["grade"] = min(it["grade"], g2, key=lambda g: GRADES.index(g)) if g2 else None
                    if it["grade"]:
                        it["detail"] += " · 변화폭 TTM 매출의 %.1f%% · 잔고 = 매출의 %.1f배" % (p_rev, B["v"] / rev)
                        it["p_rev"] = round(p_rev, 1)
                if it and it["grade"]:
                    add(it, j, "직전", "order")
    # 새 수주 계약 — 앞선 어느 보고서에도 없던 계약 줄(계약 목록이 있던 비교 짝이 있을 때만). 계약일이 비교 짝 시점 6개월(DEAL_BACK) 전보다
    # 이르면 목록에 늦게 실린 옛 계약이다. 같은 금액(±0.5%) 줄이 짝에 있었고 지금은 없으면 이름(또는 계약일)만 바뀐 것 — 새 계약이 아니다
    if "order" in F and F["order"].get("deals"):
        j = None
        for jj in range(i - 1, -1, -1):
            if months_between(reps[jj]["stamp"], cur["stamp"]) > MAX_GAP:
                break
            if ((reps[jj].get("facts") or {}).get("order") or {}).get("deals"):
                j = jj
                break
        if j is not None:
            deals = F["order"]["deals"]
            now_keys = {d["key"] for d in deals}
            ever, ever_nv, ever_dv = set(), [], []
            for jj in range(0, i):
                for d in (((reps[jj].get("facts") or {}).get("order") or {}).get("deals") or []):
                    ever.add(d["key"])
                    if d["key"] in now_keys:
                        continue                        # 지금도 실린 옛 계약은 이름 · 날짜가 바뀐 짝이 될 수 없다(와이씨 'Memory Tester' 새 계약이 옛 같은 이름 줄에 가려지던 것, 리뷰)
                    ever_nv.append((_dkey(d["name"]), d.get("amt") or d.get("bal"), (d.get("date") or "")[:7]))
                    if d.get("date"):
                        ever_dv.append((d["date"][:7], d.get("amt") or d.get("bal")))
            P = reps[j]["facts"]["order"]
            gone = [d.get("amt") or d.get("bal") for d in P["deals"] if d["key"] not in now_keys]
            p_names = {_dkey(d["name"]) for d in P["deals"]}
            p_cells = set(P.get("cellh") or [])
            floor = _month_add(reps[j]["stamp"], -DEAL_BACK)
            new = []
            for d in deals:
                v = d.get("amt") or d.get("bal")
                if d["key"] in ever or (d.get("date") and (d["date"][:7] < floor if len(d["date"]) >= 7 else d["date"] < floor[:4])):
                    continue                    # 해만 적힌 날짜('2016')는 해끼리 — '2016' < '2016-03' 으로 올해 계약이 늘 걸러지던 것(5차 검토)
                same = lambda g_, tol=0.005: bool(g_ and v and abs(g_ - v) <= tol * abs(v))
                nk = _dkey(d["name"])
                dm = (d.get("date") or "")[:7]
                # 같은 이름: 계약일이 둘 다 있으면 석 달 안일 때만 같은 계약(와이씨 'Memory Tester' 2023-11 → 새 2024-07 은 다른 계약, 리뷰),
                # 한쪽이 없으면 여덟 자 넘는 고유한 이름이거나 금액 10% 안
                same_name = lambda n_, g_, m_: n_ == nk and (abs(months_between(m_, dm)) <= 3 if (m_ and dm) else (len(nk) >= 8 or same(g_, 0.1)))
                if any(same(g_) for g_ in gone) or any(same_name(n_, g_, m_) for n_, g_, m_ in ever_nv) \
                        or (d.get("date") and any(m_ == d["date"][:7] and same(g_, 0.1) for m_, g_ in ever_dv)):
                    # 같은 계약월 · 금액 10% 안이 전에 있었으면 이름만 바꿔 적은 같은 계약(대우건설 '투르크메니스탄 MINERAL FERTILIZER' → 'TURKMENISTAN …')
                    continue                            # 이름 · 계약일만 바뀐 줄 — 같은 금액이 짝에서 사라졌거나, 같은 이름(여덟 자 넘는 고유한 이름, 짧으면 금액도 10% 안)이 전에 있었다
                    #                                     (현대로템 플랜트D 계약일 2017-11-07 → 2017-12-21 · 철도AK 1,261억 → 1,297억 · 대우건설 도안푸르지오디아델1단지 1,744억 → 2,696억)
                if nk not in p_names and _cell_hash(d["name"]) in p_cells:
                    continue                            # 짝 보고서 수주 블록에 이 이름 칸이 있었는데 계약 줄로 못 읽은 것 — 새 계약이 아니라 파서가 놓친 줄(한국전력 2025-12 체코 두코바니)
                new.append(d)
            if sum(1 for d in new if not d.get("date")) > max(8, 0.5 * len(deals)):
                new = [d for d in new if d.get("date")]           # 날짜 없는 새 줄이 너무 많다 — 목록 꼴이 바뀐 것(거짓 새 계약보다 빈 칸)
            rev = (basis or {}).get("rev")
            graded = []
            for d in new:
                v = d.get("amt") or d.get("bal")
                p_rev = v / rev * 100 if (v and rev and d.get("won")) else None
                g = "보통" if p_rev is None else ("중요" if p_rev >= TH["deal"][1] else "보통" if p_rev >= TH["deal"][0] else "작음")
                graded.append((g, p_rev, d))
            graded.sort(key=lambda x: ({"중요": 0, "보통": 1, "작음": 2}[x[0]], -(x[1] or 0), -abs(x[2].get("amt") or x[2].get("bal") or 0)))
            small = []
            for n, (g, p_rev, d) in enumerate(graded):
                if g == "작음" or n >= DEAL_MAX:
                    small.append(d)
                    continue
                v = d.get("amt") or d.get("bal")
                money = fmt_won(v) if d.get("won") else ("{:,.0f}{}".format(v, d.get("cur") or "") if v else "금액 미상")
                detail = " · ".join([x for x in (d.get("date"), d.get("party")) if x] + ["금액 " + money])
                if p_rev is not None:
                    detail += " · TTM 매출의 %.1f%%" % p_rev
                it = _item("order", "row", g, "새 수주 계약 · %s" % d["name"][:40], detail, after=v, hi=d["name"][:40], extra={"p_rev": p_rev})
                it["sec"] = d.get("sec") or FACTS["order"]["sec"]
                add(it, j, "직전", "order")
            if small:
                tot = sum((d.get("amt") or d.get("bal") or 0) for d in small if d.get("won"))
                names = ", ".join(d["name"][:20] for d in small[:4]) + (" 외 %d건" % (len(small) - 4) if len(small) > 4 else "")
                it = _item("order", "row", "작음", "새 수주 계약 %d건(작은 것)" % len(small), names + (" · 합 %s" % fmt_won(tot) if tot else ""),
                           after=tot or None, hi=small[0]["name"][:40])
                it["sec"] = small[0].get("sec") or FACTS["order"]["sec"]
                add(it, j, "직전", "order")
    # 원재료 — 새 매입처(앞선 어느 보고서의 매입처 글에도 없던 이름 · 짝도 매입처 열이 있을 때) · 새 품목(앞선 어느 보고서에도 없던 품목)
    if "mat" in F:
        B = F["mat"]
        j = _partner(reps, i, "mat", "stock")
        if j is not None:
            A = reps[j]["facts"]["mat"]
            if B.get("has_sup") and A.get("has_sup"):
                prior = [x for jj in range(0, i) for x in ((((reps[jj].get("facts") or {}).get("mat")) or {}).get("rows") or [])]
                blob = "|".join(corp_key(x.get("sup_raw") or "") for x in prior)
                old_keys = {_sup_key(s) for x in prior for s in x.get("sup") or []}
                seen_items = {x["ikey"] for x in prior}
                with_sup = [r for r in B["rows"] if r["sup"] and r["ikey"] in seen_items]   # 새 품목의 매입처는 '새 원재료 품목' 줄에 적힌다
                all_new = [r for r in with_sup if all(len(_sup_key(s)) >= 2 and _sup_key(s) not in blob and not _near_any(_sup_key(s), old_keys) for s in r["sup"])]
                if len(all_new) >= 3 and len(all_new) == len(with_sup):
                    with_sup = []                                  # 모든 줄의 매입처가 통째로 새것 — 표 꼴(매입처 칸 읽기)이 바뀐 해. 거짓 새 매입처보다 빈 칸
                for r in with_sup:
                    # 괄호 속 덧말('(특수관계인)' · '(신한솔루션)')은 떼고 견준다 — 현대비앤지스틸(특수관계인) 은 새 이름이 아니다(현대로템 2021-06).
                    # 한두 글자 오타('티씨머티얼즈' · 'NEXANS SCHWEIZ AE')도 새 이름이 아니다(HD 2023 · 2024) — 앞선 이름과 80% 넘게 같으면 뺀다
                    newn = [s for s in r["sup"] if len(_sup_key(s)) >= 2 and _sup_key(s) not in blob and not _near_any(_sup_key(s), old_keys)]
                    if not newn:
                        continue
                    pa = next((x for x in A["rows"] if x["key"] == r["key"]), None) or next((x for x in A["rows"] if x["ikey"] == r["ikey"]), None)
                    # 보통은 그 품목 비율이 sup_big 이상이고 새 이름이 맨 앞(주 매입처)에 적혔을 때만 — 분기마다 뒷자리 이름이 바뀌는 것은 작음
                    g = "보통" if ((r.get("pct") or 0) >= TH["sup_big"][0] and r["sup"] and r["sup"][0] in newn) else "작음"
                    detail = ", ".join(newn[:5]) + (" 외 %d곳" % (len(newn) - 5) if len(newn) > 5 else "")
                    if r.get("pct") is not None:
                        detail += " · 품목 비율 %.1f%%" % r["pct"]
                    if pa and pa.get("sup"):
                        detail += " · 직전: " + ", ".join(pa["sup"][:4])
                    add(_item("mat", "row", g, "새 매입처 · %s" % r["item"][:30], detail, after=", ".join(newn[:5]),
                              hi=re.split(r"[,(]", newn[0])[0][:20] or newn[0][:20]), j, "직전", "mat")
            ever = _seen(reps, i, "mat", "ikey")
            b_keys = {x["ikey"] for x in B["rows"]}
            gone = [x for x in A["rows"] if x["ikey"] not in b_keys]
            # 새 품목은 비율 열이 양쪽에 다 있을 때만 — 비율 없는 표(한화에어로스페이스)는 품목 칸이 여러 제품을 이어 붙인 글이라 보고서마다 바뀐다
            fresh = [r for r in (B["rows"] if (B.get("has_pct") and A.get("has_pct")) else []) if r["ikey"] not in ever and not re.match(r"^기타", r["ikey"])]
            if len(fresh) >= 3 and len(fresh) >= 0.6 * len(B["rows"]):
                fresh = []                                         # 품목이 거의 다 새것 — 표 꼴이 바뀐 해(HD 2021-06 전장 · 철의장 · 강판 · 케이블). 거짓 새 품목보다 빈 칸
            cand = [r for r in fresh if not (r.get("pct") is not None and any(x.get("pct") is not None and x["seg"] == r["seg"] and abs(x["pct"] - r["pct"]) <= 3
                                                                              for x in gone))]   # 같은 사업부문에서 빠진 품목과 비율이 3%p 안 — 이름만 바뀐 품목
            cand = [r for r in cand if not any(len(x["ikey"]) >= 3 and (x["ikey"] in r["ikey"] or r["ikey"] in x["ikey"]) for x in gone)]
            #       빠진 품목 이름을 품거나 그 안에 든 이름 — 칸이 두 줄로 끊겨 반쪽만 읽힌 같은 품목('형강프로펠러내외장' ↔ '강재파일메인엔진형강프로펠러내외장',
            #       삼성중공업 2022-06, 4차 검증)
            for r in cand:
                g = "보통" if (r.get("pct") or 0) >= TH["mat_new"][0] else "작음"
                bits = []
                if r.get("pct") is not None:
                    bits.append("비율 %.1f%%" % r["pct"])
                if r.get("amt") and B.get("won"):
                    bits.append("매입액 " + fmt_won(r["amt"]))
                if r.get("sup"):
                    bits.append("매입처 " + ", ".join(r["sup"][:3]))
                add(_item("mat", "row", g, "새 원재료 품목 · %s" % r["item"][:30], " · ".join(bits) or r["item"], after=r["item"], hi=r["item"][:30]),
                    j, "직전", "mat")
        # 원재료 품목 비율 — 같은 종류 · 전년 동기(누적 기간이 같아야 비율이 견줄 만하다). 기타 줄은 뺀다
        jf = _partner(reps, i, "mat", "flow")
        if jf is not None and B.get("has_pct"):
            A = reps[jf]["facts"]["mat"]
            pa_ = [x["pct"] for x in A["rows"] if x.get("pct") is not None]
            pb_ = [x["pct"] for x in B["rows"] if x.get("pct") is not None]
            sa, sb = sum(pa_), sum(pb_)
            if (min(len(pa_), len(pb_)) >= 3 and min(len(pa_), len(pb_)) >= 0.6 * max(len(pa_), len(pb_))
                    and sa > 0 and sb > 0 and max(sa, sb) > 105 and max(sa, sb) / min(sa, sb) > (1.3 if min(sa, sb) <= 105 else MAT_PCT_BASIS)):
                A = {"rows": []}            # 줄 수는 비슷한데 비율 합이 크게 다르고 한쪽 합이 100% 를 넘는다 — 비율의 분모(회사 전체 ↔ 부문 안)가 바뀐 해(LG생활건강 2018-12 모든 품목 ×3).
                #                             두 합이 다 100 아래면 위 몇 품목만 읽은 표의 진짜 구성 변화다(디아이 SOCKET 24.2% → 5.2%, 3차 검증).
                #                             한쪽만 105% 를 넘고 1.3 배 넘게 다르면 회사마다 100% 인 표 ↔ 전체 대비 표(HD건설기계 300 → 100, 4차 검증).
                #                             반올림 · 덜 맞은 합(대웅제약 109 ↔ 101 · 코미팜 109.8 ↔ 93.7)은 견준다(5차 검토)
                #                             한쪽 표를 덜 읽어 합이 준 것('51.0' / '%' 로 끊긴 칸, 세방전지 2025-03)은 견준다(검증)
            amap = {x["key"]: x for x in A["rows"]}
            aik = {}
            for x in A["rows"]:
                aik.setdefault(x["ikey"], []).append(x)
            bad = _pct_swapped(A["rows"]) | _pct_swapped(B["rows"])
            for r in B["rows"]:
                if r.get("pct") is None or re.match(r"^기타", r["ikey"]):
                    continue
                a = amap.get(r["key"])
                if a is None and len(aik.get(r["ikey"], [])) == 1 and sum(1 for x in B["rows"] if x["ikey"] == r["ikey"]) == 1:
                    a = aik[r["ikey"]][0]                           # 사업부문 이름만 바뀐 줄 — 품목이 한 줄씩이면 품목으로 짝짓는다
                if not a or a.get("pct") is None or id(a) in bad or id(r) in bad:
                    continue                        # 적힌 비율이 매입액 몫과 어긋난 줄 — 두 줄의 비율 칸이 뒤바뀐 보고서(삼영 2012-06 PE 7.93 · PVC 15.42, 4차 검증)
                if ((BAD_SEG.search(r.get("seg") or "") or BAD_SEG.search(a.get("seg") or ""))
                        and (len(aik.get(r["ikey"], [])) > 1 or sum(1 for x in B["rows"] if x["ikey"] == r["ikey"]) > 1)):
                    continue                        # 부문 칸이 매입유형('원재료') · 품목 토막이고 같은 품목 이름이 여러 부문에 — 다른 부문 줄끼리 짝지을 수 있다(LG생활건강 2021-03, 검증)
                add(_cmp_num("mat", "원재료 비율 · %s" % r["item"][:30], a["pct"], r["pct"], TH["mat_pct"], "%", r.get("raw"), pp=True),
                    jf, "전년 동기", "mat")
    # 경영상의 주요계약 — 새 계약 · 해지 · 받은 계약금 · 개발 단계(주요계약.changes)
    if "contract" in F:
        try:                      # 계약 표 꼴 추정이 깨져도 이 보고서의 다른 변화까지 '읽기 실패' 로 잃지 않게(사업목적 KeyError 교훈)
            got = _con().changes(reps, i, basis)
        except Exception:
            got = []
        for it, j, how in got:
            add(it, j, how, "contract")
    # 회사가 적은 변동(글)
    if "txt" in F:
        for key, sec, rx, name, g_new in TXT_HEADS:
            if key not in F["txt"]:
                continue
            j = None
            for jj in range(i - 1, -1, -1):
                if months_between(reps[jj]["stamp"], cur["stamp"]) > MAX_GAP:
                    break
                if key in ((reps[jj].get("facts") or {}).get("txt") or {}):
                    j = jj
                    break
            if j is None:
                continue
            A, B = reps[j]["facts"]["txt"][key], F["txt"][key]
            it = None
            if A["none"] and not B["none"]:
                it = _item("txt", "txt", g_new, name, B["first"][:200], after=B["first"][:200], hi=B["first"][:80], extra={"sub": key})
            elif not A["none"] and not B["none"]:
                old = set()
                for jj in range(0, i):                                   # 앞선 어느 보고서에든 있던 문장은 새 문장이 아니다
                    t_ = ((reps[jj].get("facts") or {}).get("txt") or {}).get(key)
                    if t_:
                        old.update(t_["skels"])
                new = [(s, r) for s, r in zip(B["skels"], B.get("sents") or []) if s not in old and len(s) >= 20 and not NONE_RE.search(r)]
                if new:
                    sent = new[0][1]
                    it = _item("txt", "txt", ("보통" if key == "ownerchange" else "작음"), name + " · 새 문장", sent[:200], hi=sent[:80], extra={"sub": key})
            if it and key == "ownerchange" and any(x["title"] == "최대주주 변경" for x in out):
                it = None                                   # 표에서 이미 '최대주주 변경' 을 잡았다 — 같은 사건을 두 번 올리지 않는다
            if it:
                it["sec"] = sec
                add(it, j, "직전", "txt")
    order = {"중요": 0, "보통": 1, "작음": 2}
    out.sort(key=lambda x: (order.get(x["grade"], 3), -(abs(x.get("p_rev") or 0)), -(abs(x["delta"]) if isinstance(x.get("delta"), (int, float)) else 0)))
    for n, it in enumerate(out, 1):
        it["id"] = n
    return out


def compare(reps, basis_of=None):
    """시점순 reps → [[변화]] (같은 순서). basis_of(rcept) → {"rev", "op"} 또는 None(크기 등급용)."""
    out = []
    for i in range(len(reps)):
        basis = basis_of(reps[i]["rcept"]) if basis_of else None
        try:
            out.append(changes_of(reps, i, basis))
        except Exception as e:           # 한 보고서가 깨져도 나머지는 낸다
            out.append([{"fact": "err", "cat": "", "kind": "err", "grade": "작음", "title": "읽기 실패", "detail": str(e)[:200], "id": 1}])
    return out


def tracks(reps, n=8):
    """사실 궤적 표 — 최근 n 보고서 × 사실 값. [{key, name, unit, cells:[{rcept, v, raw}]}]"""
    last = reps[-n:]
    rows = []
    def put(key, name, unit, get):
        cells_ = []
        any_ = False
        for r in last:
            v = get(r.get("facts") or {})
            any_ = any_ or v is not None
            cells_.append({"rcept": r["rcept"], "v": v})
        if any_:
            rows.append({"key": key, "name": name, "unit": unit, "cells": cells_})
    put("emp", "직원 수", "명", lambda F: (F.get("emp") or {}).get("v"))
    put("exec", "등기임원 수", "명", lambda F: (F.get("exec") or {}).get("n"))
    put("ceo", "대표이사", "", lambda F: (" · ".join((F.get("exec") or {}).get("ceo") or []) or None) if F.get("exec") else None)
    put("owner_self", "최대주주 본인 지분율", "%", lambda F: (F.get("owner") or {}).get("self"))
    put("owner_total", "최대주주 측 지분율", "%", lambda F: (F.get("owner") or {}).get("total"))
    put("shares", "발행주식총수(보통주)", "주", lambda F: (F.get("shares") or {}).get("v"))
    put("rnd", "연구개발비", "원", lambda F: (F.get("rnd") or {}).get("v"))
    put("rnd_ratio", "연구개발비 ÷ 매출", "%", lambda F: (F.get("rnd") or {}).get("ratio"))
    keys_c, keys_u, names = [], [], {}
    for r in last:
        F = r.get("facts") or {}
        for k, x in (F.get("capa") or {}).items():
            if k not in keys_c:
                keys_c.append(k)
            names["capa|" + k] = (x or {}).get("name") or k          # 뒤 보고서의 이름이 이긴다
        for k, x in (F.get("util") or {}).items():
            if k not in keys_u:
                keys_u.append(k)
            names["util|" + k] = (x or {}).get("name") or k
    for k in keys_u[:4]:
        put("util|" + k, "가동률 · " + names["util|" + k], "%", lambda F, k=k: ((F.get("util") or {}).get(k) or {}).get("v"))
    for k in keys_c[:4]:
        put("capa|" + k, "생산능력 · " + names["capa|" + k], "", lambda F, k=k: ((F.get("capa") or {}).get(k) or {}).get("v"))
    tot_of = lambda F: (F.get("order") or {}).get("total") or {}
    m_last = next((tot_of(r.get("facts") or {}).get("method") for r in reversed(last) if tot_of(r.get("facts") or {}).get("v")), None)
    # 수주잔고는 가장 최근 값과 같은 방식으로 읽은 값만 — 표(진행률적용 목록 11.3조)와 문장(전체 29.6조)을 한 줄에 놓으면 출렁임으로 보인다(현대로템)
    put("order", "수주잔고" + (" · " + m_last if m_last else ""), "원", lambda F: tot_of(F).get("v") if tot_of(F).get("method") == m_last else None)
    put("affil", "계열회사 수", "개", lambda F: (F.get("affil") or {}).get("v"))
    put("purpose", "정관 사업목적 수", "개", lambda F: (F.get("purpose") or {}).get("n"))
    return rows


def rules_hash():
    body = {"th": TH, "size": [SIZE_BIG, SIZE_SMALL], "max_gap": MAX_GAP, "unit_jump": UNIT_JUMP, "ratio_max": RATIO_MAX, "ratio_scale": (0.25, 0.5),
            "modes": {k: v["mode"] for k, v in FACTS.items()},
            "txt": [(h[0], h[4]) for h in TXT_HEADS], "exec": "ceo 중요 · 사내 보통 · 사외/감사/기타비상무 작음",
            "owner": "이름 키가 같거나 한쪽 끝 토막이거나 '외 N인' 꼬리만 다르면 같은 최대주주 · 최대주주 측 99.5% 이상은 안 읽음", "purpose": "추가 보통 · 삭제 작음 · 영위 시작 보통",
            "charter": "작음", "sanction": "금액 크기(무거운 말이면 보통 이상) · 금액 없으면 무거운 말일 때 보통, 아니면 작음", "capex": "금액 크기(없으면 보통) · 이름 = 이름 > 효과 · 갈래 > 자산 형태 · 지역 · '기타' > 되풀이 칸 · 지금 보고서에 함께 적힌 줄은 이름 바뀐 짝 아님 · 앞서 본 이름과 글자 둘(숫자도 글자 · 앞 두 글자 같음) · 짝에서 빠진 이름과 글자 셋 안쪽 차이이고 금액 두 배 안이면 새 투자 아님 · 이름 한쪽이 다른 쪽을 품거나 반 넘게 닮고 금액 5% 안이면 같은 투자 · 이 줄의 다른 이름 칸이 앞선 줄의 이름 · 이름 칸이고 금액 두 배 안이면 같은 투자 · 짝에서 빠진 같은 금액(0.5%) 줄이 있으면 이름 바뀜(유효숫자 둘 이하는 이름 뼈대 40% 닮을 때만) · 일반어 이름은 새 투자로 안 올림",
            "order": "잔고 = 수주.py 값 · 같은 방식 · 표면 양쪽 검산 일치 · 0.2~5배 · 새 계약 = 앞선 보고서에 없던 줄 · 계약일 ≥ 짝 시점 − DEAL_BACK · "
                     "같은 금액 줄이 짝에서 사라졌거나, 지금은 빠진 옛 줄과 같은 이름(계약일 둘 다 있으면 석 달 안, 없으면 8자 이상 또는 금액 10% 안) · "
                     "같은 계약월과 금액 10% 안이면 이름 · 날짜 바뀜 · 짝 수주 블록에 같은 이름 칸이 있었는데 못 읽은 줄은 새 계약 아님 · '외 N개 현장' 묶음 줄 아님 · "
                     "'매출 및 수주상황' 머리가 없으면 수주 머리 아래 표만 · 금액 ÷ TTM 매출(외화 · 기준 없음 = 보통) · "
                     "작은 것 · DEAL_MAX 넘는 것은 한 줄 · 날짜 없는 새 줄이 절반 넘으면 버림 · 보고서 말일 = 기준일 · '…까지' 기간 줄은 계약 아님",
            "mat": "새 매입처 = 앞선 매입처 글(괄호 덧말 뗀 회사 키)에 없고 앞선 이름과 80% 안 닮은 이름 · 품목 비율 sup_big 이상이고 맨 앞 이름이면 보통 · "
                   "모든 줄이 통째로 새것이면 버림 · 새 품목의 매입처는 따로 안 올림 · 새 품목 = 비율 열이 양쪽에 있고 앞선 보고서에 없던 품목(기타 · 유형 값 빼고, "
                   "같은 부문 빠진 품목과 3%p 안이면 이름 바뀜, 60% 넘게 새것이면 버림) · 비율 = 전년 동기 · 키 → 품목 한 줄씩이면 품목 · 단가 단위 표 · "
                   "매입액 없는 표는 원재료 표 아님 · 비율 합이 짝과 MAT_PCT_BASIS 배 넘게 다르고 한쪽 합이 105% 넘으면 비율 안 견줌 · "
                   "부문 칸이 BAD_SEG 이고 같은 품목 이름이 여러 줄이면 그 품목 비율 안 견줌",
            "contract": "새 계약 = 앞선 보고서에 없던 줄(별칭 체결일 · 상대방 · 품목 · 금액 하나라도 겹치면 같은 계약) · 체결일 ≥ 짝 시점 − DEAL_BACK(짝이 '없음'이면 짝 시점 뒤) · "
                        "한 갈래 새 줄이 max(8, 절반) 넘으면 버림 · 금액 ÷ TTM 매출 TH['deal'] · 금액 없으면 기술 수출 보통, 그 밖 작음 · 작은 것 · DEAL_MAX 넘는 것 한 줄 · "
                        "짝에서 빠진 옛 줄과 상대방 · 내용(60%) · 금액(30%)이 같으면 갱신(해당회사까지 같고 내용 80%면 금액 무관) · 체결일 ≤ 보고 시점 + 6개월 · "
                        "짝 줄 = 양쪽에서 하나뿐인 별칭을 가장 많이 나눈 줄 · 해지 = 종료일 '-'/글 → 보고 시점 이전 날짜(짝 줄에 해지 말이 없을 때) 또는 진행단계 · 비고의 해지 말"
                        "(기술 수출 · 도입 보통 이상, 만료 · 그 밖 작음, 한 계약 한 번) · 받은 금액 = 같은 통화로 5%~20배 늘고 총액과 같은 비율(재환산)이 아닐 때 grade_size · "
                        "단계 = 한 단계 넘게 오르면(올림한 옛 순위 + 1 이상) 6 이상 보통 · 아래 작음, 빈 글 · 같은 글은 안 봄",
            "contract_fx": _con().FX_GRADE, "contract_stage": [r for r, _ in _con().STAGE_RANKS], "contract_v": _con().CON_V,
            "deal": [DEAL_BACK, DEAL_MAX], "order_mod": getattr(ORDER_MOD, "VERSION", None), "capa_basis": BASIS_MULT, "mat_pct_basis": MAT_PCT_BASIS}
    return hashlib.sha256(json.dumps(body, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:12]
