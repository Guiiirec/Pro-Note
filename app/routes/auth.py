import json
import re

from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user

from ..crypto import encrypt
from ..extensions import db
from ..models import PronoteCache, User
from ..services import pronote_service as ps
from ..services.data import refresh_now

bp = Blueprint("auth", __name__)

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@bp.route("/connexion", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("main.home"))
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        user = User.query.filter_by(email=email).first()
        if user and user.check_password(request.form.get("password", "")):
            login_user(user, remember=bool(request.form.get("remember")))
            nxt = request.args.get("next", "")
            return redirect(nxt if nxt.startswith("/") and not nxt.startswith("//") else url_for("main.home"))
        flash("E-mail ou mot de passe incorrect.", "error")
    return render_template("auth/login.html")


@bp.route("/inscription", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("main.home"))
    invite = current_app.config["INVITE_CODE"]
    if request.method == "POST":
        f = request.form
        email = f.get("email", "").strip().lower()
        name = f.get("name", "").strip()
        pw = f.get("password", "")
        try:
            target = float(f.get("target", "14").replace(",", "."))
        except ValueError:
            target = -1
        errors = []
        if invite and f.get("invite", "").strip() != invite:
            errors.append("Code d'invitation invalide.")
        if not EMAIL_RE.match(email):
            errors.append("Adresse e-mail invalide.")
        if not name:
            errors.append("Indique un prénom ou un pseudo.")
        if len(pw) < 8:
            errors.append("Le mot de passe doit faire au moins 8 caractères.")
        if pw != f.get("password2", ""):
            errors.append("Les mots de passe ne correspondent pas.")
        if not 0 <= target <= 20:
            errors.append("L'objectif doit être une moyenne entre 0 et 20.")
        if User.query.filter_by(email=email).first():
            errors.append("Un compte existe déjà avec cet e-mail.")
        if errors:
            for e in errors:
                flash(e, "error")
        else:
            user = User(email=email, display_name=name[:80], target_average=target)
            user.set_password(pw)
            db.session.add(user)
            db.session.commit()
            login_user(user)
            return redirect(url_for("auth.pronote_setup"))
    return render_template("auth/register.html", invite=bool(invite))


@bp.route("/deconnexion")
def logout():
    logout_user()
    return redirect(url_for("auth.login"))


@bp.route("/pronote", methods=["GET", "POST"])
@login_required
def pronote_setup():
    if request.method == "POST":
        f = request.form
        method = f.get("method")
        user = current_user
        try:
            if method == "demo":
                user.pronote_method = "demo"
            elif method in ("direct", "ent"):
                url = f.get("url", "").strip()
                if not url.startswith("http"):
                    raise ps.PronoteLoginError("L'URL Pronote doit commencer par https://")
                username, password = f.get("username", "").strip(), f.get("password", "")
                ent_name = f.get("ent") if method == "ent" else None
                ps.test_credentials(method, url, username, password, ent_name)
                user.pronote_method, user.pronote_url = method, url
                user.pronote_username = username
                user.pronote_secret_enc = encrypt(password)
                user.pronote_ent = ent_name
            elif method == "qrcode":
                try:
                    qr = json.loads(f.get("qr_data", ""))
                    assert {"login", "jeton", "url"} <= set(qr)
                except (ValueError, AssertionError, TypeError):
                    raise ps.PronoteLoginError("QR code illisible : scanne le QR code généré par Pronote.")
                pin = f.get("pin", "").strip()
                if not re.fullmatch(r"\d{4}", pin):
                    raise ps.PronoteLoginError("Le code PIN doit contenir 4 chiffres.")
                client, app_uuid = ps.qrcode_first_login(qr, pin)
                user.pronote_method = "qrcode"
                user.pronote_uuid = app_uuid
                user.pronote_url = client.pronote_url
                user.pronote_username = client.username
                user.pronote_secret_enc = encrypt(client.password)
                user.pronote_client_id = client.client_identifier
            else:
                raise ps.PronoteLoginError("Choisis une méthode de connexion.")
        except ps.PronoteLoginError as exc:
            flash(str(exc), "error")
            return render_template("auth/pronote.html", ents=ps.ENT_CHOICES, form=f)
        ps.forget_client(user.id)
        if user.cache:
            db.session.delete(user.cache)
        db.session.commit()
        ok, err = refresh_now(user)
        if not ok:
            flash(f"Connexion enregistrée, mais la récupération des données a échoué : {err}", "error")
        else:
            flash("Pronote est connecté !", "success")
        return redirect(url_for("main.home"))
    return render_template("auth/pronote.html", ents=ps.ENT_CHOICES, form={})


@bp.route("/compte/supprimer", methods=["POST"])
@login_required
def delete_account():
    user = current_user._get_current_object()
    if not user.check_password(request.form.get("password", "")):
        flash("Mot de passe incorrect : compte non supprimé.", "error")
        return redirect(url_for("main.settings"))
    ps.forget_client(user.id)
    logout_user()
    PronoteCache.query.filter_by(user_id=user.id).delete()
    db.session.delete(user)
    db.session.commit()
    flash("Ton compte et toutes tes données ont été supprimés.", "success")
    return redirect(url_for("auth.login"))
