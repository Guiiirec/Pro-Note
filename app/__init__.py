import datetime as dt
import logging

from dotenv import load_dotenv
from flask import Flask, send_from_directory

load_dotenv()

from .config import Config  # noqa: E402
from .extensions import csrf, db, login_manager  # noqa: E402


def create_app(config_object=Config):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(config_object)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    from .models import User

    @login_manager.user_loader
    def load_user(uid):
        return db.session.get(User, int(uid))

    from .routes.api import bp as api_bp
    from .routes.auth import bp as auth_bp
    from .routes.main import bp as main_bp
    from .routes.revision import bp as revision_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(main_bp)
    app.register_blueprint(api_bp)
    app.register_blueprint(revision_bp)

    from .services import analytics as an

    @app.template_filter("num")
    def num(value, digits=2):
        if value is None:
            return "–"
        s = f"{value:.{digits}f}".rstrip("0").rstrip(".") if digits else f"{value:.0f}"
        return s.replace(".", ",")

    @app.template_filter("frdate")
    def frdate(value, weekday=True):
        if not value:
            return ""
        return an.fr_date(an.d(value), weekday)

    @app.template_filter("hm")
    def hm(value):
        return value[11:16] if value and len(value) >= 16 else ""

    from .icons import PATHS, icon

    app.jinja_env.globals["icon"] = icon
    app.jinja_env.globals["icon_paths"] = PATHS
    app.jinja_env.filters["subject"] = an.pretty_subject
    app.jinja_env.globals["level"] = an.level
    app.jinja_env.globals["today_iso"] = lambda: dt.date.today().isoformat()

    # Service worker servi à la racine pour couvrir tout le site (PWA)
    @app.route("/sw.js")
    def service_worker():
        resp = send_from_directory(app.static_folder, "sw.js", mimetype="application/javascript")
        resp.headers["Cache-Control"] = "no-cache"
        return resp

    @app.route("/manifest.webmanifest")
    def manifest():
        return send_from_directory(app.static_folder, "manifest.webmanifest",
                                   mimetype="application/manifest+json")

    @app.after_request
    def security_headers(resp):
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Referrer-Policy", "same-origin")
        return resp

    with app.app_context():
        import os
        os.makedirs(app.instance_path, exist_ok=True)
        db.create_all()

    return app
