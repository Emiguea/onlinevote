from datetime import datetime
from flask_login import UserMixin
from extensions import db

class Admin(db.Model, UserMixin):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(128), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f'<Admin {self.username}>'

class VoteTopic(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=True)
    vote_type = db.Column(db.String(20), default='single')
    is_active = db.Column(db.Boolean, default=True)
    show_results = db.Column(db.Boolean, default=True)
    is_anonymous = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    start_time = db.Column(db.DateTime, nullable=True)
    end_time = db.Column(db.DateTime, nullable=True)
    
    options = db.relationship('VoteOption', backref='topic', lazy='dynamic', cascade='all, delete-orphan')
    records = db.relationship('VoteRecord', backref='topic', lazy='dynamic', cascade='all, delete-orphan')

    def __repr__(self):
        return f'<VoteTopic {self.title}>'

class VoteOption(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    topic_id = db.Column(db.Integer, db.ForeignKey('vote_topic.id'), nullable=False)
    content = db.Column(db.String(200), nullable=False)
    vote_count = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f'<VoteOption {self.content}>'

class VoteRecord(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    topic_id = db.Column(db.Integer, db.ForeignKey('vote_topic.id'), nullable=False)
    option_id = db.Column(db.Integer, db.ForeignKey('vote_option.id'), nullable=True)
    ip_address = db.Column(db.String(50), nullable=False)
    user_agent = db.Column(db.String(500), nullable=True)
    voted_at = db.Column(db.DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f'<VoteRecord IP: {self.ip_address} Topic: {self.topic_id}>'


