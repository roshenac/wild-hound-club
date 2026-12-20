import asyncio
import logging
import os
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from dotenv import load_dotenv
from fastapi import APIRouter, FastAPI
from starlette.middleware.cors import CORSMiddleware

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

from lib.db import client, ensure_indexes  # noqa: E402
from lib.seed import seed_defaults  # noqa: E402
from clerk_auth import clerk_router  # noqa: E402
from routers import admin, catalog, dogs, me, pods, rewards, training  # noqa: E402

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.index_task = asyncio.create_task(ensure_indexes())
    try:
        await seed_defaults()
    except Exception as exc:  # never block boot on seeding
        logger.error("seed_defaults: %s", exc)
    yield
    app.state.index_task.cancel()
    with suppress(asyncio.CancelledError):
        await app.state.index_task
    client.close()


app = FastAPI(lifespan=lifespan, title="Wild Hound Club API")
api_router = APIRouter(prefix="/api")


@app.middleware("http")
async def no_store_api(request, call_next):
    """Per-user API data must never be cached by a browser, proxy or CDN."""
    response = await call_next(request)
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

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(clerk_router)  # /api/clerk/config and /api/__clerk/*
app.include_router(api_router)
