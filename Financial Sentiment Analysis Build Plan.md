# Financial Sentiment Analysis: Build Plan

Sep 26, 2026 · @Avina

## Goal and guiding rule

Ship a financial sentiment signal for US and Indian equities that predicts something useful, then extend coverage only where it adds signal.

The rule: data coverage and predictive value beat model accuracy. Once a change moves the eval set by less than about 2 points, stop tuning and spend the time on coverage instead.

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

- [ ] Confirm SEntFiN license allows commercial use before step 1
- [ ] If step 3 shows no predictive signal, stop and rethink sources or aggregation before adding anything else

## Gated work (only if the gate passes)

Each item has a cheap test first. Build only if the test says yes.

| Work | Gate (cheap test first) | If it passes | Effort |
| --- | --- | --- | --- |
| Hinglish social sentiment | Pull 2–3 weeks of Hinglish posts on 20–30 tickers. Do they surface events or sentiment shifts English news missed or reported later? | Multi-LLM consensus labeling, human spot-checks, fine-tune MuRIL starting from SemEval-2020 Task 9 data | 2–3 weeks |
| Target-aware sentiment | Do customers ask questions like "good for the company, bad for consumers"? | Borrow the FinancES setup: separate labels for company, competitors and consumers | \~1 week |
| Hindi domain pretraining | Only after Hinglish work proves Hindi carries signal | Continue pretraining MuRIL on Hindi business news, then label 500–1,000 examples (the FinBERT-PT-BR recipe) | Weeks |

## Skip list

These cost hours or weeks for small or no gains. Revisit only with a specific reason.

| Skip | Reason | Revisit if |
| --- | --- | --- |
| Building a custom lexicon (Chinese/German-style) | Transformers beat dictionaries on accuracy | A client demands fully explainable scores |
| Translating Financial PhraseBank to Hindi | Old European news, formal tone, non-commercial license | Never, for a paid product |
| Hindi newspapers as a source | Mostly rewrites of English reporting | The duplicate test shows unique content |
| Model shopping, ensembles, hyperparameter sweeps | This is where the 0.05 gains live | Eval gains are still above 2 points per change |
| Hugging Face models without a paper | Often leaked or unvalidated; one Japanese model reports 100% accuracy | Never as a primary model |

## Key resources and license checks

| Resource | Used in | License to confirm |
| --- | --- | --- |
| [FinBERT (ProsusAI)](https://github.com/ProsusAI/finBERT) | Baseline | Check repo license |
| [SEntFiN 1.0](https://github.com/pyRis/SEntFiN) ([paper](https://arxiv.org/pdf/2305.12257)) | Step 1, step 2 | Commercial use not confirmed |
| [Financial PhraseBank](https://huggingface.co/datasets/takala/financial_phrasebank) | Optional extra training data | Believed non-commercial; verify |
| [SemEval-2020 Task 9 Hinglish data](https://arxiv.org/abs/2601.05091) | Hinglish (gated) | Check task data terms |
| [FinBERT-PT-BR](https://huggingface.co/lucas-leme/FinBERT-PT-BR) | Recipe reference for Hindi pretraining | Reference only |
| [FinancES 2023](http://journal.sepln.org/sepln/ojs/ojs/index.php/pln/article/view/6571) | Target-aware design (gated) | Reference only |
| [Arabic Saudi LLM sentiment](https://aclanthology.org/2026.osact-1.2/) | LLM consensus labeling recipe | Reference only |

Open question: which LLM to use for zero-shot and labeling, given cost at your expected volume.
