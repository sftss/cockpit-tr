import { useState, type ReactNode } from "react";
import type { Attention, Report } from "../api";
import { clock, date } from "../format";

export type NavItem = { id: string; label: string; badge?: keyof Attention["badges"] };
export type NavGroup = { label: string; items: NavItem[] };

/** The Graphite frame: a sidebar with the app's state and the grouped navigation. */
export function Shell({
  groups,
  active,
  report,
  attention,
  synced,
  children,
}: {
  groups: NavGroup[];
  active: string;
  report: Report | null;
  attention: Attention | null;
  synced: string | null;
  children: ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const quotes = (report?.positions ?? []).map((p) => p.quote).filter((q) => q != null);
  const live = quotes.filter((q) => q.delay_minutes === 0).length;
  const latest = quotes.map((q) => q.fetched_at).sort().at(-1);

  const sidebar = (
    <div className="flex h-full flex-col gap-6 px-4 py-5">
      <div className="flex items-center gap-3 px-2">
        <span
          aria-hidden="true"
          className="grid h-8 w-8 place-items-center rounded-lg bg-accent-soft text-xs font-bold text-accent"
        >
          TR
        </span>
        <span>
          <span className="block text-[15px] font-semibold">Cockpit TR</span>
          <span className="block text-xs text-muted">local · 127.0.0.1</span>
        </span>
      </div>

      <nav aria-label="Pages" className="flex flex-1 flex-col gap-5 overflow-y-auto">
        {groups.map((group) => (
          <div key={group.label || "principal"}>
            {group.label && (
              <p className="mb-1.5 px-2 text-[11px] font-semibold tracking-wide text-muted uppercase">
                {group.label}
              </p>
            )}
            <ul className="space-y-0.5">
              {group.items.map((item) => {
                const current = item.id === active;
                const count = item.badge ? attention?.badges[item.badge] ?? 0 : 0;
                return (
                  <li key={item.id}>
                    <a
                      href={`#/${item.id}`}
                      onClick={() => setOpen(false)}
                      aria-current={current ? "page" : undefined}
                      className={`flex items-center gap-2.5 rounded-lg px-2 py-1.5 text-[13px] ${
                        current ? "bg-surface font-semibold text-ink" : "text-muted hover:bg-surface hover:text-ink"
                      }`}
                    >
                      <span
                        aria-hidden="true"
                        className={`h-1.5 w-1.5 rounded-full ${current ? "bg-accent" : "bg-transparent"}`}
                      />
                      <span className="flex-1">{item.label}</span>
                      {count > 0 && (
                        <span className="num min-w-5 rounded-full bg-alert-soft px-1.5 text-center text-[11px] font-semibold text-alert">
                          {count}
                          <span className="sr-only"> à traiter</span>
                        </span>
                      )}
                    </a>
                  </li>
                );
              })}
            </ul>
          </div>
        ))}
      </nav>

      <div className="space-y-1 rounded-lg border border-line-soft bg-surface/60 px-3 py-2.5 text-xs text-muted">
        <p>
          <span aria-hidden="true" className={`mr-1.5 inline-block h-1.5 w-1.5 rounded-full ${latest ? "bg-accent" : "bg-faint"}`} />
          {latest ? `Cours à ${clock(latest)}` : "Pas encore de cours"}
        </p>
        {quotes.length > 0 && (
          <p>
            {live} en temps réel · {quotes.length - live} en différé
          </p>
        )}
        <p>{synced ? `Trade Republic synchronisé le ${date(synced)}` : "Trade Republic non synchronisé"}</p>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen lg:flex">
      <aside className="sticky top-0 hidden h-screen w-[236px] flex-none border-r border-line-soft bg-sidebar lg:block">
        {sidebar}
      </aside>

      <div className="flex items-center justify-between border-b border-line-soft bg-sidebar px-4 py-3 lg:hidden">
        <span className="text-[15px] font-semibold">Cockpit TR</span>
        <button
          type="button"
          onClick={() => setOpen(!open)}
          aria-expanded={open}
          className="rounded-lg border border-line px-3 py-1.5 text-[13px]"
        >
          Menu
        </button>
      </div>
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <button type="button" aria-label="Fermer le menu" className="absolute inset-0 bg-black/60" onClick={() => setOpen(false)} />
          <aside className="absolute inset-y-0 left-0 w-[260px] border-r border-line-soft bg-sidebar">{sidebar}</aside>
        </div>
      )}

      <main className="min-w-0 flex-1 px-5 pt-7 pb-20 sm:px-8">
        <div className="mx-auto max-w-[1180px]">{children}</div>
      </main>
    </div>
  );
}
