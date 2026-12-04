import json, pathlib


class Store:
    def __init__(self, root="."):
        self.root = pathlib.Path(root)
        self.data = self.root / "data"
        self.statedir = self.root / "state"
        self.data.mkdir(exist_ok=True)
        self.statedir.mkdir(exist_ok=True)
        self.sf = self.statedir / "state.json"
        self.state = json.loads(self.sf.read_text(encoding="utf-8")) if self.sf.exists() else {}
        self.seen_f = self.statedir / "seen_docs.txt"
        self.idx = self.data / "cfr_index.jsonl"

    def save(self):
        self.sf.write_text(json.dumps(self.state, indent=1), encoding="utf-8", newline="\n")

    def seen_docs(self):
        return set(self.seen_f.read_text(encoding="utf-8").split()) if self.seen_f.exists() else set()

    def mark_seen(self, doc_no):
        with open(self.seen_f, "a", encoding="utf-8", newline="\n") as f:
            f.write(doc_no + "\n")

    def records(self):
        for p in sorted(self.data.glob("records-*.jsonl")):
            with open(p, encoding="utf-8") as f:
                for line in f:
                    if line.strip():
                        yield json.loads(line)

    def known_keys(self):
        ids, hashes = set(), set()
        for r in self.records():
            ids.add(r["id"]); hashes.add(r["chash"])
        return ids, hashes

    def append(self, rows):
        by = {}
        for r in rows:
            by.setdefault((r["source"]["publication_date"] or "unknown")[:7], []).append(r)
        for month, rs in by.items():
            with open(self.data / f"records-{month}.jsonl", "a", encoding="utf-8", newline="\n") as f:
                for r in rs:
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")

    def index(self):
        if self.idx.exists():
            with open(self.idx, encoding="utf-8") as f:
                for line in f:
                    if line.strip():
                        yield json.loads(line)

    def index_keys(self):
        return {(e["t"], e["p"], e["doc"]) for e in self.index()}

    def append_index(self, entries):
        with open(self.idx, "a", encoding="utf-8", newline="\n") as f:
            for e in entries:
                f.write(json.dumps(e, ensure_ascii=False) + "\n")
