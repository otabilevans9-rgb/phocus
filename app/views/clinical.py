import json

from flask import Blueprint, render_template, abort
from flask_login import login_required

from .. import current_facility, require, can_access
from ..models import (Patient, Visit, Admission, AncVisit, Delivery, MchService, LabRequest, ImagingExam,
                      TheatreCase, ProcedureSession, SpectacleOrder, OccMedical, CareNote, MedAdmin, Invoice,
                      Ward, Referral, Prescription)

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
    vitals, refs, rxs, adm = None, [], [], None
    if can_access("visits"):
        vs = (Visit.for_facility(fac.id).filter_by(patient_id=p.id).order_by(Visit.visit_date.asc(), Visit.id.asc())
              .all())
        pts = [v for v in vs if v.temperature or v.bp or v.pulse or v.weight][-12:]
        if pts:
            def sys_(bp):
                try:
                    return int(str(bp).split("/")[0])
                except (ValueError, IndexError):
                    return None
            def dia_(bp):
                try:
                    return int(str(bp).split("/")[1])
                except (ValueError, IndexError):
                    return None
            vitals = json.dumps(dict(type="line", labels=[v.visit_date.strftime("%d %b") for v in pts], datasets=[
                dict(label="Systolic", data=[sys_(v.bp) for v in pts], color="#ef4444", fill=False),
                dict(label="Diastolic", data=[dia_(v.bp) for v in pts], color="#f59e0b", fill=False),
                dict(label="Pulse", data=[v.pulse for v in pts], color="#6366f1", fill=False),
                dict(label="Temp °C", data=[v.temperature for v in pts], color="#0d9488", fill=False)]))
        last = vs[-1] if vs else None
    else:
        last = None
    if can_access("network"):
        refs = Referral.query.filter(Referral.from_facility_id == fac.id, Referral.patient_id == p.id) \
            .order_by(Referral.id.desc()).all()
        refs += Referral.query.filter(Referral.to_facility_id == fac.id, Referral.received_patient_id == p.id).all()
    if can_access("rx"):
        rxs = Prescription.query.filter_by(from_facility_id=fac.id, patient_id=p.id).order_by(Prescription.id.desc()).all()
    if can_access("inpatient"):
        adm = Admission.for_facility(fac.id).filter_by(patient_id=p.id, discharged_on=None).first()
    return render_template("patient_detail.html", p=p, events=events, invoices=invoices, quick=quick, vitals=vitals,
                           last=last, refs=refs, rxs=rxs, adm=adm)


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
