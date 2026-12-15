"""Copies the SQLite database to backups/ with a timestamp (keeps the last 30). Runs on each start via run.bat."""
import os, shutil, glob, datetime
here = os.path.dirname(os.path.abspath(__file__))
db = os.path.join(here, "instance", "phocus.db")
if not os.path.exists(db):
    db = os.path.join(here, "instance", "nkwa.db")
if os.path.exists(db):
    out = os.path.join(here, "backups")
    os.makedirs(out, exist_ok=True)
    shutil.copy2(db, os.path.join(out, f"phocus_{datetime.datetime.now():%Y%m%d_%H%M%S}.db"))
    for old in sorted(glob.glob(os.path.join(out, "phocus_*.db")))[:-30]:
        os.remove(old)
    print("Backup saved to backups/")
