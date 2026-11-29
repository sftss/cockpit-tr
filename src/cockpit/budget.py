"""Budget: recurring payments and incomes, and what falls due in the next days.

A series is a subscription, a bill or an income that comes back at a regular
pace. It is detected from the imported card payments and bank transfers, or
entered by hand. The detection follows the method of Picsou Finance
(github.com/Cloeille/picsou-finance), rewritten here:

* the payments of the last 400 days are grouped by normalised merchant;
* a group needs at least three payments, gaps within 30 % of their median, and
  a median gap within 25 % of a known period (week, fortnight, month, quarter,
  year);
* over the last four payments, an amount within 15 % of their median is fixed,
  within 40 % variable, beyond that the group is not a series;
* confidence = 0.45 regularity + 0.35 amount stability + 0.20 volume; a fixed
  series with a confidence of at least 0.80 is confirmed on its own;
* a series the user ignored is never brought back.

One addition: when the last payment moved by more than 5 % from an amount that
had not moved before (within 2 %), it is read as a price change ("from 10.99 €
to 13.49 €") rather than as a variable amount.

Nothing here gives advice: the page lists what comes back and when.
"""

from __future__ import annotations

import calendar
import sqlite3
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from .money import ZERO, cents, dec, money
from .portfolio import CARD

LOOKBACK_DAYS = 400
MIN_OCCURRENCES = 3
RECENT_WINDOW = 4
INTERVAL_TOLERANCE = Decimal("0.30")
CADENCE_TOLERANCE = Decimal("0.25")
FIXED_TOLERANCE = Decimal("0.15")
# A subscription price is the same from one month to the next: within 2 %.
SAME_PRICE = Decimal("0.02")
VARIABLE_TOLERANCE = Decimal("0.40")
PRICE_CHANGE = Decimal("0.05")
AUTO_CONFIRM = Decimal("0.80")
DUE_SOON_DAYS = 7
STALE_MISSED_PERIODS = 2
HORIZON_DAYS = 30

# Outgoing transfers to someone else, and incoming ones from someone else.
# TRANSFER_IN / TRANSFER_OUT pairs between the user's own accounts are left out.
TRANSFER_OUT = "TRANSFER_OUT"
TRANSFER_INBOUND = "TRANSFER_INBOUND"

CADENCES = {
    "hebdomadaire": 7,
    "quinzaine": 14,
    "mensuel": 30,
    "trimestriel": 91,
    "annuel": 365,
}
CADENCE_LABELS = {
    "hebdomadaire": "Hebdomadaire",
    "quinzaine": "Toutes les deux semaines",
    "mensuel": "Mensuel",
    "trimestriel": "Trimestriel",
    "annuel": "Annuel",
}
# How many times a period fits in a month, to bring every series to a monthly figure.
PER_MONTH = {
    "hebdomadaire": Decimal(52) / 12,
    "quinzaine": Decimal(26) / 12,
    "mensuel": Decimal(1),
    "trimestriel": Decimal(1) / 3,
    "annuel": Decimal(1) / 12,
}
STATUSES = {"suggere": "Suggéré", "confirme": "Confirmé", "ignore": "Ignoré"}
DIRECTIONS = {"depense": "Dépense", "revenu": "Revenu"}


class BudgetError(ValueError):
    """A request the budget cannot carry out, said in plain words."""


# --------------------------------------------------------------------------
# Detection: pure functions, tested on their own.
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Payment:
    transaction_id: str
    day: date
    label: str
    amount: Decimal  # positive
    direction: str


@dataclass(frozen=True)
class Candidate:
    key: str
    label: str
    direction: str
    cadence: str
    amount: Decimal
    previous_amount: Decimal | None
    price_changed_at: date | None
    variable: bool
    amount_min: Decimal
    amount_max: Decimal
    confidence: Decimal
    occurrences: int
    auto_confirm: bool
    last_date: date
    next_date: date
    transaction_ids: tuple[str, ...]


def normalise(value: str | None) -> str:
    """Lower case, trimmed, inner whitespace collapsed."""
    return " ".join((value or "").lower().split())


def _median(values: list[Decimal]) -> Decimal:
    ordered = sorted(values)
    mid = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid]) / 2


def _clamp01(value: Decimal) -> Decimal:
    return max(ZERO, min(Decimal(1), value))


def cadence_of(median_days: Decimal) -> str | None:
    """The closest known period, if the median gap is within 25 % of it."""
    best, best_ratio = None, None
    for cadence, days in CADENCES.items():
        ratio = abs(median_days - days) / days
        if best_ratio is None or ratio < best_ratio:
            best, best_ratio = cadence, ratio
    return best if best_ratio is not None and best_ratio <= CADENCE_TOLERANCE else None


def next_date(cadence: str, start: date) -> date:
    """One period later, calendar-aware for months, quarters and years."""
    if cadence == "hebdomadaire":
        return start + timedelta(days=7)
    if cadence == "quinzaine":
        return start + timedelta(days=14)
    months = {"mensuel": 1, "trimestriel": 3, "annuel": 12}[cadence]
    index = start.month - 1 + months
    year, month = start.year + index // 12, index % 12 + 1
    return date(year, month, min(start.day, calendar.monthrange(year, month)[1]))


def _max_relative(amounts: list[Decimal], reference: Decimal) -> Decimal:
    if reference == 0:
        return Decimal(1)
    return max(abs(a - reference) / reference for a in amounts)


def is_price_change(previous: Decimal | None, current: Decimal) -> bool:
    """A step above 5 % (and at least a cent)."""
    if not previous:
        return False
    step = abs(current - previous)
    return step >= Decimal("0.01") and step / previous > PRICE_CHANGE


def confidence(
    gaps: list[int], median_gap: Decimal, recent: list[Decimal], amount: Decimal, count: int
) -> Decimal:
    """0.45 regularity + 0.35 amount stability + 0.20 volume, three decimals."""
    mean_gap = sum(abs(Decimal(g) - median_gap) / median_gap for g in gaps) / len(gaps)
    regularity = _clamp01(1 - mean_gap / INTERVAL_TOLERANCE)
    stability = _clamp01(1 - _max_relative(recent, amount) / VARIABLE_TOLERANCE)
    volume = Decimal("0.4") + Decimal("0.6") * _clamp01(Decimal(count - 3) / 3)
    score = Decimal("0.45") * regularity + Decimal("0.35") * stability + Decimal("0.20") * volume
    return score.quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)


def analyse(key: str, payments: list[Payment]) -> Candidate | None:
    """Whether a group of payments to one merchant forms a regular series."""
    if len(payments) < MIN_OCCURRENCES:
        return None
    payments = sorted(payments, key=lambda p: (p.day, p.transaction_id))
    gaps = [(b.day - a.day).days for a, b in zip(payments, payments[1:], strict=False)]
    median_gap = _median([Decimal(g) for g in gaps])
    if median_gap <= 0:
        return None
    if any(abs(Decimal(g) - median_gap) > median_gap * INTERVAL_TOLERANCE for g in gaps):
        return None
    cadence = cadence_of(median_gap)
    if cadence is None:
        return None

    amounts = [p.amount for p in payments]
    recent = amounts[-RECENT_WINDOW:]
    previous_amount = None
    price_changed_at = None
    before = amounts[:-1][-RECENT_WINDOW:]
    stable_before = _median(before)
    if (
        len(before) >= MIN_OCCURRENCES - 1
        and _max_relative(before, stable_before) <= SAME_PRICE
        and is_price_change(stable_before, amounts[-1])
    ):
        # A stable amount that moved on the last payment: a new price, not a variable bill.
        previous_amount, price_changed_at = stable_before, payments[-1].day
        amount, measured = amounts[-1], before
        variable = False
    else:
        amount, measured = _median(recent), recent
        spread = _max_relative(recent, amount)
        if spread > VARIABLE_TOLERANCE:
            return None
        variable = spread > FIXED_TOLERANCE

    score = confidence(gaps, median_gap, measured, _median(measured), len(payments))
    last = payments[-1]
    return Candidate(
        key=key,
        label=last.label.strip(),
        direction=last.direction,
        cadence=cadence,
        amount=amount,
        previous_amount=previous_amount,
        price_changed_at=price_changed_at,
        variable=variable,
        amount_min=min(amounts),
        amount_max=max(amounts),
        confidence=score,
        occurrences=len(payments),
        auto_confirm=not variable and score >= AUTO_CONFIRM,
        last_date=last.day,
        next_date=next_date(cadence, last.day),
        transaction_ids=tuple(p.transaction_id for p in payments),
    )


# --------------------------------------------------------------------------
# Reading the imported transactions.
# --------------------------------------------------------------------------


def _payments(conn: sqlite3.Connection, today: date) -> dict[str, list[Payment]]:
    since = (today - timedelta(days=LOOKBACK_DAYS)).isoformat()
    types = sorted(CARD | {TRANSFER_OUT, TRANSFER_INBOUND})
    rows = conn.execute(
        "SELECT transaction_id, date, type, name, counterparty_name, description, amount "
        f"FROM transactions WHERE type IN ({', '.join('?' for _ in types)}) "
        "AND date >= ? AND date <= ? ORDER BY date, transaction_id",
        [*types, since, today.isoformat()],
    ).fetchall()
    # A transfer out answered the same day by a transfer in of the same amount is
    # a move between the user's own accounts, not a payment.
    internal = {
        (row["date"], cents(dec(row["amount"])))
        for row in conn.execute(
            "SELECT date, amount FROM transactions WHERE type = 'TRANSFER_IN' AND date >= ?",
            (since,),
        )
    }
    groups: dict[str, list[Payment]] = {}
    for row in rows:
        amount = dec(row["amount"])
        if row["type"] in CARD:
            if amount >= 0:
                continue  # a refund
            label, direction = row["name"], "depense"
        elif row["type"] == TRANSFER_OUT:
            if (row["date"], cents(-amount)) in internal:
                continue
            label = row["counterparty_name"] or row["description"] or row["name"]
            direction = "depense"
        else:
            label = row["counterparty_name"] or row["description"] or row["name"]
            direction = "revenu"
        key = normalise(label)
        if not key or amount == 0:
            continue
        groups.setdefault(f"{direction}:{key}", []).append(
            Payment(
                row["transaction_id"],
                date.fromisoformat(row["date"]),
                label,
                abs(amount),
                direction,
            )
        )
    return groups


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _text(value: Decimal | None) -> str | None:
    return None if value is None else str(value)


def detect(conn: sqlite3.Connection, today: date | None = None) -> dict:
    """Scan the last 400 days and write the series found. Ignored ones stay ignored."""
    today = today or date.today()
    found = created = updated = confirmed = 0
    for key, payments in _payments(conn, today).items():
        candidate = analyse(key, payments)
        if candidate is None or not candidate.label:
            continue
        found += 1
        existing = conn.execute(
            "SELECT * FROM recurring_series WHERE merchant_key = ?", (key,)
        ).fetchone()
        if existing is not None and existing["status"] == "ignore":
            continue
        previous, changed_at = candidate.previous_amount, candidate.price_changed_at
        if existing is not None and previous is None:
            # Keep a price change seen earlier, or catch one across two detections.
            if is_price_change(dec(existing["amount"]), candidate.amount):
                previous, changed_at = dec(existing["amount"]), candidate.last_date
            elif existing["previous_amount"]:
                previous = dec(existing["previous_amount"])
                changed_at = (
                    date.fromisoformat(existing["price_changed_at"])
                    if existing["price_changed_at"]
                    else None
                )
        status = existing["status"] if existing is not None else "suggere"
        auto = bool(existing["auto_confirmed"]) if existing is not None else False
        if status == "suggere" and candidate.auto_confirm:
            status, auto = "confirme", True
        values = {
            "label": candidate.label,
            "direction": candidate.direction,
            "cadence": candidate.cadence,
            "amount": str(candidate.amount),
            "previous_amount": _text(previous),
            "price_changed_at": changed_at.isoformat() if changed_at else None,
            "variable": int(candidate.variable),
            "amount_min": str(candidate.amount_min),
            "amount_max": str(candidate.amount_max),
            "last_date": candidate.last_date.isoformat(),
            "next_date": candidate.next_date.isoformat(),
            "status": status,
            "confidence": str(candidate.confidence),
            "occurrences": candidate.occurrences,
            "auto_confirmed": int(auto),
            "updated_at": _now(),
        }
        if status == "confirme" and auto and not (existing and existing["auto_confirmed"]):
            confirmed += 1
        if existing is None:
            values |= {
                "merchant_key": key,
                "origin": "detection",
                "created_at": values["updated_at"],
            }
            columns = ", ".join(values)
            cursor = conn.execute(
                f"INSERT INTO recurring_series ({columns}) "
                f"VALUES ({', '.join('?' for _ in values)})",
                list(values.values()),
            )
            series_id = cursor.lastrowid
            created += 1
        else:
            series_id = existing["id"]
            assignments = ", ".join(f"{column} = ?" for column in values)
            conn.execute(
                f"UPDATE recurring_series SET {assignments} WHERE id = ?",
                [*values.values(), series_id],
            )
            updated += 1
        conn.executemany(
            "INSERT INTO recurring_links (transaction_id, series_id) VALUES (?, ?) "
            "ON CONFLICT (transaction_id) DO UPDATE SET series_id = excluded.series_id",
            [(tid, series_id) for tid in candidate.transaction_ids],
        )
    conn.commit()
    return {"trouvees": found, "creees": created, "mises_a_jour": updated, "confirmees": confirmed}


# --------------------------------------------------------------------------
# Manual changes.
# --------------------------------------------------------------------------


def _amount(value: object) -> Decimal:
    try:
        amount = dec(str(value).replace(",", ".").replace(" ", ""))
    except ValueError as exc:
        raise BudgetError("Montant illisible.") from exc
    if amount <= 0:
        raise BudgetError("Le montant doit être positif ; le sens dit si c'est une dépense.")
    return cents(amount)


def _check(data: dict) -> dict:
    out: dict = {}
    if "label" in data:
        label = str(data["label"] or "").strip()
        if not label:
            raise BudgetError("Le libellé est vide.")
        out["label"] = label[:120]
    if "direction" in data:
        if data["direction"] not in DIRECTIONS:
            raise BudgetError("Sens attendu : depense ou revenu.")
        out["direction"] = data["direction"]
    if "cadence" in data:
        if data["cadence"] not in CADENCES:
            raise BudgetError("Cadence inconnue.")
        out["cadence"] = data["cadence"]
    if "amount" in data:
        out["amount"] = str(_amount(data["amount"]))
    if "category_id" in data:
        category = data["category_id"]
        if category is not None:
            try:
                category = int(category)
            except (TypeError, ValueError) as exc:
                raise BudgetError("Catégorie inconnue.") from exc
        out["category_id"] = category
    if "next_date" in data:
        try:
            out["next_date"] = date.fromisoformat(str(data["next_date"])).isoformat()
        except ValueError as exc:
            raise BudgetError("Date attendue au format AAAA-MM-JJ.") from exc
    return out


def create(conn: sqlite3.Connection, data: dict) -> int:
    """A series entered by hand: confirmed straight away."""
    missing = [
        k for k in ("label", "direction", "cadence", "amount", "next_date") if not data.get(k)
    ]
    if missing:
        raise BudgetError("Champs manquants : " + ", ".join(missing) + ".")
    values = _check(data) | {
        "status": "confirme",
        "origin": "manuel",
        "created_at": _now(),
        "updated_at": _now(),
    }
    cursor = conn.execute(
        f"INSERT INTO recurring_series ({', '.join(values)}) "
        f"VALUES ({', '.join('?' for _ in values)})",
        list(values.values()),
    )
    conn.commit()
    return int(cursor.lastrowid)


def _require(conn: sqlite3.Connection, series_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM recurring_series WHERE id = ?", (series_id,)).fetchone()
    if row is None:
        raise KeyError(series_id)
    return row


def update(conn: sqlite3.Connection, series_id: int, data: dict) -> None:
    row = _require(conn, series_id)
    values = _check(data)
    if not values:
        return
    if "amount" in values and dec(values["amount"]) != dec(row["amount"]):
        # The user set the amount: the price-change note no longer applies.
        values |= {"previous_amount": None, "price_changed_at": None}
    values["updated_at"] = _now()
    conn.execute(
        f"UPDATE recurring_series SET {', '.join(f'{c} = ?' for c in values)} WHERE id = ?",
        [*values.values(), series_id],
    )
    conn.commit()


def set_status(conn: sqlite3.Connection, series_id: int, status: str) -> None:
    _require(conn, series_id)
    if status not in STATUSES:
        raise BudgetError("Statut attendu : suggere, confirme ou ignore.")
    conn.execute(
        "UPDATE recurring_series SET status = ?, auto_confirmed = 0, updated_at = ? WHERE id = ?",
        (status, _now(), series_id),
    )
    conn.commit()


def delete(conn: sqlite3.Connection, series_id: int) -> None:
    """Gone for good; a detected one may come back at the next detection (unlike ignore)."""
    _require(conn, series_id)
    conn.execute("DELETE FROM recurring_series WHERE id = ?", (series_id,))
    conn.commit()


# --------------------------------------------------------------------------
# Presentation.
# --------------------------------------------------------------------------


def is_stale(due: date | None, today: date, cadence: str) -> bool:
    """At least two expected payments went by without being seen."""
    if due is None or due >= today:
        return False
    missed, step = 0, due
    while missed < STALE_MISSED_PERIODS:
        step = next_date(cadence, step)
        if step >= today:
            break
        missed += 1
    return missed >= STALE_MISSED_PERIODS


def timing(due: date | None, today: date, cadence: str) -> str:
    if due is None:
        return "prevu"
    if is_stale(due, today, cadence):
        return "interrompu"
    if due < today:
        return "en_retard"
    if due <= today + timedelta(days=DUE_SOON_DAYS):
        return "proche"
    return "prevu"


def _signed(row: sqlite3.Row, amount: Decimal) -> Decimal:
    return -amount if row["direction"] == "depense" else amount


def _view(row: sqlite3.Row, today: date) -> dict:
    amount = dec(row["amount"])
    due = date.fromisoformat(row["next_date"]) if row["next_date"] else None
    previous = dec(row["previous_amount"]) if row["previous_amount"] else None
    return {
        "id": row["id"],
        "libelle": row["label"],
        "sens": row["direction"],
        "cadence": row["cadence"],
        "cadence_libelle": CADENCE_LABELS[row["cadence"]],
        "montant": money(_signed(row, amount)),
        "montant_mensuel": money(_signed(row, amount * PER_MONTH[row["cadence"]])),
        "montant_precedent": money(_signed(row, previous)) if previous is not None else None,
        "hausse_le": row["price_changed_at"],
        "variable": bool(row["variable"]),
        "montant_min": money(dec(row["amount_min"])) if row["amount_min"] else None,
        "montant_max": money(dec(row["amount_max"])) if row["amount_max"] else None,
        "dernier_paiement": row["last_date"],
        "prochaine_date": row["next_date"],
        "echeance": timing(due, today, row["cadence"]),
        "statut": row["status"],
        "origine": row["origin"],
        "confiance": float(row["confidence"]) if row["confidence"] else None,
        "occurrences": row["occurrences"],
        "confirme_auto": bool(row["auto_confirmed"]),
        "categorie": row["category_id"],
    }


def upcoming(conn: sqlite3.Connection, today: date, days: int = HORIZON_DAYS) -> list[dict]:
    """Every expected payment of the confirmed series, from today through today + days."""
    end = today + timedelta(days=days)
    out = []
    for row in conn.execute("SELECT * FROM recurring_series WHERE status = 'confirme'"):
        if not row["next_date"]:
            continue
        due = date.fromisoformat(row["next_date"])
        if is_stale(due, today, row["cadence"]):
            continue
        while due < today:
            due = next_date(row["cadence"], due)
        while due <= end:
            out.append(
                {
                    "serie": row["id"],
                    "libelle": row["label"],
                    "sens": row["direction"],
                    "date": due.isoformat(),
                    "montant": money(_signed(row, dec(row["amount"]))),
                }
            )
            due = next_date(row["cadence"], due)
    return sorted(out, key=lambda o: (o["date"], o["libelle"]))


def overview(conn: sqlite3.Connection, today: date | None = None) -> dict:
    today = today or date.today()
    rows = conn.execute(
        "SELECT * FROM recurring_series "
        "ORDER BY CASE status WHEN 'confirme' THEN 0 WHEN 'suggere' THEN 1 ELSE 2 END, "
        "direction, CAST(amount AS REAL) DESC, label"
    ).fetchall()
    series = [_view(row, today) for row in rows]
    active = [
        (row, view)
        for row, view in zip(rows, series, strict=True)
        if row["status"] == "confirme" and view["echeance"] != "interrompu"
    ]

    def monthly(direction: str) -> Decimal:
        return sum(
            (
                dec(r["amount"]) * PER_MONTH[r["cadence"]]
                for r, _ in active
                if r["direction"] == direction
            ),
            ZERO,
        )

    coming = upcoming(conn, today)
    return {
        "date": today.isoformat(),
        "depenses_mensuelles": money(-monthly("depense")),
        "depenses_actives": sum(1 for r, _ in active if r["direction"] == "depense"),
        "revenus_mensuels": money(monthly("revenu")),
        "revenus_actifs": sum(1 for r, _ in active if r["direction"] == "revenu"),
        "a_venir_30j": money(sum((dec(str(o["montant"])) for o in coming), ZERO)),
        "echeances_30j": len(coming),
        "echeances": coming,
        "series": series,
        "suggestions": sum(1 for r in rows if r["status"] == "suggere"),
    }
