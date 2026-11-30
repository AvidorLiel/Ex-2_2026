"""Reset to a clean demo (before the presentation).

1. The current database is MOVED to backups/attendance-<date-time>.db - nothing is deleted.
2. A new, empty database is created.
3. tools/seed_demo.py runs: invented lecturers / students only (never real students), the demo roster,
   student01-10 linked to their names, student11-15 not linked (to show joining live).

Run from attendance/:   python tools/reset_demo.py
Restart the server afterwards (it keeps the old database file open).
"""
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path

ATT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ATT))


def main(db_path=None, backups_dir=None):
    from app import load_dotenv
    load_dotenv(ATT / ".env")
    db = Path(db_path or os.getenv("DB_PATH") or ATT / "attendance.db")
    backups = Path(backups_dir or ATT / "backups")
    backup = None
    if db.exists():
        backups.mkdir(parents=True, exist_ok=True)
        backup = backups / f"attendance-{datetime.now():%Y%m%d-%H%M%S}.db"
        shutil.move(str(db), str(backup))                 # moved, not deleted: the data stays in the backup
        print(f"backup: {backup}")
    os.environ["DB_PATH"] = str(db)                       # the seed writes into the new, empty file
    import importlib.util
    spec = importlib.util.spec_from_file_location("seed_demo", ATT / "tools" / "seed_demo.py")
    seed = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(seed)
    seed.main()
    print("clean demo database ready - restart the server")
    return backup


if __name__ == "__main__":
    main()
