"""
HeFRA licensing requirements, encoded per facility type.

Source: HeFRA "License Requirement" page (hefra.gov.gh/license-requirement/):
  - General Requirements, Version 1.4 (18 Jan 2018)
  - Specific Requirements documents, Version 1.3 (17 Nov 2017), one per facility type
These documents were re-uploaded by HeFRA in Oct 2025. Confirm with HeFRA Licensing
that they are still the current versions before relying on them.

Everything the compliance engine checks comes from this file, so updating a rule
here updates every facility of that type.
"""

HEFRA_BASE = "https://hefra.gov.gh/wp-content/uploads/2025/10/"

# --------------------------------------------------------------------------
# Staff cadres and the professional council each registers with
# --------------------------------------------------------------------------
CADRES = {
    "medical_doctor": ("Medical Doctor / Medical Officer", "MDC"),
    "specialist": ("Specialist / Consultant", "MDC"),
    "psychiatrist": ("Psychiatrist", "MDC"),
    "ophthalmologist": ("Ophthalmologist", "MDC"),
    "ent_specialist": ("ENT Specialist", "MDC"),
    "occ_physician": ("Occupational Health Physician", "MDC"),
    "radiologist": ("Radiologist", "MDC"),
    "dental_surgeon": ("Dental Surgeon", "MDC"),
    "doctor_anaesthetist": ("Doctor Anaesthetist", "MDC"),
    "physician_assistant": ("Physician Assistant", "MDC"),
    "pa_anaesthetist": ("Physician Assistant Anaesthetist", "MDC"),
    "professional_nurse": ("Professional / General Nurse", "N&MC"),
    "nurse_practitioner": ("Nurse Practitioner", "N&MC"),
    "midwife": ("Midwife", "N&MC"),
    "community_health_nurse": ("Community Health Nurse", "N&MC"),
    "mental_health_nurse": ("Mental Health Nurse", "N&MC"),
    "ophthalmic_nurse": ("Ophthalmic Nurse", "N&MC"),
    "ent_nurse": ("ENT Nurse", "N&MC"),
    "occ_health_nurse": ("Occupational Health Nurse", "N&MC"),
    "pharmacist": ("Pharmacist", "Pharmacy Council"),
    "otc_seller": ("OTC Medicine Seller (licensed)", "Pharmacy Council"),
    "pharmacy_technician": ("Pharmacy Technician / Dispensing Assistant", "Pharmacy Council"),
    "lab_scientist": ("Medical Laboratory Scientist", "AHPC"),
    "lab_technician": ("Medical Laboratory Technician", "AHPC"),
    "radiographer": ("Radiographer", "AHPC"),
    "sonographer": ("Sonographer", "AHPC"),
    "imaging_technician": ("Imaging Technician (degree / 2-yr diploma)", "AHPC"),
    "radiography_assistant": ("Radiography Assistant", "AHPC"),
    "physiotherapist": ("Physiotherapist", "AHPC"),
    "physio_assistant": ("Physiotherapy Assistant", "AHPC"),
    "optometrist": ("Optometrist", "AHPC"),
    "optician": ("Optician / Optical Dispensing Technician", "AHPC"),
    "dental_assistant": ("Dental Surgical Assistant", "AHPC"),
    "ent_assistant": ("ENT Assistant", "AHPC"),
    "occ_technician": ("Occupational Health Technician", ""),
    "clinical_health_assistant": ("Clinical Health Assistant", ""),
    "hospital_assistant": ("Hospital Assistant / Orderly", ""),
    "ward_assistant": ("Ward Assistant", ""),
    "female_attendant": ("Attendant (imaging / female patients)", ""),
    "health_administrator": ("Health Administrator / CEO", ""),
    "records_officer": ("Medical Records Officer", ""),
    "admin_staff": ("Administrative Staff", ""),
    "accountant": ("Accountant / Finance", ""),
    "cleaner": ("Cleaner", ""),
    "security": ("Security", ""),
    "other": ("Other", ""),
}

COUNCILS = ["MDC", "N&MC", "AHPC", "Pharmacy Council", "Other / none"]

GROUP = {
    "doctors": ["medical_doctor", "specialist", "psychiatrist", "ophthalmologist",
                "ent_specialist", "occ_physician", "radiologist", "dental_surgeon",
                "doctor_anaesthetist"],
    "nurses_midwives": ["professional_nurse", "nurse_practitioner", "midwife",
                        "community_health_nurse", "mental_health_nurse",
                        "ophthalmic_nurse", "ent_nurse", "occ_health_nurse"],
    "prof_nurses": ["professional_nurse", "nurse_practitioner", "mental_health_nurse",
                    "ophthalmic_nurse", "ent_nurse", "occ_health_nurse",
                    "community_health_nurse"],
    "radiographer_or_attendant": ["radiographer", "sonographer", "radiography_assistant",
                                  "female_attendant"],
    "anaesthetists": ["doctor_anaesthetist", "pa_anaesthetist"],
}

# --------------------------------------------------------------------------
# Documents (General Requirements V1.4 + type-specific permits)
# --------------------------------------------------------------------------
DOC_TYPES = {
    "block_plan": ("Block plan of the facility", False),
    "site_approval": ("Site suitability approval (District/Municipal/Metro planning authority)", False),
    "epa": ("Environmental Protection Agency clearance", True),
    "waste_plan": ("Medical waste disposal plan", False),
    "waste_contract": ("Waste collection contract (e.g. Zoomlion)", True),
    "services_list": ("List of services to be provided", False),
    "equipment_list": ("List of equipment", False),
    "financials": ("Evidence of financial capability (audited accounts / statements)", True),
    "business_reg": ("Registrar-General business registration certificates", False),
    "fire_cert": ("Ghana National Fire Service clearance certificate", True),
    "nra_cert": ("Nuclear Regulatory Authority certificate", True),
    "insurance": ("Insurance policy", True),
    "social_welfare": ("Social Welfare Department registration", True),
    "catering_fda": ("FDA-certified catering facility / caterer agreement", True),
    "food_hygiene": ("Food hygiene certificates for catering staff", True),
    "pharmacy_council": ("Pharmacy Council location / premises approval", True),
    "hefra_payment": ("HeFRA application / annual retention fee receipt", True),
    "nhia_accreditation": ("NHIA accreditation certificate (if NHIS provider)", True),
    "other": ("Other document", True),
}

GENERAL_DOCS = ["block_plan", "site_approval", "epa", "waste_plan", "services_list",
                "equipment_list", "financials", "business_reg", "fire_cert", "hefra_payment"]

# --------------------------------------------------------------------------
# Premises / safety items repeated across most clinical documents
# --------------------------------------------------------------------------
BASE_PREMISES = [
    "Information desk",
    "Waiting / reception area at least 4 x 3 m (seating, registration table, records storage)",
    "Weighing scale and stadiometer at reception",
    "Washable floors with floor drains",
    "Clean patient toilet and bath facilities",
    "Adequate general water supply",
    "Constant electricity with a working alternative power supply",
    "Access for disabled and elderly users",
    "Mosquito netting on windows and doors",
    "Separate work, storage and administrative areas",
    "Parking area",
]
CLINICAL_ROOMS = [
    "Triage area and nurses' bay",
    "Consulting room at least 4 x 3 m with examination couch and handwash basin",
    "Treatment room at least 2 x 3 m with instrument cabinet",
    "Sluice room",
    "Medical records department",
]
SAFETY_ITEMS = [
    "Licence displayed prominently where the public can see it",
    "Department, directional, warning, evacuation and hazard signage",
    "Handwashing and waste-disposal posters; cleaning schedules",
    "PPE available: aprons, masks, gloves, covered shoes, lab coats",
    "Colour-coded biohazard and sharps waste disposal procedures",
    "Marked emergency exits that open from inside",
    "First aid kit available",
    "Smoke detectors",
    "Disinfectant supply and pest control in place",
    "Chemicals labelled and stored by compatibility (COSHH)",
    "Written SOPs for main procedures",
]
BASIC_DIAG = ["Thermometer", "Stethoscope", "Sphygmomanometer", "Diagnostic set",
              "Glucometer", "Adult weighing scale", "Stadiometer"]
BASIC_PROC = ["Sterilizer / autoclave", "Dressing trolley / tray", "Emergency tray",
              "Suture kit", "Wheelchair", "Stretcher", "Patient trolley"]
RESUS = ["Resuscitation set (ambu bag, oxygen, suction machine)"]
IMAGING_COMMON_PREMISES = [
    "Information desk",
    "Waiting / reception area separate from the radiation area",
    "Changing room",
    "Protective cubicle",
    "Processing room with processors and drier",
    "Clean patient toilet and bath facilities",
    "Washable floors with floor drains",
    "Backup generator, UPS and emergency lighting",
    "Constant electricity with alternative supply",
]
IMAGING_COMMON_EQUIP = ["Viewing box", "Boyle's trolley in protective cubicle",
                        "Resuscitation equipment (suction, emergency drugs)",
                        "Wheelchair", "Patient trolley"]

CORE_MODULES = ["dashboard", "compliance", "documents", "staff", "equipment", "safety",
                "reports", "users"]

MODULE_LABELS = {
    "patients": "Patients",
    "visits": "OPD / Consultations",
    "billing": "Billing & Payments",
    "stock": "Pharmacy & Stores",
    "mch": "Maternal & Child Health",
    "inpatient": "Wards & Admissions",
    "lab": "Laboratory",
    "imaging": "Imaging",
    "theatre": "Theatre",
    "procedures": "Procedures & Sessions",
    "optical": "Spectacle Orders",
    "occhealth": "Occupational Health",
    "residents": "Resident Care",
}


def _t(code, name, group, pdf, **kw):
    d = {"code": code, "name": name, "group": group,
         "source": HEFRA_BASE + pdf if pdf else None,
         "in_charge": None, "staff": [], "premises": [], "equipment": [],
         "documents": list(GENERAL_DOCS), "min_beds": None, "obs_beds": None,
         "workload": None, "modules": [], "services": [], "not_allowed": [],
         "checks": [], "catering_if_wards": False}
    d.update(kw)
    return d


def S(label, cadres, n, sex=None):
    """A staffing minimum: at least n active staff from these cadres (optionally of one sex)."""
    if isinstance(cadres, str):
        cadres = GROUP.get(cadres, [cadres])
    return {"label": label, "cadres": cadres, "min": n, "sex": sex}


TYPES = {}


def add(t):
    TYPES[t["code"]] = t


# ---------------------------- PRIMARY CARE -------------------------------
add(_t("chps", "CHPS Compound", "Primary care",
       "1.-SPECIFIC-REQUIREMENTS-FOR-CHPS-COMPOUND-V1.3.pdf",
       in_charge={"label": "Community Health Nurse, Midwife or General Nurse, 5+ yrs post-qualification (N&MC)",
                  "cadres": ["community_health_nurse", "midwife", "professional_nurse"], "years": 5},
       staff=[S("In-charge plus at least 1 professional nurse / nurse practitioner", "nurses_midwives", 2)],
       premises=BASE_PREMISES + CLINICAL_ROOMS,
       equipment=BASIC_DIAG + ["Fetoscope", "Baby weighing scale", "Dressing trolley / tray",
                               "Emergency tray", "Sterilizer / autoclave", "Adult hospital bed",
                               "Wheelchair", "Stretcher", "Patient trolley"],
       modules=["patients", "visits", "billing", "stock", "mch", "lab"],
       services=["Minor ailments, basic care", "Health promotion", "FP, ANC, PNC, EPI, RCH, PMTCT",
                 "Normal deliveries (optional)", "RDT, FBS, HIV screening, pregnancy test"],
       not_allowed=["Caesarean sections"]))

add(_t("health_centre", "Health Centre", "Primary care",
       "2.-SPECIFIC-REQUIREMENTS-FOR-HEALTH-CENTRE-V1.3.pdf",
       in_charge={"label": "Physician Assistant, 5+ yrs post-qualification (MDC)",
                  "cadres": ["physician_assistant"], "years": 5},
       staff=[S("At least 1 midwife", ["midwife"], 1),
              S("1 midwife + at least 2 nurses / midwives (3 total)", "nurses_midwives", 3)],
       premises=BASE_PREMISES + CLINICAL_ROOMS + [
           "Accident & emergency room",
           "Lying-in room",
           "Labour room with delivery bed, oxygen, resuscitation equipment and suction",
           "Male, female and children's wards"],
       equipment=BASIC_DIAG + ["Fetoscope", "Baby weighing scale", "Suture kit", "Emergency tray",
                               "Delivery bed"] + RESUS + ["Sterilizer / autoclave",
                               "Adult hospital bed", "Wheelchair", "Stretcher", "Patient trolley"],
       modules=["patients", "visits", "billing", "stock", "mch", "inpatient", "lab"],
       services=["Basic & primary care", "Long-term FP, ANC, PNC, EPI, RCH, PMTCT",
                 "Normal deliveries", "Dispensary", "Basic lab (RDT, FBS, HIV, pregnancy, Hb, basic chemistry)",
                 "Eye care / mental health (optional)"],
       not_allowed=["Caesarean sections"], catering_if_wards=True))

add(_t("clinic", "Clinic", "Primary care",
       "3.-SPECIFIC-REQUIREMENTS-FOR-CLINIC-V1.3.pdf",
       in_charge={"label": "Medical Doctor, 5+ yrs post-qualification (MDC)",
                  "cadres": ["medical_doctor", "specialist"], "years": 5},
       staff=[S("At least 2 professional nurses / nurse practitioners / midwives", "nurses_midwives", 2)],
       premises=BASE_PREMISES + CLINICAL_ROOMS + [
           "Accident & emergency room", "Lying-in room",
           "Labour room with delivery bed, oxygen, suction and resuscitation equipment",
           "Male, female and children's wards with handwashing at entrance, bathing and toilets",
           "Dispensary", "Basic laboratory"],
       equipment=BASIC_DIAG + ["Fetoscope", "Baby weighing scale", "Delivery tray", "Delivery bed",
                               "Adult hospital bed"] + BASIC_PROC + RESUS,
       obs_beds=2,
       modules=["patients", "visits", "billing", "stock", "mch", "inpatient", "lab", "theatre"],
       services=["Basic & primary care, minor surgery", "FP, ANC, PNC, EPI, RCH, PMTCT, normal deliveries",
                 "Dispensary", "Basic lab incl. AFB"],
       not_allowed=["Caesarean sections unless the clinic has a theatre and operating staff"],
       catering_if_wards=True))

add(_t("maternity_home", "Maternity Home", "Primary care",
       "13.-SPECIFIC-REQUIREMENTS-FOR-A-MATERNITY-HOME-V1.3.pdf",
       in_charge={"label": "Professional Midwife, 5+ yrs post-qualification (N&MC)",
                  "cadres": ["midwife"], "years": 5},
       staff=[S("In-charge plus at least 1 practising midwife", ["midwife"], 2),
              S("At least 2 professional nurses", "prof_nurses", 2),
              S("At least 2 hospital assistants", ["hospital_assistant"], 2),
              S("At least 1 administrative staff", ["admin_staff", "health_administrator", "accountant"], 1),
              S("At least 1 medical records officer", ["records_officer"], 1)],
       premises=BASE_PREMISES + [
           "Consulting room at least 4 x 3 m", "Treatment room at least 2 x 3 m",
           "Labour room at least 4 x 3 m", "Lying-in room", "Maternity wards",
           "Sluice room", "Dispensary", "Basic laboratory", "Medical records department",
           "Central sterile supply"],
       equipment=["Thermometer", "Stethoscope", "Sphygmomanometer", "Fetoscope",
                  "Adult weighing scale", "Baby weighing scale", "Stadiometer",
                  "Sterilizer / autoclave", "Emergency tray", "Suture kit"] + RESUS + [
                  "Baby resuscitation table", "Delivery bed", "Delivery tray",
                  "Emergency obstetric packs (PPH, eclampsia)", "Adult hospital bed",
                  "Baby cot", "Wheelchair", "Stretcher"],
       obs_beds=2,
       checks=["Proof of access to a medical practitioner (signed agreement)"],
       modules=["patients", "visits", "billing", "stock", "mch", "inpatient", "lab"],
       services=["Minor ailments", "EPI, FP, ANC, PNC, RCH, PMTCT", "Normal deliveries",
                 "Dispensary", "Basic laboratory"],
       catering_if_wards=True))

# ---------------------------- HOSPITALS ----------------------------------
HOSP_PREMISES = BASE_PREMISES + CLINICAL_ROOMS + [
    "Accident & emergency with small emergency theatre",
    "Operating theatres with attached recovery room",
    "Laboratory", "Blood bank", "Pharmacy", "Central sterile supply", "Fever unit",
    "X-ray room(s)", "Lying-in room and labour room",
    "Separate male, female, children's and maternity wards",
    "Observation ward (at least 2 beds)",
    "Departments: Eye, ENT, Dental, Mental Health, Public Health",
    "Departments: General Surgery, O&G, Paediatrics, Internal Medicine",
    "Incinerator, covered dump pit and septic tanks",
    "Safe place to hold corpses for up to 12 hours",
    "24-hour security-manned entrance",
]
HOSP_EQUIP = BASIC_DIAG + ["Fetoscope", "Baby weighing scale"] + BASIC_PROC + RESUS + [
    "Baby resuscitation table", "Emergency obstetric packs (PPH, eclampsia)", "Delivery bed",
    "Adult hospital bed", "Paediatric bed", "Baby cot", "Immobilisation devices",
    "Anaesthetic machine", "Patient monitor", "Oxygen delivery system",
    "Theatre lamp", "Theatre table", "Ultrasound machine", "Ambulance"]
HOSP_MODULES = ["patients", "visits", "billing", "stock", "mch", "inpatient", "lab",
                "imaging", "theatre", "procedures"]

add(_t("primary_hospital", "Primary Hospital", "Hospitals",
       "9.-SPECIFIC-REQUIREMENTS-FOR-A-PRIMARY-HOSPITAL-V1.3.pdf",
       in_charge={"label": "Medical Doctor, 5+ yrs post-qualification (MDC)",
                  "cadres": ["medical_doctor", "specialist"], "years": 5},
       staff=[S("In-charge plus at least 2 medical doctors", "doctors", 3),
              S("At least 8 professional nurses / midwives", "nurses_midwives", 8),
              S("At least 1 pharmacist", ["pharmacist"], 1),
              S("At least 1 medical laboratory scientist", ["lab_scientist"], 1),
              S("At least 1 anaesthetist", "anaesthetists", 1)],
       premises=HOSP_PREMISES, equipment=HOSP_EQUIP, obs_beds=2,
       checks=["Heads of department are full-time senior specialists / consultants (MDC)",
               "Director of Nursing at Deputy Director level (MSc Nursing, midwifery & public health certs)",
               "At least 2 ward assistants per ward and 4 orderlies per department"],
       modules=HOSP_MODULES, catering_if_wards=True,
       services=["General OPD & inpatient", "Maternal & child health incl. CS",
                 "Emergency & ambulance", "Lab & ultrasound", "Blood bank, pharmacy"]))

add(_t("secondary_hospital", "Secondary Hospital", "Hospitals",
       "10.-SPECIFIC-REQUIREMENTS-FOR-A-SECONDARY-HOSPITAL-V1.3.pdf",
       in_charge={"label": "CEO / Medical Director with a master's degree (management team per HeFRA)",
                  "cadres": ["health_administrator", "specialist", "medical_doctor"], "years": 5},
       staff=[S("At least 13 medical officers", "doctors", 13),
              S("At least 150 professional nurses / midwives", "nurses_midwives", 150),
              S("At least 4 pharmacists", ["pharmacist"], 4),
              S("At least 4 medical laboratory scientists", ["lab_scientist"], 4),
              S("At least 2 physiotherapists", ["physiotherapist"], 2),
              S("At least 1 doctor anaesthetist", ["doctor_anaesthetist"], 1),
              S("At least 3 physician assistant anaesthetists", ["pa_anaesthetist"], 3),
              S("At least 1 radiographer", ["radiographer"], 1),
              S("At least 3 radiography assistants", ["radiography_assistant"], 3)],
       premises=HOSP_PREMISES + ["Air conditioning"], equipment=HOSP_EQUIP + [
           "CT scanner", "MRI machine", "Mammography machine", "ECG machine", "EEG machine"],
       min_beds=350, obs_beds=2,
       checks=["Board chairman is not a hospital employee",
               "At least one woman among the 3 non-ex-officio board members",
               "Finance & audit directors hold CA / ACCA or equivalent",
               "At least 2 senior specialists / consultants per department",
               "Specialists for all mandatory and applicable optional services"],
       modules=HOSP_MODULES, catering_if_wards=True,
       services=["Mandatory: Eye, ENT, Dental, Mental Health, Public Health, Surgery, O&G, Paeds, Medicine",
                 "Referral point for other facilities"]))

add(_t("tertiary_hospital", "Tertiary Hospital", "Hospitals",
       "11.-SPECIFIC-REQUIREMENTS-FOR-A-TERTIARY-HOSPITAL-V1.3.pdf",
       in_charge={"label": "CEO with a master's degree (full management team per HeFRA)",
                  "cadres": ["health_administrator", "specialist", "medical_doctor"], "years": 5},
       staff=[S("At least 13 medical officers", "doctors", 13),
              S("At least 170 professional nurses / midwives", "nurses_midwives", 170),
              S("At least 5 pharmacists", ["pharmacist"], 5),
              S("At least 5 medical laboratory scientists", ["lab_scientist"], 5),
              S("At least 4 physiotherapists", ["physiotherapist"], 4),
              S("At least 2 doctor anaesthetists", ["doctor_anaesthetist"], 2),
              S("At least 3 physician assistant anaesthetists", ["pa_anaesthetist"], 3),
              S("At least 1 radiographer", ["radiographer"], 1),
              S("At least 3 radiography assistants", ["radiography_assistant"], 3)],
       premises=HOSP_PREMISES, equipment=HOSP_EQUIP + [
           "CT scanner", "MRI machine", "Mammography machine", "ECG machine", "EEG machine"],
       min_beds=500, obs_beds=2,
       checks=["Board includes at least one woman",
               "Directors of Administration, Finance, Clinical, Nursing and Pharmacy appointed per HeFRA qualifications",
               "Research and training programmes in place"],
       modules=HOSP_MODULES, catering_if_wards=True,
       services=["Ultimate referral point", "Research & training"]))

# ---------------------------- SPECIALIST CLINICS ------------------------
add(_t("psychiatric_clinic", "Psychiatric Clinic", "Specialist clinics",
       "4.-SPECIFIC-REQUIREMENTS-FOR-A-PSYCHIATRIC-CLINIC-V1.3.pdf",
       in_charge={"label": "Psychiatrist (MDC)", "cadres": ["psychiatrist"], "years": 0},
       staff=[S("At least 2 mental health nurses", ["mental_health_nurse"], 2)],
       premises=BASE_PREMISES + CLINICAL_ROOMS + ["Separate male and female wards", "Dispensary"],
       equipment=BASIC_DIAG + BASIC_PROC + RESUS + ["Drip stand", "Adult hospital bed"],
       obs_beds=2,
       checks=["Comprehensive emergency plan and referral system", "Staff trained in first aid"],
       modules=["patients", "visits", "billing", "stock", "inpatient", "lab", "procedures"],
       services=["Psychiatric treatment", "Drug & alcohol rehabilitation", "Counselling",
                 "Basic lab (RDT, Hb, basic chemistry)"],
       catering_if_wards=True))

add(_t("dental_clinic", "Dental Clinic", "Specialist clinics",
       "5.-SPECIFIC-REQUIREMENTS-FOR-DENTAL-CLINIC-V1.3.pdf",
       in_charge={"label": "Dental Surgeon, 5+ yrs post-qualification (MDC)",
                  "cadres": ["dental_surgeon"], "years": 5},
       staff=[S("At least 1 dental surgical assistant", ["dental_assistant"], 1)],
       premises=BASE_PREMISES + ["Nurses' bay / room", "Dental office / consulting room at least 14 m2",
                                 "Central sterile supply department", "Operating theatre",
                                 "Sluice room", "Medical records area", "Dispensary"],
       equipment=["Dental unit with compressor", "Sterilizer / autoclave", "Extraction forceps and elevators",
                  "Amalgamator", "Filling instruments", "Dental syringes and anaesthetic cartridges",
                  "Dentist and assistant stools", "Examination sets", "Three-way syringe",
                  "X-ray viewing box", "Heavy-duty suction", "Halogen light", "Saliva ejector",
                  "Light-cure machine", "Wheelchair"],
       checks=["Compressed gas cylinders secured and labelled"],
       modules=["patients", "visits", "billing", "stock", "procedures"],
       services=["Cleaning, fillings, extractions", "Root canal, crowns, dentures, implants, braces",
                 "Gum surgery", "Health promotion"]))

add(_t("eye_clinic", "Eye Clinic", "Specialist clinics",
       "8A.-SPECIFIC-REQUIREMENTS-FOR-EYE-CLINIC-V1.3.pdf",
       in_charge={"label": "Ophthalmologist, 5+ yrs post-qualification (MDC)",
                  "cadres": ["ophthalmologist"], "years": 5},
       staff=[S("At least 1 optometrist", ["optometrist"], 1),
              S("At least 1 optician", ["optician"], 1),
              S("At least 2 ophthalmic nurses", ["ophthalmic_nurse"], 2)],
       premises=BASE_PREMISES + CLINICAL_ROOMS + ["Operating theatre", "Central sterile supply",
                                                  "Dispensary"],
       equipment=["Slit lamp", "Ophthalmoscope", "Retinoscope", "Trial lens set / phoropter",
                  "Visual field machine", "Autorefractor / keratometer", "Sterilizer / autoclave",
                  "Basic surgical sets", "Operating microscope", "Oxygen delivery system"] + RESUS,
       obs_beds=2,
       modules=["patients", "visits", "billing", "stock", "procedures", "theatre", "optical", "inpatient"],
       services=["Medical, surgical and optical eye care", "Eye surgery", "Dispensary"]))

add(_t("optometry_centre", "Optometry Centre", "Specialist clinics",
       "8B.-SPECIFIC-REQUIREMENTS-FOR-OPTOMETRY-CENTRE-V1.3.pdf",
       in_charge={"label": "Optometrist, 5+ yrs post-qualification (AHPC)",
                  "cadres": ["optometrist"], "years": 5},
       premises=BASE_PREMISES + ["Examination room with couch", "Medical records department"],
       equipment=["Ophthalmoscope", "Retinoscope", "Tonometer", "Trial lens set / phoropter",
                  "Sterilizer / autoclave", "Diagnostic and therapeutic eye drops"],
       modules=["patients", "visits", "billing", "stock", "procedures", "optical"],
       services=["First-line eye disease treatment", "Refraction"],
       not_allowed=["Any surgery"]))

add(_t("optical_centre", "Optical Centre", "Specialist clinics",
       "8C.-SPECIFIC-REQUIREMENTS-FOR-OPTICAL-CENTRE-V1.3.pdf",
       in_charge={"label": "Optical Dispensing Technician, 5+ yrs post-qualification (AHPC)",
                  "cadres": ["optician"], "years": 5},
       premises=BASE_PREMISES + ["Examination room with couch", "Medical records department"],
       equipment=["Flashlight", "Angle-poised lamp", "Sterilizer / autoclave", "Pliers and cutters",
                  "Pupilometer", "Distometer", "Polariscope", "Hot-air frame warmer", "Wheelchair"],
       modules=["patients", "billing", "stock", "optical"],
       services=["Designing, fitting and dispensing corrective lenses"]))

add(_t("ent_clinic", "ENT Clinic", "Specialist clinics",
       "8D.-SPECIFIC-REQUIREMENTS-FOR-ENT-CLINIC-V1.3.pdf",
       in_charge={"label": "ENT Specialist, 5+ yrs post-qualification (MDC)",
                  "cadres": ["ent_specialist"], "years": 5},
       staff=[S("At least 1 ENT assistant", ["ent_assistant"], 1),
              S("At least 1 ENT nurse", ["ent_nurse"], 1)],
       premises=BASE_PREMISES + CLINICAL_ROOMS + ["Dispensary"],
       equipment=BASIC_DIAG + ["ENT examination table", "Headlamp / head mirror", "Auroscope",
                               "Audiometer", "Fibre-optic naso-laryngo-pharyngoscope",
                               "Tympanometer", "BERA equipment", "Suction machine", "Suture kit",
                               "Sterilizer / autoclave", "Wheelchair", "Patient trolley"] + RESUS,
       obs_beds=2,
       modules=["patients", "visits", "billing", "stock", "procedures", "inpatient"],
       services=["Ear, nose and throat treatment"]))

add(_t("physiotherapy_centre", "Physiotherapy Centre", "Specialist clinics",
       "16.-SPECIFIC-REQUIREMENTS-FOR-PHYSIOTHERAPY-CENTRE-V1.3.pdf",
       in_charge={"label": "Physiotherapist, 5+ yrs post-qualification (AHPC)",
                  "cadres": ["physiotherapist"], "years": 5},
       staff=[S("At least 2 trained physiotherapy assistants", ["physio_assistant"], 2)],
       premises=BASE_PREMISES + ["Consulting room at least 4 x 3 m with couch and handwash basin",
                                 "Treatment room at least 2 x 3 m", "Well-equipped gym",
                                 "Medical records department"],
       equipment=["Bicycle ergometer", "Parallel bars", "Traction machine", "Treadmill",
                  "Shortwave diathermy", "Therapeutic ultrasound", "Electrical stimulator",
                  "Walking frames and crutches", "Wheelchair", "Sphygmomanometer",
                  "Stadiometer", "Adult weighing scale"],
       modules=["patients", "visits", "billing", "procedures"],
       services=["Manual therapy", "Rehabilitation, education and advice"]))

add(_t("occupational_health_centre", "Occupational Health Centre", "Specialist clinics",
       "17.-SPECIFIC-REQUIREMENTS-FOR-OCCUPATIONAL-HEALTH-CENTRE-V1.3.pdf",
       in_charge={"label": "Occupational Health Physician, 5+ yrs post-qualification (MDC)",
                  "cadres": ["occ_physician"], "years": 5},
       premises=BASE_PREMISES + CLINICAL_ROOMS + ["Well-equipped gym", "Basic laboratory",
                                                  "X-ray", "Dispensary", "Adult beds"],
       equipment=["Stethoscope", "Thermometer", "Sterilizer / autoclave", "Cold sterilizer",
                  "Wall-mounted otoscope / ophthalmoscope", "Sphygmomanometer",
                  "Electrocardiograph (ECG)", "Audiometer", "Vision screening apparatus",
                  "Spirometer", "Suction machine", "Slit lamp",
                  "Automatic external defibrillator (AED)", "Suture kit",
                  "Rehabilitation equipment (diathermy, stimulators)"] + RESUS,
       checks=["Physician assistants and nurses have industrial clinic exposure",
               "Physician assistants and nurses are never rostered alone in the clinic"],
       modules=["patients", "visits", "billing", "stock", "occhealth", "lab", "imaging", "procedures"],
       services=["Pre-employment and periodic medicals", "Drug screening & toxicology",
                 "Occupational hygiene", "Safety audits"]))

add(_t("nursing_home", "Nursing Home", "Specialist clinics",
       "12.-SPECIFIC-REQUIREMENTS-FOR-A-NURSING-HOME-V1.3.pdf",
       in_charge={"label": "Full-time Nurse, 5+ yrs post-qualification (N&MC)",
                  "cadres": ["professional_nurse", "nurse_practitioner", "mental_health_nurse"], "years": 5},
       staff=[S("In-charge plus at least 2 professional nurses", "prof_nurses", 3),
              S("At least 2 hospital assistants", ["hospital_assistant"], 2),
              S("At least 1 administrative staff", ["admin_staff", "health_administrator", "accountant"], 1),
              S("At least 1 medical records officer", ["records_officer"], 1)],
       premises=BASE_PREMISES + ["Office at least 4 x 3 m", "Consulting room at least 4 x 3 m",
                                 "Accident & emergency room", "Medical records department",
                                 "Separate male and female wards with bathing and toilets"],
       equipment=["Thermometer", "Adult weighing scale", "Glucometer", "Stethoscope",
                  "Sphygmomanometer", "Diagnostic set", "Sterilizer / autoclave",
                  "Dressing trolley / tray", "Emergency tray", "Suture kit"] + RESUS + [
                  "Assistive devices", "Hoist (if disabled clients housed)"],
       documents=list(GENERAL_DOCS) + ["social_welfare", "insurance"],
       checks=["Proof of access to a medical practitioner (signed agreement)"],
       modules=["patients", "visits", "billing", "stock", "inpatient", "residents"],
       services=["Residential 24-hour nursing care for the elderly", "Short-term rehabilitative stays"],
       catering_if_wards=True))

# ---------------------------- DIAGNOSTICS -------------------------------
add(_t("laboratory", "Clinical & Biomedical Laboratory", "Diagnostics",
       "6.-SPECIFIC-REQUIREMENTS-FOR-LABORATORIES-V1.3.pdf",
       in_charge={"label": "Medical Laboratory Scientist (first degree), 5+ yrs post-qualification (AHPC)",
                  "cadres": ["lab_scientist"], "years": 5},
       staff=[S("In-charge plus at least 1 qualified medical laboratory scientist", ["lab_scientist"], 2)],
       premises=BASE_PREMISES + ["Functional laboratory with relevant units",
                                 "Clear separation of reception, registration and lab areas",
                                 "Restricted-access areas; locked fridges and freezers",
                                 "Safety shower and eye wash"],
       equipment=["Patient cubicle with screen and couch", "Microscope", "Weighing balance",
                  "Water bath", "Centrifuge", "Haematology / chemistry analyzers",
                  "Micro-haematocrit centrifuge and reader", "Westergren tubes and stand",
                  "Improved Neubauer counting chamber", "Spectrophotometer", "Refrigerator",
                  "Bunsen burner and gas cylinder", "Biosafety cabinet (if applicable)"],
       checks=["Flammables and gas cylinders at least 3 m from ignition sources"],
       modules=["patients", "billing", "stock", "lab"],
       services=["Haematology", "Clinical chemistry", "Microbiology", "Pathology", "Serology"]))


def _diag(code, name, pdf, in_label, cadres, years, extra_staff, room, equip, extra_checks=None,
          workload=None):
    add(_t(code, name, "Diagnostics", pdf,
           in_charge={"label": in_label, "cadres": cadres, "years": years},
           staff=extra_staff,
           premises=IMAGING_COMMON_PREMISES + [room],
           equipment=equip + IMAGING_COMMON_EQUIP,
           documents=list(GENERAL_DOCS) + ["nra_cert"],
           checks=extra_checks or [], workload=workload,
           modules=["patients", "billing", "stock", "imaging"],
           services=[name.replace("Diagnostic Centre - ", "")]))


_diag("diag_xray", "Diagnostic Centre - X-Ray",
      "7A.-SPECIFIC-REQUIREMENTS-FOR-DIAGNOSTICS-CENTRES-XRAY-V1.3.pdf",
      "Registered Radiographer, 5+ yrs post-qualification (AHPC)", ["radiographer"], 5, [],
      "Standard X-ray room: 6-inch walls and lead-coated doors",
      ["Static X-ray machine (min 100 mAs, 125 kVp)", "X-ray couch with Bucky", "Chest stand",
       "Hangers and cassettes"])
_diag("diag_ultrasound", "Diagnostic Centre - Ultrasound",
      "7B.-SPECIFIC-REQUIREMENTS-FOR-DIAGNOSTICS-CENTRES-ULTRASONOGRAPHER-V1.3.pdf",
      "Registered Radiographer / Sonographer, 5+ yrs post-qualification (AHPC)",
      ["radiographer", "sonographer"], 5, [], "Standard sonography room",
      ["Ultrasound machine with standard probes", "Ultrasound couch", "Two lead aprons"],
      ["HeFRA's ultrasound document asks for NRA certification - confirm with HeFRA whether it applies"])
_diag("diag_mri", "Diagnostic Centre - MRI",
      "7C.-SPECIFIC-REQUIREMENTS-FOR-DIAGNOSTICS-CENTRES-MRI-V1.3.pdf",
      "Registered Radiographer / Sonographer, 3+ yrs post-qualification (AHPC)",
      ["radiographer", "sonographer"], 3,
      [S("Full-time imaging technician(s) (degree or 2-yr diploma)", ["imaging_technician"], 1)],
      "Standard MRI room",
      ["MRI machine at least 1.0 Tesla", "MRI-compatible resuscitation equipment",
       "Automatic film processor", "MRI couch", "Two lead aprons"],
      ["Anaesthetic coverage for IV contrast procedures"],
      workload={"modality": "MRI", "per_month": 100})
_diag("diag_ct", "Diagnostic Centre - CT Scan",
      "7D.-SPECIFIC-REQUIREMENTS-FOR-DIAGNOSTICS-CENTRES-CT-SCAN-V1.3.pdf",
      "Registered Radiographer, 2+ yrs post-qualification (AHPC)", ["radiographer"], 2,
      [S("Qualified radiologist (3+ yrs post-degree)", ["radiologist"], 1),
       S("Nurse or female attendant for female patients", ["professional_nurse", "female_attendant",
                                                          "nurse_practitioner"], 1)],
      "Standard CT room",
      ["Whole-body CT scanner (sub-second scan cycle)", "CT couch",
       "Emergency drugs for contrast reactions"],
      ["Anaesthetist coverage during contrast procedures"])
_diag("diag_mammography", "Diagnostic Centre - Mammography",
      "7E.-SPECIFIC-REQUIREMENTS-FOR-DIAGNOSTICS-CENTRES-MAMMOGRAPHY-V1.3.pdf",
      "Registered Radiographer, 2+ yrs post-qualification (AHPC)", ["radiographer"], 2,
      [S("Female radiographer or attendant", "radiographer_or_attendant", 1, sex="Female")],
      "Standard mammography room",
      ["Low-radiation mammography machine with biopsy attachment", "Mammography couch",
       "Chest stand", "Film processor", "Hangers and cassettes (all sizes)"],
      ["A female radiographer or attendant is present for every mammogram"])
_diag("diag_doppler", "Diagnostic Centre - USG / Doppler",
      "7F.-SPECIFIC-REQUIREMENTS-FOR-DIAGNOSTICS-CENTRES-USG-DOPPLER-V1.3.pdf",
      "Registered Radiographer, 2+ yrs post-qualification (AHPC)", ["radiographer"], 2,
      [S("Radiographer / attendant in addition to in-charge", "radiographer_or_attendant", 2)],
      "Standard ultrasound / Doppler room (about 12 x 10 ft)",
      ["High-resolution ultrasound with convex, sector and linear probes (3.5-10 MHz)",
       "At least 3 probes incl. transvaginal / transrectal", "Doppler couch", "Chest stand",
       "Sterilization equipment"],
      ["Emergency recovery facilities for interventional procedures"])
_diag("diag_dental_opg", "Diagnostic Centre - X-Ray / Dental / OPG",
      "7G.-SPECIFIC-REQUIREMENTS-FOR-DIAGNOSTICS-CENTRES-X-RAY-DENTAL-OPG.pdf",
      "Registered Radiographer, 2+ yrs post-qualification (AHPC)", ["radiographer"], 2,
      [S("Radiographer / attendant in addition to in-charge", "radiographer_or_attendant", 2)],
      "X-ray room about 14 x 14 ft, 6-inch block walls, lead-coated doors; tube not facing an occupied area",
      ["X-ray machine min 500 mA with image intensifier TV", "Portable X-ray min 60 mA",
       "Dental X-ray (6 mA)", "OPG unit (4.5-10 mA)", "X-ray couch", "Chest stand",
       "Automatic film processor"])
_diag("diag_bone_densitometry", "Diagnostic Centre - Bone Densitometry",
      "7H.-SPECIFIC-REQUIREMENTS-FOR-DIAGNOSTICS-CENTRES-BONE-DENSITOMETRY-V1.3.pdf",
      "Registered Radiographer, 3+ yrs post-qualification (AHPC)", ["radiographer"], 3,
      [S("Radiographer / attendant in addition to in-charge", "radiographer_or_attendant", 2)],
      "Standard bone densitometry room (14 x 14 ft)",
      ["Bone densitometry unit with colour printer", "X-ray couch", "Chest stand",
       "Lead aprons and thyroid / gonad shields"],
      workload={"modality": "Bone densitometry", "per_month": 50})

# ---------------------------- PHARMACY ----------------------------------
add(_t("pharmacy", "Pharmacy", "Pharmacy",
       "14.-SPECIFIC-REQUIREMENTS-FOR-A-PHARMACY-V1.3.pdf",
       in_charge={"label": "Full-time Pharmacist (Pharmacy Council)", "cadres": ["pharmacist"], "years": 0},
       premises=["Premises at least 20 m2",
                 "About 400 m (radius) from the nearest pharmacy or licensed shop",
                 "Reception counter", "Pharmacist counselling area / office",
                 "Separate dispensing area", "Separate air-conditioned drug store with shelves",
                 "Refrigerator and fans", "Parking area", "Separate work and storage areas"],
       equipment=["Trays", "Spatulas", "Cutters / scissors", "British Pharmacopoeia",
                  "National Drug Policy & Essential Medicines List", "Current BNF (adults & children)",
                  "Records system for receipts, sales and bin cards"],
       documents=list(GENERAL_DOCS) + ["pharmacy_council"],
       modules=["patients", "billing", "stock"],
       services=["Dispensing", "Drug counselling", "Procurement, packaging and storage"]))

add(_t("otcms", "Over-the-Counter Medicine Seller (OTCMS)", "Pharmacy",
       "15.-SPECIFIC-REQUIREMENTS-FOR-AN-OTCMS-V1.3.pdf",
       in_charge={"label": "Licensed OTC Medicine Seller meeting Pharmacy Council qualification",
                  "cadres": ["otc_seller", "pharmacist", "pharmacy_technician"], "years": 0},
       premises=["Permanent structure, at least 12 m2 floor space, ceiling at least 3 m",
                 "At least 1 km (radius) from the nearest pharmacy or licensed shop",
                 "Location approved by Pharmacy Council", "Information desk / reception counter",
                 "Separate storage and dispensing areas",
                 "No doors into adjoining rooms outside the business"],
       equipment=["Tray", "Spatula", "Cutters / scissors", "Protective gloves and lab coats",
                  "Locks on fridges", "British Pharmacopoeia",
                  "National Drug Policy & Essential Medicines List", "BNF (adults & children)"],
       documents=list(GENERAL_DOCS) + ["pharmacy_council"],
       modules=["billing", "stock"],
       services=["Sale of over-the-counter medicines"],
       not_allowed=["Prescription-only medicines"]))

TYPE_GROUPS = ["Primary care", "Hospitals", "Specialist clinics", "Diagnostics", "Pharmacy"]


def types_by_group():
    out = {g: [] for g in TYPE_GROUPS}
    for t in TYPES.values():
        out[t["group"]].append(t)
    return out


def required_documents(t, has_wards=False, has_xray=False):
    docs = list(t["documents"])
    if (t["catering_if_wards"] and has_wards) and "catering_fda" not in docs:
        docs += ["catering_fda", "food_hygiene"]
    if has_xray and "nra_cert" not in docs:
        docs.append("nra_cert")
    return docs


# Service units a facility can add on top of its main type (e.g. a clinic adding X-ray or a lab).
ADDON_TYPES = ["laboratory", "diag_xray", "diag_ultrasound", "diag_doppler", "diag_ct", "diag_mri",
               "diag_mammography", "diag_dental_opg", "diag_bone_densitometry", "pharmacy",
               "physiotherapy_centre", "dental_clinic", "eye_clinic", "optometry_centre", "optical_centre",
               "ent_clinic", "psychiatric_clinic", "occupational_health_centre"]


def parse_addons(raw):
    return [a for a in (raw or "").split(",") if a in TYPES]


def modules_for(type_code, addons=()):
    mods = CORE_MODULES + TYPES[type_code]["modules"]
    for a in addons:
        for m in TYPES[a]["modules"]:
            if m not in mods:
                mods = mods + [m]
    return mods


def type_diff(cur_code, tgt_code):
    """What a facility moving from cur to tgt must add, beyond what its current type already needs."""
    cur, tgt = TYPES[cur_code], TYPES[tgt_code]
    cur_staff = {r["label"] for r in cur["staff"]}
    out = {
        "in_charge_changes": cur["in_charge"]["label"] != tgt["in_charge"]["label"],
        "in_charge": tgt["in_charge"]["label"],
        "staff": [r for r in tgt["staff"] if r["label"] not in cur_staff],
        "premises": [p for p in tgt["premises"] if p not in cur["premises"]],
        "equipment": [e for e in tgt["equipment"] if e not in cur["equipment"]],
        "documents": [DOC_TYPES[d][0] for d in tgt["documents"] if d not in cur["documents"]],
        "min_beds": tgt["min_beds"] if (tgt["min_beds"] or 0) > (cur["min_beds"] or 0) else None,
        "obs_beds": tgt["obs_beds"] if (tgt["obs_beds"] or 0) > (cur["obs_beds"] or 0) else None,
        "checks": [c for c in tgt["checks"] if c not in cur["checks"]],
        "new_modules": [MODULE_LABELS[m] for m in tgt["modules"] if m not in cur["modules"]],
        "services": tgt["services"], "not_allowed": tgt["not_allowed"],
    }
    return out
