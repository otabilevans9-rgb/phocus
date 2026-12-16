import csv
import io
from datetime import date, datetime

from flask import Blueprint, render_template, request, redirect, url_for, flash, abort, Response
from flask_login import login_required, current_user
from sqlalchemy.orm import joinedload

from .. import current_facility, require, audit, effective_role
from ..models import db, Invoice, InvoiceLine, Payment, Service, StockItem, StockBatch, StockMove, Patient
from ..registers import PAYERS
from .crud import patient_options, parse_patient

bp = Blueprint("billing", __name__)
STATUSES = ["Unpaid", "Part-paid", "Paid", "Cancelled"]
CLAIM = ["", "Not submitted", "Submitted", "Paid", "Rejected"]


def next_number(fac):
    last = Invoice.for_facility(fac.id).order_by(Invoice.id.desc()).first()
    n = (last.id + 1) if last else 1
    return f"{fac.invoice_prefix or 'INV'}-{date.today():%y%m}-{n:05d}"


def deduct_stock(fac, item, qty, ref):
    """Take qty from batches, earliest expiry first (FEFO). Returns error text or None."""
    need = int(qty)
    batches = [b for b in StockBatch.query.filter_by(item_id=item.id).order_by(StockBatch.expiry.asc().nullslast()).all()
               if b.qty > 0 and (not b.expiry or b.expiry >= date.today())]
    if sum(b.qty for b in batches) < need:
        return f"Not enough {item.name} in stock (have {sum(b.qty for b in batches)} unexpired, need {need})."
    for b in batches:
        if need <= 0:
            break
        take = min(b.qty, need)
        b.qty -= take
        need -= take
        db.session.add(StockMove(facility_id=fac.id, item_id=item.id, batch_id=b.id, qty=-take,
                                 reason="Sold / dispensed", reference=ref, by=current_user.name))
    return None


def recalc(inv):
    inv.total = round(sum(l.amount for l in inv.lines), 2)
    inv.paid = round(sum(p.amount for p in inv.payments), 2)
    if inv.status != "Cancelled":
        inv.status = "Paid" if inv.paid >= inv.total and inv.total > 0 else ("Part-paid" if inv.paid > 0 else "Unpaid")


@bp.route("/billing")
@login_required
@require("billing")
def index():
    fac = current_facility()
    q = Invoice.for_facility(fac.id).options(joinedload(Invoice.patient))
    st, payer = request.args.get("status"), request.args.get("payer")
    d1, d2 = request.args.get("from"), request.args.get("to")
    if st:
        q = q.filter(Invoice.status == st)
    if payer:
        q = q.filter(Invoice.payer == payer)
    if d1:
        q = q.filter(Invoice.invoice_date >= d1)
    if d2:
        q = q.filter(Invoice.invoice_date <= d2)
    rows = q.order_by(Invoice.id.desc()).limit(500).all()
    if request.args.get("export") == "csv":
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["Number", "Date", "Customer", "NHIS no.", "Payer", "Status", "Claim status", "Total", "Paid",
                    "Balance"])
        for r in rows:
            w.writerow([r.number, r.invoice_date, r.customer, r.patient.nhis_no if r.patient else "", r.payer,
                        r.status, r.claim_status or "", r.total, r.paid, r.balance])
        return Response(buf.getvalue(), mimetype="text/csv",
                        headers={"Content-Disposition": f"attachment; filename=invoices_{date.today()}.csv"})
    totals = {"total": sum(r.total for r in rows if r.status != "Cancelled"),
              "paid": sum(r.paid for r in rows if r.status != "Cancelled"),
              "balance": sum(r.balance for r in rows if r.status != "Cancelled")}
    return render_template("billing_list.html", rows=rows, totals=totals, statuses=STATUSES, payers=PAYERS)


@bp.route("/billing/new", methods=["GET", "POST"])
@login_required
@require("billing", write=True)
def new():
    fac = current_facility()
    services = Service.for_facility(fac.id).filter_by(active=True).order_by(Service.name).all()
    items = StockItem.for_facility(fac.id).filter_by(active=True).order_by(StockItem.name).all()
    if request.method == "POST":
        f = request.form
        inv = Invoice(facility_id=fac.id, payer=f.get("payer") or "Cash", notes=f.get("notes"),
                      created_by=current_user.name, invoice_date=date.today())
        pid = parse_patient(f.get("patient"), fac)
        if pid == "invalid":
            flash("Pick the patient from the list, or leave it blank and type a walk-in name.", "danger")
            return redirect(url_for("billing.new"))
        inv.patient_id = pid
        inv.walk_in_name = f.get("walk_in_name") or None
        if inv.payer == "NHIS":
            inv.claim_status = "Not submitted"
        db.session.add(inv)
        db.session.flush()
        inv.number = next_number(fac)
        kinds, refs = f.getlist("kind"), f.getlist("ref")
        descs, qtys, prices = f.getlist("desc"), f.getlist("qty"), f.getlist("price")
        errors = []
        added = 0
        for kind, ref, desc, qty, price in zip(kinds, refs, descs, qtys, prices):
            try:
                qty = float(qty or 0)
                price = float(price or 0)
            except ValueError:
                errors.append("Quantity and price must be numbers.")
                continue
            if qty <= 0 or not (desc or ref):
                continue
            line = InvoiceLine(invoice_id=inv.id, qty=qty, unit_price=price, amount=round(qty * price, 2),
                               description=desc)
            if kind == "service" and ref:
                s = Service.for_facility(fac.id).filter_by(id=int(ref)).first()
                if s:
                    line.service_id = s.id
                    line.description = desc or s.name
            elif kind == "stock" and ref:
                it = StockItem.for_facility(fac.id).filter_by(id=int(ref)).first()
                if it:
                    if fac.type_code == "otcms" and it.prescription_only:
                        errors.append(f"{it.name} is prescription-only and can't be sold by an OTCMS.")
                        continue
                    if qty != int(qty):
                        errors.append(f"{it.name}: stock quantity must be a whole number.")
                        continue
                    err = deduct_stock(fac, it, qty, inv.number)
                    if err:
                        errors.append(err)
                        continue
                    line.stock_item_id = it.id
                    line.description = desc or f"{it.name} {it.strength or ''}".strip()
            db.session.add(line)
            added += 1
        if errors or not added:
            db.session.rollback()
            for e in errors or ["Add at least one line with a quantity."]:
                flash(e, "danger")
            return redirect(url_for("billing.new"))
        amt = f.get("pay_now", type=float)
        if amt and amt > 0:
            db.session.add(Payment(invoice_id=inv.id, amount=amt, method=f.get("method") or "Cash",
                                   reference=f.get("pay_ref"), received_by=current_user.name))
        db.session.flush()
        db.session.expire(inv, ["lines", "payments"])
        recalc(inv)
        audit("create", "invoice", inv.id, inv.number)
        db.session.commit()
        flash(f"Invoice {inv.number} created.", "success")
        return redirect(url_for("billing.view", iid=inv.id))
    return render_template("billing_form.html", services=services, items=items, payers=PAYERS,
                           patients=patient_options(fac), pre=request.args.get("patient_id", type=int))


@bp.route("/billing/<int:iid>", methods=["GET", "POST"])
@login_required
@require("billing")
def view(iid):
    fac = current_facility()
    inv = Invoice.for_facility(fac.id).filter_by(id=iid).first_or_404()
    if request.method == "POST":
        action = request.form.get("action")
        if action == "pay" and inv.status != "Cancelled":
            amt = request.form.get("amount", type=float)
            if amt and amt > 0:
                db.session.add(Payment(invoice_id=inv.id, amount=amt, method=request.form.get("method") or "Cash",
                                       reference=request.form.get("reference"), received_by=current_user.name))
                db.session.flush()
                db.session.expire(inv, ["payments"])
                recalc(inv)
                audit("payment", "invoice", inv.id, f"{amt}")
                flash("Payment recorded.", "success")
        elif action == "claim":
            cs = request.form.get("claim_status")
            if cs in CLAIM:
                inv.claim_status = cs or None
                audit("update", "invoice", inv.id, "claim=" + cs)
        elif action == "cancel" and inv.status != "Cancelled":
            if effective_role() not in ("owner", "admin"):
                abort(403)
            for l in inv.lines:
                if l.stock_item_id:
                    mv = StockMove.query.filter_by(facility_id=fac.id, reference=inv.number,
                                                   item_id=l.stock_item_id).all()
                    for m in mv:
                        if m.batch:
                            m.batch.qty += -m.qty
                        db.session.add(StockMove(facility_id=fac.id, item_id=m.item_id, batch_id=m.batch_id,
                                                 qty=-m.qty, reason="Returned (invoice cancelled)",
                                                 reference=inv.number, by=current_user.name))
            inv.status = "Cancelled"
            audit("cancel", "invoice", inv.id, inv.number)
            flash("Invoice cancelled and any stock returned.", "success")
        db.session.commit()
        return redirect(url_for("billing.view", iid=inv.id))
    return render_template("billing_view.html", inv=inv, claim_opts=CLAIM)
