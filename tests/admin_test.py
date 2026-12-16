"""Platform admin console: env bootstrap, demo load/remove, facility and user management, view-as, suspend."""
import os, re, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import tempfile
DB = os.path.join(tempfile.mkdtemp(), 'admin.db')
os.environ["PHOCUS_ADMIN_EMAIL"] = "owner@phocushealth.com"
os.environ["PHOCUS_ADMIN_PASSWORD"] = "Admin-Pass-2026"
from app import create_app
from app.models import db, Facility, User, Referral, Patient, Prescription
app = create_app({"SQLALCHEMY_DATABASE_URI": f"sqlite:///{DB}", "SECRET_KEY": "x", "TESTING_NO_CSRF": True})


def ok(c, m):
    if not c:
        raise SystemExit("FAIL: " + m)
    print("ok -", m)


a = app.test_client()
r = a.post("/login", data={"email": "owner@phocushealth.com", "password": "Admin-Pass-2026"})
ok(r.status_code == 302, "admin created from env vars can sign in")
ok(a.get("/").headers["Location"].endswith("/admin"), "admin lands on console")
ok(a.get("/admin").status_code == 200, "overview renders on empty platform")
t = time.time()
for i in range(6):
    r = a.post(f"/admin/demo/step/{i}")
    j = r.get_json()
    ok(r.status_code == 200 and j["ok"], f"demo step {i}: {j['msg']}")
print(f"   demo load took {time.time()-t:.1f}s")
r = a.post("/admin/demo/step/0"); ok(r.get_json()["ok"], "re-running a step is safe")
with app.app_context():
    nf = Facility.query.filter_by(is_demo=True).count(); nu = User.query.count()
    ok(nf == 19, f"{nf} demo facilities"); print("   users:", nu, "patients:", Patient.query.count(),
                                              "referrals:", Referral.query.count(), "rx:", Prescription.query.count())
for u in ["/admin", "/admin?kind=demo", "/admin/facilities", "/admin/facilities?kind=demo&region=Ashanti", "/admin/users",
          "/admin/users?kind=demo", "/admin/demo", "/admin/announcement", "/admin/audit", "/admin/facilities/new",
          "/admin/users/new", "/platform/register", "/platform"]:
    r = a.get(u); ok(r.status_code in (200, 302), f"GET {u} {r.status_code}")
with app.app_context():
    clinic = Facility.query.filter_by(name="Demo Family Clinic").first()
    doc = User.query.filter_by(email="doctor@phocus.local").first()
ok(a.get(f"/admin/facilities/{clinic.id}").status_code == 200, "facility page")
ok(a.get(f"/admin/users/{doc.id}").status_code == 200, "user page")
# edit facility
r = a.post(f"/admin/facilities/{clinic.id}", data={"name": "Demo Family Clinic", "type_code": "clinic", "ownership": "Private",
            "region": "Greater Accra", "district": "Ledzokuku Municipal", "town": "Teshie", "phone": "030 111 2222",
            "lat": "5.5878", "lng": "-0.1032", "active": "1", "listed": "1", "is_demo": "1", "specialties": ["General medicine"]})
with app.app_context():
    ok(db.session.get(Facility, clinic.id).phone == "030 111 2222", "admin edits a facility")
# create a real facility + owner
r = a.post("/admin/facilities/new", data={"name": "Real Test Clinic", "type_code": "clinic", "ownership": "Private",
            "region": "Greater Accra", "district": "Ledzokuku Municipal", "town": "Teshie", "lat": "5.588", "lng": "-0.103",
            "active": "1", "listed": "1", "owner_email": "real@clinic.com", "owner_password": "realpass123", "owner_name": "Real Owner"})
ok(r.status_code == 302, "admin creates a real facility with owner")
real = app.test_client(); real.post("/login", data={"email": "real@clinic.com", "password": "realpass123"})
h = real.get("/network?radius=100").data.decode()
ok("Coastline Regional Hospital" not in h and "Demo Family Clinic" not in h, "real facility does NOT see demo facilities")
d = app.test_client(); d.post("/login", data={"email": "demo@phocus.local", "password": "demo1234"})
h = d.get("/network?radius=100").data.decode()
ok("Coastline Regional Hospital" in h and "Real Test Clinic" not in h, "demo facility sees demo network only")
with app.app_context():
    rid = Facility.query.filter_by(name="Real Test Clinic").first().id
ok(d.get(f"/facility/{rid}").status_code == 404, "demo cannot open real facility profile")
# user edit + reset password + role change
r = a.post(f"/admin/users/{doc.id}", data={"action": "password", "new_password": "newpass999"})
ok(app.test_client().post("/login", data={"email": "doctor@phocus.local", "password": "newpass999"}).status_code == 302, "admin resets a password")
r = a.post(f"/admin/users/{doc.id}", data={"name": "Dr. Ama Mensah", "email": "doctor@phocus.local", "role": "nurse",
            "facility_id": str(clinic.id), "active": "1"})
with app.app_context():
    ok(db.session.get(User, doc.id).role == "nurse", "admin changes a role")
r = a.post("/admin/users/new", data={"name": "New Cashier", "email": "cash@clinic.com", "role": "cashier",
            "facility_id": str(rid), "active": "1", "password": "cashier123"})
ok(app.test_client().post("/login", data={"email": "cash@clinic.com", "password": "cashier123"}).status_code == 302, "admin adds a user")
# open as facility
r = a.post(f"/admin/facilities/{clinic.id}/open"); ok(r.status_code == 302, "open as facility")
h = a.get("/dashboard").data.decode(); ok("Back to admin" in h and "Demo Family Clinic" in h, "admin works inside facility")
ok(a.get("/r/patients/new").status_code == 200 and a.get("/users").status_code == 200, "admin has owner rights inside")
a.get("/admin/exit"); ok(a.get("/admin").status_code == 200 and "Back to admin" not in a.get("/admin").data.decode(), "exit back to console")
# announcement
a.post("/admin/announcement", data={"text": "Maintenance Sunday 1-2 am", "level": "warning", "on": "1"})
ok("Maintenance Sunday" in d.get("/dashboard").data.decode(), "announcement shows to facilities")
# suspend
a.post(f"/admin/facilities/{rid}", data={"action": "suspend"})
ok(real.get("/dashboard").status_code in (302, 401), "suspended facility is signed out")
r = app.test_client().post("/login", data={"email": "real@clinic.com", "password": "realpass123"})
ok(r.status_code == 200 and b"suspended" in r.data, "suspended facility cannot sign in")
a.post(f"/admin/facilities/{rid}", data={"action": "activate"})
# non-admin blocked
ok(d.get("/admin").status_code == 403 and d.get("/admin/users").status_code == 403, "non-admins blocked from console")
# remove demo
r = a.post("/admin/demo/remove", data={"confirm": "REMOVE"})
with app.app_context():
    ok(Facility.query.filter_by(is_demo=True).count() == 0, "demo removed")
    ok(Facility.query.filter_by(name="Real Test Clinic").first() is not None, "real facility untouched")
    ok(User.query.filter_by(email="owner@phocushealth.com").first() is not None, "admin kept")
    ok(User.query.filter_by(email="demo@phocus.local").first() is None, "demo accounts gone")
for i in range(6):
    a.post(f"/admin/demo/step/{i}")
with app.app_context():
    ok(Facility.query.filter_by(is_demo=True).count() == 19, "demo can be reloaded after removal")
print("ADMIN CHECKS PASSED")
