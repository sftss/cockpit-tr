"""Budget categories: which category each transaction falls in, and why.

A category is worked out when the transactions are read, in this order:

1. the user's own choice for that transaction (or an assistant proposal the
   user accepted): never overwritten;
2. the user's rules, by priority, then the longest pattern;
3. the category of the recurring series the transaction belongs to;
4. the merchant code (MCC) of a card payment;
5. the transaction type (a purchase of shares is an investment, a dividend a
   financial income, a transfer between the user's own accounts is internal);
6. otherwise: "to categorise".

Only steps 1 (and the assistant's pending proposals) are stored, so a new rule
applies to the past and to the future at once. The budget covers every movement
of money: everyday spending and income, investment, and internal moves, which
are counted in no total.
"""

from __future__ import annotations

import sqlite3
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime

from .money import ZERO, cents, dec, money
from .portfolio import CARD, DIVIDENDS, INTEREST

KINDS = {
    "depense": "Dépenses",
    "revenu": "Revenus",
    "investissement": "Investissement",
    "interne": "Mouvements internes",
}
MATCH_TYPES = {"contient": "contient", "commence": "commence par", "egal": "est exactement"}
ORIGINS = {
    "manuel": "choisie à la main",
    "assistant": "proposée par l'assistant, acceptée",
    "regle": "règle",
    "recurrent": "récurrent",
    "mcc": "code commerçant",
    "type": "type d'opération",
}

INVESTMENT_TYPES = {"BUY", "SELL"}
NO_MONEY = {"SPLIT", "BONUS_ISSUE", "MIGRATION"}

# Merchant category codes (ISO 18245) -> built-in category.
MCC: dict[str, str] = {}
for key, codes in {
    "courses": "5300 5411 5422 5441 5451 5462 5499",
    "restaurants": "5811 5812 5813 5814",
    "transports": "4011 4111 4112 4121 4131 4784 4789 5541 5542 7512 7523",
    "voyages": "4411 4511 4582 4722 7011 7012",
    "abonnements": "4812 4814 4899 5815 5816 5817 5818 5968",
    "sante": "5122 5912 5975 5976 8011 8021 8031 8041 8042 8043 8049 8050 8062 8071 8099",
    "loisirs": "5940 5941 5942 5945 7832 7841 7911 7922 7929 7932 7933 7941 7991 7992 7993 "
    "7994 7996 7997 7998 7999",
    "shopping": "5200 5310 5311 5331 5399 5611 5621 5631 5641 5651 5655 5661 5691 5699 5712 "
    "5719 5722 5732 5733 5734 5735 5944 5947 5948 5964 5965 5969 5977 5999",
    "retraits": "6010 6011",
    "logement": "4900 6513",
    "frais": "6012 9311 9399",
}.items():
    for code in codes.split():
        MCC[code] = key


def _mcc_key(code: str) -> str | None:
    if code in MCC:
        return MCC[code]
    if code.isdigit():
        number = int(code)
        if 3000 <= number <= 3299:
            return "voyages"  # airlines
        if 3351 <= number <= 3441:
            return "transports"  # car rental
        if 3501 <= number <= 3999:
            return "voyages"  # hotels
    return None


class CategoryError(ValueError):
    """A request the budget cannot carry out, said in plain words."""


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def normalise(value: str | None) -> str:
    return " ".join((value or "").lower().split())


# --------------------------------------------------------------------------
# Categories and rules.
# --------------------------------------------------------------------------


def categories(conn: sqlite3.Connection, with_archived: bool = True) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM categories ORDER BY "
        "CASE kind WHEN 'depense' THEN 0 WHEN 'revenu' THEN 1 WHEN 'investissement' THEN 2 "
        "ELSE 3 END, name"
    ).fetchall()
    return [
        {
            "id": r["id"],
            "nom": r["name"],
            "famille": r["kind"],
            "parent": r["parent_id"],
            "archivee": bool(r["archived"]),
        }
        for r in rows
        if with_archived or not r["archived"]
    ]


def _category(conn: sqlite3.Connection, category_id: object) -> sqlite3.Row:
    try:
        key = int(category_id)  # type: ignore[arg-type]
    except (TypeError, ValueError) as exc:
        raise CategoryError("Catégorie inconnue.") from exc
    row = conn.execute("SELECT * FROM categories WHERE id = ?", (key,)).fetchone()
    if row is None:
        raise CategoryError("Catégorie inconnue.")
    return row


def create_category(conn: sqlite3.Connection, data: dict) -> int:
    name = str(data.get("nom") or "").strip()[:60]
    kind = data.get("famille")
    if not name:
        raise CategoryError("Le nom est vide.")
    if kind not in KINDS:
        raise CategoryError("Famille attendue : depense, revenu, investissement ou interne.")
    parent = data.get("parent")
    if parent is not None:
        row = _category(conn, parent)
        if row["parent_id"] is not None:
            raise CategoryError("Une sous-catégorie ne peut pas en contenir une autre.")
        if row["kind"] != kind:
            raise CategoryError("Une sous-catégorie est de la même famille que sa catégorie.")
    cursor = conn.execute(
        "INSERT INTO categories (name, kind, parent_id, created_at) VALUES (?, ?, ?, ?)",
        (name, kind, parent, _now()),
    )
    conn.commit()
    return int(cursor.lastrowid)


def update_category(conn: sqlite3.Connection, category_id: int, data: dict) -> None:
    row = _category(conn, category_id)
    if "nom" in data:
        name = str(data["nom"] or "").strip()[:60]
        if not name:
            raise CategoryError("Le nom est vide.")
        conn.execute("UPDATE categories SET name = ? WHERE id = ?", (name, row["id"]))
    if "archivee" in data:
        archived = int(bool(data["archivee"]))
        # Archiving a category archives its sub-categories; nothing is deleted.
        conn.execute(
            "UPDATE categories SET archived = ? WHERE id = ? OR parent_id = ?",
            (archived, row["id"], row["id"]),
        )
    conn.commit()


def rules(conn: sqlite3.Connection) -> list[dict]:
    names = {c["id"]: c["nom"] for c in categories(conn)}
    return [
        {
            "id": r["id"],
            "type": r["match_type"],
            "motif": r["pattern"],
            "categorie": r["category_id"],
            "categorie_nom": names.get(r["category_id"]),
            "priorite": r["priority"],
            "origine": r["origin"],
        }
        for r in conn.execute("SELECT * FROM category_rules ORDER BY priority DESC, pattern")
    ]


def _rule_values(conn: sqlite3.Connection, data: dict) -> dict:
    kind = data.get("type", "contient")
    if kind not in MATCH_TYPES:
        raise CategoryError("Type de règle attendu : contient, commence ou egal.")
    pattern = normalise(str(data.get("motif") or ""))
    if len(pattern) < 2:
        raise CategoryError("Le motif doit compter au moins deux caractères.")
    category = _category(conn, data.get("categorie"))
    try:
        priority = int(data.get("priorite") or 0)
    except (TypeError, ValueError) as exc:
        raise CategoryError("Priorité illisible.") from exc
    return {
        "match_type": kind,
        "pattern": pattern,
        "category_id": category["id"],
        "priority": priority,
    }


def create_rule(conn: sqlite3.Connection, data: dict, origin: str = "manuel") -> int:
    values = _rule_values(conn, data)
    found = conn.execute(
        "SELECT id FROM category_rules WHERE match_type = ? AND pattern = ?",
        (values["match_type"], values["pattern"]),
    ).fetchone()
    if found:
        conn.execute(
            "UPDATE category_rules SET category_id = ?, priority = ? WHERE id = ?",
            (values["category_id"], values["priority"], found["id"]),
        )
        conn.commit()
        return int(found["id"])
    cursor = conn.execute(
        "INSERT INTO category_rules (match_type, pattern, category_id, priority, origin, "
        "created_at) VALUES (?, ?, ?, ?, ?, ?)",
        (*values.values(), origin, _now()),
    )
    conn.commit()
    return int(cursor.lastrowid)


def update_rule(conn: sqlite3.Connection, rule_id: int, data: dict) -> None:
    if conn.execute("SELECT 1 FROM category_rules WHERE id = ?", (rule_id,)).fetchone() is None:
        raise KeyError(rule_id)
    values = _rule_values(conn, data)
    try:
        conn.execute(
            "UPDATE category_rules SET match_type = ?, pattern = ?, category_id = ?, priority = ? "
            "WHERE id = ?",
            (*values.values(), rule_id),
        )
    except sqlite3.IntegrityError as exc:
        raise CategoryError("Une règle identique existe déjà.") from exc
    conn.commit()


def delete_rule(conn: sqlite3.Connection, rule_id: int) -> None:
    if conn.execute("DELETE FROM category_rules WHERE id = ?", (rule_id,)).rowcount == 0:
        raise KeyError(rule_id)
    conn.commit()


def matches(match_type: str, pattern: str, label: str) -> bool:
    if not label:
        return False
    if match_type == "contient":
        return pattern in label
    if match_type == "commence":
        return label.startswith(pattern)
    return label == pattern


# --------------------------------------------------------------------------
# Working out each transaction's category.
# --------------------------------------------------------------------------


@dataclass
class Entry:
    transaction_id: str
    day: str
    account: str
    kind_of_operation: str
    label: str
    detail: str
    mcc: str
    amount: object  # Decimal: the cash effect, fees and taxes included
    category_id: int | None
    origin: str | None
    suggestion: int | None


def _label(row: sqlite3.Row) -> str:
    return (row["name"] or row["counterparty_name"] or row["description"] or "").strip()


INTERNAL_WINDOW_DAYS = 3
INFLOWS = {"TRANSFER_IN", "TRANSFER_INBOUND", "CUSTOMER_INPAYMENT"}


def _is_outflow_to_self(row) -> bool:
    if dec(row["amount"]) >= 0:
        return False
    if row["type"] == "TRANSFER_OUT":
        return True
    # A card top-up of the broker account, paid from the bank.
    return row["type"] in CARD and "trade republic" in normalise(row["name"])


def _internal_pairs(rows) -> set[str]:
    """Money leaving one of the user's accounts and arriving on another: same
    amount (the arrival before or after the top-up fee), within three days."""
    arrivals = defaultdict(list)
    for row in rows:
        if row["type"] in INFLOWS and dec(row["amount"]) > 0:
            gross = cents(dec(row["amount"]))
            net = cents(gross + dec(row["fee"]))  # the fee is exported negative
            for value in {gross, net}:
                arrivals[value].append(row)
    paired: set[str] = set()
    for row in sorted(rows, key=lambda r: (r["date"], r["transaction_id"])):
        if not _is_outflow_to_self(row) or row["transaction_id"] in paired:
            continue
        day = date.fromisoformat(row["date"])
        candidates = [
            other
            for other in arrivals.get(cents(-dec(row["amount"])), [])
            if other["account_id"] != row["account_id"]
            and other["transaction_id"] not in paired
            and -1 <= (date.fromisoformat(other["date"]) - day).days <= INTERNAL_WINDOW_DAYS
        ]
        if candidates:
            twin = min(candidates, key=lambda o: abs((date.fromisoformat(o["date"]) - day).days))
            paired |= {row["transaction_id"], twin["transaction_id"]}
    return paired


def internal_ids(conn: sqlite3.Connection) -> set[str]:
    """Transactions that only move money between the user's own accounts."""
    return _internal_pairs(
        conn.execute(
            "SELECT transaction_id, date, account_id, type, name, amount, fee FROM transactions"
        ).fetchall()
    )


def entries(conn: sqlite3.Connection) -> list[Entry]:
    rows = conn.execute(
        "SELECT transaction_id, date, account_id, type, name, counterparty_name, description, "
        "mcc_code, amount, fee, tax FROM transactions ORDER BY datetime DESC, transaction_id"
    ).fetchall()
    builtin = {
        r["builtin"]: r["id"]
        for r in conn.execute("SELECT id, builtin FROM categories WHERE builtin IS NOT NULL")
    }
    chosen = {
        r["transaction_id"]: (r["category_id"], r["origin"])
        for r in conn.execute("SELECT * FROM transaction_categories")
    }
    proposed = {
        r["transaction_id"]: r["category_id"]
        for r in conn.execute("SELECT * FROM category_suggestions")
    }
    series = {
        r["transaction_id"]: r["category_id"]
        for r in conn.execute(
            "SELECT l.transaction_id, s.category_id FROM recurring_links l "
            "JOIN recurring_series s ON s.id = l.series_id "
            "WHERE s.category_id IS NOT NULL AND s.status = 'confirme'"
        )
    }
    rule_list = [
        (r["match_type"], r["pattern"], r["category_id"])
        for r in conn.execute(
            "SELECT * FROM category_rules ORDER BY priority DESC, LENGTH(pattern) DESC, id"
        )
    ]
    internal = _internal_pairs(rows)

    out = []
    for row in rows:
        kind = row["type"]
        if kind in NO_MONEY:
            continue
        # Income is exported net of the tax withheld; trades carry fees and taxes apart.
        amount = dec(row["amount"])
        if kind not in DIVIDENDS and kind not in INTEREST:
            amount += dec(row["fee"]) + dec(row["tax"])
        if amount == 0:
            continue
        label = _label(row)
        normal = normalise(label)
        tid = row["transaction_id"]
        category, origin = None, None
        if tid in chosen:
            category, origin = chosen[tid]
        else:
            for match_type, pattern, rule_category in rule_list:
                if matches(match_type, pattern, normal):
                    category, origin = rule_category, "regle"
                    break
        if category is None and tid in series:
            category, origin = series[tid], "recurrent"
        if category is None and kind in CARD:
            key = _mcc_key(str(row["mcc_code"] or "").strip())
            if amount > 0:
                key = "remboursements"
            if key:
                category, origin = builtin.get(key), "mcc"
        if category is None:
            key = None
            if tid in internal:
                key = "virements_internes"
            elif kind in INVESTMENT_TYPES:
                key = "investissement"
            elif kind in DIVIDENDS or kind in INTEREST:
                key = "revenus_financiers"
            elif kind == "CUSTOMER_INPAYMENT":
                key = "apports"
            elif kind in ("TAX_OPTIMIZATION", "PEA_MARKETING"):
                key = "autres_revenus"
            elif kind == "ATM_WITHDRAWAL":
                key = "retraits"
            elif kind == "BANK_FEE":
                key = "frais"
            if key:
                category, origin = builtin.get(key), "type"
        out.append(
            Entry(
                tid,
                row["date"],
                row["account_id"],
                kind,
                label,
                row["description"] or "",
                str(row["mcc_code"] or ""),
                amount,
                category,
                origin,
                proposed.get(tid) if category is None else None,
            )
        )
    return out


def _view(entry: Entry, names: dict[int, dict]) -> dict:
    category = names.get(entry.category_id) if entry.category_id else None
    suggestion = names.get(entry.suggestion) if entry.suggestion else None
    return {
        "id": entry.transaction_id,
        "date": entry.day,
        "compte": entry.account,
        "type": entry.kind_of_operation,
        "libelle": entry.label or entry.kind_of_operation,
        "mcc": entry.mcc or None,
        "montant": money(entry.amount),
        "categorie": entry.category_id,
        "categorie_nom": category["nom"] if category else None,
        "famille": category["famille"] if category else None,
        "origine": entry.origin,
        "proposition": entry.suggestion,
        "proposition_nom": suggestion["nom"] if suggestion else None,
    }


def transactions(
    conn: sqlite3.Connection,
    month: str | None = None,
    category: int | None = None,
    kind: str | None = None,
    query: str | None = None,
    uncategorised: bool = False,
    limit: int = 500,
    account: str | None = None,
) -> dict:
    names = {c["id"]: c for c in categories(conn)}
    selected = []
    needle = normalise(query)
    pending = 0
    for entry in entries(conn):
        if entry.category_id is None:
            pending += 1
        if month and not entry.day.startswith(month):
            continue
        if account and entry.account != account:
            continue
        if uncategorised and entry.category_id is not None:
            continue
        if category is not None and entry.category_id != category:
            parent = names.get(entry.category_id or -1, {}).get("parent")
            if parent != category:
                continue
        if kind:
            family = names.get(entry.category_id or -1, {}).get("famille")
            if family != kind:
                continue
        if (
            needle
            and needle not in normalise(entry.label)
            and needle not in normalise(entry.detail)
        ):
            continue
        selected.append(entry)
    total_in = sum((e.amount for e in selected if e.amount > 0), ZERO)
    total_out = sum((e.amount for e in selected if e.amount < 0), ZERO)
    return {
        "nombre": len(selected),
        "entrees": money(total_in),
        "sorties": money(total_out),
        "a_categoriser": pending,
        "transactions": [_view(e, names) for e in selected[:limit]],
    }


def month_view(conn: sqlite3.Connection, month: str | None = None) -> dict:
    """Totals by family and by category, for a month and the month before."""
    month = month or date.today().strftime("%Y-%m")
    year, number = (int(x) for x in month.split("-"))
    previous = f"{year - 1}-12" if number == 1 else f"{year}-{number - 1:02d}"
    names = {c["id"]: c for c in categories(conn)}

    def top(category_id: int | None) -> int | None:
        if category_id is None:
            return None
        parent = names.get(category_id, {}).get("parent")
        return parent if parent is not None else category_id

    totals: dict[str, dict] = {
        month: defaultdict(lambda: ZERO),
        previous: defaultdict(lambda: ZERO),
    }
    families: dict[str, dict] = {m: defaultdict(lambda: ZERO) for m in (month, previous)}
    for entry in entries(conn):
        m = entry.day[:7]
        if m not in totals:
            continue
        key = top(entry.category_id)
        totals[m][key] += entry.amount
        family = names[key]["famille"] if key is not None else "a_categoriser"
        families[m][family] += entry.amount

    rows = []
    for key in set(totals[month]) | set(totals[previous]):
        rows.append(
            {
                "categorie": key,
                "nom": names[key]["nom"] if key is not None else "À catégoriser",
                "famille": names[key]["famille"] if key is not None else "a_categoriser",
                "montant": money(totals[month][key]),
                "mois_precedent": money(totals[previous][key]),
            }
        )
    rows.sort(key=lambda r: (r["famille"], r["montant"]))
    return {
        "mois": month,
        "mois_precedent": previous,
        "familles": {
            family: {
                "montant": money(families[month][family]),
                "mois_precedent": money(families[previous][family]),
            }  # fmt: skip
            for family in [*KINDS, "a_categoriser"]
        },
        "categories": rows,
    }


# --------------------------------------------------------------------------
# Choices, rules learnt, proposals.
# --------------------------------------------------------------------------


def _require_transaction(conn: sqlite3.Connection, transaction_id: str) -> sqlite3.Row:
    row = conn.execute(
        "SELECT * FROM transactions WHERE transaction_id = ?", (transaction_id,)
    ).fetchone()
    if row is None:
        raise KeyError(transaction_id)
    return row


def set_category(
    conn: sqlite3.Connection, transaction_id: str, category_id: int | None, origin: str = "manuel"
) -> None:
    """The user's choice for one transaction; None gives it back to the rules."""
    _require_transaction(conn, transaction_id)
    conn.execute("DELETE FROM category_suggestions WHERE transaction_id = ?", (transaction_id,))
    if category_id is None:
        conn.execute(
            "DELETE FROM transaction_categories WHERE transaction_id = ?", (transaction_id,)
        )
    else:
        category = _category(conn, category_id)
        conn.execute(
            "INSERT INTO transaction_categories (transaction_id, category_id, origin, updated_at) "
            "VALUES (?, ?, ?, ?) ON CONFLICT (transaction_id) DO UPDATE SET "
            "category_id = excluded.category_id, origin = excluded.origin, "
            "updated_at = excluded.updated_at",
            (transaction_id, category["id"], origin, _now()),
        )
    conn.commit()


def preview(conn: sqlite3.Connection, data: dict) -> dict:
    """What a rule would catch, before it exists: transactions not chosen by hand."""
    kind = data.get("type", "contient")
    pattern = normalise(str(data.get("motif") or ""))
    if kind not in MATCH_TYPES or len(pattern) < 2:
        return {"nombre": 0, "exemples": []}
    caught = [
        e
        for e in entries(conn)
        if e.origin not in ("manuel", "assistant") and matches(kind, pattern, normalise(e.label))
    ]
    return {
        "nombre": len(caught),
        "exemples": [
            {"date": e.day, "libelle": e.label, "montant": money(e.amount)} for e in caught[:5]
        ],
    }


def learn(conn: sqlite3.Connection, transaction_id: str, category_id: int) -> dict:
    """A rule from one transaction: its label, as 'is exactly'."""
    row = _require_transaction(conn, transaction_id)
    label = normalise(_label(row))
    if len(label) < 2:
        raise CategoryError("Cette transaction n'a pas de libellé exploitable.")
    data = {"type": "egal", "motif": label, "categorie": category_id}
    caught = preview(conn, data)["nombre"]
    rule_id = create_rule(conn, data, origin="appris")
    return {"regle": rule_id, "transactions": caught}


def suggest(conn: sqlite3.Connection, proposals: list[dict]) -> dict:
    """The assistant's proposals, kept until the user accepts or refuses them."""
    by_name = {normalise(c["nom"]): c["id"] for c in categories(conn, with_archived=False)}
    open_ids = {e.transaction_id for e in entries(conn) if e.category_id is None}
    saved, refused = 0, []
    for item in proposals:
        tid = str(item.get("transaction") or "")
        name = normalise(str(item.get("categorie") or ""))
        if tid not in open_ids:
            refused.append(f"{tid} : déjà catégorisée ou inconnue")
            continue
        if name not in by_name:
            refused.append(f"{tid} : catégorie inconnue « {item.get('categorie')} »")
            continue
        conn.execute(
            "INSERT INTO category_suggestions (transaction_id, category_id, created_at) "
            "VALUES (?, ?, ?) ON CONFLICT (transaction_id) DO UPDATE SET "
            "category_id = excluded.category_id, created_at = excluded.created_at",
            (tid, by_name[name], _now()),
        )
        saved += 1
    conn.commit()
    return {"enregistrees": saved, "refusees": refused}


def accept(conn: sqlite3.Connection, transaction_id: str) -> None:
    found = conn.execute(
        "SELECT category_id FROM category_suggestions WHERE transaction_id = ?", (transaction_id,)
    ).fetchone()
    if found is None:
        raise KeyError(transaction_id)
    set_category(conn, transaction_id, found["category_id"], origin="assistant")


def refuse(conn: sqlite3.Connection, transaction_id: str) -> None:
    if (
        conn.execute(
            "DELETE FROM category_suggestions WHERE transaction_id = ?", (transaction_id,)
        ).rowcount
        == 0
    ):
        raise KeyError(transaction_id)
    conn.commit()
