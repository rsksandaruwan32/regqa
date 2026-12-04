"""Print readable examples. Usage: python tools/show.py [how_many] [task_name]"""
import glob, json, random, sys

n = int(sys.argv[1]) if len(sys.argv) > 1 else 8
only = sys.argv[2] if len(sys.argv) > 2 else None
rows = [json.loads(l) for f in glob.glob("data/records-*.jsonl") for l in open(f, encoding="utf-8")]
if only:
    rows = [r for r in rows if r["task"] == only]
random.seed(1)
for r in random.sample(rows, min(n, len(rows))):
    ctx, hit = r["context"], r["verification"].get("matched_text") or ""
    i = ctx.lower().find(hit.lower()) if hit and not hit.startswith("(") else -1
    snip = ctx[max(0, i - 200): i + len(hit) + 200] if i >= 0 else ctx[:400]
    print("TASK     :", r["task"], "| answerable:", r["answerable"])
    print("QUESTION :", r["instruction"][:200])
    print("ANSWER   :", r["output"][:200])
    print("MATCHED  :", hit)
    print("CONTEXT  : ...", snip, "...")
    print("-" * 70)
