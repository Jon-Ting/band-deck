import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))  # DON'T CHANGE THIS !!!

from flask import Flask, jsonify, send_from_directory

from src.auth import init_auth
from src.routes.api import api_bp

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

HEALTHZ_PATH = '/healthz'

# Create Flask app
app = Flask(__name__)

# Register blueprints - IMPORTANT: Register after all routes are defined in api.py
app.register_blueprint(api_bp, url_prefix='/api')

# Protect the app when a password is configured. The Docker image requires a
# password; local development stays open unless BAND_DECK_PASSWORD is set.
init_auth(app, public_paths={HEALTHZ_PATH})


# Serve static files
@app.route('/')
def index():
    return send_from_directory('static', 'index.html')


@app.route('/static/<path:path>')
def serve_static(path):
    return send_from_directory('static', path)


@app.route(HEALTHZ_PATH)
def healthz():
    """Unauthenticated liveness probe for Railway and container checks."""
    return jsonify({"status": "ok"})


# Error handlers
@app.errorhandler(404)
def not_found(e):
    return jsonify({"error": "Resource not found"}), 404


@app.errorhandler(500)
def server_error(e):
    return jsonify({"error": "Internal server error"}), 500


if __name__ == '__main__':
    port = int(os.environ.get('PORT') or 5000)
    debug = os.environ.get('FLASK_DEBUG', '').strip().lower() in {'1', 'true', 'yes', 'on'}
    app.run(host='0.0.0.0', port=port, debug=debug)
