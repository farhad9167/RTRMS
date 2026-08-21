import os
import logging
from flask import Flask, render_template, jsonify, request
from dotenv import load_dotenv
from models import db

load_dotenv()

BASE_DIR = os.path.abspath(os.path.dirname(__file__))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.FileHandler(os.path.join(BASE_DIR, "app.log")),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger("rtrms")


def create_app():
    app = Flask(__name__)
    app.secret_key = os.environ.get("FLASK_SECRET_KEY", "dev_only_change_me")

    app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///" + os.path.join(BASE_DIR, "rtrms_saas.db")
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

    app.config["UPLOAD_FOLDER"] = os.path.join(BASE_DIR, "static", "images", "food")
    app.config["UPLOAD_FOLDER_HD"] = os.path.join(BASE_DIR, "static", "images", "food_hd")
    app.config["BG_FOLDER"] = os.path.join(BASE_DIR, "static", "images", "bg")
    app.config["QR_FOLDER"] = os.path.join(BASE_DIR, "static", "images", "qr")
    app.config["BACKUP_FOLDER"] = os.path.join(BASE_DIR, "backups")
    for folder_key in ["UPLOAD_FOLDER", "UPLOAD_FOLDER_HD", "BG_FOLDER", "QR_FOLDER", "BACKUP_FOLDER"]:
        os.makedirs(app.config[folder_key], exist_ok=True)

    app.config["GOOGLE_CLIENT_ID"] = os.environ.get("GOOGLE_CLIENT_ID")
    app.config["GOOGLE_CLIENT_SECRET"] = os.environ.get("GOOGLE_CLIENT_SECRET")
    app.config["SUPERADMIN_USERNAME"] = os.environ.get("SUPERADMIN_USERNAME")
    app.config["SUPERADMIN_PASSWORD"] = os.environ.get("SUPERADMIN_PASSWORD")
    app.config["PUBLIC_URL"] = os.environ.get("PUBLIC_URL", "http://127.0.0.1:5000")

    db.init_app(app)

    from oauth import init_oauth
    init_oauth(app)

    from blueprints.customer import customer_bp
    from blueprints.owner import owner_bp
    from blueprints.superadmin import superadmin_bp
    from blueprints.public import public_bp

    app.register_blueprint(customer_bp)
    app.register_blueprint(owner_bp, url_prefix="/owner")
    app.register_blueprint(superadmin_bp, url_prefix="/superadmin")
    app.register_blueprint(public_bp)

    with app.app_context():
        db.create_all()

    # ---------- Resilience: one crashing request never brings down the app ----------
    # Flask/WSGI already isolates each request in its own thread/worker — an
    # unhandled exception in one visitor's request does not stop the server
    # from serving everyone else. These handlers just make sure that instead of
    # a raw traceback, people see a normal page, and every failure gets logged
    # so it can be fixed without anyone being locked out of the whole system.

    @app.errorhandler(404)
    def handle_404(e):
        return render_template("error.html", code=404,
                                message="Page not found."), 404

    @app.errorhandler(500)
    def handle_500(e):
        logger.exception("Unhandled server error on %s %s", request.method, request.path)
        db.session.rollback()  # never leave a half-committed transaction hanging
        if request.is_json:
            return jsonify({"success": False, "error": "server_error"}), 500
        return render_template("error.html", code=500,
                                message="Something went wrong on our side. Please try again."), 500

    @app.errorhandler(Exception)
    def handle_uncaught(e):
        logger.exception("Uncaught exception on %s %s", request.method, request.path)
        db.session.rollback()
        if request.is_json:
            return jsonify({"success": False, "error": "server_error"}), 500
        return render_template("error.html", code=500,
                                message="Something went wrong on our side. Please try again."), 500

    return app


if __name__ == "__main__":
    app = create_app()
    debug_mode = os.environ.get("FLASK_DEBUG", "false").lower() == "true"
    app.run(host="0.0.0.0", port=5000, debug=debug_mode)
