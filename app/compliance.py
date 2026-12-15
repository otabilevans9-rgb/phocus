"""
Standards readiness engine.

evaluate(facility) checks the facility's own records against the rules for its type in
standards.py and returns sections of items, each pass / warn / fail / na, plus a score.
Items marked auto are computed from data; the rest are confirmed by staff on the checklist.
"""
from datetime import date, timedelta
from .models import (Licence, Document, Staff, Equipment, SafetyLog, ChecklistResponse,
                     ReportSubmission, Ward, ImagingExam, StockItem, StockBatch, Facility)
from .standards import (TYPES, CADRES, DOC_TYPES, SAFETY_ITEMS, GENERAL_DOCS, required_documents,
                          parse_addons)

PASS, WARN, FAIL, NA = "pass", "warn", "fail", "na"


def current_licence(fid):
    """The current operating certificate: newest one not marked superseded."""
    return (Licence.for_facility(fid).filter(Licence.superseded.isnot(True))
            .order_by(Licence.issue_date.desc().nullslast(), Licence.expiry_date.desc().nullslast(),
                      Licence.id.desc()).first())


def _item(key, label, status, detail="", auto=True, link=None):
    return {"key": key, "label": label, "status": status, "detail": detail, "auto": auto, "link": link}


def manual_key(section, label):
    return f"{section}::{label}"[:300]


def _manual(responses, section, label, link=None):
    key = manual_key(section, label)
    r = responses.get(key)
    if not r:
        return _item(key, label, FAIL, "Not yet confirmed", auto=False, link=link)
    st = {"yes": PASS, "partial": WARN, "no": FAIL, "na": NA}.get(r.status, FAIL)
    detail = f"{ {'yes': 'Confirmed', 'partial': 'Partly in place', 'no': 'Not in place', 'na': 'Not applicable'}.get(r.status, '') }"
    if r.checked_on:
        detail += f" on {r.checked_on:%d %b %Y}"
    if r.checked_by:
        detail += f" by {r.checked_by}"
    if r.note:
        detail += f" - {r.note}"
    return _item(key, label, st, detail.strip(), auto=False, link=link)


def evaluate(fac: Facility, type_code=None, addons=None):
    """type_code lets you preview the facility against another type (upgrade planning);
    addons defaults to the facility's active add-on service units."""
    t = TYPES[type_code or fac.type_code]
    addons = parse_addons(fac.addons) if addons is None else addons
    fid = fac.id
    td = date.today()
    responses = {r.item_key: r for r in ChecklistResponse.for_facility(fid).all()}
    staff = Staff.for_facility(fid).filter_by(active=True).all()
    wards = Ward.for_facility(fid).all()
    has_wards = any((w.beds or 0) > 0 for w in wards)
    sections = []

    # ---------------------------------------------------------------- operating certificate
    items = []
    lic = current_licence(fid)
    if not lic:
        items.append(_item("lic", "Valid operating certificate on record", FAIL,
                           "No operating certificate recorded. Add it under Operating certificates.",
                           link="/r/certificates/new"))
    else:
        days = (lic.expiry_date - td).days if lic.expiry_date else None
        if days is None:
            items.append(_item("lic", "Valid operating certificate on record", WARN, "Expiry date not recorded",
                               link="/r/certificates"))
        elif days < 0:
            items.append(_item("lic", "Valid operating certificate on record", FAIL,
                               f"Operating certificate {lic.licence_no} expired {lic.expiry_date:%d %b %Y}", link="/r/certificates"))
        elif days <= 90:
            items.append(_item("lic", "Valid operating certificate on record", WARN,
                               f"{lic.licence_type} certificate {lic.licence_no} expires in {days} days "
                               f"({lic.expiry_date:%d %b %Y}) - start renewal", link="/r/certificates"))
        else:
            items.append(_item("lic", "Valid operating certificate on record", PASS,
                               f"{lic.licence_type} certificate {lic.licence_no}, valid to {lic.expiry_date:%d %b %Y}",
                               link="/r/certificates"))
        if lic.retention_fee_due:
            if lic.retention_paid:
                items.append(_item("ret", "Annual renewal fee paid", PASS, "Marked paid", link="/r/certificates"))
            elif lic.retention_fee_due < td:
                items.append(_item("ret", "Annual renewal fee paid", FAIL,
                                   f"Was due {lic.retention_fee_due:%d %b %Y}", link="/r/certificates"))
            else:
                items.append(_item("ret", "Annual renewal fee paid", WARN,
                                   f"Due {lic.retention_fee_due:%d %b %Y}", link="/r/certificates"))
    items.append(_manual(responses, "licence", "Operating certificate displayed where the public can see it"))
    sections.append({"key": "licence", "title": "Operating certificate", "items": items})

    # ------------------------------------------------------- in charge
    items = []
    ic = t["in_charge"]
    in_charge = [s for s in staff if s.is_in_charge]
    if not in_charge:
        items.append(_item("ic", ic["label"], FAIL,
                           "No staff member is marked as practitioner in charge", link="/r/staff"))
    else:
        s = in_charge[0]
        problems, warns = [], []
        if s.cadre not in ic["cadres"]:
            problems.append(f"{s.full_name} is recorded as {CADRES.get(s.cadre, (s.cadre,))[0]}; "
                            f"the requirements need " + " / ".join(CADRES[c][0] for c in ic["cadres"]))
        if ic["years"]:
            if s.years_qualified is None:
                warns.append("date qualified not recorded, so experience can't be checked")
            elif s.years_qualified < ic["years"]:
                problems.append(f"{s.years_qualified} yrs post-qualification; needs {ic['years']}+")
        if not s.licence_valid:
            problems.append(f"council registration expired {s.licence_expiry:%d %b %Y}")
        elif s.licence_expiry and (s.licence_expiry - td).days <= 60:
            warns.append(f"council registration expires {s.licence_expiry:%d %b %Y}")
        if not s.pin:
            warns.append("council PIN not recorded")
        if len(in_charge) > 1:
            warns.append(f"{len(in_charge)} staff are marked in charge - the requirements expect one named practitioner")
        st = FAIL if problems else (WARN if warns else PASS)
        detail = "; ".join(problems + warns) or f"{s.full_name}, {s.years_qualified or '?'} yrs, PIN {s.pin}"
        items.append(_item("ic", ic["label"], st, detail, link=f"/r/staff/{s.id}/edit"))
    sections.append({"key": "in_charge", "title": "Practitioner in charge", "items": items})

    # ------------------------------------------------------------ staffing
    items = []
    for i, rule in enumerate(t["staff"]):
        pool = [s for s in staff if s.cadre in rule["cadres"] and (not rule.get("sex") or s.sex == rule["sex"])]
        valid = [s for s in pool if s.licence_valid]
        expired = len(pool) - len(valid)
        n = len(valid)
        detail = f"{n} of {rule['min']} required"
        if expired:
            detail += f" ({expired} more with expired registrations not counted)"
        st = PASS if n >= rule["min"] else FAIL
        items.append(_item(f"staff{i}", rule["label"], st, detail, link="/r/staff"))
    # every registered practitioner's council registration must be current
    licensed = [s for s in staff if CADRES.get(s.cadre, ("", ""))[1]]
    expired = [s for s in licensed if not s.licence_valid]
    soon = [s for s in licensed if s.licence_valid and s.licence_expiry and (s.licence_expiry - td).days <= 60]
    nopin = [s for s in licensed if not s.pin]
    if not licensed:
        items.append(_item("lic_all", "All practitioners' council registrations are current", FAIL,
                           "No registered practitioners recorded", link="/r/staff"))
    else:
        st = FAIL if expired else (WARN if (soon or nopin) else PASS)
        bits = []
        if expired:
            bits.append("expired: " + ", ".join(s.full_name for s in expired[:5]))
        if soon:
            bits.append("expiring within 60 days: " + ", ".join(s.full_name for s in soon[:5]))
        if nopin:
            bits.append("no PIN recorded: " + ", ".join(s.full_name for s in nopin[:5]))
        items.append(_item("lic_all", "All practitioners' council registrations are current", st,
                           "; ".join(bits) or f"{len(licensed)} practitioners, all current", link="/r/staff"))
    foreign = [s for s in staff if s.non_ghanaian]
    if foreign:
        bad = [s for s in foreign if not s.work_permit_expiry or s.work_permit_expiry < td]
        items.append(_item("permits", "Valid work permits for non-Ghanaian staff", FAIL if bad else PASS,
                           ("missing / expired: " + ", ".join(s.full_name for s in bad)) if bad
                           else f"{len(foreign)} permits current", link="/r/staff"))
    sections.append({"key": "staffing", "title": "Staffing", "items": items})

    # ----------------------------------------------------------- documents
    items = []
    docs = Document.for_facility(fid).all()
    by_type = {}
    for d in docs:
        cur = by_type.get(d.doc_type)
        if not cur or (d.expiry_date or date.max) > (cur.expiry_date or date.max):
            by_type[d.doc_type] = d
    for code in required_documents(t, has_wards=has_wards, has_xray=fac.has_xray):
        label, expires = DOC_TYPES[code]
        d = by_type.get(code)
        if not d:
            items.append(_item(f"doc_{code}", label, FAIL, "Not uploaded", link=f"/r/documents/new?doc_type={code}"))
            continue
        if d.expiry_date and d.expiry_date < td:
            items.append(_item(f"doc_{code}", label, FAIL, f"Expired {d.expiry_date:%d %b %Y}",
                               link=f"/r/documents/{d.id}/edit"))
        elif d.expiry_date and (d.expiry_date - td).days <= 60:
            items.append(_item(f"doc_{code}", label, WARN, f"Expires {d.expiry_date:%d %b %Y}",
                               link=f"/r/documents/{d.id}/edit"))
        elif not d.filename:
            items.append(_item(f"doc_{code}", label, WARN, "Recorded but no copy uploaded",
                               link=f"/r/documents/{d.id}/edit"))
        elif expires and not d.expiry_date:
            items.append(_item(f"doc_{code}", label, WARN, "On file - add the expiry date for reminders",
                               link=f"/r/documents/{d.id}/edit"))
        else:
            items.append(_item(f"doc_{code}", label, PASS,
                               "On file" + (f", valid to {d.expiry_date:%d %b %Y}" if d.expiry_date else ""),
                               link=f"/r/documents/{d.id}/edit"))
    sections.append({"key": "documents", "title": "Documents & permits", "items": items})

    # ---------------------------------------------------- premises (manual)
    items = [_manual(responses, "premises", p) for p in t["premises"]]
    if t["obs_beds"] or t["min_beds"]:
        obs = sum((w.beds or 0) for w in wards if w.ward_type == "Observation")
        total = sum((w.beds or 0) for w in wards)
        if t["obs_beds"]:
            items.append(_item("obs_beds", f"Observation ward with at least {t['obs_beds']} beds",
                               PASS if obs >= t["obs_beds"] else FAIL,
                               f"{obs} observation beds recorded", link="/r/wards"))
        if t["min_beds"]:
            items.append(_item("min_beds", f"At least {t['min_beds']} beds",
                               PASS if total >= t["min_beds"] else FAIL,
                               f"{total} beds recorded across {len(wards)} wards", link="/r/wards"))
    sections.append({"key": "premises", "title": "Premises & infrastructure", "items": items})

    # ----------------------------------------------------------- equipment
    items = []
    eq = Equipment.for_facility(fid).all()
    for i, name in enumerate(t["equipment"]):
        rows = [e for e in eq if e.required_item == name]
        ok = sum((e.quantity or 1) for e in rows if e.status == "Functional")
        if ok:
            items.append(_item(f"eq{i}", name, PASS, f"{ok} functional", link="/r/equipment"))
        elif rows:
            items.append(_item(f"eq{i}", name, WARN, "Recorded but not functional: " +
                               ", ".join(e.status for e in rows), link="/r/equipment"))
        else:
            items.append(_item(f"eq{i}", name, FAIL, "Not in equipment register",
                               link="/r/equipment/new?required_item=" + name))
    overdue = [e for e in eq if e.next_service_due and e.next_service_due < td and e.status != "Decommissioned"]
    items.append(_item("eq_service", "Equipment preventive maintenance up to date",
                       WARN if overdue else PASS,
                       ("overdue: " + ", ".join(e.name for e in overdue[:6])) if overdue else
                       "No overdue services", link="/r/equipment"))
    if t["workload"]:
        w = t["workload"]
        n = ImagingExam.for_facility(fid).filter(ImagingExam.modality == w["modality"],
                                                 ImagingExam.exam_date >= td - timedelta(days=30)).count()
        items.append(_item("workload", f"Workload of at least {w['per_month']} {w['modality']} exams per month",
                           PASS if n >= w["per_month"] else WARN, f"{n} in the last 30 days",
                           link="/r/imaging"))
    sections.append({"key": "equipment", "title": "Equipment", "items": items})

    # ---------------------------------------------------- safety & records
    items = []

    def last(log_type):
        return (SafetyLog.for_facility(fid).filter_by(log_type=log_type)
                .order_by(SafetyLog.log_date.desc()).first())
    fi = last("fire_inspection")
    if fi and (td - fi.log_date).days <= 183:
        items.append(_item("fire_insp", "Fire equipment inspected / tagged within the last 6 months", PASS,
                           f"Last inspection {fi.log_date:%d %b %Y}", link="/r/safety?f=fire_inspection"))
    else:
        items.append(_item("fire_insp", "Fire equipment inspected / tagged within the last 6 months", FAIL,
                           f"Last inspection {fi.log_date:%d %b %Y}" if fi else "No inspection logged",
                           link="/r/safety/new?log_type=fire_inspection"))
    fd = last("fire_drill")
    items.append(_item("fire_drill", "Fire drill held and recorded (last 12 months)",
                       PASS if fd and (td - fd.log_date).days <= 365 else FAIL,
                       f"Last drill {fd.log_date:%d %b %Y}" if fd else "No drill logged",
                       link="/r/safety/new?log_type=fire_drill"))
    wl = last("waste")
    items.append(_item("waste_log", "Waste tracking log kept (entry in last 31 days)",
                       PASS if wl and (td - wl.log_date).days <= 31 else WARN,
                       f"Last entry {wl.log_date:%d %b %Y}" if wl else "No waste log entries",
                       link="/r/safety/new?log_type=waste"))
    for s in SAFETY_ITEMS:
        if s.startswith("Operating certificate displayed"):
            continue
        items.append(_manual(responses, "safety", s))
    sections.append({"key": "safety", "title": "Safety, biosafety & waste", "items": items})

    items = []
    age_days = (td - fac.created_at.date()).days if fac.created_at else 999
    sub = ReportSubmission.for_facility(fid).order_by(ReportSubmission.submitted_on.desc()).first()
    if sub and (td - sub.submitted_on).days <= 100:
        items.append(_item("quarterly", "Health service data submitted every 3 months", PASS,
                           f"Last: {sub.period}, submitted {sub.submitted_on:%d %b %Y}", link="/r/submissions"))
    elif not sub and age_days < 120:
        items.append(_item("quarterly", "Health service data submitted every 3 months", NA,
                           "New on the system - first quarterly return not yet due", link="/reports"))
    else:
        items.append(_item("quarterly", "Health service data submitted every 3 months", FAIL,
                           f"Last: {sub.period} on {sub.submitted_on:%d %b %Y}" if sub else "No submission logged",
                           link="/reports"))
    for s in ["Building and equipment preventive maintenance schedule",
              "Equipment, inspection and patient examination records kept"]:
        items.append(_manual(responses, "records", s))
    sections.append({"key": "records", "title": "Schedules & records", "items": items})

    if t["checks"]:
        sections.append({"key": "other", "title": f"Other {t['name']} requirements",
                         "items": [_manual(responses, "other", c) for c in t["checks"]]})

    # ------------------------------------------------- add-on service units
    for code in addons:
        sections.append(_addon_section(code, staff, eq, by_type, responses, td))

    # ---------------------------------------------------------------- score
    weights = {PASS: 1.0, WARN: 0.5, FAIL: 0.0}
    total = got = 0
    for sec in sections:
        st = [i["status"] for i in sec["items"] if i["status"] != NA]
        sec["counts"] = {k: sum(1 for i in sec["items"] if i["status"] == k) for k in (PASS, WARN, FAIL, NA)}
        sec["score"] = round(100 * sum(weights[x] for x in st) / len(st)) if st else 100
        total += len(st)
        got += sum(weights[x] for x in st)
    score = round(100 * got / total) if total else 0
    gaps = [dict(i, section=s["title"]) for s in sections for i in s["items"] if i["status"] == FAIL]
    return {"type": t, "sections": sections, "score": score, "gaps": gaps,
            "counts": {k: sum(s["counts"][k] for s in sections) for k in (PASS, WARN, FAIL, NA)}}


def _addon_section(code, staff, eq, by_type, responses, td):
    a = TYPES[code]
    sk = f"addon_{code}"
    items = []
    ic = a["in_charge"]
    leads = [s for s in staff if s.cadre in ic["cadres"] and s.licence_valid and
             (not ic["years"] or (s.years_qualified or 0) >= ic["years"])]
    items.append(_item(f"{sk}_lead", f"Unit lead: {ic['label']}", PASS if leads else FAIL,
                       ", ".join(s.full_name for s in leads[:3]) if leads else
                       "No qualified practitioner with a current registration recorded for this unit", link="/r/staff"))
    for i, rule in enumerate(a["staff"]):
        n = sum(1 for s in staff if s.cadre in rule["cadres"] and s.licence_valid
                and (not rule.get("sex") or s.sex == rule["sex"]))
        items.append(_item(f"{sk}_st{i}", rule["label"], PASS if n >= rule["min"] else FAIL,
                           f"{n} of {rule['min']} required", link="/r/staff"))
    for d in a["documents"]:
        if d in GENERAL_DOCS:
            continue
        doc = by_type.get(d)
        ok = doc and (not doc.expiry_date or doc.expiry_date >= td)
        items.append(_item(f"{sk}_doc_{d}", DOC_TYPES[d][0], PASS if ok else FAIL,
                           ("On file" if ok else ("Expired" if doc else "Not uploaded")),
                           link=f"/r/documents/new?doc_type={d}"))
    for i, name in enumerate(a["equipment"]):
        n = sum((e.quantity or 1) for e in eq if e.required_item == name and e.status == "Functional")
        items.append(_item(f"{sk}_eq{i}", name, PASS if n else FAIL,
                           f"{n} functional" if n else "Not in equipment register",
                           link="/r/equipment/new?required_item=" + name))
    for p in a["premises"]:
        if p in ("Information desk", "Parking area"):
            continue
        items.append(_manual(responses, sk, p))
    for c in a["checks"]:
        items.append(_manual(responses, sk, c))
    return {"key": sk, "title": f"Add-on unit: {a['name']}", "items": items, "addon": code}


# ------------------------------------------------------------------- alerts
def alerts(fac):
    fid, td = fac.id, date.today()
    out = []

    def add(level, text, link):
        out.append({"level": level, "text": text, "link": link})

    lic = current_licence(fid)
    if not lic:
        add("danger", "No operating certificate recorded", "/r/certificates/new")
    elif lic.expiry_date:
        d = (lic.expiry_date - td).days
        if d < 0:
            add("danger", f"Operating certificate {lic.licence_no} expired {lic.expiry_date:%d %b %Y}", "/r/certificates")
        elif d <= 90:
            add("warning", f"Operating certificate expires in {d} days - begin renewal", "/r/certificates")
    if lic and lic.retention_fee_due and not lic.retention_paid and (lic.retention_fee_due - td).days <= 30:
        add("warning", f"Annual renewal fee due {lic.retention_fee_due:%d %b %Y}", "/r/certificates")

    for d in Document.for_facility(fid).filter(Document.expiry_date.isnot(None)).all():
        days = (d.expiry_date - td).days
        name = DOC_TYPES.get(d.doc_type, (d.doc_type,))[0]
        if days < 0:
            add("danger", f"{name} expired {d.expiry_date:%d %b %Y}", f"/r/documents/{d.id}/edit")
        elif days <= 90:
            add("warning", f"{name} expires in {days} days", f"/r/documents/{d.id}/edit")

    for s in Staff.for_facility(fid).filter_by(active=True).all():
        if s.licence_expiry:
            days = (s.licence_expiry - td).days
            if days < 0:
                add("danger", f"{s.full_name}'s council registration expired {s.licence_expiry:%d %b %Y}",
                    f"/r/staff/{s.id}/edit")
            elif days <= 60:
                add("warning", f"{s.full_name}'s council registration expires in {days} days", f"/r/staff/{s.id}/edit")
        if s.non_ghanaian and s.work_permit_expiry and (s.work_permit_expiry - td).days <= 60:
            add("warning", f"{s.full_name}'s work permit expires {s.work_permit_expiry:%d %b %Y}",
                f"/r/staff/{s.id}/edit")

    for e in Equipment.for_facility(fid).filter(Equipment.next_service_due.isnot(None)).all():
        if e.status == "Decommissioned":
            continue
        days = (e.next_service_due - td).days
        if days < 0:
            add("warning", f"{e.name} service overdue since {e.next_service_due:%d %b %Y}",
                f"/r/equipment/{e.id}/edit")
        elif days <= 14:
            add("info", f"{e.name} service due {e.next_service_due:%d %b %Y}", f"/r/equipment/{e.id}/edit")

    fi = (SafetyLog.for_facility(fid).filter_by(log_type="fire_inspection")
          .order_by(SafetyLog.log_date.desc()).first())
    if not fi or (td - fi.log_date).days > 160:
        add("warning", "Fire extinguisher inspection due (due every 6 months)",
            "/r/safety/new?log_type=fire_inspection")

    from sqlalchemy.orm import selectinload
    for it in StockItem.for_facility(fid).filter_by(active=True).options(selectinload(StockItem.batches)).all():
        oh = it.on_hand
        if it.reorder_level and oh <= it.reorder_level:
            add("info", f"Low stock: {it.name} ({oh} left, reorder at {it.reorder_level})", f"/stock/{it.id}")
        for b in it.batches:
            if b.qty > 0 and b.expiry:
                days = (b.expiry - td).days
                if days < 0:
                    add("danger", f"Expired stock on shelf: {it.name} batch {b.batch_no or ''} ({b.qty})",
                        f"/stock/{it.id}")
                elif days <= 90:
                    add("info", f"{it.name} batch {b.batch_no or ''} expires {b.expiry:%d %b %Y}", f"/stock/{it.id}")

    # quarterly return reminder: in the first month after a quarter ends
    q_end_months = {1: 12, 4: 3, 7: 6, 10: 9}
    if td.month in q_end_months:
        y = td.year - 1 if td.month == 1 else td.year
        period = f"{y}-Q{(q_end_months[td.month]) // 3}"
        done = ReportSubmission.for_facility(fid).filter_by(period=period).first()
        if not done:
            add("warning", f"Quarterly health data return for {period} is due", "/reports")
    order = {"danger": 0, "warning": 1, "info": 2}
    return sorted(out, key=lambda a: order[a["level"]])
