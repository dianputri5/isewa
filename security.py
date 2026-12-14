"""Authentication, authorization (RBAC), audit log, dan security header."""
import re
from datetime import datetime, timedelta
from functools import wraps

from flask import abort, current_app, flash, g, redirect, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from db import execute, now, query

# Hak akses tiap role (prinsip least privilege). Yang tidak tertulis berarti ditolak.
PERMISSIONS = {
    "admin": {
        "unit.read", "unit.manage",
        "customer.read", "customer.write", "customer.delete", "customer.view_nik",
        "rental.read", "rental.create", "rental.return", "rental.cancel",
        "report.revenue", "log.read",
    },
    # User hanya boleh MELIHAT unit iPhone. Tidak ada akses ke Pelanggan dan Transaksi Sewa,
    # dan tidak bisa menambah/mengubah/menghapus unit.
    "user": {"unit.read"},
}

MAX_ATTEMPTS = 5
LOCK_MINUTES = 15
# Hash pembanding agar waktu respons username tidak dikenal mirip dengan password salah.
_DUMMY_HASH = generate_password_hash("dummy-password-for-timing")


def password_problem(password):
    """Kembalikan pesan jika password tidak memenuhi kebijakan, atau None jika aman."""
    if len(password) < 10 or len(password) > 128:
        return "Password harus 10-128 karakter."
    rules = [r"[a-z]", r"[A-Z]", r"[0-9]", r"[^A-Za-z0-9]"]
    if not all(re.search(rule, password) for rule in rules):
        return "Password wajib memuat huruf kecil, huruf besar, angka, dan simbol."
    return None


def client_ip():
    return request.remote_addr or "-"


def audit(action, detail="", username=None):
    if username is None:
        user = g.get("user")
        username = user["username"] if user else "anonim"
    execute(
        "INSERT INTO audit_logs (at, username, ip, action, detail) VALUES (?,?,?,?,?)",
        (now().strftime("%Y-%m-%d %H:%M:%S"), username[:50], client_ip(), action, detail[:200]),
    )
    current_app.logger.info("AUDIT user=%r ip=%s action=%s detail=%r",
                            username[:50], client_ip(), action, detail[:200])


def authenticate(username, password):
    """Verifikasi login. Mengembalikan baris user jika berhasil, selain itu None."""
    user = query("SELECT * FROM users WHERE username = ?", (username,), one=True)
    if user is None:
        check_password_hash(_DUMMY_HASH, password)
        audit("LOGIN_GAGAL", "username tidak dikenal", username or "-")
        return None
    if user["locked_until"]:
        if datetime.fromisoformat(user["locked_until"]) > now():
            audit("LOGIN_DITOLAK", "akun terkunci sementara", username)
            return None
        execute("UPDATE users SET failed_attempts = 0, locked_until = NULL WHERE id = ?",
                (user["id"],))
    if not check_password_hash(user["password_hash"], password):
        execute("UPDATE users SET failed_attempts = failed_attempts + 1 WHERE id = ?",
                (user["id"],))
        count = query("SELECT failed_attempts FROM users WHERE id = ?",
                      (user["id"],), one=True)[0]
        audit("LOGIN_GAGAL", f"password salah ({count}/{MAX_ATTEMPTS})", username)
        if count >= MAX_ATTEMPTS:
            until = (now() + timedelta(minutes=LOCK_MINUTES)).isoformat()
            execute("UPDATE users SET locked_until = ? WHERE id = ?", (until, user["id"]))
            audit("AKUN_DIKUNCI", f"{LOCK_MINUTES} menit", username)
        return None
    if not user["active"]:
        audit("LOGIN_DITOLAK", "akun nonaktif", username)
        return None
    execute("UPDATE users SET failed_attempts = 0, locked_until = NULL WHERE id = ?",
            (user["id"],))
    return user


def load_user():
    """Zero Trust: identitas dan role diperiksa ulang ke database pada SETIAP request."""
    g.user = None
    uid = session.get("uid")
    if uid is None:
        return
    user = query("SELECT * FROM users WHERE id = ? AND active = 1", (uid,), one=True)
    if user is None or user["session_version"] != session.get("ver"):
        session.clear()
        return
    g.user = user


def can(permission):
    user = g.get("user")
    return bool(user) and permission in PERMISSIONS.get(user["role"], set())


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            flash("Silakan login terlebih dahulu.", "warn")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def permission_required(permission):
    def decorator(view):
        @wraps(view)
        @login_required
        def wrapped(*args, **kwargs):
            if not can(permission):
                audit("AKSES_DITOLAK", f"{request.method} {request.path}")
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return decorator


def set_security_headers(response):
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'"
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    if request.endpoint != "static":
        response.headers["Cache-Control"] = "no-store"
    return response
