"""Trade Republic through pytr: reading only, for follow-up and tax documents.

This is the only module allowed to import pytr (``tests/test_tr_sync.py``
checks it). It reads four things and nothing else:

* the official transaction export (the same CSV as the one downloaded by hand
  from the app), loaded by the usual importer;
* the positions and the cash of the securities account;
* the documents attached to the timeline (trade confirmations, statements,
  tax documents), saved in the local data folder.

pytr can also place and cancel orders, change price alarms and savings plans:
none of that is ever called here, and the test refuses the names.

The phone number and the PIN live in the system credential manager. The session
cookies stay in the local data folder, never in the repository nor in the
database, and no endpoint returns them.
"""

from __future__ import annotations

import asyncio
import sqlite3
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Protocol

from . import config, portfolio, store
from .importers import tr_csv
from .money import SHARE_EPSILON, ZERO, dec, money, qty

SERVICE = "cockpit-tr"
PHONE = "tr-telephone"
PIN = "tr-pin"

TR_API = "https://api.traderepublic.com"
TR_APP = "https://app.traderepublic.com"
EXPORT_PATH = "/api/v1/portfolio-analytics/transactions/export"
EXPORT_MAX_DAYS = 1830  # the longest window the export accepts
EXPORT_OVERLAP_DAYS = 7  # re-read the last week: the import skips what it already has
EXPORT_BUDGET_S = 120
DOCUMENTS_FORMAT = "{iso_date} {time} {title}"


class TRError(RuntimeError):
    """Something the user can act on, said in plain words."""


# --------------------------------------------------------------------------
# Credentials: the system credential manager, through keyring.
# --------------------------------------------------------------------------


class Credentials(Protocol):
    def get(self) -> tuple[str, str] | None: ...
    def set(self, phone: str, pin: str) -> None: ...
    def delete(self) -> None: ...


class SystemCredentials:
    def get(self) -> tuple[str, str] | None:
        try:
            import keyring

            phone = keyring.get_password(SERVICE, PHONE)
            pin = keyring.get_password(SERVICE, PIN)
        except Exception:  # no usable backend: behave as if nothing was stored
            return None
        return (phone, pin) if phone and pin else None

    def set(self, phone: str, pin: str) -> None:
        try:
            import keyring

            keyring.set_password(SERVICE, PHONE, phone)
            keyring.set_password(SERVICE, PIN, pin)
        except Exception as exc:
            raise TRError(
                "Le gestionnaire d'identifiants du système n'est pas disponible."
            ) from exc

    def delete(self) -> None:
        for account in (PHONE, PIN):
            try:
                import keyring

                keyring.delete_password(SERVICE, account)
            except Exception:  # nothing stored, or no backend
                continue


def check_credentials(phone: str, pin: str) -> tuple[str, str]:
    phone = "".join(phone.split())
    if not (phone.startswith("+") and phone[1:].isdigit() and 8 <= len(phone) <= 16):
        raise TRError("Numéro attendu au format international, par exemple +33612345678.")
    if not (pin.isdigit() and len(pin) == 4):
        raise TRError("Le PIN Trade Republic compte quatre chiffres.")
    return phone, pin


# --------------------------------------------------------------------------
# The client: what the rest of the application may ask of Trade Republic.
# --------------------------------------------------------------------------


class Client(Protocol):
    def resume(self) -> bool: ...
    def start_login(self) -> bool: ...  # True when a code from an authenticator app is needed
    def complete_login(self, code: str | None) -> None: ...
    def export_csv(self, start: date, end: date) -> str: ...
    def positions(self) -> dict: ...
    def download_documents(self, folder: Path, since: date | None) -> None: ...


def session_dir() -> Path:
    path = config.data_dir() / "trade-republic"
    path.mkdir(parents=True, exist_ok=True)
    return path


def documents_dir() -> Path:
    path = session_dir() / "documents"
    path.mkdir(parents=True, exist_ok=True)
    return path


class PytrClient:
    """pytr behind the four reading operations. Orders are not reachable from here."""

    def __init__(self, phone: str, pin: str, cookies: Path) -> None:
        self._phone, self._pin, self._cookies = phone, pin, cookies
        self._api = self._new_api()

    def _new_api(self):
        from pytr.api import TradeRepublicApi

        # v2 web login: confirmed in the Trade Republic app, no browser challenge.
        return TradeRepublicApi(
            phone_no=self._phone,
            pin=self._pin,
            locale="fr",
            save_cookies=True,
            cookies_file=str(self._cookies),
            use_v2_login=True,
        )

    def resume(self) -> bool:
        return bool(self._api.resume_websession())

    def start_login(self) -> bool:
        self._api.initiate_weblogin()
        return bool(self._api.weblogin_needs_authenticator)

    def complete_login(self, code: str | None) -> None:
        self._api.complete_weblogin(code)

    def export_csv(self, start: date, end: date) -> str:
        """TR's own CSV export: request a job, wait for it, download it."""
        session = self._api._websession
        headers = {"Origin": TR_APP, "Accept": "*/*"}
        url = TR_API + EXPORT_PATH
        reply = session.post(
            f"{url}/request",
            json={"from": start.isoformat(), "to": end.isoformat()},
            headers=headers,
            timeout=15,
        )
        _expect(reply, 202)
        job, status, wait = _job(reply)
        deadline = time.monotonic() + EXPORT_BUDGET_S
        while status == "PENDING":
            if time.monotonic() > deadline:
                raise TRError("Trade Republic n'a pas préparé l'export à temps ; réessayer.")
            time.sleep(max(2.0, min(wait, 10.0)))
            reply = session.get(f"{url}/status", params={"jobId": job}, headers=headers, timeout=15)
            _expect(reply, 200)
            _, status, wait = _job(reply)
        if status != "COMPLETED":
            raise TRError(f"Export refusé par Trade Republic (état {status[:40]}).")
        reply = session.get(f"{url}/download", params={"jobId": job}, headers=headers, timeout=60)
        _expect(reply, 200)
        return reply.content.decode("utf-8-sig")

    def positions(self) -> dict:
        """Positions of every securities account (CTO, PEA…) and the cash, read once."""
        # A fresh API object per call: pytr keeps its websocket and lock per event loop.
        api = self._new_api()
        if not api.resume_websession():
            raise TRError("Session expirée : se reconnecter.")

        async def answer(subscription_id, seconds: float):
            async def wait():
                while True:
                    received, _, response = await api.recv()
                    if received == subscription_id:
                        return response

            return await asyncio.wait_for(wait(), timeout=seconds)

        async def read() -> dict:
            # The account pairs list each securities account with its product type
            # (DEFAULT for the CTO, PEA…), the code the CSV export calls account_type.
            accounts: list[dict] = []
            try:
                pairs = await answer(await api.subscribe({"type": "accountPairs"}), 8)
                accounts = [
                    a for a in pairs.get("accounts") or [] if a.get("securitiesAccountNumber")
                ]
            except (TimeoutError, AttributeError):
                accounts = []
            wanted: dict = {}
            for account in accounts:
                subscription_id = await api.subscribe(
                    {
                        "type": "compactPortfolioByType",
                        "secAccNo": account["securitiesAccountNumber"],
                    }
                )
                wanted[subscription_id] = str(account.get("productType") or "DEFAULT")
            if not wanted:
                wanted[await api.compact_portfolio()] = "DEFAULT"
            cash_id = await api.cash()
            found: dict = {}
            cash = None
            while len(found) < len(wanted) or cash is None:
                received, _, response = await api.recv()
                if received in wanted:
                    found[wanted[received]] = [
                        p for c in response.get("categories", []) for p in c.get("positions", [])
                    ]
                elif received == cash_id:
                    cash = response
            return {
                "comptes": [{"type": kind, "positions": found[kind]} for kind in found],
                "cash": cash,
            }

        async def bounded() -> dict:
            try:
                return await asyncio.wait_for(read(), timeout=40)
            finally:
                ws = getattr(api, "_ws", None)
                if ws is not None:
                    await ws.close()

        return asyncio.run(bounded())

    def download_documents(self, folder: Path, since: date | None) -> None:
        from pytr.dl import DL

        api = self._new_api()
        if not api.resume_websession():
            raise TRError("Session expirée : se reconnecter.")
        not_before = datetime.combine(since, datetime.min.time(), UTC).timestamp() if since else 0.0
        DL(
            api,
            folder,
            DOCUMENTS_FORMAT,
            not_before=not_before,
            export_transactions=False,
            lang="fr",
            max_workers=4,
        ).do_dl()


def _expect(reply, status: int) -> None:
    if reply.status_code == 401:
        raise TRError("Session expirée : se reconnecter.")
    if reply.status_code == 429:
        raise TRError("Trade Republic limite les demandes : réessayer dans quelques minutes.")
    if reply.status_code != status:
        raise TRError(f"Trade Republic a répondu {reply.status_code} ; réessayer plus tard.")


def _job(reply) -> tuple[str, str, float]:
    try:
        body = reply.json()
    except ValueError as exc:
        raise TRError(
            "Réponse de Trade Republic illisible : le format a peut-être changé."
        ) from exc
    job, status = body.get("jobId"), body.get("status")
    if not isinstance(job, str) or not isinstance(status, str):
        raise TRError("Réponse de Trade Republic illisible : le format a peut-être changé.")
    wait = body.get("estimatedSecondsRemaining")
    return job, status, float(wait) if isinstance(wait, int | float) else 0.0


# --------------------------------------------------------------------------
# The connection held by the local server (one user, one machine).
# --------------------------------------------------------------------------


Factory = Callable[[str, str, Path], Client]


@dataclass
class Connection:
    credentials: Credentials = field(default_factory=SystemCredentials)
    factory: Factory = PytrClient
    folder: Callable[[], Path] = session_dir
    _client: Client | None = None
    _connected: bool = False
    _lock: threading.Lock = field(default_factory=threading.Lock)

    @property
    def cookies(self) -> Path:
        return self.folder() / "session.txt"

    def _make(self) -> Client:
        found = self.credentials.get()
        if found is None:
            raise TRError("Enregistrer d'abord le numéro et le PIN Trade Republic.")
        return self.factory(found[0], found[1], self.cookies)

    def status(self) -> dict:
        if not self._connected and self.cookies.exists() and self.credentials.get():
            try:
                self._client = self._make()
                self._connected = self._client.resume()
            except Exception:
                self._connected = False
        return {
            "identifiants": self.credentials.get() is not None,
            "connecte": self._connected,
        }

    def save_credentials(self, phone: str, pin: str) -> None:
        phone, pin = check_credentials(phone, pin)
        self.credentials.set(phone, pin)
        self.forget_session()

    def forget(self) -> None:
        self.credentials.delete()
        self.forget_session()

    def forget_session(self) -> None:
        self._client, self._connected = None, False
        self.cookies.unlink(missing_ok=True)

    def start_login(self) -> dict:
        self._client = self._make()
        try:
            needs_code = self._client.start_login()
        except TRError:
            raise
        except Exception as exc:
            raise TRError(_login_message(exc)) from exc
        return {"code_requis": needs_code}

    def complete_login(self, code: str | None) -> None:
        if self._client is None:
            raise TRError("Lancer d'abord la connexion.")
        try:
            self._client.complete_login(code or None)
        except TRError:
            raise
        except Exception as exc:
            raise TRError(_login_message(exc)) from exc
        self._connected = True

    def client(self) -> Client:
        if not self._connected or self._client is None:
            self.status()
        if not self._connected or self._client is None:
            raise TRError("Non connecté à Trade Republic : se connecter d'abord.")
        return self._client

    def run(self, action: Callable[[Client], object]):
        """One operation at a time; an expired session is reported as such."""
        with self._lock:
            client = self.client()
            try:
                return action(client)
            except TRError as exc:
                if "expirée" in str(exc):
                    self._connected = False
                raise
            except Exception as exc:
                raise TRError(
                    f"Échec de l'échange avec Trade Republic ({type(exc).__name__})."
                ) from exc


def _login_message(exc: Exception) -> str:
    if isinstance(exc, TimeoutError):
        return "La connexion n'a pas été confirmée à temps dans l'application Trade Republic."
    text = str(exc)
    if "pin" in text.lower() or "credentials" in text.lower():
        return "Numéro ou PIN refusé par Trade Republic."
    return f"Connexion refusée par Trade Republic ({type(exc).__name__})."


# --------------------------------------------------------------------------
# What a synchronisation does with what it read.
# --------------------------------------------------------------------------


def export_window(conn: sqlite3.Connection, today: date) -> tuple[date, date]:
    """From a week before the last known transaction, or as far back as the export goes."""
    last = conn.execute(f"SELECT MAX(date) FROM transactions WHERE {store.SECURITIES}").fetchone()[
        0
    ]
    oldest = today - timedelta(days=EXPORT_MAX_DAYS)
    if not last:
        return oldest, today
    start = date.fromisoformat(last) - timedelta(days=EXPORT_OVERLAP_DAYS)
    return max(start, oldest), today


def sync_transactions(conn: sqlite3.Connection, client: Client, today: date | None = None) -> dict:
    start, end = export_window(conn, today or date.today())
    text = client.export_csv(start, end)
    try:
        report = tr_csv.import_csv(conn, text, source="pytr").as_dict()
    except tr_csv.CsvFormatError as exc:
        raise TRError(f"L'export reçu n'a pas le format attendu : {exc}") from exc
    _remember(conn, "derniere_synchro", datetime.now(UTC).isoformat(timespec="seconds"))
    return {**report, "depuis": start.isoformat(), "jusqua": end.isoformat()}


def _differences(ours: dict, theirs: dict[str, tuple[Decimal, str]]) -> list[dict]:
    rows = []
    for isin in sorted(set(ours) | set(theirs)):
        mine = ours[isin].shares if isin in ours else ZERO
        tr_shares = theirs.get(isin, (ZERO, ""))[0]
        if abs(mine - tr_shares) > SHARE_EPSILON:
            rows.append(
                {
                    "isin": isin,
                    "nom": (ours[isin].name if isin in ours else theirs[isin][1]) or isin,
                    "quantite_tr": qty(tr_shares),
                    "quantite_cockpit": qty(mine),
                }
            )
    return rows


def compare_positions(conn: sqlite3.Connection, read: dict) -> dict:
    """Quantities held according to Trade Republic, account by account, against the
    ones the imports give. A Trade Republic account type the Cockpit does not know
    is reported, not guessed."""
    lines = portfolio.build_lines(store.all_transactions(conn))
    known = {
        row["tr_account_type"]: (row["id"], row["label"])
        for row in conn.execute("SELECT id, label, tr_account_type FROM accounts")
    }
    accounts = read.get("comptes")
    if accounts is None:  # a single account, as older readings gave
        accounts = [{"type": "DEFAULT", "positions": read.get("positions", [])}]
    out, unknown = [], []
    for account in accounts:
        kind = str(account.get("type") or "")
        if kind not in known:
            unknown.append(kind)
            continue
        account_id, label = known[kind]
        ours = {
            isin: line
            for (acc, isin), line in lines.items()
            if acc == account_id and line.shares > SHARE_EPSILON
        }
        theirs: dict[str, tuple[Decimal, str]] = {}
        for position in account.get("positions") or []:
            isin = position.get("isin") or position.get("instrumentId")
            if isin:
                size = dec(str(position.get("netSize", "0")))
                theirs[isin] = (size, str(position.get("name") or ""))
        out.append(
            {
                "compte": account_id,
                "libelle": label,
                "positions_tr": len(theirs),
                "ecarts": _differences(ours, theirs),
            }
        )
    cash = [
        {"devise": c.get("currencyId"), "montant": money(dec(str(c.get("amount", "0"))))}
        for c in (read.get("cash") or [])
        if isinstance(c, dict)
    ]
    _remember(conn, "positions_lues", datetime.now(UTC).isoformat(timespec="seconds"))
    return {
        "comptes": out,
        "types_inconnus": unknown,
        "pea_trouve": any(a["compte"] == "PEA" for a in out),
        "especes": cash,
    }


def list_documents(folder: Path) -> list[dict]:
    files = [p for p in folder.rglob("*") if p.is_file() and p.suffix.lower() == ".pdf"]
    out = []
    for path in sorted(files, key=lambda p: p.name, reverse=True):
        stat = path.stat()
        out.append(
            {
                "chemin": path.relative_to(folder).as_posix(),
                "nom": path.stem,
                "dossier": path.parent.relative_to(folder).as_posix(),
                "taille": stat.st_size,
            }
        )
    return out


def document_path(folder: Path, relative: str) -> Path:
    """A document inside the folder, never outside it."""
    path = (folder / relative).resolve()
    if folder.resolve() not in path.parents or not path.is_file() or path.suffix.lower() != ".pdf":
        raise KeyError(relative)
    return path


def _remember(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO tr_sync_state (key, value) VALUES (?, ?) "
        "ON CONFLICT (key) DO UPDATE SET value = excluded.value",
        (key, value),
    )
    conn.commit()


def recalled(conn: sqlite3.Connection) -> dict[str, str]:
    return {
        row["key"]: row["value"] for row in conn.execute("SELECT key, value FROM tr_sync_state")
    }
