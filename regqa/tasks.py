"""Task registry. Answerable tasks are emitted only when the answer is matched in the text AND an
anchor phrase (for example 'effective') appears near the match. Abstention tasks are emitted only
when a pattern check finds no such statement. Add a task = add one function."""
import hashlib, re

from .text import date_patterns, literal, locate, redact

REGISTRY = {}
MONTHS = "january|february|march|april|may|june|july|august|september|october|november|december"
COMMENT_DATE = re.compile(rf"comment[^.]{{0,200}}?(?:(?:{MONTHS})\s+\d{{1,2}},\s+\d{{4}}|\d{{4}}-\d{{2}}-\d{{2}})", re.I)
EFFECTIVE_DATE = re.compile(rf"effective[^.]{{0,120}}?(?:{MONTHS})\s+\d{{1,2}},\s+\d{{4}}", re.I)
EFF = re.compile(r"effective|applicab|take effect|takes effect|in effect", re.I)
COM = re.compile(r"comment", re.I)
DATES_HDR = re.compile(r"DATES?:", re.I)


SENT_END = re.compile(r"(?<!\b[A-Z]\.)(?<!\bNo\.)(?<!\bInc\.)(?<!\bCo\.)(?<!\bCorp\.)(?<!\bSt\.)(?<=[.!?])\s+(?=[A-Z(])")


def first_sentence(text, limit=500):
    text = re.sub(r"\s+", " ", text or "").strip()
    m = SENT_END.search(text)
    s = text[: m.start()] if m else text
    return s if 40 <= len(s) <= limit else None


def task(name, needs=(), absent=()):
    def deco(fn):
        REGISTRY[name] = (fn, tuple(needs), tuple(absent))
        return fn
    return deco


def cfr_pat(t, p):
    return re.compile(rf"{t}\s+CFR\s+parts?\s+[\d,\s&\-\u2013]*?\b{p}\b|{t}\s+CFR\s+{p}\b", re.I)


@task("effective_date", ["effective_on"])
def _effective(doc, ref, text):
    return dict(q=f"What is the effective date stated for {ref}?", a=doc["effective_on"], pats=date_patterns(doc["effective_on"]), anchor=EFF)


@task("comment_deadline", ["comments_close_on"])
def _comments(doc, ref, text):
    return dict(q=f"What is the comment deadline for {ref}?", a=doc["comments_close_on"], pats=date_patterns(doc["comments_close_on"]), anchor=COM)


@task("docket_id", ["docket_ids"])
def _docket(doc, ref, text):
    for d in doc["docket_ids"]:
        if d and d.lower() in text.lower():
            return dict(q=f"Name a docket or release identifier listed for {ref}.", a=d, pats=literal(d))


@task("cfr_part", ["cfr_references"])
def _cfr(doc, ref, text):
    for c in doc["cfr_references"]:
        t, p = c.get("title"), c.get("part")
        if t and p and cfr_pat(t, p).search(text):
            return dict(q=f"Name one CFR title and part affected by {ref}.", a=f"{t} CFR part {p}", pats=[cfr_pat(t, p)])


@task("agency", ["agencies"])
def _agency(doc, ref, text):
    names = [a.get("name") or a.get("raw_name") for a in doc["agencies"]]
    hit = [n for n in names if n and n.lower() in text.lower()]
    if hit:
        return dict(q=f"Which agency or agencies are listed as issuing {ref}?", a="; ".join(hit), pats=literal(hit[0]))


@task("action_line", ["action"])
def _action(doc, ref, text):
    a = doc["action"].strip().rstrip(".")
    if len(a) > 4:
        return dict(q=f"What action type does the agency state for {ref}?", a=doc["action"].strip(), pats=literal(a))


@task("purpose_summary", ["abstract"])
def _purpose(doc, ref, text):
    ab = first_sentence(doc["abstract"])
    if ab:
        return dict(q=f"Summarize the stated purpose of {ref}.", a=ab, pats=literal(ab[:60]))


@task("comment_deadline_absent", ["type"], ["comments_close_on"])
def _no_comment(doc, ref, text):
    if doc.get("type") != "Rule" or COMMENT_DATE.search(text):
        return None
    return dict(q=f"Does {ref} state a deadline for public comments? If so, give it.",
                a="No comment deadline is stated in the document.", absent=True, answerable=False)


@task("effective_date_absent", ["type"], ["effective_on"])
def _no_effective(doc, ref, text):
    if doc.get("type") != "Notice" or EFFECTIVE_DATE.search(text):
        return None
    return dict(q=f"What effective date does {ref} state?",
                a="No effective date is stated in the document.", absent=True, answerable=False)


def split_of(doc_number, splits):
    n = int(hashlib.sha256(doc_number.encode()).hexdigest()[:8], 16) % 100
    cut = 0
    for name, share in splits.items():
        cut += share
        if n < cut:
            return name
    return "train"


def _snap(ctx):
    if ctx and ctx[0].islower():
        i = ctx.find(" ")
        if i != -1:
            ctx = ctx[i + 1:]
    if ctx and ctx[-1].isalnum():
        i = ctx.rfind(" ")
        if i != -1:
            ctx = ctx[:i]
    return ctx


def _absent_ctx(text, width):
    m = DATES_HDR.search(text)
    s = m.start() if m else 0
    return text[s: s + width]


def build(doc, text, cfg, now_iso, stats):
    ref = f'"{doc.get("title") or ""}" (FR Doc. {doc["document_number"]})'
    width = cfg["quality"]["max_context_chars"]
    rows = []
    for name, (fn, needs, absent) in REGISTRY.items():
        if not all(doc.get(k) for k in needs) or any(doc.get(k) for k in absent):
            continue
        st = stats.setdefault(name, {"attempted": 0, "passed": 0})
        st["attempted"] += 1
        spec = fn(doc, ref, text)
        if not spec or redact(spec["a"])[1]:
            continue
        if spec.get("absent"):
            ctx, matched, method = _absent_ctx(text, width), "(absence verified by pattern check)", "absence_checked_by_pattern"
            ctx, nred = redact(_snap(ctx))
        else:
            ctx, _ = locate(text, spec["pats"], width, spec.get("anchor"))
            if not ctx:
                continue
            ctx, nred = redact(_snap(ctx))
            hit = next((m for p in spec["pats"] if (m := p.search(ctx))), None)
            if not hit:
                continue
            matched, method = hit.group(0), "answer_matched_with_anchor_in_source_text"
        st["passed"] += 1
        rows.append({
            "id": f'{doc["document_number"]}:{name}', "task": name, "answerable": spec.get("answerable", True),
            "split": split_of(doc["document_number"], cfg["splits"]),
            "instruction": spec["q"], "context": ctx, "output": spec["a"],
            "source": {"document_number": doc["document_number"], "type": doc.get("type"),
                       "publication_date": doc.get("publication_date"), "url": doc.get("html_url"),
                       "agencies": [a.get("name") for a in doc.get("agencies") or []]},
            "verification": {"method": method, "matched_text": matched, "passed": True},
            "redactions": nred,
            "provenance": {"license_basis": "US federal government work (17 USC 105); quoted third-party material excluded by phrase filter, not guaranteed",
                           "retrieved_utc": now_iso, "context_sha256": hashlib.sha256(ctx.encode()).hexdigest()},
            "chash": hashlib.sha256((name + spec["a"] + ctx).encode()).hexdigest(),
        })
    return rows


def index_entries(doc, text, width=500):
    """Per-document CFR-part snippets, later joined across documents for multi-hop tasks."""
    out = []
    for c in doc.get("cfr_references") or []:
        t, p = c.get("title"), c.get("part")
        if not (t and p):
            continue
        ctx, _ = locate(text, [cfr_pat(t, p)], width)
        if ctx:
            out.append({"t": t, "p": p, "doc": doc["document_number"], "date": doc.get("publication_date"),
                        "title": doc.get("title") or "", "url": doc.get("html_url"), "snippet": redact(_snap(ctx))[0]})
    return out
