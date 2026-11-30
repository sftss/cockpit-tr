import { useEffect, useState } from "react";
import { api, type CicState } from "../api";
import { Button, Notice, Section, TableWrap } from "../components/ui";
import { date, plural } from "../format";

/** The CIC monthly statements (PDF), dropped by the user in a local folder. */
export function CicImport({ reload }: { reload: () => void }) {
  const [state, setState] = useState<CicState | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api
      .cic()
      .then(setState)
      .catch((e: Error) => setError(e.message));
  }, []);

  const run = async () => {
    setBusy(true);
    setError(null);
    try {
      const result = await api.importCic();
      setState({ dossier: state?.dossier ?? "", releves: result.releves });
      setMessage(
        result.lus === 0
          ? "Aucun PDF dans le dossier."
          : `${plural(result.lus, "fichier lu", "fichiers lus")} : ` +
              `${plural(result.importes, "relevé importé", "relevés importés")}, ` +
              `${plural(result.operations_ajoutees, "nouvelle opération", "nouvelles opérations")}` +
              (result.refuses.length ? `, ${plural(result.refuses.length, "relevé refusé", "relevés refusés")}.` : "."),
      );
      reload();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const refused = state?.releves.filter((r) => r.etat === "refuse") ?? [];
  return (
    <Section
      title="CIC"
      note="Les extraits de compte mensuels (PDF) téléchargés depuis l'espace client, déposés dans le dossier ci-dessous. Un relevé dont les soldes ne retombent pas juste est refusé en entier. Ces comptes alimentent le budget, jamais le portefeuille ni le fiscal."
    >
      {state && (
        <p className="mb-4 text-sm text-muted">
          Dossier : <code className="num break-all">{state.dossier}</code>
        </p>
      )}
      <Button onClick={run} disabled={busy}>
        {busy ? "Lecture…" : "Importer les extraits CIC"}
      </Button>
      {error && (
        <div className="mt-4">
          <Notice tone="error">{error}</Notice>
        </div>
      )}
      {message && (
        <div className="mt-4">
          <Notice>{message}</Notice>
        </div>
      )}
      {refused.length > 0 && (
        <ul className="mt-4 space-y-1 text-sm text-loss">
          {refused.map((r) => (
            <li key={r.fichier}>
              {r.fichier} : {r.message}
            </li>
          ))}
        </ul>
      )}
      {state && state.releves.length > 0 && (
        <details className="mt-6">
          <summary className="cursor-pointer text-sm">
            {plural(state.releves.length, "relevé lu", "relevés lus")}
          </summary>
          <TableWrap>
            <table className="mt-3 w-full max-w-3xl text-sm">
              <thead>
                <tr className="border-b border-line text-left text-muted">
                  <th className="py-2 pr-3 font-normal">Compte</th>
                  <th className="py-2 pr-3 font-normal">Période</th>
                  <th className="py-2 pr-3 text-right font-normal">Opérations</th>
                  <th className="py-2 font-normal">Contrôle des soldes</th>
                </tr>
              </thead>
              <tbody>
                {state.releves.map((r) => (
                  <tr key={r.fichier} className="border-b border-line">
                    <td className="py-2 pr-3">{r.compte === "LIVRET" ? "Livret Jeune" : "Compte courant"}</td>
                    <td className="num py-2 pr-3">
                      {date(r.debut)} → {date(r.fin)}
                    </td>
                    <td className="num py-2 pr-3 text-right">{r.operations}</td>
                    <td className={`py-2 ${r.etat === "refuse" ? "text-loss" : ""}`}>
                      {r.etat === "importe" ? "Juste" : "Refusé"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableWrap>
        </details>
      )}
    </Section>
  );
}
