@echo off
cd /d "%~dp0"
if not exist .venv ( python -m venv .venv )
call .venv\Scripts\activate
pip install -q -r requirements.txt -r requirements-gui.txt
if not exist .env ( python buat_env.py )
python gui.py
