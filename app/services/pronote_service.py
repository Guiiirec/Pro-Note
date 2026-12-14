"""Connexion à Pronote (via pronotepy) et normalisation des données en JSON.

Toutes les données sont converties en dictionnaires simples, sérialisables,
pour être mises en cache en base et utilisées par les vues.
"""
from __future__ import annotations

import datetime as dt
import logging
import threading
import time
import uuid as uuidlib

import pronotepy
import pronotepy.ent as ent_module

from ..crypto import decrypt, encrypt

log = logging.getLogger(__name__)

# Liste des ENT supportés par pronotepy (nom de fonction -> libellé lisible)
ENT_CHOICES = sorted(
    name for name in dir(ent_module)
    if not name.startswith("_") and callable(getattr(ent_module, name))
)

TEST_KEYWORDS = ("contrôle", "controle", "évaluation", "evaluation", "interro", "ds ",
                 "ds\n", "devoir surveillé", "devoir sur table", "test ", "bac blanc",
                 "brevet blanc", "examen", "partiel", "dst")


class PronoteLoginError(Exception):
    pass


# --------------------------------------------------------------------------- #
# Cache mémoire des clients connectés (évite de se reconnecter à chaque requête)
# --------------------------------------------------------------------------- #
_clients: dict[int, tuple[pronotepy.Client, float]] = {}
_locks: dict[int, threading.Lock] = {}
_global_lock = threading.Lock()
CLIENT_MAX_AGE = 20 * 60  # secondes


def user_lock(user_id: int) -> threading.Lock:
    with _global_lock:
        return _locks.setdefault(user_id, threading.Lock())


def forget_client(user_id: int) -> None:
    _clients.pop(user_id, None)


def _login(user) -> pronotepy.Client:
    """Crée un client pronotepy à partir des identifiants stockés pour l'utilisateur."""
    secret = decrypt(user.pronote_secret_enc or "")
    try:
        if user.pronote_method == "qrcode":
            client = pronotepy.Client.token_login(
                user.pronote_url, user.pronote_username, secret, user.pronote_uuid,
                client_identifier=user.pronote_client_id or None,
            )
            # Le jeton change à chaque connexion : on enregistre le nouveau.
            _save_token(user, client)
        elif user.pronote_method == "ent":
            ent_fn = getattr(ent_module, user.pronote_ent or "", None)
            if ent_fn is None:
                raise PronoteLoginError("ENT inconnu")
            client = pronotepy.Client(user.pronote_url, user.pronote_username, secret, ent=ent_fn)
        else:
            client = pronotepy.Client(user.pronote_url, user.pronote_username, secret)
    except PronoteLoginError:
        raise
    except Exception as exc:  # pronotepy lève des exceptions variées
        log.warning("Connexion Pronote échouée pour l'utilisateur %s : %s", user.id, exc)
        raise PronoteLoginError(_friendly_error(exc)) from exc
    if not client.logged_in:
        raise PronoteLoginError("Identifiants refusés par Pronote.")
    return client


def _save_token(user, client) -> None:
    from ..extensions import db
    user.pronote_url = client.pronote_url
    user.pronote_username = client.username
    user.pronote_secret_enc = encrypt(client.password)
    user.pronote_client_id = client.client_identifier
    db.session.commit()


def _friendly_error(exc: Exception) -> str:
    name = type(exc).__name__
    msg = str(exc)
    if "QRCodeDecryptError" in name:
        return "Code PIN du QR code incorrect."
    if "ENTLoginError" in name or "CAS" in msg:
        return "Connexion à l'ENT refusée : vérifie l'identifiant, le mot de passe et l'ENT choisi."
    if "CryptoError" in name or "decrypt" in msg.lower():
        return "Identifiants incorrects (Pronote n'a pas pu les vérifier)."
    if "ConnectionError" in name or "Timeout" in name:
        return "Impossible de joindre le serveur Pronote. Vérifie l'URL."
    return f"Connexion impossible ({name})."


def get_client(user) -> pronotepy.Client:
    entry = _clients.get(user.id)
    if entry and time.time() - entry[1] < CLIENT_MAX_AGE:
        client = entry[0]
        try:
            if client.session_check():
                client.refresh()
        except Exception:
            pass
        _clients[user.id] = (client, time.time())
        return client
    client = _login(user)
    _clients[user.id] = (client, time.time())
    return client


def test_credentials(method, url, username, password, ent_name=None):
    """Teste une connexion directe / ENT. Retourne le client ou lève PronoteLoginError."""
    try:
        if method == "ent":
            ent_fn = getattr(ent_module, ent_name or "", None)
            if ent_fn is None:
                raise PronoteLoginError("ENT inconnu.")
            client = pronotepy.Client(url, username, password, ent=ent_fn)
        else:
            client = pronotepy.Client(url, username, password)
    except PronoteLoginError:
        raise
    except Exception as exc:
        raise PronoteLoginError(_friendly_error(exc)) from exc
    if not client.logged_in:
        raise PronoteLoginError("Identifiants refusés par Pronote.")
    return client


def qrcode_first_login(qr_data: dict, pin: str):
    """Première connexion par QR code. Retourne (client, uuid)."""
    app_uuid = f"pronote-alt-{uuidlib.uuid4()}"
    try:
        client = pronotepy.Client.qrcode_login(qr_data, pin, app_uuid)
    except Exception as exc:
        raise PronoteLoginError(_friendly_error(exc)) from exc
    return client, app_uuid


# --------------------------------------------------------------------------- #
# Normalisation
# --------------------------------------------------------------------------- #
def parse_num(value) -> float | None:
    if value is None:
        return None
    try:
        return float(str(value).replace(",", ".").strip())
    except ValueError:
        return None


def _iso(d):
    if d is None:
        return None
    return d.isoformat()


def looks_like_test(text: str) -> bool:
    t = f" {(text or '').lower()} "
    return any(k in t for k in TEST_KEYWORDS)


def _grade(g, period_name) -> dict:
    value = parse_num(g.grade)
    out_of = parse_num(g.out_of) or 20.0
    return {
        "id": g.id,
        "subject": g.subject.name,
        "date": _iso(g.date),
        "raw": g.grade,  # peut valoir "Absent", "NonRendu"...
        "value": value,
        "out_of": out_of,
        "value20": round(value / out_of * 20, 2) if value is not None and out_of else None,
        "coef": parse_num(g.coefficient) or 1.0,
        "class_avg": parse_num(g.average),
        "min": parse_num(g.min),
        "max": parse_num(g.max),
        "comment": g.comment or "",
        "bonus": bool(g.is_bonus),
        "optional": bool(g.is_optionnal),
        "period": period_name,
    }


def _lesson(lesson, contents: dict) -> dict:
    subject = lesson.subject.name if lesson.subject else (lesson.status or "Cours")
    content = contents.get(lesson.id)
    status = lesson.status or ""
    return {
        "id": lesson.id,
        "subject": subject,
        "teacher": lesson.teacher_name or "",
        "room": lesson.classroom or "",
        "group": lesson.group_name or "",
        "start": _iso(lesson.start),
        "end": _iso(lesson.end),
        "cancelled": bool(lesson.canceled),
        "status": status,
        "color": lesson.background_color or "#8aa0b8",
        "exempted": bool(lesson.exempted),
        "detention": bool(lesson.detention),
        "outing": bool(lesson.outing),
        "test": bool(lesson.test) or looks_like_test(status) or bool(content and content.get("is_test")),
        "memo": lesson.memo or "",
        "content": content,
        "num": lesson.num,
    }


def _lesson_contents(client, date_from: dt.date, date_to: dt.date) -> dict:
    """Récupère le cahier de textes (contenus de séance) sur une plage, en une requête."""
    w1, w2 = client.get_week(date_from), client.get_week(date_to)
    out = {}
    try:
        resp = client.post("PageCahierDeTexte", 89, {"domaine": {"_T": 8, "V": f"[{w1}..{w2}]"}})
        for item in resp["dataSec"]["data"]["ListeCahierDeTextes"]["V"]:
            contenus = item.get("listeContenus", {}).get("V") or []
            if not contenus:
                continue
            c = pronotepy.dataClasses.LessonContent(client, contenus[0])
            text = f"{c.title or ''} {c.category or ''}"
            out[item["cours"]["V"]["N"]] = {
                "title": c.title or "",
                "description": c.description or "",
                "category": c.category or "",
                "is_test": looks_like_test(text),
            }
    except Exception as exc:  # le cahier de textes peut être désactivé
        log.info("Cahier de textes indisponible : %s", exc)
    return out


def _holidays_from_pronote(client) -> list[dict]:
    general = client.func_options["dataSec"]["data"].get("General", {})
    out = []
    for key in ("listeJoursFeries", "ListeJoursFeries"):
        items = general.get(key, {})
        items = items.get("V", []) if isinstance(items, dict) else items
        for h in items or []:
            try:
                start = dt.datetime.strptime(h["dateDebut"]["V"].split(" ")[0], "%d/%m/%Y").date()
                end = dt.datetime.strptime(h["dateFin"]["V"].split(" ")[0], "%d/%m/%Y").date()
                out.append({"name": h.get("L", "Vacances"), "start": start.isoformat(), "end": end.isoformat()})
            except (KeyError, ValueError):
                continue
    return out


def _safe(fn, default):
    try:
        return fn()
    except Exception as exc:
        log.info("Donnée Pronote indisponible (%s) : %s", getattr(fn, "__name__", "?"), exc)
        return default


def fetch_all(client) -> dict:
    """Télécharge et normalise l'ensemble des données utiles de l'élève."""
    today = dt.date.today()
    info = client.info
    data: dict = {
        "source": "pronote",
        "student": {
            "name": _safe(lambda: info.name, ""),
            "class": _safe(lambda: info.class_name, ""),
            "establishment": _safe(lambda: info.establishment, ""),
        },
        "periods": [], "grades": [], "averages": {}, "overall": {},
        "absences": [], "delays": [], "punishments": [],
    }

    current = _safe(lambda: client.current_period, None)
    data["current_period"] = current.name if current else None

    seen_abs, seen_del, seen_pun, seen_grades = set(), set(), set(), set()
    for p in client.periods:
        data["periods"].append({"id": p.id, "name": p.name, "start": _iso(p.start.date()),
                                "end": _iso(p.end.date())})
        for g in _safe(lambda: p.grades, []):
            if g.id in seen_grades:
                continue
            seen_grades.add(g.id)
            data["grades"].append(_grade(g, p.name))
        data["averages"][p.name] = [
            {"subject": a.subject.name, "student": parse_num(a.student),
             "class_avg": parse_num(a.class_average), "min": parse_num(a.min),
             "max": parse_num(a.max), "out_of": parse_num(a.out_of) or 20.0,
             "color": a.background_color or ""}
            for a in _safe(lambda: p.averages, [])
        ]
        data["overall"][p.name] = {
            "student": parse_num(_safe(lambda: p.overall_average, None)),
            "class": parse_num(_safe(lambda: p.class_overall_average, None)),
        }
        for a in _safe(lambda: p.absences, []):
            if a.id not in seen_abs:
                seen_abs.add(a.id)
                data["absences"].append({
                    "id": a.id, "from": _iso(a.from_date), "to": _iso(a.to_date),
                    "justified": a.justified, "hours": a.hours or "", "days": a.days,
                    "reasons": a.reasons or []})
        for d in _safe(lambda: p.delays, []):
            if d.id not in seen_del:
                seen_del.add(d.id)
                data["delays"].append({
                    "id": d.id, "date": _iso(d.date), "minutes": d.minutes,
                    "justified": d.justified, "justification": d.justification or "",
                    "reasons": d.reasons or []})
        for pu in _safe(lambda: p.punishments, []):
            if pu.id not in seen_pun:
                seen_pun.add(pu.id)
                data["punishments"].append({
                    "id": pu.id, "date": _iso(pu.given), "nature": pu.nature,
                    "reasons": pu.reasons or [], "giver": pu.giver,
                    "homework": pu.homework or "", "exclusion": pu.exclusion,
                    "duration": str(pu.duration) if getattr(pu, "duration", None) else ""})

    # Emploi du temps : 3 semaines en arrière, 5 en avant
    l_from, l_to = today - dt.timedelta(days=21), today + dt.timedelta(days=35)
    contents = _lesson_contents(client, l_from, l_to)
    lessons = _safe(lambda: client.lessons(l_from, l_to), [])
    data["lessons"] = sorted((_lesson(l, contents) for l in lessons), key=lambda x: x["start"])

    homework = _safe(lambda: client.homework(today - dt.timedelta(days=14), today + dt.timedelta(days=42)), [])
    data["homework"] = [{
        "id": h.id, "subject": h.subject.name, "date": _iso(h.date),
        "description": h.description, "done": h.done, "color": h.background_color or "",
        "is_test": looks_like_test(h.description),
        "files": [{"name": f.name, "url": f.url} for f in _safe(lambda: h.files, [])],
    } for h in homework]

    infos = _safe(lambda: client.information_and_surveys(), [])
    data["infos"] = sorted(({
        "id": i.id, "title": i.title or "", "author": i.author or "",
        "date": _iso(i.start_date or i.creation_date), "read": i.read,
        "category": i.category or "", "content": _safe(lambda: i.content, ""),
    } for i in infos[:40]), key=lambda x: x["date"] or "", reverse=True)

    monday = today - dt.timedelta(days=today.weekday())
    menus = _safe(lambda: client.menus(monday, monday + dt.timedelta(days=11)), [])

    def foods(lst):
        return [f.name for f in (lst or [])]
    data["menus"] = [{
        "date": _iso(m.date), "lunch": m.is_lunch, "starter": foods(m.first_meal),
        "main": foods(m.main_meal), "side": foods(m.side_meal), "cheese": foods(m.cheese),
        "dessert": foods(m.dessert), "other": foods(m.other_meal),
    } for m in menus]

    data["holidays"] = _safe(lambda: _holidays_from_pronote(client), [])
    return data
