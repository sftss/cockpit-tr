"""CIC statements. Every statement, merchant and amount here is invented."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cockpit import budget, categorize, store, tr_sync
from cockpit.api import create_app
from cockpit.importers import cic_pdf, tr_csv
from cockpit.importers.cic_pdf import Line

from .conftest import ACME, to_csv, tx

D, C = "debit", "credit"


def courant(*body: Line, opening="1.000,00", closing="1.000,00", start="10/01/2026",
            end="10/02/2026") -> list[Line]:  # fmt: skip
    return [
        Line("RELEVE ET INFORMATIONS BANCAIRES Agence 00000"),
        Line("C/C CONTRAT PERSONNEL EXEMPLE N° 00000000000 en euros (GD)"),
        *body,
        Line("Date Date valeur Opération Débit EUROS Crédit EUROS"),
        Line(f"SOLDE CREDITEUR AU {start} {opening}", C),
        Line(f"Réf : 123 SOLDE CREDITEUR AU {end} {closing}", C),
    ]


BODY = [
    Line("12/01/2026 12/01/2026 PAIEMENT CB 1101 PARIS 13,49", D),
    Line("STREAMFLIX CARTE 1234"),
    Line("15/01/2026 15/01/2026 PRLV SEPA FIBRENET 29,99", D),
    Line("20/01/2026 20/01/2026 VIR SEPA ACME SAS 1.500,00", C),
    Line("22/01/2026 22/01/2026 RETRAIT DAB 2201 LYON 40,00", D),
    Line("25/01/2026 25/01/2026 3 PAIEMENTS CB BOULANGERIE 6,30", D),
    Line("BOULANGERIE DU COIN CARTE 1234"),
    Line("28/01/2026 28/01/2026 COTIS EXEMPLE 2,00", D),
]


def test_a_statement_gives_its_operations_with_sign_and_merchant():
    [statement] = cic_pdf.parse(courant(*BODY, closing="2.408,22"))
    assert statement.account == "CIC" and statement.consistent
    assert (statement.start, statement.end) == ("2026-01-10", "2026-02-10")
    kinds = [(cic_pdf.classify(o)["type"], cic_pdf.classify(o)["name"], o.amount)
             for o in statement.operations]  # fmt: skip
    assert kinds == [
        ("CARD_TRANSACTION", "STREAMFLIX", Decimal("-13.49")),
        ("DIRECT_DEBIT", "FIBRENET", Decimal("-29.99")),
        ("TRANSFER_INBOUND", "ACME SAS", Decimal("1500.00")),
        ("ATM_WITHDRAWAL", "RETRAIT DAB 2201 LYON", Decimal("-40.00")),
        ("CARD_TRANSACTION", "BOULANGERIE DU COIN", Decimal("-6.30")),
        ("BANK_FEE", "COTIS EXEMPLE", Decimal("-2.00")),
    ]


def test_wrong_balances_are_caught():
    [statement] = cic_pdf.parse(courant(*BODY, closing="2.408,23"))
    assert statement.consistent is False


def test_a_file_with_two_accounts_gives_two_statements():
    lines = [
        *courant(Line("05/01/2026 05/01/2026 VIR LIVRET 100,00", D), closing="900,00"),
        Line("LIVRET JEUNE N° 00000000001 en euros (GD)"),
        Line("05/01/2026 05/01/2026 VIR DE COMPTE COURANT 100,00", C),
        Line("Date Date valeur Opération Débit EUROS Crédit EUROS"),
        Line("SOLDE CREDITEUR AU 10/01/2026 50,00", C),
        Line("SOLDE CREDITEUR AU 10/02/2026 150,00", C),
        Line("SITUATION DE VOS CREDITS en euros au 10 février 2026"),
        Line("00000000002 Prêt Etudiant 0% EUR +10.000,00 -8.000,00", C),
    ]
    found = {s.account: s for s in cic_pdf.parse(lines)}
    assert set(found) == {"CIC", "LIVRET"}
    assert all(s.consistent for s in found.values())
    loan = [b for s in found.values() for b in s.balances if b["kind"] == "pret"]
    assert loan == [{"label": "Prêt Etudiant 0%", "kind": "pret", "day": "2026-02-10",
                     "balance": Decimal("-8000.00"), "borrowed": Decimal("10000.00")}]  # fmt: skip


def test_the_older_header_and_the_first_statement_of_an_account():
    lines = [
        Line("COMPTE PARCOURS.J N° 00000000000 en euros (GD)"),
        Line("02/05/2023 02/05/2023 VERSEMENT INITIAL 15,00", C),
        Line("Réf : 1 SOLDE CREDITEUR AU 10/05/2023 15,00", C),
    ]
    [statement] = cic_pdf.parse(lines)
    assert (statement.opening, statement.start, statement.consistent) == (0, "2023-05-02", True)


def test_a_debit_balance_is_negative():
    lines = courant(Line("12/01/2026 12/01/2026 PRLV SEPA X 30,00", D), opening="10,00",
                    closing="20,00")  # fmt: skip
    lines[-1] = Line("Réf : 1 SOLDE DEBITEUR AU 10/02/2026 20,00", C)
    [statement] = cic_pdf.parse(lines)
    assert (statement.closing, statement.consistent) == (Decimal("-20.00"), True)


def test_not_a_cic_statement():
    with pytest.raises(cic_pdf.StatementError):
        cic_pdf.parse([Line("Une facture quelconque")])


# -- Reading a real PDF: the column tells the sign -----------------------------


def _pdf(path: Path, rows: list[tuple[float, float, str]]) -> None:
    """A tiny PDF with Helvetica text at given positions (WinAnsi for the accents)."""
    content = "".join(
        f"BT /F1 9 Tf {x} {y} Td ({t.encode('cp1252').decode('latin-1')}) Tj ET\n"
        for x, y, t in rows
    )
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R "
        "/Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(content.encode('latin-1'))} >>\nstream\n{content}endstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
    ]
    out = b"%PDF-1.4\n"
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n{body}\nendobj\n".encode("latin-1")
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    out += (
        f"trailer << /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    )
    path.write_bytes(out)


def test_reading_a_pdf_puts_each_amount_in_its_column(tmp_path):
    path = tmp_path / "releve.pdf"
    _pdf(
        path,
        [
            (40, 800, "C/C CONTRAT PERSONNEL EXEMPLE N° 00000000000 en euros (GD)"),
            (40, 780, "Date Date valeur Opération"),
            (380, 780, "Débit EUROS"),
            (460, 780, "Crédit EUROS"),
            (40, 760, "12/01/2026 12/01/2026 PAIEMENT CB 1101 PARIS"),
            (400, 760, "13,49"),
            (40, 750, "STREAMFLIX CARTE 1234"),
            (40, 740, "20/01/2026 20/01/2026 VIR SEPA ACME SAS"),
            (480, 740, "1.500,00"),
            (40, 720, "SOLDE CREDITEUR AU 10/01/2026"),
            (480, 720, "1.000,00"),
            (40, 710, "SOLDE CREDITEUR AU 10/02/2026"),
            (480, 710, "2.486,51"),
        ],
    )
    [statement] = cic_pdf.parse(cic_pdf.read_lines(path))
    assert [o.amount for o in statement.operations] == [Decimal("-13.49"), Decimal("1500.00")]
    assert statement.operations[0].detail == "STREAMFLIX CARTE 1234"
    assert statement.consistent


# -- Into the database -----------------------------------------------------------


def files(tmp_path: Path, statements: dict[str, list[Line]]):
    for name in statements:
        (tmp_path / name).write_bytes(b"%PDF")
    return lambda path: statements[path.name]


def test_import_is_whole_or_nothing_and_never_twice(conn, tmp_path):
    reader = files(
        tmp_path,
        {
            "janvier.pdf": courant(*BODY, closing="2.408,22"),
            "faux.pdf": courant(*BODY, closing="9.999,99"),
        },
    )
    first = cic_pdf.import_folder(conn, tmp_path, reader)
    assert (first["importes"], first["operations_ajoutees"], len(first["refuses"])) == (1, 6, 1)
    again = cic_pdf.import_folder(conn, tmp_path, reader)
    assert (again["operations_ajoutees"], again["deja_presentes"]) == (0, 6)
    refused = [s for s in cic_pdf.statements(conn) if s["etat"] == "refuse"]
    assert [s["fichier"] for s in refused] == ["faux.pdf · CIC"]
    assert (
        conn.execute("SELECT COUNT(*) FROM transactions WHERE account_id = 'CIC'").fetchone()[0]
        == 6
    )


def test_the_portfolio_and_the_broker_never_see_the_bank(conn, tmp_path):
    tr_csv.import_csv(
        conn,
        to_csv([
            tx("2026-01-02", "CUSTOMER_INPAYMENT", amount="100.00"),
            tx("2026-01-06", "BUY", **ACME, shares="1", price="20", amount="-20.00", fee="-1.00"),
        ]),
    )  # fmt: skip
    before = (
        store.current_report(conn),
        store.state(conn),
        tr_sync.export_window(conn, date(2026, 3, 1)),
    )
    cic_pdf.import_folder(
        conn, tmp_path, files(tmp_path, {"a.pdf": courant(*BODY, closing="2.408,22")})
    )
    after = (
        store.current_report(conn),
        store.state(conn),
        tr_sync.export_window(conn, date(2026, 3, 1)),
    )
    assert before[1] == after[1] and before[2] == after[2]
    for key in ("flows", "positions", "totals"):
        if key in before[0]:
            assert before[0][key] == after[0][key]


def test_a_card_top_up_of_the_broker_is_an_internal_move(conn, tmp_path):
    top_up = courant(
        Line("03/01/2026 03/01/2026 PAIEMENT CB 0301 BERLIN 100,70", D),
        Line("TRADE REPUBLIC CARTE 1234"),
        closing="899,30",
    )
    cic_pdf.import_folder(conn, tmp_path, files(tmp_path, {"a.pdf": top_up}))
    tr_csv.import_csv(
        conn, to_csv([tx("2026-01-04", "CUSTOMER_INPAYMENT", amount="100.70", fee="-0.70")])
    )
    moves = categorize.transactions(conn)["transactions"]
    assert {t["categorie_nom"] for t in moves} == {"Virements internes"}
    assert len(categorize.internal_ids(conn)) == 2


def test_bank_payments_feed_the_budget(conn, tmp_path):
    statements = {}
    for month in (1, 2, 3):
        statements[f"{month}.pdf"] = courant(
            Line(f"05/0{month}/2026 05/0{month}/2026 PRLV SEPA FIBRENET 29,99", D),
            Line(f"07/0{month}/2026 07/0{month}/2026 RETRAIT DAB 0701 LYON 20,00", D),
            closing="950,01",
            start=f"10/0{month}/2025".replace("/0", "/0"),
            end=f"10/0{month}/2026",
        )
    cic_pdf.import_folder(conn, tmp_path, files(tmp_path, statements))
    budget.detect(conn, date(2026, 3, 20))
    series = budget.overview(conn, date(2026, 3, 20))["series"]
    assert [(s["libelle"], s["cadence"], s["montant"]) for s in series] == [
        ("FIBRENET", "mensuel", -29.99)
    ]
    found = categorize.transactions(conn, account="CIC", query="retrait")["transactions"]
    assert {t["categorie_nom"] for t in found} == {"Retraits"}


def test_api(tmp_path, monkeypatch):
    monkeypatch.setenv("COCKPIT_DATA_DIR", str(tmp_path))
    api = TestClient(create_app(tmp_path / "api.db"))
    listed = api.get("/api/cic").json()
    assert listed["releves"] == [] and listed["dossier"].endswith("import-cic")
    report = api.post("/api/cic/import").json()
    assert report["lus"] == 0
    assert api.get("/api/budget/transactions", params={"compte": "CIC"}).json()["nombre"] == 0
