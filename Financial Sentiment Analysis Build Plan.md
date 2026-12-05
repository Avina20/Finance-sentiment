# Financial Sentiment Analysis: Build Plan

Sep 26, 2026 · @Avina

## Goal and guiding rule

Ship a financial sentiment signal for US and Indian equities that predicts something useful, then extend coverage only where it adds signal.

The rule: data coverage and predictive value beat model accuracy. Once a change moves the eval set by less than about 2 points, stop tuning and spend the time on coverage instead.

No need to run collect_feed anymore. We have enough data now.

## Progress (updated Dec 4, 2026)

Current position: Baseline complete. FinBERT and LLM zero-shot evaluated on all three eval sets. LLM zero-shot is the stronger baseline overall; FinBERT leads only on PhraseBank (its training distribution). Ready for Step 1: fine-tune on SEntFiN.

### Done

| Item | Result |
| --- | --- |
| SEntFiN holdout | 500 headlines / 666 entity labels in `eval/`, rest in `train/`. De-duplicated before splitting, stratified, seed 42. Repo licence is MIT. |
| Financial PhraseBank | All-agree subset, 2,264 sentences in `eval/`. Licence confirmed CC BY-NC-SA 3.0: internal eval only. |
| Manifest | `eval/MANIFEST.md` records sources, counts and SHA-256 hashes; rebuilds reproduce them. |
| Headline collector | `collect_feeds.py`: Yahoo Finance RSS (66 tickers, 6 per sector) for US, Business Standard RSS (16 sections) for India. Pool: 1,323 headlines (949 US, 374 India) as of Oct 23. |
| Company extraction | `extract_entities.py`: Claude lists listed companies, ticker and sector per headline. |
| Sampling | `sample_own.py`: 200 per market, ~20% multi-company, sectors balanced, busy news days down-weighted. |
| LLM consensus | `label_consensus.py`: one model per vendor (Gemini, OpenAI, Claude), shareholder view, unanimous labels accepted, disagreements to a review file. |
| Spot-check and freeze | `finalize_own.py spotcheck` / `freeze`: blocks freezing if more than 5 of 50 checked labels look wrong. |

Decisions made along the way:

- **Market labels moved out of this project.** This project is sentiment only. The frozen file keeps each headline's ticker and publish time so it can be joined to price data elsewhere. Tickers are as the model gave them and are not checked.


### To do (Step 0)

- [x] Add Gemini and Anthropic keys to `.env` (see `.env.example`).
- [x] Run extraction, sampling and labeling for `v0` (claude-haiku-5-5; Gemini was down).
- [x] Mark the 50 spot-check rows.
- [x] Freeze `eval/own_v0.csv` — 415 pairs from 320 headlines (200 US, 120 IN).
- [x] Re-run `label_consensus.py --models gemini-3.5-flash-lite,claude-haiku-5-5 --version v1`; 79 disagreements reviewed by human.
- [x] Freeze `eval/own_v1.csv` — 414 pairs from 319 headlines (200 US, 119 IN); 78 human labels + 336 LLM-consensus labels.
- [ ] Before fine-tuning: drop the few train headlines that near-duplicate holdout headlines (e.g. "copper nickel rise…" vs "nickel copper rise…").

Known gaps:

- India may fall short of 200 headlines in `v0`; many Business Standard headlines are macro news with no listed company.
- `v0` is mostly recent news. Cut a `v1` once about 3 months are collected.
- Yahoo and Business Standard RSS terms likely limit use to personal, non-commercial purposes. Check before this becomes a paid product.

### Baseline results (Dec 4, 2026)

`python scripts/baseline.py --llm-model claude-haiku-5-5` — 3,344 examples total.

| Model | PhraseBank (US) | SEntFiN (IN) | own_v1 US | own_v1 IN |
| --- | --- | --- | --- | --- |
| FinBERT | **97.2 / 96.3** | 66.5 / 66.7 | 55.5 / 54.1 | 78.8 / 79.1 |
| claude-haiku-5-5 zero-shot | 84.8 / 85.1 | **82.3 / 82.7** | 76.4 / 77.2 | **92.7 / 93.2** |

Numbers are accuracy / macro-F1. Error CSVs in `results/`.

Findings:
- FinBERT dominates PhraseBank (trained on the same distribution) but fails on modern US news (own_v1/US: 55.5%).
- LLM zero-shot is consistent across markets and handles Indian vocabulary without fine-tuning.
- Biggest FinBERT gap: own_v1/US (55.5% vs LLM 76.4%) — partly distribution shift, partly a measurement artifact: FinBERT labels the whole headline, but own_v1 has per-company labels. In multi-company headlines FinBERT gives the same prediction for all companies; the LLM receives the company name and can split them. The gap is real but slightly exaggerated.
- Next lever: fine-tune on SEntFiN to close FinBERT's India gap; check if it also fixes the US gap.

### Next steps

1. ~~Baseline~~ ✓ done.
2. Sort `results/errors_finbert.csv` into error buckets: Indian vocabulary, multi-company, neutral-vs-positive confusion.
3. Step 1: fine-tune FinBERT on `train/sentfin_train.csv` (licence is cleared); re-eval on all three sets.

## Step 0: Eval set (1–2 days, no hand-labeling)

Use eval sets that experts already labeled for the baseline, then label your own data with LLM consensus and market returns. No finance expertise needed.

### Borrowed eval sets (baseline)

| Market | Source | How to use |
| --- | --- | --- |
| India | SEntFiN 1.0 | Hold out 500 headlines as the eval set; never train on them |
| US | Financial PhraseBank, all-annotators-agree subset | Internal evaluation only; license is believed non-commercial |

### Sampling your own data

- About 50% US, 50% India, drawn from the sources you will actually ingest
- Spread across sectors and at least 3 months of dates, so one news cycle doesn't dominate
- Include roughly 20% headlines that mention two or more companies
- Freeze the set once labeled. Never train on it.

### Labeling your own data: LLM consensus

1. Run 2–3 different LLMs on each headline with the same prompt: label sentiment per company mentioned, from a shareholder's point of view (positive, negative, neutral).
2. Where all models agree (expect 80–90%), accept the label.
3. Review only the disagreements. Ask one question: would someone holding this stock be happy, upset, or not care? If unsure, skip it.
4. Take the leftover ambiguous cases to someone who trades. 30 minutes settles most of them.

### Market labels: the final judge

> Moved out of this project (sentiment only). The frozen eval file carries ticker and publish time for joining to price data.

Label each headline by the stock's next-day return versus its normal range: more than one standard deviation above is positive, below is negative, otherwise neutral. It's noisy but objective, and it measures what matters: whether sentiment predicts returns.

### Quality check

Spot-check 50 consensus labels by eye. If more than about 5 look clearly wrong, fix the prompt before labeling more.

## Baseline (2–3 days)

Run two off-the-shelf options on the eval set, keep the winner, and read its errors before changing anything.

| Option | Strength | Weakness |
| --- | --- | --- |
| FinBERT (ProsusAI) | Fast, cheap at volume, runs locally | Trained on US/European news; weak on Indian terms |
| LLM zero-shot | Handles Indian terms and context out of the box | Cost and latency at high volume |

Report accuracy and macro-F1 separately for US and India. A single blended number hides the gap you care about.

Then sort the errors into buckets: Indian vocabulary (crore, FII, upper circuit), multi-company headlines, neutral-vs-positive confusion. The biggest bucket decides the next step.

## Do next (clear payoff)

These four steps take roughly two weeks and cover most of the product's value.

| # | Step | Effort | Why |
| --- | --- | --- | --- |
| 1 | Fine-tune on SEntFiN 1.0 | \~0.5 day | 10,753 Indian headlines (ET, Moneycontrol) with entity-level labels. Fixes Indian vocabulary. |
| 2 | Link sentiment to tickers | 2–3 days | A score with no ticker isn't usable. SEntFiN's alias database covers 1,000+ Indian entities. |
| 3 | Test against returns | 2–3 days | Aggregate daily sentiment per ticker; check correlation with next-day returns and volatility. This is the real success metric. |
| 4 | Distill if LLM won | \~2 days | LLM labels \~20k headlines, train a small model on them. Cuts cost 10–100x. |

- [ ] If step 3 shows no predictive signal, stop and rethink sources or aggregation before adding anything else


For zero-shot - always use the cheapest LLM. Always use cheapest LLM, for all kinds of task unless specified by human explicitly.
