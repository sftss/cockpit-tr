import { useEffect, useRef, useState } from "react";
import {
  api,
  type AssistantStatus,
  type AssistantTurn,
  type ContextDocument,
  type Conversation,
  type ConversationSummary,
  type MonthUsage,
} from "../api";
import { Markdown } from "../components/Markdown";
import { Button, Field, Notice, PageTitle, Quiet, Section, inputClass } from "../components/ui";
import { date, euro, number, percent } from "../format";

const SUGGESTIONS = [
  "Où en sont mes règles ce trimestre ?",
  "Quelles lignes sont à revérifier côté Halalitude ?",
  "Résume mes frais depuis l'ouverture, par trimestre.",
];

const dollars = (value: number) =>
  `${new Intl.NumberFormat("fr-FR", { minimumFractionDigits: 2, maximumFractionDigits: 4 }).format(value)} $`;

type Live = { question: string; text: string; activity: { label: string; writes?: boolean }[] };

export function Assistant() {
  const [status, setStatus] = useState<AssistantStatus | null>(null);
  const [threads, setThreads] = useState<ConversationSummary[]>([]);
  const [conversation, setConversation] = useState<Conversation | null>(null);
  const [live, setLive] = useState<Live | null>(null);
  const [draft, setDraft] = useState("");
  const [webSearch, setWebSearch] = useState(false);
  const [model, setModel] = useState("");
  const [error, setError] = useState<string | null>(null);
  const end = useRef<HTMLDivElement>(null);

  const loadThreads = () => api.conversations().then(setThreads).catch(() => setThreads([]));
  useEffect(() => {
    api
      .assistantStatus()
      .then((s) => {
        setStatus(s);
        setModel(s.default_model);
      })
      .catch((e: Error) => setError(e.message));
    loadThreads();
  }, []);
  useEffect(() => {
    end.current?.scrollIntoView({ block: "nearest" });
  }, [live?.text, live?.activity.length, conversation?.turns.length]);

  const open = async (id: number) => {
    setError(null);
    try {
      const loaded = await api.conversation(id);
      setConversation(loaded);
      setModel(loaded.model);
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const send = async (text: string) => {
    const question = text.trim();
    if (!question || live || !status) return;
    setError(null);
    setDraft("");
    try {
      const target = conversation ?? (await api.createConversation(model));
      setConversation(target);
      setLive({ question, text: "", activity: [] });
      await api.sendMessage(target.id, { text: question, web_search: webSearch, model }, (event) => {
        if (event.type === "text") {
          setLive((now) => now && { ...now, text: now.text + event.text });
        } else if (event.type === "activity") {
          setLive((now) => now && { ...now, activity: [...now.activity, event] });
        } else if (event.type === "error") {
          setError(event.message);
        } else {
          if (event.conversation) setConversation(event.conversation);
          setStatus((now) => now && { ...now, month: event.month });
        }
      });
    } catch (e) {
      setError((e as Error).message);
      setDraft(question);
    } finally {
      setLive(null);
      loadThreads();
    }
  };

  const remove = async (id: number) => {
    await api.deleteConversation(id).catch(() => undefined);
    if (conversation?.id === id) setConversation(null);
    loadThreads();
  };

  if (!status) return error ? <Notice tone="error">{error}</Notice> : null;

  const turns = conversation?.turns ?? [];
  return (
    <>
      <PageTitle lead="L'assistant lit les données locales à la demande et ne passe aucun ordre. Chaque question envoie à l'API d'Anthropic les données de portefeuille utiles à la réponse ; l'or physique n'en fait jamais partie.">
        Assistant
      </PageTitle>

      {!status.configured ? (
        <KeySetup onSaved={setStatus} />
      ) : (
        <div className="grid gap-5 lg:grid-cols-[250px_minmax(0,1fr)]">
          <nav aria-label="Discussions" className="flex flex-col gap-4 self-start rounded-xl border border-line bg-surface p-3 text-[13px]">
            <button
              type="button"
              onClick={() => {
                setConversation(null);
                setError(null);
              }}
              className="rounded-lg border border-line bg-surface-2 px-3 py-2 text-left font-semibold hover:border-accent hover:text-accent"
            >
              + Nouvelle discussion
            </button>
            <p className="px-1 text-[11px] font-semibold tracking-wide text-muted uppercase">Récentes</p>
            <ul className="-mt-2 max-h-[50vh] overflow-y-auto">
              {threads.map((thread) => (
                <li
                  key={thread.id}
                  className={`group flex items-start gap-2 rounded-lg px-2 py-2 ${
                    conversation?.id === thread.id ? "bg-surface-2" : "hover:bg-surface-2"
                  }`}
                >
                  <button
                    type="button"
                    onClick={() => open(thread.id)}
                    aria-current={conversation?.id === thread.id ? "true" : undefined}
                    className={`min-w-0 flex-1 truncate text-left hover:text-accent ${
                      conversation?.id === thread.id ? "font-medium" : ""
                    }`}
                    title={thread.title}
                  >
                    {thread.title}
                    <span className="block text-xs text-muted">{date(thread.updated_at)}</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => remove(thread.id)}
                    aria-label={`Supprimer la discussion « ${thread.title} »`}
                    className="text-xs text-faint hover:text-loss"
                  >
                    ×
                  </button>
                </li>
              ))}
            </ul>
            <Month usage={status.month} />
          </nav>

          <section className="flex min-w-0 flex-col rounded-xl border border-line bg-surface p-5">
            {turns.length === 0 && !live && (
              <div className="mb-8">
                <p className="max-w-[60ch] text-muted">
                  Une question sur le portefeuille, les règles, la Halalitude, la feuille de route
                  ou une fiche du jour. Par exemple :
                </p>
                <ul className="mt-3 space-y-2">
                  {SUGGESTIONS.map((suggestion) => (
                    <li key={suggestion}>
                      <button
                        type="button"
                        onClick={() => send(suggestion)}
                        className="text-left text-accent underline decoration-line underline-offset-4 hover:decoration-accent"
                      >
                        {suggestion}
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            )}

            <ol className="space-y-8">
              {turns.map((turn, index) =>
                turn.role === "user" ? (
                  <li key={index}>
                    <Question text={turn.text} />
                  </li>
                ) : (
                  <li key={index}>
                    <Answer turn={turn} models={status.models} />
                  </li>
                ),
              )}
              {live && (
                <>
                  <li>
                    <Question text={live.question} />
                  </li>
                  <li aria-live="polite">
                    <Activity items={live.activity.map((a) => ({ ...a, writes: !!a.writes }))} />
                    {live.text ? (
                      <Markdown text={live.text} />
                    ) : (
                      <p className="text-muted">L'assistant réfléchit…</p>
                    )}
                  </li>
                </>
              )}
            </ol>
            <div ref={end} />

            {error && (
              <div className="mt-6">
                <Notice tone="error">{error}</Notice>
              </div>
            )}

            <form
              className="mt-6 border-t border-line-soft pt-4"
              onSubmit={(e) => {
                e.preventDefault();
                send(draft);
              }}
            >
              <textarea
                aria-label="Message à l'assistant"
                rows={3}
                value={draft}
                placeholder="Écrire une question. Entrée pour envoyer, Maj + Entrée pour aller à la ligne."
                onChange={(e) => setDraft(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    send(draft);
                  }
                }}
                className={`${inputClass} w-full px-3 py-2`}
              />
              <div className="mt-3 flex flex-wrap items-center gap-x-6 gap-y-3 text-sm">
                <button
                  type="submit"
                  disabled={!!live || !draft.trim()}
                  className="rounded-lg bg-accent px-4 py-2 text-paper font-semibold hover:opacity-90 disabled:opacity-50"
                >
                  {live ? "Réponse en cours…" : "Envoyer"}
                </button>
                <button
                  type="button"
                  aria-pressed={webSearch}
                  onClick={() => setWebSearch(!webSearch)}
                  title="0,01 $ par recherche"
                  className={`rounded-full border px-3 py-1.5 text-[13px] ${
                    webSearch ? "border-accent/40 bg-accent-soft text-accent" : "border-line text-muted hover:text-ink"
                  }`}
                >
                  Recherche web {webSearch ? "activée" : "désactivée"}
                </button>
                <label className="flex items-center gap-2">
                  <span className="text-muted">Modèle</span>
                  <select value={model} onChange={(e) => setModel(e.target.value)} className={inputClass}>
                    {status.models.map((m) => (
                      <option key={m.id} value={m.id}>
                        {m.label}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
            </form>
          </section>
        </div>
      )}

      <div className="mt-14">
        <Settings status={status} onChange={setStatus} />
      </div>
    </>
  );
}

function Question({ text }: { text: string }) {
  return (
    <p className="ml-auto max-w-[70ch] whitespace-pre-wrap rounded-xl border border-line bg-surface-2 px-4 py-3">
      {text}
    </p>
  );
}

function Activity({ items }: { items: { label: string; writes: boolean }[] }) {
  if (items.length === 0) return null;
  return (
    <ul className="mb-3 flex flex-wrap gap-1.5 text-xs">
      {items.map((item, index) => (
        <li
          key={index}
          className={`rounded-full border px-2.5 py-0.5 ${
            item.writes ? "border-accent/40 bg-accent-soft text-accent" : "border-line text-muted"
          }`}
        >
          {item.writes ? "✎" : "⌕"} {item.label}
        </li>
      ))}
    </ul>
  );
}

function Answer({ turn, models }: { turn: AssistantTurn; models: { id: string; label: string }[] }) {
  const label = models.find((m) => m.id === turn.model)?.label ?? turn.model ?? "";
  return (
    <div>
      <Activity items={turn.activity} />
      <Markdown text={turn.text} />
      {turn.sources.length > 0 && (
        <div className="mt-3 text-sm">
          <p className="text-muted">Sources</p>
          <ul>
            {turn.sources.map((source) => (
              <li key={source.url}>
                <a
                  className="text-accent underline underline-offset-4"
                  href={source.url}
                  target="_blank"
                  rel="noreferrer noopener"
                >
                  {source.title || source.url}
                </a>
              </li>
            ))}
          </ul>
        </div>
      )}
      <p className="num mt-3 text-xs text-muted">
        {label}, {number(turn.usage.tokens_in)} tokens lus, {number(turn.usage.tokens_out)} écrits
        {turn.usage.web_searches > 0 && `, ${turn.usage.web_searches} recherches web`}, environ{" "}
        {dollars(turn.usage.cost_usd)}
      </p>
    </div>
  );
}

/** Spending of the month against the budget: shown, never blocking. */
function Month({ usage }: { usage: MonthUsage }) {
  const near = usage.share_of_budget >= 0.8;
  const spent = usage.cost_eur != null ? euro(usage.cost_eur) : dollars(usage.cost_usd);
  return (
    <div className="rounded-lg border border-line-soft bg-surface-2 p-3 text-xs">
      <p className="flex justify-between">
        <span className="text-muted">Ce mois-ci</span>
        <span className={`num ${near ? "text-alert" : ""}`}>
          {spent} / {euro(usage.budget_eur)}
        </span>
      </p>
      <div aria-hidden="true" className="mt-2 h-1.5 overflow-hidden rounded-full bg-line">
        <div
          className={`h-full rounded-full ${near ? "bg-alert" : "bg-accent"}`}
          style={{ width: `${Math.min(usage.share_of_budget, 1) * 100}%` }}
        />
      </div>
      <p className="mt-2 text-muted">
        {percent(usage.share_of_budget)} du budget, {usage.calls} appels. Repère, rien n'est bloqué.
      </p>
    </div>
  );
}

function KeySetup({ onSaved }: { onSaved: (status: AssistantStatus) => void }) {
  const [provider, setProvider] = useState<"gemini" | "anthropic">("gemini");
  const [key, setKey] = useState("");
  const [error, setError] = useState<string | null>(null);
  const save = async () => {
    try {
      setError(null);
      onSaved(await api.saveKey(key, provider));
      setKey("");
    } catch (e) {
      setError((e as Error).message);
    }
  };
  return (
    <Section
      title="Enregistrer une clé d'API"
      note="La clé se crée dans Google AI Studio (ou la console Anthropic). Chaque fournisseur a sa propre clé, rangée dans le gestionnaire d'identifiants de Windows : ni dans la base, ni dans un fichier."
    >
      <div className="flex flex-wrap items-end gap-3">
        <Field label="Fournisseur">
          <select
            value={provider}
            onChange={(e) => setProvider(e.target.value as "gemini" | "anthropic")}
            className={inputClass}
          >
            <option value="gemini">Google Gemini</option>
            <option value="anthropic">Anthropic (Claude)</option>
          </select>
        </Field>
        <Field label={provider === "gemini" ? "Clé d'API Gemini" : "Clé d'API Anthropic"}>
          <input
            type="password"
            autoComplete="off"
            value={key}
            onChange={(e) => setKey(e.target.value)}
            placeholder={provider === "gemini" ? "AQ.… ou AIza…" : "sk-ant-…"}
            className={`${inputClass} w-96 max-w-full`}
          />
        </Field>
        <Button onClick={save} disabled={!key.trim()}>
          Enregistrer la clé
        </Button>
      </div>
      {error && (
        <div className="mt-4">
          <Notice tone="error">{error}</Notice>
        </div>
      )}
    </Section>
  );
}

function Settings({
  status,
  onChange,
}: {
  status: AssistantStatus;
  onChange: (status: AssistantStatus) => void;
}) {
  const [budget, setBudget] = useState(String(status.month.budget_eur).replace(".", ","));
  const [geminiKey, setGeminiKey] = useState("");
  const [anthropicKey, setAnthropicKey] = useState("");
  const [docs, setDocs] = useState<ContextDocument[]>([]);
  const [editing, setEditing] = useState<{ title: string; content: string } | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadDocs = () => api.contextDocuments().then(setDocs).catch(() => setDocs([]));
  useEffect(() => {
    loadDocs();
  }, []);

  const act = async (action: () => Promise<unknown>) => {
    try {
      setError(null);
      await action();
    } catch (e) {
      setError((e as Error).message);
    }
  };

  return (
    <details>
      <summary className="cursor-pointer font-display text-xl">Réglages de l'assistant</summary>
      <div className="mt-6 space-y-8">
        {error && <Notice tone="error">{error}</Notice>}

        <div className="flex flex-wrap items-end gap-x-8 gap-y-4">
          <Field label="Modèle par défaut">
            <select
              value={status.default_model}
              onChange={(e) =>
                act(async () => onChange(await api.saveAssistantSettings({ model: e.target.value })))
              }
              className={inputClass}
            >
              {status.models.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.label}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Budget mensuel, en euros" hint="Un repère : rien n'est bloqué.">
            <input
              inputMode="decimal"
              value={budget}
              onChange={(e) => setBudget(e.target.value)}
              onBlur={() =>
                act(async () => onChange(await api.saveAssistantSettings({ budget_eur: budget })))
              }
              className={`${inputClass} num w-28 text-right`}
            />
          </Field>
        </div>

        <div className="space-y-4">
          <h3 className="font-display text-lg">Clés d'API</h3>
          {(
            [
              {
                id: "gemini" as const,
                label: "Clé Gemini (Google AI Studio)",
                placeholder: "AQ.… ou AIza…",
                value: geminiKey,
                setValue: setGeminiKey,
                source: status.keys.gemini,
              },
              {
                id: "anthropic" as const,
                label: "Clé Anthropic (Claude)",
                placeholder: "sk-ant-…",
                value: anthropicKey,
                setValue: setAnthropicKey,
                source: status.keys.anthropic,
              },
            ] as const
          ).map((item) => (
            <div key={item.id} className="flex flex-wrap items-end gap-3">
              <Field
                label={item.label}
                hint={
                  item.source === "coffre"
                    ? "Enregistrée dans le coffre"
                    : item.source === "environnement"
                      ? "Lue dans l'environnement"
                      : "Non configurée"
                }
              >
                <input
                  type="password"
                  autoComplete="off"
                  value={item.value}
                  onChange={(e) => item.setValue(e.target.value)}
                  placeholder={item.placeholder}
                  className={`${inputClass} w-80 max-w-full`}
                />
              </Field>
              <Button
                onClick={() =>
                  act(async () => {
                    onChange(await api.saveKey(item.value, item.id));
                    item.setValue("");
                  })
                }
                disabled={!item.value.trim()}
              >
                Enregistrer
              </Button>
              {item.source === "coffre" && (
                <button
                  type="button"
                  onClick={() => act(async () => onChange(await api.deleteKey(item.id)))}
                  className="pb-2 text-sm text-loss hover:underline"
                >
                  Retirer
                </button>
              )}
            </div>
          ))}
        </div>

        <div>
          <h3 className="font-display text-lg">Consignes et documents de référence</h3>
          <p className="mt-1 max-w-[75ch] text-sm text-muted">
            Ce que l'assistant lit avant chaque discussion : consignes personnelles, méthode,
            dernière revue. Ces textes restent sur cet ordinateur et partent vers l'API avec chaque
            question.
          </p>
          <ul className="mt-3 border-t border-line">
            {docs.map((doc) => (
              <li key={doc.id} className="flex flex-wrap items-baseline gap-x-4 border-b border-line py-2 text-sm">
                <span className="min-w-0 flex-1">{doc.title}</span>
                <span className="num text-xs text-muted">
                  {number(doc.content.length)} caractères, modifié le {date(doc.updated_at)}
                </span>
                <button
                  type="button"
                  onClick={() => setEditing({ title: doc.title, content: doc.content })}
                  className="text-accent hover:underline"
                >
                  Modifier
                </button>
                <button
                  type="button"
                  onClick={() => act(async () => {
                    await api.deleteContextDocument(doc.id);
                    await loadDocs();
                  })}
                  aria-label={`Supprimer le document ${doc.title}`}
                  className="text-loss hover:underline"
                >
                  Supprimer
                </button>
              </li>
            ))}
          </ul>
          {editing ? (
            <form
              className="mt-4 rounded-xl border border-line bg-surface p-5"
              onSubmit={(e) => {
                e.preventDefault();
                act(async () => {
                  await api.saveContextDocument(editing.title, editing.content);
                  setEditing(null);
                  await loadDocs();
                });
              }}
            >
              <Field label="Titre">
                <input
                  required
                  value={editing.title}
                  onChange={(e) => setEditing({ ...editing, title: e.target.value })}
                  className={`${inputClass} w-full`}
                />
              </Field>
              <div className="mt-4">
                <Field label="Contenu">
                  <textarea
                    required
                    rows={12}
                    value={editing.content}
                    onChange={(e) => setEditing({ ...editing, content: e.target.value })}
                    className={`${inputClass} w-full font-mono text-[13px]`}
                  />
                </Field>
              </div>
              <div className="mt-4 flex gap-3">
                <button
                  type="submit"
                  className="rounded-lg bg-accent px-4 py-2 text-sm text-paper font-semibold hover:opacity-90"
                >
                  Enregistrer le document
                </button>
                <Quiet onClick={() => setEditing(null)}>Annuler</Quiet>
              </div>
            </form>
          ) : (
            <div className="mt-4">
              <Quiet onClick={() => setEditing({ title: "", content: "" })}>Ajouter un document</Quiet>
            </div>
          )}
        </div>
      </div>
    </details>
  );
}
