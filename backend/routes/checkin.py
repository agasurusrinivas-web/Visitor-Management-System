import logging
from datetime import datetime
from flask import Blueprint, request, jsonify, session
from db import connect_db, as_dict, as_list
from helpers import make_badge_id
from middleware import role_required, track_action

logger = logging.getLogger('vms.checkin')
checkin_bp = Blueprint('checkin', __name__)


@checkin_bp.route('/api/checkin', methods=['POST'])
@role_required('admin', 'security')
def process_checkin():
    """handle visitor check-in at the gate.

    two flows:
    1. if linked to a pre-approved appointment → check in directly, give badge
    2. otherwise → create a pending request and notify the host to approve
    """
    data = request.get_json()
    visitor_id = data.get('visitor_id')
    host_id = data.get('host_user_id')
    appt_id = data.get('appointment_id')

    if not visitor_id:
        return jsonify({'error': 'visitor_id is required'}), 400
    if not host_id:
        return jsonify({'error': 'host_user_id is required'}), 400

    db = connect_db()

    # blocked visitors can't enter
    banned = db.execute(
        "SELECT * FROM blacklist WHERE visitor_id = ? AND is_active = 1",
        (visitor_id,)
    ).fetchone()
    if banned:
        db.close()
        return jsonify({'error': 'Visitor is blacklisted', 'reason': banned['reason']}), 403

    # catch double check-ins
    already_in = db.execute(
        "SELECT * FROM visit_logs WHERE visitor_id=? AND status='checked_in'",
        (visitor_id,)
    ).fetchone()
    if already_in:
        db.close()
        return jsonify({'error': 'This visitor is already checked in'}), 400

    visitor = as_dict(db.execute("SELECT * FROM visitors WHERE id=?", (visitor_id,)).fetchone())
    host = as_dict(db.execute("SELECT * FROM users WHERE id=?", (host_id,)).fetchone())

    if not host:
        db.close()
        return jsonify({'error': 'Host not found'}), 404

    # --- flow 1: pre-approved appointment → direct check-in ---
    if appt_id:
        appt = as_dict(db.execute(
            "SELECT * FROM visit_requests WHERE id=?", (appt_id,)
        ).fetchone())
        if appt and appt['status'] == 'approved':
            badge = make_badge_id()
            try:
                cursor = db.execute("""
                    INSERT INTO visit_logs (visit_request_id, visitor_id, host_user_id,
                        badge_number, check_in_by, vehicle_number, items_carried,
                        temperature, notes, status)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'checked_in')
                """, (appt_id, visitor_id, host_id, badge, session['user_id'],
                      data.get('vehicle_number'), data.get('items_carried'),
                      data.get('temperature'), data.get('notes')))

                log_id = cursor.lastrowid
                qr_data = (f"Name: {visitor['full_name']}\n"
                           f"Phone: {visitor['phone']}\n"
                           f"Purpose: {appt['purpose']}")
                db.commit()
                db.close()

                logger.info(f"Direct check-in: {visitor['full_name']}, badge={badge}")
                return jsonify({
                    'success': True,
                    'pending': False,
                    'badge_number': badge,
                    'log_id': log_id,
                    'qr_data': qr_data
                }), 201

            except Exception as err:
                db.close()
                logger.error(f"Check-in failed: {err}")
                return jsonify({'error': 'Check-in failed'}), 500

    # --- flow 2: no appointment → send approval request to host ---
    purpose = data.get('purpose') or data.get('notes') or "General Visit"
    today = datetime.now().strftime('%Y-%m-%d')
    time_now = datetime.now().strftime('%H:%M:%S')

    try:
        cursor = db.execute("""
            INSERT INTO visit_requests (visitor_id, host_user_id, purpose,
                expected_date, expected_time, status)
            VALUES (?, ?, ?, ?, ?, 'pending')
        """, (visitor_id, host_id, purpose, today, time_now))
        new_appt_id = cursor.lastrowid

        # ping the host — they need to go to Appointments page and approve
        db.execute("""
            INSERT INTO notifications (user_id, title, message, type)
            VALUES (?, ?, ?, ?)
        """, (host_id, 'Check-in Approval Needed',
              f"{visitor['full_name']} is at the gate. Please approve in Appointments.",
              'warning'))

        db.commit()
        track_action(session['user_id'], 'CREATE_CHECKIN_REQUEST',
                      'visit_requests', new_appt_id, new_data=data)
        db.close()

        logger.info(f"Pending check-in request for {visitor['full_name']} → host {host['full_name']}")
        return jsonify({
            'success': True,
            'pending': True,
            'message': f"Request sent to {host['full_name']} for approval.",
            'appointment_id': new_appt_id
        }), 201

    except Exception as err:
        db.close()
        logger.error(f"Failed to create check-in request: {err}")
        return jsonify({'error': 'Could not submit check-in request'}), 500


@checkin_bp.route('/api/checkout/<int:log_id>', methods=['POST'])
@role_required('admin', 'security')
def process_checkout(log_id):
    """mark a visitor as checked out"""
    data = request.get_json() or {}
    db = connect_db()

    log = as_dict(db.execute("SELECT * FROM visit_logs WHERE id=?", (log_id,)).fetchone())
    if not log:
        db.close()
        return jsonify({'error': 'Visit log not found'}), 404

    if log['status'] != 'checked_in':
        db.close()
        return jsonify({'error': 'Visitor is not currently checked in'}), 400

    try:
        db.execute("""
            UPDATE visit_logs SET check_out_time=?, check_out_by=?,
                   status='checked_out', notes=?
            WHERE id=?
        """, (datetime.now().isoformat(), session['user_id'],
              data.get('notes', log['notes']), log_id))
        db.commit()
        track_action(session['user_id'], 'CHECK_OUT', 'visit_logs', log_id)
        db.close()

        logger.info(f"Checked out visit log #{log_id}")
        return jsonify({'success': True})

    except Exception as err:
        db.close()
        logger.error(f"Checkout failed for log #{log_id}: {err}")
        return jsonify({'error': 'Checkout failed'}), 500


@checkin_bp.route('/api/checkout/badge/<badge>', methods=['POST'])
@role_required('admin', 'security')
def checkout_by_badge(badge):
    """check out a visitor using their badge number (scanned at gate)"""
    db = connect_db()
    log = as_dict(db.execute(
        "SELECT * FROM visit_logs WHERE badge_number=? AND status='checked_in'",
        (badge,)
    ).fetchone())

    if not log:
        db.close()
        return jsonify({'error': 'No active visit found for this badge'}), 404

    try:
        db.execute("""
            UPDATE visit_logs SET check_out_time=?, check_out_by=?, status='checked_out'
            WHERE id=?
        """, (datetime.now().isoformat(), session['user_id'], log['id']))
        db.commit()
        track_action(session['user_id'], 'CHECK_OUT', 'visit_logs', log['id'])
        db.close()

        logger.info(f"Badge checkout: {badge}")
        return jsonify({'success': True, 'visitor_id': log['visitor_id']})

    except Exception as err:
        db.close()
        logger.error(f"Badge checkout failed ({badge}): {err}")
        return jsonify({'error': 'Checkout failed'}), 500


@checkin_bp.route('/api/active-visitors', methods=['GET'])
@role_required('admin', 'security', 'employee')
def who_is_inside():
    """list everyone currently in the building with their duration"""
    db = connect_db()
    visitors = as_list(db.execute("""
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
