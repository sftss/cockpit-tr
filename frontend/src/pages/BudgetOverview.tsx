import { useEffect, useState } from "react";
import { api, type CategoryDetail, type Overview } from "../api";
import { Notice, Section, TableWrap } from "../components/ui";
import { Sankey, type SankeyNode } from "../components/Sankey";
import { Sparkline } from "../components/Sparkline";
import { date, euro, percent, signedEuro, today } from "../format";

const PERIODS = [
  { id: "mois", label: "Ce mois-ci" },
  { id: "12m", label: "12 derniers mois" },
  { id: "annee", label: "Depuis janvier" },
] as const;

/** Where the money came from and where it went: no verdict, just the figures. */
export function OverviewTab() {
  const [period, setPeriod] = useState<(typeof PERIODS)[number]["id"]>("mois");
  const [month, setMonth] = useState(today().slice(0, 7));
  const [data, setData] = useState<Overview | null>(null);
  const [detail, setDetail] = useState<CategoryDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const key = period === "mois" ? month : period;

  useEffect(() => {
    setDetail(null);
    api
      .overview(key)
      .then((d) => {
        setData(d);
        setError(null);
      })
      .catch((e: Error) => setError(e.message));
  }, [key]);

  const pick = (node: { categorie: number | null }) => {
    if (node.categorie == null) return;
    api
      .overviewCategory(node.categorie, key)
      .then(setDetail)
      .catch((e: Error) => setError(e.message));
  };

  return (
    <>
      <div className="mb-8 flex flex-wrap items-end gap-3">
        <nav aria-label="Période" className="flex flex-wrap gap-2 text-sm">
          {PERIODS.map((p) => (
            <button
              key={p.id}
              type="button"
              onClick={() => setPeriod(p.id)}
              aria-current={period === p.id ? "true" : undefined}
              className={
                period === p.id
                  ? "rounded-lg border border-accent bg-accent-soft px-3 py-1.5 text-ink"
                  : "rounded-lg border border-line px-3 py-1.5 text-muted hover:text-ink"
              }
            >
              {p.label}
            </button>
          ))}
        </nav>
        {period === "mois" && (
          <input
            type="month"
            aria-label="Mois"
            value={month}
            onChange={(e) => setMonth(e.target.value || today().slice(0, 7))}
            className="num rounded-xl border border-line bg-surface px-2 py-1 text-sm"
          />
        )}
      </div>

      {error && (
        <div className="mb-6">
          <Notice tone="error">{error}</Notice>
        </div>
      )}

      {data && (
        <>
          <div className="mb-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Figure label="Revenus" value={euro(data.revenus)} />
            <Figure label="Dépenses" value={euro(data.depenses)} />
            <Figure label="Investi" value={euro(data.investi)} />
            <Figure
              label="Part des revenus non dépensée"
              value={data.part_non_depensee == null ? "—" : percent(data.part_non_depensee)}
              note={data.a_categoriser ? `${euro(data.a_categoriser)} de sorties encore à catégoriser` : undefined}
            />
          </div>

          <Section
            title={`Flux : ${data.libelle}`}
            note="Revenus à gauche, dépenses et investissement à droite. « Reste » : ce qui n'a pas été dépensé ; « Pris sur l'épargne » : ce qui a été dépensé en plus des revenus. Les mouvements entre vos comptes ne comptent pas. Cliquer une catégorie pour son détail."
          >
            <Sankey
              sources={data.sources as SankeyNode[]}
              uses={data.emplois as SankeyNode[]}
              total={data.total}
              onPick={pick}
            />
          </Section>

          <Section title="Dépenses par catégorie">
            {data.classement.length === 0 ? (
              <p className="text-muted">Aucune dépense catégorisée sur la période.</p>
            ) : (
              <ul className="max-w-3xl space-y-3 text-sm">
                {data.classement.map((c) => (
                  <li key={c.categorie ?? c.nom}>
                    <button
                      type="button"
                      onClick={() => pick(c)}
                      className="grid w-full grid-cols-[9rem_minmax(0,1fr)_auto] items-center gap-3 text-left hover:text-accent"
                    >
                      <span className="truncate">{c.nom}</span>
                      <span aria-hidden="true" className="block h-3 rounded-sm bg-line">
                        <span
                          className="block h-3 rounded-sm bg-accent"
                          style={{ width: `${(c.part ?? 0) * 100}%` }}
                        />
                      </span>
                      <span className="num text-right whitespace-nowrap">
                        {euro(c.montant)} · {c.part == null ? "—" : percent(c.part)}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </Section>

          {detail && (
            <Section title={`${detail.nom} : ${detail.libelle}`}>
              <div className="mb-4 flex items-center gap-3 text-sm text-muted">
                12 derniers mois
                <Sparkline values={detail.mois.map((m) => -m.montant)} label={`Dépenses ${detail.nom}`} />
              </div>
              <TableWrap>
                <table className="w-full max-w-3xl text-sm">
                  <tbody>
                    {detail.transactions.map((t) => (
                      <tr key={t.id} className="border-b border-line">
                        <td className="num py-2 pr-3 text-muted">{date(t.date)}</td>
                        <td className="py-2 pr-3">{t.libelle}</td>
                        <td className="py-2 pr-3 text-xs text-muted">{t.compte}</td>
                        <td className="num py-2 text-right">{signedEuro(t.montant)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </TableWrap>
            </Section>
          )}
        </>
      )}
    </>
  );
}

function Figure({ label, value, note }: { label: string; value: string; note?: string }) {
  return (
    <div className="rounded-xl border border-line bg-surface p-4">
      <p className="text-sm text-muted">{label}</p>
      <p className="num mt-1 font-display text-xl">{value}</p>
      {note && <p className="mt-1 text-xs text-muted">{note}</p>}
    </div>
  );
}
