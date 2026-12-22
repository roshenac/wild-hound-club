"""Wait for dependencies even when Docker restarts the container without Compose."""
import os
import time

import psycopg
import redis

cache = redis.Redis.from_url(os.environ["REDIS_URL"], socket_connect_timeout=3, socket_timeout=3)
for attempt in range(30):
    try:
        with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=3) as db:
            db.execute("SELECT 1")
        cache.ping()
        break
    except (psycopg.OperationalError, redis.exceptions.RedisError) as error:
        print(f"Waiting for PostgreSQL and Redis ({type(error).__name__})")
        time.sleep(2)
else:
    raise SystemExit("PostgreSQL or Redis unavailable")
