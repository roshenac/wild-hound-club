"""Catalogue endpoints (ported from routers/catalog.py; same paths, access rules, responses and errors)."""
from apps.core.api import ApiError, api_path, endpoint
from apps.training import catalogue
from models.core import AppConfig, Milestone, MonthlySkillIn, ShopVisibilityIn, SkillDetail, SkillRef


@endpoint("GET", response=AppConfig)
def get_config(request):
    cfg = catalogue.get_config()
    if len(cfg) <= 1:  # only {"key": "main"}: the seed has not run
        raise ApiError(503, "Configuration not ready")
    return AppConfig(**cfg)


@endpoint("GET", access="member", response=list[Milestone])
def list_milestones(request):
    return [Milestone(**d) for d in catalogue.list_milestones()]


@endpoint("GET", access="member", response=list[SkillRef])
def list_skills(request):
    return [SkillRef(slug=d["slug"], name=d["name"], description=d["description"]) for d in catalogue.list_skills()]


@endpoint("GET", access="member", response=SkillDetail)
def get_skill(request, slug: str):
    doc = catalogue.get_skill(slug, active_only=True)
    if not doc:
        raise ApiError(404, "Skill not found")
    return SkillDetail(**doc)


@endpoint("PUT", access="admin", body=MonthlySkillIn, response=AppConfig)
def set_monthly_skill(request):
    body = request.payload
    if not catalogue.get_skill(body.slug, active_only=True):
        raise ApiError(404, "Skill not found")
    catalogue.set_config(monthly_skill_slug=body.slug)
    return AppConfig(**catalogue.get_config())


@endpoint("PUT", access="admin", body=ShopVisibilityIn, response=AppConfig)
def set_shop_visibility(request):
    catalogue.set_config(shop_visible=request.payload.visible)
    return AppConfig(**catalogue.get_config())


urlpatterns = [
    api_path("config", get_config),
    api_path("milestones", list_milestones),
    api_path("skills", list_skills),
    api_path("skills/<str:slug>", get_skill),
    api_path("admin/config/monthly-skill", set_monthly_skill),
    api_path("admin/config/shop-visibility", set_shop_visibility),
]
