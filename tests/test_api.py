# SPDX-License-Identifier: Apache-2.0
"""Offline API checks — no network, no API key.

    python tests/test_api.py

The logic with teeth has its own self-checks:
    python -m backend.quality    sharpness gate, garbage-bytes handling
    python -m backend.vision     runtime schema, prompt, coercion
"""

import os
import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

_tmp = tempfile.mkdtemp()
os.environ["DATA_DIR"] = _tmp
os.environ["DB_PATH"] = str(Path(_tmp) / "test.db")
# The first-run demo would add a listing these assertions don't expect, and
# spend an API call on every test run.
os.environ["SEED_DEMO"] = "0"

from fastapi.testclient import TestClient  # noqa: E402

from backend.app import app  # noqa: E402


def jpeg_bytes(sharp: bool = True, size: int = 200) -> bytes:
    checker = (np.indices((size, size)).sum(axis=0) % 20 < 10).astype(np.uint8) * 255
    img = cv2.cvtColor(checker, cv2.COLOR_GRAY2BGR)
    if not sharp:
        img = cv2.GaussianBlur(img, (25, 25), 0)
    return cv2.imencode(".jpg", img)[1].tobytes()


def main() -> None:
    with TestClient(app) as c:
        # Schema must exist by the first request — the lifespan regression.
        h = c.get("/api/health")
        assert h.status_code == 200, h.text
        assert h.json()["provider"] == "gemini"

        # --- Schema presets ----------------------------------------------
        schemas = c.get("/api/schemas").json()
        assert len(schemas) >= 3, f"built-in presets missing: {schemas}"
        assert all(s["field_count"] > 0 for s in schemas), "a preset with no fields is useless"

        s1 = c.get("/api/schemas/1").json()
        assert any(x["kind"] == "bool" for x in s1["fields"]), \
            "built-ins should include the hallucination canary (a spec a photo can't show)"
        assert c.get("/api/schemas/9999").status_code == 404

        made = c.post("/api/schemas", json={
            "name": "Custom", "fields": [
                {"key": "title", "label": "Title", "kind": "text", "required": True},
                {"key": "qty", "label": "Quantity", "kind": "number"}]})
        assert made.status_code == 200, made.text
        schema_id = made.json()["id"]
        assert len(made.json()["fields"]) == 2

        # Two fields with the same key would silently overwrite each other.
        assert c.post("/api/schemas", json={"name": "Dup", "fields": [
            {"key": "a", "label": "A", "kind": "text"},
            {"key": "a", "label": "B", "kind": "text"}]}).status_code == 400
        # Keys end up as export column names, so they have to be safe.
        assert c.post("/api/schemas", json={"name": "Bad", "fields": [
            {"key": "a b", "label": "A", "kind": "text"}]}).status_code == 422

        upd = c.put(f"/api/schemas/{schema_id}", json={
            "name": "Custom v2", "fields": [{"key": "title", "label": "Title", "kind": "text"}]})
        assert upd.json()["name"] == "Custom v2" and len(upd.json()["fields"]) == 1

        # --- Photos, and the sharpness gate -------------------------------
        up = c.post("/api/photos", files={"file": ("p.jpg", jpeg_bytes(sharp=True), "image/jpeg")})
        assert up.status_code == 200, up.text
        photo = up.json()
        assert photo["quality"] == "sharp", f"clean photo judged {photo['quality']}"
        assert "stored_path" not in photo, "host paths must not leak over HTTP"

        blurry = c.post("/api/photos",
                        files={"file": ("b.jpg", jpeg_bytes(sharp=False), "image/jpeg")}).json()
        assert blurry["quality"] == "blurry" and blurry["warning"]
        assert blurry["sharpness"] < photo["sharpness"] / 10

        assert c.post("/api/photos",
                      files={"file": ("x.txt", b"not an image", "text/plain")}).status_code == 400

        img = c.get(f"/api/photos/{photo['id']}/image")
        assert img.status_code == 200 and img.headers["content-type"] == "image/jpeg"
        assert c.get("/api/photos/9999/image").status_code == 404

        # A blurry photo must never reach the model: the finding in
        # docs/BRIEF.md is that blur is exactly the failure the model does
        # NOT self-report, so it has to be caught before the call is spent.
        blocked = c.post("/api/analyze", json={
            "photo_id": blurry["id"], "schema_name": "Custom",
            "fields": [{"key": "title", "label": "Title", "kind": "text"}]})
        assert blocked.status_code == 400, blocked.status_code
        assert blocked.json()["detail"], "a refusal has to say why"

        # --- Analyze guards (no key needed to check the refusals) --------
        r = c.post("/api/analyze", json={"photo_id": photo["id"], "schema_name": "x", "fields": []})
        assert r.status_code in (400, 422), r.status_code
        assert c.post("/api/analyze", json={
            "photo_id": 9999, "schema_name": "x",
            "fields": [{"key": "title", "label": "Title", "kind": "text"}]}).status_code == 404
        dup = c.post("/api/analyze", json={
            "photo_id": photo["id"], "schema_name": "x",
            "fields": [{"key": "a", "label": "A", "kind": "text"},
                       {"key": "a", "label": "B", "kind": "text"}]})
        assert dup.status_code == 400

        # --- Listings and export ------------------------------------------
        assert c.get("/api/listings").json() == []
        # Route order: /listings/export.csv must not be read as listing_id.
        csvr = c.get("/api/listings/export.csv")
        assert csvr.status_code == 200 and csvr.text.startswith("id,schema")
        assert c.get("/api/listings/export.json").json() == []
        assert c.get("/api/listings/9999").status_code == 404
        assert c.put("/api/listings/9999", json={"values": [], "status": "saved"}).status_code == 404
        assert c.delete("/api/listings/9999").status_code == 404

        # Sending is off until a webhook is configured, and nothing here may
        # depend on another project being installed.
        assert c.post("/api/listings/send").status_code == 400

        s = c.get("/api/stats").json()
        assert s["listings"] == 0 and s["correction_rate"] == 0

        assert c.delete(f"/api/photos/{photo['id']}").status_code == 200
        assert c.delete(f"/api/photos/{photo['id']}").status_code == 404
        assert c.delete(f"/api/schemas/{schema_id}").status_code == 200
        assert c.delete(f"/api/schemas/{schema_id}").status_code == 404

    print("ok — presets, sharpness gate, refusals, route order and stats all behave")


if __name__ == "__main__":
    main()
