"""Pengujian lapisan data aplikasi desktop (tanpa membuka jendela)."""
import os

import pytest

os.environ.setdefault("SECRET_KEY", "x" * 40)

ADMIN_PW = "Admin#Test12345"
USER_PW = "User#Test12345"


@pytest.fixture()
def svc(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "t.db"))
    monkeypatch.setenv("ADMIN_PASSWORD", ADMIN_PW)
    monkeypatch.setenv("USER_PASSWORD", USER_PW)
    monkeypatch.setattr("desktop.service.load_env", lambda path=None: False)
    from desktop.service import Service
    return Service()


def customer(svc):
    svc.customer_save(None, {"name": "Budi", "nik": "3174010101010001", "phone": "081234567890", "address": "Jakarta"})


def test_login_salah_dan_benar(svc):
    from desktop.service import ServiceError
    with pytest.raises(ServiceError):
        svc.login("admin", "salah")
    assert svc.login("admin", ADMIN_PW)["role"] == "admin"


def test_akun_dikunci_setelah_5_kali_gagal(svc):
    from desktop.service import ServiceError
    for _ in range(5):
        with pytest.raises(ServiceError):
            svc.login("user", "salah")
    with pytest.raises(ServiceError):
        svc.login("user", USER_PW)  # benar pun ditolak saat terkunci


def test_user_hanya_boleh_melihat_unit(svc):
    from desktop.service import ServiceError
    svc.login("user", USER_PW)
    assert svc.units()
    for fn in (svc.customers, svc.rentals, svc.logs):
        with pytest.raises(ServiceError):
            fn()
    with pytest.raises(ServiceError):
        svc.unit_save(None, {"code": "X1", "model": "m", "storage": "s", "color": "c", "daily_price": "10000"})


def test_sewa_denda_dan_pendapatan(svc):
    svc.login("admin", ADMIN_PW)
    customer(svc)
    unit = svc.units()[0]
    svc.rental_create(unit["id"], svc.customers()[0]["id"], 2)
    assert svc.dashboard()["disewa"] == 1
    rental = svc.rentals()[0]
    assert svc.rental_close(rental["id"], "selesai") == 0
    assert svc.dashboard()["revenue"] == unit["daily_price"] * 2


def test_unit_tidak_bisa_disewa_dua_kali(svc):
    from desktop.service import ServiceError
    svc.login("admin", ADMIN_PW)
    customer(svc)
    unit, cid = svc.units()[0], svc.customers()[0]["id"]
    svc.rental_create(unit["id"], cid, 1)
    with pytest.raises(ServiceError):
        svc.rental_create(unit["id"], cid, 1)


def test_validasi_input(svc):
    from desktop.service import ServiceError
    svc.login("admin", ADMIN_PW)
    with pytest.raises(ServiceError):
        svc.customer_save(None, {"name": "A", "nik": "123", "phone": "0812345678", "address": "x"})
    with pytest.raises(ServiceError):
        svc.rental_create(1, 1, 99)


def test_akun_dinonaktifkan_menutup_sesi(svc):
    import db
    from desktop.service import SessionExpired
    svc.login("admin", ADMIN_PW)
    conn = db.connect(svc.app.config["DATABASE"])
    conn.execute("UPDATE users SET active = 0 WHERE username = 'admin'")
    conn.commit()
    conn.close()
    with pytest.raises(SessionExpired):
        svc.units()
