-- V9: what the Trade Republic synchronisation remembers (last export, last
-- reading of the positions). No credential and no session ever goes here: they
-- live in the system credential manager and in the local data folder.

CREATE TABLE tr_sync_state (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
