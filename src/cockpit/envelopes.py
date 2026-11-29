"""Budget envelopes: a monthly amount per category, over the calendar month.

For spending the amount is a cap; for investment it is a target. What was spent
(or invested) is worked out when read, from the categorised transactions: a
refund lowers the spending, a sale lowers the amount invested. An envelope on a
category covers its sub-categories, so a category and one of its children never
both carry one.

Each month starts afresh: nothing left over is carried to the next one. Changing
an amount opens a new period from the chosen month; the months before keep the
amount they had. Nothing is blocked and nothing is urged: an overspend is shown
as a fact, never as an alert.
"""

from __future__ import annotations

import calendar
import sqlite3
from collections import defaultdict
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal

from . import categorize
from .money import ZERO, dec, money

FAMILIES = ("depense", "investissement")
AVERAGE_MONTHS = 3


class EnvelopeError(ValueError):
    """A request the budget cannot carry out, said in plain words."""


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def check_month(value: str | None) -> str:
    text = str(value or "")
    try:
        datetime.strptime(text, "%Y-%m")
    except ValueError as exc:
        raise EnvelopeError("Mois attendu au format AAAA-MM.") from exc
    return text


def shift(month: str, months: int) -> str:
    year, number = (int(x) for x in month.split("-"))
    index = year * 12 + number - 1 + months
    return f"{index // 12}-{index % 12 + 1:02d}"


def _active(conn: sqlite3.Connection, month: str) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM envelopes WHERE start_month <= ? AND (end_month IS NULL OR end_month >= ?)",
        (month, month),
    ).fetchall()


def _family_tree(conn: sqlite3.Connection) -> tuple[dict[int, dict], dict[int, set[int]]]:
    names = {c["id"]: c for c in categorize.categories(conn)}
    children: dict[int, set[int]] = defaultdict(set)
    for c in names.values():
        if c["parent"] is not None:
            children[c["parent"]].add(c["id"])
    return names, children


# --------------------------------------------------------------------------
# Changes.
# --------------------------------------------------------------------------


def set_amount(conn: sqlite3.Connection, category_id: int, amount: object, since: str) -> None:
    """The envelope of a category from a month on; the months before are kept."""
    since = check_month(since)
    names, children = _family_tree(conn)
    category = names.get(category_id)
    if category is None:
        raise EnvelopeError("Catégorie inconnue.")
    if category["famille"] not in FAMILIES:
        raise EnvelopeError("Une enveloppe se pose sur une dépense ou sur l'investissement.")
    try:
        value = dec(str(amount).replace(",", ".").replace(" ", ""))
    except ValueError as exc:
        raise EnvelopeError("Montant illisible.") from exc
    if value <= 0:
        raise EnvelopeError("Le montant doit être positif.")
    related = set(children.get(category_id, set()))
    if category["parent"] is not None:
        related.add(category["parent"])
    clash = conn.execute(
        f"SELECT category_id FROM envelopes WHERE category_id IN ({','.join('?' * len(related))}) "
        "AND (end_month IS NULL OR end_month >= ?)",
        [*related, since],
    ).fetchone() if related else None  # fmt: skip
    if clash:
        other = names[clash["category_id"]]["nom"]
        raise EnvelopeError(
            f"« {other} » a déjà une enveloppe : une catégorie et sa sous-catégorie n'en ont "
            "pas chacune."
        )
    _close(conn, category_id, since)
    conn.execute(
        "INSERT INTO envelopes (category_id, amount, start_month, created_at) VALUES (?, ?, ?, ?)",
        (category_id, str(value.quantize(Decimal("0.01"))), since, _now()),
    )
    conn.commit()


def _close(conn: sqlite3.Connection, category_id: int, since: str) -> None:
    """End what runs from `since` on: periods starting then or later go, others stop before."""
    conn.execute(
        "DELETE FROM envelopes WHERE category_id = ? AND start_month >= ?", (category_id, since)
    )
    conn.execute(
        "UPDATE envelopes SET end_month = ? WHERE category_id = ? "
        "AND (end_month IS NULL OR end_month >= ?)",
        (shift(since, -1), category_id, since),
    )


def remove(conn: sqlite3.Connection, category_id: int, since: str) -> None:
    since = check_month(since)
    if not conn.execute(
        "SELECT 1 FROM envelopes WHERE category_id = ? AND (end_month IS NULL OR end_month >= ?)",
        (category_id, since),
    ).fetchone():
        raise KeyError(category_id)
    _close(conn, category_id, since)
    conn.commit()


# --------------------------------------------------------------------------
# Reading.
# --------------------------------------------------------------------------


def _used_by_month(conn: sqlite3.Connection) -> dict[tuple[str, int], Decimal]:
    """Money gone out (positive) per month and top category; refunds and sales lower it."""
    names, _ = _family_tree(conn)
    out: dict[tuple[str, int], Decimal] = defaultdict(lambda: ZERO)
    for entry in categorize.entries(conn):
        if entry.category_id is None:
            continue
        month = entry.day[:7]
        out[(month, entry.category_id)] -= entry.amount
        parent = names.get(entry.category_id, {}).get("parent")
        if parent is not None:
            out[(month, parent)] -= entry.amount
    return out


def suggestion(conn: sqlite3.Connection, category_id: int, month: str | None = None) -> dict:
    """The average of the three complete months before `month`, to the euro."""
    month = check_month(month or date.today().strftime("%Y-%m"))
    used = _used_by_month(conn)
    months = [shift(month, -i) for i in range(1, AVERAGE_MONTHS + 1)]
    values = [max(used.get((m, category_id), ZERO), ZERO) for m in months]
    average = (sum(values, ZERO) / len(values)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return {"montant": money(average), "mois": sorted(months)}


def _month_progress(month: str, today: date) -> Decimal:
    current = today.strftime("%Y-%m")
    if month < current:
        return Decimal(1)
    if month > current:
        return ZERO
    days = calendar.monthrange(today.year, today.month)[1]
    return Decimal(today.day) / days


def month_view(
    conn: sqlite3.Connection, month: str | None = None, today: date | None = None
) -> dict:
    today = today or date.today()
    month = check_month(month or today.strftime("%Y-%m"))
    names, children = _family_tree(conn)
    used = _used_by_month(conn)
    progress = _month_progress(month, today)
    cards = []
    covered: set[int] = set()
    for row in _active(conn, month):
        category = names.get(row["category_id"])
        if category is None:
            continue
        amount = dec(row["amount"])
        spent = used.get((month, row["category_id"]), ZERO)
        covered |= {row["category_id"], *children.get(row["category_id"], set())}
        share = spent / amount if amount else ZERO
        if category["famille"] == "investissement":
            state = "objectif_atteint" if spent >= amount else "en_cours"
        else:
            state = "depasse" if spent > amount else "dans_le_budget"
        cards.append(
            {
                "categorie": row["category_id"],
                "nom": category["nom"],
                "famille": category["famille"],
                "montant": money(amount),
                "consomme": money(spent),
                "restant": money(amount - spent),
                "part": float(share.quantize(Decimal("0.001"))),
                "part_du_mois": float(progress.quantize(Decimal("0.001"))),
                "etat": state,
                "depuis": row["start_month"],
            }
        )
    cards.sort(key=lambda c: (c["famille"] != "depense", c["nom"]))

    spending = [c for c in cards if c["famille"] == "depense"]
    all_spent = ZERO
    for entry in categorize.entries(conn):
        family = names.get(entry.category_id or -1, {}).get("famille")
        if entry.day.startswith(month) and family == "depense":
            all_spent -= entry.amount
    inside = sum((dec(str(c["consomme"])) for c in spending), ZERO)
    return {
        "mois": month,
        "part_du_mois": float(progress.quantize(Decimal("0.001"))),
        "enveloppes": cards,
        "total_plafonds": money(sum((dec(str(c["montant"])) for c in spending), ZERO)),
        "total_consomme": money(inside),
        "depenses_hors_enveloppes": money(all_spent - inside),
        "sans_enveloppe": [
            {"id": c["id"], "nom": c["nom"], "famille": c["famille"]}
            for c in names.values()
            if c["famille"] in FAMILIES
            and not c["archivee"]
            and c["id"] not in covered
            and (c["parent"] is None or c["parent"] not in covered)
            and not children.get(c["id"], set()) & covered
        ],  # fmt: skip
    }
