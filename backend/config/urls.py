"""URL root. /api/* is ported here stage by stage (Stages 1-6); /django-admin/ arrives in Stage 7."""
from django.http import JsonResponse
from django.urls import path


def api_root(request):
    return JsonResponse({"message": "Wild Hound Club API"})


urlpatterns = [
    path("api/", api_root),
]
