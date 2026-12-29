import hashlib
import time
from datetime import datetime, timezone
from typing import Any

from app.workers.celery_app import celery_app


@celery_app.task(bind=True, name="accessguard.demo_echo_task")
def demo_echo_task(
    self,
    message: str,
    simulate_failure: bool = False,
) -> dict[str, Any]:
    """Bounded demonstration task verifying FastAPI -> Redis -> Celery execution."""
    # Short bounded delay so real task state transitions (queued -> running -> completed/failed)
    # are observable in the UI without wasting worker resources.
    time.sleep(1.0)

    if simulate_failure:
        raise RuntimeError("Simulated background task failure triggered for testing.")

    digest = hashlib.sha256(message.encode("utf-8")).hexdigest()[:16]
    return {
        "task_id": self.request.id,
        "original_message": message,
        "character_count": len(message),
        "word_count": len(message.split()),
        "sha256_prefix": digest,
        "completed_at": datetime.now(timezone.utc).isoformat(),
    }
