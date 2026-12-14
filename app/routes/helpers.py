from functools import wraps

from flask import redirect, render_template, url_for
from flask_login import current_user, login_required

from ..services.data import get_data


def with_data(view):
    """Exige un compte connecté et une connexion Pronote configurée,
    puis passe les données (cache) à la vue."""
    @wraps(view)
    @login_required
    def wrapper(*args, **kwargs):
        if not current_user.pronote_configured:
            return redirect(url_for("auth.pronote_setup"))
        data, meta = get_data(current_user)
        if data is None:
            return render_template("error_data.html", meta=meta)
        return view(data, meta, *args, **kwargs)
    return wrapper
