# SPDX-License-Identifier: Apache-2.0
"""Local photo quality gate. OpenCV, no model call needed to refuse a photo
under the sharpness floor before spending anything on it.

Measured on one photo with synthetic changes, one run per condition (README,
10 December 2026). On this photo heavy blur lost the brand and darkening to
12% brightness did not. Laplacian variance separates the heavily blurred copy
from the original, before the photo ever reaches the API:

    sharpness(original)       = 3864.0
    sharpness(blur sigma 6)   =    1.6
    sharpness(12% brightness) =   57.0

The gate measures sharpness, and the score also falls with brightness: the
12% copy is under the default floor of 200 and is refused. On this photo the
model still read the brand on copies the gate refuses (blur sigma 1 and 2,
12% brightness), so the gate was stricter than the model needed there.

BLUR_MIN_SHARPNESS = 200 is a default. The repo does not record how it was
chosen. Tune it on your own photos, see .env.example.
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np


@dataclass
class PhotoInfo:
    width: int
    height: int
    sharpness: float
    quality: str      # sharp | blurry
    warning: str


def decode(data: bytes) -> np.ndarray:
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("Could not read that as an image.")
    return img


def sharpness(img: np.ndarray) -> float:
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def inspect(data: bytes, min_sharpness: float) -> PhotoInfo:
    img = decode(data)
    h, w = img.shape[:2]
    s = sharpness(img)
    if s < min_sharpness:
        quality = "blurry"
        warning = (f"This photo is under the sharpness floor (sharpness {s:.0f}, "
                   f"floor {min_sharpness:.0f}), so it won't be sent for analysis. "
                   f"Retake it in focus and in good light.")
    else:
        quality = "sharp"
        warning = ""
    return PhotoInfo(width=w, height=h, sharpness=round(s, 1), quality=quality, warning=warning)


if __name__ == "__main__":
    # A sharp checkerboard vs the same image heavily blurred. The gate must
    # separate them.
    size = 200
    checker = (np.indices((size, size)).sum(axis=0) % 20 < 10).astype(np.uint8) * 255
    sharp_img = cv2.cvtColor(checker, cv2.COLOR_GRAY2BGR)
    blurred_img = cv2.GaussianBlur(sharp_img, (25, 25), 0)

    sharp_bytes = cv2.imencode(".jpg", sharp_img)[1].tobytes()
    blurred_bytes = cv2.imencode(".jpg", blurred_img)[1].tobytes()

    sharp = inspect(sharp_bytes, min_sharpness=200)
    blurred = inspect(blurred_bytes, min_sharpness=200)

    assert sharp.quality == "sharp", f"checkerboard judged {sharp.quality} ({sharp.sharpness})"
    assert blurred.quality == "blurry", f"blurred checkerboard judged {blurred.quality} ({blurred.sharpness})"
    assert blurred.sharpness < sharp.sharpness / 10, "blur should drop sharpness by an order of magnitude"
    assert blurred.warning and not sharp.warning

    bad = None
    try:
        decode(b"not an image")
    except ValueError as e:
        bad = e
    assert bad is not None, "garbage bytes must raise, not crash opaquely"

    print(f"ok — sharp {sharp.sharpness} vs blurred {blurred.sharpness}, gate separates them "
          f"by {sharp.sharpness / blurred.sharpness:.0f}x")
