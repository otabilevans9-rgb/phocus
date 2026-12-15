import json
from datetime import date, datetime, timedelta
from flask import Blueprint, render_template, request, redirect, url_for, flash, abort, jsonify
from flask_login import login_required, current_user
from sqlalchemy import func, or_
from sqlalchemy.orm import joinedload

from .. import current_facility, require, audit, can_access, facility_modules, is_pharmacy, build_nav, quick_actions
from ..models import (db, User, Facility, AuditLog, ChecklistResponse, Visit, Admission, Invoice, Payment,
                      Patient, Staff, Ward, Referral, Prescription, Notification, StockItem, StockMove)
from ..compliance import evaluate, alerts
from ..standards import TYPES, types_by_group
from ..registers import ROLES
from .auth import OWNERSHIP, GEO, GEO_OTHER, read_region_district

bp = Blueprint("main", __name__)


def _days(n):
    td = date.today()
    return [td - timedelta(days=i) for i in range(n - 1, -1, -1)]


def _series(rows, days):
    m = {r[0]: r[1] for r in rows}
    return [float(m.get(d, 0) or 0) for d in days]


def _chart(**kw):
    return json.dumps(kw, default=str)


@bp.route("/dashboard")
@login_required
@require("dashboard")
def dashboard():
    fac = current_facility()
    if is_pharmacy(fac):
        return pharmacy_dashboard(fac)
    td = date.today()
    d14, d30 = _days(14), _days(30)
    ev = evaluate(fac) if can_access("compliance") else None
    kpis, charts = [], {}
    if can_access("visits"):
        vrows = (db.session.query(Visit.visit_date, func.count(Visit.id))
                 .filter(Visit.facility_id == fac.id, Visit.visit_date >= d30[0]).group_by(Visit.visit_date).all())
        v30 = _series(vrows, d30)
        kpis.append(dict(l="OPD today", v=int(v30[-1]), d=f"{int(sum(v30[-7:]))} this week", href="/r/visits",
                         ic="stetho", spark=_chart(type="line", spark=True, labels=[x.strftime("%d %b") for x in d14],
                                                   datasets=[dict(label="Visits", data=v30[-14:])])))
        prow = (db.session.query(Patient.created_at).filter(Patient.facility_id == fac.id,
                                                             Patient.created_at >= datetime.combine(d30[0], datetime.min.time())).all())
        newp = {}
        for (c,) in prow:
            newp[c.date()] = newp.get(c.date(), 0) + 1
        charts["attendance"] = _chart(type="line", labels=[x.strftime("%d %b") for x in d30],
                                      datasets=[dict(label="Consultations", data=v30),
                                                dict(label="New patients", data=[newp.get(x, 0) for x in d30],
                                                     color="#6366f1", fill=False)])
        drows = (db.session.query(Visit.diagnosis_category, func.count(Visit.id))
                 .filter(Visit.facility_id == fac.id, Visit.visit_date >= d30[0], Visit.diagnosis_category.isnot(None))
                 .group_by(Visit.diagnosis_category).order_by(func.count(Visit.id).desc()).limit(7).all())
        if drows:
            charts["diagnoses"] = _chart(type="bar", horizontal=True, labels=[r[0] for r in drows],
                                         datasets=[dict(label="Cases (30 days)", data=[r[1] for r in drows])],
                                         links=[f"/r/visits?q={r[0]}" for r in drows])
        prows = (db.session.query(Visit.payer, func.count(Visit.id))
                 .filter(Visit.facility_id == fac.id, Visit.visit_date >= d30[0]).group_by(Visit.payer).all())
        if prows:
            charts["payers"] = _chart(type="doughnut", labels=[r[0] or "Unknown" for r in prows],
                                      datasets=[dict(label="Visits", data=[r[1] for r in prows])])
    if can_access("patients"):
        kpis.append(dict(l="Patients registered", v=f"{Patient.for_facility(fac.id).count():,}", href="/r/patients",
                         ic="users", d="all time"))
    if can_access("inpatient"):
        wards = Ward.for_facility(fac.id).all()
        occ = dict(db.session.query(Admission.ward_id, func.count(Admission.id))
                   .filter(Admission.facility_id == fac.id, Admission.discharged_on.is_(None))
                   .group_by(Admission.ward_id).all())
        beds = sum(w.beds or 0 for w in wards)
        inn = sum(occ.values())
        kpis.append(dict(l="Admitted now", v=inn, d=f"{max(beds - inn, 0)} of {beds} beds free" if beds else "no wards set up",
                         href="/bedboard", ic="bed"))
        if wards:
            charts["beds"] = _chart(type="bar", stacked=True, labels=[w.name for w in wards],
                                    datasets=[dict(label="Occupied", data=[occ.get(w.id, 0) for w in wards], color="#0d9488"),
                                              dict(label="Free", data=[max((w.beds or 0) - occ.get(w.id, 0), 0) for w in wards],
                                                   color="#cbd5e1")], links=["/bedboard"] * len(wards))
    if can_access("billing"):
        start = (td.replace(day=1) - timedelta(days=150)).replace(day=1)
        pays = (db.session.query(Payment.paid_on, func.sum(Payment.amount)).join(Invoice)
                .filter(Invoice.facility_id == fac.id, Payment.paid_on >= start).group_by(Payment.paid_on).all())
        months, cur = [], start
        while cur <= td:
            months.append(cur)
            cur = (cur.replace(day=28) + timedelta(days=4)).replace(day=1)
        bym = {m: 0.0 for m in months}
        for d, a in pays:
            k = d.replace(day=1)
            if k in bym:
                bym[k] += float(a or 0)
        daily = _series(pays, d14)
        owing = (db.session.query(func.coalesce(func.sum(Invoice.total - Invoice.paid), 0))
                 .filter(Invoice.facility_id == fac.id, Invoice.status.in_(["Unpaid", "Part-paid"])).scalar())
        kpis.append(dict(l="Collected this month", v=f"GHS {bym[months[-1]]:,.0f}", d=f"GHS {owing:,.0f} outstanding",
                         href="/billing", ic="wallet",
                         spark=_chart(type="bar", spark=True, labels=[x.strftime("%d %b") for x in d14],
                                      datasets=[dict(label="Collected", data=daily, color="#6366f1")], money=True)))
        charts["revenue"] = _chart(type="bar", money=True, labels=[m.strftime("%b %Y") for m in months],
                                   datasets=[dict(label="Collected", data=[round(bym[m], 2) for m in months])],
                                   links=[f"/billing?from={m}" for m in months])
    if can_access("network"):
        rin = Referral.query.filter(Referral.to_facility_id == fac.id, Referral.status.in_(["Sent", "Accepted"])).count()
        rout = Referral.query.filter(Referral.from_facility_id == fac.id,
                                     Referral.status.in_(["Sent", "Accepted", "Arrived"])).count()
        kpis.append(dict(l="Referrals open", v=rin + rout, d=f"{rin} incoming · {rout} outgoing", href="/referrals",
                         ic="share"))
    if ev:
        kpis.append(dict(l="Standards readiness", v=f"{ev['score']}%", d=f"{ev['counts']['fail']} gaps to close",
                         href="/compliance", ic="shield"))
    recent = []
    if can_access("visits"):
        recent = (Visit.for_facility(fac.id).options(joinedload(Visit.patient)).order_by(Visit.id.desc()).limit(7).all())
    activity = []
    if can_access("network"):
        for r in (Referral.query.filter((Referral.to_facility_id == fac.id) | (Referral.from_facility_id == fac.id))
                  .options(joinedload(Referral.from_facility), joinedload(Referral.to_facility)).order_by(Referral.updated_at.desc()).limit(5).all()):
            inc = r.to_facility_id == fac.id
            activity.append(dict(t=f"{'From' if inc else 'To'} {(r.from_facility.name if inc else (r.to_facility.name if r.to_facility else r.to_name))}",
                                 m=f"{r.patient_name} · {r.urgency}", st=r.status, href=f"/referrals/{r.id}",
                                 ic="inbox" if inc else "send", when=r.updated_at))
    if can_access("rx"):
        for x in Prescription.query.filter_by(from_facility_id=fac.id).options(joinedload(Prescription.pharmacy)).order_by(Prescription.updated_at.desc()).limit(4):
            activity.append(dict(t=f"Rx to {x.pharmacy.name}", m=x.patient_name, st=x.status, href=f"/rx/{x.id}",
                                 ic="pill", when=x.updated_at))
    activity.sort(key=lambda a: a["when"] or datetime.min, reverse=True)
    return render_template("dashboard.html", ev=ev, kpis=kpis, charts=charts, alerts=alerts(fac), recent=recent,
                           activity=activity[:7])


def pharmacy_dashboard(fac):
    td = date.today()
    d14 = _days(14)
    counts = dict(db.session.query(Prescription.status, func.count(Prescription.id))
                  .filter(Prescription.pharmacy_id == fac.id).group_by(Prescription.status).all())
    disp_today = Prescription.query.filter(Prescription.pharmacy_id == fac.id, Prescription.status == "Dispensed",
                                           Prescription.updated_at >= datetime.combine(td, datetime.min.time())).count()
    orows = (db.session.query(func.date(Prescription.created_at), func.count(Prescription.id))
             .filter(Prescription.pharmacy_id == fac.id,
                     Prescription.created_at >= datetime.combine(d14[0], datetime.min.time()))
             .group_by(func.date(Prescription.created_at)).all())
    om = {}
    for d, n in orows:
        om[d if isinstance(d, date) else date.fromisoformat(str(d))] = n
    pays = (db.session.query(Payment.paid_on, func.sum(Payment.amount)).join(Invoice)
            .filter(Invoice.facility_id == fac.id, Payment.paid_on >= d14[0]).group_by(Payment.paid_on).all())
    sales = _series(pays, d14)
    billed = (db.session.query(Invoice.invoice_date, func.sum(Invoice.total))
              .filter(Invoice.facility_id == fac.id, Invoice.invoice_date >= d14[0], Invoice.status != "Cancelled")
              .group_by(Invoice.invoice_date).all())
    top = (db.session.query(StockItem.name, func.sum(-StockMove.qty))
           .join(StockMove, StockMove.item_id == StockItem.id)
           .filter(StockItem.facility_id == fac.id, StockMove.qty < 0,
                   StockMove.moved_at >= datetime.combine(td - timedelta(days=30), datetime.min.time()))
           .group_by(StockItem.name).order_by(func.sum(-StockMove.qty).desc()).limit(8).all())
    from sqlalchemy.orm import selectinload
    items = StockItem.for_facility(fac.id).filter_by(active=True).options(selectinload(StockItem.batches)).all()
    low = [i for i in items if i.on_hand <= (i.reorder_level or 0)]
    expiring = sum(1 for i in items for b in i.batches if b.qty > 0 and b.expiry and b.expiry <= td + timedelta(days=90))
    kpis = [dict(l="New orders", v=counts.get("Sent", 0), d="waiting to be accepted", href="/pharmacy/orders?status=Sent", ic="inbox",
                 spark=_chart(type="bar", spark=True, labels=[x.strftime("%d %b") for x in d14],
                              datasets=[dict(label="Orders", data=[om.get(x, 0) for x in d14])])),
            dict(l="Preparing", v=counts.get("Accepted", 0), d=f"{counts.get('Ready', 0)} ready for pick-up",
                 href="/pharmacy/orders", ic="clock"),
            dict(l="Dispensed today", v=disp_today, d=f"{counts.get('Dispensed', 0)} all time", href="/pharmacy/orders?status=Dispensed", ic="check"),
            dict(l="Sales today", v=f"GHS {sales[-1]:,.0f}", d=f"GHS {sum(sales[-7:]):,.0f} this week", href="/billing", ic="wallet",
                 spark=_chart(type="line", spark=True, labels=[x.strftime("%d %b") for x in d14],
                              datasets=[dict(label="Sales", data=sales, color="#6366f1")], money=True)),
            dict(l="Low stock", v=len(low), d=f"{expiring} batch{'es' if expiring != 1 else ''} expiring in 90 days",
                 href="/stock/report", ic="box")]
    charts = dict(
        orders=_chart(type="bar", labels=[x.strftime("%d %b") for x in d14],
                      datasets=[dict(label="E-prescriptions received", data=[om.get(x, 0) for x in d14])]),
        sales=_chart(type="line", money=True, labels=[x.strftime("%d %b") for x in d14],
                     datasets=[dict(label="Collected", data=sales), dict(label="Billed", data=_series(billed, d14),
                                                                         color="#6366f1", fill=False)]),
        top=_chart(type="bar", horizontal=True, labels=[t[0] for t in top],
                   datasets=[dict(label="Units dispensed (30 days)", data=[int(t[1] or 0) for t in top])]) if top else None,
        status=_chart(type="doughnut", labels=list(counts.keys()), datasets=[dict(label="Orders", data=list(counts.values()))])
        if counts else None)
    queue = (Prescription.query.filter(Prescription.pharmacy_id == fac.id,
                                       Prescription.status.in_(["Sent", "Accepted", "Ready"]))
             .order_by(Prescription.id.desc()).limit(8).all())
    refs = Referral.query.filter_by(from_facility_id=fac.id).order_by(Referral.id.desc()).limit(5).all()
    return render_template("dashboard_pharmacy.html", kpis=kpis, charts=charts, queue=queue, low=low[:8],
                           alerts=alerts(fac), refs=refs)


# ------------------------------------------------------------------ command palette search
@bp.route("/search")
@login_required
def search():
    fac = current_facility()
    q = (request.args.get("q") or "").strip()
    ql = q.lower()
    out = []
    if fac and q and can_access("patients"):
        like = f"%{q}%"
        ps = (Patient.for_facility(fac.id).filter(or_(Patient.first_name.ilike(like), Patient.last_name.ilike(like),
                                                      Patient.hospital_no.ilike(like), Patient.phone.ilike(like),
                                                      Patient.nhis_no.ilike(like)))
              .order_by(Patient.id.desc()).limit(8).all())
        out.append(dict(title="Patients", items=[dict(label=p.full_name, sub=f"{p.hospital_no or ''} · {p.sex or ''} "
                                                                        f"{('· ' + str(p.age) + 'y') if p.age is not None else ''}",
                                                      href=f"/patients/{p.id}") for p in ps]))
    if fac and q and can_access("network"):
        fs = (Facility.query.filter(Facility.listed.is_(True), Facility.active.is_(True), Facility.id != fac.id,
                                    Facility.name.ilike(f"%{q}%")).limit(5).all())
        out.append(dict(title="Network", items=[dict(label=f.name, sub=TYPES[f.type_code]["name"], href=f"/facility/{f.id}")
                                                for f in fs]))
    nav, _, _ = build_nav()
    from .. import HUBS
    pages = []
    for key, label, ic, tabs, extra in HUBS:
        if not any(k == key for k, *_ in nav):
            continue
        for mod, lab, href in tabs:
            if can_access(mod) and (not ql or ql in lab.lower() or ql in label.lower()):
                pages.append(dict(label=lab if lab != label else label, sub=label, href=href))
    out.append(dict(title="Go to", items=pages[:8] if q else pages[:6]))
    acts = [dict(label=lab, sub="Action", href=href) for lab, href, ic in quick_actions() if not ql or ql in lab.lower()]
    out.append(dict(title="Actions", items=acts[:6]))
    return jsonify(out)


# ------------------------------------------------------------------ notifications
@bp.route("/notifications/count")
@login_required
def notif_count():
    fac = current_facility()
    n = Notification.query.filter_by(facility_id=fac.id, read=False).count() if fac else 0
    return jsonify(n=n)


@bp.route("/notifications/panel")
@login_required
def notif_panel():
    fac = current_facility()
    rows = (Notification.query.filter_by(facility_id=fac.id).order_by(Notification.id.desc()).limit(15).all()
            if fac else [])
    html = render_template("_notifications.html", rows=rows)
    if fac:
        Notification.query.filter_by(facility_id=fac.id, read=False).update({"read": True})
        db.session.commit()
    return html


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
    """Cross-facility view for the platform operator (e.g. a group of facilities)."""
    if not current_user.is_platform_admin:
        abort(403)
    rows = []
    for f in Facility.query.order_by(Facility.name).all():
        ev = evaluate(f)
        rows.append((f, ev["score"], ev["counts"]))
    return render_template("platform.html", rows=rows, TYPES=TYPES)
