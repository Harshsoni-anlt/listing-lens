# SPDX-License-Identifier: Apache-2.0
"""HTTP API. One file — the whole surface fits on a screen or two."""

from __future__ import annotations

import asyncio
import csv
import io
import json
import logging
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import httpx
from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field

from . import config, db, quality, vision

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)   # would print the API key otherwise
log = logging.getLogger("listing_lens")

_seeding = False

_MIME_BY_EXT = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
                ".webp": "image/webp"}


def _sample_photo() -> Path | None:
    p = Path(config.DATA_DIR) / "sample"
    if not p.is_dir():
        return None
    photos = sorted(p.glob("*.jpg"))
    return next((c for c in photos if "bottle" in c.name), photos[0]) if photos else None


class FieldIn(BaseModel):
    key: str = Field(min_length=1, max_length=40, pattern=r"^[a-zA-Z0-9_]+$")
    label: str = Field(min_length=1, max_length=80)
    kind: str = Field("text", pattern="^(text|number|choice|bool)$")
    options: list[str] | None = None
    hint: str | None = Field(None, max_length=200)
    required: bool = False


def _field_in(f: dict) -> FieldIn:
    return FieldIn(key=f["key"], label=f["label"], kind=f["kind"], options=f.get("options"),
                   hint=f.get("hint"), required=bool(f.get("required")))


class AnalyzeIn(BaseModel):
    photo_id: int
    schema_name: str = Field("Custom", max_length=80)
    fields: list[FieldIn]


async def _seed_demo() -> None:
    """Fill one listing on first run so the app opens showing the product
    working rather than an empty page. A real analysis, not a fixture."""
    global _seeding
    _seeding = True
    try:
        src = await asyncio.to_thread(_sample_photo)
        if not src:
            return
        preset = db.one("SELECT id FROM schemas WHERE builtin=1 ORDER BY id LIMIT 1")
        if not preset:
            return
        schema = db.schema_with_fields(preset["id"])
        data = await asyncio.to_thread(src.read_bytes)
        info = await asyncio.to_thread(quality.inspect, data, config.BLUR_MIN_SHARPNESS)
        dest = Path(config.UPLOAD_DIR) / f"demo-{uuid.uuid4().hex[:8]}.jpg"
        await asyncio.to_thread(dest.write_bytes, data)
        pid = db.execute(
            "INSERT INTO photos (filename, stored_path, mime_type, width, height, sharpness, "
            "quality, warning) VALUES (?,?,?,?,?,?,?,?)",
            (src.name, str(dest), "image/jpeg", info.width, info.height, info.sharpness,
             info.quality, info.warning),
        )
        log.info("seeding the first-run demo from %s", src.name)
        req = AnalyzeIn(photo_id=pid, schema_name=schema["name"],
                        fields=[_field_in(f) for f in schema["fields"]])
        listing = await analyze(req)

        # Mark it saved so the app opens populated rather than empty — but
        # only if the required fields actually came back confirmed. A seeded
        # listing that would fail the app's own save rules should not bypass
        # them.
        missing = [v["label"] for v in listing["values"]
                   if v["required"] and not (v["value"] or "").strip()]
        if not missing:
            db.execute("UPDATE listings SET status='saved' WHERE id=?", (listing["id"],))
        else:
            log.info("demo left as a draft: %s not confirmed by the photo",
                     ", ".join(missing))
    except Exception:                                  # noqa: BLE001
        log.exception("demo seeding failed; starting empty")
    finally:
        _seeding = False


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.init()
    ok, why = config.provider_ready()
    log.info("provider %s: %s", config.PROVIDER, "ready" if ok else why)
    if config.SEED_DEMO and ok and not db.one("SELECT 1 AS x FROM listings LIMIT 1"):
        asyncio.create_task(_seed_demo())
    yield


app = FastAPI(title="Listing Lens", version="1.0.0",
              description="Photo in, listing out.", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=config.CORS_ORIGINS,
                   allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

_HIDDEN = ("stored_path",)


def _public(row: dict | None) -> dict | None:
    return {k: v for k, v in row.items() if k not in _HIDDEN} if row else row


# --- Health ------------------------------------------------------------------

@app.get("/api/health")
def health() -> dict:
    ok, why = config.provider_ready()
    return {
        "status": "ok" if ok else "needs_key",
        "detail": why,
        "provider": config.PROVIDER,
        "model": config.MODEL,
        "max_upload_mb": config.MAX_UPLOAD_MB,
        "blur_min_sharpness": config.BLUR_MIN_SHARPNESS,
        "webhook_configured": bool(config.RECORD_WEBHOOK_URL),
        "seeding": _seeding,
        "has_sample": _sample_photo() is not None,
    }


# --- Schema presets ------------------------------------------------------
# Pure convenience: a preset just pre-fills the field editor. The fields that
# actually reach the model travel with the analyze request itself, so
# deleting or editing a preset never touches a listing already built from it.

class SchemaIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    description: str | None = Field(None, max_length=300)
    fields: list[FieldIn] = []


@app.get("/api/schemas")
def list_schemas() -> list[dict]:
    return db.query("""
        SELECT s.*, (SELECT COUNT(*) FROM schema_fields x WHERE x.schema_id = s.id) AS field_count
        FROM schemas s ORDER BY s.id
    """)


@app.get("/api/schemas/{schema_id}")
def get_schema(schema_id: int) -> dict:
    s = db.schema_with_fields(schema_id)
    if not s:
        raise HTTPException(404, "No such schema")
    return s


def _write_schema_fields(schema_id: int, fields: list[FieldIn]) -> None:
    keys = [f.key for f in fields]
    if len(set(keys)) != len(keys):
        raise HTTPException(400, "Field keys must be unique within a schema.")
    db.execute("DELETE FROM schema_fields WHERE schema_id=?", (schema_id,))
    db.executemany(
        "INSERT INTO schema_fields (schema_id, key, label, kind, options, hint, required, position) "
        "VALUES (?,?,?,?,?,?,?,?)",
        [(schema_id, f.key, f.label, f.kind,
          json.dumps(f.options) if f.options else None,
          f.hint, int(f.required), i) for i, f in enumerate(fields)],
    )


@app.post("/api/schemas")
def create_schema(s: SchemaIn) -> dict:
    sid = db.execute("INSERT INTO schemas (name, description, builtin) VALUES (?,?,0)",
                     (s.name, s.description))
    _write_schema_fields(sid, s.fields)
    return db.schema_with_fields(sid)


@app.put("/api/schemas/{schema_id}")
def update_schema(schema_id: int, s: SchemaIn) -> dict:
    if not db.one("SELECT 1 AS x FROM schemas WHERE id=?", (schema_id,)):
        raise HTTPException(404, "No such schema")
    db.execute("UPDATE schemas SET name=?, description=? WHERE id=?",
               (s.name, s.description, schema_id))
    _write_schema_fields(schema_id, s.fields)
    return db.schema_with_fields(schema_id)


@app.delete("/api/schemas/{schema_id}")
def delete_schema(schema_id: int) -> dict:
    if not db.one("SELECT 1 AS x FROM schemas WHERE id=?", (schema_id,)):
        raise HTTPException(404, "No such schema")
    db.execute("DELETE FROM schemas WHERE id=?", (schema_id,))
    return {"deleted": schema_id}


# --- Photos + analysis -----------------------------------------------------

@app.post("/api/photos")
async def upload_photo(file: UploadFile = File(...)) -> dict:
    data = await file.read()
    if len(data) > config.MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(413, f"Photo is larger than {config.MAX_UPLOAD_MB} MB.")
    try:
        info = await asyncio.to_thread(quality.inspect, data, config.BLUR_MIN_SHARPNESS)
    except ValueError as e:
        raise HTTPException(400, f"Could not read that as a photo: {e}")

    ext = Path(file.filename or "photo.jpg").suffix.lower()
    mime = file.content_type if file.content_type in _MIME_BY_EXT.values() else _MIME_BY_EXT.get(ext, "image/jpeg")
    dest = Path(config.UPLOAD_DIR) / f"{uuid.uuid4().hex}{ext if ext in _MIME_BY_EXT else '.jpg'}"
    await asyncio.to_thread(dest.write_bytes, data)
    pid = db.execute(
        "INSERT INTO photos (filename, stored_path, mime_type, width, height, sharpness, "
        "quality, warning) VALUES (?,?,?,?,?,?,?,?)",
        (Path(file.filename or "photo.jpg").name, str(dest), mime, info.width, info.height,
         info.sharpness, info.quality, info.warning),
    )
    return _public(db.one("SELECT * FROM photos WHERE id=?", (pid,)))


@app.get("/api/photos/{photo_id}/image")
def photo_image(photo_id: int):
    p = db.one("SELECT stored_path, mime_type FROM photos WHERE id=?", (photo_id,))
    if not p or not Path(p["stored_path"]).exists():
        raise HTTPException(404, "No such photo")
    return Response(content=Path(p["stored_path"]).read_bytes(), media_type=p["mime_type"])


@app.delete("/api/photos/{photo_id}")
def delete_photo(photo_id: int) -> dict:
    p = db.one("SELECT stored_path FROM photos WHERE id=?", (photo_id,))
    if not p:
        raise HTTPException(404, "No such photo")
    Path(p["stored_path"]).unlink(missing_ok=True)
    db.execute("DELETE FROM photos WHERE id=?", (photo_id,))   # cascades listings
    return {"deleted": photo_id}


@app.post("/api/analyze")
async def analyze(req: AnalyzeIn) -> dict:
    if not req.fields:
        raise HTTPException(400, "No fields given, so there is nothing to fill in.")
    keys = [f.key for f in req.fields]
    if len(set(keys)) != len(keys):
        raise HTTPException(400, "Field keys must be unique.")
    photo = db.one("SELECT * FROM photos WHERE id=?", (req.photo_id,))
    if not photo:
        raise HTTPException(404, "No such photo")
    if photo["quality"] == "blurry":
        raise HTTPException(400, photo["warning"]
                            or "That photo is under the sharpness floor, so it won't be sent for analysis.")
    ok, why = config.provider_ready()
    if not ok:
        raise HTTPException(503, why)

    started = time.monotonic()
    listing_id = db.execute("INSERT INTO listings (photo_id, schema_name) VALUES (?,?)",
                            (req.photo_id, req.schema_name))
    try:
        img = Path(photo["stored_path"]).read_bytes()
        fields = [f.model_dump() for f in req.fields]
        out, tokens = await vision.analyse(img, photo["mime_type"], fields)
    except vision.VisionError as e:
        db.execute("UPDATE listings SET error=? WHERE id=?", (str(e)[:800], listing_id))
        raise HTTPException(502, str(e))

    rows = []
    for f in req.fields:
        v = (out.get("fields") or {}).get(f.key) or {}
        visible = bool(v.get("visible_in_photo"))
        raw = str(v.get("value") or "")
        # Not confirmed by the photo: store nothing as the value someone might
        # act on, but keep the raw guess in value_model for the review screen.
        value = vision.coerce(f.kind, raw, f.options) if visible else ""
        rows.append((listing_id, f.key, f.label, f.kind,
                     json.dumps(f.options) if f.options else None, int(f.required),
                     value, int(visible), float(v.get("confidence") or 0), raw))
    db.executemany(
        "INSERT INTO listing_values (listing_id, key, label, kind, options, required, "
        "value, visible_in_photo, confidence, value_model) VALUES (?,?,?,?,?,?,?,?,?,?)", rows)

    db.execute("UPDATE listings SET description_en=?, description_hi=?, tokens=?, "
               "seconds_taken=? WHERE id=?",
               (out.get("description_en", ""), out.get("description_hi", ""),
                tokens, round(time.monotonic() - started, 2), listing_id))
    return get_listing(listing_id)


# --- Listings ---------------------------------------------------------------
# NOTE: export/send routes are declared BEFORE /listings/{listing_id}.
# FastAPI matches in declaration order, so with the parameterised route
# first, GET /api/listings/export.csv would be read as listing_id="export.csv"
# and 422 — the same route-order gotcha as the earlier projects in this series.

# The listing's own export columns. A field key can be any of these names
# ("id" is a natural one), so _columns() moves a field that would take one.
LISTING_COLUMNS = ["id", "schema", "created_at", "description_en", "description_hi"]


def _columns(keys: list[str]) -> dict[str, str]:
    """Export column per field key. A key that matches one of the listing's own
    columns becomes field_<key>, with another field_ in front while that name
    is taken too. Every other key keeps its name."""
    used = set(LISTING_COLUMNS) | {k for k in keys if k not in LISTING_COLUMNS}
    cols = {}
    for k in keys:
        col = k
        if k in LISTING_COLUMNS:
            while col in used:
                col = f"field_{col}"
            used.add(col)
        cols[k] = col
    return cols


def _flat() -> tuple[list[str], list[dict]]:
    listings = list_listings(status="saved", limit=1000)
    keys: list[str] = []
    for entry in listings:
        for v in entry["values"]:
            if v["key"] not in keys:
                keys.append(v["key"])
    cols = _columns(keys)
    rows = []
    for entry in listings:
        full = get_listing(entry["id"])
        row = {col: full["schema_name" if col == "schema" else col] for col in LISTING_COLUMNS}
        row.update({cols[v["key"]]: v["value"] for v in full["values"]})
        rows.append(row)
    return [*LISTING_COLUMNS, *cols.values()], rows


@app.get("/api/listings/export.csv")
def export_csv() -> StreamingResponse:
    cols, rows = _flat()
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore")
    w.writeheader()
    w.writerows(rows)
    buf.seek(0)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": 'attachment; filename="listings.csv"'})


@app.get("/api/listings/export.json")
def export_json() -> list[dict]:
    return _flat()[1]


@app.post("/api/listings/send")
async def send_listings() -> dict:
    """POST saved listings to whatever endpoint you configured. Generic on
    purpose — this project does not know what consumes them."""
    if not config.RECORD_WEBHOOK_URL:
        raise HTTPException(400, "No webhook configured. Set RECORD_WEBHOOK_URL in .env.")
    pending = [entry for entry in list_listings(status="saved", limit=1000) if not entry["exported_at"]]
    if not pending:
        return {"sent": 0, "detail": "Nothing new to send."}
    _, rows = _flat()
    ids = {entry["id"] for entry in pending}
    batch = [r for r in rows if r["id"] in ids]
    if not batch:
        return {"sent": 0, "detail": "Nothing new to send."}
    payload = {"source": "listing-lens", "listings": batch}
    headers = ({"Authorization": f"Bearer {config.RECORD_WEBHOOK_TOKEN}"}
               if config.RECORD_WEBHOOK_TOKEN else {})
    try:
        async with httpx.AsyncClient(timeout=30.0) as c:
            resp = await c.post(config.RECORD_WEBHOOK_URL, json=payload, headers=headers)
    except httpx.RequestError as e:
        raise HTTPException(502, f"Could not reach the webhook: {e}")
    if resp.status_code >= 300:
        raise HTTPException(502, f"Webhook returned HTTP {resp.status_code}: {resp.text[:200]}")
    # Mark only what was posted.
    db.executemany("UPDATE listings SET exported_at=datetime('now') WHERE id=?",
                   [(r["id"],) for r in batch])
    return {"sent": len(batch), "status": resp.status_code}


@app.get("/api/listings")
def list_listings(status: str | None = None, limit: int = Query(200, ge=1, le=1000)) -> list[dict]:
    where, args = ["1=1"], []
    if status:
        where.append("l.status=?")
        args.append(status)
    args.append(limit)
    rows = db.query(f"""
        SELECT l.id, l.schema_name, l.status, l.description_en, l.created_at, l.exported_at,
               p.id AS photo_id, p.filename, p.quality AS photo_quality
        FROM listings l JOIN photos p ON p.id = l.photo_id
        WHERE {' AND '.join(where)} ORDER BY l.id DESC LIMIT ?""", args)
    for entry in rows:
        entry["values"] = db.query(
            "SELECT key, label, value, visible_in_photo, corrected FROM listing_values "
            "WHERE listing_id=? ORDER BY id", (entry["id"],))
    return rows


@app.get("/api/listings/{listing_id}")
def get_listing(listing_id: int) -> dict:
    r = db.one("""
        SELECT l.*, p.id AS photo_id, p.filename, p.quality AS photo_quality, p.sharpness
        FROM listings l JOIN photos p ON p.id = l.photo_id WHERE l.id=?""", (listing_id,))
    if not r:
        raise HTTPException(404, "No such listing")
    r["values"] = db.query("SELECT * FROM listing_values WHERE listing_id=? ORDER BY id", (listing_id,))
    for v in r["values"]:
        v["options"] = json.loads(v["options"]) if v["options"] else None
    return r


class ValueEdit(BaseModel):
    value_id: int
    value: str = Field(max_length=2000)


class SaveIn(BaseModel):
    values: list[ValueEdit] = []
    status: str = Field("saved", pattern="^(draft|saved)$")


@app.put("/api/listings/{listing_id}")
def save_listing(listing_id: int, body: SaveIn) -> dict:
    listing = get_listing(listing_id)
    by_id = {v["id"]: v for v in listing["values"]}
    for edit in body.values:
        cur = by_id.get(edit.value_id)
        if not cur:
            continue
        # A correction is a change to what the review screen showed: the
        # model's value after coerce, or blank where the photo didn't confirm
        # it. Rebuilt from what analyze kept, so an earlier draft save doesn't
        # move the baseline, and compared after the same coerce, so tidying
        # alone is not a correction.
        shown = (vision.coerce(cur["kind"], cur["value_model"] or "", cur["options"])
                 if cur["visible_in_photo"] else "")
        changed = vision.coerce(cur["kind"], edit.value or "", cur["options"]) != shown
        db.execute("UPDATE listing_values SET value=?, corrected=? WHERE id=?",
                   (edit.value, int(changed), cur["id"]))

    missing = [v["label"] for v in get_listing(listing_id)["values"]
               if v["required"] and not (v["value"] or "").strip()]
    if body.status == "saved" and missing:
        raise HTTPException(400, "Still needed: " + ", ".join(missing))

    db.execute("UPDATE listings SET status=? WHERE id=?", (body.status, listing_id))
    return get_listing(listing_id)


@app.delete("/api/listings/{listing_id}")
def delete_listing(listing_id: int) -> dict:
    if not db.one("SELECT 1 AS x FROM listings WHERE id=?", (listing_id,)):
        raise HTTPException(404, "No such listing")
    db.execute("DELETE FROM listings WHERE id=?", (listing_id,))
    return {"deleted": listing_id}


# --- Dashboard ---------------------------------------------------------------

@app.get("/api/stats")
def stats() -> dict[str, Any]:
    tot = db.one("""SELECT COUNT(*) AS listings, COALESCE(SUM(tokens),0) AS tokens,
                    COALESCE(SUM(seconds_taken),0) AS compute
                    FROM listings WHERE status='saved'""") or {}
    vals = db.one("""SELECT COUNT(*) AS n, SUM(corrected) AS corrected,
                     SUM(CASE WHEN visible_in_photo=0 THEN 1 ELSE 0 END) AS not_confirmed
                     FROM listing_values v JOIN listings l ON l.id=v.listing_id
                     WHERE l.status='saved'""") or {}
    n = vals.get("n") or 0
    return {
        "listings": tot.get("listings", 0),
        "tokens": tot.get("tokens", 0),
        "compute_seconds": round(tot.get("compute") or 0, 1),
        "fields_filled": n,
        # The honest quality numbers: how often a human had to change
        # something, and how often the photo simply couldn't confirm a field.
        "correction_rate": round(100 * (vals.get("corrected") or 0) / n, 1) if n else 0,
        "not_confirmed_rate": round(100 * (vals.get("not_confirmed") or 0) / n, 1) if n else 0,
        "by_schema": db.query("""
            SELECT schema_name AS name, COUNT(*) AS listings FROM listings
            WHERE status='saved' GROUP BY schema_name ORDER BY listings DESC"""),
        "recent": list_listings(status="saved", limit=6),
    }
