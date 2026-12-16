from datetime import datetime, timedelta, timezone

import pytest


def _shop(client, headers):
    admin = headers("admin", "admin12345")
    dry = client.post(
        "/categories", json={"name": "Сухая кожа"}, headers=admin
    ).json()
    makeup = client.post(
        "/categories",
        json={"name": "Декоративная косметика"},
        headers=admin,
    ).json()
    cream = client.post(
        "/products",
        json={
            "category_id": dry["id"],
            "name": "Крем",
            "description": "Увлажняющий крем для лица",
            "price": "10.00",
            "stock_quantity": 5,
        },
        headers=admin,
    ).json()
    serum = client.post(
        "/products",
        json={
            "category_id": dry["id"],
            "name": "Сыворотка",
            "description": "Сыворотка для лица",
            "price": "10.00",
            "stock_quantity": 5,
        },
        headers=admin,
    ).json()
    lipstick = client.post(
        "/products",
        json={
            "category_id": makeup["id"],
            "name": "Помада",
            "description": "Красная помада",
            "price": "10.00",
            "stock_quantity": 5,
        },
        headers=admin,
    ).json()
    return admin, dry["id"], cream, serum, lipstick


def _promotion(client, headers, **extra):
    body = {
        "name": "Весенняя скидка",
        "description": "Скидка на косметику",
        "discount_percent": 10,
        "duration_seconds": 3600,
    }
    body.update(extra)
    return client.post("/promotions", json=body, headers=headers)


def test_guest_reads_promotion_list(client):
    response = client.get("/promotions")

    assert response.status_code == 200
    assert response.json() == []


def test_create_requires_token(client):
    response = client.post(
        "/promotions",
        json={
            "name": "Весенняя скидка",
            "description": "Скидка на косметику",
            "discount_percent": 10,
            "duration_seconds": 3600,
        },
    )

    assert response.status_code == 401


def test_buyer_cannot_create_promotion(client, register):
    _, ivan = register("Иван", "Иванов", "ivan")

    response = _promotion(client, ivan)

    assert response.status_code == 403


def test_admin_creates_catalog_promotion(client, headers):
    admin = headers("admin", "admin12345")

    response = _promotion(client, admin)

    assert response.status_code == 201
    body = response.json()
    assert body["category_id"] is None
    assert body["product_ids"] == []
    assert 0 < body["remaining_seconds"] <= 3600
    assert client.get("/promotions").json()[0]["id"] == body["id"]
    assert client.get(f"/promotions/{body['id']}").status_code == 200


def test_admin_creates_category_product_and_list(client, headers):
    admin, dry_id, cream, _, lipstick = _shop(client, headers)

    category = _promotion(
        client, admin, name="На сухую кожу", category_id=dry_id
    )
    one = _promotion(client, admin, name="На крем", product_ids=[cream["id"]])
    several = _promotion(
        client,
        admin,
        name="На крем и помаду",
        product_ids=[cream["id"], lipstick["id"]],
    )

    assert category.status_code == 201
    assert category.json()["category_id"] == dry_id
    assert category.json()["product_ids"] == []
    assert one.status_code == 201
    assert one.json()["category_id"] is None
    assert one.json()["product_ids"] == [cream["id"]]
    assert several.status_code == 201
    assert several.json()["product_ids"] == [cream["id"], lipstick["id"]]


def test_only_admin_updates_promotion(client, headers, register):
    admin = headers("admin", "admin12345")
    _, ivan = register("Иван", "Иванов", "ivan")
    created = _promotion(client, admin).json()

    assert (
        client.patch(
            f"/promotions/{created['id']}",
            json={"name": "Чужая правка"},
            headers=ivan,
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/promotions/{created['id']}",
            json={"name": "Без токена"},
        ).status_code
        == 401
    )

    updated = client.patch(
        f"/promotions/{created['id']}",
        json={"name": "Летняя скидка", "discount_percent": 15},
        headers=admin,
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "Летняя скидка"
    assert updated.json()["discount_percent"] == 15


@pytest.mark.parametrize(
    "payload",
    [
        {"discount_percent": 0},
        {"discount_percent": 101},
        {"duration_seconds": 0},
        {"name": ""},
    ],
)
def test_invalid_promotion_update(client, headers, payload):
    admin = headers("admin", "admin12345")
    created = _promotion(client, admin).json()

    response = client.patch(
        f"/promotions/{created['id']}", json=payload, headers=admin
    )

    assert response.status_code == 422
    saved = client.get(f"/promotions/{created['id']}").json()
    assert saved["name"] == "Весенняя скидка"
    assert saved["discount_percent"] == 10


def test_finished_promotion_rejected_past_start_allowed(client, headers):
    admin = headers("admin", "admin12345")
    yesterday = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()

    finished = _promotion(
        client,
        admin,
        starts_at=yesterday,
        duration_seconds=60,
    )
    assert finished.status_code == 422

    running = _promotion(
        client,
        admin,
        name="Уже идёт",
        starts_at=yesterday,
        duration_seconds=3 * 24 * 3600,
    )
    assert running.status_code == 201


def test_future_promotion_does_not_lower_price(client, headers, register):
    admin, _, cream, _, _ = _shop(client, headers)
    starts = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()

    created = _promotion(
        client,
        admin,
        name="Потом",
        discount_percent=50,
        duration_seconds=3600,
        product_ids=[cream["id"]],
        starts_at=starts,
    )

    assert created.status_code == 201
    card = client.get(f"/products/{cream['id']}").json()
    assert card["discount_percent"] == 0
    listed = client.get(
        "/products", params={"price_min": "10", "price_max": "10"}
    ).json()
    assert cream["id"] in [item["id"] for item in listed["items"]]
    _, ivan = register("Иван", "Иванов", "ivan")
    client.post(
        "/cart", json={"product_id": cream["id"], "quantity": 1}, headers=ivan
    )
    assert client.get("/cart", headers=ivan).json()["sum"] == "10.00"


def test_category_and_product_list_rejected(client, headers):
    admin, dry_id, cream, _, _ = _shop(client, headers)

    response = _promotion(
        client,
        admin,
        category_id=dry_id,
        product_ids=[cream["id"]],
    )

    assert response.status_code == 422


def test_larger_percent_wins(client, headers, register):
    admin, dry_id, cream, serum, lipstick = _shop(client, headers)
    _promotion(client, admin, name="На каталог", discount_percent=10)
    _promotion(
        client,
        admin,
        name="На сухую кожу",
        discount_percent=20,
        category_id=dry_id,
    )
    _promotion(
        client,
        admin,
        name="На крем и помаду",
        discount_percent=30,
        product_ids=[cream["id"], lipstick["id"]],
    )

    assert (
        client.get(f"/products/{cream['id']}").json()["discount_percent"] == 30
    )
    assert (
        client.get(f"/products/{serum['id']}").json()["discount_percent"] == 20
    )
    assert (
        client.get(f"/products/{lipstick['id']}").json()["discount_percent"]
        == 30
    )

    _, ivan = register("Иван", "Иванов", "ivan")
    line = client.post(
        "/cart",
        json={"product_id": cream["id"], "quantity": 1},
        headers=ivan,
    )
    assert line.status_code == 201
    assert line.json()["price"] == "7.00"


def test_price_filter_uses_sale_price(client, headers):
    admin, _, cream, _, lipstick = _shop(client, headers)
    _promotion(
        client,
        admin,
        name="На крем",
        discount_percent=50,
        product_ids=[cream["id"]],
    )

    cheap = client.get("/products", params={"price_max": "6"})
    assert cheap.json()["total"] == 1
    assert cheap.json()["items"][0]["name"] == "Крем"

    full = client.get("/products", params={"price_min": "9"})
    names = [item["name"] for item in full.json()["items"]]
    assert full.json()["total"] == 2
    assert "Крем" not in names
    assert "Помада" in names


def test_clearing_category_deletes_promotion(client, headers):
    admin, dry_id, _, _, _ = _shop(client, headers)
    created = _promotion(client, admin, category_id=dry_id).json()

    response = client.patch(
        f"/promotions/{created['id']}",
        json={"category_id": None},
        headers=admin,
    )

    assert response.status_code == 204
    assert client.get(f"/promotions/{created['id']}").status_code == 404


def test_last_product_deletes_group_promotion(client, headers):
    admin, _, cream, _, lipstick = _shop(client, headers)
    only = _promotion(
        client, admin, name="Только помада", product_ids=[lipstick["id"]]
    ).json()
    pair = _promotion(
        client,
        admin,
        name="Крем и помада",
        product_ids=[cream["id"], lipstick["id"]],
    ).json()

    deleted = client.delete(f"/products/{lipstick['id']}", headers=admin)

    assert deleted.status_code == 204
    assert client.get(f"/promotions/{only['id']}").status_code == 404
    left = client.get(f"/promotions/{pair['id']}")
    assert left.status_code == 200
    assert left.json()["product_ids"] == [cream["id"]]


def test_category_promotion_stays_when_product_deleted(client, headers):
    admin, dry_id, _, serum, _ = _shop(client, headers)
    created = _promotion(client, admin, category_id=dry_id).json()

    assert (
        client.delete(f"/products/{serum['id']}", headers=admin).status_code
        == 204
    )
    assert (
        client.get(f"/promotions/{created['id']}").json()["category_id"]
        == dry_id
    )


@pytest.mark.parametrize("percent", [0, 101])
def test_percent_out_of_range(client, headers, percent):
    admin = headers("admin", "admin12345")

    response = _promotion(client, admin, discount_percent=percent)

    assert response.status_code == 422


def test_duplicate_product_in_list(client, headers):
    admin, _, cream, _, _ = _shop(client, headers)

    response = _promotion(
        client, admin, product_ids=[cream["id"], cream["id"]]
    )

    assert response.status_code == 422


def test_unknown_product(client, headers):
    admin = headers("admin", "admin12345")

    response = _promotion(client, admin, product_ids=[999])

    assert response.status_code == 404


def test_card_without_promotion_has_zero_discount(client, headers):
    _, _, cream, _, _ = _shop(client, headers)

    assert (
        client.get(f"/products/{cream['id']}").json()["discount_percent"] == 0
    )


def test_deleting_category_deletes_its_promotion(client, headers):
    admin = headers("admin", "admin12345")
    category = client.post(
        "/categories",
        json={"name": "Жирная кожа"},
        headers=admin,
    ).json()
    created = _promotion(client, admin, category_id=category["id"]).json()

    assert (
        client.delete(
            f"/categories/{category['id']}", headers=admin
        ).status_code
        == 204
    )
    assert client.get(f"/promotions/{created['id']}").status_code == 404


def test_guest_reads_products_of_category_promotion(client, headers):
    admin, dry_id, cream, serum, lipstick = _shop(client, headers)
    created = _promotion(
        client, admin, category_id=dry_id, discount_percent=20
    ).json()
    later = client.post(
        "/products",
        json={
            "category_id": dry_id,
            "name": "Тоник",
            "description": "Тоник для лица",
            "price": "10.00",
            "stock_quantity": 3,
        },
        headers=admin,
    ).json()

    response = client.get(f"/promotions/{created['id']}/products")

    assert response.status_code == 200
    names = [item["name"] for item in response.json()]
    assert names == ["Крем", "Сыворотка", "Тоник"]
    assert lipstick["name"] not in names
    assert response.json()[0]["discount_percent"] == 20
    assert {item["id"] for item in response.json()} == {
        cream["id"],
        serum["id"],
        later["id"],
    }


def test_group_promotion_returns_only_listed_products(client, headers):
    admin, _, cream, serum, _ = _shop(client, headers)
    created = _promotion(client, admin, product_ids=[cream["id"]]).json()

    response = client.get(f"/promotions/{created['id']}/products")

    assert response.status_code == 200
    assert [item["name"] for item in response.json()] == ["Крем"]
    assert serum["name"] not in [item["name"] for item in response.json()]


def test_catalog_promotion_returns_all_products(client, headers):
    admin, _, cream, serum, lipstick = _shop(client, headers)
    created = _promotion(client, admin).json()

    response = client.get(f"/promotions/{created['id']}/products")

    assert response.status_code == 200
    assert [item["id"] for item in response.json()] == [
        cream["id"],
        serum["id"],
        lipstick["id"],
    ]


def test_missing_promotion_products_are_not_found(client):
    response = client.get("/promotions/999/products")

    assert response.status_code == 404


def test_admin_deletes_promotion(client, headers):
    admin = headers("admin", "admin12345")
    created = _promotion(client, admin).json()

    response = client.delete(f"/promotions/{created['id']}", headers=admin)

    assert response.status_code == 204
    assert client.get(f"/promotions/{created['id']}").status_code == 404
