from flask import Blueprint, request, jsonify
from db import connect_db, as_list
from middleware import login_required

misc_bp = Blueprint('misc', __name__)


@misc_bp.route('/api/categories', methods=['GET'])
@login_required
def list_categories():
    db = connect_db()
    cats = as_list(db.execute("SELECT * FROM visitor_categories ORDER BY name").fetchall())
    db.close()
    return jsonify({'categories': cats})


@misc_bp.route('/api/departments', methods=['GET'])
@login_required
def list_departments():
    db = connect_db()
    depts = as_list(db.execute("SELECT * FROM departments ORDER BY name").fetchall())
    db.close()
    return jsonify({'departments': depts})


@misc_bp.route('/api/visit-logs', methods=['GET'])
@login_required
def browse_visit_logs():
    """paginated visit history with date and search filters"""
    db = connect_db()
    page = int(request.args.get('page', 1))
    per_page = int(request.args.get('per_page', 20))
    offset = (page - 1) * per_page
    date = request.args.get('date', '')
    search = request.args.get('search', '')

    query = """
        SELECT vl.*, v.full_name, v.phone, v.company,
               vc.name as category_name, vc.color,
               u.full_name as host_name,
               ci.full_name as checkin_by_name,
               co.full_name as checkout_by_name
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

    logs = as_list(db.execute(query, params).fetchall())
    db.close()
    return jsonify({'logs': logs, 'total': total})
