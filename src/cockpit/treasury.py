"""Cash flow and net worth, across the bank (CIC) and the broker (Trade Republic).

Three views, from what is already imported:

* month by month over the last twelve months: income, spending, investment and
  the net, with the same family totals as the Categories tab;
* the balances, each with its date and its source: the CIC accounts from their
  last statement, the broker's cash estimated from its transactions, the shares
  at their last valuation, the loan from the last statement that prints it;
* the net worth at each CIC statement date, and an estimate of the current
  account at the end of the month.

An estimate says what it leaves out. Nothing here advises or urges.
"""

from __future__ import annotations

import calendar
import sqlite3
from bisect import bisect_right
from datetime import date
from decimal import Decimal

from . import budget, categorize, store
from .money import ZERO, dec, money

FAMILIES = ("revenu", "depense", "investissement", "a_categoriser")


def _months(today: date, count: int = 12) -> list[str]:
    index = today.year * 12 + today.month - 1
    return [f"{(index - b) // 12}-{(index - b) % 12 + 1:02d}" for b in range(count - 1, -1, -1)]


def monthly(conn: sqlite3.Connection, today: date | None = None) -> dict:
    today = today or date.today()
    months = _months(today)
    names = {c["id"]: c for c in categorize.categories(conn)}
    sums = {m: dict.fromkeys(FAMILIES, ZERO) for m in months}
    for entry in categorize.entries(conn):
        month = entry.day[:7]
        if month not in sums:
            continue
        category = names.get(entry.category_id) if entry.category_id else None
        if category and category["parent"] is not None:
            category = names.get(category["parent"], category)
        family = category["famille"] if category else "a_categoriser"
        if family == "interne":
            continue
        sums[month][family] += entry.amount
    rows, cumulative = [], ZERO
    for month in months:
        s = sums[month]
        net = sum(s.values(), ZERO)
        if month.startswith(str(today.year)):
            cumulative += net
        rows.append(
            {
                "mois": month,
                "revenus": money(s["revenu"]),
                "depenses": money(-s["depense"]),
                "investi": money(-s["investissement"]),
                "a_categoriser": money(s["a_categoriser"]),
                "net": money(net),
                "cumul_annee": money(cumulative) if month.startswith(str(today.year)) else None,
            }
        )
    return {"mois": rows, "cumul_annee": money(cumulative)}


# --------------------------------------------------------------------------
# Balances and net worth.
# --------------------------------------------------------------------------


def _statements(conn: sqlite3.Connection, account: str) -> list[tuple[str, Decimal]]:
    rows = conn.execute(
        "SELECT period_end, closing FROM bank_statements WHERE account_id = ? "
        "AND status = 'importe' AND period_end IS NOT NULL ORDER BY period_end",
        (account,),
    ).fetchall()
    return [(r["period_end"], dec(r["closing"])) for r in rows]


def _loans(conn: sqlite3.Connection) -> dict[str, list[tuple[str, Decimal]]]:
    out: dict[str, list[tuple[str, Decimal]]] = {}
    for r in conn.execute(
        "SELECT label, day, balance FROM bank_balances WHERE kind = 'pret' ORDER BY day"
    ):
        out.setdefault(r["label"], []).append((r["day"], dec(r["balance"])))
    return out


def _at(series: list[tuple[str, Decimal]], day: str) -> tuple[str, Decimal] | None:
    """The last known (date, value) on or before `day`."""
    index = bisect_right([d for d, _ in series], day)
    return series[index - 1] if index else None


def _broker_cash(conn: sqlite3.Connection) -> list[tuple[str, Decimal]]:
    """Cash of the broker accounts after each day: amount + fee + tax, the
    portfolio's own estimate (`portfolio.build_flows`)."""
    out, total = [], ZERO
    rows = conn.execute(
        f"SELECT date, amount, fee, tax FROM transactions WHERE {store.SECURITIES} ORDER BY date"
    ).fetchall()
    for row in rows:
        total += dec(row["amount"]) + dec(row["fee"]) + dec(row["tax"])
        if out and out[-1][0] == row["date"]:
            out[-1] = (row["date"], total)
        else:
            out.append((row["date"], total))
    return out


def _shares(conn: sqlite3.Connection) -> list[tuple[str, Decimal]]:
    points = store.value_history(conn).get("points", [])
    return [(p["date"], dec(str(p["value"]))) for p in points if p.get("value") is not None]


def balances(conn: sqlite3.Connection, today: date | None = None) -> dict:
    today = today or date.today()
    day = today.isoformat()
    lines = []

    def add(label: str, kind: str, found, source: str) -> None:
        if found is None:
            return
        lines.append({"compte": label, "nature": kind, "date": found[0],
                      "solde": money(found[1]), "source": source})  # fmt: skip

    add("CIC compte courant", "banque", _at(_statements(conn, "CIC"), day), "dernier relevé PDF")
    add("CIC Livret Jeune", "epargne", _at(_statements(conn, "LIVRET"), day), "dernier relevé PDF")
    add("Trade Republic, espèces", "courtier", _at(_broker_cash(conn), day),
        "estimation d'après les transactions")  # fmt: skip
    add("Trade Republic, titres (CTO et PEA)", "titres", _at(_shares(conn), day),
        "dernière valorisation, cours différés")  # fmt: skip
    for label, series in _loans(conn).items():
        add(label, "pret", _at(series, day), "reste dû imprimé sur le dernier relevé")
    total = sum((dec(str(line["solde"])) for line in lines), ZERO)
    return {"comptes": lines, "patrimoine_net": money(total)}


def net_worth(conn: sqlite3.Connection) -> list[dict]:
    """The net worth at each CIC statement date: each part as known on that day."""
    current = _statements(conn, "CIC")
    savings, cash, shares, loans = (
        _statements(conn, "LIVRET"),
        _broker_cash(conn),
        _shares(conn),
        _loans(conn),
    )
    points = []
    for day, closing in current:
        parts = {
            "banque": closing,
            "epargne": (_at(savings, day) or ("", ZERO))[1],
            "courtier": (_at(cash, day) or ("", ZERO))[1],
            "titres": (_at(shares, day) or ("", ZERO))[1],
            "prets": sum(((_at(s, day) or ("", ZERO))[1] for s in loans.values()), ZERO),
        }
        points.append(
            {
                "date": day,
                **{k: money(v) for k, v in parts.items()},
                "total": money(sum(parts.values(), ZERO)),
            }  # fmt: skip
        )
    return points


def month_end_estimate(conn: sqlite3.Connection, today: date | None = None) -> dict | None:
    """The current account at the end of the month: last statement, plus the
    confirmed recurring payments still to come this month."""
    today = today or date.today()
    last = _at(_statements(conn, "CIC"), today.isoformat())
    if last is None:
        return None
    end = date(today.year, today.month, calendar.monthrange(today.year, today.month)[1])
    coming = [
        o for o in budget.upcoming(conn, today, (end - today).days)
        if o["date"] <= end.isoformat()
    ]  # fmt: skip
    planned = sum((dec(str(o["montant"])) for o in coming), ZERO)
    return {
        "date_releve": last[0],
        "solde_releve": money(last[1]),
        "echeances": [
            {"date": o["date"], "libelle": o["libelle"], "montant": o["montant"]} for o in coming
        ],  # fmt: skip
        "fin_de_mois": end.isoformat(),
        "estimation": money(last[1] + planned),
        "limites": [
            f"Les opérations passées depuis le relevé du {last[0]} ne sont pas encore connues : "
            "elles arriveront avec le prochain relevé.",
            "Seuls les récurrents confirmés comptent ; une dépense ponctuelle n'est pas prévue.",
            "Les récurrents ne sont pas rattachés à un compte : ceux payés depuis Trade Republic "
            "sont comptés aussi.",
        ],
    }


def view(conn: sqlite3.Connection, today: date | None = None) -> dict:
    today = today or date.today()
    return {
        **monthly(conn, today),
        **balances(conn, today),
        "historique": net_worth(conn),
        "estimation": month_end_estimate(conn, today),
    }
