# -*- coding: utf-8 -*-
"""판정 워크플로 저널들에서 판정을 모아 audit_adj_verdicts.json(같은 adj_id 는 나중 것)."""
import io, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
W = r"C:/Users/lkh07/.claude/projects/G---------Claude---/c7bfd7a8-cda0-46d1-9beb-860673e8217d/subagents/workflows"


def main():
    runs = sys.argv[1:]
    got = {}
    for r in runs:
        p = os.path.join(W, r, "journal.jsonl")
        if not os.path.exists(p):
            continue
        for ln in io.open(p, encoding="utf-8"):
            d = json.loads(ln)
            if d.get("type") != "result":
                continue
            res = d.get("result") or d.get("value") or d.get("output")
            if isinstance(res, str):
                try:
                    res = json.loads(res)
                except Exception:
                    res = None
            for v in (res or {}).get("verdicts") or []:
                got[v["adj_id"]] = v
    io.open(os.path.join(HERE, "audit_adj_verdicts.json"), "w", encoding="utf-8").write(json.dumps(list(got.values()), ensure_ascii=False, indent=1))
    all_ids = {a["adj_id"] for a in json.load(io.open(os.path.join(HERE, "audit_adj.json"), encoding="utf-8"))}
    print("verdicts", len(got), "missing", sorted(all_ids - set(got)))


if __name__ == "__main__":
    main()
