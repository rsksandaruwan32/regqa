import json, glob, sys, collections, os
d = sys.argv[1]
man = json.load(open(glob.glob(os.path.join(d, "**", "manifest.json"), recursive=True)[0], encoding="utf-8"))
print("records", man["records"], "unanswerable", man["unanswerable_records"])
print("by_split", man["by_split"])
print("by_task", man["by_task"])
rows = []
for f in glob.glob(os.path.join(d, "**", "*.jsonl"), recursive=True):
    if os.path.basename(f) in ("train.jsonl", "dev.jsonl", "test.jsonl"):
        rows += [json.loads(l) for l in open(f, encoding="utf-8") if l.strip()]
print("rows read", len(rows))
ps = [len(r["output"]) for r in rows if r["task"] == "purpose_summary"]
print("purpose_summary max length", max(ps) if ps else None)
print("null chars", sum("\x00" in json.dumps(r) or "\\u0000" in json.dumps(r) for r in rows))
seen = collections.defaultdict(set)
for r in rows:
    seen[r["instruction"]].add(r["split"])
print("questions in more than one split", sum(len(v) > 1 for v in seen.values()))
for t in ("comment_deadline_absent", "effective_date_absent"):
    ex = [r for r in rows if r["task"] == t][:4]
    for r in ex:
        print("=" * 60, t, r["source"]["document_number"], r["source"]["type"])
        print(r["instruction"][:160])
        print(r["context"][:700])
