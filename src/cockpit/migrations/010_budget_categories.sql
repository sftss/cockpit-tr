-- V10: budget categories and rules. A transaction's category is worked out when
-- it is read (rule, recurring series, merchant code, transaction type); only the
-- user's own choices, and the assistant's proposals waiting for them, are stored.
-- Personal data, like the rest: it stays in this database.

CREATE TABLE categories (
    id          INTEGER PRIMARY KEY,
    name        TEXT NOT NULL,
    kind        TEXT NOT NULL CHECK (kind IN ('depense', 'revenu', 'investissement', 'interne')),
    parent_id   INTEGER REFERENCES categories (id),
    archived    INTEGER NOT NULL DEFAULT 0,
    builtin     TEXT UNIQUE,                -- key of a category the code refers to
    created_at  TEXT NOT NULL
);

INSERT INTO categories (name, kind, builtin, created_at) VALUES
    ('Logement', 'depense', 'logement', datetime('now')),
    ('Courses', 'depense', 'courses', datetime('now')),
    ('Restaurants', 'depense', 'restaurants', datetime('now')),
    ('Transports', 'depense', 'transports', datetime('now')),
    ('Abonnements', 'depense', 'abonnements', datetime('now')),
    ('Santé', 'depense', 'sante', datetime('now')),
    ('Loisirs', 'depense', 'loisirs', datetime('now')),
    ('Shopping', 'depense', 'shopping', datetime('now')),
    ('Voyages', 'depense', 'voyages', datetime('now')),
    ('Retraits', 'depense', 'retraits', datetime('now')),
    ('Frais', 'depense', 'frais', datetime('now')),
    ('Divers', 'depense', 'divers', datetime('now')),
    ('Salaire', 'revenu', 'salaire', datetime('now')),
    ('Remboursements', 'revenu', 'remboursements', datetime('now')),
    ('Revenus financiers', 'revenu', 'revenus_financiers', datetime('now')),
    ('Autres revenus', 'revenu', 'autres_revenus', datetime('now')),
    ('Investissement', 'investissement', 'investissement', datetime('now')),
    ('Apports', 'interne', 'apports', datetime('now')),
    ('Virements internes', 'interne', 'virements_internes', datetime('now'));

CREATE TABLE category_rules (
    id          INTEGER PRIMARY KEY,
    match_type  TEXT NOT NULL CHECK (match_type IN ('contient', 'commence', 'egal')),
    pattern     TEXT NOT NULL,              -- compared in lower case
    category_id INTEGER NOT NULL REFERENCES categories (id),
    priority    INTEGER NOT NULL DEFAULT 0,
    origin      TEXT NOT NULL DEFAULT 'manuel' CHECK (origin IN ('manuel', 'appris')),
    created_at  TEXT NOT NULL,
    UNIQUE (match_type, pattern)
);

-- The user's choice for one transaction: never overwritten by a rule.
CREATE TABLE transaction_categories (
    transaction_id TEXT PRIMARY KEY REFERENCES transactions (transaction_id),
    category_id    INTEGER NOT NULL REFERENCES categories (id),
    origin         TEXT NOT NULL CHECK (origin IN ('manuel', 'assistant')),
    updated_at     TEXT NOT NULL
);

-- A category proposed by the assistant, until the user accepts or refuses it.
CREATE TABLE category_suggestions (
    transaction_id TEXT PRIMARY KEY REFERENCES transactions (transaction_id),
    category_id    INTEGER NOT NULL REFERENCES categories (id),
    created_at     TEXT NOT NULL
);

ALTER TABLE recurring_series ADD COLUMN category_id INTEGER REFERENCES categories (id);
