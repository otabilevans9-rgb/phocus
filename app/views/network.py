"""Referral network: directory, facility profiles, referrals, ambulances, network profile, register."""
from datetime import datetime

from flask import Blueprint, render_template, request, redirect, url_for, flash, abort
from flask_login import login_required, current_user
from sqlalchemy import or_

from .. import current_facility, require, audit, can_write, can_access, notify, is_pharmacy, effective_role, same_world
from ..models import (db, Facility, Referral, Ambulance, AmbulanceRequest, RegisterEntry, Patient, StockItem,
                      Prescription)
from ..network import (rank, RADII, SPECIALTIES, specialties_of, register_entries_for, register_badge,
                       ensure_sample_register, register_is_sample, unlisted_register, name_key, capability,
                       distance, SHARE_PARTS, snapshot, dumps, loads, import_patient, ref_code, parse_register,
                       import_register, stock_availability)
from ..standards import TYPES
from .crud import parse_patient, patient_options

bp = Blueprint("network", __name__)

REF_STATUSES = ["Sent", "Accepted", "Arrived", "Completed", "Declined", "Cancelled"]
URGENCY = ["Routine", "Urgent", "Emergency"]
AMB_KINDS = ["Basic life support", "Advanced life support", "Patient transport", "Neonatal transport"]
AMB_STATUSES = ["Available", "On call", "Out of service"]
AREQ_STATUSES = ["Requested", "Accepted", "Dispatched", "Completed", "Declined", "Cancelled"]


def _radius():
    try:
        r = int(request.args.get("radius") or 25)
    except ValueError:
        r = 25
    return r if r in RADII else 25


# ------------------------------------------------------------------ directory
@bp.route("/network")
@login_required
@require("network")
def directory():
    me = current_facility()
    ensure_sample_register()
    kind = request.args.get("kind", "facility")
    spec, q, urg = request.args.get("specialty", ""), request.args.get("q", "").strip(), request.args.get("urgency", "")
    radius = _radius()
    rows = rank(me, kind=kind, radius=radius, specialty=spec, q=q, urgency=urg)
    others = []
    if kind != "pharmacy" and not q:
        known = {name_key(n) for (n,) in db.session.query(Facility.name).filter(Facility.active.is_(True)).all()}
        others = unlisted_register(me, known)
    return render_template("net_directory.html", rows=rows, others=others, kind=kind, spec=spec, q=q, urg=urg,
                           radius=radius, RADII=RADII, SPECIALTIES=SPECIALTIES, URGENCY=URGENCY,
                           sample=register_is_sample(), located=me.lat is not None)


@bp.route("/facility/<int:fid>")
@login_required
@require("network")
def profile(fid):
    me = current_facility()
    f = Facility.query.filter_by(id=fid, active=True).first_or_404()
    if (not f.listed and f.id != me.id) or bool(f.is_demo) != bool(me.is_demo):
        abort(404)
    cap = capability([f.id])[f.id]
    entry = register_entries_for([f])[f.id]
    ambs = Ambulance.for_facility(f.id).filter_by(listed=True).order_by(Ambulance.status, Ambulance.call_sign).all()
    stock = []
    sq = request.args.get("drug", "").strip()
    if f.type_code in ("pharmacy", "otcms"):
        qy = StockItem.for_facility(f.id).filter_by(active=True, listed=True)
        if sq:
            qy = qy.filter(StockItem.name.ilike(f"%{sq}%"))
        from sqlalchemy.orm import selectinload
        items = qy.options(selectinload(StockItem.batches)).order_by(StockItem.name).limit(200).all()
        from datetime import date as _d
        stock = [(i, sum(b.qty for b in i.batches if b.qty > 0 and (not b.expiry or b.expiry >= _d.today())))
                 for i in items]
    return render_template("net_profile.html", f=f, cap=cap, entry=entry, badge=register_badge(entry),
                           specs=specialties_of(f), ambs=ambs, d=distance(me, f), stock=stock, sq=sq,
                           type_name=TYPES[f.type_code]["name"], me=me)


# ------------------------------------------------------------------ network profile (own facility)
@bp.route("/network/profile", methods=["GET", "POST"])
@login_required
@require("network")
def my_profile():
    fac = current_facility()
    ensure_sample_register()
    if request.method == "POST":
        if not can_write("users") and effective_role() not in ("owner", "admin"):
            abort(403)
        f = request.form
        if f.get("action") == "claim":
            eid = f.get("entry_id")
            fac.register_entry_id = int(eid) if eid and eid.isdigit() else None
            audit("update", "network_profile", fac.id, f"register entry {fac.register_entry_id}")
            db.session.commit()
            flash("Register entry linked." if fac.register_entry_id else "Register link removed.", "success")
            return redirect(url_for("network.my_profile"))
        try:
            lat = float(f.get("lat")) if f.get("lat") else None
            lng = float(f.get("lng")) if f.get("lng") else None
        except ValueError:
            lat = lng = None
            flash("Map location must be numbers (latitude, longitude).", "danger")
        if lat is not None and not (4.5 <= lat <= 11.5 and -3.5 <= lng <= 1.5):
            flash("That location is outside Ghana. Check the latitude and longitude.", "danger")
            return redirect(url_for("network.my_profile"))
        fac.lat, fac.lng = lat, lng
        fac.town = f.get("town") or None
        fac.listed = bool(f.get("listed"))
        fac.emergency_24h = bool(f.get("emergency_24h"))
        fac.specialties = ",".join(s for s in f.getlist("specialties") if s in SPECIALTIES)
        fac.about = (f.get("about") or "")[:500] or None
        audit("update", "network_profile", fac.id)
        db.session.commit()
        flash("Network profile saved.", "success")
        return redirect(url_for("network.my_profile"))
    entry = register_entries_for([fac])[fac.id]
    q = request.args.get("q", "").strip()
    cands = RegisterEntry.query.filter(RegisterEntry.region == fac.region)
    if q:
        cands = cands.filter(RegisterEntry.name.ilike(f"%{q}%"))
    else:
        cands = cands.filter(RegisterEntry.district == fac.district) if fac.district else cands
    cands = cands.order_by(RegisterEntry.name).limit(30).all()
    return render_template("net_my_profile.html", entry=entry, badge=register_badge(entry), cands=cands, q=q,
                           SPECIALTIES=SPECIALTIES, current_specs=specialties_of(fac),
                           own_specs=fac.specialty_list, sample=register_is_sample())


# ------------------------------------------------------------------ referrals
def _ref_for_me(rid):
    me = current_facility()
    r = Referral.query.filter_by(id=rid).first_or_404()
    if me.id not in (r.from_facility_id, r.to_facility_id):
        abort(404)
    return r


@bp.route("/referrals")
@login_required
@require("network")
def referrals():
    me = current_facility()
    box = request.args.get("box", "in")
    st = request.args.get("status", "")
    q = Referral.query.filter(Referral.to_facility_id == me.id if box == "in" else Referral.from_facility_id == me.id)
    if st:
        q = q.filter(Referral.status == st)
    rows = q.order_by(Referral.id.desc()).limit(300).all()
    counts = {
        "in_open": Referral.query.filter(Referral.to_facility_id == me.id, Referral.status.in_(["Sent", "Accepted"])).count(),
        "out_open": Referral.query.filter(Referral.from_facility_id == me.id,
                                          Referral.status.in_(["Sent", "Accepted", "Arrived"])).count()}
    return render_template("net_referrals.html", rows=rows, box=box, st=st, STATUSES=REF_STATUSES, counts=counts)


@bp.route("/referrals/new", methods=["GET", "POST"])
@login_required
@require("network", write=True)
def referral_new():
    me = current_facility()
    has_patients = can_access("patients")
    if request.method == "POST":
        f = request.form
        to_id = f.get("to_facility_id")
        to_fac = None
        if to_id and to_id.isdigit():
            to_fac = same_world(Facility.query.filter_by(id=int(to_id), active=True, listed=True), me).first()
            if not to_fac or to_fac.id == me.id:
                flash("Pick a receiving facility from the list.", "danger")
                return redirect(request.full_path)
        to_name = (f.get("to_name") or "").strip()
        if not to_fac and not to_name:
            flash("Choose a facility in the network, or type the name of the facility you are referring to.", "danger")
            return redirect(request.full_path)
        patient = None
        if has_patients and f.get("patient"):
            pid = parse_patient(f.get("patient"), me)
            if pid in (None, "invalid"):
                flash("Pick the patient from the list.", "danger")
                return redirect(request.full_path)
            patient = db.session.get(Patient, pid)
        pname = patient.full_name if patient else (f.get("patient_name") or "").strip()
        if not pname:
            flash("Enter the patient.", "danger")
            return redirect(request.full_path)
        parts = f.getlist("share")
        consent = bool(f.get("consent"))
        if to_fac and not consent:
            flash("Confirm that the patient agreed to share their records with the receiving facility.", "danger")
            return redirect(request.full_path)
        snap = snapshot(patient, parts) if patient else {"patient": {"name": pname, "phone": f.get("patient_phone")}}
        r = Referral(from_facility_id=me.id, to_facility_id=to_fac.id if to_fac else None,
                     to_name=None if to_fac else to_name, patient_id=patient.id if patient else None,
                     patient_name=pname, snapshot=dumps(snap if (consent or not to_fac) else {"patient": {"name": pname}}),
                     urgency=f.get("urgency") if f.get("urgency") in URGENCY else "Routine",
                     specialty=f.get("specialty") or None, reason=f.get("reason"), summary=f.get("summary"),
                     consent=consent, created_by=current_user.name,
                     status="Sent" if to_fac else "Completed")
        db.session.add(r)
        db.session.flush()
        r.code = ref_code("REF", r.id)
        if to_fac:
            notify(to_fac.id, "referral", f"{r.urgency} referral from {me.name}",
                   f"{pname}: {(r.reason or '')[:120]}", f"/referrals/{r.id}")
        audit("create", "referral", r.id, f"to {to_fac.name if to_fac else to_name}")
        db.session.commit()
        if to_fac:
            flash(f"Referral {r.code} sent to {to_fac.name}. You'll be notified when they respond.", "success")
            return redirect(url_for("network.referral_view", rid=r.id))
        flash(f"Referral {r.code} recorded. Print the letter for the patient to carry.", "success")
        return redirect(url_for("network.referral_letter", rid=r.id))
    # GET
    spec, urg = request.args.get("specialty", ""), request.args.get("urgency", "")
    ranked = rank(me, kind="facility", radius=_radius(), specialty=spec, urgency=urg, limit=40)
    pre_to = request.args.get("to", "")
    if pre_to.isdigit() and not any(str(x["f"].id) == pre_to for x in ranked):
        pf = same_world(Facility.query.filter_by(id=int(pre_to), listed=True, active=True), me).first()
        if pf and pf.id != me.id:
            ranked.insert(0, dict(f=pf, d=distance(me, pf), specs=specialties_of(pf), badge=register_badge(None),
                                  score=0, why=[], cap=capability([pf.id])[pf.id],
                                  type_name=TYPES[pf.type_code]["name"]))
    pre_patient = ""
    if request.args.get("patient_id", "").isdigit() and has_patients:
        p = Patient.for_facility(me.id).filter_by(id=int(request.args["patient_id"])).first()
        if p:
            pre_patient = f"{p.id} | {p.hospital_no or ''} - {p.first_name} {p.last_name}"
    pre_rx = None
    if request.args.get("rx", "").isdigit():
        pre_rx = Prescription.query.filter_by(id=int(request.args["rx"]), pharmacy_id=me.id).first()
    return render_template("net_referral_form.html", ranked=ranked, pre_to=pre_to, pre_name=request.args.get("to_name", ""),
                           pre_patient=pre_patient, patients=patient_options(me) if has_patients else [],
                           has_patients=has_patients, SHARE_PARTS=SHARE_PARTS, URGENCY=URGENCY,
                           SPECIALTIES=SPECIALTIES, spec=spec, urg=urg, pre_rx=pre_rx, radius=_radius(), RADII=RADII)


@bp.route("/referrals/<int:rid>", methods=["GET", "POST"])
@login_required
@require("network")
def referral_view(rid):
    me = current_facility()
    r = _ref_for_me(rid)
    incoming = r.to_facility_id == me.id
    if request.method == "POST":
        if not can_write("network"):
            abort(403)
        act, note = request.form.get("action"), (request.form.get("note") or "").strip()
        ok = False
        if incoming and act == "accept" and r.status == "Sent":
            r.status, r.response_note, ok = "Accepted", note or r.response_note, True
        elif incoming and act == "decline" and r.status in ("Sent", "Accepted"):
            if not note:
                flash("Give a reason so the sending facility can refer elsewhere.", "danger")
                return redirect(url_for("network.referral_view", rid=r.id))
            r.status, r.response_note, ok = "Declined", note, True
        elif incoming and act == "arrived" and r.status in ("Sent", "Accepted"):
            r.status, ok = "Arrived", True
            if can_access("patients") and r.consent:
                p = import_patient(me, loads(r.snapshot))
                if p:
                    r.received_patient_id = p.id
        elif incoming and act == "complete" and r.status in ("Accepted", "Arrived"):
            r.status, r.counter_note, ok = "Completed", note or r.counter_note, True
        elif not incoming and act == "cancel" and r.status in ("Sent", "Accepted"):
            r.status, r.response_note, ok = "Cancelled", note or r.response_note, True
        if not ok:
            flash("That action isn't available for this referral now.", "warning")
            return redirect(url_for("network.referral_view", rid=r.id))
        r.updated_at = datetime.utcnow()
        other = r.from_facility_id if incoming else r.to_facility_id
        notify(other, "referral", f"Referral {r.code} {r.status.lower()} by {me.name}",
               note[:200] if note else r.patient_name, f"/referrals/{r.id}")
        audit(act, "referral", r.id, note[:100])
        db.session.commit()
        flash(f"Referral marked {r.status.lower()}.", "success")
        return redirect(url_for("network.referral_view", rid=r.id))
    snap = loads(r.snapshot)
    areqs = AmbulanceRequest.query.filter_by(referral_id=r.id).order_by(AmbulanceRequest.id.desc()).all()
    return render_template("net_referral_view.html", r=r, incoming=incoming, snap=snap, areqs=areqs,
                           STATUSES=REF_STATUSES)


@bp.route("/referrals/<int:rid>/letter")
@login_required
@require("network")
def referral_letter(rid):
    r = _ref_for_me(rid)
    return render_template("net_referral_letter.html", r=r, snap=loads(r.snapshot))


# ------------------------------------------------------------------ ambulances
@bp.route("/ambulances")
@login_required
@require("network")
def ambulances():
    me = current_facility()
    radius = _radius() if request.args.get("radius") else 50
    if radius not in RADII:
        radius = 50
    fleet = Ambulance.for_facility(me.id).order_by(Ambulance.call_sign).all()
    others = (Ambulance.query.join(Facility, Ambulance.facility_id == Facility.id)
              .filter(Ambulance.facility_id != me.id, Ambulance.listed.is_(True), Facility.active.is_(True),
                      Facility.listed.is_(True), Facility.is_demo.is_(True) if me.is_demo else Facility.is_demo.isnot(True)).all())
    near = []
    from ..network import coverage
    in_cov = {f.id: (d, basis) for f, d, basis in coverage(me, list({a.facility for a in others}), radius)}
    for a in others:
        if a.facility_id in in_cov:
            d, basis = in_cov[a.facility_id]
            near.append((a, d, basis))
    near.sort(key=lambda x: (x[0].status != "Available", x[1] if x[1] is not None else 999))
    incoming = AmbulanceRequest.query.filter_by(owner_facility_id=me.id).order_by(AmbulanceRequest.id.desc()).limit(50).all()
    outgoing = AmbulanceRequest.query.filter_by(from_facility_id=me.id).order_by(AmbulanceRequest.id.desc()).limit(50).all()
    return render_template("net_ambulances.html", fleet=fleet, near=near, incoming=incoming, outgoing=outgoing,
                           radius=radius, RADII=RADII, AMB_STATUSES=AMB_STATUSES, located=me.lat is not None)


@bp.route("/ambulances/new", methods=["GET", "POST"])
@bp.route("/ambulances/<int:aid>/edit", methods=["GET", "POST"])
@login_required
@require("network", write=True)
def ambulance_form(aid=None):
    me = current_facility()
    a = Ambulance.for_facility(me.id).filter_by(id=aid).first_or_404() if aid else None
    if request.method == "POST":
        f = request.form
        if f.get("action") == "delete" and a:
            if AmbulanceRequest.query.filter_by(ambulance_id=a.id).filter(
                    AmbulanceRequest.status.in_(["Requested", "Accepted", "Dispatched"])).first():
                flash("This ambulance has an open request. Close it first.", "danger")
                return redirect(url_for("network.ambulance_form", aid=a.id))
            a.listed, a.status = False, "Out of service"
            a.call_sign = a.call_sign + " (removed)" if "(removed)" not in a.call_sign else a.call_sign
            db.session.commit()
            flash("Ambulance removed from the network.", "success")
            return redirect(url_for("network.ambulances"))
        if not (f.get("call_sign") or "").strip():
            flash("Give the ambulance a call sign or name.", "danger")
            return redirect(request.full_path)
        if not a:
            a = Ambulance(facility_id=me.id)
            db.session.add(a)
        a.call_sign, a.reg_no = f.get("call_sign").strip()[:40], f.get("reg_no")
        a.kind = f.get("kind") if f.get("kind") in AMB_KINDS else AMB_KINDS[0]
        a.status = f.get("status") if f.get("status") in AMB_STATUSES else "Available"
        a.phone, a.crew, a.equipment = f.get("phone"), f.get("crew"), f.get("equipment")
        a.listed, a.updated_at = bool(f.get("listed")), datetime.utcnow()
        audit("save", "ambulance", None, a.call_sign)
        db.session.commit()
        flash("Ambulance saved.", "success")
        return redirect(url_for("network.ambulances"))
    return render_template("net_ambulance_form.html", a=a, AMB_KINDS=AMB_KINDS, AMB_STATUSES=AMB_STATUSES)


@bp.route("/ambulances/<int:aid>/status", methods=["POST"])
@login_required
@require("network", write=True)
def ambulance_status(aid):
    me = current_facility()
    a = Ambulance.for_facility(me.id).filter_by(id=aid).first_or_404()
    st = request.form.get("status")
    if st in AMB_STATUSES:
        a.status, a.updated_at = st, datetime.utcnow()
        db.session.commit()
        flash(f"{a.call_sign} is now {st.lower()}.", "success")
    return redirect(url_for("network.ambulances"))


@bp.route("/ambulances/<int:aid>/request", methods=["GET", "POST"])
@login_required
@require("network", write=True)
def ambulance_request(aid):
    me = current_facility()
    a = Ambulance.query.filter_by(id=aid, listed=True).first_or_404()
    if bool(a.facility.is_demo) != bool(me.is_demo):
        abort(404)
    if a.facility_id == me.id:
        flash("That's your own ambulance; change its status from your fleet list.", "info")
        return redirect(url_for("network.ambulances"))
    ref = None
    if request.values.get("referral", "").isdigit():
        ref = Referral.query.filter_by(id=int(request.values["referral"]), from_facility_id=me.id).first()
    if request.method == "POST":
        f = request.form
        if a.status != "Available":
            flash(f"{a.call_sign} is no longer available. Pick another or call 112.", "danger")
            return redirect(url_for("network.ambulances"))
        if not (f.get("pickup") or "").strip() or not (f.get("contact_phone") or "").strip():
            flash("Pick-up location and a contact phone are required.", "danger")
            return redirect(request.full_path)
        r = AmbulanceRequest(ambulance_id=a.id, owner_facility_id=a.facility_id, from_facility_id=me.id,
                             referral_id=ref.id if ref else None, patient_name=f.get("patient_name"),
                             condition=f.get("condition"), pickup=f.get("pickup"), destination=f.get("destination"),
                             urgency=f.get("urgency") if f.get("urgency") in URGENCY else "Urgent",
                             contact_phone=f.get("contact_phone"), created_by=current_user.name)
        db.session.add(r)
        db.session.flush()
        notify(a.facility_id, "ambulance", f"{r.urgency} ambulance request from {me.name}",
               f"{a.call_sign}: pick up at {r.pickup}. Call {r.contact_phone}", "/ambulances")
        audit("create", "ambulance_request", r.id, a.call_sign)
        db.session.commit()
        flash(f"Request sent to {a.facility.name}. Call them on {a.phone or a.facility.phone or 'their number'} "
              f"to confirm.", "success")
        return redirect(url_for("network.ambulances"))
    return render_template("net_ambulance_request.html", a=a, ref=ref, URGENCY=URGENCY, d=distance(me, a.facility))


@bp.route("/ambulance-requests/<int:rid>", methods=["POST"])
@login_required
@require("network", write=True)
def ambulance_request_action(rid):
    me = current_facility()
    r = AmbulanceRequest.query.filter_by(id=rid).first_or_404()
    act, note = request.form.get("action"), (request.form.get("note") or "")[:300]
    owner = r.owner_facility_id == me.id
    if me.id not in (r.owner_facility_id, r.from_facility_id):
        abort(404)
    flow = {("accept", True): (["Requested"], "Accepted"), ("dispatch", True): (["Requested", "Accepted"], "Dispatched"),
            ("complete", True): (["Accepted", "Dispatched"], "Completed"), ("decline", True): (["Requested"], "Declined"),
            ("cancel", False): (["Requested", "Accepted"], "Cancelled")}
    rule = flow.get((act, owner))
    if not rule or r.status not in rule[0]:
        flash("That action isn't available now.", "warning")
        return redirect(url_for("network.ambulances"))
    r.status, r.response_note, r.updated_at = rule[1], note or r.response_note, datetime.utcnow()
    amb = r.ambulance
    if amb and r.status in ("Accepted", "Dispatched"):
        amb.status = "On call"
    elif amb and r.status in ("Completed",):
        amb.status = "Available"
    notify(r.from_facility_id if owner else r.owner_facility_id, "ambulance",
           f"Ambulance request {r.status.lower()} by {me.name}", note or (amb.call_sign if amb else ""), "/ambulances")
    db.session.commit()
    flash(f"Request {r.status.lower()}.", "success")
    return redirect(url_for("network.ambulances"))


# ------------------------------------------------------------------ public register (platform admin)
@bp.route("/platform/register", methods=["GET", "POST"])
@login_required
def register_admin():
    if not current_user.is_platform_admin:
        abort(403)
    ensure_sample_register()
    if request.method == "POST":
        text = ""
        up = request.files.get("file")
        if up and up.filename:
            raw = up.read()
            if up.filename.lower().endswith(".pdf"):
                try:
                    from pypdf import PdfReader
                    import io
                    text = "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(raw)).pages)
                except Exception:
                    flash("Couldn't read that PDF here. Copy the table text and paste it below, or save it as CSV.",
                          "danger")
                    return redirect(url_for("network.register_admin"))
            else:
                text = raw.decode("utf-8-sig", errors="ignore")
        text = text or request.form.get("text", "")
        rows = parse_register(text)
        if not rows:
            flash("No facility rows found. Use a CSV with a header (Name, Type, Region, District, Town, Ownership, "
                  "Date, Expiry) or paste lines from the published list.", "danger")
            return redirect(url_for("network.register_admin"))
        if request.form.get("preview"):
            return render_template("net_register_admin.html", preview=rows[:50], total=len(rows), text=text,
                                   count=RegisterEntry.query.count(), sample=register_is_sample())
        n = import_register(rows, replace=True)
        flash(f"Imported {n} facilities. The sample register has been replaced.", "success")
        return redirect(url_for("network.register_admin"))
    q = request.args.get("q", "").strip()
    rows = RegisterEntry.query
    if q:
        rows = rows.filter(or_(RegisterEntry.name.ilike(f"%{q}%"), RegisterEntry.district.ilike(f"%{q}%")))
    rows = rows.order_by(RegisterEntry.region, RegisterEntry.name).limit(200).all()
    return render_template("net_register_admin.html", rows=rows, q=q, count=RegisterEntry.query.count(),
                           sample=register_is_sample(), preview=None)
