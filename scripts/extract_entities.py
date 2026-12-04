"""Find the listed companies in each collected headline, so all labelers label the same ones.

The model returns each company's name, ticker and sector. Only headlines not already in
data/own/entities.jsonl are processed.

Usage: python scripts/extract_entities.py [--model MODEL]
"""
import argparse

from common import HEADLINES, OWN, read_jsonl, write_jsonl
from llm import generate_json

ENTITIES = OWN / "entities.jsonl"
DEFAULT_MODEL = "claude-haiku-5-5"
BATCH = 20

EXCHANGE = {"US": "a US exchange (NYSE or Nasdaq)", "IN": "India's NSE"}
SECTORS = ["Communication Services", "Consumer Discretionary", "Consumer Staples", "Energy",
           "Financials", "Health Care", "Industrials", "Information Technology", "Materials",
           "Real Estate", "Utilities"]

PROMPT = """For each financial news headline below, list every company mentioned whose shares
are listed on {exchange}, with its ticker there and its GICS sector. Skip regulators,
indices, funds, people, countries and unlisted companies. Use an empty list if there are none.

Headlines:
{items}"""

COMPANY = {"type": "object", "additionalProperties": False,
           "required": ["name", "ticker", "sector"],
           "properties": {"name": {"type": "string"}, "ticker": {"type": "string"},
                          "sector": {"type": "string", "enum": SECTORS}}}
HEADLINE = {"type": "object", "additionalProperties": False, "required": ["id", "companies"],
            "properties": {"id": {"type": "string"},
                           "companies": {"type": "array", "items": COMPANY}}}
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["headlines"],
          "properties": {"headlines": {"type": "array", "items": HEADLINE}}}


def main(model):
    done = {r["id"]: r for r in read_jsonl(ENTITIES)}
    todo = [r for r in read_jsonl(HEADLINES) if r["id"] not in done]
    print(f"{len(todo)} new headlines to extract with {model}")

    for market in ("US", "IN"):
        rows = [r for r in todo if r["market"] == market]
        for i in range(0, len(rows), BATCH):
            batch = rows[i:i + BATCH]
            items = "\n".join(f"[{r['id']}] {r['title']}" for r in batch)
            out = generate_json(model, PROMPT.format(exchange=EXCHANGE[market], items=items), SCHEMA)
            ids = {r["id"] for r in batch}
            for o in out["headlines"]:
                if o["id"] in ids:
                    done[o["id"]] = {"id": o["id"], "market": market, "companies": o["companies"]}
            write_jsonl(sorted(done.values(), key=lambda r: r["id"]), ENTITIES)

    for market in ("US", "IN"):
        n = [len(r["companies"]) for r in done.values() if r["market"] == market]
        print(f"{market}: {len(n)} headlines, {sum(x >= 1 for x in n)} name a listed company, "
              f"{sum(x >= 2 for x in n)} name two or more")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=DEFAULT_MODEL)
    main(ap.parse_args().model)
