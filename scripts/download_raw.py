"""Download the raw borrowed eval-set sources into data/raw/ and verify pinned SHA-256 hashes.

Usage: python scripts/download_raw.py [--force]
"""
import sys

import requests

from common import RAW, sha256

SENTFIN_BASE = "https://raw.githubusercontent.com/pyRis/SEntFiN/main/"
PHRASEBANK_URL = (
    "https://huggingface.co/datasets/takala/financial_phrasebank/resolve/main/"
    "data/FinancialPhraseBank-v1.0.zip"
)

# (url, local path relative to data/raw, expected sha256). Hashes pinned on 2026-10-07.
SOURCES = [
    (SENTFIN_BASE + "SEntFiN.csv", "sentfin/SEntFiN.csv",
     "570af7ba58f724f3fcc414dd5ba80da5b1a3b342134d76c6ebdf53a32c54a92f"),
    (SENTFIN_BASE + "entity_list_comprehensive.csv", "sentfin/entity_list_comprehensive.csv",
     "6ace045edc54c90bc0695ee5a78afec9f7a5294844ccfd0c9e85a14aeea4916b"),
    (SENTFIN_BASE + "LICENSE", "sentfin/LICENSE",
     "961d32986ac3fa2fe2e55ebc7bbae1ba8d632412e98493d73bdf59f0ad8fc65f"),
    (PHRASEBANK_URL, "FinancialPhraseBank-v1.0.zip",
     "0e1a06c4900fdae46091d031068601e3773ba067c7cecb5b0da1dcba5ce989a6"),
]


def main(force=False):
    for url, rel, expected in SOURCES:
        path = RAW / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if force or not path.exists():
            resp = requests.get(url, timeout=120)
            resp.raise_for_status()
            path.write_bytes(resp.content)
            print(f"downloaded {rel} ({len(resp.content):,} bytes)")
        actual = sha256(path)
        if actual != expected:
            sys.exit(f"SHA-256 mismatch for {rel}: expected {expected}, got {actual}. "
                     "Upstream changed; review before re-pinning.")
        print(f"ok {rel} {actual}")


if __name__ == "__main__":
    main(force="--force" in sys.argv)
