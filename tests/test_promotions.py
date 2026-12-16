import pytest


def _headers(client, login, password):
    tokens = client.post("/auth/login", json={"login": login, "password": password})
    return {"Authorization": f"Bearer {tokens.json()['access_token']}"}


def _register(client, first_name, last_name, login):
    client.post(
        "/auth/register",
        json={
            "first_name": first_name,
            "last_name": last_name,
            "login": login,
            "password": "password1",
        },
    )
    return _headers(client, login, "password1")


def _shop(client):
    admin = _headers(client, "admin", "admin12345")
    dry = client.post("/categories", json={"name": "Сухая кожа"}, headers=admin).json()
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


def test_buyer_cannot_create_promotion(client):
    ivan = _register(client, "Иван", "Иванов", "ivan")

    response = _promotion(client, ivan)

    assert response.status_code == 403


def test_admin_creates_catalog_promotion(client):
    admin = _headers(client, "admin", "admin12345")

    response = _promotion(client, admin)

    assert response.status_code == 201
    body = response.json()
    assert body["category_id"] is None
    assert body["product_ids"] == []
    assert 0 < body["remaining_seconds"] <= 3600
    assert client.get("/promotions").json()[0]["id"] == body["id"]
    assert client.get(f"/promotions/{body['id']}").status_code == 200


def test_category_and_product_list_rejected(client):
    admin, dry_id, cream, _, _ = _shop(client)

    response = _promotion(
        client,
        admin,
        category_id=dry_id,
        product_ids=[cream["id"]],
    )

    assert response.status_code == 422


def test_larger_percent_wins(client):
    admin, dry_id, cream, serum, lipstick = _shop(client)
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

    assert client.get(f"/products/{cream['id']}").json()["discount_percent"] == 30
    assert client.get(f"/products/{serum['id']}").json()["discount_percent"] == 20
    assert client.get(f"/products/{lipstick['id']}").json()["discount_percent"] == 30

    ivan = _register(client, "Иван", "Иванов", "ivan")
    line = client.post(
        "/cart",
        json={"product_id": cream["id"], "quantity": 1},
        headers=ivan,
    )
    assert line.status_code == 201
    assert line.json()["price"] == "7.00"


def test_price_filter_uses_sale_price(client):
    admin, _, cream, _, lipstick = _shop(client)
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


def test_clearing_category_deletes_promotion(client):
    admin, dry_id, _, _, _ = _shop(client)
    created = _promotion(client, admin, category_id=dry_id).json()

    response = client.patch(
        f"/promotions/{created['id']}",
        json={"category_id": None},
        headers=admin,
    )

    assert response.status_code == 204
    assert client.get(f"/promotions/{created['id']}").status_code == 404


def test_last_product_deletes_group_promotion(client):
    admin, _, cream, _, lipstick = _shop(client)
    only = _promotion(client, admin, name="Только помада", product_ids=[lipstick["id"]]).json()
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


def test_category_promotion_stays_when_product_deleted(client):
    admin, dry_id, _, serum, _ = _shop(client)
    created = _promotion(client, admin, category_id=dry_id).json()

    assert client.delete(f"/products/{serum['id']}", headers=admin).status_code == 204
    assert client.get(f"/promotions/{created['id']}").json()["category_id"] == dry_id


@pytest.mark.parametrize("percent", [0, 101])
def test_percent_out_of_range(client, percent):
    admin = _headers(client, "admin", "admin12345")

    response = _promotion(client, admin, discount_percent=percent)

    assert response.status_code == 422


def test_duplicate_product_in_list(client):
    admin, _, cream, _, _ = _shop(client)

    response = _promotion(client, admin, product_ids=[cream["id"], cream["id"]])

    assert response.status_code == 422


def test_unknown_product(client):
    admin = _headers(client, "admin", "admin12345")

    response = _promotion(client, admin, product_ids=[999])

    assert response.status_code == 404


def test_card_without_promotion_has_zero_discount(client):
    _, _, cream, _, _ = _shop(client)

    assert client.get(f"/products/{cream['id']}").json()["discount_percent"] == 0


def test_admin_deletes_promotion(client):
    admin = _headers(client, "admin", "admin12345")
    created = _promotion(client, admin).json()

    response = client.delete(f"/promotions/{created['id']}", headers=admin)

    assert response.status_code == 204
    assert client.get(f"/promotions/{created['id']}").status_code == 404
