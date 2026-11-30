-- V12: bank accounts at the CIC, read from the monthly PDF statements the user
-- downloads. They feed the budget only: the portfolio, the rules and the tax
-- pages read the securities accounts (kind 'titres') and nothing else.
-- Personal data, like the rest: it stays in this database.

ALTER TABLE accounts ADD COLUMN kind TEXT NOT NULL DEFAULT 'titres'
    CHECK (kind IN ('titres', 'banque'));

INSERT INTO accounts (id, label, tr_account_type, kind) VALUES
    ('CIC', 'CIC compte courant', 'CIC_COURANT', 'banque'),
    ('LIVRET', 'CIC Livret Jeune', 'CIC_LIVRET', 'banque');

-- One row per statement file read, imported or refused.
CREATE TABLE bank_statements (
    file         TEXT PRIMARY KEY,
    account_id   TEXT NOT NULL REFERENCES accounts (id),
    period_start TEXT,
    period_end   TEXT,
    opening      TEXT,                      -- euros, signed
    closing      TEXT,
    operations   INTEGER NOT NULL DEFAULT 0,
    status       TEXT NOT NULL CHECK (status IN ('importe', 'refuse')),
    message      TEXT,
    read_at      TEXT NOT NULL
);

-- End-of-month balances printed on the statements: the savings account and the
-- loans, kept for the cash-flow page. A loan's balance is what is left to repay.
CREATE TABLE bank_balances (
    label     TEXT NOT NULL,
    kind      TEXT NOT NULL CHECK (kind IN ('epargne', 'pret')),
    day       TEXT NOT NULL,
    balance   TEXT NOT NULL,                -- euros, signed as printed
    borrowed  TEXT,                         -- loans only
    PRIMARY KEY (label, day)
);
