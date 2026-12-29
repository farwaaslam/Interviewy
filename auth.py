"""Registration, login, logout, profile, and the checks that protect other routes."""
import re
import secrets
from functools import wraps
import mysql.connector
from flask import Blueprint, jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash
from database import execute, query

auth_routes = Blueprint('auth', __name__, url_prefix='/api')
GUEST_DOMAIN = '@guest.interviewy'   # demo visitors get an address that cannot receive email
DEGREES = ('bachelors', 'masters', 'mphil', 'phd', 'other')


def current_user():
    """Return the logged-in user, or None. Blocked users count as logged out."""
    user_id = session.get('user_id')
    if not user_id:
        return None
    return query("SELECT id, full_name, email, role, major, degree_level, created_at "
                 "FROM users WHERE id=%s AND status='active'", (user_id,), one=True)


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        user = current_user()
        if not user:
            return jsonify({"error": "Please log in first."}), 401
        return view(user, *args, **kwargs)
    return wrapper


def admin_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        user = current_user()
        if not user:
            return jsonify({"error": "Please log in first."}), 401
        if user['role'] != 'admin':
            return jsonify({"error": "Only an admin can do this."}), 403
        return view(user, *args, **kwargs)
    return wrapper


def get_data():
    """Read the JSON body safely."""
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def text_value(data, key):
    value = data.get(key)
    return value.strip() if isinstance(value, str) else ""


def check_details(name, major, degree):
    if not 2 <= len(name) <= 100:
        return "Name must be 2 to 100 characters."
    if not 2 <= len(major) <= 100:
        return "Major must be 2 to 100 characters."
    if degree not in DEGREES:
        return "Please choose a degree level."
    return None


@auth_routes.route('/register', methods=['POST'])
def register():
    data = get_data()
    name, email = text_value(data, 'full_name'), text_value(data, 'email').lower()
    major, degree = text_value(data, 'major'), text_value(data, 'degree_level')
    password = data.get('password') if isinstance(data.get('password'), str) else ""
    error = check_details(name, major, degree)
    if not error and (len(email) > 255 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email)):
        error = "Please enter a valid email."
    if not error and not 8 <= len(password) <= 128:
        error = "Password must be 8 to 128 characters."
    if error:
        return jsonify({"error": error}), 400
    password_hash = generate_password_hash(password, method='pbkdf2:sha256')
    # An email from an old interview has no password yet, so its owner can finish the account here
    existing = query("SELECT id, password_hash FROM users WHERE email=%s", (email,), one=True)
    if existing and existing['password_hash']:
        return jsonify({"error": "This email is already registered. Please log in."}), 409
    if existing:
        execute("UPDATE users SET full_name=%s, password_hash=%s, major=%s, degree_level=%s "
                "WHERE id=%s AND password_hash IS NULL", (name, password_hash, major, degree, existing['id']))
        user_id = existing['id']
    else:
        try:
            user_id, _ = execute("INSERT INTO users (full_name, email, password_hash, major, degree_level) "
                                 "VALUES (%s, %s, %s, %s, %s)", (name, email, password_hash, major, degree))
        except mysql.connector.IntegrityError:
            return jsonify({"error": "This email is already registered. Please log in."}), 409
    session.clear()
    session['user_id'] = user_id
    return jsonify({"role": "user"})


# "Try Demo" button: visitors can use the website without registering
@auth_routes.route('/guest', methods=['POST'])
def guest_login():
    code = secrets.token_hex(4)
    user_id, _ = execute(
        "INSERT INTO users (full_name, email, password_hash, major, degree_level) VALUES (%s, %s, %s, %s, %s)",
        (f"Guest {code[:4]}", f"guest-{code}{GUEST_DOMAIN}",
         generate_password_hash(secrets.token_hex(16), method='pbkdf2:sha256'), "Computer Science", "bachelors"))
    session.clear()
    session['user_id'] = user_id
    return jsonify({"role": "user"})


@auth_routes.route('/login', methods=['POST'])
def login():
    data = get_data()
    password = data.get('password') if isinstance(data.get('password'), str) else ""
    user = query("SELECT id, password_hash, role, status FROM users WHERE email=%s",
                 (text_value(data, 'email').lower(),), one=True)
    if not user or not user['password_hash'] or not check_password_hash(user['password_hash'], password):
        return jsonify({"error": "Wrong email or password."}), 401
    if user['status'] == 'blocked':
        return jsonify({"error": "Your account is blocked. Please contact the admin."}), 403
    session.clear()
    session['user_id'] = user['id']
    return jsonify({"role": user['role']})


@auth_routes.route('/logout', methods=['POST'])
def logout():
    session.clear()
    return jsonify({"success": True})


@auth_routes.route('/me', methods=['GET'])
@login_required
def me(user):
    return jsonify(user)


@auth_routes.route('/profile', methods=['PUT'])
@login_required
def update_profile(user):
    data = get_data()
    name, major, degree = text_value(data, 'full_name'), text_value(data, 'major'), text_value(data, 'degree_level')
    error = check_details(name, major, degree)
    if error:
        return jsonify({"error": error}), 400
    execute("UPDATE users SET full_name=%s, major=%s, degree_level=%s WHERE id=%s",
            (name, major, degree, user['id']), user['id'])
    return jsonify({"message": "Profile updated."})


@auth_routes.route('/change_password', methods=['POST'])
@login_required
def change_password(user):
    data = get_data()
    current, new = str(data.get('current_password') or ""), str(data.get('new_password') or "")
    saved = query("SELECT password_hash FROM users WHERE id=%s", (user['id'],), one=True)
    if not check_password_hash(saved['password_hash'], current):
        return jsonify({"error": "Current password is wrong."}), 400
    if not 8 <= len(new) <= 128:
        return jsonify({"error": "New password must be 8 to 128 characters."}), 400
    execute("UPDATE users SET password_hash=%s WHERE id=%s",
            (generate_password_hash(new, method='pbkdf2:sha256'), user['id']))
    return jsonify({"message": "Password changed."})
