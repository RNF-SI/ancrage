from config import Config
from flask import Flask
from models.models import db
from routes import bp
from flask_migrate import Migrate
from flask_cors import CORS
from extensions import mail 

def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    mail.init_app(app)
    migrate = Migrate(app, db)
    migrate.init_app(app, db)
    db.init_app(app)

    # L'authentification ne passe plus par un cookie de session mais par un
    # jeton Keycloak en Authorization: Bearer (cf. auth.py).
    CORS(app,
     origins=[app.config["DOMAIN_FRONT"]],
     allow_headers=["Content-Type", "Authorization"]
    )

    app.register_blueprint(bp)

    return app
