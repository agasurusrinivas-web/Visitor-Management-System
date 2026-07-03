import logging
from flask import Blueprint, request, jsonify, session
from db import connect_db, as_dict
from helpers import check_password
from middleware import login_required, track_action

logger = logging.getLogger('vms.auth')
auth_bp = Blueprint('auth', __name__)


@auth_bp.route('/api/auth/login', methods=['POST'])
def login():
    data = request.get_json()
    username = (data.get('username') or '').strip()
    password = data.get('password') or ''

    if not username or not password:
        return jsonify({'error': 'Username and password are required'}), 400

    logger.info(f"Login attempt: {username}")

    try:
        db = connect_db()
        user = as_dict(db.execute(
            "SELECT * FROM users WHERE username = ? AND is_active = 1", (username,)
        ).fetchone())
        db.close()
    except Exception as err:
        logger.error(f"DB error during login: {err}")
        return jsonify({'error': 'Something went wrong'}), 500

    if not user:
        logger.info(f"Login failed — no active account for '{username}'")
        return jsonify({'error': 'Invalid credentials'}), 401

    if not check_password(password, user['password_hash']):
        logger.info(f"Login failed — wrong password for '{username}'")
        return jsonify({'error': 'Invalid credentials'}), 401

    # save user info into session cookie
    session['user_id'] = user['id']
    session['username'] = user['username']
    session['role'] = user['role']
    session['full_name'] = user['full_name']

    track_action(user['id'], 'LOGIN')
    logger.info(f"Login OK: {username} ({user['role']})")

    return jsonify({
        'success': True,
        'user': {
            'id': user['id'],
            'username': user['username'],
            'full_name': user['full_name'],
            'email': user['email'],
            'role': user['role'],
            'department': user['department']
        }
    })


@auth_bp.route('/api/auth/logout', methods=['POST'])
@login_required
def logout():
    track_action(session.get('user_id'), 'LOGOUT')
    username = session.get('username', '?')
    session.clear()
    logger.info(f"Logged out: {username}")
    return jsonify({'success': True, 'message': 'Logged out'})


@auth_bp.route('/api/auth/me', methods=['GET'])
def who_am_i():
    """quick check — is the user currently logged in?
    the frontend calls this on every page load to decide
    whether to show the dashboard or redirect to login."""
    if 'user_id' not in session:
        return jsonify({'authenticated': False}), 401
    return jsonify({
        'authenticated': True,
        'user': {
            'id': session['user_id'],
            'username': session['username'],
            'full_name': session['full_name'],
            'role': session['role']
        }
    })
