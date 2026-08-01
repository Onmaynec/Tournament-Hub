import asyncio
from datetime import UTC, datetime

from redis.asyncio import Redis

from tournament_hub.infrastructure.config import get_settings

settings = get_settings()


async def run_worker() -> None:
    redis = Redis.from_url(settings.redis_url, decode_responses=True)
    try:
        while True:
            await redis.set(
                "tournament-hub:worker:last-heartbeat",
                datetime.now(UTC).isoformat(),
                ex=120,
            )
            await asyncio.sleep(60)
    finally:
        await redis.aclose()


if __name__ == "__main__":
    asyncio.run(run_worker())
