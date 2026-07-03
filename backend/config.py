import os
import secrets
import logging

# --- paths ---
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, '..', 'database', 'vms.db')
SCHEMA_PATH = os.path.join(BASE_DIR, '..', 'database', 'schema.sql')
UPLOAD_DIR = os.path.join(BASE_DIR, '..', 'uploads')

# make sure the uploads folder exists on startup
os.makedirs(UPLOAD_DIR, exist_ok=True)

# flask secret — regenerated each time the server restarts
# (sessions expire on restart, which is fine for this scale)
SECRET_KEY = secrets.token_hex(32)

# --- logging setup ---
LOG_FORMAT = '%(asctime)s [%(levelname)s] %(name)s: %(message)s'
LOG_DATEFMT = '%Y-%m-%d %H:%M:%S'

def setup_logging(level=logging.DEBUG):
    logging.basicConfig(
        level=level,
        format=LOG_FORMAT,
        datefmt=LOG_DATEFMT,
    )
    # quiet down werkzeug's request spam unless something breaks
    logging.getLogger('werkzeug').setLevel(logging.WARNING)
