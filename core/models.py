from . import db, login_manager
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(64), index=True, unique=True, nullable=False)
    password_hash = db.Column(db.String(128))
    role = db.Column(db.String(10), default='player')  # 'admin', 'player'
    is_approved = db.Column(db.Boolean, default=False)
    team_name = db.Column(db.String(100))
    phone_number = db.Column(db.String(20))
    payment_proof = db.Column(db.String(200)) # File path to screenshot
    amount_paid = db.Column(db.Float, default=0.0)
    league_tier = db.Column(db.String(20), default='Elite') # 'Elite' or 'Pro'
    is_disqualified = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    # Relationships
    home_matches = db.relationship('Match', foreign_keys='Match.home_player_id', backref='home_player', lazy='dynamic', cascade="all, delete-orphan")
    away_matches = db.relationship('Match', foreign_keys='Match.away_player_id', backref='away_player', lazy='dynamic', cascade="all, delete-orphan")
    season_stats = db.relationship('PlayerSeasonStats', backref='player', lazy='dynamic', cascade="all, delete-orphan")

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

@login_manager.user_loader
def load_user(id):
    return User.query.get(int(id))

class Season(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    league_tier = db.Column(db.String(20), default='Elite') # 'Elite' or 'Pro'
    is_active = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    matches = db.relationship('Match', backref='season', lazy='dynamic')
    player_stats = db.relationship('PlayerSeasonStats', backref='season', lazy='dynamic')

class Match(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    season_id = db.Column(db.Integer, db.ForeignKey('season.id'), nullable=False)
    home_player_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    away_player_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    home_score = db.Column(db.Integer, default=0)
    away_score = db.Column(db.Integer, default=0)
    match_date = db.Column(db.Date)
    played = db.Column(db.Boolean, default=False)
    is_verified = db.Column(db.Boolean, default=False)
    result_proof = db.Column(db.String(200)) # File path to result screenshot
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class PlayerSeasonStats(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    season_id = db.Column(db.Integer, db.ForeignKey('season.id'), nullable=False)
    played = db.Column(db.Integer, default=0)
    wins = db.Column(db.Integer, default=0)
    draws = db.Column(db.Integer, default=0)
    losses = db.Column(db.Integer, default=0)
    gf = db.Column(db.Integer, default=0)
    ga = db.Column(db.Integer, default=0)
    gd = db.Column(db.Integer, default=0)
    points = db.Column(db.Integer, default=0)
