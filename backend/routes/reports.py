import logging
from datetime import datetime, timedelta
from flask import Blueprint, request, jsonify
from db import connect_db, as_list
from middleware import login_required

logger = logging.getLogger('vms.reports')
reports_bp = Blueprint('reports', __name__)


@reports_bp.route('/api/reports/visits', methods=['GET'])
@login_required
def visit_report():
    """generate a visit report for a date range, with optional category filter.
    also calculates summary stats (total, avg duration, etc.)"""
    db = connect_db()

    date_from = request.args.get('from',
                                 (datetime.now() - timedelta(days=30)).strftime('%Y-%m-%d'))
    date_to = request.args.get('to', datetime.now().strftime('%Y-%m-%d'))
    category = request.args.get('category', '')

    query = """
        SELECT vl.id, vl.badge_number, vl.check_in_time, vl.check_out_time,
               vl.status, vl.vehicle_number, vl.temperature,
               v.full_name, v.phone, v.company, v.email,
               vc.name as category_name, vc.color as category_color,
               u.full_name as host_name, u.department,
               ROUND((JULIANDAY(COALESCE(vl.check_out_time, 'now'))
                      - JULIANDAY(vl.check_in_time)) * 24 * 60) as duration_mins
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
    visits = as_list(db.execute(query, params).fetchall())

    # quick summary math
    checked_out = [v for v in visits if v['status'] == 'checked_out']
    total_duration = sum(v['duration_mins'] or 0 for v in checked_out)
    avg_duration = round(total_duration / max(1, len(checked_out)), 1)

    summary = {
        'total': len(visits),
        'checked_out': len(checked_out),
        'still_inside': sum(1 for v in visits if v['status'] == 'checked_in'),
        'avg_duration': avg_duration
    }

    db.close()
    return jsonify({
        'visits': visits,
        'summary': summary,
        'date_from': date_from,
        'date_to': date_to
    })


@reports_bp.route('/api/reports/overstay', methods=['GET'])
@login_required
def overstay_report():
    """find visitors who've been inside longer than the threshold.
    default is 8 hours — adjust with ?hours=N query param."""
    db = connect_db()
    threshold = int(request.args.get('hours', 8))

    overstay = as_list(db.execute(f"""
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
    if overstay:
        logger.warning(f"Overstay alert: {len(overstay)} visitors over {threshold}h")

    return jsonify({'overstay_visitors': overstay})
