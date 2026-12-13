# Listing Lens

Listing Lens turns one product photo into a product listing in English and
Hindi, using fields you define, and it runs on your laptop. The app and its
SQLite database stay local. The photo goes to the Gemini API under your own key.

Every value comes back with a flag saying whether the model saw it in the
photo. A value it did not see is stored blank. On the review screen a text or
number field shows the model's guess as a hint in the empty box, and you type
what is true.

## Run it

```bash
git clone https://github.com/Harshsoni-anlt/listing-lens
cd listing-lens
./run.sh
```

Pasted as is, this starts without a key. To analyze photos, stop it with
Ctrl-C, put your Gemini key in `.env` (<https://aistudio.google.com/apikey>)
and run `./run.sh` again. A key is `GEMINI_API_KEY` or `GOOGLE_API_KEY`, read
from this folder's `.env` or your shell.

`run.sh` needs Python 3.11 or newer, and Node 20 or 22+ with npm (what
Tailwind 4 and Vite 6 ask for). The first run creates `.venv` and `.env`, installs the Python
and UI dependencies, then starts the API on port 8002 and the UI on port 5175.

## First use

Open <http://localhost:5175> and click "Analyze a photo". Pick a built-in field
set or make your own under "Field sets". A field is a label and a type: text,
number, choice or yes/no. Drop in a photo. One API call fills every field and
writes the English and Hindi descriptions. Correct what needs correcting, save,
and export from "Listings" as CSV or JSON.

No photo to hand? Try `data/sample/bottle.jpg` first. `data/sample/backpack.jpg`
works too. `data/sample/grinder.jpg` scores 149.5, under the default sharpness
floor of 200, so the app shows a warning with its score first; "Analyze anyway"
sends it.

On a start with a key set and no listings yet, the app analyzes the bundled
bottle photo once: one API call, retried up to three times if it fails. If
every required field comes back confirmed it is saved and shows under
"Listings"; otherwise it is kept as a draft, which no screen lists yet
(`GET /api/listings?status=draft` returns it). Without a key, upload and the
sharpness check still work, and analyze
answers with a message saying where to put the key.

## Measured limits

- **The sharpness warning is not calibrated.** A photo scoring under
  `BLUR_MIN_SHARPNESS` (default 200, Laplacian variance) gets a warning with its
  score before any API call, and you choose whether to analyze it. A listing
  made from such a photo keeps that warning: listing reads and the CSV, JSON and
  webhook exports carry it as `sharpness_warning`, an empty string (an empty
  CSV cell) when there was none. The repo does not record how 200 was chosen,
  and the score also falls in dim light, so the warning can fire on photos the
  model reads well. The bundled samples score 3864.0 (bottle), 1063.5 (backpack)
  and 149.5 (grinder), so the grinder gets the warning. Tune the floor on your
  own photos in `.env`.
- **Blur and darkness were measured on one photo only.** The figures are under
  [Blur and darkness, measured on one photo](#blur-and-darkness-measured-on-one-photo).
- **The flag is the model's own report.** It was checked once, on the three
  sample photos, by `scripts/measure_extraction_risk.py`, which calls the API
  directly and skips the sharpness check. The [offline tests](#tests) cover the
  sharpness warning, the request schema and the refusals of bad input. They
  never call the model.

One photo per listing, one user, no login. The full list is under
[Honest limitations](#honest-limitations).

## Why it exists

**Upload a photo. Get a listing.** It runs on a laptop. Each photo you analyze
is one call to the Gemini API under your own key. On a
free-tier key (no card when I set this up), Google's free-tier request limits
apply. A failed call is tried up to three more times, with a pause after each
failure, unless the API rejected the request or the key outright; then the app
shows the error.

A small seller has a product and a phone. What they don't have is twenty
minutes per item to write a title, a category, a description, and translate
it into Hindi for the customers who'll actually read it in Hindi. So listings
get skipped, or copy-pasted from a competitor, or left as "Product 1 — see
photo."

Define the fields you want filled. Drop a photo. Every field comes back —
each one flagged with whether the model saw it in the photo — with a
description in English and Hindi.

---

## You define the fields

That's the product — third project in this series running the same pattern
(checks → form fields → listing fields), on purpose. A field is a name, a
type (text, number, one-of-a-list, yes/no) and whether it's required. Water
bottles today, backpacks tomorrow, kitchen appliances next week — no
retraining, no labelled data, no developer.

The field list becomes the model's response schema at request time
(**schema-in-request**: it travels with the analyze call, not looked up from
a saved form by ID), so a preset can be edited or deleted without ever
breaking a listing already built from it.

## Every value carries a seen/not-seen flag

Not a soft "confidence score" — a plain flag, and the model's own report.
Asked for `waterproof` and `capacity_or_size` — two things a photo essentially
never proves — the model returned `visible_in_photo: false` on all three
sample photos, one call each (`scripts/measure_extraction_risk.py`, with its
own prompt), rather than a confident invented number. On a backpack with no
visible logo, `brand` came back `Unknown` instead of a guessed name.

| Field | Value | Seen in photo? |
|---|---|---|
| Title | Niksun Black Water Bottle | ✅ |
| Category | Water Bottle | ✅ |
| Color | Black | ✅ |
| Brand | Niksun | ✅ |
| Capacity / size | — | ❌ not visible |
| Waterproof | — | ❌ not visible |

The prompt asks for a **visible-in-photo flag per field**, not just a value:
the same design as the `n/a` state in project 2 and heard/not-heard in
project 3, built into the schema from the start.

## Blur and darkness, measured on one photo

Tested the two obvious ways a rushed phone photo goes wrong: heavy blur, and
a copy darkened to 12% brightness. One photo (`data/sample/bottle.jpg`),
synthetic blur and darkening.

**What the model did. Measured 10 December 2026, model `gemini-3.5-flash-lite`.**
One photo, synthetic blur and darkening. Each copy went through the app's own
analyze call with the built-in bottle field list: one API call per condition,
six in all, each made once at temperature 0.1. The sharpness check was skipped
on purpose, to see what the model does with a photo the app warns about:

| Condition | Brand returned | Confidence | Marked as seen in photo |
|---|---|---|---|
| Original | Niksun | 0.95 | yes |
| Gaussian blur, sigma 1 | Niksun | 0.95 | yes |
| Gaussian blur, sigma 2 | NIKSUN | 0.90 | yes |
| Gaussian blur, sigma 6 (heavy) | Unknown | 0.30 | no |
| Brightness 50% | Niksun | 0.95 | yes |
| Brightness 12% | Niksun | 0.95 | yes |

Darkness did not move the result: at 12% brightness the brand is read at the
same 0.95 as the original. Heavy blur did: at sigma 6 the model returned
"Unknown" at 0.30 and marked the brand as not seen. Lighter blur (sigma 1
and 2) was still read correctly. To reproduce (run `./run.sh` once first so
`.venv` exists; this one needs a Gemini key in `.env`):

```bash
.venv/bin/python scripts/measure_blur_darkness.py            # six API calls, writes docs/blur-darkness-results.json and .txt
```

**What the local check does. Measured 10 December 2026, no key needed.**
The check is a Laplacian-variance sharpness score taken before any API call.
Same photo, default floor of 200:

| Condition | Sharpness | Under the floor |
|---|---|---|
| Original | 3864.0 | no |
| Gaussian blur, sigma 1 | 92.0 | yes |
| Gaussian blur, sigma 2 | 7.4 | yes |
| Gaussian blur, sigma 6 (heavy) | 1.6 | yes |
| Brightness 50% | 872.8 | no |
| Brightness 12% | 57.0 | yes |

```bash
.venv/bin/python scripts/measure_blur_darkness.py --local    # this table only, no API call (overwrites the results files with empty model columns)
.venv/bin/python scripts/measure_blur_darkness.py --scores   # sharpness of each sample photo
```

Two things this table says plainly. Heavy blur is separated from the original
by three orders of magnitude. And the score does not ignore exposure: scaling
brightness down scales the score down with it, so at the default floor the
12% copy scores 57.0 and gets the warning, although the model read its brand
at 0.95. The sigma 1 and sigma 2 copies get it too, and the model still read
them. Only on the heavy-blur copy did the model lose the brand, and there it
said so itself ("Unknown", not seen). That is why the app warns and lets you
decide, rather than refusing. The three sample photos score 3864.0 (bottle),
1063.5 (backpack) and 149.5 (grinder), so the grinder sample also gets the
warning at the default.

`docs/blur-darkness-results.txt` and `.json` were written before this change,
when the app still refused photos under the floor, so they say "refused",
"accepted" and `gate_refuses`. Run now, the script writes "warns", "passes" and
`under_floor`.

`.venv/bin/python -m backend.quality` re-checks the score itself against a
synthetic sharp/blurred pair on every run.

## The stack, and what it costs

| Layer | Choice | Cost on a free-tier key |
|---|---|---|
| Vision + Hindi generation | Gemini Flash-Lite, image inline | ₹0, no card |
| Sharpness warning | OpenCV, local (Laplacian variance) | ₹0 |
| Storage | SQLite | ₹0 |
| UI | React + Vite + Tailwind | ₹0 |

**One call fills every field and writes both descriptions together**: about
1,700 to 1,750 tokens for `bottle.jpg` with the bottle field set
(`docs/blur-darkness-results.json`). It varies with the fields.

## Honest limitations

- **One photo, one pass.** Multiple angles or close-ups aren't v1 — a single
  photo is what a rushed seller actually has time to take.
- **A confirmed flag is not a guarantee.** It reflects what the model reports
  seeing, not ground truth. The review screen exists because of this.
- **The sharpness floor is a placeholder.** `BLUR_MIN_SHARPNESS` defaults to
  200 and the repo does not record how that was chosen. It is not calibrated,
  and one bundled sample falls under it. It only decides when the app warns; it
  never stops a photo.
- **No marketplace-specific formatting.** Export is generic CSV/JSON/webhook;
  fitting a specific marketplace's schema is a later problem. Each row starts
  with the listing's own columns (`id`, `schema`, `created_at`, `description_en`,
  `description_hi`, `sharpness_warning`), then one column per field key. A field
  whose key is one of those names is exported as `field_<key>` (with another
  `field_` in front if a field already has that name). Names are worked out
  across all saved listings, so such a renamed column can move when a listing
  with a field of that name is saved.
- **Single user.** SQLite, one process, no auth.
- **Hindi only.** The bilingual description is English + Hindi; no other
  languages are wired up.

## Tests

```bash
.venv/bin/python -m backend.quality    # sharpness check, garbage-bytes handling
.venv/bin/python -m backend.vision     # runtime schema, prompt, coercion
.venv/bin/python tests/test_api.py     # API surface, sharpness warning, refusals, route order
```

Run `./run.sh` once first so `.venv` exists. None need an API key or a network.

## Series

| # | Project | Modality | Status |
|---|---|---|---|
| 1 | [WarehouseOps AI](https://github.com/Harshsoni-anlt/warehouseops-ai) | Text · structured data | Shipped |
| 2 | [Video Incident Intelligence](https://github.com/Harshsoni-anlt/video-incident-intel) | Video · vision | Shipped |
| 3 | [FieldNote](https://github.com/Harshsoni-anlt/fieldnote-voice) | Audio · speech | Shipped |
| **4** | **Listing Lens** *(this repo)* | **Image · text** | Built |

Each stands alone — no shared runtime, no shared database. What carries
across is the discipline, not the architecture: answers flag what the input
didn't show, limitations go in the README, you bring your own data, and it
runs on a laptop with a free-tier API key.

## License

The code is Apache 2.0. The sample images keep their own Creative Commons
licences; see [NOTICE](NOTICE).
