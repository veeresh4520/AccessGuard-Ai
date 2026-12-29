import logging
import time
import uuid
from functools import lru_cache

import redis
from redis.exceptions import RedisError

from app.core.config import get_settings

logger = logging.getLogger("accessguard.redis")


@lru_cache(maxsize=1)
def get_redis_client() -> redis.Redis:
    """Return a cached Redis client backed by a shared ConnectionPool."""
    settings = get_settings()
    return redis.Redis.from_url(
        settings.redis_url,
        decode_responses=True,
        socket_connect_timeout=settings.redis_socket_timeout,
        socket_timeout=settings.redis_socket_timeout,
        retry_on_timeout=False,
    )


def check_redis_health(client: redis.Redis | None = None) -> tuple[bool, str, float | None]:
    """Verify Redis connectivity by writing and reading a short-TTL probe key."""
    start = time.perf_counter()
    probe_key = f"accessguard:health:{uuid.uuid4().hex}"
    probe_val = "ok"
    try:
        r = client if client is not None else get_redis_client()
        r.setex(probe_key, 10, probe_val)
        value = r.get(probe_key)
        r.delete(probe_key)
        latency_ms = round((time.perf_counter() - start) * 1000, 2)
        if value == probe_val:
            return True, "Redis reachable", latency_ms
        return False, "Redis read/write check failed", latency_ms
    except (RedisError, OSError):
        logger.warning("Redis health check failed: Redis unreachable.")
        return False, "Redis unavailable", None
    except Exception:
        logger.warning("Redis health check failed unexpectedly.")
        return False, "Redis unavailable", None
