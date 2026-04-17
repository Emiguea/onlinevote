import os

basedir = os.path.abspath(os.path.dirname(__file__))

class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'onlinevote-secret-key-2024'
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL') or \
        'sqlite:///' + os.path.join(basedir, 'votes.db')
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    VOTE_LIMIT_PER_IP = 1
    CAPTCHA_ENABLED = True
    FLASK_ADMIN_PASSWORD = os.environ.get('ADMIN_PASSWORD') or 'admin123'
