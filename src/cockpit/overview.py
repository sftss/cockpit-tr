"""Budget overview: where the money came from and where it went, over a period.

The figures come from the categorised transactions (`categorize.entries`), the
same ones as the Categories tab: a category counts for its net amount over the
period (a refund lowers a spending), sub-categories roll up into their parent,
and the internal moves (between the user's own accounts) count nowhere.

The flow is drawn as a Sankey: income on the left, spending and investment on
the right. When more came in than went out the difference is "Reste" on the
right; when more went out, it is "Pris sur l'épargne" on the left, so both sides
always add up to the same total. Nothing here judges the spending.
"""

from __future__ import annotations

import sqlite3
from collections import defaultdict
from datetime import date
from decimal import Decimal

from . import categorize
from .money import ZERO, money, ratio

TOP_SPENDING = 8
PERIODS = ("12m", "annee")


def period_range(period: str, today: date) -> tuple[str, str, str]:
    """(first day, last day, label) of a period: a month AAAA-MM, '12m' or 'annee'."""
    if period == "12m":
        index = today.year * 12 + today.month - 1 - 11
        start = date(index // 12, index % 12 + 1, 1)
        return start.isoformat(), today.isoformat(), "12 derniers mois"
    if period == "annee":
        return date(today.year, 1, 1).isoformat(), today.isoformat(), f"Depuis janvier {today.year}"
    try:
        year, month = (int(x) for x in period.split("-"))
        first = date(year, month, 1)
    except ValueError as exc:
        raise ValueError("Période attendue : AAAA-MM, 12m ou annee.") from exc
    following = date(year + (month == 12), month % 12 + 1, 1)
    last = date.fromordinal(following.toordinal() - 1)
    return first.isoformat(), last.isoformat(), first.strftime("%m/%Y")


def _top(names: dict[int, dict], category_id: int | None) -> int | None:
    if category_id is None:
        return None
    parent = names.get(category_id, {}).get("parent")
    return parent if parent is not None else category_id


def totals(conn: sqlite3.Connection, start: str, end: str) -> dict:
    """Net amount per top category over [start, end], plus the uncategorised in and out."""
    names = {c["id"]: c for c in categorize.categories(conn)}
    net: dict[int, Decimal] = defaultdict(lambda: ZERO)
    loose_in = loose_out = ZERO
    for entry in categorize.entries(conn):
        if not start <= entry.day <= end:
            continue
        key = _top(names, entry.category_id)
        if key is None:
            if entry.amount > 0:
                loose_in += entry.amount
            else:
                loose_out -= entry.amount
            continue
        if names[key]["famille"] == "interne":
            continue
        net[key] += entry.amount
    return {"names": names, "net": net, "loose_in": loose_in, "loose_out": loose_out}


def flows(conn: sqlite3.Connection, period: str, today: date | None = None) -> dict:
    today = today or date.today()
    start, end, label = period_range(period, today)
    data = totals(conn, start, end)
    names, net = data["names"], data["net"]

    left: list[dict] = []
    spending: list[dict] = []
    right_other: list[dict] = []
    for key, amount in net.items():
        category = names[key]
        node = {"categorie": key, "nom": category["nom"], "famille": category["famille"]}
        if amount > 0:
            name = "Désinvestissement" if category["famille"] == "investissement" else node["nom"]
            left.append({**node, "nom": name, "montant": amount})
        elif amount < 0:
            target = spending if category["famille"] == "depense" else right_other
            target.append({**node, "montant": -amount})
    if data["loose_in"]:
        left.append({"categorie": None, "nom": "Entrées à catégoriser", "famille": "a_categoriser",
                     "montant": data["loose_in"]})  # fmt: skip
    if data["loose_out"]:
        right_other.append({"categorie": None, "nom": "Sorties à catégoriser",
                            "famille": "a_categoriser", "montant": data["loose_out"]})  # fmt: skip

    spending.sort(key=lambda n: n["montant"], reverse=True)
    shown, rest = spending[:TOP_SPENDING], spending[TOP_SPENDING:]
    right = list(shown)
    if rest:
        right.append({"categorie": None, "nom": "Autres dépenses", "famille": "depense",
                      "montant": sum((n["montant"] for n in rest), ZERO)})  # fmt: skip
    right.extend(sorted(right_other, key=lambda n: n["montant"], reverse=True))
    left.sort(key=lambda n: n["montant"], reverse=True)

    total_in = sum((n["montant"] for n in left), ZERO)
    total_out = sum((n["montant"] for n in right), ZERO)
    if total_in > total_out:
        right.append({"categorie": None, "nom": "Reste", "famille": "reste",
                      "montant": total_in - total_out})  # fmt: skip
    elif total_out > total_in:
        left.append({"categorie": None, "nom": "Pris sur l'épargne", "famille": "epargne",
                     "montant": total_out - total_in})  # fmt: skip

    income = sum((n["montant"] for n in left if n["famille"] == "revenu"), ZERO)
    spent = sum((n["montant"] for n in spending), ZERO)
    invested = sum((-a for k, a in net.items() if names[k]["famille"] == "investissement"), ZERO)
    unsorted_out = data["loose_out"]
    return {
        "periode": period,
        "libelle": label,
        "debut": start,
        "fin": end,
        "sources": [_out(n) for n in left],
        "emplois": [_out(n) for n in right],
        "total": money(max(total_in, total_out)),
        "revenus": money(income),
        "depenses": money(spent),
        "investi": money(invested),
        "a_categoriser": money(unsorted_out),
        "part_non_depensee": ratio(income - spent - unsorted_out, income) if income else None,
        "classement": [
            {**_out(n), "part": ratio(n["montant"], spent) if spent else None} for n in spending
        ],
    }


def _out(node: dict) -> dict:
    return {**node, "montant": money(node["montant"])}


def category_detail(
    conn: sqlite3.Connection, category_id: int, period: str, today: date | None = None
) -> dict:
    """One category: its transactions over the period and its last twelve months."""
    today = today or date.today()
    start, end, label = period_range(period, today)
    names = {c["id"]: c for c in categorize.categories(conn)}
    if category_id not in names:
        raise KeyError(category_id)
    months = []
    index = today.year * 12 + today.month - 1
    for back in range(11, -1, -1):
        m = index - back
        months.append(f"{m // 12}-{m % 12 + 1:02d}")
    by_month: dict[str, Decimal] = defaultdict(lambda: ZERO)
    listed = []
    for entry in categorize.entries(conn):
        if _top(names, entry.category_id) != category_id and entry.category_id != category_id:
            continue
        by_month[entry.day[:7]] += entry.amount
        if start <= entry.day <= end:
            listed.append(
                {
                    "id": entry.transaction_id,
                    "date": entry.day,
                    "libelle": entry.label,
                    "compte": entry.account,
                    "montant": money(entry.amount),
                }  # fmt: skip
            )
    return {
        "categorie": category_id,
        "nom": names[category_id]["nom"],
        "libelle": label,
        "transactions": listed,
        "mois": [{"mois": m, "montant": money(by_month[m])} for m in months],
    }
