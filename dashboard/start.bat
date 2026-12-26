@echo off
cd /d "%~dp0"
python -c "import aiohttp" 2>nul || python -m pip install -q -r requirements.txt
if not exist .env python configure.py
python run.py
pause
