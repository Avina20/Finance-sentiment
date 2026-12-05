"""Baseline evaluation: FinBERT and LLM zero-shot against all three eval sets.

Outputs accuracy and macro-F1 per dataset and per market, plus a CSV of errors for
manual bucket analysis.

Usage:
    python scripts/baseline.py [--llm-model claude-haiku-5-5] [--skip-finbert] [--skip-llm]
"""
import argparse
import json
import sys
from pathlib import Path

import pandas as pd
from sklearn.metrics import accuracy_score, f1_score

from common import EVAL, LABELS
from llm import generate_json

# ---------------------------------------------------------------------------
# Data loaders — each returns a DataFrame with columns:
#   dataset, market, text, company (or ""), true_label
# ---------------------------------------------------------------------------

def load_sentfin():
    df = pd.read_csv(EVAL / "sentfin_holdout.csv")
    rows = []
    for _, r in df.iterrows():
        decisions = json.loads(r["decisions_json"])
        for company, label in decisions.items():
            rows.append({
                "dataset": "sentfin",
                "market": "IN",
                "text": r["Title"],
                "company": company,
                "true_label": label,
            })
    return pd.DataFrame(rows)


def load_phrasebank():
    df = pd.read_csv(EVAL / "phrasebank_allagree.csv")
    return pd.DataFrame({
        "dataset": "phrasebank",
        "market": "US",
        "text": df["sentence"],
        "company": "",
        "true_label": df["label"],
    })


def load_own():
    df = pd.read_csv(EVAL / "own_v1.csv")
    return pd.DataFrame({
        "dataset": "own_v1",
        "market": df["market"],
        "text": df["title"],
        "company": df["company"],
        "true_label": df["label"],
    })


# ---------------------------------------------------------------------------
# FinBERT
# ---------------------------------------------------------------------------

FINBERT_MAP = {"positive": "positive", "negative": "negative", "neutral": "neutral"}

def run_finbert(df):
    try:
        from transformers import pipeline
    except ImportError:
        sys.exit("transformers not installed. Run: pip install transformers torch")

    print("Loading FinBERT (ProsusAI/finbert)…")
    pipe = pipeline("text-classification", model="ProsusAI/finbert",
                    truncation=True, max_length=512)

    texts = df["text"].tolist()
    print(f"  Running FinBERT on {len(texts)} examples…")
    raw = pipe(texts, batch_size=32)
    preds = [FINBERT_MAP.get(r["label"].lower(), "neutral") for r in raw]
    return preds


# ---------------------------------------------------------------------------
# LLM zero-shot
# ---------------------------------------------------------------------------

SCHEMA_SINGLE = {
    "type": "object",
    "additionalProperties": False,
    "required": ["label"],
    "properties": {"label": {"type": "string", "enum": list(LABELS)}},
}

SCHEMA_BATCH = {
    "type": "object",
    "additionalProperties": False,
    "required": ["items"],
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["idx", "label"],
                "properties": {
                    "idx": {"type": "integer"},
                    "label": {"type": "string", "enum": list(LABELS)},
                },
            },
        }
    },
}

PROMPT_WITH_COMPANY = """\
Label the sentiment of each financial news item from the perspective of a shareholder
of the named company. Use positive (good for the share price), negative (bad), or
neutral (no clear impact).

{items}"""

PROMPT_NO_COMPANY = """\
Label the sentiment of each financial news sentence.
Use positive, negative, or neutral.

{items}"""

BATCH = 20


def _format_item(idx, row):
    if row["company"]:
        return f"[{idx}] Company: {row['company']}\nHeadline: {row['text']}"
    return f"[{idx}] {row['text']}"


def run_llm(df, model):
    records = df.to_dict("records")
    preds = [""] * len(records)
    has_company = any(r["company"] for r in records)
    prompt_tpl = PROMPT_WITH_COMPANY if has_company else PROMPT_NO_COMPANY

    for start in range(0, len(records), BATCH):
        batch = records[start:start + BATCH]
        items_text = "\n\n".join(_format_item(i, r) for i, r in enumerate(batch))
        prompt = prompt_tpl.format(items=items_text)
        result = generate_json(model, prompt, SCHEMA_BATCH)
        for entry in result["items"]:
            preds[start + entry["idx"]] = entry["label"]
        if start % 100 == 0 and start > 0:
            print(f"  LLM: {start}/{len(records)} done")

    return preds


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------

def report(name, true, pred):
    true = list(true)
    pred = list(pred)
    acc = accuracy_score(true, pred)
    f1 = f1_score(true, pred, labels=list(LABELS), average="macro", zero_division=0)
    print(f"  {name:30s}  acc={acc:.3f}  macro-F1={f1:.3f}  n={len(true)}")
    return {"name": name, "acc": acc, "macro_f1": f1, "n": len(true)}


def evaluate(df, preds, model_name):
    rows = []
    print(f"\n--- {model_name} ---")
    rows.append(report("overall", df["true_label"], preds))
    for dataset in df["dataset"].unique():
        m = df["dataset"] == dataset
        rows.append(report(dataset, df.loc[m, "true_label"], [p for p, f in zip(preds, m) if f]))
    for market in df["market"].unique():
        m = df["market"] == market
        rows.append(report(market, df.loc[m, "true_label"], [p for p, f in zip(preds, m) if f]))
    for ds in df["dataset"].unique():
        for mkt in df["market"].unique():
            m = (df["dataset"] == ds) & (df["market"] == mkt)
            if m.sum() == 0:
                continue
            rows.append(report(f"{ds}/{mkt}", df.loc[m, "true_label"],
                               [p for p, f in zip(preds, m) if f]))
    return rows


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main(llm_model, skip_finbert, skip_llm):
    print("Loading eval sets…")
    df = pd.concat([load_sentfin(), load_phrasebank(), load_own()], ignore_index=True)
    print(f"  {len(df)} total examples  "
          f"({df['dataset'].value_counts().to_dict()})")

    out_dir = Path(__file__).resolve().parent.parent / "results"
    out_dir.mkdir(exist_ok=True)

    all_metrics = []

    if not skip_finbert:
        print("\nRunning FinBERT…")
        fb_preds = run_finbert(df)
        df["finbert"] = fb_preds
        all_metrics.extend(evaluate(df, fb_preds, "FinBERT"))
        # errors
        err = df[df["finbert"] != df["true_label"]].copy()
        err["model"] = "finbert"
        err["pred"] = err["finbert"]
        err[["dataset","market","text","company","true_label","pred","model"]].to_csv(
            out_dir / "errors_finbert.csv", index=False, encoding="utf-8", lineterminator="\n")

    if not skip_llm:
        print(f"\nRunning LLM zero-shot ({llm_model})…")
        llm_preds = run_llm(df, llm_model)
        df["llm"] = llm_preds
        all_metrics.extend(evaluate(df, llm_preds, f"LLM ({llm_model})"))
        err = df[df["llm"] != df["true_label"]].copy()
        err["model"] = llm_model
        err["pred"] = err["llm"]
        err[["dataset","market","text","company","true_label","pred","model"]].to_csv(
            out_dir / "errors_llm.csv", index=False, encoding="utf-8", lineterminator="\n")

    metrics_df = pd.DataFrame(all_metrics)
    metrics_df.to_csv(out_dir / "baseline_metrics.csv", index=False,
                      encoding="utf-8", lineterminator="\n")
    print(f"\nMetrics saved to results/baseline_metrics.csv")
    print(f"Error CSVs saved to results/errors_*.csv")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--llm-model", default="claude-haiku-5-5")
    ap.add_argument("--skip-finbert", action="store_true")
    ap.add_argument("--skip-llm", action="store_true")
    a = ap.parse_args()
    main(a.llm_model, a.skip_finbert, a.skip_llm)
