import datetime, html, re

_TAG = re.compile(r"<[^>]+>")
EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
PHONE = re.compile(r"(?<!\d)(?:\+?1[\s.\-]?)?\(?\d{3}\)?[\s.\-]{1,2}\d{3}[\s.\-]{1,2}\d{4}(?!\d)")


_CTRL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
_RULE = re.compile(r"[=_\-]{5,}")
_BOILER = re.compile(r"This (?:section|document) of the FEDERAL REGISTER contains.{0,700}?Superintendent of Documents\.", re.I)


def clean(raw):
    """Plain text from a Federal Register text page: no tags, no control characters
    (the raw files contain NUL bytes), no ruler lines, no standard GPO boilerplate."""
    s = html.unescape(_TAG.sub(" ", raw))
    s = _CTRL.sub(" ", s)
    s = _RULE.sub(" ", s)
    s = re.sub(r"\s+", " ", s)
    return _BOILER.sub(" ", s).strip()


def redact(s):
    s, a = EMAIL.subn("[EMAIL]", s)
    s, b = PHONE.subn("[PHONE]", s)
    return s, a + b


def date_patterns(iso):
    d = datetime.date.fromisoformat(iso)
    return [re.compile(re.escape(f"{d.strftime('%B')} {d.day}, {d.year}"), re.I), re.compile(re.escape(iso))]


def literal(s):
    return [re.compile(re.escape(s), re.I)]


def locate(text, patterns, width, anchor=None, radius=250):
    """Return (window, matched_text) for the first match that also has `anchor` nearby."""
    for p in patterns:
        for m in p.finditer(text):
            near = text[max(0, m.start() - radius): m.end() + radius]
            if anchor is None or anchor.search(near):
                a = max(0, m.start() - width // 2)
                return text[a: min(len(text), m.end() + width // 2)], m.group(0)
    return None, None
