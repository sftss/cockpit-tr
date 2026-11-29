"""Tax return help. The statement texts and every amount here are invented."""

from __future__ import annotations

import io
from datetime import date
from decimal import Decimal
from pathlib import Path

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from cockpit import fiscal, store
from cockpit.api import create_app
from cockpit.importers import tr_csv

from .conftest import ACME, to_csv, tx

TODAY = date(2026, 11, 29)

IFU_TEXT = """Montants à utiliser pour l'établissement de votre déclaration des revenus n°2042
Revenus des actions et parts (éligibles à l'abattement de 40% si option au barème) 2DC 12,50
Produits de placement à revenu fixe 2TR 3,20
Crédit d'impôt sur valeurs étrangères (hors PEA et/ou PEA-PME) 2AB 1,10 Nom d'usage
Prélèvement forfaitaire non libératoire déjà versé 2CK 0
Gains sur cessions de valeurs mobilières, marchés à terme 3VG 1 204,30
Pertes sur cessions de valeurs mobilières, marchés à terme 3VH 0
"""

DE_TEXT = """I. Informations à intégrer dans le formulaire de déclaration n° 2042
l'imposition au barème 208/2DC 4,00
dont intérêts et autres produits de placement à revenu fixe 208/2TR 0,40
Prélèvement forfaitaire non libératoire déjà versé 2CK (pour mémoire)
Moins-value de cession de valeurs mobilières 3VH 200,00
Total Revenus distribués éligibles à l'abattement de 40% 4,00 [2DC]
"""


def test_boxes_are_read_after_their_code():
    assert fiscal.parse_boxes(IFU_TEXT) == {
        "2DC": Decimal("12.50"),
        "2TR": Decimal("3.20"),
        "2AB": Decimal("1.10"),
        "2CK": Decimal("0"),
        "3VG": Decimal("1204.30"),
        "3VH": Decimal("0"),
    }
    assert fiscal.parse_boxes(DE_TEXT) == {
        "2DC": Decimal("4.00"),
        "2TR": Decimal("0.40"),
        "3VH": Decimal("200.00"),
    }


def statements(tmp_path: Path) -> list[fiscal.Statement]:
    folder = tmp_path / "docs"
    (folder / "Misc" / "IFU").mkdir(parents=True)
    (folder / "Misc" / "DE").mkdir(parents=True)
    (
        folder / "Misc" / "IFU" / "x Imprimé Fiscal Unique (IFU) - IBAN FR - pour l'année 2025.pdf"
    ).touch()
    (folder / "Misc" / "DE" / "x Rapport Fiscal - IBAN DE - pour l'année 2025.pdf").touch()
    (folder / "Misc" / "DE" / "x Relevé de Compte-Titres.pdf").touch()
    texts = {"IBAN FR": IFU_TEXT, "IBAN DE": DE_TEXT}
    return fiscal.read_statements(
        folder, reader=lambda p: texts["IBAN FR" if "IBAN FR" in p.name else "IBAN DE"]
    )


def test_statements_are_found_by_name_with_their_year_and_account(tmp_path):
    found = statements(tmp_path)
    assert sorted((s.year, s.account) for s in found) == [(2025, "IBAN DE"), (2025, "IBAN FR")]


# -- Weighted average price -----------------------------------------------


def rows(conn, data: list[dict]) -> list:
    tr_csv.import_csv(conn, to_csv(data))
    return store.all_transactions(conn)


TRADES = [
    tx("2025-01-10", "BUY", **ACME, shares="2", price="10", amount="-20.00", fee="-1.00"),
    tx("2025-02-10", "BUY", **ACME, shares="2", price="20", amount="-40.00", fee="-1.00"),
    tx("2025-03-10", "SELL", **ACME, shares="-1", price="30", amount="30.00", fee="-1.00"),
]


def test_a_partial_sale_at_weighted_average_price_with_fees(conn):
    sale = fiscal.sales(rows(conn, TRADES))[0]
    # Cost of 4 shares: 60 + 2 fees = 62; one share: 15.50. Proceeds: 30 - 1 = 29.
    assert (sale.cost, sale.proceeds, sale.result) == (
        Decimal("15.5"),
        Decimal("29"),
        Decimal("13.5"),
    )


def test_without_fees_like_the_broker_statements(conn):
    sale = fiscal.sales(rows(conn, TRADES), with_fees=False)[0]
    assert (sale.cost, sale.proceeds, sale.result) == (Decimal(15), Decimal(30), Decimal(15))


def test_a_split_keeps_the_cost(conn):
    data = [
        *TRADES[:2],
        tx("2025-02-20", "SPLIT", **ACME, shares="4"),
        tx("2025-03-10", "SELL", **ACME, shares="-2", price="15", amount="30.00", fee="-1.00"),
    ]
    sale = fiscal.sales(rows(conn, data))[0]
    assert sale.cost == Decimal("15.5")  # 62 for 8 shares, 2 sold


def test_the_pea_is_left_out(conn):
    data = [
        tx("2025-01-10", "BUY", account="PEA", **ACME, shares="1", amount="-10.00"),
        tx("2025-03-10", "SELL", account="PEA", **ACME, shares="-1", amount="30.00"),
    ]
    assert fiscal.sales(rows(conn, data)) == []


# -- Income ----------------------------------------------------------------


def test_dividends_are_declared_gross(conn):
    data = [
        tx("2025-04-01", "DIVIDEND", **ACME, amount="8.50", tax="-1.50"),  # foreign, 15 %
        tx(
            "2025-05-01",
            "DIVIDEND",
            symbol="FR0000000001",
            name="Gaule",
            asset_class="STOCK",
            amount="7.00",
            tax="-3.00",
        ),  # fmt: skip
        tx("2025-06-01", "INTEREST_PAYMENT", amount="2.00"),
        tx("2024-06-01", "INTEREST_PAYMENT", amount="9.00"),
    ]
    boxes = fiscal.computed(rows(conn, data), 2025)
    assert boxes["2DC"] == Decimal("20.00")
    assert boxes["2AB"] == Decimal("1.50")
    assert boxes["2CK"] == Decimal("3.00")
    assert boxes["2TR"] == Decimal("2.00")


# -- The year --------------------------------------------------------------


def test_the_return_carries_the_balance_of_both_accounts(conn, tmp_path):
    view = fiscal.year_view(rows(conn, TRADES), statements(tmp_path), 2025, TODAY)
    cases = {c["case"]: c for c in view["cases"]}
    assert cases["2DC"]["releve_tr"] == 16.5  # 12.50 + 4.00
    assert cases["3VG"]["releve_tr"] == 1004.3  # 1 204.30 gain - 200.00 loss
    assert "3VH" not in cases
    assert cases["3VG"]["cockpit"] == 13.5 and cases["3VG"]["a_verifier"] is True
    assert view["plus_values"] == {
        "net_cockpit": 13.5,
        "net_sans_frais": 15.0,
        "net_tr": 1004.3,
        "frais": -1.5,
        "comptes": 2,
    }
    assert view["provisoire"] is False
    assert {a["compte"][-8:-1] for a in view["comptes_3916"]} == {"IBAN DE", "IBAN FR"}


def test_the_current_year_is_provisional(conn):
    view = fiscal.year_view(rows(conn, TRADES), [], 2026, TODAY)
    assert view["provisoire"] is True and view["releves"] == []


def test_the_workbook_has_one_sheet_per_form(conn, tmp_path):
    view = fiscal.year_view(rows(conn, TRADES), statements(tmp_path), 2025, TODAY)
    book = load_workbook(io.BytesIO(fiscal.workbook(view)))
    assert book.sheetnames == ["Cases 2025", "Cessions (2074)", "3916", "Notes"]
    assert book["Cessions (2074)"]["G2"].value == 13.5


def test_api(tmp_path, monkeypatch):
    monkeypatch.setenv("COCKPIT_DATA_DIR", str(tmp_path))
    api = TestClient(create_app(tmp_path / "api.db"))
    api.post("/api/import/csv", content=to_csv(TRADES), headers={"content-type": "text/csv"})
    assert 2025 in api.get("/api/fiscal").json()["annees"]
    assert api.get("/api/fiscal/2025").json()["cessions"][0]["resultat"] == 13.5
    excel = api.get("/api/fiscal/2025/excel")
    assert excel.status_code == 200 and excel.content[:2] == b"PK"
