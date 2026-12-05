import datetime, json, pathlib, subprocess, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from regqa import config, pipeline, release
from regqa.store import Store

FILL = "filler text " * 60


def doc(no, date, eff, docket, correction=None, typ="Rule"):
    return {"document_number": no, "title": f"Air Plan Update {no}", "type": typ, "action": "Final rule.",
            "abstract": f"This rule {no} updates state plan requirements for ozone and makes technical corrections.",
            "publication_date": date, "effective_on": eff, "comments_close_on": None,
            "agencies": [{"name": "Environmental Protection Agency"}], "cfr_references": [{"title": 40, "part": 52}],
            "docket_ids": [docket], "correction_of": correction, "html_url": f"https://example.test/{no}",
            "raw_text_url": f"https://example.test/raw/{no}"}


DOCS = [doc("2026-00001", "2026-09-01", "2026-10-01", "EPA-HQ-OAR-2026-0001"),
        doc("2026-00002", "2026-10-01", "2026-11-01", "EPA-HQ-OAR-2026-0002"),
        doc("2026-00003", "2026-11-01", "2026-12-01", "EPA-HQ-OAR-2026-0003"),
        doc("2026-00004", "2026-11-20", "2026-12-04", "EPA-HQ-OAR-2026-0004")]


def text_for(d):
    eff = datetime.date.fromisoformat(d["effective_on"])
    base = (f"AGENCY: Environmental Protection Agency. ACTION: Final rule. SUMMARY: {d['abstract']} "
            f"DATES: This rule is effective on {eff.strftime('%B')} {eff.day}, {eff.year}. Contact Jane Roe, jane.roe@epa.gov, 202-555-0123. "
            f"Docket ID No. {d['docket_ids'][0]}. 40 CFR part 52 is amended. ")
    if d["document_number"] == "2026-00002":
        base = base.replace("effective on", "published on")
    return base + FILL


class Fake:
    def json(self, url):
        return {"results": DOCS, "next_page_url": None}

    def get(self, url):
        no = url.rsplit("/", 1)[1]
        d = next(x for x in DOCS if x["document_number"] == no)
        return "<pre>" + text_for(d) + "</pre>"


def setup(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    cfg = config.load()
    cfg["quality"]["min_task_records"] = 1
    cfg["release"]["min_new_records"] = 1
    cfg["multihop"]["min_earlier"] = 2
    cfg["slices"]["min_records"] = 1
    return cfg, datetime.datetime(2026, 12, 4, 10, 0, 0)


def test_end_to_end(tmp_path, monkeypatch):
    cfg, now = setup(tmp_path, monkeypatch)
    res = pipeline.run(cfg, Store("."), Fake(), now)
    assert res["records_added"] >= 20
    assert pipeline.run(cfg, Store("."), Fake(), now)["records_added"] == 0
    recs = list(Store(".").records())
    ids = {r["id"] for r in recs}
    assert "2026-00001:effective_date" in ids
    assert "2026-00002:effective_date" not in ids
    assert "2026-00001:comment_deadline_absent" in ids
    assert all("@" not in r["context"] and "555-0123" not in r["context"] for r in recs)
    rel = release.build(cfg, Store("."), now, out_root="release")
    assert rel["released"] and pathlib.Path(rel["zip"]).exists()
    man = json.loads(next(pathlib.Path("release").glob("regqa-*/manifest.json")).read_text(encoding="utf-8"))
    assert "prior_amendment_multihop" in man["by_task"], (man["by_task"], list(Store(".").index()))
    assert man["unanswerable_records"] > 0, man
    latest = json.loads(pathlib.Path("release/LATEST.json").read_text(encoding="utf-8"))
    roles = [p["role"] for p in latest["products"]]
    assert roles[0] == "full" and "slice" in roles and roles[-1] == "sample"
    assert next(p for p in latest["products"] if p["role"] == "sample")["price_cents"] == 0


def test_superseded_excluded_and_eval(tmp_path, monkeypatch):
    cfg, now = setup(tmp_path, monkeypatch)
    DOCS[2]["correction_of"] = "https://www.federalregister.gov/api/v1/documents/2026-00001"
    try:
        pipeline.run(cfg, Store("."), Fake(), now)
        rel = release.build(cfg, Store("."), now, out_root="release")
    finally:
        DOCS[2]["correction_of"] = None
    d = pathlib.Path("release") / f"regqa-{now.strftime('%Y.%m.%d')}"
    recs = [json.loads(l) for f in ("train", "dev", "test") for l in open(d / f"{f}.jsonl", encoding="utf-8")]
    assert not any(r["source"]["document_number"] == "2026-00001" and r["task"] != "prior_amendment_multihop" for r in recs)
    pathlib.Path("gold.jsonl").write_text("".join(json.dumps(r) + "\n" for r in recs), encoding="utf-8")
    pathlib.Path("pred.jsonl").write_text("".join(json.dumps({"id": r["id"], "output": r["output"]}) + "\n" for r in recs), encoding="utf-8")
    out = subprocess.run([sys.executable, str(d / "evaluate.py"), "gold.jsonl", "pred.jsonl"], capture_output=True, text=True).stdout
    assert "exact_match=1.000" in out and "abstention_accuracy" in out


def test_allocation():
    b = pipeline.allocate(["A", "B"], {"A": {"docs": 100, "records": 500}, "B": {"docs": 100, "records": 5}}, 100, 0.15)
    assert b["A"] > b["B"] >= 1


def test_publish_gates(tmp_path, monkeypatch):
    from regqa import publish
    cfg, now = setup(tmp_path, monkeypatch)
    pathlib.Path("LICENSE_TERMS.md").write_text("TODO", encoding="utf-8")
    pathlib.Path("SAMPLE_TERMS.md").write_text("TODO", encoding="utf-8")
    store = Store(".")
    pipeline.run(cfg, store, Fake(), now)
    release.build(cfg, Store("."), now, out_root="release")
    monkeypatch.setenv("GUMROAD_ACCESS_TOKEN", "x")
    monkeypatch.setenv("HF_TOKEN", "x")
    cfg["hf"]["repo_id"] = "me/ds"
    msg = publish.publish(cfg, Store("."))
    assert "gumroad blocked" in msg and "hf blocked" in msg


def test_clean_removes_nul_rulers_boilerplate():
    from regqa.text import clean
    raw = ("<pre>Rules and Regulations \x00====== \x00This section of the FEDERAL REGISTER contains regulatory documents \x00having general "
           "applicability. The Code of Federal Regulations is sold by the Superintendent of Documents. \x00______ DATES: effective on June 1, 2026.</pre>")
    out = clean(raw)
    assert "\x00" not in out and "=====" not in out and "This section of the FEDERAL" not in out
    assert "effective on June 1, 2026" in out
