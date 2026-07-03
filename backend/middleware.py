import json
import logging
from functools import wraps
from flask import session, request, jsonify
from db import connect_db

logger = logging.getLogger('vms.auth')


def login_required(f):
    """kick out anyone who isn't logged in"""
    @wraps(f)
    def wrapper(*args, **kwargs):
        if 'user_id' not in session:
            logger.warning(f"Blocked unauthenticated request to {request.path}")
            return jsonify({'error': 'Unauthorized', 'message': 'Please login first'}), 401
        return f(*args, **kwargs)
    return wrapper


def role_required(*roles):
    """restrict endpoint to specific user roles.
    employees with custom sub-roles (hr, professor, etc.) are
    treated as 'employee' for permission checks."""
    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            if 'user_id' not in session:
                return jsonify({'error': 'Unauthorized'}), 401

            user_role = session.get('role', '')

            # map sub-roles like 'hr', 'professor' etc to the base 'employee' group
            effective = user_role if user_role in ('admin', 'security') else 'employee'

            if effective not in roles and user_role not in roles:
                logger.warning(f"Permission denied: {user_role} tried to access {request.path}")
                return jsonify({'error': 'Forbidden', 'message': 'Insufficient permissions'}), 403
            return f(*args, **kwargs)
        return wrapper
    return decorator


def track_action(user_id, action, table=None, record_id=None,
                 old_data=None, new_data=None):
    """write an entry to the audit_logs table.
    wraps everything in try/except so a logging failure
    never breaks the actual operation."""
    try:
        db = connect_db()
        db.execute(
            """INSERT INTO audit_logs
               (user_id, action, table_name, record_id, old_values, new_values, ip_address)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (user_id, action, table, record_id,
             json.dumps(old_data) if old_data else None,
             json.dumps(new_data) if new_data else None,
             request.remote_addr)
        )
        db.commit()
        db.close()
    except Exception as err:
        logger.error(f"Failed to write audit log: {err}")
