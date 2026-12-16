"""Demo data: a network of dummy facilities, staff accounts and records.

Everything created here is marked `is_demo`, so demo facilities only ever see each other, and
`remove_demo()` deletes all of it without touching real facilities.

Seeding runs in small steps (one group of facilities per step) so each step fits easily inside one
web request on Vercel; the admin console calls the steps one after another.
"""
import random
from datetime import date, datetime, timedelta

from .models import (db, Facility, User, Staff, Equipment, Document, Licence, Ward, Patient, Visit, Service,
                     StockItem, StockBatch, StockMove, Invoice, InvoiceLine, Payment, SafetyLog, AncVisit, Delivery,
                     Admission, LabRequest, MchService, ChecklistResponse, ImagingExam, TheatreCase, ProcedureSession,
                     SpectacleOrder, Company, OccMedical, CareNote, MedAdmin, ReportSubmission, UpgradeRequest,
                     AuditLog, Referral, Ambulance, AmbulanceRequest, Prescription, PrescriptionItem, Notification)
from .standards import TYPES

DEMO_PASSWORD = "demo1234"

FIRST_F = ["Akosua", "Efua", "Adwoa", "Ama", "Afia", "Abena", "Esi", "Akua", "Yaa", "Adjoa", "Mansa", "Naa", "Dzifa",
           "Fatima", "Amina", "Selorm", "Enyonam", "Mawusi"]
FIRST_M = ["Kwame", "Kojo", "Yaw", "Kwesi", "Kofi", "Fiifi", "Kwabena", "Kwaku", "Nii", "Selase", "Ibrahim",
           "Abdul", "Sena", "Edem", "Elikem", "Mohammed"]
LAST = ["Mensah", "Owusu", "Asante", "Boateng", "Addo", "Quaye", "Tetteh", "Ofori", "Lamptey", "Agyeman", "Darko",
        "Appiah", "Osei", "Amoah", "Nkrumah", "Adjei", "Sowah", "Kpodo", "Agbeko", "Alhassan", "Abubakar", "Danso"]
DX = [("Uncomplicated malaria", "Malaria", "Fever, headache, body pains", "Artemether-lumefantrine 80/480mg bd x3d"),
      ("URTI", "Upper respiratory tract infection", "Cough and catarrh", "Paracetamol, steam inhalation"),
      ("Essential hypertension", "Hypertension", "Headache, dizziness", "Amlodipine 10mg daily"),
      ("Acute gastroenteritis", "Diarrhoeal disease", "Watery stools x3 days", "ORS, zinc"),
      ("Type 2 diabetes", "Diabetes", "Review", "Metformin 500mg bd"),
      ("UTI", "Urinary tract infection", "Dysuria, frequency", "Ciprofloxacin 500mg bd x5d"),
      ("Pregnancy - ANC", "Pregnancy-related", "Routine ANC", "Ferrous sulphate, folic acid"),
      ("Anaemia", "Anaemia", "Weakness, pallor", "Ferrous sulphate 200mg tds"),
      ("Skin infection", "Skin disease", "Itchy rash", "Antifungal cream"),
      ("Peptic ulcer disease", "Gastritis / PUD", "Epigastric pain", "Omeprazole 20mg bd")]
DRUGS = [("Artemether-Lumefantrine", "80/480mg", 38), ("Paracetamol", "500mg", 1), ("Amoxicillin", "500mg", 2.5),
         ("Metformin", "500mg", 1.5), ("Amlodipine", "10mg", 2), ("Ciprofloxacin", "500mg", 3), ("ORS sachet", "", 3),
         ("Ibuprofen", "400mg", 1), ("Lisinopril", "10mg", 2.2), ("Salbutamol inhaler", "100mcg", 45),
         ("Ferrous sulphate", "200mg", 1), ("Omeprazole", "20mg", 2)]


def _rnd(n):
    return random.Random(1000 + n)


def _user(f, name, email, role):
    if User.query.filter_by(email=email).first():
        return
    u = User(facility_id=f.id, name=name, email=email, role=role)
    u.set_password(DEMO_PASSWORD)
    db.session.add(u)


def _facility(**kw):
    f = Facility(is_demo=True, listed=True, active=True, nhis_provider=True, **kw)
    db.session.add(f)
    db.session.flush()
    return f


def _staff(f, td, rnd, counts, in_charge=None):
    for cadre, n in counts.items():
        for i in range(n):
            sex = rnd.choice(["Female", "Male"])
            name = f"{rnd.choice(FIRST_F if sex == 'Female' else FIRST_M)} {rnd.choice(LAST)}"
            if cadre in ("medical_doctor", "specialist"):
                name = "Dr. " + name
            db.session.add(Staff(facility_id=f.id, full_name=name, sex=sex, cadre=cadre, active=True,
                                 licence_expiry=td + timedelta(days=rnd.randint(-20, 500)),
                                 qualification_date=td - timedelta(days=365 * rnd.randint(2, 15)),
                                 is_in_charge=(in_charge == cadre and i == 0), employment="Full-time"))


def _stock(f, td, rnd, names=None, qty_hi=600, allow_zero=True):
    out = []
    for nm, st, price in DRUGS:
        if names and nm not in names:
            continue
        it = StockItem(facility_id=f.id, name=nm, strength=st, price=price, category="Drug", reorder_level=50,
                       listed=True, prescription_only=nm in ("Amoxicillin", "Ciprofloxacin", "Metformin",
                                                             "Amlodipine", "Lisinopril"))
        db.session.add(it)
        out.append(it)
    db.session.flush()
    batches = []
    for it in out:
        q = rnd.choice([0, 30, 120, 300, qty_hi] if allow_zero else [80, 150, 300, qty_hi]) if names is None else rnd.choice([40, 150, qty_hi])
        if q:
            b = StockBatch(item_id=it.id, batch_no=f"B{rnd.randint(1000, 9999)}", qty=q, unit_cost=round(it.price * .6, 2),
                           expiry=td + timedelta(days=rnd.choice([70, 300, 520])), supplier="Demo Wholesale Ltd")
            db.session.add(b)
            batches.append((it, b, q))
    db.session.flush()
    for it, b, q in batches:
        db.session.add(StockMove(facility_id=f.id, item_id=it.id, batch_id=b.id, qty=q, reason="Received", by="Demo"))
    return out


def _services(f):
    svc = [Service(facility_id=f.id, name="Consultation (new)", category="Consultation", price=80, nhis_tariff=24),
           Service(facility_id=f.id, name="Consultation (review)", category="Consultation", price=50, nhis_tariff=18),
           Service(facility_id=f.id, name="Malaria RDT", category="Laboratory", price=30, nhis_tariff=10),
           Service(facility_id=f.id, name="Full blood count", category="Laboratory", price=70, nhis_tariff=25),
           Service(facility_id=f.id, name="Admission per day", category="Admission / bed", price=150, nhis_tariff=60)]
    db.session.add_all(svc)
    db.session.flush()
    return svc


def _activity(f, td, rnd, n_pat, n_vis, prefix, clinician, wards=(), svc=None, n_inv=10):
    """Patients, consultations with vitals, lab tests, invoices and current admissions."""
    pts = []
    for i in range(n_pat):
        sex = rnd.choice(["Female", "Male"])
        p = Patient(facility_id=f.id, first_name=rnd.choice(FIRST_F if sex == "Female" else FIRST_M),
                    last_name=rnd.choice(LAST), sex=sex, dob=td - timedelta(days=rnd.randint(300, 75 * 365)),
                    phone=f"02{rnd.choice([4, 0, 5, 7])}{rnd.randint(1000000, 9999999)}",
                    nhis_no=str(rnd.randint(10000000, 99999999)) if rnd.random() < .62 else None,
                    nhis_expiry=td + timedelta(days=rnd.randint(-40, 320)),
                    address=f"{f.town or ''}".strip() or None,
                    allergies=rnd.choice([None] * 8 + ["Penicillin", "Sulfa drugs"]),
                    created_at=datetime.utcnow() - timedelta(days=rnd.randint(0, 220), hours=rnd.randint(0, 12)))
        db.session.add(p)
        pts.append(p)
    db.session.flush()
    for p in pts:
        p.hospital_no = f"{prefix}{p.id:05d}"
    for i in range(n_vis):
        p = rnd.choice(pts)
        d, cat, comp, tx = rnd.choice(DX)
        if cat == "Pregnancy-related" and p.sex != "Female":
            d, cat, comp, tx = DX[0]
        db.session.add(Visit(facility_id=f.id, patient_id=p.id,
                             visit_date=td - timedelta(days=int(rnd.triangular(0, 120, 0))),
                             visit_type=rnd.choice(["New", "New", "Review", "Review", "Emergency"]), complaint=comp,
                             diagnosis=d, diagnosis_category=cat, treatment=tx,
                             outcome=rnd.choice(["Treated"] * 8 + ["Referred", "Admitted"]),
                             payer="NHIS" if p.nhis_no else rnd.choice(["Cash", "Cash", "Private insurance"]),
                             clinician=clinician, temperature=round(rnd.uniform(36.2, 39.4), 1),
                             bp=f"{rnd.randint(100, 170)}/{rnd.randint(60, 105)}", pulse=rnd.randint(64, 118),
                             weight=round(rnd.uniform(12, 95), 1)))
    for i in range(max(3, n_vis // 8)):
        p = rnd.choice(pts)
        test, sec, res = rnd.choice([("Malaria RDT", "Rapid test", "Positive (P. falciparum)"),
                                     ("Malaria RDT", "Rapid test", "Negative"), ("Full blood count", "Haematology", "Hb 10.4"),
                                     ("Fasting blood sugar", "Chemistry", "7.8"), ("Urine R/E", "Urinalysis", "Leucocytes ++")])
        done = rnd.random() < .8
        db.session.add(LabRequest(facility_id=f.id, patient_id=p.id, test=test, section=sec,
                                  request_date=td - timedelta(days=rnd.randint(0, 60)),
                                  status="Validated" if done else "Requested", result=res if done else None,
                                  unit="g/dL" if test == "Full blood count" else ("mmol/L" if "sugar" in test else None),
                                  validated_by="Lab scientist" if done else None))
    used = set()
    for w, occ in wards:
        for b in range(occ):
            cand = [p for p in pts if p.id not in used]
            if not cand:
                break
            p = rnd.choice(cand)
            used.add(p.id)
            d = rnd.choice(DX)[0]
            db.session.add(Admission(facility_id=f.id, patient_id=p.id, ward_id=w.id, bed_no=f"{w.name[:1]}{b + 1}",
                                     admitted_on=td - timedelta(days=rnd.randint(0, 6)), diagnosis=d,
                                     admitted_by=clinician))
    if svc:
        invs = []
        for i in range(n_inv):
            p = rnd.choice(pts)
            inv = Invoice(facility_id=f.id, patient_id=p.id, invoice_date=td - timedelta(days=int(rnd.triangular(0, 150, 0))),
                          payer="NHIS" if p.nhis_no else "Cash", created_by="Cashier",
                          claim_status="Submitted" if p.nhis_no and rnd.random() < .5 else (
                              "Not submitted" if p.nhis_no else None))
            db.session.add(inv)
            invs.append(inv)
        db.session.flush()
        for inv in invs:
            inv.number = f"{prefix}-{inv.invoice_date:%y%m}-{inv.id:05d}"
            total = 0
            for s in rnd.sample(svc, rnd.randint(1, 3)):
                price = s.nhis_tariff if inv.payer == "NHIS" else s.price
                db.session.add(InvoiceLine(invoice_id=inv.id, description=s.name, service_id=s.id, qty=1,
                                           unit_price=price, amount=price))
                total += price
            inv.total = total
            r = rnd.random()
            if r < .7:
                db.session.add(Payment(invoice_id=inv.id, amount=total, method=rnd.choice(["Cash", "Mobile money", "Card"]),
                                       paid_on=inv.invoice_date))
                inv.paid, inv.status = total, "Paid"
            elif r < .85:
                part = round(total / 2, 2)
                db.session.add(Payment(invoice_id=inv.id, amount=part, method="Mobile money", paid_on=inv.invoice_date))
                inv.paid, inv.status = part, "Part-paid"
    return pts


def _wards(f, spec):
    ws = []
    for name, beds in spec:
        w = Ward(facility_id=f.id, name=name, ward_type=name, beds=beds)
        db.session.add(w)
        ws.append(w)
    db.session.flush()
    return ws


def _ambulances(f, n, rnd):
    for i in range(n):
        db.session.add(Ambulance(facility_id=f.id, call_sign=f"{f.name.split()[0]} Amb {i + 1}",
                                 reg_no=f"G{rnd.choice('ERTW')} {rnd.randint(1000, 9999)}-2{i}",
                                 kind=["Advanced life support", "Basic life support", "Patient transport"][i % 3],
                                 status="Available" if i == 0 else rnd.choice(["Available", "On call"]),
                                 phone=f.phone, crew="EMT + driver", equipment="Oxygen, stretcher, AED, suction"))


def _compliance_bits(f, td, rnd):
    db.session.add(Licence(facility_id=f.id, licence_no=f"OC/{rnd.randint(1000, 9999)}", licence_type="Long-term",
                           issue_date=td - timedelta(days=300), expiry_date=td + timedelta(days=rnd.randint(-30, 400)),
                           retention_fee_due=td + timedelta(days=rnd.randint(10, 200))))
    for code in ("block_plan", "business_reg", "waste_plan"):
        db.session.add(Document(facility_id=f.id, doc_type=code, ref_no=f"REF-{code[:3].upper()}",
                                issue_date=td - timedelta(days=300), filename="demo.pdf"))
    db.session.add(Document(facility_id=f.id, doc_type="fire_cert", ref_no="GNFS-DEMO",
                            issue_date=td - timedelta(days=300), expiry_date=td + timedelta(days=rnd.randint(-10, 200)),
                            filename="demo.pdf"))
    for i, name in enumerate(TYPES[f.type_code].get("equipment", [])[:10]):
        if i % 3 == 2:
            continue
        db.session.add(Equipment(facility_id=f.id, name=name, required_item=name, quantity=1, status="Functional",
                                 next_service_due=td + timedelta(days=rnd.randint(-20, 200))))
    db.session.add(SafetyLog(facility_id=f.id, log_type="fire_inspection", log_date=td - timedelta(days=rnd.randint(30, 200)),
                             description="Extinguishers inspected and tagged", recorded_by="Facility manager"))


# ------------------------------------------------------------------ steps
def step_clinic():
    """Demo Family Clinic: the fully worked example, with an account for each role."""
    if Facility.query.filter_by(name="Demo Family Clinic", is_demo=True).first():
        return "Demo Family Clinic already exists"
    from .compliance import manual_key
    from .network import ensure_sample_register
    ensure_sample_register()
    td, rnd = date.today(), _rnd(1)
    f = _facility(name="Demo Family Clinic", type_code="clinic", ownership="Private", region="Greater Accra",
                  district="Ledzokuku Municipal", address="Demo Street, Teshie", town="Teshie", lat=5.5878, lng=-0.1032,
                  phone="030 000 0000", email="info@demofamilyclinic.example", invoice_prefix="DFC", patient_prefix="DFC",
                  specialties="General medicine,Obstetrics & gynaecology,Laboratory services",
                  about="Family clinic in Teshie with OPD, maternity care and a small laboratory.")
    for name, email, role in [("Demo Owner", "demo@phocus.local", "owner"),
                              ("Dr. Ama Mensah", "doctor@phocus.local", "clinician"),
                              ("Kofi Boateng", "nurse@phocus.local", "nurse"),
                              ("Abena Asare", "records@phocus.local", "records"),
                              ("Grace Tetteh", "cashier@phocus.local", "cashier"),
                              ("Yaw Darko", "lab@phocus.local", "lab"),
                              ("Mercy Quaye", "compliance@phocus.local", "compliance")]:
        _user(f, name, email, role)
    S = lambda **k: db.session.add(Staff(facility_id=f.id, active=True, **k))
    S(full_name="Dr. Ama Mensah", sex="Female", cadre="medical_doctor", council="MDC", pin="MDC/RN/04512",
      licence_expiry=td + timedelta(days=200), qualification_date=td - timedelta(days=365 * 9), is_in_charge=True,
      employment="Full-time")
    S(full_name="Kofi Boateng", sex="Male", cadre="professional_nurse", council="N&MC", pin="RGN 88231",
      licence_expiry=td + timedelta(days=40), qualification_date=td - timedelta(days=365 * 4))
    S(full_name="Esi Owusu", sex="Female", cadre="midwife", council="N&MC", pin="RM 55120",
      licence_expiry=td - timedelta(days=12), qualification_date=td - timedelta(days=365 * 6))
    S(full_name="Yaw Darko", sex="Male", cadre="lab_technician", council="AHPC", pin="AHPC/MLT/3301",
      licence_expiry=td + timedelta(days=300), qualification_date=td - timedelta(days=365 * 3))
    S(full_name="Abena Asare", sex="Female", cadre="records_officer")
    for i, name in enumerate(TYPES["clinic"]["equipment"]):
        if i % 4 == 3:
            continue
        db.session.add(Equipment(facility_id=f.id, name=name, required_item=name, quantity=1,
                                 status="Faulty" if i == 6 else "Functional",
                                 next_service_due=td + timedelta(days=rnd.randint(-20, 200))))
    for code, exp in [("block_plan", None), ("site_approval", None), ("epa", td + timedelta(days=45)),
                      ("waste_plan", None), ("business_reg", None), ("fire_cert", td - timedelta(days=5)),
                      ("waste_contract", td + timedelta(days=150))]:
        db.session.add(Document(facility_id=f.id, doc_type=code, ref_no=f"REF-{code[:3].upper()}",
                                issue_date=td - timedelta(days=300), expiry_date=exp, filename="demo.pdf"))
    db.session.add(Licence(facility_id=f.id, licence_no="OC/GA/2025/0187", licence_type="Long-term",
                           issue_date=td - timedelta(days=300), expiry_date=td + timedelta(days=65),
                           retention_fee_due=td + timedelta(days=20)))
    db.session.add_all([SafetyLog(facility_id=f.id, log_type="fire_inspection", log_date=td - timedelta(days=150),
                                  description="All 4 extinguishers inspected and tagged by GNFS", recorded_by="Abena Asare"),
                        SafetyLog(facility_id=f.id, log_type="waste", log_date=td - timedelta(days=6),
                                  description="Zoomlion collection: 3 bags clinical waste, 1 sharps box",
                                  recorded_by="Kofi Boateng")])
    for label, st in [("Information desk", "yes"), ("Washable floors with floor drains", "yes"),
                      ("Parking area", "partial"), ("Dispensary", "yes")]:
        db.session.add(ChecklistResponse(facility_id=f.id, item_key=manual_key("premises", label), status=st,
                                         checked_by="Demo Owner"))
    svc = _services(f)
    db.session.add(Service(facility_id=f.id, name="Normal delivery", category="Procedure", price=900, nhis_tariff=350))
    _stock(f, td, rnd, names=["Artemether-Lumefantrine", "Paracetamol", "Amoxicillin", "ORS sachet",
                              "Ferrous sulphate", "Metformin"])
    obs, fw, mw = _wards(f, [("Observation", 2), ("Female ward", 6), ("Male ward", 4)])
    pts = _activity(f, td, rnd, 60, 260, "DFC", "Dr. Ama Mensah", wards=[(fw, 4), (mw, 2), (obs, 1)], svc=svc, n_inv=40)
    women = [p for p in pts if p.sex == "Female"][:6]
    for j, p in enumerate(women):
        p.dob = td - timedelta(days=365 * (22 + j * 3))
        for v in range(1, 4):
            db.session.add(AncVisit(facility_id=f.id, patient_id=p.id, visit_no=v, gestation_weeks=12 + v * 8,
                                    visit_date=td - timedelta(days=100 - v * 28), bp="118/76",
                                    edd=td + timedelta(days=60 + j * 10)))
    db.session.add(Delivery(facility_id=f.id, patient_id=women[0].id, delivery_date=td - timedelta(days=20),
                            mode="Spontaneous vaginal", outcome="Live birth", baby_sex="Male", birth_weight=3.1,
                            apgar_5min=9, attendant="Esi Owusu", complications="None"))
    db.session.add(MchService(facility_id=f.id, patient_id=women[1].id, service="Family planning",
                              detail="Implant (Jadelle)", next_due=td + timedelta(days=365 * 3)))
    db.session.commit()
    return "Demo Family Clinic with 7 staff accounts"


def step_hospital():
    if Facility.query.filter_by(name="Coastline Regional Hospital", is_demo=True).first():
        return "Coastline Regional Hospital already exists"
    td, rnd = date.today(), _rnd(2)
    f = _facility(name="Coastline Regional Hospital", type_code="secondary_hospital", ownership="Government",
                  region="Greater Accra", district="Ledzokuku Municipal", town="Teshie Nungua", lat=5.5952, lng=-0.0868,
                  emergency_24h=True, phone="030 2574354", address="Coastal Road, Teshie Nungua", invoice_prefix="CRH",
                  patient_prefix="CRH", about="Regional referral hospital with a 24-hour emergency unit, ICU and specialist clinics.")
    for name, email, role in [("Dr. Kwabena Adjei", "hospital@phocus.local", "owner"),
                              ("Dr. Selorm Agbeko", "hospital.doctor@phocus.local", "clinician"),
                              ("Naa Sowah", "hospital.nurse@phocus.local", "nurse"),
                              ("Edem Kpodo", "hospital.records@phocus.local", "records")]:
        _user(f, name, email, role)
    _staff(f, td, rnd, dict(medical_doctor=14, specialist=6, physician_assistant=4, professional_nurse=48, midwife=22,
                            lab_scientist=6, pharmacist=3, radiographer=2), in_charge="medical_doctor")
    ws = _wards(f, [("Emergency", 10), ("Maternity", 24), ("Paediatric", 20), ("Medical", 30), ("Surgical", 28), ("ICU", 6)])
    svc = _services(f)
    _stock(f, td, rnd)
    _compliance_bits(f, td, rnd)
    _ambulances(f, 2, rnd)
    _activity(f, td, rnd, 140, 420, "CRH", "Dr. Selorm Agbeko",
              wards=list(zip(ws, [7, 19, 12, 26, 21, 5])), svc=svc, n_inv=60)
    db.session.commit()
    return "Coastline Regional Hospital with 4 staff accounts"


ACCRA = [
    ("Harbourview General Hospital", "primary_hospital", "Private", 5.6145, -0.0720, "Nungua", "Krowor Municipal",
     False, [("Male", 14, 9), ("Female", 16, 10), ("Maternity", 10, 6), ("Children", 8, 3)],
     dict(medical_doctor=5, professional_nurse=18, midwife=8, physician_assistant=2), 1, "harbourview@phocus.local"),
    ("St. Ama Mission Hospital", "primary_hospital", "CHAG", 5.5600, -0.1560, "La", "La Dade Kotopon Municipal",
     True, [("General", 40, 31), ("Maternity", 16, 15)], dict(medical_doctor=4, professional_nurse=22, midwife=10), 1,
     "stama@phocus.local"),
    ("Palmgrove Health Centre", "health_centre", "Government", 5.6050, -0.0610, "Nungua", "Krowor Municipal",
     False, [("Observation", 6, 2), ("Maternity", 4, 1)], dict(physician_assistant=2, professional_nurse=6, midwife=4), 0,
     "palmgrove@phocus.local"),
    ("Lagoon Maternity Home", "maternity_home", "Private", 5.5830, -0.1120, "Teshie", "Ledzokuku Municipal",
     False, [("Lying-in", 6, 2)], dict(midwife=3), 0, "lagoon@phocus.local"),
    ("Bright Eyes Eye Clinic", "eye_clinic", "Private", 5.5690, -0.1480, "Labadi", "La Dade Kotopon Municipal",
     False, [], dict(specialist=1, medical_doctor=1, professional_nurse=2), 0, "brighteyes@phocus.local"),
]
REGIONAL = [
    ("Kumasi Hilltop Hospital", "primary_hospital", "Private", "Ashanti", "Kumasi Metropolitan", "Kumasi", 6.6885, -1.6244,
     True, [("General", 30, 22), ("Maternity", 12, 8)], dict(medical_doctor=6, professional_nurse=20, midwife=8), 1,
     "kumasi@phocus.local"),
    ("Garden City Medical Centre", "clinic", "Private", "Ashanti", "Kumasi Metropolitan", "Adum", 6.6940, -1.6200,
     False, [("Observation", 4, 1)], dict(medical_doctor=2, professional_nurse=5), 0, "gardencity@phocus.local"),
    ("Northern Star Health Centre", "health_centre", "Government", "Northern", "Tamale Metropolitan", "Tamale",
     9.4034, -0.8424, False, [("Observation", 8, 4), ("Maternity", 6, 3)],
     dict(physician_assistant=2, professional_nurse=7, midwife=5), 1, "tamale@phocus.local"),
    ("Volta Riverside Maternity", "maternity_home", "Private", "Volta", "Ho Municipal", "Ho", 6.6008, 0.4713,
     False, [("Lying-in", 8, 3)], dict(midwife=4), 0, "ho@phocus.local"),
    ("Cape Coast Lighthouse Clinic", "clinic", "Private", "Central", "Cape Coast Metropolitan", "Cape Coast",
     5.1053, -1.2466, False, [], dict(medical_doctor=1, professional_nurse=4), 0, "capecoast@phocus.local"),
    ("Sunyani Grace Hospital", "primary_hospital", "CHAG", "Bono", "Sunyani Municipal", "Sunyani", 7.3349, -2.3123,
     True, [("General", 36, 25), ("Maternity", 14, 9), ("Children", 10, 6)],
     dict(medical_doctor=5, professional_nurse=24, midwife=9), 2, "sunyani@phocus.local"),
    ("Harbour City Diagnostic Centre", "diag_ultrasound", "Private", "Western", "Sekondi Takoradi Metropolitan",
     "Takoradi", 4.8975, -1.7600, False, [], dict(radiographer=2, professional_nurse=1), 0, "takoradi@phocus.local"),
]


def _light(rows, seed, region=None):
    td = date.today()
    made = 0
    for row in rows:
        if region is None:
            name, tc, own, lat, lng, town, dist, er, wards, staff, ambs, email = row
            reg = "Greater Accra"
        else:
            name, tc, own, reg, dist, town, lat, lng, er, wards, staff, ambs, email = row
        if tc not in TYPES or Facility.query.filter_by(name=name, is_demo=True).first():
            continue
        rnd = _rnd(seed + made)
        pre = "".join(w[0] for w in name.split()[:3]).upper()
        f = _facility(name=name, type_code=tc, ownership=own, region=reg, district=dist, town=town, lat=lat, lng=lng,
                      emergency_24h=er, phone=f"03{rnd.randint(0, 9)} {rnd.randint(100000, 999999)}",
                      address=f"{town}", invoice_prefix=pre, patient_prefix=pre)
        _user(f, f"{name.split()[0]} Administrator", email, "owner")
        _staff(f, td, rnd, staff, in_charge=next(iter(staff)))
        ws = _wards(f, [(w, b) for w, b, _ in wards])
        svc = _services(f)
        _compliance_bits(f, td, rnd)
        _ambulances(f, ambs, rnd)
        _activity(f, td, rnd, 30, 70, pre, "Clinician", wards=list(zip(ws, [o for _, _, o in wards])), svc=svc, n_inv=12)
        made += 1
    db.session.commit()
    return made


def step_accra():
    return f"{_light(ACCRA, 30)} more Greater Accra facilities"


def step_regions():
    return f"{_light(REGIONAL, 60, region=True)} facilities in other regions"


def step_pharmacies():
    td = date.today()
    made = 0
    for name, tc, lat, lng, town, dist, reg, email, staff_email in [
            ("Sunrise Community Pharmacy", "pharmacy", 5.5865, -0.1005, "Teshie", "Ledzokuku Municipal", "Greater Accra",
             "pharmacy@phocus.local", "pharmacy.staff@phocus.local"),
            ("Goodhealth Pharmacy", "pharmacy", 5.6080, -0.0700, "Nungua", "Krowor Municipal", "Greater Accra",
             "goodhealth@phocus.local", None),
            ("Mama Esi Chemical Shop", "otcms", 5.5920, -0.0950, "Teshie", "Ledzokuku Municipal", "Greater Accra",
             "mamaesi@phocus.local", None),
            ("Adum Central Pharmacy", "pharmacy", 6.6920, -1.6230, "Adum", "Kumasi Metropolitan", "Ashanti",
             "adumpharmacy@phocus.local", None),
            ("Takoradi Harbour Pharmacy", "pharmacy", 4.8990, -1.7570, "Takoradi", "Sekondi Takoradi Metropolitan",
             "Western", "takoradipharmacy@phocus.local", None)]:
        if Facility.query.filter_by(name=name, is_demo=True).first():
            continue
        rnd = _rnd(90 + made)
        f = _facility(name=name, type_code=tc, ownership="Private", region=reg, district=dist, town=town, lat=lat,
                      lng=lng, phone=f"024 {rnd.randint(1000000, 9999999)}", invoice_prefix="PH", patient_prefix="PH")
        _user(f, "Pharm. Adjoa Tetteh" if "Sunrise" in name else f"{name.split()[0]} Pharmacist", email, "owner")
        if staff_email:
            _user(f, "Kwaku Danso", staff_email, "pharmacy")
        db.session.add(Staff(facility_id=f.id, full_name="Pharm. Adjoa Tetteh" if "Sunrise" in name else "Pharmacist",
                             cadre="pharmacist" if tc == "pharmacy" else "otc_seller", active=True, is_in_charge=True,
                             licence_expiry=td + timedelta(days=250)))
        names = None if tc == "pharmacy" else ["Paracetamol", "ORS sachet", "Ibuprofen", "Artemether-Lumefantrine"]
        if name == "Goodhealth Pharmacy":
            names = [d[0] for d in DRUGS if d[0] not in ("Ciprofloxacin", "Metformin")]
        _stock(f, td, rnd, names=names, allow_zero="Sunrise" not in name)
        _compliance_bits(f, td, rnd)
        made += 1
    db.session.commit()
    return f"{made} pharmacies with stock"


def step_activity():
    """Referrals, ambulance requests, e-prescriptions and notifications between the demo facilities."""
    if Referral.query.join(Facility, Referral.from_facility_id == Facility.id).filter(Facility.is_demo.is_(True)).first():
        return "Network activity already exists"
    from .network import snapshot, dumps
    td, rnd = date.today(), _rnd(200)
    F = {f.name: f for f in Facility.query.filter_by(is_demo=True).all()}
    clinic, hosp, pharm = F.get("Demo Family Clinic"), F.get("Coastline Regional Hospital"), F.get("Sunrise Community Pharmacy")
    if not (clinic and hosp and pharm):
        return "Skipped: core demo facilities missing"
    cpts = Patient.query.filter_by(facility_id=clinic.id).order_by(Patient.id).limit(40).all()
    now = datetime.utcnow()

    def ref(frm, to, p, urg, spec, st, reason, hours, counter=None, to_name=None):
        r = Referral(from_facility_id=frm.id, to_facility_id=to.id if to else None, to_name=to_name,
                     patient_id=p.id if p and p.facility_id == frm.id else None,
                     patient_name=p.full_name if p else "Kojo Asante",
                     snapshot=dumps(snapshot(p, ["demographics", "allergies", "visits", "labs"]) if p and p.facility_id == frm.id
                                    else {"patient": {"name": "Kojo Asante", "sex": "Male", "age": 34, "phone": "0241234567"}}),
                     urgency=urg, specialty=spec, reason=reason, summary="Vitals monitored; first-line treatment started.",
                     consent=True, status=st, created_by="Dr. Ama Mensah" if frm is clinic else "Clinician",
                     counter_note=counter, created_at=now - timedelta(hours=hours), updated_at=now - timedelta(hours=hours // 2))
        db.session.add(r)
        db.session.flush()
        r.code = f"REF-{td:%y%m}-{r.id:04d}"
        return r

    r1 = ref(clinic, hosp, cpts[0], "Urgent", "Obstetrics & gynaecology", "Sent",
             "G2P1 at 36 weeks with BP 160/105 and proteinuria. Suspected pre-eclampsia.", 3)
    ref(clinic, hosp, cpts[1], "Emergency", "Emergency care", "Accepted",
        "Severe malaria with prostration and Hb 6.1 g/dL. Needs transfusion.", 30)
    ref(clinic, hosp, cpts[2], "Routine", "Internal medicine", "Completed",
        "Poorly controlled type 2 diabetes despite metformin 1g bd.", 80,
        counter="Reviewed at diabetic clinic. Added gliclazide 80mg bd. Review at your clinic in 4 weeks.")
    if F.get("Lagoon Maternity Home"):
        ref(F["Lagoon Maternity Home"], hosp, None, "Emergency", "Obstetrics & gynaecology", "Arrived",
            "Prolonged second stage of labour, foetal distress.", 6)
    if F.get("Bright Eyes Eye Clinic"):
        ref(clinic, F["Bright Eyes Eye Clinic"], cpts[3], "Routine", "Ophthalmology", "Declined",
            "Gradual loss of vision, suspected cataract.", 120)
    ref(clinic, None, cpts[4], "Routine", "Radiology / imaging", "Completed", "Abdominal ultrasound.", 200,
        to_name="Accra Coast Diagnostic Centre")
    back = ref(hosp, clinic, None, "Routine", "General medicine", "Sent",
               "Discharged after appendicectomy. Please do wound review and remove sutures on day 10.", 2)
    db.session.add(Notification(facility_id=clinic.id, kind="referral", title=f"Routine referral from {hosp.name}",
                                body="Kojo Asante: wound review", href=f"/referrals/{back.id}"))
    db.session.add(Notification(facility_id=hosp.id, kind="referral", title=f"Urgent referral from {clinic.name}",
                                body=f"{cpts[0].full_name}: suspected pre-eclampsia", href=f"/referrals/{r1.id}"))
    if F.get("Sunyani Grace Hospital") and F.get("Kumasi Hilltop Hospital"):
        ref(F["Sunyani Grace Hospital"], F["Kumasi Hilltop Hospital"], None, "Urgent", "General surgery", "Accepted",
            "Strangulated inguinal hernia.", 10)
    # pharmacy -> facility referral
    ref(pharm, clinic, None, "Urgent", "General medicine", "Sent",
        "Customer with BP 185/112 and headache asking for painkillers. Please assess.", 1)
    # ambulance requests
    amb = Ambulance.query.filter_by(facility_id=hosp.id).first()
    if amb:
        db.session.add(AmbulanceRequest(ambulance_id=amb.id, owner_facility_id=hosp.id, from_facility_id=clinic.id,
                                        patient_name=cpts[1].full_name, condition="Severe malaria, Hb 6.1",
                                        pickup="Demo Family Clinic, Teshie", destination=hosp.name, urgency="Emergency",
                                        contact_phone=clinic.phone, status="Completed", created_by="Dr. Ama Mensah",
                                        created_at=now - timedelta(hours=29)))
    if F.get("Harbourview General Hospital"):
        a2 = Ambulance.query.filter_by(facility_id=F["Harbourview General Hospital"].id).first()
        if a2:
            db.session.add(AmbulanceRequest(ambulance_id=a2.id, owner_facility_id=a2.facility_id,
                                            from_facility_id=F["Lagoon Maternity Home"].id if F.get("Lagoon Maternity Home") else clinic.id,
                                            patient_name="Mother in labour", condition="Foetal distress",
                                            pickup="Lagoon Maternity Home", destination=hosp.name, urgency="Emergency",
                                            contact_phone="024 0000000", status="Requested", created_by="Midwife",
                                            created_at=now - timedelta(minutes=40)))
    # e-prescriptions
    for i, (st, items, dx) in enumerate([
            ("Sent", [("Artemether-Lumefantrine 80/480mg", "1 tab", "Twice daily (bd)", "3 days", 6),
                      ("Paracetamol 500mg", "2 tabs", "Three times daily (tds)", "3 days", 18)], "Uncomplicated malaria"),
            ("Sent", [("Omeprazole 20mg", "1 cap", "Twice daily (bd)", "14 days", 28)], "Peptic ulcer disease"),
            ("Accepted", [("Amlodipine 10mg", "1 tab", "Once daily", "30 days", 30),
                          ("Lisinopril 10mg", "1 tab", "Once daily", "30 days", 30)], "Essential hypertension"),
            ("Ready", [("Metformin 500mg", "1 tab", "Twice daily (bd)", "30 days", 60)], "Type 2 diabetes"),
            ("Dispensed", [("Amoxicillin 500mg", "1 cap", "Three times daily (tds)", "5 days", 15)], "Acute otitis media")]):
        p = cpts[10 + i]
        x = Prescription(from_facility_id=clinic.id, pharmacy_id=pharm.id, patient_id=p.id, patient_name=p.full_name,
                         snapshot=dumps(snapshot(p, ["demographics", "allergies", "visits"])), prescriber="Dr. Ama Mensah",
                         diagnosis=dx, consent=True, status=st, created_at=now - timedelta(hours=2 + i * 20),
                         updated_at=now - timedelta(hours=1 + i * 10))
        for d, dose, fq, dur, q in items:
            x.items.append(PrescriptionItem(drug=d, dose=dose, frequency=fq, duration=dur, qty=q,
                                            supplied_qty=q if st == "Dispensed" else None))
        db.session.add(x)
        db.session.flush()
        x.code = f"RX-{td:%y%m}-{x.id:04d}"
    db.session.add(Notification(facility_id=pharm.id, kind="rx", title=f"New e-prescription from {clinic.name}",
                                body="2 new orders waiting", href="/pharmacy/orders"))
    # pharmacy sales history so its dashboard has numbers
    items = StockItem.query.filter_by(facility_id=pharm.id).all()
    for d in range(14):
        for k in range(rnd.randint(2, 6)):
            it = rnd.choice(items)
            q = rnd.randint(1, 20)
            inv = Invoice(facility_id=pharm.id, walk_in_name="Walk-in customer", invoice_date=td - timedelta(days=d),
                          payer="Cash", created_by="Pharmacy", total=round(it.price * q, 2), paid=round(it.price * q, 2),
                          status="Paid")
            db.session.add(inv)
            db.session.flush()
            inv.number = f"PH-{inv.invoice_date:%y%m}-{inv.id:05d}"
            db.session.add(InvoiceLine(invoice_id=inv.id, description=it.name, stock_item_id=it.id, qty=q,
                                       unit_price=it.price, amount=inv.total))
            db.session.add(Payment(invoice_id=inv.id, amount=inv.total, method=rnd.choice(["Cash", "Mobile money"]),
                                   paid_on=inv.invoice_date))
            db.session.add(StockMove(facility_id=pharm.id, item_id=it.id, qty=-q, reason="Dispensed", by="Pharmacy",
                                     moved_at=datetime.combine(td - timedelta(days=d), datetime.min.time()) + timedelta(hours=10)))
    db.session.commit()
    return "Referrals, ambulance requests, e-prescriptions and pharmacy sales"


STEPS = [("Demo Family Clinic", step_clinic), ("Coastline Regional Hospital", step_hospital),
         ("Pharmacies", step_pharmacies), ("Greater Accra facilities", step_accra),
         ("Other regions", step_regions), ("Network activity", step_activity)]


def seed_all(echo=print):
    for label, fn in STEPS:
        echo(f"{label}: {fn()}")


def demo_exists():
    return Facility.query.filter_by(is_demo=True).first() is not None


def demo_accounts():
    rows = (db.session.query(User, Facility).join(Facility, User.facility_id == Facility.id)
            .filter(Facility.is_demo.is_(True)).order_by(Facility.id, User.id).all())
    return rows


def remove_demo():
    """Delete every demo facility and everything that belongs to it."""
    fids = [f.id for f in Facility.query.filter_by(is_demo=True).all()]
    if not fids:
        return 0

    def ids(model, *conds):
        return [r[0] for r in db.session.query(model.id).filter(*conds).all()]

    inv = ids(Invoice, Invoice.facility_id.in_(fids))
    items = ids(StockItem, StockItem.facility_id.in_(fids))
    rx = ids(Prescription, Prescription.from_facility_id.in_(fids) | Prescription.pharmacy_id.in_(fids))
    refs = ids(Referral, Referral.from_facility_id.in_(fids) | Referral.to_facility_id.in_(fids))
    ambs = ids(Ambulance, Ambulance.facility_id.in_(fids))
    q = lambda m, cond: m.query.filter(cond).delete(synchronize_session=False)
    if inv:
        q(InvoiceLine, InvoiceLine.invoice_id.in_(inv))
        q(Payment, Payment.invoice_id.in_(inv))
    if rx:
        q(PrescriptionItem, PrescriptionItem.prescription_id.in_(rx))
        q(Prescription, Prescription.id.in_(rx))
    q(AmbulanceRequest, AmbulanceRequest.owner_facility_id.in_(fids) | AmbulanceRequest.from_facility_id.in_(fids)
      | (AmbulanceRequest.ambulance_id.in_(ambs or [0])) | (AmbulanceRequest.referral_id.in_(refs or [0])))
    if refs:
        q(Referral, Referral.id.in_(refs))
    q(Notification, Notification.facility_id.in_(fids))
    q(StockMove, StockMove.facility_id.in_(fids))
    if items:
        q(StockMove, StockMove.item_id.in_(items))
        q(StockBatch, StockBatch.item_id.in_(items))
    for m in (Invoice, Admission, AncVisit, Delivery, MchService, LabRequest, ImagingExam, TheatreCase, ProcedureSession,
              SpectacleOrder, OccMedical, CareNote, MedAdmin, Visit, Company, Ward, StockItem, Service, Patient,
              Staff, Equipment, Document, Licence, SafetyLog, ChecklistResponse, ReportSubmission, UpgradeRequest,
              Ambulance):
        q(m, m.facility_id.in_(fids))
    q(AuditLog, AuditLog.facility_id.in_(fids))
    q(User, User.facility_id.in_(fids) & User.is_platform_admin.isnot(True))
    User.query.filter(User.facility_id.in_(fids)).update({"facility_id": None}, synchronize_session=False)
    q(Facility, Facility.id.in_(fids))
    db.session.commit()
    return len(fids)
