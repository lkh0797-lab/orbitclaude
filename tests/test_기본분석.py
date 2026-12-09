# -*- coding: utf-8 -*-
"""기본분석.py — 원문 추출(절 · 개요 · 부문 비중 · 가격표 · 위험 문장 · 업의 본질 · 지역 · 공장 · 민감도) · 원재료 매핑 · 상관 · 호재/악재 규칙. 순수 함수만."""
import os
import sys
import importlib.util as ilu

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_sp = ilu.spec_from_file_location("기본분석_시험", os.path.join(BASE, "기본분석.py"))
F = ilu.module_from_spec(_sp)
_sp.loader.exec_module(F)

BIZ = """II. 사업의 내용
1. 사업의 개요
당사는 국내 본사를 비롯하여 해외 생산법인과 브랜드 회사로 구성된 글로벌 아웃도어 및 스포츠 기업입니다. 주요 바이어로부터 주문을 받아 해외 공장에서 만들어 수출합니다.
사업부문
주요사업영역
매출비중
제조OEM 사업부문
아웃도어 의류 생산 수출
68%
SCOTT 사업부문
프리미엄 자전거 유통
28%
기타 사업부문
브랜드 유통
4%
주) 상기 매출비중은 연간 기준임.
2. 주요 제품 및 서비스
(1) 주요 제품 등의 가격변동추이
품목
제17기
제16기
제15기
원단
1,200
1,000
900
3. 원재료 및 생산설비
가. 원재료 등의 현황
원부자재
Taiwan
Hong Kong
USA
21.2%
16.6%
8.8%
나. 주요 해외 생산설비 현황
소 재 지
생산 법인명
방글라데시
YOUNGONE (CEPZ) LTD.
베트남
YOUNGONE NAM DINH CO. LTD.
4. 매출 및 수주상황
가. 사업부문별 매출
사업부문
수 출
5,000
해외(연결)
1,200
내 수
200
5. 위험관리 및 파생거래
당사는 수출 비중이 높아 원/달러 환율이 오르면 수익성에 긍정적인 영향이 있습니다.
경제적 여유가 생긴 소비자가 늘어 프리미엄 제품 수요는 꾸준히 증가해왔습니다.
주요 원자재인 원단 가격 상승은 원가 부담으로 이어집니다.
7. 기타 참고사항
[제조OEM 사업부문]
(1) 아웃도어 산업의 특성
아웃도어 의류 제조산업은 기능성을 강조하는 고기능성 의류를 만들어 바이어에게 납품하는 산업입니다. 인건비가 저렴한 개발도상국에서 생산합니다.
(2) 산업의 성장성
아웃도어 의류는 캐주얼 의류의 대체재로 자리매김했기 때문에 수요층이 넓어졌습니다.
"""

FIN = """주석
(단위 : 천원)
시장위험의 각 유형별 민감도분석
USD
현재 다른 변수가 일정하고 해당통화에 대한 기능통화의 환율이 5%절상 및 절하인 경우
43,483,117
43,483,117
EUR
현재 다른 변수가 일정하고 해당통화에 대한 기능통화의 환율이 5%절상 및 절하인 경우
13,914,711
13,914,711
이자율 위험
다른 변수가 일정하다고 가정할 때의 이자율이 0.1% 상승 또는 하락할 경우
382,366
382,366
"""


def test_sections_split_seven_parts():
    s = F.sections(BIZ)
    assert "사업의 개요" in s["overview"] and "가격변동추이" in s["products"] and "생산설비" in s["materials"]
    assert "수 출" in s["sales"] and "환율" in s["risk"] and "산업의 특성" in s["etc"]
    # 머리가 없는 옛 보고서는 전부 개요로
    assert F.sections("당사는 그냥 글만 있습니다.")["overview"].startswith("당사는")


def test_overview_prose_only_and_limit():
    paras, total = F.overview(BIZ)
    assert paras and paras[0].startswith("당사는 국내 본사") and total >= len(paras[0])
    assert all("%" not in p for p in paras)                     # 표 칸은 산문이 아니다


def test_segments_pct_name_desc_pct_layout():
    segs = F.segments_pct(BIZ)
    assert [(s["name"], s["pct"]) for s in segs] == [("제조OEM 사업부문", 68.0), ("SCOTT 사업부문", 28.0), ("기타 사업부문", 4.0)]
    assert segs[0]["desc"] == "아웃도어 의류 생산 수출"


def test_segments_pct_amount_then_pct_layout():
    t = """1. 사업의 개요
2. 주요 제품 및 서비스
(1) 주요 제품 등의 매출
사업부문
용도
주요상표 등
생산 제품
제8기(당기)
제7기(전기)
매출액
비중
매출액
비중
중공업
산업용
HICO 등
변압기, 차단기
4,149,258
69.52%
3,098,831
63.31%
건설
-
해링턴
아파트
1,786,501
29.93%
1,765,459
36.07%
합계
5,968,512
100%
"""
    segs = F.segments_pct(t)
    assert [(s["name"], s["pct"], s["desc"]) for s in segs] == [("중공업", 69.52, "변압기, 차단기"), ("건설", 29.93, "아파트")]


def test_segments_pct_rejects_bad_sum():
    t = "1. 사업의 개요\n사업부문\n비중\nA\n10%\nB\n20%\n"
    assert F.segments_pct(t) == []


def test_price_table_reads_latest_first_and_change():
    rows = F.price_table(F.sections(BIZ)["products"])
    assert len(rows) == 1 and rows[0]["item"] == "원단" and rows[0]["vals"] == [1200.0, 1000.0, 900.0]
    assert abs(rows[0]["change"] - 20.0) < 1e-9
    # 가격 표가 없고 생산실적 표만 있으면 잡지 않는다(효성중공업)
    t = "(2) 주요 제품 등의 가격변동추이\n해당사항 없음\n(3) 생산실적\n제8기\n제7기\n창원\n3,128,398\n2,540,371\n"
    assert F.price_table(t) == []


def test_export_split_sums_export_like_rows():
    e = F.export_split(BIZ)
    assert e and e["export"] == 6200.0 and e["domestic"] == 200.0 and abs(e["export_pct"] - 6200 / 6400 * 100) < 1e-9


def test_plants_from_skips_sourcing_country_table():
    assert sorted(F.plants_from(BIZ)) == ["방글라데시", "베트남"]          # Taiwan · USA(원부자재 조달국)는 공장이 아니다


def test_risk_sentences_keys_and_false_positives():
    r = F.risk_sentences(BIZ)
    assert any("환율" in x["s"] for x in r["fx"]) and r["fx"][0]["tone"] == "up"
    assert any("원단 가격" in x["s"] for x in r["input"])
    assert not any("여유가" in x["s"] for x in r["input"])       # '여유가' 는 유가가 아니다
    assert any("수요" in x["s"] for x in r["demand"])


def test_industry_notes_grouped_by_segment():
    notes = F.industry_notes(BIZ)
    assert [(n["seg"], n["kind"]) for n in notes] == [("제조OEM 사업부문", "특성"), ("제조OEM 사업부문", "성장성")]
    assert notes[0]["p"].startswith("아웃도어 의류 제조산업")


def test_regions_counts_and_order():
    r = F.regions(BIZ)
    names = [x["name"] for x in r]
    assert "방글라데시" in names and "베트남" in names and "미국" in names


def test_fx_sensitivity_pairs_numbers_with_short_labels():
    s = F.fx_sensitivity(FIN)
    fx = [x for x in s if x["kind"] == "fx"]
    assert fx and fx[0]["pct"] == "5" and fx[0]["unit"] == "천원" and fx[0]["nums"][:2] == [43483117.0, 43483117.0]
    assert [r[0] for r in fx[0]["rows"][:3]] == ["", "", "EUR"]            # 긴 설명 줄은 이름표가 아니다 · 다음 통화 EUR 는 짧아 붙는다
    rate = [x for x in s if x["kind"] == "rate"]
    assert rate and rate[0]["pct"] == "0.1" and rate[0]["nums"][0] == 382366.0


def test_commodity_mapping_symbols_are_word_bounded():
    assert F.commodity_of("전기동") == "구리" and F.commodity_of("Cu") == "구리"
    assert F.commodity_of("Chemical") is None                      # 'al' 꼬리가 알루미늄이 아니다
    assert F.commodity_of("Al") == "알루미늄" and F.commodity_of("강판") == "철강·철광석" and F.commodity_of("Wafer") == "반도체·웨이퍼"
    assert F.commodity_of("경제적 여유가") is None and F.commodity_of("원유") == "유가·나프타"


def test_followers_pearson_and_sample_count():
    px = {n: 100 + (n % 7) * 10 + (n % 5) * 3 for n in range(8000, 8030)}       # 1년 변화가 분기마다 다르게
    up = {n: px[n] / 10 for n in range(8000, 8030)}                               # 주가와 같은 비율로 — r = 1
    noise = {n: 10 + (n % 3) for n in range(8000, 8030)}
    out = F.followers(px, {"같이": up, "잡음": noise})
    assert out[0]["name"] == "같이" and abs(out[0]["r"] - 1.0) < 1e-6 and out[0]["n"] == 24
    assert out[1]["name"] == "잡음" and out[1]["r"] is not None and abs(out[1]["r"]) < 1.0
    # 변화가 늘 같은(분산 0) 열은 r 없음 — 복리 증가 열이 그렇다
    flat = {n: 10 * (1.05 ** (n - 8000)) for n in range(8000, 8030)}
    assert F.followers(flat, {"x": flat})[0]["r"] is None
    assert F.followers({8000: 1, 8001: 2}, {"x": {8000: 1, 8001: 2}})[0]["r"] is None     # 표본 모자람
    # 숫자 열에 빈 해가 있으면 옛 분기를 끌어오지 않는다 — 표본은 주가 마지막 분기에서 24분기(달력) 안만(LS EPS 2013~2016 + 2024~2026 을 섞던 것)
    gap = {n: v for n, v in up.items() if n < 8010 or n >= 8022}
    g = F.followers(px, {"빈 해": gap})[0]
    assert g["n"] == 8 and abs(g["r"] - 1.0) < 1e-6          # 1년 변화가 있는 8004~8009 · 8026~8029 중 8029 에서 24분기 안(8006~)만 — 첫 판은 10개
    fd = F.follow_detail(px, gap, "빈 해")
    assert [p["q"] for p in fd["pts"]] == ["%dQ%d" % (k // 4, k % 4 + 1) for k in list(range(8006, 8010)) + list(range(8026, 8030))]


def test_drivers_rules_direction_and_basis():
    rows = F.drivers(export_pct=80, materials=[{"item": "구리", "pct": 40}, {"item": "기타", "pct": 60}], fx_sens=[], risk={},
                     net_debt_ratio=0.5, backlog={"value": 1e12, "text": "1.0조 (2026Q2 기준)"}, regions_=[{"name": "미국", "n": 10}, {"name": "국내", "n": 5}],
                     product_index={"name": "전기", "chg12": 8.8}, competitors=["중국 경쟁사의 가격 경쟁 심화로 시장가격 하락 위험"], customers=[], plants=["미국"])
    by = {r["factor"]: r for r in rows}
    assert by["원/달러 환율 ↑ (원화 약세)"]["up"] == 1 and by["원/달러 환율 ↑ (원화 약세)"]["strength"] == 3 and by["원/달러 환율 ↑ (원화 약세)"]["basis"] == "공시 숫자"
    assert by["금리 ↑"]["up"] == -1 and by["금리 ↑"]["strength"] == 2
    assert by["구리 가격 ↑"]["up"] == -1 and by["구리 가격 ↑"]["strength"] == 3
    assert not any("기타" in k for k in by)                                   # '기타' 줄은 요인이 아니다
    assert by["제품 값 ↑ (업종 수출물가 지수)"]["up"] == 1 and by["수주 잔고 ↑"]["up"] == 1
    assert by["미국 쪽 관세 · 규제 · 경기 악화"]["up"] == -1 and by["경쟁사(특히 중국) 가격 인하"]["up"] == -1
    assert all(r["basis"] in ("공시 숫자", "공시 문장", "구조에서 추론", "공시 밖 통계") for r in rows)
    # 수출 비중을 모르고 문장도 없으면 환율 줄이 없다 · 내수 회사는 환율 ↑ 악재
    assert not any(r["factor"].startswith("원/달러") for r in F.drivers())
    assert F.drivers(export_pct=5)[0]["up"] == -1
    # 어기지 않을 것 — 처방 · 판정 낱말 없음
    for r in rows:
        for w in ("매수", "매도", "사라", "팔라", "좋다", "나쁘다"):
            assert w not in (r["why"] or "") and w not in r["factor"]


def test_drivers_merge_materials_of_same_commodity():
    # 인화정공(101930) 꼴 — 부문 표마다 '강판' 이 되풀이되고 '소재(단조강/주강/주철)' 도 철강이다 → 철강 한 줄
    mats = [{"item": "소재(단조강/주강/주철)", "pct": None, "segment": None}, {"item": "강판", "pct": None, "segment": None},
            {"item": "기타", "pct": None, "segment": None}, {"item": "강판", "pct": None, "segment": None},
            {"item": "강판", "pct": None, "segment": None}, {"item": "강판", "pct": None, "segment": None}]
    assert F.commodity_of("소재(단조강/주강/주철)") == "철강·철광석"
    rows = F.drivers(export_pct=6, materials=mats, net_debt_ratio=0.41, backlog={"value": 7.87e10, "text": "787억"})
    facs = [r["factor"] for r in rows]
    assert len(facs) == len(set(facs))                                          # 요인마다 한 줄
    assert facs == ["원/달러 환율 ↑ (원화 약세)", "금리 ↑", "철강·철광석 가격 ↑", "수주 잔고 ↑"]   # 순서 규칙은 그대로
    st = rows[2]
    assert "소재(단조강/주강/주철) · 강판" in st["why"] and st["why"].count("강판") == 1
    assert st["note"] == "원재료 표 5줄을 한 요인으로 묶었다" and st["basis"] == "공시 문장" and st["strength"] == 1
    # 매입 비중 — 같은 부문 표 안은 더하고(열연 20 + 냉연 15 = 35 → 세기 3), 부문 표끼리는 큰 쪽(25)
    one = F.drivers(materials=[{"item": "열연", "pct": 20, "segment": "A"}, {"item": "냉연", "pct": 15, "segment": "A"}, {"item": "강판", "pct": 25, "segment": "B"}])
    assert len(one) == 1 and one[0]["strength"] == 3 and "(매입의 35%)" in one[0]["why"]
    two = F.drivers(materials=[{"item": "강판", "pct": 25, "segment": "A"}, {"item": "강판", "pct": 20, "segment": "B"}])
    assert len(two) == 1 and two[0]["strength"] == 2 and "(매입의 25%)" in two[0]["why"]
    # 원자재로 못 묶는 같은 이름 줄도 한 줄 · 서로 다른 요인은 처음 나온 순서로 넷까지
    odd = F.drivers(materials=[{"item": "모터"}, {"item": "모터"}, {"item": "구리"}, {"item": "베어링"}, {"item": "강판"}, {"item": "볼트"}, {"item": "알루미늄"}])
    assert [r["factor"] for r in odd] == ["원재료 '모터' 가격 ↑", "구리 가격 ↑", "원재료 '베어링' 가격 ↑", "철강·철광석 가격 ↑"]
    assert odd[0]["why"].startswith("주요 원재료 — ")                           # 이름이 이미 요인에 있으면 다시 적지 않는다


LS_MATS = [  # 엘에스일렉트릭(010120) 2025 사업보고서 원재료 표 꼴 — 부문 표 셋 + 종속회사 표, 금액은 백만원
    {"item": "은, 동, 철, 알루미늄, 전기강판 등", "pct": 9.62, "amt": 191483.0, "segment": "전력"},
    {"item": "MAIN Ass'y, PCB Ass'y, CT, PT, 초고압변압기 부품 등", "pct": 90.38, "amt": 1798345.0, "segment": "전력"},
    {"item": "동", "pct": 1.49, "amt": 3094.0, "segment": "자동화"},
    {"item": "PCB Ass'y 등 원재료 외", "pct": 98.51, "amt": 204517.0, "segment": "자동화"},
    {"item": "전기동 등", "pct": 89.3, "amt": 343405.0, "segment": "금속"},
    {"item": "STS Plate 등", "pct": 10.7, "amt": 41109.0, "segment": "금속"},
    {"item": "MAIN ASS'Y,TOTAL 4P,UTD250", "pct": 68.4, "amt": 42449.0, "segment": "전력"},
    {"item": "동", "pct": 31.6, "amt": 19609.0, "segment": "전력"},
]


def test_commodity_single_char_basket_and_parts():
    assert F.commodity_of("동") == "구리" and F.commodity_of("동 등") == "구리" and F.commodity_of("동(Cu)") == "구리"
    assert F.commodity_of("구동") is None and F.commodity_of("동력") is None and F.commodity_of("철도") is None and F.commodity_of("금속") is None
    assert F.commodity_of("STS Plate 등") == "철강·철광석" and F.commodity_of("costs") is None
    assert F.commodities_of("은, 동, 철, 알루미늄, 전기강판 등") == ["귀금속", "구리", "철강·철광석", "알루미늄"]
    assert F.is_part("MAIN Ass'y, PCB Ass'y, CT, PT, 초고압변압기 부품 등") and F.is_part("PCB Ass'y 등 원재료 외")
    assert not F.is_part("동 부품") and not F.is_part("구리") and not F.is_part("모터")            # 원자재가 먼저면 원자재 · 부품 낱말이 없으면 부품 아님
    # 모듈 · 센서 · 칩 · 패널 · 외주 가공은 부품, 포스코엠텍 '외주링'(포장 고리) · 'wood chips' 는 아니다
    assert F.is_part("Bonder Modules") and F.is_part("Camera Module") and F.is_part("이미지 센서") and F.is_part("Driver ICs") and F.is_part("LCD 패널")
    assert F.is_part("외주가공") and F.is_part("외주") and not F.is_part("외주링") and not F.is_part("wood chips") and not F.is_part("Electric")
    assert F.is_part("용역") and F.is_part("기계구조물, 원재료가공 등")                       # 다우기술 '용역' · 쎄트렉아이 '기계구조물' — 시세 있는 원자재가 아니다
    # 영문 원자재 이름은 낱말 경계 안에서만 — Polaprezinc 의 zinc · 표의 대문자 CU · AL
    assert F.commodity_of("Polaprezinc") is None and F.commodity_of("CU") == "구리" and F.commodity_of("AL") == "알루미늄" and F.commodity_of("zinc ingot") == "아연"
    assert F.commodity_of("전력케이블") is None and F.commodity_of("전력") == "전력" and F.commodity_of("실리콘") is None and F.commodity_of("폴리실리콘") == "반도체·웨이퍼"


LS_TEXT = "나. 주요 원재료 등의 현황\n(단위 : 백만원, %)\n" + "\n".join(        # LS_MATS 가 나온 「사업의 내용」 꼴 — 표 앞 단위 줄
    "%s\t%s\t%s\t%s" % (m["segment"], m["item"], format(int(m["amt"]), ","), m["pct"]) for m in LS_MATS) + "\n다. 생산 및 설비\n"


def test_unit_of_reads_report_unit_line():
    assert F.unit_of("백만원, %") == 1e6 and F.unit_of("백만원/%") == 1e6 and F.unit_of("천원") == 1e3 and F.unit_of("억원") == 1e8 and F.unit_of("원") == 1.0
    assert F.unit_of("VND억") == "fx" and F.unit_of("천USD") == "fx" and F.unit_of("USD") == "fx" and F.unit_of("천원,천USD") == "mixed"
    assert F.unit_of("원/Kg") == "price" and F.unit_of("원,USD/개") == "price" and F.unit_of("톤") is None and F.unit_of("") is None
    # 표가 여럿이면 표마다 단위(고려아연: 백만원 · VND억) — 작은 금액 줄(찾지 않는다)은 앞 줄 단위를 잇는다
    txt = "가. 주요 원재료 현황\n(단위 : 백만원)\n동\t1,234,567\n아연\t2,345,678\n베트남 법인\n(단위 : VND억)\n아연광\t345,678\n기타\t12\n"
    rows = [{"item": "동", "amt": 1234567.0}, {"item": "아연", "amt": 2345678.0}, {"item": "아연광", "amt": 345678.0}, {"item": "기타", "amt": 12.0}]
    u = F.mat_units(txt, rows)
    assert [x["unit"] for x in u] == [1e6, 1e6, None, None] and [x["unit_txt"] for x in u] == ["백만원", "백만원", "VND억", "VND억"]
    assert all(x["unit"] is None for x in F.mat_units("주요 원재료 현황\n동 1,234,567\n", rows[:1]))            # 단위 줄 없음 — 어림하지 않는다
    # 단위가 섞이면(외화 표) 금액으로 줄 세우지 않고 몫도 적지 않는다
    mixed = F.drivers(materials=[dict(r, pct=None, segment=None) for r in rows], op_ttm=1e12, rev_ref=5e12, mat_months=12, mat_text=txt)
    assert all("impact" not in r and "share" not in r for r in mixed)
    # 단가 표('원/Kg')의 줄은 뺀다
    price_txt = "주요 원재료 현황\n(단위 : 원/Kg)\n동\t12,345\n"
    assert F.drivers(materials=[{"item": "동", "amt": 12345.0}], mat_text=price_txt) == []
    # 금액 없는 줄이 섞여도(단위도 없다) 조립이 멈추지 않는다 — 첫 판은 0 × None(케이티앤지 · KBI메탈) · 아주 작은 몫은 '0.1% 미만'
    t2 = "가. 주요 원재료 현황\n(단위 : 백만원)\n동\t1,234,567\n아연\t2,345,678\n강판\t345,678\n니켈\t456,789\n"
    m2 = [{"item": "동", "amt": 1234567.0}, {"item": "아연", "amt": 2345678.0}, {"item": "강판", "amt": 345678.0}, {"item": "니켈", "amt": 456789.0}, {"item": "구리"}]
    cu = next(r for r in F.drivers(materials=m2, op_ttm=1e12, rev_ref=1e13, mat_months=12, mat_text=t2) if r["factor"] == "구리 가격 ↑")
    assert abs(cu["impact"]["won"] - 1234567e6 * 0.1) < 1 and "원재료 표 2줄을 한 요인으로 묶었다" in cu["note"]
    tiny = next(r for r in F.drivers(materials=m2, op_ttm=1e17, rev_ref=1e13, mat_months=12, mat_text=t2) if r["factor"] == "구리 가격 ↑")
    assert "영업이익의 0.1% 미만" in tiny["why"] and tiny["strength"] == 1


def test_clean_materials_drops_totals_headers_and_repeats():
    mats = [{"item": "부품", "amt": 100.0, "pct": 40.0, "segment": "A"}, {"item": "강판", "amt": 150.0, "pct": 60.0, "segment": "A"},
            {"item": "부품", "amt": 250.0, "pct": 100.0, "segment": "A"},            # 합계 줄이 앞 품목 이름을 물려받았다(쎄트렉아이) — 앞 두 줄 합과 같다
            {"item": "원재료계", "amt": 250.0, "segment": "A"}, {"item": "(단위 : 백만원)", "segment": "A"}, {"item": "(주1)", "segment": "A"},
            {"item": "㈜포스코", "amt": 10.0, "segment": "A"}, {"item": "비율", "segment": "A"}, {"item": "동", "amt": 99.0, "price": True, "segment": "A"},
            {"item": "기타", "pct": 100.0, "segment": "B"}, {"item": "구리", "pct": 55.0, "segment": "B"}, {"item": "아연", "pct": 45.0, "segment": "B"},   # 부문 합 줄(LG전자 '기타 100%')
            {"item": "발전기", "pct": 100.0, "segment": "D"}, {"item": "발전기", "pct": 100.0, "segment": "D"}, {"item": "발전기", "pct": 100.0, "segment": "D"},  # 기간 셋(지엔씨에너지)
            {"item": "NCM外", "pct": 99.5, "segment": "E"},                                 # 홀로 99.5%(엘앤에프)는 남는다
            {"item": "자재명", "amt": 2025.0, "segment": "C"}, {"item": "동", "amt": 9500.0, "segment": "C"}]   # 해가 적힌 머리 줄 — 그 뒤는 가격 추이 표
    got = [(m["segment"], m["item"]) for m in F.clean_materials(mats)]
    assert got == [("A", "부품"), ("A", "강판"), ("B", "구리"), ("B", "아연"), ("D", "발전기"), ("E", "NCM外")]


def test_drivers_materials_by_amount_impact_and_parts():
    kw = dict(op_ttm=6.683e11, rev_ttm=6.356e12, rev_ref=4.966e12, mat_months=12, mat_text=LS_TEXT, mat_year=2025, ttm_year=2026, mat_src="2025 사업보고서")
    rows = F.drivers(materials=LS_MATS, **kw)
    facs = [r["factor"] for r in rows]
    # 원재료 표 매입 합계 중 몫으로 줄 세워 넷 — 부품(77%)은 넷 안이되 시세 있는 원자재 아래, 전기동(첫 판은 다섯째로 빠졌다)이 맨 위
    assert facs == ["구리 가격 ↑", "원자재 묶음(귀금속 · 구리 · 철강 · 알루미늄) 가격 ↑", "철강·철광석 가격 ↑", "구매 부품 · 조립품 단가 ↑"]
    cu, basket, part = rows[0], rows[1], rows[3]
    assert cu["strength"] == 2 and cu["impact"]["op_pct"] == 5.5 and "366억" in cu["why"] and "전기동 등 · 동" in cu["why"]
    assert "원재료 표 매입 합계의 14%" in cu["why"] and "2025 사업보고서 표 · 단위 백만원(보고서 단위 줄) · 연간" in cu["note"] and cu["basis"] == "공시 숫자"
    assert basket["strength"] == 1 and "나누지 않았다" in basket["why"]
    assert part["strength"] == 1 and "impact" not in part and "77%" in part["why"] and "협력사" in part["why"]
    assert all(r["up"] == -1 for r in rows)
    # 단위 줄을 못 읽으면 금액 영향은 비우고 몫으로 세기(첫 판은 매출과 견줘 어림했다 — 백만원 표가 억원으로 읽혀 100배)
    nou = F.drivers(materials=LS_MATS, op_ttm=6.683e11, rev_ref=4.966e12, mat_months=12)
    assert all("impact" not in r for r in nou) and nou[0]["strength"] == 2 and "늘어난다" not in nou[0]["why"] and "단위를 못 읽었다" in nou[0]["note"]
    # 반기(6개월 누적) 표는 1년으로 늘린다
    half = F.drivers(materials=LS_MATS, **dict(kw, rev_ref=4.966e12 / 2, mat_months=6))
    assert abs(half[0]["impact"]["won"] - 366108e6 * 2 * 0.1) < 1 and half[0]["impact"]["op_pct"] == 11.0 and "6개월" in half[0]["note"]
    # 적자 회사는 매출에 견주고 그렇다고 적는다
    loss = F.drivers(materials=LS_MATS, **dict(kw, op_ttm=-1e10))
    assert loss[0]["impact"]["op_pct"] is None and "매출의 0.6%" in loss[0]["why"] and "적자라 매출에 견줬다" in loss[0]["why"] and loss[0]["strength"] == 2
    # 표가 최근 4분기보다 두 해 넘게 낡았으면 금액 영향을 비우고 세기 1
    old = F.drivers(materials=LS_MATS, **dict(kw, mat_year=2022))
    assert all("impact" not in r for r in old) and old[0]["strength"] == 1 and "오래됐다" in old[0]["note"]
    # 표 합이 같은 기간 매출의 1.5배를 넘으면 단위를 믿지 않는다
    big = F.drivers(materials=LS_MATS, **dict(kw, rev_ref=1e12))
    assert all("impact" not in r for r in big) and "단위가 의심스럽다" in big[0]["note"]


def test_drivers_materials_pct_path_and_dairy():
    # 금액이 없으면 부문 표 안 비중 — 부문 합이 105%를 넘으면 비중 칸을 못 믿는다 · 한 부문 몫은 100% 상한
    assert F.drivers(materials=[{"item": "강판", "pct": 70, "segment": "A"}, {"item": "열연", "pct": 60, "segment": "A"}])[0]["basis"] == "공시 문장"
    cap = F.drivers(materials=[{"item": "강판", "pct": 60, "segment": "A"}, {"item": "열연", "pct": 44, "segment": "A"}])
    assert "(매입의 100%)" in cap[0]["why"] and cap[0]["strength"] == 3
    # 유업체의 '원유'는 우유 · 매입 출처 줄('국내')은 요인이 아니다
    milk = F.drivers(materials=[{"item": "원유", "pct": 60, "segment": "유가공"}, {"item": "국내", "pct": 40, "segment": "유가공"}])
    assert [r["factor"] for r in milk] == ["우유·축산 가격 ↑"]
    assert F.drivers(materials=[{"item": "원유", "pct": 60, "segment": "정유"}])[0]["factor"] == "유가·나프타 가격 ↑"


def test_drivers_customers_generic_country_and_self():
    cust = [{"name": "LS ELECTRIC AMERICA INC.", "pct": 31.2, "country": "해외"}, {"name": "원광산전(주)", "pct": 3.1, "country": "한국"},
            {"name": "TSB", "pct": 2.7, "country": "해외"}]
    regs = [{"name": "국내", "n": 60}, {"name": "미국", "n": 26}, {"name": "베트남", "n": 20}]
    row = next(r for r in F.drivers(customers=cust, regions_=regs, self_names=["엘에스일렉트릭", "LS ELECTRIC"]) if "관세" in r["factor"])
    assert row["factor"] == "미국 쪽 관세 · 규제 · 경기 악화" and "미국 31%(자기 현지 법인 경유)" in row["why"]
    assert "비중 해외" not in row["why"] and "한국 3%" not in row["why"] and "TSB" not in row["why"] and row["strength"] == 3
    plain = next(r for r in F.drivers(customers=cust, regions_=regs) if "관세" in r["factor"])
    assert "미국 31%" in plain["why"] and "경유" not in plain["why"]
    assert F.is_self_name("LS ELECTRIC AMERICA INC.", ["LS ELECTRIC"]) and not F.is_self_name("LG Display", ["LG"])     # 두 글자 이름은 안 본다
    line = F.summary_line("엘에스일렉트릭", [], [{"name": "LS ELECTRIC AMERICA INC.", "kind": "named", "self": True}, {"name": "한국전력공사", "kind": "named"}])
    assert "주요 고객 한국전력공사" in line and "AMERICA" not in line


def test_summary_line_and_josa():
    assert F.josa("영원무역") == "은" and F.josa("효성중공업") == "은" and F.josa("삼성전자") == "는" and F.josa("LG") == "는"
    line = F.summary_line("영원무역", F.segments_pct(BIZ), [{"name": "The North Face", "kind": "named"}], 96.9, None, ["방글라데시"])
    assert line.startswith("영원무역은 제조OEM 사업부문 68% · SCOTT 사업부문 28% · 기타 사업부문 4%로 매출을 올린다.")
    assert "주요 고객 The North Face" in line and "수출 97%" in line and "공장 방글라데시" in line
    assert "못 읽었다" in F.summary_line("회사", [], None, None, None, None)
