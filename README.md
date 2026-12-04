# regqa

Config-driven pipeline: Federal Register documents -> verified Q&A records -> versioned dataset zip -> Gumroad.

## Windows 10 / VS Code
    py -3.11 -m venv .venv
    .venv\\Scripts\\activate
    pip install -r requirements.txt
    python -m pytest -q
    set REGQA_MAX_DOCS=10
    python -m regqa run
    python -m regqa release

## GitHub (private repo)
Secrets: GUMROAD_ACCESS_TOKEN, optional GUMROAD_PRODUCT_ID.
Replace the TODO in LICENSE_TERMS.md with your own reviewed commercial license, or publishing stays blocked.
Tune everything in config.json (types, quality gates, release cadence, pricing, multihop).

## Features
Anchored verification, abstention (unanswerable) records, multi-hop CFR-part questions, correction-aware exclusion,
as-of-release status, PII redaction, adaptive per-type budgets, drift alarm, evaluation script in every release.

## Revenue surface (config.json: slices, sample_product, hf)
Each release builds: the full dataset, up to N agency slices (only agencies with enough records), and a free sample.
Secrets: GUMROAD_ACCESS_TOKEN, optional GUMROAD_PRODUCT_ID (full product), HF_TOKEN. Set hf.repo_id in config.json.
Replace the TODO in LICENSE_TERMS.md and SAMPLE_TERMS.md or publishing stays blocked.
