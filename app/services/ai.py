"""Génération IA (flashcards, quiz, planning).

Deux moteurs :
  * « local »  : un modèle qui tourne sur le VPS derrière une API compatible OpenAI
                 (Ollama : http://127.0.0.1:11434/v1, ou llama.cpp server : http://127.0.0.1:8080/v1)
  * « gemini » : l'API Google Gemini avec une clé unique côté serveur.
AI_PROVIDER=auto essaie le modèle local puis bascule sur Gemini en cas d'échec.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import re
import threading

import requests
from flask import current_app

from ..extensions import db
from ..models import AIUsage
from . import analytics as an

log = logging.getLogger(__name__)
# Un seul appel au modèle local à la fois (CPU / RAM limités sur le VPS)
_local_slot = threading.Semaphore(1)


class AIError(Exception):
    pass


SYSTEM = ("Tu es un professeur particulier bienveillant pour un élève de collège/lycée français. "
          "Tu réponds UNIQUEMENT avec du JSON valide, sans texte autour, en français.")


# --------------------------------------------------------------------------- #
# Fournisseurs
# --------------------------------------------------------------------------- #
def _extract_json(text: str):
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S).strip()
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    try:
        return json.loads(text)
    except ValueError:
        m = re.search(r"(\{.*\}|\[.*\])", text, flags=re.S)
        if m:
            try:
                return json.loads(m.group(1))
            except ValueError:
                pass
    raise AIError("La réponse de l'IA n'est pas exploitable, réessaie.")


def _call_local(prompt: str) -> str:
    cfg = current_app.config
    url = cfg["LOCAL_LLM_URL"].rstrip("/") + "/chat/completions"
    body = {
        "model": cfg["LOCAL_LLM_MODEL"],
        "messages": [{"role": "system", "content": SYSTEM},
                     {"role": "user", "content": prompt + "\n/no_think"}],
        "temperature": 0.4,
        "response_format": {"type": "json_object"},
        "stream": False,
    }
    if not _local_slot.acquire(timeout=cfg["LOCAL_LLM_TIMEOUT"]):
        raise AIError("Le modèle local est occupé, réessaie dans un instant.")
    try:
        resp = requests.post(url, json=body, timeout=cfg["LOCAL_LLM_TIMEOUT"])
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"]
    except requests.RequestException as exc:
        raise AIError(f"Modèle local injoignable ({type(exc).__name__}).") from exc
    finally:
        _local_slot.release()


def _call_gemini(prompt: str) -> str:
    cfg = current_app.config
    key = cfg["GEMINI_API_KEY"]
    if not key:
        raise AIError("Aucune clé Gemini n'est configurée sur le serveur.")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{cfg['GEMINI_MODEL']}:generateContent"
    body = {
        "systemInstruction": {"parts": [{"text": SYSTEM}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.4, "responseMimeType": "application/json"},
    }
    try:
        resp = requests.post(url, json=body, headers={"x-goog-api-key": key}, timeout=90)
        resp.raise_for_status()
        parts = resp.json()["candidates"][0]["content"]["parts"]
        return "".join(p.get("text", "") for p in parts)
    except requests.RequestException as exc:
        raise AIError(f"Gemini injoignable ({type(exc).__name__}).") from exc
    except (KeyError, IndexError) as exc:
        raise AIError("Gemini n'a pas renvoyé de réponse (contenu filtré ?).") from exc


def provider_status() -> dict:
    cfg = current_app.config
    return {"provider": cfg["AI_PROVIDER"], "gemini": bool(cfg["GEMINI_API_KEY"]),
            "local_model": cfg["LOCAL_LLM_MODEL"], "limit": cfg["AI_DAILY_LIMIT"]}


def _ask(prompt: str):
    provider = current_app.config["AI_PROVIDER"]
    order = {"local": [_call_local], "gemini": [_call_gemini]}.get(provider, [_call_local, _call_gemini])
    errors = []
    for fn in order:
        try:
            return _extract_json(fn(prompt))
        except AIError as exc:
            log.warning("IA %s : %s", fn.__name__, exc)
            errors.append(str(exc))
    raise AIError(" / ".join(errors) or "Aucun moteur IA disponible.")


# --------------------------------------------------------------------------- #
# Quota
# --------------------------------------------------------------------------- #
def usage_today(user) -> int:
    row = user.ai_usage.filter_by(day=dt.date.today()).first()
    return row.count if row else 0


def _consume(user):
    limit = current_app.config["AI_DAILY_LIMIT"]
    row = user.ai_usage.filter_by(day=dt.date.today()).first()
    if row is None:
        row = AIUsage(user_id=user.id, day=dt.date.today(), count=0)
        db.session.add(row)
    if row.count >= limit:
        raise AIError(f"Limite quotidienne atteinte ({limit} générations). Reviens demain !")
    row.count += 1
    db.session.commit()


# --------------------------------------------------------------------------- #
# Contexte élève
# --------------------------------------------------------------------------- #
def subject_context(data, subject: str, max_chars: int = 3500) -> str:
    lines = []
    for l in sorted(an.visible_lessons(data.get("lessons", [])), key=lambda x: x["start"], reverse=True):
        c = l.get("content")
        if l["subject"] == subject and c:
            lines.append(f"- Séance du {l['start'][:10]} : {c.get('title', '')}. {c.get('description', '')}")
    for h in data.get("homework", []):
        if h["subject"] == subject:
            lines.append(f"- Devoir pour le {h['date'][:10]} : {h['description']}")
    for g in data.get("grades", []):
        if g["subject"] == subject and g.get("comment"):
            lines.append(f"- Note {g['raw']}/{g['out_of']:g} : {g['comment']}")
    return "\n".join(lines)[:max_chars]


# --------------------------------------------------------------------------- #
# Tâches
# --------------------------------------------------------------------------- #
def generate_flashcards(user, data, subject: str, topic: str, count: int = 10) -> list[dict]:
    _consume(user)
    ctx = subject_context(data, subject)
    prompt = (
        f"Matière : {an.pretty_subject(subject)}\nThème demandé : {topic or 'le chapitre en cours'}\n"
        f"Contenu des cours récents de l'élève (cahier de textes Pronote) :\n{ctx or '(aucun)'}\n\n"
        f"Crée {count} flashcards de révision précises et utiles pour un contrôle. "
        "Recto : une question courte ou une notion. Verso : la réponse concise (1 à 3 phrases, formules si besoin).\n"
        'Format : {"cards": [{"front": "...", "back": "..."}]}'
    )
    out = _ask(prompt)
    cards = out.get("cards", out) if isinstance(out, dict) else out
    clean = [{"front": str(c.get("front", "")).strip(), "back": str(c.get("back", "")).strip()}
             for c in cards if isinstance(c, dict) and c.get("front") and c.get("back")]
    if not clean:
        raise AIError("L'IA n'a généré aucune carte, réessaie avec un thème plus précis.")
    return clean[:30]


def generate_quiz(user, data, subject: str, topic: str, count: int = 8) -> list[dict]:
    _consume(user)
    ctx = subject_context(data, subject)
    prompt = (
        f"Matière : {an.pretty_subject(subject)}\nThème : {topic or 'le chapitre en cours'}\n"
        f"Contenu des cours récents :\n{ctx or '(aucun)'}\n\n"
        f"Crée un QCM d'entraînement de {count} questions de difficulté progressive, niveau contrôle. "
        "Chaque question a 4 propositions et une seule bonne réponse, avec une explication courte.\n"
        'Format : {"questions": [{"question": "...", "choices": ["A", "B", "C", "D"], "answer": 0, "explanation": "..."}]} '
        "(answer = index 0-3 de la bonne réponse)"
    )
    out = _ask(prompt)
    qs = out.get("questions", out) if isinstance(out, dict) else out
    clean = []
    for q in qs if isinstance(qs, list) else []:
        try:
            choices = [str(c) for c in q["choices"]][:4]
            ans = int(q["answer"])
            if len(choices) >= 2 and 0 <= ans < len(choices):
                clean.append({"question": str(q["question"]), "choices": choices, "answer": ans,
                              "explanation": str(q.get("explanation", ""))})
        except (KeyError, TypeError, ValueError):
            continue
    if not clean:
        raise AIError("L'IA n'a généré aucune question valide, réessaie.")
    return clean


def generate_plan(user, data, days: int = 7) -> list[dict]:
    _consume(user)
    target = user.target_average or 14
    today = dt.date.today()
    tests = an.upcoming_tests(data, days=21)
    weak = an.subjects_to_improve(data, target)
    hw = an.upcoming_homework(data, days=days)
    busy = {}
    for i in range(days):
        day = today + dt.timedelta(days=i)
        ls = [l for l in an.lessons_on(data, day) if not l["cancelled"]]
        busy[day.isoformat()] = f"{len(ls)} cours" + (f", fin à {ls[-1]['hend']}" if ls else "")
    prompt = (
        f"Aujourd'hui : {an.fr_date(today)} ({today.isoformat()}). Objectif de moyenne : {target}/20.\n"
        "Contrôles à venir :\n" + ("\n".join(f"- {t['date']} {t['label']} : {t['description']}" for t in tests) or "(aucun)") +
        "\nMoyennes par matière (écart à l'objectif) :\n" +
        "\n".join(f"- {r['label']} : {r['student']} (écart {r['gap']:+})" for r in weak) +
        "\nDevoirs à rendre :\n" + ("\n".join(f"- {h['date'][:10]} {h['label']} : {h['description'][:120]}" for h in hw) or "(aucun)") +
        "\nCharge de cours par jour : " + json.dumps(busy, ensure_ascii=False) +
        f"\n\nConstruis un planning de révision réaliste sur {days} jours (à partir d'aujourd'hui), 30 à 90 min par jour selon la charge, "
        "en priorisant les contrôles proches puis les matières sous l'objectif. Tâches concrètes (quoi faire exactement).\n"
        'Format : {"days": [{"date": "AAAA-MM-JJ", "tasks": [{"subject": "...", "task": "...", "minutes": 30, "priority": "haute|moyenne|basse"}]}]}'
    )
    out = _ask(prompt)
    days_out = out.get("days", out) if isinstance(out, dict) else out
    plan = []
    for item in days_out if isinstance(days_out, list) else []:
        try:
            day = dt.date.fromisoformat(str(item["date"])[:10])
        except (KeyError, ValueError):
            continue
        tasks = [{"subject": str(t.get("subject", "")), "task": str(t.get("task", "")),
                  "minutes": int(t.get("minutes", 30) or 30), "priority": str(t.get("priority", "moyenne"))}
                 for t in item.get("tasks", []) if isinstance(t, dict) and t.get("task")]
        plan.append({"date": day.isoformat(), "label": an.fr_date(day), "tasks": tasks})
    if not plan:
        raise AIError("L'IA n'a pas produit de planning exploitable, réessaie.")
    return sorted(plan, key=lambda p: p["date"])
