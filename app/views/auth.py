from datetime import datetime
from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_user, logout_user, current_user, login_required

from ..models import db, User, Facility
from ..standards import TYPES, types_by_group

bp = Blueprint("auth", __name__)

from ..ghana_geo import REGIONS as GEO, OTHER as GEO_OTHER

REGIONS = list(GEO)


def read_region_district(form, errors, required=True):
    """Returns (region, district) from the dependent dropdowns, validating the pair."""
    region = (form.get("region") or "").strip()
    district = (form.get("district") or "").strip()
    if district == GEO_OTHER:
        district = (form.get("district_other") or "").strip()
        if region in GEO and not district:
            errors.append("Type the district name.")
    elif region in GEO and district and district not in GEO[region]:
        errors.append(f"{district} is not in the {region} Region. Choose the district again.")
    if region and region not in GEO:
        errors.append("Choose a region from the list.")
        region = ""
    if required and (not region or not district):
        errors.append("Choose the region and district.")
    return region or None, district or None
OWNERSHIP = ["Private", "Government (GHS)", "CHAG / Mission", "Faith-based (other)", "Quasi-government",
             "NGO"]


@bp.route("/")
def home():
    if current_user.is_authenticated:
        if current_user.is_platform_admin and not current_user.facility_id:
            return redirect("/admin")
        return redirect(url_for("main.dashboard"))
    return render_template("landing.html", groups=types_by_group())


@bp.route("/signup", methods=["GET", "POST"])
def signup():
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))
    form = request.form
    if request.method == "POST":
        errors = []
        name = form.get("facility_name", "").strip()
        tcode = form.get("type_code")
        email = form.get("email", "").strip().lower()
        pw = form.get("password", "")
        if not name:
            errors.append("Enter the facility name.")
        if tcode not in TYPES:
            errors.append("Choose the facility type.")
        if not email or "@" not in email:
            errors.append("Enter a valid email.")
        if len(pw) < 8:
            errors.append("Password must be at least 8 characters.")
        if pw != form.get("password2"):
            errors.append("Passwords don't match.")
        if User.query.filter_by(email=email).first():
            errors.append("That email is already registered. Sign in instead.")
        region, district = read_region_district(form, errors)
        if not errors:
            fac = Facility(name=name, type_code=tcode, ownership=form.get("ownership") or "Private",
                           region=region, district=district,
                           phone=form.get("phone"), email=email, address=form.get("address"))
            db.session.add(fac)
            db.session.flush()
            u = User(facility_id=fac.id, name=form.get("owner_name") or "Owner", email=email, role="owner")
            u.set_password(pw)
            db.session.add(u)
            db.session.commit()
            login_user(u)
            flash(f"Welcome! {name} is set up as a {TYPES[tcode]['name']}. Start with the standards readiness "
                  "checklist to see what's missing.", "success")
            return redirect(url_for("main.compliance"))
        for e in errors:
            flash(e, "danger")
    return render_template("signup.html", groups=types_by_group(), ownership=OWNERSHIP, form=form,
                           geo=GEO, geo_other=GEO_OTHER)


@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        u = User.query.filter_by(email=email).first()
        if u and u.active and u.check_password(request.form.get("password", "")) and not u.is_active:
            flash("This facility's account is suspended. Contact PHOCUS support.", "danger")
            return render_template("login.html")
        if u and u.active and u.check_password(request.form.get("password", "")):
            u.last_login = datetime.utcnow()
            db.session.commit()
            login_user(u, remember=bool(request.form.get("remember")))
            nxt = request.args.get("next")
            if nxt and nxt.startswith("/") and not nxt.startswith("//"):
                return redirect(nxt)
            return redirect(url_for("auth.home"))
        flash("Wrong email or password.", "danger")
    return render_template("login.html")


@bp.route("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("auth.login"))


@bp.route("/account", methods=["GET", "POST"])
@login_required
def account():
    if request.method == "POST":
        if not current_user.check_password(request.form.get("current", "")):
            flash("Current password is wrong.", "danger")
        elif len(request.form.get("new", "")) < 8:
            flash("New password must be at least 8 characters.", "danger")
        else:
            current_user.set_password(request.form["new"])
            db.session.commit()
            flash("Password changed.", "success")
            return redirect(url_for("auth.home"))
    return render_template("account.html")
