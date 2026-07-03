import logging
from datetime import datetime
from flask import Blueprint, request, jsonify, session
from db import connect_db, as_dict, as_list
from helpers import make_badge_id
from middleware import login_required, role_required, track_action

logger = logging.getLogger('vms.appointments')
appointments_bp = Blueprint('appointments', __name__)


@appointments_bp.route('/api/appointments', methods=['GET'])
@login_required
def list_appointments():
    """fetch appointments — admins see all, employees see only their own"""
    db = connect_db()
    status = request.args.get('status', '')
    date = request.args.get('date', '')
    page = int(request.args.get('page', 1))
    per_page = int(request.args.get('per_page', 20))
    offset = (page - 1) * per_page

    query = """
        SELECT vr.*, v.full_name as visitor_name, v.phone as visitor_phone,
               v.company as visitor_company, v.id_type as visitor_id_type,
               v.id_number as visitor_id_number,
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

    # non-admin users can only see appointments assigned to them
    if session['role'] not in ('admin', 'security'):
        query += " AND vr.host_user_id = ?"
        params.append(session['user_id'])

    total = db.execute(f"SELECT COUNT(*) as cnt FROM ({query})", params).fetchone()['cnt']
    query += f" ORDER BY vr.expected_date DESC, vr.created_at DESC LIMIT {per_page} OFFSET {offset}"

    appointments = as_list(db.execute(query, params).fetchall())
    db.close()
    return jsonify({'appointments': appointments, 'total': total})


@appointments_bp.route('/api/appointments', methods=['POST'])
@login_required
def book_appointment():
    """schedule a new visit appointment"""
    data = request.get_json()

    # basic required field check
    for field in ('visitor_id', 'purpose', 'expected_date'):
        if not data.get(field):
            return jsonify({'error': f'{field} is required'}), 400

    purpose = (data.get('purpose') or '').strip()
    if len(purpose) < 3:
        return jsonify({'error': 'Purpose must be at least 3 characters'}), 400

    db = connect_db()
    try:
        cursor = db.execute("""
            INSERT INTO visit_requests (visitor_id, host_user_id, purpose, expected_date,
                expected_time, expected_duration, visitor_count, pre_approved)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            data['visitor_id'],
            data.get('host_user_id', session['user_id']),
            purpose,
            data['expected_date'],
            data.get('expected_time'),
            data.get('expected_duration', 60),
            data.get('visitor_count', 1),
            data.get('pre_approved', 0)
        ))
        appt_id = cursor.lastrowid

        # let the host know they have a pending visit
        host_id = data.get('host_user_id', session['user_id'])
        visitor = as_dict(db.execute(
            "SELECT * FROM visitors WHERE id=?", (data['visitor_id'],)
        ).fetchone())

        db.execute("""
            INSERT INTO notifications (user_id, title, message, type)
            VALUES (?, ?, ?, ?)
        """, (host_id, 'New Visit Request',
              f"{visitor['full_name']} has an appointment on {data['expected_date']}", 'info'))

        db.commit()
        track_action(session['user_id'], 'CREATE_APPOINTMENT', 'visit_requests',
                      appt_id, new_data=data)
        db.close()

        logger.info(f"Appointment #{appt_id} booked for visitor {data['visitor_id']}")
        return jsonify({'success': True, 'appointment_id': appt_id}), 201

    except Exception as err:
        db.close()
        logger.error(f"Failed to book appointment: {err}")
        return jsonify({'error': 'Could not create appointment'}), 500


@appointments_bp.route('/api/appointments/<int:appt_id>/approve', methods=['POST'])
@role_required('admin', 'employee')
def approve_appointment(appt_id):
    """approve a pending appointment and auto-check the visitor in"""
    data = request.get_json() or {}
    db = connect_db()

    appt = as_dict(db.execute("SELECT * FROM visit_requests WHERE id=?", (appt_id,)).fetchone())
    if not appt:
        db.close()
        return jsonify({'error': 'Appointment not found'}), 404

    if appt['status'] != 'pending':
        db.close()
        return jsonify({'error': f"Can't approve — already {appt['status']}"}), 400

    try:
        # mark as approved
        db.execute("""
            UPDATE visit_requests SET status='approved', approved_by=?,
                   approval_note=?, approved_at=?
            WHERE id=?
        """, (session['user_id'], data.get('note'), datetime.now().isoformat(), appt_id))

        # auto check-in with a badge
        badge = make_badge_id()
        cursor = db.execute("""
            INSERT INTO visit_logs (visit_request_id, visitor_id, host_user_id,
                badge_number, check_in_by, status)
            VALUES (?, ?, ?, ?, ?, 'checked_in')
        """, (appt_id, appt['visitor_id'], appt['host_user_id'], badge, session['user_id']))
        log_id = cursor.lastrowid

        visitor = as_dict(db.execute(
            "SELECT * FROM visitors WHERE id=?", (appt['visitor_id'],)
        ).fetchone())

        # qr pass data — security can scan this at the gate
        qr_data = f"Name: {visitor['full_name']}\nPhone: {visitor['phone']}\nPurpose: {appt['purpose']}"

        # ping all security guards so they know this person is cleared
        guards = as_list(db.execute(
            "SELECT id FROM users WHERE role='security' AND is_active=1"
        ).fetchall())
        for guard in guards:
            db.execute("""
                INSERT INTO notifications (user_id, title, message, type, related_visit_id)
                VALUES (?, ?, ?, ?, ?)
            """, (guard['id'], 'Visitor Approved — Issue QR Pass',
                  f"{visitor['full_name']} (Phone: {visitor['phone']}) approved by "
                  f"{session.get('full_name', 'Host')}. Badge: {badge}. "
                  f"Purpose: {appt['purpose']}.",
                  'success', log_id))

        db.commit()
        track_action(session['user_id'], 'APPROVE_APPOINTMENT', 'visit_requests', appt_id)
        db.close()

        logger.info(f"Appointment #{appt_id} approved, badge {badge} issued")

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

    except Exception as err:
        db.close()
        logger.error(f"Failed to approve appointment #{appt_id}: {err}")
        return jsonify({'error': 'Approval failed'}), 500


@appointments_bp.route('/api/appointments/<int:appt_id>/reject', methods=['POST'])
@role_required('admin', 'employee')
def reject_appointment(appt_id):
    """reject a pending visit request"""
    data = request.get_json() or {}
    db = connect_db()

    appt = as_dict(db.execute("SELECT * FROM visit_requests WHERE id=?", (appt_id,)).fetchone())
    if not appt:
        db.close()
        return jsonify({'error': 'Appointment not found'}), 404

    visitor = as_dict(db.execute(
        "SELECT * FROM visitors WHERE id=?", (appt['visitor_id'],)
    ).fetchone())

    try:
        db.execute("""
            UPDATE visit_requests SET status='rejected', approved_by=?,
                   approval_note=?, approved_at=?
            WHERE id=?
        """, (session['user_id'], data.get('note', 'Rejected'),
              datetime.now().isoformat(), appt_id))

        # tell security so they can inform the visitor
        if visitor:
            reason = data.get('note', 'No reason given')
            guards = as_list(db.execute(
                "SELECT id FROM users WHERE role='security' AND is_active=1"
            ).fetchall())
            for guard in guards:
                db.execute("""
                    INSERT INTO notifications (user_id, title, message, type)
                    VALUES (?, ?, ?, ?)
                """, (guard['id'], 'Visitor Rejected',
                      f"{visitor['full_name']} was REJECTED by "
                      f"{session.get('full_name', 'Host')}. Reason: {reason}. "
                      f"Please inform the visitor.",
                      'danger'))

        db.commit()
        track_action(session['user_id'], 'REJECT_APPOINTMENT', 'visit_requests', appt_id)
        db.close()

        logger.info(f"Appointment #{appt_id} rejected")
        return jsonify({'success': True})

    except Exception as err:
        db.close()
        logger.error(f"Failed to reject appointment #{appt_id}: {err}")
        return jsonify({'error': 'Rejection failed'}), 500


@appointments_bp.route('/api/appointments/<int:appt_id>/status', methods=['GET'])
@login_required
def poll_appointment_status(appt_id):
    """security polls this to check if a pending request got approved/rejected"""
    db = connect_db()
    appt = as_dict(db.execute("SELECT * FROM visit_requests WHERE id=?", (appt_id,)).fetchone())
    if not appt:
        db.close()
        return jsonify({'error': 'Not found'}), 404

    result = {'status': appt['status'], 'appointment_id': appt_id}

    if appt['status'] == 'approved':
        visitor = as_dict(db.execute(
            "SELECT * FROM visitors WHERE id=?", (appt['visitor_id'],)
        ).fetchone())
        log = as_dict(db.execute(
            "SELECT * FROM visit_logs WHERE visit_request_id=? ORDER BY id DESC LIMIT 1",
            (appt_id,)
        ).fetchone())

        result['badge_number'] = log['badge_number'] if log else ''
        result['qr_data'] = (
            f"Name: {visitor['full_name']}\n"
            f"Phone: {visitor['phone']}\n"
            f"Purpose: {appt['purpose']}"
        )
        result['visitor'] = {
            'full_name': visitor['full_name'],
            'phone': visitor['phone'],
            'purpose': appt['purpose']
        }

    elif appt['status'] == 'rejected':
        result['reason'] = appt.get('approval_note', 'No reason given')

    db.close()
    return jsonify(result)
