"""iSewa - Sistem Sewa iPhone. Tugas Secure Containerized Application."""
import logging
import os
import re
import sqlite3
from datetime import date, timedelta

from flask import Flask, abort, flash, g, redirect, render_template, request, session, url_for
from flask_wtf.csrf import CSRFError, CSRFProtect
from werkzeug.security import check_password_hash, generate_password_hash

import db
from db import execute, get_db, query
from security import (audit, authenticate, can, load_user, login_required,
                      password_problem, permission_required, set_security_headers)

csrf = CSRFProtect()


def require_env(name):
    value = os.environ.get(name, "")
    if not value:
        raise RuntimeError(f"Environment variable {name} wajib diisi (lihat .env.example).")
    return value


def init_database(path):
    """Buat tabel; pada database baru, buat akun awal dari environment variable."""
    conn = db.connect(path)
    try:
        conn.executescript(db.SCHEMA)
        db.migrate_staff_to_user(conn)
        if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
            for role in ("admin", "user"):
                env_name = f"{role.upper()}_PASSWORD"
                password = require_env(env_name)
                problem = password_problem(password)
                if problem:
                    raise RuntimeError(f"{env_name}: {problem}")
                conn.execute(
                    "INSERT INTO users (username, password_hash, role, created_at) VALUES (?,?,?,?)",
                    (role, generate_password_hash(password), role, db.now().isoformat()),
                )
        if conn.execute("SELECT COUNT(*) FROM units").fetchone()[0] == 0:
            conn.executemany(
                "INSERT INTO units (code, model, storage, color, daily_price) VALUES (?,?,?,?,?)",
                db.SAMPLE_UNITS,
            )
        conn.commit()
    finally:
        conn.close()


def field(name, label, max_len=100, pattern=None):
    value = request.form.get(name, "").strip()
    if not value:
        raise ValueError(f"{label} wajib diisi.")
    if len(value) > max_len or (pattern and not re.fullmatch(pattern, value)):
        raise ValueError(f"Format {label} tidak valid.")
    return value


def int_field(name, label, low, high):
    try:
        value = int(request.form.get(name, ""))
    except ValueError:
        raise ValueError(f"{label} harus berupa angka.") from None
    if not low <= value <= high:
        raise ValueError(f"{label} harus antara {low} dan {high}.")
    return value


def get_or_404(table, row_id):
    # Nama tabel hanya berasal dari kode, bukan dari input pengguna.
    sql = {"units": "SELECT * FROM units WHERE id = ?",
           "customers": "SELECT * FROM customers WHERE id = ?",
           "rentals": "SELECT * FROM rentals WHERE id = ?",
           "users": "SELECT * FROM users WHERE id = ?"}[table]
    row = query(sql, (row_id,), one=True)
    if row is None:
        abort(404)
    return row


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.update(
        DATABASE=os.environ.get("DATABASE_PATH", os.path.join(app.root_path, "data", "isewa.db")),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Strict",
        SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "0") == "1",
        PERMANENT_SESSION_LIFETIME=timedelta(minutes=30),
        MAX_CONTENT_LENGTH=64 * 1024,
    )
    if test_config:
        app.config.update(test_config)
    if not app.config.get("SECRET_KEY"):
        app.config["SECRET_KEY"] = require_env("SECRET_KEY")
    if len(app.config["SECRET_KEY"]) < 32:
        raise RuntimeError("SECRET_KEY minimal 32 karakter.")

    os.makedirs(os.path.dirname(app.config["DATABASE"]), exist_ok=True)
    init_database(app.config["DATABASE"])

    csrf.init_app(app)
    app.logger.setLevel(logging.INFO)
    app.teardown_appcontext(db.close_db)
    app.before_request(load_user)
    app.after_request(set_security_headers)

    @app.context_processor
    def inject():
        return {"user": g.get("user"), "can": can, "today": db.now().date().isoformat()}

    @app.template_filter("rupiah")
    def rupiah(value):
        return "Rp" + f"{int(value or 0):,}".replace(",", ".")

    @app.template_filter("mask_nik")
    def mask_nik(value):
        return value if can("customer.view_nik") else value[:4] + "••••••••" + value[-4:]

    register_routes(app)
    return app


def register_routes(app):
    # ---------- Authentication ----------
    @app.route("/login", methods=["GET", "POST"])
    def login():
        if g.user:
            return redirect(url_for("dashboard"))
        if request.method == "POST":
            username = request.form.get("username", "").strip()[:50]
            user = authenticate(username, request.form.get("password", "")[:128])
            if user:
                session.clear()
                session.permanent = True
                session["uid"] = user["id"]
                session["ver"] = user["session_version"]
                audit("LOGIN_BERHASIL", f"role={user['role']}", user["username"])
                return redirect(url_for("dashboard"))
            flash("Login ditolak. Periksa username/password, atau tunggu jika akun terkunci.", "error")
            return render_template("login.html"), 401
        return render_template("login.html")

    @app.post("/logout")
    @login_required
    def logout():
        audit("LOGOUT")
        execute("UPDATE users SET session_version = session_version + 1 WHERE id = ?", (g.user["id"],))
        session.clear()
        return redirect(url_for("login"))

    @app.route("/password", methods=["GET", "POST"])
    @login_required
    def change_password():
        if request.method == "POST":
            new = request.form.get("new", "")
            problem = password_problem(new)
            if not check_password_hash(g.user["password_hash"], request.form.get("old", "")):
                flash("Password lama salah.", "error")
            elif problem:
                flash(problem, "error")
            else:
                execute("UPDATE users SET password_hash = ?, session_version = session_version + 1 "
                        "WHERE id = ?", (generate_password_hash(new), g.user["id"]))
                audit("GANTI_PASSWORD")
                session.clear()
                flash("Password diganti. Silakan login ulang.", "ok")
                return redirect(url_for("login"))
        return render_template("password.html")

    @app.get("/health")
    def health():
        query("SELECT 1")
        return {"status": "ok"}

    # ---------- Dashboard ----------
    @app.get("/")
    @login_required
    def dashboard():
        counts = {r["status"]: r["n"] for r in
                  query("SELECT status, COUNT(*) n FROM units GROUP BY status")}
        today = db.now().date().isoformat()
        stats = {
            "total": sum(counts.values()),
            "tersedia": counts.get("tersedia", 0),
            "disewa": counts.get("disewa", 0),
            "servis": counts.get("servis", 0),
            # Data sewa dan pelanggan hanya dibaca jika role-nya berhak melihatnya.
            "terlambat": query("SELECT COUNT(*) FROM rentals WHERE status = 'aktif' AND due_date < ?",
                          (today,), one=True)[0] if can("rental.read") else None,
            "pelanggan": (query("SELECT COUNT(*) FROM customers", one=True)[0] if can("customer.read") else None),
        }
        revenue = None
        if can("report.revenue"):
            revenue = query("SELECT COALESCE(SUM(total + late_fee),0) FROM rentals "
                            "WHERE status != 'batal'", one=True)[0]
        active = (query(RENTAL_SQL + " WHERE r.status = 'aktif' ORDER BY r.due_date") if can("rental.read") else [])
        return render_template("dashboard.html", stats=stats, revenue=revenue, rentals=active)

    # ---------- Unit iPhone ----------
    @app.get("/units")
    @permission_required("unit.read")
    def units():
        return render_template("units.html", units=query("SELECT * FROM units ORDER BY code"))

    def unit_form_values():
        values = (
            field("code", "Kode unit", 20, r"[A-Za-z0-9-]+").upper(),
            field("model", "Model", 60),
            field("storage", "Kapasitas", 20),
            field("color", "Warna", 30),
            int_field("daily_price", "Harga per hari", 1000, 10_000_000),
        )
        return values

    @app.route("/units/new", methods=["GET", "POST"])
    @permission_required("unit.manage")
    def unit_new():
        if request.method == "POST":
            try:
                v = unit_form_values()
                execute("INSERT INTO units (code, model, storage, color, daily_price) "
                        "VALUES (?,?,?,?,?)", v)
                audit("UNIT_TAMBAH", v[0])
                flash("Unit ditambahkan.", "ok")
                return redirect(url_for("units"))
            except ValueError as err:
                flash(str(err), "error")
            except sqlite3.IntegrityError:
                flash("Kode unit sudah dipakai.", "error")
        return render_template("unit_form.html", unit=None)

    @app.route("/units/<int:unit_id>/edit", methods=["GET", "POST"])
    @permission_required("unit.manage")
    def unit_edit(unit_id):
        unit = get_or_404("units", unit_id)
        if request.method == "POST":
            try:
                v = unit_form_values()
                status = unit["status"]
                if status != "disewa":
                    status = request.form.get("status", status)
                    if status not in ("tersedia", "servis"):
                        raise ValueError("Status tidak valid.")
                execute("UPDATE units SET code=?, model=?, storage=?, color=?, daily_price=?, "
                        "status=? WHERE id=?", (*v, status, unit_id))
                audit("UNIT_UBAH", v[0])
                flash("Unit diperbarui.", "ok")
                return redirect(url_for("units"))
            except ValueError as err:
                flash(str(err), "error")
            except sqlite3.IntegrityError:
                flash("Kode unit sudah dipakai.", "error")
        return render_template("unit_form.html", unit=unit)

    @app.post("/units/<int:unit_id>/delete")
    @permission_required("unit.manage")
    def unit_delete(unit_id):
        unit = get_or_404("units", unit_id)
        try:
            execute("DELETE FROM units WHERE id = ?", (unit_id,))
            audit("UNIT_HAPUS", unit["code"])
            flash("Unit dihapus.", "ok")
        except sqlite3.IntegrityError:
            flash("Unit punya riwayat sewa, tidak bisa dihapus.", "error")
        return redirect(url_for("units"))

    # ---------- Pelanggan ----------
    @app.get("/customers")
    @permission_required("customer.read")
    def customers():
        return render_template("customers.html",
                               customers=query("SELECT * FROM customers ORDER BY name"))

    def customer_form(customer):
        if request.method == "POST":
            try:
                name = field("name", "Nama", 80)
                phone = field("phone", "No. HP", 16, r"\+?[0-9]{9,15}")
                address = field("address", "Alamat", 200)
                # NIK hanya boleh diubah oleh role yang boleh melihatnya penuh.
                if customer is None or can("customer.view_nik"):
                    nik = field("nik", "NIK", 16, r"[0-9]{16}")
                else:
                    nik = customer["nik"]
                if customer is None:
                    execute("INSERT INTO customers (name, nik, phone, address) VALUES (?,?,?,?)",
                            (name, nik, phone, address))
                    audit("PELANGGAN_TAMBAH", name)
                else:
                    execute("UPDATE customers SET name=?, nik=?, phone=?, address=? WHERE id=?",
                            (name, nik, phone, address, customer["id"]))
                    audit("PELANGGAN_UBAH", name)
                flash("Data pelanggan disimpan.", "ok")
                return redirect(url_for("customers"))
            except ValueError as err:
                flash(str(err), "error")
            except sqlite3.IntegrityError:
                flash("NIK sudah terdaftar.", "error")
        return render_template("customer_form.html", customer=customer)

    @app.route("/customers/new", methods=["GET", "POST"])
    @permission_required("customer.write")
    def customer_new():
        return customer_form(None)

    @app.route("/customers/<int:customer_id>/edit", methods=["GET", "POST"])
    @permission_required("customer.write")
    def customer_edit(customer_id):
        return customer_form(get_or_404("customers", customer_id))

    @app.post("/customers/<int:customer_id>/delete")
    @permission_required("customer.delete")
    def customer_delete(customer_id):
        customer = get_or_404("customers", customer_id)
        try:
            execute("DELETE FROM customers WHERE id = ?", (customer_id,))
            audit("PELANGGAN_HAPUS", customer["name"])
            flash("Pelanggan dihapus.", "ok")
        except sqlite3.IntegrityError:
            flash("Pelanggan punya riwayat sewa, tidak bisa dihapus.", "error")
        return redirect(url_for("customers"))

    # ---------- Transaksi sewa ----------
    @app.get("/rentals")
    @permission_required("rental.read")
    def rentals():
        return render_template("rentals.html", rentals=query(RENTAL_SQL + " ORDER BY r.id DESC"))

    @app.route("/rentals/new", methods=["GET", "POST"])
    @permission_required("rental.create")
    def rental_new():
        if request.method == "POST":
            try:
                unit_id = int_field("unit_id", "Unit", 1, 10**9)
                customer_id = int_field("customer_id", "Pelanggan", 1, 10**9)
                days = int_field("days", "Lama sewa (hari)", 1, 30)
                unit = get_or_404("units", unit_id)
                get_or_404("customers", customer_id)
                conn = get_db()
                with conn:  # satu transaksi: unit tidak bisa disewa dua kali
                    changed = conn.execute(
                        "UPDATE units SET status='disewa' WHERE id=? AND status='tersedia'",
                        (unit_id,)).rowcount
                    if not changed:
                        raise ValueError("Unit sedang tidak tersedia.")
                    start = db.now().date()
                    # Harga diambil dari database, bukan dari form.
                    conn.execute(
                        "INSERT INTO rentals (unit_id, customer_id, created_by, start_date, "
                        "due_date, daily_price, total) VALUES (?,?,?,?,?,?,?)",
                        (unit_id, customer_id, g.user["id"], start.isoformat(),
                         (start + timedelta(days=days)).isoformat(),
                         unit["daily_price"], unit["daily_price"] * days))
                audit("SEWA_BUAT", f"{unit['code']} selama {days} hari")
                flash("Transaksi sewa dibuat.", "ok")
                return redirect(url_for("rentals"))
            except ValueError as err:
                flash(str(err), "error")
        return render_template(
            "rental_form.html",
            units=query("SELECT * FROM units WHERE status='tersedia' ORDER BY code"),
            customers=query("SELECT * FROM customers ORDER BY name"))

    def close_rental(rental_id, status):
        rental = get_or_404("rentals", rental_id)
        today = db.now().date()
        late_fee = 0
        if status == "selesai":
            late_days = max((today - date.fromisoformat(rental["due_date"])).days, 0)
            late_fee = late_days * rental["daily_price"]
        conn = get_db()
        with conn:
            changed = conn.execute(
                "UPDATE rentals SET status=?, return_date=?, late_fee=? WHERE id=? AND status='aktif'",
                (status, today.isoformat(), late_fee, rental_id)).rowcount
            if changed:
                conn.execute("UPDATE units SET status='tersedia' WHERE id=?", (rental["unit_id"],))
        if not changed:
            flash("Transaksi sudah ditutup.", "error")
        else:
            audit("SEWA_KEMBALI" if status == "selesai" else "SEWA_BATAL", f"transaksi #{rental_id}")
            flash("Unit dikembalikan." if status == "selesai" else "Transaksi dibatalkan.", "ok")
        return redirect(url_for("rentals"))

    @app.post("/rentals/<int:rental_id>/return")
    @permission_required("rental.return")
    def rental_return(rental_id):
        return close_rental(rental_id, "selesai")

    @app.post("/rentals/<int:rental_id>/cancel")
    @permission_required("rental.cancel")
    def rental_cancel(rental_id):
        return close_rental(rental_id, "batal")

    # ---------- Khusus Admin ----------
    @app.get("/admin/logs")
    @permission_required("log.read")
    def admin_logs():
        return render_template("logs.html",
                               logs=query("SELECT * FROM audit_logs ORDER BY id DESC LIMIT 200"))

    # ---------- Error ----------
    def error_page(code, title, message):
        return render_template("error.html", code=code, title=title, message=message), code

    app.register_error_handler(403, lambda e: error_page(
        403, "Access Denied", "Role Anda tidak memiliki izin untuk halaman atau aksi ini."))
    app.register_error_handler(404, lambda e: error_page(
        404, "Tidak Ditemukan", "Halaman atau data yang diminta tidak ada."))
    app.register_error_handler(CSRFError, lambda e: error_page(
        400, "Permintaan Ditolak", "Token keamanan (CSRF) tidak valid. Muat ulang halaman."))


RENTAL_SQL = """
SELECT r.*, u.code, u.model, c.name AS customer, s.username AS officer
FROM rentals r
JOIN units u ON u.id = r.unit_id
JOIN customers c ON c.id = r.customer_id
LEFT JOIN users s ON s.id = r.created_by
"""


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=5000, debug=False)