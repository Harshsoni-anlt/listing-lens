import { useCallback, useEffect, useState } from "react";
import { api, KIND_LABEL, type Kind, type Schema, type SchemaField } from "../api";
import {
  Button,
  Section as Card,
  Empty,
  ErrorNote,
  Field,
  inputClass,
  inputStyle,
  Spinner,
} from "../components/ui";

type Draft = {
  id?: number;
  name: string;
  description: string;
  fields: Partial<SchemaField>[];
};

const blank = (): Draft => ({
  name: "",
  description: "",
  fields: [{ key: "", label: "", kind: "text", required: 0 }],
});

/** Machine key from a label, so nobody has to think about export column names. */
const keyFrom = (label: string) =>
  label.toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "").slice(0, 40) || "field";

export default function Schemas() {
  const [schemas, setSchemas] = useState<Schema[] | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [error, setError] = useState("");

  const refresh = useCallback(async () => {
    try {
      const list = await api.schemas();
      setSchemas(await Promise.all(list.map((s) => api.schema(s.id))));
    } catch (e) {
      setError((e as Error).message);
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const save = async () => {
    if (!draft) return;
    if (!draft.name.trim()) return setError("Give the field set a name.");
    const fields = draft.fields
      .filter((f) => (f.label ?? "").trim())
      .map((f) => ({
        key: (f.key ?? "").trim() || keyFrom(f.label ?? ""),
        label: (f.label ?? "").trim(),
        kind: (f.kind ?? "text") as Kind,
        options: f.kind === "choice" ? (f.options ?? []) : null,
        hint: f.hint || null,
        required: !!f.required,
      }));
    if (!fields.length) return setError("A field set needs at least one field.");

    const keys = fields.map((f) => f.key);
    if (new Set(keys).size !== keys.length)
      return setError("Two fields have the same key. Rename one.");

    try {
      const body = { name: draft.name, description: draft.description, fields };
      if (draft.id) await api.updateSchema(draft.id, body as never);
      else await api.createSchema(body as never);
      setDraft(null);
      setError("");
      await refresh();
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const remove = async (s: Schema) => {
    if (!confirm(`Delete "${s.name}"? Listings already saved keep their own copy of the fields.`)) return;
    try {
      await api.deleteSchema(s.id);
      await refresh();
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const edit = (s: Schema) =>
    setDraft({
      id: s.id,
      name: s.name,
      description: s.description ?? "",
      fields: s.fields.map((x) => ({ ...x })),
    });

  const setField = (i: number, patch: Partial<SchemaField>) => {
    if (!draft) return;
    const fields = draft.fields.map((f, n) => (n === i ? { ...f, ...patch } : f));
    setDraft({ ...draft, fields });
  };

  if (schemas === null) return <Spinner label="Loading field sets…" />;

  return (
    <div className="space-y-5">
      <header className="flex items-end justify-between gap-4 flex-wrap">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Field sets</h1>
          <p className="text-sm mt-0.5 max-w-2xl" style={{ color: "var(--ink-muted)" }}>
            The listing fields you want filled. This is the part you build — bottles today,
            backpacks tomorrow. No retraining, no labelled data.
          </p>
        </div>
        <Button variant="primary" onClick={() => setDraft(blank())}>
          New field set
        </Button>
      </header>

      {error && <ErrorNote onDismiss={() => setError("")}>{error}</ErrorNote>}

      {draft && (
        <Card title={draft.id ? "Edit field set" : "New field set"}>
          <div className="grid md:grid-cols-2 gap-4">
            <Field label="Name">
              <input
                value={draft.name}
                onChange={(e) => setDraft({ ...draft, name: e.target.value })}
                className={inputClass}
                style={inputStyle}
                placeholder="Water bottle / container"
              />
            </Field>
            <Field label="Description" hint="Only for you — it is not sent to the model">
              <input
                value={draft.description}
                onChange={(e) => setDraft({ ...draft, description: e.target.value })}
                className={inputClass}
                style={inputStyle}
                placeholder="Bottles, flasks, tiffins"
              />
            </Field>
          </div>

          <div className="mt-5">
            <div className="flex items-center justify-between mb-2">
              <span className="text-xs font-medium">Fields</span>
              <Button
                size="sm"
                onClick={() =>
                  setDraft({ ...draft, fields: [...draft.fields, { key: "", label: "", kind: "text", required: 0 }] })
                }
              >
                Add field
              </Button>
            </div>

            <div className="space-y-2">
              {draft.fields.map((f, i) => (
                <div
                  key={i}
                  className="grid sm:grid-cols-[1fr_150px_auto_auto] gap-2 items-start rounded-lg px-3 py-2.5"
                  style={{ background: "var(--surface-2)" }}
                >
                  <div className="space-y-2">
                    <input
                      value={f.label ?? ""}
                      onChange={(e) => setField(i, { label: e.target.value, key: keyFrom(e.target.value) })}
                      className={inputClass}
                      style={inputStyle}
                      placeholder="Material"
                    />
                    <input
                      value={f.hint ?? ""}
                      onChange={(e) => setField(i, { hint: e.target.value })}
                      style={inputStyle}
                      placeholder="Optional hint for the model, e.g. only if printed on a label"
                    />
                    {f.kind === "choice" && (
                      <input
                        value={(f.options ?? []).join(", ")}
                        onChange={(e) =>
                          setField(i, {
                            options: e.target.value.split(",").map((s) => s.trim()).filter(Boolean),
                          })
                        }
                        style={inputStyle}
                        placeholder="new, used, refurbished"
                      />
                    )}
                  </div>

                  <select
                    value={f.kind ?? "text"}
                    onChange={(e) => setField(i, { kind: e.target.value as Kind })}
                    className={inputClass}
                    style={inputStyle}
                  >
                    {(Object.keys(KIND_LABEL) as Kind[]).map((k) => (
                      <option key={k} value={k}>
                        {KIND_LABEL[k]}
                      </option>
                    ))}
                  </select>

                  <label className="flex items-center gap-1.5 text-xs mt-2 whitespace-nowrap">
                    <input
                      type="checkbox"
                      checked={!!f.required}
                      onChange={(e) => setField(i, { required: e.target.checked ? 1 : 0 })}
                    />
                    Required
                  </label>

                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() => setDraft({ ...draft, fields: draft.fields.filter((_, n) => n !== i) })}
                  >
                    Remove
                  </Button>
                </div>
              ))}
            </div>
          </div>

          <div className="flex gap-2 mt-5">
            <Button variant="primary" onClick={save}>
              {draft.id ? "Save changes" : "Create field set"}
            </Button>
            <Button onClick={() => { setDraft(null); setError(""); }}>Cancel</Button>
          </div>
        </Card>
      )}

      {schemas.length === 0 ? (
        <Card>
          <Empty title="No field sets yet" body="Create one to start listing photos." />
        </Card>
      ) : (
        <div className="grid md:grid-cols-2 gap-4">
          {schemas.map((s) => (
            <Card
              key={s.id}
              title={s.name}
              aside={
                <div className="flex gap-1">
                  <Button size="sm" variant="ghost" onClick={() => edit(s)}>
                    Edit
                  </Button>
                  <Button size="sm" variant="ghost" onClick={() => remove(s)}>
                    Delete
                  </Button>
                </div>
              }
            >
              {s.description && (
                <p className="text-xs mb-3 leading-relaxed" style={{ color: "var(--ink-muted)" }}>
                  {s.description}
                </p>
              )}
              <ul className="space-y-1.5">
                {s.fields.map((x) => (
                  <li key={x.id} className="flex items-center gap-2 text-xs">
                    <span
                      className="px-1.5 py-0.5 rounded shrink-0"
                      style={{ background: "var(--surface-2)", color: "var(--ink-2)" }}
                    >
                      {KIND_LABEL[x.kind]}
                    </span>
                    <span className="flex-1">{x.label}</span>
                    {!!x.required && (
                      <span className="text-[11px]" style={{ color: "var(--bad)" }}>
                        required
                      </span>
                    )}
                  </li>
                ))}
              </ul>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
