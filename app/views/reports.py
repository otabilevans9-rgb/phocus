import csv
import io
from collections import Counter
from datetime import date, timedelta

from flask import Blueprint, render_template, request, redirect, url_for, flash, Response
from flask_login import login_required, current_user

from .. import current_facility, require, can_access, audit
from ..models import (db, Visit, Admission, Ward, AncVisit, Delivery, MchService, LabRequest, ImagingExam,
                      TheatreCase, ProcedureSession, OccMedical, Invoice, Payment, ReportSubmission, Patient,
                      SpectacleOrder)

bp = Blueprint("reports", __name__)


def quarter_bounds(period):
    y, q = period.split("-Q")
    y, q = int(y), int(q)
    start = date(y, 3 * (q - 1) + 1, 1)
    end = date(y + (1 if q == 4 else 0), 1 if q == 4 else 3 * q + 1, 1) - timedelta(days=1)
    return start, end


def current_period(offset=0):
    td = date.today()
    q = (td.month - 1) // 3 + 1 + offset
    y = td.year
    while q < 1:
        q += 4
        y -= 1
    return f"{y}-Q{q}"


def age_group(p, on):
    if not p or not p.dob:
        return "Unknown"
    a = on.year - p.dob.year - ((on.month, on.day) < (p.dob.month, p.dob.day))
    return "Under 5" if a < 5 else "5-14" if a < 15 else "15-49" if a < 50 else "50-69" if a < 70 else "70+"


def build(fac, start, end):
    sec = []
    fid = fac.id

    def rng(model, col):
        return model.for_facility(fid).filter(getattr(model, col) >= start, getattr(model, col) <= end)

    if can_access("visits"):
        v = rng(Visit, "visit_date").all()
        rows = [("Total OPD attendance", len(v)),
                ("New cases", sum(1 for x in v if x.visit_type == "New")),
                ("Review / follow-up", sum(1 for x in v if x.visit_type == "Review")),
                ("Emergency", sum(1 for x in v if x.visit_type == "Emergency")),
                ("Female", sum(1 for x in v if x.patient and x.patient.sex == "Female")),
                ("Male", sum(1 for x in v if x.patient and x.patient.sex == "Male")),
                ("NHIS-insured visits", sum(1 for x in v if x.payer == "NHIS")),
                ("Referred out", sum(1 for x in v if x.outcome == "Referred")),
                ("Deaths at OPD", sum(1 for x in v if x.outcome == "Died"))]
        ages = Counter(age_group(x.patient, x.visit_date) for x in v)
        rows += [(f"Age {k}", ages.get(k, 0)) for k in ["Under 5", "5-14", "15-49", "50-69", "70+", "Unknown"]]
        sec.append(("OPD attendance", rows))
        dx = Counter(x.diagnosis_category or "Not categorised" for x in v)
        sec.append(("Top diagnoses (OPD)", dx.most_common(15)))
    if can_access("inpatient"):
        adm = rng(Admission, "admitted_on").all()
        dis = Admission.for_facility(fid).filter(Admission.discharged_on >= start, Admission.discharged_on <= end).all()
        beds = sum(w.beds or 0 for w in Ward.for_facility(fid).all())
        days = (end - start).days + 1
        pdays = 0
        for a in Admission.for_facility(fid).filter(Admission.admitted_on <= end).all():
            a0 = max(a.admitted_on, start)
            a1 = min(a.discharged_on or min(end, date.today()), end)
            if a1 >= a0:
                pdays += (a1 - a0).days + 1
        occ = round(100 * pdays / (beds * days), 1) if beds else 0
        sec.append(("Inpatients", [("Admissions", len(adm)), ("Discharges / exits", len(dis)),
                                   ("Deaths (inpatient)", sum(1 for a in dis if a.outcome == "Died")),
                                   ("Referred out", sum(1 for a in dis if a.outcome == "Referred")),
                                   ("Beds", beds), ("Patient-days", pdays), ("Bed occupancy %", occ)]))
    if can_access("mch"):
        anc = rng(AncVisit, "visit_date").all()
        dl = rng(Delivery, "delivery_date").all()
        ms = rng(MchService, "service_date").all()
        rows = [("ANC registrants (1st visit)", sum(1 for a in anc if a.visit_no == 1)),
                ("Total ANC visits", len(anc)),
                ("Deliveries", len(dl)),
                ("Spontaneous vaginal", sum(1 for d in dl if d.mode == "Spontaneous vaginal")),
                ("Assisted vaginal", sum(1 for d in dl if d.mode == "Assisted vaginal")),
                ("Caesarean sections", sum(1 for d in dl if d.mode == "Caesarean section")),
                ("Live births", sum(1 for d in dl if d.outcome == "Live birth")),
                ("Stillbirths", sum(1 for d in dl if d.outcome and "stillbirth" in d.outcome)),
                ("Low birth weight (<2.5 kg)", sum(1 for d in dl if d.birth_weight and d.birth_weight < 2.5)),
                ("PPH", sum(1 for d in dl if d.complications == "PPH")),
                ("Eclampsia / pre-eclampsia", sum(1 for d in dl if d.complications and "clampsia" in d.complications)),
                ("Referred out", sum(1 for d in dl if d.referred_out))]
        rows += [(k, n) for k, n in Counter(m.service for m in ms).most_common()]
        sec.append(("Maternal & child health", rows))
    if can_access("lab"):
        lab = rng(LabRequest, "request_date").all()
        sec.append(("Laboratory", [("Tests requested", len(lab)),
                                   ("Validated", sum(1 for x in lab if x.status == "Validated"))] +
                    Counter(x.section or "Other" for x in lab).most_common()))
    if can_access("imaging"):
        im = rng(ImagingExam, "exam_date").all()
        sec.append(("Imaging", [("Exams", len(im))] + Counter(x.modality for x in im).most_common()))
    if can_access("theatre"):
        th = rng(TheatreCase, "case_date").all()
        sec.append(("Theatre", [("Cases", len(th)), ("Emergency", sum(1 for x in th if x.urgency == "Emergency")),
                                ("Deaths", sum(1 for x in th if x.outcome == "Died"))]))
    if can_access("procedures"):
        pr = rng(ProcedureSession, "session_date").all()
        sec.append(("Procedures & sessions", [("Total", len(pr))] + Counter(x.service for x in pr).most_common(10)))
    if can_access("optical"):
        so = rng(SpectacleOrder, "order_date").all()
        sec.append(("Spectacle orders", [("Orders", len(so))] + Counter(x.status for x in so).most_common()))
    if can_access("occhealth"):
        om = rng(OccMedical, "exam_date").all()
        sec.append(("Occupational medicals", [("Medicals", len(om))] + Counter(x.fitness for x in om).most_common()))
    if can_access("billing"):
        inv = rng(Invoice, "invoice_date").filter(Invoice.status != "Cancelled").all()
        pays = (Payment.query.join(Invoice).filter(Invoice.facility_id == fid, Payment.paid_on >= start,
                                                   Payment.paid_on <= end).all())
        rows = [("Invoiced (GHS)", round(sum(i.total for i in inv), 2)),
                ("Collected (GHS)", round(sum(p.amount for p in pays), 2)),
                ("Outstanding on these invoices (GHS)", round(sum(i.balance for i in inv), 2))]
        by_payer = Counter()
        for i in inv:
            by_payer[i.payer] += i.total
        rows += [(f"Invoiced - {k}", round(v, 2)) for k, v in by_payer.most_common()]
        nh = [i for i in inv if i.payer == "NHIS"]
        rows += [("NHIS claims - not submitted", sum(1 for i in nh if i.claim_status in (None, "Not submitted"))),
                 ("NHIS claims - submitted", sum(1 for i in nh if i.claim_status == "Submitted")),
                 ("NHIS claims - paid", sum(1 for i in nh if i.claim_status == "Paid")),
                 ("NHIS claims - rejected", sum(1 for i in nh if i.claim_status == "Rejected"))]
        sec.append(("Finance", rows))
    if can_access("patients"):
        newp = Patient.for_facility(fid).filter(Patient.created_at >= start, Patient.created_at <= end + timedelta(days=1)).count()
        sec.insert(0, ("Registration", [("New patients registered", newp)]))
    return sec


@bp.route("/reports", methods=["GET", "POST"])
@login_required
@require("reports")
def index():
    fac = current_facility()
    period = request.values.get("period") or current_period(-1)
    try:
        start, end = quarter_bounds(period)
    except Exception:
        period = current_period(-1)
        start, end = quarter_bounds(period)
    if request.method == "POST":
        db.session.add(ReportSubmission(facility_id=fac.id, period=period, submitted_on=date.today(),
                                        submitted_to=request.form.get("submitted_to"),
                                        reference=request.form.get("reference"), notes=request.form.get("notes")))
        audit("submit", "report", None, period)
        db.session.commit()
        flash(f"{period} return logged as submitted. This keeps the HeFRA 3-monthly data check green.", "success")
        return redirect(url_for("reports.index", period=period))
    sections = build(fac, start, end)
    if request.args.get("export") == "csv":
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow([fac.name, f"Quarterly return {period}", f"{start} to {end}"])
        w.writerow(["Section", "Indicator", "Value"])
        for title, rows in sections:
            for k, v in rows:
                w.writerow([title, k, v])
        return Response(buf.getvalue(), mimetype="text/csv",
                        headers={"Content-Disposition": f"attachment; filename=return_{period}.csv"})
    periods = [current_period(-i) for i in range(0, 8)]
    subs = ReportSubmission.for_facility(fac.id).filter_by(period=period).all()
    return render_template("reports.html", sections=sections, period=period, periods=periods, start=start,
                           end=end, subs=subs, printing=request.args.get("print") == "1")
