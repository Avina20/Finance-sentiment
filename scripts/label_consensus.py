"""LLM-consensus sentiment labels for the own-data sample (block 5 of the eval-set plan).

Each model (one per vendor: Gemini, OpenAI, Claude) gets the same prompt and labels every
(headline, company) pair from a shareholder's point of view. Pairs where all models agree
are accepted; the rest go to data/own/review_<version>.csv for a human to settle or skip.

Usage: python scripts/label_consensus.py [--version v0] [--models m1,m2,m3]
"""
import argparse
import json
import sys

import pandas as pd

from common import LABELS, OWN, write_csv
from llm import generate_json

# One model per vendor so their errors are independent. Confirm the Gemini and OpenAI ids
# against each key's model list before the first live run.
DEFAULT_MODELS = ["gemini-2.5-pro", "gpt-5", "claude-opus-5-5"]
BATCH = 10

PROMPT = """You are labeling financial news headlines for a sentiment dataset ({market} equities).

For each headline, label every numbered company separately with how the news would make
someone who holds that company's shares feel:
- positive: happy; the news is likely good for the share price
- negative: upset; the news is likely bad for the share price
- neutral: would not care; routine or purely factual news with no clear impact

Judge only from the headline text, and judge each company on its own: the same news can be
good for one company and bad for another. Answer for every company number.

Headlines:
{items}"""

LABEL = {"type": "object", "additionalProperties": False, "required": ["company_no", "label"],
         "properties": {"company_no": {"type": "integer"},
                        "label": {"type": "string", "enum": list(LABELS)}}}
HEADLINE = {"type": "object", "additionalProperties": False, "required": ["id", "labels"],
            "properties": {"id": {"type": "string"},
                           "labels": {"type": "array", "items": LABEL}}}
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["headlines"],
          "properties": {"headlines": {"type": "array", "items": HEADLINE}}}


def format_item(row):
    cos = "\n".join(f"    {n}. {c['name']} ({c['ticker']})"
                    for n, c in enumerate(row["companies"], 1))
    return f"[{row['id']}] {row['title']}\n{cos}"


def label_with(model, sample):
    """Return {(id, company_no): label} for one model over the whole sample."""
    out = {}
    for market, name in (("US", "US"), ("IN", "Indian")):
        rows = sample[sample["market"] == market].to_dict("records")
        for i in range(0, len(rows), BATCH):
            items = "\n".join(format_item(r) for r in rows[i:i + BATCH])
            res = generate_json(model, PROMPT.format(market=name, items=items), SCHEMA)
            for o in res["headlines"]:
                for lab in o["labels"]:
                    out[(o["id"], lab["company_no"])] = lab["label"]
        print(f"  {model} {market}: {len(rows)} headlines labeled")
    return out


def main(version, models):
    review_path = OWN / f"review_{version}.csv"
    if review_path.exists():
        sys.exit(f"{review_path} exists (may hold your review); not overwriting.")
    sample = pd.read_csv(OWN / f"sample_{version}.csv")
    sample["companies"] = sample["companies"].map(json.loads)

    df = pd.DataFrame([{"id": r["id"], "market": r["market"],
                        "published_utc": r["published_utc"], "title": r["title"], "n_companies": r["n_companies"], "company_no": n,
                        "company": c["name"], "ticker": c["ticker"], "sector": c["sector"]}
                       for r in sample.to_dict("records")
                       for n, c in enumerate(r["companies"], 1)])

    model_cols = []
    for m in models:
        labels = label_with(m, sample)
        col = "llm_" + m.replace("-", "_").replace(".", "_")
        df[col] = [labels.get(k, "") for k in zip(df["id"], df["company_no"])]
        model_cols.append(col)

    votes = df[model_cols]
    agree = (votes != "").all(axis=1) & (votes.nunique(axis=1) == 1)
    df["consensus"] = votes.iloc[:, 0].where(agree, "")
    df["status"] = agree.map({True: "agreed", False: "disagree"})
    write_csv(df, OWN / f"llm_labels_{version}.csv")

    review = df.loc[~agree, ["id", "company_no", "market", "title", "company"] + model_cols].copy()
    review["review_label"] = ""  # human fills: positive / negative / neutral / skip
    write_csv(review, review_path)

    print(f"{len(df)} (headline, company) pairs, {agree.mean():.1%} agreed; "
          f"{(~agree).sum()} to review in {review_path}")
    for market in ("US", "IN"):
        mm = df["market"] == market
        print(f"  {market}: agreement {agree[mm].mean():.1%}; consensus labels "
              f"{df.loc[mm & agree, 'consensus'].value_counts().to_dict()}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", default="v0")
    ap.add_argument("--models", default=",".join(DEFAULT_MODELS))
    a = ap.parse_args()
    main(a.version, [m.strip() for m in a.models.split(",") if m.strip()])
