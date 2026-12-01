"""Sidebar badges and the home page's "To handle" box. Invented data only."""

from __future__ import annotations

from fastapi.testclient import TestClient

from cockpit import attention, categorize
from cockpit.api import create_app
from cockpit.importers import tr_csv

from .conftest import to_csv, tx


def test_an_empty_base_has_nothing_to_handle(conn):
    found = attention.counts(conn)
    assert found["a_traiter"] == []
    assert set(found["badges"]) == {"tickets", "regles", "halalitude", "revues", "budget"}
    assert all(value == 0 for value in found["badges"].values())


def test_the_budget_badge_matches_the_budget_page(conn):
    rows = [
        tx("2026-10-03", "CARD_TRANSACTION", name="X", amount="-3.00"),
        tx("2026-10-04", "CARD_TRANSACTION", name="Y", amount="-4.00"),
    ]
    tr_csv.import_csv(conn, to_csv(rows))
    found = attention.counts(conn)
    assert found["badges"]["budget"] == categorize.transactions(conn)["a_categoriser"] == 2
    assert {"page": "budget", "texte": "2 opérations à catégoriser"} in found["a_traiter"]


def test_api(tmp_path):
    api = TestClient(create_app(tmp_path / "api.db"))
    assert api.get("/api/attention").json()["badges"]["tickets"] == 0
