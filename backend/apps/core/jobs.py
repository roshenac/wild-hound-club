"""Shared helpers for Celery jobs: one run at a time (Redis lock) and structured logging."""
import logging
import os
import uuid
from contextlib import contextmanager

logger = logging.getLogger(__name__)


@contextmanager
def single_run(name: str, ttl: int = 3600):
    """Yields True when this run holds the lock (or no Redis is configured, e.g. tests), False when another run of the
    same job is still going. The lock expires after ttl seconds even if a worker dies."""
    url = os.environ.get("REDIS_URL")
    if not url:
        yield True
        return
    import redis
    client, key, token = redis.Redis.from_url(url), f"lock:job:{name}", uuid.uuid4().hex
    got = bool(client.set(key, token, nx=True, ex=ttl))
    try:
        yield got
    finally:
        if got and client.get(key) == token.encode():
            client.delete(key)
