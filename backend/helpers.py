import hashlib
import secrets
import re
from datetime import datetime


def hash_password(password):
    """pbkdf2 hash with random salt — used when creating accounts"""
    salt = secrets.token_hex(16)
    key = hashlib.pbkdf2_hmac('sha256', password.encode(), salt.encode(), 260000)
    return f"pbkdf2:sha256:260000${salt}${key.hex()}"


def check_password(password, stored_hash):
    """verify a plaintext password against the stored pbkdf2 hash"""
    try:
        parts = stored_hash.split('$')
        if len(parts) != 3:
            return False
        salt = parts[1]
        expected_key = parts[2]
        computed = hashlib.pbkdf2_hmac('sha256', password.encode(), salt.encode(), 260000)
        return computed.hex() == expected_key
    except (ValueError, IndexError):
        return False


def make_badge_id():
    """generate a unique badge like VMS20260703143022AB"""
    ts = datetime.now().strftime('%Y%m%d%H%M%S')
    suffix = secrets.token_hex(2).upper()
    return f"VMS{ts}{suffix}"


# --- input validation ---

def validate_visitor_data(data, require_all=True):
    """check visitor fields before saving.
    returns (ok, error_message) tuple."""
    name = (data.get('full_name') or '').strip()
    phone = (data.get('phone') or '').strip()
    email = (data.get('email') or '').strip()

    if require_all and len(name) < 2:
        return False, "Name must be at least 2 characters"

    if require_all and not re.match(r'^\d{10}$', phone):
        return False, "Phone must be exactly 10 digits"

    # email is optional, but if provided it should look right
    if email and not re.match(r'^[^@\s]+@[^@\s]+\.[^@\s]+$', email):
        return False, "That doesn't look like a valid email"

    return True, None


def validate_user_data(data):
    """check employee/user creation fields.
    returns (ok, error_message) tuple."""
    username = (data.get('username') or '').strip()
    password = data.get('password') or ''
    full_name = (data.get('full_name') or '').strip()
    email = (data.get('email') or '').strip()
    role = data.get('role') or ''

    if len(username) < 3:
        return False, "Username too short (min 3 chars)"

    if len(password) < 6:
        return False, "Password too short (min 6 chars)"

    if len(full_name) < 2:
        return False, "Full name is required"

    if not re.match(r'^[^@\s]+@[^@\s]+\.[^@\s]+$', email):
        return False, "Invalid email address"

    allowed_roles = ('admin', 'employee', 'security', 'manager',
                     'developer', 'hr', 'professor', 'staff',
                     'librarian', 'hod', 'receptionist')
    if role not in allowed_roles:
        return False, f"Invalid role. Must be one of: {', '.join(allowed_roles)}"

    return True, None
