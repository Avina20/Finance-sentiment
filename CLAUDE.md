# CLAUDE.md

## Environment setup

```powershell
# Activate the virtual environment (Windows)
.venv\Scripts\Activate.ps1

# Install dependencies
pip install -r requirements.txt
```

DO NOT READ OR EDIT `.env` file. Use `.env.example` for reading/editing api keys or other env variables 

## Running scripts

All scripts are run from the project root with the venv active. They use `sys.path` relative imports, so run as `python scripts/<name>.py` (not from inside `scripts/`).

```powershell
# Rebuild eval sets from scratch (download raw data first)
python scripts/download_raw.py
python scripts/build_sentfin.py
python scripts/build_phrasebank.py
python scripts/write_manifest.py

# Collect headlines from RSS feeds (run daily to build multi-month spread)
python scripts/collect_feeds.py

# Sample and label own data (after collecting enough headlines)
python scripts/sample_own.py
python scripts/extract_entities.py
python scripts/label_consensus.py [--version v0] [--models m1,m2,m3]
python scripts/finalize_own.py
```
Note: Your new CLAUDE.md has two errors in its "Running scripts" order. extract_entities.py must run before sample_own.py, and finalize_own.py needs a spotcheck or freeze argument. 

## Architecture

The project builds a financial sentiment eval pipeline in two layers:

**Data pipeline (scripts/):**
- `common.py` — shared `ROOT`/`EVAL`/`TRAIN`/`COLLECTED` paths, stable CSV/JSONL I/O helpers. All other scripts import from here.
- `llm.py` — unified `generate_json(model, prompt, schema)` for Gemini, OpenAI, and Anthropic. Vendor is inferred from the model name prefix (`gemini-*`, `claude-*`, else OpenAI). Every response is cached under `data/llm_cache/<model>/<sha256>.json`; re-runs cost nothing.
- `feeds.py` — RSS feed URLs for Yahoo Finance (US, by ticker) and Business Standard (India).
- `collect_feeds.py` — fetches RSS feeds and upserts into `data/collected/headlines.jsonl`, keyed by `market + normalised_title`.
- `label_consensus.py` — runs three LLMs on the same (headline, company) pairs; writes consensus labels and a review CSV for the disagreements.

**Eval sets (eval/, train/):**
- `eval/sentfin_holdout.csv` / `eval/sentfin_holdout_long.csv` — 500 Indian headlines held out from SEntFiN 1.0 (seed 42, stratified split). **Never train on these.**
- `eval/phrasebank_allagree.csv` — Financial PhraseBank all-agree subset (CC BY-NC-SA 3.0). **Internal evaluation only; not for training or commercial use.**
- `train/sentfin_train.csv` / `train/sentfin_train_long.csv` — the complementary SEntFiN training split.
- `eval/MANIFEST.md` — records exact SHA-256 hashes for all eval/train files. Re-running the build scripts must reproduce these hashes exactly.

## Key invariants

- **`eval/` is frozen.** Training data lives in `train/` only. Never mix them.
- **Financial PhraseBank is non-commercial.** `eval/phrasebank_allagree.csv` is for evaluation only; do not use it as training data for a product.
- **LLM cache is authoritative for reproducibility.** Don't delete `data/llm_cache/` between runs; cached responses are keyed by the full (model, prompt, schema) hash.
- CSV and JSONL files use UTF-8, `\n` line endings, and `sort_keys=True` to keep hashes stable across platforms.
- The default LLM models are `gemini-3.8-flash` (entity extraction + two consensus votes) and `claude-haiku-5-5` (third consensus vote). Use cheapest models to control costs.
