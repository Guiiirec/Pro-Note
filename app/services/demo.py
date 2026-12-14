"""Données de démonstration réalistes (aucune connexion Pronote nécessaire).

Les données sont générées relativement à la date du jour pour que l'accueil,
le planning et les devoirs soient toujours « vivants ».
"""
from __future__ import annotations

import datetime as dt
import random

SUBJECTS = {
    "MATHÉMATIQUES": ("#4f6bed", "M. Lefèvre", "B204"),
    "FRANÇAIS": ("#e4572e", "Mme Martin", "A101"),
    "HISTOIRE-GÉOGRAPHIE": ("#c9a227", "M. Dubois", "A112"),
    "ANGLAIS LV1": ("#17a398", "Mrs. Taylor", "C003"),
    "ESPAGNOL LV2": ("#f08a4b", "Sra. Garcia", "C010"),
    "PHYSIQUE-CHIMIE": ("#8e5cd9", "Mme Bernard", "Labo 2"),
    "SVT": ("#3fa34d", "M. Petit", "Labo 1"),
    "SES": ("#d64f8c", "Mme Roux", "B110"),
    "ENSEIGNEMENT SCIENTIFIQUE": ("#2d9cdb", "M. Moreau", "B208"),
    "ED.PHYSIQUE & SPORT.": ("#7f8c8d", "M. Garnier", "Gymnase"),
}

# Emploi du temps type : (jour 0=lundi, heure début, durée en h, matière)
TIMETABLE = [
    (0, 8, 2, "MATHÉMATIQUES"), (0, 10, 1, "FRANÇAIS"), (0, 11, 1, "ANGLAIS LV1"),
    (0, 13, 2, "HISTOIRE-GÉOGRAPHIE"), (0, 15, 1, "SES"),
    (1, 8, 1, "PHYSIQUE-CHIMIE"), (1, 9, 2, "SVT"), (1, 11, 1, "ESPAGNOL LV2"),
    (1, 14, 2, "ED.PHYSIQUE & SPORT."),
    (2, 8, 2, "FRANÇAIS"), (2, 10, 1, "MATHÉMATIQUES"), (2, 11, 1, "ENSEIGNEMENT SCIENTIFIQUE"),
    (3, 8, 1, "ANGLAIS LV1"), (3, 9, 2, "PHYSIQUE-CHIMIE"), (3, 11, 1, "SES"),
    (3, 13, 1, "ESPAGNOL LV2"), (3, 14, 2, "MATHÉMATIQUES"),
    (4, 8, 2, "SES"), (4, 10, 1, "HISTOIRE-GÉOGRAPHIE"), (4, 11, 1, "FRANÇAIS"),
    (4, 13, 2, "ENSEIGNEMENT SCIENTIFIQUE"),
]

CHAPTERS = {
    "MATHÉMATIQUES": ["Suites numériques", "Dérivation", "Fonction exponentielle", "Probabilités conditionnelles", "Produit scalaire"],
    "FRANÇAIS": ["Le roman au XIXe siècle", "Les Fleurs du mal", "Le théâtre classique", "Commentaire de texte", "Dissertation"],
    "HISTOIRE-GÉOGRAPHIE": ["La Révolution française", "L'Europe face aux révolutions", "Les espaces ruraux", "La mondialisation", "Napoléon"],
    "ANGLAIS LV1": ["Identities and exchanges", "Past continuous", "Art and power", "Oral presentation", "Reported speech"],
    "ESPAGNOL LV2": ["El pretérito indefinido", "Identidades", "Arte y poder", "El subjuntivo", "Comprensión oral"],
    "PHYSIQUE-CHIMIE": ["Réactions d'oxydoréduction", "Mouvement et forces", "Ondes mécaniques", "Énergie mécanique", "Tableau d'avancement"],
    "SVT": ["La méiose", "Mutations de l'ADN", "Écosystèmes", "Immunité", "Le génome humain"],
    "SES": ["Le marché", "La monnaie", "La socialisation", "Le chômage", "Opinion publique"],
    "ENSEIGNEMENT SCIENTIFIQUE": ["Le Soleil", "La Terre, un astre singulier", "Son et musique", "Énergie solaire", "Histoire de l'âge de la Terre"],
    "ED.PHYSIQUE & SPORT.": ["Volley-ball", "Course de demi-fond", "Badminton", "Acrosport", "Natation"],
}

# Niveau de l'élève de démo par matière (moyenne visée autour de...)
LEVEL = {
    "MATHÉMATIQUES": 15.2, "FRANÇAIS": 11.4, "HISTOIRE-GÉOGRAPHIE": 13.1, "ANGLAIS LV1": 16.0,
    "ESPAGNOL LV2": 12.2, "PHYSIQUE-CHIMIE": 13.8, "SVT": 14.5, "SES": 12.6,
    "ENSEIGNEMENT SCIENTIFIQUE": 14.0, "ED.PHYSIQUE & SPORT.": 16.5,
}


def _school_year_start(today: dt.date) -> int:
    return today.year if today.month >= 8 else today.year - 1


def _saturday_near(d: dt.date) -> dt.date:
    return d + dt.timedelta(days=(5 - d.weekday()) % 7)


def demo_holidays(today: dt.date) -> list[dict]:
    y = _school_year_start(today)
    out = []
    t = _saturday_near(dt.date(y, 10, 17))
    out.append({"name": "Vacances de la Toussaint", "start": t, "end": t + dt.timedelta(days=16)})
    n = _saturday_near(dt.date(y, 12, 19))
    out.append({"name": "Vacances de Noël", "start": n, "end": n + dt.timedelta(days=16)})
    h = _saturday_near(dt.date(y + 1, 2, 6))
    out.append({"name": "Vacances d'hiver", "start": h, "end": h + dt.timedelta(days=16)})
    p = _saturday_near(dt.date(y + 1, 4, 3))
    out.append({"name": "Vacances de printemps", "start": p, "end": p + dt.timedelta(days=16)})
    e = _saturday_near(dt.date(y + 1, 7, 3))
    out.append({"name": "Vacances d'été", "start": e, "end": dt.date(y + 1, 9, 1)})
    return [{"name": h["name"], "start": h["start"].isoformat(), "end": h["end"].isoformat()} for h in out]


def _in_holidays(d: dt.date, holidays) -> bool:
    return any(h["start"] <= d.isoformat() < h["end"] for h in holidays)


def build_demo_data(today: dt.date | None = None) -> dict:
    today = today or dt.date.today()
    rnd = random.Random(today.isocalendar()[1] * 31 + today.year)
    y = _school_year_start(today)
    holidays = demo_holidays(today)

    periods = [
        {"id": "T1", "name": "Trimestre 1", "start": dt.date(y, 9, 1), "end": dt.date(y, 11, 30)},
        {"id": "T2", "name": "Trimestre 2", "start": dt.date(y, 12, 1), "end": dt.date(y + 1, 3, 7)},
        {"id": "T3", "name": "Trimestre 3", "start": dt.date(y + 1, 3, 8), "end": dt.date(y + 1, 7, 4)},
    ]
    current = next((p for p in periods if p["start"] <= today <= p["end"]), periods[0])

    # ---- Notes ----
    grades = []
    gid = 0
    grng = random.Random(y)
    for p in periods:
        if p["start"] > today:
            continue
        end = min(p["end"], today)
        for subj in SUBJECTS:
            n = grng.randint(3, 5) if p["end"] < today else max(1, (end - p["start"]).days // 14)
            for i in range(n):
                gid += 1
                span = max((end - p["start"]).days, 1)
                d = p["start"] + dt.timedelta(days=int(span * (i + 0.5) / n) + grng.randint(-3, 3))
                d = min(max(d, p["start"]), end)
                while d.weekday() >= 5:
                    d -= dt.timedelta(days=1)
                out_of = grng.choice([20, 20, 20, 10, 40])
                lvl = LEVEL[subj] + grng.uniform(-3.5, 3)
                val20 = max(2.0, min(20.0, lvl))
                value = round(val20 * out_of / 20 * 2) / 2
                cls = round(max(6, min(16, grng.uniform(9.5, 13.5))) * out_of / 20, 2)
                coef = grng.choice([1, 1, 2, 1, 0.5, 3]) if subj != "ED.PHYSIQUE & SPORT." else 1
                mn = round(max(0, cls - grng.uniform(4, 7) * out_of / 20) * 2) / 2
                mx = round(min(out_of, max(value, cls + grng.uniform(3.5, 6) * out_of / 20)) * 2) / 2
                raw = f"{value:g}".replace(".", ",")
                special = grng.random() < 0.02
                chap = grng.choice(CHAPTERS[subj])
                grades.append({
                    "id": f"g{gid}", "subject": subj, "date": d.isoformat(),
                    "raw": "Absent" if special else raw,
                    "value": None if special else value, "out_of": float(out_of),
                    "value20": None if special else round(value / out_of * 20, 2),
                    "coef": float(coef), "class_avg": cls, "min": mn, "max": mx,
                    "comment": f"{'DS' if coef >= 2 else 'Interro'} — {chap}",
                    "bonus": False, "optional": False, "period": p["name"],
                })
    grades.sort(key=lambda g: g["date"])

    # ---- Moyennes (calculées depuis les notes) ----
    averages, overall = {}, {}
    for p in periods:
        pg = [g for g in grades if g["period"] == p["name"] and g["value20"] is not None]
        rows = []
        for subj, (color, _t, _r) in SUBJECTS.items():
            sg = [g for g in pg if g["subject"] == subj]
            if not sg:
                continue
            tot = sum(g["coef"] for g in sg)
            st = round(sum(g["value20"] * g["coef"] for g in sg) / tot, 2)
            ca = round(sum(g["class_avg"] / g["out_of"] * 20 * g["coef"] for g in sg) / tot, 2)
            rows.append({"subject": subj, "student": st, "class_avg": ca,
                         "min": round(ca - grng.uniform(4, 6), 2), "max": round(min(20, ca + grng.uniform(4, 6.5)), 2),
                         "out_of": 20.0, "color": color})
        averages[p["name"]] = rows
        if rows:
            overall[p["name"]] = {"student": round(sum(r["student"] for r in rows) / len(rows), 2),
                                  "class": round(sum(r["class_avg"] for r in rows) / len(rows), 2)}
        else:
            overall[p["name"]] = {"student": None, "class": None}

    # ---- Emploi du temps ----
    lessons = []
    start = today - dt.timedelta(days=today.weekday() + 21)
    lid = 0
    chapter_idx = {s: 0 for s in SUBJECTS}
    for day_offset in range(0, 56):
        d = start + dt.timedelta(days=day_offset)
        if d.weekday() >= 5 or _in_holidays(d, holidays):
            continue
        for wd, hour, dur, subj in TIMETABLE:
            if wd != d.weekday():
                continue
            lid += 1
            color, teacher, room = SUBJECTS[subj]
            s = dt.datetime.combine(d, dt.time(hour, 0))
            e = s + dt.timedelta(hours=dur) - dt.timedelta(minutes=5)
            r = rnd.random()
            status, cancelled = "", False
            if r < 0.04:
                status, cancelled = "Prof. absent", True
            elif r < 0.06:
                status, cancelled = "Cours annulé", True
            elif r < 0.09:
                status = "Changement de salle"
                room = "Salle " + rnd.choice(["A204", "B015", "CDI"])
            elif r < 0.11:
                status = "Cours déplacé"
            elif r < 0.12:
                status = "Remplacement"
                teacher = "M. Remplaçant"
            chapter = CHAPTERS[subj][chapter_idx[subj] // 3 % len(CHAPTERS[subj])]
            chapter_idx[subj] += 1
            is_test = (lid % 23 == 0) and not cancelled and subj != "ED.PHYSIQUE & SPORT."
            content = None
            if d <= today + dt.timedelta(days=1) and not cancelled:
                content = {
                    "title": f"{chapter} — séance {chapter_idx[subj] % 3 + 1}",
                    "description": rnd.choice([
                        f"Cours sur « {chapter} » : définitions, propriétés et exemples. Exercices 12 à 15 p. 84 corrigés en classe.",
                        f"Activité d'introduction puis trace écrite sur « {chapter} ». Méthode à connaître par cœur.",
                        f"Correction du devoir maison, puis suite du chapitre « {chapter} ». Fiche méthode distribuée.",
                        f"Travail en groupes sur « {chapter} », mise en commun et synthèse au tableau.",
                    ]),
                    "category": "Cours", "is_test": is_test,
                }
            lessons.append({
                "id": f"l{lid}", "subject": subj, "teacher": teacher, "room": room, "group": "",
                "start": s.isoformat(), "end": e.isoformat(), "cancelled": cancelled,
                "status": "Devoir surveillé" if is_test and not status else status,
                "color": color, "exempted": False, "detention": False, "outing": False,
                "test": is_test, "memo": "", "content": content, "num": 0,
            })

    # ---- Devoirs ----
    homework = []
    hid = 0
    hw_templates = [
        "Exercices {a} et {b} p. {p}", "Apprendre la leçon sur « {c} »", "Lire le document distribué et répondre aux questions",
        "Terminer la fiche d'exercices", "Préparer un exposé oral sur « {c} »", "Rédiger le paragraphe argumenté",
    ]
    for lesson in lessons:
        d = dt.date.fromisoformat(lesson["start"][:10])
        if d < today - dt.timedelta(days=10) or lesson["cancelled"]:
            continue
        if lesson["test"]:
            hid += 1
            homework.append({
                "id": f"h{hid}", "subject": lesson["subject"], "date": d.isoformat(),
                "description": f"Contrôle sur « {CHAPTERS[lesson['subject']][0]} » — réviser le chapitre et les exercices types.",
                "done": False, "color": lesson["color"], "is_test": True, "files": []})
            continue
        if rnd.random() < 0.35:
            hid += 1
            c = rnd.choice(CHAPTERS[lesson["subject"]])
            desc = rnd.choice(hw_templates).format(a=rnd.randint(10, 40), b=rnd.randint(41, 70), p=rnd.randint(30, 200), c=c)
            homework.append({
                "id": f"h{hid}", "subject": lesson["subject"], "date": d.isoformat(),
                "description": desc, "done": d < today and rnd.random() < 0.8,
                "color": lesson["color"], "is_test": False, "files": []})

    # ---- Vie scolaire ----
    def past_day(n):
        d = today - dt.timedelta(days=n)
        while d.weekday() >= 5:
            d -= dt.timedelta(days=1)
        return d
    absences = [
        {"id": "a1", "from": dt.datetime.combine(past_day(3), dt.time(8)).isoformat(),
         "to": dt.datetime.combine(past_day(3), dt.time(10)).isoformat(),
         "justified": False, "hours": "2h00", "days": 0, "reasons": ["Rendez-vous médical"]},
        {"id": "a2", "from": dt.datetime.combine(past_day(26), dt.time(8)).isoformat(),
         "to": dt.datetime.combine(past_day(25), dt.time(17)).isoformat(),
         "justified": True, "hours": "14h00", "days": 2, "reasons": ["Maladie"]},
    ]
    delays = [
        {"id": "d1", "date": dt.datetime.combine(past_day(1), dt.time(8, 6)).isoformat(), "minutes": 6,
         "justified": False, "justification": "", "reasons": ["Transport"]},
        {"id": "d2", "date": dt.datetime.combine(past_day(17), dt.time(13, 4)).isoformat(), "minutes": 4,
         "justified": True, "justification": "Bus en retard", "reasons": []},
    ]
    punishments = [
        {"id": "p1", "date": past_day(40).isoformat(), "nature": "Travail supplémentaire",
         "reasons": ["Oubli de matériel répété"], "giver": "Mme Bernard",
         "homework": "Recopier la fiche de sécurité du laboratoire", "exclusion": False, "duration": ""},
    ]
    infos = [
        {"id": "i1", "title": "Conseil de classe du 1er trimestre", "author": "Vie scolaire",
         "date": dt.datetime.combine(past_day(2), dt.time(9)).isoformat(), "read": False, "category": "Information",
         "content": "Les conseils de classe du premier trimestre auront lieu la semaine prochaine. Les bulletins seront disponibles sur Pronote."},
        {"id": "i2", "title": "Sortie au musée — autorisation parentale", "author": "M. Dubois",
         "date": dt.datetime.combine(past_day(6), dt.time(14)).isoformat(), "read": True, "category": "Sortie",
         "content": "Merci de rapporter l'autorisation signée avant vendredi. Départ 8h devant le lycée."},
        {"id": "i3", "title": "Forum des métiers", "author": "CPE",
         "date": dt.datetime.combine(past_day(12), dt.time(10)).isoformat(), "read": True, "category": "Orientation",
         "content": "Le forum des métiers se tiendra au gymnase. Venez rencontrer des professionnels !"},
    ]
    monday = today - dt.timedelta(days=today.weekday())
    starters = ["Carottes râpées", "Salade de lentilles", "Velouté de potiron", "Taboulé", "Œuf mayonnaise"]
    mains = ["Poulet basquaise", "Lasagnes", "Poisson pané", "Chili sin carne", "Rôti de porc / Omelette"]
    sides = ["Riz pilaf", "Haricots verts", "Purée maison", "Frites", "Semoule"]
    desserts = ["Yaourt aux fruits", "Tarte aux pommes", "Fruit de saison", "Mousse au chocolat", "Compote"]
    menus = []
    for i in range(12):
        d = monday + dt.timedelta(days=i)
        if d.weekday() >= 5 or _in_holidays(d, holidays):
            continue
        k = (d.toordinal()) % 5
        menus.append({"date": d.isoformat(), "lunch": True, "starter": [starters[k]], "main": [mains[k]],
                      "side": [sides[(k + 2) % 5]], "cheese": ["Emmental"] if k % 2 else [],
                      "dessert": [desserts[(k + 1) % 5]], "other": []})

    return {
        "source": "demo",
        "student": {"name": "Camille DÉMO", "class": "1ère G3", "establishment": "Lycée de démonstration"},
        "periods": [{"id": p["id"], "name": p["name"], "start": p["start"].isoformat(), "end": p["end"].isoformat()} for p in periods],
        "current_period": current["name"],
        "grades": grades, "averages": averages, "overall": overall,
        "absences": absences, "delays": delays, "punishments": punishments,
        "lessons": lessons, "homework": homework, "infos": infos, "menus": menus,
        "holidays": holidays,
    }
