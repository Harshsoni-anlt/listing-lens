import { useCallback, useEffect, useState } from "react";
import { api, photoUrl, type Stats } from "../api";
import { Button, ConfirmBadge, Section as Card, Empty, ErrorNote, Spinner } from "../components/ui";

/** A number and its name. No box — the number's size is the hierarchy. */
function Stat({ label, value, hint, accent }:
  { label: string; value: React.ReactNode; hint?: string; accent?: string }) {
  return (
    <div>
      <div className="text-[10px] uppercase tracking-wide" style={{ color: "var(--ink-muted)", letterSpacing: ".06em" }}>
        {label}
      </div>
      <div className="text-[28px] font-semibold mt-1.5 leading-none tracking-tight"
           style={{ color: accent ?? "var(--ink)" }}>{value}</div>
      {hint && <div className="text-xs mt-2 leading-relaxed" style={{ color: "var(--ink-muted)" }}>{hint}</div>}
    </div>
  );
}

export default function Dashboard({ goto }: { goto: (p: "upload") => void }) {
  const [stats, setStats] = useState<Stats | null>(null);
  const [seeding, setSeeding] = useState(false);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try {
      const [s, h] = await Promise.all([api.stats(), api.health()]);
      setStats(s);
      setSeeding(h.seeding);
    } catch (e) {
      setError((e as Error).message);
    }
  }, []);

  useEffect(() => { load(); }, [load]);
  // On a fresh install the backend fills one listing in the background.
  useEffect(() => {
    if (!seeding) return;
    const t = setInterval(load, 2000);
    return () => clearInterval(t);
  }, [seeding, load]);

  if (error) return <ErrorNote>{error}</ErrorNote>;
  if (!stats) return <Spinner label="Loading…" />;

  if (!stats.listings) {
    return (
      <Card>
        {seeding ? (
          <div className="py-12 text-center">
            <div className="flex justify-center"><Spinner label="Reading a sample photo…" /></div>
            <p className="text-xs mt-3 max-w-md mx-auto leading-relaxed" style={{ color: "var(--ink-muted)" }}>
              Checking sharpness locally, then filling every field and writing the description
              in one pass. A real analysis, not a fixture.
            </p>
          </div>
        ) : (
          <Empty
            title="No listings yet"
            body="Analyze a photo and save it. The dashboard measures how often a human had to correct the machine, and how often the photo simply couldn't confirm a field — those are the numbers worth watching."
            action={<Button variant="primary" onClick={() => goto("upload")}>Analyze a photo</Button>}
          />
        )}
      </Card>
    );
  }

  return (
    <div className="space-y-5">
      <header>
        <h1 className="text-xl font-semibold tracking-tight">Dashboard</h1>
        <p className="text-sm mt-0.5" style={{ color: "var(--ink-muted)" }}>
          {stats.listings} listing{stats.listings === 1 ? "" : "s"} ·{" "}
          {stats.fields_filled} fields filled
        </p>
      </header>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <Stat
          label="Correction rate"
          value={`${stats.correction_rate}%`}
          hint="How often a human changed what the review screen showed"
          accent={stats.correction_rate <= 10 ? "var(--confirmed)" : "var(--warn)"}
        />
        <Stat label="Not confirmed" value={`${stats.not_confirmed_rate}%`}
              hint="Fields the photo didn't prove, flagged rather than guessed" />
        <Stat label="Listings" value={stats.listings} hint="Saved and exportable" />
        <Stat label="Tokens" value={stats.tokens.toLocaleString()}
              hint={`${stats.compute_seconds}s of processing`} />
      </div>

      <Card title="By field set">
        {stats.by_schema.filter((s) => s.listings).length === 0 ? (
          <Empty title="Nothing saved yet" />
        ) : (
          <ul className="space-y-2">
            {stats.by_schema.filter((s) => s.listings).map((s) => {
              const max = Math.max(...stats.by_schema.map((x) => x.listings), 1);
              return (
                <li key={s.name}>
                  <div className="flex justify-between text-xs mb-1">
                    <span>{s.name}</span>
                    <span className="tnum" style={{ color: "var(--ink-muted)" }}>{s.listings}</span>
                  </div>
                  <div className="h-2 rounded-full overflow-hidden" style={{ background: "var(--surface-2)" }}>
                    <div className="h-full rounded-full"
                         style={{ width: `${(s.listings / max) * 100}%`, background: "var(--accent)" }} />
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </Card>

      <Card title="Latest listings">
        <ul>
          {stats.recent.map((r) => (
            <li key={r.id} className="border-t first:border-t-0 px-5 py-3 flex gap-4 items-start"
                style={{ borderColor: "var(--border)" }}>
              <img src={photoUrl(r.photo_id)} alt={r.filename}
                   className="w-11 h-11 rounded-lg object-cover shrink-0"
                   style={{ border: "1px solid var(--border)" }} />
              <div className="min-w-0">
                <div className="flex items-center gap-2 flex-wrap">
                  <span className="text-xs font-medium">{r.schema_name}</span>
                </div>
                <div className="flex flex-wrap gap-x-4 gap-y-1 mt-1.5">
                  {r.values.slice(0, 5).map((v) => (
                    <span key={v.key} className="text-xs flex items-center gap-1">
                      <span style={{ color: "var(--ink-muted)" }}>{v.label}: </span>
                      {v.value || <ConfirmBadge visible={false} small />}
                    </span>
                  ))}
                </div>
              </div>
            </li>
          ))}
        </ul>
      </Card>
    </div>
  );
}
