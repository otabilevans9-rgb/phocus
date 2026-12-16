import csv
import io
import os
import uuid
from datetime import date, datetime

from flask import (Blueprint, render_template, request, redirect, url_for, flash, abort, Response,
                   send_from_directory, current_app)
from flask_login import login_required, current_user
from markupsafe import Markup, escape
from sqlalchemy import or_
from sqlalchemy.orm import joinedload, selectinload
from werkzeug.utils import secure_filename

from .. import current_facility, can_access, can_write, audit, storage
from ..models import db, Patient, Ward, Company, Document, StockItem
from ..registers import REGISTERS

bp = Blueprint("crud", __name__)
PAGE = 50
ALLOWED_EXT = {".pdf", ".png", ".jpg", ".jpeg", ".doc", ".docx", ".xls", ".xlsx"}


def get_reg(key):
    reg = REGISTERS.get(key)
    if not reg:
        abort(404)
    if not can_access(reg["module"]):
        abort(403)
    return reg


def choices_for(field, fac):
    ch = field["choices"]
    if callable(ch):
        ch = ch(fac)
    out = []
    for c in ch or []:
        out.append(c if isinstance(c, tuple) else (c, c))
    return out


def field_by_name(reg, name):
    for f in reg["fields"]:
        if f["name"] == name:
            return f
    return None


def label_for(reg, name):
    f = field_by_name(reg, name)
    if f:
        return f["label"]
    return {"years_qualified": "Yrs qualified", "on_hand": "On hand", "full_name": "Name",
            "age": "Age"}.get(name, name.replace("_", " ").title())


def display(row, name, reg, fac, link_patient=True):
    f = field_by_name(reg, name)
    val = getattr(row, name, None)
    if f is None:
        return "" if val is None else val
    t = f["type"]
    if t == "patient":
        p = getattr(row, "patient", None)
        if not p:
            return ""
        if link_patient and can_access("patients"):
            return Markup(f'<a href="/patients/{p.id}">{escape(p.full_name)}</a>'
                          f' <span class="muted">{escape(p.hospital_no or "")}</span>')
        return p.full_name
    if t == "ward":
        w = getattr(row, "ward", None)
        return w.name if w else ""
    if t == "company":
        c = getattr(row, "company", None)
        return c.name if c else ""
    if val is None or val == "":
        return ""
    if t == "bool":
        return Markup('<span class="tick">&#10003;</span>') if val else Markup('<span class="muted">-</span>')
    if t == "date":
        s = val.strftime("%d %b %Y")
        if any(k in name for k in ("expiry", "due", "next")):
            days = (val - date.today()).days
            cls = "bad" if days < 0 else ("soon" if days <= 60 else "")
            if cls:
                return Markup(f'<span class="pill {cls}">{s}</span>')
        return s
    if t == "select":
        m = dict(choices_for(f, fac))
        return m.get(val, val)
    if t == "file":
        return Markup(f'<a href="/files/{row.id}" target="_blank">View file</a>')
    if t == "textarea":
        s = str(val)
        return s if len(s) < 90 else s[:87] + "..."
    if t == "float":
        return f"{val:,.2f}" if isinstance(val, float) else val
    return val


def patient_options(fac):
    rows = (Patient.for_facility(fac.id).order_by(Patient.id.desc()).limit(3000)
            .with_entities(Patient.id, Patient.hospital_no, Patient.first_name, Patient.last_name).all())
    return [f"{r.id} | {r.hospital_no or ''} - {r.first_name} {r.last_name}" for r in rows]


def parse_patient(raw, fac):
    raw = (raw or "").strip()
    if not raw:
        return None
    head = raw.split("|")[0].strip()
    if head.isdigit():
        p = Patient.for_facility(fac.id).filter_by(id=int(head)).first()
        if p:
            return p.id
    p = Patient.for_facility(fac.id).filter(Patient.hospital_no == raw).first()
    return p.id if p else "invalid"


def parse_form(reg, fac, obj):
    errors = []
    for f in reg["fields"]:
        n, t = f["name"], f["type"]
        if t == "file":
            up = request.files.get(n)
            if up and up.filename:
                ext = os.path.splitext(up.filename)[1].lower()
                if ext not in ALLOWED_EXT:
                    errors.append(f"{f['label']}: file type {ext} not allowed.")
                    continue
                setattr(obj, n, storage.save(fac.id, up))
            continue
        if t == "bool":
            setattr(obj, n, bool(request.form.get(n)))
            continue
        raw = (request.form.get(n) or "").strip()
        val = None
        try:
            if t == "patient":
                val = parse_patient(raw, fac)
                if val == "invalid":
                    errors.append(f"{f['label']}: pick a patient from the list (or register them first).")
                    continue
            elif t in ("ward", "company"):
                model = Ward if t == "ward" else Company
                if raw:
                    o = model.for_facility(fac.id).filter_by(id=int(raw)).first()
                    val = o.id if o else None
            elif raw == "":
                val = None
            elif t == "int":
                val = int(raw)
            elif t == "float":
                val = float(raw.replace(",", ""))
            elif t == "date":
                val = datetime.strptime(raw, "%Y-%m-%d").date()
            elif t == "select":
                allowed = [c[0] for c in choices_for(f, fac)]
                val = raw if raw in allowed else None
            else:
                val = raw
        except ValueError:
            errors.append(f"{f['label']}: invalid value '{raw}'.")
            continue
        if val in (None, "") and f.get("default") is not None and obj.id is None:
            val = date.today() if f["default"] == "today" else f["default"]
        if f["required"] and val in (None, ""):
            errors.append(f"{f['label']} is required.")
        setattr(obj, n, val)
    return errors


def form_value(f, obj):
    v = getattr(obj, f["name"], None) if obj is not None else None
    if v is None:
        q = request.args.get(f["name"])
        if q is not None:
            return q
        if obj is None or obj.id is None:
            d = f.get("default")
            if d == "today":
                return date.today().isoformat()
            if d is not None and not isinstance(d, bool):
                return d
            if isinstance(d, bool):
                return d
    if f["type"] == "patient" and v:
        p = db.session.get(Patient, v)
        return f"{p.id} | {p.hospital_no or ''} - {p.first_name} {p.last_name}" if p else ""
    if f["type"] == "date" and v:
        return v.isoformat()
    return v


@bp.app_context_processor
def crud_helpers():
    return dict(display=display, label_for=label_for, choices_for=choices_for, form_value=form_value,
                file_label=storage.display_name)


@bp.route("/r/<key>/")
@bp.route("/r/<key>")
@login_required
def list_view(key):
    reg = get_reg(key)
    fac = current_facility()
    model = reg["model"]
    q = model.for_facility(fac.id)
    for rel in ("patient", "ward", "company"):
        if hasattr(model, rel):
            q = q.options(joinedload(getattr(model, rel)))
    if model is StockItem:
        q = q.options(selectinload(StockItem.batches))
    term = request.args.get("q", "").strip()
    if term and reg.get("search"):
        q = q.filter(or_(*[getattr(model, s).ilike(f"%{term}%") for s in reg["search"]]))
    if reg.get("filter") and request.args.get("f"):
        q = q.filter(getattr(model, reg["filter"]) == request.args["f"])
    if request.args.get("patient_id", type=int) and hasattr(model, "patient_id"):
        q = q.filter(model.patient_id == request.args.get("patient_id", type=int))
    order = reg.get("order", "-id")
    col = getattr(model, order.lstrip("-"))
    q = q.order_by(col.desc() if order.startswith("-") else col.asc(), model.id.desc())
    if request.args.get("export") == "csv":
        return export_csv(reg, q.all(), fac, key)
    page = max(request.args.get("page", 1, type=int), 1)
    total = q.count()
    rows = q.offset((page - 1) * PAGE).limit(PAGE).all()
    filt_choices = choices_for(field_by_name(reg, reg["filter"]), fac) if reg.get("filter") else None
    return render_template("crud_list.html", reg=reg, key=key, rows=rows, total=total, page=page,
                           pages=(total + PAGE - 1) // PAGE, term=term, filt_choices=filt_choices,
                           writable=can_write(reg["module"]))


def export_csv(reg, rows, fac, key):
    buf = io.StringIO()
    w = csv.writer(buf)
    fields = [f for f in reg["fields"] if f["type"] != "file"]
    w.writerow(["id"] + [f["label"] for f in fields])
    for r in rows:
        out = [r.id]
        for f in fields:
            v = display(r, f["name"], reg, fac, link_patient=False)
            out.append(str(Markup(v).striptags()) if isinstance(v, Markup) else v)
        w.writerow(out)
    return Response(buf.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename={key}_{date.today()}.csv"})


@bp.route("/r/<key>/new", methods=["GET", "POST"])
@bp.route("/r/<key>/<int:rid>/edit", methods=["GET", "POST"])
@login_required
def edit_view(key, rid=None):
    reg = get_reg(key)
    fac = current_facility()
    model = reg["model"]
    obj = model.for_facility(fac.id).filter_by(id=rid).first_or_404() if rid else None
    if request.method == "POST":
        if not can_write(reg["module"]):
            abort(403)
        target = obj or model(facility_id=fac.id)
        errors = parse_form(reg, fac, target)
        if errors:
            db.session.rollback()
            for e in errors:
                flash(e, "danger")
            obj_for_form = target
            return render_template("crud_form.html", reg=reg, key=key, obj=obj_for_form,
                                   patients=patient_options(fac) if any(f["type"] == "patient" for f in reg["fields"]) else [],
                                   wards=Ward.for_facility(fac.id).all(), companies=Company.for_facility(fac.id).all())
        if obj is None:
            db.session.add(target)
        db.session.flush()
        if key == "patients" and not target.hospital_no:
            target.hospital_no = f"{fac.patient_prefix or 'PT'}{target.id:05d}"
        if key == "staff" and target.is_in_charge:
            pass
        audit("update" if obj else "create", key, target.id)
        db.session.commit()
        flash(f"{reg['singular'].capitalize()} saved.", "success")
        if request.form.get("again"):
            return redirect(url_for("crud.edit_view", key=key))
        if key == "patients":
            return redirect(f"/patients/{target.id}")
        if key == "stockitems":
            return redirect(f"/stock/{target.id}")
        nxt = request.form.get("next")
        if nxt and nxt.startswith("/") and not nxt.startswith("//"):
            return redirect(nxt)
        return redirect(url_for("crud.list_view", key=key))
    if not can_write(reg["module"]):
        abort(403)
    return render_template("crud_form.html", reg=reg, key=key, obj=obj,
                           patients=patient_options(fac) if any(f["type"] == "patient" for f in reg["fields"]) else [],
                           wards=Ward.for_facility(fac.id).all(), companies=Company.for_facility(fac.id).all())


@bp.route("/r/<key>/<int:rid>/delete", methods=["POST"])
@login_required
def delete_view(key, rid):
    reg = get_reg(key)
    if not can_write(reg["module"]):
        abort(403)
    fac = current_facility()
    obj = reg["model"].for_facility(fac.id).filter_by(id=rid).first_or_404()
    try:
        db.session.delete(obj)
        audit("delete", key, rid)
        db.session.commit()
        flash(f"{reg['singular'].capitalize()} deleted.", "success")
    except Exception:
        db.session.rollback()
        flash("This record is linked to other records and can't be deleted.", "danger")
    return redirect(url_for("crud.list_view", key=key))


@bp.route("/files/<int:doc_id>")
@login_required
def file_view(doc_id):
    if not can_access("documents"):
        abort(403)
    fac = current_facility()
    d = Document.for_facility(fac.id).filter_by(id=doc_id).first_or_404()
    if not d.filename:
        abort(404)
    return storage.serve(fac.id, d.filename)
