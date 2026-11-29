"""Budget categories and rules. Every merchant and amount here is invented."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from cockpit import budget, categorize
from cockpit.api import create_app
from cockpit.assistant import tools
from cockpit.importers import tr_csv

from .conftest import ACME, to_csv, tx


def card(day: str, merchant: str, amount: str, mcc: str = "") -> dict:
    return tx(day, "CARD_TRANSACTION", name=merchant, amount=amount, mcc_code=mcc)


def load(conn, rows: list[dict]) -> None:
    tr_csv.import_csv(conn, to_csv(rows))


def builtin(conn, key: str) -> int:
    return conn.execute("SELECT id FROM categories WHERE builtin = ?", (key,)).fetchone()[0]


def by_label(conn, **filters) -> dict[str, dict]:
    return {t["libelle"]: t for t in categorize.transactions(conn, **filters)["transactions"]}


ROWS = [
    card("2026-10-03", "STREAMFLIX", "-13.49"),
    card("2026-10-05", "HYPER MARCHE", "-54.20", mcc="5411"),
    card("2026-10-06", "HYPER MARCHE", "4.20", mcc="5411"),  # a refund
    card("2026-10-08", "BOUTIQUE X", "-20.00"),
    tx("2026-10-10", "BUY", **ACME, shares="1", price="20", amount="-20.00", fee="-1.00"),
    tx("2026-10-12", "DIVIDEND", **ACME, amount="0.85", tax="-0.15"),
    tx("2026-10-15", "TRANSFER_OUT", amount="-100.00", description="Versement PEA"),
    tx("2026-10-15", "TRANSFER_IN", account="PEA", amount="100.00"),
    tx("2026-10-20", "CUSTOMER_INPAYMENT", amount="200.00"),
    tx("2026-10-21", "SPLIT", **ACME, shares="1"),
]


def test_defaults_from_merchant_code_and_type(conn):
    load(conn, ROWS)
    found = by_label(conn)
    assert found["HYPER MARCHE"]["categorie_nom"] in ("Courses", "Remboursements")
    origins = {(t["libelle"], t["montant"]): (t["categorie_nom"], t["origine"])
               for t in categorize.transactions(conn)["transactions"]}  # fmt: skip
    assert origins[("HYPER MARCHE", -54.2)] == ("Courses", "mcc")
    assert origins[("HYPER MARCHE", 4.2)] == ("Remboursements", "mcc")
    assert origins[("Acme", -21.0)] == ("Investissement", "type")  # fee included
    assert origins[("Acme", 0.85)] == ("Revenus financiers", "type")  # received, net
    assert found["Versement PEA"]["categorie_nom"] == "Virements internes"
    assert found["STREAMFLIX"]["categorie"] is None
    assert "SPLIT" not in {t["type"] for t in categorize.transactions(conn)["transactions"]}


def test_a_rule_applies_to_past_and_future_but_never_over_a_choice(conn):
    load(conn, ROWS)
    subs = builtin(conn, "abonnements")
    shopping = builtin(conn, "shopping")
    tid = by_label(conn)["BOUTIQUE X"]["id"]
    categorize.set_category(conn, tid, shopping)
    assert categorize.preview(conn, {"type": "contient", "motif": "x", "categorie": subs}) == {
        "nombre": 0,
        "exemples": [],
    }  # "x" is too short to be a rule, and BOUTIQUE X was chosen by hand anyway
    data = {"type": "contient", "motif": "Streamflix", "categorie": subs}
    assert categorize.preview(conn, data)["nombre"] == 1
    categorize.create_rule(conn, data)
    load(conn, [card("2026-11-03", "STREAMFLIX", "-13.49")])
    assert all(
        t["categorie"] == subs and t["origine"] == "regle"
        for t in categorize.transactions(conn, query="streamflix")["transactions"]
    )
    categorize.create_rule(conn, {"type": "commence", "motif": "boutique", "categorie": subs})
    assert by_label(conn)["BOUTIQUE X"]["categorie"] == shopping


def test_priority_then_longest_pattern(conn):
    load(conn, [card("2026-10-03", "CAFE DE LA GARE", "-3.00")])
    first, second = builtin(conn, "restaurants"), builtin(conn, "transports")
    categorize.create_rule(conn, {"motif": "cafe", "categorie": first})
    categorize.create_rule(conn, {"motif": "cafe de la gare", "categorie": second})
    assert by_label(conn)["CAFE DE LA GARE"]["categorie"] == second
    categorize.create_rule(conn, {"motif": "gare", "categorie": first, "priorite": 5})
    assert by_label(conn)["CAFE DE LA GARE"]["categorie"] == first


def test_learning_a_rule_from_one_transaction(conn):
    load(conn, [card(d, "BOULANGERIE DU COIN", "-2.10") for d in ("2026-10-01", "2026-10-02")])
    tid = by_label(conn)["BOULANGERIE DU COIN"]["id"]
    courses = builtin(conn, "courses")
    categorize.set_category(conn, tid, courses)
    assert categorize.learn(conn, tid, courses)["transactions"] == 1  # the other one
    assert categorize.transactions(conn, uncategorised=True)["nombre"] == 0


def test_the_category_of_a_confirmed_recurring_series(conn):
    load(conn, [card(d, "SONGBOX", "-10.99") for d in ("2026-08-29", "2026-09-29", "2026-10-29")])
    budget.detect(conn)
    series_id = conn.execute("SELECT id FROM recurring_series").fetchone()[0]
    budget.update(conn, series_id, {"category_id": builtin(conn, "abonnements")})
    found = by_label(conn)["SONGBOX"]
    assert (found["categorie_nom"], found["origine"]) == ("Abonnements", "recurrent")


def test_archiving_keeps_the_history(conn):
    load(conn, [card("2026-10-03", "CLUB", "-30.00")])
    club = categorize.create_category(conn, {"nom": "Club de sport", "famille": "depense"})
    categorize.set_category(conn, by_label(conn)["CLUB"]["id"], club)
    categorize.update_category(conn, club, {"archivee": True})
    assert by_label(conn)["CLUB"]["categorie_nom"] == "Club de sport"
    assert club not in {c["id"] for c in categorize.categories(conn, with_archived=False)}


@pytest.mark.parametrize(
    "data",
    [
        {"nom": "", "famille": "depense"},
        {"nom": "X", "famille": "autre"},
    ],
)
def test_bad_categories_are_refused(conn, data):
    with pytest.raises(categorize.CategoryError):
        categorize.create_category(conn, data)


def test_sub_categories_stay_one_level_and_same_family(conn):
    parent = builtin(conn, "loisirs")
    child = categorize.create_category(
        conn, {"nom": "Cinéma", "famille": "depense", "parent": parent}
    )
    with pytest.raises(categorize.CategoryError):
        categorize.create_category(conn, {"nom": "X", "famille": "depense", "parent": child})
    with pytest.raises(categorize.CategoryError):
        categorize.create_category(conn, {"nom": "X", "famille": "revenu", "parent": parent})


def test_month_view_rolls_sub_categories_up(conn):
    load(conn, [card("2026-10-03", "CINE", "-9.00"), card("2026-09-03", "CINE", "-12.00")])
    leisure = builtin(conn, "loisirs")
    cinema = categorize.create_category(
        conn, {"nom": "Cinéma", "famille": "depense", "parent": leisure}
    )
    categorize.create_rule(conn, {"motif": "cine", "categorie": cinema})
    view = categorize.month_view(conn, "2026-10")
    row = next(r for r in view["categories"] if r["categorie"] == leisure)
    assert (row["montant"], row["mois_precedent"]) == (-9.0, -12.0)
    assert view["familles"]["depense"]["montant"] == -9.0
    assert view["mois_precedent"] == "2026-09"


# -- Assistant ------------------------------------------------------------


def test_assistant_proposals_wait_for_the_user(conn):
    load(conn, ROWS)
    output, failed = tools.run(conn, "lire_a_categoriser", {})
    assert failed is False and "STREAMFLIX" in output
    pending = json.loads(output)["transactions"]
    target = next(t["id"] for t in pending if t["libelle"] == "STREAMFLIX")
    output, failed = tools.run(
        conn,
        "proposer_categories",
        {
            "propositions": [
                {"transaction": target, "categorie": "abonnements"},
                {"transaction": target, "categorie": "Inexistante"},
                {"transaction": "inconnue", "categorie": "Courses"},
            ]
        },  # fmt: skip
    )
    result = json.loads(output)
    assert result["enregistrees"] == 1 and len(result["refusees"]) == 2
    found = by_label(conn)["STREAMFLIX"]
    assert found["categorie"] is None and found["proposition_nom"] == "Abonnements"
    categorize.accept(conn, target)
    found = by_label(conn)["STREAMFLIX"]
    assert (found["categorie_nom"], found["origine"]) == ("Abonnements", "assistant")
    assert "proposer_categories" in tools.WRITING


def test_refusing_a_proposal(conn):
    load(conn, ROWS)
    target = by_label(conn)["BOUTIQUE X"]["id"]
    categorize.suggest(conn, [{"transaction": target, "categorie": "Shopping"}])
    categorize.refuse(conn, target)
    assert by_label(conn)["BOUTIQUE X"]["proposition"] is None


def test_spending_tool(conn):
    load(conn, ROWS)
    data = json.loads(tools.run(conn, "lire_depenses", {"mois": "2026-10"})[0])
    assert data["mois"] == "2026-10" and data["transactions"]
    assert tools.run(conn, "lire_depenses", {"mois": "octobre"})[1] is True


# -- API ------------------------------------------------------------------


def test_api_round_trip(tmp_path):
    api = TestClient(create_app(tmp_path / "api.db"))
    api.post("/api/import/csv", content=to_csv(ROWS), headers={"content-type": "text/csv"})
    listed = api.get("/api/budget/transactions", params={"a_categoriser": True}).json()
    assert listed["a_categoriser"] == 2
    cats = {c["nom"]: c["id"] for c in api.get("/api/budget/categories").json()}
    target = next(t["id"] for t in listed["transactions"] if t["libelle"] == "STREAMFLIX")
    chosen = api.put(
        f"/api/budget/transactions/{target}/category",
        json={"categorie": cats["Abonnements"], "apprendre": True},
    ).json()
    assert chosen["regle"]["regle"] > 0
    assert len(api.get("/api/budget/rules").json()) == 1
    assert api.post("/api/budget/rules/preview", json={"motif": "boutique"}).json()["nombre"] == 1
    assert api.get("/api/budget/month", params={"mois": "2026-10"}).status_code == 200
    assert api.get("/api/budget/month", params={"mois": "10-2026"}).status_code == 400
    assert api.post("/api/budget/suggestions/inconnue/accept").status_code == 404
    created = api.post("/api/budget/categories", json={"nom": "Animaux", "famille": "depense"})
    assert created.status_code == 201
