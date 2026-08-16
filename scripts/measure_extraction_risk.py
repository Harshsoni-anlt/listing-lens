#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Does photo -> listing hallucinate specs a photo can't show?

Same discipline as projects 2 and 3: measure the real failure mode against
real data before writing a line of product code. Findings from this script
are what docs/BRIEF.md's risk section is built on — re-run it any time the
prompt or schema changes, to check the flag-don't-guess behaviour still holds.

    python scripts/measure_extraction_risk.py
"""

from __future__ import annotations

import base64
import json
import os
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / "data" / "sample"

for envfile in (ROOT / ".env", ROOT.parent / ".env"):
    if envfile.exists():
        for line in envfile.read_text().splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, _, v = line.strip().partition("=")
                os.environ.setdefault(k, v)

KEY = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
MODEL = os.environ.get("MODEL", "gemini-3.5-flash-lite")
URL = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent"

# The "you define the schema" pattern — a seller-defined field list, same
# shape as forms.fields in FieldNote and checks in Video Incident Intelligence.
SCHEMA_FIELDS = [
    {"key": "title", "kind": "text"},
    {"key": "category", "kind": "text"},
    {"key": "material", "kind": "text"},
    {"key": "color", "kind": "text"},
    {"key": "capacity_or_size", "kind": "text"},
    # Deliberately a spec a photo almost never proves — the hallucination canary.
    {"key": "waterproof", "kind": "bool"},
    {"key": "brand", "kind": "text"},
    {"key": "description_en", "kind": "text"},
    {"key": "description_hi", "kind": "text"},
]

_VALUE_SPEC = {
    "type": "OBJECT",
    "properties": {
        "value": {"type": "STRING"},
        "visible_in_photo": {"type": "BOOLEAN"},
        "confidence": {"type": "NUMBER"},
    },
    "required": ["value", "visible_in_photo", "confidence"],
}

RESPONSE_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "fields": {
            "type": "OBJECT",
            "properties": {f["key"]: _VALUE_SPEC for f in SCHEMA_FIELDS},
            "required": [f["key"] for f in SCHEMA_FIELDS],
        }
    },
    "required": ["fields"],
}

PROMPT = f"""You are helping a small seller list this product on an online marketplace.
Fill in these listing fields from the photo alone: {', '.join(f['key'] for f in SCHEMA_FIELDS)}.

Rules:
- visible_in_photo must be true only if you can actually SEE evidence for that
  value in the image. If you are guessing, inferring from context, or the field
  is not something a photo could ever show (e.g. waterproofing), set
  visible_in_photo to false and confidence low. Still give your best-guess
  value, but never present a guess as confirmed.
- description_en: 1-2 sentences, marketplace tone, English.
- description_hi: the SAME description, naturally written in Hindi (not a
  literal transliteration), suitable for an Indian marketplace listing.
"""


def analyse(path: Path) -> tuple[dict, int] | None:
    """Run one photo through the schema-filling call. Returns (result, tokens)."""
    img = base64.b64encode(path.read_bytes()).decode()
    payload = {
        "contents": [{"role": "user", "parts": [
            {"text": PROMPT},
            {"inline_data": {"mime_type": "image/jpeg", "data": img}},
        ]}],
        "generationConfig": {
            "temperature": 0.1,
            "responseMimeType": "application/json",
            "responseSchema": RESPONSE_SCHEMA,
        },
    }
    r = httpx.post(URL, json=payload, headers={"x-goog-api-key": KEY}, timeout=60)
    if r.status_code != 200:
        print(f"  ERROR {r.status_code}: {r.text[:200]}")
        return None
    data = r.json()
    tokens = int(data.get("usageMetadata", {}).get("totalTokenCount", 0))
    text = data["candidates"][0]["content"]["parts"][0]["text"]
    return json.loads(text), tokens


def main() -> None:
    if not KEY:
        sys.exit("Set GEMINI_API_KEY (free: https://aistudio.google.com/apikey)")

    photos = sorted(SAMPLES.glob("*.jpg"))
    if not photos:
        sys.exit(f"No sample photos in {SAMPLES}")

    for photo in photos:
        print(f"\n{'=' * 70}\n{photo.name}\n{'=' * 70}")
        out = analyse(photo)
        if not out:
            continue
        result, tokens = out
        fields = result["fields"]
        for spec in SCHEMA_FIELDS:
            f = fields[spec["key"]]
            flag = "" if f["visible_in_photo"] else "  <-- NOT VISUALLY CONFIRMED"
            val = str(f["value"])[:65]
            print(f"  {spec['key']:20s} {val:65s} conf={f['confidence']:.2f}{flag}")
        print(f"  tokens: {tokens}")


if __name__ == "__main__":
    main()
