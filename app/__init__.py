import os
import secrets
from datetime import date, datetime
from functools import wraps

from flask import Flask, abort, flash, redirect, request, session, url_for, g
from flask_login import LoginManager, current_user

from .models import db, User, Facility, AuditLog
from .standards import TYPES, MODULE_LABELS, modules_for, CADRES, DOC_TYPES, parse_addons
from .registers import ROLES, READ_ONLY_ROLES

login_manager = LoginManager()
login_manager.login_view = "auth.login"
login_manager.login_message = "Please sign in to continue."

APP_NAME = "PHOCUS"
COMPANY = "PHOCUS Health"
COMPANY_FULL = "Phoenix Health Operations, Compliance & Upgrade Solutions"
APP_TAGLINE = "Facility management & standards"


ON_VERCEL = bool(os.environ.get("VERCEL"))


def _database_url():
    url = (os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL") or "").strip()
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


def create_app(test_config=None):
    here = os.path.dirname(os.path.abspath(__file__))
    # CSS lives in /public/static so Vercel serves it from its CDN; Flask serves the same folder locally.
    app = Flask(__name__, instance_relative_config=True,
                static_folder=os.path.join(here, "..", "public", "static"), static_url_path="/static")
    db_url = _database_url()
    if ON_VERCEL:
        # Vercel's filesystem is read-only and not shared between instances: everything that must
        # persist lives in Postgres (records) and Vercel Blob (uploaded documents).
        if not os.environ.get("SECRET_KEY"):
            raise RuntimeError("Set the SECRET_KEY environment variable in Vercel (Settings > Environment Variables).")
        if not db_url:
            raise RuntimeError("Connect a Postgres database (Vercel Marketplace > Neon) so DATABASE_URL is set.")
        secret = os.environ["SECRET_KEY"]
    else:
        os.makedirs(app.instance_path, exist_ok=True)
        secret_file = os.path.join(app.instance_path, "secret_key")
        if os.environ.get("SECRET_KEY"):
            secret = os.environ["SECRET_KEY"]
        else:
            if not os.path.exists(secret_file):
                with open(secret_file, "w") as fh:
                    fh.write(secrets.token_hex(32))
            secret = open(secret_file).read().strip()
        db_file = os.path.join(app.instance_path, "phocus.db")
        old_file = os.path.join(app.instance_path, "nkwa.db")  # installs from the earlier name keep their data
        if not os.path.exists(db_file) and os.path.exists(old_file):
            db_file = old_file
        db_url = db_url or "sqlite:///" + db_file

    engine_opts = {"pool_pre_ping": True}
    if ON_VERCEL:
        from sqlalchemy.pool import NullPool
        engine_opts = {"poolclass": NullPool}  # serverless: let Neon's pooler hold connections
    app.config.update(
        SECRET_KEY=secret,
        SQLALCHEMY_DATABASE_URI=db_url,
        SQLALCHEMY_ENGINE_OPTIONS=engine_opts,
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        # Vercel Functions cap request bodies at about 4.5 MB, so uploads are limited to 4 MB there.
        MAX_CONTENT_LENGTH=(4 if ON_VERCEL else 10) * 1024 * 1024,
        UPLOAD_FOLDER=os.environ.get("UPLOAD_FOLDER") or os.path.join(app.instance_path, "uploads"),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=ON_VERCEL or os.environ.get("SECURE_COOKIES") == "1",
        PREFERRED_URL_SCHEME="https" if ON_VERCEL else "http",
    )
    if test_config:
        app.config.update(test_config)

    db.init_app(app)
    login_manager.init_app(app)

    from .views import auth, main, crud, clinical, billing, stock, reports, upgrade
    for bp in (auth.bp, main.bp, crud.bp, clinical.bp, billing.bp, stock.bp, reports.bp, upgrade.bp):
        app.register_blueprint(bp)

    with app.app_context():
        try:
            db.create_all()
        except Exception:  # two cold starts creating tables at once; the other one won
            db.session.rollback()
        _add_missing_columns()

    # ----------------------------------------------------------- CSRF
    @app.before_request
    def csrf_protect():
        if "_csrf" not in session:
            session["_csrf"] = secrets.token_hex(16)
        if request.method == "POST" and not app.config.get("TESTING_NO_CSRF"):
            token = request.form.get("_csrf") or request.headers.get("X-CSRF")
            if not token or token != session.get("_csrf"):
                abort(400, "Your form expired. Go back, refresh the page and try again.")

    # --------------------------------------- scheduled go-live of upgrades
    @app.before_request
    def apply_due_switchovers():
        if not current_user.is_authenticated or not current_user.facility_id:
            return
        from .models import UpgradeRequest
        from .views.upgrade import apply_switch
        due = (UpgradeRequest.query.filter_by(facility_id=current_user.facility_id, status="Approved")
               .filter(UpgradeRequest.switched_at.is_(None),
                       (UpgradeRequest.effective_date.is_(None)) | (UpgradeRequest.effective_date <= date.today()))
               .all())
        if due:
            fac = db.session.get(Facility, current_user.facility_id)
            for r in due:
                apply_switch(fac, r)
            db.session.commit()
            g.pop("facility", None)

    # ------------------------------------------------- template helpers
    @app.context_processor
    def inject():
        fac = current_facility()
        ftype = TYPES.get(fac.type_code) if fac else None
        recent_switch = None
        if fac:
            from .models import UpgradeRequest
            from datetime import timedelta
            recent_switch = (UpgradeRequest.query.filter_by(facility_id=fac.id)
                             .filter(UpgradeRequest.switched_at >= datetime.utcnow() - timedelta(days=14))
                             .order_by(UpgradeRequest.switched_at.desc()).first())
        return dict(recent_switch=recent_switch, APP_NAME=APP_NAME, COMPANY=COMPANY, COMPANY_FULL=COMPANY_FULL, APP_TAGLINE=APP_TAGLINE, csrf_token=session.get("_csrf", ""),
                    fac=fac, ftype=ftype, can=can_access, can_write=can_write, nav=build_nav(),
                    ROLES=ROLES, CADRES=CADRES, DOC_TYPES=DOC_TYPES, today=date.today(),
                    MODULE_LABELS=MODULE_LABELS)

    @app.template_filter("d")
    def fmt_date(v):
        if not v:
            return ""
        if isinstance(v, datetime):
            return v.strftime("%d %b %Y %H:%M")
        return v.strftime("%d %b %Y")

    @app.template_filter("money")
    def money(v):
        return f"{(v or 0):,.2f}"

    @app.errorhandler(403)
    def forbidden(e):
        from flask import render_template
        return render_template("error.html", code=403,
                               message="You don't have access to this page."), 403

    @app.errorhandler(404)
    def notfound(e):
        from flask import render_template
        return render_template("error.html", code=404, message="Page not found."), 404

    @app.errorhandler(400)
    def badreq(e):
        from flask import render_template
        return render_template("error.html", code=400, message=getattr(e, "description", "Bad request")), 400

    @app.errorhandler(413)
    def too_big(e):
        from flask import render_template
        mb = app.config["MAX_CONTENT_LENGTH"] // (1024 * 1024)
        return render_template("error.html", code=413, message=f"File too large (max {mb} MB)."), 413

    return app


def _add_missing_columns():
    """Tiny forward-only migration so databases from earlier versions keep working."""
    from sqlalchemy import inspect, text
    insp = inspect(db.engine)
    # columns renamed in v1.3 (old name -> new name)
    legacy = {"facility": [("hefra_reg_no", "licence_reg_no")], "equipment": [("hefra_item", "required_item")],
              "upgrade_request": [("hefra_ref", "application_ref")]}
    for table, pairs in legacy.items():
        have = {c["name"] for c in insp.get_columns(table)}
        for old, new in pairs:
            if old in have and new not in have:
                with db.engine.begin() as conn:
                    conn.execute(text(f"ALTER TABLE {table} RENAME COLUMN {old} TO {new}"))
    wanted = {"facility": {"addons": "TEXT DEFAULT ''"},
              "licence": {"superseded": "BOOLEAN DEFAULT FALSE"},
              "upgrade_request": {"effective_date": "DATE", "new_name": "VARCHAR(200)",
                                  "switched_at": "TIMESTAMP"}}
    insp = inspect(db.engine)
    for table, cols in wanted.items():
        have = {c["name"] for c in insp.get_columns(table)}
        for col, ddl in cols.items():
            if col not in have:
                with db.engine.begin() as conn:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}"))
    # stored values renamed in later versions
    with db.engine.begin() as conn:
        for sql in [
            "UPDATE document SET doc_type = 'renewal_fee' WHERE doc_type IN ('hefra_payment', 'licence_fee')",
            "UPDATE document SET doc_type = 'nhia_provider' WHERE doc_type = 'nhia_accreditation'",
            "UPDATE upgrade_request SET status = 'Application submitted' WHERE status = 'Applied to HeFRA'",
            "UPDATE upgrade_request SET status = 'Ready to submit' WHERE status = 'Ready to apply'",
            "UPDATE upgrade_request SET status = 'Assessment scheduled' WHERE status = 'Inspection scheduled'",
            "UPDATE upgrade_request SET status = 'Assessed - awaiting decision' "
            "WHERE status = 'Inspected - awaiting decision'",
            "UPDATE report_submission SET submitted_to = 'Other' WHERE submitted_to IN ('HeFRA', 'Licensing authority')",
        ]:
            conn.execute(text(sql))


@login_manager.user_loader
def load_user(uid):
    return db.session.get(User, int(uid))


def current_facility():
    if not current_user.is_authenticated or not current_user.facility_id:
        return None
    if "facility" not in g:
        g.facility = db.session.get(Facility, current_user.facility_id)
    return g.facility


def facility_modules():
    fac = current_facility()
    return modules_for(fac.type_code, parse_addons(fac.addons)) if fac else []


def can_access(module):
    if not current_user.is_authenticated:
        return False
    fac = current_facility()
    if not fac:
        return False
    if module not in facility_modules() and module not in ("dashboard", "upgrade"):
        return False
    if module == "users":
        return current_user.role in ("owner", "admin")
    if module == "upgrade":
        return current_user.role in ("owner", "admin", "compliance", "viewer")
    allowed = ROLES.get(current_user.role, ("", []))[1]
    return allowed == "all" or module in allowed


def can_write(module):
    return can_access(module) and current_user.role not in READ_ONLY_ROLES


def require(module, write=False):
    def deco(fn):
        @wraps(fn)
        def wrapper(*a, **kw):
            if not current_user.is_authenticated:
                return redirect(url_for("auth.login", next=request.path))
            if not current_facility():
                abort(403)
            ok = can_write(module) if (write or request.method == "POST") else can_access(module)
            if not ok:
                abort(403)
            return fn(*a, **kw)
        return wrapper
    return deco


def audit(action, entity, entity_id=None, detail=""):
    fac = current_facility()
    db.session.add(AuditLog(facility_id=fac.id if fac else None,
                            user_id=current_user.id if current_user.is_authenticated else None,
                            user_name=current_user.name if current_user.is_authenticated else "",
                            action=action, entity=entity, entity_id=entity_id, detail=(detail or "")[:300]))


NAV = [
    ("Overview", [("dashboard", "Dashboard", "/dashboard"),
                  ("compliance", "Standards readiness", "/compliance")]),
    ("Compliance", [("documents", "Operating certificates", "/r/certificates"),
                    ("documents", "Document vault", "/r/documents"),
                    ("staff", "Staff register", "/r/staff"),
                    ("equipment", "Equipment", "/r/equipment"),
                    ("safety", "Safety & waste logs", "/r/safety")]),
    ("Clinical", [("patients", "Patients", "/r/patients"),
                  ("visits", "OPD consultations", "/r/visits"),
                  ("mch", "Antenatal (ANC)", "/r/anc"),
                  ("mch", "Deliveries", "/r/deliveries"),
                  ("mch", "FP / EPI / PNC", "/r/mchservices"),
                  ("inpatient", "Bed board", "/bedboard"),
                  ("inpatient", "Admissions", "/r/admissions"),
                  ("lab", "Laboratory", "/r/lab"),
                  ("imaging", "Imaging", "/r/imaging"),
                  ("theatre", "Theatre", "/r/theatre"),
                  ("procedures", "Procedures & sessions", "/r/procedures"),
                  ("optical", "Spectacle orders", "/r/spectacles"),
                  ("occhealth", "Occupational medicals", "/r/occmedicals"),
                  ("occhealth", "Client companies", "/r/companies"),
                  ("residents", "Care notes", "/r/carenotes"),
                  ("residents", "Medication (MAR)", "/r/mar")]),
    ("Finance & stores", [("billing", "Billing", "/billing"),
                          ("billing", "Price list", "/r/services"),
                          ("stock", "Pharmacy & stores", "/r/stockitems")]),
    ("Admin", [("reports", "Reports & returns", "/reports"),
               ("reports", "Data submissions", "/r/submissions"),
               ("inpatient", "Wards & beds", "/r/wards"),
               ("upgrade", "Upgrade & add services", "/upgrade"),
               ("users", "Users", "/users"),
               ("users", "Facility settings", "/settings"),
               ("users", "Audit log", "/audit")]),
]


def build_nav():
    if not current_user.is_authenticated or not current_facility():
        return []
    out = []
    for group, items in NAV:
        vis = [(label, href) for mod, label, href in items if can_access(mod)]
        if vis:
            out.append((group, vis))
    return out
