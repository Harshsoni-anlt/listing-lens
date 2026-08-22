const SERIES: { name: string; modality: string; live: boolean }[] = [
  { name: "WarehouseOps AI", modality: "Text · structured data", live: true },
  { name: "Video Incident Intelligence", modality: "Video · vision", live: true },
  { name: "FieldNote", modality: "Audio · speech", live: true },
  { name: "Listing Lens", modality: "Image · text", live: false },
];

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-baseline justify-between gap-4 py-3 border-t"
         style={{ borderColor: "var(--border)" }}>
      <span className="text-sm" style={{ color: "var(--ink-2)" }}>{label}</span>
      <span className="text-sm font-medium text-right">{value}</span>
    </div>
  );
}

export default function Landing({ onLaunch }: { onLaunch: () => void }) {
  return (
    <div style={{ background: "var(--plane)", color: "var(--ink)" }} className="min-h-full">
      <div className="max-w-2xl mx-auto px-6 py-20">
        <div className="flex items-center gap-2 mb-10">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" aria-hidden>
            <circle cx="12" cy="12" r="9" stroke="var(--accent)" strokeWidth="1.6" />
            <path d="M12 3v4.2M12 20.8V17M21 12h-4.2M7.2 12H3M18.4 5.6l-3 3M8.6 15.4l-3 3M18.4 18.4l-3-3M8.6 8.6l-3-3"
                  stroke="var(--accent)" strokeWidth="1.6" strokeLinecap="round" />
          </svg>
          <span className="font-semibold text-sm tracking-tight">Listing Lens</span>
        </div>

        <h1 className="text-3xl font-semibold tracking-tight leading-tight">
          Upload a photo. Get a listing.
        </h1>
        <p className="text-base mt-4 leading-relaxed max-w-lg" style={{ color: "var(--ink-2)" }}>
          A small seller has a product and a phone, not twenty minutes to write a title,
          a category and a Hindi description for every item. You define the listing
          fields — this is the third project in the series running that pattern. Every
          value states plainly whether the photo actually confirms it, instead of a
          confident guess dressed up as a fact.
        </p>

        <div className="mt-9 flex items-center gap-3">
          <button onClick={onLaunch}
                  className="inline-flex items-center gap-2 rounded-full px-5 py-3 text-sm font-semibold transition-transform hover:scale-[1.02] active:scale-[.98]"
                  style={{ background: "var(--accent)", color: "var(--accent-ink)" }}>
            Analyze a photo
          </button>
          <span className="text-xs" style={{ color: "var(--ink-muted)" }}>no card, no server, ₹0</span>
        </div>

        <div className="mt-16">
          <h2 className="text-[13px] font-semibold tracking-wide uppercase mb-1"
              style={{ color: "var(--ink-muted)", letterSpacing: ".06em" }}>
            What's measured, not assumed
          </h2>
          <Row label="Hallucination check" value="Unconfirmed specs flagged, not invented" />
          <Row label="Real degradation risk" value="Blur destroys accuracy · darkness barely matters" />
          <Row label="Local quality gate" value="Laplacian-variance sharpness, before any API call" />
          <Row label="Hindi output" value="Natural marketplace Hindi, not translated English" />
        </div>

        <div className="mt-16">
          <h2 className="text-[13px] font-semibold tracking-wide uppercase mb-1"
              style={{ color: "var(--ink-muted)", letterSpacing: ".06em" }}>
            Explicitly not v1
          </h2>
          <p className="text-sm leading-relaxed mt-3" style={{ color: "var(--ink-2)" }}>
            One photo per listing, not multiple angles. No marketplace-specific templates —
            export is generic, formatting for a specific marketplace is a later problem.
            No price suggestion, no background removal, no multi-item photos.
          </p>
        </div>

        <div className="mt-16">
          <h2 className="text-[13px] font-semibold tracking-wide uppercase mb-3"
              style={{ color: "var(--ink-muted)", letterSpacing: ".06em" }}>
            Series
          </h2>
          <ul className="space-y-2.5">
            {SERIES.map((s) => (
              <li key={s.name} className="flex items-center justify-between gap-4 text-sm">
                <span className="flex items-center gap-2">
                  <span aria-hidden className="w-1.5 h-1.5 rounded-full shrink-0"
                        style={{ background: s.live ? "var(--confirmed)" : "var(--accent)" }} />
                  {s.name}
                </span>
                <span className="text-xs" style={{ color: "var(--ink-muted)" }}>{s.modality}</span>
              </li>
            ))}
          </ul>
          <p className="text-xs mt-4 leading-relaxed" style={{ color: "var(--ink-muted)" }}>
            Each stands alone. No shared runtime, no shared database — the thread across
            them is discipline, not architecture: evidence-cited answers, limitations
            stated in the README, bring your own data.
          </p>
        </div>
      </div>
    </div>
  );
}
