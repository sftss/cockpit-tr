import { useEffect, useState } from "react";
import { api, type Envelope, type Envelopes } from "../api";
import { Field, Notice, Quiet, Section, inputClass } from "../components/ui";
import { euro, today } from "../format";

const thisMonth = () => today().slice(0, 7);
const pct = (value: number) => `${Math.round(value * 100)} %`;
const monthName = (month: string) =>
  new Intl.DateTimeFormat("fr-FR", { month: "long", year: "numeric" }).format(
    new Date(`${month}-15T12:00:00`),
  );

/** Monthly envelopes: a cap for spending, a target for investment. Nothing is blocked. */
export function EnvelopesTab() {
  const [month, setMonth] = useState(thisMonth());
  const [data, setData] = useState<Envelopes | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [editing, setEditing] = useState<number | null>(null);
  const [amount, setAmount] = useState("");
  const [hint, setHint] = useState<string | null>(null);
  const [adding, setAdding] = useState<number | null>(null);

  const load = () =>
    api
      .envelopes(month)
      .then((d) => {
        setData(d);
        setError(null);
      })
      .catch((e: Error) => setError(e.message));
  useEffect(() => {
    load();
    setEditing(null);
  }, [month]);

  const open = async (categorie: number, current?: number) => {
    setEditing(categorie);
    setAmount(current != null ? String(current).replace(".", ",") : "");
    setHint(null);
    try {
      const s = await api.envelopeSuggestion(categorie, month);
      setHint(
        `Moyenne de ${s.mois.map(monthName).join(", ")} : ${euro(s.montant)}.`,
      );
      if (current == null) setAmount(String(s.montant).replace(".", ","));
    } catch {
      setHint(null);
    }
  };

  const act = async (action: () => Promise<unknown>) => {
    try {
      await action();
      setEditing(null);
      setAdding(null);
      await load();
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const form = (categorie: number) => (
    <form
      className="mt-3 flex flex-wrap items-end gap-3"
      onSubmit={(e) => {
        e.preventDefault();
        act(() => api.setEnvelope(categorie, amount, month));
      }}
    >
      <Field label={`Montant mensuel à partir de ${monthName(month)}`} hint={hint ?? undefined}>
        <input
          required
          inputMode="decimal"
          value={amount}
          onChange={(e) => setAmount(e.target.value)}
          className={`${inputClass} num w-32`}
        />
      </Field>
      <button
        type="submit"
        className="rounded-md bg-accent px-4 py-2 text-sm font-medium text-surface hover:opacity-90"
      >
        Enregistrer
      </button>
      <Quiet onClick={() => setEditing(null)}>Annuler</Quiet>
    </form>
  );

  if (!data) return error ? <Notice tone="error">{error}</Notice> : null;
  const spending = data.enveloppes.filter((e) => e.famille === "depense");
  const investing = data.enveloppes.filter((e) => e.famille === "investissement");
  return (
    <>
      <p className="mb-6 max-w-[70ch] text-sm text-muted">
        Un montant par mois et par catégorie : un plafond pour une dépense, un objectif pour
        l'investissement. Chaque mois repart de zéro. Une enveloppe couvre les sous-catégories de
        sa catégorie. Rien n'est bloqué : un dépassement s'affiche, c'est tout.
      </p>

      <div className="mb-8 flex flex-wrap items-end gap-6">
        <Field label="Mois">
          <input
            type="month"
            value={month}
            onChange={(e) => setMonth(e.target.value || thisMonth())}
            className={`${inputClass} num`}
          />
        </Field>
        {month === thisMonth() && (
          <p className="text-sm text-muted">{pct(data.part_du_mois)} du mois écoulé.</p>
        )}
      </div>

      {error && (
        <div className="mb-6">
          <Notice tone="error">{error}</Notice>
        </div>
      )}

      {spending.length > 0 && (
        <div className="mb-8 grid gap-4 sm:grid-cols-3">
          <Summary label="Plafonds du mois" value={euro(data.total_plafonds)} />
          <Summary label="Dépensé dans les enveloppes" value={euro(data.total_consomme)} />
          <Summary label="Dépensé hors enveloppes" value={euro(data.depenses_hors_enveloppes)} />
        </div>
      )}

      {[
        { title: "Dépenses", list: spending },
        { title: "Investissement", list: investing },
      ].map(
        ({ title, list }) =>
          list.length > 0 && (
            <Section key={title} title={title}>
              <ul className="grid gap-4 md:grid-cols-2">
                {list.map((e) => (
                  <li key={e.categorie} className="rounded-md border border-line bg-surface p-5">
                    <EnvelopeCard envelope={e} current={month === thisMonth()} />
                    {editing === e.categorie ? (
                      form(e.categorie)
                    ) : (
                      <div className="mt-4 flex flex-wrap gap-3 text-sm">
                        <button
                          type="button"
                          className="text-accent hover:underline"
                          onClick={() => open(e.categorie, e.montant)}
                        >
                          Changer le montant
                        </button>
                        <button
                          type="button"
                          className="text-accent hover:underline"
                          onClick={() => {
                            if (window.confirm(`Retirer l'enveloppe « ${e.nom} » à partir de ${monthName(month)} ?`))
                              act(() => api.removeEnvelope(e.categorie, month));
                          }}
                        >
                          Retirer
                        </button>
                      </div>
                    )}
                  </li>
                ))}
              </ul>
            </Section>
          ),
      )}

      {data.enveloppes.length === 0 && (
        <p className="mb-8 text-muted">Aucune enveloppe pour {monthName(month)}.</p>
      )}

      <Section title="Ajouter une enveloppe" note="Le montant proposé est la moyenne des trois mois complets précédents.">
        <div className="flex flex-wrap items-end gap-3">
          <Field label="Catégorie">
            <select
              value={adding ?? ""}
              onChange={(e) => {
                const id = e.target.value ? Number(e.target.value) : null;
                setAdding(id);
                if (id != null) open(id);
                else setEditing(null);
              }}
              className={inputClass}
            >
              <option value="">Choisir…</option>
              {(["depense", "investissement"] as const).map((family) => (
                <optgroup key={family} label={family === "depense" ? "Dépenses" : "Investissement"}>
                  {data.sans_enveloppe
                    .filter((c) => c.famille === family)
                    .map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.nom}
                      </option>
                    ))}
                </optgroup>
              ))}
            </select>
          </Field>
        </div>
        {adding != null && editing === adding && form(adding)}
      </Section>
    </>
  );
}

function Summary({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-md border border-line bg-surface p-4">
      <p className="text-sm text-muted">{label}</p>
      <p className="num mt-1 font-display text-xl">{value}</p>
    </div>
  );
}

function EnvelopeCard({ envelope: e, current }: { envelope: Envelope; current: boolean }) {
  const invest = e.famille === "investissement";
  const over = e.etat === "depasse";
  const width = Math.min(e.part, 1) * 100;
  const status = invest
    ? e.etat === "objectif_atteint"
      ? "Objectif atteint"
      : `${euro(e.restant)} pour atteindre l'objectif`
    : over
      ? `Dépassé de ${euro(-e.restant)}`
      : `${euro(e.restant)} restants`;
  return (
    <>
      <p className="flex items-baseline justify-between gap-3">
        <span className="font-medium">{e.nom}</span>
        <span className="num text-sm">
          {euro(e.consomme)} sur {euro(e.montant)}
        </span>
      </p>
      <div
        role="meter"
        aria-label={`${e.nom} : ${pct(e.part)} ${invest ? "de l'objectif" : "du plafond"}`}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round(e.part * 100)}
        className="relative mt-3 h-3 rounded-sm bg-line"
      >
        <div
          className={`h-3 rounded-sm ${over ? "bg-loss" : "bg-accent"}`}
          style={{ width: `${width}%` }}
        />
        {current && !invest && (
          <div
            aria-hidden="true"
            title="Part du mois écoulée"
            className="absolute -top-1 h-5 w-0.5 bg-ink"
            style={{ left: `${Math.min(e.part_du_mois, 1) * 100}%` }}
          />
        )}
      </div>
      <p className={`mt-2 text-sm ${over ? "text-loss" : "text-muted"}`}>
        {status} · {pct(e.part)} {invest ? "de l'objectif" : "du plafond"}
        {current && !invest && <> à {pct(e.part_du_mois)} du mois</>}
      </p>
    </>
  );
}
