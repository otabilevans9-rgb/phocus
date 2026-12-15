from datetime import date, timedelta
from flask import Blueprint, render_template, request, redirect, url_for, flash, abort
from flask_login import login_required, current_user
from sqlalchemy import func

from .. import current_facility, require, audit, can_access, facility_modules
from ..models import (db, User, Facility, AuditLog, ChecklistResponse, Visit, Admission, Invoice, Payment,
                      Patient, Staff)
from ..compliance import evaluate, alerts
from ..licensing_rules import TYPES, types_by_group
from ..registers import ROLES
from .auth import OWNERSHIP, GEO, GEO_OTHER, read_region_district

bp = Blueprint("main", __name__)


@bp.route("/dashboard")
@login_required
@require("dashboard")
def dashboard():
    fac = current_facility()
    td = date.today()
    ev = evaluate(fac) if can_access("compliance") else None
    stats = []
    if can_access("patients"):
        stats.append(("Patients registered", Patient.for_facility(fac.id).count(), "/r/patients"))
    if can_access("visits"):
        stats.append(("OPD visits today", Visit.for_facility(fac.id).filter_by(visit_date=td).count(), "/r/visits"))
        stats.append(("OPD visits (30 days)",
                      Visit.for_facility(fac.id).filter(Visit.visit_date >= td - timedelta(days=30)).count(),
                      "/r/visits"))
    if can_access("inpatient"):
        stats.append(("Currently admitted",
                      Admission.for_facility(fac.id).filter(Admission.discharged_on.is_(None)).count(), "/bedboard"))
    if can_access("billing"):
        rev = (db.session.query(func.coalesce(func.sum(Payment.amount), 0))
               .join(Invoice).filter(Invoice.facility_id == fac.id, Payment.paid_on >= td.replace(day=1)).scalar())
        owing = (db.session.query(func.coalesce(func.sum(Invoice.total - Invoice.paid), 0))
                 .filter(Invoice.facility_id == fac.id, Invoice.status.in_(["Unpaid", "Part-paid"])).scalar())
        stats.append(("Collected this month (GHS)", f"{rev:,.2f}", "/billing"))
        stats.append(("Outstanding (GHS)", f"{owing:,.2f}", "/billing?status=Unpaid"))
    if can_access("staff"):
        stats.append(("Active staff", Staff.for_facility(fac.id).filter_by(active=True).count(), "/r/staff"))
    recent = []
    if can_access("visits"):
        recent = Visit.for_facility(fac.id).order_by(Visit.id.desc()).limit(8).all()
    return render_template("dashboard.html", ev=ev, stats=stats, alerts=alerts(fac), recent=recent)


@bp.route("/compliance", methods=["GET", "POST"])
@login_required
@require("compliance")
def compliance():
    fac = current_facility()
    if request.method == "POST":
        n = 0
        for key, val in request.form.items():
            if not key.startswith("st::"):
                continue
            item_key = key[4:]
            note = request.form.get("note::" + item_key, "").strip()
            r = ChecklistResponse.for_facility(fac.id).filter_by(item_key=item_key).first()
            if not val:
                continue
            if not r:
                r = ChecklistResponse(facility_id=fac.id, item_key=item_key)
                db.session.add(r)
            if r.status != val or (r.note or "") != note:
                r.status, r.note = val, note
                r.checked_on, r.checked_by = date.today(), current_user.name
                n += 1
        audit("update", "checklist", None, f"{n} items")
        db.session.commit()
        flash(f"Checklist saved ({n} change{'s' if n != 1 else ''}).", "success")
        nxt = request.form.get("next") or ""
        if nxt.startswith("/") and not nxt.startswith("//"):
            return redirect(nxt + "#" + request.form.get("section", ""))
        return redirect(url_for("main.compliance") + "#" + request.form.get("section", ""))
    ev = evaluate(fac)
    responses = {r.item_key: r for r in ChecklistResponse.for_facility(fac.id).all()}
    return render_template("compliance.html", ev=ev, responses=responses,
                           printing=request.args.get("print") == "1")


@bp.route("/settings", methods=["GET", "POST"])
@login_required
@require("users")
def settings():
    fac = current_facility()
    if request.method == "POST":
        old_type = fac.type_code
        errors = []
        region, district = read_region_district(request.form, errors, required=False)
        if errors:
            for e in errors:
                flash(e, "danger")
            return redirect(url_for("main.settings"))
        fac.region, fac.district = region, district
        for f in ["name", "ownership", "address", "gps", "phone", "email",
                  "licence_reg_no", "invoice_prefix", "patient_prefix"]:
            setattr(fac, f, request.form.get(f, "").strip() or None)
        if not fac.name:
            fac.name = "Unnamed facility"
        tc = request.form.get("type_code")
        if tc in TYPES:
            fac.type_code = tc
        fac.nhis_provider = bool(request.form.get("nhis_provider"))
        fac.has_xray = bool(request.form.get("has_xray"))
        fac.invoice_prefix = fac.invoice_prefix or "INV"
        fac.patient_prefix = fac.patient_prefix or "PT"
        audit("update", "facility", fac.id, f"type {old_type}->{fac.type_code}" if old_type != fac.type_code else "")
        db.session.commit()
        flash("Facility settings saved.", "success")
        return redirect(url_for("main.settings"))
    return render_template("settings.html", groups=types_by_group(), ownership=OWNERSHIP, geo=GEO,
                           geo_other=GEO_OTHER)


@bp.route("/users", methods=["GET", "POST"])
@login_required
@require("users")
def users():
    fac = current_facility()
    if request.method == "POST":
        action = request.form.get("action")
        if action == "add":
            email = request.form.get("email", "").strip().lower()
            pw = request.form.get("password", "")
            role = request.form.get("role")
            if role not in ROLES or not email or len(pw) < 8:
                flash("Enter a name, email, role and a password of at least 8 characters.", "danger")
            elif User.query.filter_by(email=email).first():
                flash("That email is already in use.", "danger")
            else:
                u = User(facility_id=fac.id, name=request.form.get("name") or email, email=email, role=role)
                u.set_password(pw)
                db.session.add(u)
                audit("create", "user", None, email)
                db.session.commit()
                flash(f"User {email} added. Share the password with them securely.", "success")
        else:
            u = User.query.filter_by(id=request.form.get("user_id", type=int), facility_id=fac.id).first_or_404()
            if u.id == current_user.id and action in ("disable", "role"):
                flash("You can't change your own access.", "danger")
            elif action == "disable":
                u.active = not u.active
                audit("update", "user", u.id, "active=" + str(u.active))
                db.session.commit()
            elif action == "role" and request.form.get("role") in ROLES:
                u.role = request.form["role"]
                audit("update", "user", u.id, "role=" + u.role)
                db.session.commit()
            elif action == "reset":
                pw = request.form.get("password", "")
                if len(pw) < 8:
                    flash("New password must be at least 8 characters.", "danger")
                else:
                    u.set_password(pw)
                    audit("update", "user", u.id, "password reset")
                    db.session.commit()
                    flash(f"Password reset for {u.email}.", "success")
        return redirect(url_for("main.users"))
    return render_template("users.html", users=User.query.filter_by(facility_id=fac.id).order_by(User.name).all())


@bp.route("/audit")
@login_required
@require("users")
def audit_log():
    fac = current_facility()
    rows = AuditLog.query.filter_by(facility_id=fac.id).order_by(AuditLog.id.desc()).limit(500).all()
    return render_template("audit.html", rows=rows)


@bp.route("/platform")
@login_required
def platform():
    """Cross-facility view for the platform operator (e.g. a regulator or network)."""
    if not current_user.is_platform_admin:
        abort(403)
    rows = []
    for f in Facility.query.order_by(Facility.name).all():
        ev = evaluate(f)
        rows.append((f, ev["score"], ev["counts"]))
    return render_template("platform.html", rows=rows, TYPES=TYPES)
