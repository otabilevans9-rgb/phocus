from datetime import date, datetime, timedelta
from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user

from .. import current_facility, require, audit
from ..models import db, StockItem, StockBatch, StockMove

bp = Blueprint("stock", __name__)
ADJ_REASONS = ["Dispensed (no invoice)", "Expired - removed", "Damaged", "Stock count correction (+/-)",
               "Transferred out", "Returned to supplier"]


@bp.route("/stock/<int:sid>", methods=["GET", "POST"])
@login_required
@require("stock")
def detail(sid):
    fac = current_facility()
    it = StockItem.for_facility(fac.id).filter_by(id=sid).first_or_404()
    if request.method == "POST":
        f = request.form
        try:
            if f.get("action") == "receive":
                qty = int(f.get("qty") or 0)
                if qty <= 0:
                    raise ValueError("Quantity must be more than 0.")
                exp = datetime.strptime(f["expiry"], "%Y-%m-%d").date() if f.get("expiry") else None
                b = StockBatch(item_id=it.id, batch_no=f.get("batch_no"), expiry=exp, qty=qty,
                               unit_cost=float(f.get("unit_cost") or 0), supplier=f.get("supplier"))
                db.session.add(b)
                db.session.flush()
                db.session.add(StockMove(facility_id=fac.id, item_id=it.id, batch_id=b.id, qty=qty,
                                         reason="Received", reference=f.get("reference") or f.get("supplier"),
                                         by=current_user.name))
                audit("receive", "stock", it.id, f"{qty}")
                flash(f"Received {qty} {it.unit or ''} of {it.name}.", "success")
            elif f.get("action") == "adjust":
                b = StockBatch.query.filter_by(id=int(f["batch_id"]), item_id=it.id).first_or_404()
                qty = int(f.get("qty") or 0)
                reason = f.get("reason") or "Adjustment"
                if reason != "Stock count correction (+/-)":
                    qty = -abs(qty)
                if b.qty + qty < 0:
                    raise ValueError(f"Batch only has {b.qty}.")
                b.qty += qty
                db.session.add(StockMove(facility_id=fac.id, item_id=it.id, batch_id=b.id, qty=qty,
                                         reason=reason, reference=f.get("reference"), by=current_user.name))
                audit("adjust", "stock", it.id, f"{qty} {reason}")
                flash("Stock adjusted.", "success")
            db.session.commit()
        except (ValueError, KeyError) as e:
            db.session.rollback()
            flash(str(e) or "Check the values entered.", "danger")
        return redirect(url_for("stock.detail", sid=it.id))
    batches = StockBatch.query.filter_by(item_id=it.id).order_by(StockBatch.expiry.asc().nullslast()).all()
    moves = StockMove.query.filter_by(facility_id=fac.id, item_id=it.id).order_by(StockMove.id.desc()).limit(200).all()
    return render_template("stock_detail.html", it=it, batches=batches, moves=moves, reasons=ADJ_REASONS)


@bp.route("/stock/report")
@login_required
@require("stock")
def report():
    fac = current_facility()
    td = date.today()
    items = StockItem.for_facility(fac.id).filter_by(active=True).order_by(StockItem.name).all()
    low = [i for i in items if i.reorder_level and i.on_hand <= i.reorder_level]
    expiring = (StockBatch.query.join(StockItem).filter(StockItem.facility_id == fac.id, StockBatch.qty > 0,
                                                        StockBatch.expiry.isnot(None),
                                                        StockBatch.expiry <= td + timedelta(days=90))
                .order_by(StockBatch.expiry).all())
    controlled = (StockMove.query.join(StockItem).filter(StockItem.facility_id == fac.id, StockItem.controlled.is_(True))
                  .order_by(StockMove.id.desc()).limit(300).all())
    value = sum(b.qty * (b.unit_cost or 0) for i in items for b in i.batches if b.qty > 0)
    return render_template("stock_report.html", low=low, expiring=expiring, controlled=controlled,
                           value=value, items=items)
