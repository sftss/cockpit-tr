import { useEffect, useState } from "react";
import { api, type ChartData, type Report, type SecurityData, type SecurityStats } from "../api";
import { PriceChart } from "../components/PriceChart";
import { Notice, PageTitle, Pill, Quiet, Result, Section, TableWrap } from "../components/ui";
import {
  accountName,
  amount,
  clock,
  compact,
  date,
  delayLabel,
  euro,
  plural,
  quantity,
  signedEuro,
  signedPercent,
} from "../format";
import { usePreference } from "../preferences";

const RANGES = [
  ["1j", "Jour"],
  ["5j", "5 jours"],
  ["1m", "1 mois"],
  ["6m", "6 mois"],
  ["1a", "1 an"],
  ["5a", "5 ans"],
  ["max", "Tout"],
] as const;

const SHORT_LIST = 10; // trades shown before asking for the whole list

const toggle = (on: boolean) =>
  `rounded-full border px-3 py-1 text-[13px] ${
    on ? "border-accent/40 bg-accent-soft text-accent" : "border-line text-muted hover:text-ink"
  }`;

export function Security({ isin, report }: { isin: string; report: Report }) {
  const [stored, setRange] = usePreference<string>("titre.periode", "1a");
  const range = RANGES.some(([id]) => id === stored) ? stored : "1a";
  const [inEuros, setInEuros] = usePreference<boolean>("titre.euros", true);
  const [candles, setCandles] = usePreference<boolean>("titre.chandeliers", true);
  const [showTrades, setShowTrades] = usePreference<boolean>("titre.ordres", true);
  const [chart, setChart] = useState<ChartData | null>(null);
  const [security, setSecurity] = useState<SecurityData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [ticketError, setTicketError] = useState<string | null>(null);
  const [unknown, setUnknown] = useState(false);
  const [allTrades, setAllTrades] = useState(false);
  const positions = report.positions.filter((p) => p.isin === isin);
  const first = positions[0];
  const quote = first?.quote ?? null;

  useEffect(() => {
    let alive = true;
    const load = () =>
      api
        .chart(isin, range, inEuros)
        .then((data) => {
          if (!alive) return;
          setChart(data);
          setError(null);
        })
        .catch((e: Error) => alive && setError(e.message));
    load();
    // The day's chart follows the market while the page is in front.
    const timer =
      range === "1j"
        ? window.setInterval(() => document.visibilityState === "visible" && load(), 60_000)
        : undefined;
    return () => {
      alive = false;
      window.clearInterval(timer);
    };
  }, [isin, range, inEuros]);

  useEffect(() => {
    let alive = true;
    api
      .security(isin, inEuros)
      .then((data) => alive && setSecurity(data))
      .catch(() => alive && setUnknown(true));
    return () => {
      alive = false;
    };
  }, [isin, inEuros, report.last_import]);

  /** A draft ticket on this title; the page of tickets takes over from there. */
  const prepare = async (side: "BUY" | "SELL") => {
    try {
      await api.createTicket({ isin, side, ...(first ? { account: first.account } : {}) });
      window.location.hash = "#/tickets";
    } catch (e) {
      setTicketError((e as Error).message);
    }
  };

  if (unknown) {
    return (
      <PageTitle lead="Aucun titre de ce code n'a été acheté ou vendu dans les transactions importées.">
        Titre introuvable
      </PageTitle>
    );
  }

  const name = security?.name ?? first?.name ?? isin;
  const currency = chart?.currency ?? quote?.currency ?? "EUR";
  const foreign = chart != null && chart.native_currency !== "EUR";
  const averageCost = positions.length === 1 ? first.average_cost : null;
  const stats = security?.stats ?? null;
  const trades = security?.trades ?? [];
  const drawn = chart != null && chart.points.length > 1;
  const buys = trades.filter((t) => t.side === "achat");
  const sells = trades.filter((t) => t.side === "vente");
  const sum = (list: typeof trades) => list.reduce((total, t) => total + t.amount, 0);

  return (
    <>
      <a href="#/portefeuille" className="mb-4 inline-block text-[13px] text-muted hover:text-ink">
        ‹ Portefeuille
      </a>

      <header className="mb-6 flex flex-wrap items-start gap-x-8 gap-y-4">
        <div className="flex min-w-0 flex-1 items-center gap-4">
          <span
            aria-hidden="true"
            className="grid h-12 w-12 flex-none place-items-center rounded-xl bg-violet-soft text-[15px] font-bold text-violet"
          >
            {name.replace(/[^A-Za-zÀ-ÿ0-9]/g, "").slice(0, 2).toUpperCase()}
          </span>
          <div className="min-w-0">
            <h1 className="font-display truncate text-[26px] leading-tight">{name}</h1>
            <p className="mt-1 text-[13px] text-muted">
              {[chart?.symbol, isin, chart?.exchange, chart && delayLabel(chart.delay_minutes)]
                .filter(Boolean)
                .join(" · ")}
              {security && !security.held && " · ligne soldée"}
            </p>
          </div>
        </div>
        <div className="text-right">
          {quote ? (
            <>
              <p className="num font-display text-[32px] leading-tight">{amount(quote.price, quote.currency)}</p>
              <p className="mt-1 text-[13px]">
                <Result value={quote.change}>{signedPercent(quote.change)}</Result>
                <span className="text-muted"> aujourd'hui · cours de {clock(quote.market_time)}</span>
                {quote.currency !== "EUR" && <span className="text-muted"> · soit {euro(quote.price_eur)}</span>}
              </p>
            </>
          ) : (
            stats && (
              <>
                <p className="num font-display text-[32px] leading-tight">{amount(stats.price, stats.currency)}</p>
                <p className="mt-1 text-[13px] text-muted">dernier cours, le {date(stats.as_of)}</p>
              </>
            )
          )}
        </div>
      </header>

      <div className="mb-6 flex flex-wrap items-center gap-2">
        <Quiet onClick={() => prepare("BUY")}>Préparer un achat</Quiet>
        {first && <Quiet onClick={() => prepare("SELL")}>Préparer une vente</Quiet>}
        <a href="#/donnees" className="rounded-lg border border-line bg-surface-2 px-3 py-1.5 text-[13px] text-ink hover:border-accent hover:text-accent">
          Saisir un cours
        </a>
        {ticketError && <span className="w-full text-[13px] text-alert">{ticketError}</span>}
      </div>

      <div className="grid gap-6 xl:grid-cols-[minmax(0,2fr)_minmax(300px,1fr)]">
        <section className="min-w-0 rounded-xl border border-line bg-surface p-5">
          <div className="mb-4 flex flex-wrap items-center gap-x-4 gap-y-2">
            <div className="flex flex-wrap gap-1" role="group" aria-label="Période du graphique">
              {RANGES.map(([id, label]) => (
                <button
                  key={id}
                  type="button"
                  aria-pressed={range === id}
                  onClick={() => setRange(id)}
                  className={toggle(range === id)}
                >
                  {label}
                </button>
              ))}
            </div>
            <div className="flex gap-1" role="group" aria-label="Forme du graphique">
              <button type="button" aria-pressed={candles} onClick={() => setCandles(true)} className={toggle(candles)}>
                Chandeliers
              </button>
              <button type="button" aria-pressed={!candles} onClick={() => setCandles(false)} className={toggle(!candles)}>
                Courbe
              </button>
            </div>
            {foreign && (
              <div className="flex gap-1" role="group" aria-label="Devise du graphique">
                <button type="button" aria-pressed={inEuros} onClick={() => setInEuros(true)} className={toggle(inEuros)}>
                  En euros
                </button>
                <button type="button" aria-pressed={!inEuros} onClick={() => setInEuros(false)} className={toggle(!inEuros)}>
                  En {chart.native_currency}
                </button>
              </div>
            )}
            {trades.length > 0 && (
              <label className="flex items-center gap-2 text-[13px] text-muted">
                <input
                  type="checkbox"
                  checked={showTrades}
                  onChange={(e) => setShowTrades(e.target.checked)}
                  className="accent-[var(--accent)]"
                />
                Mes achats et ventes
              </label>
            )}
          </div>

          {error ? (
            <Notice tone="error">
              Graphique indisponible : {error}. Le symbole de cotation se corrige dans la page{" "}
              <a className="underline" href="#/donnees">
                Données
              </a>
              .
            </Notice>
          ) : drawn ? (
            <>
              <PriceChart
                label={`Cours de ${name}`}
                chart={chart}
                candles={candles}
                showTrades={showTrades}
                format={(v) => amount(v, currency)}
                reference={
                  currency === "EUR" && averageCost != null && !chart.intraday
                    ? { value: averageCost, label: "coût moyen" }
                    : undefined
                }
              />
              <p className="mt-3 max-w-[80ch] text-xs text-muted">
                {showTrades &&
                  chart.trades.length > 0 &&
                  "A : achat, V : vente, sur le jour de l'ordre et non à son prix. "}
                {foreign &&
                  inEuros &&
                  `Cours convertis au taux de change de chaque jour : une reconstitution, ce titre est coté en ${chart.native_currency}. `}
                {chart.averages.length === 0 &&
                  !chart.intraday &&
                  "Pas de moyenne mobile sur cette période. "}
                {chart.intraday && "Les moyennes mobiles s'affichent à partir d'un mois. "}
              </p>
            </>
          ) : chart ? (
            <Notice>Pas de cotation sur cette période (marché fermé, ou titre trop récent).</Notice>
          ) : (
            <div style={{ height: 340 }} className="text-[13px] text-muted">
              Chargement du graphique…
            </div>
          )}
        </section>

        <div className="flex min-w-0 flex-col gap-6">
          {positions.map((p) => (
            <section key={p.account} className="rounded-xl border border-line bg-surface p-5">
              <h2 className="text-[15px] font-semibold">Ma ligne · {accountName(p.account)}</h2>
              <dl className="mt-4 grid grid-cols-[1fr_auto] gap-x-4 gap-y-2.5 text-[13px]">
                <dt className="text-muted">Quantité</dt>
                <dd className="num text-right">{quantity(p.shares)}</dd>
                <dt className="text-muted">Coût moyen</dt>
                <dd className="num text-right">{euro(p.average_cost)}</dd>
                <dt className="text-muted">Prix de revient</dt>
                <dd className="num text-right">{euro(p.cost)}</dd>
                <dt className="text-muted">Valeur</dt>
                <dd className="num text-right">{euro(p.value)}</dd>
                <dt className="text-muted">Résultat latent</dt>
                <dd className="text-right">
                  <Result value={p.latent}>
                    {signedEuro(p.latent)} ({signedPercent(p.latent_pct)})
                  </Result>
                </dd>
              </dl>
            </section>
          ))}
          {stats ? (
            <KeyFigures stats={stats} />
          ) : (
            security?.stats_error && (
              <Section title="Chiffres clés">
                <Notice>Indisponibles : {security.stats_error}.</Notice>
              </Section>
            )
          )}
        </div>
      </div>

      {trades.length > 0 && (
        <div className="mt-6">
          <Section
            title="Mes ordres sur ce titre"
            note="Tels qu'exécutés chez Trade Republic, en euros. Les exécutions de plan d'investissement n'ont pas de frais."
          >
            <TableWrap>
              <table className="data trades">
                <thead>
                  <tr>
                    <th>Date</th>
                    <th>Sens</th>
                    <th>Compte</th>
                    <th>Quantité</th>
                    <th>Cours</th>
                    <th>Frais</th>
                    <th>Montant</th>
                  </tr>
                </thead>
                <tbody>
                  {[...trades]
                    .reverse()
                    .slice(0, allTrades ? undefined : SHORT_LIST)
                    .map((t) => (
                      <tr key={t.datetime + t.account + t.side}>
                        <td className="num">{date(t.date)}</td>
                        <td>
                          <Pill tone={t.side === "achat" ? "good" : "other"}>{t.side === "achat" ? "Achat" : "Vente"}</Pill>
                        </td>
                        <td>{accountName(t.account)}</td>
                        <td className="num">{quantity(t.shares)}</td>
                        <td className="num">{euro(t.price)}</td>
                        <td className="num">{euro(t.fee)}</td>
                        <td className="num">{euro(t.amount)}</td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </TableWrap>
            <p className="mt-3 text-[13px] text-muted">
              {plural(buys.length, "achat", "achats")} pour {euro(sum(buys))}
              {sells.length > 0 && `, ${plural(sells.length, "vente", "ventes")} pour ${euro(sum(sells))}`}
              , {euro(trades.reduce((total, t) => total + t.fee, 0))} de frais.{" "}
              {trades.length > SHORT_LIST && (
                <button
                  type="button"
                  className="text-accent underline underline-offset-4"
                  onClick={() => setAllTrades(!allTrades)}
                >
                  {allTrades ? "Ne montrer que les derniers" : `Montrer les ${trades.length} ordres`}
                </button>
              )}
            </p>
          </Section>
        </div>
      )}
    </>
  );
}

function KeyFigures({ stats }: { stats: SecurityStats }) {
  const money = (value: number | null) => amount(value, stats.currency);
  return (
    <Section
      title="Chiffres clés"
      note={`Lus dans les cours quotidiens, au ${date(stats.as_of)}, en ${stats.currency}. Variations hors dividendes.`}
    >
      <div className="grid gap-y-6">
        <div className="space-y-6">
          {stats.day_low != null && stats.day_high != null && (
            <RangeMeter
              label="Fourchette de la séance"
              low={stats.day_low}
              high={stats.day_high}
              value={stats.price}
              format={money}
            />
          )}
          <RangeMeter
            label="Fourchette sur 52 semaines"
            low={stats.year_low}
            high={stats.year_high}
            value={stats.price}
            format={money}
          />
        </div>
        <dl className="grid grid-cols-2 gap-x-6 gap-y-4 text-[13px]">
          <Figure label="Clôture précédente" value={money(stats.previous_close)} />
          <Figure label="Ouverture" value={money(stats.open)} />
          <Figure label="Volume de la séance" value={stats.volume == null ? "—" : compact(stats.volume)} />
          <Figure
            label="Volume moyen, 3 mois"
            value={stats.average_volume == null ? "—" : compact(stats.average_volume)}
          />
        </dl>
      </div>
      <dl className="mt-6 grid grid-cols-2 gap-x-6 gap-y-4 text-[13px]">
        {stats.changes.map((c) => (
          <div key={c.label} className="border-t border-line pt-3">
            <dt className="text-muted">{c.label}</dt>
            <dd className="text-base">
              <Result value={c.change}>{signedPercent(c.change)}</Result>
            </dd>
          </div>
        ))}
      </dl>
    </Section>
  );
}

function Figure({ label, value }: { label: string; value: string }) {
  return (
    <div className="border-t border-line pt-3">
      <dt className="text-muted">{label}</dt>
      <dd className="num text-base">{value}</dd>
    </div>
  );
}

/** Where the price stands between a low and a high: a track and one mark. */
function RangeMeter({
  label,
  low,
  high,
  value,
  format,
}: {
  label: string;
  low: number;
  high: number;
  value: number;
  format: (value: number) => string;
}) {
  const share = high > low ? Math.min(1, Math.max(0, (value - low) / (high - low))) : 0.5;
  return (
    <div className="text-sm">
      <div className="mb-2 text-muted">{label}</div>
      <div
        role="img"
        aria-label={`${label} : de ${format(low)} à ${format(high)}, cours à ${Math.round(share * 100)} % de la fourchette`}
        className="relative h-1 rounded-full bg-line"
      >
        <span
          className="absolute top-1/2 h-3 w-3 -translate-x-1/2 -translate-y-1/2 rounded-full bg-accent ring-2 ring-paper"
          style={{ left: `${share * 100}%` }}
        />
      </div>
      <div className="mt-2 flex justify-between">
        <span className="num">{format(low)}</span>
        <span className="num">{format(high)}</span>
      </div>
    </div>
  );
}
