-- V8: budget, recurring series. A series is a subscription, a bill or an income
-- that comes back at a regular pace. It is either detected from the imported
-- card payments and transfers, or entered by hand. Personal data, like the rest:
-- it stays in this database.

CREATE TABLE recurring_series (
    id              INTEGER PRIMARY KEY,
    label           TEXT NOT NULL,
    merchant_key    TEXT UNIQUE,                -- normalised merchant; NULL when entered by hand
    direction       TEXT NOT NULL CHECK (direction IN ('depense', 'revenu')),
    cadence         TEXT NOT NULL
                    CHECK (cadence IN ('hebdomadaire', 'quinzaine', 'mensuel', 'trimestriel', 'annuel')),
    amount          TEXT NOT NULL,              -- expected amount, euros, positive
    previous_amount TEXT,                       -- the amount before the last price change
    price_changed_at TEXT,
    variable        INTEGER NOT NULL DEFAULT 0, -- 1: the amount moves from one payment to the next
    amount_min      TEXT,
    amount_max      TEXT,
    last_date       TEXT,                       -- last payment seen
    next_date       TEXT,                       -- next expected payment
    status          TEXT NOT NULL DEFAULT 'suggere'
                    CHECK (status IN ('suggere', 'confirme', 'ignore')),
    origin          TEXT NOT NULL CHECK (origin IN ('detection', 'manuel')),
    confidence      TEXT,                       -- 0 to 1, detection only
    occurrences     INTEGER NOT NULL DEFAULT 0,
    auto_confirmed  INTEGER NOT NULL DEFAULT 0,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);

-- The transactions a detected series was built from.
CREATE TABLE recurring_links (
    transaction_id  TEXT PRIMARY KEY REFERENCES transactions (transaction_id),
    series_id       INTEGER NOT NULL REFERENCES recurring_series (id) ON DELETE CASCADE
);

CREATE INDEX idx_recurring_links_series ON recurring_links (series_id);
