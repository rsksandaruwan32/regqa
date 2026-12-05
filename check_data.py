import json, glob, collections
rows = []
for f in sorted(glob.glob("data/records-*.jsonl")):
    for line in open(f, encoding="utf-8"):
        if line.strip():
            rows.append(json.loads(line))
print("records:", len(rows))
print("keys:", list(rows[0].keys()))
c = collections.Counter((r.get("task"), r.get("answerable")) for r in rows)
for k, v in sorted(c.items(), key=lambda x: str(x)):
    print(k, v)
ps = [len(str(r.get("answer", ""))) for r in rows if r.get("task") == "purpose_summary"]
if ps:
    print("purpose_summary answer length: min", min(ps), "max", max(ps), "over 500:", sum(p > 500 for p in ps))
bad = sum(1 for r in rows if "\x00" in json.dumps(r, ensure_ascii=False) or "\\u0000" in json.dumps(r))
print("records with null characters:", bad)
ids = collections.Counter((r.get("task"), r.get("question")) for r in rows)
print("duplicate questions:", sum(1 for v in ids.values() if v > 1))
