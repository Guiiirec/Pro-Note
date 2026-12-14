import datetime as dt
from collections import OrderedDict, defaultdict

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from ..extensions import db
from ..models import ACCENTS, HOME_WIDGETS
from ..services import analytics as an
from .helpers import with_data

bp = Blueprint("main", __name__)


@bp.route("/")
@with_data
def home(data, meta):
    user = current_user
    s = user.settings
    period = an.default_period(data)
    avg, class_avg = an.overall_average(data, period)
    grades = an.with_colors(data, sorted(data.get("grades", []), key=lambda g: g["date"], reverse=True)[: s["grades_count"]])
    return render_template(
        "home.html", data=data, meta=meta, s=s, widgets=HOME_WIDGETS, accents=ACCENTS,
        period=period, avg=avg, class_avg=class_avg, target=user.target_average,
        grades=grades, today=an.today_program(data),
        homework=an.upcoming_homework(data, s["homework_days"]),
        tests=an.upcoming_tests(data, 14), holidays=an.next_holidays(data),
        memos=user.memos.order_by(db.text("done, due IS NULL, due, id DESC")).all(),
        week=an.week_summary(data, user.target_average),
        unread=sum(1 for i in data.get("infos", []) if not i.get("read")),
    )


@bp.route("/notes")
@with_data
def notes(data, meta):
    periods = an.periods(data) + [an.ALL_YEAR]
    period = request.args.get("periode") or an.default_period(data)
    if period not in periods:
        period = an.default_period(data)
    avg, class_avg = an.overall_average(data, period)
    rows = an.subject_averages(data, period)
    grades = an.with_colors(data, sorted(an.grades_in(data, period), key=lambda g: g["date"], reverse=True))
    return render_template("notes.html", data=data, meta=meta, periods=periods, period=period,
                           avg=avg, class_avg=class_avg, rows=rows, grades=grades,
                           target=current_user.target_average,
                           evolution=an.evolution(data, period),
                           subjects=[r["subject"] for r in rows])


@bp.route("/devoirs")
@with_data
def homework(data, meta):
    hw = an.homework_list(data)
    today = dt.date.today().isoformat()
    upcoming = [h for h in hw if h["date"][:10] >= today]
    past = [h for h in hw if h["date"][:10] < today]
    by_day = OrderedDict()
    for h in upcoming:
        by_day.setdefault(h["date"][:10], []).append(h)
    by_subject = defaultdict(list)
    for h in upcoming:
        by_subject[h["label"]].append(h)
    return render_template("homework.html", data=data, meta=meta, by_day=by_day,
                           by_subject=OrderedDict(sorted(by_subject.items())),
                           past=list(reversed(past))[:30], recaps=an.session_recaps(data),
                           tests=an.upcoming_tests(data, 45))


@bp.route("/planning")
@with_data
def planning(data, meta):
    today = dt.date.today()
    try:
        ref = dt.date.fromisoformat(request.args.get("semaine", ""))
    except ValueError:
        ref = today if today.weekday() < 5 else today + dt.timedelta(days=7 - today.weekday())
    monday = ref - dt.timedelta(days=ref.weekday())
    days = []
    for i in range(6):
        day = monday + dt.timedelta(days=i)
        lessons = an.lessons_on(data, day)
        if i == 5 and not lessons:
            continue
        days.append({"date": day.isoformat(), "label": an.JOURS[day.weekday()], "num": day.day,
                     "is_today": day == today, "lessons": lessons})
    all_l = [l for dd in days for l in dd["lessons"]]
    h_min = min((int(l["hstart"][:2]) for l in all_l), default=8)
    h_max = max((int(l["hend"][:2]) + (1 if l["hend"][3:] != "00" else 0) for l in all_l), default=17)
    first = min((l["start"][:10] for l in data.get("lessons", [])), default=None)
    last = max((l["start"][:10] for l in data.get("lessons", [])), default=None)
    return render_template("planning.html", data=data, meta=meta, days=days, monday=monday,
                           prev=(monday - dt.timedelta(days=7)).isoformat(),
                           next=(monday + dt.timedelta(days=7)).isoformat(),
                           h_min=h_min, h_max=max(h_max, h_min + 1),
                           out_of_range=bool(first) and (monday.isoformat() > last or
                                                         (monday + dt.timedelta(days=6)).isoformat() < first),
                           first=first, last=last,
                           week_label=f"Semaine du {an.fr_date(monday, False)}")


@bp.route("/vie-scolaire")
@with_data
def school_life(data, meta):
    return render_template("school_life.html", data=data, meta=meta,
                           absences=sorted(data.get("absences", []), key=lambda a: a["from"], reverse=True),
                           delays=sorted(data.get("delays", []), key=lambda a: a["date"], reverse=True),
                           punishments=sorted(data.get("punishments", []), key=lambda a: a["date"], reverse=True),
                           infos=data.get("infos", []), menus=data.get("menus", []),
                           today=dt.date.today().isoformat())


@bp.route("/parametres", methods=["GET", "POST"])
@login_required
def settings():
    user = current_user
    if request.method == "POST":
        f = request.form
        try:
            target = float(f.get("target", "").replace(",", "."))
            if not 0 <= target <= 20:
                raise ValueError
            user.target_average = target
        except ValueError:
            flash("Objectif invalide (entre 0 et 20).", "error")
            return redirect(url_for("main.settings"))
        name = f.get("name", "").strip()
        if name:
            user.display_name = name[:80]
        if f.get("zone") in ("Zone A", "Zone B", "Zone C", "Corse"):
            user.holiday_zone = f["zone"]
        new_pw = f.get("new_password", "")
        if new_pw:
            if not user.check_password(f.get("current_password", "")):
                flash("Mot de passe actuel incorrect.", "error")
                return redirect(url_for("main.settings"))
            if len(new_pw) < 8:
                flash("Le nouveau mot de passe doit faire au moins 8 caractères.", "error")
                return redirect(url_for("main.settings"))
            user.set_password(new_pw)
        db.session.commit()
        flash("Paramètres enregistrés.", "success")
        return redirect(url_for("main.settings"))
    return render_template("settings.html")
