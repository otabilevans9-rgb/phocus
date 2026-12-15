"""
Declarative registers. Each entry drives a generic list / create / edit / delete / CSV page,
so most of the system's record-keeping screens come from this one file.
"""
from . import models as m
from .standards import CADRES, COUNCILS, DOC_TYPES, TYPES

ROLES = {
    "owner": ("Owner / Facility Manager", "all"),
    "admin": ("Administrator", "all"),
    "compliance": ("Compliance / Quality Officer",
                   ["dashboard", "compliance", "documents", "staff", "equipment", "safety", "reports", "network"]),
    "clinician": ("Doctor / PA / Clinician",
                  ["dashboard", "patients", "visits", "mch", "inpatient", "lab", "imaging", "theatre",
                   "procedures", "optical", "occhealth", "residents", "safety", "network", "rx"]),
    "nurse": ("Nurse / Midwife",
              ["dashboard", "patients", "visits", "mch", "inpatient", "lab", "theatre", "procedures",
               "residents", "safety", "network", "rx"]),
    "records": ("Records Officer", ["dashboard", "patients", "visits", "reports", "network"]),
    "cashier": ("Cashier / Billing", ["dashboard", "patients", "billing"]),
    "pharmacy": ("Pharmacy / Stores", ["dashboard", "patients", "stock", "billing", "rx", "rxorders", "network"]),
    "lab": ("Laboratory", ["dashboard", "patients", "lab"]),
    "imaging": ("Imaging", ["dashboard", "patients", "imaging"]),
    "viewer": ("Viewer (read-only)", "all"),
}
READ_ONLY_ROLES = {"viewer"}

PAYERS = ["Cash", "NHIS", "Private insurance", "Corporate", "Mobile money", "Free / exempt"]
SEX = ["Female", "Male"]
YES_NO = None

DIAG_CATEGORIES = ["Malaria", "Upper respiratory tract infection", "Lower respiratory tract infection",
                   "Hypertension", "Diabetes", "Diarrhoeal disease", "Typhoid", "Urinary tract infection",
                   "Anaemia", "Skin disease", "Injury / trauma", "Pregnancy-related", "Rheumatism / joint pain",
                   "Eye condition", "Dental condition", "Mental / behavioural", "Gastritis / PUD",
                   "Sexually transmitted infection", "Other"]

SAFETY_TYPES = [
    ("fire_inspection", "Fire extinguisher inspection / tagging"),
    ("fire_drill", "Fire drill"),
    ("alarm_test", "Fire alarm test"),
    ("waste", "Waste collection / disposal"),
    ("incident", "Incident / near miss"),
    ("accident", "Accident / injury"),
    ("infection", "Infection (potential or actual)"),
    ("staff_investigation", "Staff occupational investigation"),
    ("building_maintenance", "Building maintenance"),
    ("equipment_maintenance", "Equipment maintenance"),
    ("cleaning", "Cleaning / disinfection"),
    ("pest_control", "Pest control"),
]

MODALITIES = ["X-ray", "Ultrasound", "Doppler", "MRI", "CT", "Mammography", "Dental X-ray", "OPG",
              "Bone densitometry", "ECG", "EEG", "Other"]


def F(name, label, type="text", choices=None, required=False, default=None, help=None):
    return {"name": name, "label": label, "type": type, "choices": choices,
            "required": required, "default": default, "help": help}


def cadre_choices(fac=None):
    return [(k, v[0]) for k, v in CADRES.items()]


def equipment_items(fac):
    """Required equipment for the facility's type, its add-on units, and any upgrade it is preparing for."""
    from .standards import parse_addons
    codes = [fac.type_code] + parse_addons(fac.addons)
    for r in m.UpgradeRequest.for_facility(fac.id).filter(
            m.UpgradeRequest.status.notin_(["Approved", "Rejected", "Withdrawn"])).all():
        codes.append(r.target)
    seen, out = set(), [("", "- not a required-list item -")]
    for c in codes:
        for i in TYPES.get(c, {}).get("equipment", []):
            if i not in seen:
                seen.add(i)
                out.append((i, i))
    return out


def doc_choices(fac=None):
    return [(k, v[0]) for k, v in DOC_TYPES.items()]


REGISTERS = {
    # ------------------------------------------------------ compliance side
    "staff": dict(
        model=m.Staff, module="staff", title="Staff Register", singular="staff member",
        intro="Every practitioner's council registration (PIN) and expiry. The standards checks cover the "
              "practitioner in charge, minimum staffing and whether registrations are current.",
        fields=[F("full_name", "Full name", required=True), F("sex", "Sex", "select", SEX),
                F("cadre", "Cadre", "select", cadre_choices, required=True),
                F("council", "Professional council", "select", COUNCILS),
                F("pin", "Council registration no. / PIN"),
                F("licence_expiry", "Council registration expiry", "date"),
                F("qualification_date", "Date qualified", "date",
                  help="Used to calculate years of post-qualification experience"),
                F("highest_qualification", "Highest qualification"),
                F("employment", "Employment", "select", ["Full-time", "Part-time", "Locum", "Visiting"]),
                F("is_in_charge", "Practitioner in charge of the facility", "bool"),
                F("non_ghanaian", "Non-Ghanaian (needs work permit)", "bool"),
                F("work_permit_expiry", "Work permit expiry", "date"),
                F("phone", "Phone"), F("email", "Email"), F("start_date", "Start date", "date"),
                F("active", "Currently employed", "bool", default=True), F("notes", "Notes", "textarea")],
        list=["full_name", "cadre", "pin", "licence_expiry", "years_qualified", "is_in_charge", "active"],
        search=["full_name", "pin"], order="full_name"),
    "equipment": dict(
        model=m.Equipment, module="equipment", title="Equipment Register", singular="equipment item",
        intro="Link each item to the required equipment list for your facility type so the readiness check "
              "can see it. Set service dates to get maintenance reminders.",
        fields=[F("name", "Equipment name", required=True),
                F("required_item", "Matches required equipment item", "select", equipment_items),
                F("category", "Category", "select", ["Diagnostic", "Treatment", "Theatre", "Laboratory",
                                                     "Imaging", "Furniture / transport", "Fire safety",
                                                     "Utilities", "IT", "Other"]),
                F("quantity", "Quantity", "int", default=1), F("serial_no", "Serial no."),
                F("location", "Location / room"),
                F("status", "Status", "select", ["Functional", "Faulty", "Under repair", "Decommissioned"],
                  default="Functional"),
                F("purchase_date", "Purchase date", "date"), F("last_service", "Last service", "date"),
                F("next_service_due", "Next service due", "date"), F("notes", "Notes", "textarea")],
        list=["name", "required_item", "quantity", "status", "next_service_due", "location"],
        search=["name", "required_item", "serial_no"], order="name"),
    "safety": dict(
        model=m.SafetyLog, module="safety", title="Safety, Waste & Incident Logs", singular="log entry",
        intro="Keep fire equipment inspected every 6 months, fire drill records, a "
              "waste tracking log, and logs for accidents, infections and staff investigations.",
        fields=[F("log_type", "Log type", "select", SAFETY_TYPES, required=True),
                F("log_date", "Date", "date", default="today", required=True),
                F("description", "Description", "textarea", required=True),
                F("action_taken", "Action taken", "textarea"), F("recorded_by", "Recorded by"),
                F("next_due", "Next due (for inspections / drills)", "date")],
        list=["log_date", "log_type", "description", "recorded_by", "next_due"],
        search=["description"], order="-log_date", filter="log_type"),
    "documents": dict(
        model=m.Document, module="documents", title="Document Vault", singular="document",
        intro="Keep your facility's documents and permits here. Documents with expiry dates trigger reminders at "
              "90, 60 and 30 days.",
        fields=[F("doc_type", "Document type", "select", doc_choices, required=True),
                F("title", "Title / description"), F("ref_no", "Reference / certificate no."),
                F("issue_date", "Issue date", "date"), F("expiry_date", "Expiry date", "date"),
                F("filename", "File (PDF, image or Word, max 10 MB)", "file"),
                F("notes", "Notes", "textarea")],
        list=["doc_type", "title", "ref_no", "expiry_date", "filename"],
        search=["title", "ref_no"], order="doc_type"),
    "certificates": dict(
        model=m.Licence, module="documents", title="Operating Certificates", singular="operating certificate",
        intro="Record each operating certificate issued to the facility. The current one is the newest one "
              "not marked superseded.",
        fields=[F("licence_no", "Certificate number", required=True),
                F("licence_type", "Certificate type", "select", ["Provisional", "Long-term"], required=True),
                F("issue_date", "Issue date", "date"), F("expiry_date", "Expiry date", "date", required=True),
                F("retention_fee_due", "Annual renewal fee due", "date"),
                F("retention_paid", "Renewal fee paid for this year", "bool"),
                F("superseded", "Superseded by a newer certificate", "bool",
                  help="Set automatically when an upgrade is approved"),
                F("notes", "Notes", "textarea")],
        list=["licence_no", "licence_type", "issue_date", "expiry_date", "retention_paid", "superseded"],
        search=["licence_no"], order="-expiry_date"),
    "submissions": dict(
        model=m.ReportSubmission, module="reports", title="Data Submissions", singular="submission",
        intro="Keep a record of each quarterly health service data return.",
        fields=[F("period", "Period (e.g. 2026-Q4)", required=True),
                F("submitted_on", "Date submitted", "date", default="today", required=True),
                F("submitted_to", "Submitted to", "select", ["DHIMS2 / District Health Directorate",
                                                            "Ministry of Health", "Other"]),
                F("reference", "Reference"), F("notes", "Notes", "textarea")],
        list=["period", "submitted_on", "submitted_to", "reference"], search=["period"],
        order="-submitted_on"),
    # ------------------------------------------------------ clinical side
    "patients": dict(
        model=m.Patient, module="patients", title="Patients", singular="patient",
        fields=[F("hospital_no", "Folder / hospital no.", help="Leave blank to auto-number"),
                F("first_name", "First name", required=True), F("last_name", "Surname", required=True),
                F("other_names", "Other names"), F("sex", "Sex", "select", SEX, required=True),
                F("dob", "Date of birth", "date"), F("phone", "Phone"), F("address", "Address"),
                F("ghana_card", "Ghana Card no."), F("nhis_no", "NHIS no."),
                F("nhis_expiry", "NHIS expiry", "date"), F("emergency_contact", "Emergency contact"),
                F("allergies", "Allergies"), F("notes", "Notes", "textarea")],
        list=["hospital_no", "full_name", "sex", "age", "phone", "nhis_no"],
        search=["hospital_no", "first_name", "last_name", "phone", "nhis_no"], order="-id",
        detail=True),
    "visits": dict(
        model=m.Visit, module="visits", title="OPD Consultations", singular="consultation",
        fields=[F("patient_id", "Patient", "patient", required=True),
                F("visit_date", "Date", "date", default="today", required=True),
                F("visit_type", "Visit type", "select", ["New", "Review", "Emergency"]),
                F("payer", "Payer", "select", PAYERS), F("complaint", "Presenting complaint", "textarea"),
                F("temperature", "Temp (C)", "float"), F("bp", "BP"), F("pulse", "Pulse", "int"),
                F("weight", "Weight (kg)", "float"), F("diagnosis", "Diagnosis"),
                F("diagnosis_category", "Diagnosis category (for reports)", "select", DIAG_CATEGORIES),
                F("treatment", "Treatment / prescription", "textarea"),
                F("outcome", "Outcome", "select", ["Treated", "Referred", "Admitted", "Died", "Left"]),
                F("referred_to", "Referred to"), F("clinician", "Clinician")],
        list=["visit_date", "patient_id", "visit_type", "diagnosis", "outcome", "payer", "clinician"],
        search=["diagnosis"], order="-visit_date", filter="outcome"),
    "wards": dict(
        model=m.Ward, module="inpatient", title="Wards & Beds", singular="ward",
        intro="Bed counts feed the bed checks (observation beds, minimum hospital beds).",
        fields=[F("name", "Ward name", required=True),
                F("ward_type", "Ward type", "select", ["Male", "Female", "Children", "Maternity",
                                                       "Observation", "Lying-in", "Mixed", "Private",
                                                       "Psychiatric", "Residents"]),
                F("beds", "Number of beds", "int", required=True), F("notes", "Notes")],
        list=["name", "ward_type", "beds"], order="name"),
    "admissions": dict(
        model=m.Admission, module="inpatient", title="Admissions", singular="admission",
        fields=[F("patient_id", "Patient", "patient", required=True),
                F("ward_id", "Ward", "ward", required=True), F("bed_no", "Bed no."),
                F("admitted_on", "Admitted on", "date", default="today", required=True),
                F("diagnosis", "Admission diagnosis"), F("admitted_by", "Admitted by"),
                F("discharged_on", "Discharged on", "date"),
                F("outcome", "Outcome", "select", ["", "Discharged", "Referred", "Died", "Absconded",
                                                   "Discharged against advice"]),
                F("notes", "Notes", "textarea")],
        list=["admitted_on", "patient_id", "ward_id", "bed_no", "diagnosis", "discharged_on", "outcome"],
        order="-admitted_on"),
    "anc": dict(
        model=m.AncVisit, module="mch", title="Antenatal Register", singular="ANC visit",
        fields=[F("patient_id", "Client", "patient", required=True),
                F("visit_date", "Date", "date", default="today", required=True),
                F("visit_no", "ANC visit no.", "int"), F("gestation_weeks", "Gestation (weeks)", "int"),
                F("edd", "EDD", "date"), F("bp", "BP"), F("weight", "Weight (kg)", "float"),
                F("fundal_height", "Fundal height (cm)", "float"), F("hb", "Hb (g/dL)", "float"),
                F("risk_factors", "Risk factors"), F("next_visit", "Next visit", "date"),
                F("notes", "Notes", "textarea")],
        list=["visit_date", "patient_id", "visit_no", "gestation_weeks", "bp", "edd", "next_visit"],
        order="-visit_date"),
    "deliveries": dict(
        model=m.Delivery, module="mch", title="Delivery Register", singular="delivery",
        fields=[F("patient_id", "Mother", "patient", required=True),
                F("delivery_date", "Date", "date", default="today", required=True),
                F("mode", "Mode", "select", ["Spontaneous vaginal", "Assisted vaginal", "Caesarean section"]),
                F("outcome", "Outcome", "select", ["Live birth", "Fresh stillbirth", "Macerated stillbirth"]),
                F("baby_sex", "Baby sex", "select", SEX), F("birth_weight", "Birth weight (kg)", "float"),
                F("apgar_5min", "APGAR at 5 min", "int"), F("attendant", "Attended by"),
                F("complications", "Complications", "select", ["None", "PPH", "Eclampsia / pre-eclampsia",
                                                               "Obstructed labour", "Sepsis", "Other"]),
                F("referred_out", "Referred out", "bool"), F("notes", "Notes", "textarea")],
        list=["delivery_date", "patient_id", "mode", "outcome", "birth_weight", "complications", "attendant"],
        order="-delivery_date"),
    "mchservices": dict(
        model=m.MchService, module="mch", title="FP, Immunisation & PNC", singular="service",
        fields=[F("patient_id", "Client", "patient", required=True),
                F("service_date", "Date", "date", default="today", required=True),
                F("service", "Service", "select", ["Family planning", "Immunisation (EPI)", "Postnatal care",
                                                   "Child welfare clinic", "PMTCT", "Growth monitoring"],
                  required=True),
                F("detail", "Method / vaccine / detail"), F("next_due", "Next due", "date"),
                F("provider", "Provider")],
        list=["service_date", "patient_id", "service", "detail", "next_due"], order="-service_date",
        filter="service"),
    "lab": dict(
        model=m.LabRequest, module="lab", title="Laboratory Requests & Results", singular="lab request",
        fields=[F("patient_id", "Patient", "patient", required=True),
                F("request_date", "Date", "date", default="today", required=True),
                F("test", "Test", required=True),
                F("section", "Section", "select", ["Haematology", "Clinical chemistry", "Microbiology",
                                                   "Parasitology", "Serology", "Pathology", "Rapid test",
                                                   "Other"]),
                F("sample", "Sample"), F("requested_by", "Requested by"),
                F("status", "Status", "select", ["Requested", "Sample collected", "Completed", "Validated"]),
                F("result", "Result", "textarea"), F("unit", "Unit"),
                F("reference_range", "Reference range"), F("validated_by", "Validated by (scientist)")],
        list=["request_date", "patient_id", "test", "status", "result", "validated_by"],
        search=["test"], order="-request_date", filter="status"),
    "imaging": dict(
        model=m.ImagingExam, module="imaging", title="Imaging Exams", singular="exam",
        intro="Exam counts per month feed workload checks (e.g. MRI 100/month, bone densitometry 50/month).",
        fields=[F("patient_id", "Patient", "patient", required=True),
                F("exam_date", "Date", "date", default="today", required=True),
                F("modality", "Modality", "select", MODALITIES, required=True),
                F("exam", "Exam / body part"), F("referring", "Referring clinician / facility"),
                F("contrast", "Contrast used", "bool"),
                F("female_attendant", "Female attendant present (name)"),
                F("status", "Status", "select", ["Booked", "Done", "Reported"]),
                F("findings", "Findings / report", "textarea"), F("reported_by", "Reported by")],
        list=["exam_date", "patient_id", "modality", "exam", "status", "reported_by"],
        search=["exam"], order="-exam_date", filter="modality"),
    "theatre": dict(
        model=m.TheatreCase, module="theatre", title="Theatre Register", singular="theatre case",
        fields=[F("patient_id", "Patient", "patient", required=True),
                F("case_date", "Date", "date", default="today", required=True),
                F("procedure", "Procedure", required=True), F("urgency", "Urgency", "select",
                                                              ["Elective", "Emergency"]),
                F("surgeon", "Surgeon"), F("anaesthetist", "Anaesthetist"),
                F("anaesthesia", "Anaesthesia", "select", ["General", "Spinal", "Regional", "Local", "Sedation"]),
                F("duration_min", "Duration (min)", "int"),
                F("outcome", "Outcome", "select", ["Successful", "Complication", "Referred", "Died"]),
                F("notes", "Notes", "textarea")],
        list=["case_date", "patient_id", "procedure", "surgeon", "anaesthesia", "outcome"],
        search=["procedure"], order="-case_date"),
    "procedures": dict(
        model=m.ProcedureSession, module="procedures", title="Procedures & Sessions", singular="session",
        intro="Dental procedures, physiotherapy sessions, ENT and eye procedures, counselling sessions.",
        fields=[F("patient_id", "Patient", "patient", required=True),
                F("session_date", "Date", "date", default="today", required=True),
                F("service", "Procedure / session", required=True),
                F("site", "Site (tooth no., eye, ear, limb...)"), F("session_no", "Session no.", "int"),
                F("practitioner", "Practitioner"), F("details", "Details / notes", "textarea"),
                F("next_appointment", "Next appointment", "date")],
        list=["session_date", "patient_id", "service", "site", "practitioner", "next_appointment"],
        search=["service"], order="-session_date"),
    "spectacles": dict(
        model=m.SpectacleOrder, module="optical", title="Spectacle Orders", singular="order",
        fields=[F("patient_id", "Client", "patient", required=True),
                F("order_date", "Date", "date", default="today", required=True),
                F("rx_right", "Rx right eye (OD)"), F("rx_left", "Rx left eye (OS)"), F("add_power", "Add"),
                F("pd", "PD"), F("frame", "Frame"), F("lens", "Lens"), F("price", "Price (GHS)", "float"),
                F("status", "Status", "select", ["Ordered", "In lab", "Ready", "Collected"]),
                F("ready_date", "Ready date", "date")],
        list=["order_date", "patient_id", "frame", "lens", "status", "ready_date"], order="-order_date",
        filter="status"),
    "companies": dict(
        model=m.Company, module="occhealth", title="Client Companies", singular="company",
        fields=[F("name", "Company name", required=True), F("industry", "Industry"),
                F("contact_person", "Contact person"), F("phone", "Phone"), F("email", "Email"),
                F("contract_expiry", "Contract expiry", "date")],
        list=["name", "industry", "contact_person", "phone", "contract_expiry"], order="name"),
    "occmedicals": dict(
        model=m.OccMedical, module="occhealth", title="Occupational Medicals", singular="medical",
        fields=[F("patient_id", "Employee", "patient", required=True),
                F("company_id", "Company", "company"),
                F("exam_date", "Date", "date", default="today", required=True),
                F("exam_type", "Exam type", "select", ["Pre-employment", "Periodic", "Exit", "Return to work",
                                                       "Drug screen", "Toxicology", "Audiometry", "Spirometry"]),
                F("findings", "Findings", "textarea"),
                F("fitness", "Fitness", "select", ["Pending", "Fit", "Fit with restrictions", "Unfit"]),
                F("certificate_no", "Certificate no."), F("next_due", "Next medical due", "date")],
        list=["exam_date", "patient_id", "company_id", "exam_type", "fitness", "next_due"],
        order="-exam_date", filter="fitness"),
    "carenotes": dict(
        model=m.CareNote, module="residents", title="Resident Care Notes", singular="care note",
        fields=[F("patient_id", "Resident", "patient", required=True),
                F("note_date", "Date", "date", default="today", required=True),
                F("shift", "Shift", "select", ["Morning", "Afternoon", "Night"]),
                F("note", "Note", "textarea", required=True), F("recorded_by", "Recorded by")],
        list=["note_date", "shift", "patient_id", "note", "recorded_by"], order="-note_date"),
    "mar": dict(
        model=m.MedAdmin, module="residents", title="Medication Administration Record", singular="dose",
        fields=[F("patient_id", "Resident / patient", "patient", required=True),
                F("given_date", "Date", "date", default="today", required=True),
                F("given_time", "Time (e.g. 08:00)"), F("medicine", "Medicine", required=True),
                F("dose", "Dose"), F("route", "Route", "select", ["Oral", "IV", "IM", "SC", "Topical",
                                                                 "Inhaled", "Other"]),
                F("given", "Given", "bool", default=True), F("given_by", "Given by"), F("notes", "Notes")],
        list=["given_date", "given_time", "patient_id", "medicine", "dose", "given", "given_by"],
        order="-given_date"),
    # ------------------------------------------------------ billing / stock
    "services": dict(
        model=m.Service, module="billing", title="Service Price List", singular="service",
        fields=[F("name", "Service", required=True),
                F("category", "Category", "select", ["Consultation", "Procedure", "Laboratory", "Imaging",
                                                     "Admission / bed", "Theatre", "Optical", "Other"]),
                F("price", "Cash price (GHS)", "float", required=True),
                F("nhis_tariff", "NHIS tariff (GHS)", "float"), F("active", "Active", "bool", default=True)],
        list=["name", "category", "price", "nhis_tariff", "active"], search=["name"], order="name"),
    "stockitems": dict(
        model=m.StockItem, module="stock", title="Stock Items", singular="stock item",
        fields=[F("name", "Item name", required=True),
                F("category", "Category", "select", ["Drug", "Consumable", "Reagent", "Vaccine", "Frame",
                                                     "Lens", "Other"]),
                F("form", "Form (tablet, syrup...)"), F("strength", "Strength"), F("unit", "Unit"),
                F("price", "Selling price (GHS)", "float"), F("reorder_level", "Reorder level", "int"),
                F("prescription_only", "Prescription-only medicine", "bool"),
                F("controlled", "Controlled drug (keep register)", "bool"),
                F("active", "Active", "bool", default=True)],
        list=["name", "category", "strength", "price", "on_hand", "reorder_level"],
        search=["name"], order="name", detail=True),
}
