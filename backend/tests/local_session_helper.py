"""Create a disposable local test member and emit its Django session cookie and CSRF token."""
import os
import sys

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.test")
import django
django.setup()

from django.contrib.auth import get_user_model
from django.contrib.sessions.backends.db import SessionStore
from django.utils.crypto import get_random_string

from apps.data.models import User

name, email, role = sys.argv[1:4]
auth, _ = get_user_model().objects.get_or_create(username=name, defaults={"email": email, "is_active": True})
auth.email = email
auth.is_active = True
auth.set_password("Disposable-local-session-99")
auth.save()
User.objects.update_or_create(user_id=name, defaults={"email": email, "first_name": "Test", "last_name": role.title(),
                                                       "phone": "", "country": "United Kingdom", "role": role,
                                                       "env": "selfhosted", "membership_status": "none"})
session = SessionStore()
session["_auth_user_id"] = str(auth.pk)
session["_auth_user_backend"] = "django.contrib.auth.backends.ModelBackend"
session["_auth_user_hash"] = auth.get_session_auth_hash()
session.create()
print(session.session_key, get_random_string(32))
