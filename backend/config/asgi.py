"""ASGI entry (uvicorn on the hosted app via server.py; gunicorn/WSGI in Docker)."""
import os

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.prod")
application = get_asgi_application()
