import { useEffect, useState, type ReactNode } from "react";
import {
  api,
  type Budget,
  type Cadence,
  type Category,
  type Series,
  type SeriesDraft,
  type SeriesStatus,
} from "../api";
import { CategoriesTab, ManageTab, TransactionsTab } from "./BudgetCategories";
import { EnvelopesTab } from "./BudgetEnvelopes";
import { OverviewTab } from "./BudgetOverview";
import { TreasuryTab } from "./BudgetTreasury";
import { Button, Field, Notice, PageTitle, Quiet, Section, inputClass } from "../components/ui";
import { date, euro, plural, signedEuro, today } from "../format";

const CADENCES: { id: Cadence; label: string }[] = [
  { id: "hebdomadaire", label: "Hebdomadaire" },
  { id: "quinzaine", label: "Toutes les deux semaines" },
  { id: "mensuel", label: "Mensuel" },
  { id: "trimestriel", label: "Trimestriel" },
  { id: "annuel", label: "Annuel" },
];

const TABS = [
  { id: "apercu", label: "Aperçu", ready: true },
  { id: "tresorerie", label: "Trésorerie", ready: true },
  { id: "recurrents", label: "Récurrents", ready: true },
  { id: "transactions", label: "Transactions", ready: true },
  { id: "a-categoriser", label: "À catégoriser", ready: true },
  { id: "categories", label: "Catégories", ready: true },
  { id: "gerer", label: "Gérer", ready: true },
  { id: "enveloppes", label: "Enveloppes", ready: true },
] as const;
type TabId = (typeof TABS)[number]["id"];

const TIMING: Record<Series["echeance"], string | null> = {
  prevu: null,
  proche: "Échéance proche",
  en_retard: "En retard",
  interrompu: "Interrompu",
};

const emptyDraft = (): SeriesDraft => ({
  label: "",
  direction: "depense",
  cadence: "mensuel",
  amount: "",
  next_date: today(),
});

export function BudgetPage() {
  const [tab, setTab] = useState<TabId>("apercu");
  const [categories, setCategories] = useState<Category[]>([]);
  const [pending, setPending] = useState(0);

  const refresh = () => {
    api.categories().then(setCategories).catch(() => setCategories([]));
    api
      .budgetTransactions({ a_categoriser: true })
      .then((t) => setPending(t.a_categoriser))
      .catch(() => setPending(0));
  };
  useEffect(refresh, []);

  return (
    <>
      <PageTitle lead="Tout l'argent qui entre et qui sort : dépenses, revenus, investissement et mouvements internes, par catégorie, et ce qui revient chaque mois.">
        Budget
      </PageTitle>

      <nav aria-label="Parties du budget" className="mb-8 flex flex-wrap gap-2 text-sm">
        {TABS.map((t) =>
          t.ready ? (
            <button
              key={t.id}
              type="button"
              onClick={() => setTab(t.id)}
              aria-current={tab === t.id ? "page" : undefined}
              className={
                tab === t.id
                  ? "rounded-lg bg-accent px-3 py-1.5 text-paper font-semibold"
                  : "rounded-lg border border-line px-3 py-1.5 text-muted hover:text-ink"
              }
            >
              {t.label}
              {t.id === "a-categoriser" && pending > 0 && (
                <span className="num ml-2 rounded-full border border-current px-1.5 text-xs">
                  {pending}
                </span>
              )}
            </button>
          ) : (
            <span
              key={t.id}
              aria-disabled
              title="Prochain lot"
              className="rounded-lg border border-line px-3 py-1.5 text-muted opacity-60"
            >
              {t.label}
              <span className="sr-only"> (prochain lot)</span>
            </span>
          ),
        )}
      </nav>

      {tab === "apercu" && <OverviewTab />}
      {tab === "tresorerie" && <TreasuryTab />}
      {tab === "recurrents" && <RecurringTab categories={categories} />}
      {tab === "transactions" && <TransactionsTab categories={categories} changed={refresh} />}
      {tab === "a-categoriser" && (
        <TransactionsTab categories={categories} changed={refresh} inbox />
      )}
      {tab === "categories" && <CategoriesTab />}
      {tab === "gerer" && <ManageTab categories={categories} changed={refresh} />}
      {tab === "enveloppes" && <EnvelopesTab />}
    </>
  );
}

function RecurringTab({ categories }: { categories: Category[] }) {
  const [data, setData] = useState<Budget | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [editing, setEditing] = useState<number | "new" | null>(null);
  const [busy, setBusy] = useState(false);

  const load = () =>
    api
      .budget()
      .then((budget) => {
        setData(budget);
        setError(null);
      })
      .catch((e: Error) => setError(e.message));
  useEffect(() => {
    load();
  }, []);

  const act = async (action: () => Promise<unknown>) => {
    try {
      await action();
      setEditing(null);
      setMessage(null);
      await load();
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const detect = async () => {
    setBusy(true);
    try {
      const result = await api.detectSeries();
      setData(result);
      setError(null);
      setMessage(
        result.trouvees === 0
          ? "Aucun paiement régulier trouvé sur les 400 derniers jours."
          : `${plural(result.trouvees, "récurrent trouvé", "récurrents trouvés")} : ` +
              `${plural(result.creees, "nouveau", "nouveaux")}, ` +
              `${plural(result.confirmees, "confirmé automatiquement", "confirmés automatiquement")}.`,
      );
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  if (!data) return error ? <Notice tone="error">{error}</Notice> : null;
  return (
    <>
      <p className="mb-6 max-w-[70ch] text-sm text-muted">
        Abonnements, factures et revenus qui reviennent à intervalle régulier, tirés de l'export
        importé ou saisis à la main. Les totaux ne comptent que les récurrents confirmés.
      </p>

      {error && (
        <div className="mb-6">
          <Notice tone="error">{error}</Notice>
        </div>
      )}

      <div className="mb-12 grid gap-4 sm:grid-cols-3">
        <Metric
          label="Dépenses récurrentes"
          value={signedEuro(data.depenses_mensuelles)}
          unit="par mois"
          note={plural(data.depenses_actives, "actif", "actifs")}
        />
        <Metric
          label="Revenus récurrents"
          value={signedEuro(data.revenus_mensuels)}
          unit="par mois"
          note={plural(data.revenus_actifs, "actif", "actifs")}
        />
        <Metric
          label="À venir sur 30 jours"
          value={signedEuro(data.a_venir_30j)}
          note={plural(data.echeances_30j, "échéance", "échéances")}
          negative={data.a_venir_30j < 0}
        />
      </div>

      <Section
        title="Abonnements et récurrents"
        note={
          data.suggestions > 0
            ? `${plural(data.suggestions, "suggestion attend", "suggestions attendent")} votre décision : ✓ pour confirmer, × pour ignorer.`
            : undefined
        }
      >
        <div className="mb-6 flex flex-wrap gap-3">
          <Quiet onClick={detect} disabled={busy}>
            {busy ? "Détection…" : "Détecter"}
          </Quiet>
          {editing !== "new" && <Button onClick={() => setEditing("new")}>Ajouter</Button>}
        </div>
        {message && (
          <div className="mb-6">
            <Notice>{message}</Notice>
          </div>
        )}
        {editing === "new" && (
          <div className="mb-6">
            <SeriesForm
              categories={categories}
              initial={emptyDraft()}
              save={(draft) => act(() => api.createSeries(draft))}
              cancel={() => setEditing(null)}
            />
          </div>
        )}

        {data.series.length === 0 ? (
          <p className="max-w-[65ch] text-muted">
            Aucun récurrent pour l'instant. « Détecter » cherche les paiements par carte et les
            virements qui reviennent à intervalle régulier ; « Ajouter » en saisit un à la main,
            par exemple un salaire versé sur un autre compte.
          </p>
        ) : (
          <ul className="border-t border-line">
            {data.series.map((s) =>
              editing === s.id ? (
                <li key={s.id} className="border-b border-line py-5">
                  <SeriesForm
                    categories={categories}
                    initial={{
                      label: s.libelle,
                      direction: s.sens,
                      cadence: s.cadence,
                      amount: String(Math.abs(s.montant)).replace(".", ","),
                      next_date: s.prochaine_date ?? today(),
                      category_id: s.categorie,
                    }}
                    save={(draft) => act(() => api.updateSeries(s.id, draft))}
                    cancel={() => setEditing(null)}
                  />
                </li>
              ) : (
                <SeriesRow
                  key={s.id}
                  series={s}
                  edit={() => setEditing(s.id)}
                  status={(status) => act(() => api.setSeriesStatus(s.id, status))}
                  remove={() => {
                    if (window.confirm(`Supprimer « ${s.libelle} » ?`)) act(() => api.deleteSeries(s.id));
                  }}
                />
              ),
            )}
          </ul>
        )}
      </Section>

      <Section title="Échéances des 30 prochains jours">
        {data.echeances.length === 0 ? (
          <p className="text-muted">Aucune échéance confirmée dans les 30 prochains jours.</p>
        ) : (
          <ul className="max-w-xl border-t border-line text-sm">
            {data.echeances.map((e) => (
              <li
                key={`${e.serie}-${e.date}`}
                className="flex items-baseline justify-between gap-4 border-b border-line py-2"
              >
                <span>
                  <span className="num text-muted">{date(e.date)}</span> · {e.libelle}
                </span>
                <Amount value={e.montant} />
              </li>
            ))}
          </ul>
        )}
      </Section>
    </>
  );
}

function Metric({
  label,
  value,
  unit,
  note,
  negative,
}: {
  label: string;
  value: string;
  unit?: string;
  note: string;
  negative?: boolean;
}) {
  return (
    <div className="rounded-xl border border-line bg-surface p-5">
      <p className="text-sm text-muted">{label}</p>
      <p className="mt-2">
        <span className={`num font-display text-2xl ${negative ? "text-loss" : ""}`}>{value}</span>
        {unit && <span className="ml-2 text-sm text-muted">{unit}</span>}
      </p>
      <p className="mt-1 text-sm text-muted">{note}</p>
    </div>
  );
}

function Amount({ value }: { value: number }) {
  return <span className="num font-medium whitespace-nowrap">{signedEuro(value)}</span>;
}

function Tag({ children }: { children: ReactNode }) {
  return (
    <span className="rounded border border-line bg-paper px-2 py-0.5 text-xs text-muted">
      {children}
    </span>
  );
}

function IconButton({
  label,
  onClick,
  children,
}: {
  label: string;
  onClick: () => void;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={label}
      title={label}
      className="rounded-md px-2 py-1 text-muted hover:bg-accent-soft hover:text-ink"
    >
      {children}
    </button>
  );
}

function SeriesRow({
  series: s,
  edit,
  status,
  remove,
}: {
  series: Series;
  edit: () => void;
  status: (status: SeriesStatus) => void;
  remove: () => void;
}) {
  const timing = s.statut === "confirme" ? TIMING[s.echeance] : null;
  const rise = s.montant_precedent != null && Math.abs(s.montant) > Math.abs(s.montant_precedent);
  return (
    <li
      className={`grid grid-cols-[2rem_minmax(0,1fr)] gap-x-4 gap-y-2 border-b border-line py-5 sm:grid-cols-[2rem_minmax(0,1fr)_auto] ${s.statut === "ignore" ? "opacity-60" : ""}`}
    >
      <span
        aria-label={s.sens === "depense" ? "Dépense" : "Revenu"}
        className="mt-0.5 text-lg text-muted"
      >
        {s.sens === "depense" ? "↗" : "↙"}
      </span>
      <div>
        <p className="flex flex-wrap items-center gap-2">
          <span className="font-medium">{s.libelle}</span>
          {timing && <Tag>{timing}</Tag>}
          {s.statut === "suggere" && <Tag>Suggéré</Tag>}
          {s.statut === "ignore" && <Tag>Ignoré</Tag>}
          {s.variable && <Tag>Montant variable</Tag>}
          {s.origine === "manuel" && <Tag>Saisi à la main</Tag>}
        </p>
        <p className="mt-1 text-sm text-muted">
          {s.cadence_libelle}
          {s.prochaine_date && <> · Prochaine le {date(s.prochaine_date)}</>}
          {s.variable && s.montant_min != null && s.montant_max != null && (
            <>
              {" "}
              · de {euro(s.montant_min)} à {euro(s.montant_max)}
            </>
          )}
        </p>
        {s.confirme_auto && s.confiance != null && (
          <p className="text-sm text-muted">
            Confirmé automatiquement ({Math.round(s.confiance * 100)} % de confiance)
          </p>
        )}
        {s.statut === "suggere" && s.confiance != null && (
          <p className="text-sm text-muted">
            {plural(s.occurrences, "paiement", "paiements")} vus, {Math.round(s.confiance * 100)} %
            de confiance
          </p>
        )}
        {s.montant_precedent != null && (
          <p className={`mt-1 text-sm ${rise && s.sens === "depense" ? "text-loss" : ""}`}>
            {rise ? "Hausse" : "Baisse"} : de {euro(Math.abs(s.montant_precedent))} à{" "}
            {euro(Math.abs(s.montant))}
            {s.hausse_le && <> le {date(s.hausse_le)}</>}
          </p>
        )}
      </div>
      <div className="col-start-2 flex items-center gap-1 sm:col-start-3 sm:row-start-1 sm:self-center">
        <span className="mr-2">
          <Amount value={s.montant} />
        </span>
        {s.statut !== "confirme" && (
          <IconButton label={`Confirmer « ${s.libelle} »`} onClick={() => status("confirme")}>
            ✓
          </IconButton>
        )}
        {s.statut !== "ignore" && (
          <IconButton label={`Ignorer « ${s.libelle} »`} onClick={() => status("ignore")}>
            ×
          </IconButton>
        )}
        <IconButton label={`Modifier « ${s.libelle} »`} onClick={edit}>
          ✎
        </IconButton>
        <IconButton label={`Supprimer « ${s.libelle} »`} onClick={remove}>
          🗑
        </IconButton>
      </div>
    </li>
  );
}

function SeriesForm({
  initial,
  categories,
  save,
  cancel,
}: {
  initial: SeriesDraft;
  categories: Category[];
  save: (draft: SeriesDraft) => void;
  cancel: () => void;
}) {
  const [draft, setDraft] = useState(initial);
  return (
    <form
      aria-label="Récurrent"
      className="max-w-3xl rounded-xl border border-line bg-surface p-5"
      onSubmit={(e) => {
        e.preventDefault();
        save(draft);
      }}
    >
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Libellé">
          <input
            required
            value={draft.label}
            onChange={(e) => setDraft({ ...draft, label: e.target.value })}
            className={`${inputClass} w-full`}
          />
        </Field>
        <Field label="Sens">
          <select
            value={draft.direction}
            onChange={(e) =>
              setDraft({ ...draft, direction: e.target.value as SeriesDraft["direction"] })
            }
            className={`${inputClass} w-full`}
          >
            <option value="depense">Dépense</option>
            <option value="revenu">Revenu</option>
          </select>
        </Field>
        <Field label="Montant (€)" hint="Toujours positif ; le sens dit si c'est une dépense.">
          <input
            required
            inputMode="decimal"
            value={draft.amount}
            onChange={(e) => setDraft({ ...draft, amount: e.target.value })}
            className={`${inputClass} num w-full`}
          />
        </Field>
        <Field label="Cadence">
          <select
            value={draft.cadence}
            onChange={(e) => setDraft({ ...draft, cadence: e.target.value as Cadence })}
            className={`${inputClass} w-full`}
          >
            {CADENCES.map((c) => (
              <option key={c.id} value={c.id}>
                {c.label}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Prochaine échéance">
          <input
            required
            type="date"
            value={draft.next_date}
            onChange={(e) => setDraft({ ...draft, next_date: e.target.value })}
            className={`${inputClass} num w-full`}
          />
        </Field>
        <Field label="Catégorie" hint="Les paiements de ce récurrent la prennent, sauf règle ou choix">
          <select
            value={draft.category_id ?? ""}
            onChange={(e) =>
              setDraft({ ...draft, category_id: e.target.value ? Number(e.target.value) : null })
            }
            className={`${inputClass} w-full`}
          >
            <option value="">Aucune</option>
            {categories
              .filter((c) => !c.archivee)
              .map((c) => (
                <option key={c.id} value={c.id}>
                  {c.nom}
                </option>
              ))}
          </select>
        </Field>
      </div>
      <div className="mt-5 flex flex-wrap gap-3">
        <button
          type="submit"
          className="rounded-lg bg-accent px-4 py-2 text-sm text-paper font-semibold hover:opacity-90"
        >
          Enregistrer
        </button>
        <Quiet onClick={cancel}>Annuler</Quiet>
      </div>
    </form>
  );
}
