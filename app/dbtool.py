"""Alat backup / restore database SQLite (dijalankan di dalam container).

  python -m app.dbtool backup  /data/backups/helpdesk-20261214-1000.db
  python -m app.dbtool restore /data/backups/helpdesk-20261214-1000.db
  python -m app.dbtool count
  python -m app.dbtool delete 3            (SIMULASI kehilangan data untuk drill restore)
  python -m app.dbtool seed-bulk 3000     (data sintetis tambahan untuk benchmark)

Memakai SQLite Online Backup API, jadi salinan konsisten walau aplikasi sedang jalan.
Restore sebaiknya dilakukan saat aplikasi berhenti (lihat scripts/restore.ps1).
"""
import os
import sqlite3
import sys

from .db import init_db


def _db_path():
    return os.environ.get("DATABASE_PATH", "/data/helpdesk.db")


def copy_db(src_path, dst_path):
    src = sqlite3.connect(src_path)
    dst = sqlite3.connect(dst_path)
    try:
        src.backup(dst)
    finally:
        src.close()
        dst.close()


def count(path):
    conn = sqlite3.connect(path)
    try:
        return conn.execute("SELECT COUNT(*) FROM tickets").fetchone()[0]
    finally:
        conn.close()


def seed_bulk(path, n):
    """Menambah n tiket sintetis (status acak tapi deterministik) untuk eksperimen kinerja."""
    import random
    from .db import CATEGORIES, STATUSES, now_iso
    init_db(path)
    rnd = random.Random(42)
    ts = now_iso()
    rows = [(f"Tiket sintetis #{i}", f"Gedung {rnd.choice('ABC')} Lt.{rnd.randint(1, 5)}",
             rnd.choice(CATEGORIES), "generator", rnd.choice(STATUSES), ts, ts) for i in range(n)]
    conn = sqlite3.connect(path)
    try:
        conn.executemany("INSERT INTO tickets (title, location, category, reporter, status, created_at, updated_at)"
                         " VALUES (?, ?, ?, ?, ?, ?, ?)", rows)
        conn.commit()
    finally:
        conn.close()
    print(f"SEED OK +{n} tiket (total={count(path)})")
    return 0


def main(argv):
    if len(argv) < 2 or argv[1] not in ("backup", "restore", "count", "seed-bulk", "delete"):
        print(__doc__)
        return 2
    db = _db_path()
    if argv[1] == "count":
        print(f"tickets={count(db)}")
        return 0
    if argv[1] == "delete":
        conn = sqlite3.connect(db)
        try:
            n = conn.execute("DELETE FROM tickets WHERE id = ?", (int(argv[2]),)).rowcount
            conn.commit()
        finally:
            conn.close()
        print(f"SIMULASI: tiket id={argv[2]} dihapus ({n} baris). Sisa tickets={count(db)}")
        return 0
    if argv[1] == "seed-bulk":
        return seed_bulk(db, int(argv[2]))
    target = argv[2]
    if argv[1] == "backup":
        os.makedirs(os.path.dirname(target), exist_ok=True)
        copy_db(db, target)
        print(f"BACKUP OK {db} -> {target} (tickets={count(target)})")
    else:
        if not os.path.exists(target):
            print(f"File backup tidak ada: {target}")
            return 1
        init_db(db)
        copy_db(target, db)
        print(f"RESTORE OK {target} -> {db} (tickets={count(db)})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
