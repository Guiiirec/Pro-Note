"""Couche de cache : récupère les données Pronote (ou démo), les stocke en base
et les rafraîchit en arrière-plan quand elles deviennent anciennes."""
from __future__ import annotations

import datetime as dt
import json
import logging
import threading

import requests
from flask import current_app

from ..extensions import db
from ..models import PronoteCache, User
from . import pronote_service as ps
from .demo import build_demo_data

log = logging.getLogger(__name__)
_refreshing: set[int] = set()
_holiday_cache: dict[str, tuple[dt.date, list]] = {}


def _fetch(user: User) -> dict:
    if user.pronote_method == "demo":
        return build_demo_data()
    with ps.user_lock(user.id):
        try:
            client = ps.get_client(user)
            return ps.fetch_all(client)
        except ps.PronoteLoginError:
            ps.forget_client(user.id)
            raise
        except Exception:
            # Session expirée ou autre : on retente une fois avec une connexion neuve
            ps.forget_client(user.id)
            client = ps.get_client(user)
            return ps.fetch_all(client)


def refresh_now(user: User) -> tuple[bool, str | None]:
    cache = user.cache or PronoteCache(user_id=user.id)
    try:
        data = _fetch(user)
        cache.data_json = json.dumps(data, ensure_ascii=False)
        cache.fetched_at = dt.datetime.now()
        cache.last_error = None
        ok, err = True, None
    except Exception as exc:  # on garde les anciennes données
        log.exception("Échec de mise à jour pour l'utilisateur %s", user.id)
        cache.last_error = str(exc) if isinstance(exc, ps.PronoteLoginError) else "Pronote est injoignable pour le moment."
        ok, err = False, cache.last_error
    db.session.add(cache)
    db.session.commit()
    return ok, err


def _refresh_in_background(user_id: int) -> None:
    if user_id in _refreshing:
        return
    _refreshing.add(user_id)
    app = current_app._get_current_object()

    def run():
        try:
            with app.app_context():
                user = db.session.get(User, user_id)
                if user:
                    refresh_now(user)
        finally:
            _refreshing.discard(user_id)

    threading.Thread(target=run, daemon=True).start()


def is_refreshing(user_id: int) -> bool:
    return user_id in _refreshing


def get_data(user: User) -> tuple[dict | None, dict]:
    """Renvoie (données, méta). Rafraîchit de façon synchrone s'il n'y a aucun cache,
    sinon en arrière-plan si le cache est trop ancien."""
    cache = user.cache
    ttl = dt.timedelta(minutes=current_app.config["CACHE_TTL_MIN"])
    if not cache or not cache.data_json:
        refresh_now(user)
        cache = user.cache
    elif cache.fetched_at is None or dt.datetime.now() - cache.fetched_at > ttl:
        _refresh_in_background(user.id)
    elif user.pronote_method == "demo" and cache.fetched_at.date() != dt.date.today():
        refresh_now(user)
    data = json.loads(cache.data_json) if cache and cache.data_json else None
    if data is not None and not data.get("holidays"):
        data["holidays"] = official_holidays(user.holiday_zone or "Zone A")
    meta = {
        "fetched_at": cache.fetched_at.astimezone().isoformat() if cache and cache.fetched_at else None,
        "error": cache.last_error if cache else None,
        "refreshing": is_refreshing(user.id),
    }
    return data, meta


def official_holidays(zone: str) -> list[dict]:
    """Calendrier scolaire officiel (data.education.gouv.fr), mis en cache 1 jour."""
    today = dt.date.today()
    cached = _holiday_cache.get(zone)
    if cached and cached[0] == today:
        return cached[1]
    out: list[dict] = []
    try:
        url = "https://data.education.gouv.fr/api/explore/v2.1/catalog/datasets/fr-en-calendrier-scolaire/records"
        params = {
            "where": f'zones="{zone}" and end_date>="{today.isoformat()}"',
            "order_by": "start_date", "limit": 30,
        }
        resp = requests.get(url, params=params, timeout=8)
        resp.raise_for_status()
        seen = set()
        for r in resp.json().get("results", []):
            pop = (r.get("population") or "").lower()
            if pop and "enseignant" in pop and "élève" not in pop:
                continue
            start = (r.get("start_date") or "")[:10]
            end = (r.get("end_date") or "")[:10]
            key = (r.get("description"), start)
            if not start or key in seen:
                continue
            seen.add(key)
            # La date de début officielle est la veille au soir (fin des cours)
            s = dt.date.fromisoformat(start) + dt.timedelta(days=1)
            out.append({"name": r.get("description", "Vacances"), "start": s.isoformat(), "end": end})
    except Exception as exc:
        log.info("Calendrier scolaire officiel indisponible : %s", exc)
    _holiday_cache[zone] = (today, out)
    return out


def set_homework_done(user: User, homework_id: str, done: bool) -> bool:
    """Coche / décoche un devoir sur Pronote puis met à jour le cache."""
    cache = user.cache
    if not cache or not cache.data_json:
        return False
    data = json.loads(cache.data_json)
    found = False
    for h in data.get("homework", []):
        if h["id"] == homework_id:
            h["done"] = done
            found = True
    if not found:
        return False
    if user.pronote_method != "demo":
        with ps.user_lock(user.id):
            client = ps.get_client(user)
            today = dt.date.today()
            for h in client.homework(today - dt.timedelta(days=14), today + dt.timedelta(days=42)):
                if h.id == homework_id:
                    h.set_done(done)
                    break
    cache.data_json = json.dumps(data, ensure_ascii=False)
    db.session.commit()
    return True
