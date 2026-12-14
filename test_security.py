
"""Pengujian keamanan otomatis iSewa: pytest -v"""

import pathlib
import re
import secrets
import sqlite3
import sys

import pytest


# ============================================================
# LOKASI FOLDER PROYEK
# ============================================================

TEST_DIR = pathlib.Path(__file__).resolve().parent

if (TEST_DIR / "app.py").is_file():
    ROOT = TEST_DIR
elif (TEST_DIR.parent / "app.py").is_file():
    ROOT = TEST_DIR.parent
else:
    raise FileNotFoundError(
        "app.py tidak ditemukan. Pastikan test_security.py "
        "berada di folder utama proyek atau folder tests."
    )

sys.path.insert(0, str(ROOT))

from app import create_app  # noqa: E402


ADMIN_PW = "Aa1!" + secrets.token_urlsafe(12)
USER_PW = "Aa1!" + secrets.token_urlsafe(12)


# ============================================================
# FIXTURE DAN HELPER
# ============================================================

@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("ADMIN_PASSWORD", ADMIN_PW)
    monkeypatch.setenv("USER_PASSWORD", USER_PW)

    return create_app({
        "SECRET_KEY": secrets.token_hex(32),
        "TESTING": True,
        "WTF_CSRF_ENABLED": False,
        "DATABASE": str(tmp_path / "t.db")
    })


def login(app, username, password):
    client = app.test_client()

    response = client.post(
        "/login",
        data={
            "username": username,
            "password": password
        }
    )

    return client, response


def add_customer(client):
    return client.post(
        "/customers/new",
        data={
            "name": "Budi",
            "nik": "3201012345670001",
            "phone": "081234567890",
            "address": "Bogor"
        }
    )


# ============================================================
# 01. AUTHENTICATION
# ============================================================

def test_01_login_berhasil(app):
    client, response = login(app, "admin", ADMIN_PW)

    assert response.status_code == 302

    assert "Dashboard Admin" in (
        client.get("/").get_data(as_text=True)
    )


def test_02_password_salah_ditolak(app):
    client, response = login(app, "admin", "salah")

    assert response.status_code == 401
    assert client.get("/").status_code == 302


# ============================================================
# 02. AUTHORIZATION DAN ROLE ACCESS
# ============================================================

@pytest.mark.parametrize("method,url", [
    ("get", "/admin/logs"),
    ("get", "/units/new"),
    ("post", "/units/1/delete"),
    ("post", "/units/1/edit"),
    ("post", "/customers/1/delete"),
    ("post", "/rentals/1/cancel"),
    ("get", "/customers"),
    ("get", "/customers/new"),
    ("post", "/customers/new"),
    ("get", "/customers/1/edit"),
    ("get", "/rentals"),
    ("get", "/rentals/new"),
    ("post", "/rentals/new"),
    ("post", "/rentals/1/return"),
])
def test_03_user_tidak_bisa_fungsi_admin(app, method, url):
    client, _ = login(app, "user", USER_PW)

    response = getattr(client, method)(url)

    assert response.status_code == 403


# ============================================================
# 03. PEMERIKSAAN PASSWORD HARDCODE
# ============================================================

def test_04_tidak_ada_password_hardcode(app):
    pattern = re.compile(
        r"""(password|secret_key)\s*=\s*["'][^"']{4,}["']""",
        re.I
    )

    files = [
        "app.py",
        "db.py",
        "security.py",
        "buat_env.py",
        "Dockerfile",
        "docker-compose.yml"
    ]

    for name in files:
        file_path = ROOT / name

        # File tambahan tidak wajib tersedia.
        if not file_path.is_file():
            continue

        content = file_path.read_text(encoding="utf-8")

        assert not pattern.search(content), (
            f"Ditemukan kemungkinan password hardcode di {name}"
        )

    # .dockerignore wajib tersedia.
    dockerignore = ROOT / ".dockerignore"

    assert dockerignore.is_file(), (
        ".dockerignore tidak ditemukan"
    )

    ignored_files = dockerignore.read_text(
        encoding="utf-8"
    ).split()

    assert ".env" in ignored_files, (
        ".env belum dimasukkan ke .dockerignore"
    )


# ============================================================
# 04. DOCKER NON-ROOT
# ============================================================

def test_05_dockerfile_non_root():
    dockerfile = ROOT / "Dockerfile"

    assert dockerfile.is_file(), (
        "Dockerfile tidak ditemukan"
    )

    content = dockerfile.read_text(encoding="utf-8")

    users = re.findall(
        r"^USER\s+(\S+)",
        content,
        re.M | re.I
    )

    assert users, (
        "Instruksi USER belum ditemukan"
    )

    final_user = users[-1].split(":")[0].lower()

    assert final_user not in ("root", "0"), (
        "Docker masih menjalankan aplikasi sebagai root"
    )


# ============================================================
# 05. PASSWORD HASH
# ============================================================

def test_06_password_disimpan_sebagai_hash(app):
    database = pathlib.Path(
        app.config["DATABASE"]
    )

    raw = database.read_bytes()

    assert ADMIN_PW.encode() not in raw
    assert b"scrypt:" in raw


# ============================================================
# 06. ACCOUNT LOCKOUT
# ============================================================

def test_07_akun_dikunci_setelah_5_kali_gagal(app):
    for _ in range(5):
        login(app, "user", "salah")

    response = login(
        app,
        "user",
        USER_PW
    )[1]

    assert response.status_code == 401


# ============================================================
# 07. PROTEKSI HALAMAN TANPA LOGIN
# ============================================================

def test_08_tanpa_login_dialihkan(app):
    client = app.test_client()

    protected_urls = [
        "/",
        "/units",
        "/customers",
        "/rentals",
        "/admin/logs"
    ]

    for url in protected_urls:
        response = client.get(url)

        assert response.status_code == 302

        assert response.headers["Location"].endswith(
            "/login"
        )


# ============================================================
# 08. CSRF PROTECTION
# ============================================================

def test_09_csrf_aktif(app):
    app.config["WTF_CSRF_ENABLED"] = True

    response = login(
        app,
        "admin",
        ADMIN_PW
    )[1]

    assert response.status_code == 400


# ============================================================
# 09. SECURITY HEADERS DAN COOKIE
# ============================================================

def test_10_security_headers_dan_cookie(app):
    _, response = login(
        app,
        "admin",
        ADMIN_PW
    )

    cookie = response.headers["Set-Cookie"]

    assert "HttpOnly" in cookie
    assert "SameSite=Strict" in cookie

    assert response.headers["X-Frame-Options"] == "DENY"

    assert (
        "default-src 'self'"
        in response.headers["Content-Security-Policy"]
    )


# ============================================================
# 10. ALUR PELANGGAN DAN TRANSAKSI SEWA
# ============================================================

def test_11_alur_pelanggan_dan_sewa_oleh_admin(app):
    admin, _ = login(
        app,
        "admin",
        ADMIN_PW
    )

    assert add_customer(admin).status_code == 302

    customers_page = admin.get(
        "/customers"
    ).get_data(as_text=True)

    assert "3201012345670001" in customers_page

    data = {
        "unit_id": "1",
        "customer_id": "1",
        "days": "3"
    }

    assert admin.post(
        "/rentals/new",
        data=data
    ).status_code == 302

    duplicate = admin.post(
        "/rentals/new",
        data=data
    )

    assert "tidak tersedia" in (
        duplicate.get_data(as_text=True)
    )

    assert "Rp300.000" in admin.get(
        "/rentals"
    ).get_data(as_text=True)

    assert admin.post(
        "/rentals/1/return"
    ).status_code == 302


# ============================================================
# 11. ADMIN CRUD UNIT
# ============================================================

def test_12_admin_crud_unit(app):
    admin, _ = login(
        app,
        "admin",
        ADMIN_PW
    )

    data = {
        "code": "IP-099",
        "model": "iPhone 12",
        "storage": "64 GB",
        "color": "White",
        "daily_price": "80000"
    }

    assert admin.post(
        "/units/new",
        data=data
    ).status_code == 302

    edit_data = {
        **data,
        "daily_price": "90000",
        "status": "servis"
    }

    assert admin.post(
        "/units/8/edit",
        data=edit_data
    ).status_code == 302

    assert "Rp90.000" in admin.get(
        "/units"
    ).get_data(as_text=True)

    assert admin.post(
        "/units/8/delete"
    ).status_code == 302

    units_page = admin.get(
        "/units"
    ).get_data(as_text=True)

    assert "IP-099" not in units_page.split("<table>")[1]


# ============================================================
# 12. USER DEACTIVATION
# ============================================================

def test_13_user_dinonaktifkan_langsung_keluar(app):
    user, _ = login(
        app,
        "user",
        USER_PW
    )

    assert user.get("/").status_code == 200

    conn = sqlite3.connect(
        app.config["DATABASE"]
    )

    conn.execute(
        "UPDATE users SET active = 0 WHERE username = 'user'"
    )

    conn.commit()
    conn.close()

    assert user.get("/").status_code == 302


# ============================================================
# 13. SQL INJECTION
# ============================================================

def test_14_sql_injection_gagal(app):
    response = login(
        app,
        "admin' OR '1'='1' --",
        "x"
    )[1]

    assert response.status_code == 401


# ============================================================
# 14. PANEL ADMIN
# ============================================================

def test_15_panel_admin_sudah_dihapus(app):
    admin, _ = login(
        app,
        "admin",
        ADMIN_PW
    )

    assert admin.get("/admin").status_code == 404

    assert admin.post(
        "/admin/users"
    ).status_code == 404

    assert admin.post(
        "/admin/users/2/toggle"
    ).status_code == 404

    assert "Panel Admin" not in admin.get(
        "/"
    ).get_data(as_text=True)

    # Log Aktivitas tetap tersedia.
    assert admin.get(
        "/admin/logs"
    ).status_code == 200


# ============================================================
# 15. PEMBATASAN ROLE
# ============================================================

def test_16_hanya_dua_role_admin_dan_user(app):
    conn = sqlite3.connect(
        app.config["DATABASE"]
    )

    roles = {
        row[0]
        for row in conn.execute(
            "SELECT role FROM users"
        )
    }

    conn.close()

    assert roles == {"admin", "user"}

    user = login(
        app,
        "user",
        USER_PW
    )[0]

    assert "Dashboard User" in user.get(
        "/"
    ).get_data(as_text=True)


# ============================================================
# 16. MIGRASI DATABASE LAMA
# ============================================================

def test_17_migrasi_database_lama_staff_menjadi_user(tmp_path):
    """Database versi lama role staff dimigrasi menjadi user."""

    import db as dbmod

    path = str(
        tmp_path / "old.db"
    )

    old_schema = dbmod.SCHEMA.replace(
        "('admin','user')",
        "('admin','staff')"
    )

    conn = sqlite3.connect(path)

    conn.executescript(old_schema)

    conn.execute(
        "INSERT INTO users "
        "(username,password_hash,role,created_at) "
        "VALUES ('admin','h','admin','x')"
    )

    conn.execute(
        "INSERT INTO users "
        "(username,password_hash,role,created_at) "
        "VALUES ('staff','h','staff','x')"
    )

    conn.executemany(
        "INSERT INTO units "
        "(code,model,storage,color,daily_price) "
        "VALUES (?,?,?,?,?)",
        dbmod.SAMPLE_UNITS
    )

    conn.execute(
        "INSERT INTO customers "
        "(name,nik,phone,address) "
        "VALUES ('Budi','3201012345670001',"
        "'081234567890','Bogor')"
    )

    conn.execute(
        "INSERT INTO rentals "
        "(unit_id,customer_id,created_by,start_date,due_date,"
        "daily_price,total) "
        "VALUES (1,1,2,'2026-12-01','2026-12-03',100000,300000)"
    )

    conn.commit()
    conn.close()

    conn = dbmod.connect(path)

    dbmod.migrate_staff_to_user(conn)
    dbmod.migrate_staff_to_user(conn)

    users = {
        row["username"]: row["role"]
        for row in conn.execute(
            "SELECT username, role FROM users"
        )
    }

    rental = conn.execute(
        "SELECT created_by, total FROM rentals"
    ).fetchone()

    fk_ok = (
        conn.execute(
            "PRAGMA foreign_key_check"
        ).fetchall() == []
    )

    conn.close()

    assert users == {
        "admin": "admin",
        "user": "user"
    }

    assert rental["created_by"] == 2
    assert rental["total"] == 300000

    assert fk_ok


# ============================================================
# 17. PEMBATASAN AKSES DATA USER
# ============================================================

def test_18_user_tidak_melihat_pelanggan_dan_sewa(app):
    admin, _ = login(
        app,
        "admin",
        ADMIN_PW
    )

    add_customer(admin)

    admin.post(
        "/rentals/new",
        data={
            "unit_id": "1",
            "customer_id": "1",
            "days": "3"
        }
    )

    user, _ = login(
        app,
        "user",
        USER_PW
    )

    page = user.get(
        "/"
    ).get_data(as_text=True)

    assert user.get("/").status_code == 200

    forbidden_texts = [
        "Pelanggan",
        "Transaksi Sewa",
        "Sewa aktif",
        "Terlambat",
        "+ Sewa baru",
        "Budi",
        "IP-001",
        "Rp300.000"
    ]

    for text in forbidden_texts:
        assert text not in page, text

    assert "Ganti Password" in page

    assert user.get(
        "/password"
    ).status_code == 200

    # Admin tetap dapat melihat data lengkap.
    admin_page = admin.get(
        "/"
    ).get_data(as_text=True)

    assert "Pelanggan" in admin_page
    assert "Transaksi Sewa" in admin_page
    assert "Sewa aktif" in admin_page
