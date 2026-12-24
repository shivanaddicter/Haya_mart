"""Flask extensions instantiated centrally to prevent circular imports."""

from flask_login import LoginManager
from flask_sqlalchemy import SQLAlchemy
from flask_wtf.csrf import CSRFProtect

db = SQLAlchemy()
login_manager = LoginManager()
csrf = CSRFProtect()

login_manager.login_view = "auth.login"
login_manager.login_message = "Please sign in to access this page."
login_manager.login_message_category = "warning"
# Use "basic" so multi-POP/serverless edge proxy header shifts do not drop valid logins
login_manager.session_protection = "basic"

