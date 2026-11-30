"""Import of the CIC monthly account statements (PDF), downloaded by the user.

The CIC has no public API and its online banking offers no file export to this
user: the monthly statements are the source. Each one lists the operations
(date, value date, label, amount) between an opening and a closing balance. A
card payment carries a second line with the merchant. Whether an amount is a
debit or a credit only shows from its column, so the text is read with the
position of each character (pypdfium2).

A statement is imported whole or not at all: opening balance + credits - debits
must give the closing balance to the cent, otherwise it is refused and reported.
Importing the same statements again adds nothing (a stable id per operation).

The statements also print, on their last page, the balance of the other
accounts (the savings book) and of the loans: kept for the cash-flow page.
"""

from __future__ import annotations

import hashlib
import re
import sqlite3
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from ..money import ZERO, dec

AMOUNT = r"\d{1,3}(?:\.\d{3})*,\d{2}"
OPERATION = re.compile(rf"^(\d{{2}}/\d{{2}}/\d{{4}}) (\d{{2}}/\d{{2}}/\d{{4}}) (.+?) ({AMOUNT})$")
BALANCE = re.compile(rf"SOLDE (CREDITEUR|DEBITEUR) AU (\d{{2}}/\d{{2}}/\d{{4}}) ({AMOUNT})")
MERCHANT = re.compile(r"^(.+?)\s+CARTE \d{4}$")
# The current account was called "COMPTE PARCOURS.J" before becoming "C/C CONTRAT …".
HEADER = re.compile(r"^((?:C/C|COMPTE) .+?|LIVRET JEUNE) N° ")
SAVINGS = re.compile(rf"^\d+ (.+?)(?: \((?:GD|GE)\))? EUR ([+-]{AMOUNT})$")
LOAN = re.compile(rf"^\d+ (.+?) EUR ([+-]{AMOUNT}) ([+-]{AMOUNT})$")
# Lines that are never the detail of an operation.
BOILERPLATE = re.compile(
    r"^(Date |Page |SOLDE |Réf |RELEVE |SITUATION |Numéro |VOTRE |C/C |LIVRET |"
    r"<<|\(|Information|www\.|Remarque|Vous |d'un |votre |HT\.|€)",
    re.I,
)

ACCOUNTS = {"courant": "CIC", "livret": "LIVRET"}


class StatementError(ValueError):
    """The file is not a CIC statement this reader understands."""


@dataclass
class Line:
    text: str
    side: str | None = None  # 'debit' or 'credit' for a line ending with an amount


@dataclass
class Operation:
    day: str  # AAAA-MM-JJ
    value_day: str
    label: str
    amount: Decimal  # signed: negative for a debit
    detail: str = ""


@dataclass
class Statement:
    account: str  # 'CIC' or 'LIVRET'
    opening: Decimal
    closing: Decimal
    start: str
    end: str
    operations: list[Operation] = field(default_factory=list)
    balances: list[dict] = field(default_factory=list)

    @property
    def consistent(self) -> bool:
        return self.opening + sum((o.amount for o in self.operations), ZERO) == self.closing


def _amount(text: str) -> Decimal:
    return dec(text.replace(".", "").replace(",", "."))


def _day(text: str) -> str:
    return datetime.strptime(text, "%d/%m/%Y").date().isoformat()


# --------------------------------------------------------------------------
# Reading the PDF: lines, and the column of each amount.
# --------------------------------------------------------------------------


def read_lines(path: Path) -> list[Line]:
    import pypdfium2 as pdfium

    out: list[Line] = []
    document = pdfium.PdfDocument(str(path))
    try:
        columns: dict[str, float] = {}
        for page in document:
            textpage = page.get_textpage()
            text = textpage.get_text_range()
            if len(text) != textpage.count_chars():
                raise StatementError("Texte du relevé illisible.")
            for word, key in (("Débit EUROS", "debit"), ("Crédit EUROS", "credit")):
                found = text.find(word)
                if found >= 0:
                    columns[key] = textpage.get_charbox(found + len(word) - 1)[2]
            offset = 0
            for raw in text.splitlines(keepends=True):
                line = raw.rstrip("\r\n").rstrip()
                stripped = line.strip()
                side = None
                match = re.search(rf"{AMOUNT}$", line)
                if match and columns:
                    right = textpage.get_charbox(offset + match.end() - 1)[2]
                    side = min(columns, key=lambda k: abs(columns[k] - right))
                if stripped:
                    out.append(Line(" ".join(stripped.split()), side))
                offset += len(raw)
    finally:
        document.close()
    return out


# --------------------------------------------------------------------------
# Making sense of the lines.
# --------------------------------------------------------------------------


def parse(lines: list[Line], name: str = "") -> list[Statement]:
    """One statement per account found in the file: a PDF may hold the current
    account and the savings book, each under its own header, over several pages."""
    sections: dict[str, list[Line]] = {}
    current: list[Line] | None = None
    for line in lines:
        header = HEADER.match(line.text)
        if header:
            account = (
                ACCOUNTS["livret"] if header.group(1) == "LIVRET JEUNE" else ACCOUNTS["courant"]
            )
            current = sections.setdefault(account, [])
            continue
        if current is not None:
            current.append(line)
    if not sections:
        raise StatementError("Ce fichier ne ressemble pas à un extrait de compte CIC.")
    statements = [_section(account, part) for account, part in sections.items()]
    last = max(s.end for s in statements)
    statements[0].balances = _other_balances([line.text for line in lines], last)
    return statements


def _section(account: str, lines: list[Line]) -> Statement:
    balances = []
    for line in lines:
        for match in BALANCE.finditer(line.text):
            value = _amount(match.group(3))
            balances.append(
                (_day(match.group(2)), -value if match.group(1) == "DEBITEUR" else value)
            )
    operations = _operations(lines)
    if not balances:
        raise StatementError("Soldes de début et de fin introuvables.")
    balances.sort()
    if len({day for day, _ in balances}) == 1:
        # The first statement of an account: only the closing balance, from zero.
        first = min((o.day for o in operations), default=balances[0][0])
        return Statement(account, ZERO, balances[-1][1], first, balances[-1][0], operations)
    (start, opening), (end, closing) = balances[0], balances[-1]
    return Statement(account, opening, closing, start, end, operations)


def _operations(lines: list[Line]) -> list[Operation]:
    operations: list[Operation] = []
    previous: Operation | None = None
    for line in lines:
        match = OPERATION.match(line.text)
        if match:
            if line.side is None:
                raise StatementError(f"Colonne du montant introuvable ({match.group(1)}).")
            value = _amount(match.group(4))
            previous = Operation(
                _day(match.group(1)),
                _day(match.group(2)),
                match.group(3).strip(),
                -value if line.side == "debit" else value,
            )
            operations.append(previous)
            continue
        # Only the line right after an operation can be its detail (the merchant).
        if (
            previous is not None
            and not BOILERPLATE.match(line.text)
            and not re.search(rf"{AMOUNT}$", line.text)
            and len(line.text) <= 60
        ):
            previous.detail = line.text
        previous = None
    return operations


def _signed(raw: str) -> Decimal:
    """'+1.234,56' or '-1.234,56'."""
    return _amount(raw[1:]) * (-1 if raw[0] == "-" else 1)


def _other_balances(texts: list[str], day: str) -> list[dict]:
    out, section = [], None
    for text in texts:
        if text.startswith("SITUATION DE VOS AUTRES COMPTES"):
            section = "epargne"
        elif text.startswith("SITUATION DE VOS CREDITS"):
            section = "pret"
        elif section == "epargne" and (match := SAVINGS.match(text)):
            label, balance = match.group(1).strip(), _signed(match.group(2))
            out.append(
                {
                    "label": label,
                    "kind": "epargne",
                    "day": day,
                    "balance": balance,
                    "borrowed": None,
                }
            )
        elif section == "pret" and (match := LOAN.match(text)):
            label = match.group(1).strip()
            out.append(
                {
                    "label": label,
                    "kind": "pret",
                    "day": day,
                    "balance": _signed(match.group(3)),
                    "borrowed": _signed(match.group(2)),
                }
            )
    return out


# --------------------------------------------------------------------------
# What each operation is.
# --------------------------------------------------------------------------

_PREFIXES = (
    ("PAIEMENT CB", "CARD_TRANSACTION"),
    ("PAIEMENT PSC", "CARD_TRANSACTION"),
    ("PAIEMENT MOB", "CARD_TRANSACTION"),  # paid with the phone
    ("ASSURANCE", "DIRECT_DEBIT"),
    ("RETRAIT DAB", "ATM_WITHDRAWAL"),
    ("PRLV SEPA", "DIRECT_DEBIT"),
    ("PRLV", "DIRECT_DEBIT"),
    ("COTIS", "BANK_FEE"),
    ("FRAIS", "BANK_FEE"),
    ("COMMISSION", "BANK_FEE"),
    ("AGIOS", "BANK_FEE"),
)


def classify(operation: Operation) -> dict:
    """Type, name and counterparty of an operation, from its label."""
    label = operation.label.upper()
    kind = None
    for prefix, found in _PREFIXES:
        if label.startswith(prefix):
            kind = found
            break
    if kind is None and re.match(r"^\d+ PAIEMENTS", label):
        kind = "CARD_TRANSACTION"  # small card payments the bank groups by merchant
    name = operation.label
    counterparty = ""
    if kind == "CARD_TRANSACTION":
        merchant = MERCHANT.match(operation.detail or "")
        name = merchant.group(1).strip() if merchant else re.sub(
            r"^(?:PAIEMENT (?:CB|PSC|MOB)\s+\d{4}|\d+ PAIEMENTS(?: CB)?)\s*", "", operation.label
        ).strip()  # fmt: skip
    elif kind == "DIRECT_DEBIT":
        name = re.sub(r"^PRLV(?: SEPA)?\s*", "", operation.label).strip()
        if label.startswith("ASSURANCE") and operation.detail:
            name = operation.label  # the detail line only repeats it with a contract number
        counterparty = name
    elif label.startswith("VIR"):
        kind = "TRANSFER_OUT" if operation.amount < 0 else "TRANSFER_INBOUND"
        name = re.sub(r"^VIR(?: SEPA| INST| DE)?\s*", "", operation.label).strip()
        counterparty = name
    elif label.startswith("INTERETS") and operation.amount > 0:
        kind = "INTEREST_PAYMENT"
    elif kind is None:
        kind = "OTHER_DEBIT" if operation.amount < 0 else "OTHER_CREDIT"
    return {"type": kind, "name": name or operation.label, "counterparty": counterparty}


def _identifier(account: str, operation: Operation, rank: int) -> str:
    payload = "|".join(
        (
            account,
            operation.day,
            operation.label,
            operation.detail,
            str(operation.amount),
            str(rank),
        )
    )
    return "cic-" + hashlib.sha256(payload.encode("utf-8")).hexdigest()[:24]


# --------------------------------------------------------------------------
# Writing to the database.
# --------------------------------------------------------------------------


@dataclass
class FolderReport:
    read: int = 0
    imported: int = 0
    refused: list[dict] = field(default_factory=list)
    inserted: int = 0
    already_present: int = 0

    def as_dict(self) -> dict:
        return {
            "lus": self.read,
            "importes": self.imported,
            "refuses": self.refused,
            "operations_ajoutees": self.inserted,
            "deja_presentes": self.already_present,
        }


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def store_statement(conn: sqlite3.Connection, statement: Statement, file: str) -> tuple[int, int]:
    """Insert a consistent statement's operations; returns (inserted, already present)."""
    seen: dict[tuple, int] = {}
    inserted = present = 0
    now = _now()
    for operation in statement.operations:
        key = (operation.day, operation.label, operation.detail, operation.amount)
        rank = seen.get(key, 0)
        seen[key] = rank + 1
        what = classify(operation)
        cursor = conn.execute(
            "INSERT OR IGNORE INTO transactions (transaction_id, datetime, date, account_id, "
            "category, type, name, amount, currency, description, counterparty_name, source, "
            "imported_at) VALUES (?, ?, ?, ?, 'CASH', ?, ?, ?, 'EUR', ?, ?, 'cic_pdf', ?)",
            (
                _identifier(statement.account, operation, rank),
                f"{operation.day}T00:00:00.000000Z",
                operation.day,
                statement.account,
                what["type"],
                what["name"],
                str(operation.amount),
                " ".join(filter(None, (operation.label, operation.detail))),
                what["counterparty"],
                now,
            ),
        )
        if cursor.rowcount:
            inserted += 1
        else:
            present += 1
    for balance in statement.balances:
        conn.execute(
            "INSERT INTO bank_balances (label, kind, day, balance, borrowed) "
            "VALUES (?, ?, ?, ?, ?) ON CONFLICT (label, day) DO UPDATE SET "
            "balance = excluded.balance, borrowed = excluded.borrowed",
            (
                balance["label"],
                balance["kind"],
                balance["day"],
                str(balance["balance"]),
                None if balance["borrowed"] is None else str(balance["borrowed"]),
            ),
        )
    _record(conn, file, statement, "importe", None)
    return inserted, present


def _record(conn, file: str, statement: Statement | None, status: str, message: str | None) -> None:
    conn.execute(
        "INSERT INTO bank_statements (file, account_id, period_start, period_end, opening, "
        "closing, operations, status, message, read_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
        "ON CONFLICT (file) DO UPDATE SET account_id = excluded.account_id, "
        "period_start = excluded.period_start, period_end = excluded.period_end, "
        "opening = excluded.opening, closing = excluded.closing, "
        "operations = excluded.operations, status = excluded.status, "
        "message = excluded.message, read_at = excluded.read_at",
        (
            file,
            statement.account if statement else "CIC",
            statement.start if statement else None,
            statement.end if statement else None,
            str(statement.opening) if statement else None,
            str(statement.closing) if statement else None,
            len(statement.operations) if statement else 0,
            status,
            message,
            _now(),
        ),
    )


def import_folder(conn: sqlite3.Connection, folder: Path, reader=read_lines) -> dict:
    report = FolderReport()
    for path in sorted(folder.glob("*.pdf")):
        report.read += 1
        try:
            found = parse(reader(path), path.name)
        except StatementError as exc:
            _record(conn, path.name, None, "refuse", str(exc))
            report.refused.append({"fichier": path.name, "raison": str(exc)})
            continue
        except Exception as exc:  # an unreadable PDF is reported, not fatal
            _record(conn, path.name, None, "refuse", f"Lecture impossible ({type(exc).__name__}).")
            report.refused.append({"fichier": path.name, "raison": "Lecture impossible."})
            continue
        for statement in found:
            key = f"{path.name} · {statement.account}"
            if not statement.consistent:
                message = "Les soldes ne retombent pas juste : relevé refusé, rien n'est importé."
                _record(conn, key, statement, "refuse", message)
                report.refused.append({"fichier": key, "raison": message})
                continue
            inserted, present = store_statement(conn, statement, key)
            report.imported += 1
            report.inserted += inserted
            report.already_present += present
    conn.commit()
    return report.as_dict()


def statements(conn: sqlite3.Connection) -> list[dict]:
    return [
        {
            "fichier": r["file"],
            "compte": r["account_id"],
            "debut": r["period_start"],
            "fin": r["period_end"],
            "operations": r["operations"],
            "etat": r["status"],
            "message": r["message"],
        }
        for r in conn.execute(
            "SELECT * FROM bank_statements ORDER BY account_id, period_end DESC, file"
        )
    ]
