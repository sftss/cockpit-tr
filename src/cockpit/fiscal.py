"""Tax return help: the boxes of the French return, from Trade Republic's own
statements and from the imported transactions, side by side.

Trade Republic sends one statement per account and year: the "Imprimé Fiscal
Unique" for the French IBAN, a "Rapport fiscal" for the German one. Their boxes
are read from the PDF files downloaded by the synchronisation; the figures the
Cockpit computes from the transactions are put next to them, so that a gap
shows. For the current year no statement exists yet: the computation is shown
alone, as provisional.

Only the securities account (CTO) counts: the PEA has its own rules and is left
out. The gains follow the weighted average price method (prix moyen pondéré),
with the order fees and the transaction taxes in the cost and in the proceeds.

Nothing here tells which tax regime to choose or what to declare: the
application gives amounts and explanations, the return is the user's.
"""

from __future__ import annotations

import io
import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path

from .money import SHARE_EPSILON, ZERO, cents, dec, money, qty
from .portfolio import DIVIDENDS, INTEREST, SHARE_CATEGORIES, chronological

ACCOUNT = "CTO"
# Most tax treaties cap the foreign withholding that gives a credit at 15 %.
TREATY_RATE = Decimal("0.15")
TOLERANCE = Decimal("1.00")

# The boxes this page follows: code -> (form, label).
BOXES: dict[str, tuple[str, str]] = {
    "2DC": ("2042", "Revenus des actions et parts (dividendes)"),
    "2TS": ("2042", "Autres revenus distribués"),
    "2TR": ("2042", "Intérêts et produits de placement à revenu fixe"),
    "2AB": ("2042", "Crédit d'impôt sur valeurs étrangères"),
    "2CK": ("2042", "Prélèvement forfaitaire non libératoire déjà versé"),
    "2BH": ("2042", "Revenus déjà soumis aux prélèvements sociaux (CSG déductible)"),
    "2CG": ("2042", "Revenus déjà soumis aux prélèvements sociaux (sans CSG déductible)"),
    "2CA": ("2042", "Frais et charges déductibles"),
    "3VG": ("2042 C", "Plus-values de cession de valeurs mobilières"),
    "3VH": ("2042 C", "Moins-values de cession de valeurs mobilières"),
    "2VL": ("2042 C", "Impôt payé à l'étranger (titres non cotés, PEA)"),
}
# The boxes the Cockpit computes; the others come from the statements only.
COMPUTED = ("2DC", "2TR", "2AB", "2CK", "3VG", "3VH")

TRADE_REPUBLIC = {
    "etablissement": "Trade Republic Bank GmbH",
    "adresse": "Brunnenstraße 19-21, 10119 Berlin, Allemagne (à vérifier sur le relevé)",
    "succursale": "Trade Republic Bank GmbH, Branch France, boulevard Haussmann, Paris "
    "(adresse exacte sur l'IFU)",
}


# --------------------------------------------------------------------------
# Trade Republic's statements.
# --------------------------------------------------------------------------

_AMOUNT = r"-?\d{1,3}(?:[   .]\d{3})*(?:,\d+)?"
_BOX = re.compile(rf"(?:\b\d{{3}}/)?\b([23][A-Z]{{2}})\s+({_AMOUNT})(?=\s|$)")
_YEAR = re.compile(r"ann[ée]e (\d{4})", re.I)


@dataclass(frozen=True)
class Statement:
    path: str
    year: int
    account: str  # "IBAN FR" or "IBAN DE"
    boxes: dict[str, Decimal]


def _number(text: str) -> Decimal:
    return dec(re.sub(r"[   .]", "", text).replace(",", "."))


def parse_boxes(text: str) -> dict[str, Decimal]:
    """The first amount written right after each known box code."""
    found: dict[str, Decimal] = {}
    for line in text.splitlines():
        for code, amount in _BOX.findall(line):
            if code in BOXES and code not in found:
                found[code] = _number(amount)
    return found


def is_statement(path: Path) -> bool:
    name = path.name.lower()
    return path.suffix.lower() == ".pdf" and (
        "imprimé fiscal unique" in name or "rapport fiscal" in name
    )


def describe(path: Path, text: str) -> tuple[int, str] | None:
    """Year and account of a statement, from its file name (or its text)."""
    match = _YEAR.search(path.name) or _YEAR.search(text)
    if not match:
        return None
    name = path.name.upper()
    account = "IBAN FR" if "IBAN FR" in name or "IMPRIMÉ FISCAL UNIQUE" in name else "IBAN DE"
    return int(match.group(1)), account


def pdf_text(path: Path) -> str:
    from pypdf import PdfReader

    return "\n".join(page.extract_text() or "" for page in PdfReader(str(path)).pages)


def read_statements(folder: Path, reader=pdf_text) -> list[Statement]:
    out = []
    for path in sorted(p for p in folder.rglob("*") if p.is_file() and is_statement(p)):
        try:
            text = reader(path)
        except Exception:  # an unreadable file is skipped, not fatal
            continue
        described = describe(path, text)
        if described is None:
            continue
        out.append(Statement(path.relative_to(folder).as_posix(), *described, parse_boxes(text)))
    return out


# --------------------------------------------------------------------------
# The computation from the transactions.
# --------------------------------------------------------------------------


@dataclass
class Sale:
    day: str
    isin: str
    name: str
    shares: Decimal
    proceeds: Decimal  # after fees and taxes
    cost: Decimal  # weighted average price, fees included
    result: Decimal


def sales(rows: Iterable, with_fees: bool = True) -> list[Sale]:
    """Every sale of the securities account, at weighted average price.

    With fees (the law, article 150-0 D of the tax code): the acquisition price
    carries the purchase fees and the sale price is net of the sale fees.
    Without fees: the way Trade Republic's statements count, for comparison."""
    held: dict[str, Decimal] = {}
    cost: dict[str, Decimal] = {}
    names: dict[str, str] = {}
    out = []
    for row in chronological(rows):
        if row["account_id"] != ACCOUNT or not row["isin"]:
            continue
        if str(row["category"]) not in SHARE_CATEGORIES:
            continue
        isin, kind = str(row["isin"]), str(row["type"])
        names[isin] = str(row["name"] or names.get(isin) or isin)
        quantity = abs(dec(row["shares"]))
        value = abs(dec(row["amount"]))
        charges = -dec(row["fee"]) - dec(row["tax"]) if with_fees else ZERO
        if kind == "BUY":
            held[isin] = held.get(isin, ZERO) + quantity
            cost[isin] = cost.get(isin, ZERO) + value + charges
        elif kind == "SELL":
            owned = held.get(isin, ZERO)
            if owned < SHARE_EPSILON:
                released = ZERO
            elif owned - quantity < SHARE_EPSILON:
                released = cost.get(isin, ZERO)
            else:
                released = cost.get(isin, ZERO) * quantity / owned
            proceeds = value - charges
            out.append(
                Sale(
                    str(row["date"]),
                    isin,
                    names[isin],
                    quantity,
                    proceeds,
                    released,
                    proceeds - released,
                )  # fmt: skip
            )
            cost[isin] = cost.get(isin, ZERO) - released
            held[isin] = max(owned - quantity, ZERO)
            if held[isin] < SHARE_EPSILON:
                held[isin], cost[isin] = ZERO, ZERO
        else:
            # Split, bonus issue, migration: the quantity moves, the cost stays.
            held[isin] = held.get(isin, ZERO) + dec(row["shares"])
    return out


def computed(rows: list, year: int) -> dict[str, Decimal]:
    """The boxes as the transactions give them. Dividends are exported net of the
    tax withheld: the gross amount adds the withholding back."""
    prefix = str(year)
    boxes = dict.fromkeys(COMPUTED, ZERO)
    for row in rows:
        if row["account_id"] != ACCOUNT or not str(row["date"]).startswith(prefix):
            continue
        kind = str(row["type"])
        withheld = -dec(row["tax"])
        if kind in DIVIDENDS:
            gross = dec(row["amount"]) + withheld
            boxes["2DC"] += gross
            if str(row["isin"] or "").startswith("FR"):
                boxes["2CK"] += withheld
            else:
                boxes["2AB"] += min(withheld, gross * TREATY_RATE)
        elif kind in INTEREST:
            boxes["2TR"] += dec(row["amount"]) + withheld
            boxes["2CK"] += withheld
    net = net_result(rows, year)
    boxes["3VG"] = net if net > 0 else ZERO
    boxes["3VH"] = -net if net < 0 else ZERO
    return {code: cents(value) for code, value in boxes.items()}


def net_result(rows: list, year: int, with_fees: bool = True) -> Decimal:
    prefix = str(year)
    return sum((s.result for s in sales(rows, with_fees) if s.day.startswith(prefix)), ZERO)


# --------------------------------------------------------------------------
# The year, put together.
# --------------------------------------------------------------------------


def year_view(rows: list, statements: list[Statement], year: int, today: date) -> dict:
    mine = [s for s in statements if s.year == year]
    from_tr: dict[str, Decimal] = {}
    for statement in mine:
        for code, amount in statement.boxes.items():
            from_tr[code] = from_tr.get(code, ZERO) + amount
    tr_net = None
    if mine:
        # One statement per account, each with its own balance: the return carries
        # the balance of all of them, in 3VG or in 3VH.
        tr_net = from_tr.pop("3VG", ZERO) - from_tr.pop("3VH", ZERO)
        from_tr["3VG"] = tr_net if tr_net > 0 else ZERO
        from_tr["3VH"] = -tr_net if tr_net < 0 else ZERO
    ours = computed(rows, year)
    codes = [c for c in BOXES if c in ours or c in from_tr]
    lines = []
    for code in codes:
        form, label = BOXES[code]
        tr = from_tr.get(code) if mine else None
        cockpit = ours.get(code)
        gap = cents(cockpit - tr) if tr is not None and cockpit is not None else None
        if mine and (tr is None or tr == 0) and (cockpit is None or cockpit == 0):
            continue
        lines.append(
            {
                "case": code,
                "formulaire": form,
                "libelle": label,
                "releve_tr": money(tr),
                "cockpit": money(cockpit),
                "ecart": money(gap),
                "a_verifier": gap is not None and abs(gap) > TOLERANCE,
            }
        )
    year_sales = [s for s in sales(rows) if s.day.startswith(str(year))]
    net = net_result(rows, year)
    without_fees = net_result(rows, year, with_fees=False)
    return {
        "plus_values": {
            "net_cockpit": money(net),
            "net_sans_frais": money(without_fees),
            "net_tr": money(tr_net),
            "frais": money(net - without_fees),
            "comptes": len(mine),
        },
        "annee": year,
        "declaration": f"printemps {year + 1}",
        "provisoire": not mine or year >= today.year,
        "releves": [{"fichier": s.path, "compte": s.account} for s in mine],
        "cases": lines,
        "ecarts": sum(1 for line in lines if line["a_verifier"]),
        "cessions": [
            {
                "date": s.day,
                "isin": s.isin,
                "nom": s.name,
                "quantite": qty(s.shares),
                "prix_cession": money(s.proceeds),
                "prix_revient": money(s.cost),
                "resultat": money(s.result),
            }
            for s in year_sales
        ],
        "comptes_3916": accounts_3916(statements, year),
    }


def accounts_3916(statements: list[Statement], year: int) -> list[dict]:
    """The accounts to report on form 3916, as far as the statements show them."""
    seen = sorted({s.account for s in statements if s.year <= year}) or ["IBAN DE"]
    out = []
    for account in seen:
        out.append(
            {
                "compte": f"Compte espèces et compte-titres ({account})",
                "etablissement": TRADE_REPUBLIC["etablissement"],
                "adresse": TRADE_REPUBLIC["adresse"]
                if account == "IBAN DE"
                else TRADE_REPUBLIC["succursale"],
                "obligation": "À déclarer : compte ouvert en Allemagne."
                if account == "IBAN DE"
                else "Incertain : compte tenu par la succursale française d'une banque "
                "allemande. Vérifier la notice du 3916 ou interroger le service des impôts.",
                "numero": "À compléter (non conservé par l'application)",
            }
        )
    return out


def years(rows: list, statements: list[Statement], today: date) -> list[int]:
    seen = {s.year for s in statements}
    seen |= {int(str(r["date"])[:4]) for r in rows if r["account_id"] == ACCOUNT}
    return sorted(y for y in seen if y <= today.year)


# --------------------------------------------------------------------------
# Excel export.
# --------------------------------------------------------------------------


def workbook(view: dict) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font

    book = Workbook()
    bold = Font(bold=True)

    def sheet(title: str, header: list[str], rows: list[list], first: bool = False):
        ws = book.active if first else book.create_sheet()
        ws.title = title
        ws.append(header)
        for cell in ws[1]:
            cell.font = bold
        for row in rows:
            ws.append(row)
        for column in ws.columns:
            width = max(len(str(c.value or "")) for c in column)
            ws.column_dimensions[column[0].column_letter].width = min(max(width + 2, 10), 70)
        return ws

    year = view["annee"]
    sheet(
        f"Cases {year}",
        ["Formulaire", "Case", "Libellé", "Relevé TR", "Cockpit", "Écart"],
        [
            [c["formulaire"], c["case"], c["libelle"], c["releve_tr"], c["cockpit"], c["ecart"]]
            for c in view["cases"]
        ],
        first=True,
    )
    sheet(
        "Cessions (2074)",
        [
            "Date",
            "ISIN",
            "Titre",
            "Quantité",
            "Prix de cession net",
            "Prix de revient (PMP)",
            "Résultat",
        ],  # fmt: skip
        [
            [
                s["date"],
                s["isin"],
                s["nom"],
                s["quantite"],
                s["prix_cession"],
                s["prix_revient"],
                s["resultat"],
            ]  # fmt: skip
            for s in view["cessions"]
        ],
    )
    sheet(
        "3916",
        ["Compte", "Établissement", "Adresse", "Obligation", "Numéro"],
        [
            [a["compte"], a["etablissement"], a["adresse"], a["obligation"], a["numero"]]
            for a in view["comptes_3916"]
        ],
    )
    notes = book.create_sheet("Notes")
    for line in NOTES:
        notes.append([line])
    notes.column_dimensions["A"].width = 110
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


NOTES = [
    "Aide au remplissage, pas un conseil fiscal. Les relevés de Trade Republic font foi.",
    "Compte-titres seulement : le PEA n'est pas traité.",
    "Plus-values au prix moyen pondéré, frais d'ordre et taxes compris (article 150-0 D "
    "du CGI). Les attestations de Trade Republic ne déduisent pas ces frais.",
    "Trade Republic envoie un relevé par compte (IBAN DE, IBAN FR) ; la déclaration porte "
    "le solde de l'ensemble, en 3VG ou en 3VH.",
    "Dividendes : montant brut = montant reçu + retenue à la source.",
    "PFU par défaut ; le barème progressif s'applique à tous les revenus du capital de "
    "l'année si la case 2OP est cochée.",
]
