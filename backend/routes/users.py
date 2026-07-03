import logging
import sqlite3
from flask import Blueprint, request, jsonify, session
from db import connect_db, as_list
from helpers import hash_password, validate_user_data
from middleware import login_required, role_required, track_action

logger = logging.getLogger('vms.users')
users_bp = Blueprint('users', __name__)


@users_bp.route('/api/users', methods=['GET'])
@login_required
def fetch_employees():
    """grab the employee list (passwords excluded obviously)"""
    db = connect_db()
    users = as_list(db.execute(
        """SELECT id, username, full_name, email, phone, department,
                  role, is_active, created_at FROM users"""
    ).fetchall())
    db.close()
    return jsonify({'users': users})


@users_bp.route('/api/users', methods=['POST'])
@role_required('admin')
def register_employee():
    """admin-only: create a new staff account"""
    data = request.get_json()

    ok, err_msg = validate_user_data(data)
    if not ok:
        return jsonify({'error': err_msg}), 400

    db = connect_db()
    try:
        cursor = db.execute("""
            INSERT INTO users (username, password_hash, full_name, email,
                   phone, department, role)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            data['username'].strip(),
            hash_password(data['password']),
            data['full_name'].strip(),
            data['email'].strip(),
            data.get('phone'),
            data.get('department'),
            data['role']
        ))
        db.commit()
        uid = cursor.lastrowid
        track_action(session['user_id'], 'CREATE_USER', 'users', uid)
        db.close()

        logger.info(f"Created employee account: {data['username']} (role={data['role']})")
        return jsonify({'success': True, 'user_id': uid}), 201

    except sqlite3.IntegrityError:
        db.close()
        return jsonify({'error': 'Username or email already taken'}), 409

    except Exception as err:
        db.close()
        logger.error(f"Failed to create employee: {err}")
        return jsonify({'error': 'Could not create account'}), 500


@users_bp.route('/api/users/<int:user_id>', methods=['PUT'])
@role_required('admin')
def update_employee(user_id):
    """admin-only: edit an employee's info"""
    data = request.get_json()
    db = connect_db()

    try:
        db.execute("""
            UPDATE users SET full_name=?, email=?, phone=?,
                   department=?, role=?, is_active=?
            WHERE id=?
        """, (
            data.get('full_name'), data.get('email'),
            data.get('phone'), data.get('department'),
            data.get('role'), data.get('is_active', 1), user_id
        ))
        db.commit()
        db.close()

        logger.info(f"Updated employee id={user_id}")
        return jsonify({'success': True})

    except Exception as err:
        db.close()
        logger.error(f"Failed to update employee {user_id}: {err}")
        return jsonify({'error': 'Could not update employee'}), 500
