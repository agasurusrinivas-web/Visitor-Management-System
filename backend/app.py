import logging
from flask import Flask, send_from_directory
from flask_cors import CORS

from config import SECRET_KEY, setup_logging
from db import run_migrations
from routes import all_blueprints

# --- logging ---
setup_logging()
logger = logging.getLogger('vms')

# --- flask app ---
app = Flask(__name__, static_folder='../frontend', static_url_path='')
app.secret_key = SECRET_KEY
CORS(app, supports_credentials=True)

# wire up all the route blueprints
for bp in all_blueprints:
    app.register_blueprint(bp)


# --- static file serving (frontend) ---

@app.route('/')
def serve_index():
    return send_from_directory('../frontend', 'index.html')


@app.route('/<path:path>')
def serve_static(path):
    try:
        return send_from_directory('../frontend', path)
    except Exception:
        return send_from_directory('../frontend', 'index.html')


# --- global error handlers ---

@app.errorhandler(404)
def not_found(e):
    return {'error': 'Not found'}, 404


@app.errorhandler(500)
def server_error(e):
    logger.error(f"Unhandled error: {e}")
    return {'error': 'Internal server error'}, 500


# --- run ---

if __name__ == '__main__':
    run_migrations()
    logger.info("Starting VMS server on http://localhost:5000")
    app.run(debug=True, host='0.0.0.0', port=5000)
