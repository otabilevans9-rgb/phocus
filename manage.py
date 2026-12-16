"""
Admin commands.

  python manage.py demo                 Create the demo network (19 facilities, staff accounts, records)
                                        (every demo account: password demo1234, e.g. demo@phocus.local)
  python manage.py remove-demo          Delete all demo facilities and their data
  python manage.py platform-admin EMAIL PASSWORD
                                        Create a platform admin who can see every facility's readiness
  python manage.py reset-password EMAIL NEWPASSWORD

To run these against your Vercel database: `vercel env pull .env.local` first (or put
DATABASE_URL=... in a .env file), then run the command as usual.
"""
import os
import random
import sys
from datetime import date, datetime, timedelta


def _load_env():
    """Read .env.local / .env (e.g. from `vercel env pull`) so commands can target the cloud database."""
    for fn in (".env.local", ".env"):
        if os.path.exists(fn):
            for line in open(fn, encoding="utf-8"):
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_env()

from app import create_app
from app.models import (db, Facility, User, Staff, Equipment, Document, Licence, Ward, Patient, Visit, Service,
                        StockItem, StockBatch, StockMove, Invoice, InvoiceLine, Payment, SafetyLog, AncVisit,
                        Delivery, Admission, LabRequest, MchService, ChecklistResponse)
from app.standards import TYPES
from app.compliance import manual_key


def demo():
    from app.seed import seed_all
    seed_all()
    print("Demo ready. Every demo account uses the password demo1234 (e.g. demo@phocus.local).")


def remove_demo():
    from app.seed import remove_demo as rm
    print(f"Removed {rm()} demo facilities and their data.")


def platform_admin(email, pw):
    u = User.query.filter_by(email=email.lower()).first()
    if u:
        u.is_platform_admin = True
    else:
        u = User(email=email.lower(), name="Platform admin", role="viewer", is_platform_admin=True)
        db.session.add(u)
    u.set_password(pw)
    db.session.commit()
    print(f"Platform admin ready: {email}")


if __name__ == "__main__":
    app = create_app()
    with app.app_context():
        cmd = sys.argv[1] if len(sys.argv) > 1 else ""
        if cmd == "demo":
            demo()
        elif cmd == "remove-demo":
            remove_demo()
        elif cmd == "platform-admin" and len(sys.argv) == 4:
            platform_admin(sys.argv[2], sys.argv[3])
        elif cmd == "reset-password" and len(sys.argv) == 4:
            u = User.query.filter_by(email=sys.argv[2].lower()).first()
            if not u:
                print("No such user")
            else:
                u.set_password(sys.argv[3])
                db.session.commit()
                print("Password reset.")
        else:
            print(__doc__)
