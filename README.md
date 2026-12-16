# PHOCUS: facility management & standards

*A product of **PHOCUS Health**: Phoenix Health Operations, Compliance & Upgrade Solutions.*

A management system for Ghanaian health facilities. A facility registers, picks its **facility type**
(27 types: CHPS to tertiary hospital, labs, every diagnostic centre category, eye/optical/ENT, dental,
psychiatric, physio, occupational health, nursing and maternity homes, pharmacy, OTCMS). It then gets the modules for that type and a live **standards readiness score**.

## Quick start (Windows, one computer or office network)

1. Install Python 3.10+ from python.org and tick **"Add Python to PATH"**.
2. Unzip this folder and double-click **`run.bat`**. The first run installs everything, then opens http://localhost:5000.
3. Click **Register your facility**, or load sample data first (below).

Other computers on the same network open `http://<this-computer's-IP>:5000`.
To find the IP, run `ipconfig` and look for the IPv4 address.
Each start saves a copy of the database to `backups/` and keeps the last 30.

**Try it with sample data:** open a command prompt in this folder and run `.venv\Scripts\python manage.py demo`.
Then sign in as `demo@phocus.local` / `demo1234`.

Mac/Linux: `pip install -r requirements.txt && python run.py`

## What's inside

| Area | What it does |
|---|---|
| Standards readiness | Checks staff, documents, equipment, beds, safety logs and quarterly data returns against your type's requirement document. It gives a score, lists every gap with a link to fix it, and prints as a report. |
| Alerts | Flags the operating certificate and annual renewal fee; EPA, Fire Service, NRA and other documents; staff council registrations and work permits; equipment servicing; fire inspections; low or expiring stock; quarterly returns. |
| Staff | Records cadre, council, PIN, registration expiry, years since qualifying and the practitioner in charge. Checks minimum staffing (it ignores staff whose registrations have expired). |
| Documents & certificates | Upload area for the facility's documents and type-specific permits, with expiry tracking. |
| Equipment | Each item is linked to the official required-equipment list for your type, with service schedules. |
| Safety logs | Fire inspections and drills, waste tracking, incidents, infections and accidents. |
| Clinical | Patients, OPD, ANC, deliveries, FP/EPI/PNC, wards and bed board, lab, imaging (with workload checks), theatre, procedures and sessions, spectacle orders, occupational medicals, resident care notes and medication record (MAR). Which of these you see depends on your facility type. |
| Billing | Invoices and receipts for cash, NHIS (using NHIS tariffs), insurance and MoMo; part-payments; NHIS claim tracking. |
| Pharmacy & stores | Stock tracked by batch and expiry. Dispensing takes the earliest-expiring batch first. Includes a controlled-drug register and stock report. An OTCMS is blocked from selling prescription-only medicines. |
| Reports | Quarterly return (OPD by age and sex, diagnoses, inpatients and bed occupancy, MCH, lab, imaging, finance, NHIS). Exports to CSV, and you can log it as submitted. |
| Upgrade & add services | Plans a move to a higher category, or a new unit such as X-ray or a lab, against the official requirements. Tracks the application through to approval, then switches the facility over. |
| Users | Each person gets their own login. Roles: owner, admin, compliance officer, clinician, nurse, records, cashier, pharmacy, lab, imaging, read-only viewer. Every change is written to an audit log. |
| Platform view | Run `python manage.py platform-admin EMAIL PASSWORD`. That account can see the readiness score of every facility on the installation, for example a group of facilities. |

## Admin console and demo data

**Your admin account.** In Vercel → Project → Settings → Environment Variables, add (Production):

- `PHOCUS_ADMIN_EMAIL` – the email you will sign in with
- `PHOCUS_ADMIN_PASSWORD` – at least 10 characters
- optional `PHOCUS_ADMIN_NAME`; set `PHOCUS_ADMIN_RESET=1` once to reset the password to the value above

Redeploy. The account is created on start-up. Signing in takes you to `/admin`, where you can:

- see every facility and user, with charts of sign-ups, types and regions
- add, edit, suspend or re-activate a facility; change its type, location, listing and specialties
- **Open as this facility** to work inside it with owner rights (everything is logged under your name)
- add users to any facility, change roles, disable accounts, reset passwords, make other platform admins
- load or remove **demo data**, set a site-wide **announcement**, import the facilities register, read the audit log

**Demo data** (Admin → Demo data → Load demo data, or `python manage.py demo`): 19 dummy facilities in
7 regions (clinic, regional hospital, primary hospitals, health centres, maternity homes, an eye clinic,
a diagnostic centre, pharmacies and a chemical shop), 30 staff accounts, about 560 patients with
consultations, lab results, admissions, invoices and stock, plus referrals, ambulance requests and
e-prescriptions between them. Every demo account uses the password `demo1234`; the full list is on the
Demo data page. Demo facilities only see each other, never real facilities, and **Remove all demo data**
deletes them without touching real ones.

## Referral network, ambulances and e-prescriptions

- **Network directory** (`/network`): listed facilities within 10/25/50/100 km, ranked by specialty match,
  capability, free beds, doctors and nurses, register status and distance. Facilities without a map location
  fall back to the same district, then the same region. Each facility sets its location, specialties,
  24-hour emergency flag and listing under *Facility office → Network profile*.
- **Referrals**: send with the patient's consent and a frozen copy of the records they agree to share;
  the receiver accepts, declines, marks arrival (the patient is added to their records) and sends a
  counter-referral note. Facilities outside the network get a printable letter.
- **Ambulances**: list your fleet as Available / On call / Out of service; others nearby request it and you
  accept, dispatch and complete. 112 is always shown first for emergencies.
- **E-prescriptions**: pharmacies are ranked by how many of the prescribed medicines they have in stock,
  then distance. The pharmacy accepts, marks ready and dispenses (invoice + FEFO stock deduction), and can
  refer the patient on to a facility.
- **Pharmacy dashboard**: pharmacies and medicine sellers get their own dashboard, order queue and a
  *Network listing* page to choose which items prescribers can see.
- **Register status badge**: the directory shows "HeFRA licensed · valid to …" from the public register of
  licensed facilities. Until a platform admin imports the official list at `/platform/register`
  (PDF, CSV or pasted rows), a clearly-labelled sample list is used.

Demo accounts after `python manage.py demo`: `demo@phocus.local` (clinic), `hospital@phocus.local`
(hospital) and `pharmacy@phocus.local` (pharmacy), all with password `demo1234`.

## Where the standards live

`app/standards.py` holds the standards for each facility type: practitioner in charge, minimum staff, premises, equipment, documents, beds and other checks. Edit a type's entry and every facility of that type is re-checked against it.

## Hosting on Vercel

The app is ready for Vercel as-is. Vercel finds the Flask `app` in `index.py`, and serves the CSS from `public/` on its CDN.
On Vercel, the app keeps nothing on its own disk:
- Records go in Postgres (Neon).
- Uploaded documents go in a **private** Vercel Blob store. They're only ever sent back through the app, after it checks the facility.

1. **Push this folder to GitHub.** Create a new repository, upload the contents of this folder, and commit.
2. **Import it in Vercel.** Go to vercel.com → Add New → Project → pick the repository → Deploy. The first deploy will fail with "Set the SECRET_KEY…". That's expected: the app refuses to start until steps 3–5 are done.
3. **Add the database.** In the project, open Storage → Create → Neon (Postgres) and connect it to the project. This sets `DATABASE_URL` for you. Pick a European region (e.g. Frankfurt), which is the closest to Ghana.
4. **Add file storage.** Storage → Create → Blob, choose **Private** access, and connect it to the project.
5. **Add a secret key.** Settings → Environment Variables → add `SECRET_KEY` with a long random value. Any 64 random characters will do; one way to make them is `python -c "import secrets;print(secrets.token_hex(32))"`.
6. **Redeploy** (Deployments → ⋯ → Redeploy). The tables are created automatically on first start. Facilities can now sign up at your `*.vercel.app` address. You can add your own domain under Settings → Domains.
7. **Optional: create a platform admin, or load demo data in the cloud.** On your computer, in this folder:
   ```
   npm i -g vercel
   vercel link
   vercel env pull .env.local
   pip install -r requirements.txt
   python manage.py platform-admin you@example.com StrongPassword123
   ```

Limits to know on Vercel:
- **Uploads are capped at 4 MB per file**, because Vercel Functions limit the size of a request. Scan documents at a moderate resolution.
- **Backups**: Neon keeps point-in-time history of the database, so `backup.py` and `run.bat` are only for local installs.

The same code still runs locally with `run.bat`. Without `DATABASE_URL` it uses SQLite, and uploaded documents are saved to the `instance/` folder.

## Upgrading or adding a service

Go to **Admin → Upgrade & add services**:

- **Move to a higher category** (e.g. clinic → primary hospital). Pick the target and the app shows:
  - your readiness against that category's requirement document
  - exactly what's new: practitioner in charge, staff, rooms, equipment, beds, documents, other requirements
  - the gaps, with the same checklist as the main readiness page

  Click **Start this plan**. From then on, the equipment register also offers the target category's items, so you can record new equipment as it arrives.
- **Add a service unit** (lab, any imaging type, pharmacy, physiotherapy, dental, eye, ENT and so on). Once approved, the unit gets its own module and its own section in the standards readiness check.
- **Track the application**: Planning → Ready to submit → Application submitted (date and reference) → Assessment scheduled → Assessed → **Approved** / Rejected / Withdrawn.
  - When the owner or an admin records the approval, the facility switches to its new category, or the unit is activated, and the new certificate is added to Operating certificates.
  - An upgrade can't be marked approved without the new certificate number.
  - Set a **go-live date** if the switch should happen later, for example the day the new certificate takes effect. Until that date the facility keeps running exactly as before, and staff can set up wards, prices, new staff and user accounts. On that date the facility switches over automatically.
  - You can enter a **new name** (e.g. "Akwaaba Health Centre" → "Akwaaba Hospital"). It's used on receipts and reports from go-live.
  - At go-live the new certificate becomes the current one, and the old one is kept, marked superseded.
  - Nothing is deleted or renumbered. Patients, invoices, staff, user accounts, stock, documents and confirmed checklist items all carry over.
  - Approved records are locked.

Until a new category or service is approved, the facility keeps offering only its current services.

## Data protection

This system stores patient health data. A facility using it is a data controller under Ghana's Data Protection Act, 2012 (Act 843), and should register with the Data Protection Commission.

For a shared online service:
- Use HTTPS.
- Run database backups.
- Have a privacy notice and data-processing terms between you (the operator) and each facility.

## Tests

`python tests/admin_test.py` checks the admin console and demo data. `python tests/network_test.py` checks the referral, ambulance and e-prescription flows end to end.

`python tests/smoke_test.py` signs up a facility of every type and opens every page. It also checks:
- the upgrade and add-service flows
- Vercel mode: it refuses to start without a secret key, and uploads go to the Blob store (tested with a stand-in store)
- billing, including stock deduction and cancellation
- the compliance checklist
- uploads
- role restrictions
- that facilities can't see each other's data
- protection against forged form submissions (CSRF)
