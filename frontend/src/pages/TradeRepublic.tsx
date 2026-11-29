import { useEffect, useState } from "react";
import { api, type TRDocument, type TRStatus, type TRSync } from "../api";
import { Button, Field, Notice, Quiet, Section, TableWrap, inputClass } from "../components/ui";
import { clock, date, euro, plural, quantity } from "../format";

type Step = "idle" | "waiting" | "code";

/** Trade Republic through pytr: login, synchronisation, documents. Reading only. */
export function TradeRepublic({ reload }: { reload: () => void }) {
  const [status, setStatus] = useState<TRStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [step, setStep] = useState<Step>("idle");
  const [code, setCode] = useState("");
  const [phone, setPhone] = useState("");
  const [pin, setPin] = useState("");
  const [editing, setEditing] = useState(false);
  const [sync, setSync] = useState<TRSync | null>(null);
  const [documents, setDocuments] = useState<TRDocument[]>([]);
  const [message, setMessage] = useState<string | null>(null);

  const load = () =>
    api
      .trStatus()
      .then(setStatus)
      .catch((e: Error) => setError(e.message));
  useEffect(() => {
    load();
    api.trDocuments().then(setDocuments).catch(() => setDocuments([]));
  }, []);

  const run = async (label: string, action: () => Promise<void>) => {
    setBusy(label);
    setError(null);
    setMessage(null);
    try {
      await action();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(null);
      load();
    }
  };

  const saveCredentials = () =>
    run("identifiants", async () => {
      await api.trSaveCredentials(phone, pin);
      setPin("");
      setEditing(false);
    });

  const confirm = (withCode: string | null) =>
    run("connexion", async () => {
      await api.trConfirm(withCode);
      setStep("idle");
      setCode("");
    });

  const login = () =>
    run("connexion", async () => {
      const { code_requis } = await api.trLogin();
      if (code_requis) {
        setStep("code");
        return;
      }
      setStep("waiting");
      // The server waits until the login is confirmed in the app (two minutes at most).
      await api.trConfirm(null);
      setStep("idle");
    }).finally(() => setStep((s) => (s === "waiting" ? "idle" : s)));

  const synchronise = () =>
    run("synchro", async () => {
      setSync(await api.trSync());
      reload();
    });

  const download = () =>
    run("documents", async () => {
      const result = await api.trDownloadDocuments();
      setDocuments(result.documents);
      setMessage(
        result.nouveaux === 0
          ? "Aucun nouveau document."
          : `${plural(result.nouveaux, "document téléchargé", "documents téléchargés")}.`,
      );
    });

  if (!status) return error ? <Notice tone="error">{error}</Notice> : null;
  return (
    <Section
      title="Trade Republic"
      note="Lecture seule, par pytr : transactions (l'export officiel), positions, espèces et documents. Rien n'est jamais envoyé au courtier. Le numéro et le PIN restent dans le gestionnaire d'identifiants de Windows."
    >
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

      {!status.identifiants || editing ? (
        <form
          aria-label="Identifiants Trade Republic"
          className="max-w-xl rounded-md border border-line bg-surface p-5"
          onSubmit={(e) => {
            e.preventDefault();
            saveCredentials();
          }}
        >
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Numéro de téléphone" hint="Format international : +33…">
              <input
                required
                autoComplete="off"
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                className={`${inputClass} num w-full`}
              />
            </Field>
            <Field label="PIN" hint="Les quatre chiffres de l'application">
              <input
                required
                type="password"
                inputMode="numeric"
                autoComplete="off"
                value={pin}
                onChange={(e) => setPin(e.target.value)}
                className={`${inputClass} num w-full`}
              />
            </Field>
          </div>
          <div className="mt-5 flex flex-wrap gap-3">
            <button
              type="submit"
              disabled={busy !== null}
              className="rounded-md bg-accent px-4 py-2 text-sm font-medium text-surface hover:opacity-90 disabled:opacity-50"
            >
              Enregistrer
            </button>
            {editing && <Quiet onClick={() => setEditing(false)}>Annuler</Quiet>}
          </div>
        </form>
      ) : (
        <div className="space-y-5">
          <p className="text-sm">
            {status.connecte ? "Connecté." : "Non connecté."}
            {status.derniere_synchro && (
              <span className="text-muted">
                {" "}
                Dernière synchronisation le {date(status.derniere_synchro)} à{" "}
                {clock(status.derniere_synchro)}.
              </span>
            )}
          </p>

          {!status.connecte && step === "idle" && (
            <div className="flex flex-wrap gap-3">
              <Button onClick={login} disabled={busy !== null}>
                Se connecter
              </Button>
              <Quiet onClick={() => setEditing(true)}>Changer le numéro ou le PIN</Quiet>
            </div>
          )}
          {step === "waiting" && (
            <Notice>Confirmez la connexion dans l'application Trade Republic (deux minutes au plus).</Notice>
          )}
          {step === "code" && (
            <form
              className="flex flex-wrap items-end gap-3"
              onSubmit={(e) => {
                e.preventDefault();
                confirm(code);
              }}
            >
              <Field label="Code de l'application d'authentification">
                <input
                  required
                  inputMode="numeric"
                  autoComplete="one-time-code"
                  value={code}
                  onChange={(e) => setCode(e.target.value)}
                  className={`${inputClass} num`}
                />
              </Field>
              <button
                type="submit"
                disabled={busy !== null}
                className="rounded-md bg-accent px-4 py-2 text-sm font-medium text-surface hover:opacity-90 disabled:opacity-50"
              >
                Valider
              </button>
            </form>
          )}

          {status.connecte && (
            <div className="flex flex-wrap gap-3">
              <Button onClick={synchronise} disabled={busy !== null}>
                {busy === "synchro" ? "Synchronisation…" : "Synchroniser"}
              </Button>
              <Quiet onClick={download} disabled={busy !== null}>
                {busy === "documents" ? "Téléchargement…" : "Télécharger les documents"}
              </Quiet>
              <Quiet onClick={() => run("deconnexion", async () => void (await api.trLogout()))}>
                Se déconnecter
              </Quiet>
              <Quiet
                onClick={() => {
                  if (window.confirm("Effacer le numéro, le PIN et la session Trade Republic ?"))
                    run("oubli", async () => void (await api.trForget()));
                }}
              >
                Oublier les identifiants
              </Quiet>
            </div>
          )}
        </div>
      )}

      {sync && <SyncResult sync={sync} />}

      {documents.length > 0 && (
        <details className="mt-8">
          <summary className="cursor-pointer text-sm">
            {plural(documents.length, "document", "documents")} enregistrés sur cet ordinateur
          </summary>
          <ul className="mt-3 max-h-96 overflow-y-auto border-t border-line text-sm">
            {documents.map((d) => (
              <li key={d.chemin} className="flex justify-between gap-4 border-b border-line py-2">
                <a
                  href={api.trDocumentUrl(d.chemin)}
                  target="_blank"
                  rel="noreferrer"
                  className="text-accent hover:underline"
                >
                  {d.nom}
                </a>
                <span className="text-muted">{d.dossier}</span>
              </li>
            ))}
          </ul>
        </details>
      )}
    </Section>
  );
}

function SyncResult({ sync }: { sync: TRSync }) {
  const { import: imported, positions } = sync;
  return (
    <div className="mt-6 space-y-4 text-sm">
      <Notice>
        Export du {date(imported.depuis)} au {date(imported.jusqua)} :{" "}
        {plural(imported.inserted, "nouvelle transaction", "nouvelles transactions")},{" "}
        {imported.already_present} déjà connues.
        {positions.especes.length > 0 && (
          <>
            {" "}
            Espèces : {positions.especes.map((c) => (c.devise === "EUR" ? euro(c.montant) : `${c.montant} ${c.devise}`)).join(", ")}.
          </>
        )}
      </Notice>
      {positions.comptes.map((account) =>
        account.ecarts.length === 0 ? (
          <p key={account.compte} className="text-muted">
            {account.libelle} : les {account.positions_tr} positions lues chez Trade Republic
            correspondent aux quantités calculées ici.
          </p>
        ) : (
          <div key={account.compte}>
            <p>
              {account.libelle} :{" "}
              {plural(account.ecarts.length, "écart", "écarts")} entre Trade Republic et les
              transactions importées.
            </p>
            <TableWrap>
              <table className="mt-2 w-full max-w-2xl">
                <thead>
                  <tr className="border-b border-line text-left text-muted">
                    <th className="py-2 font-normal">Titre</th>
                    <th className="py-2 text-right font-normal">Trade Republic</th>
                    <th className="py-2 text-right font-normal">Cockpit</th>
                  </tr>
                </thead>
                <tbody>
                  {account.ecarts.map((e) => (
                    <tr key={e.isin} className="border-b border-line">
                      <td className="py-2">
                        {e.nom} <span className="text-muted">{e.isin}</span>
                      </td>
                      <td className="num py-2 text-right">{quantity(e.quantite_tr)}</td>
                      <td className="num py-2 text-right">{quantity(e.quantite_cockpit)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </TableWrap>
          </div>
        ),
      )}
      {!positions.pea_trouve && (
        <p className="text-muted">
          Trade Republic n'a pas renvoyé de PEA : ses positions ne sont pas comparées.
        </p>
      )}
      {positions.types_inconnus.length > 0 && (
        <p className="text-muted">
          Comptes Trade Republic non suivis ici : {positions.types_inconnus.join(", ")}.
        </p>
      )}
    </div>
  );
}
