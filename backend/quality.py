# SPDX-License-Identifier: Apache-2.0
"""Local photo quality gate. OpenCV, no model call needed to reject an
unreadable photo before spending anything on it.

Measured (docs/BRIEF.md): darkness barely affects extraction accuracy —
Gemini's own preprocessing normalises exposure — but heavy blur does, and the
model does not reliably self-report the drop. Laplacian-variance sharpness
separates a blurred photo from a sharp one by two orders of magnitude, for
free, before the photo ever reaches the API:

    sharpness(original) = 3864.0
    sharpness(blurred)  =    1.6
    sharpness(dark)     =   56.7   <- confirms darkness is not what to gate on

BLUR_MIN_SHARPNESS is a placeholder pending calibration against more than the
three photos this was measured on — see .env.example.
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
        warning = (f"This photo looks too blurry to read reliably (sharpness {s:.0f}, "
                   f"floor {min_sharpness:.0f}). Retake it in focus before spending an "
                   f"API call on it — darkness is fine, blur is not.")
    else:
        quality = "sharp"
        warning = ""
    return PhotoInfo(width=w, height=h, sharpness=round(s, 1), quality=quality, warning=warning)


if __name__ == "__main__":
    # A sharp checkerboard vs the same image heavily blurred — the gate must
    # separate them the way it did on the real photos in docs/BRIEF.md.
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
