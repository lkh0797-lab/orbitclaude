export const meta = {
  name: 'verify-read-v6-round4',
  description: 'Round 4: adjudicate read v6 parser/change-detector differences vs v4 on a FRESH sample against source DART text, plus one fresh code review',
  phases: [
    { title: 'Adjudicate', detail: 'one agent per diff slice, reads source text' },
    { title: 'Review', detail: 'fresh adversarial review of the final diff' },
  ],
}

const DIR = 'C:\\Users\\lkh07\\AppData\\Local\\Temp\\claude\\G---------Claude---\\c7bfd7a8-cda0-46d1-9beb-860673e8217d\\scratchpad'
const SLICES = args && args.slices ? args.slices : ['capex', 'order', 'mat', 'prod', 'exec', 'people', 'ledger_exec', 'ledger_capex', 'ledger_mat', 'ledger_misc']

const SCHEMA = {
  type: 'object',
  properties: {
    items: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          id: { type: 'string' },
          verdict: { type: 'string', enum: ['new_right', 'old_right', 'both_wrong', 'both_ok', 'unclear'] },
          truth: { type: 'string', description: 'what the source text actually says, short, with the values' },
          cause: { type: 'string', description: 'if a version is wrong: the concrete mechanism (which cell/line, which rule)' },
          where: { type: 'string', description: 'file name + line numbers you checked' },
        },
        required: ['id', 'verdict', 'truth', 'cause', 'where'],
      },
    },
    patterns: { type: 'array', description: 'recurring failure patterns of the NEW version (pattern, count, example ids, suggested fix)', items: { type: 'string' } },
  },
  required: ['items', 'patterns'],
}

const REVIEW_SCHEMA = {
  type: 'object',
  properties: {
    findings: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          where: { type: 'string' },
          defect: { type: 'string' },
          scenario: { type: 'string', description: 'concrete real-report input and wrong output (company, stamp, values)' },
          severity: { type: 'string', enum: ['high', 'medium', 'low'] },
          regression_vs_v4: { type: 'boolean' },
        },
        required: ['where', 'defect', 'scenario', 'severity', 'regression_vs_v4'],
      },
    },
    clean: { type: 'array', items: { type: 'string' }, description: 'areas you checked and found clean' },
  },
  required: ['findings', 'clean'],
}

const RULES = `What changed old(v4) → new(read v6, after three verification rounds):
A. Parsing. (1) A paren-only line ('(단시간근로자)', '(감사위원)', '(본 인)', '(당기분)', '(오산)') no longer ends tables unless the next line is a unit/기준일 line, prose, or a numbered heading. (2) Short quarterly sections with '기재하지 않습니다' are kept when they have ≥8 content cells and ≥3 value cells. (3) Text facts: an omission sentence = not reported; '해당사항이 없어 기재를 생략' = none. (4) Header cells: a paren second line, a '및 …' continuation and unit tails '(%)' join the previous header; '공사수익', '미청구공사', '초과청구공사' are numeric order columns; '기본 도급금액' is the amount; a table whose header stops at an unknown NUMERIC column ('중량(KG)') followed by '비 고' is skipped. (5) '십억원' = 1e9.
B. Exec: rows after '신규 선임된 … 아래와 같습니다' / '선임 후보' / post-기준일 captions ('※ 결산일이후 변동사항', '… 이후 제출일 현재까지 신규선임 및 퇴임 임원 현황') are dropped. CEO: a CEO word preceded by a company marker (㈜/(주)/주식회사) in the duty cell means ANOTHER company's CEO ('(주)효성 회장 및 대표이사'); a short second duty line '대표이사' (LG유플러스 '㈜LG유플러스 CEO' / '대표이사') counts. 담당업무 '사외이사' → 사외. Footnoted names ('임종룡주1)') are read; a row is dropped when ITS OWN clause of a footnote (from its name up to another listed director's name or a '…하고/…하였으며' boundary) says 사임/퇴임/임기만료 — '대표이사 사임' (only the CEO post) does not drop it — or a '(퇴임)' cell. Owner: split relation '최대주주' / '(본 인)' joined; name second line '(등기)' skipped; owner names compared without parenthetical qualifiers; a name that only extends the old one ('엘아이지' → '엘아이지넥스원') IS a change (only '외 N인'-type tails or cut fragments count as the same); a '계' row ≥99.5% whose holder rows sum far below it is not read (total = None).
C. Capacity/util: total rows, rows whose current-period cell is '-', fixed-asset roll-forward rows and 산출근거 notes are not products; paren qualifiers ('(오산)', '(일반제 등)') stay in product keys; tables under '(2) 생산능력의 산출근거' / '② 산출방법' / '(나) 평균가동시간' are skipped until the next 생산능력/가동률/생산실적 heading; a row with one number followed by '-' columns ('동결건조 | 77 | - | -') is a product row. Change detector: if ≥3 products all change by exactly the period multiple the comparison is skipped.
D. Capex blocks: '6)' heading includes its '(1)' / '(2)' sub-tables; the block stops at a repeated same-number heading ('4. 향후 투자계획' then '4. 매출…'), at a '[○○부문]' line followed by a restarted 가나다/number heading, and at a bullet company divider ('○ 유니온스틸', '▶ JW생명과학'); ALL capex blocks in 사업의 내용 are read (per-subsidiary '(2) 설비의 신설ㆍ매입 계획 등'). Rows: paren second lines join the previous label ('보수 유지 (노후설비 교체외)'); when the period cell is the first cell of a blank-line group, the name comes from the preceding number-less group ('6도크 이지스함 소나' / 'DOCK RECESS'); date-led status cells ('2018.12.31/투자종료'), aging buckets ('7~12개월'), currency cells ('JPY') are not names; '2)' and '2020년 및' are not amounts; groups whose only numbers are bare years are not rows; name tiers: name > effect/category word > asset type/region/'기타' > cell repeated across rows; within one report a later row with EXACTLY the same amount (≥3 significant digits) as an earlier row is dropped. Change detector: no '투자 새로 적힘' for generic names; rows still listed in the current report never count as a rename partner; near-name (≤2 edits vs seen, ≤3 vs a disappeared partner row, amount within 2x) compares digit-preserving keys and needs the first two characters equal; a name contained in / ≥50% similar to a seen or disappeared name with amount within 5% is the same investment; a row whose other unique name cell equals a disappeared/seen row name, or whose name equals an earlier row's other name cell (amount within 2x), is the same investment; a disappeared partner row with the same amount (±0.5%) is a rename (sig ≥3 digits, or names ≥40% similar, or the disappeared name generic).
E. Orders: a paren-only label line joins the previous label; a 수주 section that says contracts are not listed one by one has no contract list; in tables that leave empty cells blank (no '-'), a short number run (≥3) is placed where 기초 + 신규 − 수익 = 기말 holds at exactly one offset, and number runs separated only by blank lines are merged into one row (one blank line = one empty cell) when the identity holds; stray numbers are never names/parties; '이전사업' is not a date word.
F. Materials: item-cell paren second lines join the item; label cells ending with ',' or '/' (or a lone '/') join the next cell; a supplier cell split over two lines is one value (overflow tail cells fold into the supplier column when they look like suppliers); a '매입액(비율)' table whose data has '38,678' / '(98.4)' lines reads amount and pct separately; the pct-basis guard (sums differ >1.8x with similar row counts) applies only when one side's pct sum exceeds 105%.`

const CONTEXT = `You are adjudicating differences between two versions of a parser that reads Korean DART periodic reports and a change detector built on it. Decide, item by item, which version matches the SOURCE TEXT. Be skeptical of both; verify by reading the actual report. Do not modify any project file. Use python -X utf8.

Data layout: G:\\내 드라이브\\Claude\\주식\\기업추적\\기업추적_수집\\<회사_코드>\\<YYYY-MM>_<보고서종류>_<접수번호>\\NN_<섹션>.txt, one table cell per line, blank lines unreliable, cells may be split over two lines. Sections: I 회사의 개요, II 사업의 내용 (원재료, 생산능력/가동률, 설비 투자, 수주, 주요계약), VII 주주, VIII 임원·직원, IX 계열회사. ls the folder; Grep -n inside ONE file or Read with offset. NEVER grep -r / find over 기업추적_수집. Ledger items: the report folder starts with the stamp, no '정정', latest 접수번호; the partner is the previous report (stock facts: exec, capex, order, mat new rows/suppliers, owner) or the same kind one year earlier (flow facts: capa, util, rnd, mat pct). Helper you may import: G:\\내 드라이브\\Claude\\주식\\기업추적\\도구\\파싱감사\\probe_facts.py (texts_of(report_dir), and M = the live 보고서사실 module: M.extract(texts, stamp), M.compare(rows)). The pre-change module is ${DIR}\\oldmod\\old_mod.py; ${DIR}\\oldmod\\series_chk.py <company prefix> <fact> <from-year> <to-year> prints old/new change items per report.

${RULES}

Verdict meanings. Parser-output items (old/new = parser output JSON, possibly truncated): new_right = new matches the source and old does not; old_right = old matches and new does not (REGRESSION); both_wrong; both_ok (both acceptable, e.g. only a key/label renaming that stays stable across reports, or equally partial); unclear (say why). For key changes, judge whether the new key identifies the right row and stays the same across consecutive reports. Change-ledger items (change = '새로 생김' added by new / '사라짐' removed by new): new_right = an added alert is a REAL change in the source, or a removed alert was FALSE; old_right = the added alert is FALSE, or the removed alert was REAL. Check both the report and its partner. A capex alert that is the second alert for the same investment (plan row earlier, now the in-progress row with the same amount / the plan's name in another cell) counts as FALSE.

Work through every item in your slice (a random sample, max 2 per company; the slice file gives totals). Record concrete values and line numbers. Then list recurring NEW-version error patterns with counts and a suggested fix.`

phase('Adjudicate')
const results = await parallel([
  ...SLICES.map(s => () =>
    agent(`${CONTEXT}\n\nYour slice file (read it first): ${DIR}\\v4r_${s}.json`, { label: `verify4:${s}`, phase: 'Adjudicate', schema: SCHEMA })),
  () => agent(`Review the FINAL version (read v6) of a Korean DART report parser and change detector for correctness bugs, adversarially. Report only real defects with a concrete failure scenario on REAL reports (company, stamp, values) — no style notes.

Diff vs the last commit: ${DIR}\\review_v6.diff (read first). Full module: G:\\내 드라이브\\Claude\\주식\\기업추적\\보고서사실.py. Tests: G:\\내 드라이브\\Claude\\주식\\기업추적\\tests\\test_보고서사실.py. Pre-change module: ${DIR}\\oldmod\\old_mod.py; old-vs-new harness scripts in ${DIR}\\oldmod (ab.py, scan_two.py, series_chk.py <company prefix> <fact> <from-year> <to-year> prints old/new change items per report).

${RULES}

Three previous reviews and three adjudication rounds found and the author fixed (among others): owner prefix names (LIG아큐버), capex near names of rows coexisting in the same report (한국가스공사, POSCO홀딩스), the mat pct-sum guard on partial tables (디아이), other-company CEO duty cells without '겸' (효성티앤씨, GS리테일), footnotes naming a predecessor and a successor (알테오젠), capacity sub-tables (유나이티드제약), post-기준일 board tables (LG화학, POSCO), owner '계' rows of 100% (산일전기), capex block overruns (대동, 삼천리, 동국홀딩스, JW홀딩스), blank-cell order tables (세아홀딩스), split supplier cells (삼성중공업). Look for NEW problems introduced by the latest changes, especially: (1) the capex multi-block reading and tight block stops (bullet divider lines, same-number headings, '[○○부문]') — blocks that now stop too early or read non-capex tables; (2) capex name tiers / orphan-name groups / paren joins producing names that flip between consecutive reports (false '투자 새로 적힘'); (3) the capex rename guards (alts, containment ±5%, digit-preserving near names, same-amount within report) suppressing REAL new investments; (4) the order identity fit and blank-line merge placing numbers in wrong columns or merging two rows; (5) the material continuation join (',' '/') and supplier fold merging cells of different columns; (6) the owner '계' row check and _same_owner; (7) the CEO duty rule (company marker before CEO word) losing this company's own CEO; (8) the footnote clause rule and the post-기준일 caption cut (NEW_EXEC_RE) cutting real current directors; (9) the capacity calc-mode skip and one-number rows. Data: G:\\내 드라이브\\Claude\\주식\\기업추적\\기업추적_수집 (never grep -r over it). Use python -X utf8. Do not modify project files.`,
    { label: 'review4:final-diff', phase: 'Review', schema: REVIEW_SCHEMA }),
])
const names = [...SLICES, 'review']
return results.map((r, i) => ({ slice: names[i], result: r }))
