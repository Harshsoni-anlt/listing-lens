# SPDX-License-Identifier: Apache-2.0
"""Offline API checks — no network, no API key.

    python tests/test_api.py

The logic with teeth has its own self-checks:
    python -m backend.quality    sharpness check, garbage-bytes handling
    python -m backend.vision     runtime schema, prompt, coercion
"""

import csv
import io
import os
import sys
import tempfile
import types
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

import httpx  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from backend import config, db, vision  # noqa: E402
import backend.app as app_module  # noqa: E402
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

        # --- Photos, and the sharpness warning ----------------------------
        up = c.post("/api/photos", files={"file": ("p.jpg", jpeg_bytes(sharp=True), "image/jpeg")})
        assert up.status_code == 200, up.text
        photo = up.json()
        assert photo["quality"] == "sharp", f"clean photo judged {photo['quality']}"
        assert "stored_path" not in photo, "host paths must not leak over HTTP"

        blurry = c.post("/api/photos",
                        files={"file": ("b.jpg", jpeg_bytes(sharp=False), "image/jpeg")}).json()
        assert blurry["quality"] == "blurry" and blurry["warning"]
        assert blurry["sharpness"] < photo["sharpness"] / 10
        assert f"Sharpness {blurry['sharpness']:.1f}," in blurry["warning"], "the warning must show the stored score"
        assert "won't be sent" not in blurry["warning"], "a soft photo is warned about, not refused"

        assert c.post("/api/photos",
                      files={"file": ("x.txt", b"not an image", "text/plain")}).status_code == 400

        img = c.get(f"/api/photos/{photo['id']}/image")
        assert img.status_code == 200 and img.headers["content-type"] == "image/jpeg"
        assert c.get("/api/photos/9999/image").status_code == 404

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

        def send(status: int = 200, refused: bool = False):
            """POST /api/listings/send to a stand-in webhook: the response, and the rows it got."""
            posted = []

            class Client:
                def __init__(self, **_):
                    pass

                async def __aenter__(self):
                    return self

                async def __aexit__(self, *_):
                    return False

                async def post(self, url, json=None, headers=None):
                    if refused:
                        raise httpx.ConnectError("connection refused")
                    posted.append(json)
                    return types.SimpleNamespace(status_code=status, text="")

            real = (config.RECORD_WEBHOOK_URL, app_module.httpx)
            config.RECORD_WEBHOOK_URL = "http://127.0.0.1:9/hook"
            app_module.httpx = types.SimpleNamespace(AsyncClient=Client, RequestError=httpx.RequestError)
            try:
                r = c.post("/api/listings/send")
            finally:
                config.RECORD_WEBHOOK_URL, app_module.httpx = real
            return r, (posted[0]["listings"] if posted else None)

        assert c.put("/api/listings/9999", json={"values": [], "status": "saved"}).status_code == 404
        assert c.delete("/api/listings/9999").status_code == 404

        # A correction is a change to what the review screen showed: the
        # model's value after coerce, or blank where the photo didn't confirm
        # it. The model call is a stand-in, so no key or network.
        async def fake_analyse(image, mime_type, fields):
            return ({"fields": {
                "title": {"value": "  Steel bottle ", "visible_in_photo": True, "confidence": 0.9},
                "qty": {"value": "12 pcs", "visible_in_photo": True, "confidence": 0.8},
                "waterproof": {"value": "yes", "visible_in_photo": False, "confidence": 0.3}},
                "description_en": "A steel bottle.", "description_hi": "स्टील की बोतल।"}, 42)

        real = (config.provider_ready, vision.analyse)
        config.provider_ready, vision.analyse = (lambda: (True, "")), fake_analyse
        try:
            res = c.post("/api/analyze", json={
                "photo_id": photo["id"], "schema_name": "Custom", "fields": [
                    {"key": "title", "label": "Title", "kind": "text"},
                    {"key": "qty", "label": "Quantity", "kind": "number"},
                    {"key": "waterproof", "label": "Waterproof", "kind": "bool"}]})
        finally:
            config.provider_ready, vision.analyse = real
        assert res.status_code == 200, res.text
        lid = res.json()["id"]
        shown = {v["key"]: (v["id"], v["value"]) for v in res.json()["values"]}
        assert shown["qty"][1] == "12" and shown["waterproof"][1] == ""
        assert res.json()["sharpness_warning"] == "", "a sharp photo's listing records no warning"

        def save_and_rate(**typed):
            values = [{"value_id": i, "value": typed.get(k, v)} for k, (i, v) in shown.items()]
            r = c.put(f"/api/listings/{lid}", json={"values": values, "status": "saved"})
            assert r.status_code == 200, r.text
            return c.get("/api/stats").json()["correction_rate"]

        assert save_and_rate() == 0, "saving the screen as shown is not a correction"
        assert save_and_rate(qty=" 12 ") == 0, "the backend's own tidying is not a correction"
        assert save_and_rate(title="Steel flask") == 33.3, "one of three fields changed"
        assert save_and_rate(waterproof="true") == 33.3, \
            "filling a field the photo didn't confirm is a correction"
        assert save_and_rate() == 0, "changing it back undoes the correction"
        # No warning is an empty string everywhere: reads, JSON, the webhook
        # and an empty CSV cell, even for a photo row that holds NULL.
        assert c.get("/api/listings/export.json").json()[0]["sharpness_warning"] == ""
        assert next(csv.DictReader(io.StringIO(c.get("/api/listings/export.csv").text)))["sharpness_warning"] == ""
        db.execute("UPDATE photos SET warning=NULL WHERE id=?", (photo["id"],))
        assert c.get(f"/api/listings/{lid}").json()["sharpness_warning"] == ""
        assert c.get("/api/listings").json()[0]["sharpness_warning"] == ""
        assert c.get("/api/listings/export.json").json()[0]["sharpness_warning"] == ""
        assert send()[1][0]["sharpness_warning"] == ""
        assert c.delete(f"/api/listings/{lid}").status_code == 200

        # Sending is off until a webhook is configured, and nothing here may
        # depend on another project being installed.
        assert c.post("/api/listings/send").status_code == 400

        s = c.get("/api/stats").json()
        assert s["listings"] == 0 and s["correction_rate"] == 0

        # A field key can be one of the listing's own column names. It never
        # takes that column in an export, and Send marks exactly what it
        # posted. The model call and the webhook are stand-ins.
        async def keyed_analyse(image, mime_type, fields):
            return ({"fields": {k: {"value": v, "visible_in_photo": True, "confidence": 0.9}
                                for k, v in (("id", "SKU-9"), ("schema", "v2"), ("field_id", "F-1"))},
                     "description_en": "A steel bottle.", "description_hi": "स्टील की बोतल।"}, 42)

        def saved_listing() -> int:
            real = (config.provider_ready, vision.analyse)
            config.provider_ready, vision.analyse = (lambda: (True, "")), keyed_analyse
            try:
                res = c.post("/api/analyze", json={
                    "photo_id": photo["id"], "schema_name": "Custom",
                    "fields": [{"key": k, "label": k, "kind": "text"} for k in ("id", "schema", "field_id")]})
            finally:
                config.provider_ready, vision.analyse = real
            assert res.status_code == 200, res.text
            new = res.json()["id"]
            assert c.put(f"/api/listings/{new}", json={"values": [], "status": "saved"}).status_code == 200
            return new

        lid = saved_listing()

        row = c.get("/api/listings/export.json").json()[0]
        assert row["id"] == lid and row["schema"] == "Custom", "a field key never takes a listing column"
        assert (row["field_field_id"], row["field_schema"], row["field_id"]) == ("SKU-9", "v2", "F-1")
        csvr = c.get("/api/listings/export.csv").text
        assert csvr.splitlines()[0] == ("id,schema,created_at,description_en,description_hi,sharpness_warning,"
                                        "field_field_id,field_schema,field_id")
        assert next(csv.DictReader(io.StringIO(csvr)))["id"] == str(lid)

        def exported(listing_id: int | None = None) -> bool:
            return bool(c.get(f"/api/listings/{listing_id or lid}").json()["exported_at"])

        r, _ = send(status=500)
        assert r.status_code == 502 and not exported(), "a failed send leaves the listing unexported"
        r, _ = send(refused=True)
        assert r.status_code == 502 and not exported(), "an unreachable webhook leaves it unexported"
        r, rows = send()
        assert r.status_code == 200 and r.json()["sent"] == 1, r.text
        assert [x["id"] for x in rows] == [lid] and rows[0]["field_field_id"] == "SKU-9"
        assert exported(), "a posted listing is marked exported"
        r, rows = send()
        assert r.json()["sent"] == 0 and rows is None, "nothing is sent twice"

        # Send marks only rows it posted: of two pending listings, the one
        # missing from the export rows is neither posted nor marked, and an
        # empty batch posts nothing.
        db.execute("UPDATE listings SET exported_at=NULL WHERE id=?", (lid,))
        other = saved_listing()
        real_flat = app_module._flat
        app_module._flat = lambda: (lambda cols, rows: (cols, [x for x in rows if x["id"] == other]))(*real_flat())
        try:
            r, rows = send()
            assert r.json()["sent"] == 1 and [x["id"] for x in rows] == [other], r.text
            assert exported(other) and not exported(), "a listing that was not posted stays unexported"
            r, rows = send()
        finally:
            app_module._flat = real_flat
        assert r.json()["sent"] == 0 and rows is None and not exported(), r.text
        assert c.delete(f"/api/listings/{other}").status_code == 200
        assert c.delete(f"/api/listings/{lid}").status_code == 200

        # A photo under the floor is warned about, then analyzed if the person
        # chooses to. The model call is a stand-in, so no key or network.
        sent = []

        async def fake_analyse(image, mime_type, fields):
            sent.append(len(image))
            return ({"fields": {"title": {"value": "Steel bottle", "visible_in_photo": True,
                                          "confidence": 0.9}},
                     "description_en": "A steel bottle.", "description_hi": "स्टील की बोतल।"}, 42)

        real = (config.provider_ready, vision.analyse)
        config.provider_ready, vision.analyse = (lambda: (True, "")), fake_analyse
        try:
            soft = c.post("/api/analyze", json={
                "photo_id": blurry["id"], "schema_name": "Custom",
                "fields": [{"key": "title", "label": "Title", "kind": "text"}]})
        finally:
            config.provider_ready, vision.analyse = real
        assert soft.status_code == 200, soft.text
        assert sent, "the soft photo must reach the model call"
        assert soft.json()["values"][0]["value"] == "Steel bottle"
        # The listing records the warning its photo was shown with, in every
        # read and every export.
        assert soft.json()["sharpness_warning"] == blurry["warning"]
        assert c.put(f"/api/listings/{soft.json()['id']}",
                     json={"values": [], "status": "saved"}).status_code == 200
        assert c.get("/api/listings").json()[0]["sharpness_warning"] == blurry["warning"]
        assert c.get("/api/listings/export.json").json()[0]["sharpness_warning"] == blurry["warning"]
        csvr = c.get("/api/listings/export.csv").text
        assert csvr.startswith("id,schema,created_at,description_en,description_hi,sharpness_warning,")
        assert next(csv.DictReader(io.StringIO(csvr)))["sharpness_warning"] == blurry["warning"]
        assert send()[1][0]["sharpness_warning"] == blurry["warning"]
        assert c.delete(f"/api/photos/{blurry['id']}").status_code == 200   # cascades its listing
        assert c.get("/api/listings").json() == []

        assert c.delete(f"/api/photos/{photo['id']}").status_code == 200
        assert c.delete(f"/api/photos/{photo['id']}").status_code == 404
        assert c.delete(f"/api/schemas/{schema_id}").status_code == 200
        assert c.delete(f"/api/schemas/{schema_id}").status_code == 404

    print("ok — presets, sharpness warning, refusals, route order and stats all behave")


if __name__ == "__main__":
    main()
