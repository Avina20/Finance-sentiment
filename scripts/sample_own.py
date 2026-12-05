"""Draw the own-data eval sample from the collected pool (block 4 of the eval-set plan).

Per market: N headlines naming at least one listed company, ~20% of them naming two or more.
Sectors are taken in turn so each gets an equal share; within a sector, draws are weighted
by 1/(headlines that day) so the few busiest news days don't dominate.

A sample version is written once and never overwritten: re-sampling a larger pool later
means a new version (e.g. --version v1).

Usage: python scripts/sample_own.py [--version v0] [--per-market 200]
"""
import argparse
import json
import sys

import numpy as np
import pandas as pd

from common import HEADLINES, OWN, SEED, read_jsonl, write_csv
from extract_entities import ENTITIES

MULTI_SHARE = 0.20


def draw(df, n, rng):
    """Round-robin over sectors; within each, a random order weighted by 1/(headlines that day)."""
    queues = []
    for _, g in df.groupby("sector", sort=True):
        w = 1.0 / g["date"].map(df["date"].value_counts())
        queues.append(list(rng.choice(g.index, size=len(g), replace=False, p=w / w.sum())))
    picked = []
    while len(picked) < n and any(queues):
        for q in queues:
            if q and len(picked) < n:
                picked.append(q.pop(0))
    return picked


def main(version, per_market):
    out = OWN / f"sample_{version}.csv"
    if out.exists():
        sys.exit(f"{out} exists and is frozen; choose a new --version to re-sample.")

    ents = {r["id"]: r["companies"] for r in read_jsonl(ENTITIES)}
    pool = pd.DataFrame([r for r in read_jsonl(HEADLINES) if r["id"] in ents]).set_index("id")
    pool["companies"] = pool.index.map(ents)
    pool["n_companies"] = pool["companies"].map(len)
    pool = pool[pool["n_companies"] >= 1].copy()
    pool["sector"] = pool["companies"].map(lambda cs: cs[0]["sector"])
    pool["date"] = pool["published_utc"].str[:10]

    rng = np.random.default_rng(SEED)
    chosen = []
    for market in ("US", "IN"):
        m = pool[pool["market"] == market]
        multi, single = m[m["n_companies"] >= 2], m[m["n_companies"] == 1]
        picked = draw(multi, round(per_market * MULTI_SHARE), rng)
        picked += draw(single, per_market - len(picked), rng)
        picked += draw(multi.drop(picked, errors="ignore"), per_market - len(picked), rng)
        s = m.loc[picked]
        chosen.append(s)
        print(f"{market}: {len(s)} of {len(m)} eligible; "
              f"{(s['n_companies'] >= 2).mean():.0%} multi-company; "
              f"{s['date'].nunique()} dates ({s['date'].min()} to {s['date'].max()}); "
              f"sectors {s['sector'].value_counts().to_dict()}")
        if len(s) < per_market:
            print(f"  WARNING: only {len(s)} of {per_market}; collect more days.")

    df = pd.concat(chosen).reset_index()
    df["companies"] = df["companies"].map(lambda cs: json.dumps(cs, ensure_ascii=False))
    cols = ["id", "market", "source", "title", "link", "published_utc", "date",
            "n_companies", "sector", "companies"]
    OWN.mkdir(parents=True, exist_ok=True)
    write_csv(df[cols].sort_values(["market", "published_utc", "id"]), out)
    print(f"wrote {out}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", default="v0")
    ap.add_argument("--per-market", type=int, default=200)
    a = ap.parse_args()
    main(a.version, a.per_market)
