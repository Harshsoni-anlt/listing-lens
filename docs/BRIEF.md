# Project 4 — Listing Lens

> A design record, written before the build. Where it and the README differ,
> the README is current.

**Status:** brief written 11 Aug 2026. Core risks **already tested against a
live API on real photos**, results below. Ready to build.

---

## The problem

A small seller has a product and a phone. What they don't have is twenty
minutes per item to write a title, a category, a description, and translate
it into Hindi for the customers who'll actually read it in Hindi.

So listings get skipped, or copy-pasted from a competitor, or left as
"Product 1 — see photo." Every marketplace, every catalogue tool, assumes
someone on the other end has time to type. Most sellers don't.

## What it does

Upload a photo. Get a listing.

> *(photo of a stainless steel water bottle)*

becomes

| Field | Value | Confirmed by photo? |
|---|---|---|
| Title | Niksun Black Water Bottle | ✅ |
| Category | Water Bottle | ✅ |
| Material | Stainless Steel | ✅ |
| Color | Black | ✅ |
| Brand | Niksun | ✅ |
| Capacity | — | ❌ not visible |
| Waterproof | — | ❌ not visible |
| Description (EN) | *Stay hydrated on the go with this sleek black Niksun water bottle…* | — |
| Description (HI) | *इस स्टाइलिश काली निक्सन पानी की बोतल के साथ सफर में हाइड्रेटेड रहें…* | — |

**You define the listing fields.** Same shape as *you write the checks*
(project 2) and *you define the form* (project 3) — this is the third project
running on that pattern, and it's deliberate. A field is a name and a type;
the fields *are* the product, not a fixed template. A bag seller's fields
aren't a bottle seller's fields.

**Every value says whether the photo actually shows it.** Not a soft
"confidence score" — a plain flag. Capacity and waterproofing are almost
never visible in a photo, so the honest answer is "the photo doesn't confirm
this," not an invented number. Same principle as *heard/not heard* in
FieldNote and `n/a` in Video Incident Intelligence: a system that states
what it can't see is more useful than one that guesses convincingly.

## Already measured, before writing any product code

Three real photos (not studio shots — a stainless bottle, a backpack, a
KitchenAid attachment), pulled from Wikimedia Commons under CC BY / CC BY-SA,
run against the live Gemini API on 11 Aug. The photos are in `data/sample/`.
The output of that run was not committed and its model id was not recorded.

| Assumption | Result |
|---|---|
| One call fills a seller-defined field schema | ✅ ~1,700 tokens/photo, structured JSON, all three photos |
| **A field the photo doesn't show gets flagged, not invented** | ✅ verified — see below |
| Hindi output reads naturally, not as a translation | read by eye on 3 photos; no script scores it |
| **The real degradation risk is identified before building around it** | ✅ tested — see below |

### The hallucination check — and it holds

Asked for `waterproof` and `capacity_or_size` on all three photos —
deliberately chosen because a photo essentially never proves either. On
every single photo, the model returned `visible_in_photo: false` with low
confidence rather than a confident invented number. On the backpack, `brand`
was correctly `Unknown` because there was no visible branding. It didn't
invent one to fill the field.

The prompt explicitly asks for a **visible-in-photo flag per field**, not
just a value. No run without the flag was made, so what the model does
without it is not measured. Building it in from the schema up, not patching
it in afterward.

### Hindi — real Hindi, not transliteration

> "इस स्टाइलिश काली निक्सन पानी की बोतल के साथ सफर में हाइड्रेटेड रहें।"

Read by eye on all three product categories tested; no script scores the
Hindi.

### Blur and darkness, earlier run (11 Aug 2026, superseded)

> **Earlier measurement, 11 Aug 2026, not reproduced.** Everything in this
> section, down to "Scope", is the pre-build run as it was written then: model
> id not recorded, output not committed. The run that can be re-run is in the
> README under "Blur and darkness, measured on one photo" (10 December 2026),
> and it differs. On the one photo measured the brand read at 0.95, 0.30 and
> 0.95 where the table below says 0.99, 0.10 and 0.98. At the heaviest blur
> the model returned "Unknown" and marked the brand as not seen, so on this
> photo it did report the loss. In that run the copy darkened to 12% scores
> 57.0 and the gate refused it at the default floor of 200, although the model
> read its brand at 0.95. No calibration of the floor was recorded: 200 is a
> default. The app now warns under the floor instead of refusing (README).

Tested the two obvious ways a rushed phone photo goes wrong: heavy Gaussian
blur, and a photo shot at ~12% of normal exposure (a dim stockroom, no
flash).

| Condition | Brand read correctly? | What changed |
|---|---|---|
| Original | ✅ Niksun, 0.99 confidence | — |
| Heavily blurred | ❌ dropped to "Unknown," 0.10 | Model correctly lost confidence |
| Very dark (12% brightness) | ✅ Niksun, 0.98 confidence | **No degradation at all** |

**Darkness barely matters — Gemini's own preprocessing normalises exposure.
Blur is what actually destroys legibility**, and unlike a hallucination the
model can't self-correct for it: it just quietly returns worse answers with
undented confidence on some fields.

Blur is also detectable **locally, for free, before any API call** — a
Laplacian-variance sharpness check, the same "check before spending"
discipline as the audio noise gate in FieldNote:

```
sharpness(original)  = 3864.0
sharpness(blurred)   = 1.6      <- two orders of magnitude, trivially separable
sharpness(dark)      =   56.7   <- confirms darkness ≠ the risk to gate on
```

So the local quality gate checks **sharpness, not exposure** — a decision
made from a measurement, not a guess. Threshold and calibration happen at
build time the same way FieldNote's noise gate was calibrated: against real
degraded samples, not a number picked in advance.

> **Added 14 Dec 2026.** That calibration was not done. The floor of 200 is a
> default, and the repo does not record how it was chosen.

## Scope

**In, for v1**
- One photo at a time, upload or drag-in
- Build a listing schema: field name, type (text/number/choice/bool)
- One call → every field filled, each with a visible-in-photo flag + confidence
- English + Hindi description, generated together
- Local sharpness gate before the photo is ever sent
- Review screen: accept, correct, or fill in what the photo couldn't confirm
- Listings list, export CSV / JSON / webhook — same generic pattern as the
  other two, no marketplace-specific formatting

**Explicitly not in v1**
- Multiple photos per listing (angles, close-ups) — one photo, one pass
- Marketplace-specific templates (Amazon bullet format, Flipkart's schema) —
  export is generic; formatting for a specific marketplace is a v2 problem
- Price suggestion, competitor lookup, inventory sync
- Background removal / image editing
- Multi-item photos (a shelf of ten products in one frame)

## Constraints — unchanged, permanently

- **₹0.** Free tier, no GPU, no monthly bill
- **Runs on a laptop**, two commands
- **Stands completely alone.** No dependency on projects 1–3, no shared
  database. Exports through open formats.
- Apache 2.0, honest limitations in the README

## Stack

| Need | Choice | Why |
|---|---|---|
| Vision + Hindi generation | Gemini Flash-Lite, image inline | One call does both, same as the audio pattern in FieldNote |
| Sharpness gate | OpenCV, local (Laplacian variance) | Free, instant, no API call for a photo that can't work |
| Storage | SQLite | One file |
| UI | Vite + React + TS + Tailwind | Same tools, not a shared runtime — own visual identity from day one |

## What's different about the interesting engineering, this time

Projects 2 and 3 both had a *reduction* problem — too much data, decide what
to send. This one doesn't: one photo is already small and cheap (~1,700
tokens). The interesting problem here is **trust, not cost** — getting the
model to say "I can't confirm this" as reliably as it says what it can.
That's now measured, not assumed, before a line of product code exists.

## Visual identity

Not blue (project 2), not warm teal-green (project 3). This is a photo
becoming text — the identity should lean toward the photographic: warm
neutral surface, a single confident accent picked at build time and
contrast-checked in both themes, generous imagery. Decided at build time
alongside the actual UI, not guessed here.
