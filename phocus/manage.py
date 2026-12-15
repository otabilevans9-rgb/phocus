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
from datetime import date, timedelta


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
from app.licensing_rules import TYPES
from app.compliance import manual_key


def demo():
    if User.query.filter_by(email="demo@phocus.local").first():
        print("Demo already exists: demo@phocus.local / demo1234")
        return
    td = date.today()
    rnd = random.Random(7)
    f = Facility(name="Demo Family Clinic", type_code="clinic", ownership="Private", region="Greater Accra",
                 district="Ledzokuku", address="Demo Street, Teshie", phone="030 000 0000",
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
    db.session.add(Licence(facility_id=f.id, licence_no="LIC/GA/2025/0187", licence_type="Long-term",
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
        pts.append(p)
    for i in range(90):
        p = rnd.choice(pts)
        d, cat = rnd.choice(dx)
        db.session.add(Visit(facility_id=f.id, patient_id=p.id, visit_date=td - timedelta(days=rnd.randint(0, 120)),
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
    print("Demo created. Sign in with demo@phocus.local / demo1234")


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
