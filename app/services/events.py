"""Канал Redis: сообщение о начале акции"""

import asyncio
import json
from datetime import datetime, timedelta, timezone

import redis.asyncio as redis
from redis.exceptions import RedisError
from sqlalchemy import select

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models.promotion import Promotion

CHANNEL = "shop"
EXPIRED = "__keyevent@0__:expired"


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _end(promotion: Promotion) -> datetime:
    return _as_utc(promotion.starts_at) + timedelta(seconds=promotion.duration_seconds)


def promotion_has_started(promotion: Promotion, now: datetime | None = None) -> bool:
    now = now or datetime.now(timezone.utc)
    return _as_utc(promotion.starts_at) <= now < _end(promotion)


def _client():
    return redis.from_url(get_settings().redis_url, socket_connect_timeout=0.2)


def _start_key(promotion_id: int) -> str:
    return f"promotion:{promotion_id}:start"


async def publish_event(event: str, payload: dict) -> None:
    client = _client()
    try:
        await client.publish(CHANNEL, json.dumps({"event": event, **payload}))
    except (RedisError, OSError):
        # Канал недоступен, акция уже записана
        return
    finally:
        await client.aclose()


async def clear_start_timer(promotion_id: int) -> None:
    client = _client()
    try:
        await client.delete(_start_key(promotion_id))
    except (RedisError, OSError):
        return
    finally:
        await client.aclose()


async def _arm_start_timer(promotion: Promotion, now: datetime) -> None:
    # Ключ ждёт начала. Цену по нему не считают
    seconds = int((_as_utc(promotion.starts_at) - now).total_seconds())
    if seconds <= 0:
        return
    client = _client()
    try:
        await client.set(_start_key(promotion.id), "1", ex=seconds)
    except (RedisError, OSError):
        return
    finally:
        await client.aclose()


async def _publish_started(promotion: Promotion) -> None:
    await publish_event(
        "promotion_started",
        {
            "promotion_id": promotion.id,
            "name": promotion.name,
            "discount_percent": promotion.discount_percent,
        },
    )


async def remember_promotion(promotion: Promotion, was_started: bool) -> None:
    now = datetime.now(timezone.utc)
    if promotion_has_started(promotion, now):
        await clear_start_timer(promotion.id)
        if not was_started:
            await _publish_started(promotion)
        return
    if now >= _end(promotion):
        await clear_start_timer(promotion.id)
        return
    await _arm_start_timer(promotion, now)


async def restore_start_timers() -> None:
    if SessionLocal is None:
        return
    async with SessionLocal() as db:
        rows = list(await db.scalars(select(Promotion)))
    now = datetime.now(timezone.utc)
    for promotion in rows:
        if now < _as_utc(promotion.starts_at):
            await _arm_start_timer(promotion, now)


async def _on_expired(raw: str) -> None:
    prefix = "promotion:"
    suffix = ":start"
    if not raw.startswith(prefix) or not raw.endswith(suffix):
        return
    promotion_id = raw.removeprefix(prefix).removesuffix(suffix)
    if not promotion_id.isdigit() or SessionLocal is None:
        return
    async with SessionLocal() as db:
        promotion = await db.get(Promotion, int(promotion_id))
    if promotion is None or not promotion_has_started(promotion):
        return
    await _publish_started(promotion)


async def _listen(stop: asyncio.Event) -> None:
    client = _client()
    pubsub = client.pubsub()
    try:
        await pubsub.subscribe(EXPIRED)
        while not stop.is_set():
            message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
            if not message or message.get("type") != "message":
                continue
            data = message["data"]
            if isinstance(data, bytes):
                data = data.decode()
            await _on_expired(data)
    except (RedisError, OSError, asyncio.CancelledError):
        return
    finally:
        await pubsub.aclose()
        await client.aclose()


def start_listener(stop: asyncio.Event) -> asyncio.Task:
    return asyncio.create_task(_listen(stop))
