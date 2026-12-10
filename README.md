# Listing Lens

**Upload a photo. Get a listing.** Runs on a laptop, costs nothing.

A small seller has a product and a phone. What they don't have is twenty
minutes per item to write a title, a category, a description, and translate
it into Hindi for the customers who'll actually read it in Hindi. So listings
get skipped, or copy-pasted from a competitor, or left as "Product 1 — see
photo."

Define the fields you want filled. Drop a photo. Every field comes back —
each one flagged with whether the photo actually confirms it, in English and
Hindi.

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

## Every value states its own evidence

Not a soft "confidence score" — a plain flag. Asked for `waterproof` and
`capacity_or_size` — two things a photo essentially never proves — the model
returns `visible_in_photo: false` on every real photo tested, rather than a
confident invented number. On a backpack with no visible logo, `brand` came
back `Unknown` instead of a guessed name.

| Field | Value | Confirmed by photo? |
|---|---|---|
| Title | Niksun Black Water Bottle | ✅ |
| Category | Water Bottle | ✅ |
| Color | Black | ✅ |
| Brand | Niksun | ✅ |
| Capacity / size | — | ❌ not visible |
| Waterproof | — | ❌ not visible |

This only works because the prompt asks for a **visible-in-photo flag per
field**, not just a value. Leave that out and the same model fills every
field confidently — same fix shape as the `n/a` state in project 2 and
heard/not-heard in project 3: build the flag into the schema from the start,
not patch it in after finding the bug.

## Blur and darkness, measured on one photo

Tested the two obvious ways a rushed phone photo goes wrong: heavy blur, and
a copy darkened to 12% brightness. One photo (`data/sample/bottle.jpg`),
synthetic blur and darkening.

**What the model did. Measured 10 December 2026, model `gemini-3.5-flash-lite`.**
One photo, synthetic blur and darkening. Each copy went through the app's own
analyze call with the built-in bottle field list: one API call per condition,
six in all, each made once at temperature 0.1. The gate was skipped on
purpose, to see what the model does with a photo the app would have stopped:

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

**What the local gate does. Measured 10 December 2026, no key needed.**
The gate is a Laplacian-variance sharpness check that runs before any API
call. Same photo, default floor of 200:

| Condition | Sharpness | Gate |
|---|---|---|
| Original | 3864.0 | accepted |
| Gaussian blur, sigma 1 | 92.0 | refused |
| Gaussian blur, sigma 2 | 7.4 | refused |
| Gaussian blur, sigma 6 (heavy) | 1.6 | refused |
| Brightness 50% | 872.8 | accepted |
| Brightness 12% | 57.0 | refused |

```bash
.venv/bin/python scripts/measure_blur_darkness.py --local    # this table only, no API call (overwrites the results files with empty model columns)
.venv/bin/python scripts/measure_blur_darkness.py --scores   # sharpness of each sample photo
```

Two things this table says plainly. Heavy blur is separated from the original
by three orders of magnitude. And the gate does not ignore exposure: scaling
brightness down scales the score down with it, so at the default floor the
12% copy scores 57.0 and is refused. This photo at 12% brightness is stopped
by the gate before the model sees it, although the model read its brand at
0.95. The gate also refuses the sigma 1 and sigma 2 copies, which the model
still read. So on this photo the gate is stricter than the model needed.
The three sample photos score 3864.0 (bottle), 1063.5 (backpack) and 149.5
(grinder), so the grinder sample is also refused at the default.

`.venv/bin/python -m backend.quality` re-checks the gate itself against a
synthetic sharp/blurred pair on every run.

## Quickstart

```bash
git clone https://github.com/Harshsoni-anlt/listing-lens
cd listing-lens
cp .env.example .env        # add a free Gemini key: https://aistudio.google.com/apikey
./run.sh
```

Open <http://localhost:5175>. A photo is already analyzed and waiting, so the
app shows the product working before you set anything up.

Needs Python ≥ 3.11 and Node ≥ 18; `run.sh` creates the virtualenv and
installs both sides on first run.

## The stack, and what it costs

| Layer | Choice | Cost |
|---|---|---|
| Vision + Hindi generation | Gemini Flash-Lite, image inline | ₹0, no card |
| Sharpness gate | OpenCV, local (Laplacian variance) | ₹0 |
| Storage | SQLite | ₹0 |
| UI | React + Vite + Tailwind | ₹0 |

**One call fills every field and writes both descriptions together** — around
1,700 tokens per photo on the measured samples.

## Honest limitations

- **One photo, one pass.** Multiple angles or close-ups aren't v1 — a single
  photo is what a rushed seller actually has time to take.
- **A confirmed flag is not a guarantee.** It reflects what the model reports
  seeing, not ground truth. The review screen exists because of this.
- **The sharpness floor is a placeholder.** `BLUR_MIN_SHARPNESS` defaults to
  200 and the repo does not record how that was chosen. It is not calibrated
  at scale, and one bundled sample falls under it.
- **No marketplace-specific formatting.** Export is generic CSV/JSON/webhook;
  fitting a specific marketplace's schema is a later problem.
- **Single user.** SQLite, one process, no auth.
- **Hindi only.** The bilingual description is English + Hindi; no other
  languages are wired up.

## Tests

```bash
python -m backend.quality    # sharpness gate, garbage-bytes handling
python -m backend.vision     # runtime schema, prompt, coercion
python tests/test_api.py     # API surface, refusals, route order
```

None need an API key or a network.

## Series

| # | Project | Modality | Status |
|---|---|---|---|
| 1 | [WarehouseOps AI](https://github.com/Harshsoni-anlt/warehouseops-ai) | Text · structured data | Shipped |
| 2 | [Video Incident Intelligence](https://github.com/Harshsoni-anlt/video-incident-intel) | Video · vision | Shipped |
| 3 | [FieldNote](https://github.com/Harshsoni-anlt/fieldnote-voice) | Audio · speech | Shipped |
| **4** | **Listing Lens** *(this repo)* | **Image · text** | Built |

Each stands alone — no shared runtime, no shared database. What carries
across is the discipline, not the architecture: answers cite real evidence,
limitations go in the README, you bring your own data, and it runs on a
laptop for nothing.

## License

Apache 2.0. See [NOTICE](NOTICE) for sample-image attribution.
