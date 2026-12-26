#!/usr/bin/env bash
# Start the dashboard (installs the one needed package on first run)
cd "$(dirname "$0")"
python3 -c "import aiohttp" 2>/dev/null || python3 -m pip install -q -r requirements.txt
[ -f .env ] || python3 configure.py
exec python3 run.py
