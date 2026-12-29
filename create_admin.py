"""Run this once to make your admin account:  python create_admin.py"""
from getpass import getpass
from werkzeug.security import generate_password_hash
from database import db_setup, execute, query

db_setup()
name = input("Admin name: ").strip()
email = input("Admin email: ").strip().lower()
print("Now type a password (at least 8 characters). Nothing shows on screen while you type. That is normal.")
password = getpass("Password: ")
if not name or "@" not in email or len(password) < 8:
    print("Not saved: fill in everything and use a password of at least 8 characters.")
elif getpass("Password again: ") != password:
    print("Not saved: the two passwords are different.")
else:
    password_hash = generate_password_hash(password, method='pbkdf2:sha256')
    if query("SELECT id FROM users WHERE email=%s", (email,), one=True):
        execute("UPDATE users SET full_name=%s, password_hash=%s, role='admin', status='active' WHERE email=%s",
                (name, password_hash, email))
    else:
        execute("INSERT INTO users (full_name, email, password_hash, role) VALUES (%s, %s, %s, 'admin')",
                (name, email, password_hash))
    print("Admin account is ready. Start the website and log in with this email.")
