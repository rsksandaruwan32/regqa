import collections, datetime, hashlib, html, json, pathlib, re, shutil, zipfile

from .tasks import first_sentence, split_of
from .text import redact

DATE_STATUS = {"effective_date": ("in_effect", "upcoming"), "comment_deadline": ("closed", "open")}


def eligible_tasks(cfg, stats):
    q, ok = cfg["quality"], []
    for name, s in stats.items():
        if name.startswith("_") or not s["attempted"]:
            continue
        rate_ok = name.endswith("_absent") or s["passed"] / s["attempted"] >= q["min_pass_rate"]
        if s["passed"] >= q["min_task_records"] and rate_ok:
            ok.append(name)
    return ok


def multihop(cfg, store, superseded, now_iso):
    mh = cfg.get("multihop", {})
    if not mh.get("enabled"):
        return []
    groups = collections.defaultdict(dict)
    for e in store.index():
        if e["doc"] not in superseded and e["date"]:
            groups[(e["t"], e["p"])][e["doc"]] = e
    rows = []
    for (t, p), docs in groups.items():
        es = sorted(docs.values(), key=lambda e: (e["date"], e["doc"]))
        for i in range(len(es) - 1, max(mh["min_earlier"] - 1, len(es) - 1 - mh["max_pairs_per_group"]), -1):
            cur, prev = es[i], es[i - 1]
            earlier = es[max(0, i - 1 - mh["distractors"]): i - 1]
            dates = [x["date"] for x in earlier] + [prev["date"], cur["date"]]
            if len(set(dates)) != len(dates):
                continue
            cands = earlier + [prev]
            ctx = f'[{cur["doc"]} | published {cur["date"]}] {cur["snippet"]}\n\nCandidate earlier documents:\n' + "\n".join(
                f'[{c["doc"]} | published {c["date"]} | {c["title"]}] {c["snippet"]}' for c in cands)
            out = f'{prev["doc"]} ("{prev["title"]}", published {prev["date"]})'
            q = (f'Document {cur["doc"]} ("{cur["title"]}", published {cur["date"]}) affects {t} CFR part {p}. '
                 "Among the candidate earlier documents, which one most recently affected the same part? Give its document number first.")
            rows.append({
                "id": f'{cur["doc"]}:prior_amendment:{t}-{p}', "task": "prior_amendment_multihop", "answerable": True,
                "split": split_of(cur["doc"], cfg["splits"]), "instruction": q, "context": ctx, "output": out,
                "source": {"document_number": cur["doc"], "type": "Derived", "publication_date": cur["date"],
                           "url": cur["url"], "agencies": []},
                "verification": {"method": "computed_from_corpus_index", "matched_text": prev["doc"], "passed": True},
                "redactions": 0,
                "provenance": {"license_basis": "US federal government works (17 USC 105)", "retrieved_utc": now_iso,
                               "context_sha256": hashlib.sha256(ctx.encode()).hexdigest()},
                "chash": hashlib.sha256(("prior" + out + ctx).encode()).hexdigest()})
    return rows


def collect(cfg, store, now):
    state = store.state
    ok = set(eligible_tasks(cfg, state.get("stats", {})))
    sup = state.get("superseded", {})
    base = []
    for r in store.records():
        if r["task"] not in ok:
            continue
        if r["task"] == "purpose_summary":
            short = first_sentence(r["output"])
            if not short:
                continue
            r = dict(r, output=short)
        base.append(r)
    kept = [r for r in base if r["source"]["document_number"] not in sup]
    mh = multihop(cfg, store, sup, now.isoformat() + "Z")
    if len(mh) < cfg["quality"]["min_task_records"]:
        mh = []
    rows = kept + mh
    rows = [dict(r, context=redact(r['context'])[0]) if r.get('context') else r for r in rows]
    return rows, len(base) - len(kept)


def decide(cfg, n_records, state, now):
    last = state.get("last_release") or {}
    new = n_records - last.get("records", 0)
    days = (now.date() - datetime.date.fromisoformat(last["date"])).days if last.get("date") else 10 ** 6
    r = cfg["release"]
    if new <= 0:
        return False, f"no new eligible records ({n_records} total)"
    if new >= r["min_new_records"] or days >= r["max_days_between"]:
        return True, f"{new} new records, {days if days < 10 ** 6 else 'n/a'} days since last release"
    return False, f"waiting: {new}/{r['min_new_records']} new records, {days} days since last release"


def price_cents(cfg, recs):
    p = cfg["pricing"]
    base = p["base_cents"] + int(p["per_1k_records_cents"] * len(recs) / 1000)
    kinds = {r["task"] for r in recs}
    bonus = 1.0 + 0.15 * len(kinds & {"prior_amendment_multihop", "comment_deadline_absent", "effective_date_absent"})
    return min(p["cap_cents"], int(base * bonus))


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def export(r, today):
    o = {k: v for k, v in r.items() if k != "chash"}
    if r["task"] in DATE_STATUS and r["output"][:4].isdigit():
        done, pending = DATE_STATUS[r["task"]]
        o["status_as_of_release"] = done if r["output"] <= today.isoformat() else pending
    return o


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:40] or "x"


def package(cfg, recs, key, name, version, now, out_root, n_superseded, role, price):
    dname = f"regqa-{version}" + ("" if key == "full" else f"-{key}")
    d = pathlib.Path(out_root) / dname
    d.mkdir(parents=True, exist_ok=True)
    files = {}
    for split in cfg["splits"]:
        p = d / f"{split}.jsonl"
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            for r in recs:
                if r["split"] == split:
                    f.write(json.dumps(export(r, now.date()), ensure_ascii=False) + "\n")
        files[p.name] = p
    sample = sorted(recs, key=lambda r: r["chash"])[: cfg["release"]["sample_size"]]
    with open(d / "SAMPLE.jsonl", "w", encoding="utf-8", newline="\n") as f:
        for r in sample:
            f.write(json.dumps(export(r, now.date()), ensure_ascii=False) + "\n")
    shutil.copy(pathlib.Path(__file__).parent / "eval_template.py", d / "evaluate.py")
    by_task = collections.Counter(r["task"] for r in recs)
    agencies = collections.Counter(a for r in recs for a in r["source"]["agencies"] if a)
    dates = sorted(r["source"]["publication_date"] for r in recs if r["source"]["publication_date"])
    stats = {}
    manifest = {
        "name": name, "version": version, "built_utc": now.isoformat() + "Z", "role": role,
        "records": len(recs), "by_task": dict(by_task),
        "by_type": dict(collections.Counter(str(r["source"]["type"]) for r in recs)),
        "by_split": dict(collections.Counter(r["split"] for r in recs)),
        "unanswerable_records": sum(not r["answerable"] for r in recs),
        "records_excluded_as_superseded": n_superseded,
        "publication_date_range": [dates[0], dates[-1]] if dates else None,
        "top_agencies": agencies.most_common(15),
        "task_pass_rates": stats, "included_tasks": sorted(by_task),
        "files": {n: sha(p) for n, p in files.items()},
    }
    (d / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8", newline="\n")
    terms = pathlib.Path("SAMPLE_TERMS.md" if role == "sample" else "LICENSE_TERMS.md")
    (d / terms.name).write_text(terms.read_text(encoding="utf-8") if terms.exists() else "TODO: missing terms", encoding="utf-8")
    (d / "DATASHEET.md").write_text(datasheet(manifest), encoding="utf-8", newline="\n")
    zp = pathlib.Path(out_root) / f"{dname}.zip"
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(d.iterdir()):
            z.write(p, f"{dname}/{p.name}")
    return {"key": key, "role": role, "name": name, "zip": str(zp), "dir": str(d), "records": len(recs),
            "price_cents": price, "description_html": listing(manifest, sample[:3], cfg)}


def build(cfg, store, now, out_root="release"):
    recs, n_superseded = collect(cfg, store, now)
    go, why = decide(cfg, len(recs), store.state, now)
    if not go:
        return {"released": False, "reason": why}
    version = now.strftime("%Y.%m.%d")
    base = cfg["product"]["name"]
    full_price = price_cents(cfg, recs)
    products = [package(cfg, recs, "full", base, version, now, out_root, n_superseded, "full", full_price)]
    sl = cfg.get("slices", {})
    if sl.get("enabled"):
        counts = collections.Counter(a for r in recs for a in set(r["source"]["agencies"]) if a)
        for agency, n in counts.most_common(sl["max_slices"]):
            if n < sl["min_records"]:
                break
            part = [r for r in recs if agency in r["source"]["agencies"]]
            price = int(price_cents(cfg, part) * sl["price_factor"])
            products.append(package(cfg, part, "agency-" + slug(agency), f"{base} - {agency}", version, now,
                                    out_root, n_superseded, "slice", price))
    sp = cfg.get("sample_product", {})
    if sp.get("enabled"):
        smp = sorted(recs, key=lambda r: r["chash"])[: cfg["release"]["sample_size"]]
        products.append(package(cfg, smp, "sample", f"{base} - free sample", version, now, out_root, n_superseded,
                                "sample", sp.get("price_cents", 0)))
    latest = {"version": version, "reason": why, "products": products}
    pathlib.Path(out_root, "LATEST.json").write_text(json.dumps(latest, indent=1), encoding="utf-8")
    store.state["last_release"] = {"version": version, "date": now.date().isoformat(), "records": len(recs)}
    store.save()
    return {"released": True, "reason": why, "version": version, "records": len(recs),
            "zip": products[0]["zip"], "price_cents": full_price, "products": [p["key"] for p in products]}


def datasheet(m):
    return f"""# {m['name']} v{m['version']}

Built {m['built_utc']}. Records: {m['records']}. Date range: {m['publication_date_range']}.

## Source and rights basis
Federal Register documents via the public Federal Register API. Federal government works are public domain in the US
(17 U.S.C. 105). Documents containing common third-party-permission phrases are excluded, but this filter is not a guarantee.

## What "verified" means
Answerable records: the answer value was matched in the document text by code, with an anchor phrase nearby (for example
"effective" near an effective date), and the context is the passage around that match. Dates are output as ISO dates, so the
matched text may be formatted differently (see verification.matched_text).
Unanswerable records ({m['unanswerable_records']}): a pattern check found no such statement; the expected output is an abstention.
Multi-hop records: computed from this corpus's CFR-part index (which earlier document most recently affected the same CFR part).
Verified is not a legal interpretation, and pattern checks can miss unusual phrasing.

## Freshness
Records from documents later corrected by a newer Federal Register correction are excluded ({m['records_excluded_as_superseded']} excluded in this release).
Date tasks carry status_as_of_release (in_effect, upcoming, open, closed) computed at build time. Rules can change after release.

## Composition
Document types: {json.dumps(m['by_type'])}
Tasks: {json.dumps(m['by_task'])}
Splits (assigned by document hash; multi-hop records are assigned by their question document and include earlier documents as
context, so they can overlap across splits): {json.dumps(m['by_split'])}

## Privacy
Emails and phone numbers in contexts are replaced with [EMAIL] and [PHONE] (pattern-based; not guaranteed to catch every personal detail).

## Evaluation
python evaluate.py test.jsonl predictions.jsonl reports exact match and token F1 per task, abstention accuracy and false-abstention rate.

## Limits
Not legal advice. English only. Not a substitute for the official Federal Register.

## Additional limits
Contexts are excerpts around the matched passage and may begin or end mid-word or mid-sentence.
For documents issued by several agencies, agency questions have one reference answer.
Absent means no explicit calendar date was found by pattern matching; relative dates such as 30 days after publication may not be detected.
Source text artifacts such as bracketed character codes are kept as published.

## Integrity
SHA-256 of each file is in manifest.json.
"""


def listing(m, sample, cfg=None):
    e = html.escape
    ex = "".join(f"<pre>{e(json.dumps({k: r[k] for k in ('instruction', 'output', 'task')}, ensure_ascii=False))}</pre>" for r in sample)
    return (f"<p>{m['records']:,} verified records from US Federal Register documents "
            f"({m['publication_date_range'][0]} to {m['publication_date_range'][1]}).</p>"
            "<ul><li>Answers are matched in the source text with an anchor phrase, plus a context passage.</li>"
            f"<li>{m['unanswerable_records']:,} unanswerable questions with abstention targets to measure hallucination.</li>"
            "<li>Multi-hop questions that join documents by the CFR part they amend.</li>"
            "<li>Records from later-corrected documents are excluded; date tasks carry an as-of-release status.</li>"
            "<li>Emails and phone numbers redacted. Document-level splits. Evaluation script and SHA-256 manifest included.</li></ul>"
            f"<p>Tasks: {e(', '.join(m['included_tasks']))}. Not legal advice.</p>{hf_line(cfg)}<p>Sample records:</p>{ex}")


def hf_line(cfg):
    rid = ((cfg or {}).get("hf") or {}).get("repo_id")
    return f'<p>Free sample on Hugging Face: https://huggingface.co/datasets/{html.escape(rid)}</p>' if rid else ""
