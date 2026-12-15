"""
Upgrading to a higher facility category, and adding service units (e.g. a clinic adding X-ray).

Act 829 s.18: "An owner or operator of a practice shall apply to the licensing authority for the provision of
additional services" not in the original application. The Act has no separate upgrade procedure,
so an upgrade is handled here as: plan against the target type's requirements -> apply to the licensing authority ->
inspection -> decision -> the facility switches type (and gets its new licence) only on approval.
"""
from datetime import date, datetime

from flask import Blueprint, render_template, request, redirect, url_for, flash, abort
from flask_login import login_required, current_user

from .. import current_facility, require, can_write, audit
from ..models import db, UpgradeRequest, Licence
from ..compliance import evaluate
from ..licensing_rules import TYPES, ADDON_TYPES, parse_addons, type_diff, types_by_group

bp = Blueprint("upgrade", __name__)

STATUSES = ["Planning", "Ready to apply", "Application submitted", "Inspection scheduled",
            "Inspected - awaiting decision", "Approved", "Rejected", "Withdrawn"]
CLOSED = {"Approved", "Rejected", "Withdrawn"}

STEPS = [
    ("Close the gaps", "Work through the readiness check for the new category or unit until the gaps are closed: "
     "staff (including the new practitioner in charge, if it changes), rooms, equipment, permits."),
    ("Prepare the application pack", "Updated block plan showing the new departments or rooms; updated lists of "
     "services and equipment; certificates and current council registration of the new practitioners; any new "
     "permits (e.g. NRA certificate for imaging, revised EPA / Fire Service clearance if the building changed)."),
    ("Apply to the licensing authority", "Act 829 s.18 requires the owner or operator to apply to the licensing authority before providing services "
     "that were not in the original application. Submit it to the licensing authority and pay the "
     "prescribed fee. Record the date and Application reference here."),
    ("Inspection", "The licensing authority inspects the facility against the requirements for the new category or unit. "
     "Record the inspection date here."),
    ("Decision and new licence", "On approval, record the licence details here. The system then switches the "
     "facility to its new category (or activates the new unit), and checks it against the new requirements from "
     "then on. Display the new licence prominently."),
]
CARRY_OVER = ["Patients, folder numbers and their full history", "Invoices, payments and NHIS claims (numbering "
              "continues)", "Staff register, user accounts and roles (nobody needs to sign in again)",
              "Stock, batches and the controlled-drug register", "Documents, equipment, safety logs and reports",
              "Checklist items already confirmed (they count towards the new category too)"]


def prep_list(fac, r):
    """Things worth setting up before go-live so day one runs smoothly."""
    from ..models import Ward, Service, User
    tgt = TYPES[r.target]
    items = []
    if "inpatient" in tgt["modules"]:
        beds = sum(w.beds or 0 for w in Ward.for_facility(fac.id).all())
        need = tgt["min_beds"] or tgt["obs_beds"]
        items.append(("Wards and beds set up", f"{beds} beds recorded" + (f" (needs {need})" if need else ""),
                      "/r/wards", bool(beds) and (not need or beds >= need)))
    items.append(("Price list updated for the new services",
                  f"{Service.for_facility(fac.id).filter_by(active=True).count()} services priced", "/r/services",
                  Service.for_facility(fac.id).count() > 0))
    items.append(("New staff added to the staff register", "including the practitioner in charge for the new category",
                  "/r/staff", None))
    items.append(("User accounts for new staff", f"{User.query.filter_by(facility_id=fac.id, active=True).count()} active users",
                  "/users", None))
    items.append(("New equipment recorded and linked to required items", "the equipment list now offers the new items",
                  "/r/equipment", None))
    if "stock" in tgt["modules"]:
        items.append(("Drugs and consumables for new services stocked", "", "/r/stockitems", None))
    return items


CAVEAT = ("The Act does not spell out a separate re-categorisation procedure, so confirm the exact forms, fees "
          "and timelines with the licensing authority before you apply. Until the application is approved, keep offering "
          "only the services on your current licence.")


def _preview(fac, kind, target):
    if kind == "upgrade":
        ev = evaluate(fac, type_code=target)
        return ev, type_diff(fac.type_code, target)
    ev = evaluate(fac, addons=[target])
    sec = [s for s in ev["sections"] if s.get("addon") == target]
    ev = dict(ev, sections=sec, score=sec[0]["score"] if sec else 0,
              gaps=[dict(i, section=sec[0]["title"]) for i in sec[0]["items"] if i["status"] == "fail"] if sec else [],
              counts=sec[0]["counts"] if sec else {})
    return ev, None


@bp.route("/upgrade")
@login_required
@require("upgrade")
def index():
    fac = current_facility()
    reqs = UpgradeRequest.for_facility(fac.id).order_by(UpgradeRequest.id.desc()).all()
    addons = parse_addons(fac.addons)
    groups = {g: [t for t in ts if t["code"] != fac.type_code] for g, ts in types_by_group().items()}
    addon_opts = [TYPES[c] for c in ADDON_TYPES if c not in addons and c != fac.type_code]
    return render_template("upgrade.html", reqs=reqs, addons=[TYPES[a] for a in addons], groups=groups,
                           addon_opts=addon_opts, TYPES=TYPES, steps=STEPS, caveat=CAVEAT, CLOSED=CLOSED)


@bp.route("/upgrade/preview")
@login_required
@require("upgrade")
def preview():
    fac = current_facility()
    kind = request.args.get("kind", "upgrade")
    target = request.args.get("target")
    if target not in TYPES or (kind == "add_service" and target not in ADDON_TYPES):
        flash("Choose what you want to upgrade to or add.", "danger")
        return redirect(url_for("upgrade.index"))
    ev, diff = _preview(fac, kind, target)
    responses = {}
    from ..models import ChecklistResponse
    responses = {r.item_key: r for r in ChecklistResponse.for_facility(fac.id).all()}
    open_req = UpgradeRequest.for_facility(fac.id).filter_by(target=target, kind=kind) \
        .filter(UpgradeRequest.status.notin_(list(CLOSED))).first()
    return render_template("upgrade_preview.html", ev=ev, diff=diff, kind=kind, target=TYPES[target],
                           responses=responses, steps=STEPS, caveat=CAVEAT, open_req=open_req,
                           next_url=request.full_path.rstrip("?"))


@bp.route("/upgrade/start", methods=["POST"])
@login_required
@require("upgrade", write=True)
def start():
    fac = current_facility()
    kind, target = request.form.get("kind"), request.form.get("target")
    if kind not in ("upgrade", "add_service") or target not in TYPES:
        abort(400)
    r = UpgradeRequest(facility_id=fac.id, kind=kind, from_type=fac.type_code, target=target,
                       status="Planning", created_by=current_user.name)
    db.session.add(r)
    db.session.flush()
    audit("create", "upgrade", r.id, f"{kind} -> {target}")
    db.session.commit()
    flash("Plan started. Equipment for the new category / unit can now be linked in the equipment register.",
          "success")
    return redirect(url_for("upgrade.detail", rid=r.id))


def _date(v):
    return datetime.strptime(v, "%Y-%m-%d").date() if v else None


@bp.route("/upgrade/<int:rid>", methods=["GET", "POST"])
@login_required
@require("upgrade")
def detail(rid):
    fac = current_facility()
    r = UpgradeRequest.for_facility(fac.id).filter_by(id=rid).first_or_404()
    if request.method == "POST":
        if not can_write("upgrade") or r.status in CLOSED:
            abort(403)
        f = request.form
        new_status = f.get("status")
        if new_status not in STATUSES:
            abort(400)
        if new_status == "Approved" and current_user.role not in ("owner", "admin"):
            flash("Only the owner or an administrator can record the approval.", "danger")
            return redirect(url_for("upgrade.detail", rid=r.id))
        try:
            r.applied_on = _date(f.get("applied_on")) or r.applied_on
            r.inspection_date = _date(f.get("inspection_date")) or r.inspection_date
            r.decision_date = _date(f.get("decision_date")) or r.decision_date
            r.licence_expiry = _date(f.get("licence_expiry")) or r.licence_expiry
        except ValueError:
            flash("Check the dates entered.", "danger")
            return redirect(url_for("upgrade.detail", rid=r.id))
        r.application_ref = f.get("application_ref") or r.application_ref
        r.licence_no = f.get("licence_no") or r.licence_no
        r.licence_type = f.get("licence_type") or r.licence_type
        r.notes = f.get("notes", r.notes)
        r.status = new_status
        r.new_name = (f.get("new_name") or "").strip() or r.new_name
        try:
            r.effective_date = _date(f.get("effective_date")) or r.effective_date
        except ValueError:
            pass
        replaces = bool(f.get("replaces")) or r.kind == "upgrade"
        r.notes = ((r.notes or "").replace("[replaces-licence]", "").strip() + (" [replaces-licence]" if replaces else "")).strip()
        if new_status == "Approved":
            if r.kind == "upgrade" and not r.licence_no:
                flash("Enter the new licence number issued before marking the upgrade approved.", "danger")
                db.session.rollback()
                return redirect(url_for("upgrade.detail", rid=r.id))
            r.decision_date = r.decision_date or date.today()
            if r.effective_date and r.effective_date > date.today():
                flash(f"Approval recorded. {fac.name} switches over automatically on {r.effective_date:%d %b %Y}. "
                      "Until then everything keeps running as it is - use the time to set up wards, prices, staff and "
                      "user accounts.", "success")
            else:
                apply_switch(fac, r)
                flash(r.notes_msg, "success")
        else:
            flash("Saved.", "success")
        audit("update", "upgrade", r.id, new_status)
        db.session.commit()
        return redirect(url_for("upgrade.detail", rid=r.id))
    ev, diff = (None, None) if r.status in CLOSED else _preview(fac, r.kind, r.target)
    suggested_name = None
    if r.kind == "upgrade" and not r.new_name:
        for old_word in ["Health Centre", "Health Center", "Clinic", "Maternity Home", "CHPS"]:
            if old_word.lower() in fac.name.lower():
                i = fac.name.lower().index(old_word.lower())
                suggested_name = fac.name[:i] + ("Hospital" if "hospital" in r.target else TYPES[r.target]["name"]) + fac.name[i + len(old_word):]
                break
    return render_template("upgrade_detail.html", r=r, ev=ev, diff=diff, target=TYPES[r.target],
                           from_t=TYPES.get(r.from_type), statuses=STATUSES, steps=STEPS, caveat=CAVEAT,
                           CLOSED=CLOSED, suggested_name=suggested_name, carry=CARRY_OVER,
                           prep=prep_list(fac, r))


def apply_switch(fac, r):
    """Switch the facility over. Nothing is deleted or renumbered: patients, invoices, staff, users,
    stock and history all carry over; modules and licensing checks follow the new type from the next page load."""
    if r.switched_at:
        return
    if r.kind == "upgrade":
        old = fac.type_code
        fac.type_code = r.target
        # units that the new main type already covers are folded in
        fac.addons = ",".join(a for a in parse_addons(fac.addons) if a != r.target)
        audit("upgrade", "facility", fac.id, f"{old} -> {r.target}")
        msg = f"{fac.name} is now a {TYPES[r.target]['name']}."
    else:
        addons = parse_addons(fac.addons)
        if r.target not in addons and r.target != fac.type_code:
            addons.append(r.target)
        fac.addons = ",".join(addons)
        audit("add_service", "facility", fac.id, r.target)
        msg = f"{TYPES[r.target]['name']} unit is now active."
    if r.new_name and r.new_name != fac.name:
        audit("rename", "facility", fac.id, f"{fac.name} -> {r.new_name}")
        fac.name = r.new_name
    if r.licence_no:
        if "[replaces-licence]" in (r.notes or "") or r.kind == "upgrade":
            for old_lic in Licence.for_facility(fac.id).filter(Licence.superseded.isnot(True)).all():
                old_lic.superseded = True
        db.session.add(Licence(facility_id=fac.id, licence_no=r.licence_no, licence_type=r.licence_type or "Long-term",
                               issue_date=r.effective_date or r.decision_date or date.today(),
                               expiry_date=r.licence_expiry,
                               notes=f"Issued for {TYPES[r.target]['name']} "
                                     f"({'upgrade' if r.kind == 'upgrade' else 'additional service'})"))
    r.switched_at = datetime.utcnow()
    r.completed_at = r.completed_at or r.switched_at
    r.notes_msg = msg


@bp.route("/upgrade/addon/remove", methods=["POST"])
@login_required
@require("upgrade", write=True)
def remove_addon():
    if current_user.role not in ("owner", "admin"):
        abort(403)
    fac = current_facility()
    code = request.form.get("code")
    addons = [a for a in parse_addons(fac.addons) if a != code]
    fac.addons = ",".join(addons)
    audit("remove_service", "facility", fac.id, code)
    db.session.commit()
    flash("Unit removed. Its records are kept; its module is hidden unless your main type includes it.", "success")
    return redirect(url_for("upgrade.index"))
