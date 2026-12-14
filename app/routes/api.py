import datetime as dt

from flask import Blueprint, jsonify, request
from flask_login import current_user, login_required

from ..extensions import db
from ..models import HOME_WIDGETS, Memo
from ..services import analytics as an
from ..services import data as data_service

bp = Blueprint("api", __name__, url_prefix="/api")


def _data():
    data, meta = data_service.get_data(current_user)
    return data or {}, meta


@bp.post("/refresh")
@login_required
def refresh():
    ok, err = data_service.refresh_now(current_user)
    return jsonify(ok=ok, error=err), (200 if ok else 502)


@bp.get("/status")
@login_required
def status():
    cache = current_user.cache
    return jsonify(refreshing=data_service.is_refreshing(current_user.id),
                   fetched_at=cache.fetched_at.astimezone().isoformat() if cache and cache.fetched_at else None,
                   error=cache.last_error if cache else None)


@bp.get("/today")
@login_required
def today():
    data, meta = _data()
    return jsonify(program=an.today_program(data), meta=meta)


@bp.post("/homework/<hw_id>/done")
@login_required
def homework_done(hw_id):
    done = bool((request.get_json(silent=True) or {}).get("done"))
    try:
        ok = data_service.set_homework_done(current_user, hw_id, done)
    except Exception:
        return jsonify(ok=False, error="Pronote n'a pas pu enregistrer le changement."), 502
    return jsonify(ok=ok), (200 if ok else 404)


@bp.get("/notes/evolution")
@login_required
def evolution():
    data, _ = _data()
    period = request.args.get("periode") or an.default_period(data)
    subject = request.args.get("matiere") or None
    return jsonify(an.evolution(data, period, subject))


@bp.get("/notes/subject")
@login_required
def subject_detail():
    data, _ = _data()
    period = request.args.get("periode") or an.default_period(data)
    subject = request.args.get("matiere", "")
    rows = [r for r in an.subject_averages(data, period) if r["subject"] == subject]
    if not rows:
        return jsonify(error="Matière introuvable"), 404
    row = rows[0]
    target = current_user.target_average
    gs = row.pop("grades")
    # Note nécessaire au prochain contrôle (coef 1) pour atteindre l'objectif
    valid = [g for g in gs if g.get("value20") is not None and not g.get("bonus") and not g.get("optional")]
    tot = sum(g["coef"] for g in valid)
    needed = round(target * (tot + 1) - sum(g["value20"] * g["coef"] for g in valid), 2) if tot else target
    return jsonify(row=row, grades=sorted(gs, key=lambda g: g["date"], reverse=True),
                   evolution=an.evolution(data, period, subject), target=target,
                   needed=needed, level=an.level(row["student"], target),
                   next=an.next_sessions(data, subject, dt.datetime.now().isoformat(), 3))


@bp.get("/lesson/<lesson_id>")
@login_required
def lesson_detail(lesson_id):
    data, _ = _data()
    lesson = next((l for l in data.get("lessons", []) if l["id"] == lesson_id), None)
    if not lesson:
        return jsonify(error="Cours introuvable"), 404
    lesson = an.enrich_lesson(lesson)
    lesson["day_label"] = an.fr_date(an.d(lesson["start"]))
    hw_same_day = [h for h in an.homework_list(data)
                   if h["subject"] == lesson["subject"] and h["date"][:10] == lesson["start"][:10]]
    return jsonify(lesson=lesson, homework=hw_same_day,
                   next=an.next_sessions(data, lesson["subject"], lesson["start"], 4))


# ---------------------------- À retenir ---------------------------- #
@bp.post("/memos")
@login_required
def memo_create():
    body = request.get_json(silent=True) or {}
    text = (body.get("text") or "").strip()[:500]
    if not text:
        return jsonify(error="Texte vide"), 400
    due = None
    if body.get("due"):
        try:
            due = dt.date.fromisoformat(body["due"])
        except ValueError:
            pass
    color = body.get("color") if body.get("color") in ("yellow", "blue", "green", "pink", "purple") else "yellow"
    memo = Memo(user_id=current_user.id, text=text, due=due, color=color)
    db.session.add(memo)
    db.session.commit()
    return jsonify(memo.to_dict()), 201


@bp.route("/memos/<int:memo_id>", methods=["PATCH", "DELETE"])
@login_required
def memo_update(memo_id):
    memo = Memo.query.filter_by(id=memo_id, user_id=current_user.id).first_or_404()
    if request.method == "DELETE":
        db.session.delete(memo)
        db.session.commit()
        return jsonify(ok=True)
    body = request.get_json(silent=True) or {}
    if "done" in body:
        memo.done = bool(body["done"])
    if "text" in body and body["text"].strip():
        memo.text = body["text"].strip()[:500]
    db.session.commit()
    return jsonify(memo.to_dict())


# ---------------------------- Accueil ---------------------------- #
@bp.post("/settings/home")
@login_required
def home_settings():
    body = request.get_json(silent=True) or {}
    s = current_user.settings
    widgets = [w for w in body.get("widgets", []) if w in HOME_WIDGETS]
    s["widgets"] = list(dict.fromkeys(widgets))
    for key, lo, hi in (("grades_count", 2, 20), ("homework_days", 1, 30)):
        try:
            s[key] = max(lo, min(hi, int(body.get(key, s[key]))))
        except (TypeError, ValueError):
            pass
    s["glow"] = bool(body.get("glow", s["glow"]))
    s["compact"] = bool(body.get("compact", s["compact"]))
    accent = str(body.get("accent", s["accent"]))
    if len(accent) == 7 and accent.startswith("#"):
        s["accent"] = accent
    current_user.settings = s
    db.session.commit()
    return jsonify(ok=True, settings=s)
