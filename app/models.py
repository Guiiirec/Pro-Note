import json
from datetime import datetime, date

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from .extensions import db

# Widgets de l'accueil (ordre par défaut) — personnalisables par l'élève
HOME_WIDGETS = {
    "average": "Moyenne générale",
    "shortcuts": "Raccourcis",
    "today": "Programme du jour",
    "homework": "Travail à faire",
    "grades": "Dernières notes",
    "holidays": "Prochaines vacances",
    "memos": "À retenir",
    "week": "Bilan de la semaine",
}

# Encres proposées (contraste ≥ 4.5:1 sur fond blanc)
ACCENTS = {
    "#2348a8": "Encre bleue",
    "#1d6b4f": "Vert sapin",
    "#9a3412": "Brique",
    "#6d28d9": "Violet",
    "#0f5f6e": "Pétrole",
    "#262626": "Graphite",
}

DEFAULT_SETTINGS = {
    "widgets": list(HOME_WIDGETS.keys()),  # visibles, dans l'ordre
    "grades_count": 8,  # nombre de cartes de notes sur l'accueil
    "homework_days": 7,  # horizon du travail à faire (jours)
    "glow": True,  # carte de la moyenne colorée selon l'objectif
    "compact": False,  # mode compact
    "accent": "#2348a8",
}


class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    display_name = db.Column(db.String(80), nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    target_average = db.Column(db.Float, default=14.0)
    holiday_zone = db.Column(db.String(20), default="Zone A")

    # Connexion Pronote : direct | ent | qrcode | demo
    pronote_method = db.Column(db.String(20))
    pronote_url = db.Column(db.String(500))
    pronote_username = db.Column(db.String(255))
    pronote_secret_enc = db.Column(db.Text)  # mot de passe ou jeton, chiffré
    pronote_ent = db.Column(db.String(80))
    pronote_uuid = db.Column(db.String(80))
    pronote_client_id = db.Column(db.String(255))

    settings_json = db.Column(db.Text, default="{}")

    memos = db.relationship("Memo", backref="user", cascade="all, delete-orphan", lazy="dynamic")
    decks = db.relationship("Deck", backref="user", cascade="all, delete-orphan", lazy="dynamic")
    quizzes = db.relationship("Quiz", backref="user", cascade="all, delete-orphan", lazy="dynamic")
    plans = db.relationship("RevisionPlan", backref="user", cascade="all, delete-orphan", lazy="dynamic")
    cache = db.relationship("PronoteCache", backref="user", uselist=False, cascade="all, delete-orphan")
    ai_usage = db.relationship("AIUsage", backref="user", cascade="all, delete-orphan", lazy="dynamic")

    def set_password(self, pw):
        self.password_hash = generate_password_hash(pw)

    def check_password(self, pw):
        return check_password_hash(self.password_hash, pw)

    @property
    def settings(self) -> dict:
        try:
            data = json.loads(self.settings_json or "{}")
        except ValueError:
            data = {}
        merged = dict(DEFAULT_SETTINGS)
        merged.update(data)
        merged["widgets"] = [w for w in merged["widgets"] if w in HOME_WIDGETS]
        if merged.get("accent") not in ACCENTS:
            merged["accent"] = DEFAULT_SETTINGS["accent"]
        return merged

    @settings.setter
    def settings(self, value: dict):
        self.settings_json = json.dumps(value)

    @property
    def pronote_configured(self) -> bool:
        return bool(self.pronote_method)


class PronoteCache(db.Model):
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), primary_key=True)
    data_json = db.Column(db.Text)
    fetched_at = db.Column(db.DateTime)
    last_error = db.Column(db.Text)


class Memo(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    text = db.Column(db.String(500), nullable=False)
    color = db.Column(db.String(20), default="yellow")
    due = db.Column(db.Date)
    done = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {"id": self.id, "text": self.text, "color": self.color,
                "due": self.due.isoformat() if self.due else None, "done": self.done}


class Deck(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    subject = db.Column(db.String(120), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    source = db.Column(db.String(20), default="manual")  # manual | ai
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    cards = db.relationship("Card", backref="deck", cascade="all, delete-orphan",
                            order_by="Card.id")


class Card(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    deck_id = db.Column(db.Integer, db.ForeignKey("deck.id"), nullable=False)
    front = db.Column(db.Text, nullable=False)
    back = db.Column(db.Text, nullable=False)
    box = db.Column(db.Integer, default=1)  # Leitner 1..5
    next_review = db.Column(db.Date, default=date.today)

    def to_dict(self):
        return {"id": self.id, "front": self.front, "back": self.back, "box": self.box,
                "due": (self.next_review or date.today()) <= date.today()}


class Quiz(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    subject = db.Column(db.String(120), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    questions_json = db.Column(db.Text, nullable=False)
    best_score = db.Column(db.Integer)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    @property
    def questions(self):
        return json.loads(self.questions_json)


class RevisionPlan(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    plan_json = db.Column(db.Text, nullable=False)
    source = db.Column(db.String(20), default="auto")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    @property
    def plan(self):
        return json.loads(self.plan_json)


class AIUsage(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    day = db.Column(db.Date, nullable=False, default=date.today)
    count = db.Column(db.Integer, default=0)
