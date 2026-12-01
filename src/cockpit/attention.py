"""What waits for the user, in one call: the sidebar badges and the home page's
"To handle" box. Counts only, read from the same functions as the pages, so a
badge always matches the page it points to. Nothing here urges: it lists.
"""

from __future__ import annotations

import sqlite3
from datetime import date

from . import categorize, compliance, review, store, tickets


def counts(conn: sqlite3.Connection, today: date | None = None) -> dict:
    today = today or date.today()
    ticket_states = tickets.summary(conn, today)
    halal = compliance.overview(conn, store.held_names(conn), today)["summary"]
    due = review.listing(conn, today).get("due")
    to_sort = categorize.transactions(conn, uncategorised=True, limit=0)["a_categoriser"]
    pending_reasons = store.rules_state(conn, today)["pending"]
    items = []
    if ticket_states.get("pret") or ticket_states.get("brouillon"):
        items.append({"page": "tickets", "texte": _tickets(ticket_states)})
    if pending_reasons:
        items.append({"page": "regles", "texte": _plural(pending_reasons, "écart attend un motif",
                                                         "écarts attendent un motif")})  # fmt: skip
    if halal["stale"] or halal["missing"]:
        items.append({"page": "halalitude", "texte": _halal(halal)})
    if due:
        items.append({"page": "revues", "texte": f"Revue du {due['name']} à faire"})
    if to_sort:
        items.append({"page": "budget", "texte": _plural(to_sort, "opération à catégoriser",
                                                        "opérations à catégoriser")})  # fmt: skip
    return {
        "badges": {
            "tickets": ticket_states.get("pret", 0) + ticket_states.get("brouillon", 0),
            "regles": pending_reasons,
            "halalitude": halal["stale"] + halal["missing"],
            "revues": 1 if due else 0,
            "budget": to_sort,
        },
        "a_traiter": items,
    }


def _plural(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def _tickets(states: dict) -> str:
    parts = []
    if states.get("pret"):
        parts.append(_plural(states["pret"], "ticket prêt", "tickets prêts"))
    if states.get("brouillon"):
        parts.append(_plural(states["brouillon"], "brouillon", "brouillons"))
    return ", ".join(parts)


def _halal(summary: dict) -> str:
    parts = []
    if summary["stale"]:
        parts.append(_plural(summary["stale"], "statut à revérifier", "statuts à revérifier"))
    if summary["missing"]:
        parts.append(_plural(summary["missing"], "statut à relever", "statuts à relever"))
    return "Halalitude : " + ", ".join(parts)
