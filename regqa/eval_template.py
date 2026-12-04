"""Score predictions against test.jsonl.
Usage: python evaluate.py test.jsonl predictions.jsonl
predictions.jsonl: one JSON object per line: {"id": "...", "output": "..."}
Reports exact match and token F1 per task, plus abstention accuracy on unanswerable
questions and false-abstention rate on answerable ones (hallucination control).
"""
import json, re, sys
from collections import defaultdict

ABSTAIN = re.compile(r"\b(not stated|no [a-z ]{0,30}stated|does not state|not specified|cannot be determined|not mentioned)\b", re.I)


def toks(s):
    return re.sub(r"[^a-z0-9 ]", " ", str(s).lower()).split()


def f1(a, b):
    a, b = toks(a), toks(b)
    common = sum(min(a.count(w), b.count(w)) for w in set(a))
    if not a or not b or not common:
        return 0.0
    p, r = common / len(a), common / len(b)
    return 2 * p * r / (p + r)


def first(s):
    t = str(s).split()
    return t[0].strip(".,;:()\"'") if t else ""


def main(gold_path, pred_path):
    gold = {}
    for line in open(gold_path, encoding="utf-8"):
        r = json.loads(line)
        gold[r["id"]] = r
    pred = {}
    for line in open(pred_path, encoding="utf-8"):
        r = json.loads(line)
        pred[r["id"]] = r["output"]
    em, f, n = defaultdict(float), defaultdict(float), defaultdict(int)
    abst_ok = abst_n = false_abst = ans_n = 0
    for i, g in gold.items():
        t, p = g["task"], pred.get(i, "")
        n[t] += 1
        if t.startswith("prior_"):
            em[t] += float(first(p) == first(g["output"]))
            f[t] += f1(p, g["output"])
        else:
            em[t] += float(toks(p) == toks(g["output"]))
            f[t] += f1(p, g["output"])
        if g.get("answerable", True):
            ans_n += 1
            false_abst += bool(ABSTAIN.search(p))
        else:
            abst_n += 1
            abst_ok += bool(ABSTAIN.search(p))
    for t in sorted(n):
        print(f"{t}: n={n[t]} exact_match={em[t] / n[t]:.3f} token_f1={f[t] / n[t]:.3f}")
    if abst_n:
        print(f"abstention_accuracy (unanswerable): {abst_ok / abst_n:.3f} over {abst_n}")
    if ans_n:
        print(f"false_abstention_rate (answerable): {false_abst / ans_n:.3f} over {ans_n}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
