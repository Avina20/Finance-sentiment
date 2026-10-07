"""Build the SEntFiN 500-headline holdout (eval/) and the remaining training split (train/).

Steps: parse entity labels tolerantly, profile, de-duplicate on normalised title (dropping
groups whose labels conflict), then a stratified 500-row holdout with a fixed seed.
"""
import ast
import json
import re
from collections import Counter

import pandas as pd
from sklearn.model_selection import train_test_split

from common import EVAL, LABELS, RAW, SEED, TRAIN, write_csv, write_json

HOLDOUT_SIZE = 500
MAX_STRATUM_DRIFT = 0.02

# One `'<entity>': '<label>'` pair. The entity may itself contain apostrophes
# ("Osian's Art Fund"), so it ends only at a quote followed by `: '<label>'` and then `,` or `}`.
PAIR_RE = re.compile(
    r"""(?P<q>['"])(?P<entity>.+?)(?P=q)\s*:\s*'(?P<label>positive|negative|neutral)'\s*(?=,|\}$)"""
)
def parse_regex(s):
    s = s.strip()
    matches = list(PAIR_RE.finditer(s))
    # Everything outside the matched pairs must be dict punctuation, or some text was skipped.
    leftover = PAIR_RE.sub("", s)
    if not matches or not s.startswith("{") or re.sub(r"[{},\s]", "", leftover):
        raise ValueError(f"unparseable Decisions: {s!r}")
    return [(m["entity"], m["label"]) for m in matches]


def parse_decisions(s):
    """Return (list of (entity, label) pairs, used_fallback)."""
    try:
        d = ast.literal_eval(s)
    except (ValueError, SyntaxError):
        return parse_regex(s), True
    pairs = list(d.items())
    # The regex must agree with literal_eval wherever literal_eval works, or the fallback is untrusted.
    assert parse_regex(s) == pairs, f"regex/literal_eval disagree on {s!r}"
    return pairs, False


def normalise(title):
    t = re.sub(r"[^\w\s]", "", title.lower())
    return re.sub(r"\s+", " ", t).strip()


def headline_label(pairs):
    labels = {lab for _, lab in pairs}
    return labels.pop() if len(labels) == 1 else "mixed"


def has_conflict(group):
    """True if the same entity (case-insensitive) gets different labels within a duplicate group."""
    seen = {}
    for pairs in group["pairs"]:
        for ent, lab in pairs:
            if seen.setdefault(ent.casefold(), lab) != lab:
                return True
    return False


def to_long(df):
    rows = [
        {"S No.": sno, "Title": title, "entity": ent, "label": lab}
        for sno, title, pairs in zip(df["S No."], df["Title"], df["pairs"])
        for ent, lab in pairs
    ]
    return pd.DataFrame(rows, columns=["S No.", "Title", "entity", "label"])


def to_wide(df):
    out = df[["S No.", "Title", "Decisions", "Words", "n_entities", "entity_type", "headline_label"]].copy()
    out.insert(3, "decisions_json", [json.dumps(dict(p), ensure_ascii=False) for p in df["pairs"]])
    return out


def proportions(series):
    return (series.value_counts(normalize=True)).sort_index()


def main():
    raw = pd.read_csv(RAW / "sentfin" / "SEntFiN.csv")
    assert list(raw.columns) == ["S No.", "Title", "Decisions", "Words"], raw.columns
    assert len(raw) == 10753 and not raw.isna().any().any() and raw["S No."].is_unique
    df = raw.sort_values("S No.").reset_index(drop=True)

    parsed = [parse_decisions(s) for s in df["Decisions"]]
    df["pairs"] = [p for p, _ in parsed]
    fallback_snos = [int(sno) for sno, (_, fb) in zip(df["S No."], parsed) if fb]
    for pairs in df["pairs"]:
        assert len(pairs) >= 1 and all(lab in LABELS for _, lab in pairs)
    dup_key_rows = int(sum(len(p) != len({e for e, _ in p}) for p in df["pairs"]))

    df["n_entities"] = df["pairs"].str.len()
    df["entity_type"] = (df["n_entities"] > 1).map({True: "multi", False: "single"})
    df["headline_label"] = df["pairs"].map(headline_label)
    df["stratum"] = df["entity_type"] + "/" + df["headline_label"]
    df["norm_title"] = df["Title"].map(normalise)

    # --- Profile ---------------------------------------------------------------
    entity_labels = Counter(lab for p in df["pairs"] for _, lab in p)
    exact_sizes = df.groupby("Title").size()
    norm_groups = df.groupby("norm_title")
    norm_sizes = norm_groups.size()
    dup_groups = [g for _, g in norm_groups if len(g) > 1]
    conflict_groups = [g for g in dup_groups if has_conflict(g)]
    nonidentical_ok = [
        g for g in dup_groups
        if not has_conflict(g) and len({json.dumps(p) for p in g["pairs"]}) > 1
    ]

    # --- De-duplicate before splitting -------------------------------------------
    conflict_titles = {g["norm_title"].iat[0] for g in conflict_groups}
    conflict_rows = int(df["norm_title"].isin(conflict_titles).sum())
    dedup = df[~df["norm_title"].isin(conflict_titles)]
    dedup = dedup.drop_duplicates("norm_title", keep="first").reset_index(drop=True)  # lowest S No.
    assert dedup["norm_title"].is_unique

    # --- Stratified holdout --------------------------------------------------------
    train_df, hold_df = train_test_split(
        dedup, test_size=HOLDOUT_SIZE, stratify=dedup["stratum"], random_state=SEED
    )
    hold_df = hold_df.sort_values("S No.").reset_index(drop=True)
    train_df = train_df.sort_values("S No.").reset_index(drop=True)

    assert len(hold_df) == HOLDOUT_SIZE
    assert len(hold_df) + len(train_df) == len(dedup)
    assert not set(hold_df["S No."]) & set(train_df["S No."])
    assert not set(hold_df["norm_title"]) & set(train_df["norm_title"])
    full_p, hold_p = proportions(dedup["stratum"]), proportions(hold_df["stratum"])
    drift = (hold_p.reindex(full_p.index, fill_value=0) - full_p).abs()
    assert drift.max() <= MAX_STRATUM_DRIFT, drift

    # --- Write -----------------------------------------------------------------------
    EVAL.mkdir(exist_ok=True)
    TRAIN.mkdir(exist_ok=True)
    write_csv(to_wide(hold_df), EVAL / "sentfin_holdout.csv")
    write_csv(to_long(hold_df), EVAL / "sentfin_holdout_long.csv")
    write_csv(to_wide(train_df), TRAIN / "sentfin_train.csv")
    write_csv(to_long(train_df), TRAIN / "sentfin_train_long.csv")

    stats = {
        "raw_rows": len(df),
        "parse_fallback_rows": len(fallback_snos),
        "parse_fallback_s_no": fallback_snos,
        "rows_with_repeated_entity_key": dup_key_rows,
        "entities_per_headline": {str(k): int(v) for k, v in df["n_entities"].value_counts().sort_index().items()},
        "entity_label_counts": dict(sorted(entity_labels.items())),
        "total_entity_labels": sum(entity_labels.values()),
        "headline_label_counts_raw": df["stratum"].value_counts().sort_index().to_dict(),
        "exact_duplicate_title_groups": int((exact_sizes > 1).sum()),
        "exact_duplicate_title_extra_rows": int((exact_sizes - 1).sum()),
        "normalised_duplicate_groups": len(dup_groups),
        "normalised_duplicate_extra_rows": int((norm_sizes - 1).sum()),
        "normalised_duplicate_groups_conflicting": len(conflict_groups),
        "rows_dropped_in_conflicting_groups": conflict_rows,
        "normalised_duplicate_groups_differing_but_not_conflicting": len(nonidentical_ok),
        "conflict_examples": [
            {"s_no": [int(x) for x in g["S No."]], "titles": list(g["Title"]), "decisions": list(g["Decisions"])}
            for g in conflict_groups[:5]
        ],
        "dedup_rows": len(dedup),
        "holdout_rows": len(hold_df),
        "train_rows": len(train_df),
        "holdout_entity_rows": int(hold_df["n_entities"].sum()),
        "train_entity_rows": int(train_df["n_entities"].sum()),
        "holdout_entity_label_counts": dict(sorted(Counter(l for p in hold_df["pairs"] for _, l in p).items())),
        "strata": {
            s: {
                "dedup_n": int((dedup["stratum"] == s).sum()),
                "holdout_n": int((hold_df["stratum"] == s).sum()),
                "dedup_pct": round(100 * float(full_p[s]), 2),
                "holdout_pct": round(100 * float(hold_p.get(s, 0)), 2),
            }
            for s in full_p.index
        },
        "max_stratum_drift_pct": round(100 * float(drift.max()), 2),
        "seed": SEED,
    }
    write_json(stats, EVAL / "sentfin_stats.json")
    print(json.dumps(stats, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
