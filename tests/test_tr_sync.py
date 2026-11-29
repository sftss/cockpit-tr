"""Trade Republic through pytr. No network here: a fake client stands in for pytr,
and every number, name and phone number is invented."""

from __future__ import annotations

import re
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cockpit import tr_sync
from cockpit.api import create_app
from cockpit.importers import tr_csv

from .conftest import ACME, GLOBEX, to_csv, tx

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src" / "cockpit"
# pytr can do all of this; the application must never ask it to.
FORBIDDEN = (
    "market_order",
    "limit_order",
    "stop_market_order",
    "cancel_order",
    "set_price_alarms",
    "price_alarm",
    "savings_plan",
    "change_savings_plan",
    "create_savings_plan",
    "cancel_savings_plan",
    "add_watchlist",
    "remove_watchlist",
    "payout",
    "confirm_payout",
)


def test_no_order_or_write_function_of_pytr_is_called_anywhere():
    # A call or a reference as an attribute (api.payout, getattr(api, "payout")):
    # the plain word may appear in prose, e.g. a dividend payout ratio.
    for path in SOURCE.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        for name in FORBIDDEN:
            pattern = rf"\.{name}\b|[\"']{name}[\"']"
            assert not re.search(pattern, text), f"{name} apparaît dans {path.relative_to(ROOT)}"


def test_pytr_is_imported_by_one_module_only():
    importers = [
        path.relative_to(SOURCE).as_posix()
        for path in SOURCE.rglob("*.py")
        if re.search(r"^\s*(from|import)\s+pytr\b", path.read_text(encoding="utf-8"), re.M)
    ]
    assert importers == ["tr_sync.py"]


# -- A fake pytr ----------------------------------------------------------


class FakeCredentials:
    def __init__(self) -> None:
        self.stored: tuple[str, str] | None = None

    def get(self):
        return self.stored

    def set(self, phone, pin):
        self.stored = (phone, pin)

    def delete(self):
        self.stored = None


class FakeClient:
    def __init__(self, csv: str = "", positions: dict | None = None, needs_code: bool = False):
        self.csv, self.read, self.needs_code = csv, positions or {}, needs_code
        self.windows: list[tuple[date, date]] = []
        self.logged_in = False
        self.cookies: Path | None = None

    def resume(self):
        return self.logged_in

    def start_login(self):
        return self.needs_code

    def complete_login(self, code):
        if self.needs_code and code != "123456":
            raise ValueError("bad code")
        self.logged_in = True
        assert self.cookies is not None
        self.cookies.write_text("fake session", encoding="utf-8")

    def export_csv(self, start, end):
        self.windows.append((start, end))
        return self.csv

    def positions(self):
        return self.read

    def download_documents(self, folder, since):
        target = folder / "Abrechnung"
        target.mkdir(parents=True, exist_ok=True)
        (target / "2026-10-01 10-00 Acme.pdf").write_bytes(b"%PDF-1.4 fake")


ROWS = [
    tx("2026-01-02", "CUSTOMER_INPAYMENT", account="DEFAULT", amount="100.00"),
    tx("2026-01-06", "BUY", **ACME, shares="2.0", price="20", amount="-40.00", fee="-1.00"),
    tx("2026-02-03", "BUY", **GLOBEX, shares="1.0", price="10", amount="-10.00", fee="-1.00"),
]


def connection(tmp_path, client: FakeClient) -> tr_sync.Connection:
    def make(phone, pin, cookies):
        client.cookies = cookies
        return client

    return tr_sync.Connection(credentials=FakeCredentials(), factory=make, folder=lambda: tmp_path)


def logged_in(tmp_path, client: FakeClient) -> tr_sync.Connection:
    tr = connection(tmp_path, client)
    tr.save_credentials("+33 6 00 00 00 00", "1234")
    tr.start_login()
    tr.complete_login(None)
    return tr


# -- Credentials and login ------------------------------------------------


@pytest.mark.parametrize(("phone", "pin"), [("0600000000", "1234"), ("+33600000000", "12a4")])
def test_bad_credentials_are_refused(tmp_path, phone, pin):
    with pytest.raises(tr_sync.TRError):
        connection(tmp_path, FakeClient()).save_credentials(phone, pin)


def test_login_with_an_authenticator_code(tmp_path):
    client = FakeClient(needs_code=True)
    tr = connection(tmp_path, client)
    tr.save_credentials("+33600000000", "1234")
    assert tr.start_login() == {"code_requis": True}
    with pytest.raises(tr_sync.TRError):
        tr.complete_login("000000")
    tr.complete_login("123456")
    assert tr.status() == {"identifiants": True, "connecte": True}


def test_forgetting_removes_the_session_file(tmp_path):
    tr = logged_in(tmp_path, FakeClient())
    assert (tmp_path / "session.txt").exists()
    tr.forget()
    assert not (tmp_path / "session.txt").exists()
    assert tr.status() == {"identifiants": False, "connecte": False}


def test_nothing_runs_without_a_login(tmp_path):
    tr = connection(tmp_path, FakeClient())
    with pytest.raises(tr_sync.TRError):
        tr.run(lambda client: client.positions())


# -- Transactions ---------------------------------------------------------


def test_the_export_is_imported_like_the_csv_and_twice_adds_nothing(conn, tmp_path):
    client = FakeClient(csv=to_csv(ROWS))
    tr = logged_in(tmp_path, client)
    first = tr.run(lambda c: tr_sync.sync_transactions(conn, c, date(2026, 3, 1)))
    assert (first["inserted"], first["already_present"]) == (3, 0)
    second = tr.run(lambda c: tr_sync.sync_transactions(conn, c, date(2026, 3, 1)))
    assert (second["inserted"], second["already_present"]) == (0, 3)
    sources = {row[0] for row in conn.execute("SELECT DISTINCT source FROM transactions")}
    assert sources == {"pytr"}


def test_same_rows_as_a_manual_csv_import(conn, tmp_path):
    tr_csv.import_csv(conn, to_csv(ROWS))
    client = FakeClient(csv=to_csv(ROWS))
    report = logged_in(tmp_path, client).run(lambda c: tr_sync.sync_transactions(conn, c))
    assert report["inserted"] == 0 and report["already_present"] == 3


def test_export_window(conn):
    assert tr_sync.export_window(conn, date(2026, 3, 1)) == (
        date(2026, 3, 1) - timedelta(days=1830),
        date(2026, 3, 1),
    )
    tr_csv.import_csv(conn, to_csv(ROWS))
    assert tr_sync.export_window(conn, date(2026, 3, 1)) == (date(2026, 1, 27), date(2026, 3, 1))


def test_a_file_that_is_not_the_export_is_reported(conn, tmp_path):
    tr = logged_in(tmp_path, FakeClient(csv="a,b\n1,2\n"))
    with pytest.raises(tr_sync.TRError):
        tr.run(lambda c: tr_sync.sync_transactions(conn, c))


# -- Positions ------------------------------------------------------------


def test_positions_differences_are_listed(conn):
    tr_csv.import_csv(conn, to_csv(ROWS))
    read = {
        "positions": [
            {"isin": ACME["symbol"], "netSize": "2", "name": "Acme"},
            {"isin": GLOBEX["symbol"], "netSize": "1.5", "name": "Globex"},
            {"instrumentId": "XX0000000009", "netSize": "3", "name": "Initech"},
        ],
        "cash": [{"currencyId": "EUR", "amount": "48.5"}],
    }
    result = tr_sync.compare_positions(conn, read)
    cto = result["comptes"][0]
    assert cto["compte"] == "CTO"
    assert [(e["isin"], e["quantite_tr"], e["quantite_cockpit"]) for e in cto["ecarts"]] == [
        (GLOBEX["symbol"], 1.5, 1.0),
        ("XX0000000009", 3.0, 0.0),
    ]
    assert result["especes"] == [{"devise": "EUR", "montant": 48.5}]
    assert result["pea_trouve"] is False


def test_each_account_is_compared_with_its_own_lines(conn):
    rows = [
        *ROWS,
        tx("2026-02-10", "BUY", account="PEA", **ACME, shares="3", price="10", amount="-30.00"),
    ]
    tr_csv.import_csv(conn, to_csv(rows))
    read = {
        "comptes": [
            {"type": "DEFAULT", "positions": [{"isin": ACME["symbol"], "netSize": "2"},
                                              {"isin": GLOBEX["symbol"], "netSize": "1"}]},
            {"type": "PEA", "positions": [{"isin": ACME["symbol"], "netSize": "2"}]},
            {"type": "CRYPTO", "positions": []},
        ],
        "cash": [],
    }  # fmt: skip
    result = tr_sync.compare_positions(conn, read)
    by_account = {a["compte"]: a for a in result["comptes"]}
    assert by_account["CTO"]["ecarts"] == []
    assert [(e["quantite_tr"], e["quantite_cockpit"]) for e in by_account["PEA"]["ecarts"]] == [
        (2.0, 3.0)
    ]
    assert result["pea_trouve"] is True and result["types_inconnus"] == ["CRYPTO"]


# -- Documents ------------------------------------------------------------


def test_documents_stay_inside_their_folder(tmp_path):
    FakeClient().download_documents(tmp_path, None)
    listed = tr_sync.list_documents(tmp_path)
    assert [d["chemin"] for d in listed] == ["Abrechnung/2026-10-01 10-00 Acme.pdf"]
    assert tr_sync.document_path(tmp_path, listed[0]["chemin"]).is_file()
    (tmp_path.parent / "secret.pdf").write_bytes(b"%PDF")
    for escape in ("../secret.pdf", str(tmp_path.parent / "secret.pdf")):
        with pytest.raises(KeyError):
            tr_sync.document_path(tmp_path, escape)


# -- API ------------------------------------------------------------------


def test_api_never_returns_the_pin(tmp_path, monkeypatch):
    monkeypatch.setenv("COCKPIT_DATA_DIR", str(tmp_path))
    client = FakeClient(
        csv=to_csv(ROWS),
        positions={"positions": [{"isin": ACME["symbol"], "netSize": "2"}], "cash": []},
    )
    tr = connection(tmp_path, client)
    api = TestClient(create_app(tmp_path / "api.db", trade_republic=tr))
    assert (
        api.put("/api/tr/credentials", json={"phone": "+33600000000", "pin": "9876"}).status_code
        == 200
    )
    assert api.post("/api/tr/login").json() == {"code_requis": False}
    assert api.post("/api/tr/login/confirm", json={}).status_code == 200
    synced = api.post("/api/tr/sync").json()
    assert synced["import"]["inserted"] == 3
    assert [e["isin"] for e in synced["positions"]["comptes"][0]["ecarts"]] == [GLOBEX["symbol"]]
    assert api.post("/api/tr/documents").json()["nouveaux"] == 1
    status = api.get("/api/tr")
    assert status.json()["connecte"] is True and status.json()["documents"] == 1
    for response in (status, api.get("/api/tr/documents")):
        assert "9876" not in response.text and "+33600000000" not in response.text
    assert api.get("/api/tr/documents/file", params={"path": "../api.db"}).status_code == 404
    assert api.post("/api/tr/logout").json() == {"connecte": False}
