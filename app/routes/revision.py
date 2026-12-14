import datetime as dt
import json

from flask import Blueprint, jsonify, render_template, request
from flask_login import current_user, login_required

from ..extensions import db
from ..models import Card, Deck, Quiz, RevisionPlan
from ..services import ai
from ..services import analytics as an
from ..services.data import get_data
from .helpers import with_data

bp = Blueprint("revision", __name__, url_prefix="/revision")

LEITNER_DAYS = {1: 0, 2: 1, 3: 3, 4: 7, 5: 14}


@bp.route("/")
@with_data
def index(data, meta):
    user = current_user
    target = user.target_average
    plan_row = user.plans.order_by(RevisionPlan.id.desc()).first()
    plan = plan_row.plan if plan_row else an.simple_revision_plan(data, target)
    today = dt.date.today().isoformat()
    plan = [p for p in plan if p["date"] >= today]
    decks = user.decks.order_by(Deck.id.desc()).all()
    return render_template(
        "revision.html", data=data, meta=meta, target=target,
        improve=an.subjects_to_improve(data, target), tests=an.upcoming_tests(data, 30),
        decks=decks, quizzes=user.quizzes.order_by(Quiz.id.desc()).all(),
        plan=plan, plan_source=plan_row.source if plan_row else "auto",
        subjects=sorted({g["subject"] for g in data.get("grades", [])} | {l["subject"] for l in data.get("lessons", [])}),
        ai=ai.provider_status(), ai_used=ai.usage_today(user),
        due_count={d.id: sum(1 for c in d.cards if (c.next_review or dt.date.today()) <= dt.date.today()) for d in decks},
    )


@bp.route("/fiches/<int:deck_id>")
@login_required
def deck(deck_id):
    deck = Deck.query.filter_by(id=deck_id, user_id=current_user.id).first_or_404()
    return render_template("deck.html", deck=deck, cards=[c.to_dict() for c in deck.cards])


@bp.route("/quiz/<int:quiz_id>")
@login_required
def quiz(quiz_id):
    q = Quiz.query.filter_by(id=quiz_id, user_id=current_user.id).first_or_404()
    return render_template("quiz.html", quiz=q, questions=q.questions)


# ------------------------------ API ------------------------------ #
def _err(exc, code=400):
    return jsonify(error=str(exc)), code


@bp.post("/api/flashcards")
@login_required
def ai_flashcards():
    body = request.get_json(silent=True) or {}
    subject = body.get("subject", "")
    topic = (body.get("topic") or "").strip()[:200]
    if not subject:
        return _err("Choisis une matière.")
    data, _ = get_data(current_user)
    try:
        cards = ai.generate_flashcards(current_user, data or {}, subject, topic, int(body.get("count") or 10))
    except ai.AIError as exc:
        return _err(exc, 503)
    deck = Deck(user_id=current_user.id, subject=subject, source="ai",
                title=topic or f"Révisions {an.pretty_subject(subject)}")
    deck.cards = [Card(front=c["front"], back=c["back"]) for c in cards]
    db.session.add(deck)
    db.session.commit()
    return jsonify(id=deck.id, count=len(cards))


@bp.post("/api/decks")
@login_required
def create_deck():
    body = request.get_json(silent=True) or {}
    subject, title = body.get("subject", "").strip(), (body.get("title") or "").strip()
    if not subject or not title:
        return _err("Matière et titre requis.")
    deck = Deck(user_id=current_user.id, subject=subject, title=title[:200], source="manual")
    db.session.add(deck)
    db.session.commit()
    return jsonify(id=deck.id)


@bp.post("/api/decks/<int:deck_id>/cards")
@login_required
def add_card(deck_id):
    deck = Deck.query.filter_by(id=deck_id, user_id=current_user.id).first_or_404()
    body = request.get_json(silent=True) or {}
    front, back = (body.get("front") or "").strip(), (body.get("back") or "").strip()
    if not front or not back:
        return _err("Recto et verso requis.")
    card = Card(deck_id=deck.id, front=front[:2000], back=back[:2000])
    db.session.add(card)
    db.session.commit()
    return jsonify(card.to_dict()), 201


@bp.delete("/api/decks/<int:deck_id>")
@login_required
def delete_deck(deck_id):
    deck = Deck.query.filter_by(id=deck_id, user_id=current_user.id).first_or_404()
    db.session.delete(deck)
    db.session.commit()
    return jsonify(ok=True)


@bp.delete("/api/cards/<int:card_id>")
@login_required
def delete_card(card_id):
    card = Card.query.join(Deck).filter(Card.id == card_id, Deck.user_id == current_user.id).first_or_404()
    db.session.delete(card)
    db.session.commit()
    return jsonify(ok=True)


@bp.post("/api/cards/<int:card_id>/review")
@login_required
def review_card(card_id):
    """Système de Leitner : bonne réponse -> boîte suivante, erreur -> boîte 1."""
    card = Card.query.join(Deck).filter(Card.id == card_id, Deck.user_id == current_user.id).first_or_404()
    correct = bool((request.get_json(silent=True) or {}).get("correct"))
    card.box = min(5, (card.box or 1) + 1) if correct else 1
    card.next_review = dt.date.today() + dt.timedelta(days=LEITNER_DAYS[card.box])
    db.session.commit()
    return jsonify(card.to_dict())


@bp.post("/api/quiz")
@login_required
def ai_quiz():
    body = request.get_json(silent=True) or {}
    subject = body.get("subject", "")
    topic = (body.get("topic") or "").strip()[:200]
    if not subject:
        return _err("Choisis une matière.")
    data, _ = get_data(current_user)
    try:
        questions = ai.generate_quiz(current_user, data or {}, subject, topic, int(body.get("count") or 8))
    except ai.AIError as exc:
        return _err(exc, 503)
    q = Quiz(user_id=current_user.id, subject=subject, title=topic or f"Quiz {an.pretty_subject(subject)}",
             questions_json=json.dumps(questions, ensure_ascii=False))
    db.session.add(q)
    db.session.commit()
    return jsonify(id=q.id)


@bp.post("/api/quiz/<int:quiz_id>/score")
@login_required
def quiz_score(quiz_id):
    q = Quiz.query.filter_by(id=quiz_id, user_id=current_user.id).first_or_404()
    try:
        score = int((request.get_json(silent=True) or {}).get("score"))
    except (TypeError, ValueError):
        return _err("Score invalide.")
    q.best_score = max(q.best_score or 0, score)
    db.session.commit()
    return jsonify(best=q.best_score)


@bp.delete("/api/quiz/<int:quiz_id>")
@login_required
def delete_quiz(quiz_id):
    q = Quiz.query.filter_by(id=quiz_id, user_id=current_user.id).first_or_404()
    db.session.delete(q)
    db.session.commit()
    return jsonify(ok=True)


@bp.post("/api/plan")
@login_required
def make_plan():
    body = request.get_json(silent=True) or {}
    data, _ = get_data(current_user)
    data = data or {}
    days = max(3, min(14, int(body.get("days") or 7)))
    if body.get("mode") == "simple":
        plan, source = an.simple_revision_plan(data, current_user.target_average, days), "auto"
    else:
        try:
            plan, source = ai.generate_plan(current_user, data, days), "ai"
        except ai.AIError as exc:
            return _err(exc, 503)
    current_user.plans.delete()
    db.session.add(RevisionPlan(user_id=current_user.id, plan_json=json.dumps(plan, ensure_ascii=False), source=source))
    db.session.commit()
    return jsonify(ok=True)
