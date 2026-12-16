import time


def test_discount_stock_and_roles(client, headers, register):
    """Скидка, остаток и роли"""
    admin = headers("admin", "admin12345")
    admin_id = client.get("/auth/me", headers=admin).json()["id"]
    category = client.post(
        "/categories",
        json={"name": "Декоративная косметика"},
        headers=admin,
    ).json()
    product = client.post(
        "/products",
        json={
            "category_id": category["id"],
            "name": "Помада",
            "description": "Красная помада",
            "price": "10.00",
            "stock_quantity": 1,
        },
        headers=admin,
    ).json()
    promotion = client.post(
        "/promotions",
        json={
            "name": "На помаду",
            "description": "Короткая скидка",
            "discount_percent": 50,
            "duration_seconds": 4,
            "product_ids": [product["id"]],
        },
        headers=admin,
    )
    assert promotion.status_code == 201
    assert 0 < promotion.json()["remaining_seconds"] <= 4

    _, ivan = register("Иван", "Иванов", "ivan")
    added = client.post(
        "/cart",
        json={"product_id": product["id"], "quantity": 1},
        headers=ivan,
    ).json()
    assert added["price"] == "5.00"

    order = client.post(
        "/orders",
        json={"phone": "89991234567", "address": "Москва"},
        headers=ivan,
    )
    assert order.status_code == 201
    assert order.json()["items"][0]["unit_price"] == "5.00"
    assert (
        client.get(f"/products/{product['id']}").json()["stock_quantity"] == 0
    )

    again = client.post(
        "/cart",
        json={"product_id": product["id"], "quantity": 1},
        headers=ivan,
    ).json()
    refused = client.post(
        "/orders",
        json={"phone": "89991234567", "address": "Москва"},
        headers=ivan,
    )
    assert refused.status_code == 409
    assert (
        client.get(f"/products/{product['id']}").json()["stock_quantity"] == 0
    )
    assert client.get("/orders", headers=ivan).json()["total"] == 1

    client.delete(f"/cart/{again['id']}", headers=ivan)
    time.sleep(5)
    expired = client.post(
        "/cart",
        json={"product_id": product["id"], "quantity": 1},
        headers=ivan,
    ).json()
    assert expired["price"] == "10.00"

    anna_id, anna = register("Анна", "Андреева", "anna")
    promoted = client.patch(
        f"/users/{anna_id}/role", json={"role": "admin"}, headers=admin
    )
    assert promoted.status_code == 200
    assert promoted.json()["role"] == "admin"
    demoted = client.patch(
        f"/users/{admin_id}/role", json={"role": "user"}, headers=anna
    )
    assert demoted.status_code == 200
    last = client.patch(
        f"/users/{anna_id}/role", json={"role": "user"}, headers=anna
    )
    assert last.status_code == 409
    assert client.get("/auth/me", headers=anna).json()["role"] == "admin"
