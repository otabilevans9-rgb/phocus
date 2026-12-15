from flask import Blueprint, render_template, abort
from flask_login import login_required

from .. import current_facility, require, can_access
from ..models import (Patient, Visit, Admission, AncVisit, Delivery, MchService, LabRequest, ImagingExam,
                      TheatreCase, ProcedureSession, SpectacleOrder, OccMedical, CareNote, MedAdmin, Invoice,
                      Ward)

bp = Blueprint("clinical", __name__)

TIMELINE = [
    ("visits", Visit, "visit_date", "OPD", lambda r: f"{r.visit_type} visit - {r.diagnosis or r.complaint or ''} ({r.outcome})"),
    ("inpatient", Admission, "admitted_on", "Admission", lambda r: f"{r.ward.name if r.ward else ''} bed {r.bed_no or '-'}: {r.diagnosis or ''}" + (f" - {r.outcome} {r.discharged_on:%d %b %Y}" if r.discharged_on else " (current)")),
    ("mch", AncVisit, "visit_date", "ANC", lambda r: f"Visit {r.visit_no or ''}, {r.gestation_weeks or '?'} wks, BP {r.bp or '-'}"),
    ("mch", Delivery, "delivery_date", "Delivery", lambda r: f"{r.mode or ''}, {r.outcome or ''}, {r.birth_weight or '?'} kg"),
    ("mch", MchService, "service_date", "MCH", lambda r: f"{r.service}: {r.detail or ''}"),
    ("lab", LabRequest, "request_date", "Lab", lambda r: f"{r.test} - {r.status}" + (f": {r.result}" if r.result else "")),
    ("imaging", ImagingExam, "exam_date", "Imaging", lambda r: f"{r.modality} {r.exam or ''} - {r.status}"),
    ("theatre", TheatreCase, "case_date", "Theatre", lambda r: f"{r.procedure} ({r.anaesthesia or ''}) - {r.outcome or ''}"),
    ("procedures", ProcedureSession, "session_date", "Procedure", lambda r: f"{r.service} {r.site or ''}"),
    ("optical", SpectacleOrder, "order_date", "Spectacles", lambda r: f"{r.frame or ''} / {r.lens or ''} - {r.status}"),
    ("occhealth", OccMedical, "exam_date", "Medical", lambda r: f"{r.exam_type}: {r.fitness}"),
    ("residents", CareNote, "note_date", "Care note", lambda r: f"{r.shift or ''}: {r.note[:80]}"),
    ("residents", MedAdmin, "given_date", "Medication", lambda r: f"{r.medicine} {r.dose or ''} {'given' if r.given else 'NOT given'}"),
]

QUICK_ADD = [("visits", "visits", "Consultation"), ("mch", "anc", "ANC visit"), ("mch", "deliveries", "Delivery"),
             ("mch", "mchservices", "FP / EPI"), ("inpatient", "admissions", "Admit"), ("lab", "lab", "Lab request"),
             ("imaging", "imaging", "Imaging exam"), ("theatre", "theatre", "Theatre case"),
             ("procedures", "procedures", "Procedure / session"), ("optical", "spectacles", "Spectacle order"),
             ("occhealth", "occmedicals", "Medical exam"), ("residents", "carenotes", "Care note"),
             ("residents", "mar", "Medication given")]


@bp.route("/patients/<int:pid>")
@login_required
@require("patients")
def patient_detail(pid):
    fac = current_facility()
    p = Patient.for_facility(fac.id).filter_by(id=pid).first_or_404()
    events = []
    for mod, model, dfield, kind, fmt in TIMELINE:
        if not can_access(mod):
            continue
        for r in model.for_facility(fac.id).filter_by(patient_id=p.id).all():
            try:
                text = fmt(r)
            except Exception:
                text = ""
            events.append({"date": getattr(r, dfield), "kind": kind, "text": text, "id": r.id})
    events.sort(key=lambda e: (e["date"] is not None, e["date"]), reverse=True)
    invoices = Invoice.for_facility(fac.id).filter_by(patient_id=p.id).order_by(Invoice.id.desc()).all() \
        if can_access("billing") else []
    quick = [(key, label) for mod, key, label in QUICK_ADD if can_access(mod)]
    return render_template("patient_detail.html", p=p, events=events, invoices=invoices, quick=quick)


@bp.route("/bedboard")
@login_required
@require("inpatient")
def bedboard():
    fac = current_facility()
    wards = Ward.for_facility(fac.id).order_by(Ward.name).all()
    current = Admission.for_facility(fac.id).filter(Admission.discharged_on.is_(None)).all()
    by_ward = {}
    for a in current:
        by_ward.setdefault(a.ward_id, []).append(a)
    return render_template("bedboard.html", wards=wards, by_ward=by_ward)
