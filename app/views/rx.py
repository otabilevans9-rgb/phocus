"""E-prescriptions (facility side) and the pharmacy order queue."""
from datetime import datetime, date

from flask import Blueprint, render_template, request, redirect, url_for, flash, abort
from flask_login import login_required, current_user

from .. import current_facility, require, audit, can_write, can_access, notify, same_world
from ..models import (db, Facility, Prescription, PrescriptionItem, Patient, StockItem, Invoice, InvoiceLine)
from ..network import (rank, RADII, stock_availability, snapshot, dumps, loads, import_patient, ref_code, match_item,
                       SHARE_PARTS)
from .crud import parse_patient, patient_options
from .billing import deduct_stock, recalc, next_number

bp = Blueprint("rx", __name__)

RX_STATUSES = ["Sent", "Accepted", "Ready", "Dispensed", "Declined", "Cancelled"]
FREQS = ["Once daily", "Twice daily (bd)", "Three times daily (tds)", "Four times daily (qds)", "At night (nocte)",
         "When needed (prn)", "Stat (once)", "Weekly"]


def _items_from_form(f):
    items = []
    for drug, dose, freq, dur, qty in zip(f.getlist("drug"), f.getlist("dose"), f.getlist("frequency"),
                                         f.getlist("duration"), f.getlist("qty")):
        drug = (drug or "").strip()
        if not drug:
            continue
        try:
            q = max(int(float(qty or 1)), 1)
        except ValueError:
            q = 1
        items.append(dict(drug=drug[:160], dose=(dose or "")[:60], frequency=(freq or "")[:60],
                          duration=(dur or "")[:60], qty=q))
    return items


def _pharmacy_options(me, drugs, radius):
    rows = rank(me, kind="pharmacy", radius=radius, limit=25)
    avail = stock_availability([r["f"].id for r in rows], drugs)
    for r in rows:
        a = avail.get(r["f"].id, {})
        r["have"] = sum(1 for d in drugs if a.get(d.lower(), (None, 0))[1] > 0)
        r["avail"] = {d: a.get(d.lower(), (None, 0))[1] for d in drugs}
        r["score"] += r["have"] * 25 - (len(drugs) - r["have"]) * 10
    rows.sort(key=lambda r: (-r["have"], -r["score"]))
    return rows


@bp.route("/rx")
@login_required
@require("rx")
def index():
    me = current_facility()
    st = request.args.get("status", "")
    q = Prescription.query.filter_by(from_facility_id=me.id)
    if st:
        q = q.filter_by(status=st)
    rows = q.order_by(Prescription.id.desc()).limit(300).all()
    return render_template("rx_list.html", rows=rows, st=st, STATUSES=RX_STATUSES, mode="sent")


@bp.route("/rx/new", methods=["GET", "POST"])
@login_required
@require("rx", write=True)
def new():
    me = current_facility()
    has_patients = can_access("patients")
    if request.method == "POST":
        f = request.form
        items = _items_from_form(f)
        if not items:
            flash("Add at least one medicine.", "danger")
            return render_template("rx_form.html", **_form_ctx(me, f))
        ph = None
        if (f.get("pharmacy_id") or "").isdigit():
            ph = same_world(Facility.query.filter_by(id=int(f["pharmacy_id"]), active=True, listed=True), me).first()
        if not ph or ph.type_code not in ("pharmacy", "otcms"):
            flash("Choose the pharmacy the patient wants to use.", "danger")
            return render_template("rx_form.html", **_form_ctx(me, f))
        if not f.get("consent"):
            flash("Confirm the patient agreed to share these details with the pharmacy.", "danger")
            return render_template("rx_form.html", **_form_ctx(me, f))
        patient = None
        if has_patients and f.get("patient"):
            pid = parse_patient(f.get("patient"), me)
            if pid in (None, "invalid"):
                flash("Pick the patient from the list.", "danger")
                return render_template("rx_form.html", **_form_ctx(me, f))
            patient = db.session.get(Patient, pid)
        pname = patient.full_name if patient else (f.get("patient_name") or "").strip()
        if not pname:
            flash("Enter the patient.", "danger")
            return render_template("rx_form.html", **_form_ctx(me, f))
        snap = snapshot(patient, ["demographics", "allergies"] + (["visits"] if f.get("share_visit") else [])) \
            if patient else {"patient": {"name": pname, "phone": f.get("patient_phone")}}
        if f.get("weight"):
            snap["weight"] = f.get("weight")
        rx = Prescription(from_facility_id=me.id, pharmacy_id=ph.id, patient_id=patient.id if patient else None,
                          patient_name=pname, snapshot=dumps(snap), prescriber=f.get("prescriber") or current_user.name,
                          diagnosis=f.get("diagnosis"), notes=f.get("notes"), consent=True,
                          delivery=f.get("delivery") if f.get("delivery") in ("Pick-up", "Delivery") else "Pick-up")
        for it in items:
            rx.items.append(PrescriptionItem(**it))
        db.session.add(rx)
        db.session.flush()
        rx.code = ref_code("RX", rx.id)
        notify(ph.id, "rx", f"New e-prescription from {me.name}", f"{pname} · {len(items)} item(s)", f"/rx/{rx.id}")
        audit("create", "prescription", rx.id, f"to {ph.name}")
        db.session.commit()
        flash(f"Prescription {rx.code} sent to {ph.name}. Give the patient the code {rx.code}.", "success")
        return redirect(url_for("rx.view", rid=rx.id))
    return render_template("rx_form.html", **_form_ctx(me, request.args))


def _form_ctx(me, f):
    has_patients = can_access("patients")
    pre_patient = f.get("patient", "")
    if not pre_patient and (f.get("patient_id") or "").isdigit() and has_patients:
        p = Patient.for_facility(me.id).filter_by(id=int(f["patient_id"])).first()
        if p:
            pre_patient = f"{p.id} | {p.hospital_no or ''} - {p.first_name} {p.last_name}"
    items = _items_from_form(f) if hasattr(f, "getlist") else []
    drugs = [i["drug"] for i in items]
    radius = int(f.get("radius") or 25) if str(f.get("radius") or "25").isdigit() else 25
    return dict(patients=patient_options(me) if has_patients else [], has_patients=has_patients, pre_patient=pre_patient,
                items=items or [dict(drug="", dose="", frequency="", duration="", qty=1)], FREQS=FREQS, form=f,
                pharmacies=_pharmacy_options(me, drugs, radius if radius in RADII else 25), RADII=RADII, radius=radius,
                drugs=drugs, drug_names=_drug_names())


def _drug_names():
    rows = (db.session.query(StockItem.name).filter(StockItem.listed.is_(True), StockItem.active.is_(True),
                                                    StockItem.category == "Drug").distinct().limit(800).all())
    return sorted({r[0] for r in rows})


@bp.route("/rx/pharmacies", methods=["POST"])
@login_required
@require("rx")
def pharmacies():
    """htmx: re-rank pharmacies as medicines are typed."""
    me = current_facility()
    f = request.form
    drugs = [i["drug"] for i in _items_from_form(f)]
    radius = int(f.get("radius") or 25) if (f.get("radius") or "25").isdigit() else 25
    return render_template("_rx_pharmacies.html", pharmacies=_pharmacy_options(me, drugs, radius), drugs=drugs,
                           form=f)


def _rx_for_me(rid):
    me = current_facility()
    rx = Prescription.query.filter_by(id=rid).first_or_404()
    if me.id not in (rx.from_facility_id, rx.pharmacy_id):
        abort(404)
    return rx, me


@bp.route("/rx/<int:rid>", methods=["GET", "POST"])
@login_required
def view(rid):
    rx, me = _rx_for_me(rid)
    is_pharm = rx.pharmacy_id == me.id
    if not can_access("rxorders" if is_pharm else "rx"):
        abort(403)
    if request.method == "POST":
        if not can_write("rxorders" if is_pharm else "rx"):
            abort(403)
        act, note = request.form.get("action"), (request.form.get("note") or "").strip()[:300]
        ok = False
        if is_pharm and act == "accept" and rx.status == "Sent":
            for it in rx.items:
                m = match_item(me.id, it.drug)
                it.stock_item_id = m.id if m else None
            rx.status, rx.response_note, ok = "Accepted", note or None, True
        elif is_pharm and act == "map" and rx.status in ("Accepted", "Ready"):
            for it in rx.items:
                v = request.form.get(f"item_{it.id}")
                it.stock_item_id = int(v) if v and v.isdigit() and StockItem.for_facility(me.id).filter_by(id=int(v)).first() else None
                q = request.form.get(f"qty_{it.id}")
                it.supplied_qty = int(q) if q and q.isdigit() else it.supplied_qty
            db.session.commit()
            flash("Items updated.", "success")
            return redirect(url_for("rx.view", rid=rx.id))
        elif is_pharm and act == "ready" and rx.status == "Accepted":
            rx.status, rx.response_note, ok = "Ready", note or rx.response_note, True
        elif is_pharm and act == "decline" and rx.status in ("Sent", "Accepted"):
            if not note:
                flash("Say why (e.g. out of stock) so the prescriber can send it elsewhere.", "danger")
                return redirect(url_for("rx.view", rid=rx.id))
            rx.status, rx.response_note, ok = "Declined", note, True
        elif is_pharm and act == "dispense" and rx.status in ("Accepted", "Ready"):
            err = _dispense(rx, me)
            if err:
                db.session.rollback()
                flash(err, "danger")
                return redirect(url_for("rx.view", rid=rx.id))
            ok = True
        elif not is_pharm and act == "cancel" and rx.status in ("Sent", "Accepted"):
            rx.status, rx.response_note, ok = "Cancelled", note or rx.response_note, True
        if not ok:
            flash("That action isn't available for this prescription now.", "warning")
            return redirect(url_for("rx.view", rid=rx.id))
        rx.updated_at = datetime.utcnow()
        notify(rx.from_facility_id if is_pharm else rx.pharmacy_id, "rx",
               f"Prescription {rx.code} {rx.status.lower()} by {me.name}", note or rx.patient_name, f"/rx/{rx.id}")
        audit(act, "prescription", rx.id, note[:100])
        db.session.commit()
        flash(f"Prescription {rx.status.lower()}.", "success")
        return redirect(url_for("rx.view", rid=rx.id))
    stock = []
    if is_pharm:
        stock = StockItem.for_facility(me.id).filter_by(active=True).order_by(StockItem.name).all()
    return render_template("rx_view.html", rx=rx, is_pharm=is_pharm, snap=loads(rx.snapshot), stock=stock,
                           STATUSES=RX_STATUSES)


def _dispense(rx, me):
    """Create the pharmacy invoice and take the stock (FEFO)."""
    pid = None
    if can_access("patients") and rx.consent:
        p = import_patient(me, loads(rx.snapshot))
        pid = p.id if p else None
        rx.pharmacy_patient_id = pid
    inv = Invoice(facility_id=me.id, patient_id=pid, walk_in_name=None if pid else rx.patient_name, payer="Cash",
                  created_by=current_user.name, invoice_date=date.today(), notes=f"E-prescription {rx.code}")
    db.session.add(inv)
    db.session.flush()
    inv.number = next_number(me)
    n = 0
    for it in rx.items:
        if not it.stock_item_id:
            continue
        item = StockItem.for_facility(me.id).filter_by(id=it.stock_item_id).first()
        if not item:
            continue
        qty = it.supplied_qty or it.qty
        err = deduct_stock(me, item, qty, inv.number)
        if err:
            return err
        it.supplied_qty = qty
        db.session.add(InvoiceLine(invoice_id=inv.id, description=f"{item.name} {item.strength or ''}".strip(),
                                   stock_item_id=item.id, qty=qty, unit_price=item.price or 0,
                                   amount=round((item.price or 0) * qty, 2)))
        n += 1
    if not n:
        return "Match at least one item to your stock before dispensing."
    db.session.flush()
    db.session.expire(inv, ["lines", "payments"])
    recalc(inv)
    rx.invoice_id, rx.status = inv.id, "Dispensed"
    return None


# ------------------------------------------------------------------ pharmacy side
@bp.route("/pharmacy/orders")
@login_required
@require("rxorders")
def orders():
    me = current_facility()
    st = request.args.get("status", "")
    q = Prescription.query.filter_by(pharmacy_id=me.id)
    if st:
        q = q.filter_by(status=st)
    elif not request.args.get("all"):
        q = q.filter(Prescription.status.in_(["Sent", "Accepted", "Ready"]))
    rows = q.order_by(Prescription.id.desc()).limit(300).all()
    return render_template("rx_list.html", rows=rows, st=st, STATUSES=RX_STATUSES, mode="queue")


@bp.route("/pharmacy/listing", methods=["GET", "POST"])
@login_required
@require("rxorders")
def listing():
    me = current_facility()
    from sqlalchemy.orm import selectinload
    items = (StockItem.for_facility(me.id).filter_by(active=True).options(selectinload(StockItem.batches))
             .order_by(StockItem.name).all())
    if request.method == "POST":
        if not can_write("rxorders"):
            abort(403)
        on = set(request.form.getlist("listed"))
        for it in items:
            it.listed = str(it.id) in on
        me.listed = bool(request.form.get("pharmacy_listed"))
        db.session.commit()
        flash("Network listing updated.", "success")
        return redirect(url_for("rx.listing"))
    rows = [(i, i.on_hand) for i in items]
    return render_template("rx_listing.html", rows=rows)
