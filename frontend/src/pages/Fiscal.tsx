import { useEffect, useState } from "react";
import { api, type FiscalYear } from "../api";
import { Notice, PageTitle, Section, TableWrap } from "../components/ui";
import { DASH, date, euro, plural, quantity, signedEuro } from "../format";

/** Help with the tax return: Trade Republic's statements next to the Cockpit's figures. */
export function FiscalPage() {
  const [years, setYears] = useState<number[] | null>(null);
  const [year, setYear] = useState<number | null>(null);
  const [view, setView] = useState<FiscalYear | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .fiscalYears()
      .then(({ annees }) => {
        setYears(annees);
        setYear(annees.length ? annees[annees.length - 1] : null);
      })
      .catch((e: Error) => setError(e.message));
  }, []);
  useEffect(() => {
    if (year == null) return;
    setView(null);
    api
      .fiscalYear(year)
      .then(setView)
      .catch((e: Error) => setError(e.message));
  }, [year]);

  if (!years) return error ? <Notice tone="error">{error}</Notice> : null;
  return (
    <>
      <PageTitle lead="Les cases de la déclaration pour le compte-titres : les relevés de Trade Republic, et à côté les montants que le Cockpit tire des transactions. Une aide au remplissage, pas un conseil fiscal ; les relevés de Trade Republic font foi.">
        Fiscal
      </PageTitle>

      {error && (
        <div className="mb-6">
          <Notice tone="error">{error}</Notice>
        </div>
      )}

      <nav aria-label="Années" className="mb-8 flex flex-wrap gap-2 text-sm">
        {years.map((y) => (
          <button
            key={y}
            type="button"
            onClick={() => setYear(y)}
            aria-current={y === year ? "page" : undefined}
            className={
              y === year
                ? "rounded-lg bg-accent px-3 py-1.5 text-paper font-semibold"
                : "rounded-lg border border-line px-3 py-1.5 text-muted hover:text-ink"
            }
          >
            Revenus {y}
          </button>
        ))}
      </nav>

      {view && <Year view={view} />}
    </>
  );
}

function Year({ view }: { view: FiscalYear }) {
  const pv = view.plus_values;
  return (
    <>
      <div className="mb-8 flex flex-wrap items-center gap-x-6 gap-y-3">
        <p className="text-sm">
          À déclarer au {view.declaration}.{" "}
          {view.provisoire ? (
            <strong>Provisoire : Trade Republic n'a pas encore envoyé de relevé pour cette année.</strong>
          ) : (
            <span className="text-muted">
              {plural(view.releves.length, "relevé", "relevés")} de Trade Republic (
              {view.releves.map((r) => r.compte).join(", ")}).
            </span>
          )}
        </p>
        <a
          href={api.fiscalExcelUrl(view.annee)}
          className="rounded-lg border border-accent px-3 py-1 text-sm text-accent hover:bg-accent-soft"
        >
          Exporter en Excel
        </a>
      </div>

      <Section
        title="Cases de la déclaration"
        note={
          view.ecarts > 0
            ? `${plural(view.ecarts, "écart", "écarts")} de plus d'un euro entre le relevé et le calcul : à vérifier avant de reporter.`
            : undefined
        }
      >
        <TableWrap>
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-line text-left text-muted">
                <th className="py-2 pr-3 font-normal">Case</th>
                <th className="py-2 pr-3 font-normal">Libellé</th>
                <th className="py-2 pr-3 text-right font-normal">Relevé TR</th>
                <th className="py-2 pr-3 text-right font-normal">Cockpit</th>
                <th className="py-2 text-right font-normal">Écart</th>
              </tr>
            </thead>
            <tbody>
              {view.cases.map((c) => (
                <tr key={c.case} className="border-b border-line">
                  <td className="num py-2 pr-3 font-medium">
                    {c.case}
                    <span className="block text-xs font-normal text-muted">{c.formulaire}</span>
                  </td>
                  <td className="py-2 pr-3">{c.libelle}</td>
                  <td className="num py-2 pr-3 text-right">{euro(c.releve_tr)}</td>
                  <td className="num py-2 pr-3 text-right">{euro(c.cockpit)}</td>
                  <td className={`num py-2 text-right ${c.a_verifier ? "font-medium text-loss" : "text-muted"}`}>
                    {c.ecart == null ? DASH : signedEuro(c.ecart)}
                    {c.a_verifier && <span className="sr-only"> (à vérifier)</span>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableWrap>
        <div className="mt-5 max-w-[75ch] space-y-2 text-sm text-muted">
          <p>
            <strong className="text-ink">Plus et moins-values.</strong> Le Cockpit calcule au prix
            moyen pondéré, frais d'achat ajoutés au prix de revient et frais de vente retirés du prix
            de cession (article 150-0 D du CGI) : solde {signedEuro(pv.net_cockpit)}. Les
            attestations de Trade Republic ne déduisent pas ces frais ; sans eux, le Cockpit trouve{" "}
            {signedEuro(pv.net_sans_frais)}
            {pv.net_tr != null && <>, Trade Republic {signedEuro(pv.net_tr)}</>}.
          </p>
          {pv.comptes > 1 && (
            <p>
              Trade Republic a envoyé un relevé par compte, chacun avec son solde. La déclaration
              porte le solde de l'ensemble, en 3VG s'il est positif, en 3VH s'il est négatif : c'est
              ce que montre la colonne « Relevé TR ».
            </p>
          )}
          <p>
            <strong className="text-ink">PFU ou barème.</strong> Par défaut, les revenus du capital
            et les plus-values sont soumis au prélèvement forfaitaire unique. Cocher la case 2OP les
            soumet tous, pour l'année, au barème progressif ; les dividendes bénéficient alors d'un
            abattement de 40 %. Le choix dépend de l'ensemble de vos revenus : l'application ne le
            fait pas.
          </p>
        </div>
      </Section>

      <Section
        title="Cessions de l'année (formulaire 2074)"
        note="Compte-titres seulement ; le PEA a ses propres règles et n'est pas traité ici."
      >
        {view.cessions.length === 0 ? (
          <p className="text-muted">Aucune vente cette année.</p>
        ) : (
          <TableWrap>
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-line text-left text-muted">
                  <th className="py-2 pr-3 font-normal">Date</th>
                  <th className="py-2 pr-3 font-normal">Titre</th>
                  <th className="py-2 pr-3 text-right font-normal">Quantité</th>
                  <th className="py-2 pr-3 text-right font-normal">Prix de cession net</th>
                  <th className="py-2 pr-3 text-right font-normal">Prix de revient</th>
                  <th className="py-2 text-right font-normal">Résultat</th>
                </tr>
              </thead>
              <tbody>
                {view.cessions.map((s, i) => (
                  <tr key={`${s.isin}-${s.date}-${i}`} className="border-b border-line">
                    <td className="num py-2 pr-3 text-muted">{date(s.date)}</td>
                    <td className="py-2 pr-3">
                      {s.nom} <span className="text-xs text-muted">{s.isin}</span>
                    </td>
                    <td className="num py-2 pr-3 text-right">{quantity(s.quantite)}</td>
                    <td className="num py-2 pr-3 text-right">{euro(s.prix_cession)}</td>
                    <td className="num py-2 pr-3 text-right">{euro(s.prix_revient)}</td>
                    <td className={`num py-2 text-right ${s.resultat < 0 ? "text-loss" : ""}`}>
                      {signedEuro(s.resultat)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableWrap>
        )}
      </Section>

      <Section
        title="Comptes à l'étranger (formulaire 3916)"
        note="Le numéro de compte n'est pas conservé par l'application : il se recopie depuis l'application Trade Republic."
      >
        <ul className="space-y-4 text-sm">
          {view.comptes_3916.map((a) => (
            <li key={a.compte} className="rounded-xl border border-line bg-surface p-4">
              <p className="font-medium">{a.compte}</p>
              <p className="mt-1">
                {a.etablissement}, {a.adresse}
              </p>
              <p className="mt-1 text-muted">{a.obligation}</p>
            </li>
          ))}
        </ul>
      </Section>
    </>
  );
}
