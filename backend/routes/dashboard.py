import logging
from datetime import datetime
from flask import Blueprint, session, jsonify
from db import connect_db, as_list
from middleware import login_required

logger = logging.getLogger('vms.dashboard')
dashboard_bp = Blueprint('dashboard', __name__)


@dashboard_bp.route('/api/dashboard/stats', methods=['GET'])
@login_required
def load_dashboard_data():
    """pulls all the numbers the dashboard page needs in one shot.
    admins/security see org-wide stats, regular employees only
    see visitors assigned to them."""
    db = connect_db()
    today = datetime.now().strftime('%Y-%m-%d')
    uid = session['user_id']
    role = session['role']
    stats = {}

    try:
        # employees only see their own visitors
        is_restricted = role not in ('admin', 'security')

        if is_restricted:
            stats['today_visitors'] = db.execute(
                "SELECT COUNT(*) as cnt FROM visit_logs WHERE DATE(check_in_time) = ? AND host_user_id = ?",
                (today, uid)
            ).fetchone()['cnt']

            stats['currently_inside'] = db.execute(
                "SELECT COUNT(*) as cnt FROM visit_logs WHERE status = 'checked_in' AND host_user_id = ?",
                (uid,)
            ).fetchone()['cnt']

            stats['pending_approvals'] = db.execute(
                "SELECT COUNT(*) as cnt FROM visit_requests WHERE status = 'pending' AND host_user_id = ?",
                (uid,)
            ).fetchone()['cnt']

            stats['total_visitors'] = db.execute(
                "SELECT COUNT(DISTINCT visitor_id) as cnt FROM visit_requests WHERE host_user_id = ?",
                (uid,)
            ).fetchone()['cnt']

            # last 7 days trend for this host
            trend = db.execute("""
                SELECT DATE(check_in_time) as date, COUNT(*) as count
                FROM visit_logs
                WHERE check_in_time >= DATE('now', '-7 days') AND host_user_id = ?
                GROUP BY DATE(check_in_time) ORDER BY date
            """, (uid,)).fetchall()
            stats['weekly_trend'] = as_list(trend)

            # category breakdown
            by_cat = db.execute("""
                SELECT vc.name, vc.color, COUNT(*) as count
                FROM visit_logs vl
                JOIN visitors v ON vl.visitor_id = v.id
                JOIN visitor_categories vc ON v.category_id = vc.id
                WHERE DATE(vl.check_in_time) = ? AND vl.host_user_id = ?
                GROUP BY vc.name, vc.color
            """, (today, uid)).fetchall()
            stats['by_category'] = as_list(by_cat)

            # recent visits for this host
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
            """, (uid,)).fetchall()
            stats['recent_activity'] = as_list(recent)

        else:
            # admin/security see everything
            stats['today_visitors'] = db.execute(
                "SELECT COUNT(*) as cnt FROM visit_logs WHERE DATE(check_in_time) = ?", (today,)
            ).fetchone()['cnt']

            stats['currently_inside'] = db.execute(
                "SELECT COUNT(*) as cnt FROM visit_logs WHERE status = 'checked_in'"
            ).fetchone()['cnt']

            stats['pending_approvals'] = db.execute(
                "SELECT COUNT(*) as cnt FROM visit_requests WHERE status = 'pending'"
            ).fetchone()['cnt']

            stats['total_visitors'] = db.execute(
                "SELECT COUNT(*) as cnt FROM visitors"
            ).fetchone()['cnt']

            trend = db.execute("""
                SELECT DATE(check_in_time) as date, COUNT(*) as count
                FROM visit_logs
                WHERE check_in_time >= DATE('now', '-7 days')
                GROUP BY DATE(check_in_time) ORDER BY date
            """).fetchall()
            stats['weekly_trend'] = as_list(trend)

            by_cat = db.execute("""
                SELECT vc.name, vc.color, COUNT(*) as count
                FROM visit_logs vl
                JOIN visitors v ON vl.visitor_id = v.id
                JOIN visitor_categories vc ON v.category_id = vc.id
                WHERE DATE(vl.check_in_time) = ?
                GROUP BY vc.name, vc.color
            """, (today,)).fetchall()
            stats['by_category'] = as_list(by_cat)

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
            stats['recent_activity'] = as_list(recent)

        # monthly chart — same for everyone
        monthly = db.execute("""
            SELECT strftime('%Y-%m', check_in_time) as month, COUNT(*) as count
            FROM visit_logs
            WHERE check_in_time >= DATE('now', '-6 months')
            GROUP BY strftime('%Y-%m', check_in_time)
            ORDER BY month
        """).fetchall()
        stats['monthly_stats'] = as_list(monthly)

    except Exception as err:
        logger.error(f"Failed to load dashboard stats: {err}")
        db.close()
        return jsonify({'error': 'Could not load dashboard data'}), 500

    db.close()
    return jsonify(stats)
