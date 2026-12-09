# -*- coding: utf-8 -*-
"""파싱 감사 A — 보고서사실의 직원 수 · 등기임원 · 대표이사 · 최대주주 지분 · 발행주식총수를 DART 정기보고서 주요정보 API 값과 맞댄다.
audit_api.py <표본 수> [씨앗]. 읽기 · API 조회만(응답은 scratch 캐시). 키는 설정.dart_api_key() — 찍지 않는다."""
import io, json, os, random, re, sys, time

BASE = r"G:\내 드라이브\Claude\주식\기업추적"
ROOT = os.path.join(BASE, "기업추적_수집")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
sys.path.insert(0, HERE)
import requests  # noqa
import 설정  # noqa
import 보고서사실 as F  # noqa
from probe_facts import texts_of  # noqa

DART = "https://opendart.fss.or.kr/api"
KEY = 설정.dart_api_key()
CACHE = os.path.join(HERE, "audit_api_cache")
REPRT = {"03": "11013", "06": "11012", "09": "11014", "12": "11011"}


def corp_of():
    data = open(os.path.join(BASE, ".cache", "CORPCODE.xml"), "rb").read().decode("utf-8", errors="replace")
    out = {}
    for m in re.finditer(r"<list>(.*?)</list>", data, re.S):
        b = m.group(1)
        s = re.search(r"<stock_code>(.*?)</stock_code>", b, re.S)
        c = re.search(r"<corp_code>(.*?)</corp_code>", b, re.S)
        if s and s.group(1).strip():
            out[s.group(1).strip()] = c.group(1).strip()
    return out


def api(ep, corp, year, reprt):
    os.makedirs(CACHE, exist_ok=True)
    p = os.path.join(CACHE, "%s_%s_%s_%s.json" % (ep, corp, year, reprt))
    if os.path.exists(p):
        return json.load(io.open(p, encoding="utf-8"))
    for _ in range(3):
        try:
            r = requests.get("%s/%s.json" % (DART, ep), timeout=60, params={"crtfc_key": KEY, "corp_code": corp, "bsns_year": str(year), "reprt_code": reprt})
            js = r.json()
            break
        except Exception:
            time.sleep(2)
            js = {}
    time.sleep(0.15)
    if js.get("status") in ("000", "013"):
        json.dump(js, io.open(p, "w", encoding="utf-8"), ensure_ascii=False)
    return js


def num(s):
    s = (s or "").replace(",", "").strip()
    if s in ("", "-"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


TOT = re.compile(r"^(?:합\s*계|총\s*계|계|전\s*체|소\s*계)$")


def truth_emp(js):
    rows = js.get("list") or []
    if not rows:
        return None
    tot = [num(r.get("sm")) for r in rows if TOT.match((r.get("fo_bbm") or "").strip()) and TOT.match((r.get("sexdstn") or "").strip() or "계")]
    tot = [x for x in tot if x]
    if tot:
        return max(tot)
    parts = [num(r.get("sm")) for r in rows if not TOT.match((r.get("fo_bbm") or "").strip()) and not TOT.match((r.get("sexdstn") or "").strip())]
    parts = [x for x in parts if x]
    return sum(parts) if parts else None


def truth_exec(js):
    rows = js.get("list") or []
    if not rows:
        return None
    reg, ceo = [], []
    for r in rows:
        g = (r.get("rgist_exctv_at") or "").replace(" ", "")
        nm = re.sub(r"\s+", "", r.get("nm") or "")
        if not nm or "미등기" in g or not g:
            continue
        reg.append(nm)
        u = (r.get("ofcps") or "") + "|" + (r.get("chrg_job") or "")
        if "대표" in u and "사외" not in g and not re.search(r"후보|추천", u):
            ceo.append(nm)
    return {"reg": sorted(set(reg)), "ceo": sorted(set(ceo))}


def truth_owner(js):
    rows = [r for r in (js.get("list") or []) if "보통" in (r.get("stock_knd") or "") or "의결권" in (r.get("stock_knd") or "")]
    if not rows:
        return None
    self_ = [num(r.get("trmend_posesn_stock_qota_rt")) for r in rows if re.search(r"본인|최대주주$", (r.get("relate") or "").replace(" ", ""))]
    tot = [num(r.get("trmend_posesn_stock_qota_rt")) for r in rows if TOT.match((r.get("nm") or "").strip())]
    parts = [num(r.get("trmend_posesn_stock_qota_rt")) for r in rows if not TOT.match((r.get("nm") or "").strip())]
    return {"self": next((x for x in self_ if x is not None), None),
            "total": (tot[0] if tot and tot[0] is not None else (round(sum(x for x in parts if x), 2) if parts else None))}


def truth_shares(js):
    for r in js.get("list") or []:
        if "보통" in (r.get("se") or ""):
            return num(r.get("istc_totqy"))
    return None


def sample(n, seed):
    rnd = random.Random(seed)
    cos = sorted(d for d in os.listdir(ROOT) if os.path.isdir(os.path.join(ROOT, d)) and re.search(r"_\d{6}$", d))
    out, tries = [], 0
    while len(out) < n and tries < n * 20:
        tries += 1
        co = rnd.choice(cos)
        cdir = os.path.join(ROOT, co)
        reps = [d for d in os.listdir(cdir) if re.match(r"^20(1[6-9]|2[0-6])-(03|06|09|12)_\S+?_\d{14}$", d) and "정정" not in d
                and os.path.exists(os.path.join(cdir, d, "_완료.txt"))]
        if not reps:
            continue
        d = rnd.choice(sorted(reps))
        if (co, d) not in [(a, b) for a, b in out]:
            out.append((co, d))
    return out


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 150
    seed = int(sys.argv[2]) if len(sys.argv) > 2 else 20261030
    cmap = corp_of()
    res = []
    for co, d in sample(n, seed):
        stock = co.rsplit("_", 1)[1]
        corp = cmap.get(stock)
        stamp = d[:7]
        year, rc = stamp[:4], REPRT[stamp[5:7]]
        rdir = os.path.join(ROOT, co, d)
        try:
            facts = F.extract(texts_of(rdir), stamp, corp=co.rsplit("_", 1)[0])
        except Exception as e:
            facts = {"_err": repr(e)[:200]}
        t = {}
        if corp:
            t["emp"] = truth_emp(api("empSttus", corp, year, rc))
            t["exec"] = truth_exec(api("exctvSttus", corp, year, rc))
            t["owner"] = truth_owner(api("hyslrSttus", corp, year, rc))
            t["shares"] = truth_shares(api("stockTotqySttus", corp, year, rc))
        p = {"emp": (facts.get("emp") or {}).get("v"),
             "exec": {"reg": sorted(re.sub(r"\s+", "", x["name"]) for x in (facts.get("exec") or {}).get("rows") or []),
                      "ceo": sorted(re.sub(r"\s+", "", x) for x in (facts.get("exec") or {}).get("ceo") or [])} if facts.get("exec") else None,
             "owner": {"self": (facts.get("owner") or {}).get("self"), "total": (facts.get("owner") or {}).get("total"),
                       "name": (facts.get("owner") or {}).get("name")} if facts.get("owner") else None,
             "shares": (facts.get("shares") or {}).get("v")}
        res.append({"co": co, "rep": d, "stamp": stamp, "corp": corp, "parser": p, "truth": t, "err": facts.get("_err")})
        print(co, stamp, "ok" if corp else "no corp", flush=True)
    json.dump(res, io.open(os.path.join(HERE, "audit_api_result.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("saved", len(res))


if __name__ == "__main__":
    main()
