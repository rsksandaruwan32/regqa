import datetime, re

from . import tasks
from .http import Client
from .sources import federal_register as fr
from .text import clean


def corrected_number(doc):
    c = doc.get("correction_of")
    m = re.search(r"/documents/([^/?.]+)", c) if isinstance(c, str) else None
    return m.group(1) if m else None


def make_client(cfg):
    h = cfg["http"]
    return Client(h["min_interval_s"], h["max_retries"], h["timeout_s"])


def allocate(types, tstats, total, floor):
    """Split the per-run document budget across document types by smoothed observed yield."""
    y = {t: (tstats.get(t, {}).get("records", 0) + 1) / (tstats.get(t, {}).get("docs", 0) + 2) for t in types}
    s = sum(y.values())
    share = {t: max(floor, y[t] / s) for t in types}
    z = sum(share.values())
    return {t: max(1, int(total * share[t] / z)) for t in types}


def run(cfg, store, client, now=None):
    now = now or datetime.datetime.utcnow()
    src, q = cfg["source"], cfg["quality"]
    st = store.state
    stats = st.setdefault("stats", {})
    tstats = st.setdefault("type_stats", {})
    cursors = st.setdefault("cursors", {})
    seen = store.seen_docs()
    ids, hashes = store.known_keys()
    idx_keys = store.index_keys()
    superseded = st.setdefault("superseded", {})
    budgets = allocate(src["types"], tstats, src["per_run_max_docs"], src["exploration_floor"])
    total_docs = total_added = total_skipped = 0
    per_type = {}
    for t in src["types"]:
        cursor = cursors.get(t) or (now.date() - datetime.timedelta(days=src["initial_lookback_days"])).isoformat()
        docs = added = 0
        for doc in fr.iter_documents(client, cursor, [t]):
            no = doc["document_number"]
            if no in seen:
                continue
            if docs >= budgets[t]:
                break
            try:
                text = clean(client.get(doc["raw_text_url"]))
            except Exception as e:
                print("text fetch failed", no, e)
                continue
            docs += 1
            orig = corrected_number(doc)
            if orig:
                superseded[orig] = no
            low = text.lower()
            if len(text) < src["min_text_chars"] or any(p in low for p in q["exclude_phrases"]):
                total_skipped += 1
                stats["_excluded_docs"] = stats.get("_excluded_docs", 0) + 1
            else:
                rows = []
                for r in tasks.build(doc, text, cfg, now.isoformat() + "Z", stats):
                    if r["id"] in ids or r["chash"] in hashes:
                        continue
                    ids.add(r["id"]); hashes.add(r["chash"]); rows.append(r)
                store.append(rows)
                added += len(rows)
                ent = [e for e in tasks.index_entries(doc, text) if (e["t"], e["p"], e["doc"]) not in idx_keys]
                idx_keys.update((e["t"], e["p"], e["doc"]) for e in ent)
                store.append_index(ent)
            store.mark_seen(no)
            seen.add(no)
            cursor = max(cursor, doc.get("publication_date") or cursor)
        cursors[t] = cursor
        ts = tstats.setdefault(t, {"docs": 0, "records": 0})
        ts["docs"] += docs
        ts["records"] += added
        per_type[t] = {"budget": budgets[t], "docs": docs, "records": added}
        total_docs += docs
        total_added += added
    st["last_run"] = now.isoformat() + "Z"
    store.save()
    if total_docs >= src["drift_min_docs"] and total_added == 0:
        raise RuntimeError(f"possible source drift: {total_docs} documents processed, 0 records produced")
    return {"docs_processed": total_docs, "docs_excluded": total_skipped, "records_added": total_added, "per_type": per_type}
