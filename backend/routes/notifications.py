from flask import Blueprint, session, jsonify
from db import connect_db, as_list
from middleware import login_required

notifications_bp = Blueprint('notifications', __name__)


@notifications_bp.route('/api/notifications', methods=['GET'])
@login_required
def fetch_alerts():
    """get the last 20 notifications for the current user"""
    db = connect_db()
    notifs = as_list(db.execute(
        "SELECT * FROM notifications WHERE user_id=? ORDER BY created_at DESC LIMIT 20",
        (session['user_id'],)
    ).fetchall())

    unread = db.execute(
        "SELECT COUNT(*) as cnt FROM notifications WHERE user_id=? AND is_read=0",
        (session['user_id'],)
    ).fetchone()['cnt']

    db.close()
    return jsonify({'notifications': notifs, 'unread_count': unread})


@notifications_bp.route('/api/notifications/mark-read', methods=['POST'])
@login_required
def dismiss_alerts():
    """mark all current user's notifications as read"""
    db = connect_db()
    db.execute("UPDATE notifications SET is_read=1 WHERE user_id=?", (session['user_id'],))
    db.commit()
    db.close()
    return jsonify({'success': True})
