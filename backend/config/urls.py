"""Root URL configuration for the browser app, API and admin site."""
from django.conf import settings
from django.contrib import admin
from django.contrib.staticfiles.views import serve as static_serve
from django.http import JsonResponse
from django.contrib.staticfiles.urls import staticfiles_urlpatterns
from django.urls import path, re_path

from apps.core.admin_auth import local_admin_login
from apps.core import local_auth, authentik
from apps.core.cron import urlpatterns as cron_urls

from apps.accounts.views import urlpatterns as accounts_urls
from apps.content.views import urlpatterns as content_urls
from apps.core.api import not_found
from apps.core.views import urlpatterns as core_urls
from apps.training.admin_rewards import urlpatterns as reward_admin_urls
from apps.community.chat import urlpatterns as chat_urls
from apps.community.push import urlpatterns as push_urls
from apps.community.pod_admin import urlpatterns as pod_admin_urls
from apps.community.packs import urlpatterns as pack_urls
from apps.community.pack_admin import urlpatterns as pack_admin_urls
from apps.explore.adventures import urlpatterns as adventure_urls
from apps.explore.reviews import urlpatterns as review_urls
from apps.explore.guide import urlpatterns as guide_urls
from apps.explore.ops import urlpatterns as ops_urls
from apps.community.pack_walks import urlpatterns as pack_walk_urls
from apps.community.weather import urlpatterns as weather_urls
from apps.commerce.shop import urlpatterns as shop_urls
from apps.commerce.checkout import urlpatterns as checkout_urls
from apps.commerce.payments import urlpatterns as payment_urls
from apps.commerce.apple_iap import urlpatterns as apple_iap_urls
from apps.commerce.bookings import urlpatterns as booking_urls
from apps.community.pods import urlpatterns as pod_urls
from apps.training.claims import urlpatterns as claim_urls
from apps.training.logs import urlpatterns as log_urls
from apps.training.reports import urlpatterns as report_urls
from apps.training.stages import urlpatterns as stage_urls
from apps.training.dog_views import urlpatterns as dog_training_urls
from apps.training.views import urlpatterns as training_urls

ADMIN = settings.DJANGO_ADMIN_PREFIX


def health(request):
    return JsonResponse({"status": "ok"})


urlpatterns = [
    *core_urls,
    *cron_urls,
    *training_urls,
    *content_urls,
    *accounts_urls,
    *dog_training_urls,
    *reward_admin_urls,
    *stage_urls,
    *log_urls,
    *claim_urls,
    *report_urls,
    *pod_urls,
    *chat_urls,
    *push_urls,
    *pod_admin_urls,
    *pack_urls,
    *pack_admin_urls,
    *adventure_urls,
    *review_urls,
    *guide_urls,
    *ops_urls,
    *pack_walk_urls,
    *weather_urls,
    *shop_urls,
    *checkout_urls,
    *payment_urls,
    *apple_iap_urls,
    *booking_urls,
    path("api/auth/csrf", local_auth.csrf),
    path("api/auth/session", local_auth.session),
    path("api/auth/register", local_auth.register),
    path("api/auth/enroll", authentik.enrollment_start),
    path("api/auth/login", authentik.login_start),
    path("api/auth/callback", authentik.callback),
    path("api/auth/logout", authentik.logout_start),
    path("api/auth/user-settings", authentik.user_settings),
    path("api/auth/recovery", authentik.password_recovery),
    path("api/auth/change-password", authentik.password_change),
    path(ADMIN.lstrip("/") + "login/", local_admin_login, name="django-admin-login"),
    path(ADMIN.lstrip("/"), admin.site.urls),
    *staticfiles_urlpatterns(),  # dev only (DEBUG); Docker's nginx serves /django-static/ from collectstatic
    *([re_path(r"^api/django-static/(?P<path>.*)$", static_serve, {"insecure": True})] if settings.STATIC_URL.startswith("/api/") else []),
    path("health", health),
    re_path(r"^api(/.*)?$", not_found),  # Unknown API paths return the standard JSON 404.
]

handler404 = "apps.core.api.not_found"
handler500 = "apps.core.api.server_error"
