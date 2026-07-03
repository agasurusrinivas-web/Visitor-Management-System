import sqlite3
import logging
from config import DB_PATH, SCHEMA_PATH

logger = logging.getLogger('vms.db')


def connect_db():
    """open a connection to the sqlite database and turn on foreign keys"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def run_migrations():
    """create tables from schema.sql if they don't already exist.
    called once when the server boots up."""
    logger.info("Checking database tables...")
    try:
        conn = connect_db()
        with open(SCHEMA_PATH, 'r') as f:
            conn.executescript(f.read())
        conn.commit()
        conn.close()
        logger.info("Database ready")
    except sqlite3.Error as err:
        logger.error(f"Migration failed: {err}")
        raise


# --- row conversion shortcuts ---

def as_dict(row):
    """sqlite Row -> plain dict, or None if row is None"""
    if row is None:
        return None
    return dict(row)


def as_list(rows):
    """list of sqlite Rows -> list of dicts"""
    return [dict(r) for r in rows]
