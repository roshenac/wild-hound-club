import asyncio
import logging
import os
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from dotenv import load_dotenv
from fastapi import APIRouter, FastAPI
from fastapi.responses import JSONResponse
from starlette.middleware.cors import CORSMiddleware

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

from lib.db import client, ensure_indexes  # noqa: E402
from lib.pg import engine, migrate_and_seed  # noqa: E402
from lib.seed import seed_defaults  # noqa: E402
from clerk_auth import clerk_router  # noqa: E402
from lib import ratelimit  # noqa: E402
from lib.purge import purge_loop  # noqa: E402
from lib.reminders import reminder_loop  # noqa: E402
from routers import admin, bookings, brand, contact, waitlist, guide, catalog, community, content, weather, dogs, me, payments, pods, reports, reviews, rewards, shop, training  # noqa: E402

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        await migrate_and_seed()  # PostgreSQL schema + seed first: the background loops below query it
    except Exception as exc:  # never block boot; requests touching Postgres will fail loudly instead
        logger.error("postgres migrate/seed: %s", exc)
    app.state.index_task = asyncio.create_task(ensure_indexes())
    app.state.purge_task = asyncio.create_task(purge_loop())
    app.state.reminder_task = asyncio.create_task(reminder_loop())
    app.state.matching_task = asyncio.create_task(community.matching_loop())
    app.state.pod_task = asyncio.create_task(pods.housekeeping_loop())
    app.state.fulfil_task = asyncio.create_task(payments.fulfilment_retry_loop())
    try:
        await seed_defaults()
        await shop.seed_shop()
        await payments.sync_catalog_on_startup()
    except Exception as exc:  # never block boot on seeding
        logger.error("seed_defaults: %s", exc)
    yield
    for task in (app.state.index_task, app.state.purge_task, app.state.reminder_task, app.state.matching_task,
                 app.state.pod_task, app.state.fulfil_task):
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
    client.close()
    await engine.dispose()


app = FastAPI(lifespan=lifespan, title="Wild Hound Club API")
api_router = APIRouter(prefix="/api")


@app.middleware("http")
async def no_store_api(request, call_next):
    """Per-user API data must never be cached by a browser, proxy or CDN."""
    wait = ratelimit.check(request)
    if wait:
        return JSONResponse({"detail": "Too many requests. Please wait a moment and try again."},
                            status_code=429, headers={"Retry-After": str(wait), "Cache-Control": "no-store"})
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    if request.url.path.startswith("/api/") and "cache-control" not in response.headers:
        response.headers["Cache-Control"] = "no-store"
        response.headers["Vary"] = "Authorization, Cookie"
    return response


@api_router.get("/")
async def root():
    return {"message": "Wild Hound Club API"}


api_router.include_router(me.router)
api_router.include_router(dogs.router)
api_router.include_router(catalog.router)
api_router.include_router(admin.router)
api_router.include_router(pods.router)
api_router.include_router(training.router)
api_router.include_router(rewards.router)
api_router.include_router(content.router)
api_router.include_router(reports.router)
api_router.include_router(payments.router)
api_router.include_router(shop.router)
api_router.include_router(bookings.router)
api_router.include_router(community.router)
api_router.include_router(weather.router)
api_router.include_router(brand.router)
api_router.include_router(guide.router)
api_router.include_router(reviews.router)
api_router.include_router(contact.router)
api_router.include_router(waitlist.router)

@app.middleware("http")
async def security_headers(request, call_next):
    resp = await call_next(request)
    h = resp.headers
    h.setdefault("X-Content-Type-Options", "nosniff")
    h.setdefault("X-Frame-Options", "DENY")
    h.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    h.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=(self), payment=(self)")
    h.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return resp


_origins = [o.strip() for o in os.environ.get('CORS_ORIGINS', '*').split(',') if o.strip()]
app.add_middleware(
    CORSMiddleware,
    # Never pair credentials with a wildcard origin (the app itself calls /api same-origin with bearer tokens).
    allow_credentials="*" not in _origins,
    allow_origins=_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(clerk_router)  # /api/clerk/config and /api/__clerk/*
app.include_router(api_router)
