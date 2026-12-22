"""Check the public server, including its proxy to Django, and combined Celery roles."""
import os
import sys
from pathlib import Path
from urllib.request import Request, urlopen

args = Path("/proc/1/cmdline").read_bytes()
combined = b"supervisord-combined.conf" in args
port = 8080 if b"supervisord" in args else 8000
if combined:
    sys.path.insert(0, "/app")
    from django.conf import settings
    allowed = settings.ALLOWED_HOSTS
else:
    allowed = os.getenv("DJANGO_ALLOWED_HOSTS", "").split(",")
hosts = (value.strip().lstrip(".") for value in allowed)
host = next((value for value in hosts if value and value != "*"), "localhost")
headers = {"Host": host, "X-Forwarded-Proto": "https"}
for path in (("/", "/api/") if port == 8080 else ("/api/",)):
    request = Request(f"http://127.0.0.1:{port}{path}", headers=headers)
    with urlopen(request, timeout=3) as response:
        if response.status != 200:
            raise SystemExit(1)

if combined:
    os.kill(int(Path("/tmp/celerybeat.pid").read_text()), 0)
    import socket

    from config.celery import app

    if not app.control.ping(destination=[f"celery@{socket.gethostname()}"], timeout=3):
        raise SystemExit("Worker did not respond")
