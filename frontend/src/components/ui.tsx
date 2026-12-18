import type { ReactNode } from "react";

/**
 * Deliberately few primitives, and almost no boxes.
 *
 * The sibling projects learned this the hard way: a bordered panel holding a
 * header and a subtitle, containing bordered rows, each holding a bordered
 * control, reads as an admin console no matter what colour it is painted.
 * Here hierarchy comes from space and type weight. Borders are hairlines
 * used to separate, never to enclose. Nothing is a card unless it genuinely
 * needs to be lifted off the page — and here that mostly means the photo.
 */

export function Section({
  title,
  aside,
  children,
}: {
  title?: ReactNode;
  aside?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="mb-12">
      {(title || aside) && (
        <div className="flex items-baseline justify-between gap-4 mb-4">
          {title && (
            <h2 className="text-[13px] font-semibold tracking-wide uppercase"
                style={{ color: "var(--ink-muted)", letterSpacing: ".06em" }}>
              {title}
            </h2>
          )}
          {aside && <div className="text-xs" style={{ color: "var(--ink-muted)" }}>{aside}</div>}
        </div>
      )}
      {children}
    </section>
  );
}

/** The rare case that really is a raised surface. */
export function Panel({ children, className = "" }: { children: ReactNode; className?: string }) {
  return (
    <div className={`rounded-2xl ${className}`} style={{ background: "var(--surface)" }}>
      {children}
    </div>
  );
}

export function Button({
  children,
  onClick,
  variant = "default",
  disabled,
  size = "md",
  type = "button",
  title,
}: {
  children: ReactNode;
  onClick?: (e: React.MouseEvent) => void;
  variant?: "default" | "primary" | "ghost" | "danger";
  disabled?: boolean;
  size?: "sm" | "md";
  type?: "button" | "submit";
  title?: string;
}) {
  const sizing = size === "sm" ? "text-xs px-3 py-1.5" : "text-sm px-4 py-2.5";
  const styles: Record<string, React.CSSProperties> = {
    default: { background: "var(--surface-2)", color: "var(--ink)" },
    primary: { background: "var(--accent)", color: "var(--accent-ink)", fontWeight: 600 },
    ghost: { background: "transparent", color: "var(--ink-muted)" },
    danger: { background: "transparent", color: "var(--bad)" },
  };
  return (
    <button
      type={type}
      title={title}
      onClick={onClick}
      disabled={disabled}
      className={`inline-flex items-center justify-center gap-2 rounded-full font-medium
                  transition-all disabled:opacity-30 disabled:cursor-not-allowed
                  hover:opacity-85 active:scale-[.98] ${sizing}`}
      style={styles[variant]}
    >
      {children}
    </button>
  );
}

/** Always colour *plus* its word — never colour alone. The stored value is
 *  "blurry", but the score also falls in dim light, so the word says what was
 *  measured. */
export function PhotoQualityBadge({ quality }: { quality: string }) {
  const color = quality === "sharp" ? "var(--confirmed)" : "var(--warn)";
  return (
    <span className="inline-flex items-center gap-1.5 text-[11px]"
          style={{ color: "var(--ink-muted)" }}>
      <span aria-hidden className="w-1.5 h-1.5 rounded-full shrink-0" style={{ background: color }} />
      {quality === "sharp" ? "Sharp" : "Low sharpness"}
    </span>
  );
}

/** The core trust signal of this product: did the photo actually show it? */
export function ConfirmBadge({ visible, small }: { visible: boolean; small?: boolean }) {
  return (
    <span className={`inline-flex items-center gap-1 ${small ? "text-[10px]" : "text-[11px]"}`}
          style={{ color: visible ? "var(--confirmed)" : "var(--unconfirmed)" }}>
      {visible ? (
        <svg width={small ? 10 : 12} height={small ? 10 : 12} viewBox="0 0 24 24" fill="none"
             stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
          <path d="M5 13l4 4L19 7" />
        </svg>
      ) : (
        <svg width={small ? 10 : 12} height={small ? 10 : 12} viewBox="0 0 24 24" fill="none"
             stroke="currentColor" strokeWidth="3" strokeLinecap="round" aria-hidden>
          <path d="M6 6l12 12M18 6L6 18" />
        </svg>
      )}
      {visible ? "confirmed" : "not confirmed"}
    </span>
  );
}

export function Empty({ title, body, action }: { title: string; body?: string; action?: ReactNode }) {
  return (
    <div className="text-center py-20 px-6">
      <p className="text-base">{title}</p>
      {body && (
        <p className="text-sm mt-2 max-w-sm mx-auto leading-relaxed" style={{ color: "var(--ink-muted)" }}>
          {body}
        </p>
      )}
      {action && <div className="mt-6 flex justify-center">{action}</div>}
    </div>
  );
}

export function ErrorNote({ children, onDismiss }: { children: ReactNode; onDismiss?: () => void }) {
  return (
    <div role="alert" className="flex items-start justify-between gap-4 py-3 text-sm border-l-2 pl-4"
         style={{ borderColor: "var(--bad)" }}>
      <span className="min-w-0 break-words leading-relaxed">{children}</span>
      {onDismiss && (
        <button onClick={onDismiss} className="shrink-0 text-xs hover:opacity-70"
                style={{ color: "var(--ink-muted)" }}>
          Dismiss
        </button>
      )}
    </div>
  );
}

export function Spinner({ label }: { label?: string }) {
  return (
    <div className="flex items-center gap-3 text-sm" style={{ color: "var(--ink-2)" }}>
      <span className="w-3.5 h-3.5 rounded-full border-2 animate-spin"
            style={{ borderColor: "var(--border-strong)", borderTopColor: "var(--accent)" }} />
      {label}
    </div>
  );
}

/** A label above a control, with no box around either. */
export function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="block">
      <span className="text-[11px] uppercase tracking-wide font-medium"
            style={{ color: "var(--ink-muted)", letterSpacing: ".06em" }}>
        {label}
      </span>
      {hint && (
        <span className="block text-xs mt-1 leading-relaxed" style={{ color: "var(--ink-muted)" }}>
          {hint}
        </span>
      )}
      <div className="mt-2">{children}</div>
    </label>
  );
}

/* Controls sit on a hairline, not in a box. Focus lifts the line to the accent. */
export const inputStyle: React.CSSProperties = {
  background: "transparent",
  borderBottom: "1px solid var(--border-strong)",
  color: "var(--ink)",
};

export const inputClass =
  "w-full px-0 py-2 text-[15px] outline-none transition-colors " +
  "focus:border-b-[var(--accent)] placeholder:opacity-40";
