import time

from redis.exceptions import ConnectionError as RedisConnectionError

from app.database.redis_client import check_redis_health
from tests.conftest import FakeRedis


def test_fake_redis_write_read_and_ttl(fake_redis: FakeRedis):
    fake_redis.setex("sample:key", 1, "hello")
    assert fake_redis.get("sample:key") == "hello"
    time.sleep(1.05)
    assert fake_redis.get("sample:key") is None


def test_check_redis_health_success(fake_redis: FakeRedis):
    ok, detail, latency = check_redis_health(client=fake_redis)  # type: ignore[arg-type]
    assert ok is True
    assert "reachable" in detail.lower()
    assert latency is not None


class BrokenRedis:
    def setex(self, *_args, **_kwargs):
        raise RedisConnectionError("connection refused")


def test_check_redis_health_failure_handled_gracefully():
    ok, detail, latency = check_redis_health(client=BrokenRedis())  # type: ignore[arg-type]
    assert ok is False
    assert detail == "Redis unavailable"
    assert latency is None
