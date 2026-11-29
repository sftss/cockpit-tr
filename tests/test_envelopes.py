"""Budget envelopes. Every merchant and amount here is invented."""

from __future__ import annotations

import json
from datetime import date

import pytest
from fastapi.testclient import TestClient

from cockpit import categorize, envelopes
from cockpit.api import create_app
from cockpit.assistant import tools
from cockpit.importers import tr_csv

from .conftest import ACME, to_csv, tx

TODAY = date(2026, 11, 20)


def card(day: str, merchant: str, amount: str, mcc: str = "5411") -> dict:
    return tx(day, "CARD_TRANSACTION", name=merchant, amount=amount, mcc_code=mcc)


def load(conn, rows: list[dict]) -> None:
    tr_csv.import_csv(conn, to_csv(rows))


def builtin(conn, key: str) -> int:
    return conn.execute("SELECT id FROM categories WHERE builtin = ?", (key,)).fetchone()[0]


def card_of(view: dict, category: int) -> dict:
    return next(c for c in view["enveloppes"] if c["categorie"] == category)


def test_a_refund_lowers_what_was_spent(conn):
    load(
        conn,
        [
            card("2026-11-02", "HYPER", "-200.00"),
            card("2026-11-09", "HYPER", "-112.00"),
            card("2026-11-10", "HYPER", "12.00"),  # refund: goes to Remboursements by default
        ],
    )
    courses = builtin(conn, "courses")
    refund = categorize.transactions(conn, query="hyper")["transactions"]
    categorize.set_category(conn, next(t["id"] for t in refund if t["montant"] > 0), courses)
    envelopes.set_amount(conn, courses, "400", "2026-11")
    found = card_of(envelopes.month_view(conn, "2026-11", TODAY), courses)
    assert (found["consomme"], found["restant"], found["etat"]) == (300.0, 100.0, "dans_le_budget")
    assert found["part"] == 0.75 and found["part_du_mois"] == round(20 / 30, 3)


def test_an_overspend_is_a_fact_not_a_block(conn):
    load(conn, [card("2026-11-02", "HYPER", "-423.00")])
    courses = builtin(conn, "courses")
    envelopes.set_amount(conn, courses, "400", "2026-11")
    found = card_of(envelopes.month_view(conn, "2026-11", TODAY), courses)
    assert (found["restant"], found["etat"]) == (-23.0, "depasse")


def test_an_envelope_covers_its_sub_categories_and_never_both(conn):
    leisure = builtin(conn, "loisirs")
    cinema = categorize.create_category(
        conn, {"nom": "Cinéma", "famille": "depense", "parent": leisure}
    )
    load(conn, [card("2026-11-03", "CINE", "-9.00", mcc="7832")])
    categorize.create_rule(conn, {"motif": "cine", "categorie": cinema})
    envelopes.set_amount(conn, leisure, "50", "2026-11")
    assert card_of(envelopes.month_view(conn, "2026-11", TODAY), leisure)["consomme"] == 9.0
    with pytest.raises(envelopes.EnvelopeError):
        envelopes.set_amount(conn, cinema, "20", "2026-11")
    names = {c["nom"] for c in envelopes.month_view(conn, "2026-11", TODAY)["sans_enveloppe"]}
    assert "Cinéma" not in names and "Loisirs" not in names and "Courses" in names


def test_a_new_amount_keeps_past_months(conn):
    courses = builtin(conn, "courses")
    envelopes.set_amount(conn, courses, "400", "2026-01")
    envelopes.set_amount(conn, courses, "450", "2026-03")
    february = card_of(envelopes.month_view(conn, "2026-02", TODAY), courses)
    march = card_of(envelopes.month_view(conn, "2026-03", TODAY), courses)
    assert (february["montant"], march["montant"]) == (400.0, 450.0)
    envelopes.set_amount(conn, courses, "500", "2026-03")  # same month: replaced
    assert card_of(envelopes.month_view(conn, "2026-04", TODAY), courses)["montant"] == 500.0
    envelopes.remove(conn, courses, "2026-05")
    assert envelopes.month_view(conn, "2026-05", TODAY)["enveloppes"] == []
    assert card_of(envelopes.month_view(conn, "2026-04", TODAY), courses)["montant"] == 500.0
    with pytest.raises(KeyError):
        envelopes.remove(conn, courses, "2026-06")


def test_each_month_starts_afresh(conn):
    load(conn, [card("2026-10-02", "HYPER", "-100.00")])
    courses = builtin(conn, "courses")
    envelopes.set_amount(conn, courses, "400", "2026-10")
    assert card_of(envelopes.month_view(conn, "2026-11", TODAY), courses)["restant"] == 400.0


def test_suggestion_is_the_average_of_three_complete_months(conn):
    load(
        conn,
        [
            card("2026-08-05", "HYPER", "-300.00"),
            card("2026-09-05", "HYPER", "-350.00"),
            card("2026-10-05", "HYPER", "-401.00"),
            card("2026-11-05", "HYPER", "-999.00"),  # the current month does not count
        ],
    )
    found = envelopes.suggestion(conn, builtin(conn, "courses"), "2026-11")
    assert found == {"montant": 350.0, "mois": ["2026-08", "2026-09", "2026-10"]}


def test_an_investment_target_is_reached_not_exceeded(conn):
    load(
        conn,
        [tx("2026-11-04", "BUY", **ACME, shares="2", price="160", amount="-320.00")],
    )
    invest = builtin(conn, "investissement")
    envelopes.set_amount(conn, invest, "300", "2026-11")
    found = card_of(envelopes.month_view(conn, "2026-11", TODAY), invest)
    assert (found["consomme"], found["etat"]) == (320.0, "objectif_atteint")


@pytest.mark.parametrize(
    ("key", "amount", "month"),
    [
        ("apports", "100", "2026-11"),  # internal moves carry no envelope
        ("courses", "-5", "2026-11"),
        ("courses", "100", "novembre"),
    ],
)
def test_bad_envelopes_are_refused(conn, key, amount, month):
    with pytest.raises(envelopes.EnvelopeError):
        envelopes.set_amount(conn, builtin(conn, key), amount, month)


def test_spending_outside_envelopes(conn):
    load(conn, [card("2026-11-02", "HYPER", "-50.00"), card("2026-11-03", "BAR", "-20.00", "5813")])
    envelopes.set_amount(conn, builtin(conn, "courses"), "400", "2026-11")
    view = envelopes.month_view(conn, "2026-11", TODAY)
    assert (view["total_plafonds"], view["total_consomme"], view["depenses_hors_enveloppes"]) == (
        400.0,
        50.0,
        20.0,
    )


def test_assistant_and_api(tmp_path, conn):
    load(conn, [card("2026-11-02", "HYPER", "-50.00")])
    envelopes.set_amount(conn, builtin(conn, "courses"), "400", date.today().strftime("%Y-%m"))
    data = json.loads(tools.run(conn, "lire_enveloppes", {})[0])
    assert data["enveloppes"][0]["nom"] == "Courses"
    assert tools.run(conn, "lire_enveloppes", {"mois": "nov"})[1] is True

    api = TestClient(create_app(tmp_path / "api.db"))
    cats = {c["nom"]: c["id"] for c in api.get("/api/budget/categories").json()}
    put = api.put(
        f"/api/budget/envelopes/{cats['Courses']}", json={"montant": "400", "depuis": "2026-11"}
    )
    assert put.status_code == 200
    assert api.get("/api/budget/envelopes", params={"mois": "2026-11"}).json()["enveloppes"]
    assert api.get(f"/api/budget/envelopes/{cats['Courses']}/suggestion").status_code == 200
    bad = api.put(
        f"/api/budget/envelopes/{cats['Apports']}", json={"montant": "1", "depuis": "2026-11"}
    )
    assert bad.status_code == 400
    gone = api.delete(f"/api/budget/envelopes/{cats['Courses']}", params={"depuis": "2026-11"})
    assert gone.status_code == 200
