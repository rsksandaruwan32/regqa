import json, glob, sys, os, re
d = sys.argv[1]
rows = []
for f in glob.glob(os.path.join(d, "**", "*.jsonl"), recursive=True):
    if os.path.basename(f) in ("train.jsonl", "dev.jsonl", "test.jsonl"):
        rows += [json.loads(l) for l in open(f, encoding="utf-8") if l.strip()]
M = r"(January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2},\s+\d{4}"
pat = {
 "comment_deadline_absent": re.compile(r"(comment|submit)[^.]{0,120}(by|before|until|no later than)[^.]{0,40}" + M, re.I),
 "effective_date_absent": re.compile(r"effective[^.]{0,60}" + M, re.I),
}
for t, p in pat.items():
    rs = [r for r in rows if r["task"] == t]
    bad = [r for r in rs if p.search(r["context"])]
    print(t, "total", len(rs), "suspicious", len(bad))
    for r in bad[:4]:
        m = p.search(r["context"])
        print("  ", r["source"]["document_number"], "|", r["context"][max(0, m.start()-40):m.end()+20])
print("unredacted phone-like", sum(bool(re.search(r"\d{3}-\d{3}-\s?\d{4}", r["context"])) for r in rows))
