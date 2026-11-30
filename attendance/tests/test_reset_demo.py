"""Item 9: tools/reset_demo.py backs up the current database to a dated file (never deletes it),
starts a clean database and runs the seed (invented names only): student01-10 linked to names in
the demo roster, student11-15 not linked (to show joining live)."""
import importlib.util
import sqlite3

from app import BASE


def _load(name):
    spec = importlib.util.spec_from_file_location(name, BASE / "tools" / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_reset_backs_up_then_seeds(tmp_path, monkeypatch):
    db = tmp_path / "attendance.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE keep_me (x TEXT)")
    con.execute("INSERT INTO keep_me VALUES ('real data stays in the backup')")
    con.commit()
    con.close()
    monkeypatch.setenv("ROSTER_PATH", str(tmp_path / "none.csv"))
    backup = _load("reset_demo").main(str(db), backups_dir=str(tmp_path / "backups"))
    assert backup and backup.exists() and "attendance-" in backup.name and backup.suffix == ".db"
    assert sqlite3.connect(backup).execute("SELECT x FROM keep_me").fetchone()[0] == "real data stays in the backup"
    con = sqlite3.connect(db)
    assert not con.execute("SELECT name FROM sqlite_master WHERE name='keep_me'").fetchone()     # clean database
    seed = _load("seed_demo")
    rows = dict(con.execute(
        "SELECT u.email, r.name FROM users u LEFT JOIN course_roster r ON r.user_id=u.id "
        "JOIN courses c ON c.id=r.course_id OR r.course_id IS NULL "
        "WHERE u.role='student' AND (c.name=? OR r.name IS NULL)", (seed.COURSE1,)).fetchall())
    for i in range(10):
        assert rows.get(seed.email(i)) == seed.STUDENTS[i], i                 # student01-10 linked
    c1 = con.execute("SELECT id FROM courses WHERE name=?", (seed.COURSE1,)).fetchone()[0]
    roster = [r[0] for r in con.execute("SELECT name FROM course_roster WHERE course_id=? AND user_id='' ORDER BY rowid", (c1,))]
    assert roster == seed.STUDENTS[10:]                                        # student11-15: in the list, not linked
    assert "students.csv" not in (BASE / "tools" / "reset_demo.py").read_text(encoding="utf-8")


def test_demo_script_mentions_reset():
    text = (BASE.parent / "docs" / "demo-script.md").read_text(encoding="utf-8")
    assert "reset_demo.py" in text
