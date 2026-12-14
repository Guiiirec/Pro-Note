"""Calculs à partir des données normalisées : moyennes, évolution, bilan, etc."""
from __future__ import annotations

import datetime as dt
from collections import defaultdict

ALL_YEAR = "Année"
JOURS = ["Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
        "septembre", "octobre", "novembre", "décembre"]


def d(s: str) -> dt.date:
    return dt.date.fromisoformat(s[:10])


def dtm(s: str) -> dt.datetime:
    return dt.datetime.fromisoformat(s)


def fr_date(day: dt.date, with_weekday=True) -> str:
    base = f"{day.day} {MOIS[day.month - 1]}"
    return f"{JOURS[day.weekday()]} {base}" if with_weekday else base


def pretty_subject(name: str) -> str:
    """« HISTOIRE-GÉOGRAPHIE » -> « Histoire-Géographie »."""
    if not name:
        return ""
    small = {"de", "du", "des", "et", "la", "le", "les", "&"}
    words = name.lower().split(" ")
    out = []
    for i, w in enumerate(words):
        if i and w in small:
            out.append(w)
        elif w in {"lv1", "lv2", "lv3", "ses", "svt", "eps", "snt", "nsi", "llcer", "hggsp", "hlp", "emc"}:
            out.append(w.upper())
        else:
            out.append("-".join(p[:1].upper() + p[1:] for p in w.split("-")))
    return " ".join(out)


# --------------------------------------------------------------------------- #
# Moyennes
# --------------------------------------------------------------------------- #
def level(avg: float | None, target: float) -> str:
    """Classe de couleur selon l'objectif."""
    if avg is None:
        return "none"
    if avg >= target:
        return "great"
    if avg >= target - 1.5:
        return "close"
    if avg >= 10:
        return "warn"
    return "bad"


def periods(data) -> list[str]:
    return [p["name"] for p in data.get("periods", [])]


def default_period(data) -> str:
    cur = data.get("current_period")
    names = periods(data)
    # Si la période en cours n'a encore aucune note, on montre la précédente
    if cur in names and any(g["period"] == cur for g in data.get("grades", [])):
        return cur
    with_grades = [p for p in names if any(g["period"] == p for g in data.get("grades", []))]
    return with_grades[-1] if with_grades else (cur or (names[0] if names else ALL_YEAR))


def grades_in(data, period: str) -> list[dict]:
    if period == ALL_YEAR:
        return list(data.get("grades", []))
    return [g for g in data.get("grades", []) if g["period"] == period]


def weighted_average(grades: list[dict]) -> float | None:
    """Moyenne pondérée sur 20 (gère les notes bonus et facultatives simplement)."""
    normal = [g for g in grades if g.get("value20") is not None and not g.get("bonus") and not g.get("optional")]
    tot = sum(g["coef"] for g in normal)
    if not tot:
        return None
    avg = sum(g["value20"] * g["coef"] for g in normal) / tot
    for g in grades:
        if g.get("value20") is None:
            continue
        if g.get("optional"):
            new = (avg * tot + g["value20"] * g["coef"]) / (tot + g["coef"])
            if new > avg:
                avg, tot = new, tot + g["coef"]
        elif g.get("bonus") and g["value20"] > 10:
            avg = min(20, avg + (g["value20"] - 10) * g["coef"] / tot)
    return round(avg, 2)


def subject_averages(data, period: str) -> list[dict]:
    """Une ligne par matière : moyenne élève/classe/min/max + dernières notes."""
    gs = grades_in(data, period)
    by_subject = defaultdict(list)
    for g in gs:
        by_subject[g["subject"]].append(g)
    official = {}
    if period != ALL_YEAR:
        official = {a["subject"]: a for a in data.get("averages", {}).get(period, [])}
    rows = []
    for subj in sorted(set(by_subject) | set(official)):
        sg = sorted(by_subject.get(subj, []), key=lambda g: g["date"])
        off = official.get(subj, {})
        student = off.get("student")
        if student is not None and off.get("out_of") and off["out_of"] != 20:
            student = student / off["out_of"] * 20
        if student is None:
            student = weighted_average(sg)
        class_avg = off.get("class_avg")
        if class_avg is None and sg:
            vals = [(g["class_avg"] / g["out_of"] * 20, g["coef"]) for g in sg if g.get("class_avg") is not None]
            if vals:
                class_avg = round(sum(v * c for v, c in vals) / sum(c for _, c in vals), 2)
        last = sg[-1] if sg else None
        rows.append({
            "subject": subj, "label": pretty_subject(subj),
            "student": round(student, 2) if student is not None else None,
            "class_avg": class_avg, "min": off.get("min"), "max": off.get("max"),
            "color": off.get("color") or subject_color(data, subj),
            "count": len(sg), "last": last, "grades": sg,
        })
    return rows


def overall_average(data, period: str) -> tuple[float | None, float | None]:
    """(moyenne élève, moyenne classe)."""
    if period != ALL_YEAR:
        o = data.get("overall", {}).get(period) or {}
        if o.get("student") is not None:
            return o["student"], o.get("class")
    rows = [r for r in subject_averages(data, period) if r["student"] is not None]
    if not rows:
        return None, None
    st = round(sum(r["student"] for r in rows) / len(rows), 2)
    cls_rows = [r["class_avg"] for r in rows if r["class_avg"] is not None]
    cl = round(sum(cls_rows) / len(cls_rows), 2) if cls_rows else None
    return st, cl


def average_at(grades: list[dict], until: dt.date) -> float | None:
    """Moyenne générale (moyenne des matières) avec les notes jusqu'à une date."""
    by_subject = defaultdict(list)
    for g in grades:
        if d(g["date"]) <= until:
            by_subject[g["subject"]].append(g)
    avgs = [a for a in (weighted_average(v) for v in by_subject.values()) if a is not None]
    return round(sum(avgs) / len(avgs), 2) if avgs else None


def evolution(data, period: str, subject: str | None = None) -> dict:
    """Séries pour le graphique d'évolution."""
    gs = sorted(grades_in(data, period), key=lambda g: g["date"])
    if subject:
        gs = [g for g in gs if g["subject"] == subject]
    dates = sorted({g["date"] for g in gs})
    labels, student, cls = [], [], []
    for day in dates:
        until = d(day)
        if subject:
            sub = [g for g in gs if d(g["date"]) <= until]
            student.append(weighted_average(sub))
            vals = [(g["class_avg"] / g["out_of"] * 20, g["coef"]) for g in sub if g.get("class_avg") is not None]
            cls.append(round(sum(v * c for v, c in vals) / sum(c for _, c in vals), 2) if vals else None)
        else:
            student.append(average_at(gs, until))
            by_subject = defaultdict(list)
            for g in gs:
                if d(g["date"]) <= until and g.get("class_avg") is not None:
                    by_subject[g["subject"]].append((g["class_avg"] / g["out_of"] * 20, g["coef"]))
            subj_avgs = [sum(v * c for v, c in l) / sum(c for _, c in l) for l in by_subject.values() if l]
            cls.append(round(sum(subj_avgs) / len(subj_avgs), 2) if subj_avgs else None)
        labels.append(until.strftime("%d/%m"))
    return {"labels": labels, "student": student, "class": cls,
            "points": [{"date": g["date"], "value": g["value20"], "subject": pretty_subject(g["subject"])} for g in gs]}


def subject_colors(data) -> dict:
    colors = {}
    for rows in data.get("averages", {}).values():
        for a in rows:
            if a.get("color"):
                colors.setdefault(a["subject"], a["color"])
    for item in data.get("lessons", []) + data.get("homework", []):
        if item.get("color"):
            colors.setdefault(item["subject"], item["color"])
    return colors


def with_colors(data, grades: list[dict]) -> list[dict]:
    colors = subject_colors(data)
    return [dict(g, color=colors.get(g["subject"], "#a3a3a3")) for g in grades]


def subject_color(data, subject: str) -> str:
    for lesson in data.get("lessons", []):
        if lesson["subject"] == subject and lesson.get("color"):
            return lesson["color"]
    for h in data.get("homework", []):
        if h["subject"] == subject and h.get("color"):
            return h["color"]
    return "#a3a3a3"


# --------------------------------------------------------------------------- #
# Emploi du temps & devoirs
# --------------------------------------------------------------------------- #
def lesson_state(lesson: dict) -> tuple[str, str]:
    """(code, libellé) du statut d'un cours."""
    status = (lesson.get("status") or "").lower()
    if lesson.get("cancelled"):
        return "annule", lesson.get("status") or "Annulé"
    if "déplac" in status or "deplac" in status:
        return "deplace", lesson["status"]
    if "salle" in status:
        return "salle", lesson["status"]
    if "rempla" in status:
        return "remplacement", lesson["status"]
    if lesson.get("exempted"):
        return "dispense", "Dispensé"
    if lesson.get("test"):
        return "controle", "Contrôle"
    if "modifi" in status or "exceptionnel" in status:
        return "modifie", lesson["status"]
    if lesson.get("status"):
        return "info", lesson["status"]
    return "", ""


def enrich_lesson(lesson: dict) -> dict:
    code, label = lesson_state(lesson)
    out = dict(lesson)
    out["state"], out["state_label"] = code, label
    out["label"] = pretty_subject(lesson["subject"])
    s, e = dtm(lesson["start"]), dtm(lesson["end"])
    out["time"] = f"{s:%H:%M} – {e:%H:%M}"
    out["hstart"], out["hend"] = s.strftime("%H:%M"), e.strftime("%H:%M")
    return out


def visible_lessons(lessons: list[dict]) -> list[dict]:
    """Pour un même créneau Pronote peut renvoyer plusieurs cours (ex. annulé + remplacement) :
    on garde celui de plus grand `num`."""
    best = {}
    for l in lessons:
        key = (l["start"], l["subject"])
        if key not in best or l.get("num", 0) > best[key].get("num", 0):
            best[key] = l
    return sorted(best.values(), key=lambda l: l["start"])


def lessons_on(data, day: dt.date) -> list[dict]:
    return [enrich_lesson(l) for l in visible_lessons(data.get("lessons", [])) if d(l["start"]) == day]


def today_program(data, now: dt.datetime | None = None) -> dict:
    """Programme du jour ; après les cours (ou le week-end) : prochain jour de cours."""
    now = now or dt.datetime.now()
    day = now.date()
    lessons = lessons_on(data, day)
    is_today = True
    if not lessons or dtm(lessons[-1]["end"]) < now:
        future_days = sorted({d(l["start"]) for l in data.get("lessons", []) if d(l["start"]) > day})
        if future_days:
            day = future_days[0]
            lessons = lessons_on(data, day)
            is_today = False
    return {"day": day.isoformat(), "label": "Aujourd'hui" if is_today else fr_date(day),
            "is_today": is_today, "lessons": lessons}


def homework_list(data) -> list[dict]:
    out = []
    for h in data.get("homework", []):
        x = dict(h)
        x["label"] = pretty_subject(h["subject"])
        x["color"] = h.get("color") or subject_color(data, h["subject"])
        out.append(x)
    return sorted(out, key=lambda h: (h["date"], h["subject"]))


def upcoming_homework(data, days: int = 7) -> list[dict]:
    today = dt.date.today()
    limit = today + dt.timedelta(days=days)
    return [h for h in homework_list(data) if today <= d(h["date"]) <= limit]


def upcoming_tests(data, days: int = 30) -> list[dict]:
    """Contrôles à venir (devoirs marqués comme contrôle + cours « devoir surveillé »)."""
    today = dt.date.today()
    limit = today + dt.timedelta(days=days)
    tests = {}
    for h in data.get("homework", []):
        if h.get("is_test") and today <= d(h["date"]) <= limit:
            tests[(h["subject"], h["date"][:10])] = {"subject": h["subject"], "date": h["date"][:10],
                                                     "description": h["description"]}
    for l in data.get("lessons", []):
        if l.get("test") and not l.get("cancelled") and today <= d(l["start"]) <= limit:
            key = (l["subject"], l["start"][:10])
            tests.setdefault(key, {"subject": l["subject"], "date": l["start"][:10],
                                   "description": (l.get("content") or {}).get("title") or "Devoir surveillé"})
    out = sorted(tests.values(), key=lambda t: t["date"])
    for t in out:
        t["label"] = pretty_subject(t["subject"])
        t["days"] = (d(t["date"]) - today).days
        t["color"] = subject_color(data, t["subject"])
    return out


def next_holidays(data) -> dict | None:
    today = dt.date.today()
    for h in sorted(data.get("holidays", []), key=lambda h: h["start"]):
        start, end = d(h["start"]), d(h["end"])
        if end < today:
            continue
        current = start <= today <= end
        return {"name": h["name"], "start": h["start"], "end": h["end"], "current": current,
                "days": (start - today).days if not current else 0,
                "back_in": (end - today).days if current else None,
                "start_label": fr_date(start, False), "end_label": fr_date(end, False)}
    return None


def session_recaps(data, limit_days: int = 21) -> list[dict]:
    """Récaps de séances (contenus du cahier de textes)."""
    today = dt.date.today()
    out = []
    for l in visible_lessons(data.get("lessons", [])):
        c = l.get("content")
        if not c or not (c.get("title") or c.get("description")):
            continue
        day = d(l["start"])
        if today - dt.timedelta(days=limit_days) <= day <= today + dt.timedelta(days=1):
            x = enrich_lesson(l)
            out.append(x)
    return sorted(out, key=lambda l: l["start"], reverse=True)


def next_sessions(data, subject: str, after: str, count: int = 4) -> list[dict]:
    """Prochaines séances d'une matière, avec devoirs associés à chacune."""
    hw_by_day = defaultdict(list)
    for h in homework_list(data):
        if h["subject"] == subject:
            hw_by_day[h["date"][:10]].append(h)
    out = []
    for l in visible_lessons(data.get("lessons", [])):
        if l["subject"] == subject and l["start"] > after:
            x = enrich_lesson(l)
            x["homework"] = hw_by_day.get(l["start"][:10], [])
            x["day_label"] = fr_date(d(l["start"]))
            out.append(x)
            if len(out) >= count:
                break
    return out


# --------------------------------------------------------------------------- #
# Bilan & révision
# --------------------------------------------------------------------------- #
def week_summary(data, target: float) -> dict:
    today = dt.date.today()
    monday = today - dt.timedelta(days=today.weekday())
    grades = [g for g in data.get("grades", []) if monday <= d(g["date"]) <= today]
    vals = [g for g in grades if g.get("value20") is not None]
    week_avg = weighted_average(vals) if vals else None
    cls_vals = [(g["class_avg"] / g["out_of"] * 20, g["coef"]) for g in vals if g.get("class_avg") is not None]
    week_class = round(sum(v * c for v, c in cls_vals) / sum(c for _, c in cls_vals), 2) if cls_vals else None
    above = sum(1 for g in vals if g.get("class_avg") is not None and g["value"] >= g["class_avg"])

    period = default_period(data)
    pg = grades_in(data, period)
    now_avg = average_at(pg, today)
    before = average_at(pg, monday - dt.timedelta(days=1))
    delta = round(now_avg - before, 2) if now_avg is not None and before is not None else None

    absences = [a for a in data.get("absences", []) if monday <= d(a["from"]) <= today]
    delays = [x for x in data.get("delays", []) if monday <= d(x["date"]) <= today]
    week_lessons = [l for l in visible_lessons(data.get("lessons", [])) if monday <= d(l["start"]) <= today]
    cancelled = [l for l in week_lessons if l.get("cancelled")]
    return {
        "grades": [dict(g, label=pretty_subject(g["subject"])) for g in sorted(grades, key=lambda g: g["date"], reverse=True)],
        "week_avg": week_avg, "week_class": week_class, "above_class": above, "graded": len(vals),
        "delta": delta, "level": level(week_avg, target),
        "absences": len(absences), "delays": len(delays), "cancelled": len(cancelled),
        "lessons": len(week_lessons),
    }


def subjects_to_improve(data, target: float) -> list[dict]:
    period = default_period(data)
    rows = [r for r in subject_averages(data, period) if r["student"] is not None]
    for r in rows:
        r["gap"] = round(target - r["student"], 2)
        r["level"] = level(r["student"], target)
        r["vs_class"] = round(r["student"] - r["class_avg"], 2) if r.get("class_avg") is not None else None
    return sorted(rows, key=lambda r: -r["gap"])


def simple_revision_plan(data, target: float, days: int = 7) -> list[dict]:
    """Planning de révision sans IA : priorité aux contrôles proches puis aux matières faibles."""
    today = dt.date.today()
    tests = upcoming_tests(data, days=21)
    weak = [r for r in subjects_to_improve(data, target) if r["gap"] > 0][:4]
    plan = []
    for i in range(days):
        day = today + dt.timedelta(days=i)
        tasks = []
        for t in tests:
            delta = (d(t["date"]) - day).days
            if delta in (1, 2, 4):
                tasks.append({"subject": t["label"], "task": f"Réviser pour le contrôle du {fr_date(d(t['date']), False)}"
                              + (" — refaire les exercices types" if delta == 1 else " — relire le cours et faire une fiche"),
                              "minutes": 45 if delta == 1 else 30, "priority": "haute"})
        if weak and len(tasks) < 2:
            w = weak[i % len(weak)]
            tasks.append({"subject": w["label"], "task": "Reprendre les erreurs du dernier contrôle et faire 3 exercices",
                          "minutes": 25, "priority": "moyenne"})
        plan.append({"date": day.isoformat(), "label": fr_date(day), "tasks": tasks})
    return plan
