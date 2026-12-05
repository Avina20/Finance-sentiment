"""Shared paths and helpers for the eval-set build scripts."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
EVAL = ROOT / "eval"
TRAIN = ROOT / "train"

SEED = 42
LABELS = ("positive", "negative", "neutral")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_csv(df, path):
    """Write a CSV with fixed encoding and line endings so hashes are stable across platforms."""
    df.to_csv(path, index=False, encoding="utf-8", lineterminator="\n")


def write_json(obj, path):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, indent=2, sort_keys=True, ensure_ascii=False)
        f.write("\n")

COLLECTED = ROOT / "data" / "collected"
OWN = ROOT / "data" / "own"
HEADLINES = COLLECTED / "headlines.jsonl"


def read_jsonl(path):
    if not Path(path).exists():
        return []
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def write_jsonl(rows, path):
    """Rewrite a JSONL file atomically (write to a temp file, then replace)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n")
    tmp.replace(path)
