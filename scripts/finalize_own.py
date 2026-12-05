"""Quality check and freeze for the own-data eval set (blocks 7-8 of the eval-set plan).

  spotcheck  Write data/own/spotcheck_<v>.csv: 50 random agreed labels (25 per market) for a
             human to mark `looks_wrong` = y/n.
  freeze     Refuse if more than 5 look wrong (fix the prompt instead), merge the human review
             of disagreements, and write eval/own_<v>.csv once; it is never overwritten.

Usage: python scripts/finalize_own.py spotcheck|freeze [--version v0]
"""
import argparse
import sys

import pandas as pd

from common import EVAL, LABELS, OWN, SEED, write_csv

SPOT_PER_MARKET = 25
MAX_WRONG = 5


def read(path):
    return pd.read_csv(path, keep_default_na=False)


def spotcheck(version):
    out = OWN / f"spotcheck_{version}.csv"
    if out.exists():
        sys.exit(f"{out} exists (may hold your marks); not overwriting.")
    df = read(OWN / f"llm_labels_{version}.csv")
    agreed = df[df["status"] == "agreed"]
    picks = pd.concat(g.sample(min(len(g), SPOT_PER_MARKET), random_state=SEED)
                      for _, g in agreed.groupby("market"))
    picks = picks[["id", "company_no", "market", "title", "company", "consensus"]].copy()
    picks["looks_wrong"] = ""  # human fills: y / n
    write_csv(picks, out)
    print(f"wrote {out} ({len(picks)} rows). Mark looks_wrong = y or n for every row.")


def freeze(version):
    out = EVAL / f"own_{version}.csv"
    if out.exists():
        sys.exit(f"{out} is frozen; make a new version instead.")

    marks = read(OWN / f"spotcheck_{version}.csv")["looks_wrong"].str.strip().str.lower()
    if not marks.isin(["y", "n"]).all():
        sys.exit("Mark every spot-check row y or n first.")
    if (marks == "y").sum() > MAX_WRONG:
        sys.exit(f"Spot-check failed: {(marks == 'y').sum()} wrong (limit {MAX_WRONG}). "
                 "Fix the labeling prompt and relabel.")

    df = read(OWN / f"llm_labels_{version}.csv")
    review = read(OWN / f"review_{version}.csv")[["id", "company_no", "review_label"]]
    df = df.merge(review, on=["id", "company_no"], how="left").fillna({"review_label": ""})
    df["review_label"] = df["review_label"].str.strip().str.lower()
    df["label"] = df["consensus"].where(df["status"] == "agreed", df["review_label"])
    df["label_source"] = df["status"].map({"agreed": "llm_consensus", "disagree": "human"})

    excluded = df[~df["label"].isin(LABELS)]
    df = df[df["label"].isin(LABELS)]
    model_cols = [c for c in df.columns if c.startswith("llm_")]
    cols = ["id", "market", "published_utc", "title", "company_no", "company", "ticker",
            "sector", "label", "label_source"] + model_cols
    write_csv(df[cols].sort_values(["market", "id", "company_no"]), out)

    print(f"froze {out}: {len(df)} pairs from {df['id'].nunique()} headlines; "
          f"{len(excluded)} excluded (skipped or not yet reviewed)")
    for market in ("US", "IN"):
        d = df[df["market"] == market]
        print(f"  {market}: {d['id'].nunique()} headlines, labels "
              f"{d['label'].value_counts().to_dict()}, sources "
              f"{d['label_source'].value_counts().to_dict()}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["spotcheck", "freeze"])
    ap.add_argument("--version", default="v0")
    a = ap.parse_args()
    {"spotcheck": spotcheck, "freeze": freeze}[a.command](a.version)
