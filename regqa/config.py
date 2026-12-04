import json, os, pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent


def load(path=None):
    p = pathlib.Path(path) if path else ROOT / "config.json"
    cfg = json.loads(p.read_text(encoding="utf-8"))
    if os.environ.get("REGQA_MAX_DOCS"):
        cfg["source"]["per_run_max_docs"] = int(os.environ["REGQA_MAX_DOCS"])
    return cfg
