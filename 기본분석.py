# -*- coding: utf-8 -*-
"""
기본적분석 — 이 회사가 무엇을 팔아 누구한테서 돈을 받고, 무엇이 오르면 좋고 나쁘며, 주가는 실제로 무엇을 따라갔나 (2026-10-22).

재료는 전부 정기보고서 원문(「II. 사업의 내용」 · 「III. 재무에 관한 사항」)과 기업추적 캐시다 — 모델 · 생성 문장 없음. 여기 함수는 순수 함수(파일 · 네트워크 없음).
서버(서버.fundamental_view)가 원문과 캐시를 읽어 이 함수들을 부르고 .cache/기본분석/{code}.json 에 둔다.

  sections(text)        「사업의 내용」을 표준 일곱 절(개요 · 제품 · 원재료 · 매출/수주 · 위험 · 계약/연구 · 기타)로 가른다
  overview(text)        개요의 산문 단락(표 칸 · 머리말 제외)
  segments_pct(text)    개요 · 제품 절의 '부문 · 설명 · N%' 표 → [{name, desc, pct}] (합 85~115% 일 때만)
  price_table(text)     '가격변동추이' 표 → [{item, vals}] (최신 기부터) + 최근 변화율
  risk_sentences(text)  환율 · 금리 · 원자재 · 교역/지정학 · 수요 문장(원문 그대로, 방향 낱말 표시)
  industry_notes(text)  기타 참고사항의 산업 특성 · 성장성 · 경쟁 · 점유율 · 경쟁력 요인 첫 단락
  regions(text)         나라 · 지역 언급 횟수(해외 노출의 거친 자리)
  fx_sensitivity(fin)   주석의 환율 · 금리 민감도 문장 발췌(숫자가 있으면 같이)
  commodity_of(item)    원재료 품목 → 거시 원자재 이름(구리 · 유가 · 철강 …) — 사전 매핑
  followers(px, series) 분기 주가 변화가 어느 숫자 변화를 따라갔나(피어슨 r · 표본 수) — 상관이지 인과가 아니다
  drivers(...)          호재 · 악재 판 — 요인마다 방향 · 세기 · 근거 종류(공시 숫자 · 공시 문장 · 구조에서 추론) · 원문

어기지 않을 것: 사고 팔라는 처방 · 좋다/나쁘다 판정 문장 없음(요인의 방향만), 실명(구루) 없음, 추론은 '구조에서 추론'이라 적는다.
"""
import math
import re

VERSION = 6           # 2: 최신 정기보고서 우선, 빈 칸만 사업보고서(2026-10-22 사용자: "왜 2분기 보고서가 아니라 사업보고서인가") · 3: 같은 원자재로 묶이는 원재료 줄은 호재·악재 한 줄(인화정공 철강 세 줄)
#                        4(2026-11-19 사용자: "이 부분을 개선해줘"): 원재료는 회사 전체 매입액 비중으로 세고 큰 것부터(엘에스일렉트릭 전기동 3,434억이 넷째 칸 뒤라 빠졌다) ·
#                          홀로 적힌 '동' · '철' · '은' 도 원자재 · 여러 원자재 묶음 줄 · 조립품 · PCB 같은 구매 부품은 시세 없는 단가(세기 1) · 10% 오르면 영업이익 몇 % ·
#                          고객 나라 '해외' · '한국' 같은 뭉뚱그린 말은 나라가 아니다(이름에 나라가 박힌 현지 법인만 이름에서 읽고, 자기 법인이면 '경유'라 적는다) ·
#                          follow_detail — 가장 잘 따라간 숫자의 분기 그림 · 앞서고 뒤선 분기 r
#                        5(같은 날): 따라간 숫자의 표본은 주가 마지막 분기에서 24분기(달력) 안만 — 빈 해 건너 옛 분기를 끌어오지 않는다(_recent_keys)
#                        6(같은 날, 검토 뒤): 원재료 표 단위는 보고서 「(단위 : 백만원)」 줄에서(mat_units — 매출과 견준 어림은 백만원 표를 억원으로 100배) · 합계 · 머리 · 단위 · 단가 줄 빼기(clean_materials) ·
#                          낡은 표(두 해 넘게)는 금액 영향 없이 세기 1 · '원재료 표 매입 합계의 N%'(회사 전체 아님) · 부문 표 고객 비중은 회사 몫이 아니다 · 지역 줄 이름 = 고객 비중 큰 나라 ·
#                          부품 낱말 Module · Sensor · 칩 · 패널, '외주'는 외주 가공 · 용역만 · 원소 기호 대문자(CU · AL) · 영문 원자재 낱말 경계

# ── 절 가르기 ─────────────────────────────────────────────────────────────────────────────────
SEC_HEADS = [
    ("overview", r"사업의\s*개요"), ("products", r"주요\s*제품\s*(?:및|과|,)?\s*서비스|주요\s*제품"),
    ("materials", r"원재료\s*(?:및|과)\s*생산설비|원재료"), ("sales", r"매출\s*(?:및|과)\s*수주\s*상황|매출\s*및\s*수주"),
    ("risk", r"위험\s*관리\s*(?:및|과)\s*파생\s*거래|위험\s*관리"), ("contracts", r"주요\s*계약\s*(?:및|과)\s*연구\s*개발|연구\s*개발"),
    ("etc", r"기타\s*참고\s*사항"),
]
HEAD_RE = re.compile(r"^\s*(\d)\s*[.)]\s*(.{2,40})$")


def sections(text):
    """표준 일곱 절로 가른다. 머리가 없으면(옛 보고서) 전부 overview 에 둔다."""
    out = {k: "" for k, _ in SEC_HEADS}
    cur, buf = None, []
    found = False
    for ln in text.split("\n"):
        m = HEAD_RE.match(ln)
        key = None
        if m and len(ln) < 60:
            for k, pat in SEC_HEADS:
                if re.search(pat, m.group(2)):
                    key = k
                    break
        if key:
            if cur:
                out[cur] = "\n".join(buf)
            cur, buf, found = key, [ln], True
        elif cur:
            buf.append(ln)
    if cur:
        out[cur] = "\n".join(buf)
    if not found:
        out["overview"] = text
    return out


# ── 산문 · 표 구분 ──────────────────────────────────────────────────────────────────────────────
NUMCELL = re.compile(r"^[\s(\-−]*[\d,]+(?:\.\d+)?\s*%?\)?\s*$")
PCT_LINE = re.compile(r"^\s*(\d{1,3}(?:\.\d+)?)\s*%\s*$")
PROSE_END = re.compile(r"(?:다|요|음|임|함)\s*\.?\s*$|습니다|입니다|됩니다|있다|한다|된다|이다")
SENT_SPLIT = re.compile(r"(?<=[다요음임함])\.\s+|(?<=습니다)\.\s*|(?<=입니다)\.\s*|(?<=됩니다)\.\s*")
TABLE_HEAD = re.compile(r"^(?:구\s*분|사업\s*부문|부\s*문|품\s*목|품\s*명|제\s*품|매출\s*유형|주요\s*상표|비\s*고|합\s*계|소\s*계|단위|\(단위)")


def is_prose(ln, min_len=40):
    s = ln.strip()
    if len(s) < min_len or NUMCELL.match(s):
        return False
    digits = sum(ch.isdigit() for ch in s)
    if digits > len(s) * 0.35:
        return False
    return bool(PROSE_END.search(s)) or s.endswith(".")


def sentences(text, lo=28, hi=260):
    """산문 줄만 이어 붙여 문장으로. 표 칸 · 짧은 머리말은 버린다."""
    lines = [ln.strip() for ln in text.split("\n") if is_prose(ln, 25)]
    out = []
    for ln in lines:
        for s in SENT_SPLIT.split(ln):
            s = s.strip().strip(".").strip()
            if lo <= len(s) <= hi:
                out.append(s + ".")
            elif len(s) > hi:
                out.append(s[:hi - 1].rstrip() + "….")
    return out


def overview(text, limit=1500):
    """개요의 산문 단락 — 표 · 머리말을 빼고 앞에서부터 limit 자까지. 둘째 값 = 전체 산문 자수."""
    sec = sections(text)["overview"]
    paras = [ln.strip() for ln in sec.split("\n") if is_prose(ln, 50)]
    total = sum(len(p) for p in paras)
    out, n = [], 0
    for p in paras:
        if n + len(p) > limit:
            room = limit - n
            if room > 160:          # 남은 자리에 문장 단위로 채우고 끝낸다
                cut = p[:room]
                k = max(cut.rfind("다. "), cut.rfind("다."), cut.rfind("니다"))
                if k > 60:
                    out.append(cut[:k + 2].rstrip() + " …")
            break
        out.append(p)
        n += len(p)
    return out, total


# ── 부문 · 제품 비중 표 ─────────────────────────────────────────────────────────────────────────
SEG_HDR = re.compile(r"사업\s*부문|부\s*문|품\s*목|제\s*품|구\s*분|사업\s*영역|서비스")
PCT_HDR = re.compile(r"비\s*중|비\s*율|구성비")
STOP_ROW = re.compile(r"^(?:주\s*\d*\)|※|\*|합\s*계|소\s*계|총\s*계|계$)")


HDR_CELL = re.compile(r"^(?:매\s*출\s*액|매\s*출|금\s*액|비\s*중|비\s*율|구성비|수\s*량|단\s*가|용\s*도|주요\s*상표\s*등?|생산\s*제품|품\s*목|제\s*품|사업\s*부문|부\s*문|구\s*분|매출\s*유형)$")


def segments_pct(text):
    """'이름 · (설명) · N%' 꼴의 표를 읽는다 — 영원무역 개요(이름 / 설명 / 68%) · 효성중공업 제품 표(부문 / 용도 / 상표 / 제품 / 금액 / 69.52% / 금액 / 63.31% …).
    숫자 묶음에서는 첫 % 만 그 줄의 비중(최신 기)으로 본다. 합이 85~115% 인 표만, 가장 먼저 맞는 표."""
    sec = sections(text)
    for key in ("overview", "products", "sales"):
        lines = [ln.strip() for ln in sec[key].split("\n")]
        lines = [ln for ln in lines if ln]
        for i, ln in enumerate(lines):
            if not PCT_HDR.search(ln) or len(ln) > 14:
                continue
            if not any(SEG_HDR.search(x) and len(x) < 14 for x in lines[max(0, i - 12):i]):
                continue
            rows, grp, in_num, took = [], [], False, False
            for x in lines[i + 1:i + 120]:
                if STOP_ROW.match(x) or HEAD_RE.match(x):
                    break
                if HDR_CELL.match(x):
                    grp = []
                    continue
                m = PCT_LINE.match(x)
                if m or NUMCELL.match(x):
                    if not in_num:
                        in_num, took = True, False
                    if m and not took and grp:
                        name = grp[0]
                        desc = grp[-1] if len(grp) > 1 else ""
                        if not NUMCELL.match(name) and len(name) <= 40:
                            rows.append({"name": name, "desc": desc[:90], "pct": float(m.group(1))})
                        took = True
                    continue
                if in_num:
                    in_num, grp = False, []
                grp.append(x)
            tot = sum(r["pct"] for r in rows)
            if 2 <= len(rows) <= 10 and 85 <= tot <= 115:
                return rows
    return []


# ── 가격변동추이 표 ─────────────────────────────────────────────────────────────────────────────
PRICE_HEAD = re.compile(r"가격\s*변동\s*추이|가격\s*추이|가격\s*변동")
PERIOD_CELL = re.compile(r"^(?:제\s*\d+\s*기|\d{4}\s*년?(?:\s*\d*\s*분기)?|당\s*기|전\s*기|전전기|\d{4}\.\s*\d{1,2}|\d{2}\s*년)")
NUM = re.compile(r"[\d,]+(?:\.\d+)?")


def _num(s):
    m = NUM.search(s.replace(" ", ""))
    if not m:
        return None
    try:
        v = float(m.group(0).replace(",", ""))
    except ValueError:
        return None
    if "(" in s and ")" in s or s.strip().startswith(("-", "−")):
        v = -v
    return v


def price_table(text, max_rows=8):
    """'가격변동추이' 표 — 머리 칸의 기수(제N기 · 연도)가 열, 그 다음 '품목 / 숫자×열' 이 행. 숫자는 보고서 단위 그대로(원 · 천원 · USD …).
    change = (첫 열 − 둘째 열) ÷ 둘째 열 — 보고서는 최신 기를 먼저 적는다(제17기 · 제16기 · 제15기)."""
    lines = [ln.strip() for ln in text.split("\n") if ln.strip()]
    out = []
    for i, ln in enumerate(lines):
        if not PRICE_HEAD.search(ln) or len(ln) > 40 or "가격" not in ln:
            continue
        # 머리 칸 — 기수가 2개 이상 나란히. 머리 전에 '해당사항 없음' · 다른 소제목 · 긴 산문이 오면 이 표가 아니다(효성중공업: 가격 표 없음 → 생산실적 표를 집던 것)
        j, cols, bad = i + 1, [], False
        while j < min(i + 14, len(lines)) and len(cols) < 6:
            x = lines[j]
            if PERIOD_CELL.match(x):
                cols.append(x)
            elif cols:
                break
            elif re.search(r"해당\s*사항\s*없|없습니다|생산\s*실적|생산\s*능력|가동률|매출\s*실적", x) or NOTE_HEAD.match(x) or len(x) > 80:
                bad = True
                break
            j += 1
        if bad or len(cols) < 2:
            continue
        rows, k = [], j
        while k < len(lines) and len(rows) < max_rows:
            name = lines[k]
            if HEAD_RE.match(name) or STOP_ROW.match(name) or PRICE_HEAD.search(name):
                break
            vals = []
            m = k + 1
            while m < len(lines) and len(vals) < len(cols) and NUMCELL.match(lines[m]):
                vals.append(_num(lines[m]))
                m += 1
            if len(vals) >= 2 and not NUMCELL.match(name) and len(name) <= 40:
                vals = [v for v in vals if v is not None]
                ch = (vals[0] / vals[1] - 1) * 100 if len(vals) >= 2 and vals[1] else None
                rows.append({"item": name, "vals": vals[:len(cols)], "cols": cols[:len(vals)], "change": ch})
                k = m
            else:
                k += 1
        if rows:
            out.extend(rows)
            if len(out) >= max_rows:
                break
    return out[:max_rows]


# ── 위험 문장 ───────────────────────────────────────────────────────────────────────────────────
RISK_KEYS = [
    ("fx", re.compile(r"환율|환\s*리스크|외환|달러|원화\s*(?:약세|강세)|환차|USD|유로화|엔화")),
    ("rate", re.compile(r"금리|이자율|차입금|이자비용|이자\s*부담")),
    # '여유가' · '자유무역' 같은 다른 낱말 속 글자를 잡지 않게 — 한글 앞글자 없는 유가 · 원가만
    ("input", re.compile(r"원자재|원재료|원부자재|(?<![가-힣])유가|나프타|구리|동\s*가격|철강|강판|니켈|알루미늄|면화|펄프|곡물|밀\s*가격|옥수수|설탕|리튬|원료\s*가격|소재\s*가격|매입\s*단가|(?<![가-힣])원가\s*(?:상승|부담)")),
    ("trade", re.compile(r"관세|(?<!자유)무역|지정학|전쟁|제재|수출\s*규제|보조금|통상|정책\s*(?:변화|리스크)|규제")),
    ("demand", re.compile(r"경기|수요|소비\s*심리|계절|날씨|기후|재고\s*(?:조정|누적)")),
]
TONE_UP = re.compile(r"긍정|유리|수혜|증가|개선|확대|성장|호재|회복")
TONE_DN = re.compile(r"부정|불리|악화|감소|위험|악재|압박|둔화|하락\s*위험|손실|축소|부담")


def risk_sentences(text, per_key=4):
    """위험관리 · 기타 참고사항 · 개요의 문장 중 환율 · 금리 · 원자재 · 교역 · 수요 낱말이 든 것. 원문 그대로, 방향 낱말만 표시."""
    sec = sections(text)
    pool = sentences(sec["risk"]) + sentences(sec["etc"]) + sentences(sec["overview"]) + sentences(sec["materials"])
    out, seen = {k: [] for k, _ in RISK_KEYS}, set()
    for s in pool:
        if s in seen:
            continue
        seen.add(s)
        for k, rx in RISK_KEYS:
            if len(out[k]) < per_key and rx.search(s):
                tone = "up" if TONE_UP.search(s) and not TONE_DN.search(s) else "down" if TONE_DN.search(s) and not TONE_UP.search(s) else "mixed"
                out[k].append({"s": s, "tone": tone})
                break
    return out


# ── 업의 본질 — 기타 참고사항 ──────────────────────────────────────────────────────────────────────
NOTE_HEAD = re.compile(r"^\s*\(?\s*(\d{1,2})\s*\)\s*(.{2,60})$")
NOTE_KINDS = [("특성", r"특성|특징"), ("성장성", r"성장|전망|경기\s*변동"), ("경쟁", r"경쟁\s*상황|경쟁\s*요소|경쟁\s*환경|경쟁\s*업체"),
              ("점유율", r"점유율"), ("경쟁력", r"경쟁력|성공\s*요인|핵심\s*역량"), ("규제", r"규제|법률|정책"), ("기타", r".")]
SEG_TAG = re.compile(r"^\s*\[\s*([^\]]{2,30})\s*\]\s*$")


def industry_notes(text, limit=420):
    sec = sections(text)["etc"] or ""
    out, cur, seg = [], None, ""
    for ln in sec.split("\n"):
        s = ln.strip()
        if not s:
            continue
        mt = SEG_TAG.match(s)
        if mt:
            seg = mt.group(1)
            continue
        m = NOTE_HEAD.match(s)
        if m and len(s) < 60:
            kind = next(k for k, pat in NOTE_KINDS if re.search(pat, m.group(2)))
            cur = {"seg": seg, "h": m.group(2).strip(), "kind": kind, "p": ""}
            out.append(cur)
            continue
        if cur is not None and is_prose(s, 30) and len(cur["p"]) < limit:
            cur["p"] = (cur["p"] + " " + s).strip()
    # '기타'(요약 재무현황 · 특허 건수 · 주석 같은 것)는 업의 본질이 아니다 — 이름 있는 종류(특성 · 성장성 · 경쟁 · 점유율 · 경쟁력 · 규제)만
    out = [x for x in out if x["p"] and x["kind"] != "기타"]
    for x in out:
        if len(x["p"]) > limit:
            x["p"] = x["p"][:limit - 1].rstrip() + "…"
    return out[:12]


# ── 지역 노출 ───────────────────────────────────────────────────────────────────────────────────
REGION_RX = [
    ("미국", r"미국|북미|U\.?S\.?A?\b|America|USA"), ("중국", r"중국|China|중화"), ("유럽", r"유럽|EU\b|독일|프랑스|이탈리아|영국|스페인|네덜란드|Europe"),
    ("일본", r"일본|Japan"), ("인도", r"인도(?!네시아)|India"), ("베트남", r"베트남|Vietnam"), ("방글라데시", r"방글라데시|Bangladesh"),
    ("동남아", r"동남아|인도네시아|태국|말레이시아|필리핀|싱가포르|ASEAN"), ("중동", r"중동|사우디|UAE|두바이|카타르"), ("중남미", r"남미|중남미|브라질|멕시코|엘살바도르"),
    ("대만", r"대만|Taiwan"), ("아프리카", r"아프리카|에티오피아"), ("국내", r"국내|한국|내수"),
]


def regions(text, top=7):
    cnt = []
    for name, pat in REGION_RX:
        n = len(re.findall(pat, text))
        if n:
            cnt.append({"name": name, "n": n})
    cnt.sort(key=lambda x: -x["n"])
    return cnt[:top]


# ── 주석 민감도 발췌 ─────────────────────────────────────────────────────────────────────────────
FX_SENS = re.compile(r"환율[이가]?\s*(\d{1,2})\s*%\s*(상승|하락|절상|절하|변동)")
RATE_SENS = re.compile(r"(?:금리|이자율)[이가]?\s*(\d+(?:\.\d+)?)\s*(%p?|bp|베이시스)\s*(상승|하락|변동)")
UNIT_RX = re.compile(r"\(\s*단위\s*[:：]\s*([^)]{1,12})\)")


def fx_sensitivity(fin_text, max_items=4):
    """「재무에 관한 사항」 주석에서 '환율이 N% 상승/하락' · '금리 1% 상승' 문장과 그 뒤 숫자(최대 4개)를 발췌한다. 해석은 하지 않는다 — 원문을 보인다."""
    lines = [ln.strip() for ln in fin_text.split("\n")]
    out, unit = [], ""
    for i, ln in enumerate(lines):
        mu = UNIT_RX.search(ln)
        if mu:
            unit = mu.group(1).strip()
        for kind, rx in (("fx", FX_SENS), ("rate", RATE_SENS)):
            m = rx.search(ln)
            if not m or len(ln) > 400:
                continue
            # 문장 뒤 표 — 숫자 칸을 그 앞의 짧은 이름 칸(USD · 상승 시 · 세전이익 …)과 짝지어 최대 8개. 긴 산문이 나오면 표가 끝난 것
            nums, rows, label = [], [], ""
            for x in lines[i + 1:i + 40]:
                if not x:
                    continue
                if NUMCELL.match(x):
                    v = _num(x)
                    if v is not None:
                        nums.append(v)
                        rows.append([label[:30], v])
                elif len(x) > 70 or HEAD_RE.match(x):
                    break
                elif len(x) <= 14:          # 통화 · '상승 시' 같은 짧은 칸만 이름표로(긴 설명 줄은 아니다)
                    label = x
                if len(nums) >= 8:
                    break
            q = ln if len(ln) <= 220 else ln[:219] + "…"
            key = (kind, q)
            if key in {(o["kind"], o["q"]) for o in out}:
                continue
            out.append({"kind": kind, "q": q, "pct": m.group(1), "dir": m.group(len(m.groups())), "nums": nums[:8], "rows": rows[:8], "unit": unit})
            if len(out) >= max_items:
                return out
    return out


# ── 원재료 → 거시 원자재 ──────────────────────────────────────────────────────────────────────────
_W = lambda s: r"(?<![A-Za-z])(?:" + s + r")(?![A-Za-z])"      # 영문 낱말은 낱말 경계 안에서만(Polaprezinc 의 zinc · AptaTaq 의 PTA · MabSelect 의 ABS · GOLDEN 의 gold)
COMMODITY = [
    ("구리", r"구리|전기동|동선|동관|동박|동봉|황동|동합금|동\s*(?:가격|괴|판|스크랩)|" + _W("copper")), ("알루미늄", r"알루미늄|알미늄|" + _W("aluminum|aluminium")), ("니켈", r"니켈|" + _W("nickel")),
    ("아연", r"아연|" + _W("zinc")), ("리튬", r"리튬|" + _W("lithium")),
    ("철강·철광석", r"철강|강판|후판|선재|철근|철판|고철|철\s*스크랩|열연|냉연|철광석|슬라브|빌릿|스틸|코일|단조강|주강|주철|선철|스테인리스|스테인레스|스텐레스|" + _W("steel")),
    ("유가·나프타", r"(?<![가-힣])유가|원유(?!\s*\(우유)|나프타|석유|벙커|경유|휘발유|천연가스|" + _W("LNG|LPG|naphtha")),
    ("석유화학 원료", r"에틸렌|프로필렌|폴리에스터|폴리에스테르|합성수지|레진|수지|벤젠|톨루엔|" + _W("PVC|ABS|PTA|MEG|BTX|polyester")),
    ("면화·섬유", r"면화|원면|원사|원단|섬유|사류|다운|" + _W("yarn|fabric|down")),
    ("펄프·종이", r"펄프|고지|원지|종이|" + _W("pulp")), ("곡물·설탕", r"소맥|밀가루|옥수수|대두|원당|설탕|곡물|쌀|팜유|대두유|커피|카카오|" + _W("corn|wheat|sugar")),
    ("우유·축산", r"우유|원유\s*\(우유|돈육|돼지|계육|육류"),
    # 실리콘은 홀로면 실리콘 고무(silicone)일 수 있다 — 웨이퍼 · 폴리실리콘일 때만
    ("반도체·웨이퍼", r"웨이퍼|폴리\s*실리콘|실리콘\s*웨이퍼|포토레지스트|감광|" + _W("wafer")), ("귀금속", r"백금|팔라듐|은\s*(?:괴|분|페이스트|나노)|" + _W("gold|silver")),
    ("시멘트·골재", r"시멘트|골재|레미콘|유연탄|석탄|" + _W("coal")), ("전력", r"전력(?!\s*(?:케이블|선|기기|반도체|변환|설비|망|용))|전기료|전기요금"),
]
# 원소 기호 · 두 글자 약어는 영문 낱말 경계 안에서만(Chemical 의 'al' 이 알루미늄으로 잡히던 것). 표는 대문자로도 적는다(KBI메탈 'CU' · 'AL')
COMMODITY_SYM = [("구리", _W("Cu|CU")), ("알루미늄", _W("Al|AL")), ("니켈", _W("Ni|NI")), ("아연", _W("Zn|ZN")),
                 ("리튬", _W("Li")), ("석유화학 원료", _W("PE|PP|PET")), ("철강·철광석", _W("STS|SUS"))]
# 한 글자 원자재 — 목록의 한 칸으로 홀로 적혔을 때만('은, 동, 철, 알루미늄, 전기강판 등' · '동(Cu)' · '동 등'). '구동' · '동력' · '철도' · '금속' 은 아니다
COMMODITY_ONE = [("구리", "동"), ("철강·철광석", "철"), ("귀금속", "은"), ("귀금속", "금")]
ONE_RX = {w: re.compile(r"(?:^|[\s,·/(、])" + w + r"(?=$|[\s,·/)、(]|등)") for _, w in COMMODITY_ONE}
OTHER_ITEM = re.compile(r"^\s*(?:기\s*타|그\s*밖|합\s*계|소\s*계|Others?|etc\.?)\s*$", re.I)
# 구매 부품 — 거래소 시세가 있는 원자재가 아니라 협력사와 정하는 단가(조립품 · 기판 조립 · 반제품 · 외주 가공 · 용역 · 구조물 · 사 오는 상품 · 모듈 · 센서 · 칩 · 패널).
# '외주'는 외주 가공 · 생산 · 용역일 때만(포스코엠텍 '외주링'은 포장 고리다)
PART_RX = re.compile(r"Ass['’]?y|ASS['’]?Y|Assembly|어셈블리|어세이|(?<![A-Za-z])PCB|(?<![A-Za-z])PBA(?![A-Za-z])|부\s*품|부분품|반\s*제\s*품|외주(?=\s*(?:가공|생산|제작|용역|비)|\s*$)|가공품|구매품|용역|구조물|"
                     r"(?<![가-힣])상\s*품(?![가-힣])|완제품|(?<![A-Za-z])(?:OEM|ODM)(?![A-Za-z])|모듈|(?<![A-Za-z])modules?(?![A-Za-z])|하네스|harness|"
                     r"(?<![A-Za-z])(?:image\s*)?sensors?(?![A-Za-z])|센서|(?<![A-Za-z])(?:IC|ICs)(?![A-Za-z])|(?<![A-Za-z])(?<!wood )chips?(?![A-Za-z])|(?<![가-힣])칩(?![가-힣])|패널", re.I)
# 원재료 표 줄 거르기(2026-11-19 검토) — 합계 · 소계 줄(쎄트렉아이 합계 행이 품목 이름을 물려받아 몫 · 금액이 두 배) · 머리 · 단위 · 주석 · 회사 이름 · 금액이 품목 칸에 온 줄
SUBTOT_ITEM = re.compile(r"^\s*(?:(?:원\s*재\s*료|부\s*문|사업\s*부문|매\s*입|원\s*자\s*재|총|합|소|누)\s*계|계|총\s*매\s*입\s*(?:액|금액)?|총\s*계|Total|Sub\s*-?\s*total)\s*$", re.I)
JUNK_ITEM = re.compile(r"단\s*위|^\(?\s*주\s*\d+\s*\)?$|^\s*(?:비\s*율|비\s*중|구\s*분|품\s*목|품\s*명|자재명|원\s*재\s*료\s*명?|금\s*액|매입\s*액|특수\s*관계(?:\s*여부)?|미해당|해당\s*(?:사항\s*)?없음|제품\s*생산|-)\s*$|"
                       r"㈜|\(주\)|주식회사|Co\.,?\s*Ltd|^[\s￥¥$€£₩]*(?:[A-Z]{3})?[\s￥¥$€£₩]*[\d,.]+\s*$|^\[[^\]]*(?:현재|기준)\s*\]$|관련\s*해서는|[을를]\s*위한|위한\s*원재료", re.I)
# 매입 출처 줄('국내' · '수입') — 매입이라 분모에는 들지만 원자재 요인은 아니다(휴온스 '국내' 86% 가 세기 3 이던 것)
ORIGIN_ITEM = re.compile(r"^\s*(?:국\s*내|수\s*입|해\s*외|내\s*수|수\s*출|직\s*수\s*입|로\s*컬)\s*(?:구매|매입|분)?\s*$")
HDR_WORD = re.compile(r"^\s*(?:구\s*분|자재명|품\s*목|품\s*명|원\s*재\s*료\s*명?|사업\s*부문|부\s*문)\s*$")
DAIRY_RX = re.compile(r"우유|유가공|분유|치즈|발효유|낙농|유제품|버터")


def _commodity_at(item):
    """{원자재 이름: 품목 글에서 처음 나온 자리}"""
    s = item or ""
    at = {}
    for name, pat, fl in [(n, p, re.I) for n, p in COMMODITY] + [(n, p, 0) for n, p in COMMODITY_SYM]:
        m = re.search(pat, s, fl)
        if m:
            at[name] = min(at.get(name, m.start()), m.start())
    for name, w in COMMODITY_ONE:
        m = ONE_RX[w].search(s)
        if m:
            k = s.index(w, m.start())
            at[name] = min(at.get(name, k), k)
    return at


def commodities_of(item):
    """품목 글에 나오는 원자재 이름 전부 — 처음 나온 자리 순('은, 동, 철, 알루미늄' → 귀금속 · 구리 · 철강 · 알루미늄)."""
    return [n for n, _ in sorted(_commodity_at(item).items(), key=lambda kv: kv[1])]


def commodity_of(item):
    """품목 → 원자재 하나(사전 순서가 먼저인 것 — 구리 · 알루미늄 · … ). 홀로 적힌 '동' · '철' · '은' 도 본다."""
    s = item or ""
    for name, pat in COMMODITY:
        if re.search(pat, s, re.I):
            return name
    for name, pat in COMMODITY_SYM:
        if re.search(pat, s):
            return name
    for name, w in COMMODITY_ONE:
        if ONE_RX[w].search(s):
            return name
    return None


SHORT_CM = {"철강·철광석": "철강", "유가·나프타": "유가", "석유화학 원료": "화학 원료", "면화·섬유": "섬유", "펄프·종이": "펄프", "곡물·설탕": "곡물",
            "우유·축산": "축산", "반도체·웨이퍼": "웨이퍼", "시멘트·골재": "시멘트"}
UNIT_NAME = {1e6: "백만원", 1e3: "천원", 1e8: "억원", 1.0: "원", 1e4: "만원", 1e5: "십만원", 1e7: "천만원", 1e12: "조원"}


def won(v):
    """원 → '1.2조' · '366억' · '5,000만'"""
    if v is None:
        return "—"
    a = abs(v)
    s = ("%.1f조" % (a / 1e12)) if a >= 1e12 else ("{:,.0f}억".format(a / 1e8)) if a >= 1e8 else ("{:,.0f}만".format(a / 1e4))
    return ("-" if v < 0 else "") + s


# ── 원재료 표 단위 — 보고서가 적은 「(단위 : 백만원)」 줄을 읽는다 ───────────────────────────────────────────────
# 첫 판은 매출과 견줘 단위를 어림했다 — 백만원 표가 매출의 0.1~1.3%(부문 · 종속회사 표)면 억원으로 읽혀 금액 영향이 100배(SK 4.4조 · 다우기술 3,223억 · 고려아연 1.6조).
# 어림한 억원 열 곳은 맞았으니 비율만으로는 둘을 가를 수 없다 → 단위 줄을 못 읽으면 금액 영향은 비운다.
MAT_HEAD_RX = re.compile(r"주요\s*원\s*재\s*료\s*(?:등\s*의?\s*)?(?:현\s*황|매입\s*(?:현황|실적)?)?\s*(?:\([^)\n]{0,30}\)[^\n]{0,40})?\s*\n")   # 밸류체인.MAT_HEAD 와 같은 꼴
UNIT_MARK = re.compile(r"(?:[(\[]\s*단\s*위\s*[:：]?|단\s*위\s*[:：])\s*([^)\]\n]{1,30})")      # '(단위 : 백만원)' · '단위: 천원' — '단위당 원가' 같은 글은 아니다
FX_TOKEN = re.compile(r"USD|US\s*\$|\$|달러|EUR|유로|JPY|엔화|(?<![가-힣])엔(?![가-힣])|CNY|RMB|위안|VND|GBP|파운드|HKD|TWD|INR|IDR|THB|MXN|BRL|PLN|HUF|CHF|CAD|AUD|SGD", re.I)
WON_TOKEN = re.compile(r"(조|억|천\s*만|백\s*만|십\s*만|만|천)?\s*원")
WON_MULT = {"조": 1e12, "억": 1e8, "천만": 1e7, "백만": 1e6, "십만": 1e5, "만": 1e4, "천": 1e3, None: 1.0}


def unit_of(txt):
    """단위 글 → 원 배수('백만원, %' → 1e6) · 'fx'(외화 'USD' · 'VND억' · '천USD') · 'mixed'('천원,천USD') · 'price'(단가 '원/Kg' · '원,USD/개') · None(못 읽음 · 수량 '톤')."""
    s = re.sub(r"\s*/\s*%|%\s*/\s*", ",", (txt or "").strip())          # '백만원/%' 는 단가가 아니다
    if not s:
        return None
    if "/" in s:
        return "price"
    kinds = []
    for p in (x.strip() for x in re.split(r"[,，·]", s)):
        w, fx = WON_TOKEN.search(p), FX_TOKEN.search(p)
        if fx:
            kinds.append("fx")
        elif w:
            kinds.append(WON_MULT.get(re.sub(r"\s+", "", w.group(1) or "") or None))
    nums = {k for k in kinds if isinstance(k, float)}
    if nums and "fx" in kinds or len(nums) > 1:
        return "mixed"
    if nums:
        return nums.pop()
    return "fx" if "fx" in kinds else None


def _amt_rx(v):
    """금액 → 본문에서 찾을 꼴('1071993' → '1,071,993' · '1071993' 둘 다). 세 자리 미만은 본문 아무 데나 있어 찾지 않는다."""
    if not v or v < 1000:
        return None
    iv = int(round(v))
    if abs(v - iv) > 1e-6:
        ip, dp = ("%.6f" % v).rstrip("0").split(".")
    else:
        ip, dp = str(iv), ""
    gs = []
    while len(ip) > 3:
        gs.insert(0, ip[-3:])
        ip = ip[:-3]
    gs.insert(0, ip)
    return re.compile(r"(?<![\d.,])" + ",?".join(gs) + ((r"\." + dp) if dp else r"(?:\.\d+)?") + r"(?![\d])")


def mat_units(text, rows):
    """원재료 표 줄마다 단위 — 줄 금액이 본문 어디 적혔는지(표 순서대로) 찾고 그 앞 가장 가까운 「(단위 : …)」를 읽는다.
    표가 여럿이면 표마다 단위가 다르다(고려아연: 백만원 · VND억 · 천USD). 표 자리 = 줄 금액이 가장 많이 나오는 「주요 원재료」 머리 뒤.
    → 줄마다 {"unit": 원 배수 | None, "unit_txt": 단위 글 | None, "price": 단가 표 줄인가}. 금액이 작아 못 찾은 줄은 앞(없으면 뒤) 줄 것을 잇는다."""
    out = [{"unit": None, "unit_txt": None, "price": False} for _ in rows]
    text = text or ""
    pats = [_amt_rx(r.get("amt")) for r in rows]
    if not text or not any(pats):
        return out
    best = None
    for h in [m.start() for m in MAT_HEAD_RX.finditer(text)][:12]:
        blk, pos, at = text[h:h + 12000], 0, {}
        for i, p in enumerate(pats):
            m = p.search(blk, pos) if p else None
            if m:
                at[i], pos = m.start(), m.end()
        if at and (best is None or len(at) > len(best[1])):
            best = (blk, at)
    if not best:
        return out
    blk, at = best
    marks = [(m.start(), m.group(1).strip()) for m in UNIT_MARK.finditer(blk)]
    for i, p0 in at.items():
        mk = [t for s, t in marks if s < p0]
        if mk:
            u = unit_of(mk[-1])
            out[i] = {"unit": u if isinstance(u, float) else None, "unit_txt": mk[-1], "price": u == "price"}
    found = sorted(at)
    for i in range(len(rows)):
        if i not in at and found and rows[i].get("amt"):
            j = max((k for k in found if k < i), default=None)
            j = j if j is not None else min(found)
            out[i] = dict(out[j])
    return out


def _short_item(nm, n=18):
    """품목 글을 요인 이름 길이로 — 쉼표 · 가운뎃점 · 빗금 앞에서 끊고 '등'('MAIN Ass'y, PCB Ass'y, CT, …' → 'MAIN Ass'y 등')."""
    s = (nm or "").strip()
    if len(s) <= n:
        return s
    cut = max(s.rfind(sep, 0, n + 1) for sep in (",", "·", "/", "、"))
    return (s[:cut].rstrip(" ,·/、") if cut >= 3 else s[:n].rstrip()) + " 등"


# 고객 나라 칸이 '해외' · '한국' 처럼 뭉뚱그려졌으면 나라가 아니다 — 이름에 나라가 박힌 고객(현지 법인 'LS ELECTRIC AMERICA INC.')만 이름에서 읽는다
GENERIC_COUNTRY = re.compile(r"^\s*(?:해\s*외|국\s*내|한\s*국|대한민국|기\s*타|국내외|글로벌|전\s*세계|다수|-)?\s*$")
NAME_COUNTRY = [("미국", r"\b(?:AMERICA|USA|U\.S\.A?)\b|미국|북미"), ("베트남", r"VIET\s*NAM|베트남"), ("중국", r"\bCHINA\b|SHANGHAI|WUXI|DALIAN|BEIJING|SHENZHEN|TIANJIN|중국|상해|상하이|무석|대련"),
                ("일본", r"\bJAPAN\b|일본"), ("인도", r"\bINDIA\b|인도(?!네시아)"), ("유럽", r"\bEUROPE\b|\bGERMANY\b|\bGMBH\b|유럽|독일"), ("대만", r"\bTAIWAN\b|대만"),
                ("동남아", r"INDONESIA|THAILAND|MALAYSIA|PHILIPPINES|SINGAPORE|인도네시아|태국|말레이시아|싱가포르"), ("중동", r"\bSAUDI\b|\bUAE\b|DUBAI|ARABIA|사우디"),
                ("중남미", r"MEXICO|BRAZIL|BRASIL|멕시코|브라질")]


def country_of_name(name):
    for ctry, pat in NAME_COUNTRY:
        if re.search(pat, name or "", re.I):
            return ctry
    return None


def is_self_name(name, self_names):
    """고객 이름이 이 회사 자신(계열 판매 법인 포함)인가 — 자기 이름(국문 · 영문 · 약자 바꿈)이 들어 있으면."""
    n = re.sub(r"\s+", "", (name or "")).lower()
    return bool(n) and any(len(s) >= 3 and re.sub(r"\s+", "", s).lower() in n for s in (self_names or []) if s)


def is_part(item):
    """구매 부품(조립품 · PCB · 부품 · 반제품 · 외주 · 상품)인가 — 원자재 이름이 함께 적혀도 부품 글이 먼저 나오면 부품
    ('MAIN Ass'y, PCB Ass'y, CT, PT, 초고압변압기 부품 등' · 'PCB Ass'y 등 원재료 외'), 원자재가 먼저면 원자재('동 부품')."""
    s = item or ""
    m = PART_RX.search(s)
    if not m:
        return False
    at = _commodity_at(s)
    return not at or m.start() < min(at.values())


# ── 수출 · 내수 (밸류체인 export_split 이 못 읽은 꼴 — 영원무역 '수 출 / 해외(연결) / 기 타') ──────────────────────────────
CH_EX = re.compile(r"^(?:수\s*출|해\s*외(?:\s*\(연결\))?|직\s*수\s*출|로\s*컬\s*수\s*출|LOCAL\s*수출|해외\s*매출)$", re.I)
CH_DOM = re.compile(r"^(?:내\s*수|국\s*내(?:\s*\(연결\))?|국내\s*매출)$")


def export_split(text):
    """매출 절에서 수출 · 내수 머리 칸 바로 뒤 숫자(최신 기)를 더한다. 부문별 줄과 합계 줄이 둘 다 더해져도 비율은 같다.
    → {export, domestic, export_pct} (보고서 단위 그대로의 합) · 둘 다 0 이면 None."""
    sec = sections(text)["sales"]
    lines = [ln.strip() for ln in sec.split("\n") if ln.strip()]
    ex = dom = 0.0
    hit = False
    for i, ln in enumerate(lines[:-1]):
        kind = "ex" if CH_EX.match(ln) else "dom" if CH_DOM.match(ln) else None
        if not kind or not NUMCELL.match(lines[i + 1]):
            continue
        v = _num(lines[i + 1])
        if v is None or v < 0:
            continue
        hit = True
        if kind == "ex":
            ex += v
        else:
            dom += v
    # 수출 칸을 하나도 못 읽었으면 '수출 0%'라 하지 않는다(삼성전자 — 해외 매출 표의 꼴이 달라 내수만 잡혔다). 내수 칸이 없고 수출만 있으면 100%(영원무역)
    if not hit or ex <= 0:
        return None
    return {"export": ex, "domestic": dom, "export_pct": ex / (ex + dom) * 100, "src": "매출 절 수출 · 내수 칸"}


PLANT_HEAD = re.compile(r"생산\s*(?:설비|능력|법인|거점|공장)|공장\s*(?:현황|소재지)|소\s*재\s*지")


def plants_from(text):
    """원재료 · 생산설비 절에서 생산설비 소제목 뒤의 나라 · 지역만(원부자재 조달국 표는 그 앞이라 빠진다). 국내는 뺀다."""
    sec = sections(text)["materials"]
    lines = sec.split("\n")
    # 첫 줄은 절 제목('3. 원재료 및 생산설비')이라 건너뛴다 — 안 그러면 원부자재 조달국 표(대만 · 홍콩 · 미국)가 공장으로 잡힌다
    k = next((i for i, ln in enumerate(lines) if i > 0 and PLANT_HEAD.search(ln) and len(ln.strip()) < 60 and not HEAD_RE.match(ln)), None)
    if k is None:
        return []
    # 소제목 바로 뒤 표만 — 다음 소제목('다.' · '(2)')이나 마케팅 사무소 · 유통 법인 표가 나오면 끝(영원무역: 시애틀 · 도쿄 사무소는 공장이 아니다)
    STOP = re.compile(r"^\s*(?:[가-하]\s*\.|\(\s*\d+\s*\)|\d+\s*\.)\s|마케팅|사무소|오피스|연락|유통\s*법인|판매\s*법인")
    body = []
    for ln in lines[k + 1:]:
        if STOP.search(ln) and len(ln.strip()) < 60:
            break
        body.append(ln)
    return [r["name"] for r in regions("\n".join(body)) if r["name"] != "국내"][:4]


# ── 주가가 따라간 것 ─────────────────────────────────────────────────────────────────────────────
def _pearson(xs, ys):
    n = len(xs)
    if n < 6:
        return None
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    syy = sum((y - my) ** 2 for y in ys)
    if sxx <= 1e-10 or syy <= 1e-10:        # 변화가 늘 같은 열(복리 증가 · 상수)은 r 없음 — 부동소수 찌꺼기로 1.0 이 나오지 않게
        return None
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / math.sqrt(sxx * syy)


def quarter_changes(series, lag=4):
    """{분기키 n: 값} → {n: 1년 변화}. 값이 양수면 로그 변화, 아니면(이익 · 적자 섞임) 차이를 절대값 중앙으로 나눈 것."""
    ks = sorted(k for k, v in series.items() if v is not None)
    pos = all(series[k] > 0 for k in ks)
    out = {}
    if not pos:
        base = sorted(abs(series[k]) for k in ks)
        scale = base[len(base) // 2] if base else 1
        scale = scale or 1
    for k in ks:
        p = series.get(k - lag)
        if p is None:
            continue
        v = series[k]
        if pos:
            out[k] = math.log(v / p)
        else:
            out[k] = (v - p) / scale
    return out


def _recent_keys(pxc, sc, window):
    """두 1년 변화가 다 있는 분기 중 주가 마지막 분기에서 window 분기(달력) 안의 것.
    2026-11-19 — 첫 판은 '둘 다 있는 마지막 window 개'라 숫자 열에 빈 해가 있으면 옛 분기를 끌어왔다
    (LS EPS: 2016Q4~2024Q3 이 비어 2013~2016 과 2024~2026 을 한 표본 23개로 묶어 r 0.63)."""
    both = sorted(set(pxc) & set(sc))
    if not both or not pxc:
        return []
    last = max(pxc)
    return [k for k in both if k > last - window]


def followers(px_q, named, min_n=8, window=24):
    """px_q = {분기키: 분기 말 주가}, named = {이름: {분기키: 값}}. 둘 다 1년 변화로 바꾼 뒤 최근 window 분기(달력)에서 피어슨 r.
    r 는 '같이 움직였나'일 뿐 인과가 아니다 — 화면도 그렇게 적는다."""
    pxc = quarter_changes(px_q)
    out = []
    for name, ser in named.items():
        sc = quarter_changes(ser)
        ks = _recent_keys(pxc, sc, window)
        if len(ks) < min_n:
            out.append({"name": name, "r": None, "n": len(ks)})
            continue
        r = _pearson([sc[k] for k in ks], [pxc[k] for k in ks])
        out.append({"name": name, "r": None if r is None else round(r, 2), "n": len(ks)})
    out.sort(key=lambda x: -(abs(x["r"]) if x["r"] is not None else -1))
    return out


def follow_detail(px_q, ser, name=None, window=24, lags=(-2, -1, 0, 1, 2)):
    """주가가 가장 잘 따라간 숫자 하나 — 분기마다 두 1년 변화(그림용, 양수 열은 %, 아니면 절대값 중앙 대비) · 표준화 값 · 앞서고 뒤선 분기별 r.
    lag k > 0 = 숫자가 k 분기 먼저 움직이고 주가가 뒤따른 짝, k < 0 = 주가가 먼저(시장이 앞질러 반영). 같이 움직였다는 것이지 까닭이 아니다."""
    pxc, sc = quarter_changes(px_q), quarter_changes(ser)
    ks = _recent_keys(pxc, sc, window)
    if len(ks) < 8:
        return None
    pos = all(v > 0 for v in ser.values() if v is not None)

    def z(vals):
        m = sum(vals) / len(vals)
        sd = math.sqrt(sum((v - m) ** 2 for v in vals) / len(vals)) or 1.0
        return [round((v - m) / sd, 2) for v in vals]
    pz, xz = z([pxc[k] for k in ks]), z([sc[k] for k in ks])
    pts = [{"q": "%dQ%d" % (k // 4, k % 4 + 1), "px": round((math.exp(pxc[k]) - 1) * 100, 1),
            "x": round((math.exp(sc[k]) - 1) * 100, 1) if pos else round(sc[k], 2), "pz": pz[i], "xz": xz[i]} for i, k in enumerate(ks)]
    lag_r = []
    for L in lags:
        pairs = [(sc[k - L], pxc[k]) for k in ks if (k - L) in sc]
        r = _pearson([a for a, _ in pairs], [b for _, b in pairs]) if len(pairs) >= 8 else None
        lag_r.append({"lag": L, "r": None if r is None else round(r, 2), "n": len(pairs)})
    best = max((x for x in lag_r if x["r"] is not None), key=lambda x: abs(x["r"]), default=None)
    return {"name": name, "pos": pos, "pts": pts, "lags": lag_r, "best": best}


# ── 호재 · 악재 판 ─────────────────────────────────────────────────────────────────────────────
def _row(factor, up, strength, basis, why, quote=None, note=None):
    """up: +1 오르면 호재 · −1 오르면 악재 · 0 양면. strength 1~3. basis: 공시 숫자 · 공시 문장 · 구조에서 추론."""
    return {"factor": factor, "up": up, "strength": max(1, min(3, strength)), "basis": basis, "why": why, "quote": quote, "note": note}


def _year_like(v):
    try:
        return v is not None and float(v).is_integer() and 1990 <= float(v) <= 2100
    except (TypeError, ValueError):
        return False


def clean_materials(mats):
    """원재료 표 줄 → 쓸 줄만(2026-11-19 검토). 버리는 것 — 머리 · 단위 · 주석 · 회사 이름 · 금액이 품목 칸에 온 줄(JUNK_ITEM), 합계 · 소계 줄
    (이름 '원재료계' · '총 매입액' · 같은 부문 앞 두 줄 이상의 합과 같은 금액(±0.5%, 비중이 적혔으면 99% 이상) · 부문 나머지가 50% 넘는데 비중 99.5% 이상),
    단가 표 줄(단위 줄이 '원/Kg' · 해가 적힌 머리 줄 '구분 / 자재명 / 2025' 뒤 전부). 한 부문 비중 합이 105% 넘으면 기간 여럿을 잇달아 적은 표 — 품목마다 첫 줄만."""
    out = []
    for m in mats:
        nm = (m.get("item") or "").strip()
        if not nm or m.get("price"):
            continue
        if (HDR_WORD.match(nm) or HDR_WORD.match(m.get("segment") or "")) and _year_like(m.get("amt")):
            break                                 # 해가 적힌 머리 줄 — 그 뒤는 가격 추이 표(대양전기공업 '구분 / 자재명 / 2025')
        if SUBTOT_ITEM.match(nm) or JUNK_ITEM.search(nm) or HDR_WORD.match(nm):
            continue
        out.append(m)
    keep, run = [], {}
    for m in out:                                 # 합계 줄 — 부문마다 표 순서로 앞 줄들을 더해 맞대 본다
        sg, a, p = m.get("segment"), m.get("amt"), m.get("pct")
        r = run.setdefault(sg, [0.0, 0])
        if a and r[1] >= 2 and abs(a - r[0]) <= 0.005 * a and (p is None or p >= 99):
            run[sg] = [0.0, 0]                    # 같은 부문 이름의 다음 표는 새로 센다
            continue
        r[0] += a or 0
        r[1] += 1
        keep.append(m)
    seg_pct = {}
    for m in keep:
        seg_pct[m.get("segment")] = seg_pct.get(m.get("segment"), 0) + (m.get("pct") or 0)
    seen, res = set(), []
    for m in keep:
        sg = m.get("segment")
        if seg_pct[sg] > 105:                     # 지엔씨에너지 '발전기 300%' · 한국전력 '화력 576%' — 같은 품목이 기간마다 되풀이(부문 합 줄 거르기보다 먼저: 셋 다 100% 면 셋 다 빠졌다)
            k = (sg, re.sub(r"\s+", "", m["item"]))
            if k in seen:
                continue
            seen.add(k)
        res.append(m)
    seg_pct = {}
    for m in res:
        seg_pct[m.get("segment")] = seg_pct.get(m.get("segment"), 0) + (m.get("pct") or 0)
    return [m for m in res if not ((m.get("pct") or 0) >= 99.5 and seg_pct[m.get("segment")] - m["pct"] >= 50)]   # LG전자 '기타 100%'(부문 합) — 엘앤에프 'NCM外 99.5%' 홀로는 남는다


def _materials_rows(materials, risk, op_ttm=None, rev_ttm=None, rev_ref=None, mat_months=None, cap=4, mat_text=None, mat_year=None, ttm_year=None, mat_src=None):
    """원재료 표 → 호재 · 악재 줄(넷까지). '기타' · 매입 출처('국내' · '수입') 줄은 요인이 아니다 · 같은 원자재로 묶이는 줄은 한 줄(인화정공: 부문 표마다 '강판' · '소재(단조강/주강/주철)' → 철강 세 줄이던 것).
    2026-11-19 — ① 구매 부품(조립품 · PCB · 반제품 · 외주 · 모듈 · 센서 · 칩)은 원자재와 따로 한 줄, 세기 1: 거래소 시세가 없는 협력사 단가라 '강한 악재'로 올리지 않는다(LS 'MAIN Ass'y' 90%가 세기 3이던 것)
    ② 한 칸에 원자재 여럿('은, 동, 철, 알루미늄, 전기강판 등')은 묶음 한 줄 ③ 금액이 있으면 원재료 표 매입 합계 중 몫으로 줄 세워 넷까지(첫 판은 표 순서 앞 넷이라 LS 전기동 3,434억이 빠졌다)
    ④ 표 단위를 보고서 「(단위 : 백만원)」 줄에서 읽으면(mat_text = 그 보고서 「사업의 내용」, mat_units) '값이 10% 오르면 원가가 연 얼마 — 영업이익의 몇 %'와 그 크기로 세기(15% 이상 3 · 5% 이상 2).
    단위를 못 읽었거나(외화 · 단위 줄 없음) 표 합이 같은 기간 매출의 1.5배를 넘거나 표가 TTM 해보다 두 해 넘게 낡았으면(mat_year < ttm_year − 1) 금액 영향은 비운다 — 낡은 표는 세기 1.
    ⑤ 합계 · 소계 · 머리 · 단위 · 주석 줄과 단가 표 줄은 clean_materials 가 먼저 뺀다. 금액이 없으면 옛 규칙(부문 표 안 비중, 같은 표는 더하고 표끼리는 큰 쪽, 100% 상한)."""
    risk = risk or {}
    mats = [dict(m) for m in (materials or []) if (m.get("item") or "").strip()]
    if mat_text:
        for m, u in zip(mats, mat_units(mat_text, mats)):
            m.update(u)
    mats = clean_materials(mats)
    with_amt = [m for m in mats if m.get("amt")]
    by_amt = len(with_amt) >= 2 and len(with_amt) >= 0.7 * len(mats)
    scale = False                                 # 줄마다 원 배수를 안다
    if by_amt:
        if all(isinstance(m.get("unit"), float) and m["unit"] > 0 for m in with_amt):
            scale = True
        elif len({m.get("unit_txt") for m in with_amt}) > 1:
            by_amt = False                        # 표마다 단위가 다르고 일부를 못 읽었다(외화 표 섞임) — 금액을 한 자로 못 잰다
    # 금액 없는 줄(단위도 없다)은 0 — 첫 판은 0 × None 으로 조립이 멈췄다(케이티앤지 · KBI메탈)
    amt_of = (lambda m: (m["amt"] * m["unit"]) if m.get("amt") else 0.0) if scale else (lambda m: m.get("amt") or 0)
    tot = sum(amt_of(m) for m in with_amt) if by_amt else 0.0       # '기타' · 출처 줄도 매입이라 분모에 든다
    months = mat_months if mat_months and 1 <= mat_months <= 12 else None
    stale = bool(mat_year and ttm_year and int(mat_year) < int(ttm_year) - 1)
    sane = scale and not (rev_ref and rev_ref > 0 and tot > 1.5 * rev_ref)
    units = sorted({m["unit"] for m in with_amt}) if scale else []
    unit_name = " · ".join(UNIT_NAME.get(u, "%g원" % u) for u in units)
    dairy = any(DAIRY_RX.search("%s %s" % (m.get("item") or "", m.get("segment") or "")) for m in mats)
    seg_tot = {}
    for m in mats:
        seg_tot[m.get("segment")] = seg_tot.get(m.get("segment"), 0) + (m.get("pct") or 0)
    groups = {}
    for i, m in enumerate(mats):
        nm = m["item"].strip()
        if OTHER_ITEM.match(nm) or ORIGIN_ITEM.match(nm):
            continue
        if is_part(nm):
            lab, cms, kind = "구매 부품 · 조립품 단가 ↑", [], "part"
        else:
            cms = commodities_of(nm)
            if dairy and "유가·나프타" in cms and "원유" in nm and not re.search(r"나프타|석유|벙커|경유|휘발유|천연가스|LNG|LPG|유가", nm):
                cms = list(dict.fromkeys("우유·축산" if x == "유가·나프타" else x for x in cms))     # 유업체의 '원유'는 우유다
            if len(cms) >= 2:
                lab, kind = "원자재 묶음(%s) 가격 ↑" % " · ".join(SHORT_CM.get(x, x) for x in cms[:4]), "basket"
            elif cms:
                lab, kind = "%s 가격 ↑" % cms[0], "one"
            else:
                lab, kind = "원재료 '%s' 가격 ↑" % _short_item(nm), "raw"
        g = groups.setdefault(lab, {"kind": kind, "cms": cms, "ms": [], "i": i})
        g["ms"].append(m)
    for g in groups.values():
        if by_amt:
            g["amt"] = sum(amt_of(m) for m in g["ms"])
            g["w"] = g["amt"] / tot * 100 if tot else 0
        else:
            seg_pct = {}
            for m in g["ms"]:                # 같은 표(부문) 안은 더하고, 부문 표끼리는 분모가 달라 더하지 않고 큰 쪽. 비중 합이 105%를 넘는 부문은 비중 칸을 못 믿는다
                if m.get("pct") and seg_tot.get(m.get("segment"), 0) <= 105:
                    seg_pct[m.get("segment")] = seg_pct.get(m.get("segment"), 0) + m["pct"]
            g["w"] = min(100.0, max(seg_pct.values())) if seg_pct else None
    ranked = sorted(groups.items(), key=lambda kv: (-(kv[1]["w"] or 0), kv[1]["i"]))[:cap]
    ranked.sort(key=lambda kv: (kv[1]["kind"] == "part", -(kv[1]["w"] or 0), kv[1]["i"]))     # 시세가 있는 원자재를 부품보다 위에
    rows = []
    for lab, g in ranked:
        ms, kind, w = g["ms"], g["kind"], g["w"]
        na = {}
        for j, m in enumerate(ms):                # 이름은 금액 큰 순(같으면 표 순서) — '전기동 등 · 동'
            k = m["item"].strip()
            a, j0 = na.get(k, (0.0, j))
            na[k] = (a + (m.get("amt") or 0), j0)
        names = [k for k, _ in sorted(na.items(), key=lambda kv: (-kv[1][0], kv[1][1]))]
        nm_txt = " · ".join(_short_item(n, 26) for n in names[:4]) + (" 외 %d" % (len(names) - 4) if len(names) > 4 else "")
        impact = None
        if by_amt and sane and months and kind != "part" and g["amt"] and not stale:
            yr = g["amt"] * 12 / months * 0.10                              # 값 10% ↑ → 연 원가 증가(원)
            impact = {"won": yr, "unit": unit_name, "months": months, "share": round(w, 1),
                      "op_pct": round(yr / op_ttm * 100, 1) if op_ttm and op_ttm > 0 else None,
                      "rev_pct": round(yr / rev_ttm * 100, 2) if rev_ttm and rev_ttm > 0 else None,
                      "op_neg": op_ttm is not None and op_ttm <= 0}
        head = nm_txt if kind == "part" else ("한 칸에 함께 적힌 원자재 " + nm_txt) if kind == "basket" else ("주요 원재료" + ((" " + nm_txt) if kind != "raw" else ""))
        if by_amt and w:                          # 원재료 표 매입 합계 중 몫 — 지주사 표는 한 사업만 적기도 해 '회사 전체'라 하지 않는다(SK IT 서비스 표)
            s1 = head + " — 원재료 표 매입 합계의 %s%%." % (("%.1f" % w) if w < 1 else "%d" % round(w))
        elif w:                                   # 옛 꼴(부문 표 안 비중)
            s1 = head + " (매입의 %d%%) —" % round(w)
        else:
            s1 = head + " —"
        if kind == "part":
            strength = 1
            why = s1 + " 거래소 시세가 있는 원자재가 아니라 협력사와 정하는 단가라 날마다 볼 값이 없다. 원가율 추이 · 협력사 단가 인상 뉴스로 본다."
        else:
            if impact and impact["op_pct"] is not None:
                p = impact["op_pct"]
                strength = 3 if p >= 15 else 2 if p >= 5 else 1
            elif impact and impact["rev_pct"] is not None:                 # 적자 회사 — 영업이익 대신 매출에 견준다(10% 이익률 회사의 15% · 5% 와 같은 자리)
                p = impact["rev_pct"]
                strength = 3 if p >= 1.5 else 2 if p >= 0.5 else 1
            else:
                strength = 1 if stale else 3 if (w or 0) >= 30 else 2 if (w or 0) >= 10 else 1
            pc = lambda v: "0.1% 미만" if v < 0.05 else ("%.1f%%" % v) if v < 10 else "%d%%" % round(v)     # 다우기술 '영업이익의 0.0%' 이던 것
            if impact and impact["op_pct"] is not None:
                s2 = " 값이 10%% 오르면 원가가 연 %s 늘어난다 — 최근 4분기 영업이익의 %s." % (won(impact["won"]), pc(impact["op_pct"]))
            elif impact and impact["rev_pct"] is not None:
                s2 = " 값이 10%% 오르면 원가가 연 %s 늘어난다 — 최근 4분기 매출의 %s(%s)." % (
                    won(impact["won"]), pc(impact["rev_pct"]), "영업이익이 적자라 매출에 견줬다" if impact["op_neg"] else "영업이익 자료가 없어 매출에 견줬다")
            elif impact:
                s2 = " 값이 10%% 오르면 원가가 연 %s 늘어난다." % won(impact["won"])
            else:
                s2 = " 값이 오르면 원가가 올라 이익률이 깎인다."
            why = s1 + s2 + (" 어느 것이 얼마인지는 보고서가 나누지 않았다." if kind == "basket" else "") + " 제품값에 얼마나 빨리 옮기느냐가 관건."
        notes = []
        if len(ms) > 1:
            notes.append("원재료 표 %d줄을 한 요인으로 묶었다" % len(ms))
        if impact:
            notes.append("%s표 · 단위 %s(보고서 단위 줄) · %s" % ((mat_src + " ") if mat_src else "", impact["unit"], "연간" if months == 12 else "%d개월 누적을 1년으로 늘림" % months))
        elif by_amt and kind != "part" and w:
            notes.append("%s표%s — 금액 영향은 비웠다" % ((mat_src + " ") if mat_src else "",
                         "가 오래됐다(최근 4분기와 두 해 넘게 차이)" if stale else " 단위를 못 읽었다(외화 · 단위 줄 없음)" if not scale else
                         " 합이 같은 기간 매출보다 훨씬 커 단위가 의심스럽다" if not sane else " 기간을 모른다"))
        elif stale and kind != "part":
            notes.append("%s표 — 오래된 표라 세기를 낮췄다" % ((mat_src + " ") if mat_src else ""))
        pats = [dict(COMMODITY).get(c) for c in g["cms"]]
        iq = next((x["s"] for x in risk.get("input", []) if any(p_ and re.search(p_, x["s"], re.I) for p_ in pats)
                   or any(n[:4] and n[:4] in x["s"] for n in names)), None)
        r = _row(lab, -1, strength, "공시 숫자" if w else "공시 문장", why, iq, " · ".join(notes) or None)
        r["kind"] = kind
        if impact:
            r["impact"] = impact
        if by_amt and w:
            r["share"] = round(w, 1)
        rows.append(r)
    return rows


def drivers(export_pct=None, materials=None, fx_sens=None, risk=None, net_debt_ratio=None, backlog=None, regions_=None,
            product_index=None, competitors=None, customers=None, plants=None, op_ttm=None, rev_ttm=None, rev_ref=None, mat_months=None, self_names=None,
            mat_text=None, mat_year=None, ttm_year=None, mat_src=None):
    """요인별 방향 — 규칙은 여기 적힌 대로이고 회사마다 숫자만 다르다.
    export_pct: 수출 비중 % · materials: [{item, pct, amt, segment}] · fx_sens: fx_sensitivity() · risk: risk_sentences() · net_debt_ratio: 순차입금 ÷ 매출(TTM, 비율)
    backlog: {value, ratio} · regions_: regions() · product_index: {name, chg12} 업종 수출물가 · competitors: 문장 목록 · customers: [{name, country, pct, seg, basis, scope}] · plants: [나라]
    op_ttm · rev_ttm: 최근 4분기 영업이익 · 매출(원) · rev_ref: 원재료 표와 같은 기간 매출(단위 검산) · mat_months: 원재료 표 기간(달, 연간 12) · self_names: 이 회사 이름들(국문 · 영문 · 약자 바꿈)
    mat_text: 원재료 표가 나온 보고서의 「사업의 내용」(단위 줄 읽기) · mat_year · ttm_year: 원재료 표 해 · 최근 4분기 해(낡은 표 가르기) · mat_src: '2025 사업보고서' 처럼 표 출처"""
    rows = []
    risk = risk or {}
    fxq = next((x["s"] for x in risk.get("fx", [])), None)
    sens = [x for x in (fx_sens or []) if x["kind"] == "fx"]
    # 원/달러
    if export_pct is not None:
        if export_pct >= 50:
            rows.append(_row("원/달러 환율 ↑ (원화 약세)", +1, 3 if export_pct >= 70 else 2, "공시 숫자",
                             "매출의 %d%%가 수출 — 달러로 받은 돈을 원화로 바꾸면 더 많아진다. 단, 수입 원재료 · 해외 공장 비용은 반대로 는다." % round(export_pct),
                             fxq, "주석 민감도 발췌 참고" if sens else None))
        elif export_pct <= 20:
            rows.append(_row("원/달러 환율 ↑ (원화 약세)", -1, 2, "공시 숫자",
                             "매출의 %d%%만 수출 — 수입 원재료 · 외화 부채가 있으면 비용 쪽이 더 커진다." % round(export_pct), fxq))
        else:
            rows.append(_row("원/달러 환율 ↑ (원화 약세)", 0, 1, "공시 숫자",
                             "수출 %d%% · 내수 %d%% — 수출 쪽 이익과 수입 원가가 맞선다. 주석의 민감도 숫자로 어느 쪽이 큰지 본다." % (round(export_pct), round(100 - export_pct)), fxq))
    elif fxq:
        rows.append(_row("원/달러 환율 ↑ (원화 약세)", 0, 1, "공시 문장", "수출 비중 숫자를 못 읽었다 — 회사가 위험관리 절에 적은 문장으로 본다.", fxq))
    # 금리
    if net_debt_ratio is not None:
        if net_debt_ratio > 0.15:
            rows.append(_row("금리 ↑", -1, 3 if net_debt_ratio > 0.5 else 2, "공시 숫자",
                             "순차입금이 연 매출의 %d%% — 금리가 오르면 이자비용이 늘어 이익을 깎는다." % round(net_debt_ratio * 100)))
        elif net_debt_ratio < -0.15:
            rows.append(_row("금리 ↑", +1, 1, "공시 숫자", "빚보다 현금이 연 매출의 %d%%만큼 많다 — 이자수익이 늘지만 본업보다 작다." % round(-net_debt_ratio * 100)))
        else:
            rows.append(_row("금리 ↑", 0, 1, "공시 숫자", "순차입금이 매출 대비 ±15% 안 — 금리는 이 회사 손익을 크게 흔들지 않는다 (고객의 경기 쪽 영향은 따로)."))
    rq = next((x["s"] for x in risk.get("rate", [])), None)
    if rq and not any(r["factor"] == "금리 ↑" for r in rows):
        rows.append(_row("금리 ↑", 0, 1, "공시 문장", "차입 구조 숫자를 못 읽었다 — 회사 문장으로 본다.", rq))
    # 원재료 · 구매 부품
    rows.extend(_materials_rows(materials, risk, op_ttm=op_ttm, rev_ttm=rev_ttm, rev_ref=rev_ref, mat_months=mat_months,
                                mat_text=mat_text, mat_year=mat_year, ttm_year=ttm_year, mat_src=mat_src))
    # 제품 가격(업종 수출물가)
    if product_index and product_index.get("chg12") is not None:
        rows.append(_row("제품 값 ↑ (업종 수출물가 지수)", +1, 2, "공시 밖 통계",
                         "%s 수출물가(한국은행) 최근 1년 %+.1f%% — 같은 업종 제품값이 오르면 매출 · 이익률이 먼저 움직인다. 이 회사 제품값과는 다를 수 있다." % (product_index.get("name", ""), product_index["chg12"])))
    # 수주
    if backlog and backlog.get("value"):
        rows.append(_row("수주 잔고 ↑", +1, 2, "공시 숫자",
                         "수주잔고 %s — 앞으로 매출이 될 주문. 잔고가 늘면 다음 분기 매출의 바닥이 올라간다." % backlog.get("text", "")))
    # 지역 · 교역
    tq = next((x["s"] for x in risk.get("trade", [])), None)
    regs = [r for r in (regions_ or []) if r["name"] != "국내"][:3]
    # 고객 나라 — '해외' · '한국' 처럼 뭉뚱그린 칸은 나라가 아니다(첫 판 '고객 비중 해외 40% · 한국 18%'). 이름에 나라가 박힌 고객만 이름에서 읽고,
    # 자기 해외 판매 법인('LS ELECTRIC AMERICA INC.')은 그 나라 매출의 통로라 나라 몫에는 넣되 그렇다고 적는다
    # 부문 표의 고객 비중(basis '부문' — LS ELECTRIC AMERICA 는 전력인프라 부문 매출의 31%)은 회사 매출 몫이 아니라 따로 적고 세기에 넣지 않는다.
    # 한 표(scope · 부문)의 비중 합이 105%를 넘으면 비중 칸에 금액이 들어간 표다(하이트진로 '매출액 39 · 비율 0.04' 가 39% · 합 140%) — 버린다
    cust_c, seg_c, via_self, grp = {}, {}, set(), {}
    for c in customers or []:
        k = (c.get("scope"), c.get("seg"))
        grp[k] = grp.get(k, 0) + (c.get("pct") or 0)
    for c in customers or []:
        if not c.get("pct") or grp.get((c.get("scope"), c.get("seg")), 0) > 105:
            continue
        ctry = c.get("country")
        if ctry and not GENERIC_COUNTRY.match(ctry):
            ctry = country_of_name(ctry) or ctry          # '사우디' → 중동 · 'USA' → 미국 — 지역 이름과 같은 말로
        else:
            ctry = country_of_name(c.get("name"))
        if not ctry or ctry in ("국내", "한국", "대한민국"):
            continue
        if c.get("basis") == "부문" or c.get("seg"):
            sk = (c.get("seg") or "부문", ctry)
            seg_c[sk] = seg_c.get(sk, 0) + c["pct"]
        else:
            cust_c[ctry] = cust_c.get(ctry, 0) + c["pct"]
        if is_self_name(c.get("name"), self_names):
            via_self.add(ctry)
    if regs or cust_c or seg_c:
        ctop = max(cust_c, key=cust_c.get) if cust_c else None
        # 이름과 숫자가 같은 나라를 가리키게 — 고객 비중이 10% 넘는 나라가 있으면 그 나라, 아니면 보고서에 가장 자주 적힌 지역(슈피겐 '미국 쪽 … 유럽 32%' 이던 것)
        top = ctop if (ctop and cust_c[ctop] >= 10) else regs[0]["name"] if regs else ctop or max(seg_c, key=seg_c.get)[1]
        big = cust_c.get(top, 0) >= 30
        pct_s = lambda v: "1% 미만" if v < 0.5 else "%d%%" % round(v)
        via = lambda k: "(자기 현지 법인 경유)" if k in via_self else ""
        cust_txt = " · ".join("%s %s%s" % (k, pct_s(v), via(k)) for k, v in sorted(cust_c.items(), key=lambda kv: -kv[1])[:3])
        seg_txt = " · ".join("%s 부문 매출 중 %s %s%s" % (sg, k, pct_s(v), via(k)) for (sg, k), v in sorted(seg_c.items(), key=lambda kv: -kv[1])[:2])
        rows.append(_row("%s 쪽 관세 · 규제 · 경기 악화" % top, -1, 3 if big else 2, "공시 숫자" if big else "공시 문장",
                         ("보고서에 가장 자주 적힌 해외 지역 — " + " · ".join("%s %d회" % (r["name"], r["n"]) for r in regs) if regs else "해외 고객 나라") +
                         ((" · 매출 고객 비중 " + cust_txt) if cust_txt else "") + ((" · " + seg_txt) if seg_txt else "") +
                         ". 그 지역의 관세 · 규제 · 경기가 이 회사 매출에 바로 닿는다.", tq))
    if plants:
        rows.append(_row("생산국(%s) 정치 · 임금 · 전력 불안" % " · ".join(plants[:3]), -1, 1, "공시 문장",
                         "공장이 있는 나라의 사정이 원가와 납기를 흔든다 — 해당 나라 뉴스가 이 회사 뉴스다."))
    # 경쟁
    cq = next((s for s in (competitors or []) if re.search(r"중국|가격\s*경쟁|저가", s)), None)
    if cq:
        rows.append(_row("경쟁사(특히 중국) 가격 인하", -1, 2, "공시 문장", "회사 스스로 가격 경쟁 위험을 적었다 — 경쟁사 증설 · 덤핑 뉴스가 악재 쪽.", cq))
    # 수요
    dq = next((x["s"] for x in risk.get("demand", [])), None)
    if dq:
        rows.append(_row("최종 수요(경기 · 소비) ↑", +1, 2, "공시 문장", "회사가 적은 수요 변수 — 경기 · 소비 지표가 이 회사 매출을 앞서 움직인다.", dq))
    return rows


def josa(word, a="은", b="는"):
    """받침 있으면 a(은 · 이 · 을), 없으면 b(는 · 가 · 를). 한글이 아니면 b."""
    ch = (word or "").rstrip()[-1:]
    if not ch or not ("가" <= ch <= "힣"):
        return b
    return a if (ord(ch) - 0xAC00) % 28 else b


def summary_line(name, segs, customers=None, export_pct=None, regions_=None, plants=None):
    """한 줄 — '{회사}는 {부문1}(비중)로 돈을 번다 · 주 고객 … · 수출 …%'. 숫자가 없으면 그 조각을 뺀다."""
    parts = []
    if segs:
        top = sorted(segs, key=lambda s: -s["pct"])[:3]
        parts.append(name + josa(name) + " " + " · ".join("%s %d%%" % (s["name"], round(s["pct"])) for s in top) + "로 매출을 올린다")
    else:
        parts.append(name + "의 매출 구성은 보고서 표를 못 읽었다 — 아래 개요 원문으로")
    if customers:
        cs = [c["name"] for c in customers if c.get("kind") == "named" and not c.get("self")][:3]
        if cs:
            parts.append("주요 고객 " + " · ".join(cs))
    if export_pct is not None:
        parts.append("수출 %d%%" % round(export_pct))
    if plants:
        parts.append("공장 " + " · ".join(plants[:3]))
    return ". ".join(parts) + "."
