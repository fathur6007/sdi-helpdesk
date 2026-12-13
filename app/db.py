"""Penyimpanan persisten: satu file SQLite di volume Docker (/data)."""
import os
import sqlite3
from datetime import datetime, timezone

STATUSES = ["baru", "dikerjakan", "selesai"]
CATEGORIES = ["listrik", "air", "ac", "kebersihan", "jaringan", "lainnya"]

# Aturan bisnis: status hanya boleh maju satu langkah.
ALLOWED_TRANSITIONS = {
    "baru": {"dikerjakan"},
    "dikerjakan": {"selesai"},
    "selesai": set(),
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS tickets (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    title       TEXT NOT NULL,
    location    TEXT NOT NULL,
    category    TEXT NOT NULL,
    reporter    TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'baru',
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);
-- v1.1.0: index untuk filter & ringkasan per status (tidak destruktif, aman untuk rollback)
CREATE INDEX IF NOT EXISTS idx_tickets_status ON tickets(status);
"""

SEED = [
    ("Lampu ruang 301 mati", "Gedung A Lt.3", "listrik", "Andi"),
    ("AC lab komputer bocor", "Lab 2", "ac", "Sari"),
    ("Wastafel toilet tersumbat", "Gedung B Lt.1", "air", "Budi"),
    ("Wi-Fi perpustakaan lambat", "Perpustakaan", "jaringan", "Dina"),
]


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect(path):
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    conn = sqlite3.connect(path, timeout=5)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db(path):
    """Membuat tabel bila belum ada dan mengisi data sintetis (seed) sekali saja.
    Tidak pernah menghapus tabel, supaya rollback versi aman (skema tidak destruktif)."""
    conn = connect(path)
    try:
        conn.executescript(SCHEMA)
        count = conn.execute("SELECT COUNT(*) FROM tickets").fetchone()[0]
        if count == 0:
            ts = now_iso()
            conn.executemany(
                "INSERT INTO tickets (title, location, category, reporter, status, created_at, updated_at)"
                " VALUES (?, ?, ?, ?, 'baru', ?, ?)",
                [(t, loc, cat, rep, ts, ts) for (t, loc, cat, rep) in SEED],
            )
        conn.commit()
    finally:
        conn.close()
