# Financial Sentiment Analysis

Entity-level financial sentiment for US and Indian equities. Labels each
company mentioned in a news headline as **positive**, **negative**, or **neutral**
from a shareholder's point of view.

Compare the performace of FinBERT vs LLM (Gemini and Claude models) 

---

## What's here

```
eval/               Frozen eval sets — never train on these
  sentfin_holdout.csv       500 Indian headlines from SEntFiN 1.0 (MIT)
  phrasebank_allagree.csv   2,264 sentences from Financial PhraseBank (CC BY-NC-SA 3.0)
  own_v1.csv                414 pairs from collected headlines; 78 human-reviewed labels
  MANIFEST.md               SHA-256 hashes for all eval/train files

train/
  sentfin_train.csv         Complementary SEntFiN training split (10,087 headlines)

data/
  collected/headlines.jsonl  RSS-collected headlines (append-only)
  own/                       Intermediate files for own-data labeling
  llm_cache/                 Cached LLM responses — keyed by (model, prompt, schema) SHA-256

scripts/                    Pipeline scripts (run from project root with venv active)
results/                    Baseline metrics and error CSVs (generated, not committed)
```

---

## Baseline results

Evaluated on 3,344 examples across all three eval sets (Dec 4, 2026).

| Model | PhraseBank (US) | SEntFiN (IN) | Feed_v1 US | Feed_v1 IN |
|---|---|---|---|---|
| FinBERT (ProsusAI) | **97.2 / 96.3** | 66.5 / 66.7 | 55.5 / 54.1 | 78.8 / 79.1 |
| claude-haiku-5-5 zero-shot | 84.8 / 85.1 | **82.3 / 82.7** | 76.4 / 77.2 | **92.7 / 93.2** |

*Accuracy / macro-F1. FinBERT leads only on PhraseBank (its training distribution);
LLM zero-shot is more consistent across markets.*

## Key takeaways:

- FinBERT dominates PhraseBank (97.2%), because it was trained on this style of text
- FinBERT struggles with modern US news (Feed_v1/US: 55.5%) - probably distribution shift from its training data
- LLM is much more consistent across markets of different countries (84% US, 84% IN)
- LLM wins on Indian news (SEntFiN: 82.3% vs FinBERT's 66.5%) , as no vocabulary gap

Error CSVs saved to results/errors_finbert.csv and results/errors_llm.csv for bucket analysis

### FinBERT is brittle outside its training distribution; LLM zero-shot is the stronger baseline. 
Fine-tuning FinBERT on SEntFiN data should help perform better on India.

---

## Setup

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Copy `.env.example` to `.env` and add your API keys:

```
GEMINI_API_KEY=...
ANTHROPIC_API_KEY=...
```

---

## Running the pipeline

**Rebuild borrowed eval sets** (only needed if starting from scratch):

```powershell
python scripts/download_raw.py
python scripts/build_sentfin.py
python scripts/build_phrasebank.py
python scripts/write_manifest.py
```

**Collect headlines** (run daily to build a multi-month spread):

```powershell
python scripts/collect_feeds.py
```

**Label your own data:**

```powershell
python scripts/extract_entities.py          # extract companies per headline
python scripts/sample_own.py                # stratified sample (200 US, 200 IN target)
python scripts/label_consensus.py \
    --models gemini-3.5-flash-lite,claude-haiku-5-5 \
    --version v1
# review data/own/review_v1.csv — fill in review_label for disagreements
python scripts/finalize_own.py spotcheck --version v1
# mark looks_wrong in data/own/spotcheck_v1.csv, then:
python scripts/finalize_own.py freeze --version v1
```

**Run the baseline:**

```powershell
python scripts/baseline.py --llm-model claude-haiku-5-5
# results saved to results/baseline_metrics.csv and results/errors_*.csv
```


---

## Data sources and licences

| Source | Used for | Licence |
|---|---|---|
| [SEntFiN 1.0](https://github.com/pyRis/SEntFiN) | Indian eval + train | MIT — commercial use cleared |
| [Financial PhraseBank](https://huggingface.co/datasets/takala/financial_phrasebank) | US eval only | CC BY-NC-SA 3.0 — no commercial training |
| Yahoo Finance RSS | US headline collection | Personal / non-commercial |
| Business Standard RSS | India headline collection | Personal / non-commercial |
| [FinBERT (ProsusAI)](https://github.com/ProsusAI/finBERT) | Baseline model | Check repo licence before production use |
