"""Akses database SQLite untuk iSewa. Semua query memakai parameter (anti SQL injection)."""
import sqlite3
from datetime import datetime, timedelta, timezone

from flask import current_app, g

WIB = timezone(timedelta(hours=7))

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('admin','user')),
    active INTEGER NOT NULL DEFAULT 1,
    failed_attempts INTEGER NOT NULL DEFAULT 0,
    locked_until TEXT,
    session_version INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS units (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,
    model TEXT NOT NULL,
    storage TEXT NOT NULL,
    color TEXT NOT NULL,
    daily_price INTEGER NOT NULL CHECK (daily_price > 0),
    status TEXT NOT NULL DEFAULT 'tersedia' CHECK (status IN ('tersedia','disewa','servis'))
);
CREATE TABLE IF NOT EXISTS customers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    nik TEXT NOT NULL UNIQUE,
    phone TEXT NOT NULL,
    address TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS rentals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    unit_id INTEGER NOT NULL REFERENCES units(id),
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    start_date TEXT NOT NULL,
    due_date TEXT NOT NULL,
    return_date TEXT,
    daily_price INTEGER NOT NULL,
    total INTEGER NOT NULL,
    late_fee INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'aktif' CHECK (status IN ('aktif','selesai','batal'))
);
CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    at TEXT NOT NULL,
    username TEXT NOT NULL,
    ip TEXT NOT NULL,
    action TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT ''
);
"""

SAMPLE_UNITS = [
    ("IP-001", "iPhone 13", "128 GB", "Midnight", 100000),
    ("IP-002", "iPhone 14", "128 GB", "Blue", 130000),
    ("IP-003", "iPhone 14 Pro", "256 GB", "Deep Purple", 180000),
    ("IP-004", "iPhone 15", "128 GB", "Pink", 160000),
    ("IP-005", "iPhone 15 Pro", "256 GB", "Natural Titanium", 220000),
    ("IP-006", "iPhone 16", "128 GB", "Ultramarine", 200000),
    ("IP-007", "iPhone 16 Pro Max", "256 GB", "Desert Titanium", 300000),
]


def now():
    return datetime.now(WIB)


def migrate_staff_to_user(conn):
    """Database lama memakai role 'staff'. Ganti menjadi 'user' tanpa menghapus data.

    SQLite tidak bisa mengubah CHECK constraint, jadi tabel users dibangun ulang.
    foreign_keys dimatikan sementara: jika tidak, DROP TABLE users akan mengosongkan
    rentals.created_by (ON DELETE SET NULL) dan riwayat petugas transaksi hilang."""
    row = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='users'").fetchone()
    if row is None or "'user'" in row[0]:
        return
    conn.commit()
    conn.execute("PRAGMA foreign_keys = OFF")
    try:
        conn.executescript("""
            BEGIN;
            CREATE TABLE users_new (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK (role IN ('admin','user')),
                active INTEGER NOT NULL DEFAULT 1,
                failed_attempts INTEGER NOT NULL DEFAULT 0,
                locked_until TEXT,
                session_version INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL
            );
            INSERT INTO users_new
                SELECT id, username,  password_hash,
                       CASE role WHEN 'staff' THEN 'user' ELSE role END,
                       active, failed_attempts, locked_until, session_version, created_at
                FROM users;
            DROP TABLE users;
            ALTER TABLE users_new RENAME TO users;
            UPDATE users SET username = 'user'
                WHERE username = 'staff'
                  AND NOT EXISTS (SELECT 1 FROM users WHERE username = 'user');
            COMMIT;
        """)
    finally:
        conn.execute("PRAGMA foreign_keys = ON")


def connect(path):
    conn = sqlite3.connect(path, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def get_db():
    if "db" not in g:
        g.db = connect(current_app.config["DATABASE"])
    return g.db


def close_db(_exc=None):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def query(sql, params=(), one=False):
    rows = get_db().execute(sql, params).fetchall()
    return (rows[0] if rows else None) if one else rows


def execute(sql, params=()):
    conn = get_db()
    cur = conn.execute(sql, params)
    conn.commit()
    return cur
