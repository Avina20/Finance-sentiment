"""Build eval/phrasebank_allagree.csv from Financial PhraseBank v1.0 (all-annotators-agree subset).

Licence is CC BY-NC-SA 3.0: internal evaluation only, never train on it for the product.
Text is kept verbatim. The source already contains mojibake (e.g. "Sepp+\xf1l+\xf1" for
"Seppala" with umlauts) from an upstream UTF-8 -> CP437 -> ASCII round trip; it is counted, not repaired.
"""
import json
import re
import zipfile
from collections import Counter

import pandas as pd

from common import EVAL, LABELS, RAW, write_csv, write_json

MEMBER = "FinancialPhraseBank-v1.0/Sentences_AllAgree.txt"
EXPECTED_ROWS = 2264
ENCODING = "iso-8859-1"
# Upstream mojibake signature: a '+' or '-' standing in for a CP437 box-drawing char, then a Latin-1 char.
MOJIBAKE_RE = re.compile(r"[+\-][\xa0-\xff]")


def main():
    with zipfile.ZipFile(RAW / "FinancialPhraseBank-v1.0.zip") as z:
        raw = z.read(MEMBER)

    # Latin-1 maps every byte, so "no decode error" is guaranteed; the real checks are that the file
    # is not UTF-8 and holds no C1 control bytes (0x80-0x9f), which would mean cp1252 was intended.
    try:
        raw.decode("utf-8")
        is_utf8 = True
    except UnicodeDecodeError:
        is_utf8 = False
    assert not is_utf8, "file decodes as UTF-8; revisit ENCODING"
    assert not re.search(rb"[\x80-\x9f]", raw), "C1 control bytes present; cp1252 may be intended"
    text = raw.decode(ENCODING)

    lines = text.split("\r\n")
    assert lines[-1] == "", "expected a trailing CRLF"
    lines = lines[:-1]
    assert not any("\n" in l or "\r" in l for l in lines)

    rows = []
    for i, line in enumerate(lines, start=1):
        sentence, sep, label = line.rpartition("@")
        assert sep, f"line {i} has no '@'"
        rows.append({"id": i, "sentence": sentence.strip(), "label": label.strip()})
    df = pd.DataFrame(rows, columns=["id", "sentence", "label"])

    assert len(df) == EXPECTED_ROWS, len(df)
    assert set(df["label"]) <= set(LABELS), set(df["label"])
    assert (df["sentence"] != "").all()

    dup_mask = df.duplicated("sentence", keep=False)
    dup_groups = df[dup_mask].groupby("sentence")
    conflicting = [s for s, g in dup_groups if g["label"].nunique() > 1]
    mojibake_ids = [int(i) for i, s in zip(df["id"], df["sentence"]) if MOJIBAKE_RE.search(s)]
    non_ascii = Counter(ch for s in df["sentence"] for ch in s if ord(ch) > 127)

    EVAL.mkdir(exist_ok=True)
    write_csv(df, EVAL / "phrasebank_allagree.csv")

    stats = {
        "rows": len(df),
        "source_encoding": ENCODING,
        "label_counts": df["label"].value_counts().sort_index().to_dict(),
        "duplicate_sentence_groups": dup_groups.ngroups,
        "duplicate_sentence_extra_rows": int(dup_mask.sum() - dup_groups.ngroups),
        "duplicate_groups_conflicting_labels": len(conflicting),
        "duplicate_examples": [
            {"ids": [int(x) for x in g["id"]], "sentence": s, "labels": list(g["label"])}
            for s, g in list(dup_groups)[:5]
        ],
        "rows_with_upstream_mojibake": len(mojibake_ids),
        "mojibake_ids": mojibake_ids,
        "non_ascii_chars": {f"U+{ord(c):04X}": n for c, n in sorted(non_ascii.items())},
    }
    write_json(stats, EVAL / "phrasebank_stats.json")
    print(json.dumps(stats, indent=2, ensure_ascii=True))


if __name__ == "__main__":
    main()
