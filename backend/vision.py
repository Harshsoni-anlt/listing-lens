# SPDX-License-Identifier: Apache-2.0
"""Photo in, listing out. One call fills every seller-defined field and writes
the bilingual description together.

Every field value comes back with a `visible_in_photo` flag, not just a
value. That flag is the whole trust story: asked plainly, the model says so
when it can't confirm a spec rather than inventing one — verified on three
real photos in docs/BRIEF.md, re-checked by scripts/measure_extraction_risk.py.

The response schema is built at runtime from whatever fields the caller sent
with THIS request (schema-in-request — there is no saved form looked up by
ID here), so there is no fixed set of things this can capture. A seller's own
field list is the configuration.
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import random
from typing import Any, Sequence

import httpx

from . import config

log = logging.getLogger(__name__)

_MAX_RETRIES = 4
_TIMEOUT = httpx.Timeout(60.0, connect=15.0)


class VisionError(RuntimeError):
    pass


_KIND_RULE = {
    "text": "a short phrase",
    "number": "digits only, no words",
    "choice": "exactly one of: {options}",
    "bool": '"true" or "false"',
}


def _field_lines(fields: Sequence[dict]) -> str:
    out = []
    for f in fields:
        rule = _KIND_RULE.get(f["kind"], _KIND_RULE["text"])
        if f["kind"] == "choice":
            opts = f.get("options") or []
            rule = rule.format(options=", ".join(opts) if opts else "any short label")
        line = f'  - {f["key"]} ({f["label"]}): {rule}'
        if f.get("hint"):
            line += f' — {f["hint"]}'
        if f.get("required"):
            line += "  [required]"
        out.append(line)
    return "\n".join(out)


_VALUE_SPEC = {
    "type": "OBJECT",
    "properties": {
        "value": {"type": "STRING"},
        "visible_in_photo": {"type": "BOOLEAN"},
        "confidence": {"type": "NUMBER"},
    },
    "required": ["value", "visible_in_photo", "confidence"],
}


def build_schema(fields: Sequence[dict]) -> dict:
    """A response schema shaped like this particular field list."""
    keys = [f["key"] for f in fields]
    return {
        "type": "OBJECT",
        "properties": {
            "description_en": {"type": "STRING"},
            "description_hi": {"type": "STRING"},
            "fields": {"type": "OBJECT", "properties": {k: _VALUE_SPEC for k in keys},
                       "required": keys},
        },
        "required": ["description_en", "description_hi", "fields"],
    }


def build_prompt(fields: Sequence[dict]) -> str:
    return "\n".join([
        "You are helping a small seller list this product on an online marketplace, "
        "from a single phone photo.",
        "",
        "Fields:",
        _field_lines(fields),
        "",
        "Rules:",
        "- visible_in_photo must be true only if you can actually SEE evidence for that "
        "value in the image. If you are guessing, inferring from context, or the field "
        "is not something a photo could ever show (e.g. waterproofing, capacity), set "
        "visible_in_photo to false and confidence low. Still give your best-guess value, "
        "but never present a guess as confirmed.",
        "- confidence reflects how clearly the photo shows it, not how likely it sounds.",
        "- description_en: 1-2 sentences, marketplace tone, English.",
        "- description_hi: the SAME description, naturally written in Hindi (not a "
        "literal transliteration), suitable for an Indian marketplace listing.",
    ])


# --- HTTP -------------------------------------------------------------------

async def _post(client: httpx.AsyncClient, url: str, payload: dict) -> dict:
    last = ""
    for attempt in range(_MAX_RETRIES):
        try:
            r = await client.post(url, json=payload)
        except httpx.RequestError as e:
            last = f"network error: {e}"
        else:
            if r.status_code == 200:
                return r.json()
            last = f"HTTP {r.status_code}: {r.text[:300]}"
            if r.status_code == 400:
                raise VisionError(last)
            if r.status_code in (401, 403):
                raise VisionError(f"{last}\nCheck GEMINI_API_KEY is valid.")
        wait = min(2 ** attempt, 20) + random.random()
        log.warning("vision call failed (%s), retrying in %.1fs", last, wait)
        await asyncio.sleep(wait)
    raise VisionError(f"Gave up after {_MAX_RETRIES} attempts. Last error — {last}")


def _client() -> httpx.AsyncClient:
    # Key in a header, never the query string: httpx logs URLs at INFO and this
    # would otherwise print the secret on every call, into any demo recording.
    headers = {"x-goog-api-key": config.GEMINI_API_KEY} if config.GEMINI_API_KEY else {}
    return httpx.AsyncClient(timeout=_TIMEOUT, headers=headers)


async def analyse(image: bytes, mime_type: str, fields: Sequence[dict]) -> tuple[dict, int]:
    """Return (result, tokens_used). One request, extraction and description."""
    if not fields:
        raise VisionError("No fields given, so there is nothing to fill in.")
    if config.PROVIDER != "gemini":
        raise VisionError(f"Unsupported PROVIDER={config.PROVIDER!r}. Use 'gemini'.")

    payload: dict[str, Any] = {
        "contents": [{"role": "user", "parts": [
            {"text": build_prompt(fields)},
            {"inline_data": {"mime_type": mime_type, "data": base64.b64encode(image).decode()}},
        ]}],
        "generationConfig": {
            "temperature": 0.1,
            "responseMimeType": "application/json",
            "responseSchema": build_schema(fields),
        },
    }
    url = f"{config.GEMINI_BASE}/models/{config.MODEL}:generateContent"
    async with _client() as client:
        data = await _post(client, url, payload)

    tokens = int(data.get("usageMetadata", {}).get("totalTokenCount", 0))
    try:
        text = data["candidates"][0]["content"]["parts"][0]["text"]
        return json.loads(text), tokens
    except (KeyError, IndexError, json.JSONDecodeError) as e:
        finish = (data.get("candidates") or [{}])[0].get("finishReason", "?")
        raise VisionError(f"Could not read the model's reply (finishReason={finish}): {e}")


def coerce(kind: str, raw: str, options: list[str] | None = None) -> str:
    """Tidy a model answer into the shape the field asked for.

    Deliberately conservative: an uncoercible value is kept as it came back
    rather than blanked, because a human is about to review it on screen.
    """
    v = (raw or "").strip()
    if not v:
        return ""
    if kind == "number":
        digits = "".join(c for c in v if c.isdigit() or c in ".-")
        try:
            f = float(digits)
            return str(int(f)) if f.is_integer() else str(f)
        except ValueError:
            return v
    if kind == "bool":
        low = v.lower()
        if low in ("true", "yes", "y", "1"):
            return "true"
        if low in ("false", "no", "n", "0"):
            return "false"
        return v
    if kind == "choice" and options:
        low = v.lower()
        for o in options:
            if o.lower() == low:
                return o
        for o in options:                       # "used condition" -> "used"
            if o.lower() in low or low in o.lower():
                return o
        return v
    return v


if __name__ == "__main__":
    FIELDS = [
        {"key": "title", "label": "Title", "kind": "text", "required": 1},
        {"key": "capacity", "label": "Capacity", "kind": "number"},
        {"key": "condition", "label": "Condition", "kind": "choice",
         "options": ["new", "used"]},
        {"key": "waterproof", "label": "Waterproof", "kind": "bool"},
    ]

    s = build_schema(FIELDS)
    assert set(s["properties"]["fields"]["properties"]) == {"title", "capacity", "condition", "waterproof"}
    assert s["properties"]["fields"]["required"] == ["title", "capacity", "condition", "waterproof"]
    assert "description_en" in s["properties"] and "description_hi" in s["properties"]
    # Every value must carry its own evidence flag, or the trust feature is a lie.
    for spec in s["properties"]["fields"]["properties"].values():
        assert set(spec["required"]) == {"value", "visible_in_photo", "confidence"}

    p = build_prompt(FIELDS)
    assert "new, used" in p, "choice options must reach the model"
    assert "[required]" in p
    assert "never present a guess as confirmed" in p
    assert "Hindi" in p

    # Model answers are messy; coercion tidies without destroying.
    assert coerce("number", "about 3 litres") == "3"
    assert coerce("number", "half a litre") == "half a litre", "unparseable numbers survive for review"
    assert coerce("bool", "Yes") == "true"
    assert coerce("bool", "no") == "false"
    assert coerce("choice", "Used condition", ["new", "used"]) == "used"
    assert coerce("text", "  Black ") == "Black"
    assert coerce("number", "") == ""

    print("ok — runtime schema carries visible_in_photo + confidence per field, "
          "prompt states the flag-don't-guess rule, coercion tidies without destroying")
