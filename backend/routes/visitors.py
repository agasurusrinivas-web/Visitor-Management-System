import logging
from flask import Blueprint, request, jsonify, session
from db import connect_db, as_dict, as_list
from helpers import validate_visitor_data
from middleware import login_required, track_action

logger = logging.getLogger('vms.visitors')
visitors_bp = Blueprint('visitors', __name__)


@visitors_bp.route('/api/visitors', methods=['GET'])
@login_required
def fetch_visitors():
    """list all registered visitors with search, category filter, and pagination"""
    db = connect_db()
    search = request.args.get('search', '')
    category = request.args.get('category', '')
    page = int(request.args.get('page', 1))
    per_page = int(request.args.get('per_page', 20))
    offset = (page - 1) * per_page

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

    total = db.execute(f"SELECT COUNT(*) as cnt FROM ({query})", params).fetchone()['cnt']
    query += f" ORDER BY v.created_at DESC LIMIT {per_page} OFFSET {offset}"

    visitors = as_list(db.execute(query, params).fetchall())
    db.close()

    return jsonify({
        'visitors': visitors,
        'total': total,
        'page': page,
        'per_page': per_page
    })


@visitors_bp.route('/api/visitors', methods=['POST'])
@login_required
def add_visitor():
    """register a new visitor after validation + blacklist check"""
    data = request.get_json()

    ok, err_msg = validate_visitor_data(data)
    if not ok:
        return jsonify({'error': err_msg}), 400

    db = connect_db()

    # don't allow blacklisted people to be re-registered
    blacklisted = db.execute("""
        SELECT b.*, v.full_name FROM blacklist b
        JOIN visitors v ON b.visitor_id = v.id
        WHERE (v.phone = ? OR v.email = ?) AND b.is_active = 1
    """, (data.get('phone'), data.get('email', ''))).fetchone()

    if blacklisted:
        db.close()
        return jsonify({'error': 'Visitor is blacklisted', 'reason': blacklisted['reason']}), 403

    try:
        cursor = db.execute("""
            INSERT INTO visitors (full_name, email, phone, company, id_type, id_number, category_id)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            data['full_name'].strip(), data.get('email'), data['phone'].strip(),
            data.get('company'), data.get('id_type'), data.get('id_number'),
            data.get('category_id')
        ))
        vid = cursor.lastrowid
        db.commit()

        track_action(session['user_id'], 'CREATE_VISITOR', 'visitors', vid, new_data=data)
        visitor = as_dict(db.execute("SELECT * FROM visitors WHERE id = ?", (vid,)).fetchone())
        db.close()

        logger.info(f"Registered visitor: {data['full_name']} (id={vid})")
        return jsonify({'success': True, 'visitor': visitor}), 201

    except Exception as err:
        db.close()
        logger.error(f"Failed to register visitor: {err}")
        return jsonify({'error': 'Could not save visitor'}), 500


@visitors_bp.route('/api/visitors/<int:visitor_id>', methods=['GET'])
@login_required
def get_visitor_detail(visitor_id):
    """fetch one visitor's profile + their last 10 visits"""
    db = connect_db()
    visitor = as_dict(db.execute("""
        SELECT v.*, vc.name as category_name, vc.color as category_color
        FROM visitors v LEFT JOIN visitor_categories vc ON v.category_id = vc.id
        WHERE v.id = ?
    """, (visitor_id,)).fetchone())

    if not visitor:
        db.close()
        return jsonify({'error': 'Visitor not found'}), 404

    visits = as_list(db.execute("""
        SELECT vl.*, u.full_name as host_name
        FROM visit_logs vl LEFT JOIN users u ON vl.host_user_id = u.id
        WHERE vl.visitor_id = ? ORDER BY vl.check_in_time DESC LIMIT 10
    """, (visitor_id,)).fetchall())

    visitor['visit_history'] = visits
    db.close()
    return jsonify(visitor)


@visitors_bp.route('/api/visitors/<int:visitor_id>', methods=['PUT'])
@login_required
def edit_visitor(visitor_id):
    """update an existing visitor's details"""
    data = request.get_json()
    db = connect_db()

    old = as_dict(db.execute("SELECT * FROM visitors WHERE id = ?", (visitor_id,)).fetchone())
    if not old:
        db.close()
        return jsonify({'error': 'Visitor not found'}), 404

    # validate only the fields that were actually sent
    ok, err_msg = validate_visitor_data(data, require_all=False)
    if not ok:
        db.close()
        return jsonify({'error': err_msg}), 400

    try:
        db.execute("""
            UPDATE visitors SET full_name=?, email=?, phone=?, company=?,
                   id_type=?, id_number=?, category_id=?
            WHERE id=?
        """, (
            data.get('full_name', old['full_name']),
            data.get('email', old['email']),
            data.get('phone', old['phone']),
            data.get('company', old['company']),
            data.get('id_type', old['id_type']),
            data.get('id_number', old['id_number']),
            data.get('category_id', old['category_id']),
            visitor_id
        ))
        db.commit()
        track_action(session['user_id'], 'UPDATE_VISITOR', 'visitors', visitor_id,
                      old_data=old, new_data=data)
        db.close()
        logger.info(f"Updated visitor id={visitor_id}")
        return jsonify({'success': True})

    except Exception as err:
        db.close()
        logger.error(f"Failed to update visitor {visitor_id}: {err}")
        return jsonify({'error': 'Could not update visitor'}), 500
