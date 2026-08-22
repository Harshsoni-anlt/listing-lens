import { useEffect, useState } from "react";
import { api, type Health } from "./api";
import Upload from "./pages/Upload";
import Listings from "./pages/Listings";
import Schemas from "./pages/Schemas";
import Dashboard from "./pages/Dashboard";
import Landing from "./pages/Landing";
import { ErrorNote } from "./components/ui";

type Page = "landing" | "upload" | "listings" | "schemas" | "dashboard";

/**
 * No sidebar. This app does one thing at a time — pick fields, drop a photo,
 * review what came back — so the chrome is a single slim bar and the screen
 * belongs to the photo.
 */
const NAV: { id: Page; label: string }[] = [
  { id: "upload", label: "Upload" },
  { id: "listings", label: "Listings" },
  { id: "schemas", label: "Field sets" },
  { id: "dashboard", label: "Quality" },
];

function useTheme() {
  const [theme, setTheme] = useState<"dark" | "light">(
    () => (localStorage.getItem("theme") as "dark" | "light") ?? "light");
  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem("theme", theme);
  }, [theme]);
  return [theme, setTheme] as const;
}

const fromHash = (): Page => {
  const h = location.hash.replace("#", "") as Page;
  if (h === "landing") return "landing";
  return NAV.some((n) => n.id === h) ? h : "landing";
};

export default function App() {
  const [page, setPage] = useState<Page>(fromHash);
  const [health, setHealth] = useState<Health | null>(null);
  const [theme, setTheme] = useTheme();
  const [tick, setTick] = useState(0);

  useEffect(() => { api.health().then(setHealth).catch(() => setHealth(null)); }, []);
  useEffect(() => { if (fromHash() !== page) location.hash = page; }, [page]);
  useEffect(() => {
    const on = () => setPage(fromHash());
    addEventListener("hashchange", on);
    return () => removeEventListener("hashchange", on);
  }, []);

  if (page === "landing") {
    return (
      <div className="h-full overflow-y-auto">
        <Landing onLaunch={() => setPage("upload")} />
      </div>
    );
  }

  return (
    <div className="h-full overflow-y-auto" style={{ background: "var(--plane)" }}>
      <header
        className="sticky top-0 z-20 border-b backdrop-blur-md"
        style={{ borderColor: "var(--border)", background: "color-mix(in srgb, var(--plane) 86%, transparent)" }}
      >
        <div className="max-w-3xl mx-auto px-5 h-14 flex items-center gap-4">
          <button
            onClick={() => setPage("landing")}
            className="flex items-center gap-2 hover:opacity-75 transition-opacity shrink-0"
            title="Back to the overview"
          >
            {/* The lens mark — an aperture, not a generic camera glyph. */}
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" aria-hidden>
              <circle cx="12" cy="12" r="9" stroke="var(--accent)" strokeWidth="1.6" />
              <path d="M12 3v4.2M12 20.8V17M21 12h-4.2M7.2 12H3M18.4 5.6l-3 3M8.6 15.4l-3 3M18.4 18.4l-3-3M8.6 8.6l-3-3"
                    stroke="var(--accent)" strokeWidth="1.6" strokeLinecap="round" />
            </svg>
            <span className="font-semibold text-sm tracking-tight">Listing Lens</span>
          </button>

          <nav className="flex items-center gap-1 ml-auto">
            {NAV.map((n) => (
              <button
                key={n.id}
                onClick={() => setPage(n.id)}
                aria-current={page === n.id ? "page" : undefined}
                className="text-xs px-3 py-1.5 rounded-lg transition-colors"
                style={{
                  background: page === n.id ? "var(--surface-2)" : "transparent",
                  color: page === n.id ? "var(--ink)" : "var(--ink-muted)",
                  fontWeight: page === n.id ? 600 : 400,
                }}
              >
                {n.label}
              </button>
            ))}
            <button
              onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
              title={`Switch to ${theme === "dark" ? "light" : "dark"} theme`}
              aria-label="Toggle theme"
              className="ml-1 w-7 h-7 rounded-lg grid place-items-center transition-colors"
              style={{ color: "var(--ink-muted)" }}
            >
              <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor" aria-hidden>
                <path d="M12 3a9 9 0 1 0 9 9 7 7 0 0 1-9-9z" />
              </svg>
            </button>
          </nav>
        </div>
      </header>

      <main className="max-w-3xl mx-auto px-5 py-8">
        {health?.status === "needs_key" && (
          <div className="mb-6"><ErrorNote>{health.detail}</ErrorNote></div>
        )}
        <div key={`${page}-${tick}`} className="fade-up">
          {page === "upload" && <Upload onSaved={() => { setTick((t) => t + 1); setPage("listings"); }} />}
          {page === "listings" && <Listings />}
          {page === "schemas" && <Schemas />}
          {page === "dashboard" && <Dashboard goto={setPage} />}
        </div>
      </main>
    </div>
  );
}
