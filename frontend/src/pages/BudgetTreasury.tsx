import { useEffect, useState } from "react";
import { api, type Treasury } from "../api";
import { Notice, Section, TableWrap } from "../components/ui";
import { date, euro, euroRound, signedEuro } from "../format";

const monthLabel = (m: string) =>
  new Intl.DateTimeFormat("fr-FR", { month: "short", year: "2-digit" }).format(new Date(`${m}-15T12:00:00`));

/** Cash flow month by month, balances with their dates, net worth, and an estimate. */
export function TreasuryTab() {
  const [data, setData] = useState<Treasury | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .treasury()
      .then(setData)
      .catch((e: Error) => setError(e.message));
  }, []);

  if (!data) return error ? <Notice tone="error">{error}</Notice> : null;
  return (
    <>
      <div className="mb-10 grid gap-4 sm:grid-cols-2">
        <div className="rounded-md border border-line bg-surface p-5">
          <p className="text-sm text-muted">Patrimoine net</p>
          <p className="num mt-1 font-display text-2xl">{euro(data.patrimoine_net)}</p>
          <p className="mt-1 text-xs text-muted">Comptes, espèces, titres, moins le prêt ; chaque part à sa date.</p>
        </div>
        <div className="rounded-md border border-line bg-surface p-5">
          <p className="text-sm text-muted">Solde net depuis janvier</p>
          <p className="num mt-1 font-display text-2xl">{signedEuro(data.cumul_annee)}</p>
          <p className="mt-1 text-xs text-muted">Revenus − dépenses − investi, mouvements internes exclus.</p>
        </div>
      </div>

      <Section title="Mois par mois" note="Barre pleine : revenus ; barre hachurée : dépenses et investissement. Les valeurs sont dans le tableau.">
        <MonthBars months={data.mois} />
        <TableWrap>
          <table className="mt-4 w-full text-sm">
            <thead>
              <tr className="border-b border-line text-left text-muted">
                <th className="py-2 pr-3 font-normal">Mois</th>
                <th className="py-2 pr-3 text-right font-normal">Revenus</th>
                <th className="py-2 pr-3 text-right font-normal">Dépenses</th>
                <th className="py-2 pr-3 text-right font-normal">Investi</th>
                <th className="py-2 pr-3 text-right font-normal">À catégoriser</th>
                <th className="py-2 text-right font-normal">Solde net</th>
              </tr>
            </thead>
            <tbody>
              {data.mois.map((m) => (
                <tr key={m.mois} className="border-b border-line">
                  <td className="py-2 pr-3">{monthLabel(m.mois)}</td>
                  <td className="num py-2 pr-3 text-right">{euro(m.revenus)}</td>
                  <td className="num py-2 pr-3 text-right">{euro(m.depenses)}</td>
                  <td className="num py-2 pr-3 text-right">{euro(m.investi)}</td>
                  <td className="num py-2 pr-3 text-right text-muted">{signedEuro(m.a_categoriser)}</td>
                  <td className={`num py-2 text-right ${m.net < 0 ? "text-loss" : ""}`}>{signedEuro(m.net)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableWrap>
      </Section>

      <Section title="Soldes" note="Chaque solde avec sa date et sa source : ils ne sont pas tous du même jour.">
        <ul className="max-w-3xl border-t border-line text-sm">
          {data.comptes.map((c) => (
            <li key={c.compte} className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-4 border-b border-line py-3">
              <span>
                {c.compte}
                <span className="block text-xs text-muted">
                  au {date(c.date)} · {c.source}
                </span>
              </span>
              <span className={`num self-center text-right ${c.solde < 0 ? "text-loss" : ""}`}>{signedEuro(c.solde)}</span>
            </li>
          ))}
        </ul>
      </Section>

      {data.historique.length > 1 && (
        <Section title="Patrimoine net dans le temps" note="Un point par relevé CIC : compte courant, livret, espèces et titres Trade Republic, moins le prêt.">
          <NetWorth points={data.historique} />
        </Section>
      )}

      {data.estimation && (
        <Section title={`Estimation au ${date(data.estimation.fin_de_mois)}`}>
          <div className="max-w-3xl rounded-md border border-line bg-surface p-5 text-sm">
            <p>
              Compte courant : <span className="num">{euro(data.estimation.solde_releve)}</span> au relevé du{" "}
              {date(data.estimation.date_releve)}, puis{" "}
              {data.estimation.echeances.length === 0
                ? "aucune échéance confirmée d'ici la fin du mois"
                : data.estimation.echeances.map((e) => `${e.libelle} ${signedEuro(e.montant)}`).join(", ")}
              , soit environ <strong className="num">{euro(data.estimation.estimation)}</strong>.
            </p>
            <p className="mt-3 text-muted">C'est une estimation, pas une prévision :</p>
            <ul className="mt-1 list-disc pl-5 text-muted">
              {data.estimation.limites.map((l) => (
                <li key={l}>{l}</li>
              ))}
            </ul>
          </div>
        </Section>
      )}
    </>
  );
}

function MonthBars({ months }: { months: Treasury["mois"] }) {
  const max = Math.max(1, ...months.map((m) => Math.max(m.revenus, m.depenses + m.investi)));
  const W = 720;
  const H = 180;
  const slot = W / months.length;
  const bar = slot / 3;
  const y = (v: number) => H - (v / max) * (H - 20);
  return (
    <div className="overflow-x-auto">
      <svg role="img" aria-label="Revenus et sorties par mois, valeurs dans le tableau" viewBox={`0 0 ${W} ${H + 24}`} className="min-w-[560px]">
        <defs>
          <pattern id="hatch" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
            <rect width="5" height="5" fill="var(--surface)" />
            <line x1="0" y1="0" x2="0" y2="5" stroke="var(--muted)" strokeWidth="2.5" />
          </pattern>
        </defs>
        <text x={0} y={10} fontSize={10} fill="var(--muted)">
          {euroRound(max)}
        </text>
        <line x1={0} x2={W} y1={H} y2={H} stroke="var(--line)" />
        {months.map((m, i) => {
          const x = i * slot + slot / 6;
          const out = m.depenses + m.investi;
          return (
            <g key={m.mois}>
              <rect x={x} y={y(Math.max(m.revenus, 0))} width={bar} height={H - y(Math.max(m.revenus, 0))} fill="var(--accent)" />
              <rect x={x + bar} y={y(Math.max(out, 0))} width={bar} height={H - y(Math.max(out, 0))} fill="url(#hatch)" stroke="var(--muted)" strokeWidth={0.5} />
              <text x={x + bar} y={H + 14} textAnchor="middle" fontSize={10} fill="var(--muted)">
                {monthLabel(m.mois)}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}

function NetWorth({ points }: { points: Treasury["historique"] }) {
  const W = 720;
  const H = 160;
  const values = points.map((p) => p.total);
  const min = Math.min(...values, 0);
  const max = Math.max(...values, 1);
  const x = (i: number) => (i * (W - 20)) / (points.length - 1) + 10;
  const y = (v: number) => H - ((v - min) / (max - min || 1)) * (H - 20) - 10;
  const last = points[points.length - 1];
  return (
    <div className="overflow-x-auto">
      <svg role="img" aria-label={`Patrimoine net : ${euro(last.total)} au ${date(last.date)}`} viewBox={`0 0 ${W} ${H + 20}`} className="min-w-[560px]">
        {min < 0 && <line x1={0} x2={W} y1={y(0)} y2={y(0)} stroke="var(--line)" strokeDasharray="4 3" />}
        <polyline fill="none" stroke="var(--accent)" strokeWidth={2} points={points.map((p, i) => `${x(i)},${y(p.total)}`).join(" ")} />
        {points.map((p, i) => (
          <circle key={p.date} cx={x(i)} cy={y(p.total)} r={2.5} fill="var(--accent)">
            <title>
              {date(p.date)} : {euro(p.total)}
            </title>
          </circle>
        ))}
        <text x={x(0)} y={H + 16} fontSize={10} fill="var(--muted)">
          {date(points[0].date)}
        </text>
        <text x={x(points.length - 1)} y={H + 16} textAnchor="end" fontSize={10} fill="var(--muted)">
          {date(last.date)} · {euro(last.total)}
        </text>
      </svg>
    </div>
  );
}
