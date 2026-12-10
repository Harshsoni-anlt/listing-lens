import { useCallback, useEffect, useRef, useState } from "react";
import { api, photoUrl, type FieldDraft, type Listing, type ListingValue, type Photo, type Schema } from "../api";
import { Button, ConfirmBadge, ErrorNote, inputClass, inputStyle, PhotoQualityBadge, Section, Spinner } from "../components/ui";

type Stage = "idle" | "checking" | "analyzing" | "review";

/**
 * Deliberately almost empty. One thing to do, one thing on screen.
 *
 * The field-set picker is a line of text rather than a labelled control in a
 * panel: choosing a field set is a once-a-day decision, dropping a photo is
 * the every-time one, and they should not look equally important.
 */
export default function Upload({ onSaved }: { onSaved: () => void }) {
  const [schemas, setSchemas] = useState<Schema[]>([]);
  const [schemaId, setSchemaId] = useState<number | null>(null);
  const [schema, setSchema] = useState<Schema | null>(null);
  const [stage, setStage] = useState<Stage>("idle");
  const [error, setError] = useState("");
  const [photo, setPhoto] = useState<Photo | null>(null);
  const [listing, setListing] = useState<Listing | null>(null);
  const [edits, setEdits] = useState<Record<number, string>>({});
  const [picking, setPicking] = useState(false);
  const [dragOver, setDragOver] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    api.schemas().then((s) => { setSchemas(s); setSchemaId((c) => c ?? s[0]?.id ?? null); })
      .catch((e) => setError(e.message));
  }, []);
  useEffect(() => {
    if (schemaId == null) return;
    api.schema(schemaId).then(setSchema).catch((e) => setError(e.message));
  }, [schemaId]);

  // Spends the one API call. A photo under the sharpness floor only gets here
  // when the person chooses "Analyze anyway".
  const analyze = useCallback(async (p: Photo) => {
    setError("");
    try {
      if (!schema) throw new Error("Pick a field set first.");
      setStage("analyzing");
      const fields: FieldDraft[] = schema.fields.map((f) => ({
        key: f.key, label: f.label, kind: f.kind, options: f.options, hint: f.hint,
        required: !!f.required,
      }));
      const l = await api.analyze(p.id, schema.name, fields);
      setListing(l);
      setEdits(Object.fromEntries(l.values.map((v) => [v.id, v.value])));
      setStage("review");
    } catch (e) { setError((e as Error).message); setStage("idle"); }
  }, [schema]);

  const handleFile = useCallback(async (file: File) => {
    setStage("checking"); setError(""); setListing(null); setPhoto(null);
    try {
      const p = await api.upload(file, file.name);
      setPhoto(p);
      if (p.quality === "blurry") { setStage("idle"); return; }   // warn first, spend nothing yet
      await analyze(p);
    } catch (e) { setError((e as Error).message); setStage("idle"); }
  }, [analyze]);

  const save = async (status: "draft" | "saved") => {
    if (!listing) return;
    try {
      await api.saveListing(listing.id,
        listing.values.map((v) => ({ value_id: v.id, value: edits[v.id] ?? "" })), status);
      setStage("idle"); setListing(null); setPhoto(null); onSaved();
    } catch (e) { setError((e as Error).message); }
  };

  const discard = async () => {
    if (photo) await api.deletePhoto(photo.id).catch(() => {});
    setStage("idle"); setListing(null); setPhoto(null);
  };

  if (stage === "review" && listing && photo) {
    return <Review listing={listing} photo={photo} edits={edits} setEdits={setEdits}
                   onSave={save} onDiscard={discard} />;
  }

  const onDrop = (e: React.DragEvent) => {
    e.preventDefault(); setDragOver(false);
    const f = e.dataTransfer.files?.[0];
    if (f) handleFile(f);
  };

  const soft = stage === "idle" && photo && photo.quality === "blurry";

  return (
    <div className="pt-6">
      {error && <div className="mb-10"><ErrorNote onDismiss={() => setError("")}>{error}</ErrorNote></div>}

      <div className="text-center mb-10">
        <p className="text-sm" style={{ color: "var(--ink-muted)" }}>
          Listing a{" "}
          <button onClick={() => setPicking((v) => !v)} disabled={stage !== "idle"}
                  className="font-medium underline underline-offset-4 decoration-dotted hover:opacity-70 disabled:no-underline"
                  style={{ color: "var(--ink)" }}>
            {schema?.name ?? "…"}
          </button>
        </p>
        {picking ? (
          <div className="mt-4 flex flex-wrap justify-center gap-1.5 fade-up">
            {schemas.map((s) => (
              <button key={s.id} onClick={() => { setSchemaId(s.id); setPicking(false); }}
                      className="text-xs px-3.5 py-1.5 rounded-full transition-colors"
                      style={{ background: s.id === schemaId ? "var(--accent)" : "var(--surface-2)",
                               color: s.id === schemaId ? "var(--accent-ink)" : "var(--ink-2)" }}>
                {s.name}
              </button>
            ))}
          </div>
        ) : schema?.fields ? (
          <p className="text-xs mt-2.5 max-w-md mx-auto leading-relaxed" style={{ color: "var(--ink-muted)" }}>
            {schema.fields.map((x) => x.label).join("  ·  ")}
          </p>
        ) : null}
      </div>

      {stage === "idle" && (
        <div
          onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
          onDragLeave={() => setDragOver(false)}
          onDrop={onDrop}
          onClick={() => fileRef.current?.click()}
          className="mx-auto max-w-md rounded-2xl border-2 border-dashed cursor-pointer transition-colors py-16 px-6 text-center lens-open"
          style={{ borderColor: dragOver ? "var(--accent)" : "var(--border-strong)",
                   background: dragOver ? "var(--surface-2)" : "transparent" }}
        >
          <svg width="34" height="34" viewBox="0 0 24 24" fill="none" className="mx-auto mb-4" aria-hidden>
            <circle cx="12" cy="13" r="4.6" stroke="var(--accent)" strokeWidth="1.7" />
            <path d="M4 8.5A1.5 1.5 0 0 1 5.5 7h2l1.1-1.5h6.8L16.5 7h2A1.5 1.5 0 0 1 20 8.5v9A1.5 1.5 0 0 1 18.5 19h-13A1.5 1.5 0 0 1 4 17.5z"
                  stroke="var(--accent)" strokeWidth="1.7" strokeLinejoin="round" />
          </svg>
          <p className="text-sm font-medium">Drop a photo, or click to choose one</p>
          <p className="text-xs mt-1.5" style={{ color: "var(--ink-muted)" }}>
            One photo. Checked for sharpness locally before anything is sent.
          </p>
          <input ref={fileRef} type="file" className="hidden" accept="image/*"
                 onChange={(e) => { const f = e.target.files?.[0]; if (f) handleFile(f); }} />
        </div>
      )}

      {(stage === "checking" || stage === "analyzing") && (
        <div className="py-16 text-center">
          <div className="flex justify-center">
            <Spinner label={stage === "checking" ? "Checking the photo" : "Reading the photo"} />
          </div>
          <p className="text-xs mt-4 max-w-xs mx-auto leading-relaxed" style={{ color: "var(--ink-muted)" }}>
            {stage === "checking"
              ? "Measuring sharpness locally before spending anything."
              : "Filling every field and writing the description in one pass."}
          </p>
        </div>
      )}

      {soft && (
        <div className="mt-10 max-w-sm mx-auto text-center">
          <PhotoQualityBadge quality={photo!.quality} />
          <p className="text-sm mt-3 leading-relaxed" style={{ color: "var(--ink-2)" }}>{photo!.warning}</p>
          <div className="mt-6 flex justify-center gap-2">
            <Button variant="primary" onClick={() => analyze(photo!)}>Analyze anyway</Button>
            <Button onClick={() => fileRef.current?.click()}>Try another photo</Button>
          </div>
        </div>
      )}
    </div>
  );
}

function Review({ listing, photo, edits, setEdits, onSave, onDiscard }: {
  listing: Listing; photo: Photo;
  edits: Record<number, string>; setEdits: (e: Record<number, string>) => void;
  onSave: (s: "draft" | "saved") => void; onDiscard: () => void;
}) {
  const [active, setActive] = useState<number | null>(null);
  const missing = listing.values.filter((v) => v.required && !(edits[v.id] ?? "").trim());

  return (
    <div className="pt-6">
      <Section title="The photo"
               aside={<PhotoQualityBadge quality={photo.quality} />}>
        <div className="grid sm:grid-cols-[220px_1fr] gap-6">
          <img src={photoUrl(photo.id)} alt={photo.filename}
               className="rounded-2xl w-full aspect-square object-cover"
               style={{ border: "1px solid var(--border)" }} />
          <div>
            <p className="text-[15px] leading-relaxed">{listing.description_en}</p>
            <p className="text-[15px] leading-relaxed mt-3" dir="auto">{listing.description_hi}</p>
            <div className="flex items-center gap-2.5 mt-4 text-[11px]" style={{ color: "var(--ink-muted)" }}>
              <span>{listing.schema_name}</span><span>·</span>
              <span className="tnum">{listing.tokens} tokens</span>
            </div>
          </div>
        </div>
      </Section>

      <Section title="The listing" aside="Correct anything that is wrong">
        {listing.values.map((v: ListingValue) => {
          const on = active === v.id;
          return (
            <div key={v.id}
                 onMouseEnter={() => setActive(v.id)} onMouseLeave={() => setActive(null)}
                 className="grid grid-cols-[150px_1fr_auto] gap-4 items-center py-3.5 border-b transition-colors"
                 style={{ borderColor: on ? "var(--accent)" : "var(--border)" }}>
              <div>
                <div className="text-xs" style={{ color: "var(--ink-2)" }}>
                  {v.label}{!!v.required && <span style={{ color: "var(--bad)" }}> *</span>}
                </div>
                <div className="mt-0.5">
                  <ConfirmBadge visible={!!v.visible_in_photo} small />
                </div>
              </div>

              {v.kind === "choice" && v.options ? (
                <select value={edits[v.id] ?? ""} className={inputClass} style={inputStyle}
                        onChange={(e) => setEdits({ ...edits, [v.id]: e.target.value })}>
                  <option value="">—</option>
                  {v.options.map((o) => <option key={o} value={o}>{o}</option>)}
                </select>
              ) : v.kind === "bool" ? (
                <select value={edits[v.id] ?? ""} className={inputClass} style={inputStyle}
                        onChange={(e) => setEdits({ ...edits, [v.id]: e.target.value })}>
                  <option value="">—</option><option value="true">Yes</option><option value="false">No</option>
                </select>
              ) : (
                <input value={edits[v.id] ?? ""} className={inputClass} style={inputStyle}
                       placeholder={!v.visible_in_photo && v.value_model ? `Model guessed: ${v.value_model}` : "Not confirmed"}
                       onChange={(e) => setEdits({ ...edits, [v.id]: e.target.value })} />
              )}

              <span className="text-[10px] tnum" style={{ color: "var(--ink-muted)" }}>
                {Math.round(v.confidence * 100)}%
              </span>
            </div>
          );
        })}

        <div className="flex items-center gap-3 mt-9 flex-wrap">
          <Button variant="primary" onClick={() => onSave("saved")} disabled={missing.length > 0}>Save listing</Button>
          <Button onClick={() => onSave("draft")}>Keep as draft</Button>
          <Button variant="ghost" onClick={onDiscard}>Discard</Button>
          {missing.length > 0 && (
            <span className="text-xs" style={{ color: "var(--warn)" }}>
              Still needed: {missing.map((m) => m.label).join(", ")}
            </span>
          )}
        </div>
      </Section>
    </div>
  );
}
