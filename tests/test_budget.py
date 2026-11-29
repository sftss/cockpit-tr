"""Budget: recurring series. Every merchant, name and amount here is invented."""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from cockpit import budget
from cockpit.api import create_app
from cockpit.assistant import tools
from cockpit.importers import tr_csv

from .conftest import to_csv, tx

TODAY = date(2026, 11, 20)


def card(day: str, merchant: str, amount: str) -> dict:
    return tx(day, "CARD_TRANSACTION", name=merchant, amount=f"-{amount}")


def load(conn, rows: list[dict]) -> None:
    tr_csv.import_csv(conn, to_csv(rows))


def series(conn) -> dict[str, dict]:
    return {s["libelle"]: s for s in budget.overview(conn, TODAY)["series"]}


# -- Pure functions ---------------------------------------------------------


def test_normalise_collapses_case_and_whitespace():
    assert budget.normalise("  STREAMFLIX   EU \t") == "streamflix eu"
    assert budget.normalise(None) == ""


def test_cadence_is_the_closest_period_within_a_quarter():
    assert budget.cadence_of(Decimal(31)) == "mensuel"
    assert budget.cadence_of(Decimal(7)) == "hebdomadaire"
    assert budget.cadence_of(Decimal(200)) is None


def test_next_date_keeps_to_the_calendar():
    assert budget.next_date("mensuel", date(2026, 1, 31)) == date(2026, 2, 28)
    assert budget.next_date("annuel", date(2026, 3, 15)) == date(2027, 3, 15)
    assert budget.next_date("trimestriel", date(2026, 11, 30)) == date(2027, 2, 28)


def test_price_change_needs_more_than_five_percent_and_a_cent():
    assert budget.is_price_change(Decimal("10.00"), Decimal("11.00"))
    assert not budget.is_price_change(Decimal("10.00"), Decimal("10.40"))
    assert not budget.is_price_change(Decimal("0.10"), Decimal("0.105"))
    assert not budget.is_price_change(None, Decimal("11.00"))


# -- Detection --------------------------------------------------------------


def test_three_identical_monthly_payments_are_confirmed_automatically(conn):
    load(conn, [card(d, "STREAMFLIX", "10.99") for d in ("2026-08-26", "2026-09-26", "2026-10-26")])
    report = budget.detect(conn, TODAY)
    assert report["creees"] == 1 and report["confirmees"] == 1
    found = series(conn)["STREAMFLIX"]
    assert found["cadence"] == "mensuel"
    assert found["statut"] == "confirme" and found["confirme_auto"]
    assert found["confiance"] >= 0.8
    assert found["montant"] == -10.99
    assert found["prochaine_date"] == "2026-11-26"
    assert found["echeance"] == "proche"


def test_two_payments_are_not_a_series(conn):
    load(conn, [card(d, "SONGBOX", "10.99") for d in ("2026-09-29", "2026-10-29")])
    assert budget.detect(conn, TODAY)["trouvees"] == 0


def test_irregular_payments_are_not_a_series(conn):
    load(conn, [card(d, "BAKERY", "4.20") for d in ("2026-08-01", "2026-08-05", "2026-10-20")])
    assert budget.detect(conn, TODAY)["trouvees"] == 0


def test_a_price_rise_is_shown_with_both_amounts(conn):
    days = ("2026-07-26", "2026-08-26", "2026-09-26", "2026-10-26")
    amounts = ("10.99", "10.99", "10.99", "13.49")
    load(conn, [card(d, "STREAMFLIX", a) for d, a in zip(days, amounts, strict=True)])
    budget.detect(conn, TODAY)
    found = series(conn)["STREAMFLIX"]
    assert (found["montant_precedent"], found["montant"]) == (-10.99, -13.49)
    assert found["variable"] is False
    assert found["hausse_le"] == "2026-10-26"


def test_a_price_rise_between_two_detections_is_caught(conn):
    load(conn, [card(d, "STREAMFLIX", "10.00") for d in ("2026-06-26", "2026-07-26", "2026-08-26")])
    budget.detect(conn, date(2026, 9, 1))
    load(conn, [card(d, "STREAMFLIX", "12.00") for d in ("2026-09-26", "2026-10-26")])
    budget.detect(conn, TODAY)
    found = series(conn)["STREAMFLIX"]
    assert found["montant_precedent"] == -10.0


def test_a_variable_bill_is_suggested_not_confirmed(conn):
    days = ("2026-07-05", "2026-08-05", "2026-09-05", "2026-10-05")
    amounts = ("40.00", "45.00", "38.00", "52.00")
    load(conn, [card(d, "POWERCO", a) for d, a in zip(days, amounts, strict=True)])
    budget.detect(conn, TODAY)
    found = series(conn)["POWERCO"]
    assert found["variable"] is True and found["statut"] == "suggere"


def test_an_ignored_series_never_comes_back(conn):
    load(conn, [card(d, "STREAMFLIX", "10.99") for d in ("2026-08-26", "2026-09-26", "2026-10-26")])
    budget.detect(conn, TODAY)
    budget.set_status(conn, series(conn)["STREAMFLIX"]["id"], "ignore")
    load(conn, [card("2026-11-26", "STREAMFLIX", "10.99")])
    budget.detect(conn, date(2026, 11, 27))
    assert series(conn)["STREAMFLIX"]["statut"] == "ignore"
    assert series(conn)["STREAMFLIX"]["prochaine_date"] == "2026-11-26"  # untouched


def test_a_deleted_series_may_be_found_again(conn):
    load(conn, [card(d, "STREAMFLIX", "10.99") for d in ("2026-08-26", "2026-09-26", "2026-10-26")])
    budget.detect(conn, TODAY)
    budget.delete(conn, series(conn)["STREAMFLIX"]["id"])
    assert series(conn) == {}
    budget.detect(conn, TODAY)
    assert "STREAMFLIX" in series(conn)


def test_incoming_transfers_become_an_income(conn):
    load(
        conn,
        [
            tx(d, "TRANSFER_INBOUND", amount="3200.00", counterparty_name="ACME SAS")
            for d in ("2026-08-10", "2026-09-10", "2026-10-10")
        ],
    )
    budget.detect(conn, TODAY)
    found = series(conn)["ACME SAS"]
    assert found["sens"] == "revenu" and found["montant"] == 3200.0


def test_transfers_between_own_accounts_are_left_out(conn):
    rows = []
    for d in ("2026-08-02", "2026-09-02", "2026-10-02"):
        rows.append(tx(d, "TRANSFER_OUT", amount="-100.00", description="Versement PEA"))
        rows.append(tx(d, "TRANSFER_IN", account="PEA", amount="100.00"))
    load(conn, rows)
    assert budget.detect(conn, TODAY)["trouvees"] == 0


def test_card_refunds_are_not_payments(conn):
    load(conn, [tx(d, "CARD_TRANSACTION", name="SHOP", amount="5.00") for d in
                ("2026-08-01", "2026-09-01", "2026-10-01")])  # fmt: skip
    assert budget.detect(conn, TODAY)["trouvees"] == 0


# -- Manual series, totals and due dates ------------------------------------


def test_a_manual_income_counts_in_totals_and_due_dates(conn):
    budget.create(
        conn,
        {"label": "Salaire", "direction": "revenu", "cadence": "mensuel",
         "amount": "3 200,00", "next_date": "2026-12-10"},
    )  # fmt: skip
    budget.create(
        conn,
        {"label": "Loyer", "direction": "depense", "cadence": "mensuel",
         "amount": "1100", "next_date": "2026-12-02"},
    )  # fmt: skip
    data = budget.overview(conn, TODAY)
    assert data["revenus_mensuels"] == 3200.0 and data["revenus_actifs"] == 1
    assert data["depenses_mensuelles"] == -1100.0 and data["depenses_actives"] == 1
    assert [(e["libelle"], e["date"]) for e in data["echeances"]] == [
        ("Loyer", "2026-12-02"),
        ("Salaire", "2026-12-10"),
    ]
    assert data["a_venir_30j"] == 2100.0


def test_suggested_series_stay_out_of_the_totals(conn):
    days = ("2026-07-05", "2026-08-05", "2026-09-05", "2026-10-05")
    amounts = ("40.00", "45.00", "38.00", "52.00")
    load(conn, [card(d, "POWERCO", a) for d, a in zip(days, amounts, strict=True)])
    budget.detect(conn, TODAY)
    data = budget.overview(conn, TODAY)
    assert data["depenses_mensuelles"] == 0 and data["suggestions"] == 1


def test_yearly_series_count_for_a_twelfth_per_month(conn):
    budget.create(
        conn,
        {"label": "Assurance", "direction": "depense", "cadence": "annuel",
         "amount": "120", "next_date": "2027-03-01"},
    )  # fmt: skip
    assert budget.overview(conn, TODAY)["depenses_mensuelles"] == -10.0


def test_a_series_with_two_missed_payments_is_interrupted(conn):
    budget.create(
        conn,
        {"label": "Club", "direction": "depense", "cadence": "mensuel",
         "amount": "30", "next_date": "2026-08-01"},
    )  # fmt: skip
    data = budget.overview(conn, TODAY)
    assert data["series"][0]["echeance"] == "interrompu"
    assert data["depenses_mensuelles"] == 0 and data["echeances"] == []


GOOD = {"label": "X", "direction": "depense", "cadence": "mensuel", "amount": "1",
        "next_date": "2026-12-01"}  # fmt: skip


@pytest.mark.parametrize(
    "change",
    [
        {"label": ""},
        {"direction": "autre"},
        {"cadence": "jamais"},
        {"amount": "-5"},
        {"next_date": "demain"},
    ],
)
def test_bad_manual_series_are_refused(conn, change):
    with pytest.raises(budget.BudgetError):
        budget.create(conn, GOOD | change)


# -- API and assistant ------------------------------------------------------


def test_api_round_trip(tmp_path):
    client = TestClient(create_app(tmp_path / "api.db"))
    created = client.post(
        "/api/budget/series",
        json={"label": "Loyer", "direction": "depense", "cadence": "mensuel",
              "amount": "1100", "next_date": "2026-12-02"},
    )  # fmt: skip
    assert created.status_code == 201
    series_id = created.json()["id"]
    assert client.put(f"/api/budget/series/{series_id}", json={"amount": "1150"}).status_code == 200
    assert (
        client.post(f"/api/budget/series/{series_id}/status", json={"status": "ignore"}).status_code
        == 200
    )
    listed = client.get("/api/budget").json()["series"]
    assert (listed[0]["montant"], listed[0]["statut"]) == (-1150.0, "ignore")
    assert client.post("/api/budget/detect").status_code == 200
    assert (
        client.post(f"/api/budget/series/{series_id}/status", json={"status": "x"}).status_code
        == 400
    )
    assert client.delete(f"/api/budget/series/{series_id}").status_code == 200
    assert client.delete(f"/api/budget/series/{series_id}").status_code == 404


def test_assistant_reads_the_budget_without_bank_details(conn):
    load(
        conn,
        [
            tx(d, "TRANSFER_INBOUND", amount="3200.00", counterparty_name="ACME SAS",
               counterparty_iban="FR7600000000000000000000000", payment_reference="REF-PRIVEE")
            for d in ("2026-08-10", "2026-09-10", "2026-10-10")
        ],
    )  # fmt: skip
    budget.detect(conn, TODAY)
    output, failed = tools.run(conn, "lire_budget", {})
    assert failed is False
    assert "ACME SAS" in output and "FR76" not in output and "REF-PRIVEE" not in output
    assert json.loads(output)["series"][0]["sens"] == "revenu"
