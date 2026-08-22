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
back `Unknown` at 10% confidence instead of a guessed name.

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

## The real risk is blur, not darkness

Tested the two obvious ways a rushed phone photo goes wrong: heavy blur, and
a photo shot at ~12% of normal exposure.

| Condition | Brand read correctly? | What changed |
|---|---|---|
| Original | ✅ 0.99 confidence | — |
| Heavily blurred | ❌ dropped to "Unknown," 0.10 | Model correctly lost confidence |
| Very dark (12% brightness) | ✅ 0.98 confidence | No degradation at all |

Darkness barely moves the result — Gemini's own preprocessing normalises
exposure. Blur genuinely destroys legibility, and unlike a hallucination the
model doesn't reliably self-report it: confidence on the degraded fields
didn't visibly drop where it should have.

So the local quality gate checks **sharpness, not exposure** — a
Laplacian-variance check, the same free "check before spending" discipline as
the audio noise gate in FieldNote:

```
sharpness(original) = 3864.0
sharpness(blurred)  =    1.6   <- two orders of magnitude, trivially separable
sharpness(dark)     =   56.7   <- confirms darkness isn't what to gate on
```

A photo below the floor never reaches the API — `scripts/measure_extraction_risk.py`
reproduces the finding, `python -m backend.quality` re-checks the gate itself
against a synthetic sharp/blurred pair on every run.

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
- **The sharpness floor is a placeholder.** `BLUR_MIN_SHARPNESS` is measured
  against three photos, not calibrated at scale — see `.env.example`.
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
