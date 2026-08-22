# SPDX-License-Identifier: Apache-2.0
"""SQLite storage. Stdlib sqlite3 — one file, no server, no ORM.

Schema in one sentence: a *schema preset* is a named field list somebody can
reuse for next time; a *photo* is inspected locally before it ever reaches
the API; a *listing* fills a field list — sent WITH the analyze request, not
looked up by ID (schema-in-request) — against one photo, and each
*listing_value* carries the model's answer plus whether the photo actually
confirmed it. A listing never breaks if its preset is later edited or
deleted, because the fields it was built from are copied onto it, not
referenced.
"""

import json
import sqlite3
import threading
from pathlib import Path
from typing import Any, Iterable

from . import config

SCHEMA = """
PRAGMA journal_mode=WAL;

CREATE TABLE IF NOT EXISTS schemas (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  name        TEXT NOT NULL,
  description TEXT,
  builtin     INTEGER NOT NULL DEFAULT 0,
  created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS schema_fields (
  id        INTEGER PRIMARY KEY AUTOINCREMENT,
  schema_id INTEGER NOT NULL REFERENCES schemas(id) ON DELETE CASCADE,
  key       TEXT NOT NULL,
  label     TEXT NOT NULL,
  kind      TEXT NOT NULL,            -- text | number | choice | bool
  options   TEXT,                     -- JSON array, for kind=choice
  hint      TEXT,                     -- extra instruction passed to the model
  required  INTEGER NOT NULL DEFAULT 0,
  position  INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_schema_fields ON schema_fields(schema_id, position);

CREATE TABLE IF NOT EXISTS photos (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  filename    TEXT NOT NULL,
  stored_path TEXT NOT NULL,
  mime_type   TEXT NOT NULL DEFAULT 'image/jpeg',
  width       INTEGER,
  height      INTEGER,
  sharpness   REAL,
  quality     TEXT,                   -- sharp | blurry
  warning     TEXT,
  created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS listings (
  id             INTEGER PRIMARY KEY AUTOINCREMENT,
  photo_id       INTEGER NOT NULL REFERENCES photos(id) ON DELETE CASCADE,
  schema_name    TEXT NOT NULL,
  description_en TEXT,
  description_hi TEXT,
  status         TEXT NOT NULL DEFAULT 'draft',   -- draft | saved
  tokens         INTEGER DEFAULT 0,
  seconds_taken  REAL DEFAULT 0,
  error          TEXT,
  exported_at    TEXT,
  created_at     TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_listings_status ON listings(status, created_at);

CREATE TABLE IF NOT EXISTS listing_values (
  id               INTEGER PRIMARY KEY AUTOINCREMENT,
  listing_id       INTEGER NOT NULL REFERENCES listings(id) ON DELETE CASCADE,
  key              TEXT NOT NULL,
  label            TEXT NOT NULL,
  kind             TEXT NOT NULL,
  options          TEXT,
  required         INTEGER NOT NULL DEFAULT 0,
  value            TEXT,
  visible_in_photo INTEGER NOT NULL DEFAULT 0,
  confidence       REAL,
  -- The raw model answer, kept even when not visible_in_photo, so a reviewer
  -- can see the guess and decide to accept it. `corrected` is only true once
  -- a human actually changes `value`, which makes correction rate measurable
  -- rather than guessed at.
  value_model      TEXT,
  corrected        INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_listing_values ON listing_values(listing_id);
"""

_local = threading.local()


def conn() -> sqlite3.Connection:
    c = getattr(_local, "conn", None)
    if c is None:
        Path(config.DB_PATH).parent.mkdir(parents=True, exist_ok=True)
        c = sqlite3.connect(config.DB_PATH, check_same_thread=False)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA foreign_keys=ON")
        c.execute("PRAGMA busy_timeout=10000")
        _local.conn = c
    return c


def query(sql: str, args: Iterable = ()) -> list[dict]:
    return [dict(r) for r in conn().execute(sql, tuple(args)).fetchall()]


def one(sql: str, args: Iterable = ()) -> dict | None:
    r = conn().execute(sql, tuple(args)).fetchone()
    return dict(r) if r else None


def execute(sql: str, args: Iterable = ()) -> int:
    c = conn()
    cur = c.execute(sql, tuple(args))
    c.commit()
    return cur.lastrowid


def executemany(sql: str, rows: list[tuple]) -> None:
    c = conn()
    c.executemany(sql, rows)
    c.commit()


# --- Built-in schema presets ------------------------------------------------
# Starting points, not the product. The point is that a seller writes their
# own — same discipline as the built-in checks in project 2 and forms in
# project 3.

BUILTIN_SCHEMAS: list[dict[str, Any]] = [
    {
        "name": "Water bottle / container",
        "description": "Bottles, flasks, tiffins — the vessel is visible, its capacity rarely is.",
        "fields": [
            {"key": "title", "label": "Title", "kind": "text", "required": 1},
            {"key": "category", "label": "Category", "kind": "text", "required": 1},
            {"key": "material", "label": "Material", "kind": "text"},
            {"key": "color", "label": "Color", "kind": "text"},
            {"key": "brand", "label": "Brand", "kind": "text"},
            {"key": "capacity_or_size", "label": "Capacity / size", "kind": "text",
             "hint": "Only if printed on the item — rarely provable from a photo alone."},
            {"key": "waterproof", "label": "Waterproof", "kind": "bool",
             "hint": "A spec, not something a photo shows — expect this unconfirmed."},
        ],
    },
    {
        "name": "Bag / backpack",
        "description": "Backpacks, totes, laptop bags.",
        "fields": [
            {"key": "title", "label": "Title", "kind": "text", "required": 1},
            {"key": "category", "label": "Category", "kind": "text", "required": 1},
            {"key": "material", "label": "Material", "kind": "text"},
            {"key": "color", "label": "Color", "kind": "text"},
            {"key": "brand", "label": "Brand", "kind": "text"},
            {"key": "water_resistant", "label": "Water resistant", "kind": "bool",
             "hint": "A spec, not something a photo shows — expect this unconfirmed."},
        ],
    },
    {
        "name": "Kitchen appliance",
        "description": "Small appliances and attachments.",
        "fields": [
            {"key": "title", "label": "Title", "kind": "text", "required": 1},
            {"key": "category", "label": "Category", "kind": "text", "required": 1},
            {"key": "material", "label": "Material", "kind": "text"},
            {"key": "color", "label": "Color", "kind": "text"},
            {"key": "brand", "label": "Brand", "kind": "text"},
            {"key": "power_rating", "label": "Power rating", "kind": "text",
             "hint": "Only if printed on a visible label."},
        ],
    },
]


def init(seed_builtins: bool = True) -> None:
    conn().executescript(SCHEMA)
    conn().commit()
    if seed_builtins and not one("SELECT 1 AS x FROM schemas LIMIT 1"):
        for s in BUILTIN_SCHEMAS:
            sid = execute(
                "INSERT INTO schemas (name, description, builtin) VALUES (?,?,1)",
                (s["name"], s["description"]),
            )
            executemany(
                "INSERT INTO schema_fields (schema_id, key, label, kind, options, hint, "
                "required, position) VALUES (?,?,?,?,?,?,?,?)",
                [
                    (sid, x["key"], x["label"], x["kind"],
                     json.dumps(x["options"]) if x.get("options") else None,
                     x.get("hint"), int(x.get("required", 0)), i)
                    for i, x in enumerate(s["fields"])
                ],
            )


def schema_with_fields(schema_id: int) -> dict | None:
    s = one("SELECT * FROM schemas WHERE id=?", (schema_id,))
    if not s:
        return None
    s["fields"] = query("SELECT * FROM schema_fields WHERE schema_id=? ORDER BY position, id",
                        (schema_id,))
    for f in s["fields"]:
        f["options"] = json.loads(f["options"]) if f["options"] else None
    return s
