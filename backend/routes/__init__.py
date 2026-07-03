# collects all blueprints so app.py can register them in one go

from routes.auth import auth_bp
from routes.dashboard import dashboard_bp
from routes.visitors import visitors_bp
from routes.appointments import appointments_bp
from routes.checkin import checkin_bp
from routes.users import users_bp
from routes.blacklist import blacklist_bp
from routes.notifications import notifications_bp
from routes.reports import reports_bp
from routes.misc import misc_bp

all_blueprints = [
    auth_bp,
    dashboard_bp,
    visitors_bp,
    appointments_bp,
    checkin_bp,
    users_bp,
    blacklist_bp,
    notifications_bp,
    reports_bp,
    misc_bp,
]
