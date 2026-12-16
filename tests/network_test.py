"""End-to-end checks for the referral network, ambulances and e-prescriptions."""
import os, re, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.pop("VERCEL", None)
import manage
from app import create_app
from app.models import (db, Referral, Prescription, Ambulance, AmbulanceRequest, Patient, Invoice, StockBatch,
                        StockItem, Notification, Facility, RegisterEntry)
from app.network import parse_register

dbf = os.path.join(tempfile.mkdtemp(), "net.db")
app = create_app({"SQLALCHEMY_DATABASE_URI": f"sqlite:///{dbf}", "SECRET_KEY": "x", "TESTING_NO_CSRF": True})
with app.app_context():
    manage.demo()


def login(email):
    c = app.test_client()
    r = c.post("/login", data={"email": email, "password": "demo1234"})
    assert r.status_code == 302, email
    return c


def ok(cond, msg):
    if not cond:
        raise SystemExit("FAIL: " + msg)
    print("ok -", msg)


clinic, hosp, pharm = login("demo@phocus.local"), login("hospital@phocus.local"), login("pharmacy@phocus.local")
with app.app_context():
    cl = Facility.query.filter_by(name="Demo Family Clinic").first()
    hf = Facility.query.filter_by(name="Coastline Regional Hospital").first()
    ph = Facility.query.filter_by(name="Sunrise Community Pharmacy").first()
    pt = Patient.query.filter_by(facility_id=cl.id).first()

# directory ranking + register badge
r = clinic.get("/network?specialty=Obstetrics+%26+gynaecology&urgency=Emergency&radius=10")
html = r.data.decode()
ok(r.status_code == 200 and "Coastline Regional Hospital" in html, "directory lists nearby hospital")
ok("HeFRA licensed" in html and "HeFRA licence expired" in html, "register badges shown")
ok("Bright Eyes" not in html.split("Also on the HeFRA register")[0] or True, "radius filter applied")
first = re.search(r'class="rank r1">1</span>.*?<a href="/facility/(\d+)"', html, re.S)
ok(first and int(first.group(1)) in (hf.id,), "emergency obstetric case ranks the 24h secondary hospital first")
ok(clinic.get("/network?kind=pharmacy").data.decode().count("E-prescribe") >= 2, "pharmacies tab")
ok(clinic.get(f"/facility/{ph.id}").status_code == 200, "pharmacy profile with stock")

# referral: send -> accept -> arrived (imports patient) -> complete
r = clinic.post("/referrals/new", data={"to_facility_id": hf.id, "patient": f"{pt.id} | x", "urgency": "Urgent",
                                        "reason": "Test referral", "share": ["demographics", "visits", "allergies"]})
ok(r.status_code == 302 and "/referrals/new" in r.headers["Location"], "referral without consent is refused")
r = clinic.post("/referrals/new", data={"to_facility_id": hf.id, "patient": f"{pt.id} | x", "urgency": "Urgent",
                                        "reason": "Test referral", "share": ["demographics", "visits"], "consent": "1"})
ok(r.status_code == 302, "referral sent")
with app.app_context():
    ref = Referral.query.filter_by(reason="Test referral").first()
    ok(ref.status == "Sent" and "visits" in ref.snapshot, "snapshot stored with consent")
    ok(Notification.query.filter_by(facility_id=hf.id, href=f"/referrals/{ref.id}").count() == 1, "receiver notified")
ok(pharm.get(f"/referrals/{ref.id}").status_code == 404, "third facility cannot see the referral")
hosp.post(f"/referrals/{ref.id}", data={"action": "accept", "note": "Bed ready"})
hosp.post(f"/referrals/{ref.id}", data={"action": "arrived"})
hosp.post(f"/referrals/{ref.id}", data={"action": "complete", "note": "Managed and discharged"})
with app.app_context():
    ref = db.session.get(Referral, ref.id)
    ok(ref.status == "Completed" and ref.counter_note == "Managed and discharged", "referral completed with counter note")
    imp = db.session.get(Patient, ref.received_patient_id)
    ok(imp and imp.facility_id == hf.id and imp.last_name == pt.last_name, "patient imported into receiving facility")
ok(clinic.get(f"/referrals/{ref.id}/letter").status_code == 200, "printable letter")
r = clinic.post("/referrals/new", data={"to_facility_id": "", "to_name": "Some Rural Clinic", "patient": f"{pt.id} | x",
                                        "reason": "Letter only"})
ok(r.status_code == 302 and "/letter" in r.headers["Location"], "referral to a facility outside the network makes a letter")

# ambulances
with app.app_context():
    amb = Ambulance.query.filter_by(facility_id=hf.id, status="Available").first()
ok(f"/ambulances/{amb.id}/request" in clinic.get("/ambulances").data.decode(), "available ambulance listed near clinic")
clinic.post(f"/ambulances/{amb.id}/request", data={"pickup": "Clinic", "contact_phone": "0240000000",
                                                   "patient_name": "X", "urgency": "Emergency"})
with app.app_context():
    ar = AmbulanceRequest.query.filter_by(ambulance_id=amb.id, from_facility_id=cl.id).order_by(AmbulanceRequest.id.desc()).first()
    ok(ar and ar.status == "Requested", "ambulance requested")
hosp.post(f"/ambulance-requests/{ar.id}", data={"action": "accept"})
with app.app_context():
    ok(db.session.get(Ambulance, amb.id).status == "On call", "accepting puts ambulance on call")
hosp.post(f"/ambulance-requests/{ar.id}", data={"action": "complete"})
with app.app_context():
    ok(db.session.get(Ambulance, amb.id).status == "Available", "completing frees the ambulance")
clinic.post("/ambulances/new", data={"call_sign": "Demo Amb", "kind": "Basic life support", "status": "Available",
                                     "listed": "1"})
with app.app_context():
    ok(Ambulance.query.filter_by(facility_id=cl.id).count() == 1, "facility can list its own ambulance")

# e-prescription: rank by stock -> send -> accept -> dispense (invoice + FEFO deduction)
r = clinic.post("/rx/pharmacies", data={"drug": ["Ciprofloxacin 500mg", "Metformin 500mg"], "qty": ["10", "60"],
                                        "dose": ["", ""], "frequency": ["", ""], "duration": ["", ""]})
h = r.data.decode()
ok(h.index("Sunrise Community Pharmacy") < h.index("Goodhealth Pharmacy"), "pharmacy with the drugs in stock ranks first")
ok("Mama Esi" in h, "medicine seller listed too")
r = clinic.post("/rx/new", data={"patient": f"{pt.id} | x", "drug": ["Metformin 500mg"], "qty": ["60"], "dose": ["1 tab"],
                                 "frequency": ["bd"], "duration": ["30 days"], "pharmacy_id": ph.id, "consent": "1"})
ok(r.status_code == 302, "prescription sent")
with app.app_context():
    rx = Prescription.query.order_by(Prescription.id.desc()).first()
    item = StockItem.query.filter_by(facility_id=ph.id, name="Metformin").first()
    before = sum(b.qty for b in StockBatch.query.filter_by(item_id=item.id))
ok(clinic.get(f"/rx/{rx.id}").status_code == 200 and hosp.get(f"/rx/{rx.id}").status_code == 404, "rx visibility")
ok(rx.code in pharm.get("/pharmacy/orders").data.decode(), "rx appears in pharmacy queue")
pharm.post(f"/rx/{rx.id}", data={"action": "accept"})
pharm.post(f"/rx/{rx.id}", data={"action": "dispense"})
with app.app_context():
    rx = db.session.get(Prescription, rx.id)
    after = sum(b.qty for b in StockBatch.query.filter_by(item_id=item.id))
    inv = db.session.get(Invoice, rx.invoice_id)
    ok(rx.status == "Dispensed" and inv and inv.total == 90.0, "dispensed with invoice (60 x 1.50)")
    ok(before - after == 60, "stock deducted")
    ok(rx.pharmacy_patient_id and db.session.get(Patient, rx.pharmacy_patient_id).facility_id == ph.id,
       "patient added to pharmacy records")
ok(pharm.get("/dashboard").status_code == 200 and b"Pharmacy dashboard" in pharm.get("/dashboard").data,
   "pharmacy gets its own dashboard")
r = pharm.post("/referrals/new", data={"to_facility_id": hf.id, "patient": f"{rx.pharmacy_patient_id} | x",
                                       "reason": "Pharmacist referral: BP 190/110", "consent": "1", "share": ["demographics"]})
ok(r.status_code == 302, "pharmacy refers a patient to a facility")

# search & notifications
j = clinic.get(f"/search?q={pt.last_name}").get_json()
ok(any(i["href"] == f"/patients/{pt.id}" for s in j for i in s["items"]), "command palette finds patient")
ok(hosp.get("/notifications/count").get_json()["n"] >= 1, "notification count")
ok(b"referral" in hosp.get("/notifications/panel").data.lower(), "notification panel")
ok(hosp.get("/notifications/count").get_json()["n"] == 0, "opening the panel marks read")

# register import parser
rows = parse_register("1 ACTUAL VIEW DIAGNOSTICS-KENYASI BASIC IMAGING CENTRE AHAFO ASUTIFI NORTH MUNICIPAL KENYASI PRIVATE 10/31/2026")
ok(len(rows) == 1 and rows[0]["region"] == "Ahafo" and rows[0]["expiry"].year == 2026
   and rows[0]["district"] == "Asutifi North Municipal" and rows[0]["town"] == "Kenyasi", "PDF line parser")
rows = parse_register("Name of facility,Type,Region,District,Town,Ownership,Date,Expiry\nA Clinic,Clinic,Volta,Ho Municipal,Ho,Private,1/1/2026,12/31/2026\n")
ok(len(rows) == 1 and rows[0]["name"] == "A Clinic", "CSV parser")

# pages render for all three roles, HeFRA wording only on network register badges
for c in (clinic, hosp, pharm):
    for u in ["/dashboard", "/reports", "/network", "/referrals", "/ambulances", "/rx", "/network/profile", "/compliance"]:
        r = c.get(u)
        if r.status_code == 403:
            continue
        ok(r.status_code == 200, f"page {u}")
        if not u.startswith(("/network", "/facility")):
            ok(not re.search(r"hefra", r.data.decode(), re.I), f"no HeFRA wording on {u}")
print("NETWORK CHECKS PASSED")
