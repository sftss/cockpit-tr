-- V11: budget envelopes. A monthly amount per category: a cap for spending, a
-- target for investment. Changing the amount opens a new period, so past months
-- keep the amount they had. Personal data, like the rest: it stays here.

CREATE TABLE envelopes (
    id          INTEGER PRIMARY KEY,
    category_id INTEGER NOT NULL REFERENCES categories (id),
    amount      TEXT NOT NULL,              -- euros, positive
    start_month TEXT NOT NULL,              -- AAAA-MM, first month covered
    end_month   TEXT,                       -- AAAA-MM, last month covered; NULL: still running
    created_at  TEXT NOT NULL
);

CREATE INDEX idx_envelopes_category ON envelopes (category_id, start_month);
