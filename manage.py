"""
Admin commands.

  python manage.py demo                 Create a demo clinic with sample data
                                        (sign in: demo@phocus.local / demo1234)
  python manage.py platform-admin EMAIL PASSWORD
                                        Create a platform admin who can see every facility's readiness
  python manage.py reset-password EMAIL NEWPASSWORD

To run these against your Vercel database: `vercel env pull .env.local` first (or put
DATABASE_URL=... in a .env file), then run the command as usual.
"""
import os
import random
import sys
from datetime import date, datetime, timedelta


def _load_env():
    """Read .env.local / .env (e.g. from `vercel env pull`) so commands can target the cloud database."""
    for fn in (".env.local", ".env"):
        if os.path.exists(fn):
            for line in open(fn, encoding="utf-8"):
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_env()

from app import create_app
from app.models import (db, Facility, User, Staff, Equipment, Document, Licence, Ward, Patient, Visit, Service,
                        StockItem, StockBatch, StockMove, Invoice, InvoiceLine, Payment, SafetyLog, AncVisit,
                        Delivery, Admission, LabRequest, MchService, ChecklistResponse)
from app.standards import TYPES
from app.compliance import manual_key


def demo():
    if User.query.filter_by(email="demo@phocus.local").first():
        print("Demo already exists: demo@phocus.local / demo1234")
        return
    td = date.today()
    rnd = random.Random(7)
    f = Facility(name="Demo Family Clinic", type_code="clinic", ownership="Private", region="Greater Accra",
                 district="Ledzokuku Municipal", address="Demo Street, Teshie", town="Teshie", lat=5.5878, lng=-0.1032,
                 emergency_24h=False, phone="030 000 0000",
                 nhis_provider=True, invoice_prefix="DFC", patient_prefix="DFC")
    db.session.add(f)
    db.session.flush()
    u = User(facility_id=f.id, name="Demo Owner", email="demo@phocus.local", role="owner")
    u.set_password("demo1234")
    db.session.add(u)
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
    items = TYPES["clinic"]["equipment"]
    for i, name in enumerate(items):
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
    obs = Ward(facility_id=f.id, name="Observation", ward_type="Observation", beds=2)
    fw = Ward(facility_id=f.id, name="Female ward", ward_type="Female", beds=6)
    mw = Ward(facility_id=f.id, name="Male ward", ward_type="Male", beds=4)
    db.session.add_all([obs, fw, mw])
    db.session.add_all([SafetyLog(facility_id=f.id, log_type="fire_inspection", log_date=td - timedelta(days=150),
                                  description="All 4 extinguishers inspected and tagged by GNFS", recorded_by="Abena Asare"),
                        SafetyLog(facility_id=f.id, log_type="waste", log_date=td - timedelta(days=6),
                                  description="Zoomlion collection: 3 bags clinical waste, 1 sharps box",
                                  recorded_by="Kofi Boateng")])
    for i, (label, st) in enumerate([("Information desk", "yes"), ("Washable floors with floor drains", "yes"),
                                     ("Parking area", "partial"), ("Dispensary", "yes")]):
        db.session.add(ChecklistResponse(facility_id=f.id, item_key=manual_key("premises", label), status=st,
                                         checked_by="Demo Owner"))
    svc = [Service(facility_id=f.id, name="Consultation (new)", category="Consultation", price=80, nhis_tariff=24),
           Service(facility_id=f.id, name="Consultation (review)", category="Consultation", price=50, nhis_tariff=18),
           Service(facility_id=f.id, name="Malaria RDT", category="Laboratory", price=30, nhis_tariff=10),
           Service(facility_id=f.id, name="Full blood count", category="Laboratory", price=70, nhis_tariff=25),
           Service(facility_id=f.id, name="Normal delivery", category="Procedure", price=900, nhis_tariff=350),
           Service(facility_id=f.id, name="Admission per day", category="Admission / bed", price=150, nhis_tariff=60)]
    db.session.add_all(svc)
    drugs = [("Artemether-Lumefantrine", "80/480mg", 35), ("Paracetamol", "500mg", 1), ("Amoxicillin", "500mg", 2),
             ("ORS sachet", "", 3), ("Ferrous sulphate", "200mg", 1), ("Diazepam injection", "10mg/2ml", 12)]
    for name, strength, price in drugs:
        it = StockItem(facility_id=f.id, name=name, strength=strength, price=price, category="Drug",
                       reorder_level=50, controlled=name.startswith("Diazepam"),
                       prescription_only=name in ("Amoxicillin", "Diazepam injection", "Artemether-Lumefantrine"))
        db.session.add(it)
        db.session.flush()
        q = rnd.choice([30, 120, 400])
        b = StockBatch(item_id=it.id, batch_no=f"B{rnd.randint(1000, 9999)}", qty=q, unit_cost=price * 0.6,
                       expiry=td + timedelta(days=rnd.choice([60, 300, 500])), supplier="Demo Pharma Ltd")
        db.session.add(b)
        db.session.flush()
        db.session.add(StockMove(facility_id=f.id, item_id=it.id, batch_id=b.id, qty=q, reason="Received", by="Demo"))
    first = ["Akosua", "Kwame", "Efua", "Kojo", "Adwoa", "Yaw", "Ama", "Kwesi", "Afia", "Kofi", "Abena", "Fiifi"]
    last = ["Mensah", "Owusu", "Asante", "Boateng", "Addo", "Quaye", "Tetteh", "Ofori", "Lamptey", "Agyeman"]
    dx = [("Uncomplicated malaria", "Malaria"), ("URTI", "Upper respiratory tract infection"),
          ("Essential hypertension", "Hypertension"), ("Acute gastroenteritis", "Diarrhoeal disease"),
          ("Type 2 diabetes", "Diabetes"), ("UTI", "Urinary tract infection"), ("Pregnancy - ANC", "Pregnancy-related")]
    pts = []
    for i in range(36):
        sex = rnd.choice(["Female", "Male"])
        p = Patient(facility_id=f.id, first_name=rnd.choice(first), last_name=rnd.choice(last), sex=sex,
                    dob=td - timedelta(days=rnd.randint(200, 70 * 365)), phone=f"024{rnd.randint(1000000, 9999999)}",
                    nhis_no=str(rnd.randint(10000000, 99999999)) if rnd.random() < .6 else None,
                    nhis_expiry=td + timedelta(days=rnd.randint(-30, 300)))
        db.session.add(p)
        db.session.flush()
        p.hospital_no = f"DFC{p.id:05d}"
        p.created_at = datetime.utcnow() - timedelta(days=rnd.randint(0, 200), hours=rnd.randint(0, 12))
        pts.append(p)
    for i in range(160):
        p = rnd.choice(pts)
        d, cat = rnd.choice(dx)
        db.session.add(Visit(facility_id=f.id, patient_id=p.id, visit_date=td - timedelta(days=int(rnd.triangular(0, 120, 0))),
                             visit_type=rnd.choice(["New", "New", "Review"]), diagnosis=d, diagnosis_category=cat,
                             outcome=rnd.choice(["Treated"] * 8 + ["Referred", "Admitted"]),
                             payer="NHIS" if p.nhis_no else "Cash", clinician="Dr. Ama Mensah",
                             temperature=round(rnd.uniform(36.2, 39.4), 1), bp=f"{rnd.randint(100, 165)}/{rnd.randint(60, 100)}"))
    women = [p for p in pts if p.sex == "Female"][:6]
    for j, p in enumerate(women):
        p.dob = td - timedelta(days=365 * (22 + j * 3))
    for j, p in enumerate(women):
        for v in range(1, 4):
            db.session.add(AncVisit(facility_id=f.id, patient_id=p.id, visit_no=v, gestation_weeks=12 + v * 8,
                                    visit_date=td - timedelta(days=100 - v * 28), bp="118/76",
                                    edd=td + timedelta(days=60 + j * 10)))
    db.session.add(Delivery(facility_id=f.id, patient_id=women[0].id, delivery_date=td - timedelta(days=20),
                            mode="Spontaneous vaginal", outcome="Live birth", baby_sex="Male", birth_weight=3.1,
                            apgar_5min=9, attendant="Esi Owusu", complications="None"))
    db.session.add(MchService(facility_id=f.id, patient_id=women[1].id, service="Family planning",
                              detail="Implant (Jadelle)", next_due=td + timedelta(days=365 * 3)))
    db.session.flush()
    db.session.add(Admission(facility_id=f.id, patient_id=pts[3].id, ward_id=fw.id, bed_no="F2",
                             admitted_on=td - timedelta(days=1), diagnosis="Severe malaria", admitted_by="Dr. Ama Mensah"))
    db.session.add(Admission(facility_id=f.id, patient_id=pts[5].id, ward_id=obs.id, bed_no="O1",
                             admitted_on=td, diagnosis="Dehydration - observation"))
    db.session.add(LabRequest(facility_id=f.id, patient_id=pts[3].id, test="Malaria RDT", section="Rapid test",
                              status="Validated", result="Positive (P. falciparum)", validated_by="Yaw Darko"))
    for i in range(12):
        p = rnd.choice(pts)
        inv = Invoice(facility_id=f.id, patient_id=p.id, invoice_date=td - timedelta(days=rnd.randint(0, 40)),
                      payer="NHIS" if p.nhis_no else "Cash", created_by="Demo Owner",
                      claim_status="Not submitted" if p.nhis_no else None)
        db.session.add(inv)
        db.session.flush()
        inv.number = f"DFC-{td:%y%m}-{inv.id:05d}"
        s = rnd.choice(svc)
        price = s.nhis_tariff if inv.payer == "NHIS" else s.price
        db.session.add(InvoiceLine(invoice_id=inv.id, description=s.name, service_id=s.id, qty=1, unit_price=price,
                                   amount=price))
        inv.total = price
        if rnd.random() < .7:
            db.session.add(Payment(invoice_id=inv.id, amount=price, method=rnd.choice(["Cash", "Mobile money"]),
                                   paid_on=inv.invoice_date))
            inv.paid, inv.status = price, "Paid"
    db.session.commit()
    demo_network(f, pts)
    print("Demo created. Sign in with demo@phocus.local / demo1234")
    print("Network demo: hospital@phocus.local / demo1234 (hospital), pharmacy@phocus.local / demo1234 (pharmacy)")


def demo_network(clinic, pts):
    """Nearby facilities, a pharmacy, ambulances, referrals and e-prescriptions around the demo clinic."""
    from app.models import (Referral, Ambulance, AmbulanceRequest, Prescription, PrescriptionItem, Notification,
                            Admission)
    from app.network import ensure_sample_register, snapshot, dumps
    ensure_sample_register()
    td = date.today()
    rnd = random.Random(11)
    nets = [
        ("Coastline Regional Hospital", "secondary_hospital", "Government", 5.5952, -0.0868, "Teshie Nungua",
         "hospital@phocus.local", True, [("Emergency", 10, 7), ("Maternity", 24, 19), ("Paediatric", 20, 12),
                                        ("Medical", 30, 26), ("Surgical", 28, 21), ("ICU", 6, 5)],
         dict(medical_doctor=14, specialist=6, professional_nurse=48, midwife=22, physician_assistant=4), 2),
        ("Harbourview General Hospital", "primary_hospital", "Private", 5.6145, -0.0720, "Nungua",
         None, True, [("Male", 14, 9), ("Female", 16, 10), ("Maternity", 10, 6), ("Children", 8, 3)],
         dict(medical_doctor=5, professional_nurse=18, midwife=8, physician_assistant=2), 1),
        ("St. Ama Mission Hospital", "primary_hospital", "CHAG", 5.5600, -0.1560, "La",
         None, False, [("General", 40, 31), ("Maternity", 16, 15)],
         dict(medical_doctor=4, professional_nurse=22, midwife=10), 1),
        ("Palmgrove Health Centre", "health_centre", "Government", 5.6050, -0.0610, "Nungua",
         None, False, [("Observation", 6, 2), ("Maternity", 4, 1)], dict(physician_assistant=2, professional_nurse=6,
                                                                         midwife=4), 0),
        ("Lagoon Maternity Home", "maternity_home", "Private", 5.5830, -0.1120, "Teshie",
         None, False, [("Lying-in", 6, 2)], dict(midwife=3), 0),
        ("Bright Eyes Eye Clinic", "eye_clinic", "Private", 5.5690, -0.1480, "Labadi",
         None, False, [], dict(medical_doctor=1, specialist=1, professional_nurse=2), 0),
    ]
    first = ["Akosua", "Kwame", "Efua", "Kojo", "Adwoa", "Yaw", "Ama", "Kwesi"]
    hospital = None
    for name, tc, own, lat, lng, town, email, er, wards, staff, ambs in nets:
        f = Facility(name=name, type_code=tc, ownership=own, region="Greater Accra",
                     district="Krowor Municipal" if town == "Nungua" else (
                         "La Dade Kotopon Municipal" if town in ("La", "Labadi") else "Ledzokuku Municipal"),
                     town=town, lat=lat, lng=lng, emergency_24h=er, phone=f"030 2{rnd.randint(100000, 999999)}",
                     address=f"{town}, Accra", listed=True, invoice_prefix="INV", patient_prefix=name[:3].upper())
        db.session.add(f)
        db.session.flush()
        if email:
            u = User(facility_id=f.id, name="Dr. Kwabena Adjei", email=email, role="owner")
            u.set_password("demo1234")
            db.session.add(u)
            hospital = f
        for cadre, n in staff.items():
            for i in range(n):
                db.session.add(Staff(facility_id=f.id, full_name=f"{rnd.choice(first)} Staff{i}", cadre=cadre,
                                     active=True, licence_expiry=td + timedelta(days=300)))
        for wname, beds, occ in wards:
            w = Ward(facility_id=f.id, name=wname, ward_type=wname, beds=beds)
            db.session.add(w)
            db.session.flush()
            for i in range(occ):
                p = Patient(facility_id=f.id, first_name=rnd.choice(first), last_name="Inpatient", sex="Female")
                db.session.add(p)
                db.session.flush()
                db.session.add(Admission(facility_id=f.id, patient_id=p.id, ward_id=w.id, bed_no=str(i + 1),
                                         admitted_on=td - timedelta(days=rnd.randint(0, 6)), diagnosis="—"))
        for i in range(ambs):
            db.session.add(Ambulance(facility_id=f.id, call_sign=f"{name.split()[0]} Amb {i + 1}",
                                     reg_no=f"GE {rnd.randint(1000, 9999)}-2{i}", kind=["Advanced life support",
                                                                                       "Basic life support"][i % 2],
                                     status="Available" if i == 0 else "On call", phone=f.phone,
                                     crew="EMT + driver", equipment="Oxygen, stretcher, AED, suction"))
    # pharmacies
    pharm = None
    for name, tc, lat, lng, town, email in [("Sunrise Community Pharmacy", "pharmacy", 5.5865, -0.1005, "Teshie",
                                             "pharmacy@phocus.local"),
                                            ("Goodhealth Pharmacy", "pharmacy", 5.6080, -0.0700, "Nungua", None),
                                            ("Mama Esi Chemical Shop", "otcms", 5.5920, -0.0950, "Teshie", None)]:
        f = Facility(name=name, type_code=tc, ownership="Private", region="Greater Accra",
                     district="Krowor Municipal" if town == "Nungua" else "Ledzokuku Municipal", town=town, lat=lat,
                     lng=lng, phone=f"024 {rnd.randint(1000000, 9999999)}", listed=True, invoice_prefix="PH",
                     patient_prefix="PH")
        db.session.add(f)
        db.session.flush()
        if email:
            u = User(facility_id=f.id, name="Pharm. Adjoa Tetteh", email=email, role="owner")
            u.set_password("demo1234")
            db.session.add(u)
            db.session.add(Staff(facility_id=f.id, full_name="Pharm. Adjoa Tetteh", cadre="pharmacist", active=True,
                                 is_in_charge=True, licence_expiry=td + timedelta(days=250)))
            pharm = f
        stock = [("Artemether-Lumefantrine", "80/480mg", 38, 240), ("Paracetamol", "500mg", 1, 2000),
                 ("Amoxicillin", "500mg", 2.5, 600), ("Metformin", "500mg", 1.5, 900), ("Amlodipine", "10mg", 2, 300),
                 ("Ciprofloxacin", "500mg", 3, 0 if tc == "pharmacy" and not email else 150),
                 ("ORS sachet", "", 3, 400), ("Ibuprofen", "400mg", 1, 800), ("Lisinopril", "10mg", 2.2, 40),
                 ("Salbutamol inhaler", "100mcg", 45, 12)]
        if tc == "otcms":
            stock = [s for s in stock if s[0] in ("Paracetamol", "ORS sachet", "Ibuprofen", "Artemether-Lumefantrine")]
        for nm, st, price, q in stock:
            it = StockItem(facility_id=f.id, name=nm, strength=st, price=price, category="Drug", reorder_level=50,
                           listed=True, prescription_only=nm in ("Amoxicillin", "Ciprofloxacin", "Metformin"))
            db.session.add(it)
            db.session.flush()
            if q:
                b = StockBatch(item_id=it.id, batch_no=f"P{rnd.randint(1000, 9999)}", qty=q, unit_cost=price * .6,
                               expiry=td + timedelta(days=rnd.choice([80, 400, 600])), supplier="Demo Wholesale")
                db.session.add(b)
                db.session.flush()
                db.session.add(StockMove(facility_id=f.id, item_id=it.id, batch_id=b.id, qty=q, reason="Received",
                                         by="Demo"))
    db.session.flush()
    # referrals clinic -> hospital, and one back
    for i, (urg, spec, st, reason) in enumerate([
            ("Urgent", "Obstetrics & gynaecology", "Sent", "G2P1 at 36 weeks with BP 160/105 and proteinuria. Suspected pre-eclampsia."),
            ("Emergency", "Emergency care", "Accepted", "Severe malaria with prostration and Hb 6.1 g/dL. Needs transfusion."),
            ("Routine", "Internal medicine", "Completed", "Poorly controlled type 2 diabetes despite metformin 1g bd.")]):
        p = pts[i]
        r = Referral(from_facility_id=clinic.id, to_facility_id=hospital.id, patient_id=p.id, patient_name=p.full_name,
                     snapshot=dumps(snapshot(p, ["demographics", "allergies", "visits", "labs"])), urgency=urg,
                     specialty=spec, reason=reason, consent=True, status=st, created_by="Dr. Ama Mensah",
                     summary="IV fluids started; vitals monitored.",
                     counter_note="Reviewed at diabetic clinic. Added gliclazide 80mg bd. Review at your clinic in 4 weeks."
                     if st == "Completed" else None)
        r.created_at = r.updated_at = datetime.utcnow() - timedelta(hours=3 + i * 30)
        db.session.add(r)
        db.session.flush()
        r.code = f"REF-{td:%y%m}-{r.id:04d}"
    r = Referral(from_facility_id=hospital.id, to_facility_id=clinic.id, patient_name="Kojo Asante", urgency="Routine",
                 specialty="General medicine", reason="Discharged after appendicectomy. Please do wound review and "
                 "remove sutures on day 10.", consent=True, status="Sent", created_by="Dr. Kwabena Adjei",
                 snapshot=dumps({"patient": {"name": "Kojo Asante", "sex": "Male", "age": 34, "phone": "0241234567"}}))
    db.session.add(r)
    db.session.flush()
    r.code = f"REF-{td:%y%m}-{r.id:04d}"
    db.session.add(Notification(facility_id=clinic.id, kind="referral", title="Routine referral from "
                                + hospital.name, body="Kojo Asante: wound review", href=f"/referrals/{r.id}"))
    # e-prescriptions clinic -> pharmacy
    for i, (st, items) in enumerate([("Sent", [("Artemether-Lumefantrine 80/480mg", "1 tab", "Twice daily (bd)", "3 days", 6),
                                                ("Paracetamol 500mg", "2 tabs", "Three times daily (tds)", "3 days", 18)]),
                                     ("Accepted", [("Amlodipine 10mg", "1 tab", "Once daily", "30 days", 30),
                                                   ("Lisinopril 10mg", "1 tab", "Once daily", "30 days", 30)]),
                                     ("Dispensed", [("Amoxicillin 500mg", "1 cap", "Three times daily (tds)", "5 days", 15)])]):
        p = pts[5 + i]
        x = Prescription(from_facility_id=clinic.id, pharmacy_id=pharm.id, patient_id=p.id, patient_name=p.full_name,
                         snapshot=dumps(snapshot(p, ["demographics", "allergies", "visits"])), prescriber="Dr. Ama Mensah",
                         diagnosis=["Uncomplicated malaria", "Essential hypertension", "Acute otitis media"][i],
                         consent=True, status=st)
        x.created_at = x.updated_at = datetime.utcnow() - timedelta(hours=2 + i * 20)
        for d, dose, fq, dur, q in items:
            x.items.append(PrescriptionItem(drug=d, dose=dose, frequency=fq, duration=dur, qty=q))
        db.session.add(x)
        db.session.flush()
        x.code = f"RX-{td:%y%m}-{x.id:04d}"
    db.session.commit()


def platform_admin(email, pw):
    u = User.query.filter_by(email=email.lower()).first()
    if u:
        u.is_platform_admin = True
    else:
        u = User(email=email.lower(), name="Platform admin", role="viewer", is_platform_admin=True)
        db.session.add(u)
    u.set_password(pw)
    db.session.commit()
    print(f"Platform admin ready: {email}")


if __name__ == "__main__":
    app = create_app()
    with app.app_context():
        cmd = sys.argv[1] if len(sys.argv) > 1 else ""
        if cmd == "demo":
            demo()
        elif cmd == "platform-admin" and len(sys.argv) == 4:
            platform_admin(sys.argv[2], sys.argv[3])
        elif cmd == "reset-password" and len(sys.argv) == 4:
            u = User.query.filter_by(email=sys.argv[2].lower()).first()
            if not u:
                print("No such user")
            else:
                u.set_password(sys.argv[3])
                db.session.commit()
                print("Password reset.")
        else:
            print(__doc__)
