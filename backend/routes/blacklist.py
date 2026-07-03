import logging
from flask import Blueprint, request, jsonify, session
from db import connect_db, as_list
from middleware import login_required, role_required, track_action

logger = logging.getLogger('vms.blacklist')
blacklist_bp = Blueprint('blacklist', __name__)


@blacklist_bp.route('/api/blacklist', methods=['GET'])
@login_required
def load_blacklist():
    """fetch the list of currently banned visitors"""
    db = connect_db()
    banned = as_list(db.execute("""
        SELECT b.*, v.full_name, v.phone, v.company, u.full_name as added_by_name
        FROM blacklist b
        JOIN visitors v ON b.visitor_id = v.id
        LEFT JOIN users u ON b.added_by = u.id
        WHERE b.is_active = 1
        ORDER BY b.created_at DESC
    """).fetchall())
    db.close()
    return jsonify({'blacklist': banned})


@blacklist_bp.route('/api/blacklist', methods=['POST'])
@role_required('admin')
def ban_visitor():
    """add a visitor to the blacklist"""
    data = request.get_json()

    if not data.get('visitor_id'):
        return jsonify({'error': 'visitor_id is required'}), 400

    reason = (data.get('reason') or '').strip()
    if len(reason) < 3:
        return jsonify({'error': 'Please provide a reason (at least 3 chars)'}), 400

    db = connect_db()
    try:
        db.execute(
            "INSERT INTO blacklist (visitor_id, reason, added_by) VALUES (?, ?, ?)",
            (data['visitor_id'], reason, session['user_id'])
        )
        db.commit()
        track_action(session['user_id'], 'BAN_VISITOR', 'blacklist', data['visitor_id'])
        db.close()

        logger.info(f"Banned visitor id={data['visitor_id']}: {reason}")
        return jsonify({'success': True}), 201

    except Exception as err:
        db.close()
        logger.error(f"Failed to ban visitor: {err}")
        return jsonify({'error': 'Could not add to blacklist'}), 500


@blacklist_bp.route('/api/blacklist/<int:bl_id>', methods=['DELETE'])
@role_required('admin')
def unban_visitor(bl_id):
    """remove a visitor from the blacklist (soft delete)"""
    db = connect_db()
    try:
        db.execute("UPDATE blacklist SET is_active=0 WHERE id=?", (bl_id,))
        db.commit()
        db.close()
        logger.info(f"Unbanned blacklist entry #{bl_id}")
        return jsonify({'success': True})
    except Exception as err:
        db.close()
        logger.error(f"Unban failed for #{bl_id}: {err}")
        return jsonify({'error': 'Could not remove from blacklist'}), 500
