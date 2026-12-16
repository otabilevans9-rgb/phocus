"""Platform admin console: every facility and user, demo data, announcement, audit."""
import json
import secrets
from collections import Counter
from datetime import date, datetime, timedelta
from functools import wraps

from flask import Blueprint, render_template, request, redirect, url_for, flash, abort, session, jsonify
from flask_login import login_required, current_user
from sqlalchemy import func, or_

from .. import audit, _ANN
from ..compliance import evaluate
from ..ghana_geo import REGIONS, OTHER as GEO_OTHER, valid_district
from ..models import (db, Facility, User, Patient, Visit, Referral, Prescription, Invoice, AuditLog, AppSetting,
                      Ambulance, Staff, Ward, Admission, StockItem)
from ..network import SPECIALTIES
from ..registers import ROLES
from ..standards import TYPES, types_by_group
from .. import seed

bp = Blueprint("admin", __name__, url_prefix="/admin")
OWNERSHIP = ["Private", "Government (GHS)", "Government", "CHAG / Mission", "CHAG", "Faith-based (other)",
             "Quasi-government", "NGO"]


def admin_only(fn):
    @wraps(fn)
    @login_required
    def wrapper(*a, **kw):
        if not current_user.is_platform_admin:
            abort(403)
        if session.get("as_fid") and request.endpoint != "admin.exit_facility":
            # leaving a facility view whenever the admin comes back to the console
            session.pop("as_fid", None)
        return fn(*a, **kw)
    return wrapper


def _log(action, entity, eid=None, detail=""):
    db.session.add(AuditLog(facility_id=None, user_id=current_user.id, user_name=f"{current_user.name} (admin)",
                            action=action, entity=entity, entity_id=eid, detail=(detail or "")[:300]))


def _chart(**kw):
    return json.dumps(kw, default=str)


# ------------------------------------------------------------------ overview
@bp.route("")
@admin_only
def overview():
    real = Facility.query.filter(Facility.is_demo.isnot(True))
    demo_n = Facility.query.filter(Facility.is_demo.is_(True)).count()
    fac_real = real.count()
    since = datetime.utcnow() - timedelta(days=30)
    real_ids = [f.id for f in real.with_entities(Facility.id).all()]
    users_real = User.query.filter(User.facility_id.in_(real_ids or [0])).count()
    pats = Patient.query.filter(Patient.facility_id.in_(real_ids or [0])).count()
    refs = Referral.query.filter(Referral.from_facility_id.in_(real_ids or [0]), Referral.created_at >= since).count()
    rxs = Prescription.query.filter(Prescription.from_facility_id.in_(real_ids or [0]),
                                    Prescription.created_at >= since).count()
    kpis = [dict(l="Real facilities", v=fac_real, d=f"{demo_n} demo facilities", href="/admin/facilities?kind=real", ic="building"),
            dict(l="Users at real facilities", v=users_real, d=f"{User.query.count()} accounts in total", href="/admin/users", ic="users"),
            dict(l="Patients registered", v=f"{pats:,}", d="real facilities", href="/admin/facilities", ic="heart"),
            dict(l="Referrals, 30 days", v=refs, d="real facilities", href="/admin/facilities", ic="share"),
            dict(l="E-prescriptions, 30 days", v=rxs, d="real facilities", href="/admin/facilities", ic="pill")]
    allf = Facility.query.all()
    kind = request.args.get("kind", "real")
    scope = [f for f in allf if (kind == "all") or (bool(f.is_demo) == (kind == "demo"))]
    by_type = Counter(TYPES[f.type_code]["name"] for f in scope if f.type_code in TYPES).most_common(8)
    by_region = Counter(f.region or "Not set" for f in scope).most_common(16)
    months, cur = [], (date.today().replace(day=1) - timedelta(days=330)).replace(day=1)
    while cur <= date.today():
        months.append(cur)
        cur = (cur.replace(day=28) + timedelta(days=4)).replace(day=1)
    signups = Counter((f.created_at.date().replace(day=1) if f.created_at else None) for f in scope)
    charts = dict(
        types=_chart(type="doughnut", labels=[k for k, _ in by_type], datasets=[dict(label="Facilities", data=[n for _, n in by_type])])
        if by_type else None,
        regions=_chart(type="bar", horizontal=True, labels=[k for k, _ in by_region],
                       datasets=[dict(label="Facilities", data=[n for _, n in by_region])]) if by_region else None,
        signups=_chart(type="bar", labels=[m.strftime("%b %y") for m in months],
                       datasets=[dict(label="New facilities", data=[signups.get(m, 0) for m in months])]))
    recent = sorted([f for f in allf if not f.is_demo], key=lambda f: f.created_at or datetime.min, reverse=True)[:8]
    logs = AuditLog.query.order_by(AuditLog.id.desc()).limit(10).all()
    fnames = {f.id: f.name for f in allf}
    return render_template("admin_overview.html", kpis=kpis, charts=charts, recent=recent, logs=logs, fnames=fnames,
                           kind=kind, demo_n=demo_n, TYPES=TYPES)


# ------------------------------------------------------------------ facilities
@bp.route("/facilities")
@admin_only
def facilities():
    q = (request.args.get("q") or "").strip()
    kind = request.args.get("kind", "all")
    tc = request.args.get("type", "")
    reg = request.args.get("region", "")
    st = request.args.get("status", "")
    qry = Facility.query
    if q:
        qry = qry.filter(or_(Facility.name.ilike(f"%{q}%"), Facility.town.ilike(f"%{q}%"), Facility.district.ilike(f"%{q}%")))
    if kind == "real":
        qry = qry.filter(Facility.is_demo.isnot(True))
    elif kind == "demo":
        qry = qry.filter(Facility.is_demo.is_(True))
    if tc:
        qry = qry.filter(Facility.type_code == tc)
    if reg:
        qry = qry.filter(Facility.region == reg)
    if st == "active":
        qry = qry.filter(Facility.active.is_(True))
    elif st == "suspended":
        qry = qry.filter(Facility.active.isnot(True))
    rows = qry.order_by(Facility.is_demo, Facility.name).all()
    ids = [f.id for f in rows] or [0]
    users = dict(db.session.query(User.facility_id, func.count(User.id)).filter(User.facility_id.in_(ids))
                 .group_by(User.facility_id).all())
    pats = dict(db.session.query(Patient.facility_id, func.count(Patient.id)).filter(Patient.facility_id.in_(ids))
                .group_by(Patient.facility_id).all())
    return render_template("admin_facilities.html", rows=rows, users=users, pats=pats, q=q, kind=kind, tc=tc, reg=reg,
                           st=st, TYPES=TYPES, REGIONS=sorted(REGIONS))


def _save_facility(f, form, new=False):
    name = (form.get("name") or "").strip()
    if not name:
        return "Facility name is required."
    if form.get("type_code") not in TYPES:
        return "Choose a facility type."
    region = form.get("region") or None
    district = form.get("district") or None
    if district == GEO_OTHER:
        district = (form.get("district_other") or "").strip() or None
    if region and district and form.get("district") != GEO_OTHER and not valid_district(region, district):
        return "That district is not in the chosen region."
    try:
        lat = float(form["lat"]) if form.get("lat") else None
        lng = float(form["lng"]) if form.get("lng") else None
    except ValueError:
        return "Latitude and longitude must be numbers."
    f.name, f.type_code, f.ownership = name[:200], form["type_code"], form.get("ownership") or None
    f.region, f.district, f.town = region, district, form.get("town") or None
    f.address, f.phone, f.email = form.get("address") or None, form.get("phone") or None, form.get("email") or None
    f.lat, f.lng = lat, lng
    f.listed, f.active = bool(form.get("listed")), bool(form.get("active"))
    f.emergency_24h, f.nhis_provider = bool(form.get("emergency_24h")), bool(form.get("nhis_provider"))
    f.is_demo = bool(form.get("is_demo"))
    f.specialties = ",".join(s for s in form.getlist("specialties") if s in SPECIALTIES)
    f.about = (form.get("about") or "")[:500] or None
    if form.get("patient_prefix") is not None:
        f.patient_prefix = (form.get("patient_prefix") or "").strip()[:10] or f.patient_prefix
        f.invoice_prefix = (form.get("invoice_prefix") or "").strip()[:10] or f.invoice_prefix
    return None


@bp.route("/facilities/new", methods=["GET", "POST"])
@bp.route("/facilities/<int:fid>", methods=["GET", "POST"])
@admin_only
def facility(fid=None):
    f = db.session.get(Facility, fid) if fid else None
    if fid and not f:
        abort(404)
    if request.method == "POST":
        act = request.form.get("action", "save")
        if f and act in ("suspend", "activate"):
            f.active = act == "activate"
            _log(act, "facility", f.id, f.name)
            db.session.commit()
            flash(f"{f.name} {'re-activated' if f.active else 'suspended: its users can no longer sign in'}.", "success")
            return redirect(url_for("admin.facility", fid=f.id))
        new = f is None
        if new:
            f = Facility(invoice_prefix="INV", patient_prefix="PT", active=True, listed=True)
        err = _save_facility(f, request.form, new)
        if not err and new:
            email = (request.form.get("owner_email") or "").strip().lower()
            if not email or "@" not in email:
                err = "Enter the owner's email so they can sign in."
            elif User.query.filter_by(email=email).first():
                err = "A user with that email already exists."
        if err:
            flash(err, "danger")
            db.session.rollback()
            return render_template("admin_facility.html", f=f if not new else None, form=request.form, **_fac_ctx(f if not new else None))
        if new:
            db.session.add(f)
            db.session.flush()
            pw = request.form.get("owner_password") or secrets.token_urlsafe(8)
            u = User(facility_id=f.id, name=(request.form.get("owner_name") or "Facility owner").strip(),
                     email=request.form["owner_email"].strip().lower(), role="owner")
            u.set_password(pw)
            db.session.add(u)
            _log("create", "facility", f.id, f.name)
            db.session.commit()
            flash(f"{f.name} created. Owner sign-in: {u.email} / {pw}", "success")
        else:
            _log("update", "facility", f.id, f.name)
            db.session.commit()
            flash("Facility saved.", "success")
        return redirect(url_for("admin.facility", fid=f.id))
    return render_template("admin_facility.html", f=f, form={}, **_fac_ctx(f))


def _fac_ctx(f):
    ctx = dict(groups=types_by_group(), TYPES=TYPES, OWNERSHIP=OWNERSHIP, SPECIALTIES=SPECIALTIES, geo=REGIONS,
               geo_other=GEO_OTHER, ROLES=ROLES, users=[], stats={}, ev=None)
    if f:
        ctx["users"] = User.query.filter_by(facility_id=f.id).order_by(User.role, User.name).all()
        ctx["stats"] = dict(
            patients=Patient.query.filter_by(facility_id=f.id).count(),
            visits=Visit.query.filter_by(facility_id=f.id).count(),
            staff=Staff.query.filter_by(facility_id=f.id, active=True).count(),
            beds=db.session.query(func.coalesce(func.sum(Ward.beds), 0)).filter(Ward.facility_id == f.id).scalar(),
            invoices=Invoice.query.filter_by(facility_id=f.id).count(),
            stock=StockItem.query.filter_by(facility_id=f.id).count(),
            ambulances=Ambulance.query.filter_by(facility_id=f.id).count(),
            refs=Referral.query.filter((Referral.from_facility_id == f.id) | (Referral.to_facility_id == f.id)).count())
        try:
            ctx["ev"] = evaluate(f)
        except Exception:
            ctx["ev"] = None
    return ctx


@bp.route("/facilities/<int:fid>/open", methods=["POST"])
@admin_only
def open_facility(fid):
    f = db.session.get(Facility, fid) or abort(404)
    session["as_fid"] = f.id
    _log("open", "facility", f.id, f"admin opened {f.name}")
    db.session.commit()
    flash(f"You are now working inside {f.name} with owner rights. Use “Back to admin” to leave.", "info")
    return redirect("/dashboard")


@bp.route("/exit", methods=["GET", "POST"])
@login_required
def exit_facility():
    if not current_user.is_platform_admin:
        abort(403)
    fid = session.pop("as_fid", None)
    return redirect(url_for("admin.facility", fid=fid) if fid else url_for("admin.overview"))


# ------------------------------------------------------------------ users
@bp.route("/users")
@admin_only
def users():
    q = (request.args.get("q") or "").strip()
    kind = request.args.get("kind", "all")
    role = request.args.get("role", "")
    qry = db.session.query(User, Facility).outerjoin(Facility, User.facility_id == Facility.id)
    if q:
        qry = qry.filter(or_(User.name.ilike(f"%{q}%"), User.email.ilike(f"%{q}%"), Facility.name.ilike(f"%{q}%")))
    if kind == "real":
        qry = qry.filter(or_(Facility.is_demo.isnot(True), User.facility_id.is_(None)))
    elif kind == "demo":
        qry = qry.filter(Facility.is_demo.is_(True))
    elif kind == "admins":
        qry = qry.filter(User.is_platform_admin.is_(True))
    if role:
        qry = qry.filter(User.role == role)
    rows = qry.order_by(User.is_platform_admin.desc(), Facility.name, User.name).limit(1000).all()
    return render_template("admin_users.html", rows=rows, q=q, kind=kind, role=role, ROLES=ROLES)


@bp.route("/users/new", methods=["GET", "POST"])
@bp.route("/users/<int:uid>", methods=["GET", "POST"])
@admin_only
def user(uid=None):
    u = db.session.get(User, uid) if uid else None
    if uid and not u:
        abort(404)
    facs = Facility.query.order_by(Facility.is_demo, Facility.name).all()
    if request.method == "POST":
        f = request.form
        act = f.get("action", "save")
        if u and act == "password":
            pw = f.get("new_password") or secrets.token_urlsafe(8)
            if len(pw) < 8:
                flash("Passwords need at least 8 characters.", "danger")
                return redirect(url_for("admin.user", uid=u.id))
            u.set_password(pw)
            _log("password", "user", u.id, u.email)
            db.session.commit()
            flash(f"Password for {u.email} is now: {pw}", "success")
            return redirect(url_for("admin.user", uid=u.id))
        if u and act == "delete":
            if u.id == current_user.id:
                flash("You can't delete your own account.", "danger")
                return redirect(url_for("admin.user", uid=u.id))
            _log("delete", "user", u.id, u.email)
            db.session.delete(u)
            db.session.commit()
            flash("User deleted.", "success")
            return redirect(url_for("admin.users"))
        email = (f.get("email") or "").strip().lower()
        if not email or "@" not in email or not (f.get("name") or "").strip():
            flash("Name and a valid email are required.", "danger")
            return render_template("admin_user.html", u=u, facs=facs, ROLES=ROLES, form=f)
        other = User.query.filter_by(email=email).first()
        if other and (not u or other.id != u.id):
            flash("Another user already has that email.", "danger")
            return render_template("admin_user.html", u=u, facs=facs, ROLES=ROLES, form=f)
        new = u is None
        if new:
            u = User()
            db.session.add(u)
        u.name, u.email = f["name"].strip()[:120], email
        u.role = f.get("role") if f.get("role") in ROLES else "viewer"
        u.facility_id = int(f["facility_id"]) if (f.get("facility_id") or "").isdigit() else None
        u.active = bool(f.get("active"))
        is_admin = bool(f.get("is_platform_admin"))
        if u.id == current_user.id and not is_admin:
            flash("You can't remove your own admin rights.", "danger")
            is_admin = True
        u.is_platform_admin = is_admin
        if new:
            pw = f.get("password") or secrets.token_urlsafe(8)
            if len(pw) < 8:
                db.session.rollback()
                flash("Passwords need at least 8 characters.", "danger")
                return render_template("admin_user.html", u=None, facs=facs, ROLES=ROLES, form=f)
            u.set_password(pw)
        if not u.facility_id and not u.is_platform_admin:
            db.session.rollback()
            flash("Pick the user's facility (only platform admins can have none).", "danger")
            return render_template("admin_user.html", u=None if new else u, facs=facs, ROLES=ROLES, form=f)
        db.session.flush()
        _log("create" if new else "update", "user", u.id, u.email)
        db.session.commit()
        flash(f"User created. Sign-in: {u.email} / {pw}" if new else "User saved.", "success")
        return redirect(url_for("admin.user", uid=u.id))
    pre = request.args.get("facility_id", "")
    return render_template("admin_user.html", u=u, facs=facs, ROLES=ROLES, form={"facility_id": pre} if pre else {})


# ------------------------------------------------------------------ demo data
@bp.route("/demo")
@admin_only
def demo():
    rows = seed.demo_accounts()
    return render_template("admin_demo.html", exists=seed.demo_exists(), rows=rows, steps=[s[0] for s in seed.STEPS],
                           TYPES=TYPES, password=seed.DEMO_PASSWORD)


@bp.route("/demo/step/<int:i>", methods=["POST"])
@admin_only
def demo_step(i):
    if not 0 <= i < len(seed.STEPS):
        abort(404)
    label, fn = seed.STEPS[i]
    try:
        msg = fn()
    except Exception as e:  # report the failing step instead of a blank error
        db.session.rollback()
        return jsonify(ok=False, label=label, msg=str(e)[:300]), 500
    if i == len(seed.STEPS) - 1:
        _log("load", "demo", None, "demo data loaded")
        db.session.commit()
    return jsonify(ok=True, label=label, msg=msg, done=i == len(seed.STEPS) - 1)


@bp.route("/demo/remove", methods=["POST"])
@admin_only
def demo_remove():
    if request.form.get("confirm") != "REMOVE":
        flash("Type REMOVE to confirm.", "danger")
        return redirect(url_for("admin.demo"))
    n = seed.remove_demo()
    _log("remove", "demo", None, f"{n} demo facilities removed")
    db.session.commit()
    flash(f"Removed {n} demo facilities and all their records. Real facilities were not touched.", "success")
    return redirect(url_for("admin.demo"))


# ------------------------------------------------------------------ announcement
@bp.route("/announcement", methods=["GET", "POST"])
@admin_only
def announcement():
    row = db.session.get(AppSetting, "announcement")
    cur = {}
    if row and row.value:
        try:
            cur = json.loads(row.value)
        except ValueError:
            cur = {}
    if request.method == "POST":
        val = dict(text=(request.form.get("text") or "").strip()[:400], level=request.form.get("level", "info"),
                   on=bool(request.form.get("on")), link=(request.form.get("link") or "").strip()[:200])
        if val["link"] and not val["link"].startswith(("https://", "http://", "/")):
            flash("The link must start with https:// or /.", "danger")
            return redirect(url_for("admin.announcement"))
        if not row:
            row = AppSetting(key="announcement")
            db.session.add(row)
        row.value, row.updated_at = json.dumps(val), datetime.utcnow()
        _log("update", "announcement", None, val["text"][:100])
        db.session.commit()
        _ANN.update(at=0, val=None)
        flash("Announcement saved." + (" It now shows on every facility's pages." if val["on"] else " It is switched off."), "success")
        return redirect(url_for("admin.announcement"))
    return render_template("admin_announcement.html", cur=cur)


# ------------------------------------------------------------------ audit
@bp.route("/audit")
@admin_only
def audit_log():
    q = (request.args.get("q") or "").strip()
    qry = AuditLog.query
    if q:
        qry = qry.filter(or_(AuditLog.user_name.ilike(f"%{q}%"), AuditLog.entity.ilike(f"%{q}%"),
                             AuditLog.detail.ilike(f"%{q}%"), AuditLog.action.ilike(f"%{q}%")))
    rows = qry.order_by(AuditLog.id.desc()).limit(500).all()
    fnames = dict(db.session.query(Facility.id, Facility.name).all())
    return render_template("admin_audit.html", rows=rows, q=q, fnames=fnames)
