import type { ReactNode } from "react";
import { DASH } from "../format";

/** The page header: a title and one line of context. */
export function PageTitle({ children, lead }: { children: ReactNode; lead?: ReactNode }) {
  return (
    <header className="mb-7">
      <h1 className="font-display text-[26px] leading-tight">{children}</h1>
      {lead && <p className="mt-1.5 max-w-[80ch] text-[13px] text-muted">{lead}</p>}
    </header>
  );
}

/** A Graphite card: surface, hairline border, rounded corners. */
export function Card({ children, className = "" }: { children: ReactNode; className?: string }) {
  return (
    <div className={`rounded-xl border border-line bg-surface p-5 ${className}`}>{children}</div>
  );
}

export function Section({ title, note, children }: { title: string; note?: ReactNode; children: ReactNode }) {
  return (
    <section className="mb-6 rounded-xl border border-line bg-surface p-5">
      <h2 className="text-[15px] font-semibold">{title}</h2>
      {note && <p className="mt-1 max-w-[80ch] text-[13px] text-muted">{note}</p>}
      <div className="mt-4">{children}</div>
    </section>
  );
}

/** Tables scroll sideways on a narrow screen instead of squeezing the figures. */
export function TableWrap({ children }: { children: ReactNode }) {
  return <div className="overflow-x-auto">{children}</div>;
}

/** A result: mint when money was made, coral when it was lost. */
export function Result({ value, children }: { value: number | null; children: ReactNode }) {
  if (value == null) return <span className="text-muted">{DASH}</span>;
  const tone = value < 0 ? "text-loss" : value > 0 ? "text-gain" : "";
  return <span className={`num ${tone}`}>{children}</span>;
}

export function Button({
  children,
  onClick,
  disabled,
}: {
  children: ReactNode;
  onClick: () => void;
  disabled?: boolean;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      className="rounded-lg bg-accent px-4 py-2 text-[13px] font-semibold text-paper hover:opacity-90 disabled:opacity-50"
    >
      {children}
    </button>
  );
}

export function Notice({ tone = "info", children }: { tone?: "info" | "error"; children: ReactNode }) {
  const style =
    tone === "error"
      ? "border-loss/40 bg-loss-soft text-loss"
      : "border-line bg-surface-2 text-ink";
  return <div className={`rounded-lg border px-4 py-3 text-[13px] ${style}`}>{children}</div>;
}

/** A secondary action: outlined, never competing with the main button of a section. */
export function Quiet({
  children,
  onClick,
  disabled,
}: {
  children: ReactNode;
  onClick: () => void;
  disabled?: boolean;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      className="rounded-lg border border-line bg-surface-2 px-3 py-1.5 text-[13px] text-ink hover:border-accent hover:text-accent disabled:opacity-50"
    >
      {children}
    </button>
  );
}

/** A status pill: neutral, good (mint), watch (amber), loss (coral) or other (violet). */
export function Pill({
  tone = "neutral",
  children,
}: {
  tone?: "neutral" | "good" | "watch" | "loss" | "other";
  children: ReactNode;
}) {
  const style = {
    neutral: "border-line bg-surface-2 text-muted",
    good: "border-accent/30 bg-accent-soft text-accent",
    watch: "border-alert/30 bg-alert-soft text-alert",
    loss: "border-loss/30 bg-loss-soft text-loss",
    other: "border-violet/30 bg-violet-soft text-violet",
  }[tone];
  return (
    <span className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs whitespace-nowrap ${style}`}>
      {children}
    </span>
  );
}

export const inputClass =
  "rounded-lg border border-line bg-surface-2 px-2.5 py-1.5 text-ink placeholder:text-faint focus:border-accent focus:outline-none";

/** A labelled field: the label is always visible, never a placeholder. */
export function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="block text-[13px]">
      <span className="text-muted">{label}</span>
      <span className="mt-1 block">{children}</span>
      {hint && <span className="mt-1 block text-xs text-muted">{hint}</span>}
    </label>
  );
}
