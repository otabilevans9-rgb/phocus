from datetime import datetime, date, timedelta
from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash

db = SQLAlchemy()


def today():
    return date.today()


class TenantMixin:
    """Every facility-owned record carries facility_id; queries are always scoped by it."""
    id = db.Column(db.Integer, primary_key=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    @classmethod
    def for_facility(cls, fid):
        return cls.query.filter_by(facility_id=fid)


# --------------------------------------------------------------------- core
class Facility(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    type_code = db.Column(db.String(60), nullable=False)
    ownership = db.Column(db.String(40), default="Private")
    region = db.Column(db.String(60))
    district = db.Column(db.String(100))
    address = db.Column(db.String(250))
    gps = db.Column(db.String(40))
    phone = db.Column(db.String(40))
    email = db.Column(db.String(120))
    licence_reg_no = db.Column(db.String(60))
    nhis_provider = db.Column(db.Boolean, default=False)
    has_xray = db.Column(db.Boolean, default=False)
    addons = db.Column(db.Text, default="")  # comma-separated add-on service unit type codes
    invoice_prefix = db.Column(db.String(10), default="INV")
    patient_prefix = db.Column(db.String(10), default="PT")
    active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    # referral network profile
    lat = db.Column(db.Float)
    lng = db.Column(db.Float)
    town = db.Column(db.String(100))
    listed = db.Column(db.Boolean, default=True)          # visible to other facilities in the network
    specialties = db.Column(db.Text, default="")          # comma-separated
    emergency_24h = db.Column(db.Boolean, default=False)
    about = db.Column(db.String(500))
    register_entry_id = db.Column(db.Integer)              # matched entry in the public facilities register
    is_demo = db.Column(db.Boolean, default=False, index=True)  # demo facilities only see each other

    @property
    def specialty_list(self):
        return [s.strip() for s in (self.specialties or "").split(",") if s.strip()]


class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    facility_id = db.Column(db.Integer, db.ForeignKey("facility.id"), nullable=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(30), default="owner")
    active = db.Column(db.Boolean, default=True)
    is_platform_admin = db.Column(db.Boolean, default=False)
    last_login = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    facility = db.relationship("Facility")

    def set_password(self, pw):
        self.password_hash = generate_password_hash(pw)

    def check_password(self, pw):
        return check_password_hash(self.password_hash, pw)

    @property
    def is_active(self):
        # a suspended facility's users are signed out; platform admins are never blocked this way
        if not self.active:
            return False
        if self.facility_id and not self.is_platform_admin and self.facility is not None and self.facility.active is False:
            return False
        return True


class UpgradeRequest(db.Model):
    """A facility's move to a higher category, or the addition of a service unit ."""
    id = db.Column(db.Integer, primary_key=True)
    facility_id = db.Column(db.Integer, db.ForeignKey("facility.id"), index=True)
    kind = db.Column(db.String(20))           # upgrade / add_service
    from_type = db.Column(db.String(60))
    target = db.Column(db.String(60))         # target type code or add-on code
    status = db.Column(db.String(30), default="Planning")
    applied_on = db.Column(db.Date)
    application_ref = db.Column(db.String(80))
    inspection_date = db.Column(db.Date)
    decision_date = db.Column(db.Date)
    licence_no = db.Column(db.String(60))
    licence_type = db.Column(db.String(30))
    licence_expiry = db.Column(db.Date)
    effective_date = db.Column(db.Date)       # go-live: the day the facility switches over
    new_name = db.Column(db.String(200))      # e.g. "X Health Centre" -> "X Hospital"
    switched_at = db.Column(db.DateTime)      # when the switch actually happened
    notes = db.Column(db.Text)
    created_by = db.Column(db.String(120))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    completed_at = db.Column(db.DateTime)

    @classmethod
    def for_facility(cls, fid):
        return cls.query.filter_by(facility_id=fid)


class AuditLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    facility_id = db.Column(db.Integer, index=True)
    user_id = db.Column(db.Integer)
    user_name = db.Column(db.String(120))
    action = db.Column(db.String(30))
    entity = db.Column(db.String(60))
    entity_id = db.Column(db.Integer)
    detail = db.Column(db.String(300))
    at = db.Column(db.DateTime, default=datetime.utcnow)


# --------------------------------------------------------------- compliance
class Licence(TenantMixin, db.Model):
    facility_id = db.Column(db.Integer, db.ForeignKey("facility.id"), index=True)
    licence_no = db.Column(db.String(60))
    licence_type = db.Column(db.String(30))
    issue_date = db.Column(db.Date)
    expiry_date = db.Column(db.Date)
    retention_fee_due = db.Column(db.Date)
    retention_paid = db.Column(db.Boolean, default=False)
    superseded = db.Column(db.Boolean, default=False)  # replaced by a newer certificate (e.g. after an upgrade)
    notes = db.Column(db.Text)


class Document(TenantMixin, db.Model):
    facility_id = db.Column(db.Integer, db.ForeignKey("facility.id"), index=True)
    doc_type = db.Column(db.String(40))
    title = db.Column(db.String(200))
    ref_no = db.Column(db.String(80))
    issue_date = db.Column(db.Date)
    expiry_date = db.Column(db.Date)
    filename = db.Column(db.String(250))
    notes = db.Column(db.Text)


class Staff(TenantMixin, db.Model):
    facility_id = db.Column(db.Integer, db.ForeignKey("facility.id"), index=True)
    full_name = db.Column(db.String(150), nullable=False)
    sex = db.Column(db.String(10))
    cadre = db.Column(db.String(40))
    council = db.Column(db.String(30))
    pin = db.Column(db.String(60))
    licence_expiry = db.Column(db.Date)
    qualification_date = db.Column(db.Date)
    highest_qualification = db.Column(db.String(120))
    employment = db.Column(db.String(20), default="Full-time")
    is_in_charge = db.Column(db.Boolean, default=False)
    non_ghanaian = db.Column(db.Boolean, default=False)
    work_permit_expiry = db.Column(db.Date)
    phone = db.Column(db.String(40))
    email = db.Column(db.String(120))
    start_date = db.Column(db.Date)
    active = db.Column(db.Boolean, default=True)
    notes = db.Column(db.Text)

    @property
    def years_qualified(self):
        if not self.qualification_date:
            return None
        return round((date.today() - self.qualification_date).days / 365.25, 1)

    @property
    def licence_valid(self):
        return self.licence_expiry is None or self.licence_expiry >= date.today()


class Equipment(TenantMixin, db.Model):
    facility_id = db.Column(db.Integer, db.ForeignKey("facility.id"), index=True)
    name = db.Column(db.String(150), nullable=False)
    required_item = db.Column(db.String(150))
    category = db.Column(db.String(40))
    serial_no = db.Column(db.String(80))
    location = db.Column(db.String(80))
    quantity = db.Column(db.Integer, default=1)
    status = db.Column(db.String(30), default="Functional")
    purchase_date = db.Column(db.Date)
    last_service = db.Column(db.Date)
    next_service_due = db.Column(db.Date)
    notes = db.Column(db.Text)


class SafetyLog(TenantMixin, db.Model):
    facility_id = db.Column(db.Integer, db.ForeignKey("facility.id"), index=True)
    log_type = db.Column(db.String(40))
    log_date = db.Column(db.Date, default=today)
    description = db.Column(db.Text)
    action_taken = db.Column(db.Text)
    recorded_by = db.Column(db.String(120))
    next_due = db.Column(db.Date)


class ChecklistResponse(TenantMixin, db.Model):
    facility_id = db.Column(db.Integer, db.ForeignKey("facility.id"), index=True)
    item_key = db.Column(db.String(300), index=True)
    status = db.Column(db.String(10))  # yes / partial / no / na
    note = db.Column(db.String(300))
    checked_on = db.Column(db.Date, default=today)
    checked_by = db.Column(db.String(120))


class ReportSubmission(TenantMixin, db.Model):
    facility_id = db.Column(db.Integer, db.ForeignKey("facility.id"), index=True)
    period = db.Column(db.String(20))
    submitted_on = db.Column(db.Date, default=today)
    submitted_to = db.Column(db.String(60))
    reference = db.Column(db.String(80))
    notes = db.Column(db.Text)


# ------------------------------------------------------------------ clinical
class Patient(TenantMixin, db.Model):
    facility_id = db.Column(db.Integer, db.ForeignKey("facility.id"), index=True)
    hospital_no = db.Column(db.String(40), index=True)
    first_name = db.Column(db.String(80), nullable=False)
    last_name = db.Column(db.String(80), nullable=False)
    other_names = db.Column(db.String(80))
    sex = db.Column(db.String(10))
    dob = db.Column(db.Date)
    phone = db.Column(db.String(40))
    address = db.Column(db.String(250))
    ghana_card = db.Column(db.String(40))
    nhis_no = db.Column(db.String(40))
    nhis_expiry = db.Column(db.Date)
    emergency_contact = db.Column(db.String(150))
    allergies = db.Column(db.String(250))
    notes = db.Column(db.Text)

    @property
    def full_name(self):
        return " ".join(x for x in [self.first_name, self.other_names, self.last_name] if x)

    @property
    def age(self):
        if not self.dob:
            return None
        d = date.today()
        return d.year - self.dob.year - ((d.month, d.day) < (self.dob.month, self.dob.day))

    def label(self):
        return f"{self.hospital_no or self.id} - {self.full_name}"


def patient_fk():
    return db.Column(db.Integer, db.ForeignKey("patient.id"), index=True)


class Visit(TenantMixin, db.Model):
    facility_id = db.Column(db.Integer, db.ForeignKey("facility.id"), index=True)
    patient_id = patient_fk()
    visit_date = db.Column(db.Date, default=today)
    visit_type = db.Column(db.String(20), default="New")
    complaint = db.Column(db.Text)
    temperature = db.Column(db.Float)
    bp = db.Column(db.String(15))
    pulse = db.Column(db.Integer)
    weight = db.Column(db.Float)
    diagnosis = db.Column(db.String(200))
    diagnosis_category = db.Column(db.String(60))
    treatment = db.Column(db.Text)
    outcome = db.Column(db.String(20), default="Treated")
    referred_to = db.Column(db.String(150))
    clinician = db.Column(db.String(120))
    payer = db.Column(db.String(20), default="Cash")
    patient = db.relationship("Patient")


class Ward(TenantMixin, db.Model):
    facility_id = db.Column(db.Integer, db.ForeignKey("facility.id"), index=True)
    name = db.Column(db.String(80), nullable=False)
    ward_type = db.Column(db.String(30))
    beds = db.Column(db.Integer, default=0)
    notes = db.Column(db.String(200))


class Admission(TenantMixin, db.Model):
    facility_id = db.Column(db.Integer, db.ForeignKey("facility.id"), index=True)
    patient_id = patient_fk()
    ward_id = db.Column(db.Integer, db.ForeignKey("ward.id"))
    bed_no = db.Column(db.String(10))
    admitted_on = db.Column(db.Date, default=today)
    diagnosis = db.Column(db.String(200))
    admitted_by = db.Column(db.String(120))
    discharged_on = db.Column(db.Date)
    outcome = db.Column(db.String(30))
    notes = db.Column(db.Text)
    patient = db.relationship("Patient")
    ward = db.relationship("Ward")


class AncVisit(TenantMixin, db.Model):
    facility_id = db.Column(db.Integer, db.ForeignKey("facility.id"), index=True)
    patient_id = patient_fk()
    visit_date = db.Column(db.Date, default=today)
    visit_no = db.Column(db.Integer)
    gestation_weeks = db.Column(db.Integer)
    edd = db.Column(db.Date)
    bp = db.Column(db.String(15))
    weight = db.Column(db.Float)
    fundal_height = db.Column(db.Float)
    hb = db.Column(db.Float)
    risk_factors = db.Column(db.String(250))
    next_visit = db.Column(db.Date)
    notes = db.Column(db.Text)
    patient = db.relationship("Patient")


class Delivery(TenantMixin, db.Model):
    facility_id = db.Column(db.Integer, db.ForeignKey("facility.id"), index=True)
    patient_id = patient_fk()
    delivery_date = db.Column(db.Date, default=today)
    mode = db.Column(db.String(30))
    outcome = db.Column(db.String(30))
    baby_sex = db.Column(db.String(10))
    birth_weight = db.Column(db.Float)
    apgar_5min = db.Column(db.Integer)
    attendant = db.Column(db.String(120))
    complications = db.Column(db.String(60))
    referred_out = db.Column(db.Boolean, default=False)
    notes = db.Column(db.Text)
    patient = db.relationship("Patient")


class MchService(TenantMixin, db.Model):
    facility_id = db.Column(db.Integer, db.ForeignKey("facility.id"), index=True)
    patient_id = patient_fk()
    service_date = db.Column(db.Date, default=today)
    service = db.Column(db.String(40))
    detail = db.Column(db.String(150))
    next_due = db.Column(db.Date)
    provider = db.Column(db.String(120))
    patient = db.relationship("Patient")


class LabRequest(TenantMixin, db.Model):
    facility_id = db.Column(db.Integer, db.ForeignKey("facility.id"), index=True)
    patient_id = patient_fk()
    request_date = db.Column(db.Date, default=today)
    test = db.Column(db.String(120))
    section = db.Column(db.String(40))
    sample = db.Column(db.String(60))
    result = db.Column(db.Text)
    unit = db.Column(db.String(30))
    reference_range = db.Column(db.String(60))
    status = db.Column(db.String(30), default="Requested")
    requested_by = db.Column(db.String(120))
    validated_by = db.Column(db.String(120))
    patient = db.relationship("Patient")


class ImagingExam(TenantMixin, db.Model):
    facility_id = db.Column(db.Integer, db.ForeignKey("facility.id"), index=True)
    patient_id = patient_fk()
    exam_date = db.Column(db.Date, default=today)
    modality = db.Column(db.String(40))
    exam = db.Column(db.String(150))
    referring = db.Column(db.String(150))
    contrast = db.Column(db.Boolean, default=False)
    female_attendant = db.Column(db.String(120))
    findings = db.Column(db.Text)
    reported_by = db.Column(db.String(120))
    status = db.Column(db.String(30), default="Booked")
    patient = db.relationship("Patient")


class TheatreCase(TenantMixin, db.Model):
    facility_id = db.Column(db.Integer, db.ForeignKey("facility.id"), index=True)
    patient_id = patient_fk()
    case_date = db.Column(db.Date, default=today)
    procedure = db.Column(db.String(150))
    surgeon = db.Column(db.String(120))
    anaesthetist = db.Column(db.String(120))
    anaesthesia = db.Column(db.String(30))
    urgency = db.Column(db.String(20))
    duration_min = db.Column(db.Integer)
    outcome = db.Column(db.String(40))
    notes = db.Column(db.Text)
    patient = db.relationship("Patient")


class ProcedureSession(TenantMixin, db.Model):
    facility_id = db.Column(db.Integer, db.ForeignKey("facility.id"), index=True)
    patient_id = patient_fk()
    session_date = db.Column(db.Date, default=today)
    service = db.Column(db.String(150))
    site = db.Column(db.String(60))
    practitioner = db.Column(db.String(120))
    details = db.Column(db.Text)
    session_no = db.Column(db.Integer)
    next_appointment = db.Column(db.Date)
    patient = db.relationship("Patient")


class SpectacleOrder(TenantMixin, db.Model):
    facility_id = db.Column(db.Integer, db.ForeignKey("facility.id"), index=True)
    patient_id = patient_fk()
    order_date = db.Column(db.Date, default=today)
    rx_right = db.Column(db.String(60))
    rx_left = db.Column(db.String(60))
    add_power = db.Column(db.String(20))
    pd = db.Column(db.String(20))
    frame = db.Column(db.String(120))
    lens = db.Column(db.String(120))
    price = db.Column(db.Float)
    status = db.Column(db.String(20), default="Ordered")
    ready_date = db.Column(db.Date)
    patient = db.relationship("Patient")


class Company(TenantMixin, db.Model):
    facility_id = db.Column(db.Integer, db.ForeignKey("facility.id"), index=True)
    name = db.Column(db.String(150), nullable=False)
    contact_person = db.Column(db.String(120))
    phone = db.Column(db.String(40))
    email = db.Column(db.String(120))
    industry = db.Column(db.String(80))
    contract_expiry = db.Column(db.Date)


class OccMedical(TenantMixin, db.Model):
    facility_id = db.Column(db.Integer, db.ForeignKey("facility.id"), index=True)
    patient_id = patient_fk()
    company_id = db.Column(db.Integer, db.ForeignKey("company.id"))
    exam_date = db.Column(db.Date, default=today)
    exam_type = db.Column(db.String(40))
    findings = db.Column(db.Text)
    fitness = db.Column(db.String(40), default="Pending")
    certificate_no = db.Column(db.String(40))
    next_due = db.Column(db.Date)
    patient = db.relationship("Patient")
    company = db.relationship("Company")


class CareNote(TenantMixin, db.Model):
    facility_id = db.Column(db.Integer, db.ForeignKey("facility.id"), index=True)
    patient_id = patient_fk()
    note_date = db.Column(db.Date, default=today)
    shift = db.Column(db.String(20))
    note = db.Column(db.Text)
    recorded_by = db.Column(db.String(120))
    patient = db.relationship("Patient")


class MedAdmin(TenantMixin, db.Model):
    facility_id = db.Column(db.Integer, db.ForeignKey("facility.id"), index=True)
    patient_id = patient_fk()
    given_date = db.Column(db.Date, default=today)
    given_time = db.Column(db.String(10))
    medicine = db.Column(db.String(120))
    dose = db.Column(db.String(40))
    route = db.Column(db.String(20))
    given = db.Column(db.Boolean, default=True)
    given_by = db.Column(db.String(120))
    notes = db.Column(db.String(250))
    patient = db.relationship("Patient")


# ------------------------------------------------------------ stock & billing
class StockItem(TenantMixin, db.Model):
    facility_id = db.Column(db.Integer, db.ForeignKey("facility.id"), index=True)
    name = db.Column(db.String(150), nullable=False)
    category = db.Column(db.String(30), default="Drug")
    form = db.Column(db.String(40))
    strength = db.Column(db.String(40))
    unit = db.Column(db.String(20), default="unit")
    price = db.Column(db.Float, default=0)
    reorder_level = db.Column(db.Integer, default=0)
    prescription_only = db.Column(db.Boolean, default=False)
    controlled = db.Column(db.Boolean, default=False)
    active = db.Column(db.Boolean, default=True)
    listed = db.Column(db.Boolean, default=True)  # pharmacies: show availability to the network
    batches = db.relationship("StockBatch", backref="item", lazy="select")

    @property
    def on_hand(self):
        return sum(b.qty for b in self.batches if b.qty > 0)


class StockBatch(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    item_id = db.Column(db.Integer, db.ForeignKey("stock_item.id"), index=True)
    batch_no = db.Column(db.String(60))
    expiry = db.Column(db.Date)
    qty = db.Column(db.Integer, default=0)
    unit_cost = db.Column(db.Float, default=0)
    supplier = db.Column(db.String(120))
    received_on = db.Column(db.Date, default=today)


class StockMove(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    facility_id = db.Column(db.Integer, index=True)
    item_id = db.Column(db.Integer, db.ForeignKey("stock_item.id"))
    batch_id = db.Column(db.Integer, db.ForeignKey("stock_batch.id"))
    moved_at = db.Column(db.DateTime, default=datetime.utcnow)
    qty = db.Column(db.Integer)
    reason = db.Column(db.String(30))
    reference = db.Column(db.String(80))
    by = db.Column(db.String(120))
    item = db.relationship("StockItem")
    batch = db.relationship("StockBatch")


class Service(TenantMixin, db.Model):
    facility_id = db.Column(db.Integer, db.ForeignKey("facility.id"), index=True)
    name = db.Column(db.String(150), nullable=False)
    category = db.Column(db.String(40))
    price = db.Column(db.Float, default=0)
    nhis_tariff = db.Column(db.Float)
    active = db.Column(db.Boolean, default=True)


class Invoice(TenantMixin, db.Model):
    facility_id = db.Column(db.Integer, db.ForeignKey("facility.id"), index=True)
    number = db.Column(db.String(30), index=True)
    patient_id = db.Column(db.Integer, db.ForeignKey("patient.id"), nullable=True)
    walk_in_name = db.Column(db.String(120))
    invoice_date = db.Column(db.Date, default=today)
    payer = db.Column(db.String(20), default="Cash")
    status = db.Column(db.String(20), default="Unpaid")
    total = db.Column(db.Float, default=0)
    paid = db.Column(db.Float, default=0)
    claim_status = db.Column(db.String(20))
    notes = db.Column(db.String(250))
    created_by = db.Column(db.String(120))
    patient = db.relationship("Patient")
    lines = db.relationship("InvoiceLine", backref="invoice", cascade="all, delete-orphan")
    payments = db.relationship("Payment", backref="invoice", cascade="all, delete-orphan")

    @property
    def balance(self):
        return round((self.total or 0) - (self.paid or 0), 2)

    @property
    def customer(self):
        return self.patient.full_name if self.patient else (self.walk_in_name or "Walk-in")


class InvoiceLine(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    invoice_id = db.Column(db.Integer, db.ForeignKey("invoice.id"), index=True)
    description = db.Column(db.String(200))
    service_id = db.Column(db.Integer, db.ForeignKey("service.id"))
    stock_item_id = db.Column(db.Integer, db.ForeignKey("stock_item.id"))
    qty = db.Column(db.Float, default=1)
    unit_price = db.Column(db.Float, default=0)
    amount = db.Column(db.Float, default=0)


class Payment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    invoice_id = db.Column(db.Integer, db.ForeignKey("invoice.id"), index=True)
    paid_on = db.Column(db.Date, default=today)
    amount = db.Column(db.Float)
    method = db.Column(db.String(20))
    reference = db.Column(db.String(80))
    received_by = db.Column(db.String(120))


# ------------------------------------------------------------- network
class RegisterEntry(db.Model):
    """One row of the public register of facilities (name, type, place, validity)."""
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(250), nullable=False)
    name_key = db.Column(db.String(250), index=True)
    ftype = db.Column(db.String(120))
    region = db.Column(db.String(60), index=True)
    district = db.Column(db.String(120), index=True)
    town = db.Column(db.String(120))
    ownership = db.Column(db.String(60))
    issued = db.Column(db.Date)
    expiry = db.Column(db.Date)
    source = db.Column(db.String(20), default="sample")   # sample | import

    @property
    def valid(self):
        return bool(self.expiry and self.expiry >= date.today())


class Referral(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20), index=True)
    from_facility_id = db.Column(db.Integer, db.ForeignKey("facility.id"), index=True)
    to_facility_id = db.Column(db.Integer, db.ForeignKey("facility.id"), index=True, nullable=True)
    to_name = db.Column(db.String(200))           # receiving facility outside the network
    patient_id = db.Column(db.Integer, db.ForeignKey("patient.id"), nullable=True)  # sender's record
    patient_name = db.Column(db.String(160))
    snapshot = db.Column(db.Text)                 # JSON: what the patient agreed to share
    urgency = db.Column(db.String(20), default="Routine")
    specialty = db.Column(db.String(80))
    reason = db.Column(db.Text)
    summary = db.Column(db.Text)                  # clinical summary / pharmacist note
    consent = db.Column(db.Boolean, default=False)
    status = db.Column(db.String(20), default="Sent", index=True)
    response_note = db.Column(db.Text)
    counter_note = db.Column(db.Text)             # feedback from the receiving facility
    received_patient_id = db.Column(db.Integer)   # receiver's patient record after import
    created_by = db.Column(db.String(120))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow)
    from_facility = db.relationship("Facility", foreign_keys=[from_facility_id])
    to_facility = db.relationship("Facility", foreign_keys=[to_facility_id])
    patient = db.relationship("Patient")


class Ambulance(TenantMixin, db.Model):
    facility_id = db.Column(db.Integer, db.ForeignKey("facility.id"), index=True)
    call_sign = db.Column(db.String(40), nullable=False)
    reg_no = db.Column(db.String(30))
    kind = db.Column(db.String(40), default="Basic life support")
    status = db.Column(db.String(20), default="Available", index=True)
    phone = db.Column(db.String(40))
    crew = db.Column(db.String(200))
    equipment = db.Column(db.String(300))
    listed = db.Column(db.Boolean, default=True)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow)
    facility = db.relationship("Facility")


class AmbulanceRequest(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    ambulance_id = db.Column(db.Integer, db.ForeignKey("ambulance.id"), index=True)
    owner_facility_id = db.Column(db.Integer, db.ForeignKey("facility.id"), index=True)
    from_facility_id = db.Column(db.Integer, db.ForeignKey("facility.id"), index=True)
    referral_id = db.Column(db.Integer, db.ForeignKey("referral.id"), nullable=True)
    patient_name = db.Column(db.String(160))
    condition = db.Column(db.String(250))
    pickup = db.Column(db.String(200))
    destination = db.Column(db.String(200))
    urgency = db.Column(db.String(20), default="Urgent")
    contact_phone = db.Column(db.String(40))
    status = db.Column(db.String(20), default="Requested", index=True)
    response_note = db.Column(db.String(300))
    created_by = db.Column(db.String(120))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow)
    ambulance = db.relationship("Ambulance")
    owner = db.relationship("Facility", foreign_keys=[owner_facility_id])
    requester = db.relationship("Facility", foreign_keys=[from_facility_id])


class Prescription(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20), index=True)
    from_facility_id = db.Column(db.Integer, db.ForeignKey("facility.id"), index=True)
    pharmacy_id = db.Column(db.Integer, db.ForeignKey("facility.id"), index=True)
    patient_id = db.Column(db.Integer, db.ForeignKey("patient.id"), nullable=True)
    patient_name = db.Column(db.String(160))
    snapshot = db.Column(db.Text)  # JSON shared with consent (age, sex, allergies, weight, diagnosis...)
    prescriber = db.Column(db.String(120))
    diagnosis = db.Column(db.String(200))
    notes = db.Column(db.Text)
    consent = db.Column(db.Boolean, default=False)
    delivery = db.Column(db.String(20), default="Pick-up")
    status = db.Column(db.String(20), default="Sent", index=True)
    response_note = db.Column(db.String(300))
    invoice_id = db.Column(db.Integer)            # pharmacy's invoice when dispensed
    pharmacy_patient_id = db.Column(db.Integer)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow)
    from_facility = db.relationship("Facility", foreign_keys=[from_facility_id])
    pharmacy = db.relationship("Facility", foreign_keys=[pharmacy_id])
    patient = db.relationship("Patient")
    items = db.relationship("PrescriptionItem", backref="rx", cascade="all, delete-orphan", lazy="selectin")


class PrescriptionItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    prescription_id = db.Column(db.Integer, db.ForeignKey("prescription.id"), index=True)
    drug = db.Column(db.String(160), nullable=False)
    dose = db.Column(db.String(60))
    frequency = db.Column(db.String(60))
    duration = db.Column(db.String(60))
    qty = db.Column(db.Integer, default=1)
    stock_item_id = db.Column(db.Integer)   # the pharmacy's matching stock item
    supplied_qty = db.Column(db.Integer)


class Notification(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    facility_id = db.Column(db.Integer, db.ForeignKey("facility.id"), index=True)
    kind = db.Column(db.String(30))
    title = db.Column(db.String(200))
    body = db.Column(db.String(300))
    href = db.Column(db.String(200))
    read = db.Column(db.Boolean, default=False, index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class AppSetting(db.Model):
    """Platform-wide settings the admin can change (announcement banner etc.)."""
    key = db.Column(db.String(60), primary_key=True)
    value = db.Column(db.Text)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow)
