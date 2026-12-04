# regqa

A daily-updated question-answer dataset built from US Federal Register documents (final rules, proposed rules and notices). Every answer is checked against its source text before a record is saved.

## What it produces

Short factual questions about each document, such as:

- the action type the agency states (for example "Final rule")
- the comment deadline
- the effective date
- a docket or release identifier listed in the document
- "absent" questions, where the correct answer is that the document states no such date

Each record has a question, an answer, a short passage of the source text (the context), and the identifier of the source document. Records marked `answerable: false` check that a model says "not stated" instead of guessing.

## How it works

1. Fetch recent documents from the Federal Register API.
2. Clean the text and remove stray control characters.
3. Generate questions with fixed rules (no AI model is used to write answers).
4. Verify every answer against its context. Text answers must appear in the context. Dates are checked against the date written in the context. "Absent" answers are checked with a pattern search. Records that fail are dropped.
5. Store the records and publish a release once a question type has enough records.

## Quick start

```powershell
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m pytest -q
$env:REGQA_MAX_DOCS = "10"
python -m regqa run
python tools/show.py 8
```

`REGQA_MAX_DOCS` limits how many documents are fetched. Remove it for a full run.

## Configuration

Settings are in `config.json`. Publishing needs these repository secrets:

- `GUMROAD_ACCESS_TOKEN` for paid releases
- `HF_TOKEN` for the free Hugging Face sample

## Automation

`.github/workflows/pipeline.yml` runs the pipeline daily and can also be started by hand from the Actions tab.

## Data source and terms

Source documents come from the [Federal Register](https://www.federalregister.gov), which publishes US government material. That website is an unofficial copy of the Federal Register. For legal use, check the official edition on [govinfo.gov](https://www.govinfo.gov). Terms for the dataset are in `LICENSE_TERMS.md` and `SAMPLE_TERMS.md`.

## Limitations

- Questions are template-based and cover a narrow set of facts.
- Accuracy against the official documents should be spot-checked before use.
- This is not legal advice and not an official copy of any regulation.