# -*- coding: utf-8 -*-
"""파싱 감사 C — 본문재무(보고서 본문 재무제표 표 읽기)를 DART 전체재무제표 API 원장(.cache/fin)과 맞댄다.
audit_fin.py <표본 수> [씨앗]. 같은 회사 · 해 · 보고서 · 연결(CFS)에서 핵심 계정 7개(자산 · 부채 · 자본총계, 매출액, 영업이익, 당기순이익, 기본 EPS).
본문 줄은 태그가 없어 회사가 쓴 계정 이름(API 의 account_nm 과 같은 원문 이름)으로 짝짓는다. 읽기만."""
import glob, io, json, os, random, re, sys, math

BASE = r"G:\내 드라이브\Claude\주식\기업추적"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import 본문재무 as BF  # noqa

KEYS = {"자산총계": ("BS", r"^ifrs(?:-full)?_Assets$"), "부채총계": ("BS", r"^ifrs(?:-full)?_Liabilities$"), "자본총계": ("BS", r"^ifrs(?:-full)?_Equity$"),
        "매출액": ("IS", r"^ifrs(?:-full)?_Revenue$"), "영업이익": ("IS", r"^dart_OperatingIncomeLoss$"),
        "당기순이익": ("IS", r"^ifrs(?:-full)?_ProfitLoss$"), "EPS": ("IS", r"^ifrs(?:-full)?_BasicEarningsLossPerShare$")}


def nm(s):
    s = re.sub(r"^[\s\dIVXⅠ-Ⅻ.()가-하]{0,6}[.)]\s*", "", s or "")
    return re.sub(r"[\s()（）\[\]·.,\-]|\(주\d*\)", "", s)


def val(s):
    try:
        return float(str(s).replace(",", ""))
    except (TypeError, ValueError):
        return None


def wilson(k, n):
    if not n:
        return (None, None)
    z = 1.96
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (round(100 * (c - h), 1), round(100 * (c + h), 1))


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 150
    seed = int(sys.argv[2]) if len(sys.argv) > 2 else 20261030
    files = [p for p in glob.glob(os.path.join(BASE, ".cache", "fin", "*_CFS.json")) if re.search(r"_(201[6-9]|202[0-2])_", os.path.basename(p))]
    rnd = random.Random(seed)
    rnd.shuffle(files)
    stat = {k: {"n": 0, "ok": 0, "near": 0, "wrong": 0, "miss": 0} for k in KEYS}
    bad, used, none_cnt, tried = [], 0, 0, 0
    for p in files:
        if used >= n:
            break
        try:
            api = json.load(io.open(p, encoding="utf-8"))
        except Exception:
            continue
        if api.get("status") != "000" or not api.get("list"):
            continue
        corp, year, reprt = os.path.basename(p).split("_")[:3]
        if not BF.report_dirs(corp, int(year), reprt):
            continue                                   # 그 보고서 원문을 모아 두지 않은 회사
        tried += 1
        try:
            txt = BF.statement(corp, int(year), reprt, "CFS")
        except Exception as e:
            txt = {"status": "err", "list": [], "err": repr(e)[:120]}
        if txt.get("status") == "none" or not txt.get("list"):
            none_cnt += 1
            continue
        used += 1
        trows = txt["list"]
        for key, (sj, rx) in KEYS.items():
            a = next((r for r in api["list"] if re.match(rx, r.get("account_id") or "") and (r.get("sj_div") in (sj, "CIS") if sj == "IS" else r.get("sj_div") == sj)), None)
            if not a or val(a.get("thstrm_amount")) is None:
                continue
            s = stat[key]
            s["n"] += 1
            want = nm(a.get("account_nm"))
            t = next((r for r in trows if nm(r.get("account_nm")) == want and (r.get("sj_div") in ("IS", "CIS") if sj == "IS" else r.get("sj_div") == sj)), None)
            av, tv = val(a.get("thstrm_amount")), (val(t.get("thstrm_amount")) if t else None)
            if tv is None and any(val(r.get("thstrm_amount")) == av for r in trows
                                  if (r.get("sj_div") in ("IS", "CIS") if sj == "IS" else r.get("sj_div") == sj)):
                s["ok"] += 1                               # 이름은 달라도('수익(매출액)' / '매출액') 같은 표에 같은 값이 있다
                s.setdefault("ok_by_value", 0)
                s["ok_by_value"] += 1
                continue
            if tv is None:
                s["miss"] += 1
                bad.append((key, corp, year, reprt, a.get("account_nm"), av, None))
            elif av == tv:
                s["ok"] += 1
            elif av and abs(av - tv) <= abs(av) * 0.001:
                s["near"] += 1
                bad.append((key, corp, year, reprt, a.get("account_nm"), av, tv))
            else:
                s["wrong"] += 1
                bad.append((key, corp, year, reprt, a.get("account_nm"), av, tv))
    print("보고서 %d 건 시도 · 본문 표 읽힘 %d · 못 읽음(빈 결과) %d" % (tried, used, none_cnt))
    for k, s in stat.items():
        lo, hi = wilson(s["ok"], s["n"])
        print("%-6s n=%3d 맞음 %3d 근접 %2d 틀림 %2d 짝 못 찾음 %2d — 정확 %s%% [%s~%s]" % (k, s["n"], s["ok"], s["near"], s["wrong"], s["miss"],
                                                                     round(100 * s["ok"] / s["n"], 1) if s["n"] else None, lo, hi))
    io.open(os.path.join(HERE, "audit_fin_result.json"), "w", encoding="utf-8").write(json.dumps({"stat": stat, "bad": bad, "tried": tried, "used": used,
                                                                                              "none": none_cnt}, ensure_ascii=False, indent=1))
    for b in bad[:30]:
        print("  ", b)


if __name__ == "__main__":
    main()
