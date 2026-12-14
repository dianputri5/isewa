"""Lapisan data aplikasi desktop.

Tidak ada server: GUI memakai database SQLite yang sama dengan versi web, dan memanggil
kode keamanan yang sama (authenticate, audit, PERMISSIONS, kebijakan password). Semua
operasi dijalankan di dalam konteks request Flask buatan supaya `db.query` dan `audit`
berperilaku identik dengan aplikasi web, termasuk pencatatan log aktivitas.

Aturan Zero Trust tetap berlaku: tiap operasi memeriksa ulang ke database bahwa akun masih
aktif, lalu memeriksa izin role. Menyembunyikan tombol di GUI bukan kontrol keamanan.
"""
import os
import re
import secrets
import sqlite3
import sys
from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from flask import g  # noqa: E402
from werkzeug.security import check_password_hash, generate_password_hash  # noqa: E402

import db  # noqa: E402
from security import PERMISSIONS, audit, authenticate, password_problem  # noqa: E402


class ServiceError(ValueError):
    """Kesalahan yang pesannya aman ditampilkan langsung ke pengguna."""


class SessionExpired(ServiceError):
    """Akun dinonaktifkan atau dihapus saat sesi berjalan."""


def load_env(path=None):
    """Baca .env (tahan terhadap akhir baris Windows CRLF). Nilai yang sudah ada tidak ditimpa."""
    path = Path(path or ROOT / ".env")
    if not path.exists():
        return False
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip())
    return True


def rupiah(value):
    return "Rp" + f"{int(value or 0):,}".replace(",", ".")


def _field(value, label, max_len=100, pattern=None):
    value = (value or "").strip()
    if not value:
        raise ServiceError(f"{label} wajib diisi.")
    if len(value) > max_len or (pattern and not re.fullmatch(pattern, value)):
        raise ServiceError(f"Format {label} tidak valid.")
    return value


def _int(value, label, low, high):
    try:
        number = int(str(value).strip())
    except ValueError:
        raise ServiceError(f"{label} harus berupa angka.") from None
    if not low <= number <= high:
        raise ServiceError(f"{label} harus antara {low} dan {high}.")
    return number


class Service:
    def __init__(self):
        self.env_found = load_env()
        # Kunci sesi tidak dipakai GUI, tetapi create_app() mewajibkannya.
        os.environ.setdefault("SECRET_KEY", secrets.token_hex(32))
        import app as webapp
        self.webapp = webapp
        try:
            self.app = webapp.create_app()
        except RuntimeError as err:
            raise ServiceError(
                f"{err}\nJalankan `python buat_env.py` dulu untuk membuat file .env.") from None
        self.user = None

    # ---------- infrastruktur ----------
    @contextmanager
    def _ctx(self, permission=None):
        with self.app.test_request_context("/", environ_base={"REMOTE_ADDR": "desktop"}):
            if self.user is not None:
                fresh = db.query("SELECT * FROM users WHERE id = ? AND active = 1",
                                 (self.user["id"],), one=True)
                if fresh is None or fresh["session_version"] != self.user["session_version"]:
                    self.user = None
                    raise SessionExpired("Sesi berakhir. Silakan masuk lagi.")
                self.user = dict(fresh)
            g.user = self.user
            if permission and not self.can(permission):
                audit("AKSES_DITOLAK", f"desktop {permission}")
                raise ServiceError("Role Anda tidak memiliki izin untuk aksi ini.")
            yield

    def can(self, permission):
        return bool(self.user) and permission in PERMISSIONS.get(self.user["role"], set())

    # ---------- sesi ----------
    def login(self, username, password):
        username = (username or "").strip()[:50]
        with self.app.test_request_context("/", environ_base={"REMOTE_ADDR": "desktop"}):
            g.user = None
            user = authenticate(username, (password or "")[:128])
            if user is None:
                raise ServiceError("Login ditolak. Periksa username/password, atau tunggu jika akun terkunci.")
            audit("LOGIN_BERHASIL", f"role={user['role']} (desktop)", user["username"])
            self.user = dict(user)
        return self.user

    def logout(self):
        if self.user:
            try:
                with self._ctx():
                    audit("LOGOUT", "desktop")
                    db.execute("UPDATE users SET session_version = session_version + 1 WHERE id = ?",
                               (self.user["id"],))
            except SessionExpired:
                pass
        self.user = None

    def change_password(self, old, new):
        with self._ctx():
            if not check_password_hash(self.user["password_hash"], old or ""):
                raise ServiceError("Password lama salah.")
            problem = password_problem(new or "")
            if problem:
                raise ServiceError(problem)
            db.execute("UPDATE users SET password_hash = ?, session_version = session_version + 1 "
                       "WHERE id = ?", (generate_password_hash(new), self.user["id"]))
            audit("GANTI_PASSWORD", "desktop")
            self.user = None

    # ---------- ringkasan ----------
    def today(self):
        return db.now().date()

    def dashboard(self):
        with self._ctx():
            today = self.today().isoformat()
            counts = {r["status"]: r["n"] for r in
                      db.query("SELECT status, COUNT(*) n FROM units GROUP BY status")}
            out = {
                "today": today,
                "total": sum(counts.values()),
                "tersedia": counts.get("tersedia", 0),
                "disewa": counts.get("disewa", 0),
                "servis": counts.get("servis", 0),
                "terlambat": None, "pelanggan": None, "revenue": None,
                "series": [], "active": [], "available": [],
            }
            if self.can("rental.read"):
                out["terlambat"] = db.query(
                    "SELECT COUNT(*) FROM rentals WHERE status='aktif' AND due_date < ?",
                    (today,), one=True)[0]
                out["active"] = [dict(r) for r in db.query(
                    self.webapp.RENTAL_SQL + " WHERE r.status = 'aktif' ORDER BY r.due_date")]
            if self.can("customer.read"):
                out["pelanggan"] = db.query("SELECT COUNT(*) FROM customers", one=True)[0]
            if self.can("report.revenue"):
                out["revenue"] = db.query(
                    "SELECT COALESCE(SUM(total + late_fee),0) FROM rentals WHERE status != 'batal'",
                    one=True)[0]
                start = (self.today() - timedelta(days=13)).isoformat()
                per_day = {r[0]: r[1] for r in db.query(
                    "SELECT start_date, SUM(total) FROM rentals WHERE status != 'batal' "
                    "AND start_date >= ? GROUP BY start_date", (start,))}
                out["series"] = [(self.today() - timedelta(days=13 - i),
                                  per_day.get((self.today() - timedelta(days=13 - i)).isoformat(), 0))
                                 for i in range(14)]
            out["available"] = [dict(r) for r in db.query(
                "SELECT * FROM units WHERE status='tersedia' ORDER BY code")]
            return out

    # ---------- unit ----------
    def units(self):
        with self._ctx("unit.read"):
            rows = [dict(r) for r in db.query("SELECT * FROM units ORDER BY code")]
            if self.can("rental.read"):
                due = {r["unit_id"]: r["due_date"] for r in db.query(
                    "SELECT unit_id, due_date FROM rentals WHERE status='aktif'")}
                for row in rows:
                    row["due_date"] = due.get(row["id"])
            return rows

    def unit_save(self, unit_id, form):
        with self._ctx("unit.manage"):
            values = (
                _field(form.get("code"), "Kode unit", 20, r"[A-Za-z0-9-]+").upper(),
                _field(form.get("model"), "Model", 60),
                _field(form.get("storage"), "Kapasitas", 20),
                _field(form.get("color"), "Warna", 30),
                _int(form.get("daily_price"), "Harga per hari", 1000, 10_000_000),
            )
            try:
                if unit_id is None:
                    db.execute("INSERT INTO units (code, model, storage, color, daily_price) "
                               "VALUES (?,?,?,?,?)", values)
                    audit("UNIT_TAMBAH", values[0])
                else:
                    unit = db.query("SELECT * FROM units WHERE id = ?", (unit_id,), one=True)
                    if unit is None:
                        raise ServiceError("Unit tidak ditemukan.")
                    status = unit["status"]
                    if status != "disewa":
                        status = form.get("status", status)
                        if status not in ("tersedia", "servis"):
                            raise ServiceError("Status tidak valid.")
                    db.execute("UPDATE units SET code=?, model=?, storage=?, color=?, daily_price=?, "
                               "status=? WHERE id=?", (*values, status, unit_id))
                    audit("UNIT_UBAH", values[0])
            except sqlite3.IntegrityError:
                raise ServiceError("Kode unit sudah dipakai.") from None

    def unit_delete(self, unit_id):
        with self._ctx("unit.manage"):
            unit = db.query("SELECT * FROM units WHERE id = ?", (unit_id,), one=True)
            if unit is None:
                raise ServiceError("Unit tidak ditemukan.")
            try:
                db.execute("DELETE FROM units WHERE id = ?", (unit_id,))
            except sqlite3.IntegrityError:
                raise ServiceError("Unit punya riwayat sewa, tidak bisa dihapus.") from None
            audit("UNIT_HAPUS", unit["code"])

    # ---------- pelanggan ----------
    def customers(self):
        with self._ctx("customer.read"):
            rows = [dict(r) for r in db.query(
                "SELECT c.*, (SELECT COUNT(*) FROM rentals r WHERE r.customer_id = c.id) AS n_sewa "
                "FROM customers c ORDER BY c.name")]
            if not self.can("customer.view_nik"):
                for row in rows:
                    row["nik"] = row["nik"][:4] + "••••••••" + row["nik"][-4:]
            return rows

    def customer_save(self, customer_id, form):
        with self._ctx("customer.write"):
            name = _field(form.get("name"), "Nama", 80)
            phone = _field(form.get("phone"), "No. HP", 16, r"\+?[0-9]{9,15}")
            address = _field(form.get("address"), "Alamat", 200)
            current = None
            if customer_id is not None:
                current = db.query("SELECT * FROM customers WHERE id = ?", (customer_id,), one=True)
                if current is None:
                    raise ServiceError("Pelanggan tidak ditemukan.")
            # NIK hanya boleh diubah role yang boleh melihatnya penuh.
            if current is None or self.can("customer.view_nik"):
                nik = _field(form.get("nik"), "NIK", 16, r"[0-9]{16}")
            else:
                nik = current["nik"]
            try:
                if current is None:
                    db.execute("INSERT INTO customers (name, nik, phone, address) VALUES (?,?,?,?)",
                               (name, nik, phone, address))
                    audit("PELANGGAN_TAMBAH", name)
                else:
                    db.execute("UPDATE customers SET name=?, nik=?, phone=?, address=? WHERE id=?",
                               (name, nik, phone, address, customer_id))
                    audit("PELANGGAN_UBAH", name)
            except sqlite3.IntegrityError:
                raise ServiceError("NIK sudah terdaftar.") from None

    def customer_raw(self, customer_id):
        """NIK asli untuk formulir ubah; hanya untuk role yang berhak."""
        with self._ctx("customer.write"):
            row = dict(db.query("SELECT * FROM customers WHERE id = ?", (customer_id,), one=True))
            if not self.can("customer.view_nik"):
                row["nik"] = row["nik"][:4] + "••••••••" + row["nik"][-4:]
            return row

    def customer_delete(self, customer_id):
        with self._ctx("customer.delete"):
            customer = db.query("SELECT * FROM customers WHERE id = ?", (customer_id,), one=True)
            if customer is None:
                raise ServiceError("Pelanggan tidak ditemukan.")
            try:
                db.execute("DELETE FROM customers WHERE id = ?", (customer_id,))
            except sqlite3.IntegrityError:
                raise ServiceError("Pelanggan punya riwayat sewa, tidak bisa dihapus.") from None
            audit("PELANGGAN_HAPUS", customer["name"])

    # ---------- sewa ----------
    def rentals(self):
        with self._ctx("rental.read"):
            return [dict(r) for r in db.query(self.webapp.RENTAL_SQL + " ORDER BY r.id DESC")]

    def rental_create(self, unit_id, customer_id, days):
        with self._ctx("rental.create"):
            days = _int(days, "Lama sewa (hari)", 1, 30)
            unit = db.query("SELECT * FROM units WHERE id = ?", (unit_id,), one=True)
            customer = db.query("SELECT * FROM customers WHERE id = ?", (customer_id,), one=True)
            if unit is None or customer is None:
                raise ServiceError("Unit atau pelanggan tidak ditemukan.")
            conn = db.get_db()
            with conn:  # satu transaksi: unit tidak bisa disewa dua kali
                changed = conn.execute(
                    "UPDATE units SET status='disewa' WHERE id=? AND status='tersedia'",
                    (unit_id,)).rowcount
                if not changed:
                    raise ServiceError("Unit sedang tidak tersedia.")
                start = db.now().date()
                conn.execute(
                    "INSERT INTO rentals (unit_id, customer_id, created_by, start_date, due_date, "
                    "daily_price, total) VALUES (?,?,?,?,?,?,?)",
                    (unit_id, customer_id, self.user["id"], start.isoformat(),
                     (start + timedelta(days=days)).isoformat(),
                     unit["daily_price"], unit["daily_price"] * days))
            audit("SEWA_BUAT", f"{unit['code']} selama {days} hari")

    def late_fee_preview(self, rental):
        late_days = max((self.today() - date.fromisoformat(rental["due_date"])).days, 0)
        return late_days, late_days * rental["daily_price"]

    def rental_close(self, rental_id, status):
        permission = "rental.return" if status == "selesai" else "rental.cancel"
        with self._ctx(permission):
            rental = db.query("SELECT * FROM rentals WHERE id = ?", (rental_id,), one=True)
            if rental is None:
                raise ServiceError("Transaksi tidak ditemukan.")
            today = self.today()
            late_fee = 0
            if status == "selesai":
                late_fee = self.late_fee_preview(rental)[1]
            conn = db.get_db()
            with conn:
                changed = conn.execute(
                    "UPDATE rentals SET status=?, return_date=?, late_fee=? WHERE id=? AND status='aktif'",
                    (status, today.isoformat(), late_fee, rental_id)).rowcount
                if changed:
                    conn.execute("UPDATE units SET status='tersedia' WHERE id=?", (rental["unit_id"],))
            if not changed:
                raise ServiceError("Transaksi sudah ditutup.")
            audit("SEWA_KEMBALI" if status == "selesai" else "SEWA_BATAL", f"transaksi #{rental_id}")
            return late_fee

    # ---------- log ----------
    def logs(self):
        with self._ctx("log.read"):
            return [dict(r) for r in db.query("SELECT * FROM audit_logs ORDER BY id DESC LIMIT 200")]
