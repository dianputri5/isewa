"""Membuat file .env berisi secret acak. Jalankan sekali: python buat_env.py"""
import os
import secrets
import sys

if os.path.exists(".env"):
    sys.exit(".env sudah ada. Hapus dulu jika ingin membuat ulang.")


def strong_password():
    return "Aa1!" + secrets.token_urlsafe(12)


with open(".env", "w", encoding="utf-8") as f:
    f.write(f"SECRET_KEY={secrets.token_hex(32)}\n")
    f.write(f"ADMIN_PASSWORD={strong_password()}\n")
    f.write(f"USER_PASSWORD={strong_password()}\n")
    f.write("COOKIE_SECURE=0\n")

print("File .env dibuat. Buka file tersebut untuk melihat password admin dan user.")
