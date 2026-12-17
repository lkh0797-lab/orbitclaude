# -*- coding: utf-8 -*-
"""
수출 추적 — 관세청 시군구별 품목별 수출로 회사의 매출 흐름을 공시보다 먼저 읽는다.

1) 거점 — 최근 사업보고서에서 본사 주소와 공장 도시를 뽑아 관세청 시군구 이름에 맞춘다.
   관세청 시군구 통계는 수출 신고서의 '제조장소 우편번호' 기준이다(공공데이터포털 설명). 다만 그 칸에 본사 주소를 적는 회사도 있어
   공장(삼양식품 원주·밀양·익산)으로도, 본사(HD현대일렉트릭 → 경기 성남시)로도 잡힌다. 그래서 후보를 둘 다 두고, 실제로 수출이 찍히는 곳을 데이터로 고른다.
2) 품목 — 보고서의 제품 낱말을 HS 6단위로(HS_DICT). 확신하는 코드만 넣었다.
3) 통로 — (시군구 × HS) 가운데 수출이 찍히는 조합. 전국 품목 통계로 주 수출국과 단가(달러/kg)를 붙인다.
4) 검증 — 과거 분기 매출 증가율과 통관 수출 증가율의 상관, 통관 수출이 매출의 몇 %를 설명하나(근사 환율).
   믿을 만한 회사만 추정에 쓴다.
5) 신호 — 최근 3개월 수출 증가율(전년 같은 달 대비)과 그 직전 3개월, 가속, 아직 공시 안 된 분기의 부분 추정,
   단가 추세. 고성장 유지 · 가속 · 급감 변곡 · 감소 지속.

금액은 시군구 통계 기준 천 달러(expUsdAmt). 환율은 연평균 근사치(USDKRW)로만 '매출 대비 비중'에 쓴다.
"""
import os
import re
import json
import math
import time
import datetime as dt
import statistics as st

import 관세청 as K

BASE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(BASE, ".cache", "수출추적")
SGG_PATH = os.path.join(BASE, ".cache", "관세청", "_시군구이름.json")
VER = 1

SIDO = {"서울특별시": "11", "서울시": "11", "서울": "11", "부산광역시": "26", "부산": "26", "대구광역시": "27", "대구": "27",
        "인천광역시": "28", "인천": "28", "광주광역시": "29", "대전광역시": "30", "대전": "30", "울산광역시": "31", "울산": "31",
        "세종특별자치시": "36", "세종": "36", "경기도": "41", "경기": "41", "강원특별자치도": "51", "강원도": "51", "강원": "51",
        "충청북도": "43", "충북": "43", "충청남도": "44", "충남": "44", "전북특별자치도": "52", "전라북도": "52", "전북": "52",
        "전남광주통합특별시": "12", "전남광주": "12",
        "전라남도": "46", "전남": "46", "경상북도": "47", "경북": "47", "경상남도": "48", "경남": "48",
        "제주특별자치도": "50", "제주도": "50", "제주": "50"}
# 2026-07-01 행정구역 개편 — 관세청 시군구 응답이 그 달 치부터 바뀌었다(관세청 공지, 관세청.py 머리말).
#  · 광주(29) · 전남(46) → 전남광주통합특별시(12): 옛 코드로 물으면 6월 치까지만 온다 — 7월 치부터는 새 코드로 묻는다(_stitch).
#  · 인천(28) 서구 → 서해구 · 검단구, 중구 · 동구 → 제물포구 · 영종구: 코드는 그대로, 7월 치부터 새 이름으로 온다(_place).
# 통로는 옛 이름 그대로 둔다(결과 · 관심 장부 통로 서명이 안 바뀌게) — 새 코드 · 새 이름 줄을 옛 통로에 이어 붙인다.
# 캐시로 확인(2026-12-16): 인천 통로 품목 20개 합 6월 330,363 → 7월 332,529 천 달러, 한 달에는 옛 이름 · 새 이름 가운데 한쪽만 온다.
NEW_FROM = "202607"                                   # 이 달 치부터 새 코드 · 새 이름
SIDO_NEW = {"29": "12", "46": "12"}                   # 옛 시도 코드 → 그 달부터 물을 코드
SIDO_SPLIT = {"12": ("29", "46")}                     # 새 주소의 시도 → 옛 시도(광주는 구, 전남은 시 · 군 — 끝 낱말이 안 겹친다)
SGG_GROUPS = (("인천광역시 서구", "인천광역시 서해구", "인천광역시 검단구"),
              ("인천광역시 중구", "인천광역시 동구", "인천광역시 제물포구", "인천광역시 영종구"))    # 한 묶음 = 같은 땅
SGG_ALIAS = {"28": {"서해구": "서구", "검단구": "서구", "제물포구": "중구", "영종구": "중구"}}   # 새 주소의 구 → 옛 통로 이름
# 연평균 원/달러(근사) — '통관 수출이 매출의 몇 %인가'를 어림할 때만 쓴다
USDKRW = {2021: 1144, 2022: 1292, 2023: 1306, 2024: 1364, 2025: 1420, 2026: 1440}

# 제품 낱말 → HS 6단위. 확신하는 코드만. (낱말 정규식, 이름, [HS6])
HS_DICT = [
    (r"변압기", "변압기", ["850421", "850422", "850423", "850432", "850433", "850434"]),
    (r"차단기|개폐기|가스절연|GIS", "차단기·개폐장치", ["853521", "853529", "853530", "853620"]),
    (r"배전반|수배전반|분전반", "배전반", ["853710", "853720"]),
    (r"전력\s*케이블|초고압\s*케이블|해저\s*케이블|전력선|전선(?!\s*(?:에서|을\s*넘))|권선", "전선·케이블", ["854449", "854460"]),
    (r"광케이블|광섬유", "광케이블", ["854470"]),
    (r"발전기", "발전기", ["850164"]),
    (r"가스\s*터빈", "가스터빈", ["841182", "841181"]),
    (r"보일러", "보일러", ["840211", "840212", "840219"]),
    (r"인버터|정류기|전력변환", "전력변환장치", ["850440"]),
    (r"LNG\s*운반선|컨테이너선|유조선|탱커|벌크선|상선|선박\s*건조|조선", "선박", ["890190", "890120", "890110"]),
    (r"해양\s*플랜트|시추선|FPSO|부유식", "해양설비", ["890520", "890590"]),
    (r"선박\s*엔진|선박용\s*엔진|디젤\s*엔진|힘센\s*엔진|이중연료\s*엔진", "선박엔진", ["840810", "840999"]),
    (r"반도체\s*(?:제조\s*)?장비|본딩\s*장비|증착\s*장비|식각\s*장비|세정\s*장비|TC\s*본더|디스플레이\s*장비", "반도체·디스플레이 장비", ["848620", "848630", "848690"]),
    (r"검사\s*장비|계측\s*장비|프로브\s*카드", "반도체 검사장비", ["903082", "903141"]),
    (r"DRAM|디램|낸드|NAND|메모리\s*반도체", "메모리 반도체", ["854232"]),
    (r"MLCC|적층\s*세라믹", "MLCC", ["853224"]),
    (r"인쇄\s*회로\s*기판|PCB|FC-?BGA|패키지\s*기판", "인쇄회로기판", ["853400"]),
    (r"OLED\s*패널|LCD\s*패널|디스플레이\s*패널", "디스플레이 패널", ["852411", "852412", "852491", "852492"]),
    (r"이차\s*전지|2차\s*전지|리튬\s*이온|배터리\s*셀", "2차전지", ["850760"]),
    (r"양극재|양극\s*활물질", "양극재", ["284190"]),
    (r"동박|전지박", "동박", ["741011"]),
    (r"화장품|스킨\s*케어|기초\s*화장|색조|선크림|마스크\s*팩", "화장품", ["330499", "330420", "330410", "330491"]),
    (r"라면|봉지면|용기면", "라면", ["190230"]),
    (r"과자|스낵|비스킷|초코파이", "과자", ["190590", "190532"]),
    (r"소주|증류주", "소주", ["220890"]),
    (r"맥주", "맥주", ["220300"]),
    (r"커피\s*믹스", "커피믹스", ["210112"]),
    (r"담배|궐련", "담배", ["240220"]),
    (r"사료", "사료", ["230910"]),
    (r"완제\s*의약품|전문\s*의약품|일반\s*의약품|개량\s*신약", "완제의약품", ["300490"]),
    (r"바이오\s*시밀러|항체|바이오\s*의약품", "바이오의약품", ["300215"]),
    (r"백신", "백신", ["300241"]),
    (r"톡신|보툴리눔|보톨리눔", "보툴리눔 톡신", ["300249"]),
    (r"임플란트", "치과 임플란트", ["902129"]),
    (r"엑스레이|X-ray|영상\s*진단|디텍터", "X선 기기", ["902214"]),
    (r"콘택트\s*렌즈|컬러\s*렌즈", "콘택트렌즈", ["900130"]),
    (r"자동차\s*부품|차량\s*부품|변속기|제동장치|조향장치|현가장치", "자동차부품", ["870899", "870840", "870830", "870880", "870894"]),
    (r"타이어", "타이어", ["401110", "401120"]),
    (r"굴착기|굴삭기", "굴착기", ["842952"]),
    (r"지게차", "지게차", ["842720"]),
    (r"산업용\s*로봇|협동\s*로봇", "로봇", ["847950"]),
    (r"공작\s*기계|머시닝\s*센터|CNC\s*선반", "공작기계", ["845811", "845710"]),
    (r"강관|라인\s*파이프|유정관|OCTG", "강관", ["730511", "730519", "730630", "730429"]),
    (r"태양광\s*모듈|태양\s*전지", "태양광 모듈", ["854143"]),
    (r"풍력\s*타워|풍력\s*발전\s*타워", "풍력타워", ["730820"]),
    (r"전차|장갑차|K2|K9|자주포", "전차·자주포", ["871000", "930110"]),
    (r"탄약|포탄", "탄약", ["930690"]),
    (r"항공기\s*부품|기체\s*부품|항공\s*기체", "항공기 부품", ["880730"]),
    (r"엘리베이터|승강기", "엘리베이터", ["842810"]),
    # 2026-12-10 — 1단계에서 빠지던 큰 수출 업종(정유 · 석유화학 · 철강 판재 · 완성차 · 패널사 · 가전). 업종 짝(INDUSTRY_OK)을 좁게 —
    # 원료로 언급하는 하류 화학사 · 시황 문장의 철근/형강 · 부품사의 '완성차'가 끌려오지 않게. PTA · PVC · 철근 · TV · 시스템반도체 · 휴대폰은 뺐다
    # (걸리는 곳이 거의 원료 · 부품 회사거나 이미 A·B 인 장비사의 떠볼 품목을 바꿨다).
    (r"휘발유|경유(?!하|해|지)|등유|항공유|제트유|윤활기유|석유\s*제품", "석유제품", ["271012", "271019"]),
    (r"(?<!폴리)에틸렌(?!\s*글리콜)|(?<!폴리)프로필렌(?!\s*글리콜)|부타디엔", "기초유분", ["290121", "290122", "290124"]),
    (r"파라\s*자일렌|(?<![가-힣])자일렌|(?<![A-Za-z])PX(?![A-Za-z])|(?<![가-힣])벤젠|(?<![가-힣])톨루엔", "방향족",
     ["290220", "290230", "290243", "290244"]),
    (r"폴리에틸렌(?!\s*테레프탈레이트)|폴리프로필렌|[HL]DPE|LLDPE|(?<![A-Za-z])P[EP](?![A-Za-z])", "폴리에틸렌·폴리프로필렌",
     ["390110", "390120", "390140", "390210", "390230"]),
    (r"(?<![A-Za-z])ABS(?![A-Za-z])|폴리스티렌", "ABS 수지", ["390330", "390319"]),
    (r"합성\s*고무|(?<![A-Za-z])(?:S?SBR|BR|EPDM|NBR)(?![A-Za-z])|NB\s*라텍스", "합성고무", ["400219", "400220", "400251", "400270"]),
    (r"열연|열간\s*압연", "열연강판", ["720825", "720826", "720827", "720836", "720837", "720838", "720839", "722530"]),
    (r"후판", "후판", ["720851", "720852", "722540"]),
    (r"냉연|냉간\s*압연|도금\s*강판|아연\s*도금|용융\s*아연|컬러\s*강판|석도\s*강판|주석\s*도금|갈바륨", "냉연·도금 강판",
     ["720916", "720917", "720918", "721049", "721061", "721070", "721012", "722550", "722592"]),
    (r"승용차|(?<![A-Za-z])(?:SUV|RV|MPV)(?![A-Za-z])|레저용\s*차량|완성차|전기차|친환경차|하이브리드\s*차", "완성차",
     ["870322", "870323", "870324", "870332", "870340", "870360", "870380"]),
    (r"(?<![A-Za-z])(?:OLED|LCD)(?![A-Za-z])", "OLED·LCD 패널", ["852411", "852412", "852491", "852492"]),
    (r"냉장고|세탁기|에어컨|건조기|식기\s*세척기", "냉장고·세탁기·에어컨", ["841810", "841821", "845011", "845020", "841510", "841582"]),
]


# 제품 ↔ 업종 — 같은 동네 남의 수출이 우연히 매출과 같이 움직여 끌려오는 것을 막는다(인바디→강관, 현대오토에버→자동차부품,
# 흥아해운→선박, 신세계→화장품). 업종을 모르면(빈 값) 거르지 않는다. 업종 이름은 서버 sector_map 의 industry.
_EL = ["전기장비", "전기제품", "전자장비와기기", "기계", "복합기업", "건설", "에너지장비및서비스"]
_SEMI = ["반도체와반도체장비", "디스플레이장비및부품", "전자장비와기기", "기계", "핸드셋"]
_PH = ["제약", "생물공학", "건강관리장비와용품", "건강관리업체및서비스", "생명과학도구및서비스"]
_FOOD = ["식품", "음료"]
_SHIP = ["조선", "기계", "복합기업", "우주항공과국방"]
_BAT = ["전기장비", "전기제품", "전자장비와기기", "화학", "비철금속", "반도체와반도체장비", "핸드셋", "에너지장비및서비스", "복합기업"]
INDUSTRY_OK = {
    "변압기": _EL, "차단기·개폐장치": _EL, "배전반": _EL, "전력변환장치": _EL + ["반도체와반도체장비", "디스플레이장비및부품"],
    "발전기": _EL + ["조선"], "가스터빈": _EL + ["우주항공과국방", "조선"], "보일러": _EL,
    "전선·케이블": ["전기장비", "전기제품", "전자장비와기기", "통신장비", "비철금속", "복합기업"],
    "광케이블": ["통신장비", "전기장비", "전기제품", "전자장비와기기", "복합기업"],
    "선박": _SHIP, "해양설비": _SHIP, "선박엔진": _SHIP,
    "반도체·디스플레이 장비": _SEMI, "반도체 검사장비": _SEMI, "메모리 반도체": ["반도체와반도체장비", "전자장비와기기", "핸드셋"],
    "MLCC": ["전자장비와기기", "핸드셋", "반도체와반도체장비", "전기제품"],
    "인쇄회로기판": ["전자장비와기기", "반도체와반도체장비", "핸드셋", "디스플레이장비및부품", "비철금속", "복합기업"],
    "디스플레이 패널": ["디스플레이장비및부품", "전자장비와기기", "반도체와반도체장비", "핸드셋"],
    "2차전지": _BAT, "양극재": _BAT, "동박": _BAT,
    "화장품": ["화장품", "가정용기기와용품", "섬유,의류,신발,호화품", "화학", "복합기업"] + _PH,
    "라면": _FOOD, "과자": _FOOD, "소주": _FOOD, "맥주": _FOOD, "커피믹스": _FOOD, "담배": ["담배"], "사료": _FOOD + ["복합기업"],
    "완제의약품": _PH, "바이오의약품": _PH, "백신": _PH, "보툴리눔 톡신": _PH,
    "치과 임플란트": ["건강관리장비와용품", "제약", "건강관리업체및서비스"], "X선 기기": ["건강관리장비와용품", "전자장비와기기", "반도체와반도체장비"],
    "콘택트렌즈": ["건강관리장비와용품"],
    "자동차부품": ["자동차부품", "기계", "전기제품", "전자장비와기기", "복합기업", "철강"], "타이어": ["자동차부품"],
    "굴착기": ["기계", "복합기업"], "지게차": ["기계", "복합기업"], "로봇": ["기계", "전자장비와기기", "반도체와반도체장비", "전기제품"],
    "공작기계": ["기계", "복합기업"], "강관": ["철강", "건축자재", "복합기업", "비철금속"],
    "태양광 모듈": ["전기장비", "전기제품", "반도체와반도체장비", "에너지장비및서비스", "화학", "복합기업"],
    "풍력타워": ["에너지장비및서비스", "기계", "전기장비", "철강"],
    "전차·자주포": ["우주항공과국방", "기계", "복합기업"], "탄약": ["우주항공과국방", "화학", "복합기업", "비철금속"],
    "항공기 부품": ["우주항공과국방", "기계"], "엘리베이터": ["기계", "건설"],
    # 2026-12-10 — 업종 짝을 좁게: 정유는 석유와가스만, 완성차는 자동차만(부품사 '완성차 업체' 문장 제외), 패널사 품목은 디스플레이패널만
    # (장비사의 'OLED 장비' 문장 제외), 가전은 전자제품만. 냉연·도금은 비철금속도(포스코스틸리온 — 업종표가 비철금속).
    "석유제품": ["석유와가스"],
    "기초유분": ["화학", "석유와가스"], "방향족": ["화학", "석유와가스"], "폴리에틸렌·폴리프로필렌": ["화학", "석유와가스"],
    "ABS 수지": ["화학"], "합성고무": ["화학"],
    "열연강판": ["철강"], "후판": ["철강"], "냉연·도금 강판": ["철강", "비철금속"],
    "완성차": ["자동차"], "OLED·LCD 패널": ["디스플레이패널"], "냉장고·세탁기·에어컨": ["전자제품"],
}


def industry_ok(product, industry):
    ok = INDUSTRY_OK.get(product)
    return (not industry) or (not ok) or industry in ok


def _industry_has_items(industry):
    """이 업종에 맞는 품목이 HS 사전에 하나라도 있나(업종을 모르면 있다고 본다)."""
    return (not industry) or any(industry in v for v in INDUSTRY_OK.values())


def _sgg():
    with open(SGG_PATH, "r", encoding="utf-8") as fh:
        return json.load(fh)


def _norm_addr(addr):
    """'경기도 성남시 분당구 …' → ('41', '경기도 성남시'). 관세청 이름표에 없으면 None.
    개편(2026-07) 뒤 새 주소는 옛 통로 이름으로 — '전남광주통합특별시 광산구' → ('29', '광주광역시 광산구'),
    '인천광역시 서해구' → ('28', '인천광역시 서구'). 그 달 뒤 치는 _stitch · _place 가 옛 통로에 이어 붙인다."""
    S = _sgg()
    a = re.sub(r"\s+", " ", addr or "").strip()
    m = re.match(r"([가-힣]+(?:특별시|광역시|특별자치시|특별자치도|도|시)?)\s*([가-힣]+(?:시|군|구))?\s*([가-힣]+구)?", a)
    if not m:
        return None
    k = m.group(1)
    sd = SIDO.get(k) or SIDO.get(k[:4]) or SIDO.get(k[:2])
    for part in (m.group(2), m.group(3)):
        if not part:
            continue
        for s in SIDO_SPLIT.get(sd, (sd,)):
            p = SGG_ALIAS.get(s, {}).get(part, part)
            hit = next((n for n in S.get(s) or [] if n.endswith(" " + p)), None)
            if hit:
                return s, hit
    return None


def _base_names():
    """'원주' → ('51', '강원특별자치도 원주시'). 여러 시도에 같은 이름(중구·동구…)이 있으면 넣지 않는다."""
    S = _sgg()
    cnt, out = {}, {}
    for sd, names in S.items():
        for n in names:
            last = n.split(" ")[-1]
            base = re.sub(r"(시|군|구)$", "", last)
            for k in {last, base} if len(base) >= 2 else {last}:
                cnt[k] = cnt.get(k, 0) + 1
                out[k] = (sd, n)
    return {k: v for k, v in out.items() if cnt[k] == 1 and k not in ("중", "동", "서", "남", "북")}


ADDR_RX = re.compile(r"((?:서울|부산|대구|인천|광주|대전|울산|세종|경기|강원|충청북|충청남|충북|충남|전라북|전라남|전북|전남|경상북|경상남|경북|경남|제주)"
                     r"[가-힣]*(?:특별시|광역시|특별자치시|특별자치도|도|시)?\s+[가-힣]+(?:시|군|구)(?:\s+[가-힣]+구)?)")
PLANT_RX = re.compile(r"공장|사업장|생산\s*(?:기지|라인|거점|시설)|제조\s*(?:시설|공장)|캠퍼스|조선소|야드")
EXPORT_SHARE_RX = [
    re.compile(r"수출\s*비중(?:은|이|은\s*약|이\s*약)?\s*([\d.]+)\s*%"),
    re.compile(r"(?:해외|수출)\s*(?:매출|판매)\s*(?:비중|비율)(?:은|이)?\s*(?:약\s*)?([\d.]+)\s*%"),
    re.compile(r"매출(?:액)?\s*(?:중|의)\s*(?:약\s*)?([\d.]+)\s*%\s*(?:가|를|이)?\s*(?:해외|수출)"),
]
COUNTRY = ["미국", "중국", "일본", "베트남", "인도", "유럽", "독일", "영국", "프랑스", "중동", "사우디", "아랍에미리트", "UAE",
           "멕시코", "캐나다", "호주", "대만", "동남아", "인도네시아", "태국", "브라질", "튀르키예", "폴란드", "러시아"]


def profile(S, c):
    """보고서 한 곳의 수출 프로필 — 본사 · 공장 후보 · 품목(HS) · 수출 비중 · 언급 국가."""
    reps = [r for r in c["reports"] if r["label"] == "사업보고서" and not r["tag"]] or [r for r in c["reports"] if not r["tag"]]
    if not reps:
        return None
    r = reps[-1]
    txt = {}
    for norm in ("회사의 개요", "사업의 내용"):
        sec = next((s for s in r["sections"] if s["norm"] == norm), None)
        txt[norm] = S.read_section(c, r, sec["file"]) if sec else ""
    over, biz = txt["회사의 개요"], txt["사업의 내용"]
    out = {"code": c["code"], "name": c["name"], "report": r["stamp"] + " " + r["label"], "rcept": r["rcept"],
           "hq": None, "plants": [], "products": [], "export_share": None, "countries": []}
    m = re.search(r"(?:본사의\s*주소|본점의\s*소재지|본점\s*소재지)[^가-힣]{0,40}(?:주\s*소\s*[|:]?\s*)?", over)
    if m:
        am = ADDR_RX.search(over[m.end():m.end() + 160])
        if am:
            hq = _norm_addr(am.group(1))
            if hq:
                out["hq"] = {"sido": hq[0], "sgg": hq[1], "text": am.group(1)}
    seen = set()
    # 공장 — 주소 꼴 그대로, 또는 공장·사업장 문장 속 도시 이름
    for am in ADDR_RX.finditer(biz):
        ctx = biz[max(0, am.start() - 80):am.end() + 40]
        if not PLANT_RX.search(ctx):
            continue
        p = _norm_addr(am.group(1))
        if p and p[1] not in seen:
            seen.add(p[1])
            out["plants"].append({"sido": p[0], "sgg": p[1], "how": "주소"})
    base = _base_names()
    for sm in re.finditer(r"[^.|\n]{0,120}(?:공장|사업장|조선소|야드|캠퍼스|생산\s*(?:기지|거점|라인|시설))[^.|\n]{0,80}", biz + "\n" + over):
        sent = sm.group(0)
        for k, (sd, n) in base.items():
            if n in seen or len(k) < 2:
                continue
            if re.search(r"(?<![가-힣])" + re.escape(k) + r"(?:시|군|공장|사업장|\s*공장|\s*사업장|,|\)|\s|·|ㆍ)", sent):
                seen.add(n)
                out["plants"].append({"sido": sd, "sgg": n, "how": "공장 문장"})
    body = biz[:30000]
    for rx, nm, hs in HS_DICT:
        hits = len(re.findall(rx, body))
        if hits:
            out["products"].append({"name": nm, "hs": hs, "hits": hits})
    out["products"].sort(key=lambda p: -p["hits"])
    for rx in EXPORT_SHARE_RX:
        mm = rx.search(biz)
        if mm:
            try:
                v = float(mm.group(1))
                if 0 < v <= 100:
                    out["export_share"] = v
                    break
            except ValueError:
                pass
    cc = [(k, len(re.findall(k, biz))) for k in COUNTRY]
    out["countries"] = [k for k, n in sorted(cc, key=lambda x: -x[1]) if n >= 2][:6]
    return out


# ---------------------------------------------------------------- 깔때기 이유(2026-12-10)
# 탭 맨 위 '이 회사' 칸이 깔때기(수집 → 거점·주력 제품 → 그 주소에서 수출 → A·B)의 어디서 왜 빠졌는지 한두 줄로 적는다.
# 예전 결과엔 1단계(거점·제품)에서 빠진 회사의 흔적이 없고 2단계는 '통로 없음'뿐이었다 — build_all 이 dropped · probe 로 남긴다.
# 그 전 결과는 서버가 같은 함수(screen · probe_cached · channel_why)로 보고서 원문 · 관세청 캐시만 다시 읽어 낸다(네트워크 없음).
TOP_MIN_HITS = 5        # 통로를 떠보는 품목 — 가장 많이 언급된 제품의 4분의 1, 최소 5번(_plan)
PROBE_MIN_KUSD = 300    # 작년 한 해 수출이 이것(천 달러) 이상인 (시군구 × HS)만 통로(_channels_fast)


def _hits(xs):
    return " · ".join("%s %d번" % (x["name"], x["hits"]) for x in xs)


def screen(S, c, industry=""):
    """1단계 거르기 — (프로필, 빠진 이유). 통과하면 이유는 None. build_all 과 서버 회사 칸이 같이 쓴다(문턱 · 문구 한 곳).
    프로필은 보고서 원문만 읽는다(관세청 · 네트워크 없음). 업종이 안 맞는 품목은 프로필에서 뺀다(통로 찾기 전 거름).
    이유 = {stage: 1, kind: no_report · no_product · no_site · no_both, lines: [한두 줄], report, industry, hq, plants, found}."""
    p = profile(S, c)
    if not p:
        return None, {"stage": 1, "kind": "no_report",
                      "lines": ["보고서가 없음 — 수집된 정기보고서가 없어 본사·공장 주소와 주력 제품을 뽑을 수 없다"]}
    raw = list(p["products"])
    p["industry"] = industry
    p["products"] = [x for x in raw if industry_ok(x["name"], industry)]
    strong = [x for x in p["products"] if x["hits"] >= 2]
    site = bool(p["hq"] or p["plants"])
    if site and strong:
        return p, None
    ind = industry or "모름"
    hq = (p["hq"] or {}).get("sgg")
    plants = [x["sgg"] for x in p["plants"] if x["sgg"] != hq]
    site_txt = "거점은 잡힘: " + " · ".join((["본사 " + hq] if hq else []) + (["공장 후보 %d곳" % len(plants)] if plants else []))
    if strong:
        lines = ["거점을 못 잡음 — 보고서에서 본사·공장 주소를 관세청 시군구 이름에 맞추지 못했다",
                 "주력 제품은 잡힘: " + _hits(strong[:3])]
    else:
        if not raw:
            s = "주력 제품을 못 잡음 — 보고서 '사업의 내용'에 HS 사전(%d개 품목) 제품 낱말이 하나도 없다" % len(HS_DICT)
        else:
            unfit = [x for x in raw if not industry_ok(x["name"], industry)]
            s = "주력 제품을 못 잡음 — 사전에 걸린 낱말 " + _hits(raw[:4])
            if len(unfit) == len(raw):
                s += ": 모두 업종(%s) 품목이 아니라 뺐다" % ind
            elif any(x["hits"] >= 2 for x in raw):      # 2번↑ 나온 낱말이 있었는데 모두 업종에 안 맞아 빠졌다
                s += ": 업종(%s)에 안 맞는 품목을 빼면 2번↑ 나온 것이 없다" % ind
            else:
                s += ": 모두 한 번씩만 나와 주력 제품으로 안 본다(2번↑)"
        more = []
        if industry and not _industry_has_items(industry):
            more.append("업종(%s) 제품은 HS 사전(%d개 품목)에 없다" % (ind, len(HS_DICT)))
        more.append(site_txt if site else "거점도 못 잡음 — 본사·공장 주소를 관세청 시군구에 못 맞췄다")
        lines = [s, " · ".join(more)]
    return p, {"stage": 1, "kind": "no_both" if not (site or strong) else "no_site" if strong else "no_product",
               "lines": lines, "report": p["report"], "industry": industry, "hq": hq, "plants": plants[:6], "n_plants": len(plants),
               "found": [{"name": x["name"], "hits": x["hits"], "fit": industry_ok(x["name"], industry)} for x in raw[:6]]}


# ---------------------------------------------------------------- 통관 시계열
def _ym(d):
    return d.strftime("%Y%m")


def _months_back(n):
    t = dt.date.today().replace(day=1)
    y, m = t.year, t.month - n
    while m <= 0:
        y, m = y - 1, m + 12
    return "%04d%02d" % (y, m)


def channels(prof, start=None, end=None, min_kusd=500):
    """(시군구 × HS6) 가운데 이 회사 후보 주소에서 수출이 찍히는 조합과 월별 값(천 달러)."""
    start = start or "202201"
    end = end or _months_back(1)
    cand = {}
    for p in ([prof["hq"]] if prof.get("hq") else []) + prof.get("plants", []):
        cand.setdefault(p["sido"], set()).add(p["sgg"])
    hs_all, seen_h = [], set()
    for p in prof.get("products", [])[:4]:
        for h in p["hs"]:
            if h not in seen_h:
                seen_h.add(h)
                hs_all.append((h, p["name"]))
    out = []
    for sd, sggs in cand.items():
        for h, nm in hs_all:
            try:
                rows = K.시군구품목별(start, end, h, sd)
            except K.관세청오류:
                continue
            for sg in sggs:
                mon = {}
                for x in rows:
                    if x.get("sggNm") == sg:
                        ym = (x.get("priodTitle") or "").replace(".", "")
                        mon[ym] = mon.get(ym, 0) + (x.get("expUsdAmt") or 0)
                tot = sum(mon.values())
                if tot >= min_kusd:
                    out.append({"sido": sd, "sgg": sg, "hs": h, "item": nm, "hsName": next((x.get("korePrlstNm") for x in rows if x.get("hsSgn") == h), ""),
                                "months": dict(sorted(mon.items())), "total": tot})
    out.sort(key=lambda c: -c["total"])
    return out


def national(hs, months=24):
    """전국 품목 통계 — 최근 months 개월 주 수출국(금액 순)과 월별 단가(달러/kg)."""
    end = _months_back(1)
    start = _months_back(months)
    try:
        rows = K.품목국가별(start, end, hs=hs)
    except K.관세청오류:
        return None
    mon, cty = {}, {}
    for x in rows:
        if x.get("statCd") in ("-", None) or x.get("hsCd") == "-":
            continue
        ym = (x.get("year") or "").replace(".", "")
        m = mon.setdefault(ym, [0.0, 0.0])
        m[0] += x.get("expDlr") or 0
        m[1] += x.get("expWgt") or 0
        cty[x.get("statCdCntnKor1")] = cty.get(x.get("statCdCntnKor1"), 0) + (x.get("expDlr") or 0)
    tot = sum(cty.values()) or 1
    return {"hs": hs, "unit": {k: (v[0] / v[1] if v[1] else None) for k, v in sorted(mon.items())},
            "value": {k: v[0] for k, v in sorted(mon.items())},
            "top": [(k, v / tot * 100) for k, v in sorted(cty.items(), key=lambda kv: -kv[1])[:6]]}


# ---------------------------------------------------------------- 검증 · 신호
def _q_of(ym):
    return ym[:4] + "Q%d" % ((int(ym[4:]) - 1) // 3 + 1)


def _corr(a, b):
    p = [(x, y) for x, y in zip(a, b) if x is not None and y is not None]
    if len(p) < 6:
        return None
    xs, ys = zip(*p)
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    num = sum((x - mx) * (y - my) for x, y in p)
    den = math.sqrt(sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys))
    return num / den if den else None


def validate(S, c, mon):
    """분기 매출 YoY vs 통관 수출 YoY 상관, 통관 수출이 매출의 몇 %(근사 환율)."""
    corp = S.corp_code_of(c["code"])
    try:
        pts = S.DRK.series(corp, c["code"], list(range(2021, dt.date.today().year + 1)))
    except Exception:
        pts = []
    rev = {"%dQ%d" % (p["year"], p["q"]): p.get("매출액") for p in pts if p.get("매출액")}
    qx = {}
    for ym, v in mon.items():
        qx[_q_of(ym)] = qx.get(_q_of(ym), 0) + v
    full = {q: v for q, v in qx.items() if sum(1 for ym in mon if _q_of(ym) == q) == 3}

    def yoy(d, q):
        p = "%dQ%s" % (int(q[:4]) - 1, q[5])
        return (d[q] / d[p] - 1) * 100 if (q in d and p in d and d[p] > 0) else None
    qs = sorted(set(rev) & set(full))
    a = [yoy(full, q) for q in qs]
    b = [yoy(rev, q) for q in qs]
    r = _corr(a, b)
    cov = []
    for q in qs[-4:]:
        fx = USDKRW.get(int(q[:4]), 1400)
        if rev.get(q):
            cov.append(full[q] * 1000 * fx / rev[q] * 100)
    return {"corr": r, "n": sum(1 for x, y in zip(a, b) if x is not None and y is not None),
            "coverage": st.median(cov) if cov else None,
            "pairs": [{"q": q, "x": x, "r": y} for q, x, y in zip(qs, a, b)][-12:],
            "last_rev_q": max(rev) if rev else None}


def signals(mon):
    """월별 수출(천 달러) → 최근 3개월·직전 3개월 증가율(전년 같은 달 대비), 가속, 12개월, 상태."""
    ks = sorted(mon)
    if len(ks) < 15:
        return None
    last = ks[-1]

    def shift(ym, n):
        y, m = int(ym[:4]), int(ym[4:]) - n
        while m <= 0:
            y, m = y - 1, m + 12
        return "%04d%02d" % (y, m)

    def win(end, n):
        return [shift(end, i) for i in range(n)]

    def yoy(end, n):
        cur = sum(mon.get(k, 0) for k in win(end, n))
        ly = sum(mon.get(shift(k, 12), 0) for k in win(end, n))
        return (cur / ly - 1) * 100 if ly > 0 else None
    y3, y3p, y12 = yoy(last, 3), yoy(shift(last, 3), 3), yoy(last, 12)
    y1 = yoy(last, 1)
    acc = (y3 - y3p) if (y3 is not None and y3p is not None) else None
    state = "보합"
    if y3 is not None:
        if acc is not None and acc <= -25 and y3 < 5:
            state = "급감 변곡"
        elif acc is not None and acc <= -25:
            state = "꺾임"
        elif y3 >= 20 and (y3p or 0) >= 20:
            state = "고성장 유지"
        elif acc is not None and acc >= 15 and y3 >= 10:
            state = "가속"
        elif y3 <= -10 and (y3p or 0) <= -10:
            state = "감소 지속"
        elif y3 <= -10:
            state = "감소 전환"
    return {"last": last, "y1": y1, "y3": y3, "y3p": y3p, "acc": acc, "y12": y12, "state": state,
            "m3": sum(mon.get(k, 0) for k in win(last, 3))}


# ---------------------------------------------------------------- 분기 맞춤(2026-10-02, 도구/수출추적_검증.py)
# 통관 수출의 쓸모는 '분기보고서보다 먼저 그 분기 매출을 아는 것'. 그래서 창을 공시 분기에 맞춘다 — 예전 '최근 3개월'(6~8월)은
# 이미 공시된 2분기와 아직 안 나온 3분기를 섞었다. 과거 검증(그 시점까지의 기록만으로 통관↔매출 상관 0.3↑ · 덩어리 아님):
# 분기 통관 증가율 ↔ 그 분기 매출 증가율 순위상관 0.37(t 12), 가속 ↔ 매출 가속 0.17(t 6), 90일 주가 0.04(t 1 — 뚜렷하지 않음).
# 덩어리 수출(0인 달이 잦거나 한 달이 12개월의 40%↑)은 상관 0 근처·마이너스 — 상태 판정에서 뺀다.
def _qm(q):
    y, n = int(q[:4]), int(q[5])
    return ["%d%02d" % (y, (n - 1) * 3 + i) for i in (1, 2, 3)]


def _qnext(q, k=1):
    y, n = int(q[:4]), int(q[5]) + k
    while n > 4:
        y, n = y + 1, n - 4
    while n <= 0:
        y, n = y - 1, n + 4
    return "%dQ%d" % (y, n)


def lumpy(mon, last):
    """덩어리 수출 — 최근 12개월 중 0인 달 3번↑ 또는 한 달이 12개월 합의 40%↑."""
    ks = [_ym_shift(last, k) for k in range(12)]
    vs = [mon.get(k) or 0 for k in ks]
    tot = sum(vs)
    return sum(1 for v in vs if v <= 0) >= 3 or (tot > 0 and max(vs) / tot >= 0.4)


def _ym_shift(ym, k):
    y, m = int(ym[:4]), int(ym[4:]) - k
    while m <= 0:
        y, m = y - 1, m + 12
    return "%d%02d" % (y, m)


def aligned(mon, last_rev_q, pairs=None):
    """분기 맞춤 신호. 지금 = 아직 공시 안 된 첫 분기(통관 2개월↑ 나왔으면), 아니면 마지막 공시 분기. 직전 = 그 앞 분기.
    pairs(과거 분기 통관 증가율 x ↔ 매출 증가율 r)로 직선을 맞춰 '지금' 분기 매출 증가율을 추정한다."""
    ks = sorted(k for k, v in mon.items() if v is not None)
    if not ks:
        return None
    last = ks[-1]
    yoy = lambda ms: (lambda a, b: (a / b - 1) * 100 if b and b > 0 else None)(
        sum(mon.get(m) or 0 for m in ms), sum(mon.get(_ym_shift(m, 12)) or 0 for m in ms))
    nq = _qnext(last_rev_q) if last_rev_q else None
    cm = [m for m in _qm(nq) if m <= last] if nq else []
    if nq and len(cm) >= 2:
        cur_q, months, reported = nq, cm, False
    else:
        cur_q = last_rev_q or "%sQ%d" % (last[:4], (int(last[4:]) - 1) // 3 + 1)
        months, reported = [m for m in _qm(cur_q) if m <= last], bool(last_rev_q)
    prev_q = _qnext(cur_q, -1)
    cur, prv = yoy(months), yoy(_qm(prev_q))
    acc = (cur - prv) if cur is not None and prv is not None else None
    lp = lumpy(mon, last)
    est = err = None
    pts = [(max(-80.0, min(300.0, p["x"])), p["r"]) for p in (pairs or []) if p.get("x") is not None and p.get("r") is not None]
    if cur is not None and len(pts) >= 6 and not lp:
        n = len(pts)
        mx, my = sum(x for x, _ in pts) / n, sum(y for _, y in pts) / n
        vx = sum((x - mx) ** 2 for x, _ in pts)
        if vx > 0:
            b = sum((x - mx) * (y - my) for x, y in pts) / vx
            a = my - b * mx
            est = a + b * max(-80.0, min(300.0, cur))
            err = (sum((y - (a + b * x)) ** 2 for x, y in pts) / max(1, n - 2)) ** 0.5
    if lp:
        state = "덩어리 수출"
    elif cur is None or prv is None:
        state = "보합"
    elif acc is not None and acc <= -25:
        state = "급감 변곡" if cur < 5 else "꺾임"
    elif cur >= 20 and prv >= 20:
        state = "고성장 유지"
    elif acc is not None and acc >= 15 and cur >= 10:
        state = "가속"
    elif cur <= -10 and prv <= -10:
        state = "감소 지속"
    elif cur <= -10:
        state = "감소 전환"
    else:
        state = "보합"
    rev = {p["q"]: p.get("r") for p in (pairs or []) if p.get("q")}
    qs = []
    for k in range(7, -1, -1):
        q = _qnext(cur_q, -k)
        ms = months if k == 0 else _qm(q)
        qs.append({"q": q, "x": yoy(ms), "r": rev.get(q), "part": k == 0 and len(months) < 3, "n": len(ms),
                   "now": k == 0 and not reported})
    return {"qs": qs, "cur_q": cur_q, "months": months, "reported": reported, "prev_q": prev_q, "cur": cur, "prev": prv,
            "acc": acc, "lumpy": lp, "est": est, "err": err, "state": state, "last": last}


def unit_trend(nat):
    """전국 단가(달러/kg) 최근 6개월 vs 전년 같은 6개월."""
    if not nat or not nat.get("unit"):
        return None
    ks = sorted(k for k, v in nat["unit"].items() if v)
    if len(ks) < 18:
        return None
    cur = ks[-6:]
    v = nat["value"]
    w = {k: (v[k] / nat["unit"][k]) for k in ks}           # 중량
    c = sum(v[k] for k in cur) / max(1e-9, sum(w[k] for k in cur))
    prev = ["%04d%02d" % (int(k[:4]) - 1, int(k[4:])) for k in cur]
    if not all(p in w for p in prev):
        return None
    p = sum(v[k] for k in prev) / max(1e-9, sum(w[k] for k in prev))
    return (c / p - 1) * 100 if p else None


# ---------------------------------------------------------------- 전체 실행
def _spans():
    """1단계(거르기) 한 해와 2단계(앞뒤) 기간 — 해가 바뀌면 같이 넘어간다.
    지난달이 2026년 8월이면 1단계 2025년, 2단계 2023 · 2024 · 2026.1~8월."""
    end = _months_back(1)
    y = int(end[:4])
    probe = ("%d01" % (y - 1), "%d12" % (y - 1))
    hist = [("%d01" % (y - 3), "%d12" % (y - 3)), ("%d01" % (y - 2), "%d12" % (y - 2)), ("%d01" % y, end)]
    return probe, hist


def _long_spans():
    """차트 팝업용 앞 기간 — 최근 5년 증가율(전년 대비)을 그리려면 6년 전 7월부터 필요. 2026년이면 2020 · 2021 · 2022.
    검증 · 신호 · 통로 순위에는 안 쓴다(그쪽은 _spans 기간 그대로)."""
    y = int(_months_back(1)[:4])
    return [("%d01" % yy, "%d12" % yy) for yy in (y - 6, y - 5, y - 4)]


class 한도초과(RuntimeError):
    pass


def _ym_of(x):
    """응답 줄의 달('2026.07' → '202607'). 합계 줄처럼 달이 아니면 ''."""
    k = (x.get("priodTitle") or "").replace(".", "")
    return k if k.isdigit() else ""


def _ym_add(ym, k):
    """'YYYYMM' 에 k 달을 더한다(빼려면 음수) — 해를 넘어도 맞다(_ym_shift 는 뒤로만)."""
    i = int(ym[:4]) * 12 + int(ym[4:]) - 1 + k
    return "%04d%02d" % (i // 12, i % 12 + 1)


def _place(sg):
    """통로 이름 → 같은 땅으로 보고 함께 더할 응답 이름들(SGG_GROUPS). 묶음이 아니면 그 이름 하나."""
    return next((frozenset(g) for g in SGG_GROUPS if sg in g), frozenset((sg,)))


def _one_per_place(sggs):
    """같은 땅(SGG_GROUPS)의 이름이 둘↑이면 하나만 남긴다(이름 순 첫째) — 한 묶음을 두 통로로 두 번 더하지 않게."""
    out = {}
    for sg in sorted(sggs):
        out.setdefault(_place(sg), sg)
    return set(out.values())


def _old_name(n, olds):
    """새 시도 코드(전남광주통합특별시) 응답의 시군구 이름 → 옛 이름('광주광역시 광산구' · '전라남도 여수시').
    끝 낱말로 맞춘다(띄어쓰기 무시, 긴 것 먼저) — 광주는 구, 전남은 시 · 군이라 겹치지 않는다.
    못 맞추면 그대로 둔다 — 그 통로가 끊기면 _cut 이 '이름 바뀜'으로 잡고 새 이름을 남긴다."""
    if n in olds:
        return n
    t = re.sub(r"\s+", "", n or "")
    hits = [o for o in olds if t.endswith(o.split(" ")[-1])]
    return max(hits, key=lambda o: len(o.split(" ")[-1])) if hits else n


def _stitch(fetch, sd, a, b):
    """(시도 × HS) 응답 줄 a~b. 옛 시도 코드(SIDO_NEW)이고 구간이 NEW_FROM 을 넘으면 옛 코드 줄은 그 전 달만, 새 코드 줄은
    그 달부터 — 새 코드가 그 전 달을 돌려줘도 두 번 더하지 않는다. 새 코드 줄의 시군구 이름은 옛 이름으로(_old_name).
    옛 코드는 예전과 같은 구간(a~b)으로 묻는다(캐시 열쇠가 그대로라 다시 안 부른다). NEW_FROM 뒤만인 구간이면 옛 코드는 안 묻는다.
    fetch(시도, 시작, 끝) → 줄 목록, 또는 None(캐시에 없음) — 한쪽이라도 None 이면 None."""
    new = SIDO_NEW.get(sd)
    if not new or b < NEW_FROM:
        return fetch(sd, a, b)
    out = []
    if a < NEW_FROM:
        old = fetch(sd, a, b)
        if old is None:
            return None
        out += [x for x in old if _ym_of(x) < NEW_FROM]
    rows = fetch(new, max(a, NEW_FROM), b)
    if rows is None:
        return None
    S = _sgg()
    olds = [n for s in SIDO_SPLIT[new] for n in S.get(s) or []]
    out += [dict(x, sggNm=_old_name(x.get("sggNm"), olds)) for x in rows if _ym_of(x) >= NEW_FROM]
    return out


RETRY_WAIT = 3       # 관세청 오류 뒤 한 번 더 묻기 전 쉬는 초(시험은 0)


def _rows(sd, h, a, b):
    def get(s, x, y):
        err = None
        for n in range(2):
            try:
                return K.시군구품목별(x, y, h, s)
            except K.관세청오류 as e:
                # 하루 한도(개발계정 1만 건)를 넘으면 '수출 없음'으로 넘기지 말고 멈춘다 — 다음 날 이어 달린다(응답은 캐시)
                if "LIMITED" in str(e) or "게이트웨이 22" in str(e) or "HTTP 429" in str(e):
                    raise 한도초과(str(e))
                err = e
                if not n and RETRY_WAIT:
                    time.sleep(RETRY_WAIT)
        # 두 번 다 실패 — 묵은 캐시라도 있으면 그것을 쓴다. 빈 응답으로 넘기면 그 달들이 조용히 0 이 된다
        # (2026-12-17 금호석유화학 여수 합성고무 2026-01~06 이 한 번의 오류로 빠져 1~6월 통관이 15% 줄었다).
        old = K.캐시만("시군구품목별", x, y, HsSgn=h, sidoCd=s)
        if old is not None:
            return old
        if s in SIDO_SPLIT:
            return []       # 새 시도 코드(12)가 틀렸거나 아직 없다 — _cut 이 '응답 끊김'으로 잡는다
        raise err           # 옛 코드는 캐시도 없으면 그 회사를 실패로 남긴다(build_all 의 dropped '이번 계산에서 실패')
    return _stitch(get, sd, a, b)


def _plan(prof):
    """통로 떠보기 계획 — ({시도: {시군구}}, 떠볼 품목, [(HS, 품목 이름)]). _channels_fast 와 probe_cached 가 같이 쓴다.
    부수 품목은 뺀다 — 가장 많이 언급된 제품의 4분의 1(최소 5번) 넘게 나온 것만(한미반도체의 '기판' 4번 같은 것).
    같은 땅(SGG_GROUPS — 인천 중구 · 동구 같은 것)은 한 곳으로 센다."""
    cand = {}
    for p in ([prof["hq"]] if prof.get("hq") else []) + prof.get("plants", []):
        cand.setdefault(p["sido"], set()).add(p["sgg"])
    cand = {sd: _one_per_place(v) for sd, v in cand.items()}
    top = max([x["hits"] for x in prof.get("products", [])] or [0])
    prods = [x for x in prof.get("products", []) if x["hits"] >= max(TOP_MIN_HITS, top * 0.25)][:3]
    hs_all, seen = [], set()
    for p in prods:
        for h in p["hs"]:
            if h not in seen:
                seen.add(h)
                hs_all.append((h, p["name"]))
    return cand, prods, hs_all


def _channels_fast(prof, min_kusd=PROBE_MIN_KUSD, log=None):
    """두 단계로 통로를 찾는다 — 작년 한 해(2026년이면 2025년)로 거르고, 남은 조합만 앞 두 해와 올해를 더 부른다.
    log(목록)를 주면 거르기에서 떠본 (시군구 × HS)마다 작년 한 해 값(천 달러)을 적는다 — 통로가 없을 때 '왜'를 남긴다.
    통로 값 = 같은 땅 이름(_place)의 줄 합. 자료 탓에 끊긴 통로엔 'cut'(_cut)을 붙인다 — build_one 이 자르거나 뺀다."""
    cand, _, hs_all = _plan(prof)
    probe, hist = _spans()
    keep = []
    for sd, sggs in cand.items():
        for h, nm in hs_all:
            rows = _rows(sd, h, *probe)
            for sg in sggs:
                names = _place(sg)
                tot = sum(x.get("expUsdAmt") or 0 for x in rows if x.get("sggNm") in names)
                if log is not None:
                    log.append({"sgg": sg, "hs": h, "item": nm, "kusd": tot})
                if tot >= min_kusd:
                    keep.append((sd, sg, h, nm, rows))
    start, end = hist[0][0], hist[-1][1]
    out = []
    for sd, sg, h, nm, rows in keep:
        allrows = list(rows)
        for a, b in hist + _long_spans():
            allrows += _rows(sd, h, a, b)
        names = _place(sg)
        mon = {}
        for x in allrows:
            if x.get("sggNm") in names:
                ym = _ym_of(x)
                if ym:
                    mon[ym] = mon.get(ym, 0) + (x.get("expUsdAmt") or 0)
        cur = {k: v for k, v in mon.items() if k >= start}
        c = {"sido": sd, "sgg": sg, "hs": h, "item": nm,
             "hsName": next((x.get("korePrlstNm") for x in rows if x.get("hsSgn") == h and x.get("korePrlstNm")), ""),
             "months": dict(sorted(cur.items())), "months_long": dict(sorted(mon.items())), "total": sum(cur.values())}
        cut = _cut(allrows, mon, names, end)
        if cut:
            c["cut"] = cut
        out.append(c)
    out.sort(key=lambda c: -c["total"])
    return out


CUT_STEADY = 9      # 끊기기 앞 12개월 가운데 수출이 찍힌 달 — 꾸준히 나가던 통로만 '자료 끊김'으로 본다
CUT_SHARE = 10.0    # 끊긴 통로가 그 앞 12개월 회사 통관의 이만큼(%)↑이면 회사 시계열을 끊긴 달 앞에서 자르고, 밑이면 그 통로만 뺀다


def _cut(allrows, mon, names, end):
    """자료 탓에 끊긴 통로인가 — 가짜 급감을 막는 안전장치(2026-07 개편 때 금호타이어 '3분기 −100%').
    꾸준히 나가다가(끊기기 앞 12개월 중 CUT_STEADY 달↑) 어느 달 M 부터 결과 끝 달(end)까지 두 달↑ 안 찍히는데,
      · 같은 (시도 × HS) 응답이 M 부터 통째로 비었다 → '응답 끊김'(시도 코드가 바뀌었거나 새 코드가 틀렸다)
      · M 이나 그다음 달에 처음 보는 시군구 이름이 나왔다 → '이름 바뀜'(시군구 개편)
    응답이 이어지고 새 이름도 없으면 진짜로 멈춘 것 — 끊김이 아니다(None).
    → {"from": M, "why", "new": 새 이름(≤6), "only": 끊기기 앞 12개월 응답에 이 통로 이름만 있었나}.
    '응답 끊김'에 only 면 이 시도에서 이 품목을 내던 곳이 이 통로뿐이었다 — 진짜로 멈췄을 수도 있다."""
    pos = [k for k, v in mon.items() if (v or 0) > 0]
    if not pos:
        return None
    m = _ym_add(max(pos), 1)
    if m >= end:
        return None
    win = {_ym_add(m, -i) for i in range(1, 13)}
    if sum(1 for k in win if (mon.get(k) or 0) > 0) < CUT_STEADY:
        return None
    before, recent, after = set(), set(), {}
    for x in allrows:
        k, n = _ym_of(x), x.get("sggNm")
        if not k or not n:
            continue
        if k < m:
            before.add(n)
            if k in win:
                recent.add(n)
        elif k < after.get(n, "999999"):
            after[n] = k
    if not after:
        return {"from": m, "why": "응답 끊김", "new": [], "only": recent <= names}
    # 묶음(SGG_GROUPS)에 든 이름은 뺀다 — 내 묶음의 새 이름이면 이미 mon 에 더해져 있고(그래도 0 이면 진짜 멈춤),
    # 남의 묶음 이름이면 다른 땅의 개편이다(인천 서구 정유가 4월에 멈췄는데 7월 제물포구 · 서해구 때문에 '이름 바뀜'으로 잡혔다).
    new = sorted(n for n, k in after.items() if n not in before and k <= _ym_add(m, 1) and len(_place(n)) == 1)
    if new:
        return {"from": m, "why": "이름 바뀜", "new": new[:6], "only": recent <= names}
    return None


def _cut_doc(ch):
    """끊긴 통로(_cut)가 있으면 회사 단위로 — 끊긴 통로가 그 앞 12개월 회사 통관의 CUT_SHARE%↑면 '자름'(회사 시계열을
    가장 이른 끊긴 달 앞에서 자른다 — 가짜 급감도 가짜 단서도 안 낸다), 밑이면 '뺌'(그 통로만 모든 달에서 뺀다).
    → {"from", "share", "mode", "channels": [{sgg, hs, item, from, why, new, only}]} 또는 None."""
    cuts = [x for x in ch if x.get("cut")]
    if not cuts:
        return None
    m = min(x["cut"]["from"] for x in cuts)
    win = [_ym_add(m, -i) for i in range(1, 13)]

    def val(x):
        return sum(x.get("months_long", x["months"]).get(k, 0) for k in win)
    tot = sum(val(x) for x in ch)
    share = sum(val(x) for x in cuts) / tot * 100 if tot > 0 else 100.0
    return {"from": m, "share": round(share, 1), "mode": "자름" if share >= CUT_SHARE else "뺌",
            "channels": [dict({"sgg": x["sgg"], "hs": x["hs"], "item": x["item"]}, **x["cut"]) for x in cuts]}


MIN_COVER = 5.0     # 통관 수출이 연결 매출의 5%도 안 되면 매출 추론에 쓸 수 없다(같은 동네 남의 수출일 가능성도 크다)
MAX_COVER = 150.0   # 통관 수출이 매출보다 한참 크면 같은 주소·품목의 다른 회사 수출이 섞였다(ISC 안산 인쇄회로기판 923%)


def _grade(v):
    r, n = v.get("corr"), v.get("n") or 0
    if r is None or n < 6 or v.get("coverage") is None or not (MIN_COVER <= v["coverage"] <= MAX_COVER):
        return "C"
    return "A" if (r >= 0.6 and n >= 8) else "B" if r >= 0.3 else "C"


def grade_why(v):
    """신뢰도 한 줄 — _grade 와 같은 문턱(회사 칸). (등급, 문장)."""
    r, n, cov = v.get("corr"), v.get("n") or 0, v.get("coverage")
    g = _grade(v)
    if r is None or n < 6:
        return g, "매출과 맞대 볼 분기가 모자람 — 통관 · 매출 증가율 짝 %d개(6개↑ 필요)" % n
    if cov is None:
        return g, "연결 매출을 못 읽어 통관이 매출의 몇 %인지 모른다 — 믿을지 못 정함"
    if cov < MIN_COVER:
        return g, "통관 수출이 매출의 %.1f%%뿐 — %.0f%% 미만이면 매출을 못 읽는다(같은 동네 남의 수출일 수도 있다)" % (cov, MIN_COVER)
    if cov > MAX_COVER:
        return g, "통관 수출이 매출의 %.0f%% — %.0f%%를 넘으면 같은 주소 · 품목의 다른 회사 수출이 섞인 것" % (cov, MAX_COVER)
    if r < 0.3:
        return g, "매출과 같이 안 움직임 — 통관 ↔ 매출 증가율 상관 %.2f(%d분기), 0.3 미만" % (r, n)
    if g == "B":
        return g, "상관 %.2f(%d분기) · 수출/매출 %.0f%% — B(상관 0.3↑). A 는 상관 0.6↑ · 8분기↑" % (r, n, cov)
    return g, "상관 %.2f(%d분기) · 수출/매출 %.0f%% — A(상관 0.6↑ · 8분기↑)" % (r, n, cov)


def _kusd(v):
    """천 달러 → '12만 달러' · '1.2억 달러'."""
    v = v or 0
    if v >= 1e5:
        return "%.1f억 달러" % (v / 1e5)
    if v >= 10:
        return "%d만 달러" % round(v / 10)
    return ("%.1f만 달러" % (v / 10)) if v > 0 else "0"


def _probe_doc(prof, log, year, miss=0):
    """통로 떠보기 요약(통로 없음 줄의 probe) — 떠본 거점 · 품목, 조합 수, 작년 한 해 값이 큰 조합 셋."""
    cand, prods, hs_all = _plan(prof)
    return {"year": str(year), "min_kusd": PROBE_MIN_KUSD, "sites": sorted({s for v in cand.values() for s in v}),
            "used": [{"name": p["name"], "hits": p["hits"], "hs": list(p["hs"])} for p in prods],
            "n_hs": len(hs_all), "tried": len(log), "miss": miss,
            "best": sorted(log, key=lambda x: -(x.get("kusd") or 0))[:3]}


def probe_cached(prof, year):
    """probe 가 없는 옛 결과(2026-12-10 전)의 통로 떠보기를 관세청 캐시만으로 다시 — 떠볼 조합이 캐시에 하나도 없으면 None.
    _channels_fast 와 같은 계획(_plan) · 같은 해(결과 달의 작년) · 같은 잇기(_stitch · _place) — 네트워크 없음."""
    cand, _, hs_all = _plan(prof)
    log, miss, got = [], 0, 0
    for sd, sggs in cand.items():
        for h, nm in hs_all:
            rows = _stitch(lambda s, a, b: K.캐시만("시군구품목별", a, b, HsSgn=h, sidoCd=s), sd, "%s01" % year, "%s12" % year)
            if rows is None:
                miss += len(sggs)
                continue
            got += 1
            for sg in sggs:
                names = _place(sg)
                log.append({"sgg": sg, "hs": h, "item": nm, "kusd": sum(x.get("expUsdAmt") or 0 for x in rows if x.get("sggNm") in names)})
    if cand and hs_all and not got:
        return None
    return _probe_doc(prof, log, year, miss)


def channel_why(prof, probe=None, year=None):
    """2단계(그 주소에서 수출)에서 빠진 이유 한두 줄. probe 가 없으면(옛 결과에 캐시도 없음) 조합별 값은 모른다고 적는다."""
    cand, prods, hs_all = _plan(prof)
    if not prods:
        best = max(prof.get("products") or [{"name": "—", "hits": 0}], key=lambda x: x["hits"])
        return ["통로를 떠보지 않음 — 주력 제품 낱말이 %d번↑ 나와야 관세청에 묻는다(가장 많이 나온 %s %d번)"
                % (TOP_MIN_HITS, best["name"], best["hits"])]
    yr = (probe or {}).get("year") or year
    miss = (probe or {}).get("miss")
    tail = " · 캐시에 없는 조합 %d개는 모름" % miss if miss else ""
    lines = ["그 주소에서 수출이 안 찍힘 — %s 한 해 거점 %d곳 × %s(HS %d개), 모든 조합이 %s 미만"
             % (("%s년" % yr) if yr else "작년", len({s for v in cand.values() for s in v}),
                " · ".join(p["name"] for p in prods), len(hs_all), _kusd(PROBE_MIN_KUSD))]
    if probe is None:
        lines.append("조합별 값은 이 결과에 없다(관세청 캐시에도 없음) — 다음 갱신부터 남는다")
    else:
        b = (probe.get("best") or [None])[0]
        if b and b.get("kusd"):
            lines.append("가장 큰 조합: %s × %s(HS %s) %s%s" % (b["sgg"], b["item"], b["hs"], _kusd(b["kusd"]), tail))
        else:
            lines.append("떠본 %d조합 모두 0 — 이 주소에선 이 품목 수출이 안 잡힌다(신고서의 제조장소가 다른 곳일 수 있다)%s"
                         % (probe.get("tried") or 0, tail))
    return lines


def _partial(mon, last_rev_q):
    """마지막으로 공시된 분기 뒤의 달들 — 아직 보고서에 안 나온 매출의 단서."""
    if not last_rev_q:
        return None
    y, q = int(last_rev_q[:4]), int(last_rev_q[5])
    after = sorted(k for k in mon if (int(k[:4]), (int(k[4:]) - 1) // 3 + 1) > (y, q))
    if not after:
        return None
    cur = sum(mon[k] for k in after)
    ly = sum(mon.get("%04d%s" % (int(k[:4]) - 1, k[4:]), 0) for k in after)
    return {"months": after, "yoy": (cur / ly - 1) * 100 if ly > 0 else None}


def build_one(S, c, prof=None):
    prof = prof or profile(S, c)
    if not prof:
        return None
    log = []
    ch = _channels_fast(prof, log=log)
    if not ch:
        return {"code": c["code"], "name": c["name"], "profile": prof, "channels": [], "status": "통로 없음",
                "probe": _probe_doc(prof, log, _spans()[0][0][:4])}
    cut = _cut_doc(ch)          # 자료 탓에 끊긴 통로 — 회사 시계열을 그 앞에서 자르거나(자름) 그 통로만 뺀다(뺌)
    if cut and cut["mode"] == "뺌":
        ch = [x for x in ch if not x.get("cut")]
    mon, mon_long = {}, {}
    for x in ch:
        for k, v in x["months"].items():
            mon[k] = mon.get(k, 0) + v
        for k, v in x.get("months_long", x["months"]).items():
            mon_long[k] = mon_long.get(k, 0) + v
    if cut and cut["mode"] == "자름":
        mon = {k: v for k, v in mon.items() if k < cut["from"]}
        mon_long = {k: v for k, v in mon_long.items() if k < cut["from"]}
    v = validate(S, c, mon)
    sg = signals(mon)
    cut_all = bool(cut and cut["mode"] == "자름")
    if sg and cut_all:
        sg["state"] = "자료 끊김"       # 끊긴 달 앞까지만 셌다 — 서버 export_view 도 분기 맞춤 뒤 같은 이름으로 다시 덮는다
    # 전국 품목 — 이 회사 통로 가운데 금액이 큰 HS 둘의 주 수출국과 단가
    by_hs = {}
    for x in ch:
        by_hs[x["hs"]] = by_hs.get(x["hs"], 0) + x["total"]
    nat = []
    for h, _ in sorted(by_hs.items(), key=lambda kv: -kv[1])[:2]:
        n = national(h)
        if n:
            nat.append({"hs": h, "top": n["top"][:4], "unit_yoy": unit_trend(n),
                        "name": next((x["hsName"] for x in ch if x["hs"] == h), "")})
    last12 = sorted(mon)[-12:]
    tot12 = sum(mon[k] for k in last12) or 1
    chs = []
    for x in ch[:8]:
        t12 = sum(x["months"].get(k, 0) for k in last12)
        chs.append({k: x[k] for k in ("sido", "sgg", "hs", "item", "hsName")} | {"t12": t12, "share": t12 / tot12 * 100})
    cov = v.get("coverage")
    implied = (sg["y3"] * min(cov, 100) / 100) if (sg and sg.get("y3") is not None and cov and not cut_all) else None   # 자름 = '최근 3개월'이 끊긴 달 앞이라 안 낸다
    return {"code": c["code"], "name": c["name"], "status": "ok",
            "profile": {k: prof.get(k) for k in ("report", "hq", "plants", "export_share", "countries")}
                       | {"products": [p["name"] for p in prof.get("products", []) if p["hits"] >= 2][:4]},
            "channels": chs, "series": dict(sorted(mon.items())), "series_long": dict(sorted(mon_long.items())), "validation": v, "grade": _grade(v),
            "signals": sg, "partial": _partial(mon, v.get("last_rev_q")), "national": nat, "implied": implied} | ({"cut": cut} if cut else {})


def build_all(S, codes=None, progress=print, out_name="result.json", on_step=None):
    """전 종목(또는 codes) — 결과는 .cache/수출추적/result.json. 관세청 응답은 관세청.py 캐시를 함께 쓴다."""
    os.makedirs(CACHE, exist_ok=True)
    out_path = os.path.join(CACHE, out_name)
    prev = {}
    if os.path.exists(out_path):
        try:
            prev = {x["code"]: x for x in json.load(open(out_path, encoding="utf-8")).get("items", [])}
        except Exception:
            prev = {}
    comps = [c for c in S.INDEX.get("companies", []) if c.get("code") and (not codes or c["code"] in codes)]
    smap = (S.sector_map() or {}).get("stocks", {})
    items, dropped = [], []          # dropped — 1단계(거점·주력 제품)에서 빠진 회사와 이유(2026-12-10, 탭 '이 회사' 칸)
    stopped = None
    for i, c in enumerate(comps, 1):
        if on_step:
            on_step(i, len(comps), sum(1 for x in items if x.get("channels")))
        try:
            p, why = screen(S, c, (smap.get(c["code"].upper(), {}) or {}).get("industry") or "")
            if why:
                dropped.append({"code": c["code"], "name": c["name"]} | why)
                continue
            r = build_one(S, c, p)
            if r:
                items.append(r)
        except 한도초과 as e:
            stopped = "관세청 하루 한도 — %d/%d에서 멈춤, 내일 다시 돌리면 이어서(이미 부른 응답은 캐시)" % (i, len(comps))
            progress("  " + stopped)
            break
        except Exception as e:
            progress("  %s 실패: %s" % (c.get("code"), e))
            dropped.append({"code": c["code"], "name": c["name"], "stage": None, "kind": "error",
                            "lines": ["이번 계산에서 실패 — %s: %s" % (type(e).__name__, str(e)[:160])]})
        if i % 20 == 0:
            progress("  %d/%d · 통로 있는 회사 %d" % (i, len(comps), sum(1 for x in items if x.get("channels"))))
            json.dump({"at": dt.datetime.now().isoformat(timespec="minutes"), "v": VER, "items": items, "dropped": dropped,
                       "partial": True}, open(out_path, "w", encoding="utf-8"), ensure_ascii=False)
    done = {"at": dt.datetime.now().isoformat(timespec="minutes"), "v": VER, "items": items, "dropped": dropped}
    done["month"] = data_month(done)
    if stopped:
        done.update(partial=True, stopped=stopped)
    json.dump(done, open(out_path, "w", encoding="utf-8"), ensure_ascii=False)
    return items


# ---------------------------------------------------------------- 매달 자동 갱신
# 관세청은 매달 15일께 지난달 치를 낸다. 서버(서버.py _exp_tick)가 몇 시간마다 '지난달 치가 나왔나'를
# 큰 통로 몇 개로 떠보고, 나왔으면 이 파일을 '갱신'으로 따로 띄운다. 새 결과는 result.new.json 에 쓰고
# 끝까지 가야 result.json 과 바꾼다 — 도는 동안 화면은 지난 결과 그대로.
PROG_PATH = os.path.join(CACHE, "progress.json")


def data_month(d):
    """결과가 담은 마지막 통관 달('YYYYMM')."""
    if d.get("month"):
        return d["month"]
    ks = [(x.get("signals") or {}).get("last") for x in d.get("items", [])]
    ks = [k for k in ks if k]
    return max(ks) if ks else None


def probe_targets(d, n=3):
    """믿을 만한 회사의 가장 큰 통로(시도 × HS) 몇 개 — 어느 달이든 수출이 0일 일이 없는 곳."""
    best = {}
    for x in d.get("items", []):
        if x.get("grade") not in ("A", "B"):
            continue
        for ch in (x.get("channels") or [])[:1]:
            k = (ch["sido"], ch["hs"])
            best[k] = max(best.get(k, 0), ch.get("t12") or 0)
    out = [k for k, _ in sorted(best.items(), key=lambda kv: -kv[1])[:n]]
    return out or [("44", "854232"), ("41", "854232")]       # 결과가 없으면 충남·경기 메모리 반도체


def available(ym, probes):
    """ym 달 시군구 통계가 나왔나 — 떠보는 통로 가운데 하나라도 그 달 금액이 찍히면 나온 것(응답 30분 캐시).
    광주 · 전남 통로는 NEW_FROM 달부터 새 시도 코드로 묻는다."""
    for sd, h in probes:
        q = SIDO_NEW.get(sd, sd) if ym >= NEW_FROM else sd
        try:
            rows = K._get("시군구품목별", {"strtYymm": ym, "endYymm": ym, "HsSgn": h, "sidoCd": q}, 1800)
        except K.관세청오류:
            continue
        if any((x.get("priodTitle") or "").replace(".", "") == ym and (x.get("expUsdAmt") or 0) > 0 for x in rows):
            return True
    return False


def _prog(**kw):
    kw["at"] = dt.datetime.now().isoformat(timespec="seconds")
    tmp = PROG_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(kw, fh, ensure_ascii=False)
    os.replace(tmp, PROG_PATH)


def update(S, month=None):
    """서버가 띄우는 매달 갱신 — 전 종목을 다시 돌려 result.new.json 에 쓰고, 끝까지 가면 result.json 과 바꾼다.
    진행은 progress.json(10초마다) — 서버가 이걸 읽어 화면에 'n/792'를 띄우고, 15분 넘게 안 바뀌면 죽은 것으로 본다."""
    import time
    month = month or _months_back(1)
    t0 = dt.datetime.now().isoformat(timespec="seconds")
    K.FRESH_AFTER = time.time()
    last = [0.0]

    def step(i, n, k):
        if time.time() - last[0] >= 10 or i == n:
            last[0] = time.time()
            _prog(state="running", month=month, i=i, n=n, ch=k, started=t0, pid=os.getpid())

    step(0, 0, 0)
    try:
        build_all(S, out_name="result.new.json", on_step=step)
        new = os.path.join(CACHE, "result.new.json")
        with open(new, "r", encoding="utf-8") as fh:
            d = json.load(fh)
        if d.get("stopped"):
            _prog(state="quota", want=month, msg=d["stopped"], started=t0)
            return
        cur = os.path.join(CACHE, "result.json")
        if os.path.exists(cur):
            os.replace(cur, os.path.join(CACHE, "result_prev.json"))
        os.replace(new, cur)
        _prog(state="done", month=data_month(d), want=month, n=len(d["items"]),
              ch=sum(1 for x in d["items"] if x.get("channels")), started=t0)
    except Exception as e:
        _prog(state="error", want=month, msg="%s: %s" % (type(e).__name__, e), started=t0)
        raise


if __name__ == "__main__":
    import sys
    import importlib.util
    if sys.stdout:
        sys.stdout.reconfigure(encoding="utf-8")
    spec = importlib.util.spec_from_file_location("srv", os.path.join(BASE, "서버.py"))
    S = importlib.util.module_from_spec(spec)
    argv, sys.argv = sys.argv, ["x"]
    spec.loader.exec_module(S)
    sys.argv = argv
    S.INDEX.update(json.load(open(S.INDEX_PATH, encoding="utf-8")))
    if len(sys.argv) > 1 and sys.argv[1] == "갱신":
        update(S, sys.argv[2] if len(sys.argv) > 2 else None)
        print("갱신 끝 — %s" % json.load(open(PROG_PATH, encoding="utf-8")).get("state"))
        sys.exit(0)
    codes = set(sys.argv[2].split(",")) if len(sys.argv) > 2 else None
    if len(sys.argv) > 1 and sys.argv[1] == "전체":
        items = build_all(S, codes)
        print("끝 — 통로 있는 회사 %d" % sum(1 for x in items if x.get("channels")))
    else:
        print("python 수출추적.py 전체 [코드,코드]   |   python 수출추적.py 갱신 [YYYYMM]")
