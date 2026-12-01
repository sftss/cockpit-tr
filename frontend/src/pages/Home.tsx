import { useEffect, useState } from "react";
import {
  api,
  type Attention,
  type Compliance,
  type Gold,
  type Report,
  type RulesState,
  type TicketStatus,
  type Watch,
} from "../api";
import { PerformanceChart } from "../components/PerformanceChart";
import { QuarterChart } from "../components/QuarterChart";
import { ValueHistory } from "../components/ValueHistory";
import { PageTitle, Result, Section, TableWrap } from "../components/ui";
import { accountTotal } from "../totals";
import { Counters } from "./Rules";
import { followedNews } from "./Watch";
import {
  accountName,
  date,
  euro,
  grams,
  percent,
  plural,
  previousQuarter,
  quarterName,
  quarterOf,
  signedEuro,
  signedPercent,
} from "../format";

export function Home({ report }: { report: Report }) {
  const current = quarterOf(new Date());
  const empty = { quarter: current, manual_orders: 0, trades: 0, order_fees: 0, deposit_fees: 0 };
  const now = report.quarters.find((q) => q.quarter === current) ?? empty;
  const before = report.quarters.find((q) => q.quarter === previousQuarter(current));
  const quarters = report.quarters.some((q) => q.quarter === current)
    ? report.quarters
    : [...report.quarters, empty];
  const { fees, flows, closed_summary: closed } = report;

  return (
    <>
      <PageTitle
        lead={
          <>
            {quarterName(current)} :{" "}
            {now.manual_orders === 0
              ? "aucun ordre manuel"
              : plural(now.manual_orders, "ordre manuel", "ordres manuels")}
            , {euro(now.order_fees)} de frais d'ordre
            {before &&
              ` · au trimestre précédent, ${plural(before.manual_orders, "ordre manuel", "ordres manuels")} et ${euro(before.order_fees)}`}
          </>
        }
      >
        Accueil
      </PageTitle>

      <Overview report={report} />

      <RulesSummary stamp={report.last_import} />

      <Section title="Comptes">
        <TableWrap>
          <table className="data">
            <thead>
              <tr>
                <th>Compte</th>
                <th>Lignes</th>
                <th>Capital net engagé</th>
                <th>Prix de revient</th>
                <th>Valeur</th>
                <th>Résultat latent</th>
                <th>Performance</th>
                <th>Espèces (estimé)</th>
              </tr>
            </thead>
            <tbody>
              {report.accounts.map((a) => (
                <tr key={a.account}>
                  <td>{accountName(a.account)}</td>
                  <td className="num">{a.open_lines}</td>
                  <td className="num">{euro(a.net_invested)}</td>
                  <td className="num">{euro(a.open_cost)}</td>
                  <td className="num">
                    {a.value != null ? (
                      euro(a.value)
                    ) : (
                      <span className="text-muted">
                        {a.priced_lines}/{a.open_lines} cours
                      </span>
                    )}
                  </td>
                  <td>
                    <Result value={a.latent}>{signedEuro(a.latent)}</Result>
                  </td>
                  <td>
                    <Result value={a.performance}>{signedPercent(a.performance)}</Result>
                  </td>
                  <td className="num">{euro(a.cash_estimate)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableWrap>
        <p className="mt-3 max-w-[75ch] text-sm text-muted">
          Le capital net engagé est ce qui a été payé en achats, moins ce qui a été reçu en ventes.
          La performance compare la valeur à ce capital ; elle s'affiche quand chaque ligne du
          compte a un cours. Les espèces sont recalculées à partir des transactions : c'est une
          estimation.
        </p>
        <GoldLine report={report} />
      </Section>

      <Section title="Valeur du portefeuille">
        <ValueHistory
          stamp={
            report.positions
              .map((p) => p.quote?.fetched_at ?? "")
              .sort()
              .at(-1) ?? report.last_import
          }
        />
      </Section>

      <PerformanceChart stamp={report.last_import} />

      <Section title="Ordres manuels par trimestre">
        <QuarterChart quarters={quarters} current={current} />
      </Section>

      <Section title="Depuis l'ouverture">
        <dl className="grid gap-x-10 gap-y-5 sm:grid-cols-2 lg:grid-cols-4">
          <Fact label="Capital net apporté" value={euro(flows.capital_brought_in)} />
          <Fact
            label="Frais payés"
            value={euro(fees.total)}
            note={`${percent(fees.share_of_capital)} du capital apporté`}
          />
          <Fact
            label={`${plural(closed.count, "ligne soldée", "lignes soldées")}, résultat net`}
            value={signedEuro(closed.net)}
            note={`${closed.winners} gagnante${closed.winners > 1 ? "s" : ""} sur ${closed.count}`}
            loss={closed.net < 0}
          />
          <Fact label="Dividendes reçus" value={euro(flows.dividends)} />
        </dl>
      </Section>

      <p className="text-sm text-muted">
        {report.transactions} transactions, du {date(report.period?.from)} au{" "}
        {date(report.period?.to)}. Dernier import le {date(report.last_import)}.
      </p>
    </>
  );
}

/** The rules before the prices: what the quarter looks like against what was decided. */
function RulesSummary({ stamp }: { stamp: string | null }) {
  const [rules, setRules] = useState<RulesState | null>(null);
  const [compliance, setCompliance] = useState<Compliance | null>(null);
  const [watch, setWatch] = useState<Watch | null>(null);
  const [due, setDue] = useState<string | null>(null);
  const [tickets, setTickets] = useState<Record<TicketStatus, number> | null>(null);
  useEffect(() => {
    api.rules().then(setRules).catch(() => setRules(null));
    api.compliance().then(setCompliance).catch(() => setCompliance(null));
    api.watch().then(setWatch).catch(() => setWatch(null));
    api.reviews().then((listing) => setDue(listing.due?.name ?? null)).catch(() => setDue(null));
    api.ticketSummary().then(setTickets).catch(() => setTickets(null));
  }, [stamp]);
  if (!rules) return null;

  const link = "text-accent underline underline-offset-4";
  const statuses = compliance?.summary;
  const week = watch?.report;
  const news = week ? followedNews(week.titres) : 0;
  return (
    <Section title="Règles du trimestre">
      {rules.has_rules ? (
        <Counters lines={rules.current} />
      ) : (
        <p className="max-w-[65ch] text-muted">
          Aucune règle n'a encore de valeur.{" "}
          <a className={link} href="#/regles">
            Régler les valeurs
          </a>{" "}
          ou importer un fichier de réglages depuis la page Données.
        </p>
      )}
      <ul className="mt-4 space-y-1 text-sm">
        {rules.has_rules && (
          <li>
            {rules.pending > 0 ? (
              <span className="text-alert">
                {plural(rules.pending, "écart attend un motif", "écarts attendent un motif")}.
              </span>
            ) : (
              "Aucun écart sans motif."
            )}{" "}
            <a className={link} href="#/regles">
              Voir les écarts
            </a>
          </li>
        )}
        {statuses && (
          <li>
            {statuses.missing + statuses.stale + statuses.not_compliant > 0 ? (
              <span className="text-alert">
                Halalitude :{" "}
                {[
                  statuses.stale > 0 && plural(statuses.stale, "statut à revérifier", "statuts à revérifier"),
                  statuses.missing > 0 && plural(statuses.missing, "non renseigné", "non renseignés"),
                  statuses.not_compliant > 0 &&
                    plural(statuses.not_compliant, "ligne détenue douteuse ou haram", "lignes détenues douteuses ou haram"),
                ]
                  .filter(Boolean)
                  .join(", ")}
                .
              </span>
            ) : (
              "Halalitude : tous les statuts sont à jour."
            )}{" "}
            <a className={link} href="#/halalitude">
              Voir les statuts
            </a>
          </li>
        )}
        {tickets && tickets.pret + tickets.brouillon > 0 && (
          <li>
            Tickets :{" "}
            {[
              tickets.pret > 0 && plural(tickets.pret, "prêt", "prêts"),
              tickets.brouillon > 0 && plural(tickets.brouillon, "brouillon", "brouillons"),
            ]
              .filter(Boolean)
              .join(", ")}
            .{" "}
            <a className={link} href="#/tickets">
              Voir les tickets
            </a>
          </li>
        )}
        {due && (
          <li>
            <span className="text-alert">La revue du {due} n'a pas encore été faite.</span>{" "}
            <a className={link} href="#/revues">
              Ouvrir les revues
            </a>
          </li>
        )}
        {week && (
          <li>
            Veille du {date(week.du)} au {date(week.au)} :{" "}
            {news === 0
              ? "rien de notable sur les titres suivis"
              : `du nouveau sur ${plural(news, "titre suivi", "titres suivis")}`}
            .{" "}
            <a className={link} href="#/veille">
              Lire la veille
            </a>
          </li>
        )}
      </ul>
    </Section>
  );
}

/** Physical gold, said in one line: it is kept apart from the broker accounts. */
function GoldLine({ report }: { report: Report }) {
  const [gold, setGold] = useState<Gold | null>(null);
  useEffect(() => {
    api
      .gold()
      .then((known) => {
        setGold(known);
        // Ask today's price only when there is gold to value.
        if (known.lots.length > 0) api.refreshGoldPrice().then(setGold).catch(() => {});
      })
      .catch(() => setGold(null));
  }, []);
  if (!gold || gold.lots.length === 0) return null;
  const broker = accountTotal(report);
  return (
    <p className="mt-3 max-w-[75ch] text-sm">
      Or physique, compté à part : {grams(gold.grams)}
      {gold.value != null && `, ${euro(gold.value)} au cours du ${date(gold.price_date)}`}.
      {gold.value != null && broker != null && ` Avec le portefeuille : ${euro(broker + gold.value)}.`}{" "}
      <a className="text-accent underline underline-offset-4" href="#/portefeuille">
        Détail
      </a>
    </p>
  );
}

function Fact({ label, value, note, loss }: { label: string; value: string; note?: string; loss?: boolean }) {
  return (
    <div className="border-t border-line pt-3">
      <dt className="text-sm text-muted">{label}</dt>
      <dd className={`num font-display text-2xl ${loss ? "text-loss" : ""}`}>{value}</dd>
      {note && <dd className="text-sm text-muted">{note}</dd>}
    </div>
  );
}


/** The top of the home page, as in the Graphite mock-up: the value, the result,
    and what waits for the user. */
function Overview({ report }: { report: Report }) {
  const [attention, setAttention] = useState<Attention | null>(null);
  useEffect(() => {
    api.attention().then(setAttention).catch(() => setAttention(null));
  }, []);
  const accounts = report.accounts;
  const priced = accounts.every((a) => a.value != null || a.open_lines === 0);
  const value = accounts.reduce((sum, a) => sum + (a.value ?? 0), 0);
  const engaged = accounts.reduce((sum, a) => sum + a.net_invested, 0);
  const latent = accounts.reduce((sum, a) => sum + (a.latent ?? 0), 0);
  const cash = accounts.reduce((sum, a) => sum + a.cash_estimate, 0);
  const items = attention?.a_traiter ?? [];
  return (
    <div className="mb-6 grid gap-4 lg:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
      <div className="rounded-xl border border-line bg-surface p-6">
        <p className="text-[13px] text-muted">Valeur du portefeuille · CTO + PEA</p>
        <p className="num mt-1 font-display text-[38px] leading-tight">
          {priced ? euro(value) : "—"}
        </p>
        <dl className="mt-5 grid grid-cols-2 gap-4 text-[13px] sm:grid-cols-3">
          <div>
            <dt className="text-muted">Résultat latent</dt>
            <dd className="mt-0.5 text-[15px]">
              <Result value={priced ? latent : null}>{signedEuro(latent)}</Result>
            </dd>
          </div>
          <div>
            <dt className="text-muted">Capital net engagé</dt>
            <dd className="num mt-0.5 text-[15px]">{euro(engaged)}</dd>
          </div>
          <div>
            <dt className="text-muted">Espèces (estimé)</dt>
            <dd className="num mt-0.5 text-[15px]">{euro(cash)}</dd>
          </div>
        </dl>
      </div>
      <div className="rounded-xl border border-line bg-surface p-5">
        <p className="flex items-center justify-between text-[13px]">
          <span className="font-semibold">À traiter</span>
          <span className="text-muted">
            {items.length === 0 ? "rien" : plural(items.length, "point", "points")}
          </span>
        </p>
        {items.length === 0 ? (
          <p className="mt-3 text-[13px] text-muted">Rien n'attend de décision.</p>
        ) : (
          <ul className="mt-3 space-y-1">
            {items.map((item) => (
              <li key={item.texte}>
                <a
                  href={`#/${item.page}`}
                  className="flex items-center justify-between gap-3 rounded-lg px-2 py-1.5 text-[13px] text-ink hover:bg-surface-2"
                >
                  <span className="flex items-center gap-2">
                    <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-alert" />
                    {item.texte}
                  </span>
                  <span aria-hidden="true" className="text-muted">›</span>
                </a>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
