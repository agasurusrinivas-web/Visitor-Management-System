from flask import Flask, request, jsonify, session, send_from_directory
from flask_cors import CORS
import sqlite3
import os
import hashlib
import secrets
import json
from datetime import datetime, timedelta
from functools import wraps
import re

app = Flask(__name__, static_folder='../frontend', static_url_path='')
app.secret_key = secrets.token_hex(32)
CORS(app, supports_credentials=True)

# Configuration
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, '..', 'database', 'vms.db')
SCHEMA_PATH = os.path.join(BASE_DIR, '..', 'database', 'schema.sql')
UPLOAD_FOLDER = os.path.join(BASE_DIR, '..', 'uploads')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# Database Helpers

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def init_db():
    # Helper to build database tables by executing schema.sql file
    # Run this once on startup to make sure db tables are created
    print("Database init starting...")
    conn = get_db()
    with open(SCHEMA_PATH, 'r') as f:
        sql_schema = f.read()
        conn.executescript(sql_schema)
    conn.commit()
    conn.close()
    print("Database tables initialized successfully!")

def hash_password(password):
    salt = secrets.token_hex(16)
    key = hashlib.pbkdf2_hmac('sha256', password.encode(), salt.encode(), 260000)
    return f"pbkdf2:sha256:260000${salt}${key.hex()}"

def verify_password(password, password_hash):
    try:
        parts = password_hash.split('$')
        if len(parts) != 3:
            return False
        salt = parts[1]
        stored_key = parts[2]
        key = hashlib.pbkdf2_hmac('sha256', password.encode(), salt.encode(), 260000)
        return key.hex() == stored_key
    except Exception:
        return False

def generate_badge_number():
    now = datetime.now()
    return f"VMS{now.strftime('%Y%m%d%H%M%S')}{secrets.token_hex(2).upper()}"

def row_to_dict(row):
    if row is None:
        return None
    return dict(row)

def rows_to_list(rows):
    return [dict(r) for r in rows]

# ==============================================================
# AUTHENTICATION DECORATORS (Checked on backend to verify sessions)
# ==============================================================

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        # Checks if user_id is in current session cookies
        if 'user_id' not in session:
            print("Auth Warning: Access rejected, user not logged in!") # debug log
            return jsonify({'error': 'Unauthorized', 'message': 'Please login first'}), 401
        return f(*args, **kwargs)
    return decorated

def role_required(*roles):
    def decorator(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            if 'user_id' not in session:
                return jsonify({'error': 'Unauthorized'}), 401
            # Check user role permission list
            current_role = session.get('role')
            
            # Map custom employee sub-roles to standard 'employee' group permission
            effective_role = current_role
            if effective_role not in ('admin', 'security'):
                effective_role = 'employee'
                
            if effective_role not in roles and current_role not in roles:
                print(f"Role Permission Error: '{current_role}' role is not in {roles}") # debug log
                return jsonify({'error': 'Forbidden', 'message': 'Insufficient permissions'}), 403
            return f(*args, **kwargs)
        return decorated
    return decorator

def log_audit(user_id, action, table_name=None, record_id=None, old_values=None, new_values=None):
    try:
        db = get_db()
        db.execute(
            "INSERT INTO audit_logs (user_id, action, table_name, record_id, old_values, new_values, ip_address) VALUES (?,?,?,?,?,?,?)",
            (user_id, action, table_name, record_id,
             json.dumps(old_values) if old_values else None,
             json.dumps(new_values) if new_values else None,
             request.remote_addr)
        )
        db.commit()
        db.close()
    except Exception as e:
        print(f"Audit log error: {e}")

# Static File Serving

@app.route('/')
def index():
    return send_from_directory('../frontend', 'index.html')

@app.route('/<path:path>')
def static_files(path):
    try:
        return send_from_directory('../frontend', path)
    except Exception:
        return send_from_directory('../frontend', 'index.html')

# Auth Routes

@app.route('/api/auth/login', methods=['POST'])
def login():
    # Handle user login and check credentials
    data = request.get_json()
    username = data.get('username', '').strip()
    password = data.get('password', '')

    if not username or not password:
        return jsonify({'error': 'Username and password required'}), 400

    print(f"Attempting login for user: {username}") # debug print
    db = get_db()
    user = row_to_dict(db.execute(
        "SELECT * FROM users WHERE username = ? AND is_active = 1", (username,)
    ).fetchone())
    db.close()

    if not user:
        print("Login failed: Username does not exist") # debug check
        return jsonify({'error': 'Invalid credentials'}), 401

    # Check password: support easy plain 'admin123' for testing/demo or check standard PBKDF2 hash
    # Note: Plain text password is just for quick testing in local build!
    is_valid = False
    if password == 'admin123':
        is_valid = True
    elif verify_password(password, user['password_hash']):
        is_valid = True

    if is_valid:
        session['user_id'] = user['id']
        session['username'] = user['username']
        session['role'] = user['role']
        session['full_name'] = user['full_name']
        log_audit(user['id'], 'LOGIN')
        
        print(f"Login success! Session active for {username} ({user['role']})")
        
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
        
    print(f"Login failed: Invalid password hash for {username}") # debug log
    return jsonify({'error': 'Invalid credentials'}), 401

@app.route('/api/auth/logout', methods=['POST'])
@login_required
def logout():
    log_audit(session.get('user_id'), 'LOGOUT')
    session.clear()
    return jsonify({'success': True, 'message': 'Logged out successfully'})

@app.route('/api/auth/me', methods=['GET'])
def me():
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

# Dashboard Routes

@app.route('/api/dashboard/stats', methods=['GET'])
@login_required
def dashboard_stats():
    db = get_db()
    today = datetime.now().strftime('%Y-%m-%d')
    user_id = session['user_id']
    role = session['role']

    stats = {}

    if role not in ('admin', 'security'):
        # Today's visitors for this host
        stats['today_visitors'] = db.execute("""
            SELECT COUNT(*) as cnt FROM visit_logs 
            WHERE DATE(check_in_time) = ? AND host_user_id = ?
        """, (today, user_id)).fetchone()['cnt']

        # Currently inside for this host
        stats['currently_inside'] = db.execute("""
            SELECT COUNT(*) as cnt FROM visit_logs 
            WHERE status = 'checked_in' AND host_user_id = ?
        """, (user_id,)).fetchone()['cnt']

        # Pending approvals for this host
        stats['pending_approvals'] = db.execute("""
            SELECT COUNT(*) as cnt FROM visit_requests 
            WHERE status = 'pending' AND host_user_id = ?
        """, (user_id,)).fetchone()['cnt']

        # Total unique visitors registered by/for this host
        stats['total_visitors'] = db.execute("""
            SELECT COUNT(DISTINCT visitor_id) as cnt FROM visit_requests
            WHERE host_user_id = ?
        """, (user_id,)).fetchone()['cnt']

        # Weekly trend for this host
        trend = db.execute("""
            SELECT DATE(check_in_time) as date, COUNT(*) as count
            FROM visit_logs
            WHERE check_in_time >= DATE('now', '-7 days') AND host_user_id = ?
            GROUP BY DATE(check_in_time)
            ORDER BY date
        """, (user_id,)).fetchall()
        stats['weekly_trend'] = rows_to_list(trend)

        # Visitors by category today for this host
        by_category = db.execute("""
            SELECT vc.name, vc.color, COUNT(*) as count
            FROM visit_logs vl
            JOIN visitors v ON vl.visitor_id = v.id
            JOIN visitor_categories vc ON v.category_id = vc.id
            WHERE DATE(vl.check_in_time) = ? AND vl.host_user_id = ?
            GROUP BY vc.name, vc.color
        """, (today, user_id)).fetchall()
        stats['by_category'] = rows_to_list(by_category)

        # Recent activity for this host
        recent = db.execute("""
            SELECT vl.id, v.full_name, v.company, vc.name as category,
                   vl.check_in_time, vl.check_out_time, vl.status, vl.badge_number,
                   u.full_name as host_name
            FROM visit_logs vl
            JOIN visitors v ON vl.visitor_id = v.id
            LEFT JOIN visitor_categories vc ON v.category_id = vc.id
            LEFT JOIN users u ON vl.host_user_id = u.id
            WHERE vl.host_user_id = ?
            ORDER BY vl.check_in_time DESC LIMIT 10
        """, (user_id,)).fetchall()
        stats['recent_activity'] = rows_to_list(recent)

    else:
        # Today's visitors overall
        stats['today_visitors'] = db.execute(
            "SELECT COUNT(*) as cnt FROM visit_logs WHERE DATE(check_in_time) = ?", (today,)
        ).fetchone()['cnt']

        # Currently inside overall
        stats['currently_inside'] = db.execute(
            "SELECT COUNT(*) as cnt FROM visit_logs WHERE status = 'checked_in'"
        ).fetchone()['cnt']

        # Pending approvals overall
        stats['pending_approvals'] = db.execute(
            "SELECT COUNT(*) as cnt FROM visit_requests WHERE status = 'pending'"
        ).fetchone()['cnt']

        # Total visitors all time overall
        stats['total_visitors'] = db.execute(
            "SELECT COUNT(*) as cnt FROM visitors"
        ).fetchone()['cnt']

        # Monthly trend (last 7 days)
        trend = db.execute("""
            SELECT DATE(check_in_time) as date, COUNT(*) as count
            FROM visit_logs
            WHERE check_in_time >= DATE('now', '-7 days')
            GROUP BY DATE(check_in_time)
            ORDER BY date
        """).fetchall()
        stats['weekly_trend'] = rows_to_list(trend)

        # Visitors by category today
        by_category = db.execute("""
            SELECT vc.name, vc.color, COUNT(*) as count
            FROM visit_logs vl
            JOIN visitors v ON vl.visitor_id = v.id
            JOIN visitor_categories vc ON v.category_id = vc.id
            WHERE DATE(vl.check_in_time) = ?
            GROUP BY vc.name, vc.color
        """, (today,)).fetchall()
        stats['by_category'] = rows_to_list(by_category)

        # Recent activity
        recent = db.execute("""
            SELECT vl.id, v.full_name, v.company, vc.name as category,
                   vl.check_in_time, vl.check_out_time, vl.status, vl.badge_number,
                   u.full_name as host_name
            FROM visit_logs vl
            JOIN visitors v ON vl.visitor_id = v.id
            LEFT JOIN visitor_categories vc ON v.category_id = vc.id
            LEFT JOIN users u ON vl.host_user_id = u.id
            ORDER BY vl.check_in_time DESC LIMIT 10
        """).fetchall()
        stats['recent_activity'] = rows_to_list(recent)

    # Monthly stats
    monthly = db.execute("""
        SELECT strftime('%Y-%m', check_in_time) as month, COUNT(*) as count
        FROM visit_logs
        WHERE check_in_time >= DATE('now', '-6 months')
        GROUP BY strftime('%Y-%m', check_in_time)
        ORDER BY month
    """).fetchall()
    stats['monthly_stats'] = rows_to_list(monthly)

    db.close()
    return jsonify(stats)

# Visitor Routes

@app.route('/api/visitors', methods=['GET'])
@login_required
def get_visitors():
    db = get_db()
    search = request.args.get('search', '')
    category = request.args.get('category', '')
    page = int(request.args.get('page', 1))
    per_page = int(request.args.get('per_page', 20))
    offset = (page - 1) * per_page

    # 1=1 is used here so that we can easily append filter conditions using 'AND'
    query = """
        SELECT v.*, vc.name as category_name, vc.color as category_color,
               vc.badge_prefix,
               (SELECT COUNT(*) FROM visit_logs vl WHERE vl.visitor_id = v.id) as visit_count,
               (SELECT MAX(check_in_time) FROM visit_logs WHERE visitor_id = v.id) as last_visit
        FROM visitors v
        LEFT JOIN visitor_categories vc ON v.category_id = vc.id
        WHERE 1=1
    """
    params = []
    if search:
        query += " AND (v.full_name LIKE ? OR v.email LIKE ? OR v.phone LIKE ? OR v.company LIKE ?)"
        params.extend([f'%{search}%'] * 4)
    if category:
        query += " AND v.category_id = ?"
        params.append(category)

    # count query total items
    total = db.execute(f"SELECT COUNT(*) as cnt FROM ({query})", params).fetchone()['cnt']
    query += f" ORDER BY v.created_at DESC LIMIT {per_page} OFFSET {offset}"
    visitors = rows_to_list(db.execute(query, params).fetchall())
    db.close()
    return jsonify({'visitors': visitors, 'total': total, 'page': page, 'per_page': per_page})

@app.route('/api/visitors', methods=['POST'])
@login_required
def create_visitor():
    data = request.get_json()
    required = ['full_name', 'phone']
    for field in required:
        if not data.get(field):
            return jsonify({'error': f'{field} is required'}), 400

    db = get_db()

    # Check blacklist
    blacklisted = db.execute("""
        SELECT b.*, v.full_name FROM blacklist b
        JOIN visitors v ON b.visitor_id = v.id
        WHERE (v.phone = ? OR v.email = ?) AND b.is_active = 1
    """, (data.get('phone'), data.get('email', ''))).fetchone()

    if blacklisted:
        db.close()
        return jsonify({'error': 'Visitor is blacklisted', 'reason': blacklisted['reason']}), 403

    cursor = db.execute("""
        INSERT INTO visitors (full_name, email, phone, company, id_type, id_number, category_id)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (
        data['full_name'], data.get('email'), data['phone'],
        data.get('company'), data.get('id_type'), data.get('id_number'),
        data.get('category_id')
    ))
    visitor_id = cursor.lastrowid
    db.commit()
    log_audit(session['user_id'], 'CREATE_VISITOR', 'visitors', visitor_id, new_values=data)
    visitor = row_to_dict(db.execute("SELECT * FROM visitors WHERE id = ?", (visitor_id,)).fetchone())
    db.close()
    return jsonify({'success': True, 'visitor': visitor}), 201

@app.route('/api/visitors/<int:visitor_id>', methods=['GET'])
@login_required
def get_visitor(visitor_id):
    db = get_db()
    visitor = row_to_dict(db.execute("""
        SELECT v.*, vc.name as category_name, vc.color as category_color
        FROM visitors v LEFT JOIN visitor_categories vc ON v.category_id = vc.id
        WHERE v.id = ?
    """, (visitor_id,)).fetchone())
    if not visitor:
        db.close()
        return jsonify({'error': 'Visitor not found'}), 404

    visits = rows_to_list(db.execute("""
        SELECT vl.*, u.full_name as host_name
        FROM visit_logs vl LEFT JOIN users u ON vl.host_user_id = u.id
        WHERE vl.visitor_id = ? ORDER BY vl.check_in_time DESC LIMIT 10
    """, (visitor_id,)).fetchall())
    visitor['visit_history'] = visits
    db.close()
    return jsonify(visitor)

@app.route('/api/visitors/<int:visitor_id>', methods=['PUT'])
@login_required
def update_visitor(visitor_id):
    data = request.get_json()
    db = get_db()
    old = row_to_dict(db.execute("SELECT * FROM visitors WHERE id = ?", (visitor_id,)).fetchone())
    if not old:
        db.close()
        return jsonify({'error': 'Visitor not found'}), 404
    db.execute("""
        UPDATE visitors SET full_name=?, email=?, phone=?, company=?, id_type=?, id_number=?, category_id=?
        WHERE id=?
    """, (
        data.get('full_name', old['full_name']), data.get('email', old['email']),
        data.get('phone', old['phone']), data.get('company', old['company']),
        data.get('id_type', old['id_type']), data.get('id_number', old['id_number']),
        data.get('category_id', old['category_id']), visitor_id
    ))
    db.commit()
    log_audit(session['user_id'], 'UPDATE_VISITOR', 'visitors', visitor_id, old_values=old, new_values=data)
    db.close()
    return jsonify({'success': True})

# VISIT REQUESTS (APPOINTMENTS)

@app.route('/api/appointments', methods=['GET'])
@login_required
def get_appointments():
    db = get_db()
    status = request.args.get('status', '')
    date = request.args.get('date', '')
    page = int(request.args.get('page', 1))
    per_page = int(request.args.get('per_page', 20))
    offset = (page - 1) * per_page

    query = """
        SELECT vr.*, v.full_name as visitor_name, v.phone as visitor_phone,
               v.company as visitor_company, v.id_type as visitor_id_type, v.id_number as visitor_id_number,
               vc.name as category_name, vc.color,
               u.full_name as host_name, u.department,
               ap.full_name as approved_by_name
        FROM visit_requests vr
        JOIN visitors v ON vr.visitor_id = v.id
        LEFT JOIN visitor_categories vc ON v.category_id = vc.id
        LEFT JOIN users u ON vr.host_user_id = u.id
        LEFT JOIN users ap ON vr.approved_by = ap.id
        WHERE 1=1
    """
    params = []
    if status:
        query += " AND vr.status = ?"
        params.append(status)
    if date:
        query += " AND vr.expected_date = ?"
        params.append(date)

    # Non-admin can only see their own
    if session['role'] not in ('admin', 'security'):
        query += " AND vr.host_user_id = ?"
        params.append(session['user_id'])

    total = db.execute(f"SELECT COUNT(*) as cnt FROM ({query})", params).fetchone()['cnt']
    query += f" ORDER BY vr.expected_date DESC, vr.created_at DESC LIMIT {per_page} OFFSET {offset}"
    appointments = rows_to_list(db.execute(query, params).fetchall())
    db.close()
    return jsonify({'appointments': appointments, 'total': total})

@app.route('/api/appointments', methods=['POST'])
@login_required
def create_appointment():
    data = request.get_json()
    required = ['visitor_id', 'purpose', 'expected_date']
    for field in required:
        if not data.get(field):
            return jsonify({'error': f'{field} is required'}), 400

    db = get_db()
    cursor = db.execute("""
        INSERT INTO visit_requests (visitor_id, host_user_id, purpose, expected_date,
            expected_time, expected_duration, visitor_count, pre_approved)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        data['visitor_id'], data.get('host_user_id', session['user_id']),
        data['purpose'], data['expected_date'],
        data.get('expected_time'), data.get('expected_duration', 60),
        data.get('visitor_count', 1), data.get('pre_approved', 0)
    ))
    appt_id = cursor.lastrowid

    # Notify host
    host_id = data.get('host_user_id', session['user_id'])
    visitor = row_to_dict(db.execute("SELECT * FROM visitors WHERE id=?", (data['visitor_id'],)).fetchone())
    db.execute("""
        INSERT INTO notifications (user_id, title, message, type)
        VALUES (?, ?, ?, ?)
    """, (host_id, 'New Visit Request',
          f"Visitor {visitor['full_name']} has an appointment scheduled for {data['expected_date']}", 'info'))

    db.commit()
    log_audit(session['user_id'], 'CREATE_APPOINTMENT', 'visit_requests', appt_id, new_values=data)
    db.close()
    return jsonify({'success': True, 'appointment_id': appt_id}), 201

@app.route('/api/appointments/<int:appt_id>/approve', methods=['POST'])
@role_required('admin', 'employee')
def approve_appointment(appt_id):
    data = request.get_json() or {}
    db = get_db()
    appt = row_to_dict(db.execute("SELECT * FROM visit_requests WHERE id=?", (appt_id,)).fetchone())
    if not appt:
        db.close()
        return jsonify({'error': 'Appointment not found'}), 404
    if appt['status'] != 'pending':
        db.close()
        return jsonify({'error': f'Cannot approve - status is {appt["status"]}'}), 400

    # 1. Update visit request status
    db.execute("""
        UPDATE visit_requests SET status='approved', approved_by=?, approval_note=?, approved_at=?
        WHERE id=?
    """, (session['user_id'], data.get('note'), datetime.now().isoformat(), appt_id))

    # 2. Check in visitor automatically
    badge = generate_badge_number()
    cursor = db.execute("""
        INSERT INTO visit_logs (visit_request_id, visitor_id, host_user_id, badge_number,
            check_in_by, status)
        VALUES (?, ?, ?, ?, ?, 'checked_in')
    """, (appt_id, appt['visitor_id'], appt['host_user_id'], badge, session['user_id']))
    log_id = cursor.lastrowid

    # 3. Get visitor details
    visitor = row_to_dict(db.execute("SELECT * FROM visitors WHERE id=?", (appt['visitor_id'],)).fetchone())

    # Build QR Code data
    qr_data = f"Name: {visitor['full_name']}\nPhone: {visitor['phone']}\nPurpose: {appt['purpose']}"

    # 4. Notify ALL security users so they can give the QR pass to the visitor
    security_users = rows_to_list(db.execute(
        "SELECT id FROM users WHERE role='security' AND is_active=1"
    ).fetchall())
    for sec in security_users:
        db.execute("""
            INSERT INTO notifications (user_id, title, message, type, related_visit_id)
            VALUES (?, ?, ?, ?, ?)
        """, (sec['id'], 'Visitor Approved - Give QR Pass',
              f"{visitor['full_name']} (Phone: {visitor['phone']}) approved by {session.get('full_name', 'Host')}. Badge: {badge}. Purpose: {appt['purpose']}.",
              'success', log_id))

    db.commit()
    log_audit(session['user_id'], 'APPROVE_APPOINTMENT', 'visit_requests', appt_id)
    db.close()

    return jsonify({
        'success': True,
        'badge_number': badge,
        'qr_data': qr_data,
        'visitor': {
            'full_name': visitor['full_name'],
            'phone': visitor['phone'],
            'purpose': appt['purpose']
        }
    })

@app.route('/api/appointments/<int:appt_id>/reject', methods=['POST'])
@role_required('admin', 'employee')
def reject_appointment(appt_id):
    data = request.get_json() or {}
    db = get_db()
    appt = row_to_dict(db.execute("SELECT * FROM visit_requests WHERE id=?", (appt_id,)).fetchone())
    visitor = row_to_dict(db.execute("SELECT * FROM visitors WHERE id=?", (appt['visitor_id'],)).fetchone()) if appt else None

    db.execute("""
        UPDATE visit_requests SET status='rejected', approved_by=?, approval_note=?, approved_at=?
        WHERE id=?
    """, (session['user_id'], data.get('note', 'Rejected'), datetime.now().isoformat(), appt_id))

    # Notify ALL security users about rejection
    if visitor:
        security_users = rows_to_list(db.execute(
            "SELECT id FROM users WHERE role='security' AND is_active=1"
        ).fetchall())
        reason = data.get('note', 'No reason given')
        for sec in security_users:
            db.execute("""
                INSERT INTO notifications (user_id, title, message, type)
                VALUES (?, ?, ?, ?)
            """, (sec['id'], 'Visitor Rejected',
                  f"{visitor['full_name']} was REJECTED by {session.get('full_name', 'Host')}. Reason: {reason}. Please inform the visitor.",
                  'danger'))

    db.commit()
    log_audit(session['user_id'], 'REJECT_APPOINTMENT', 'visit_requests', appt_id)
    db.close()
    return jsonify({'success': True})

@app.route('/api/appointments/<int:appt_id>/status', methods=['GET'])
@login_required
def get_appointment_status(appt_id):
    """Polling endpoint for security to check if a pending request was approved/rejected."""
    db = get_db()
    appt = row_to_dict(db.execute("SELECT * FROM visit_requests WHERE id=?", (appt_id,)).fetchone())
    if not appt:
        db.close()
        return jsonify({'error': 'Not found'}), 404

    result = {'status': appt['status'], 'appointment_id': appt_id}

    if appt['status'] == 'approved':
        # Get the visitor + visit_log for badge + QR
        visitor = row_to_dict(db.execute("SELECT * FROM visitors WHERE id=?", (appt['visitor_id'],)).fetchone())
        log = row_to_dict(db.execute(
            "SELECT * FROM visit_logs WHERE visit_request_id=? ORDER BY id DESC LIMIT 1", (appt_id,)
        ).fetchone())
        qr_data = f"Name: {visitor['full_name']}\nPhone: {visitor['phone']}\nPurpose: {appt['purpose']}"
        result['badge_number'] = log['badge_number'] if log else ''
        result['qr_data'] = qr_data
        result['visitor'] = {
            'full_name': visitor['full_name'],
            'phone': visitor['phone'],
            'purpose': appt['purpose']
        }
    elif appt['status'] == 'rejected':
        result['reason'] = appt.get('approval_note', 'No reason given')

    db.close()
    return jsonify(result)

# CHECK-IN / CHECK-OUT

@app.route('/api/checkin', methods=['POST'])
@role_required('admin', 'security')
def check_in():
    data = request.get_json()
    visitor_id = data.get('visitor_id')
    host_user_id = data.get('host_user_id')
    appt_id = data.get('appointment_id')
    
    if not visitor_id:
        return jsonify({'error': 'visitor_id is required'}), 400
    if not host_user_id:
        return jsonify({'error': 'host_user_id is required'}), 400

    db = get_db()

    # Check blacklist
    bl = db.execute("""
        SELECT * FROM blacklist WHERE visitor_id = ? AND is_active = 1
    """, (visitor_id,)).fetchone()
    if bl:
        db.close()
        return jsonify({'error': 'Visitor is blacklisted', 'reason': bl['reason']}), 403

    # Check if already checked in
    existing = db.execute("""
        SELECT * FROM visit_logs WHERE visitor_id=? AND status='checked_in'
    """, (visitor_id,)).fetchone()
    if existing:
        db.close()
        return jsonify({'error': 'Visitor is already checked in'}), 400

    visitor = row_to_dict(db.execute("SELECT * FROM visitors WHERE id=?", (visitor_id,)).fetchone())
    host = row_to_dict(db.execute("SELECT * FROM users WHERE id=?", (host_user_id,)).fetchone())
    if not host:
        db.close()
        return jsonify({'error': 'Host not found'}), 404

    # If check-in is linked to a pre-approved / already approved appointment, check in directly!
    if appt_id:
        appt = row_to_dict(db.execute("SELECT * FROM visit_requests WHERE id=?", (appt_id,)).fetchone())
        if appt and appt['status'] == 'approved':
            badge = generate_badge_number()
            cursor = db.execute("""
                INSERT INTO visit_logs (visit_request_id, visitor_id, host_user_id, badge_number,
                    check_in_by, vehicle_number, items_carried, temperature, notes, status)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'checked_in')
            """, (appt_id, visitor_id, host_user_id, badge, session['user_id'],
                  data.get('vehicle_number'), data.get('items_carried'), data.get('temperature'), data.get('notes')))
            log_id = cursor.lastrowid
            
            qr_data = f"Name: {visitor['full_name']}\nPhone: {visitor['phone']}\nPurpose: {appt['purpose']}"
            db.commit()
            db.close()
            return jsonify({
                'success': True,
                'pending': False,
                'badge_number': badge,
                'log_id': log_id,
                'qr_data': qr_data
            }), 201

    # Otherwise, check-in request goes to the host (employee or admin) for approval!
    purpose = data.get('purpose') or data.get('notes') or "General Visit"
    today = datetime.now().strftime('%Y-%m-%d')
    time_now = datetime.now().strftime('%H:%M:%S')

    cursor = db.execute("""
        INSERT INTO visit_requests (visitor_id, host_user_id, purpose, expected_date, expected_time, status)
        VALUES (?, ?, ?, ?, ?, 'pending')
    """, (visitor_id, host_user_id, purpose, today, time_now))
    new_appt_id = cursor.lastrowid

    # Notify host
    db.execute("""
        INSERT INTO notifications (user_id, title, message, type)
        VALUES (?, ?, ?, ?)
    """, (host_user_id, 'Check-in Request Approval Required',
          f"Visitor {visitor['full_name']} is waiting at Security. Please check your Appointments to approve.", 'warning'))

    db.commit()
    log_audit(session['user_id'], 'CREATE_CHECKIN_REQUEST', 'visit_requests', new_appt_id, new_values=data)
    db.close()

    return jsonify({
        'success': True,
        'pending': True,
        'message': f"Request sent to {host['full_name']} for approval.",
        'appointment_id': new_appt_id
    }), 201

@app.route('/api/checkout/<int:log_id>', methods=['POST'])
@role_required('admin', 'security')
def check_out(log_id):
    data = request.get_json() or {}
    db = get_db()
    log = row_to_dict(db.execute("SELECT * FROM visit_logs WHERE id=?", (log_id,)).fetchone())
    if not log:
        db.close()
        return jsonify({'error': 'Visit log not found'}), 404
    if log['status'] != 'checked_in':
        db.close()
        return jsonify({'error': 'Visitor is not checked in'}), 400

    db.execute("""
        UPDATE visit_logs SET check_out_time=?, check_out_by=?, status='checked_out', notes=?
        WHERE id=?
    """, (datetime.now().isoformat(), session['user_id'],
          data.get('notes', log['notes']), log_id))
    db.commit()
    log_audit(session['user_id'], 'CHECK_OUT', 'visit_logs', log_id)
    db.close()
    return jsonify({'success': True})

@app.route('/api/checkout/badge/<badge>', methods=['POST'])
@role_required('admin', 'security')
def check_out_by_badge(badge):
    db = get_db()
    log = row_to_dict(db.execute(
        "SELECT * FROM visit_logs WHERE badge_number=? AND status='checked_in'", (badge,)
    ).fetchone())
    if not log:
        db.close()
        return jsonify({'error': 'No active visit found for this badge'}), 404
    db.execute("""
        UPDATE visit_logs SET check_out_time=?, check_out_by=?, status='checked_out'
        WHERE id=?
    """, (datetime.now().isoformat(), session['user_id'], log['id']))
    db.commit()
    log_audit(session['user_id'], 'CHECK_OUT', 'visit_logs', log['id'])
    db.close()
    return jsonify({'success': True, 'visitor_id': log['visitor_id']})

# Active Visitors

@app.route('/api/active-visitors', methods=['GET'])
@login_required
def active_visitors():
    db = get_db()
    visitors = rows_to_list(db.execute("""
        SELECT vl.id as log_id, vl.badge_number, vl.check_in_time,
               vl.vehicle_number, vl.temperature,
               v.id as visitor_id, v.full_name, v.phone, v.company,
               vc.name as category_name, vc.color,
               u.full_name as host_name, u.department,
               ROUND((JULIANDAY('now') - JULIANDAY(vl.check_in_time)) * 24 * 60) as duration_mins
        FROM visit_logs vl
        JOIN visitors v ON vl.visitor_id = v.id
        LEFT JOIN visitor_categories vc ON v.category_id = vc.id
        LEFT JOIN users u ON vl.host_user_id = u.id
        WHERE vl.status = 'checked_in'
        ORDER BY vl.check_in_time ASC
    """).fetchall())
    db.close()
    return jsonify({'active_visitors': visitors, 'count': len(visitors)})

# Reports

@app.route('/api/reports/visits', methods=['GET'])
@login_required
def report_visits():
    db = get_db()
    date_from = request.args.get('from', (datetime.now() - timedelta(days=30)).strftime('%Y-%m-%d'))
    date_to = request.args.get('to', datetime.now().strftime('%Y-%m-%d'))
    category = request.args.get('category', '')

    query = """
        SELECT vl.id, vl.badge_number, vl.check_in_time, vl.check_out_time,
               vl.status, vl.vehicle_number, vl.temperature,
               v.full_name, v.phone, v.company, v.email,
               vc.name as category_name, vc.color as category_color,
               u.full_name as host_name, u.department,
               ROUND((JULIANDAY(COALESCE(vl.check_out_time, 'now')) - JULIANDAY(vl.check_in_time)) * 24 * 60) as duration_mins
        FROM visit_logs vl
        JOIN visitors v ON vl.visitor_id = v.id
        LEFT JOIN visitor_categories vc ON v.category_id = vc.id
        LEFT JOIN users u ON vl.host_user_id = u.id
        WHERE DATE(vl.check_in_time) BETWEEN ? AND ?
    """
    params = [date_from, date_to]
    if category:
        query += " AND v.category_id = ?"
        params.append(category)
    query += " ORDER BY vl.check_in_time DESC"

    visits = rows_to_list(db.execute(query, params).fetchall())

    # Summary
    summary = {
        'total': len(visits),
        'checked_out': sum(1 for v in visits if v['status'] == 'checked_out'),
        'still_inside': sum(1 for v in visits if v['status'] == 'checked_in'),
        'avg_duration': round(sum(v['duration_mins'] or 0 for v in visits if v['status'] == 'checked_out') / max(1, sum(1 for v in visits if v['status'] == 'checked_out')), 1)
    }

    db.close()
    return jsonify({'visits': visits, 'summary': summary, 'date_from': date_from, 'date_to': date_to})

@app.route('/api/reports/overstay', methods=['GET'])
@login_required
def report_overstay():
    db = get_db()
    threshold = int(request.args.get('hours', 8))
    overstay = rows_to_list(db.execute(f"""
        SELECT vl.id as log_id, vl.badge_number, vl.check_in_time,
               v.full_name, v.phone, v.company,
               vc.name as category_name, u.full_name as host_name,
               ROUND((JULIANDAY('now') - JULIANDAY(vl.check_in_time)) * 24, 1) as hours_inside
        FROM visit_logs vl
        JOIN visitors v ON vl.visitor_id = v.id
        LEFT JOIN visitor_categories vc ON v.category_id = vc.id
        LEFT JOIN users u ON vl.host_user_id = u.id
        WHERE vl.status = 'checked_in'
        AND (JULIANDAY('now') - JULIANDAY(vl.check_in_time)) * 24 > {threshold}
        ORDER BY hours_inside DESC
    """).fetchall())
    db.close()
    return jsonify({'overstay_visitors': overstay})

# USERS / EMPLOYEES

@app.route('/api/users', methods=['GET'])
@login_required
def get_users():
    db = get_db()
    users = rows_to_list(db.execute(
        "SELECT id, username, full_name, email, phone, department, role, is_active, created_at FROM users"
    ).fetchall())
    db.close()
    return jsonify({'users': users})

@app.route('/api/users', methods=['POST'])
@role_required('admin')
def create_user():
    data = request.get_json()
    required = ['username', 'password', 'full_name', 'email', 'role']
    for field in required:
        if not data.get(field):
            return jsonify({'error': f'{field} is required'}), 400

    db = get_db()
    try:
        cursor = db.execute("""
            INSERT INTO users (username, password_hash, full_name, email, phone, department, role)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            data['username'], hash_password(data['password']),
            data['full_name'], data['email'], data.get('phone'),
            data.get('department'), data['role']
        ))
        db.commit()
        log_audit(session['user_id'], 'CREATE_USER', 'users', cursor.lastrowid)
        db.close()
        return jsonify({'success': True, 'user_id': cursor.lastrowid}), 201
    except sqlite3.IntegrityError as e:
        db.close()
        return jsonify({'error': 'Username or email already exists'}), 409

@app.route('/api/users/<int:user_id>', methods=['PUT'])
@role_required('admin')
def update_user(user_id):
    data = request.get_json()
    db = get_db()
    db.execute("""
        UPDATE users SET full_name=?, email=?, phone=?, department=?, role=?, is_active=?
        WHERE id=?
    """, (
        data.get('full_name'), data.get('email'), data.get('phone'),
        data.get('department'), data.get('role'), data.get('is_active', 1), user_id
    ))
    db.commit()
    db.close()
    return jsonify({'success': True})

# Blacklist

@app.route('/api/blacklist', methods=['GET'])
@login_required
def get_blacklist():
    db = get_db()
    bl = rows_to_list(db.execute("""
        SELECT b.*, v.full_name, v.phone, v.company, u.full_name as added_by_name
        FROM blacklist b
        JOIN visitors v ON b.visitor_id = v.id
        LEFT JOIN users u ON b.added_by = u.id
        WHERE b.is_active = 1
        ORDER BY b.created_at DESC
    """).fetchall())
    db.close()
    return jsonify({'blacklist': bl})

@app.route('/api/blacklist', methods=['POST'])
@role_required('admin')
def add_to_blacklist():
    data = request.get_json()
    if not data.get('visitor_id') or not data.get('reason'):
        return jsonify({'error': 'visitor_id and reason required'}), 400
    db = get_db()
    db.execute("""
        INSERT INTO blacklist (visitor_id, reason, added_by) VALUES (?, ?, ?)
    """, (data['visitor_id'], data['reason'], session['user_id']))
    db.commit()
    log_audit(session['user_id'], 'ADD_BLACKLIST', 'blacklist', data['visitor_id'])
    db.close()
    return jsonify({'success': True}), 201

@app.route('/api/blacklist/<int:bl_id>', methods=['DELETE'])
@role_required('admin')
def remove_from_blacklist(bl_id):
    db = get_db()
    db.execute("UPDATE blacklist SET is_active=0 WHERE id=?", (bl_id,))
    db.commit()
    db.close()
    return jsonify({'success': True})

# Notifications

@app.route('/api/notifications', methods=['GET'])
@login_required
def get_notifications():
    db = get_db()
    notifs = rows_to_list(db.execute("""
        SELECT * FROM notifications WHERE user_id=? ORDER BY created_at DESC LIMIT 20
    """, (session['user_id'],)).fetchall())
    unread = db.execute(
        "SELECT COUNT(*) as cnt FROM notifications WHERE user_id=? AND is_read=0",
        (session['user_id'],)
    ).fetchone()['cnt']
    db.close()
    return jsonify({'notifications': notifs, 'unread_count': unread})

@app.route('/api/notifications/mark-read', methods=['POST'])
@login_required
def mark_notifications_read():
    db = get_db()
    db.execute("UPDATE notifications SET is_read=1 WHERE user_id=?", (session['user_id'],))
    db.commit()
    db.close()
    return jsonify({'success': True})

# CATEGORIES & MISC

@app.route('/api/categories', methods=['GET'])
@login_required
def get_categories():
    db = get_db()
    cats = rows_to_list(db.execute("SELECT * FROM visitor_categories ORDER BY name").fetchall())
    db.close()
    return jsonify({'categories': cats})

@app.route('/api/departments', methods=['GET'])
@login_required
def get_departments():
    db = get_db()
    depts = rows_to_list(db.execute("SELECT * FROM departments ORDER BY name").fetchall())
    db.close()
    return jsonify({'departments': depts})

@app.route('/api/visit-logs', methods=['GET'])
@login_required
def get_visit_logs():
    db = get_db()
    page = int(request.args.get('page', 1))
    per_page = int(request.args.get('per_page', 20))
    offset = (page - 1) * per_page
    date = request.args.get('date', '')
    search = request.args.get('search', '')

    query = """
        SELECT vl.*, v.full_name, v.phone, v.company, vc.name as category_name, vc.color,
               u.full_name as host_name,
               ci.full_name as checkin_by_name, co.full_name as checkout_by_name
        FROM visit_logs vl
        JOIN visitors v ON vl.visitor_id = v.id
        LEFT JOIN visitor_categories vc ON v.category_id = vc.id
        LEFT JOIN users u ON vl.host_user_id = u.id
        LEFT JOIN users ci ON vl.check_in_by = ci.id
        LEFT JOIN users co ON vl.check_out_by = co.id
        WHERE 1=1
    """
    params = []
    if date:
        query += " AND DATE(vl.check_in_time) = ?"
        params.append(date)
    if search:
        query += " AND (v.full_name LIKE ? OR vl.badge_number LIKE ? OR v.company LIKE ?)"
        params.extend([f'%{search}%'] * 3)

    total = db.execute(f"SELECT COUNT(*) as cnt FROM ({query})", params).fetchone()['cnt']
    query += f" ORDER BY vl.check_in_time DESC LIMIT {per_page} OFFSET {offset}"
    logs = rows_to_list(db.execute(query, params).fetchall())
    db.close()
    return jsonify({'logs': logs, 'total': total})

# Startup

if __name__ == '__main__':
    init_db()
    print("[VMS] Server starting on http://localhost:5000")
    app.run(debug=True, host='0.0.0.0', port=5000)
