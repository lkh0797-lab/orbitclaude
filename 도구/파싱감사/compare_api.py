# -*- coding: utf-8 -*-
"""파싱 감사 A 비교 — audit_api_result.json(파서 vs DART API) → 사실마다 맞음 · 근접 · 틀림 · 놓침 + 틀린 사례 목록."""
import io, json, os, re, sys, math

HERE = os.path.dirname(os.path.abspath(__file__))


def nk(s):
    """이름 키 — API 이름 칸의 각주 숫자('권재진1' · '김성우주12' · '김대영주1')와 한글 이름 옆 영문 표기('변재훈BYUNJAYHOON')는 뗀다."""
    t = re.sub(r"[\s()（）*·.,]|주\)|\(주\)", "", s or "")
    t = re.sub(r"(?:주\d+|\d+)+$", "", t)
    if re.search(r"[가-힣]", t):
        t = re.sub(r"[A-Za-z]+", "", t)
    return t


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
    R = json.load(io.open(os.path.join(HERE, "audit_api_result.json"), encoding="utf-8"))
    stat = {k: {"n": 0, "ok": 0, "near": 0, "wrong": 0, "miss": 0, "extra": 0} for k in ("emp", "exec_reg", "exec_ceo", "owner_self", "owner_total", "shares")}
    bad = {k: [] for k in stat}
    for x in R:
        P, T = x["parser"], x["truth"]
        tag = "%s %s" % (x["co"], x["stamp"])

        def num(key, p, t, tol_near, tol_ok=0.0):
            s = stat[key]
            if t is None:
                if p is not None:
                    s["extra"] += 1
                return
            s["n"] += 1
            if p is None:
                s["miss"] += 1
                bad[key].append((tag, p, t))
                return
            d = abs(p - t)
            if d <= tol_ok:
                s["ok"] += 1
            elif d <= tol_near:
                s["near"] += 1
                bad[key].append((tag, p, t))
            else:
                s["wrong"] += 1
                bad[key].append((tag, p, t))
        t_emp = T.get("emp")
        num("emp", P.get("emp"), t_emp, (t_emp or 0) * 0.02)
        to, po = T.get("owner"), P.get("owner")
        num("owner_self", (po or {}).get("self"), (to or {}).get("self"), 0.1, 0.011)
        num("owner_total", (po or {}).get("total"), (to or {}).get("total"), 0.1, 0.011)
        num("shares", P.get("shares"), T.get("shares"), (T.get("shares") or 0) * 0.001)
        te, pe = T.get("exec"), P.get("exec")
        for key, fld in (("exec_reg", "reg"), ("exec_ceo", "ceo")):
            s = stat[key]
            if not te or not te.get(fld) and fld == "reg":
                if pe and pe.get(fld):
                    s["extra"] += 1
                continue
            s["n"] += 1
            if not pe:
                s["miss"] += 1
                bad[key].append((tag, None, te.get(fld)))
                continue
            a, b = {nk(v) for v in pe.get(fld) or []}, {nk(v) for v in te.get(fld) or []}
            if a == b:
                s["ok"] += 1
            elif a and b and len(a & b) / max(len(a | b), 1) >= 0.8:
                s["near"] += 1
                bad[key].append((tag, sorted(a - b), sorted(b - a)))
            else:
                s["wrong"] += 1
                bad[key].append((tag, sorted(a - b), sorted(b - a)))
    out = {}
    for k, s in stat.items():
        n = s["n"]
        lo, hi = wilson(s["ok"], n)
        out[k] = dict(s, exact_pct=round(100 * s["ok"] / n, 1) if n else None, exact_ci=[lo, hi],
                      usable_pct=round(100 * (s["ok"] + s["near"]) / n, 1) if n else None)
        print("%-12s n=%3d 맞음 %3d 근접 %3d 틀림 %3d 놓침 %3d (API 없음·파서만 %d) — 정확 %s%% [%s~%s] · 근접 포함 %s%%"
              % (k, n, s["ok"], s["near"], s["wrong"], s["miss"], s["extra"], out[k]["exact_pct"], lo, hi, out[k]["usable_pct"]))
    io.open(os.path.join(HERE, "audit_api_compare.json"), "w", encoding="utf-8").write(json.dumps({"stat": out, "bad": bad}, ensure_ascii=False, indent=1))
    if "-v" in sys.argv:
        for k, rows in bad.items():
            print("\n==", k, len(rows))
            for r in rows[:40]:
                print("  ", json.dumps(r, ensure_ascii=False)[:260])


if __name__ == "__main__":
    main()
