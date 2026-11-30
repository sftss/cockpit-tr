"""Budget overview and cash flow. Every statement, merchant and amount here is invented."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cockpit import budget, categorize, overview, treasury
from cockpit.api import create_app
from cockpit.importers import cic_pdf, tr_csv
from cockpit.importers.cic_pdf import Line

from .conftest import ACME, to_csv, tx

TODAY = date(2026, 3, 20)
D, C = "debit", "credit"


def statement(end: str, closing: str, *body: Line, start: str, opening: str) -> list[Line]:
    return [
        Line("C/C CONTRAT PERSONNEL EXEMPLE N° 00000000000 en euros (GD)"),
        *body,
        Line(f"SOLDE CREDITEUR AU {start} {opening}", C),
        Line(f"Réf : 1 SOLDE CREDITEUR AU {end} {closing}", C),
        Line("SITUATION DE VOS CREDITS en euros au 10 mars 2026"),
        Line("00000000002 Prêt Etudiant 0% EUR +10.000,00 -8.000,00", C),
    ]


@pytest.fixture
def loaded(conn, tmp_path):
    statements = {
        "fev.pdf": statement(
            "10/02/2026", "2.000,00",
            Line("01/02/2026 01/02/2026 VIR SEPA ACME SAS 2.000,00", C),
            start="10/01/2026", opening="0,00",
        ),
        "mars.pdf": statement(
            "10/03/2026", "1.240,00",
            Line("02/03/2026 02/03/2026 PAIEMENT CB 0203 LYON 300,00", D),
            Line("HYPER MARCHE CARTE 1234"),
            Line("03/03/2026 03/03/2026 PRLV SEPA FIBRENET 30,00", D),
            Line("04/03/2026 04/03/2026 PAIEMENT CB 0403 BERLIN 200,00", D),
            Line("TRADE REPUBLIC CARTE 1234"),
            Line("05/03/2026 05/03/2026 VIR SEPA ACME SAS 2.000,00", C),
            Line("06/03/2026 06/03/2026 PAIEMENT CB 0603 LYON 2.230,00", D),
            Line("MEUBLES X CARTE 1234"),
            start="10/02/2026", opening="2.000,00",
        ),
    }  # fmt: skip
    for name in statements:
        (tmp_path / name).write_bytes(b"%PDF")
    cic_pdf.import_folder(conn, tmp_path, lambda p: statements[p.name])
    tr_csv.import_csv(
        conn,
        to_csv([
            tx("2026-03-05", "CUSTOMER_INPAYMENT", amount="200.00"),
            tx("2026-03-06", "BUY", **ACME, shares="1", price="150", amount="-150.00", fee="-1.00"),
            tx("2026-03-12", "DIVIDEND", **ACME, amount="2.00"),
        ]),
    )  # fmt: skip
    rules = {
        "hyper": "courses",
        "meubles": "shopping",
        "acme sas": "salaire",
        "fibrenet": "abonnements",
    }
    for motif, key in rules.items():
        category = conn.execute("SELECT id FROM categories WHERE builtin = ?", (key,)).fetchone()[0]
        categorize.create_rule(conn, {"motif": motif, "categorie": category})
    return conn


def side(nodes: list[dict]) -> dict[str, float]:
    return {n["nom"]: n["montant"] for n in nodes}


def test_both_sides_of_the_flow_add_up(loaded):
    march = overview.flows(loaded, "2026-03", TODAY)
    sources, uses = side(march["sources"]), side(march["emplois"])
    assert sources == {"Salaire": 2000.0, "Revenus financiers": 2.0, "Pris sur l'épargne": 709.0}
    assert uses == {"Shopping": 2230.0, "Courses": 300.0, "Abonnements": 30.0,
                    "Investissement": 151.0}  # fmt: skip
    assert sum(sources.values()) == sum(uses.values()) == march["total"]
    assert (march["revenus"], march["depenses"], march["investi"]) == (2002.0, 2560.0, 151.0)


def test_internal_moves_count_nowhere(loaded):
    year = overview.flows(loaded, "annee", TODAY)
    names = {n["nom"] for n in year["sources"] + year["emplois"]}
    assert "Virements internes" not in names and "Apports" not in names
    assert "Reste" in names  # two salaries cover everything over the year


def test_ranking_and_detail(loaded):
    march = overview.flows(loaded, "2026-03", TODAY)
    assert [r["nom"] for r in march["classement"]] == ["Shopping", "Courses", "Abonnements"]
    assert march["classement"][0]["part"] == round(2230 / 2560, 4)
    courses = march["classement"][1]["categorie"]
    detail = overview.category_detail(loaded, courses, "2026-03", TODAY)
    assert [t["montant"] for t in detail["transactions"]] == [-300.0]
    assert detail["mois"][-1] == {"mois": "2026-03", "montant": -300.0}
    with pytest.raises(ValueError):
        overview.flows(loaded, "mars", TODAY)


def test_the_monthly_net_matches_the_categories_tab(loaded):
    months = {m["mois"]: m for m in treasury.monthly(loaded, TODAY)["mois"]}
    march = months["2026-03"]
    assert (march["revenus"], march["depenses"], march["investi"]) == (2002.0, 2560.0, 151.0)
    assert march["net"] == 2002.0 - 2560.0 - 151.0
    families = categorize.month_view(loaded, "2026-03")["familles"]
    assert march["net"] == round(
        sum(
            families[f]["montant"] for f in ("revenu", "depense", "investissement", "a_categoriser")
        ),
        2,
    )


def test_net_worth_adds_every_part_with_its_date(loaded):
    found = treasury.balances(loaded, TODAY)
    by_name = {b["compte"]: b for b in found["comptes"]}
    assert by_name["CIC compte courant"] == {
        "compte": "CIC compte courant", "nature": "banque", "date": "2026-03-10",
        "solde": 1240.0, "source": "dernier relevé PDF",
    }  # fmt: skip
    assert by_name["Trade Republic, espèces"]["solde"] == 200.0 - 151.0 + 2.0
    assert by_name["Prêt Etudiant 0%"]["solde"] == -8000.0
    assert found["patrimoine_net"] == round(sum(b["solde"] for b in found["comptes"]), 2)
    history = treasury.net_worth(loaded)
    assert [p["date"] for p in history] == ["2026-02-10", "2026-03-10"]
    assert history[0]["banque"] == 2000.0 and history[0]["prets"] == -8000.0


def test_month_end_estimate_says_what_it_leaves_out(loaded):
    budget.create(loaded, {"label": "Loyer", "direction": "depense", "cadence": "mensuel",
                           "amount": "500", "next_date": "2026-03-28"})  # fmt: skip
    estimate = treasury.month_end_estimate(loaded, TODAY)
    assert (estimate["solde_releve"], estimate["estimation"]) == (1240.0, 740.0)
    assert estimate["fin_de_mois"] == "2026-03-31" and len(estimate["limites"]) == 3


def test_api(tmp_path: Path):
    api = TestClient(create_app(tmp_path / "api.db"))
    assert api.get("/api/budget/overview", params={"periode": "12m"}).status_code == 200
    assert api.get("/api/budget/overview", params={"periode": "x"}).status_code == 400
    assert api.get("/api/budget/overview/99999").status_code == 404
    data = api.get("/api/budget/treasury").json()
    assert len(data["mois"]) == 12 and data["estimation"] is None
