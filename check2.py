import json, glob, collections
rows = []
for f in sorted(glob.glob("data/records-*.jsonl")):
    for line in open(f, encoding="utf-8"):
        if line.strip():
            rows.append(json.loads(line))
g = collections.defaultdict(list)
for r in rows:
    g[(r["task"], r["instruction"])].append(r)
for k, v in g.items():
    if len(v) > 1:
        print(k[0], [ (r["id"], r["split"], r["chash"][:8], r["output"][:40]) for r in v])
        print(k[1][-120:])
        print("-" * 50)
ps = [len(r["output"]) for r in rows if r["task"] == "purpose_summary"]
print("purpose_summary length min/max/over500:", min(ps), max(ps), sum(p > 500 for p in ps))
print("source keys:", rows[0]["source"])
print("verification:", rows[0]["verification"])