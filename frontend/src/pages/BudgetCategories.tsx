import { useEffect, useState } from "react";
import {
  api,
  type BudgetMonth,
  type BudgetTransaction,
  type BudgetTransactions,
  type Category,
  type CategoryRule,
  type Family,
} from "../api";
import { Field, Notice, Quiet, Section, TableWrap, inputClass } from "../components/ui";
import { date, euro, plural, signedEuro, today } from "../format";

const FAMILIES: Record<Family | "a_categoriser", string> = {
  depense: "Dépenses",
  revenu: "Revenus",
  investissement: "Investissement",
  interne: "Mouvements internes",
  a_categoriser: "À catégoriser",
};

const ORIGINS: Record<string, string> = {
  manuel: "choisie à la main",
  assistant: "proposée par l'assistant",
  regle: "règle",
  recurrent: "récurrent",
  mcc: "code commerçant",
  type: "type d'opération",
};

const thisMonth = () => today().slice(0, 7);

function CategorySelect({
  categories,
  value,
  onChange,
  label,
  empty = "Aucune",
}: {
  categories: Category[];
  value: number | null;
  onChange: (id: number | null) => void;
  label: string;
  empty?: string;
}) {
  return (
    <select
      aria-label={label}
      value={value ?? ""}
      onChange={(e) => onChange(e.target.value ? Number(e.target.value) : null)}
      className={`${inputClass} max-w-[14rem]`}
    >
      <option value="">{empty}</option>
      {(Object.keys(FAMILIES) as (Family | "a_categoriser")[])
        .filter((f) => f !== "a_categoriser")
        .map((family) => (
          <optgroup key={family} label={FAMILIES[family]}>
            {categories
              .filter((c) => c.famille === family && (!c.archivee || c.id === value))
              .map((c) => (
                <option key={c.id} value={c.id}>
                  {c.parent ? "— " : ""}
                  {c.nom}
                </option>
              ))}
          </optgroup>
        ))}
    </select>
  );
}

// --------------------------------------------------------------------------
// Transactions, and the inbox of those left to categorise.
// --------------------------------------------------------------------------

export function TransactionsTab({
  categories,
  changed,
  inbox = false,
}: {
  categories: Category[];
  changed: () => void;
  inbox?: boolean;
}) {
  const [month, setMonth] = useState(thisMonth());
  const [category, setCategory] = useState<number | null>(null);
  const [query, setQuery] = useState("");
  const [account, setAccount] = useState("");
  const [data, setData] = useState<BudgetTransactions | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [learn, setLearn] = useState(true);

  const load = () =>
    api
      .budgetTransactions(
        inbox
          ? { a_categoriser: true }
          : {
              mois: month,
              categorie: category ?? undefined,
              q: query.trim() || undefined,
              compte: account || undefined,
            },
      )
      .then((d) => {
        setData(d);
        setError(null);
      })
      .catch((e: Error) => setError(e.message));
  useEffect(() => {
    load();
  }, [month, category, query, account, inbox]);

  const act = async (action: () => Promise<string | null>) => {
    try {
      setMessage(await action());
      await load();
      changed();
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const choose = (t: BudgetTransaction, id: number | null) =>
    act(async () => {
      const result = await api.setTransactionCategory(t.id, id, learn && id !== null);
      if (result.regle) {
        return `Règle créée pour « ${t.libelle} » : ${plural(result.regle.transactions, "autre transaction rangée", "autres transactions rangées")}.`;
      }
      return null;
    });

  return (
    <>
      {inbox ? (
        <p className="mb-6 max-w-[70ch] text-sm text-muted">
          Les transactions qu'aucune règle, aucun récurrent ni aucun code commerçant ne range. Pour
          des propositions, demandez à l'assistant : « propose des catégories pour mes transactions à
          catégoriser » ; elles s'affichent ici, à accepter (✓) ou refuser (×).
        </p>
      ) : (
        <div className="mb-6 flex flex-wrap items-end gap-4">
          <Field label="Mois">
            <input
              type="month"
              value={month}
              onChange={(e) => setMonth(e.target.value || thisMonth())}
              className={`${inputClass} num`}
            />
          </Field>
          <Field label="Catégorie">
            <CategorySelect
              categories={categories}
              value={category}
              onChange={setCategory}
              label="Filtrer par catégorie"
              empty="Toutes"
            />
          </Field>
          <Field label="Compte">
            <select
              value={account}
              onChange={(e) => setAccount(e.target.value)}
              className={inputClass}
            >
              <option value="">Tous</option>
              <option value="CIC">CIC compte courant</option>
              <option value="LIVRET">CIC Livret Jeune</option>
              <option value="CTO">Trade Republic, compte-titres</option>
              <option value="PEA">Trade Republic, PEA</option>
            </select>
          </Field>
          <Field label="Recherche">
            <input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              className={inputClass}
            />
          </Field>
        </div>
      )}

      <label className="mb-4 flex items-center gap-2 text-sm">
        <input type="checkbox" checked={learn} onChange={(e) => setLearn(e.target.checked)} />
        Quand je choisis une catégorie, créer une règle pour ce libellé (les choix faits à la main ne
        sont jamais modifiés)
      </label>

      {error && (
        <div className="mb-4">
          <Notice tone="error">{error}</Notice>
        </div>
      )}
      {message && (
        <div className="mb-4">
          <Notice>{message}</Notice>
        </div>
      )}

      {data &&
        (data.transactions.length === 0 ? (
          <p className="text-muted">
            {inbox ? "Rien à catégoriser." : "Aucune transaction pour ces critères."}
          </p>
        ) : (
          <>
            <p className="mb-3 text-sm text-muted">
              {plural(data.nombre, "transaction", "transactions")} · entrées{" "}
              {signedEuro(data.entrees)} · sorties {signedEuro(data.sorties)}
            </p>
            <TableWrap>
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-line text-left text-muted">
                    <th className="py-2 pr-3 font-normal">Date</th>
                    <th className="py-2 pr-3 font-normal">Libellé</th>
                    <th className="py-2 pr-3 text-right font-normal">Montant</th>
                    <th className="py-2 font-normal">Catégorie</th>
                  </tr>
                </thead>
                <tbody>
                  {data.transactions.map((t) => (
                    <tr key={t.id} className="border-b border-line align-top">
                      <td className="num py-2 pr-3 whitespace-nowrap text-muted">{date(t.date)}</td>
                      <td className="py-2 pr-3">
                        {t.libelle}
                        <span className="block text-xs text-muted">
                          {t.type}
                          {t.mcc && ` · MCC ${t.mcc}`}
                        </span>
                      </td>
                      <td className="num py-2 pr-3 text-right whitespace-nowrap">
                        {signedEuro(t.montant)}
                      </td>
                      <td className="py-2">
                        <CategorySelect
                          categories={categories}
                          value={t.categorie}
                          onChange={(id) => choose(t, id)}
                          label={`Catégorie de « ${t.libelle} »`}
                          empty="À catégoriser"
                        />
                        {t.origine && (
                          <span className="mt-1 block text-xs text-muted">{ORIGINS[t.origine]}</span>
                        )}
                        {t.proposition && (
                          <span className="mt-1 flex items-center gap-2 text-xs">
                            <span>
                              L'assistant propose <strong>{t.proposition_nom}</strong>
                            </span>
                            <button
                              type="button"
                              aria-label={`Accepter ${t.proposition_nom} pour « ${t.libelle} »`}
                              className="rounded px-1.5 text-accent hover:bg-accent-soft"
                              onClick={() =>
                                act(async () => {
                                  await api.acceptSuggestion(t.id);
                                  return null;
                                })
                              }
                            >
                              ✓
                            </button>
                            <button
                              type="button"
                              aria-label={`Refuser la proposition pour « ${t.libelle} »`}
                              className="rounded px-1.5 text-muted hover:bg-accent-soft"
                              onClick={() =>
                                act(async () => {
                                  await api.refuseSuggestion(t.id);
                                  return null;
                                })
                              }
                            >
                              ×
                            </button>
                          </span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </TableWrap>
          </>
        ))}
    </>
  );
}

// --------------------------------------------------------------------------
// The month by category.
// --------------------------------------------------------------------------

export function CategoriesTab() {
  const [month, setMonth] = useState(thisMonth());
  const [data, setData] = useState<BudgetMonth | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .budgetMonth(month)
      .then((d) => {
        setData(d);
        setError(null);
      })
      .catch((e: Error) => setError(e.message));
  }, [month]);

  return (
    <>
      <div className="mb-6">
        <Field label="Mois">
          <input
            type="month"
            value={month}
            onChange={(e) => setMonth(e.target.value || thisMonth())}
            className={`${inputClass} num`}
          />
        </Field>
      </div>
      {error && <Notice tone="error">{error}</Notice>}
      {data && (
        <>
          <div className="mb-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {(["depense", "revenu", "investissement", "interne"] as Family[]).map((f) => (
              <div key={f} className="rounded-xl border border-line bg-surface p-4">
                <p className="text-sm text-muted">{FAMILIES[f]}</p>
                <p className="num mt-1 font-display text-xl">
                  {signedEuro(data.familles[f].montant)}
                </p>
                <p className="num text-xs text-muted">
                  mois précédent : {signedEuro(data.familles[f].mois_precedent)}
                </p>
              </div>
            ))}
          </div>
          {(["depense", "revenu", "investissement", "a_categoriser"] as const).map((family) => {
            const rows = data.categories.filter((r) => r.famille === family);
            if (rows.length === 0) return null;
            const widest = Math.max(
              ...rows.map((r) => Math.max(Math.abs(r.montant), Math.abs(r.mois_precedent))),
              1,
            );
            return (
              <Section
                key={family}
                title={FAMILIES[family]}
                note="Barre pleine : ce mois-ci ; barre fine : le mois précédent. Les valeurs sont écrites à droite."
              >
                <ul className="max-w-3xl space-y-3 text-sm">
                  {rows.map((r) => (
                    <li
                      key={r.categorie ?? "none"}
                      className="grid grid-cols-[9rem_minmax(0,1fr)_auto] items-center gap-3"
                    >
                      <span className="truncate">{r.nom}</span>
                      <span aria-hidden="true" className="block">
                        <span
                          className="block h-3 rounded-sm bg-accent"
                          style={{ width: `${(Math.abs(r.montant) / widest) * 100}%` }}
                        />
                        <span
                          className="mt-1 block h-1 rounded-sm bg-muted"
                          style={{ width: `${(Math.abs(r.mois_precedent) / widest) * 100}%` }}
                        />
                      </span>
                      <span className="num text-right whitespace-nowrap">
                        {euro(r.montant)}
                        <span className="block text-xs text-muted">{euro(r.mois_precedent)}</span>
                      </span>
                    </li>
                  ))}
                </ul>
              </Section>
            );
          })}
        </>
      )}
    </>
  );
}

// --------------------------------------------------------------------------
// Categories and rules.
// --------------------------------------------------------------------------

export function ManageTab({ categories, changed }: { categories: Category[]; changed: () => void }) {
  const [rules, setRules] = useState<CategoryRule[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [family, setFamily] = useState<Family>("depense");
  const [parent, setParent] = useState<number | null>(null);
  const [rule, setRule] = useState({ type: "contient", motif: "", categorie: null as number | null });
  const [preview, setPreview] = useState<{ nombre: number; exemples: { date: string; libelle: string; montant: number }[] } | null>(null);

  const loadRules = () => api.categoryRules().then(setRules).catch((e: Error) => setError(e.message));
  useEffect(() => {
    loadRules();
  }, []);
  useEffect(() => {
    if (rule.motif.trim().length < 2) {
      setPreview(null);
      return;
    }
    const timer = window.setTimeout(
      () => api.previewCategoryRule(rule).then(setPreview).catch(() => setPreview(null)),
      300,
    );
    return () => window.clearTimeout(timer);
  }, [rule.type, rule.motif]);

  const act = async (action: () => Promise<unknown>) => {
    try {
      await action();
      setError(null);
      await loadRules();
      changed();
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const parents = categories.filter((c) => c.famille === family && !c.parent && !c.archivee);

  return (
    <>
      {error && (
        <div className="mb-6">
          <Notice tone="error">{error}</Notice>
        </div>
      )}

      <Section
        title="Règles"
        note="Une règle range les transactions dont le libellé correspond, passées et à venir, sauf celles choisies à la main. La priorité la plus haute l'emporte, puis le motif le plus long."
      >
        <form
          className="mb-6 flex flex-wrap items-end gap-3"
          onSubmit={(e) => {
            e.preventDefault();
            if (rule.categorie == null) return;
            act(async () => {
              await api.createCategoryRule({ ...rule, categorie: rule.categorie as number });
              setRule({ ...rule, motif: "" });
            });
          }}
        >
          <Field label="Le libellé">
            <select
              value={rule.type}
              onChange={(e) => setRule({ ...rule, type: e.target.value })}
              className={inputClass}
            >
              <option value="contient">contient</option>
              <option value="commence">commence par</option>
              <option value="egal">est exactement</option>
            </select>
          </Field>
          <Field label="Motif">
            <input
              required
              value={rule.motif}
              onChange={(e) => setRule({ ...rule, motif: e.target.value })}
              className={inputClass}
            />
          </Field>
          <Field label="Catégorie">
            <CategorySelect
              categories={categories}
              value={rule.categorie}
              onChange={(id) => setRule({ ...rule, categorie: id })}
              label="Catégorie de la règle"
              empty="Choisir…"
            />
          </Field>
          <button
            type="submit"
            disabled={rule.categorie == null}
            className="rounded-lg bg-accent px-4 py-2 text-sm text-paper font-semibold hover:opacity-90 disabled:opacity-50"
          >
            Créer la règle
          </button>
        </form>
        {preview && (
          <p className="mb-6 text-sm text-muted">
            Cette règle rangerait {plural(preview.nombre, "transaction", "transactions")}
            {preview.exemples.length > 0 &&
              ` : ${preview.exemples.map((x) => `${x.libelle} (${date(x.date)}, ${signedEuro(x.montant)})`).join(" ; ")}`}
            .
          </p>
        )}
        {rules.length === 0 ? (
          <p className="text-muted">Aucune règle pour l'instant.</p>
        ) : (
          <ul className="max-w-3xl border-t border-line text-sm">
            {rules.map((r) => (
              <li key={r.id} className="flex items-baseline justify-between gap-4 border-b border-line py-2">
                <span>
                  libellé {r.type === "contient" ? "contient" : r.type === "commence" ? "commence par" : "est exactement"}{" "}
                  « {r.motif} » → <strong>{r.categorie_nom}</strong>
                  {r.priorite !== 0 && <span className="text-muted"> · priorité {r.priorite}</span>}
                  {r.origine === "appris" && <span className="text-muted"> · apprise</span>}
                </span>
                <Quiet onClick={() => act(() => api.deleteCategoryRule(r.id))}>Supprimer</Quiet>
              </li>
            ))}
          </ul>
        )}
      </Section>

      <Section title="Catégories" note="Archiver une catégorie la retire des choix sans rien effacer : les transactions gardent son nom.">
        <form
          className="mb-6 flex flex-wrap items-end gap-3"
          onSubmit={(e) => {
            e.preventDefault();
            act(async () => {
              await api.createCategory({ nom: name, famille: family, parent });
              setName("");
            });
          }}
        >
          <Field label="Nom">
            <input required value={name} onChange={(e) => setName(e.target.value)} className={inputClass} />
          </Field>
          <Field label="Famille">
            <select
              value={family}
              onChange={(e) => {
                setFamily(e.target.value as Family);
                setParent(null);
              }}
              className={inputClass}
            >
              {(["depense", "revenu", "investissement", "interne"] as Family[]).map((f) => (
                <option key={f} value={f}>
                  {FAMILIES[f]}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Dans">
            <select
              value={parent ?? ""}
              onChange={(e) => setParent(e.target.value ? Number(e.target.value) : null)}
              className={inputClass}
            >
              <option value="">(catégorie principale)</option>
              {parents.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.nom}
                </option>
              ))}
            </select>
          </Field>
          <button
            type="submit"
            className="rounded-lg bg-accent px-4 py-2 text-sm text-paper font-semibold hover:opacity-90"
          >
            Ajouter
          </button>
        </form>
        <ul className="grid max-w-4xl gap-x-8 sm:grid-cols-2">
          {categories.map((c) => (
            <li key={c.id} className="flex items-center justify-between gap-3 border-b border-line py-2 text-sm">
              <span className={c.archivee ? "text-muted line-through" : ""}>
                {c.parent ? "— " : ""}
                {c.nom} <span className="text-xs text-muted">{FAMILIES[c.famille]}</span>
              </span>
              <span className="flex gap-2">
                <button
                  type="button"
                  className="text-accent hover:underline"
                  onClick={() => {
                    const next = window.prompt("Nouveau nom", c.nom);
                    if (next && next.trim()) act(() => api.updateCategory(c.id, { nom: next.trim() }));
                  }}
                >
                  Renommer
                </button>
                <button
                  type="button"
                  className="text-accent hover:underline"
                  onClick={() => act(() => api.updateCategory(c.id, { archivee: !c.archivee }))}
                >
                  {c.archivee ? "Rétablir" : "Archiver"}
                </button>
              </span>
            </li>
          ))}
        </ul>
      </Section>
    </>
  );
}
