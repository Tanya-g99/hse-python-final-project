"""Сообщения в канал Redis"""

import json

import redis.asyncio as redis
from redis.exceptions import RedisError

from app.core.config import get_settings


async def publish_event(event: str, payload: dict) -> None:
    client = redis.from_url(get_settings().redis_url)
    try:
        await client.publish("shop", json.dumps({"event": event, **payload}))
    except (RedisError, OSError):
        # Канал недоступен, запись в базу уже сделана
        return
    finally:
        await client.aclose()
