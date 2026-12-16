import json
from datetime import datetime, timedelta, timezone

import pytest


def _promotion(client, headers, **extra):
    body = {
        "name": "Весенняя скидка",
        "description": "Скидка на косметику",
        "discount_percent": 10,
        "duration_seconds": 3600,
    }
    body.update(extra)
    return client.post("/promotions", json=body, headers=headers)


def _redis_up() -> bool:
    import redis

    from app.core.config import get_settings

    try:
        client = redis.Redis.from_url(
            get_settings().redis_url, socket_connect_timeout=0.2
        )
        return bool(client.ping())
    except Exception:
        return False


def _messages_after(pubsub, action):
    while True:
        joined = pubsub.get_message(timeout=1)
        if joined and joined.get("type") == "subscribe":
            break
    action()
    found = []
    for _ in range(10):
        message = pubsub.get_message(timeout=0.2)
        if not message or message.get("type") != "message":
            continue
        data = message["data"]
        if isinstance(data, bytes):
            data = data.decode()
        found.append(json.loads(data))
    return found


@pytest.mark.skipif(not _redis_up(), reason="Redis не запущен")
def test_running_promotion_is_published(client, headers):
    import redis

    from app.core.config import get_settings

    admin = headers("admin", "admin12345")
    store = redis.Redis.from_url(
        get_settings().redis_url, socket_connect_timeout=0.2
    )
    pubsub = store.pubsub()
    pubsub.subscribe("shop")

    def create():
        response = _promotion(client, admin)
        assert response.status_code == 201
        return response.json()

    created = {}

    def action():
        created.update(create())

    messages = _messages_after(pubsub, action)
    pubsub.close()
    store.close()

    assert messages
    assert messages[0]["event"] == "promotion_started"
    assert messages[0]["promotion_id"] == created["id"]
    assert messages[0]["name"] == "Весенняя скидка"
    assert messages[0]["discount_percent"] == 10


@pytest.mark.skipif(not _redis_up(), reason="Redis не запущен")
def test_future_promotion_waits_on_a_key(client, headers):
    import redis

    from app.core.config import get_settings

    admin = headers("admin", "admin12345")
    starts = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
    store = redis.Redis.from_url(
        get_settings().redis_url, socket_connect_timeout=0.2
    )
    pubsub = store.pubsub()
    pubsub.subscribe("shop")
    created = {}

    def action():
        response = _promotion(
            client, admin, starts_at=starts, duration_seconds=3 * 24 * 3600
        )
        assert response.status_code == 201
        created.update(response.json())

    messages = _messages_after(pubsub, action)
    ttl = store.ttl(f"promotion:{created['id']}:start")
    pubsub.close()
    store.close()

    assert messages == []
    assert 24 * 3600 < ttl <= 2 * 24 * 3600
