// Typed client for the FastAPI backend. Vite proxies /api in dev.

export type Kind = "text" | "number" | "choice" | "bool";

export type SchemaField = {
  id: number;
  key: string;
  label: string;
  kind: Kind;
  options: string[] | null;
  hint: string | null;
  required: number;
  position: number;
};

export type Schema = {
  id: number;
  name: string;
  description: string | null;
  builtin: number;
  fields: SchemaField[];
  field_count?: number;
};

export type Photo = {
  id: number;
  filename: string;
  mime_type: string;
  width: number;
  height: number;
  sharpness: number;
  quality: "sharp" | "blurry";
  warning: string;
};

export type ListingValue = {
  id: number;
  listing_id: number;
  key: string;
  label: string;
  kind: Kind;
  options: string[] | null;
  required: number;
  value: string;
  visible_in_photo: number;
  confidence: number;
  value_model: string;
  corrected: number;
};

export type Listing = {
  id: number;
  photo_id: number;
  filename: string;
  photo_quality: string;
  sharpness: number;
  schema_name: string;
  description_en: string;
  description_hi: string;
  status: "draft" | "saved";
  tokens: number;
  seconds_taken: number;
  error: string | null;
  exported_at: string | null;
  created_at: string;
  values: ListingValue[];
};

export type ListingSummary = {
  id: number;
  schema_name: string;
  status: string;
  description_en: string;
  created_at: string;
  exported_at: string | null;
  photo_id: number;
  filename: string;
  photo_quality: string;
  values: { key: string; label: string; value: string; visible_in_photo: number; corrected: number }[];
};

export type Stats = {
  listings: number;
  tokens: number;
  compute_seconds: number;
  fields_filled: number;
  correction_rate: number;
  not_confirmed_rate: number;
  by_schema: { name: string; listings: number }[];
  recent: ListingSummary[];
};

export type Health = {
  status: "ok" | "needs_key";
  detail: string;
  provider: string;
  model: string;
  max_upload_mb: number;
  blur_min_sharpness: number;
  webhook_configured: boolean;
  seeding: boolean;
  has_sample: boolean;
};

export type FieldDraft = {
  key: string;
  label: string;
  kind: Kind;
  options: string[] | null;
  hint: string | null;
  required: boolean;
};

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`/api${path}`, {
    headers: init?.body instanceof FormData ? undefined : { "Content-Type": "application/json" },
    ...init,
  });
  if (!res.ok) {
    // FastAPI puts the human-readable reason in `detail`. These are things a
    // person can act on — "photo is larger than 15 MB", "still needed: Title" — so show them
    // rather than a status code.
    let detail = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") detail = body.detail;
      else if (Array.isArray(body.detail)) detail = body.detail.map((d: any) => d.msg).join("; ");
    } catch {
      /* non-JSON body */
    }
    throw new Error(detail);
  }
  return res.json();
}

export const api = {
  health: () => req<Health>("/health"),
  stats: () => req<Stats>("/stats"),

  schemas: () => req<Schema[]>("/schemas"),
  schema: (id: number) => req<Schema>(`/schemas/${id}`),
  createSchema: (s: { name: string; description?: string | null; fields: FieldDraft[] }) =>
    req<Schema>("/schemas", { method: "POST", body: JSON.stringify(s) }),
  updateSchema: (id: number, s: { name: string; description?: string | null; fields: FieldDraft[] }) =>
    req<Schema>(`/schemas/${id}`, { method: "PUT", body: JSON.stringify(s) }),
  deleteSchema: (id: number) => req<{ deleted: number }>(`/schemas/${id}`, { method: "DELETE" }),

  upload: (file: Blob, name: string) => {
    const fd = new FormData();
    fd.append("file", file, name);
    return req<Photo>("/photos", { method: "POST", body: fd });
  },
  deletePhoto: (id: number) => req<{ deleted: number }>(`/photos/${id}`, { method: "DELETE" }),
  analyze: (photo_id: number, schema_name: string, fields: FieldDraft[]) =>
    req<Listing>("/analyze", { method: "POST", body: JSON.stringify({ photo_id, schema_name, fields }) }),

  listing: (id: number) => req<Listing>(`/listings/${id}`),
  saveListing: (id: number, values: { value_id: number; value: string }[], status: "draft" | "saved") =>
    req<Listing>(`/listings/${id}`, { method: "PUT", body: JSON.stringify({ values, status }) }),
  deleteListing: (id: number) => req<{ deleted: number }>(`/listings/${id}`, { method: "DELETE" }),
  listings: (status?: string) =>
    req<ListingSummary[]>(`/listings${status ? `?status=${status}` : "?status=saved"}`),
  send: () => req<{ sent: number }>("/listings/send", { method: "POST" }),
};

export const photoUrl = (photoId: number) => `/api/photos/${photoId}/image`;

export const KIND_LABEL: Record<Kind, string> = {
  text: "Text",
  number: "Number",
  choice: "One of a list",
  bool: "Yes / no",
};
