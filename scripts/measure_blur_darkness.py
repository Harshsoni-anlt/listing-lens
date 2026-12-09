#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Does blur or darkness stop the model reading a brand off a photo?

Takes one committed sample photo, makes blurred and darkened copies in memory,
and puts each through the two things the app does with a photo: the local
sharpness gate (backend.quality) and the analyze call (backend.vision), with
the app's own built-in field list, prompt and response schema.

    python scripts/measure_blur_darkness.py --scores   # sharpness of each sample photo, no key
    python scripts/measure_blur_darkness.py --local    # gate columns for every condition, no key
    python scripts/measure_blur_darkness.py            # full run: one API call per condition (6)

The last two write docs/blur-darkness-results.json and .txt. The degradations
are deterministic: same photo and OpenCV build, same bytes.

NOT YET RUN WITH A KEY. The committed results file comes from --local, so its
model columns are empty; the model figures quoted in the README were measured
earlier and are not reproduced by this script yet.
"""

from __future__ import annotations

import argparse
import asyncio
import datetime
import json
import sys
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend import config, db, quality, vision  # noqa: E402

SAMPLES = ROOT / "data" / "sample"
OUT = ROOT / "docs" / "blur-darkness-results"
PHOTO = "bottle.jpg"                         # the sample with a printed brand name
FIELDS = db.BUILTIN_SCHEMAS[0]["fields"]     # the preset the app seeds its demo with
JPEG_QUALITY = 95

# (name, kind, parameter). Blur is cv2.GaussianBlur with that sigma (kernel
# derived by OpenCV); brightness multiplies every pixel by that factor.
CONDITIONS = [
    ("original", "none", None),
    ("blur sigma 1", "gaussian_blur_sigma", 1.0),
    ("blur sigma 2", "gaussian_blur_sigma", 2.0),
    ("blur sigma 6 (heavy)", "gaussian_blur_sigma", 6.0),
    ("brightness 50%", "brightness_factor", 0.5),
    ("brightness 12%", "brightness_factor", 0.12),
]


def degrade(original: bytes, kind: str, param: float | None) -> bytes:
    if kind == "none":
        return original                      # the committed file, byte for byte
    img = quality.decode(original)
    if kind == "gaussian_blur_sigma":
        img = cv2.GaussianBlur(img, (0, 0), param)
    else:
        img = cv2.convertScaleAbs(img, alpha=param, beta=0)
    return cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])[1].tobytes()


def scores() -> None:
    floor = config.BLUR_MIN_SHARPNESS
    for p in sorted(SAMPLES.glob("*.jpg")):
        info = quality.inspect(p.read_bytes(), floor)
        verdict = "refused" if info.quality == "blurry" else "accepted"
        print(f"{p.name:14s} sharpness {info.sharpness:8.1f}  gate at {floor:.0f}: {verdict}")


def measure(call_model: bool) -> None:
    floor = config.BLUR_MIN_SHARPNESS
    original = (SAMPLES / PHOTO).read_bytes()
    lines = [f"{'condition':22s} {'sharpness':>9s}  {'gate':8s}  {'brand':16s} {'conf':>5s}  seen in photo"]
    rows = []
    for name, kind, param in CONDITIONS:
        data = degrade(original, kind, param)
        info = quality.inspect(data, floor)
        row = {"condition": name, "degradation": kind, "parameter": param,
               "sharpness": info.sharpness, "gate_refuses": info.quality == "blurry",
               "brand": None, "confidence": None, "visible_in_photo": None, "tokens": None}
        if call_model:
            # The gate is skipped on purpose: the question is what the model
            # does with a photo the app would have stopped.
            try:
                result, tokens = asyncio.run(vision.analyse(data, "image/jpeg", FIELDS))
                brand = result["fields"]["brand"]
                row.update(brand=brand["value"], confidence=brand["confidence"],
                           visible_in_photo=brand["visible_in_photo"], tokens=tokens)
            except vision.VisionError as e:
                row["error"] = str(e)[:300]
        rows.append(row)
        gate = "refused" if row["gate_refuses"] else "accepted"
        if row["confidence"] is None:
            model = row.get("error") or "model not called"
        else:
            model = f"{str(row['brand'])[:16]:16s} {row['confidence']:5.2f}  {row['visible_in_photo']}"
        lines.append(f"{name:22s} {info.sharpness:9.1f}  {gate:8s}  {model}")
        if "error" in row:
            break                            # quota or key trouble: stop spending calls

    blur = [r["sharpness"] for r in rows if r["degradation"] != "brightness_factor"]
    assert blur == sorted(blur, reverse=True), "more blur must never score sharper"

    header = {
        "date": datetime.date.today().isoformat(),
        "model": config.MODEL if call_model else None,
        "model_called": call_model,
        "photo": f"data/sample/{PHOTO}",
        "fields": [f["key"] for f in FIELDS],
        "gate_floor": floor,
        "jpeg_quality": JPEG_QUALITY,
        "opencv": cv2.__version__,
    }
    text = "\n".join([
        f"{header['date']}  photo {header['photo']}  model {header['model'] or 'not called'}  "
        f"gate floor {floor:.0f}  opencv {cv2.__version__}",
        *lines,
    ])
    print(text)
    OUT.with_suffix(".txt").write_text(text + "\n")
    OUT.with_suffix(".json").write_text(json.dumps({**header, "conditions": rows}, indent=2) + "\n")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--scores", action="store_true", help="sharpness of each sample photo, no key needed")
    ap.add_argument("--local", action="store_true", help="gate columns only, no key needed, no API call")
    args = ap.parse_args()
    if args.scores:
        scores()
    elif args.local:
        measure(call_model=False)
    else:
        ok, why = config.provider_ready()
        if not ok:
            sys.exit(f"{why}\nWithout a key: --scores or --local.")
        measure(call_model=True)
