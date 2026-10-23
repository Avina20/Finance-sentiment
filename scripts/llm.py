"""One structured-output call for three vendors, so labels can come from independent models.

  generate_json(model, prompt, schema) -> parsed JSON matching `schema`

The vendor is picked from the model name: `gemini-*` -> Google Gemini (REST), `claude-*` ->
Anthropic, anything else -> OpenAI. `schema` is standard JSON Schema with an object at the
top level, every property required and additionalProperties false (the strictest common
subset; it is converted for Gemini).

Keys come from the environment or a git-ignored `.env` in the project root:
GEMINI_API_KEY, OPENAI_API_KEY, ANTHROPIC_API_KEY.

Every response is cached under data/llm_cache/<model>/<sha256 of request>.json, so re-runs
cost nothing and reproduce the same labels.
"""
import hashlib
import json
import os
import random
import time

import requests

from common import ROOT

CACHE = ROOT / "data" / "llm_cache"
MAX_TRIES = 8
CLAUDE_EFFORT = "medium"
_clients = {}


def api_key(name):
    key = os.environ.get(name)
    env = ROOT / ".env"
    if not key and env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            k, _, v = line.partition("=")
            if k.strip() == name:
                key = v.strip().strip('"').strip("'")
    if not key:
        raise SystemExit(f"No {name}: set it in the environment or in .env in the project root.")
    return key


def vendor(model):
    if model.startswith("gemini-"):
        return "gemini"
    if model.startswith("claude-"):
        return "anthropic"
    return "openai"


# --- Gemini (REST) ----------------------------------------------------------------------

GEMINI_API = "https://generativelanguage.googleapis.com/v1beta"


def to_gemini_schema(s):
    """JSON Schema -> Gemini's OpenAPI-style schema (upper-case types, no additionalProperties)."""
    out = {}
    for k, v in s.items():
        if k == "additionalProperties":
            continue
        if k == "type":
            out[k] = v.upper()
        elif k == "properties":
            out[k] = {p: to_gemini_schema(ps) for p, ps in v.items()}
        elif k == "items":
            out[k] = to_gemini_schema(v)
        else:
            out[k] = v
    return out


def _gemini(model, prompt, schema):
    body = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.0, "responseMimeType": "application/json",
                             "responseSchema": to_gemini_schema(schema)},
    }
    for attempt in range(MAX_TRIES):
        resp = requests.post(f"{GEMINI_API}/models/{model}:generateContent", json=body,
                             timeout=300, headers={"x-goog-api-key": api_key("GEMINI_API_KEY")})
        if resp.status_code in (429, 500, 502, 503, 504):
            wait = min(120, 2 ** attempt * 5) + random.random() * 3
            print(f"  gemini {resp.status_code}; retrying in {wait:.0f}s")
            time.sleep(wait)
            continue
        if resp.status_code != 200:
            raise RuntimeError(f"{model}: HTTP {resp.status_code}: {resp.text[:500]}")
        cands = resp.json().get("candidates") or []
        if not cands:
            raise RuntimeError(f"{model}: no candidates: {resp.text[:500]}")
        parts = cands[0].get("content", {}).get("parts", [])
        return "".join(p.get("text", "") for p in parts if not p.get("thought"))
    raise RuntimeError(f"{model}: gave up after {MAX_TRIES} tries")


# --- Anthropic (SDK) --------------------------------------------------------------------

def _anthropic(model, prompt, schema):
    import anthropic
    if "anthropic" not in _clients:
        # Pin the public endpoint: the Claude desktop app can set ANTHROPIC_BASE_URL.
        _clients["anthropic"] = anthropic.Anthropic(
            api_key=api_key("ANTHROPIC_API_KEY"), base_url="https://api.anthropic.com",
            max_retries=MAX_TRIES)
    resp = _clients["anthropic"].beta.messages.create(
        model=model,
        max_tokens=16000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",  # on a policy refusal, the API re-runs on a fallback model
        output_config={"effort": CLAUDE_EFFORT,
                       "format": {"type": "json_schema", "schema": schema}},
        messages=[{"role": "user", "content": prompt}],
    )
    if resp.stop_reason == "refusal":
        raise RuntimeError(f"{model}: refused ({resp.stop_details})")
    if resp.stop_reason == "max_tokens":
        raise RuntimeError(f"{model}: hit max_tokens; use a smaller batch")
    return next(b.text for b in resp.content if b.type == "text")


# --- OpenAI (SDK) -----------------------------------------------------------------------

def _openai(model, prompt, schema):
    import openai
    if "openai" not in _clients:
        _clients["openai"] = openai.OpenAI(api_key=api_key("OPENAI_API_KEY"),
                                           max_retries=MAX_TRIES)
    resp = _clients["openai"].responses.create(
        model=model,
        input=prompt,
        text={"format": {"type": "json_schema", "name": "labels", "schema": schema,
                         "strict": True}},
    )
    if resp.status != "completed":
        raise RuntimeError(f"{model}: status {resp.status} ({resp.incomplete_details})")
    return resp.output_text


_BACKENDS = {"gemini": _gemini, "anthropic": _anthropic, "openai": _openai}


def generate_json(model, prompt, schema):
    """Return the parsed JSON response for `prompt`, constrained to `schema` (cached)."""
    key = hashlib.sha256(json.dumps([model, prompt, schema], sort_keys=True)
                         .encode("utf-8")).hexdigest()
    path = CACHE / model / f"{key}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    text = _BACKENDS[vendor(model)](model, prompt, schema)
    try:
        out = json.loads(text)
    except json.JSONDecodeError:
        raise RuntimeError(f"{model}: non-JSON reply: {text[:300]}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return out
