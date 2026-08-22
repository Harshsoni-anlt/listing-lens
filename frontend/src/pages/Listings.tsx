import { useCallback, useEffect, useState } from "react";
import { api, photoUrl, type ListingSummary } from "../api";
import { Button, ConfirmBadge, Section as Card, Empty, ErrorNote, Spinner } from "../components/ui";

export default function Listings() {
  const [rows, setRows] = useState<ListingSummary[] | null>(null);
  const [error, setError] = useState("");
  const [note, setNote] = useState("");

  const refresh = useCallback(async () => {
    try { setRows(await api.listings()); } catch (e) { setError((e as Error).message); }
  }, []);

  useEffect(() => { refresh(); }, [refresh]);

  const send = async () => {
    setError(""); setNote("");
    try {
      const r = await api.send();
      setNote(`Sent ${r.sent} listing${r.sent === 1 ? "" : "s"} to the webhook.`);
      await refresh();
    } catch (e) { setError((e as Error).message); }
  };

  const remove = async (id: number) => {
    if (!confirm("Delete this listing?")) return;
    try { await api.deleteListing(id); await refresh(); }
    catch (e) { setError((e as Error).message); }
  };

  if (rows === null) return <Spinner label="Loading listings…" />;

  // Columns come from whatever fields these listings actually carry.
  const cols: { key: string; label: string }[] = [];
  for (const r of rows)
    for (const v of r.values)
      if (!cols.some((c) => c.key === v.key)) cols.push({ key: v.key, label: v.label });

  return (
    <div className="space-y-5">
      <header className="flex items-end justify-between gap-4 flex-wrap">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Listings</h1>
          <p className="text-sm mt-0.5" style={{ color: "var(--ink-muted)" }}>
            Everything saved. Export it, or push it wherever it needs to go.
          </p>
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          <a href="/api/listings/export.csv" download>
            <Button size="sm">Export CSV</Button>
          </a>
          <a href="/api/listings/export.json" download>
            <Button size="sm">Export JSON</Button>
          </a>
          <Button size="sm" variant="primary" onClick={send} title="POST these to the configured endpoint">
            Send to webhook
          </Button>
        </div>
      </header>

      {error && <ErrorNote onDismiss={() => setError("")}>{error}</ErrorNote>}
      {note && (
        <div className="rounded-lg border px-3.5 py-2.5 text-sm"
             style={{ borderColor: "var(--confirmed)", background: "var(--surface-2)" }}>{note}</div>
      )}

      {rows.length === 0 ? (
        <Card>
          <Empty title="Nothing saved yet" body="Analyze a photo and save it, and it will show up here." />
        </Card>
      ) : (
        <Card>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left" style={{ color: "var(--ink-muted)" }}>
                  <th className="font-medium text-xs px-5 py-2.5">Photo</th>
                  <th className="font-medium text-xs px-3 py-2.5">Field set</th>
                  {cols.map((c) => (
                    <th key={c.key} className="font-medium text-xs px-3 py-2.5 whitespace-nowrap">{c.label}</th>
                  ))}
                  <th className="font-medium text-xs px-3 py-2.5" />
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.id} className="border-t align-top" style={{ borderColor: "var(--border)" }}>
                    <td className="px-5 py-3">
                      <img src={photoUrl(r.photo_id)} alt={r.filename}
                           className="w-11 h-11 rounded-lg object-cover"
                           style={{ border: "1px solid var(--border)" }} />
                    </td>
                    <td className="px-3 py-3 whitespace-nowrap text-xs">{r.schema_name}</td>
                    {cols.map((c) => {
                      const v = r.values.find((x) => x.key === c.key);
                      return (
                        <td key={c.key} className="px-3 py-3">
                          {v?.value ? (
                            <>
                              {v.value}
                              {!!v.corrected && (
                                <span className="block text-[10px] mt-0.5" style={{ color: "var(--warn)" }}>
                                  corrected
                                </span>
                              )}
                            </>
                          ) : (
                            <ConfirmBadge visible={false} small />
                          )}
                        </td>
                      );
                    })}
                    <td className="px-3 py-3 text-right">
                      <Button size="sm" variant="ghost" onClick={() => remove(r.id)}>Delete</Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </div>
  );
}
