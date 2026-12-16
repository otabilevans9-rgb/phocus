"""End-to-end smoke test: python tests/smoke_test.py  (uses a throwaway database)."""
import os, re, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = "sqlite:///" + os.path.join(tmp, "t.db")
os.environ["UPLOAD_FOLDER"] = os.path.join(tmp, "up")
from app import create_app
from app.models import db, Patient, StockItem, Invoice, Facility
from app.standards import TYPES
from app.registers import REGISTERS
import manage

app = create_app({"TESTING": True, "TESTING_NO_CSRF": True})
fails = []

def check(resp, url, code=200):
    if resp.status_code != code:
        body = resp.get_data(as_text=True)
        m = re.search(r"<p>(.*?)</p>", body)
        fails.append(f"{url} -> {resp.status_code} (expected {code}) {m.group(1) if m else body[:300]}")
    return resp

with app.app_context():
    manage.demo()

c = app.test_client()
check(c.get("/"), "/")
check(c.post("/login", data={"email": "demo@phocus.local", "password": "demo1234"}), "login", 302)
for url in ["/dashboard", "/compliance", "/billing", "/billing/new", "/reports", "/reports?export=csv",
            "/bedboard", "/users", "/settings", "/audit", "/stock/report", "/account", "/compliance?print=1"]:
    check(c.get(url), url)
for key, reg in REGISTERS.items():
    mod = reg["module"]
    if mod not in TYPES["clinic"]["modules"] + ["staff", "equipment", "safety", "documents", "reports"]:
        continue
    check(c.get(f"/r/{key}"), f"/r/{key}")
    check(c.get(f"/r/{key}/new"), f"/r/{key}/new")
    check(c.get(f"/r/{key}?export=csv"), f"/r/{key} csv")

with app.app_context():
    p = Patient.query.first()
    item = StockItem.query.filter_by(name="Paracetamol").first()
    pid, iid, onhand = p.id, item.id, item.on_hand
check(c.get(f"/patients/{pid}"), "patient detail")
check(c.get(f"/stock/{iid}"), "stock detail")
# create a patient through the generic form
r = check(c.post("/r/patients/new", data={"first_name": "Test", "last_name": "Person", "sex": "Female"}), "new patient", 302)
# record a visit with the patient picker format
check(c.post("/r/visits/new", data={"patient_id": f"{pid} | x", "visit_date": "2026-12-01", "diagnosis": "Malaria",
                                    "diagnosis_category": "Malaria", "outcome": "Treated"}), "new visit", 302)
# bad patient value should re-render with error
check(c.post("/r/visits/new", data={"patient_id": "nobody", "visit_date": "2026-12-01"}), "bad visit", 200)
# invoice with a stock line deducts stock
r = check(c.post("/billing/new", data={"patient": f"{pid} | x", "payer": "Cash", "kind": ["stock", "other"],
                                       "ref": [str(iid), ""], "desc": ["", "Dressing"], "qty": ["10", "1"],
                                       "price": ["1", "20"], "pay_now": "15", "method": "Cash"}), "invoice", 302)
with app.app_context():
    inv = Invoice.query.order_by(Invoice.id.desc()).first()
    assert inv.total == 30 and inv.paid == 15 and inv.status == "Part-paid", (inv.total, inv.paid, inv.status)
    assert db.session.get(StockItem, iid).on_hand == onhand - 10
    inv_id = inv.id
check(c.get(f"/billing/{inv_id}"), "invoice view")
check(c.post(f"/billing/{inv_id}", data={"action": "pay", "amount": "15", "method": "Mobile money"}), "pay", 302)
check(c.post(f"/billing/{inv_id}", data={"action": "cancel"}), "cancel", 302)
with app.app_context():
    assert db.session.get(StockItem, iid).on_hand == onhand, "stock not returned on cancel"
# stock receive and adjust
check(c.post(f"/stock/{iid}", data={"action": "receive", "qty": "100", "batch_no": "NEW1", "expiry": "2028-01-01"}), "receive", 302)
# compliance checklist save
check(c.post("/compliance", data={"st::premises::Parking area": "yes", "note::premises::Parking area": "ok", "section": "premises"}), "checklist", 302)
check(c.post("/reports", data={"period": "2026-Q3", "submitted_to": "Other"}), "submit report", 302)
check(c.post("/settings", data={"name": "Demo Family Clinic", "type_code": "clinic"}), "settings", 302)
# document upload
from io import BytesIO
check(c.post("/r/documents/new", data={"doc_type": "fire_cert", "expiry_date": "2027-12-31",
                                       "filename": (BytesIO(b"%PDF-1.4 test"), "fire.pdf")},
             content_type="multipart/form-data"), "upload", 302)
# add a nurse user and check role restrictions
check(c.post("/users", data={"action": "add", "name": "Nurse", "email": "nurse@demo.test", "role": "nurse", "password": "nurse1234"}), "add user", 302)
c.get("/logout")
c.post("/login", data={"email": "nurse@demo.test", "password": "nurse1234"})
check(c.get("/r/visits"), "nurse visits")
check(c.get("/billing"), "nurse billing", 403)
check(c.get("/users"), "nurse users", 403)
c.get("/logout")

# every facility type: sign up, open every page available to it
for code, t in TYPES.items():
    cc = app.test_client()
    r = check(cc.post("/signup", data={"facility_name": f"Test {code}", "type_code": code, "owner_name": "O",
                                       "email": f"{code}@t.test", "password": "password1", "password2": "password1", "region": "Greater Accra", "district": "Ledzokuku Municipal"}),
              f"signup {code}", 302)
    for url in ["/dashboard", "/compliance", "/reports", "/settings", "/users"]:
        check(cc.get(url), f"{code} {url}")
    for key, reg in REGISTERS.items():
        expect = 200 if reg["module"] in (["staff", "equipment", "safety", "documents", "reports"] + t["modules"]) else 403
        check(cc.get(f"/r/{key}"), f"{code} /r/{key}", expect)
        if expect == 200:
            check(cc.get(f"/r/{key}/new"), f"{code} /r/{key}/new")
    if "billing" in t["modules"]:
        check(cc.get("/billing/new"), f"{code} billing/new")
    if "inpatient" in t["modules"]:
        check(cc.get("/bedboard"), f"{code} bedboard")
    # tenant isolation: cannot see demo patient
    check(cc.get(f"/patients/{pid}"), f"{code} isolation", 404 if "patients" in t["modules"] else 403)
    check(cc.get(f"/r/patients/{pid}/edit"), f"{code} isolation edit", 404 if "patients" in t["modules"] else 403)

# CSRF is enforced when not in test mode
app.config["TESTING_NO_CSRF"] = False
cc = app.test_client()
check(cc.post("/login", data={"email": "demo@phocus.local", "password": "demo1234"}), "csrf", 400)

# platform admin
with app.app_context():
    manage.platform_admin("admin@phocus.local", "admin12345")
app.config["TESTING_NO_CSRF"] = True
pc = app.test_client()
pc.post("/login", data={"email": "admin@phocus.local", "password": "admin12345"})
check(pc.get("/admin"), "platform admin console")

# ---------------------------------------------------------------- upgrades & add-on units
uc = app.test_client()
uc.post("/signup", data={"facility_name": "Upgrade Clinic", "type_code": "clinic", "owner_name": "O",
                         "email": "up@t.test", "password": "password1", "password2": "password1", "region": "Greater Accra", "district": "Ledzokuku Municipal"})
check(uc.get("/upgrade"), "upgrade index")
check(uc.get("/upgrade/preview?kind=upgrade&target=primary_hospital"), "upgrade preview")
check(uc.get("/upgrade/preview?kind=add_service&target=diag_xray"), "addon preview")
check(uc.get("/r/imaging"), "imaging hidden before addon", 403)
check(uc.post("/upgrade/start", data={"kind": "add_service", "target": "diag_xray"}), "start addon", 302)
check(uc.post("/upgrade/start", data={"kind": "upgrade", "target": "primary_hospital"}), "start upgrade", 302)
with app.app_context():
    from app.models import UpgradeRequest, Licence
    fac_u = Facility.query.filter_by(name="Upgrade Clinic").first()
    rx = UpgradeRequest.query.filter_by(facility_id=fac_u.id, target="diag_xray").first().id
    ru = UpgradeRequest.query.filter_by(facility_id=fac_u.id, target="primary_hospital").first().id
check(uc.get(f"/upgrade/{ru}"), "upgrade detail")
# equipment choices now include the target type's items
body = uc.get("/r/equipment/new").get_data(as_text=True)
assert "Anaesthetic machine" in body and "X-ray couch with Bucky" in body, "target equipment not offered"
check(uc.post(f"/upgrade/{rx}", data={"status": "Approved", "licence_no": ""}), "approve addon", 302)
check(uc.get("/r/imaging"), "imaging visible after addon")
body = uc.get("/compliance").get_data(as_text=True)
assert "Add-on unit: Diagnostic Centre - X-Ray" in body, "addon section missing"
# upgrade approval needs a licence number
uc.post(f"/upgrade/{ru}", data={"status": "Approved"})
with app.app_context():
    assert Facility.query.filter_by(name="Upgrade Clinic").first().type_code == "clinic"
check(uc.post(f"/upgrade/{ru}", data={"status": "Application submitted", "applied_on": "2026-12-01", "application_ref": "HF/123"}), "apply", 302)
check(uc.post(f"/upgrade/{ru}", data={"status": "Approved", "licence_no": "LIC/NEW/1", "licence_type": "Provisional",
                                      "licence_expiry": "2027-06-01"}), "approve upgrade", 302)
with app.app_context():
    f2 = Facility.query.filter_by(name="Upgrade Clinic").first()
    assert f2.type_code == "primary_hospital", f2.type_code
    assert Licence.query.filter_by(facility_id=f2.id, licence_no="LIC/NEW/1").first()
check(uc.post(f"/upgrade/{ru}", data={"status": "Planning"}), "locked after approval", 403)
check(uc.post("/upgrade/addon/remove", data={"code": "diag_xray"}), "remove addon", 302)

# ------------------------------------- health centre -> hospital, scheduled go-live, no interruption
hc = app.test_client()
hc.post("/signup", data={"facility_name": "Akwaaba Health Centre", "type_code": "health_centre", "owner_name": "O",
                         "email": "hc@t.test", "password": "password1", "password2": "password1", "region": "Greater Accra", "district": "Ledzokuku Municipal"})
hc.post("/r/certificates/new", data={"licence_no": "HC/OLD/1", "licence_type": "Long-term", "issue_date": "2025-01-10",
                                  "expiry_date": "2028-01-09"})
hc.post("/r/patients/new", data={"first_name": "Kept", "last_name": "Patient", "sex": "Male"})
hc.post("/users", data={"action": "add", "name": "HC Nurse", "email": "hcn@t.test", "role": "nurse", "password": "nurse1234"})
nurse = app.test_client(); nurse.post("/login", data={"email": "hcn@t.test", "password": "nurse1234"})
check(nurse.get("/r/theatre"), "theatre hidden before go-live", 403)
hc.post("/upgrade/start", data={"kind": "upgrade", "target": "primary_hospital"})
with app.app_context():
    fh = Facility.query.filter_by(name="Akwaaba Health Centre").first(); fhid = fh.id
    rid = UpgradeRequest.query.filter_by(facility_id=fhid).first().id
body = hc.get(f"/upgrade/{rid}").get_data(as_text=True)
assert "Akwaaba Hospital" in body, "name suggestion missing"
from datetime import date as _d, timedelta as _td
future = (_d.today() + _td(days=10)).isoformat()
check(hc.post(f"/upgrade/{rid}", data={"status": "Approved", "licence_no": "HOSP/NEW/9", "licence_type": "Provisional",
                                       "licence_expiry": (_d.today() + _td(days=180)).isoformat(),
                                       "effective_date": future, "new_name": "Akwaaba Hospital"}), "approve future", 302)
with app.app_context():
    fh = db.session.get(Facility, fhid)
    assert fh.type_code == "health_centre" and fh.name == "Akwaaba Health Centre", "switched too early"
    r = db.session.get(UpgradeRequest, rid); r.effective_date = _d.today(); db.session.commit()
nurse = app.test_client(); nurse.post("/login", data={"email": "hcn@t.test", "password": "nurse1234"})  # next day's session
check(nurse.get("/dashboard"), "nurse during go-live")       # the next page load applies the switch
check(nurse.get("/r/theatre"), "theatre visible after go-live")
with app.app_context():
    from app.compliance import current_licence
    fh = db.session.get(Facility, fhid)
    assert fh.type_code == "primary_hospital" and fh.name == "Akwaaba Hospital", (fh.type_code, fh.name)
    assert current_licence(fhid).licence_no == "HOSP/NEW/9"
    assert Licence.query.filter_by(facility_id=fhid, licence_no="HC/OLD/1").first().superseded
    assert Patient.query.filter_by(facility_id=fhid, first_name="Kept").first().hospital_no
body = hc.get("/dashboard").get_data(as_text=True)
assert "runs as a" in body and "Primary Hospital" in body, "go-live banner missing"

# ---------------------------------------------------------------- Vercel mode
import importlib, app as app_pkg
os.environ["VERCEL"] = "1"
os.environ.pop("SECRET_KEY", None)
importlib.reload(app_pkg)
try:
    app_pkg.create_app()
    fails.append("Vercel mode should refuse to start without SECRET_KEY")
except RuntimeError:
    pass
os.environ["SECRET_KEY"] = "x" * 32
os.environ["DATABASE_URL"] = "postgres://u:p@host/db"
assert app_pkg._database_url().startswith("postgresql+psycopg://"), app_pkg._database_url()
os.environ["DATABASE_URL"] = "sqlite:///" + os.path.join(tmp, "v.db")
os.environ["BLOB_READ_WRITE_TOKEN"] = "fake"
importlib.reload(app_pkg)
vapp = app_pkg.create_app({"TESTING_NO_CSRF": True})
assert vapp.config["SESSION_COOKIE_SECURE"] and vapp.config["MAX_CONTENT_LENGTH"] == 4 * 1024 * 1024
# fake the Blob store to check the upload/download path
import vercel.blob.sync as vb
store = {}
class R: pass
def fake_put(path, data, access, content_type=None, **k):
    assert access == "private"; store[path] = (data, content_type); r = R(); r.pathname = path; return r
def fake_get(path, access):
    r = R(); r.body = store[path][0]; r.metadata = R(); r.metadata.content_type = "application/pdf"; return r
vb.put_blob, vb.get_blob = fake_put, fake_get
vc = vapp.test_client()
vc.post("/signup", data={"facility_name": "Cloud Lab", "type_code": "laboratory", "owner_name": "O",
                         "email": "cloud@t.test", "password": "password1", "password2": "password1", "region": "Greater Accra", "district": "Ledzokuku Municipal"})
check(vc.post("/r/documents/new", data={"doc_type": "epa", "filename": (BytesIO(b"%PDF cloud"), "epa.pdf")},
              content_type="multipart/form-data"), "blob upload", 302)
assert any(k.startswith("facilities/") for k in store), "blob not used"
with vapp.app_context():
    from app.models import Document
    d = Document.query.filter_by(doc_type="epa").order_by(Document.id.desc()).first()
    assert d.filename.startswith("blob:facilities/"), d.filename
    did = d.id
r = check(vc.get(f"/files/{did}"), "blob download")
assert r.data == b"%PDF cloud"
assert not os.path.exists(os.path.join(os.path.dirname(app_pkg.__file__), "..", "instance", "uploads", "x")), "wrote locally"
os.environ.pop("VERCEL"); os.environ.pop("BLOB_READ_WRITE_TOKEN")

# ---------------------------------------------------------------- region / district dropdown
gc = app.test_client()
body = gc.get("/signup").get_data(as_text=True)
assert "Ledzokuku Municipal" in body and "Guan District" in body and "HeFRA" not in body
r = gc.post("/signup", data={"facility_name": "Wrong District", "type_code": "clinic", "owner_name": "O", "email": "wd@t.test",
                             "password": "password1", "password2": "password1", "region": "Ashanti", "district": "Ledzokuku Municipal"})
assert r.status_code == 200 and "is not in the Ashanti Region" in r.get_data(as_text=True), "bad pair accepted"
r = gc.post("/signup", data={"facility_name": "New District Clinic", "type_code": "clinic", "owner_name": "O", "email": "nd@t.test",
                             "password": "password1", "password2": "password1", "region": "Oti",
                             "district": "Other (not listed)", "district_other": "Brand New District"})
check(r, "signup with other district", 302)
with app.app_context():
    f = Facility.query.filter_by(name="New District Clinic").first()
    assert (f.region, f.district) == ("Oti", "Brand New District"), (f.region, f.district)
check(gc.post("/settings", data={"name": "New District Clinic", "type_code": "clinic", "region": "Volta",
                                 "district": "Ho Municipal"}), "settings region", 302)
with app.app_context():
    f = Facility.query.filter_by(name="New District Clinic").first()
    assert (f.region, f.district) == ("Volta", "Ho Municipal")
body = gc.get("/settings").get_data(as_text=True)
assert 'data-current="Ho Municipal"' in body

# no regulator or licensing wording anywhere in the pages
import re as _re
BANNED = _re.compile(r"hefra|licen[cs]|regulat|accredit|act 829", _re.I)
for url in ["/dashboard", "/compliance", "/upgrade", "/upgrade/preview?kind=upgrade&target=primary_hospital", "/r/equipment/new",
            "/r/certificates", "/reports", "/settings", "/r/documents/new"]:
    txt = _re.sub(r'name="[a-z_]+"|licence_reg_no|value="[^"]*"', "", gc.get(url).get_data(as_text=True))
    txt = txt.replace("Nuclear Regulatory Authority", "")
    m = BANNED.search(_re.sub(r"<[^>]+>", " ", txt))
    assert not m, (url, txt[max(0, m.start()-60):m.end()+60] if m else "")
for url in ["/", "/signup", "/login"]:
    m = BANNED.search(_re.sub(r"<[^>]+>", " ", app.test_client().get(url).get_data(as_text=True)))
    assert not m, url

print(f"{len(TYPES)} facility types tested")
if fails:
    print(f"{len(fails)} FAILURES:")
    for f in fails:
        print(" -", f)
    sys.exit(1)
print("ALL CHECKS PASSED")
