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
        # Vercel reuses warm instances for many requests, so keep a few connections open instead of
        # reconnecting (a new TLS connection to Postgres costs several round trips). Recycle before
        # the database's idle timeout.
        engine_opts = {"pool_pre_ping": True, "pool_size": 3, "max_overflow": 5, "pool_recycle": 240}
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

    from .views import auth, main, crud, clinical, billing, stock, reports, upgrade, network, rx, admin
    for bp in (auth.bp, main.bp, crud.bp, clinical.bp, billing.bp, stock.bp, reports.bp, upgrade.bp,
               network.bp, rx.bp, admin.bp):
        app.register_blueprint(bp)

    with app.app_context():
        _ensure_schema()
        _bootstrap_admin()

    # htmx-boosted navigation: keep the address bar right after redirects; long cache for static files
    @app.after_request
    def boosted_url(resp):
        if request.headers.get("HX-Boosted") and request.method == "GET" and resp.status_code == 200:
            resp.headers["HX-Push-Url"] = request.full_path.rstrip("?")
        if request.path.startswith("/static/"):
            resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return resp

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
        stamp = f"{current_user.facility_id}:{date.today().isoformat()}"
        if session.get("sw_checked") == stamp:
            return
        session["sw_checked"] = stamp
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
        if fac and request.path == "/dashboard":
            from .models import UpgradeRequest
            from datetime import timedelta
            recent_switch = (UpgradeRequest.query.filter_by(facility_id=fac.id)
                             .filter(UpgradeRequest.switched_at >= datetime.utcnow() - timedelta(days=14))
                             .order_by(UpgradeRequest.switched_at.desc()).first())
        nav, hub, tabs = build_nav()
        unread = 0
        if fac:
            from .models import Notification
            unread = Notification.query.filter_by(facility_id=fac.id, read=False).count()
        return dict(nav=nav, hub=hub, hub_tabs=tabs, unread=unread, is_pharmacy=is_pharmacy(fac),
                    admin_viewing=admin_viewing(), announcement=get_announcement() if fac else None,
                    eff_role=effective_role(),
                    quick_menu=quick_actions() if fac else [], ASSET_V=ASSET_V, now_hour=datetime.now().hour, recent_switch=recent_switch, APP_NAME=APP_NAME, COMPANY=COMPANY, COMPANY_FULL=COMPANY_FULL, APP_TAGLINE=APP_TAGLINE, csrf_token=session.get("_csrf", ""),
                    fac=fac, ftype=ftype, can=can_access, can_write=can_write,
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


SCHEMA_VERSION = "7"


def _bootstrap_admin():
    """Create the platform admin named in PHOCUS_ADMIN_EMAIL / PHOCUS_ADMIN_PASSWORD (set them in Vercel)."""
    email = (os.environ.get("PHOCUS_ADMIN_EMAIL") or "").strip().lower()
    pw = os.environ.get("PHOCUS_ADMIN_PASSWORD") or ""
    if not email or not pw:
        return
    if len(pw) < 10:
        app_log("PHOCUS_ADMIN_PASSWORD must be at least 10 characters; admin not created.")
        return
    try:
        u = User.query.filter_by(email=email).first()
        if not u:
            u = User(email=email, name=os.environ.get("PHOCUS_ADMIN_NAME") or "Platform admin", role="viewer",
                     is_platform_admin=True)
            u.set_password(pw)
            db.session.add(u)
            db.session.commit()
        elif not u.is_platform_admin or os.environ.get("PHOCUS_ADMIN_RESET") == "1":
            u.is_platform_admin, u.active = True, True
            if os.environ.get("PHOCUS_ADMIN_RESET") == "1":
                u.set_password(pw)
            db.session.commit()
    except Exception as e:  # never block start-up
        db.session.rollback()
        app_log(f"admin bootstrap skipped: {e}")


def app_log(msg):
    print(f"[phocus] {msg}")


_ANN = {"at": 0, "val": None}


def get_announcement():
    """Site-wide message set by the platform admin (cached for 60 s per instance)."""
    import json
    import time
    if time.time() - _ANN["at"] < 60:
        return _ANN["val"]
    from .models import AppSetting
    row = db.session.get(AppSetting, "announcement")
    val = None
    if row and row.value:
        try:
            d = json.loads(row.value)
            if d.get("on") and d.get("text"):
                val = d
        except ValueError:
            pass
    _ANN.update(at=time.time(), val=val)
    return val


def _ensure_schema():
    """Create / upgrade tables only when the schema version changes. A warm database costs one query,
    instead of dozens of table checks on every cold start."""
    from sqlalchemy import text
    try:
        with db.engine.connect() as conn:
            v = conn.execute(text("SELECT v FROM app_meta WHERE k = 'schema'")).scalar()
        if v == SCHEMA_VERSION:
            return
    except Exception:
        pass
    try:
        db.create_all()
    except Exception:  # two cold starts creating tables at once; the other one won
        db.session.rollback()
    _add_missing_columns()
    with db.engine.begin() as conn:
        conn.execute(text("CREATE TABLE IF NOT EXISTS app_meta (k VARCHAR(40) PRIMARY KEY, v VARCHAR(40))"))
        conn.execute(text("DELETE FROM app_meta WHERE k = 'schema'"))
        conn.execute(text("INSERT INTO app_meta (k, v) VALUES ('schema', :v)"), {"v": SCHEMA_VERSION})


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
    wanted = {"facility": {"addons": "TEXT DEFAULT ''", "lat": "FLOAT", "lng": "FLOAT", "town": "VARCHAR(100)",
                           "listed": "BOOLEAN DEFAULT TRUE", "specialties": "TEXT DEFAULT ''",
                           "emergency_24h": "BOOLEAN DEFAULT FALSE", "about": "VARCHAR(500)",
                           "register_entry_id": "INTEGER", "is_demo": "BOOLEAN DEFAULT FALSE"},
              "stock_item": {"listed": "BOOLEAN DEFAULT TRUE"},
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
    """The facility being worked in. A platform admin can open any facility ("open as") from the console."""
    if not current_user.is_authenticated:
        return None
    if "facility" not in g:
        fid = current_user.facility_id
        if current_user.is_platform_admin and session.get("as_fid"):
            fid = session["as_fid"]
        g.facility = db.session.get(Facility, fid) if fid else None
    return g.facility


def admin_viewing():
    """True when a platform admin has opened a facility from the console."""
    return bool(current_user.is_authenticated and current_user.is_platform_admin and session.get("as_fid"))


def effective_role():
    if not current_user.is_authenticated:
        return None
    return "owner" if admin_viewing() else current_user.role


def same_world(query, me=None):
    """Demo facilities only see demo facilities; real ones only real ones."""
    me = me or current_facility()
    flag = bool(me and me.is_demo)
    return query.filter(Facility.is_demo.is_(True) if flag else Facility.is_demo.isnot(True))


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
    role = effective_role()
    if module == "users":
        return role in ("owner", "admin")
    if module == "upgrade":
        return role in ("owner", "admin", "compliance", "viewer")
    allowed = ROLES.get(role, ("", []))[1]
    return allowed == "all" or module in allowed


def can_write(module):
    return can_access(module) and effective_role() not in READ_ONLY_ROLES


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


ASSET_V = "10"  # bump to refresh cached CSS/JS

# Sidebar hubs. Each hub is one menu entry; its tabs appear as a strip at the top of the page.
# (hub key, label, icon, [(module, tab label, href)], extra path prefixes that belong to the hub)
HUBS = [
    ("dashboard", "Dashboard", "home", [("dashboard", "Overview", "/dashboard")], []),
    ("patients", "Patients", "users", [("patients", "All patients", "/r/patients")], ["/patients/"]),
    ("rxorders", "Rx orders", "inbox", [("rxorders", "Order queue", "/pharmacy/orders"),
                                         ("rxorders", "Network listing", "/pharmacy/listing")], []),
    ("clinical", "Clinical", "stetho", [
        ("visits", "OPD", "/r/visits"), ("mch", "Antenatal", "/r/anc"), ("mch", "Deliveries", "/r/deliveries"),
        ("mch", "FP / EPI / PNC", "/r/mchservices"), ("inpatient", "Bed board", "/bedboard"),
        ("inpatient", "Admissions", "/r/admissions"), ("lab", "Laboratory", "/r/lab"),
        ("imaging", "Imaging", "/r/imaging"), ("theatre", "Theatre", "/r/theatre"),
        ("procedures", "Procedures", "/r/procedures"), ("optical", "Spectacles", "/r/spectacles"),
        ("occhealth", "Occ. medicals", "/r/occmedicals"), ("occhealth", "Client companies", "/r/companies"),
        ("residents", "Care notes", "/r/carenotes"), ("residents", "Medication (MAR)", "/r/mar")], []),
    ("rx", "Prescriptions", "pill", [("rx", "Prescriptions", "/rx")], []),
    ("network", "Network", "share", [("network", "Directory", "/network"), ("network", "Referrals", "/referrals"),
                                     ("network", "Ambulances", "/ambulances")], ["/facility/"]),
    ("billing", "Billing", "wallet", [("billing", "Invoices", "/billing"), ("billing", "Price list", "/r/services")], []),
    ("stock", "Inventory", "box", [("stock", "Stock items", "/r/stockitems"), ("stock", "Stock report", "/stock/report")],
     ["/stock/"]),
    ("reports", "Reports", "chart", [("reports", "Analytics", "/reports"),
                                     ("reports", "Data submissions", "/r/submissions")], []),
    ("office", "Facility office", "building", [
        ("compliance", "Standards", "/compliance"), ("documents", "Certificates", "/r/certificates"),
        ("documents", "Documents", "/r/documents"), ("staff", "Staff", "/r/staff"),
        ("equipment", "Equipment", "/r/equipment"), ("safety", "Safety & waste", "/r/safety"),
        ("inpatient", "Wards & beds", "/r/wards"), ("network", "Network profile", "/network/profile"),
        ("upgrade", "Upgrade", "/upgrade"), ("users", "Users", "/users"), ("users", "Settings", "/settings"),
        ("users", "Audit log", "/audit")], []),
]


def is_pharmacy(fac):
    from .standards import PHARMACY_TYPES
    return bool(fac and fac.type_code in PHARMACY_TYPES)


ADMIN_HUBS = [
    ("a_home", "Overview", "home", [("Overview", "/admin")]),
    ("a_fac", "Facilities", "building", [("All facilities", "/admin/facilities"), ("Add facility", "/admin/facilities/new")]),
    ("a_users", "Users", "users", [("All users", "/admin/users"), ("Add user", "/admin/users/new")]),
    ("a_demo", "Demo data", "box", [("Demo data", "/admin/demo")]),
    ("a_reg", "Facilities register", "shield", [("Register", "/platform/register")]),
    ("a_ann", "Announcement", "bell", [("Announcement", "/admin/announcement")]),
    ("a_audit", "Audit log", "file", [("Audit log", "/admin/audit")]),
]


def build_admin_nav():
    path = request.path
    out, best, best_len, tabs = [], None, -1, []
    for key, label, icon, ts in ADMIN_HUBS:
        out.append((key, label, icon, ts[0][1]))
        for lab, href in ts:
            hit = path == href or (href != "/admin" and path.startswith(href + "/"))
            if hit and len(href) > best_len:
                best, best_len, tabs = key, len(href), ts
    if best is None and path.startswith("/admin/facilities"):
        best, tabs = "a_fac", ADMIN_HUBS[1][3]
    if best is None and path.startswith("/admin/users"):
        best, tabs = "a_users", ADMIN_HUBS[2][3]
    return out, best, tabs if len(tabs) > 1 else []


def build_nav():
    """Returns (visible hubs, active hub key, tabs of the active hub)."""
    if current_user.is_authenticated and current_user.is_platform_admin and not current_facility():
        return build_admin_nav()
    if not current_user.is_authenticated or not current_facility():
        return [], None, []
    path = request.path
    out, best, best_len, active_tabs = [], None, -1, []
    for key, label, icon, tabs, extra in HUBS:
        vis = [(lab, href) for mod, lab, href in tabs if can_access(mod)]
        if not vis:
            continue
        out.append((key, label, icon, vis[0][1]))
        for lab, href in vis:
            if (path == href or path.startswith(href + "/")) and len(href) > best_len:
                best, best_len, active_tabs = key, len(href), vis
        for pre in extra:
            if path.startswith(pre) and len(pre) > best_len:
                best, best_len, active_tabs = key, len(pre), vis
    return out, best, active_tabs if len(active_tabs) > 1 else []


def quick_actions():
    acts = [("patients", "New patient", "/r/patients/new", "users"),
            ("visits", "New consultation", "/r/visits/new", "stetho"),
            ("rx", "New e-prescription", "/rx/new", "pill"),
            ("network", "Refer a patient", "/referrals/new", "send"),
            ("network", "Request an ambulance", "/ambulances", "ambulance"),
            ("billing", "New invoice", "/billing/new", "wallet"),
            ("lab", "Lab request", "/r/lab/new", "flask"),
            ("inpatient", "Admit a patient", "/r/admissions/new", "bed")]
    return [(lab, href, ic) for mod, lab, href, ic in acts if can_write(mod)]


def notify(facility_id, kind, title, body="", href=""):
    from .models import Notification
    if facility_id:
        db.session.add(Notification(facility_id=facility_id, kind=kind, title=title[:200], body=(body or "")[:300],
                                    href=href))
