"""Referral network helpers: distance, capability, register status, ranking, record snapshots."""
import csv
import io
import json
import math
import re
from datetime import date, datetime, timedelta

from sqlalchemy import func

from .models import (db, Facility, Ward, Admission, Staff, RegisterEntry, Ambulance, StockItem, StockBatch,
                     Patient, Visit, LabRequest, Admission as Adm)
from .standards import TYPES, PHARMACY_TYPES
from .ghana_geo import REGIONS

SPECIALTIES = ["General medicine", "Emergency care", "General surgery", "Obstetrics & gynaecology", "Paediatrics",
               "Neonatal care (NICU)", "Internal medicine", "ICU / critical care", "Orthopaedics & trauma",
               "Ophthalmology", "ENT", "Dental & oral surgery", "Psychiatry / mental health", "Dermatology",
               "Cardiology", "Nephrology / dialysis", "Oncology", "Urology", "Neurology", "Radiology / imaging",
               "Laboratory services", "Physiotherapy & rehabilitation", "Blood transfusion", "Palliative care"]

# what a facility of each type can usually take, used when it hasn't listed specialties itself
TYPE_SPECIALTIES = {
    "chps": ["General medicine"],
    "health_centre": ["General medicine", "Obstetrics & gynaecology", "Laboratory services"],
    "clinic": ["General medicine", "Laboratory services"],
    "maternity_home": ["Obstetrics & gynaecology"],
    "primary_hospital": ["General medicine", "Emergency care", "General surgery", "Obstetrics & gynaecology",
                         "Paediatrics", "Laboratory services", "Radiology / imaging"],
    "secondary_hospital": ["General medicine", "Emergency care", "General surgery", "Obstetrics & gynaecology",
                           "Paediatrics", "Internal medicine", "Orthopaedics & trauma", "ICU / critical care",
                           "Laboratory services", "Radiology / imaging", "Blood transfusion"],
    "tertiary_hospital": SPECIALTIES[:],
    "psychiatric_clinic": ["Psychiatry / mental health"], "dental_clinic": ["Dental & oral surgery"],
    "eye_clinic": ["Ophthalmology"], "optometry_centre": ["Ophthalmology"], "optical_centre": ["Ophthalmology"],
    "ent_clinic": ["ENT"], "physiotherapy_centre": ["Physiotherapy & rehabilitation"],
    "occupational_health_centre": ["General medicine"], "nursing_home": ["Palliative care"],
    "laboratory": ["Laboratory services"],
}
for _k in TYPES:
    if _k.startswith("diag_"):
        TYPE_SPECIALTIES[_k] = ["Radiology / imaging"]

# rough capability tier of each type (higher = more complex care available)
TIER = {"tertiary_hospital": 5, "secondary_hospital": 4, "primary_hospital": 3, "health_centre": 2,
        "maternity_home": 2, "clinic": 2, "nursing_home": 1, "chps": 1}

DOCTOR_CADRES = {"medical_doctor", "specialist", "psychiatrist", "ophthalmologist", "ent_specialist", "occ_physician",
                 "radiologist", "dental_surgeon", "doctor_anaesthetist", "physician_assistant"}
NURSE_CADRES = {"professional_nurse", "nurse_practitioner", "midwife", "community_health_nurse", "mental_health_nurse",
                "ophthalmic_nurse", "ent_nurse", "occ_health_nurse"}
RADII = [10, 25, 50, 100]


def specialties_of(fac):
    return fac.specialty_list or TYPE_SPECIALTIES.get(fac.type_code, [])


def haversine(a_lat, a_lng, b_lat, b_lng):
    r = 6371.0
    p1, p2 = math.radians(a_lat), math.radians(b_lat)
    dp, dl = p2 - p1, math.radians(b_lng - a_lng)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def distance(a, b):
    if a and b and a.lat is not None and a.lng is not None and b.lat is not None and b.lng is not None:
        return round(haversine(a.lat, a.lng, b.lat, b.lng), 1)
    return None


def _district_key(d):
    return re.sub(r"\b(municipal|metropolitan|metro|district|assembly)\b", "", (d or "").lower()).strip()


def name_key(s):
    s = (s or "").lower().replace("&", " and ")
    s = re.sub(r"\b(the|limited|ltd|company)\b", " ", s)
    return re.sub(r"[^a-z0-9]", "", s)


# ------------------------------------------------------------------ register
def register_entries_for(facs):
    """{facility_id: RegisterEntry or None}. Uses the facility's own match, else an exact name match in its region."""
    ids = [f.register_entry_id for f in facs if f.register_entry_id]
    by_id = {e.id: e for e in RegisterEntry.query.filter(RegisterEntry.id.in_(ids)).all()} if ids else {}
    keys = {name_key(f.name) for f in facs if not f.register_entry_id}
    by_key = {}
    if keys:
        for e in RegisterEntry.query.filter(RegisterEntry.name_key.in_(list(keys))).all():
            by_key.setdefault(e.name_key, []).append(e)
    out = {}
    for f in facs:
        e = by_id.get(f.register_entry_id)
        if not e:
            cands = by_key.get(name_key(f.name), [])
            e = next((c for c in cands if (c.region or "").lower() == (f.region or "").lower()), None) or \
                (cands[0] if len(cands) == 1 else None)
        out[f.id] = e
    return out


def register_badge(entry):
    """(css class, text). The register is the regulator's public list of facilities."""
    if not entry:
        return "na", "Not on HeFRA register"
    if entry.valid:
        return "ok", f"HeFRA licensed · valid to {entry.expiry:%d %b %Y}"
    return "bad", "HeFRA licence expired" + (f" {entry.expiry:%d %b %Y}" if entry.expiry else "")


def register_is_sample():
    return RegisterEntry.query.filter_by(source="import").first() is None


SAMPLE_REGISTER = [
    # name, type, region, district, town, ownership, months to expiry (negative = expired)
    ("Demo Family Clinic", "Clinic", "Greater Accra", "Ledzokuku Municipal", "Teshie", "Private", 9),
    ("Coastline Regional Hospital", "Secondary Hospital", "Greater Accra", "Ledzokuku Municipal", "Teshie Nungua", "Government", 14),
    ("Harbourview General Hospital", "Primary Hospital", "Greater Accra", "Krowor Municipal", "Nungua", "Private", 5),
    ("St. Ama Mission Hospital", "Primary Hospital", "Greater Accra", "La Dade Kotopon Municipal", "La", "CHAG", 11),
    ("Lagoon Maternity Home", "Maternity Home", "Greater Accra", "Ledzokuku Municipal", "Teshie", "Private", -2),
    ("Palmgrove Health Centre", "Health Centre", "Greater Accra", "Krowor Municipal", "Nungua", "Government", 7),
    ("Sunrise Community Pharmacy", "Pharmacy", "Greater Accra", "Ledzokuku Municipal", "Teshie", "Private", 10),
    ("Goodhealth Pharmacy", "Pharmacy", "Greater Accra", "Krowor Municipal", "Nungua", "Private", 3),
    ("Bright Eyes Eye Clinic", "Eye Clinic", "Greater Accra", "La Dade Kotopon Municipal", "Labadi", "Private", 8),
    ("Accra Coast Diagnostic Centre", "Diagnostic Centre - Ultrasound", "Greater Accra", "Ledzokuku Municipal", "Teshie", "Private", 6),
    ("Tema Shore Polyclinic", "Primary Hospital", "Greater Accra", "Tema Metropolitan", "Tema", "Government", 12),
    ("Ashaiman Wellness Clinic", "Clinic", "Greater Accra", "Ashaiman Municipal", "Ashaiman", "Private", -5),
    ("Adenta Specialist Hospital", "Secondary Hospital", "Greater Accra", "Adentan Municipal", "Adenta", "Private", 15),
    ("Kumasi Hilltop Hospital", "Primary Hospital", "Ashanti", "Kumasi Metropolitan", "Kumasi", "Private", 9),
    ("Garden City Medical Centre", "Clinic", "Ashanti", "Kumasi Metropolitan", "Adum", "Private", 4),
    ("Cape Coast Lighthouse Clinic", "Clinic", "Central", "Cape Coast Metropolitan", "Cape Coast", "Private", 6),
    ("Northern Star Health Centre", "Health Centre", "Northern", "Tamale Metropolitan", "Tamale", "Government", 10),
    ("Volta Riverside Maternity", "Maternity Home", "Volta", "Ho Municipal", "Ho", "Private", -1),
    ("Sekondi Harbour Pharmacy", "Pharmacy", "Western", "Sekondi Takoradi Metropolitan", "Takoradi", "Private", 8),
    ("Sunyani Grace Hospital", "Primary Hospital", "Bono", "Sunyani Municipal", "Sunyani", "CHAG", 13),
]


def ensure_sample_register():
    """Fill the register with clearly-labelled sample rows until the real list is imported."""
    if RegisterEntry.query.first() is not None:
        return
    td = date.today()
    for name, t, reg, dist, town, own, months in SAMPLE_REGISTER:
        exp = td + timedelta(days=30 * months)
        db.session.add(RegisterEntry(name=name, name_key=name_key(name), ftype=t, region=reg, district=dist, town=town,
                                     ownership=own, issued=exp - timedelta(days=365), expiry=exp, source="sample"))
    db.session.commit()


REGION_NAMES = sorted(REGIONS.keys(), key=len, reverse=True)
OWNERSHIPS = ["PRIVATE", "GOVERNMENT", "CHAG", "QUASI", "QUASI-GOVERNMENT", "MISSION", "ISLAMIC", "AHMADIYYA",
              "NGO", "PUBLIC", "CHRISTIAN HEALTH ASSOCIATION OF GHANA", "FAITH BASED"]


def _parse_date(s):
    s = (s or "").strip()
    for fmt in ("%m/%d/%Y", "%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%d %b %Y", "%d %B %Y", "%m/%d/%y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    return None


def parse_register(text):
    """Accepts CSV (with a header row) or lines copied from the published PDF list.
    Returns a list of dicts: name, ftype, region, district, town, ownership, issued, expiry."""
    rows = []
    sample = text[:2000].lower()
    if "," in sample and ("name" in sample and ("region" in sample or "expiry" in sample)):
        rdr = csv.DictReader(io.StringIO(text))
        for r in rdr:
            r = {(k or "").strip().lower(): (v or "").strip() for k, v in r.items()}

            def pick(*names):
                for n in names:
                    for k, v in r.items():
                        if n in k and v:
                            return v
                return ""
            name = pick("name of facility", "facility name", "name")
            if not name:
                continue
            rows.append(dict(name=name, ftype=pick("type"), region=pick("region"), district=pick("district"),
                             town=pick("town", "location"), ownership=pick("ownership", "owner"),
                             issued=_parse_date(pick("date", "issued")), expiry=_parse_date(pick("expiry", "expires"))))
        return rows
    # free-text lines: "<no> <NAME> <TYPE> <REGION> <DISTRICT> <TOWN> <OWNERSHIP> [<date>] <expiry>"
    reg_re = "|".join(re.escape(r.upper()) for r in REGION_NAMES)
    own_re = "|".join(re.escape(o) for o in sorted(OWNERSHIPS, key=len, reverse=True))
    line_re = re.compile(rf"^\s*\d*\s*(?P<head>.+?)\s+(?P<region>{reg_re})\s+(?P<mid>.+?)\s+(?P<own>{own_re})\s+"
                         rf"(?P<dates>(\d{{1,2}}/\d{{1,2}}/\d{{2,4}}\s*)+)$", re.I)
    for line in text.splitlines():
        m = line_re.match(line.strip())
        if not m:
            continue
        dates = [_parse_date(d) for d in m.group("dates").split()]
        head = m.group("head").strip()
        # facility type is the tail of head: try known type names
        ftype = ""
        for t in sorted({t["name"].upper() for t in TYPES.values()} | {"HEALTH CENTRE", "CLINIC", "HOSPITAL",
                         "MATERNITY HOME", "PHARMACY", "BASIC IMAGING CENTRE", "DIAGNOSTIC CENTRE", "LABORATORY",
                         "CHPS", "POLYCLINIC", "EYE CLINIC", "DENTAL CLINIC"}, key=len, reverse=True):
            if head.upper().endswith(" " + t):
                ftype, head = t.title(), head[: -len(t)].strip()
                break
        mid = m.group("mid").split()
        # district names end in MUNICIPAL / METROPOLITAN / DISTRICT / NORTH ... ; town is the remainder
        district, town = " ".join(mid), ""
        for i in range(len(mid) - 1, 0, -1):
            if mid[i - 1].upper() in ("MUNICIPAL", "METROPOLITAN", "DISTRICT") or mid[i].upper() in ("MUNICIPAL",
                                                                                                    "METROPOLITAN"):
                cut = i if mid[i - 1].upper() in ("MUNICIPAL", "METROPOLITAN", "DISTRICT") else i + 1
                district, town = " ".join(mid[:cut]), " ".join(mid[cut:])
                break
        rows.append(dict(name=head.title(), ftype=ftype, region=m.group("region").title(), district=district.title(),
                         town=town.title(), ownership=m.group("own").title(),
                         issued=dates[0] if len(dates) > 1 else None, expiry=dates[-1]))
    return rows


def import_register(rows, replace=True):
    if replace:
        RegisterEntry.query.delete()
    for r in rows:
        db.session.add(RegisterEntry(name=r["name"][:250], name_key=name_key(r["name"]), ftype=r.get("ftype"),
                                     region=r.get("region"), district=r.get("district"), town=r.get("town"),
                                     ownership=r.get("ownership"), issued=r.get("issued"), expiry=r.get("expiry"),
                                     source="import"))
    db.session.commit()
    return len(rows)


# ------------------------------------------------------------------ capability
def capability(fac_ids):
    """Beds, occupied beds, staff counts per facility, in four grouped queries."""
    out = {i: dict(beds=0, occupied=0, staff=0, doctors=0, nurses=0, ambulances=0) for i in fac_ids}
    if not fac_ids:
        return out
    for fid, n in db.session.query(Ward.facility_id, func.coalesce(func.sum(Ward.beds), 0)) \
            .filter(Ward.facility_id.in_(fac_ids)).group_by(Ward.facility_id):
        out[fid]["beds"] = int(n or 0)
    for fid, n in db.session.query(Admission.facility_id, func.count(Admission.id)) \
            .filter(Admission.facility_id.in_(fac_ids), Admission.discharged_on.is_(None)).group_by(Admission.facility_id):
        out[fid]["occupied"] = int(n)
    for fid, cadre, n in db.session.query(Staff.facility_id, Staff.cadre, func.count(Staff.id)) \
            .filter(Staff.facility_id.in_(fac_ids), Staff.active.is_(True)).group_by(Staff.facility_id, Staff.cadre):
        out[fid]["staff"] += n
        if cadre in DOCTOR_CADRES:
            out[fid]["doctors"] += n
        elif cadre in NURSE_CADRES:
            out[fid]["nurses"] += n
    for fid, n in db.session.query(Ambulance.facility_id, func.count(Ambulance.id)) \
            .filter(Ambulance.facility_id.in_(fac_ids), Ambulance.listed.is_(True), Ambulance.status == "Available") \
            .group_by(Ambulance.facility_id):
        out[fid]["ambulances"] = int(n)
    for v in out.values():
        v["free"] = max(v["beds"] - v["occupied"], 0)
    return out


def coverage(me, cands, radius):
    """Keep facilities within a sensible distance of `me`.
    With map locations: within the radius. Without: same district, then same region."""
    out = []
    for f in cands:
        d = distance(me, f)
        if d is not None:
            if d <= radius:
                out.append((f, d, "distance"))
        elif _district_key(f.district) and _district_key(f.district) == _district_key(me.district):
            out.append((f, None, "district"))
        elif (me.lat is None or f.lat is None) and f.region and f.region == me.region:
            out.append((f, None, "region"))
    return out


def rank(me, kind="facility", radius=25, specialty="", q="", urgency="", limit=60):
    """Ranked directory of listed facilities near `me`. Returns list of dicts."""
    query = Facility.query.filter(Facility.active.is_(True), Facility.listed.is_(True), Facility.id != me.id,
                                  Facility.is_demo.is_(True) if me.is_demo else Facility.is_demo.isnot(True))
    if kind == "pharmacy":
        query = query.filter(Facility.type_code.in_(PHARMACY_TYPES))
    elif kind == "facility":
        query = query.filter(~Facility.type_code.in_(PHARMACY_TYPES))
    if q:
        query = query.filter(Facility.name.ilike(f"%{q}%") | Facility.town.ilike(f"%{q}%"))
    near = coverage(me, query.all(), radius)
    facs = [f for f, _, _ in near]
    caps = capability([f.id for f in facs])
    regs = register_entries_for(facs)
    rows = []
    for f, d, basis in near:
        c, e = caps[f.id], regs.get(f.id)
        specs = specialties_of(f)
        score, why = 50.0, []
        if specialty:
            if specialty in specs:
                score += 35
                why.append(f"offers {specialty.lower()}")
            else:
                score -= 30
        tier = TIER.get(f.type_code, 1)
        score += tier * 4
        score += min(c["free"], 30) * 0.8
        if c["free"]:
            why.append(f"{c['free']} free bed{'s' if c['free'] != 1 else ''}")
        score += min(c["doctors"], 20) * 1.2 + min(c["nurses"], 40) * 0.3
        if c["doctors"]:
            why.append(f"{c['doctors']} doctor{'s' if c['doctors'] != 1 else ''}")
        cls, _ = register_badge(e)
        score += {"ok": 12, "bad": -15, "na": -4}[cls]
        if urgency == "Emergency":
            score += 14 if f.emergency_24h else -10
            if f.emergency_24h:
                why.append("24-hour emergency")
        if d is not None:
            score -= d * (1.6 if urgency == "Emergency" else 0.7)
            why.append(f"{d} km away")
        else:
            score -= 6 if basis == "district" else 14
            why.append("same district" if basis == "district" else "same region")
        rows.append(dict(f=f, d=d, basis=basis, cap=c, reg=e, badge=register_badge(e), specs=specs,
                         score=round(score, 1), why=why, tier=tier, type_name=TYPES[f.type_code]["name"]))
    rows.sort(key=lambda r: -r["score"])
    top = max([r["score"] for r in rows] + [1])
    for r in rows:
        r["match"] = max(min(int(round(r["score"] / top * 100)), 100), 1) if top > 0 else 1
    return rows[:limit]


def unlisted_register(me, exclude_names, limit=12):
    """Facilities on the public register in my district that are not on the network (for letters)."""
    if not me.district:
        return []
    dk = _district_key(me.district)
    out = []
    for e in RegisterEntry.query.filter(RegisterEntry.region == me.region).limit(2000):
        if _district_key(e.district) == dk and e.name_key not in exclude_names and e.name_key != name_key(me.name):
            out.append(e)
    out.sort(key=lambda e: (not e.valid, e.name))
    return out[:limit]


# ------------------------------------------------------------------ pharmacy stock match
def stock_availability(pharm_ids, drug_names):
    """{pharmacy_id: {drug_lower: (item, on_hand)}} for listed items matching any drug name (prefix match)."""
    out = {p: {} for p in pharm_ids}
    if not pharm_ids or not drug_names:
        return out
    items = StockItem.query.filter(StockItem.facility_id.in_(pharm_ids), StockItem.active.is_(True),
                                   StockItem.listed.is_(True)).all()
    qty = dict(db.session.query(StockBatch.item_id, func.coalesce(func.sum(StockBatch.qty), 0))
               .filter(StockBatch.item_id.in_([i.id for i in items] or [0]), StockBatch.qty > 0,
                       (StockBatch.expiry.is_(None)) | (StockBatch.expiry >= date.today()))
               .group_by(StockBatch.item_id).all())
    for d in drug_names:
        dk = name_key(d.split()[0]) if d.split() else ""
        if not dk:
            continue
        for it in items:
            if name_key(it.name).startswith(dk) or dk.startswith(name_key(it.name)):
                cur = out[it.facility_id].get(d.lower())
                n = int(qty.get(it.id, 0))
                if not cur or n > cur[1]:
                    out[it.facility_id][d.lower()] = (it, n)
    return out


def match_item(pharmacy_id, drug):
    first = name_key((drug or "").split()[0]) if (drug or "").split() else ""
    if not first:
        return None
    for it in StockItem.for_facility(pharmacy_id).filter_by(active=True).all():
        if name_key(it.name).startswith(first):
            return it
    return None


# ------------------------------------------------------------------ record sharing
SHARE_PARTS = [("demographics", "Name, sex, age, phone, NHIS number"),
               ("allergies", "Allergies"),
               ("visits", "Last 3 consultations (complaint, vitals, diagnosis, treatment)"),
               ("labs", "Last 5 lab results"),
               ("admission", "Current admission (ward, diagnosis)")]


def snapshot(patient, parts):
    """What the patient agreed to share, frozen at the time of sending."""
    if not patient:
        return {}
    s = {}
    if "demographics" in parts or True:
        s["patient"] = dict(name=patient.full_name, sex=patient.sex, age=patient.age,
                            dob=patient.dob.isoformat() if patient.dob else None, phone=patient.phone,
                            nhis_no=patient.nhis_no, ghana_card=patient.ghana_card, folder=patient.hospital_no)
    if "allergies" in parts:
        s["allergies"] = patient.allergies or "None recorded"
    if "visits" in parts:
        vs = Visit.query.filter_by(facility_id=patient.facility_id, patient_id=patient.id) \
            .order_by(Visit.visit_date.desc(), Visit.id.desc()).limit(3).all()
        s["visits"] = [dict(date=v.visit_date.isoformat() if v.visit_date else "", complaint=v.complaint or "",
                            temp=v.temperature, bp=v.bp, pulse=v.pulse, weight=v.weight, diagnosis=v.diagnosis or "",
                            treatment=v.treatment or "") for v in vs]
    if "labs" in parts:
        ls = LabRequest.query.filter_by(facility_id=patient.facility_id, patient_id=patient.id) \
            .filter(LabRequest.result.isnot(None)).order_by(LabRequest.request_date.desc(), LabRequest.id.desc()).limit(5).all()
        s["labs"] = [dict(date=l.request_date.isoformat() if l.request_date else "", test=l.test, result=l.result,
                          unit=l.unit, range=l.reference_range) for l in ls]
    if "admission" in parts:
        a = Adm.query.filter_by(facility_id=patient.facility_id, patient_id=patient.id, discharged_on=None).first()
        if a:
            s["admission"] = dict(since=a.admitted_on.isoformat() if a.admitted_on else "",
                                  ward=a.ward.name if a.ward else "", diagnosis=a.diagnosis or "")
    return s


def dumps(d):
    return json.dumps(d, default=str)


def loads(s):
    try:
        return json.loads(s or "{}")
    except ValueError:
        return {}


def import_patient(fac, snap, prefix_fallback="PT"):
    """Create (or find) the patient in the receiving facility from a shared snapshot."""
    p = (snap or {}).get("patient") or {}
    if not p.get("name"):
        return None
    q = Patient.for_facility(fac.id)
    found = None
    if p.get("ghana_card"):
        found = q.filter_by(ghana_card=p["ghana_card"]).first()
    if not found and p.get("phone"):
        parts = p["name"].split()
        found = q.filter_by(phone=p["phone"]).filter(Patient.last_name == parts[-1]).first()
    if found:
        return found
    parts = p["name"].split()
    dob = None
    if p.get("dob"):
        try:
            dob = date.fromisoformat(p["dob"])
        except ValueError:
            pass
    np = Patient(facility_id=fac.id, first_name=parts[0], last_name=parts[-1] if len(parts) > 1 else "-",
                 other_names=" ".join(parts[1:-1]) or None, sex=p.get("sex"), dob=dob, phone=p.get("phone"),
                 nhis_no=p.get("nhis_no"), ghana_card=p.get("ghana_card"),
                 allergies=snap.get("allergies") if snap.get("allergies") not in (None, "None recorded") else None)
    db.session.add(np)
    db.session.flush()
    np.hospital_no = f"{fac.patient_prefix or prefix_fallback}{np.id:05d}"
    return np


def ref_code(prefix, n):
    return f"{prefix}-{date.today():%y%m}-{n:04d}"
